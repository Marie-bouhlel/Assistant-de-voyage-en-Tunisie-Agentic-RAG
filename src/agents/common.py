"""État partagé et nœuds communs aux deux architectures."""

from __future__ import annotations

import json
import operator
import re
from dataclasses import dataclass, field
from typing import Annotated, Any, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage

from src import guardrails
from src.agents import prompts
from src.config import MAX_REVISIONS, MEMORY_WINDOW
from src.llm import LLMError, Metrics, invoke_llm
from src.tools import OK, SourceRegistry, ToolSettings, execute_tool
from src.tracing import Tracer

OBSERVATION_CHARS = 4200


@dataclass
class AgentContext:
    """Objets d'exécution d'une question (non persistés dans l'état du graphe)."""

    llm: Any
    tool_names: list
    settings: ToolSettings = field(default_factory=ToolSettings)
    metrics: Metrics = field(default_factory=Metrics)
    tracer: Tracer = field(default_factory=Tracer)
    registry: SourceRegistry = field(default_factory=SourceRegistry)
    reflection: bool = True


class AgentState(TypedDict, total=False):
    # Mémoire conversationnelle : conservée d'un tour à l'autre par le checkpointer
    history: Annotated[list, operator.add]
    # Champs propres à la question en cours (réinitialisés par guard_input)
    question: str
    scratch: list
    observations: list
    iterations: int
    tool_calls: int
    revisions: int
    feedback: str
    queue: list
    draft: str
    status: str
    route: str
    answer: str
    suggestions: list
    cited: list
    invalid_citations: list


def context_of(config) -> AgentContext:
    return config["configurable"]["ctx"]


def format_history(history: list) -> str:
    lines = [f"{m['role']}: {m['content'][:500]}" for m in (history or [])[-MEMORY_WINDOW:]]
    return "\n".join(lines) or "(début de la conversation)"


def format_observations(observations: list) -> str:
    if not observations:
        return "(aucune observation)"
    return "\n\n".join(
        f"### {o['tool']} — statut : {o['status']}\n{o['content'][:OBSERVATION_CHARS]}" for o in observations
    )


def question_block(state: AgentState) -> str:
    block = f"Historique récent :\n{format_history(state.get('history'))}\n\nQuestion : {state['question']}"
    if state.get("feedback"):
        block += f"\n\nLe vérificateur demande de compléter : {state['feedback']}"
    return block


def run_tool_call(ctx: AgentContext, actor: str, name: str, args: dict, observations: list) -> dict:
    """Exécute un outil et trace l'action, l'observation et l'éventuelle reformulation."""
    if any(o["tool"] == name and o["status"] != OK for o in observations):
        ctx.tracer.log("reformulation", actor, f"Nouvelle tentative avec {name}", args=args)
    ctx.tracer.log("action", actor, f"Appel de {name}", args=args)
    result = execute_tool(name, args, ctx.registry, ctx.settings, ctx.tool_names)
    ctx.tracer.log("observation", name, result.content[:600], status=result.status)
    return {"tool": name, "args": args, "status": result.status, "content": result.content}


def synthesize(ctx: AgentContext, state: AgentState) -> str:
    """Rédige une réponse à partir des observations (sans outils)."""
    response = invoke_llm(ctx.llm, [
        SystemMessage(prompts.synthesis_system()),
        HumanMessage(f"{question_block(state)}\n\nObservations :\n{format_observations(state.get('observations'))}"),
    ], ctx.metrics, "synthese")
    ctx.tracer.log("synthesis", "Synthèse", "Réponse rédigée à partir des observations")
    return response.content or ""


def parse_json(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text or "", flags=re.DOTALL)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def guard_input_node(state: AgentState, config) -> dict:
    ctx = context_of(config)
    verdict = guardrails.check_input(state["question"])
    fresh = {"scratch": [], "observations": [], "iterations": 0, "tool_calls": 0, "revisions": 0,
             "feedback": "", "queue": [], "draft": "", "answer": "", "suggestions": [],
             "cited": [], "invalid_citations": [], "status": "ok", "route": "continue"}
    if not verdict["allowed"]:
        ctx.tracer.log("guardrail", "Garde-fou d'entrée", f"Demande bloquée ({verdict['rule']})")
        return {**fresh, "draft": verdict["message"], "status": "blocked", "route": "blocked"}
    ctx.tracer.log("guardrail", "Garde-fou d'entrée", "Demande acceptée")
    return fresh


def reflect_node(state: AgentState, config) -> dict:
    """Vérifie le brouillon contre les observations ; corrige ou relance une recherche."""
    ctx = context_of(config)
    observations = state.get("observations") or []
    draft = state.get("draft", "")
    if not ctx.reflection or not observations:
        ctx.tracer.log("reflection", "Vérificateur", "Ignorée (aucune observation à vérifier)"
                       if ctx.reflection else "Désactivée")
        return {"route": "finalize"}

    _, _, invalid = guardrails.validate_citations(guardrails.normalize_answer(draft), ctx.registry.sources)
    warning = f"\n\nCitations inexistantes détectées : {', '.join(invalid)}" if invalid else ""
    llm = ctx.llm.bind(response_format={"type": "json_object"})
    try:
        response = invoke_llm(llm, [
            SystemMessage(prompts.REFLECTION_SYSTEM),
            HumanMessage(f"{question_block(state)}\n\nObservations :\n{format_observations(observations)}"
                         f"\n\nBrouillon :\n{draft}{warning}"),
        ], ctx.metrics, "reflection")
    except LLMError as exc:
        ctx.tracer.log("error", "Vérificateur", f"Vérification impossible : {exc}")
        return {"route": "finalize"}

    verdict = parse_json(response.content) or {"verdict": "ok", "problemes": ["verdict illisible"]}
    decision = verdict.get("verdict", "ok")
    problems = "; ".join(str(p) for p in verdict.get("problemes") or [])
    ctx.tracer.log("reflection", "Vérificateur", f"Verdict : {decision}" + (f" — {problems}" if problems else ""))

    if decision == "chercher" and state.get("revisions", 0) < MAX_REVISIONS and verdict.get("recherche_manquante"):
        return {"route": "search_more", "feedback": str(verdict["recherche_manquante"]),
                "revisions": state.get("revisions", 0) + 1}
    corrected = verdict.get("reponse_corrigee")
    if decision == "corriger" and isinstance(corrected, str) and corrected.strip():
        _, suggestions_old = guardrails.split_suggestions(draft)
        if suggestions_old and "SUGGESTIONS" not in corrected:
            corrected += f"\n<!--SUGGESTIONS:{json.dumps(suggestions_old, ensure_ascii=False)}-->"
        return {"route": "finalize", "draft": corrected}
    return {"route": "finalize"}


def finalize_node(state: AgentState, config) -> dict:
    """Garde-fous de sortie puis mise à jour de la mémoire conversationnelle."""
    ctx = context_of(config)
    text = guardrails.redact_secrets(guardrails.normalize_answer(state.get("draft", "")))
    text, suggestions = guardrails.split_suggestions(text)
    text = guardrails.sanitize_links(text, {s["url"] for s in ctx.registry.sources if s.get("url")})
    text, cited, invalid = guardrails.validate_citations(text, ctx.registry.sources)
    status = state.get("status", "ok")
    if guardrails.contains_program_code(state.get("draft", "")):
        ctx.tracer.log("guardrail", "Garde-fou de sortie", "Code informatique retiré (hors périmètre)")
        text, cited, invalid = guardrails.OUT_OF_SCOPE_MESSAGE, [], []
    if not text:
        text, status = "Je n'ai pas pu produire de réponse fiable. Reformulez votre question.", "error"
    if text.startswith(guardrails.OUT_OF_SCOPE_PREFIX):
        status, suggestions = "out_of_scope", []
    elif text.lower().startswith("information insuffisante"):
        status, suggestions = "insufficient", []
    if invalid:
        ctx.tracer.log("guardrail", "Garde-fou de sortie", f"Citations inventées retirées : {', '.join(invalid)}")
    answer = text
    if status == "ok" and ctx.registry.sources and not cited:
        consulted = ", ".join(s["ref"] for s in ctx.registry.sources[:4])
        answer += f"\n\n_Sources consultées (non citées dans le texte) : {consulted}._"
        ctx.tracer.log("guardrail", "Garde-fou de sortie", "Réponse sans citation : sources consultées ajoutées")
    ctx.tracer.log("final", "Garde-fou de sortie", f"Réponse validée ({status}), {len(cited)} citation(s)")
    return {
        "answer": answer, "suggestions": suggestions, "status": status, "cited": cited,
        "invalid_citations": invalid,
        "history": [{"role": "user", "content": state["question"][:1000]},
                    {"role": "assistant", "content": answer}],
    }
