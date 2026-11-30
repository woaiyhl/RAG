"""Atlas retrieval baseline and optional answer audit using the UI's actual pipeline."""
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from time import perf_counter

from app.core.config import settings
from app.services.evaluation import average, citation_metrics, document_metrics
from app.services.rag_engine import RAGEngine
from app.services.sources import source_list


def load_cases(path, split="all", limit=0, case_ids=None):
    cases = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    seen = set()
    for case in cases:
        if not isinstance(case.get("id"), str) or case["id"] in seen:
            raise ValueError("评测 ID 必须唯一且为字符串。")
        seen.add(case["id"])
        if not case.get("question", "").strip() or not isinstance(case.get("expected_sources"), list):
            raise ValueError(f"题目格式错误：{case['id']}")
        if case.get("split") not in {"dev", "holdout"}:
            raise ValueError(f"题目缺少 dev/holdout 标记：{case['id']}")
        if case.get("expect_abstention") and case["expected_sources"]:
            raise ValueError(f"无答案题不应设置检索命中目标：{case['id']}")
    selected = [case for case in cases if split == "all" or case["split"] == split]
    if case_ids:
        missing = set(case_ids) - {case["id"] for case in selected}
        if missing:
            raise ValueError("指定题目不在当前分组：" + ", ".join(sorted(missing)))
        selected = [case for case in selected if case["id"] in case_ids]
    if not selected:
        raise ValueError("没有符合筛选条件的题目。")
    return selected[:limit] if limit else selected


def write_report(report, path):
    lines = ["# Atlas RAG 评测记录", "", f"运行时间（UTC）：{report['created_at']}", "",
             f"范围：{report['case_count']} 道题；{report['corpus_documents']} 篇文档、{report['corpus_chunks']} 个片段；Top-K={report['top_k']}。", "",
             f"运行方式：{'完整问答（仅知识库模式，与页面共用流式逻辑）' if report['answers'] else '仅检索（追问题使用题集中的人工独立查询，不调用回答模型）'}。", "",
             f"题集 SHA-256：`{report['dataset_sha256']}`", "", f"语料 SHA-256：`{report['corpus_sha256']}`", "",
             f"流程源码 SHA-256：`{report.get('pipeline_sha256') or '该轮未记录'}`", "",
             f"模型：Embedding `{report['models']['embedding']}`；Chat `{report['models']['chat']}`。", "",
             f"本轮语料为 {report['corpus_documents']} 篇文档；Top-K 接近或覆盖全文档时召回容易达到 1。这是一份范围有限的基线，不能据此宣称通用准确率或生产效果。", "",
             "| 策略 | 分组 | 完成/总数 | Recall@1 | Recall@K | MRR | 引用编号有效率 | 平均总耗时 ms |", "|---|---|---:|---:|---:|---:|---:|---:|"]

    def value(number):
        return "-" if number is None else f"{number:.3f}"

    for strategy in report["strategies"]:
        for split in ["all", "dev", "holdout"]:
            rows = [row for row in report["results"] if row["strategy"] == strategy and (split == "all" or row["split"] == split)]
            if not rows:
                continue
            successful = [row for row in rows if not row.get("error")]
            columns = [average(row.get(name) for row in successful) for name in ["recall_at_1", "recall_at_k", "mrr", "citation_id_validity", "total_ms"]]
            lines.append(f"| {strategy} | {split} | {len(successful)}/{len(rows)} | " + " | ".join(value(number) for number in columns) + " |")
    if report.get("review_notes"):
        lines += ["", "## 人工核对", ""] + ["- " + note for note in report["review_notes"]]
    lines += ["", "## 指标口径", "",
              "- Recall 与 MRR 在文档层面计算，重复片段按文档去重；无答案题不进入召回指标分母。",
              "- 引用编号有效率只检查编号是否属于本次来源，不能证明引用支持了事实。没有引用时记为缺失，不记成 0 或 1。",
              "- 失败题保留错误记录，完成率单独展示；缺失指标显示为 `-`。",
              "- 完整问答记录答案、来源、改写查询与耗时，供人工审查。拒答信号只作定位线索，不自动计为正确拒答。",
              "- 检索耗时与完整问答耗时属于不同范围，不能相互替代；模型用量未完整返回时留空。", "",
              "## 逐题记录", "", "| ID | 策略 | 类别 | 召回文档 | 回答/错误摘要 |", "|---|---|---|---|---|"]
    for row in report["results"]:
        snippet = row.get("error") or row.get("answer") or "仅检索"
        snippet = snippet.replace("\n", " ").replace("|", "\\|")[:180]
        lines.append(f"| {row['id']} | {row['strategy']} | {row['category']} | {', '.join(row.get('retrieved_documents', []))} | {snippet} |")
    lines += ["", "原始 JSON 记录位置：`" + str(report["output_file"]) + "`。", ""]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines), encoding="utf-8")


async def evaluate(args):
    if settings.USE_MOCK_RAG or not settings.is_api_key_valid():
        raise ValueError("评测要求真实嵌入配置；模拟模式不能生成质量基线。")
    cases = load_cases(args.dataset, args.split, args.limit, args.case_id)
    settings.RETRIEVAL_TOP_K = args.top_k
    engine = RAGEngine()
    corpus = engine.vector_store_service.vector_db.get()
    manifest = sorted((metadata.get("filename", ""), content) for metadata, content in zip(corpus["metadatas"], corpus["documents"]))
    available = {name for name, _ in manifest}
    expected = {name for case in cases for name in case["expected_sources"]}
    if expected - available:
        raise ValueError("当前知识库缺少题集语料：" + ", ".join(sorted(expected - available)))
    if "hybrid_rerank" in args.strategies and not engine.rerank_service.available():
        raise ValueError("hybrid_rerank 尚未启用，请配置重排模型；不能把未重排结果写成重排成绩。")
    if any(strategy != "vector" for strategy in args.strategies):
        engine.vector_store_service.get_retriever(search_type="hybrid", k=max(15, args.top_k))
    semaphore = asyncio.Semaphore(args.concurrency)
    completed = 0
    total = len(cases) * len(args.strategies)

    async def run(case, strategy):
        nonlocal completed
        async with semaphore:
            row = {"id": case["id"], "category": case["category"], "split": case["split"],
                   "strategy": strategy, "question": case["question"], "reference": case.get("reference"),
                   "expected_sources": case["expected_sources"], "expect_abstention": case.get("expect_abstention", False)}
            started = perf_counter()
            try:
                if args.answers:
                    result = await engine.aget_answer(case["question"], chat_history=case.get("history", []), answer_mode="knowledge", retrieval_strategy=strategy)
                    row.update(answer=result["result"], sources=result["sources"], metrics=result["metrics"])
                    row.update(citation_metrics(result["result"], result["sources"]))
                    row["refusal_signal"] = any(word in result["result"] for word in ["资料不足", "无法回答", "未记录", "没有相关信息"])
                    sources = result["sources"]
                else:
                    query = case.get("retrieval_query", case["question"])
                    documents = await engine.aretrieve_documents(query, strategy, args.top_k)
                    sources = source_list(documents)
                    row.update(retrieval_query=query, sources=sources)
                names = [source["metadata"].get("filename", "") for source in sources]
                row["retrieved_documents"] = list(dict.fromkeys(names))
                row.update(document_metrics(names, case["expected_sources"], args.top_k))
                row["total_ms"] = round((perf_counter() - started) * 1000, 2)
            except Exception as error:
                row["error"] = f"{type(error).__name__}: {error}"
            completed += 1
            if args.answers or completed % 5 == 0 or completed == total:
                print(f"Completed {completed}/{total}", flush=True)
            return row

    results = await asyncio.gather(*(run(case, strategy) for strategy in args.strategies for case in cases))
    report = {
        "created_at": datetime.now(timezone.utc).isoformat(), "answers": args.answers,
        "case_count": len(cases), "top_k": args.top_k, "strategies": args.strategies,
        "corpus_documents": len(available), "corpus_chunks": len(manifest),
        "dataset_sha256": hashlib.sha256(Path(args.dataset).read_bytes()).hexdigest(),
        "pipeline_sha256": hashlib.sha256((Path(__file__).parent / "app/services/answer_pipeline.py").read_bytes()).hexdigest(),
        "corpus_sha256": hashlib.sha256(json.dumps(manifest, ensure_ascii=False).encode()).hexdigest(),
        "models": {"embedding": settings.EMBEDDING_MODEL_NAME, "chat": settings.LLM_MODEL_NAME},
        "output_file": str(Path(args.output).resolve()), "results": results,
    }
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(report, args.report or str(Path(args.output).with_suffix(".md")))
    failed = sum(bool(row.get("error")) for row in results)
    print(f"Saved {len(results)} results ({failed} failed) to {args.output}", flush=True)
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", default=str(Path(__file__).parent / "evaluation/atlas_cases.jsonl"))
    parser.add_argument("--strategies", nargs="+", choices=["vector", "hybrid", "hybrid_rerank"], default=["vector", "hybrid"])
    parser.add_argument("--split", choices=["all", "dev", "holdout"], default="all")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--case-id", action="append", default=[], help="只复查指定 ID，可多次指定")
    parser.add_argument("--top-k", type=int, default=4)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--answers", action="store_true")
    parser.add_argument("--output", default="evaluation/results/baseline.json")
    parser.add_argument("--report")
    args = parser.parse_args()
    if args.top_k < 1 or args.concurrency < 1 or args.limit < 0:
        parser.error("top-k/concurrency 必须大于 0，limit 不能小于 0。")
    try:
        return asyncio.run(evaluate(args))
    except (ValueError, RuntimeError) as error:
        parser.exit(2, str(error) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
