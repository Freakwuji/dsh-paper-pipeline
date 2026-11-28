# DSH Paper Pipeline

> **English** | [中文](README.zh.md)
>
> Version 2.2 · updated 2026-11-28 · a skill bundle for [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) (dsh)
>
> Development references — origin, papers, BibTeX, and the real incidents behind each rule: [REFERENCES.md](REFERENCES.md)
>
> An academic-paper workflow for **experiments that actually run**: 8 stages + 1 knowledge round,
> 3 human gates, 2 automatic gates, 15 hard constraints, and an executable `workflow` orchestration script.

---

## 1. What it is / what it is not

**It is**: a constraint system — it makes sure the experiments really ran, every number traces back to logs, and the report does not overclaim.

**It is not**: an automatic paper machine. It cannot produce insight for you, and it cannot promise acceptance.

Three core judgements are written at the top of the skill:

1. **Novelty, not formatting, is what gets a paper accepted.** This workflow only guarantees the necessary conditions (real data, complete ablations, tuned baselines, traceable evidence). Satisfying all of them still does not mean acceptance.
2. **Only checking can be automated, not insight.** Hypotheses, trade-offs and novelty calls must stay human.
3. **Running every stage in one go is a token black hole.** Work in segments, and let a human look between them.

---

## 2. Overall structure

```
                    ┌─────────── human gate G1 ───────────┐
                    │                                     │
  S1 Define ─▶ S2 Literature ─▶ S3 Design ─▶ S4 Code+Run ─▶ S5 Analysis
    │              │               │             │               │
    │              │               │             │               ▼
    │              │               │             │        ┌─ Cost gate ─┐
    │              │               │             │        │  re-plan    │
    │              │               │             │        └──────┬──────┘
    │              │               │             │               ▼
    │              │               │             │       S6 Writing ─▶ S7 Review ─▶ S8 Reconcile
    │              │               │             │                                       │
    └─ Pivot gate ◀───────────────┴─────────────┘                        human gate G3 ─┘

  ↑ A new branch with no causal link to the current experiments → pass the pivot gate first
```

Three subsystems run across every stage:

- **Search-First** — look it up instead of trusting memory
- **Stats & Reporting** — how numbers are computed, how claims are phrased
- **Cost Gate** — when you must stop and rethink

---

## 3. The eight stages

| # | Stage | Artifacts | Gate | Key check |
|---|---|---|---|---|
| S1 | Define | `plans/01-topic.md`, `docs/scan.md` | — | Falsifiable question; direction already searched |
| S2 | Literature | `docs/literature.json`, `docs/gaps.md` | **G1** | All from APIs, resolvable ids, ≥30 papers |
| S3 | Design | `plans/03-experiments.md` | **G2** | Hypothesis → matrix → ablations → budget, one-to-one |
| S4 | Code + run | `code/`, `results/`, `results/logs/` | — | Pilot estimate, real convergence criteria, no fabrication |
| S5 | Analysis | `docs/analysis.md`, `docs/tables.md` | — | Only real numbers; every condition listed |
| S6 | Writing | `paper/mypaper/`, `docs/report.md` | — | Every claim has matching evidence |
| S7 | Review | `docs/review.md` | — | **Fresh-context** review, not self-review |
| S8 | Reconcile | `docs/evidence-check.md` | **G3** | Delivered only after item-by-item reconciliation |

**What a gate means**: at G1/G2/G3 you stop and ask a human. You do not proceed on your own.

---

## 4. Two automatic gates

### Pivot gate (check before building from scratch)

**Trigger**: the results point to a branch with **no causal link** to the current experiments (new task, new dataset, new module, new metric, or a new evaluation setup).

**Action**: stop, do not write code, answer three questions — ① has anyone done this ② is there an existing library / benchmark / evaluation protocol ③ is there a simpler path to the same scientific goal.

**Output**: `docs/pivot-scan.md`, one candidate per line (approach / source URL / maturity / adoption cost / verdict).

**Rule**: borrow or adapt by default; to build, write down *why the existing option fails* and get a human nod. "Searching found nothing" is not permission to build — try at least three keyword sets first.

### Cost gate (when you must stop and rethink)

**Premise**: the model has no cost awareness, so gates must be triggered by **numbers**.

**Budget in the file**: `PROGRESS.md` starts with time / tokens / money / rounds plus what has been used; read it at the start of every stage.

**Six thresholds**: pilot extrapolation > 2× budget / used > 50% with no improvement / REFINE gain < 1% / one run > 3× estimate / same error three times / token-guard reports `limited`.

**Action**: four questions (does the hypothesis still hold; is there counter-evidence; is the cost from the method or from a wasteful implementation; three options) plus a rollback map (S1 change topic / S3 change design / S4 change implementation / S5 → pivot gate).

---

## 4.5 Knowledge round (K round, zero generation)

**Purpose**: when you hit "I am not sure this is true", fill the knowledge gap **before** designing experiments — instead of running a whole study on a wrong premise.

**Trigger**: unfamiliar field or genre · designing a metric but unable to justify it · results disagree with expectations and the premise is suspect · a "common sense" judgement is needed.

**How**:

1. First list **what you do not know** — do not pretend
2. **Prefer primary sources**: author statements / interviews, field standards, textbooks, original papers over secondary write-ups
3. Write `docs/<topic>-basis.md`, with a source for every conclusion
4. **Allow it to overturn existing design** — if it does, roll back to S3 and record a correction
5. Produce **hypotheses that can be disproved by data**, not settled facts

**Hard requirement**: the K round produces no experiment samples (zero generation). It is cheap with a high payoff, and it is the step most easily skipped as "no progress".

> Real case: a project ran five rounds using an "AI-word list" as its style marker; the K round found in primary sources that those words are **essay-register markers** and do not apply to narrative prose — the AI samples fired *less* than the human author himself.

---

## 5. The fifteen hard constraints (violating any means stop)

1. **No fabrication (code level)** — no `random.uniform`-style fake results; real algorithms and real convergence criteria; trace NaN/Inf to its cause instead of hiding it behind `try/except`
2. **Evidence consistency + sample freezing** — every number, trial count and claimed test must be found exactly in `results/`; a mismatch is `CRITICAL_FABRICATION` and rolls back to S4. Freeze each sample with `sha256_16 + mtime`, and **never dispatch several subagents to the same path** — late finishers overwrite samples already in the statistics. **Numbers in the report must be rendered by scripts from the stats files, never typed by hand.**
3. **Statistical convention + sample size** — declare the effect-size denominator (sample or population SD), n or n−1, one- or two-sided. **n=3 is exploration only; a conclusion needs n≥6.** Multiple comparisons must be corrected (e.g. α=0.0125 for four hypotheses). Any "conclusion" without a sample-size floor is downgraded to "observation".
4. **Wording discipline** — never write "significant" without a test
5. **Pre-registration separation** — only comparisons fixed at design time count as pre-registered; everything else is marked `exploratory`
6. **Full table mandatory** — every combination of condition × scene must be listed; reporting only favourable rows is forbidden
7. **Ablation mandatory** — any component claimed to be effective must show the comparison with it removed; no ablation table, no entry to S6
8. **Equivalent baseline tuning** — baselines get as much tuning effort as the proposed method; prefer official implementations
9. **Resource guard** — pilot estimate first; drop seeds to 3–5 when conditions exceed 100; stop at 80% of budget and save. Over budget, the first response is to search for an alternative path, not to cut conditions until it runs.
10. **Termination on two conditions** — REFINE/PIVOT ≤ 3 rounds **and** no cost threshold triggered; neither replaces the other
11. **Reconcile before deleting** — before any batch delete, compare against the sample list in `results.json` and confirm a snapshot exists
12. **Concurrency ≤ 5** — more than 5 workflow/subagent runs at once triggers `subagent limit reached`
13. **Gates must leave a trace** — every gate writes a line in `PROGRESS.md`: who approved, when, what. **An untraced gate was not passed.**
14. **Subagent receipt self-check** — a subagent that writes files must report "file exists + ends complete"
15. **Metric-definition audit** — before counting any character or structure, sample the real data for variant spellings (quotes may be `“”「『` or ASCII `"`)

---

## 6. Orchestration: workflow segments

`workflow.mjs` is executed by the DSH `workflow` tool; `args.segment` selects the stage:

| segment | What it does | Returns |
|---|---|---|
| `define` | Three-way search + SMART goal + falsifiable sub-questions | question / hypotheses / scope / success criteria |
| `literature` | Core and adjacent searches in parallel, dedupe, then gap analysis | papers + clusters + gaps |
| `design` | Check benchmarks and SOTA first, then matrix / ablations / budget | experiments / baselines / kill criteria |
| `pivot` | Check-before-building scan for a new direction | borrow/adapt/build + candidate list |
| `analysis` | Analysis + evidence reconciliation + budget reconciliation + stats convention | metrics / reconciliation / `budget_signal` |
| `recheck` | Post-mortem after the cost gate fires | continue/shrink/switch + rollback target |
| `review` | Fresh-context review (including stats discipline and material validity) | verdict / must-fix / fabrication flags |
| `writing` | Outline + per-section word budget | Figure 1 message / section plan |

**Two engineering limits**:

1. A workflow **cannot pause mid-run for human approval** — gates are implemented as separate invocations, not as an in-script wait
2. The script has **no network or filesystem** — retrieval and persistence are done by subagents; the script only orchestrates and validates structure

---

## 7. File contract

```
<project>/
├── PROGRESS.md          # stage table + budget + correction log (the most valuable asset)
├── plans/               # plan written before each stage runs
│   ├── 01-topic.md
│   └── 03-experiments.md
├── docs/                # search, analysis, report, review, reconciliation
│   ├── scan.md  literature.json  gaps.md
│   ├── analysis.md  tables.md  report.md
│   ├── review.md  evidence-check.md
│   └── pivot-scan.md
├── code/                # experiment and statistics scripts
├── data/
├── results/             # results.json / logs/ / samples/ / meta.json
└── paper/               # LaTeX template and manuscript
```

**Snapshot habit**: before any large change, keep `docs_snapshot_vN/` and `results_snapshot_vN/`. This has already saved a project (three manuscripts restored from a snapshot after being deleted by mistake).

---

## 8. The three subsystems (loaded on demand)

| File | Contents |
|---|---|
| `references/search-playbook.md` | Where search pays off (10 positions), pivot-gate details, engine availability |
| `references/stats-reporting.md` | Statistical convention, wording, pre-registration, full tables, material validity, reproducible meta, deletion discipline, sample size, sample freezing, metric audit |
| `references/cost-gate.md` | Budget template, thresholds, four questions + three options, rollback map, wiring to token-guard |

---

## 9. Token design: progressive loading

`SKILL.md` is about **12 KB** (read on every invocation). Detail lives in `references/`, read **only when needed**:

| When | Read |
|---|---|
| Searching / opening a new direction | `references/search-playbook.md` |
| Doing statistics / writing results | `references/stats-reporting.md` |
| Over budget / rate limited | `references/cost-gate.md` |

When it grows again, move more into `references/` and keep the main file as an index.

---

## 10. Where these rules come from

They were not designed; they were **stepped on**.

A real run (2.9 hours, 555 tool calls, 52 searches, 39 subagents) left dozens of correction records, each one a real mistake:

- Cohen's d used the wrong denominator → every effect size inflated by 1.225×
- p=0.05 written up as "significant"
- post-hoc analysis presented as pre-registered
- the row that contradicted the conclusion was omitted → judged "selective reporting"
- a "dialogue anchor" with zero dialogue → the combat-side conclusion was voided
- three manuscripts deleted by mistake, restored from a snapshot
- concurrency of 8 triggered `subagent limit reached`
- model id / temperature / seed not recorded → samples not reproducible

**That correction log is now a regression suite**: every time you change the process, walk it once and ask "can this pit be stepped in again?"

---

## 11. Relation to the DSH ecosystem

- **Form**: a pure Skill (`~/.dsh/skills/paper-pipeline/`), hot-loaded, effective from the next turn
- **Why not a plugin**: the constraints are soft; a plugin could enforce them in code, but it needs packaging, a patch and a restart — the payoff does not match this stage
- **Upgrade path**: if a rule is written but not followed, consider a host plugin that enforces `paper_gate` (evidence reconciliation) in code

---

## 12. Read this first: how to verify this workflow (and related work)

**This workflow has not been validated in a controlled comparison.** The warning from related work is blunt: a skill ablation across 56 tasks × 9 model configurations × 3 providers (7,560 runs) found that **full generated skills gave no significant improvement over prompting with the task alone** (p ≥ 0.396; 1.2 pp spread across all variants), and a **token-matched control showed that skill effects are comparable to skill-formatted content that is irrelevant to the task**.

So do not assume it helps. To check, use this minimal design:

| Arm | Content |
|---|---|
| A | Task description only |
| B | Task + this skill |
| **C** | Task + **equal-length, irrelevant** skill text (placebo control) |

**Count, don't feel**: fabrications caught, evidence mismatches found, conventions corrected, rework rounds.

**Cheapest real test**: take a paper with public data and code → strip its conclusions → run the pipeline → see whether it recovers the same conclusions.

### Related work

- **AI Scientist-v2** ([arXiv 2504.08066](https://arxiv.org/abs/2504.08066)): agentic tree search with a dedicated experiment manager and a VLM feedback loop for figures; one fully AI-generated manuscript exceeded the average human acceptance threshold at an ICLR workshop. → we borrowed only the idea of multiple branches plus pruning, not the full tree search.
- **ResearchClawBench** ([arXiv 2606.07591](https://arxiv.org/abs/2606.07591)): 40 tasks across 10 domains, hidden target papers and expert rubrics; the strongest autonomous agent averages **21.5** and the frontier mean is 26.5. Failures concentrate in three classes, used directly as the S7 classification: `protocol_mismatch` / `evidence_mismatch` / `missing_scientific_core`.
- **Skill ablation** ([arXiv 2607.07504](https://arxiv.org/abs/2607.07504)): see above — a general caution against assuming that writing a skill makes an agent better.

---

## 13. Known limitations

1. **The constraints are soft** — the model may not follow them; gates rely on a human watching
2. **It cannot guarantee novelty** — only that nothing is fabricated, overclaimed or broken
3. **Heavy experiments cannot run** — DSH's sandbox has a compute ceiling
4. **The cost gate depends on a human writing a budget** — no budget, no gate

---

## 14. License

Apache-2.0
