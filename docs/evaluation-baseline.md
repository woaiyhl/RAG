# Atlas RAG 评测记录

运行时间（UTC）：2026-11-30T03:32:07.534753+00:00

范围：50 道题；3 篇文档、3 个片段；Top-K=4。

运行方式：仅检索（追问题使用题集中的人工独立查询，不调用回答模型）。

题集 SHA-256：`59d3fb49ded80c59f4dddd4a998774887403192ebaf97218919c5c7994430cb5`

语料 SHA-256：`6c3c1c2c49ebbdac1d6bfd3a0c519c07539b090ee1b592c45f0f647eb39aaca2`

流程源码 SHA-256：`该轮未记录`

模型：Embedding `BAAI/bge-m3`；Chat `THUDM/GLM-Z1-9B-0414`。

本轮语料为 3 篇文档；Top-K 接近或覆盖全文档时召回容易达到 1。这是一份范围有限的基线，不能据此宣称通用准确率或生产效果。

| 策略 | 分组 | 完成/总数 | Recall@1 | Recall@K | MRR | 引用编号有效率 | 平均总耗时 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| vector | all | 50/50 | 0.886 | 1.000 | 0.989 | - | 109.615 |
| vector | dev | 40/40 | 0.875 | 1.000 | 0.986 | - | 113.561 |
| vector | holdout | 10/10 | 0.938 | 1.000 | 1.000 | - | 93.835 |
| hybrid | all | 50/50 | 0.727 | 1.000 | 0.898 | - | 115.196 |
| hybrid | dev | 40/40 | 0.708 | 1.000 | 0.889 | - | 115.241 |
| hybrid | holdout | 10/10 | 0.812 | 1.000 | 0.938 | - | 115.018 |

## 人工核对

- 本语料下纯向量检索的首位召回与 MRR 高于混合检索，不能宣称混合策略必然带来提升；当前默认策略未据此小样本自动切换。

## 指标口径

- Recall 与 MRR 在文档层面计算，重复片段按文档去重；无答案题不进入召回指标分母。
- 引用编号有效率只检查编号是否属于本次来源，不能证明引用支持了事实。没有引用时记为缺失，不记成 0 或 1。
- 失败题保留错误记录，完成率单独展示；缺失指标显示为 `-`。
- 完整问答记录答案、来源、改写查询与耗时，供人工审查。拒答信号只作定位线索，不自动计为正确拒答。
- 检索耗时与完整问答耗时属于不同范围，不能相互替代；模型用量未完整返回时留空。

## 逐题记录

| ID | 策略 | 类别 | 召回文档 | 回答/错误摘要 |
|---|---|---|---|---|
| atlas-001 | vector | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-002 | vector | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-003 | vector | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-004 | vector | single | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-005 | vector | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-006 | vector | single | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-007 | vector | single | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-008 | vector | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-009 | vector | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-010 | vector | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-011 | vector | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-012 | vector | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-013 | vector | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-014 | vector | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-015 | vector | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-016 | vector | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-017 | vector | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-018 | vector | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-019 | vector | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-020 | vector | single | atlas-release.md, atlas-incidents.md, atlas-architecture.md | 仅检索 |
| atlas-021 | vector | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-022 | vector | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-023 | vector | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-024 | vector | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-025 | vector | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-026 | vector | single | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-027 | vector | single | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-028 | vector | single | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-029 | vector | single | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-030 | vector | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-031 | vector | cross_document | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-032 | vector | cross_document | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-033 | vector | cross_document | atlas-release.md, atlas-incidents.md, atlas-architecture.md | 仅检索 |
| atlas-034 | vector | cross_document | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-035 | vector | cross_document | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-036 | vector | cross_document | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-037 | vector | cross_document | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-038 | vector | cross_document | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-039 | vector | follow_up | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-040 | vector | follow_up | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-041 | vector | follow_up | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-042 | vector | follow_up | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-043 | vector | follow_up | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-044 | vector | follow_up | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-045 | vector | unanswerable | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-046 | vector | unanswerable | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-047 | vector | unanswerable | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-048 | vector | unanswerable | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-049 | vector | unanswerable | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-050 | vector | unanswerable | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-001 | hybrid | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-002 | hybrid | single | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-003 | hybrid | single | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-004 | hybrid | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-005 | hybrid | single | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-006 | hybrid | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-007 | hybrid | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-008 | hybrid | single | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-009 | hybrid | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-010 | hybrid | single | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-011 | hybrid | single | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-012 | hybrid | single | atlas-release.md, atlas-incidents.md, atlas-architecture.md | 仅检索 |
| atlas-013 | hybrid | single | atlas-release.md, atlas-incidents.md, atlas-architecture.md | 仅检索 |
| atlas-014 | hybrid | single | atlas-release.md, atlas-incidents.md, atlas-architecture.md | 仅检索 |
| atlas-015 | hybrid | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-016 | hybrid | single | atlas-release.md, atlas-incidents.md, atlas-architecture.md | 仅检索 |
| atlas-017 | hybrid | single | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-018 | hybrid | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-019 | hybrid | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-020 | hybrid | single | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-021 | hybrid | single | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-022 | hybrid | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-023 | hybrid | single | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-024 | hybrid | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-025 | hybrid | single | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-026 | hybrid | single | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-027 | hybrid | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-028 | hybrid | single | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-029 | hybrid | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-030 | hybrid | single | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-031 | hybrid | cross_document | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-032 | hybrid | cross_document | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-033 | hybrid | cross_document | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-034 | hybrid | cross_document | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-035 | hybrid | cross_document | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-036 | hybrid | cross_document | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-037 | hybrid | cross_document | atlas-incidents.md, atlas-release.md, atlas-architecture.md | 仅检索 |
| atlas-038 | hybrid | cross_document | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-039 | hybrid | follow_up | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-040 | hybrid | follow_up | atlas-release.md, atlas-architecture.md, atlas-incidents.md | 仅检索 |
| atlas-041 | hybrid | follow_up | atlas-incidents.md, atlas-architecture.md, atlas-release.md | 仅检索 |
| atlas-042 | hybrid | follow_up | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-043 | hybrid | follow_up | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-044 | hybrid | follow_up | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-045 | hybrid | unanswerable | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-046 | hybrid | unanswerable | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-047 | hybrid | unanswerable | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-048 | hybrid | unanswerable | atlas-architecture.md, atlas-incidents.md, atlas-release.md | 仅检索 |
| atlas-049 | hybrid | unanswerable | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |
| atlas-050 | hybrid | unanswerable | atlas-architecture.md, atlas-release.md, atlas-incidents.md | 仅检索 |

原始 JSON 记录位置：`/Users/luhuawei/Documents/作业/RAG/backend/evaluation/results/retrieval-baseline.json`。
