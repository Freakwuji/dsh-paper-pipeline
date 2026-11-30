// paper-pipeline · workflow 编排模板
// 用法：把本文件内容作为 DSH `workflow` 工具的 script 传入，args 至少给 { topic, venue, segment }。
//   segment ∈ define | literature | design | analysis | review | writing
// 每个 segment 是一次独立调用 —— 因为 workflow 无法中途暂停等人工审批，
// 三道门控（G1 文献 / G2 实验设计 / G3 交付）靠"分段调用 + 段间问用户"实现。
//
// 约定：脚本内没有网络与文件系统，检索和落盘都交给子 agent；脚本只负责编排与结构化返回。

const topic = args.topic
const venue = args.venue || 'NeurIPS'
const segment = args.segment || 'define'
const root = args.root || '.'
if (!topic) throw new Error('args.topic is required')

const SHARED = `研究主题：${topic}
目标会议：${venue}
项目根目录：${root}
落盘约定：plans/ code/ data/ docs/ results/ paper/<venue>/ paper/mypaper/ PROGRESS.md
硬规则：所有数字必须来自真实运行；不许用随机数伪造结果；文献必须来自真实 API。
统计纪律：效应量分母（样本 SD）/自由度（n 或 n−1）/单侧或双侧必须声明；无检验不许写"显著"；
口径×场景必须全列，不许只挑对结论有利的行；预注册与事后分析分表。
搜索优先：任何"有没有人做过 / 现在主流怎么做 / 这个库怎么用"的判断，必须先联网检索
（web_search / advanced_search / multi_search / research / domain_search:openalex|crossref|s2），
把结论与来源 URL 落盘后再下结论；不许凭记忆断言"这个方向没人做过"。`

phase(`segment: ${segment}`)
log(`topic=${topic} venue=${venue}`)

// ---------------------------------------------------------------- S1 定义
if (segment === 'define') {
  const out = await agent(`${SHARED}

你是研究策略师。请完成 S1 定义：
1. 【先搜，别猜】动手前至少做三种检索：
   a) domain_search(openalex) 查该方向最近 3 年的论文，确认不是已被做烂或已被人做完的题
   b) web_search / advanced_search 查工程界/社区的现状（有没有现成实现、常用基准、踩过的坑）
   c) 若涉及具体库或工具，查官方文档与 issue，别猜 API
   把每次检索的结论 + 来源 URL 写进 docs/scan.md，再进入下一步
2. 基于检索结果，把题目收敛成一个 SMART 目标 + 至少 4 个可证伪子问题
3. 明确范围（做什么 / 不做什么）
4. 列出交付物与成功判据
5. 若检索显示该方向已被充分覆盖，明确说出来并给出差异化角度，不要硬做

返回严格 JSON。`, {
    label: 'S1 定义',
    schema: {
      type: 'object',
      required: ['research_question', 'hypotheses', 'scope', 'success_criteria'],
      additionalProperties: false,
      properties: {
        research_question: { type: 'string' },
        hypotheses: {
          type: 'array',
          items: {
            type: 'object',
            required: ['statement', 'falsifiable_by'],
            additionalProperties: false,
            properties: {
              statement: { type: 'string' },
              falsifiable_by: { type: 'string' },
            },
          },
        },
        scope: {
          type: 'object',
          required: ['in_scope', 'out_of_scope'],
          additionalProperties: false,
          properties: {
            in_scope: { type: 'array', items: { type: 'string' } },
            out_of_scope: { type: 'array', items: { type: 'string' } },
          },
        },
        success_criteria: { type: 'array', items: { type: 'string' } },
        keywords: { type: 'array', items: { type: 'string' } },
      },
    },
  })
  log('S1 完成 —— 请把结果写入 plans/01-topic.md，然后人工确认再进 literature')
  return out
}

// ---------------------------------------------------------------- S2 文献（门控 G1）
if (segment === 'literature') {
  // 两个独立检索方向并行，最后合并去重 —— 候选池全部来自 API，绝不让模型"生成"
  const [core, adjacent] = await parallel([
    () => agent(`${SHARED}

你是文献挖掘助手。用 domain_search 的 openalex / s2 / arxiv 引擎检索主题「${topic}」的核心工作：
- 至少 20 篇，按相关性排序
- 每条必须带可解析的 DOI 或 arXiv id；解析不到的不要写进来
- 记录：标题、年份、来源、id、一句话核心贡献
- **每轮检索结束先在回答里报一行状态**：Status: found=<本轮命中> | resolvable_id=<其中带可解析 id> | query=<关键词>；把最后一轮的状态填进 status 字段
- 达不到 20 篇、或 id 不可解析时，换一个关键词角度再来一轮（最多 3 轮）；仍未达标就在 status 里写清"查过、无果"的角度

只返回真实检索到的结果。`, {
      label: 'S2 核心文献',
      schema: {
        type: 'object',
        required: ['papers'],
        additionalProperties: false,
        properties: {
          status: { type: 'string' },
          papers: {
            type: 'array',
            items: {
              type: 'object',
              required: ['title', 'year', 'source', 'id', 'contribution'],
              additionalProperties: false,
              properties: {
                title: { type: 'string' },
                year: { type: 'number' },
                source: { type: 'string' },
                id: { type: 'string' },
                contribution: { type: 'string' },
              },
            },
          },
        },
      },
    }),
    () => agent(`${SHARED}

你是文献挖掘助手。用 domain_search 检索与主题「${topic}」相邻的方法/基准方向：
- 至少 10 篇：相关工作的方法、常用 benchmark、数据集
- 每条带 DOI / arXiv id
- 报一行状态：Status: found=<命中> | resolvable_id=<带 id> | query=<关键词>
只返回真实检索结果。`, {
      label: 'S2 相邻文献',
      schema: {
        type: 'object',
        required: ['papers'],
        additionalProperties: false,
        properties: {
          status: { type: 'string' },
          papers: {
            type: 'array',
            items: {
              type: 'object',
              required: ['title', 'year', 'source', 'id'],
              additionalProperties: false,
              properties: {
                title: { type: 'string' },
                year: { type: 'number' },
                source: { type: 'string' },
                id: { type: 'string' },
                contribution: { type: 'string' },
              },
            },
          },
        },
      },
    }),
  ])

  const seen = new Set()
  const papers = []
  for (const row of [core, adjacent].filter(Boolean)) {
    for (const p of row.papers || []) {
      const key = String(p.id || p.title).toLowerCase().trim()
      if (seen.has(key)) continue
      seen.add(key)
      papers.push(p)
    }
  }
  log(`合并去重后 ${papers.length} 篇`)

  const gaps = await agent(`${SHARED}

以下是已检索到的文献列表（JSON）：
${JSON.stringify(papers).slice(0, 40000)}

请做聚类与空白分析：按 3-5 个主题聚类，指出每簇的局限，最后给出 2-4 个可攻击的研究空白（每条要指向具体文献）。
不要编造列表里没有的论文。`, {
    label: 'S2 空白分析',
    schema: {
      type: 'object',
      required: ['clusters', 'gaps'],
      additionalProperties: false,
      properties: {
        clusters: {
          type: 'array',
          items: {
            type: 'object',
            required: ['name', 'paper_ids', 'limitation'],
            additionalProperties: false,
            properties: {
              name: { type: 'string' },
              paper_ids: { type: 'array', items: { type: 'string' } },
              limitation: { type: 'string' },
            },
          },
        },
        gaps: {
          type: 'array',
          items: {
            type: 'object',
            required: ['gap', 'attacks', 'why_unsolved'],
            additionalProperties: false,
            properties: {
              gap: { type: 'string' },
              attacks: { type: 'array', items: { type: 'string' } },
              why_unsolved: { type: 'string' },
            },
          },
        },
      },
    },
  })

  // 状态行：让模型/人一眼看出"够不够、还缺什么"，而不是固定跑 N 轮（照 paper-qa 的 make_status）
  const withId = papers.filter((p) => p && typeof p.id === 'string' && p.id.trim()).length
  const status = `Status: total=${papers.length} | with_id=${withId} | target=30 | action=${papers.length < 30 || withId < papers.length ? 'continue-search-and-fix-ids' : 'proceed-to-gaps'}`
  log(status)

  return { status, paper_count: papers.length, below_threshold: papers.length < 30, papers, gaps }
}

// ---------------------------------------------------------------- S3 实验设计（门控 G2）
if (segment === 'design') {
  const out = await agent(`${SHARED}

基于下面的研究空白设计实验方案：
${(args.gaps || '').toString().slice(0, 20000)}

要求：
0. 【先搜】检索该方向的常用基准/数据集/评测协议与当前 SOTA 数值——不许自造基准，也不许拿过时基线；
   查到的来源 URL 记进 plans/03-experiments.md
1. 每个假设对应至少一个可判定的实验；每个"声称有效的组件"必须有一行消融
1b. **每个核心假设至少给 2 条实验分支**，每条分支写明「什么结果就剪掉它」（prune_if）。单一线性计划一旦走死就没有退路——分支是树搜索的轻量替代
2. 基线要标出调参计划（投入不得低于本方法）
3. 给出 seed 次数与条件数；条件 >100 时把 seed 降到 3-5
4. 给出 pilot 方案（先跑 1 组估时）与总预算估计
5. 指出哪些实验失败会让整个假设倒掉（kill criteria）`, {
    label: 'S3 实验设计',
    schema: {
      type: 'object',
      required: ['experiments', 'baselines', 'kill_criteria', 'branches'],
      additionalProperties: false,
      properties: {
        experiments: {
          type: 'array',
          items: {
            type: 'object',
            required: ['name', 'tests_hypothesis', 'conditions', 'seeds', 'metric'],
            additionalProperties: false,
            properties: {
              name: { type: 'string' },
              tests_hypothesis: { type: 'string' },
              conditions: { type: 'number' },
              seeds: { type: 'number' },
              metric: { type: 'string' },
              ablation_for: { type: 'string' },
            },
          },
        },
        baselines: {
          type: 'array',
          items: {
            type: 'object',
            required: ['name', 'tuning_plan'],
            additionalProperties: false,
            properties: {
              name: { type: 'string' },
              tuning_plan: { type: 'string' },
            },
          },
        },
        kill_criteria: { type: 'array', items: { type: 'string' } },
        branches: {
          type: 'array',
          items: {
            type: 'object',
            required: ['hypothesis', 'branch', 'prune_if'],
            additionalProperties: false,
            properties: {
              hypothesis: { type: 'string' },
              branch: { type: 'string' },
              prune_if: { type: 'string' },
            },
          },
        },
        budget_note: { type: 'string' },
      },
    },
  })
  log('S3 完成 —— 门控 G2：先让用户确认实验矩阵，再写代码跑实验')
  return out
}

// ---------------------------------------------------------------- S5 分析 + 证据对账
if (segment === 'analysis') {
  const out = await agent(`${SHARED}

请完成 S5 分析，并做第一次证据对账。

第一步：读取 results/results.json 与 results/logs/ 下的运行日志（用 read / pwsh）。
第二步：只基于真实数字做分析 —— 统计检验、与基线的对比、消融结论。
第三步：对账。把"论文准备声称的东西"与"日志里真实发生的东西"逐项比对。
第四步：预算对账。读 PROGRESS.md 顶部的预算段，算出已用占比，判断是否触发成本闸门
（超 50% 且指标无改进 / 单次耗时超预估 3 倍 / 同一错误重复 3 次 → 记 over）。
第五步：统计口径。写清效应量分母（样本 SD 还是总体 SD）、自由度（n 或 n−1）、单侧还是双侧；
把口径 × 场景的所有组合列成全表，不许只挑对结论有利的行；预注册的对比与事后对比分开列。

严禁编造任何数字；results 里没有的指标就说没有。`, {
    label: 'S5 分析+对账',
    schema: {
      type: 'object',
      required: ['metrics_summary', 'reconciliation', 'issues', 'budget_signal'],
      additionalProperties: false,
      properties: {
        metrics_summary: {
          type: 'array',
          items: {
            type: 'object',
            required: ['metric', 'value', 'condition'],
            additionalProperties: false,
            properties: {
              metric: { type: 'string' },
              value: { type: 'number' },
              condition: { type: 'string' },
            },
          },
        },
        reconciliation: {
          type: 'array',
          items: {
            type: 'object',
            required: ['claim', 'evidence', 'verdict'],
            additionalProperties: false,
            properties: {
              claim: { type: 'string' },
              evidence: { type: 'string' },
              verdict: { type: 'string', enum: ['match', 'mismatch', 'missing'] },
            },
          },
        },
        issues: { type: 'array', items: { type: 'string' } },
        statistical_tests: {
          type: 'array',
          items: {
            type: 'object',
            required: ['name', 'implemented'],
            additionalProperties: false,
            properties: {
              name: { type: 'string' },
              implemented: { type: 'boolean' },
            },
          },
        },
        ablation_complete: { type: 'boolean' },
        budget_signal: { type: 'string', enum: ['ok', 'over'] },
      },
    },
  })
  if ((out.reconciliation || []).some(r => r.verdict === 'mismatch')) {
    log('⚠️ 发现 claim/evidence 不一致 —— 按硬约束退回 S4，不许进入写作')
  }
  return out
}

// ---------------------------------------------------------------- S7 独立评审（非自评）
if (segment === 'review') {
  const out = await agent(`${SHARED}

你是该领域的顶级会议审稿人，此前没有见过这项工作。请独立评审（不要迁就作者）。

请用 read 打开论文草稿与其 results/results.json，重点查：
1. 创新性：相比文献里的已有工作，增量在哪里？是"新组合"还是真新？
2. 证据一致性：论文声称的 trial 数、统计检验、指标，是否与 results 对得上？不符即标 fabrication
3. 消融是否覆盖全部声称有效的组件
4. 基线是否被同等调优
5. 结论是否超出证据支持范围
6. 统计纪律：效应量分母/自由度/单双侧有没有声明？有没有在没检验的情况下写"显著"？
   预注册与事后有没有分表？口径×场景是不是全列了（有没有选择性只报有利行）？
7. 素材合格性：用于实验的锚段/样本，是否真的具备假设要的特征？（曾出现"对话锚段零对白"）
8. **对着 18 条硬约束逐条打勾**，不要自由发挥；每条结论必须落进三类之一并写进 error_classes：
   protocol_mismatch（实验协议与声称不一致）/ evidence_mismatch（数字或结论对不上日志）/ missing_scientific_core（没有真正的科学内核）

给出二值检查清单结果，而不是 1-10 分。`, {
    label: 'S7 独立评审',
    schema: {
      type: 'object',
      required: ['verdict', 'fabrication_flags', 'must_fix', 'should_fix', 'error_classes'],
      additionalProperties: false,
      properties: {
        verdict: { type: 'string', enum: ['accept', 'borderline', 'reject'] },
        novelty_claim: { type: 'string' },
        fabrication_flags: {
          type: 'array',
          items: {
            type: 'object',
            required: ['what', 'why'],
            additionalProperties: false,
            properties: {
              what: { type: 'string' },
              why: { type: 'string' },
            },
          },
        },
        checks: {
          type: 'object',
          additionalProperties: false,
          properties: {
            ablations_complete: { type: 'boolean' },
            baselines_tuned: { type: 'boolean' },
            numbers_traceable: { type: 'boolean' },
            claims_match_evidence: { type: 'boolean' },
            length_sufficient: { type: 'boolean' },
          },
        },
        must_fix: { type: 'array', items: { type: 'string' } },
        should_fix: { type: 'array', items: { type: 'string' } },
        error_classes: {
          type: 'array',
          items: {
            type: 'object',
            required: ['category', 'item'],
            additionalProperties: false,
            properties: {
              category: { type: 'string', enum: ['protocol_mismatch', 'evidence_mismatch', 'missing_scientific_core'] },
              item: { type: 'string' },
            },
          },
        },
      },
    },
  })
  log(`评审结论：${out.verdict}；必须修 ${(out.must_fix || []).length} 项；伪造标记 ${(out.fabrication_flags || []).length} 项`)
  return out
}

// ---------------------------------------------------------------- S6 写作
if (segment === 'writing') {
  const out = await agent(`${SHARED}

按 ${venue} 的 LaTeX 模板写论文（模板在 paper/<venue>/，成稿写 paper/mypaper/）。

先出大纲，再分节写。硬要求：
- 1-2 个核心创新点，其余简洁；先定 Figure 1 要传达什么
- 字数下界：Abstract 150-250 / Intro 800-1000 / Related Work 600-800 / Method 1000-1500 / Experiments 800-1200 / Results 600-800 / Discussion 400-600 / Limitations 200-300 / Conclusion 200-300
- 每个数字必须来自 results/results.json，写之前先读它
- 引用只用 docs/literature.json 里存在的 key，不许自造
- 不写 References（由 .bib 生成）

先返回大纲与分节字数计划，不要一次写完（会被输出上限截断）。`, {
    label: 'S6 写作大纲',
    schema: {
      type: 'object',
      required: ['figure1_message', 'sections', 'word_budget'],
      additionalProperties: false,
      properties: {
        figure1_message: { type: 'string' },
        sections: { type: 'array', items: { type: 'string' } },
        word_budget: {
          type: 'array',
          items: {
            type: 'object',
            required: ['section', 'words'],
            additionalProperties: false,
            properties: {
              section: { type: 'string' },
              words: { type: 'number' },
            },
          },
        },
        citation_keys_used: { type: 'array', items: { type: 'string' } },
      },
    },
  })
  log('大纲完成 —— 分节写正文时务必单节一次调用，避免撞输出上限')
  return out
}

// ---------------------------------------------------------------- 新方向闸门（PIVOT 前必须过）
if (segment === 'pivot') {
  const out = await agent(`${SHARED}

实验即将开一个新分支：与既有实验**没有因果关系**的新任务 / 新数据集 / 新模块 / 新指标，或需要另起一套评测。

【写任何代码之前】做「造轮子检查」：
1. 这件事有人做过吗？→ domain_search(openalex / crossref) 查论文，web_search 查工程界与社区现状
2. 有没有现成的库 / 基准 / 评测协议可以直接用？→ 官方文档、GitHub、项目主页
3. 有没有更简单的替代路径能达到同样的科学目标？→ 换指标、缩小条件范围、用公开基准替代自建

硬要求：
- 至少用 3 组不同关键词检索；查不到也要如实报告「查过、无果」，不许沉默跳到自建
- 默认倾向 borrow 或 adapt；只有说清「现成方案为什么不行」（缺功能 / 许可证 / 性能差一个量级 / 科学问题要求全新测量）才允许 build
- 每条候选都要给出可访问的来源 URL

新方向描述：${(args.direction || '(未提供，请从上下文推断)').toString().slice(0, 4000)}`, {
    label: '新方向闸门',
    schema: {
      type: 'object',
      required: ['decision', 'candidates', 'recommended_plan'],
      additionalProperties: false,
      properties: {
        decision: { type: 'string', enum: ['borrow', 'adapt', 'build'] },
        candidates: {
          type: 'array',
          items: {
            type: 'object',
            required: ['name', 'source_url', 'verdict'],
            additionalProperties: false,
            properties: {
              name: { type: 'string' },
              source_url: { type: 'string' },
              maturity: { type: 'string' },
              cost: { type: 'string' },
              verdict: { type: 'string', enum: ['borrow', 'adapt', 'reject'] },
            },
          },
        },
        why_not_existing: { type: 'string' },
        recommended_plan: { type: 'string' },
        searches_done: { type: 'array', items: { type: 'string' } },
      },
    },
  })
  if (out.decision === 'build') log('⚠️ 自建决定：必须写明「现成方案为什么不行」，并经用户确认后动手（属 G2 门控）')
  else log(`决定：${out.decision}，候选 ${(out.candidates || []).length} 个`)
  return out
}

// ---------------------------------------------------------------- 成本复核（Cost Gate）
if (segment === 'recheck') {
  const out = await agent(`${SHARED}

成本闸门已触发。当前方向在预算 / 进度上出了问题，必须停下来重新判断，**不允许继续硬跑**。

先做三件事再回答：
- 用 read 打开 PROGRESS.md，读出预算与已用（若根本没写预算，先补上再做判断）
- 看 results/logs/ 与最近几次运行的实际耗时，对照 pilot 的 TIME_ESTIMATE
- 结合触发原因：${(args.trigger || '(未提供，请从上下文推断)').toString().slice(0, 1000)}

然后回答四个问题：
1. 当前假设有证据支持吗？**重点：列出任何在反对它的证据**——不要只列支持证据
2. 超支根因是「方法本身贵」还是「实现方式笨」？
3. 给出三个候选（continue / shrink / switch），各写预期成本与预期收益
4. 推荐哪一个；若换，回退到哪一阶段（S1 换题 / S3 换设计 / S4 换实现 / pivot 换方向）

补充要求：
- 若社区已有更省的既有方案，写进候选并附 URL
- 不许把「砍 seed / 砍条件」当默认省钱手段——先判断它是否还撑得住原结论`, {
    label: '成本复审',
    schema: {
      type: 'object',
      required: ['decision', 'root_cause', 'evidence_against', 'options', 'target_stage', 'reasoning'],
      additionalProperties: false,
      properties: {
        decision: { type: 'string', enum: ['continue', 'shrink', 'switch'] },
        root_cause: { type: 'string', enum: ['method_is_expensive', 'implementation_is_wasteful', 'design_flaw', 'unknown'] },
        evidence_against: { type: 'array', items: { type: 'string' } },
        options: {
          type: 'array',
          items: {
            type: 'object',
            required: ['name', 'expected_cost', 'expected_benefit'],
            additionalProperties: false,
            properties: {
              name: { type: 'string' },
              expected_cost: { type: 'string' },
              expected_benefit: { type: 'string' },
            },
          },
        },
        target_stage: { type: 'string', enum: ['S1', 'S3', 'S4', 'S5', 'pivot', 'none'] },
        reasoning: { type: 'string' },
      },
    },
  })
  log(`成本复审：${out.decision}（根因 ${out.root_cause}）→ 回退目标 ${out.target_stage}`)
  if (out.decision === 'switch' || out.decision === 'shrink') log('⚠️ 改路线前必须经用户确认（属 G2 门控）')
  return out
}

throw new Error(`unknown segment: ${segment}（可选 define | literature | design | pivot | analysis | recheck | review | writing）`)
