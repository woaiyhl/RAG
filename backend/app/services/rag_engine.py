from app.services.chat_model import CompatibleChatOpenAI as ChatOpenAI
from langchain_community.llms import FakeListLLM
from langchain.chains import RetrievalQA
from langchain_core.documents import Document
from app.services.vector_store import VectorStoreService
from app.services.rerank import RerankService
from app.core.config import settings


class RAGEngine:
    def demo_mock_answer(self, query):
        """Clearly labelled UI preview using the same public documents as the live demo."""
        from app.core.database import SessionLocal
        from app.models.document import DocumentModel
        with SessionLocal() as db:
            records = db.query(DocumentModel).filter_by(status="processed").all()
            sources = []
            for record in records:
                path = settings.DATA_DIRECTORY / "uploads" / f"{record.id}_{record.filename}"
                if path.exists():
                    sources.append(Document(page_content=path.read_text(encoding="utf-8"),
                                            metadata={"file_id": str(record.id), "filename": record.filename}))
        if "502" in query:
            answer = "先查看 Nginx 与后端日志并核对版本，再从网关检查后端健康接口，随后检查容器网络、转发地址和监听端口。如果健康接口正常但问答失败，继续检查模型服务配置。修复后重复问答和引用验收，必要时按发布手册回滚。"
        elif "备份" in query or "回滚" in query:
            answer = "暂停写入后，将 SQLite、Chroma 索引和上传文件作为同一批次备份。回滚时切回已验证版本；涉及数据格式变更时，恢复同一批次的数据，再验证健康接口、历史会话、文档预览和问答。"
        elif "发布" in query:
            answer = "发布前检查测试和构建结果、模型配置，并备份数据库、索引和原文；记录当前版本。发布后检查健康接口，再执行一次真实问答并核对引用。"
        else:
            answer = "这是交互演示的固定回复。公开资料涵盖 Atlas 的架构、发布、备份与 502 排查；本模式未执行真实模型推理，请切换至配置好模型服务的真实演示来验证回答质量。"
        return {"result": f"【模拟回答 · 未调用大模型】\n\n{answer}", "source_documents": sources}

    def __init__(self, *, model_name=None, max_retries=None):
        if settings.DEMO_MODE and not settings.USE_MOCK_RAG and not settings.is_api_key_valid():
            raise ValueError("真实演示的模型服务未配置，请管理员检查服务端配置。")
        self.vector_store_service = VectorStoreService()
        self.rerank_service = RerankService()
        # Initialize LLM
        if settings.USE_MOCK_RAG:
            self.llm = FakeListLLM(responses=["这是一个模拟的回答。"])
        elif not settings.is_api_key_valid():
            self.llm = FakeListLLM(
                responses=[
                    "【配置错误】\n检测到 API Key 未配置或无效。\n\n请打开 backend/.env 文件，将 OPENAI_API_KEY 替换为您真实的 API Key。\n如果您还没有 Key，请访问 https://cloud.siliconflow.cn/ 免费申请。"
                ]
            )
        else:
            self.llm = ChatOpenAI(
                model_name=model_name or settings.LLM_MODEL_NAME,
                temperature=0,
                openai_api_key=settings.OPENAI_API_KEY,
                openai_api_base=settings.OPENAI_API_BASE,
                extra_body=(
                    {"enable_thinking": settings.LLM_ENABLE_THINKING}
                    if settings.LLM_ENABLE_THINKING is not None else None
                ),
                timeout=60,
                max_tokens=settings.DEMO_MAX_OUTPUT_TOKENS if settings.DEMO_MODE else None,
                **({"max_retries": max_retries} if max_retries is not None else {}),
            )

    def get_answer(self, query: str) -> dict:
        """Get answer from RAG pipeline (Synchronous)."""
        if settings.USE_MOCK_RAG:
            # Simple keyword matching for better mock experience
            mock_answer = ""
            if "金额" in query or "多少钱" in query or "价格" in query:
                mock_answer = "根据文档显示，该项目的总金额预算为 500,000 元，其中首期款项占比 30%。具体明细请参考财务附录表 B。"
            elif "RAG" in query.upper() or "优势" in query:
                mock_answer = "RAG (Retrieval-Augmented Generation) 的核心优势在于能利用外部知识库增强 LLM 的准确性，有效减少幻觉，并支持私有数据的即时更新。"
            else:
                mock_answer = f"这是一个模拟回答。您询问了“{query}”，但由于当前运行在 Mock 模式且未匹配到预设关键词，我无法从文档中提取具体答案。\n\n请尝试询问“金额”或“RAG优势”来查看不同的模拟效果，或配置真实的 API Key 以启用完整功能。"

            return {
                "result": f"【模拟模式】\n\n{mock_answer}\n\n(此回答仅用于演示 UI 交互，未消耗 Token)",
                "source_documents": [
                    Document(
                        page_content=f"模拟检索片段：关于 '{query}' 的相关文档内容...",
                        metadata={"source": "demo_doc.pdf", "page": 1},
                    ),
                    Document(
                        page_content="系统配置：当前为演示模式 (Mock Mode)...",
                        metadata={"source": "config.txt", "page": 0},
                    ),
                ],
            }

        retriever = self.vector_store_service.get_retriever(search_type="hybrid", k=4)

        qa_chain = RetrievalQA.from_chain_type(
            llm=self.llm,
            chain_type="stuff",
            retriever=retriever,
            return_source_documents=True,
        )

        result = qa_chain.invoke({"query": query})
        return result

    async def aget_answer(self, query: str, chat_history=None, answer_mode="auto", retrieval_strategy=None):
        from app.services.answer_pipeline import collect_answer
        return await collect_answer(self, query, chat_history, answer_mode, retrieval_strategy)

    async def aretrieve_documents(self, query: str, strategy=None, top_k=None):
        from app.services.answer_pipeline import retrieve_documents
        return await retrieve_documents(self, query, strategy, top_k)

    async def astream_answer_generator(self, query: str, chat_history=None, answer_mode="auto", retrieval_strategy=None):
        from app.services.answer_pipeline import stream_answer
        async for event in stream_answer(self, query, chat_history, answer_mode, retrieval_strategy):
            yield event
