# -*- coding: utf-8 -*-
"""生成 check_paper.py 的验收样本：ledger.json / sample.txt / bad.docx。

用法（在 skill 根目录执行，因为台账里的相对路径以此为基准）：
    python evals/fixtures/make_fixtures.py

为什么用脚本生成而不是直接手写：
  - ledger.json 里的 sha256_16 必须与 sample.txt 真实一致，否则冻结校验测不出来；
  - docx 是二进制，手写不可维护，需要时重生成即可。
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

SAMPLE = "样本文件：用来验证 sha256_16 冻结校验。\n改动这个文件应当让 check_paper.py 报 SAMPLE_NOT_FROZEN。\n"


def main():
    # 1) sample.txt + 它的 sha256_16
    sp = os.path.join(HERE, "sample.txt")
    with open(sp, "w", encoding="utf-8", newline="\n") as f:
        f.write(SAMPLE)
    h = hashlib.sha256(SAMPLE.encode("utf-8")).hexdigest()[:16]

    # 2) ledger.json（与 good.md 的结果段一一对应）
    ledger = {
        "meta": {"model_id": "resnet18", "temperature": 0, "seed": 20260101},
        "configs": {
            "baseline": {"accuracy": 0.872, "accuracy_sd": 0.015, "n": 6},
            "ours": {"accuracy": 0.913, "accuracy_sd": 0.012, "n": 6},
        },
        "analysis": {"delta_pp": 4.1, "p_value": 0.003},
        "ablation": {"w_o_adapter": {"accuracy": 0.905, "n": 6}},
        "attack": {
            "eps_8_255": {"accuracy": 0.788, "n": 6},
            "eps_16_255": {"accuracy": 0.694, "n": 6},
        },
        "samples": [{"path": "evals/fixtures/sample.txt", "sha256_16": h}],
    }
    lp = os.path.join(HERE, "ledger.json")
    with open(lp, "w", encoding="utf-8") as f:
        json.dump(ledger, f, ensure_ascii=False, indent=2)
    print("wrote", lp, "| sample sha256_16 =", h)

    # 3) bad.docx（由 bad.md 逐行转段落，用来验证 docx 通道）
    try:
        import docx
    except ImportError:
        print("python-docx 未安装，跳过 bad.docx（pip install python-docx）")
        return
    src = os.path.join(HERE, "bad.md")
    with open(src, encoding="utf-8") as f:
        lines = f.read().splitlines()
    d = docx.Document()
    for t in lines:
        if not t.strip():
            continue
        d.add_paragraph(t.lstrip("# ").strip())
    dp = os.path.join(HERE, "bad.docx")
    d.save(dp)
    print("wrote", dp)


if __name__ == "__main__":
    main()
