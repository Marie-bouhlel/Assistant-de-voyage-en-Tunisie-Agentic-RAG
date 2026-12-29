"""Interface Streamlit de l'assistant de voyage Agentic RAG (Tunisie)."""

import sys
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

# Permet l'import de `src` quelle que soit la façon dont Streamlit est lancé
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from langgraph.checkpoint.memory import MemorySaver

from database.build_db import build_database
from src import sql_db
from src.assistant import Assistant
from src.config import (AGENT_TOP_K, CHROMA_DIR, EMBEDDING_MODEL_NAME, LLM_MODEL_NAME, SCORE_THRESHOLD,
                        SQL_DB_PATH)
from src.image_search import find_destination_image

SOURCE_LINKS = {
    "France_Diplomatie_Tunisie.pdf": ("Conseils aux voyageurs — Tunisie (France Diplomatie)", "https://www.diplomatie.gouv.fr/fr/conseils-aux-voyageurs/conseils-par-pays-destination/tunisie/"),
    "Wikivoyage_Hammamet.pdf": ("Guide de Hammamet (Wikivoyage)", "https://fr.wikivoyage.org/wiki/Hammamet"),
    "Wikivoyage_Nabeul.pdf": ("Guide de Nabeul (Wikivoyage)", "https://fr.wikivoyage.org/wiki/Nabeul"),
    "Wikivoyage_Sousse.pdf": ("Guide de Sousse (Wikivoyage)", "https://fr.wikivoyage.org/wiki/Sousse"),
}
ARCHITECTURES = {"Single-Agent": "single", "Multi-Agent": "multi", "RAG classique": "classic"}
ICONS = {"guardrail": "🛡️", "decision": "🧭", "delegation": "📨", "action": "🔧", "observation": "👁️",
         "reformulation": "🔁", "reflection": "🔎", "synthesis": "✍️", "limit": "⏱️", "error": "⚠️", "final": "✅"}
EXAMPLES = [
    "Quelles formalités pour un Français qui visite la Tunisie ?",
    "Quel est l'hébergement le moins cher du catalogue ?",
    "Que visiter à Sousse, et combien coûtent les activités culturelles du catalogue ?",
    "Quelle est la météo actuelle à Hammamet ?",
    "Budget pour 2 personnes, 3 nuits à Dar El Yasmine avec la visite de la kasbah ?",
]

st.set_page_config(page_title="Votre guide de voyage en Tunisie", page_icon="🧭", layout="wide")

state = st.session_state
state.setdefault("messages", [])
state.setdefault("thread_id", uuid.uuid4().hex)
state.setdefault("checkpointer", MemorySaver())
state.setdefault("assistants", {})

if not Path(SQL_DB_PATH).exists():
    build_database(Path(SQL_DB_PATH))

# ---------------------------------------------------------------- Barre latérale
with st.sidebar:
    page = st.radio("Navigation", ["Conversation", "Base de données", "Évaluation", "Architecture"])
    st.divider()
    st.header("Réglages")
    architecture = ARCHITECTURES[st.radio("Architecture", list(ARCHITECTURES), key="architecture")]
    agentic = architecture != "classic"
    st.caption("Sources autorisées")
    sources = ["documents"] if st.checkbox("Documents PDF", value=True) else []
    sources += ["sql"] if st.checkbox("Base SQL", value=True, disabled=not agentic) and agentic else []
    sources += ["web"] if st.checkbox("Recherche Web", value=True, disabled=not agentic) and agentic else []
    planner = st.checkbox("Agent Budget", value=True, disabled=not agentic)
    reflection = st.checkbox("Reflection (vérification)", value=True, disabled=not agentic)
    with st.expander("Réglages avancés"):
        diagnostic = st.checkbox("Mode diagnostic (passages et scores)", value=False)
        top_k = st.slider("Passages récupérés (Top-k)", 1, 15, AGENT_TOP_K)
        threshold = st.slider("Seuil de similarité cosinus", 0.0, 0.9, SCORE_THRESHOLD, 0.05)
        if st.button("Reconstruire l'index vectoriel", use_container_width=True):
            from src.indexer import build_index

            with st.spinner("Indexation des PDF..."):
                stats = build_index(reset=True)
            st.success(f"{stats['num_vectors']} vecteurs indexés.")
    if st.button("Nouvelle conversation", use_container_width=True):
        state.messages = []
        state.thread_id = uuid.uuid4().hex
        state.assistants = {}
        st.rerun()
    if not (CHROMA_DIR.exists() and any(CHROMA_DIR.iterdir())):
        st.warning("Index vectoriel absent : reconstruisez-le dans les réglages avancés.")
    st.caption(f"LLM : `{LLM_MODEL_NAME}`\n\nEmbeddings : `{EMBEDDING_MODEL_NAME.split('/')[-1]}`")


def get_assistant() -> Assistant:
    """Un assistant par configuration ; la mémoire (checkpointer) est partagée."""
    key = (architecture, tuple(sources), planner, reflection, top_k, threshold)
    if key not in state.assistants:
        state.assistants[key] = Assistant(
            architecture, sources=tuple(sources), planner=planner, reflection=reflection,
            top_k=top_k, score_threshold=threshold, checkpointer=state.checkpointer)
    return state.assistants[key]


def render_sources(result: dict) -> None:
    used = [s for s in result["sources"] if s["ref"] in result["cited"]] or result["sources"]
    if not used:
        return
    with st.expander(f"Sources ({len(used)})"):
        for source in used:
            if source["type"] == "document":
                title, url = SOURCE_LINKS.get(source["file"], (source["file"], None))
                label = f"[{title}]({url})" if url else title
                st.markdown(f"📄 **[{source['ref']}]** — {label}")
            elif source["type"] == "sql":
                st.markdown(f"🗄️ **[{source['ref']}]** — catalogue de démonstration")
                st.code(source["query"], language="sql")
                st.dataframe(pd.DataFrame(source["rows"], columns=source["columns"]), hide_index=True)
            elif source["type"] == "web":
                st.markdown(f"🌐 **[{source['ref']}]** — [{source['title']}]({source['url']})")
            else:
                st.markdown(f"🧮 **[{source['ref']}]** — calcul de budget")
                st.json(source["result"])


def render_answer(message: dict, index: int) -> None:
    result = message["result"]
    if result["status"] in ("error", "blocked"):
        st.warning(result["answer"])
    else:
        st.markdown(result["answer"])
    image = message.get("image")
    if image:
        st.image(image["url"], width=480,
                 caption=f"{image['title']} · {image['author']} · {image['license']} · Wikimedia Commons")
        st.markdown(f"[Conditions de réutilisation sur Wikimedia Commons]({image['page_url']})")
    render_sources(result)
    metrics = result["metrics"]
    with st.expander("Trace de l'agent (actions, observations, vérification)"):
        for event in result["trace"]:
            st.markdown(f"{ICONS.get(event['kind'], '•')} `{event['t']:>6.2f}s` **{event['actor']}**")
            st.text(event["message"])
            if event.get("args"):
                st.json(event["args"], expanded=False)
        st.caption(f"Identifiant de trace : {result['trace_id']} (journal dans logs/)")
    if diagnostic:
        with st.expander("Diagnostic — passages récupérés"):
            for source in result["sources"]:
                if source["type"] == "document":
                    st.markdown(f"**{source['ref']}** — score `{source['score']:.4f}`")
                    st.text(source["text"])
    st.caption(f"{result['latency_seconds']:.1f} s · {metrics['llm_calls']} appel(s) LLM · "
               f"{metrics['input_tokens']} tokens en entrée, {metrics['output_tokens']} en sortie"
               + (f" · {metrics['wait_seconds']:.0f} s d'attente de quota" if metrics["wait_seconds"] else ""))
    if index == len(state.messages) - 1 and result["suggestions"]:
        columns = st.columns(len(result["suggestions"]))
        for position, suggestion in enumerate(result["suggestions"]):
            if columns[position].button(suggestion, key=f"followup-{index}-{position}"):
                state.pending_question = suggestion
                st.rerun()


def answer_question(question: str) -> None:
    state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        if not sources:
            st.error("Activez au moins une source dans la barre latérale.")
            return
        with st.status("Recherche en cours...", expanded=True) as status:
            def on_event(event):
                if event["kind"] in ("decision", "delegation", "action", "reformulation", "reflection", "limit"):
                    status.write(f"{ICONS[event['kind']]} {event['actor']} — {event['message'][:160]}")

            result = get_assistant().ask(question, thread_id=state.thread_id, on_event=on_event)
            status.update(label="Terminé", state="complete", expanded=False)
        image = None
        if result["status"] == "ok":
            image = find_destination_image(question)
        state.messages.append({"role": "assistant", "content": result["answer"], "result": result,
                               "image": image})
    st.rerun()


# ---------------------------------------------------------------- Pages
if page == "Conversation":
    st.title("Votre guide de voyage en Tunisie")
    st.markdown("Posez vos questions sur **Hammamet, Nabeul, Sousse et le Cap Bon** : visites, formalités, "
                "transports, hébergements, budget, informations d'actualité.")
    if not state.messages:
        for position, example in enumerate(EXAMPLES):
            if st.button(example, key=f"example-{position}"):
                state.pending_question = example
                st.rerun()
    for index, message in enumerate(state.messages):
        with st.chat_message(message["role"]):
            if message["role"] == "user":
                st.markdown(message["content"])
            else:
                render_answer(message, index)
    typed = st.chat_input("Posez une question sur votre séjour...", max_chars=1000)
    question = state.pop("pending_question", None) or typed
    if question:
        answer_question(question)

elif page == "Base de données":
    st.title("Catalogue relationnel")
    st.info("Données de démonstration : hébergements fictifs, tarifs indicatifs. Accès en lecture seule.")
    st.graphviz_chart('digraph { rankdir=LR; node [shape=box]; hebergements -> destinations '
                      '[label="destination_id"]; activites -> destinations [label="destination_id"]; }')
    for table in ("destinations", "hebergements", "activites"):
        data = sql_db.table_preview(table)
        st.subheader(table)
        st.dataframe(pd.DataFrame(data["rows"], columns=data["columns"]), hide_index=True, use_container_width=True)

elif page == "Évaluation":
    st.title("RAG classique vs Agentic RAG")
    results = ROOT_DIR / "evaluation" / "results"
    report = results / "benchmark.md"
    if not report.exists():
        st.info("Aucun résultat. Lancez `python evaluation/run_benchmark.py` puis `python evaluation/report.py`.")
    else:
        st.markdown(report.read_text(encoding="utf-8"))
        charts = [results / f"{n}.png" for n in ("docs_reussite", "reussite", "latence", "tokens", "appels", "par_categorie")]
        for chart in charts:
            if chart.exists():
                st.image(str(chart), width=720)

else:
    st.title("Architectures LangGraph")
    st.caption("Diagrammes générés à partir des graphes réellement exécutés.")
    for label, name in (("Single-Agent", "single"), ("Multi-Agent", "multi")):
        st.subheader(label)
        graph = Assistant(name, save_traces=False).graph.get_graph()
        lines = ["digraph { node [shape=box, style=rounded];"]
        lines += [f'"{e.source}" -> "{e.target}"{" [style=dashed]" if e.conditional else ""};' for e in graph.edges]
        st.graphviz_chart("\n".join(lines) + "}")
