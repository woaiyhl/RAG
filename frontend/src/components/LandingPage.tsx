import { ArrowRight, BookOpen, Check, FileText, Github, Layers3, MessageSquare, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { useRuntimeConfig } from "../context/RuntimeConfig";

const repository = "https://github.com/woaiyhl/RAG";
const features = [
  { icon: Search, number: "01", title: "从资料里找答案", text: "结合语义检索与中文关键词检索，找回与问题相关的文档片段。" },
  { icon: MessageSquare, number: "02", title: "接着上下文追问", text: "多轮对话理解上下文，流式呈现回答，保留会话与来源。" },
  { icon: BookOpen, number: "03", title: "打开原文，核对依据", text: "查看参考片段，打开对应文档，让答案的依据看得见。" },
];

export default function LandingPage() {
  const { config, error } = useRuntimeConfig();
  const mode = error ? "问答服务暂不可用" : !config ? "正在连接问答服务" : config.mock_mode
    ? "交互演示 · 模拟回答" : config.demo_mode ? "公开演示 · 真实模型" : "自用工作台";

  return (
    <div className="portfolio-page">
      <a className="skip-link" href="#main">跳到主要内容</a>
      <header className="portfolio-nav">
        <Link to="/" className="portfolio-brand"><span className="brand-mark"><Layers3 size={21} /></span>RAG Knowledge</Link>
        <nav aria-label="主导航">
          <a className="nav-secondary" href="#workflow">如何工作</a>
          <a href={repository} target="_blank" rel="noreferrer" aria-label="在 GitHub 查看源码"><Github size={18} /><span className="nav-secondary">源码</span></a>
          <Link className="nav-cta" to="/chat">进入工作台<ArrowRight size={16} /></Link>
        </nav>
      </header>

      <main id="main">
        <section className="portfolio-hero" aria-labelledby="hero-title">
          <div className="hero-copy">
            <div className="hero-eyebrow"><span />面向研发团队的知识助手</div>
            <h1 id="hero-title">让团队文档，<br />成为随时可问的<span>知识。</span></h1>
            <p className="hero-description">从接口说明到部署手册，把分散的资料连接起来。用自然语言提问，在对话中追问，回到原文核对。</p>
            <div className="hero-actions">
              <Link className="primary-link" to="/chat">开始体验<ArrowRight size={18} /></Link>
              <a className="secondary-link" href={repository} target="_blank" rel="noreferrer"><Github size={18} />查看项目源码</a>
            </div>
            <p className="hero-mode" role="status"><span className={error ? "status-dot status-off" : "status-dot"} />{mode}</p>
            {config?.demo_mode && <p className="hero-note">预置虚构的 Atlas 服务资料，无需上传即可体验。</p>}
          </div>

          <div className="hero-preview" aria-label="问答效果示意，并非实时生成结果">
            <div className="preview-bar"><span><span className="preview-dot" />Atlas 团队知识库</span><span>效果示意</span></div>
            <div className="preview-documents"><FileText size={15} />架构说明<span />发布手册<span />故障记录</div>
            <div className="preview-question">发布后出现 502，应该先检查什么？</div>
            <div className="preview-answer">
              <span className="answer-avatar"><Layers3 size={18} /></span>
              <div><p className="answer-label">结合故障记录与发布手册</p><p>先检查网关和后端日志，再确认后端健康接口、容器网络与转发端口。</p>
                <div className="preview-check"><Check size={15} />修复后重新验证问答和原文引用。</div>
                <div className="preview-citation"><FileText size={14} />atlas-incidents.md<span>参考片段</span></div>
              </div>
            </div>
            <div className="preview-input">继续追问：如果需要回滚呢？<span><ArrowRight size={16} /></span></div>
          </div>
        </section>

        <section className="portfolio-features" id="workflow" aria-label="从检索到核对的工作流程">
          {features.map(({ icon: Icon, number, title, text }) => <article key={number}>
            <div className="feature-top"><Icon size={23} /><span>{number}</span></div><h2>{title}</h2><p>{text}</p>
          </article>)}
        </section>

        <section className="portfolio-bottom">
          <div><p>一个完整的 AI 全栈实践</p><span>React · TypeScript · FastAPI · LangChain · Chroma · Docker</span></div>
          <a href={`${repository}#readme`} target="_blank" rel="noreferrer">阅读架构与实现<ArrowRight size={17} /></a>
        </section>
      </main>
      <footer className="portfolio-footer"><span>RAG Knowledge / 开源个人项目</span><span>答案可能有误，请结合引用原文核对。</span></footer>
    </div>
  );
}
