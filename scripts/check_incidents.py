# -*- coding: utf-8 -*-
"""事故回归集的跑分与门槛检查。

用法（在 skill 根目录执行）：
    python scripts/check_incidents.py                 # 校验 + 打表 + 与 baseline 比对
    python scripts/check_incidents.py --json          # 供机器消费
    python scripts/check_incidents.py --set-baseline  # 显式改写 baseline（只在确认提升后使用）

退出码 = 问题数（0 表示通过）。问题包括：
  - schema 错误（缺字段、枚举越界、id 重复）
  - **covered 数低于 baseline**（改了规则把已有保障改没了）
  - uncovered 数高于 baseline

规则见 `references/incident-eval.md`。设计要点：
  **covered 下降时不许"调 baseline"蒙过去**——`--set-baseline` 需要显式调用，
  且调用后会在输出里标红提示「baseline 被上调/下调」，留痕。
"""
import argparse
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PATH = os.path.join(ROOT, "evals", "incidents.json")

REQUIRED = ["id", "source", "trigger", "correct_behavior", "wrong_behavior",
            "verdict", "repro", "status"]
VERDICTS = {"auto", "semi", "human"}
STATUSES = {"covered", "partial", "uncovered"}


def load():
    with io.open(PATH, encoding="utf-8-sig") as f:
        return json.load(f)


def save(data):
    with io.open(PATH, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def validate(data):
    problems = []
    items = data.get("incidents")
    if not isinstance(items, list) or not items:
        return ["incidents 缺失或为空"], {}

    seen = set()
    tally = {"covered": 0, "partial": 0, "uncovered": 0}
    for i, it in enumerate(items):
        tag = it.get("id") or "#%d" % i
        for k in REQUIRED:
            if k not in it:
                problems.append("%s 缺字段 %s" % (tag, k))
        if it.get("id") in seen:
            problems.append("id 重复: %s" % it.get("id"))
        seen.add(it.get("id"))
        if it.get("verdict") not in VERDICTS:
            problems.append("%s verdict 非法: %r" % (tag, it.get("verdict")))
        if it.get("status") not in STATUSES:
            problems.append("%s status 非法: %r" % (tag, it.get("status")))
            continue
        tally[it["status"]] += 1
        # 只有现象、没有"该在哪一步拦住"的条目无法回归
        if not str(it.get("correct_behavior", "")).strip():
            problems.append("%s correct_behavior 为空（无法回归）" % tag)
    return problems, tally


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--set-baseline", action="store_true",
                    help="把当前统计写回 baseline（确认是提升后才用）")
    a = ap.parse_args()

    data = load()
    problems, tally = validate(data)

    base = data.get("baseline") or {}
    base_cov = int(base.get("covered", 0))
    base_unc = int(base.get("uncovered", 0))

    regression = []
    if tally:
        if tally["covered"] < base_cov:
            regression.append("covered 下降：baseline %d → 现在 %d（有保障被改没了）"
                              % (base_cov, tally["covered"]))
        if tally["uncovered"] > base_unc:
            regression.append("uncovered 上升：baseline %d → 现在 %d"
                              % (base_unc, tally["uncovered"]))

    if a.set_baseline and tally:
        old = dict(base)
        data["baseline"] = {"covered": tally["covered"],
                            "partial": tally["partial"],
                            "uncovered": tally["uncovered"]}
        save(data)
        print("!! baseline 已改写：%s → %s（确认是提升，否则应回退改动）"
              % (old, data["baseline"]))

    auto = sum(1 for it in data.get("incidents", []) if it.get("verdict") == "auto")

    if a.json:
        print(json.dumps({"tally": tally, "baseline": base, "auto": auto,
                          "problems": problems, "regression": regression,
                          "exit": len(problems) + len(regression)},
                         ensure_ascii=False, indent=2))
    else:
        print("== 事故回归集：%d 条（auto %d / semi %d / human %d）=="
              % (len(data.get("incidents", [])), auto,
                 sum(1 for it in data["incidents"] if it["verdict"] == "semi"),
                 sum(1 for it in data["incidents"] if it["verdict"] == "human")))
        for it in data["incidents"]:
            print("  %-9s %-9s %-5s %s" % (it["id"], it["status"], it["verdict"],
                                           it["source"][:46]))
        if tally:
            print("\n统计：covered %d / partial %d / uncovered %d  |  baseline covered %d"
                  % (tally["covered"], tally["partial"], tally["uncovered"], base_cov))
        for p in problems:
            print("FAIL %s" % p)
        for r in regression:
            print("FAIL %s" % r)
        if not problems and not regression:
            print("—— PASS：schema 合法，covered 未下降 ——")

    return len(problems) + len(regression)


if __name__ == "__main__":
    sys.exit(main())
