"""Étape 8 (Answer Generation) : génération de la réponse via Groq API et citations."""

from typing import Dict, List

from langchain_core.messages import HumanMessage, SystemMessage

from src.config import (
    DEFAULT_TOP_K,
    INSUFFICIENT_INFO_MSG,
    SCORE_THRESHOLD,
)
from src.llm import Metrics, get_llm, invoke_llm
from src.prompt_builder import SYSTEM_PROMPT, build_prompt
from src.retriever import retrieve


def _extract_unique_sources(chunks: List[Dict]) -> List[Dict]:
    """Extrait la liste dédupliquée des sources (document + page) par ordre d'apparition."""
    seen = set()
    sources = []
    for chunk in chunks:
        key = (chunk["source"], int(chunk["page"]))
        if key not in seen:
            seen.add(key)
            sources.append(
                {
                    "source": chunk["source"],
                    "page": int(chunk["page"]),
                    "score": chunk["score"],
                }
            )
    return sources


def generate_answer(
    question: str,
    chunks: List[Dict] | None = None,
    k: int = DEFAULT_TOP_K,
    score_threshold: float = SCORE_THRESHOLD,
    history: List[Dict] | None = None,
    llm=None,
    metrics: Metrics | None = None,
) -> Dict:
    """Génère une réponse sourcée à partir du corpus via le LLM Groq.

    Applique un double garde-fou pour les questions hors corpus :
    1. Seuil minimal de similarité cosinus (`score_threshold`).
    2. Consigne stricte dans le prompt imposant de répondre
       "Information insuffisante dans le corpus" si le contexte ne suffit pas.

    Args:
        question: Question posée par l'utilisateur.
        chunks: Chunks optionnels déjà récupérés (sinon appelle retrieve()).
        k: Nombre de chunks à récupérer si chunks est None.
        score_threshold: Score minimal de similarité cosinus accepté.

    Returns:
        Dictionnaire contenant :
        - answer (str) : réponse générée ou message d'information insuffisante
        - sources (list[dict]) : sources (document + page) citées
        - chunks (list[dict]) : tous les chunks Top-k récupérés (pour le mode diagnostic)
        - insufficient (bool) : True si la question est considérée hors corpus
    """
    if chunks is None:
        chunks = retrieve(question, k=k)

    # Garde-fou 1 : aucun chunk ou meilleur score inférieur au seuil
    relevant_chunks = [c for c in chunks if c["score"] >= score_threshold]
    if not relevant_chunks:
        return {
            "answer": INSUFFICIENT_INFO_MSG,
            "sources": [],
            "chunks": chunks,
            "insufficient": True,
        }

    user_prompt = build_prompt(question, relevant_chunks, history=history)
    response = invoke_llm(
        llm or get_llm(),
        [SystemMessage(SYSTEM_PROMPT), HumanMessage(user_prompt)],
        metrics,
        "rag_classique",
    )
    answer_text = (response.content or "").strip()

    # Garde-fou 2 : si le LLM indique que l'information est insuffisante, ne pas inventer de sources
    normalized = answer_text.lower().strip(" .!\"'")
    if normalized.startswith(INSUFFICIENT_INFO_MSG.lower()):
        return {
            "answer": INSUFFICIENT_INFO_MSG,
            "sources": [],
            "chunks": chunks,
            "insufficient": True,
        }

    sources = _extract_unique_sources(relevant_chunks)
    return {
        "answer": answer_text,
        "sources": sources,
        "chunks": chunks,
        "insufficient": False,
    }
