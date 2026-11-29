# -*- coding: utf-8 -*-
"""S8 交付前机械对账：把「证据一致性」从"模型自称查过"变成可判定的退出码。

用法：
    python check_paper.py paper/main.tex --ledger results/results.json
    python check_paper.py paper/main.md  --ledger results/results.json --strict
    python check_paper.py 论文.docx     --ledger numbers.json --json

支持格式：.md / .tex / .docx / 纯文本（自动按扩展名分发）。

检查项（退出码 = FAIL 数，与 lab-report-writing/check_report.py 保持一致）：

  FAIL 级（机械可判定，不许变通）
    1. 图/表编号跳号或重号（md/docx 走数字图注；tex 走 label/ref 悬空）
    2. 空图注（"图 1" 后面什么都没有）
    3. 正文引用了不存在的图/表编号（悬空引用）
    4. LaTeX：`\\ref` 指向不存在的 `\\label`
    5. **结果段数字在台账里找不到**（核心：对账 `results/results.json`）
    6. **台账登记的样本文件 sha256 与现盘不符 / 文件不存在**（样本冻结校验，硬约束 #2）
  WARN 级（需逐条确认，或写进局限；--strict 下升 FAIL）
    7. 图/表存在但正文从未引用
    8. 台账里的数字在全文一次都没出现（可能只是没写进正文）
    9. 出现「显著」但附近 ±120 字符内没有 p 值 / 检验统计量

设计取向（与 lab-report-writing 版的三处关键差别）：
  - 那一版「数字核对」只报 WARN；论文按硬约束 #2 必须是 FAIL —— 报告数字必须能追回 results/。
  - 那一版只读 docx；论文通常是 LaTeX/md，所以这里按格式分发，tex 用 label/ref 而非数字编号。
  - 新增样本冻结校验（sha256_16 + 路径），这是硬约束 #2 里唯一真能机械验的项。

只读，不改任何文件。
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys

# ---------------------------------------------------------------- 读入

def read_lines(path):
    """返回 (kind, lines)。lines 用于保持行号可回指。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        import docx  # python-docx；没装就明确报错，别静默跳过
        d = docx.Document(path)
        lines = [p.text for p in d.paragraphs]
        # 表格单元格也纳入"正文"，否则表里的数字会被误判为未出现
        for tb in d.tables:
            for row in tb.rows:
                try:
                    lines.append(" | ".join(c.text.strip() for c in row.cells))
                except Exception:
                    continue
        return "docx", lines
    if ext in (".md", ".markdown", ".tex", ".latex", ".txt", ""):
        with open(path, encoding="utf-8-sig") as f:
            return (ext.lstrip(".") or "txt"), f.read().splitlines()
    raise SystemExit("不支持的格式: %s（支持 .md/.tex/.docx/.txt）" % ext)


# ---------------------------------------------------------------- 图/表

CAP_RE = re.compile(r"^\s*(图|表|Figure|Table|Fig\.?)\s*(\d+)(?![\d.])", re.I)
KIND = {"图": "fig", "表": "tab", "figure": "fig", "fig": "fig", "fig.": "fig", "table": "tab"}
CITE_RE = {
    "fig": re.compile(r"(?:图|Figure|Fig\.?)\s*(\d+)(?![\d.])", re.I),
    "tab": re.compile(r"(?:表|Table)\s*(\d+)(?![\d.])", re.I),
}
EMPTY_CAP_RE = re.compile(r"^\s*(?:图|表|Figure|Table|Fig\.?)\s*\d+\s*[.．:：、-]*\s*$", re.I)

LABEL_RE = re.compile(r"\\label\{((?:fig|tab)[^}]*)\}")
REF_RE = re.compile(r"\\(?:auto|c|C|eq)?ref\{([^}]*)\}")


def check_captions(lines):
    """md / docx / txt：数字图注的连续性与引用。"""
    fails, warns = [], []
    caps = {"fig": [], "tab": []}   # [(n, lineno, text)]
    for i, t in enumerate(lines, 1):
        m = CAP_RE.match(t)
        if not m:
            continue
        kind = KIND.get(m.group(1).lower(), KIND.get(m.group(1)))
        caps[kind].append((int(m.group(2)), i, t.strip()))

    for kind, label in (("fig", "图"), ("tab", "表")):
        seq = caps[kind]
        if not seq:
            warns.append(("NO_CAPTION", "没有检测到%s注（若本文确实无%s可忽略）" % (label, label)))
            continue
        nums = [n for n, _, _ in seq]
        dup = sorted({n for n in nums if nums.count(n) > 1})
        missing = [n for n in range(1, max(nums) + 1) if n not in nums]
        order_ok = nums == sorted(nums)
        if dup or missing or not order_ok:
            fails.append(("CAP_SEQ", "%s编号不连续：重号=%s 跳号=%s 顺序=%s（行 %s）"
                          % (label, dup or "无", missing or "无", "乱" if not order_ok else "正常",
                             ", ".join(str(i) for _, i, _ in seq[:12]))))
        else:
            print("OK   %s编号：%d 个，1~%d 连续" % (label, len(nums), max(nums)))

        # 空图注
        empt = [(n, i) for n, i, t in seq if EMPTY_CAP_RE.match(t)]
        if empt:
            fails.append(("EMPTY_CAP", "空%s注 %d 条：%s"
                          % (label, len(empt), ", ".join("行%d(%s%d)" % (i, label, n) for n, i in empt[:6]))))

        # 引用：不能是图注自己那一行
        cap_lines = {i for _, i, _ in seq}
        body = [(i, t) for i, t in enumerate(lines, 1) if i not in cap_lines]
        unreferenced = []
        for n, i, _ in seq:
            pat = CITE_RE[kind]
            hit = [bi for bi, bt in body if any(int(x) == n for x in pat.findall(bt))]
            if not hit:
                unreferenced.append(n)
        if unreferenced:
            warns.append(("UNREF_%s" % kind.upper(), "%s %s 正文从未引用" % (label, unreferenced)))

        # 悬空引用：正文提到但不存在
        mx = max(nums)
        dangling = set()
        for _, bt in body:
            for x in CITE_RE[kind].findall(bt):
                if int(x) > mx:
                    dangling.add(int(x))
        if dangling:
            fails.append(("DANGLING_CITE", "正文引用了不存在的%s：%s（最大 %s%d）"
                          % (label, sorted(dangling), label, mx)))
    return fails, warns


def check_latex(lines):
    """tex：编号由编译期决定，改为查 label/ref 一致性与空 caption。"""
    fails, warns = [], []
    text = "\n".join(lines)
    labels = {}   # key -> lineno
    for i, t in enumerate(lines, 1):
        for key in LABEL_RE.findall(t):
            labels.setdefault(key, i)
    refs = {}     # key -> [lineno]
    for i, t in enumerate(lines, 1):
        for grp in REF_RE.findall(t):
            for key in (k.strip() for k in grp.split(",")):
                if key:
                    refs.setdefault(key, []).append(i)

    if not labels:
        warns.append(("NO_LABEL", "没有找到 \\label{fig:*}/\\label{tab:*}；若图表无编号可忽略"))
    else:
        print("OK   LaTeX label：fig %d 个，tab %d 个"
              % (len([k for k in labels if k.startswith("fig")]),
                 len([k for k in labels if k.startswith("tab")])))

    unreferenced = [k for k in labels if k not in refs]
    if unreferenced:
        warns.append(("UNREF_LABEL", "label 存在但正文无 \\ref：%s" % sorted(unreferenced)[:8]))

    dangling = [k for k in refs if k not in labels]
    if dangling:
        fails.append(("DANGLING_REF", "\\ref 指向不存在的 label：%s" % sorted(dangling)[:8]))

    empty_caps = [i for i, t in enumerate(lines, 1) if re.search(r"\\caption\{\s*\}", t)]
    if empty_caps:
        fails.append(("EMPTY_CAP", "空 \\caption{} %d 条：行 %s" % (len(empty_caps), empty_caps[:8])))
    return fails, warns


# ---------------------------------------------------------------- 章节切分

MD_HEAD = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
TEX_HEAD = re.compile(r"\\(part|chapter|section|subsection|subsubsection)\*?\{([^}]*)\}")
DOCX_HEAD = re.compile(r"^\s*(?:[一二三四五六七八九十]+[、.．]|\d+(?:\.\d+)*[、.．]?\s)\s*(.{1,40})$")

RESULT_KW = re.compile(r"实验|结果|评估|评测|消融|主表|experiment|result|evaluation|ablation|benchmark", re.I)
EXCLUDE_KW = re.compile(
    r"相关|背景|引言|动机|方法|局限|设置|环境|细节|实现|复现|"
    r"related|background|introduction|motivation|method|limitation|setup|setting|implementation",
    re.I)
TEX_LEVEL = {"part": 1, "chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4}


def split_sections(kind, lines):
    """返回 [(level, title, start_line, end_line)]，行号为 1-based 闭区间。"""
    heads = []
    for i, t in enumerate(lines, 1):
        if kind in ("md", "markdown"):
            m = MD_HEAD.match(t)
            if m:
                heads.append((len(m.group(1)), m.group(2).strip(), i))
        elif kind in ("tex", "latex"):
            m = TEX_HEAD.search(t)
            if m:
                heads.append((TEX_LEVEL.get(m.group(1), 2), m.group(2).strip(), i))
        else:  # docx / txt
            m = DOCX_HEAD.match(t)
            if m and len(t) <= 48:
                # 中文序号按层级粗估：一二三=1 级，4.1=2 级
                lvl = 2 if re.match(r"^\s*\d+[、.．]", t) else 1
                heads.append((lvl, m.group(1).strip(), i))
    out = []
    for idx, (lvl, title, start) in enumerate(heads):
        end = len(lines)
        for lvl2, _, start2 in heads[idx + 1:]:
            if lvl2 <= lvl:
                end = start2 - 1
                break
        out.append((lvl, title, start, end))
    return out


def result_region(kind, lines):
    """定位"结果/实验"区段文本；识别不到就明确说，不静默退回全文。"""
    secs = split_sections(kind, lines)
    picked, titles = [], []
    for lvl, title, s, e in secs:
        if RESULT_KW.search(title) and not EXCLUDE_KW.search(title):
            picked.append((s, e))
            titles.append(title)
    if not picked:
        return None, []
    chunks = []
    for s, e in picked:
        chunks.extend((i, lines[i - 1]) for i in range(s, e + 1))
    return chunks, titles


# ---------------------------------------------------------------- 数字比对

NUM_RE = re.compile(
    r"(?<![0-9A-Za-z_.])-?\d+(?:\.\d+)?(?:[eE][-+]?\d{1,3})?(?![0-9A-Za-z])")
SKIP_PRE = re.compile(r"(?:图|表|Fig\.?|Table|§|第|式|公式|算法)\s*$", re.I)


N_CLAIM_RE = re.compile(r"n\s*[=＝:：]\s*$", re.I)


def glued(text, s):
    """数字是名字的一部分（ResNet-18 / CIFAR-10 / PGD-20 / top-1），不是测量值。"""
    if s > 0 and text[s - 1].isalnum():
        return True
    if s > 1 and text[s - 1] in "-_" and text[s - 2].isalnum():
        return True
    return False


def interesting(v, min_abs):
    """哪些数值得比对：带小数的（测量值/精度）一律比，大整数比，小整数（计数/种子）跳过。

    这条规则很关键：ML 论文的精度是 0.x 这种小数，若按绝对值下限过滤会被全部漏掉，
    而那恰恰是最该对账的数字。反之种子 1..6、n=6 这类小整数参与比对只会制造假命中。
    """
    if not math.isfinite(v):
        return False
    return abs(v - int(v)) > 1e-12 or abs(v) >= min_abs


def numbers_with_lines(chunks, min_abs=10.0):
    """从 [(lineno, text)] 抽数字，跳过图/表/式编号与 [12] 引用编号。

    n=6 这类**样本量声明**永远参与比对（硬约束 #3 的核心）。
    """
    out = []
    for lineno, text in chunks:
        for m in NUM_RE.finditer(text):
            s, e = m.span()
            pre = text[max(0, s - 4):s]
            if SKIP_PRE.search(pre) or glued(text, s):
                continue
            lb, rb = text.rfind("[", 0, s), text.find("]", s)
            if lb != -1 and rb != -1 and "]" not in text[lb:s] and text[lb + 1:rb].strip().isdigit():
                continue
            try:
                v = float(m.group())
            except ValueError:
                continue
            n_claim = bool(N_CLAIM_RE.search(text[max(0, s - 6):s]))
            out.append((v, lineno, m.group(), interesting(v, min_abs) or n_claim))
    return out


def walk_ledger(obj, out, path="$"):
    if isinstance(obj, dict):
        for k, v in obj.items():
            walk_ledger(v, out, "%s.%s" % (path, k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            walk_ledger(v, out, "%s[%d]" % (path, i))
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.append((float(obj), path))
    elif isinstance(obj, str):
        # 台账里常见 "0.873 ± 0.012" 这类字符串，抽第一个数
        m = NUM_RE.search(obj)
        if m:
            try:
                v = float(m.group())
            except ValueError:
                return
            if math.isfinite(v):
                out.append((v, path))


def candidates(v):
    """台账值可能以百分比或小数出现在正文，两种都算命中。"""
    return (v, v * 100.0, v / 100.0)


def within(d, v, rel=0.006, floor=5e-4):
    tol = max(abs(v) * rel, floor)
    return any(abs(d - c) <= tol for c in candidates(v))


def hash_files(ledger_obj):
    """找出台账里 {path, sha256*} 形式的样本登记，返回 [(path, expected, jsonpath)]。"""
    found = []

    def walk(o, path="$"):
        if isinstance(o, dict):
            low = {k.lower(): k for k in o}
            pkey = low.get("path") or low.get("file") or low.get("filename")
            hkey = low.get("sha256_16") or low.get("sha256") or low.get("hash")
            if pkey and hkey and isinstance(o[pkey], str) and isinstance(o[hkey], str):
                found.append((o[pkey], o[hkey], path))
            for k, v in o.items():
                walk(v, "%s.%s" % (path, k))
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, "%s[%d]" % (path, i))
    walk(ledger_obj)
    return found


# ---------------------------------------------------------------- 主流程

def main():
    ap = argparse.ArgumentParser(description="S8 交付前机械对账")
    ap.add_argument("paper", help="论文源文件（.md/.tex/.docx/.txt）")
    ap.add_argument("--ledger", default=None, help="数字台账（results/results.json 或 numbers.json）")
    ap.add_argument("--min-abs", type=float, default=10.0,
                    help="小整数（计数/种子）的比对门槛：绝对值低于此值且无小数的数，"
                         "只有在写作 n= 时参与比对。带小数的数一律比对。默认 10")
    ap.add_argument("--strict", action="store_true", help="WARN 升为 FAIL")
    ap.add_argument("--no-results-section", action="store_true",
                    help="不在结果段内比对，而用全文比对（不推荐：会淹没在引用数字里）")
    ap.add_argument("--json", action="store_true", help="额外输出 JSON")
    ap.add_argument("--rel-tol", type=float, default=0.006, help="相对容差，默认 0.6%%")
    a = ap.parse_args()

    if not os.path.exists(a.paper):
        print("找不到论文文件:", a.paper)
        return 2

    kind, lines = read_lines(a.paper)
    print("== 对账对象：%s（%s，%d 行）==" % (a.paper, kind, len(lines)))
    fails, warns = [], []

    # 1) 图表
    if kind in ("tex", "latex"):
        f, w = check_latex(lines)
    else:
        f, w = check_captions(lines)
    fails.extend(f)
    warns.extend(w)

    # 2) 数字对账
    ledger_raw = None
    ledger_vals = []
    if a.ledger:
        if not os.path.exists(a.ledger):
            print("找不到台账:", a.ledger)
            return 2
        with open(a.ledger, encoding="utf-8-sig") as fh:
            ledger_raw = json.load(fh)
        walk_ledger(ledger_raw, ledger_vals)
        # 匹配用全量台账（多一个候选只会减少误报，不会放过问题）；
        # 反向的「台账数字未被使用」才用 interesting 过滤，否则满屏 n/seed 噪声。
        all_vals = [(v, p) for v, p in ledger_vals if math.isfinite(v)]
        big = [(v, p) for v, p in all_vals if interesting(v, a.min_abs)]
        print("OK   台账：%d 个数值（%d 个可用于匹配；%d 个非平凡值参与反向核对）"
              % (len(ledger_vals), len(all_vals), len(big)))

        if a.no_results_section:
            chunks, titles = list(enumerate(lines, 1)), ["<全文>"]
        else:
            chunks, titles = result_region(kind, lines)
            if chunks is None:
                warns.append(("NO_RESULT_SECTION",
                              "未识别到「实验/结果」章节，数字对账已跳过（显式失败，不静默放行）"))
                chunks = []
        if chunks:
            print("OK   结果段：%d 行（%s）" % (len(chunks), " / ".join(titles)[:120]))
            doc_nums = numbers_with_lines(chunks, a.min_abs)
            absent = []
            for d, lineno, raw, flag in doc_nums:
                if not flag:
                    continue
                if not any(within(d, v, a.rel_tol) for v, _ in all_vals):
                    absent.append((raw, lineno))
            if absent:
                sample = "; ".join("行%d:%s" % (ln, rw) for rw, ln in absent[:10])
                fails.append(("UNTRACED_NUMBER",
                              "结果段有 %d 个数字在台账中找不到对应（示例：%s）" % (len(absent), sample)))
            else:
                print("OK   结果段数字全部可在台账中找到（比对 %d 个）"
                      % sum(1 for x in doc_nums if x[3]))

            # 反向：台账数字一次都没出现
            body_all = numbers_with_lines(list(enumerate(lines, 1)), a.min_abs)
            never = [p for v, p in big
                     if not any(within(d, v, a.rel_tol) for d, _, _, flag in body_all if flag)]
            if never:
                warns.append(("LEDGER_UNUSED",
                              "台账里 %d 个数值在全文一次都没出现（示例：%s）"
                              % (len(never), never[:5])))

        # 3) 样本冻结
        frozen = hash_files(ledger_raw)
        if frozen:
            bad = []
            for path, expected, jp in frozen:
                if not os.path.exists(path):
                    bad.append("%s 不存在（%s）" % (path, jp))
                    continue
                h = hashlib.sha256()
                with open(path, "rb") as fh:
                    for blk in iter(lambda: fh.read(1 << 20), b""):
                        h.update(blk)
                got = h.hexdigest()
                if not got.startswith(expected[:16].lower()):
                    bad.append("%s 哈希不符（期望 %s… 实际 %s…）" % (path, expected[:16], got[:16]))
            if bad:
                fails.append(("SAMPLE_NOT_FROZEN",
                              "样本冻结校验失败 %d 条：%s" % (len(bad), "; ".join(bad[:5]))))
            else:
                print("OK   样本冻结：%d 个文件 sha256 与台账一致" % len(frozen))
        else:
            print("--   样本冻结：台账无 {path, sha256_16} 登记，跳过")

    # 4) 措辞纪律：显著 / significant
    sig_re = re.compile(r"显著|significant", re.I)
    pval_re = re.compile(r"p\s*[=<>≈]\s*0?\.\d+|p\s*[=<>≈]\s*\.\d+|t\s*[=≈]\s*-?\d|F\s*[=≈]\s*-?\d", re.I)
    for i, t in enumerate(lines, 1):
        for m in sig_re.finditer(t):
            lo, hi = max(0, m.start() - 120), m.end() + 120
            window = t[lo:hi]
            if not pval_re.search(window):
                warns.append(("SIG_NO_P", "行 %d 出现「%s」但附近无 p 值/统计量：%s"
                              % (i, m.group(), t.strip()[:80])))
                break

    # 汇总
    print()
    for code, msg in fails:
        print("FAIL [%s] %s" % (code, msg))
    for code, msg in warns:
        print("WARN [%s] %s" % (code, msg))
    n_fail = len(fails) + (len(warns) if a.strict else 0)
    print("—— FAIL=%d WARN=%d%s ——" % (len(fails), len(warns), "（--strict 生效）" if a.strict else ""))

    if a.json:
        print(json.dumps({
            "paper": a.paper, "kind": kind, "ledger": a.ledger,
            "fails": [{"code": c, "msg": m} for c, m in fails],
            "warns": [{"code": c, "msg": m} for c, m in warns],
            "exit": n_fail,
        }, ensure_ascii=False, indent=2))
    return n_fail


if __name__ == "__main__":
    sys.exit(main())
