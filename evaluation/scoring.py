"""Notation déterministe des réponses (faits attendus, refus, sources)."""

import re
import unicodedata

REFUSAL_MARKERS = ("information insuffisante", "hors périmètre", "hors perimetre")


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text.casefold()).replace("’", "'")
    return re.sub(r"\s+", " ", text)


def score_answer(question: dict, result: dict) -> dict:
    """Retourne coverage (0..1), success, refused et le respect des sources requises."""
    answer = _fold(result.get("answer", ""))
    failed = result.get("status") in ("error", "blocked")
    refused = answer.startswith(REFUSAL_MARKERS)
    if question.get("expected_refusal"):
        good = refused and not failed
        return {"coverage": float(good), "success": good, "refused": refused, "sources_ok": True}

    groups = question.get("expected", [])
    hits = 0 if failed else sum(any(_fold(option) in answer for option in group) for group in groups)
    coverage = hits / len(groups) if groups else 0.0
    cited_types = {s["type"] for s in result.get("sources", []) if s["ref"] in result.get("cited", [])}
    # Une réponse factuelle qu'aucune source consultée ne soutient n'est pas un succès.
    grounded = bool(result.get("sources"))
    sources_ok = grounded and set(question.get("requires_sources", [])) <= cited_types
    return {"coverage": round(coverage, 3), "success": coverage == 1.0 and sources_ok,
            "refused": refused, "sources_ok": sources_ok}
