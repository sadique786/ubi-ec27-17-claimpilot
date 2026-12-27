"""The agent's four look-ups against the real sample: they read one claim and nothing else."""

import json
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import InternalError

from ai.agent.graph import ToolError, run_agent
from backend.app import agent_tools
from backend.app.agent_tools import open_case
from pipelines.config import IngestConfig
from pipelines.corpus import read_corpus
from pipelines.ingest import ingest
from tests.fake_ollama import fake_ollama

pytestmark = pytest.mark.db

CORPUS = Path(__file__).parents[2] / "corpus"
CLAUSES = {c.clause_id: c for document in read_corpus(CORPUS) for c in document.clauses}


class Ollama:
    """Every text gets the vector of the first clause, unless embedding is switched off."""

    def __init__(self) -> None:
        self.replies: list[dict] = []
        self.questions: list[str] = []
        self.embeds = True

    def answer(self, path: str, body: dict) -> tuple[int, dict]:
        if path == "/api/chat":
            return 200, {"message": self.replies.pop(0), "done_reason": "stop"}
        texts = body["input"]
        if texts[0].startswith("search_document: "):
            vectors = [[float(n == i) for n in range(768)] for i in range(len(texts))]
            return 200, {"embeddings": vectors}
        self.questions += texts
        if not self.embeds:
            return 500, {"error": "no model"}
        return 200, {"embeddings": [[1.0] + [0.0] * 767]}


@pytest.fixture
def ollama() -> Ollama:
    return Ollama()


@pytest.fixture
def config(prepared_db, settings, ollama) -> Iterator:
    """Settings of an app whose clauses are loaded and whose Ollama is scripted."""
    pipeline_url = prepared_db.sqlalchemy_url("claimpilot_pipeline").replace("+psycopg", "", 1)
    with fake_ollama(ollama.answer) as url:
        ingest(CORPUS, IngestConfig(pipeline_url, url, settings.embed_model))
        yield settings.model_copy(update={"ollama_base_url": url})
    with prepared_db.connect("admin") as admin:
        admin.execute("TRUNCATE chunks")


@pytest.fixture
def engine(settings) -> Iterator:
    engine = create_engine(settings.database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def case_of(engine, config):
    return lambda claim_id: open_case(engine, config, claim_id, time.monotonic() + 10)


# Two claims of the sample: covered, fast track and nothing unusual; and an unknown policy.
SIMPLE, NO_POLICY = "CLM-S-0004", "CLM-S-0009"


def test_get_claim_returns_the_facts_as_reported(case_of, prepared_db) -> None:
    case = case_of("CLM-S-0001")
    claim = case.open_toolbox(None).tools["get_claim"]("CLM-S-0001")
    with prepared_db.connect("admin") as admin:
        stored = admin.execute(
            "SELECT policy_no, loss_date::text, description, estimated_amount::text, circumstance"
            " FROM claims WHERE claim_id = 'CLM-S-0001'"
        ).fetchone()
    names = ("policy_no", "loss_date", "description", "estimated_amount", "circumstance")
    assert tuple(claim[name] for name in names) == stored
    assert case.description == claim["description"]
    json.dumps(claim)  # the trace stores it as JSON


def test_get_policy_leaves_out_the_age_of_the_driver(case_of) -> None:
    tools = case_of("CLM-S-0001").open_toolbox(None).tools
    policy_no = tools["get_claim"]("CLM-S-0001")["policy_no"]
    policy = tools["get_policy"](policy_no)
    assert policy["policy_no"] == policy_no and policy["cover_type"]
    assert not [name for name in policy if "age" in name or "driver_a" in name]
    json.dumps(policy)


def test_score_indicators_returns_the_stored_result_of_the_rules(case_of, prepared_db) -> None:
    case = case_of("CLM-S-0001")
    rules = case.open_toolbox(None).tools["score_indicators"]("CLM-S-0001")
    with prepared_db.connect("admin") as admin:
        stored = admin.execute(
            "SELECT coverage_result, coverage_clause_ids, preliminary_route, score"
            " FROM triage_scores WHERE claim_id = 'CLM-S-0001'"
        ).fetchone()
    names = ("coverage_result", "coverage_clause_ids", "preliminary_route", "score")
    assert tuple(rules[name] for name in names) == stored
    assert (case.coverage_result, list(case.rule_clause_ids)) == stored[:2]
    json.dumps(rules)


def test_the_tools_answer_only_about_the_claim_of_the_run(case_of) -> None:
    tools = case_of("CLM-S-0001").open_toolbox(None).tools
    for name in ("get_claim", "score_indicators"):
        with pytest.raises(ToolError, match="about CLM-S-0001 only"):
            tools[name]("CLM-S-0002")
    with pytest.raises(ToolError, match="The policy of this claim is POL-"):
        tools["get_policy"]("POL-S-9999")


def test_a_claim_without_a_known_policy(case_of) -> None:
    case = case_of(NO_POLICY)
    toolbox = case.open_toolbox(None)
    assert case.has_policy is False
    assert toolbox.actions == ("REQUEST_INFO",)
    with pytest.raises(ToolError, match="no known policy"):
        toolbox.tools["get_policy"]("POL-S-0001")


def test_a_simple_claim_may_get_the_offer_that_code_worked_out(case_of) -> None:
    toolbox = case_of(SIMPLE).open_toolbox(None)
    assert toolbox.actions == ("SETTLEMENT_OFFER", "REQUEST_INFO")
    possible = toolbox.tools["score_indicators"](SIMPLE)["possible_actions"]
    assert list(possible) == list(toolbox.actions)
    assert "(£" in possible["SETTLEMENT_OFFER"]


def test_two_indicators_allow_only_a_referral(case_of, prepared_db) -> None:
    with prepared_db.connect("admin") as admin:
        indicators = admin.execute(
            "SELECT indicators FROM triage_scores WHERE claim_id = %s", (SIMPLE,)
        ).fetchone()[0]
    two = [{"code": "A", "detail": "First"}, {"code": "B", "detail": "Second"}]
    _set_indicators(prepared_db, two)
    try:
        toolbox = case_of(SIMPLE).open_toolbox(None)
    finally:
        _set_indicators(prepared_db, indicators)
    assert toolbox.actions == ("REFER_SIU",)
    assert toolbox.tools["score_indicators"](SIMPLE)["indicators"] == ["First", "Second"]


def _set_indicators(test_db, indicators: list) -> None:
    with test_db.connect("admin") as admin:
        admin.execute(
            "UPDATE triage_scores SET indicators = %s WHERE claim_id = %s",
            (json.dumps(indicators), SIMPLE),
        )


def test_an_exclusion_that_only_the_description_mentions(case_of) -> None:
    toolbox = case_of(SIMPLE).open_toolbox("hire_or_reward")
    assert toolbox.actions == ("REQUEST_INFO",)
    assert "mentions hire or reward, but the recorded facts do not" in toolbox.warning
    rules = toolbox.tools["score_indicators"](SIMPLE)
    assert rules["warning"] == toolbox.warning
    assert rules["coverage_result"] == "COVERED"  # the warning never changes the cover


def test_an_exclusion_that_the_record_has_too_is_no_warning(case_of) -> None:
    case = case_of(SIMPLE)
    recorded = case.open_toolbox(None).tools["get_claim"](SIMPLE)["circumstance"]
    assert case.open_toolbox(recorded).warning is None


# --- search_wording -----------------------------------------------------------------


@pytest.fixture
def search(case_of):
    return case_of("CLM-S-0001").open_toolbox(None).tools["search_wording"]


def test_a_clause_id_finds_exactly_that_clause_without_a_model(search, ollama) -> None:
    found = search("PW-1.2, PW-B.5 and PW-Z.9")["clauses"]
    assert [clause["clause_id"] for clause in found] == ["PW-1.2", "PW-B.5"]
    assert found[0]["text"] == CLAUSES["PW-1.2"].text
    assert ollama.questions == []


@pytest.mark.parametrize("query", ["evidence for a theft", "PW-Z.9"])
def test_words_and_unknown_ids_find_the_closest_clauses(search, ollama, query) -> None:
    found = search(query)["clauses"]
    assert len(found) == agent_tools.CLAUSES
    assert found[0]["clause_id"] == next(iter(CLAUSES))
    assert ollama.questions == [f"search_query: {query}"]


def test_a_search_that_cannot_work(search, prepared_db) -> None:
    with pytest.raises(ToolError, match="longer than 500"):
        search("x" * 501)
    with prepared_db.connect("admin") as admin:
        admin.execute("TRUNCATE chunks")
    with pytest.raises(ToolError, match="not been loaded"):
        search("evidence for a theft")


# --- together -----------------------------------------------------------------------


def test_postgresql_refuses_a_write_on_the_connection_of_the_tools(engine) -> None:
    with (
        engine.execution_options(postgresql_readonly=True).connect() as connection,
        pytest.raises(InternalError, match="read-only transaction"),
    ):
        connection.execute(text("UPDATE claims SET version = version + 1"))
    with engine.connect() as connection:  # the pool gives back a normal connection
        assert connection.scalar(text("SHOW transaction_read_only")) == "off"


def test_a_whole_run_with_the_real_tools_changes_nothing(
    case_of, config, ollama, prepared_db
) -> None:
    def tables() -> list:
        with prepared_db.connect("admin") as admin:
            return [
                admin.execute(f"TABLE {table} ORDER BY 1").fetchall()
                for table in ("claims", "triage_scores", "recommendations", "audit_log")
            ]

    before = tables()
    case = case_of("CLM-S-0001")
    policy_no = case.open_toolbox(None).tools["get_claim"]("CLM-S-0001")["policy_no"]
    rule_ids = list(case.rule_clause_ids)
    look_ups = {
        "get_claim": {"claim_id": "CLM-S-0001"},
        "get_policy": {"policy_no": policy_no},
        "score_indicators": {"claim_id": "CLM-S-0001"},
        "search_wording": {"query": " ".join([*rule_ids, "CM-3.1"])},
    }
    reply = {
        "clause_ids": rule_ids,
        "coverage_result": case.coverage_result,
        "coverage_statement": "See the clauses.",
        "action": case.open_toolbox(None).actions[-1],
        "reason": "This fits best.",
        "next_steps": ["Call the customer."],
    }
    ollama.replies = [
        {"content": '{"found": "ordinary_accident"}'},
        {
            "content": "",
            "tool_calls": [
                {"function": {"name": name, "arguments": arguments}}
                for name, arguments in look_ups.items()
            ],
        },
        {"content": json.dumps(reply)},
    ]
    steps = []
    result = run_agent(
        case,
        base_url=config.ollama_base_url,
        model=config.llm_model,
        deadline=time.monotonic() + 10,
        on_step=steps.append,
    )
    assert (result.status, [step.error for step in steps if step.error]) == ("COMPLETED", [])
    assert [c["clause_id"] for c in result.proposal.citations] == sorted(rule_ids)
    assert result.proposal.warnings == ()
    assert tables() == before
