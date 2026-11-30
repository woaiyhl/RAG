"""Deterministic metrics with explicit scope; none imply factual correctness."""
from app.services.sources import cited_numbers


def document_metrics(retrieved, expected, top_k=4):
    if not expected:
        return {"recall_at_1": None, "recall_at_k": None, "mrr": None}
    ranked = list(dict.fromkeys(retrieved))
    relevant = set(expected)
    first = next((index + 1 for index, name in enumerate(ranked[:top_k]) if name in relevant), None)
    return {
        "recall_at_1": len(set(ranked[:1]) & relevant) / len(relevant),
        "recall_at_k": len(set(ranked[:top_k]) & relevant) / len(relevant),
        "mrr": 1 / first if first else 0.0,
    }


def citation_metrics(answer, sources):
    numbers = cited_numbers(answer)
    allowed = {source["citation_id"] for source in sources if isinstance(source.get("citation_id"), int)}
    return {
        "citation_id_validity": sum(number in allowed for number in numbers) / len(numbers) if numbers else None,
        "citation_count": len(numbers),
    }


def average(values):
    measured = [value for value in values if isinstance(value, (int, float))]
    return sum(measured) / len(measured) if measured else None
