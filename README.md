# RAG Knowledge · 研发团队知识助手

把接口说明、部署手册和故障记录变成可以提问、追问和核对来源的团队知识。

这是一个个人 AI 全栈实践项目：React + TypeScript 构建交互界面，FastAPI 负责文档与会话 API，LangChain 串联检索和生成，Chroma 与 SQLite 保存索引及业务数据。

**项目状态：** 已提供作品首页、独立问答工作台、只读示例知识库与访客会话隔离；支持编号引用、回答范围选择、50 题评测基线与保留原回答的安全重新生成。正式公网演示地址待发布；公开源码见 [GitHub](https://github.com/woaiyhl/RAG)。

![项目首页](docs/screenshots/landing-desktop.png)

## 可以体验什么

- **文档问答：** 自用模式上传 PDF / TXT / Markdown，解析、切块、向量化并检索。
- **混合检索：** 结合 Chroma 语义检索和 BM25 + jieba 中文关键词检索。
- **多轮对话：** 根据历史改写追问，使用 SSE 流式输出，支持停止、复制与重新生成。
- **失败恢复：** 重新生成成功才替换原回答；失败或停止保留原版本。记录生成尝试与中断状态，断流后核对服务端结果，刷新可继续查看状态。
- **来源核对：** 点击回答中的 `[1]` 等编号定位到对应片段，打开 PDF、Markdown 或文本原文；来源保持后端检索顺序。
- **回答范围：** 默认保留“允许联网补充”，可显式切换“仅知识库”；资料不足时不会联网补充。所选范围保存在当前浏览器。
- **公开演示：** 使用专门编写的 Atlas 虚构团队资料；文档只读、访客会话隔离、每日请求额度持久化。
- **交付流程：** 前后端回归检查、生产构建、Docker Compose 健康检查与 GitHub Actions 部署。
- **模型选择依据：** 用相同开发题、资料、检索和提示对比真实模型，保留失败与内容不足；当前本地演示采用关闭思考的 `Qwen/Qwen3-8B`，对比过程可复现。

## 两种使用模式

| | 自用工作台 | 公开演示 |
|---|---|---|
| 配置 | `DEMO_MODE=false`，默认 | `DEMO_MODE=true` |
| 数据目录 | `backend/data` | `backend/demo_data` |
| 文档 | 可上传、预览、删除 | 仅预览预置示例 |
| 会话 | 延续原有单人工作台行为 | 使用签名 HttpOnly Cookie 隔离访客 |
| 调用额度 | 不增加演示额度限制 | 默认每访客每天 10 次，全站每天 100 次 |

`USE_MOCK_RAG=true` 是单独的交互模拟开关。界面会明确标注模拟回答；该模式不能证明模型或检索效果。真实演示需配置可用的模型 API。

匿名访客隔离适用于演示，不等同于完整用户登录和多租户权限系统。自用工作台按原有单人用途设计。

## 本地运行

需要 Python 3.11、Node.js 22 和 npm。依赖安装完成后使用已有环境即可，无需重复安装。

```bash
python3 -m venv backend/venv
backend/venv/bin/python -m pip install -r backend/requirements-dev.txt
npm --prefix frontend ci
cp backend/.env.example backend/.env
```

在 `backend/.env` 中配置已有服务商的 API 地址、凭据、聊天模型和嵌入模型。凭据只保存在服务端，不提交到仓库。

### 真实模型的公开演示

```bash
DEMO_MODE=true RAG_BACKEND_PORT=8001 bash start.sh
```

首次运行会向独立演示库导入三篇公开资料，并调用已配置的嵌入服务；再次运行会跳过未变更文档。后端健康检查通过后启动前端。

- [本地作品首页](http://localhost:5173/)
- [本地问答工作台](http://localhost:5173/chat)
- [本地 API 文档](http://localhost:8001/docs)

默认后端端口为 8000；上面显式使用 8001，方便避开其他本地服务。可通过 `RAG_FRONTEND_PORT` 调整前端端口，代理会跟随后端端口。

### 无 API 的交互预览

```bash
DEMO_MODE=true USE_MOCK_RAG=true \
DATA_DIRECTORY="$PWD/backend/demo_data/mock" \
RAG_BACKEND_PORT=8001 bash start.sh
```

模拟与真实模式应使用不同的数据目录。嵌入模型、地址或模拟开关发生变化时，初始化命令会要求使用新目录，防止混用不兼容的索引。

### 自用工作台

```bash
RAG_BACKEND_PORT=8001 bash start.sh
```

确保 `.env` 中 `DEMO_MODE=false`。访问 `/chat` 后可继续使用原有文档上传与管理功能。

## 一分钟演示路线

1. 打开作品首页，进入工作台。
2. 点击“Atlas 发布后出现 502，应该按什么顺序排查？”。
3. 观察理解上下文、检索与回答状态，打开回答的参考来源和原文。
4. 继续追问“如果需要回滚呢？”。
5. 新开一个独立浏览器会话，验证历史对话互相隔离。

资料位于 `backend/demo/`，内容为虚构案例，可直接用于演示，不依赖个人上传文件。

![真实问答与编号引用](docs/screenshots/chat-citations.png)

## 系统结构

```text
浏览器：作品首页 / 问答工作台
  │ React + TypeScript + Zustand
  │ HTTP / SSE
  ▼
Nginx → FastAPI
           ├─ 文档 API → 解析 / 切块 → Embedding → Chroma
           ├─ 会话 API → SQLite（会话 / 消息 / 演示归属 / 额度）
           └─ 共用问答流程 → 历史改写 → 向量 / 混合检索 → 编号引用 → 生成
                                           └─ 允许联网时的兜底
```

作品首页与问答工作台按路由分包，进入首页时不加载 PDF 预览等工作台依赖。

## 验证方式

```bash
npm --prefix frontend test
npm --prefix frontend run build
cd backend
DATA_DIRECTORY=/tmp/rag-tests USE_MOCK_RAG=true OPENAI_API_KEY=test-key \
venv/bin/python -m pytest -q tests/test_public_demo.py \
  tests/test_conversation_stream_errors.py \
  tests/test_regeneration.py \
  tests/test_siliconflow_chat.py tests/test_siliconflow_embeddings.py \
  tests/test_answer_pipeline.py tests/test_evaluation.py tests/test_model_benchmark.py
```

覆盖访客隔离、只读接口、额度、示例导入、流错误落库、重新生成的事务替换与失败保留、取消与重启恢复、SSE 完成确认、联网回答替换、引用编号、诊断信息持久化、评测口径和模型接口兼容。这些自动化回归使用隔离数据库及模拟上游，不消耗真实 API。

## 可重复运行的评测

`backend/evaluation/atlas_cases.jsonl` 包含 50 道题：30 道单文档、8 道跨文档、6 道追问和 6 道无答案题；划分为 40 道开发题与 10 道留出题。

在仓库根目录执行：

```bash
cd backend
DEMO_MODE=true DATA_DIRECTORY="$PWD/demo_data/preview-live" \
venv/bin/python evaluate_rag.py --strategies vector hybrid \
  --output evaluation/results/retrieval-baseline.json \
  --report ../docs/evaluation-baseline.md
```

将 `DATA_DIRECTORY` 改成实际已初始化的演示目录。默认只运行检索：需要真实嵌入服务，追问题使用题集里的人工独立检索问题，不调用回答模型。

完整问答使用和页面相同的异步流式流程，并明确选择仅知识库模式：

```bash
DEMO_MODE=true DATA_DIRECTORY="$PWD/demo_data/preview-live" \
venv/bin/python evaluate_rag.py --strategies hybrid --answers --limit 3 \
  --output evaluation/results/answer-smoke.json \
  --report ../docs/evaluation-answers.md
```

这会调用真实聊天模型；去掉 `--limit` 可运行全部题目。`--split dev/holdout` 可单独筛选分组。原始 JSON 包含问题、来源、参考答案、耗时和失败记录，默认保存在忽略提交的 `evaluation/results/`。

本轮实测见 [检索基线](docs/evaluation-baseline.md) 与 [完整问答抽查](docs/evaluation-answers.md)。报告记录题集及语料哈希，分别展示 Recall@1、Recall@K、MRR、完成率和引用编号有效性；编号有效不等于引用支持事实，仍需人工核对。仅有三篇短文档的基线不代表通用效果。

原始抽查保留了一条过度拒答，通用提示调整后的 [单题复查](docs/evaluation-recheck.md) 单独记录，不覆盖旧结果。可用 `--case-id atlas-003` 精确复查该题。复查还记录流程源码哈希和单次调用的累计 token 用量。

`RETRIEVAL_STRATEGY` 可设为 `vector`、`hybrid` 或 `hybrid_rerank`，默认 `hybrid`。重排策略需配置 `RERANK_MODEL_NAME` 和安装可选的 `sentence-transformers`；未启用时会明确拒绝生成重排成绩，不把截断当作重排。

### 真实模型的延迟与内容对比

```bash
cd backend
DEMO_MODE=true DATA_DIRECTORY="$PWD/demo_data/preview-live" \
venv/bin/python benchmark_models.py \
  --models THUDM/GLM-Z1-9B-0414 Qwen/Qwen3-8B \
  --output evaluation/results/model-comparison.json \
  --report ../docs/model-comparison.md
```

沿用已配置服务商及其可用模型，不获取新密钥或改变全局模型配置；会调用真实嵌入与聊天 API。默认使用 6 道开发题，覆盖单文档、跨文档、追问和无答案；`--repeats 2` 可重复两轮，`--case-id atlas-033` 可复查单题。模型需支持当前服务商的接口；本地 Qwen3 配置使用 `LLM_ENABLE_THINKING=false`。

脚本逐条保存完整回答、来源、提示哈希、首字与总耗时、用量及失败记录。超时或部分输出不计为完成，达到长度上限单列；不把快速失败当成速度提升。默认关闭评测 SDK 重试，每题总超时 90 秒，不改变页面的超时与重试配置。

[原始对比](docs/model-latency.md) 保留了 Qwen2.5 漏引用及随后一次中途读取超时；[同题复查与模型选择](docs/model-latency-recheck.md) 包含三个模型的内容复核与实际页面验收。本地已将默认聊天模型从 GLM-Z1 改为 Qwen3-8B，服务商、密钥、嵌入模型及原索引保持一致。该选择针对快速演示，不代表所有题目的质量结论。

需要恢复旧模型时，在 `backend/.env` 设置 `LLM_MODEL_NAME=THUDM/GLM-Z1-9B-0414`，重启服务即可；无需重建向量库。历史消息保留其原有回答，新回答的诊断信息记录实际模型 ID。

历史 `test_rag.py`、`test_rag_mock.py` 是会重建向量目录的手工联调脚本，不在默认 CI 清单内；运行它们前需明确配置隔离的 `DATA_DIRECTORY`。

## 部署与分享

完整步骤见 [部署文档](DEPLOY_DOC.md)。使用服务器已有的 `.env` 与证书，不从本地或 CI 覆盖运行数据和凭据。

```bash
bash deploy.sh
```

脚本构建镜像、初始化演示资料并等待健康检查；检测到 `certs/fullchain.pem` 和 `certs/privkey.pem` 时使用 HTTPS 配置，否则提供 HTTP 本地验收入口。公开分享前完成正式域名与有效证书配置，并验证真实问答和引用。

发布后建议将正式地址加入仓库 About、README 首屏与简历，同时放一段包含提问、追问、原文核对的两分钟视频。

## 当前边界与后续改进

具体顺序与验收标准见 [面试作品路线](docs/portfolio-roadmap.md)：已完成第一轮快速模型选择；接下来优先扩充评测语料、完成公网展示，再推进文档后台任务与账户权限。

- 重新生成的状态持久化到 `message_regenerations`，在成功事务中更新原消息；首次提问尚未统一为持久化任务，当前取消保留部分内容。没有实现按事件偏移续传。
- 重排模型默认未启用。尚未进行重排策略的质量对比；不要将其写成已验证的效果提升。
- 旧 `rag_evaluation_results.csv` 是历史样例结果，不作为本轮基线。新题集仍仅覆盖三篇短资料，需要更多独立资料和人工标注才能评价泛化能力。
- 文档解析仍在上传请求中完成，持久化后台任务、版本管理和失败补偿属于下一阶段。
- 编号引用由模型生成，并与本轮提供的来源关联；尚未做逐条事实蕴含验证。界面不再用前端关键词匹配伪装检索排序，也不显示未经校准的置信度。
- 回答来源类型与耗时存入独立的 `message_traces` 表；已有消息无需改列，旧记录可继续读取。上游没有完整返回 token 用量时保留缺失值。
- 健康检查验证应用、数据库和示例资料状态，不代替模型服务与回答质量验收。
- 当前本地演示为 `Qwen/Qwen3-8B`，关闭思考；同提示 6 道开发题的首字中位数约 0.69 秒，原 GLM-Z1 约 9.06 秒。实际页面首次冷启动约 5 秒出现正文、26 秒完成，追问约 2 秒出现正文、6 秒完成；离线流程与浏览器耗时范围不同。报告保留了一次候选模型中途读取超时，完整耗时和上游稳定性仍需持续观察。
- 演示额度按 UTC 日重置；已接受但失败或中断的请求仍计数。默认每次生成最多 800 个输出 token。匿名 Cookie 清除后会产生新访客，但全站额度仍生效。
- 硅基流动使用其原生 `max_tokens` 回复参数，避免 SDK 改写成 `max_completion_tokens` 后推理耗尽额度却没有正文。服务商返回的总用量可能另含推理 token；空正文会保存明确的失败原因。
- 当前部署为单后端进程与本地持久化存储；完整账号体系、会话自动过期清理、多实例部署和 Agent 工具调用尚未实现。

面试介绍可围绕：检索策略的取舍、流与历史如何收敛、数据隔离、成本控制、部署验收和下一步评测设计展开。
