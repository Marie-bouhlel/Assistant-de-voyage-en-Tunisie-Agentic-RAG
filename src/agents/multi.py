"""Architecture 2 — Multi-Agent : un orchestrateur délègue à des agents spécialisés."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from src.agents import prompts
from src.agents.common import (AgentState, context_of, finalize_node, format_observations, guard_input_node,
                               parse_json, question_block, reflect_node, run_tool_call, synthesize)
from src.config import MAX_DELEGATIONS
from src.guardrails import OUT_OF_SCOPE_PREFIX, is_conversational
from src.llm import MalformedOutput, invoke_llm
from src.tools import OK, tool_schemas

ORCHESTRATOR = "Orchestrateur"
WORKERS = ("documents", "sql", "web", "budget")


def available_agents(tool_names: list) -> list:
    return [agent for agent in WORKERS if prompts.AGENT_TOOLS[agent] in tool_names]


def recover_plan(generation: str, question: str) -> dict:
    """Certains modèles « appellent » l'agent voulu comme un outil : on en déduit la délégation."""
    call = parse_json(generation) or {}
    if call.get("name") in WORKERS:
        return {"action": "deleguer", "taches": [{"agent": call["name"], "tache": question}]}
    return {}


def orchestrator_node(state: AgentState, config) -> dict:
    ctx = context_of(config)
    agents = available_agents(ctx.tool_names)
    done = ""
    if state.get("observations"):
        done = ("\n\nRésultats déjà obtenus (ne délègue que ce qui manque) :\n"
                + "\n".join(f"- {o['tool']} ({o['status']}) : {o['content'][:200]}" for o in state["observations"]))
    llm = ctx.llm.bind(response_format={"type": "json_object"})
    try:
        response = invoke_llm(llm, [SystemMessage(prompts.orchestrator_system(agents)),
                                    HumanMessage(question_block(state) + done)], ctx.metrics, "orchestrateur")
        plan = parse_json(response.content) or {}
    except MalformedOutput as exc:
        plan = recover_plan(exc.failed_generation, state["question"])
        ctx.tracer.log("error", ORCHESTRATOR, "Plan mal formé : récupération de l'intention du modèle")
    action = plan.get("action", "deleguer")

    if action == "hors_perimetre" and not state.get("observations"):
        ctx.tracer.log("decision", ORCHESTRATOR, "Demande hors périmètre")
        return {"draft": f"{OUT_OF_SCOPE_PREFIX} : je ne traite que les voyages et le tourisme en Tunisie.",
                "route": "finalize"}
    direct_allowed = not state.get("observations") and is_conversational(state["question"])
    if action == "repondre" and direct_allowed and plan.get("reponse"):
        ctx.tracer.log("decision", ORCHESTRATOR, "Réponse directe (conversation)")
        return {"draft": str(plan["reponse"]), "route": "finalize"}

    tasks = [t for t in plan.get("taches") or []
             if isinstance(t, dict) and t.get("agent") in agents and t.get("tache")][:MAX_DELEGATIONS]
    if not tasks and not state.get("observations") and action == "repondre":
        ctx.tracer.log("reformulation", ORCHESTRATOR, "Réponse sans source refusée : nouvelle planification")
        try:
            response = invoke_llm(llm, [
                SystemMessage(prompts.orchestrator_system(agents)),
                HumanMessage(question_block(state) + "\n\nCette question est factuelle : tu dois choisir "
                             '"deleguer" et désigner au moins un agent.')], ctx.metrics, "orchestrateur")
            plan = parse_json(response.content) or {}
        except MalformedOutput:
            plan = {}
        tasks = [t for t in plan.get("taches") or []
                 if isinstance(t, dict) and t.get("agent") in agents and t.get("tache")][:MAX_DELEGATIONS]
    if not tasks and not state.get("observations"):
        fallback = agents[0]
        tasks = [{"agent": fallback, "tache": state["question"]}]
        ctx.tracer.log("error", ORCHESTRATOR, f"Aucune délégation exploitable : {fallback} par défaut")
    if not tasks:
        return {"queue": [], "route": "synthesize"}
    ctx.tracer.log("decision", ORCHESTRATOR,
                   "Plan : " + " → ".join(prompts.AGENT_LABELS[t["agent"]] for t in tasks), tasks=tasks)
    return {"queue": tasks, "route": tasks[0]["agent"]}


def make_worker(agent: str):
    """Agent spécialisé : choisit les arguments de son outil, avec une reformulation si besoin."""
    tool_name = prompts.AGENT_TOOLS[agent]
    label = prompts.AGENT_LABELS[agent]

    def worker(state: AgentState, config) -> dict:
        ctx = context_of(config)
        task, *remaining = state["queue"]
        observations = list(state.get("observations", []))
        previous = ""
        if observations and agent != "documents":
            previous = f"\n\nObservations des agents précédents :\n{format_observations(observations)}"
        messages = [SystemMessage(prompts.worker_system(agent)),
                    HumanMessage(f"Question utilisateur : {state['question']}\nTâche : {task['tache']}{previous}")]
        llm = ctx.llm.bind_tools(tool_schemas([tool_name]), tool_choice=tool_name)
        count = state.get("tool_calls", 0)
        ctx.tracer.log("delegation", ORCHESTRATOR, f"→ {label} : {task['tache']}")

        for attempt in range(2):
            try:
                response = invoke_llm(llm, messages, ctx.metrics, f"agent_{agent}")
            except MalformedOutput:  # un agent en échec ne doit pas faire perdre le travail des autres
                ctx.tracer.log("error", label, "Sortie mal formée : tâche abandonnée")
                break
            calls = response.tool_calls[:2]
            if not calls:
                ctx.tracer.log("error", label, "Aucun appel d'outil produit")
                break
            messages.append(response)
            statuses = []
            for call in response.tool_calls:
                if call in calls:
                    observation = run_tool_call(ctx, label, call["name"], call["args"], observations)
                    observations.append(observation)
                    statuses.append(observation["status"])
                    content = observation["content"]
                    count += 1
                else:
                    content = "Appel ignoré."
                messages.append(ToolMessage(content=content, tool_call_id=call["id"], name=call["name"]))
            if OK in statuses:
                break

        route = remaining[0]["agent"] if remaining else "synthesize"
        return {"queue": remaining, "observations": observations, "tool_calls": count, "route": route}

    return worker


def synthesize_node(state: AgentState, config) -> dict:
    return {"draft": synthesize(context_of(config), state)}


def build_multi_agent(checkpointer=None):
    graph = StateGraph(AgentState)
    graph.add_node("guard_input", guard_input_node)
    graph.add_node("orchestrator", orchestrator_node)
    for agent in WORKERS:
        graph.add_node(f"agent_{agent}", make_worker(agent))
    graph.add_node("synthesize", synthesize_node)
    graph.add_node("reflect", reflect_node)
    graph.add_node("finalize", finalize_node)

    destinations = {agent: f"agent_{agent}" for agent in WORKERS} | {"synthesize": "synthesize"}
    graph.add_edge(START, "guard_input")
    graph.add_conditional_edges("guard_input",
                                lambda s: "finalize" if s["route"] == "blocked" else "orchestrator",
                                ["orchestrator", "finalize"])
    graph.add_conditional_edges("orchestrator", lambda s: s["route"], destinations | {"finalize": "finalize"})
    for agent in WORKERS:
        graph.add_conditional_edges(f"agent_{agent}", lambda s: s["route"], destinations)
    graph.add_edge("synthesize", "reflect")
    graph.add_conditional_edges("reflect",
                                lambda s: "orchestrator" if s["route"] == "search_more" else "finalize",
                                ["orchestrator", "finalize"])
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)
