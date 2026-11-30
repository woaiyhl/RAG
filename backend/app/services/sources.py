"""Stable chunk identities and per-answer citation numbering."""
import hashlib
import re


def chunk_identity(document):
    metadata = document.metadata
    identity = "\n".join(str(value) for value in [
        metadata.get("file_id", metadata.get("source", "")),
        metadata.get("page", ""), document.page_content,
    ])
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:20]


def source_list(documents):
    result = []
    for index, document in enumerate(documents, 1):
        metadata = dict(document.metadata)
        metadata["chunk_id"] = metadata.get("chunk_id") or chunk_identity(document)
        web = metadata.get("type") == "web_search"
        result.append({
            "citation_id": index, "chunk_id": metadata["chunk_id"],
            "type": "web" if web else "file",
            "title": metadata.get("title" if web else "filename", "未知来源"),
            "url": metadata.get("source") if web else None,
            "content": document.page_content, "metadata": metadata,
        })
    return result


def citation_context(sources):
    blocks = []
    for source in sources:
        page = source["metadata"].get("page")
        page_label = f"，第 {page + 1} 页" if isinstance(page, int) else ""
        blocks.append(f"[{source['citation_id']}] {source['title']}{page_label}\n{source['content']}")
    return "\n\n".join(blocks)


def cited_numbers(answer):
    # Code examples and pre-existing Markdown links are not prose citations.
    prose = re.sub(r"(`{3,}|~{3,})[^\n]*\n.*?(?:\n\1|$)", "", answer, flags=re.S)
    prose = re.sub(r"`+[^`]*`+", "", prose)
    return [int(value) for value in re.findall(r"(?<!!)\[(\d+)\](?!\()", prose)]
