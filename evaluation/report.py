"""Génère les tableaux (Markdown/CSV) et graphiques à partir de results/runs.json."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

EVAL_DIR = Path(__file__).resolve().parent
RESULTS = EVAL_DIR / "results"
LABELS = {"classic": "RAG classique", "agent_docs": "Agent (docs seuls)",
          "single": "Single-Agent", "multi": "Multi-Agent"}
# La couleur suit le système (palette catégorielle validée).
COLORS = {"classic": "#257de0", "agent_docs": "#f2a600", "single": "#f47230", "multi": "#00b894"}
DOC_CATEGORIES = ("documents", "hors_corpus")


def load_frame(filename: str = "runs.json") -> tuple[pd.DataFrame, dict]:
    data = json.loads((RESULTS / filename).read_text(encoding="utf-8"))
    questions = {q["id"]: q for q in json.loads((EVAL_DIR / "questions.json").read_text(encoding="utf-8"))}
    rows = []
    for key, run in data["runs"].items():
        qid, system = key.split("|")
        if run["status"] == "error":
            continue
        question, judge = questions[qid], run.get("judge") or {}
        rows.append({
            "id": qid, "system": system, "category": question["category"],
            "complex": bool(question.get("complex")),
            "couverture": run["score"]["coverage"], "succes": float(run["score"]["success"]),
            "exactitude": judge.get("exactitude"), "pertinence": judge.get("pertinence"),
            "hallucination": None if "hallucination" not in judge else float(bool(judge["hallucination"])),
            "citations_inventees": len(run["invalid_citations"]),
            "latence_s": run["latency_seconds"],
            "tokens_entree": run["metrics"]["input_tokens"], "tokens_sortie": run["metrics"]["output_tokens"],
            "appels_llm": run["metrics"]["llm_calls"],
        })
    return pd.DataFrame(rows), data["meta"]


def common_subset(frame: pd.DataFrame, systems: list) -> pd.DataFrame:
    """Ne compare que les questions exécutées par tous les systèmes comparés."""
    subset = frame[frame.system.isin(systems)]
    counts = subset.groupby("id").system.nunique()
    return subset[subset.id.isin(counts[counts == len(systems)].index)]


def aggregate(subset: pd.DataFrame, systems: list) -> pd.DataFrame:
    grouped = subset.groupby("system")
    table = pd.DataFrame({
        "Questions": grouped.id.count(),
        "Réussite (%)": grouped.succes.mean() * 100,
        "Faits attendus trouvés (%)": grouped.couverture.mean() * 100,
        "Exactitude juge (/5)": grouped.exactitude.mean(),
        "Pertinence juge (/5)": grouped.pertinence.mean(),
        "Hallucinations (%)": grouped.hallucination.mean() * 100,
        "Citations inventées (total)": grouped.citations_inventees.sum(),
        "Latence moyenne (s)": grouped.latence_s.mean(),
        "Latence médiane (s)": grouped.latence_s.median(),
        "Tokens entrée (total)": grouped.tokens_entree.sum(),
        "Tokens sortie (total)": grouped.tokens_sortie.sum(),
        "Appels LLM (total)": grouped.appels_llm.sum(),
    })
    table = table.reindex([s for s in systems if s in table.index]).rename(index=LABELS)
    return table.round(2)


def to_markdown(table: pd.DataFrame) -> str:
    """Tableau transposé (métriques en lignes), sans dépendance externe."""
    def fmt(value):
        if pd.isna(value):
            return "—"
        return f"{int(value)}" if float(value).is_integer() else f"{value:.2f}"

    lines = ["| Métrique | " + " | ".join(table.index) + " |", "|---|" + "---:|" * len(table.index)]
    for column in table.columns:
        lines.append(f"| {column} | " + " | ".join(fmt(v) for v in table[column]) + " |")
    return "\n".join(lines)


def bar_chart(values: dict, title: str, unit: str, filename: str) -> None:
    fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=160)
    names = list(values)
    bars = ax.bar([LABELS[n] for n in names], [values[n] for n in names],
                  color=[COLORS[n] for n in names], width=0.55)
    ax.bar_label(bars, labels=[f"{values[n]:,.1f}".replace(",", " ").removesuffix(".0") for n in names],
                 padding=3, color="#191919", fontsize=9)
    ax.set_title(title, loc="left", color="#191919", fontsize=11)
    ax.set_ylabel(unit, color="#666666", fontsize=9)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.tick_params(colors="#666666", length=0, labelsize=9)
    ax.yaxis.grid(True, color="#ececec")
    ax.set_axisbelow(True)
    ax.margins(y=0.12)
    fig.tight_layout()
    fig.savefig(RESULTS / filename)
    plt.close(fig)


def category_chart(subset: pd.DataFrame, systems: list, filename: str) -> None:
    pivot = subset.pivot_table(index="category", columns="system", values="couverture") * 100
    fig, ax = plt.subplots(figsize=(8.5, 4), dpi=160)
    width = 0.8 / len(systems)
    for position, system in enumerate(systems):
        offsets = [i + (position - (len(systems) - 1) / 2) * width for i in range(len(pivot))]
        bars = ax.bar(offsets, pivot[system], width=width - 0.02, color=COLORS[system], label=LABELS[system])
        ax.bar_label(bars, fmt="%.0f", padding=2, fontsize=8, color="#191919")
    ax.set_xticks(range(len(pivot)), [c.replace("_", " ").replace("+", " +\n") for c in pivot.index])
    ax.set_title("Faits attendus trouvés par type de question (%)", loc="left", fontsize=11)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.tick_params(colors="#666666", length=0, labelsize=8)
    ax.set_ylim(0, 115)
    ax.legend(frameon=False, ncols=len(systems), fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.2))
    fig.tight_layout()
    fig.savefig(RESULTS / filename)
    plt.close(fig)


def build_report() -> str:
    frame, meta = load_frame()
    if frame.empty:
        raise SystemExit("Aucun résultat : lancez d'abord evaluation/run_benchmark.py")
    frame.to_csv(RESULTS / "details.csv", index=False)
    sections = [f"# Résultats du benchmark\n\nModèle : `{meta['model']}` · Top-k : {meta['agent_top_k']} · "
                f"juge : `{meta['judge_model']}`. Latence hors attentes imposées par le quota."]

    comparisons = [
        ("A. Sources identiques (documents uniquement)", ["classic", "agent_docs"],
         frame.category.isin(DOC_CATEGORIES)),
        ("B. Valeur ajoutée des sources SQL et Web (toutes les questions)", ["classic", "single", "multi"],
         frame.category.notna()),
        ("C. Questions complexes", ["classic", "single", "multi"], frame["complex"]),
        ("D. Single-Agent vs Multi-Agent", ["single", "multi"], frame.category.notna()),
    ]
    for title, systems, mask in comparisons:
        subset = common_subset(frame[mask], systems)
        if subset.empty:
            sections.append(f"## {title}\n\nPas encore de question commune exécutée.")
            continue
        ids = ", ".join(sorted(subset.id.unique()))
        sections.append(f"## {title}\n\nQuestions : {ids}.\n\n{to_markdown(aggregate(subset, systems))}")

    if (RESULTS / "runs_docs_120b.json").exists():
        docs_frame, docs_meta = load_frame("runs_docs_120b.json")
        subset = common_subset(docs_frame, ["classic", "agent_docs"])
        if not subset.empty:
            docs_frame.to_csv(RESULTS / "details_docs_120b.csv", index=False)
            table = aggregate(subset, ["classic", "agent_docs"]).drop(
                columns=["Exactitude juge (/5)", "Pertinence juge (/5)", "Hallucinations (%)"])
            sections.insert(2, f"## A bis. Sources identiques, jeu documentaire complet (`{docs_meta['model']}`)"
                               f"\n\nQuestions : {', '.join(sorted(subset.id.unique()))}. Notation déterministe "
                               f"seule (sans juge).\n\n{to_markdown(table)}")
            grouped = subset.groupby("system")
            bar_chart({s: grouped.succes.mean()[s] * 100 for s in ("classic", "agent_docs")},
                      "Documents seuls : taux de réussite", "%", "docs_reussite.png")

    main_systems = [s for s in ("classic", "single", "multi") if s in set(frame.system)]
    subset = common_subset(frame, main_systems)
    if not subset.empty:
        grouped = subset.groupby("system")
        for column, title, unit, name, factor in [
            ("succes", "Taux de réussite", "%", "reussite.png", 100),
            ("latence_s", "Latence médiane par question", "secondes", "latence.png", 1),
            ("appels_llm", "Appels LLM moyens par question", "appels", "appels.png", 1),
        ]:
            means = (grouped[column].median() if column == "latence_s" else grouped[column].mean()) * factor
            bar_chart({s: means[s] for s in main_systems}, title, unit, name)
        tokens = grouped[["tokens_entree", "tokens_sortie"]].sum().sum(axis=1)
        bar_chart({s: tokens[s] for s in main_systems}, "Consommation totale de tokens (entrée + sortie)",
                  "tokens", "tokens.png")
        category_chart(subset, main_systems, "par_categorie.png")

    report = "\n\n".join(sections) + "\n"
    (RESULTS / "benchmark.md").write_text(report, encoding="utf-8")
    return report


if __name__ == "__main__":
    print(build_report())
