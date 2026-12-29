"""Architecture 1 — Single-Agent : un agent, plusieurs outils, boucle ReAct LangGraph."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from src import guardrails
from src.agents import prompts
from src.agents.common import (AgentState, context_of, finalize_node, guard_input_node, question_block,
                               reflect_node, run_tool_call, synthesize)
from src.config import MAX_TOOL_CALLS, MAX_TOOL_ITERATIONS
from src.llm import MalformedOutput, invoke_llm
from src.tools import tool_schemas

ACTOR = "Agent unique"


def agent_node(state: AgentState, config) -> dict:
    ctx = context_of(config)
    iterations = state.get("iterations", 0)
    if iterations >= MAX_TOOL_ITERATIONS or state.get("tool_calls", 0) >= MAX_TOOL_CALLS:
        ctx.tracer.log("limit", ACTOR, "Limite d'itérations atteinte : réponse avec les observations acquises")
        return {"draft": synthesize(ctx, state), "route": "reflect"}

    llm = ctx.llm.bind_tools(tool_schemas(ctx.tool_names))
    messages = [SystemMessage(prompts.single_agent_system(ctx.tool_names, bool(state.get("observations")))),
                HumanMessage(question_block(state)), *state.get("scratch", [])]
    try:
        response = invoke_llm(llm, messages, ctx.metrics, "agent")
    except MalformedOutput:
        ctx.tracer.log("error", ACTOR, "Sortie mal formée : réponse avec les observations acquises")
        return {"draft": synthesize(ctx, state), "route": "reflect"}
    update = {"iterations": iterations + 1}
    if response.tool_calls:
        names = ", ".join(call["name"] for call in response.tool_calls)
        ctx.tracer.log("decision", ACTOR, f"Outil(s) choisi(s) : {names}")
        return {**update, "scratch": [*state.get("scratch", []), response], "route": "tools"}
    content = (response.content or "").strip()
    unsourced = (not state.get("observations") and not content.startswith(guardrails.OUT_OF_SCOPE_PREFIX)
                 and not guardrails.is_conversational(state["question"])
                 and not guardrails.contains_program_code(content))
    if content and unsourced and not state.get("scratch"):
        ctx.tracer.log("reformulation", ACTOR, "Réponse sans recherche refusée : l'agent est renvoyé vers ses outils")
        nudge = HumanMessage("Tu n'as encore rien cherché. Appelle maintenant l'outil le plus adapté à la question.")
        return {"scratch": [response, nudge], "route": "agent"}
    if not (response.content or "").strip():
        return {**update, "draft": synthesize(ctx, state), "route": "reflect"}
    ctx.tracer.log("decision", ACTOR, "Réponse proposée")
    return {**update, "draft": response.content, "route": "reflect"}


def tools_node(state: AgentState, config) -> dict:
    ctx = context_of(config)
    scratch = list(state.get("scratch", []))
    observations = list(state.get("observations", []))
    count = state.get("tool_calls", 0)
    for call in scratch[-1].tool_calls:
        if count >= MAX_TOOL_CALLS:
            content = "Limite d'appels d'outils atteinte."
        else:
            observation = run_tool_call(ctx, ACTOR, call["name"], call["args"], observations)
            observations.append(observation)
            content = observation["content"]
            count += 1
        scratch.append(ToolMessage(content=content, tool_call_id=call["id"], name=call["name"]))
    return {"scratch": scratch, "observations": observations, "tool_calls": count}


def build_single_agent(checkpointer=None):
    graph = StateGraph(AgentState)
    graph.add_node("guard_input", guard_input_node)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tools_node)
    graph.add_node("reflect", reflect_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "guard_input")
    graph.add_conditional_edges("guard_input", lambda s: "finalize" if s["route"] == "blocked" else "agent",
                                ["agent", "finalize"])
    graph.add_conditional_edges("agent", lambda s: s["route"], {"tools": "tools", "reflect": "reflect", "agent": "agent"})
    graph.add_edge("tools", "agent")
    graph.add_conditional_edges("reflect", lambda s: "agent" if s["route"] == "search_more" else "finalize",
                                ["agent", "finalize"])
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)
