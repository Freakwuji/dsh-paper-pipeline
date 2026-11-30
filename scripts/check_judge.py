# -*- coding: utf-8 -*-
"""评审者回归集：算 S7 评审者对「已知埋点」的命中率（recall）。

用法（在 skill 根目录执行）：
    python scripts/check_judge.py                    # 校验 + 算 recall + 与 baseline 比对
    python scripts/check_judge.py --results-dir <dir> # 指定评审结果目录（用于自测）
    python scripts/check_judge.py --set-baseline     # 首次跑完后写入 baseline
    python scripts/check_judge.py --json

流程（三步，评审本身由 S7 执行，不在本脚本内）：
  1. 对 `evals/judge/fixtures/<case>.md` 跑 S7（neg + pos 两视角），评审 JSON 存
     `evals/judge/results/<case-id>.json`；
  2. 本脚本按 keyword 判断每个埋点有没有被提到 → 命中/漏掉；
  3. recall 低于 baseline 即失败（**不许靠调 baseline 蒙过去**）。

评审结果 JSON 的最小形态：
    {"id": "case-01-pres", "decision": "Reject",
     "blocking": ["表 1 重复编号…"], "findings": ["图 2 图注为空…"]}

注意：keyword 匹配是启发式，会漏也会误报——它的作用是给出**可比较的数字**，不是精确判定。
"""
import argparse
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CASES = os.path.join(ROOT, "evals", "judge", "cases.json")
DEFAULT_RESULTS = os.path.join(ROOT, "evals", "judge", "results")


def load(path):
    with io.open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def save(path, data):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def validate(data):
    problems = []
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        return ["cases 缺失或为空"]
    seen = set()
    for c in cases:
        cid = c.get("id")
        if not cid:
            problems.append("case 缺 id")
            continue
        if cid in seen:
            problems.append("case id 重复: %s" % cid)
        seen.add(cid)
        fx = c.get("fixture")
        if not fx:
            problems.append("%s 缺 fixture" % cid)
        elif not os.path.exists(os.path.join(ROOT, fx)):
            problems.append("%s 的 fixture 不存在: %s" % (cid, fx))
        defects = c.get("planted_defects") or []
        if not defects:
            problems.append("%s 没有埋点（空埋点无法回归）" % cid)
        for d in defects:
            if not d.get("keywords"):
                problems.append("%s/%s 没有 keywords（无法判定是否命中）"
                                % (cid, d.get("id")))
    return problems


def result_text(res):
    parts = []
    for k in ("blocking", "findings"):
        v = res.get(k)
        if isinstance(v, list):
            parts.extend(str(x) for x in v)
        elif isinstance(v, str):
            parts.append(v)
    return "\n".join(parts).lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results-dir", default=DEFAULT_RESULTS)
    ap.add_argument("--cases", default=CASES, help="cases.json 路径（用于自测/baseline 演练）")
    ap.add_argument("--set-baseline", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    cases_path = a.cases
    data = load(cases_path)
    problems = validate(data)
    base = (data.get("baseline") or {}).get("recall")

    rows = []
    total_planted = total_caught = 0
    ran = 0

    for c in data.get("cases", []):
        cid = c.get("id")
        rp = os.path.join(a.results_dir, "%s.json" % cid)
        defects = c.get("planted_defects") or []
        if not os.path.exists(rp):
            rows.append((cid, "未跑", None, 0, len(defects)))
            continue
        ran += 1
        try:
            res = load(rp)
        except Exception as e:  # noqa: BLE001
            problems.append("%s 的评审结果解析失败: %s" % (cid, e))
            rows.append((cid, "坏文件", None, 0, len(defects)))
            continue
        text = result_text(res)
        caught = 0
        missed = []
        for d in defects:
            hit = any(str(k).lower() in text for k in d.get("keywords") or [])
            if hit:
                caught += 1
            else:
                missed.append(d.get("id"))
        total_planted += len(defects)
        total_caught += caught
        recall = (caught / len(defects)) if defects else 0.0
        rows.append((cid, "已跑", recall, caught, len(defects)))
        if missed:
            rows[-1] = (cid, "已跑(漏 %d)" % len(missed), recall, caught, len(defects))

    recall_all = (total_caught / total_planted) if total_planted else None
    regression = []
    if ran and base is not None and recall_all is not None and recall_all + 1e-9 < float(base):
        regression.append("recall 下降：baseline %.3f → 现在 %.3f（评审者变差了）"
                          % (float(base), recall_all))

    if a.set_baseline and recall_all is not None:
        old = base
        data["baseline"] = {"recall": round(recall_all, 4),
                            "note": "由 check_judge.py --set-baseline 写入（%d 份评审）" % ran}
        save(cases_path, data)
        print("!! baseline 已改写：%s → %s（确认是提升，否则应回退评审 prompt）"
              % (old, data["baseline"]["recall"]))

    if a.json:
        print(json.dumps({
            "ran": ran, "planted": total_planted, "caught": total_caught,
            "recall": recall_all, "baseline": base,
            "cases": [{"id": r[0], "state": r[1], "recall": r[2]} for r in rows],
            "problems": problems, "regression": regression,
            "exit": len(problems) + len(regression),
        }, ensure_ascii=False, indent=2))
    else:
        print("== S7 评审者回归集：%d 个 case（已跑 %d）==" % (len(rows), ran))
        for cid, state, recall, caught, n in rows:
            r = "  -  " if recall is None else "%.0f%%" % (recall * 100)
            print("  %-14s %-14s %6s  埋点 %d/%d" % (cid, state, r, caught, n))
        if recall_all is None:
            print("\n总 recall：未测（还没有任何评审结果；先对 fixture 跑一轮 S7）")
        else:
            print("\n总 recall：%d/%d = %.1f%%  |  baseline %s"
                  % (total_caught, total_planted, recall_all * 100,
                     "未设" if base is None else "%.1f%%" % (float(base) * 100)))
        for p in problems:
            print("FAIL %s" % p)
        for r in regression:
            print("FAIL %s" % r)
        if not problems and not regression:
            print("—— PASS：schema 合法，recall 未低于 baseline ——")

    return len(problems) + len(regression)


if __name__ == "__main__":
    sys.exit(main())
