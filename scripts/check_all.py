# -*- coding: utf-8 -*-
"""一条命令跑完全部门禁。改完本 skill 的规则文件后，提交前跑这个。

用法（在 skill 根目录执行）：
    python scripts/check_all.py

包含四步，任一步失败则整体失败（退出码 = 失败步数）：
  1. check_incidents.py  —— 事故回归集：covered 不得低于 baseline
  2. check_judge.py      —— S7 评审者 recall 不得低于 baseline
  3. check_paper.py      —— 机械对账在 GOOD 臂应 FAIL=0、BAD 臂应 FAIL>0（防门禁失效）
  4. workflow.mjs 若能找到校验器则编译校验（找不到就跳过，不算失败）

**为什么不用 git pre-commit hook**：本机（Windows + git 2.50）实测**环境根本不执行 hook**——
新建临时仓库加 `post-commit` 探针也不触发，`.git/hooks/pre-commit` 权限、路径、core.hooksPath 均已排除。
所以门禁只能靠这条命令手动跑，不能指望钩子。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = sys.executable or "python"


def run(label, args, expect_ok=True):
    print("\n" + "=" * 60)
    print("[%s] %s" % (label, " ".join(args)))
    print("=" * 60)
    p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    print(out.strip()[-1500:] if len(out) > 1500 else out.strip())
    ok = (p.returncode == 0) if expect_ok else (p.returncode != 0)
    print("--> %s（exit %d）" % ("通过" if ok else "失败", p.returncode))
    return ok


def main():
    results = []

    results.append(run("1/4 事故回归集",
                       [PY, os.path.join("scripts", "check_incidents.py")]))
    results.append(run("2/4 评审者 recall",
                       [PY, os.path.join("scripts", "check_judge.py")]))

    # GOOD 臂必须 0；BAD 臂必须有 FAIL（否则说明门禁被改坏了）
    good = run("3a/4 对账·GOOD 臂（期望通过）",
               [PY, os.path.join("scripts", "check_paper.py"),
                os.path.join("evals", "fixtures", "good.md"),
                "--ledger", os.path.join("evals", "fixtures", "ledger.json")])
    bad = run("3b/4 对账·BAD 臂（期望拦下）",
              [PY, os.path.join("scripts", "check_paper.py"),
               os.path.join("evals", "fixtures", "bad.md"),
               "--ledger", os.path.join("evals", "fixtures", "ledger.json")],
              expect_ok=False)
    results.append(good)
    results.append(bad)

    # workflow 校验：校验器不在就跳过（不算失败）
    validator = os.environ.get("DSH_WORKFLOW_VALIDATOR") or os.path.expanduser(
        "~/dsh-diag/validate-workflow.mjs")
    if os.path.exists(validator):
        print("\n" + "=" * 60)
        print("[4/4 workflow 编译与 schema 校验]")
        print("=" * 60)
        p = subprocess.run(["node", validator, os.path.join(ROOT, "workflow.mjs")],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = (p.stdout or "") + (p.stderr or "")
        print(out.strip()[-800:])
        ok = "ALL SCHEMAS VALID" in out or p.returncode == 0
        print("--> %s" % ("通过" if ok else "失败"))
        results.append(ok)
    else:
        print("\n[4/4] 跳过：未找到 workflow 校验器（设 DSH_WORKFLOW_VALIDATOR 指定路径）")

    failed = results.count(False)
    print("\n" + "=" * 60)
    print("总结：%d/%d 步通过%s" % (len(results) - failed, len(results),
                                 "" if failed == 0 else "，%d 步失败" % failed))
    print("=" * 60)
    return failed


if __name__ == "__main__":
    sys.exit(main())
