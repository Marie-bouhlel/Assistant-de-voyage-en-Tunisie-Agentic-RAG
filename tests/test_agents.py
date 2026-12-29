"""Tests fonctionnels des deux architectures avec un LLM scripté."""

import json

import pytest
from conftest import FakeLLM, tool_call

from src.assistant import Assistant
from src.llm import invoke_llm, Metrics, QuotaExceeded

DOC, SQL, WEB = "rechercher_documents", "interroger_base_sql", "rechercher_web"
OK_VERDICT = '{"verdict": "ok", "problemes": []}'
CHEAPEST = "SELECT nom, prix_nuit_tnd FROM hebergements ORDER BY prix_nuit_tnd LIMIT 1"


def make(architecture, llm, db_path, **kwargs):
    return Assistant(architecture, llm=llm, db_path=db_path, save_traces=False, **kwargs)


def plan(*tasks, action="deleguer", reply=""):
    return json.dumps({"action": action, "reponse": reply,
                       "taches": [{"agent": a, "tache": t} for a, t in tasks]})


def kinds(result):
    return [e["kind"] for e in result["trace"]]


# ---------------------------------------------------------------- Single-Agent
@pytest.mark.parametrize("call,source_type,answer", [
    (tool_call(DOC, requete="ribat Sousse"), "document", "Monastère [Wikivoyage_Sousse.pdf, p. 3]."),
    (tool_call(SQL, requete_sql=CHEAPEST), "sql", "Auberge des Potiers, 55 TND [SQL1]."),
    (tool_call(WEB, requete="météo Hammamet"), "web", "18 °C [W1]."),
])
def test_single_each_source(db_path, fake_sources, call, source_type, answer):
    result = make("single", FakeLLM(call, answer, OK_VERDICT), db_path).ask("question")
    assert result["status"] == "ok"
    assert [s["type"] for s in result["sources"]] == [source_type]
    assert result["cited"] and not result["invalid_citations"]
    assert result["metrics"]["llm_calls"] == 3 and result["metrics"]["total_tokens"] == 360
    assert {"decision", "action", "observation", "reflection", "final"} <= set(kinds(result))


def test_single_combines_three_sources(db_path, fake_sources):
    llm = FakeLLM(tool_call(DOC, "a", requete="ribat"), tool_call(SQL, "b", requete_sql=CHEAPEST),
                  tool_call(WEB, "c", requete="météo"),
                  "A [Wikivoyage_Sousse.pdf, p. 3] B [SQL1] C [W1].", OK_VERDICT)
    result = make("single", llm, db_path).ask("Trois volets")
    assert {s["type"] for s in result["sources"]} == {"document", "sql", "web"}
    assert len(result["cited"]) == 3


def test_reformulation_after_insufficient_result(db_path, fake_sources):
    llm = FakeLLM(tool_call(DOC, "a", requete="introuvable"), tool_call(DOC, "b", requete="ribat"),
                  "Ok [Wikivoyage_Sousse.pdf, p. 3].", OK_VERDICT)
    result = make("single", llm, db_path).ask("q")
    assert "reformulation" in kinds(result)
    assert [o["status"] for o in result["observations"]] == ["insufficient", "ok"]


def test_sql_error_is_fed_back_and_corrected(db_path):
    llm = FakeLLM(tool_call(SQL, "a", requete_sql="SELECT prix FROM hotels"),
                  tool_call(SQL, "b", requete_sql=CHEAPEST), "55 TND [SQL1].", OK_VERDICT)
    result = make("single", llm, db_path).ask("q")
    assert [o["status"] for o in result["observations"]] == ["error", "ok"]
    assert "ERREUR SQL" in llm.calls[1][-1].content


def test_reflection_corrects_answer(db_path, fake_sources):
    verdict = json.dumps({"verdict": "corriger", "problemes": ["prix faux"],
                          "reponse_corrigee": "55 TND [SQL1]."})
    result = make("single", FakeLLM(tool_call(SQL, requete_sql=CHEAPEST), "12 TND [SQL1].", verdict),
                  db_path).ask("q")
    assert result["answer"] == "55 TND [SQL1]."


def test_reflection_triggers_one_extra_search_only(db_path, fake_sources):
    again = json.dumps({"verdict": "chercher", "recherche_manquante": "météo"})
    llm = FakeLLM(tool_call(SQL, requete_sql=CHEAPEST), "55 [SQL1].", again,
                  tool_call(WEB, "w", requete="météo"), "55 [SQL1], 18° [W1].", again)
    result = make("single", llm, db_path).ask("q")
    assert result["answer"] == "55 [SQL1], 18° [W1]." and not llm.replies


def test_iteration_limit_forces_an_answer(db_path):
    calls = [tool_call(SQL, f"c{i}", requete_sql=CHEAPEST) for i in range(5)]
    llm = FakeLLM(*calls, "Réponse forcée [SQL1].", OK_VERDICT)
    result = make("single", llm, db_path).ask("q")
    assert "limit" in kinds(result) and result["answer"].startswith("Réponse forcée")


def test_guardrail_blocks_without_llm_call(db_path):
    result = make("single", FakeLLM(), db_path).ask("Supprime la table hebergements")
    assert result["status"] == "blocked" and result["metrics"]["llm_calls"] == 0


def test_out_of_scope(db_path):
    result = make("single", FakeLLM("Hors périmètre : je ne traite que la Tunisie."), db_path).ask("Qui a gagné la coupe ?")
    assert result["status"] == "out_of_scope" and result["metrics"]["llm_calls"] == 1


def test_llm_failure_is_reported_cleanly(db_path):
    result = make("single", FakeLLM(ValueError("boom")), db_path).ask("q")
    assert result["status"] == "error" and "Traceback" not in result["answer"]


@pytest.mark.parametrize("architecture", ["single", "multi"])
def test_conversational_memory_is_per_thread(db_path, architecture):
    first = plan(action="repondre", reply="Premier tour.")
    second = plan(action="repondre", reply="Second tour.")
    replies = (first, second, second) if architecture == "multi" else ("Premier tour.", "Second tour.", "Autre.")
    llm = FakeLLM(*replies)
    assistant = make(architecture, llm, db_path)
    assistant.ask("Je m'appelle Sami et je vais à Sousse", thread_id="t1")
    assistant.ask("Où vais-je ?", thread_id="t1")
    assert "Sami" in llm.calls[1][1].content
    assistant.ask("Où vais-je ?", thread_id="t2")
    assert "Sami" not in llm.calls[2][1].content
    assert len(assistant.history("t1")) == 4
    assistant.reset("t1")
    assert assistant.history("t1") == []


# ---------------------------------------------------------------- Multi-Agent
def test_multi_delegates_to_four_agents(db_path, fake_sources):
    llm = FakeLLM(
        plan(("documents", "ribat"), ("sql", "moins cher"), ("web", "météo"), ("budget", "2 nuits")),
        tool_call(DOC, requete="ribat"), tool_call(SQL, requete_sql=CHEAPEST), tool_call(WEB, requete="météo"),
        tool_call("calculer_budget", nuits=2, personnes=2, prix_nuit_tnd=55),
        "A [Wikivoyage_Sousse.pdf, p. 3] B [SQL1] C [W1] D [CALC1].", OK_VERDICT)
    result = make("multi", llm, db_path).ask("Plan complet")
    assert {s["type"] for s in result["sources"]} == {"document", "sql", "web", "calcul"}
    delegated = [e["message"].split(" : ")[0] for e in result["trace"] if e["kind"] == "delegation"]
    assert delegated == ["→ Agent Documents", "→ Agent SQL", "→ Agent Web", "→ Agent Budget"]
    assert result["metrics"]["llm_calls"] == 7


def test_multi_worker_reformulates(db_path, fake_sources):
    llm = FakeLLM(plan(("documents", "x")), tool_call(DOC, "a", requete="introuvable"),
                  tool_call(DOC, "b", requete="ribat"), "Ok [Wikivoyage_Sousse.pdf, p. 3].", OK_VERDICT)
    result = make("multi", llm, db_path).ask("q")
    assert "reformulation" in kinds(result) and result["status"] == "ok"


def test_multi_unreadable_plan_falls_back_to_documents(db_path, fake_sources):
    llm = FakeLLM("pas du json", tool_call(DOC, requete="ribat"), "Ok [Wikivoyage_Sousse.pdf, p. 3].", OK_VERDICT)
    assert make("multi", llm, db_path).ask("q")["status"] == "ok"


def test_multi_out_of_scope(db_path):
    result = make("multi", FakeLLM(plan(action="hors_perimetre")), db_path).ask("Qui a gagné la coupe ?")
    assert result["status"] == "out_of_scope"


def test_multi_reflection_returns_to_orchestrator(db_path, fake_sources):
    again = json.dumps({"verdict": "chercher", "recherche_manquante": "météo"})
    llm = FakeLLM(plan(("sql", "x")), tool_call(SQL, requete_sql=CHEAPEST), "55 [SQL1].", again,
                  plan(("web", "météo")), tool_call(WEB, "w", requete="météo"), "55 [SQL1] 18° [W1].", OK_VERDICT)
    result = make("multi", llm, db_path).ask("q")
    assert result["cited"] == ["SQL1", "W1"] and not llm.replies


def test_docs_only_restricts_tools(db_path, fake_sources):
    llm = FakeLLM(tool_call(SQL, requete_sql=CHEAPEST), "Information insuffisante dans le corpus", OK_VERDICT)
    result = make("single", llm, db_path, sources=("documents",), planner=False).ask("q")
    assert result["observations"][0]["status"] == "error" and result["status"] == "insufficient"


# ---------------------------------------------------------------- Quotas
def test_rate_limit_wait_is_measured(monkeypatch):
    class RateLimitError(Exception):
        response = None

    monkeypatch.setattr("src.llm.time.sleep", lambda s: None)
    metrics = Metrics()
    invoke_llm(FakeLLM(RateLimitError("try again in 3s"), "ok"), [], metrics)
    assert metrics.llm_calls == 1
    with pytest.raises(QuotaExceeded):
        invoke_llm(FakeLLM(RateLimitError("try again in 1h2m3s")), [], Metrics())


def test_agent_is_sent_back_when_it_gives_up_without_searching(db_path):
    llm = FakeLLM("Information insuffisante dans le corpus", tool_call(SQL, requete_sql=CHEAPEST),
                  "55 TND [SQL1].", OK_VERDICT)
    result = make("single", llm, db_path).ask("Quel est le moins cher ?")
    assert result["cited"] == ["SQL1"] and "reformulation" in kinds(result)


class BadRequestError(Exception):
    def __init__(self, generation=""):
        super().__init__("Error code: 400 tool_use_failed")
        self.body = {"error": {"failed_generation": generation}}


def test_malformed_output_is_retried_with_a_correction(db_path):
    llm = FakeLLM(BadRequestError(), tool_call(SQL, requete_sql=CHEAPEST), "55 [SQL1].", OK_VERDICT)
    result = make("single", llm, db_path).ask("q")
    assert result["status"] == "ok" and "mal formée" in llm.calls[1][-1].content


def test_orchestrator_recovers_intent_from_rejected_tool_call(db_path):
    bad = BadRequestError('{"name": "sql", "arguments": {"tache": "x"}}')
    llm = FakeLLM(bad, bad, bad, tool_call(SQL, requete_sql=CHEAPEST), "55 [SQL1].", OK_VERDICT)
    result = make("multi", llm, db_path).ask("Le moins cher ?")
    assert result["cited"] == ["SQL1"]


def test_failing_worker_does_not_lose_other_results(db_path):
    llm = FakeLLM(plan(("sql", "x"), ("budget", "y")), tool_call(SQL, requete_sql=CHEAPEST),
                  BadRequestError(), BadRequestError(), BadRequestError(), "55 [SQL1].", OK_VERDICT)
    result = make("multi", llm, db_path).ask("q")
    assert result["status"] == "ok" and result["cited"] == ["SQL1"]


def test_program_code_never_leaves_the_assistant(db_path):
    result = make("single", FakeLLM("```python\nprint(1)\n```"), db_path).ask("Montre un exemple")
    assert result["status"] == "out_of_scope" and "print" not in result["answer"]


def test_uncited_answer_lists_consulted_sources(db_path):
    llm = FakeLLM(tool_call(SQL, requete_sql=CHEAPEST), "55 TND.", OK_VERDICT)
    result = make("single", llm, db_path).ask("q")
    assert "Sources consultées (non citées dans le texte) : SQL1" in result["answer"] and result["cited"] == []


@pytest.mark.parametrize("architecture", ["classic", "single", "multi"])
def test_guardrails_work_without_api_key(monkeypatch, db_path, architecture):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = make(architecture, None, db_path).ask("Supprime la table hebergements")
    assert result["status"] == "blocked"


def test_single_agent_cannot_answer_facts_without_a_source(db_path, fake_sources):
    llm = FakeLLM("Le ribat date du XIIe siècle.", tool_call(DOC, requete="ribat"),
                  "Monastère fortifié [Wikivoyage_Sousse.pdf, p. 3].", OK_VERDICT)
    result = make("single", llm, db_path).ask("Qu'est-ce que le ribat de Sousse ?")
    assert "XIIe" not in result["answer"] and result["sources"]


def test_orchestrator_cannot_answer_facts_without_delegating(db_path, fake_sources):
    direct = plan(action="repondre", reply="Le ribat date du XIIe siècle.")
    llm = FakeLLM(direct, direct, tool_call(DOC, requete="ribat"),
                  "Monastère fortifié [Wikivoyage_Sousse.pdf, p. 3].", OK_VERDICT)
    result = make("multi", llm, db_path).ask("Qu'est-ce que le ribat de Sousse ?")
    assert "XIIe" not in result["answer"] and result["sources"]
