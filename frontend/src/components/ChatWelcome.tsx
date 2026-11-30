import { ArrowUpRight, BookOpen } from "lucide-react";
import type { RuntimeConfig } from "../context/RuntimeConfig";

export function ChatWelcome({ config, onQuestion }: { config: RuntimeConfig; onQuestion: (query: string) => void }) {
  return <section className="chat-welcome" aria-labelledby="welcome-title">
    <div className="welcome-icon"><BookOpen size={28} /></div>
    <p className="welcome-eyebrow">RAG KNOWLEDGE</p>
    <h2 id="welcome-title">从一个好问题开始。</h2>
    <p>{config.demo_mode ? config.knowledge_ready
      ? "已准备 Atlas 服务的架构、发布与故障资料。选一个问题，看看文档如何变成答案。"
      : "示例知识库尚未准备完成，请管理员完成初始化后刷新页面。"
      : "上传接口文档、部署手册或团队资料，然后围绕它们提问。"}</p>
    {config.mock_mode && <div className="demo-notice">当前为模拟交互：回答为固定示例，未调用大模型。</div>}
    <div className="sample-questions">{config.sample_questions.map((question, index) =>
      <button key={question} onClick={() => onQuestion(question)}><span className="sample-number">0{index + 1}</span><span>{question}</span><ArrowUpRight size={18} /></button>
    )}</div>
    {config.demo_mode && config.visitor_daily_limit !== null && <p className="welcome-footnote">示例资料只读 · 本浏览器会话独立 · 每日最多 {config.visitor_daily_limit} 次提问</p>}
  </section>;
}
