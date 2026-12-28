"""POST /chat against the real database, with a scripted Ollama (FR-M05, AC-12)."""

import json
import logging
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.services import chat
from pipelines.config import IngestConfig
from pipelines.corpus import read_corpus
from pipelines.ingest import ingest
from tests.fake_ollama import fake_ollama

pytestmark = pytest.mark.db

CORPUS = Path(__file__).parents[2] / "corpus"
CLAUSES = [clause for document in read_corpus(CORPUS) for clause in document.clauses]
POSITION = {clause.clause_id: number for number, clause in enumerate(CLAUSES)}
QUESTION = "Is windscreen damage covered under third party only?"


class FakeModels:
    """Each clause gets its own direction, so a test decides which clauses are closest."""

    def __init__(self) -> None:
        self.closest = ["PW-D.4"]
        self.reply = {"answer": "No.", "clause_ids": ["PW-D.4"]}
        self.delay = 0.0
        self.prompts: list[str] = []
        self.during_the_answer = lambda: None

    def answer(self, path: str, body: dict) -> tuple[int, dict]:
        if path == "/api/embed":
            return 200, {"embeddings": self._vectors(body["input"])}
        self.during_the_answer()
        time.sleep(self.delay)
        self.prompts.append(body["messages"][1]["content"])
        return 200, {"message": {"content": json.dumps(self.reply)}, "done_reason": "stop"}

    def _vectors(self, texts: list[str]) -> list[list[float]]:
        if texts[0].startswith("search_document: "):
            return [[float(n == i) for n in range(768)] for i in range(len(texts))]
        weights = [0.0] * 768
        for rank, clause_id in enumerate(self.closest):
            weights[POSITION[clause_id]] = 0.3**rank
        return [weights]


@pytest.fixture
def models() -> FakeModels:
    return FakeModels()


@pytest.fixture
def chat_app(prepared_db, settings, models) -> Iterator:
    """The app with the clauses loaded and a scripted Ollama."""
    pipeline_url = prepared_db.sqlalchemy_url("claimpilot_pipeline").replace("+psycopg", "", 1)
    with fake_ollama(models.answer) as url:
        ingest(CORPUS, IngestConfig(pipeline_url, url, settings.embed_model))
        yield create_app(settings.model_copy(update={"ollama_base_url": url}))
    _empty_chunks(prepared_db)


@pytest.fixture
def ask(chat_app, handler_headers):
    client = TestClient(chat_app, raise_server_exceptions=False)

    def _ask(question: str = QUESTION, **filters):
        body = {"question": question, **filters}
        return client.post("/api/v1/chat", json=body, headers=handler_headers)

    return _ask


def _empty_chunks(test_db) -> None:
    with test_db.connect("admin") as admin:
        admin.execute("TRUNCATE chunks")


def test_an_answer_with_its_source_from_the_database(ask, models) -> None:
    models.reply["answer"] = "No. Third party only does not include the windscreen."
    response = ask()
    assert response.status_code == 200, response.text
    body = response.json()
    clause = CLAUSES[POSITION["PW-D.4"]]
    assert body["answerable"] is True
    assert body["answer"] == "No. Third party only does not include the windscreen."
    assert body["citations"] == [
        {
            "document": "Motor Policy Wording",
            "section": clause.section,
            "clause_id": "PW-D.4",
            "title": clause.title,
            "text": clause.text,
        }
    ]
    assert body["searched"][0] == {"clause_id": "PW-D.4", "similarity": 1.0}
    assert len(body["searched"]) == 8


def test_the_closest_clauses_come_first(ask, models) -> None:
    models.closest = ["CM-7.1", "PW-C.1", "PW-D.4"]
    searched = [clause["clause_id"] for clause in ask().json()["searched"]]
    assert searched[:3] == ["CM-7.1", "PW-C.1", "PW-D.4"]


def test_the_filters_limit_what_is_searched(ask, models) -> None:
    cover_types = {clause.clause_id: clause.cover_types for clause in CLAUSES}
    models.closest = ["PW-D.4", "CM-7.1", "PW-C.1"]  # PW-C.1 is for comprehensive cover only

    searched = [c["clause_id"] for c in ask(cover_type="TPO").json()["searched"]]
    assert searched[:2] == ["PW-D.4", "CM-7.1"]
    assert all("TPO" in cover_types[clause_id] for clause_id in searched)
    assert "The policy in question has third party only cover." in models.prompts[-1]

    models.closest = ["CM-7.1", "PW-D.4"]
    models.reply["clause_ids"] = ["CM-7.1"]
    body = ask(document="claims_handling_manual").json()
    assert all(c["clause_id"].startswith("CM-") for c in body["searched"])
    assert body["citations"][0]["document"] == "Claims Handling Manual"


def test_a_question_the_documents_do_not_answer(ask, models) -> None:
    models.reply = {"answer": "Not found", "clause_ids": []}
    response = ask("Can I add my son as a second driver?")
    body = response.json()
    assert response.status_code == 200
    assert (body["answerable"], body["citations"]) == (False, [])
    assert body["answer"] == "Not found in the available sources."
    assert len(body["searched"]) == 8


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"question": "   "},
        {"question": "x" * 501},
        {"question": "Is it\x00 covered?"},
        {"question": QUESTION, "cover_type": "GOLD"},
        {"question": QUESTION, "document": "secrets"},
        {"question": QUESTION, "history": []},
    ],
)
def test_a_malformed_question_is_refused(client, handler_headers, body) -> None:
    response = client.post("/api/v1/chat", json=body, headers=handler_headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def _unavailable(response) -> str:
    assert response.status_code == 503, response.text
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    return response.json()["error"]["message"]


def test_clauses_that_are_not_loaded(ask, prepared_db) -> None:
    _empty_chunks(prepared_db)
    assert _unavailable(ask()) == chat.NOT_LOADED


def test_clauses_embedded_by_another_model_do_not_count(ask, chat_app) -> None:
    chat_app.state.settings = chat_app.state.settings.model_copy(update={"embed_model": "other"})
    assert _unavailable(ask()) == chat.NOT_LOADED


def test_ollama_is_not_running(ask, chat_app) -> None:
    nobody = {"ollama_base_url": "http://127.0.0.1:9"}
    chat_app.state.settings = chat_app.state.settings.model_copy(update=nobody)
    assert _unavailable(ask()) == chat.NO_MODEL


def test_a_model_that_gives_no_usable_reply(ask, models) -> None:
    models.reply = {"answer": "Yes."}
    assert _unavailable(ask()) == chat.NOT_USABLE


def test_a_model_that_is_too_slow(ask, models, monkeypatch) -> None:
    monkeypatch.setattr(chat, "TIME_LIMIT_S", 0.3)
    models.delay = 1
    started = time.monotonic()
    assert _unavailable(ask()) == chat.TOO_SLOW
    assert time.monotonic() - started < 0.9


def test_the_backend_gives_up_after_three_minutes_and_before_nginx() -> None:
    assert chat.TIME_LIMIT_S == 180
    assert chat.TOO_SLOW == "The answer took longer than 180 seconds. Try again"
    nginx = (Path(__file__).resolve().parents[2] / "frontend" / "nginx.conf").read_text()
    chat_block = nginx.split("location = /api/v1/chat {")[1].split("}")[0]
    assert "proxy_read_timeout 200s;" in chat_block


def test_no_database_connection_is_held_while_the_model_writes(ask, models, chat_app) -> None:
    in_use = []
    models.during_the_answer = lambda: in_use.append(chat_app.state.engine.pool.checkedout())
    assert ask().status_code == 200
    assert in_use == [0]


def test_the_log_has_the_clauses_but_not_the_question(ask, caplog) -> None:
    with caplog.at_level(logging.INFO, logger="backend"):
        ask("Is Mrs Example of 12 Sample Road covered?")
    (line,) = [record for record in caplog.records if record.name == "backend.chat"]
    assert line.fields["result"] == "ANSWERED"
    assert line.fields["cited"] == ["PW-D.4"]
    assert "Example" not in "".join(str(vars(record)) for record in caplog.records)
