import { useEffect, useMemo, useRef, useState } from "react";
import { Drawer } from "antd";
import { BookOpen, ChevronDown, ExternalLink, FileText, Globe } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { RagSource } from "../types/rag";

interface ReferenceSidebarProps {
  isOpen: boolean;
  onClose: () => void;
  sources: Array<RagSource | string>;
  query?: string;
  selectedCitationId?: number;
  onViewDocument?: (file: { fileId: string; filename: string; highlight?: string; page?: number }) => void;
}

function parseSource(raw: RagSource | string, index: number) {
  let source: RagSource;
  if (typeof raw === "string") {
    const web = raw.match(/^【Web搜索】(.*?)\n链接: (.*?)\n摘要: (.*)/s);
    source = web ? { type: "web", title: web[1], url: web[2], content: web[3] }
      : { type: "file", title: "本地知识库文档", content: raw };
  } else source = raw;
  const page = source.metadata?.page;
  return {
    ...source, citationId: source.citation_id ?? index + 1,
    title: source.title || "未知来源", content: source.content || "",
    page: page !== undefined && Number.isInteger(Number(page)) ? Number(page) + 1 : undefined,
    fileId: source.metadata?.file_id,
    url: source.url && /^https?:\/\//i.test(source.url) ? source.url : undefined,
  };
}

export function ReferenceSidebar({ isOpen, onClose, sources, selectedCitationId, onViewDocument }: ReferenceSidebarProps) {
  const parsed = useMemo(() => sources.map(parseSource), [sources]);
  const [expanded, setExpanded] = useState<number[]>([]);
  const selected = useRef<HTMLElement | null>(null);
  useEffect(() => {
    setExpanded(selectedCitationId !== undefined ? [selectedCitationId] : []);
    selected.current?.scrollIntoView({ block: "nearest" });
  }, [sources, selectedCitationId, isOpen]);

  return <Drawer open={isOpen} onClose={onClose} size={400} styles={{ wrapper: { maxWidth: "100vw" } }}
    title={<span className="inline-flex items-center gap-2"><BookOpen size={18} />参考来源 <span className="text-sm text-gray-500">{parsed.length} 处</span></span>}
    afterOpenChange={open => { if (open) selected.current?.scrollIntoView({ block: "nearest" }); }}>
    <p className="text-xs leading-6 text-gray-500 mb-4">编号与回答中的引用对应；未引用的片段仅作为检索参考。请打开原文核对具体内容。</p>
    <div className="space-y-4">{parsed.map(source => <article key={source.citationId}
      ref={source.citationId === selectedCitationId ? selected : undefined}
      data-citation-id={source.citationId}
      className={`source-card ${source.citationId === selectedCitationId ? "source-card-selected" : ""}`}>
      <button className="source-card-title" aria-expanded={expanded.includes(source.citationId)} onClick={() =>
        setExpanded(previous => previous.includes(source.citationId) ? previous.filter(id => id !== source.citationId) : [...previous, source.citationId])}>
        <span className="source-number">[{source.citationId}]</span><span className="min-w-0 truncate" title={source.title}>{source.title}</span>
        <ChevronDown size={16} className={`ml-auto shrink-0 ${expanded.includes(source.citationId) ? "rotate-180" : ""}`} />
      </button>
      <p className="flex items-center gap-1 text-xs text-gray-500 mt-2 mb-3">{source.type === "web" ? <Globe size={13} /> : <FileText size={13} />}
        {source.type === "web" ? "网络资料" : "知识库资料"}{source.page !== undefined ? ` · 第 ${source.page} 页` : ""}
        {typeof source.metadata?.retrieval_rank === "number" && <span className="ml-auto">检索顺序 {source.metadata.retrieval_rank}</span>}
      </p>
      <div className={`prose prose-sm max-w-none text-gray-600 ${expanded.includes(source.citationId) ? "" : "max-h-32 overflow-hidden"}`}>
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{source.content}</ReactMarkdown>
      </div>
      <div className="mt-3 pt-2 border-t border-gray-100 flex justify-end">
        {source.type === "web" && source.url && <a className="source-action" href={source.url} target="_blank" rel="noreferrer">打开网页<ExternalLink size={14} /></a>}
        {source.type !== "web" && source.fileId && <button className="source-action" onClick={() => onViewDocument?.({
          fileId: String(source.fileId), filename: source.title, highlight: source.content, page: source.page,
        })}>查看原文<FileText size={14} /></button>}
      </div>
    </article>)}</div>
  </Drawer>;
}
