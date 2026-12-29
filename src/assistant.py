"""Façade unique : RAG classique, Single-Agent et Multi-Agent avec la même interface."""

from __future__ import annotations

import time
import uuid

from langgraph.checkpoint.memory import MemorySaver

from src import guardrails
from src.agents.common import AgentContext
from src.agents.multi import build_multi_agent
from src.agents.single import build_single_agent
from src.config import AGENT_TOP_K, DEFAULT_TOP_K, MEMORY_WINDOW, SCORE_THRESHOLD, SQL_DB_PATH
from src.llm import LLMError, Metrics, get_llm
from src.tools import TOOL_BUDGET, TOOL_DOCS, TOOL_SQL, TOOL_WEB, SourceRegistry, ToolSettings
from src.tracing import Tracer

ARCHITECTURES = ("classic", "single", "multi")
SOURCE_TOOLS = {"documents": TOOL_DOCS, "sql": TOOL_SQL, "web": TOOL_WEB}


class Assistant:
    def __init__(self, architecture: str = "single", llm=None, model: str | None = None,
                 sources: tuple = ("documents", "sql", "web"), planner: bool = True,
                 top_k: int | None = None, score_threshold: float = SCORE_THRESHOLD,
                 reflection: bool = True, db_path: str = str(SQL_DB_PATH), save_traces: bool = True,
                 checkpointer: MemorySaver | None = None):
        if architecture not in ARCHITECTURES:
            raise ValueError(f"Architecture inconnue : {architecture}")
        self.architecture = architecture
        self.llm = llm
        self.model = model
        self.tool_names = [SOURCE_TOOLS[s] for s in SOURCE_TOOLS if s in sources]
        if planner and "sql" in sources:
            self.tool_names.append(TOOL_BUDGET)
        if architecture != "classic" and not self.tool_names:
            raise ValueError("Activez au moins une source.")
        self.top_k = top_k or (DEFAULT_TOP_K if architecture == "classic" else AGENT_TOP_K)
        self.score_threshold = score_threshold
        self.reflection = reflection
        self.db_path = db_path
        self.save_traces = save_traces
        self.checkpointer = checkpointer or MemorySaver()
        self._classic_memory: dict[str, list] = {}
        self.graph = None
        if architecture == "single":
            self.graph = build_single_agent(self.checkpointer)
        elif architecture == "multi":
            self.graph = build_multi_agent(self.checkpointer)

    def history(self, thread_id: str) -> list:
        if self.graph is None:
            return list(self._classic_memory.get(thread_id, []))
        state = self.graph.get_state({"configurable": {"thread_id": thread_id}})
        return list(state.values.get("history", []))

    def reset(self, thread_id: str) -> None:
        self._classic_memory.pop(thread_id, None)
        self.checkpointer.delete_thread(thread_id)

    def ask(self, question: str, thread_id: str | None = None, on_event=None) -> dict:
        thread_id = thread_id or uuid.uuid4().hex
        metrics = Metrics()
        tracer = Tracer(on_event)
        registry = SourceRegistry()
        started = time.perf_counter()
        try:
            run = self._ask_classic if self.graph is None else self._ask_agentic
            result = run(question, thread_id, metrics, tracer, registry)
        except LLMError as exc:
            tracer.log("error", "Système", str(exc))
            result = self._failure(str(exc), registry)
        except Exception as exc:  # aucune trace technique brute pour l'utilisateur
            tracer.log("error", "Système", f"{type(exc).__name__}: {exc}")
            result = self._failure(f"Erreur interne pendant le traitement ({type(exc).__name__}). "
                                   "Consultez le journal des traces.", registry)
        wall = time.perf_counter() - started
        result.update({
            "question": question, "architecture": self.architecture, "thread_id": thread_id,
            "metrics": metrics.as_dict(), "wall_seconds": round(wall, 2),
            "latency_seconds": round(max(0.0, wall - metrics.wait_seconds), 2),
            "trace": tracer.events, "trace_id": tracer.trace_id,
        })
        if self.save_traces:
            tracer.save({"question": question, "architecture": self.architecture, "thread_id": thread_id,
                         "answer": result["answer"], "status": result["status"],
                         "sources": [{k: v for k, v in s.items() if k != "text"} for s in result["sources"]],
                         "metrics": result["metrics"]})
        return result

    @staticmethod
    def _failure(message: str, registry: SourceRegistry) -> dict:
        return {"answer": message, "status": "error", "sources": registry.sources, "cited": [],
                "invalid_citations": [], "suggestions": [], "observations": []}

    def _ask_agentic(self, question, thread_id, metrics, tracer, registry) -> dict:
        # Une demande bloquée par les garde-fous ne doit nécessiter ni clé ni modèle.
        llm = self.llm or (get_llm(self.model) if guardrails.check_input(question)["allowed"] else None)
        ctx = AgentContext(
            llm=llm, tool_names=list(self.tool_names),
            settings=ToolSettings(top_k=self.top_k, score_threshold=self.score_threshold, db_path=self.db_path),
            metrics=metrics, tracer=tracer, registry=registry, reflection=self.reflection,
        )
        config = {"configurable": {"thread_id": thread_id, "ctx": ctx}, "recursion_limit": 30}
        state = self.graph.invoke({"question": question}, config)
        return {"answer": state["answer"], "status": state["status"], "sources": registry.sources,
                "cited": state["cited"], "invalid_citations": state["invalid_citations"],
                "suggestions": state["suggestions"], "observations": state.get("observations", [])}

    def _ask_classic(self, question, thread_id, metrics, tracer, registry) -> dict:
        """RAG du mini-projet précédent : retrieval puis une génération."""
        from src.generator import generate_answer
        from src.retriever import retrieve

        verdict = guardrails.check_input(question)
        if not verdict["allowed"]:
            tracer.log("guardrail", "Garde-fou d'entrée", f"Demande bloquée ({verdict['rule']})")
            return {**self._failure(verdict["message"], registry), "status": "blocked"}

        history = self._classic_memory.setdefault(thread_id, [])
        previous = [m["content"] for m in history if m["role"] == "user"][-2:]
        chunks = retrieve("\n".join([*previous, question]), k=self.top_k)
        tracer.log("action", "RAG classique", f"Retrieval de {len(chunks)} passages")
        output = generate_answer(question, chunks=chunks, k=self.top_k, score_threshold=self.score_threshold,
                                 history=history[-MEMORY_WINDOW:], llm=self.llm or get_llm(self.model),
                                 metrics=metrics)
        for chunk in chunks:
            if chunk["score"] >= self.score_threshold:
                registry.add("document", file=chunk["source"], page=chunk["page"],
                             score=chunk["score"], text=chunk["text"])
        text = guardrails.redact_secrets(guardrails.normalize_answer(output["answer"]))
        text, suggestions = guardrails.split_suggestions(text)
        # Pour le RAG classique, on mesure les citations inventées sans modifier la réponse.
        _, cited, invalid = guardrails.validate_citations(text, registry.sources)
        history += [{"role": "user", "content": question}, {"role": "assistant", "content": text}]
        return {"answer": text, "status": "insufficient" if output["insufficient"] else "ok",
                "sources": [] if output["insufficient"] else registry.sources, "cited": cited,
                "invalid_citations": invalid, "suggestions": suggestions,
                "observations": [{"tool": TOOL_DOCS, "status": "ok", "args": {},
                                  "content": "\n\n".join(c["text"] for c in chunks)}]}
