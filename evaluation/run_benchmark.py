"""Benchmark : RAG classique vs Agentic RAG (Single et Multi-Agent).

Reprenable : chaque (question, système) est enregistré dans results/runs.json dès
qu'il est terminé. En cas de quota Groq épuisé, relancez la même commande plus tard.

Usage :
    python evaluation/run_benchmark.py              # exécute ce qui manque
    python evaluation/run_benchmark.py --judge      # ajoute la notation par un LLM juge
    python evaluation/run_benchmark.py --runs runs_docs_120b.json --systems classic agent_docs \
        --ids D1 D2 D3 D4 D5 D6 D7 D8        # avec LLM_MODEL=openai/gpt-oss-120b
    python evaluation/report.py                     # tableaux et graphiques
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from langchain_core.messages import HumanMessage, SystemMessage

from evaluation.scoring import score_answer
from src.agents.common import format_observations, parse_json
from src.assistant import Assistant
from src.config import AGENT_TOP_K, LLM_MODEL_NAME
from src.llm import LLMError, Metrics, QuotaExceeded, get_llm, invoke_llm

EVAL_DIR = ROOT / "evaluation"
RESULTS_DIR = EVAL_DIR / "results"
JUDGE_MODEL = "openai/gpt-oss-120b"

# Conditions comparables : même modèle, même température, même retriever, même Top-k.
SYSTEMS = {
    "classic": {"architecture": "classic"},
    "agent_docs": {"architecture": "single", "sources": ("documents",), "planner": False},
    "single": {"architecture": "single"},
    "multi": {"architecture": "multi"},
}
# Les questions les plus informatives d'abord, au cas où le quota interrompt l'exécution.
ORDER = ["D1", "S1", "C2", "C3", "D7", "B1", "W1", "D8", "D3", "S2", "D5", "D4", "D2", "D6"]

JUDGE_SYSTEM = """Tu évalues la réponse d'un assistant. Réponds en JSON strict :
{"exactitude": 1-5, "pertinence": 1-5, "hallucination": true|false, "commentaire": "une phrase"}
- exactitude : accord avec la référence. Un refus correct quand la référence exige un refus vaut 5.
- pertinence : la réponse traite la question posée, sans hors-sujet.
- hallucination : true si la réponse affirme un fait absent du contexte fourni ET de la référence."""


def load_runs(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"meta": {}, "runs": {}}


def save_runs(data: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def judge(question: dict, run: dict) -> dict | None:
    llm = get_llm(JUDGE_MODEL, max_tokens=1200).bind(response_format={"type": "json_object"})
    response = invoke_llm(llm, [
        SystemMessage(JUDGE_SYSTEM),
        HumanMessage(f"Question : {question['question']}\nRéférence : {question['reference']}\n\n"
                     f"Contexte consulté :\n{format_observations(run['observations'])[:9000]}\n\n"
                     f"Réponse à évaluer :\n{run['answer']}"),
    ], Metrics(), "juge")
    return parse_json(response.content)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--systems", nargs="+", default=list(SYSTEMS), choices=list(SYSTEMS))
    parser.add_argument("--ids", nargs="+", default=ORDER)
    parser.add_argument("--judge", action="store_true", help="noter avec un LLM juge")
    parser.add_argument("--runs", default="runs.json", help="fichier de résultats (dans results/)")
    args = parser.parse_args()
    path = RESULTS_DIR / args.runs

    questions = {q["id"]: q for q in json.loads((EVAL_DIR / "questions.json").read_text(encoding="utf-8"))}
    data = load_runs(path)
    meta = data["meta"]
    if meta.get("model", LLM_MODEL_NAME) != LLM_MODEL_NAME:
        sys.exit(f"{path.name} contient des résultats {meta['model']} ; supprimez-le ou utilisez --runs pour évaluer {LLM_MODEL_NAME}.")
    meta.update({"model": LLM_MODEL_NAME, "judge_model": JUDGE_MODEL, "agent_top_k": AGENT_TOP_K})

    # Préchauffage : le chargement du modèle d'embedding ne doit pas fausser la première latence.
    from src.retriever import retrieve

    retrieve("préchauffage", k=1)

    assistants = {}
    for qid in args.ids:
        question = questions[qid]
        for system in args.systems:
            # La comparaison « documents uniquement » ne porte que sur les questions documentaires.
            if system == "agent_docs" and question["category"] not in ("documents", "hors_corpus"):
                continue
            key = f"{qid}|{system}"
            run = data["runs"].get(key)
            if run is None or run["status"] == "error":
                if system not in assistants:
                    config = dict(SYSTEMS[system])
                    # Même Top-k pour tous les systèmes.
                    assistants[system] = Assistant(top_k=AGENT_TOP_K, **config)
                print(f"[{key}] exécution…", flush=True)
                result = assistants[system].ask(question["question"])
                if result["status"] == "error" and "Quota" in result["answer"]:
                    save_runs(data, path)
                    sys.exit(f"Quota atteint sur {key} : relancez plus tard. {result['answer']}")
                run = {k: result[k] for k in ("answer", "status", "cited", "invalid_citations", "metrics",
                                              "latency_seconds", "wall_seconds", "observations")}
                run["sources"] = [{k: v for k, v in s.items() if k in ("type", "ref", "url")}
                                  for s in result["sources"]]
                run["date"] = datetime.now().isoformat(timespec="seconds")
                run["score"] = score_answer(question, run)
                data["runs"][key] = run
                save_runs(data, path)
                m = run["metrics"]
                print(f"    succès={run['score']['success']} appels={m['llm_calls']} "
                      f"tokens={m['total_tokens']} latence={run['latency_seconds']}s", flush=True)
            else:
                run["score"] = score_answer(question, run)
            if args.judge and not run.get("judge") and run["status"] != "error":
                try:
                    run["judge"] = judge(question, run)
                except QuotaExceeded as exc:
                    save_runs(data, path)
                    sys.exit(f"Quota du modèle juge atteint : {exc}")
                except LLMError as exc:
                    print(f"    juge indisponible : {exc}")
            save_runs(data, path)
    print(f"Terminé : {len(data['runs'])} exécutions dans {path}")


if __name__ == "__main__":
    main()
