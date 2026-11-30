import { useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { unwrapAssistantMarkdown } from "../utils/markdown";
import { citationLinks } from "../utils/citations";
import type { RagSource } from "../types/rag";

export function AnswerContent({ content, sources, onCitation }: {
  content: string;
  sources?: Array<RagSource | string>;
  onCitation: (id: number) => void;
}) {
  const plugin = useMemo(() => citationLinks((sources || []).flatMap(source =>
    typeof source === "object" && typeof source.citation_id === "number" ? [source.citation_id] : []
  )), [sources]);

  return <ReactMarkdown className="prose prose-sm max-w-none" remarkPlugins={[remarkGfm, plugin]}
    components={{ a: ({ href, children }) => {
      const citation = href?.match(/^#citation-(\d+)$/);
      return citation ? <button className="citation-link" aria-label={`查看引用 ${citation[1]}`} onClick={() => onCitation(Number(citation[1]))}>{children}</button>
        : <a href={href}>{children}</a>;
    } }}>
    {unwrapAssistantMarkdown(content) || "本次请求未返回回答，请重新生成。"}
  </ReactMarkdown>;
}
