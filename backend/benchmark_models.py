"""Compare real models through the same UI pipeline; save every result and failure."""
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.parse import urlsplit

from langchain_core.callbacks import AsyncCallbackHandler

from app.core.config import settings
from app.services.evaluation import citation_metrics
from app.services.rag_engine import RAGEngine
from evaluate_rag import load_cases

DEFAULT_CASES = ["atlas-003", "atlas-011", "atlas-027", "atlas-033", "atlas-039", "atlas-047"]


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def percentile(values, fraction):
    measured = sorted(value for value in values if isinstance(value, (int, float)) and math.isfinite(value))
    if not measured:
        return None
    return measured[max(0, math.ceil(len(measured) * fraction) - 1)]


def summarize(rows):
    complete = [row for row in rows if not row.get("error") and not row.get("truncated")]
    samples = {name: [row[name] for row in complete if isinstance(row.get(name), (int, float)) and math.isfinite(row[name])]
               for name in ["first_token_ms", "total_ms"]}
    return {
        "attempts": len(rows), "complete": len(complete),
        "failed": sum(bool(row.get("error")) for row in rows),
        "truncated": sum(bool(row.get("truncated")) for row in rows),
        **{f"{name}_median": median(values) if values else None for name, values in samples.items()},
        **{f"{name}_p95": percentile(values, .95) for name, values in samples.items()},
    }


class PromptRecorder(AsyncCallbackHandler):
    def __init__(self):
        self.hashes = []

    async def on_chat_model_start(self, serialized, messages, **kwargs):
        self.hashes.append(digest([[message.type, message.content] for message in messages[0]]))


async def run_case(engine, case, repeat, timeout):
    row = {"id": case["id"], "question": case["question"], "category": case["category"],
           "split": case["split"], "model": engine.llm.model_name, "repeat": repeat,
           "reference": case.get("reference"), "expected_sources": case["expected_sources"],
           "expect_abstention": case.get("expect_abstention", False), "history": case.get("history", []),
           "answer": "", "sources": [], "metrics": None, "first_token_ms": None, "last_status": None}
    recorder = PromptRecorder()
    previous_callbacks = engine.llm.callbacks
    engine.llm.callbacks = [recorder]
    started = perf_counter()

    async def consume():
        async for chunk in engine.astream_answer_generator(case["question"], chat_history=case.get("history", []),
                                                          answer_mode="knowledge", retrieval_strategy=settings.RETRIEVAL_STRATEGY):
            if chunk.get("status"):
                row["last_status"] = chunk["status"]
            if chunk.get("answer_reset"):
                row["answer"] = ""
            if chunk.get("answer"):
                if row["first_token_ms"] is None:
                    row["first_token_ms"] = round((perf_counter() - started) * 1000, 2)
                row["answer"] += chunk["answer"]
            if "sources" in chunk:
                row["sources"] = chunk["sources"]
            if "metrics" in chunk:
                row["metrics"] = chunk["metrics"]
            if chunk.get("error"):
                raise RuntimeError(chunk["error"])
        if not row["answer"].strip() or row["metrics"] is None:
            raise RuntimeError("缺少完整回答或完成指标。")

    try:
        await asyncio.wait_for(consume(), timeout=timeout)
    except asyncio.TimeoutError:
        row["error"] = f"完整问答超过 {timeout:g} 秒，已取消；阶段：{row['last_status'] or '初始化'}；部分内容不计为完成。"
    except Exception as error:
        row["error"] = f"{type(error).__name__}: {error}"
    finally:
        engine.llm.callbacks = previous_callbacks
    row["total_ms"] = round((perf_counter() - started) * 1000, 2)
    row["truncated"] = (row.get("metrics") or {}).get("finish_reason") == "length"
    row["prompt_sha256"] = recorder.hashes
    row["sources_sha256"] = digest(row["sources"])
    row.update(citation_metrics(row["answer"], row["sources"]))
    return row


def write_report(report, path):
    def seconds(number):
        return "-" if number is None else f"{number / 1000:.2f}"

    lines = ["# 问答模型延迟对比", "", f"运行时间（UTC）：{report['created_at']}", "",
             f"范围：{len(report['case_ids'])} 道开发题，每模型 {report['repeats']} 轮。" +
             report.get("execution_note", "顺序执行并交替模型先后顺序。"), "",
             f"已记录 {len(report['results'])}/{len(report['case_ids']) * len(report['models']) * report['repeats']} 次计划调用；未记录的调用不应视为成功。", "",
             f"服务商主机：`{report['provider_host']}`；Embedding：`{report['embedding_model']}`。", "",
             f"检索：`{report['retrieval_strategy']}`，Top-K={report['top_k']}；仅知识库模式；温度 0；回复预算 {report['max_output_tokens']} token；SDK 重试关闭；单题总超时 {report['timeout_seconds']:g} 秒。", "",
             f"发送的 enable_thinking 参数：`{report['thinking']}`；是否支持该开关取决于模型。", "",
             f"资料：{report['corpus_documents']} 篇、{report['corpus_chunks']} 片段。", "",
             "| 模型 | 完成/尝试 | 失败 | 截断 | 首字中位数 s | 首字 P95 s | 总耗时中位数 s | 总耗时 P95 s |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for model in report["models"]:
        stats = summarize([row for row in report["results"] if row["model"] == model])
        lines.append(f"| {model} | {stats['complete']}/{stats['attempts']} | {stats['failed']} | {stats['truncated']} | " +
                     " | ".join(seconds(stats[key]) for key in ["first_token_ms_median", "first_token_ms_p95", "total_ms_median", "total_ms_p95"]) + " |")
    lines += ["", "## 口径与复核", "",
              "- 首字从问答流程开始计时，包含上下文改写与检索，只统计正文；不把状态、引用列表或推理内容当成首字。",
              "- 延迟统计仅采用完整且未截断的结果；失败、超时、空正文和截断单列，不用快速失败压低延迟。偶数样本中位数取中间两数均值，P95 使用最近秩法。",
              "- 这是小样本、顺序调用、单次服务商状态下的观察，P95 不是生产分位数。未计网络浏览器渲染和引擎冷启动。",
              "- 同一问答流程、语料、提示模板与预算；每次调用记录提示和来源哈希。追问的改写结果可能不同，应单独比较实际来源。",
              "- 引用编号有效只代表编号存在，不能证明事实正确。完整原始回答、参考答案与来源保留，需逐题核对；没有自动生成准确率或费用结论。",
              "- 本轮使用开发题选择配置，不修改留出题成绩。切换聊天模型不重建嵌入索引。",
              "", "## 逐题记录", "", "| 题目 | 轮次 | 模型 | 首字 s | 总耗时 s | 结果 |", "|---|---:|---|---:|---:|---|"]
    for row in report["results"]:
        state = row.get("error") or ("达到长度上限" if row["truncated"] else
                                    "完成，内容复核见下表" if report.get("content_review") else "完成，待内容复核")
        state = state.replace("|", "/").replace("\n", " ")
        lines.append(f"| {row['id']} | {row['repeat']} | {row['model']} | {seconds(row['first_token_ms'])} | {seconds(row['total_ms'])} | {state} |")
    if report.get("content_review"):
        review = report["content_review"]
        lines += ["", "## 逐题内容复核", "", review["scope"], "", review["decision"], "",
                  "| 题目 | 模型 | 结论 | 依据与不足 |", "|---|---|---|---|"]
        for check in review["checks"]:
            lines.append(f"| {check['id']} | {check['model']} | {check['verdict']} | {check['note']} |")
        lines += ["", review["pair_check"], ""]
    if report.get("followup_failures"):
        lines += ["", "## 后续失败记录（不并入上表的同提示对比）", ""]
        for row in report["followup_failures"]:
            lines.append(f"- {row['id']} / `{row['model']}`：{row['note']} 原始记录：`{row['output_file']}`。")
    if report.get("browser_verification"):
        browser = report["browser_verification"]
        lines += ["", "## 实际页面验收", "", browser["scope"], "",
                  "| 页面操作 | 页面首字 s | 页面完成 s | 服务端首字 s | 服务端流程完成 s |",
                  "|---|---:|---:|---:|---:|"]
        for row in browser["observations"]:
            lines.append(f"| {row['question']} | {seconds(row['firstVisibleMs'])} | {seconds(row['completeMs'])} | "
                         f"{seconds(row['metrics']['time_to_first_token_ms'])} | {seconds(row['metrics']['total_ms'])} |")
        lines += ["", browser["regeneration_note"], "", browser["acceptance"], ""]
    lines += ["", "## 可复现信息", "", f"- 题集 SHA-256：`{report['dataset_sha256']}`",
              f"- 语料 SHA-256：`{report['corpus_sha256']}`", f"- 流程 SHA-256：`{report['pipeline_sha256']}`",
              f"- 引擎与兼容层 SHA-256：`{report['model_code_sha256']}`",
              f"- 原始 JSON：`{report['output_file']}`（本地保留，不自动提交）",
              "- 参数依据：[SiliconFlow 聊天接口](https://docs.siliconflow.cn/docs/api/chat-completions-post)、[推理模型说明](https://docs.siliconflow.cn/docs/userguide/capabilities/reasoning)。", ""]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


async def benchmark(args):
    if settings.USE_MOCK_RAG or not settings.is_api_key_valid():
        raise ValueError("模型对比需要已有真实 API 配置，不能使用模拟回答。")
    if not settings.DEMO_MODE:
        raise ValueError("请使用 DEMO_MODE=true 与独立演示资料目录进行模型对比。")
    cases = load_cases(args.dataset, "dev", case_ids=args.case_id or DEFAULT_CASES)
    models = list(dict.fromkeys(args.models))
    engines = {model: RAGEngine(model_name=model, max_retries=0) for model in models}
    first = engines[models[0]]
    corpus = first.vector_store_service.vector_db.get()
    manifest = sorted((metadata.get("filename", ""), content) for metadata, content in zip(corpus["metadatas"], corpus["documents"]))
    available = {name for name, _ in manifest}
    missing = {name for case in cases for name in case["expected_sources"]} - available
    if missing or not manifest:
        raise ValueError("当前演示知识库不完整，请先初始化题集对应资料。")
    if settings.RETRIEVAL_STRATEGY != "vector":
        first.vector_store_service.get_retriever(search_type="hybrid", k=max(15, settings.RETRIEVAL_TOP_K))
    root = Path(__file__).resolve().parent
    report = {
        "created_at": datetime.now(timezone.utc).isoformat(), "models": models, "repeats": args.repeats,
        "case_ids": [case["id"] for case in cases], "provider_host": urlsplit(settings.OPENAI_API_BASE).hostname,
        "embedding_model": settings.EMBEDDING_MODEL_NAME, "thinking": settings.LLM_ENABLE_THINKING,
        "retrieval_strategy": settings.RETRIEVAL_STRATEGY, "top_k": settings.RETRIEVAL_TOP_K,
        "max_output_tokens": settings.DEMO_MAX_OUTPUT_TOKENS, "timeout_seconds": args.timeout,
        "corpus_documents": len(available), "corpus_chunks": len(manifest), "corpus_sha256": digest(manifest),
        "dataset_sha256": hashlib.sha256(Path(args.dataset).read_bytes()).hexdigest(),
        "pipeline_sha256": hashlib.sha256((root / "app/services/answer_pipeline.py").read_bytes()).hexdigest(),
        "model_code_sha256": digest([(root / f"app/services/{name}.py").read_text() for name in ["rag_engine", "chat_model"]]),
        "output_file": str(Path(args.output).resolve()), "results": [],
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    for repeat in range(1, args.repeats + 1):
        for index, case in enumerate(cases):
            order = models if (index + repeat) % 2 else list(reversed(models))
            for model in order:
                row = await run_case(engines[model], case, repeat, args.timeout)
                report["results"].append(row)
                output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                write_report(report, args.report)
                print(f"{len(report['results'])}/{len(cases) * len(models) * args.repeats} {model} {case['id']} "
                      f"total={row['total_ms'] / 1000:.2f}s error={row.get('error', '-')} truncated={row['truncated']}", flush=True)
    for engine in engines.values():
        await engine.llm.root_async_client.close()
        engine.llm.root_client.close()
    return int(any(row.get("error") or row["truncated"] for row in report["results"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", nargs="+", required=True, help="同一已配置服务商的模型 ID，不更改全局模型配置")
    parser.add_argument("--case-id", action="append", help="开发题 ID，可重复指定；默认含单文档、跨文档、追问和无答案题")
    parser.add_argument("--dataset", default=str(Path(__file__).parent / "evaluation/atlas_cases.jsonl"))
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=90)
    parser.add_argument("--output", default="evaluation/results/model-latency.json")
    parser.add_argument("--report", default="../docs/model-latency.md")
    args = parser.parse_args()
    if args.repeats < 1 or not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("repeats 和 timeout 必须为正数。")
    try:
        return asyncio.run(benchmark(args))
    except (ValueError, RuntimeError) as error:
        parser.exit(2, str(error) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
