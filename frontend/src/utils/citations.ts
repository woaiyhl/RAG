// A remark transformer: only prose text is eligible, so code and links stay intact.
interface MarkdownNode {
  type: string;
  value?: string;
  url?: string;
  children?: MarkdownNode[];
}

export function citationLinks(ids: number[]) {
  const allowed = new Set(ids);
  return () => (tree: MarkdownNode) => {
    function transform(node: MarkdownNode) {
      if (!node.children || ["code", "inlineCode", "link", "linkReference"].includes(node.type)) return;
      node.children = node.children.flatMap(child => {
        if (child.type !== "text" || !child.value) {
          transform(child);
          return [child];
        }
        const text = child.value;
        const parts: MarkdownNode[] = [];
        let offset = 0;
        for (const match of text.matchAll(/\[(\d+)\]/g)) {
          const id = Number(match[1]);
          if (!allowed.has(id)) continue;
          const start = match.index!;
          if (start > offset) parts.push({ type: "text", value: text.slice(offset, start) });
          parts.push({ type: "link", url: `#citation-${id}`, children: [{ type: "text", value: `[${id}]` }] });
          offset = start + match[0].length;
        }
        if (!parts.length) return [child];
        if (offset < text.length) parts.push({ type: "text", value: text.slice(offset) });
        return parts;
      });
    }
    transform(tree);
  };
}
