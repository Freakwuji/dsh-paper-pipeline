# 参考资料 / References

> 本仓库的规则不是凭空设计的：它们来自一次真实跑批的复盘，并与下列公开工作对照。
> **本文件只收"影响过设计决策"的材料**——真实实验数据（样本、统计结果）不在仓库内。
>
> This file lists only the materials that **actually shaped a design decision**. Raw experiment
> data (samples, statistics) is deliberately not published here.

---

## 1. 缘起 / Origin

**触发这份 skill 的那份「AI 自动写论文」流水线 prompt**

- 来源：知乎回答（2026-11），首次公开流传的 25 阶段「MEGA_PROMPT」配置
- 链接：<https://www.zhihu.com/question/2023500005038724243/answer/2023703161425143031>
- 我们从中保留了什么：**阶段化 + 门控 + 反伪造红线**的思路
- 我们改掉了什么：25 阶段压到 8 阶段；文献从"让模型生成候选"改为**只走 API**；质量门从 1–10 自评分改为**二值检查清单**；循环加硬终止（≤3 轮）

**DeepSeek Harness（dsh）**——本 skill 的运行宿主

- <https://github.com/deepseek-ai/deepseek-harness>

---

## 2. 学术文献 / Papers

| # | 工作 | 一句话结论 | 对本仓库的影响 |
|---|---|---|---|
| 1 | **The AI Scientist-v2** (arXiv 2504.08066) | agentic tree search + 独立 experiment manager + VLM 图表回路；一篇全 AI 生成稿超过 ICLR workshop 人类平均接收线 | S3 要求「每个核心假设 ≥2 条分支 + 剪枝标准」；S6 加图表回路。**没搬**完整树搜索（成本不匹配） |
| 2 | **ResearchClawBench** (arXiv 2606.07591) | 40 任务 / 10 学科，隐藏目标论文 + 专家 rubric；最强自主 agent 均分 **21.5**，前沿均值 26.5；失败集中在三类 | S7 评审强制按 `protocol_mismatch` / `evidence_mismatch` / `missing_scientific_core` 归档；并给出「用重现已发表论文自测」的方法 |
| 3 | **Do LLM-Generated Skills Make Better AI Data Scientists?** (arXiv 2607.07504) | 56 任务 × 9 模型 × 3 provider（7,560 次运行）：**完整技能相对只给任务无显著提升**（p ≥ 0.396）；token 匹配对照显示技能效果 ≈ 无关但格式相同的文本 | 直接导致本仓库加入「自证方式」与 `README` 里的**诚实声明**：本流程尚未做过对照验证 |
| 4 | **The AI Scientist v1** (arXiv 2408.06292) | v2 的前身，依赖人工编写代码模板 | 提醒：**目录契约是脚手架，不是内容**，必须按领域改写 |
| 5 | **AutoResearchBench** (arXiv 2604.25256) | 面向复杂科学文献发现能力的 agent 评测 | 佐证「检索能力本身需要被评测」，对应 §搜索优先 |
| 6 | **Autonomous Science Bench** (arXiv 2610.18449) | 端到端自主科学发现评测 | 同上，用于校准"别高估 agent 能力"的预期 |

### BibTeX

```bibtex
@misc{yamada2025aiscientistv2,
  title  = {The AI Scientist-v2: Workshop-Level Automated Scientific Discovery via Agentic Tree Search},
  author = {Yamada, Yutaro and Lange, Robert Tjarko and Lu, Cong and Hu, Shengran and Lu, Chris and Foerster, Jakob and Clune, Jeff and Ha, David},
  year   = {2025},
  eprint = {2504.08066},
  archivePrefix = {arXiv},
  primaryClass  = {cs.AI},
  doi    = {10.48550/arXiv.2504.08066}
}

@misc{xu2026researchclawbench,
  title  = {ResearchClawBench: A Benchmark for End-to-End Autonomous Scientific Research},
  author = {Xu, Wanghan and Li, Shuo and Ye, Tianlin and others},
  year   = {2026},
  eprint = {2606.07591},
  archivePrefix = {arXiv},
  primaryClass  = {cs.LG},
  doi    = {10.48550/arXiv.2606.07591}
}

@misc{huang2026skills,
  title  = {Do LLM-Generated Skills Make Better AI Data Scientists? A Component Ablation Across Data-Science Workflows},
  author = {Huang, Wei-Jung},
  year   = {2026},
  eprint = {2607.07504},
  archivePrefix = {arXiv},
  primaryClass  = {cs.AI},
  doi    = {10.48550/arXiv.2607.07504},
  note   = {KDD 2026 Workshop on AI Data Scientist}
}

@misc{lu2024aiscientist,
  title  = {The AI Scientist: Towards Fully Automated Open-Ended Scientific Discovery},
  author = {Lu, Chris and Lu, Cong and Lange, Robert Tjarko and others},
  year   = {2024},
  eprint = {2408.06292},
  archivePrefix = {arXiv},
  doi    = {10.48550/arXiv.2408.06292}
}
```

---

## 3. 方法论来源 / Where the rules come from

本仓库 15 条硬约束**不是从文献抄的**，而是从一次真实跑批的复盘里提炼的（2.9 小时 / 555 次工具调用 / 52 次搜索 / 39 个子 agent）。代表性教训：

| 规则 | 触发它的真实事故 |
|---|---|
| 统计口径（#3） | Cohen's d 分母混用 → 全部效应量虚高 1.225 倍 |
| 措辞纪律（#4） | p=0.05 被写成「显著」 |
| 预注册分表（#5） | 事后分析被说成预注册 |
| 全表强制（#6） | 漏报对结论不利的那一行 → 被判"口径选择性" |
| 证据一致性（#2） | 论文声称的 trial 数 ≠ 日志实际次数 |
| 删除前对账（#11） | 三份正文被误删，靠快照恢复 |
| 并发上限（#12） | 并发 8 触发 `subagent limit reached` |
| 指标口径审计（#15） | 引号只数 `“`，10/51 样本被算成"零对白" |

> 具体数字与样本不在本仓库（未发表、且含个人语料）。需要复算时按项目内的 `PROGRESS.md` 与 `results/stats_*.json`。

---

## 4. 相关工具与生态 / Ecosystem

| 对象 | 关系 |
|---|---|
| DeepSeek Harness（dsh） | 运行宿主；`workflow`、`subagent`、`ask_user_question` 均由它提供 |
| `dsh-free-search` | 提供 `web_search` / `multi_search` / `research` 等检索通道（引擎可用性见 `references/search-playbook.md`） |
| `dsh-agent-preset` | 决定会话挂载哪些插件——这也是"按会话精简工具"的唯一机制 |
| `context-discipline`（同作者 skill） | 上下文预算纪律：隔离优于删除、锚点回执、委派阈值 |

---

## 5. 没有收录的东西 / Deliberately excluded

- **真实实验样本与统计结果**（个人语料、未发表）
- **会话日志**（含个人内容）
- **任何凭据或私密路径**

如果你要验证本流程，请按 `README` 的 §自证方式 在**你自己**的数据上跑 A/B/C 三臂。
