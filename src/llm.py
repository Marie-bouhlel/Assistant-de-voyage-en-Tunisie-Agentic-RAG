"""Accès au LLM (LangChain + Groq) avec gestion des quotas et métriques."""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field

from langchain_core.messages import HumanMessage

from src.config import LLM_MAX_RETRY_WAIT, LLM_MAX_TOKENS, LLM_MODEL_NAME, LLM_TEMPERATURE


class LLMError(RuntimeError):
    """Erreur d'appel au LLM présentable à l'utilisateur."""


class MalformedOutput(LLMError):
    """Le modèle a produit une sortie rejetée par l'API, même après correction demandée."""

    def __init__(self, message: str, failed_generation: str = ""):
        super().__init__(message)
        self.failed_generation = failed_generation


CORRECTION = ("Ta sortie précédente a été rejetée car mal formée. Respecte exactement le format demandé : "
              "appel d'outil avec un JSON valide si un outil t'est fourni, sinon texte ou JSON sans appel d'outil.")

_MALFORMED_CODES = ("tool_use_failed", "json_validate_failed", "output_parse_failed")


def _failed_generation(exc: Exception) -> str:
    body = getattr(exc, "body", None)
    error = body.get("error", body) if isinstance(body, dict) else {}
    return str(error.get("failed_generation", "")) if isinstance(error, dict) else ""


class QuotaExceeded(LLMError):
    """Quota Groq épuisé pour une durée trop longue pour attendre."""


@dataclass
class Metrics:
    """Compteurs d'une question : appels LLM, tokens et attentes imposées par le quota."""

    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    wait_seconds: float = 0.0
    steps: list = field(default_factory=list)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def as_dict(self) -> dict:
        return {
            "llm_calls": self.llm_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "wait_seconds": round(self.wait_seconds, 2),
            "steps": list(self.steps),
        }


def get_llm(model: str | None = None, max_tokens: int = LLM_MAX_TOKENS):
    """Construit le modèle de chat LangChain."""
    from langchain_groq import ChatGroq

    model = model or LLM_MODEL_NAME
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key.startswith("votre_cle"):
        raise LLMError(
            "Clé GROQ_API_KEY absente ou non configurée. "
            "Copiez .env.example vers .env et renseignez votre clé API Groq."
        )
    params = {
        "model": model,
        "temperature": LLM_TEMPERATURE,
        "max_tokens": max_tokens,
        "max_retries": 0,  # les reprises sont gérées par invoke_llm (attentes mesurées)
        "timeout": 60,
        "api_key": api_key,
    }
    if "gpt-oss" in model:
        params["reasoning_effort"] = "low"
    elif "qwen" in model:
        params["reasoning_effort"] = "none"
    return ChatGroq(**params)


def _retry_after(exc: Exception) -> float:
    """Durée d'attente demandée par l'API lors d'un dépassement de quota."""
    response = getattr(exc, "response", None)
    header = response.headers.get("retry-after") if response is not None else None
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    match = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m(?!s))?([\d.]+)?s", str(exc))
    if match:
        hours, minutes, seconds = match.groups()
        return int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(seconds or 0)
    return 20.0


def invoke_llm(llm, messages, metrics: Metrics | None = None, step: str = "llm"):
    """Appelle le LLM, gère les limites de débit et comptabilise les tokens."""
    metrics = metrics if metrics is not None else Metrics()
    malformed = 0
    rate_limited = 0
    while True:
        started = time.perf_counter()
        try:
            response = llm.invoke(messages)
            break
        except Exception as exc:  # classification par nom : indépendant du fournisseur
            name = type(exc).__name__
            text = str(exc)
            if name == "RateLimitError":
                delay = _retry_after(exc)
                rate_limited += 1
                if delay > LLM_MAX_RETRY_WAIT or rate_limited > 6:
                    raise QuotaExceeded(
                        f"Quota Groq atteint : réessayez dans environ {int(delay // 60) + 1} min "
                        "ou changez de modèle via la variable LLM_MODEL."
                    ) from exc
                time.sleep(delay + 1)
                metrics.wait_seconds += time.perf_counter() - started
            elif any(code in text for code in _MALFORMED_CODES):
                metrics.llm_calls += 1  # l'appel rejeté compte dans le quota
                if malformed >= 2:
                    raise MalformedOutput("Le modèle a produit une réponse mal formée.",
                                          _failed_generation(exc)) from exc
                if not malformed:  # une reprise à l'identique échoue souvent : on corrige la consigne
                    messages = [*messages, HumanMessage(CORRECTION)]
                malformed += 1
            elif name in ("APIConnectionError", "APITimeoutError", "InternalServerError") and malformed < 2:
                malformed += 1
                time.sleep(2)
            else:
                raise LLMError(f"Appel au modèle impossible ({name}) : {text[:300]}") from exc

    usage = getattr(response, "usage_metadata", None) or {}
    metrics.llm_calls += 1
    metrics.input_tokens += int(usage.get("input_tokens", 0))
    metrics.output_tokens += int(usage.get("output_tokens", 0))
    metrics.steps.append(
        {"step": step, "input_tokens": usage.get("input_tokens", 0),
         "output_tokens": usage.get("output_tokens", 0)}
    )
    return response
