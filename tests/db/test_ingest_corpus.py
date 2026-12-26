"""Loading the corpus: repeatable, only what changed, and all or nothing (M5.2)."""

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from psycopg import DataError

from pipelines import cli, ingest
from pipelines.config import IngestConfig
from pipelines.embedding import EmbeddingError
from tests.fake_ollama import fake_ollama

pytestmark = pytest.mark.db

CORPUS = Path(__file__).resolve().parents[2] / "corpus"
CLAUSES = 78
MODEL = "nomic-embed-text"


class FakeModel:
    """Answers /api/embed with vectors of a chosen length and remembers the texts."""

    def __init__(self) -> None:
        self.url = ""
        self.dimensions = 768
        self.last_value = None  # replaces the last number of the last vector
        self.texts: list[str] = []

    def answer(self, path: str, body: dict) -> tuple[int, dict]:
        assert path == "/api/embed"
        self.texts += body["input"]
        vectors = [[float(len(text))] * self.dimensions for text in body["input"]]
        if self.last_value is not None:
            vectors[-1][-1] = self.last_value
        return 200, {"embeddings": vectors}


@pytest.fixture
def model() -> Iterator[FakeModel]:
    fake = FakeModel()
    with fake_ollama(fake.answer) as url:
        fake.url = url
        yield fake


@pytest.fixture
def config(test_db, model) -> Iterator[IngestConfig]:
    with test_db.connect("admin") as admin:
        admin.execute("TRUNCATE chunks")
    url = test_db.sqlalchemy_url("claimpilot_pipeline")
    yield IngestConfig(url.replace("+psycopg", "", 1), model.url, MODEL)
    with test_db.connect("admin") as admin:  # leave nothing for other test files
        admin.execute("TRUNCATE chunks")


@pytest.fixture
def corpus(tmp_path: Path) -> Path:
    return Path(shutil.copytree(CORPUS, tmp_path / "corpus"))


def _edit(corpus: Path, old: str, new: str) -> None:
    path = corpus / "motor_policy_wording.md"
    text = path.read_text("utf-8")
    assert text.count(old) == 1
    path.write_text(text.replace(old, new), "utf-8")


def _rows(test_db) -> dict[str, tuple]:
    """Every column of every clause except the generated id."""
    with test_db.connect("claimpilot_app") as app:
        rows = app.execute(
            "SELECT clause_id, doc_id, doc_title, section, title, content, cover_types,"
            " content_sha256, embed_model, embedding::text, embedded_at FROM chunks"
        ).fetchall()
    return {row[0]: row[1:] for row in rows}


def test_every_clause_is_stored_with_its_metadata(test_db, config, corpus, model) -> None:
    summary = ingest.ingest(corpus, config)
    assert summary == {
        **{"embed_model": MODEL, "clauses": CLAUSES, "embedded": CLAUSES},
        **{"unchanged": 0, "removed": 0},
    }
    rows = _rows(test_db)
    assert len(rows) == CLAUSES
    doc_id, doc_title, section, title, content, cover_types, *_ = rows["PW-D.4"]
    assert (doc_id, doc_title) == ("motor_policy_wording", "Motor Policy Wording")
    assert section == "Section D: Windscreen and windows"
    assert title == "No windscreen cover without comprehensive cover"
    assert content.endswith("Windscreen damage to the insured vehicle is not covered.")
    assert cover_types == ["TPO", "TPFT"]
    assert all(text.startswith("search_document: ") for text in model.texts)


def test_a_second_run_changes_nothing_and_embeds_nothing(test_db, config, corpus, model) -> None:
    ingest.ingest(corpus, config)
    before = _rows(test_db)
    model.texts.clear()
    summary = ingest.ingest(corpus, config)
    assert (summary["embedded"], summary["unchanged"], summary["removed"]) == (0, CLAUSES, 0)
    assert model.texts == []
    assert _rows(test_db) == before  # also the same embedded_at


def test_only_a_changed_clause_is_embedded_again(test_db, config, corpus, model) -> None:
    ingest.ingest(corpus, config)
    before = _rows(test_db)
    model.texts.clear()
    _edit(corpus, "one fixed excess of **£75**", "one fixed excess of **£80**")
    assert ingest.ingest(corpus, config)["embedded"] == 1
    assert len(model.texts) == 1
    after = _rows(test_db)
    assert [c for c in after if after[c] != before[c]] == ["PW-E.4"]
    assert "£80" in after["PW-E.4"][4]


def test_a_changed_cover_type_is_stored(test_db, config, corpus) -> None:
    ingest.ingest(corpus, config)
    _edit(corpus, "### PW-B.5 No fire and theft cover under third party only\nApplies to: TPO", "@")
    _edit(
        corpus, "@", "### PW-B.5 No fire and theft cover under third party only\nApplies to: TPFT"
    )
    assert ingest.ingest(corpus, config)["embedded"] == 1
    assert _rows(test_db)["PW-B.5"][5] == ["TPFT"]


def test_a_clause_that_left_the_documents_is_removed(test_db, config, corpus) -> None:
    ingest.ingest(corpus, config)
    path = corpus / "claims_handling_manual.md"
    text = path.read_text("utf-8")
    path.write_text(text[: text.index("### CM-8.4")], "utf-8")
    summary = ingest.ingest(corpus, config)
    assert (summary["embedded"], summary["removed"]) == (0, 1)
    assert "CM-8.4" not in _rows(test_db)


def test_another_model_embeds_everything_again(test_db, config, corpus) -> None:
    ingest.ingest(corpus, config)
    other = IngestConfig(config.database_url, config.ollama_base_url, "another-model")
    assert ingest.ingest(corpus, other)["embedded"] == CLAUSES
    assert {row[7] for row in _rows(test_db).values()} == {"another-model"}


def test_nothing_changes_when_ollama_is_not_running(test_db, config, corpus) -> None:
    ingest.ingest(corpus, config)
    before = _rows(test_db)
    _edit(corpus, "one fixed excess of **£75**", "one fixed excess of **£80**")
    with fake_ollama(lambda path, body: (200, {})) as stopped:
        pass
    with pytest.raises(EmbeddingError, match="no answer from Ollama"):
        ingest.ingest(corpus, IngestConfig(config.database_url, stopped, MODEL))
    assert _rows(test_db) == before


def test_a_model_with_another_vector_length_is_refused(test_db, config, corpus, model) -> None:
    model.dimensions = 384
    with pytest.raises(DataError, match="expected 768 dimensions, not 384"):
        ingest.ingest(corpus, config)
    assert _rows(test_db) == {}


def test_a_failed_write_undoes_the_ones_before_it(test_db, config, corpus, model) -> None:
    ingest.ingest(corpus, config)
    before = _rows(test_db)
    _edit(corpus, "one fixed excess of **£75**", "one fixed excess of **£80**")
    _edit(corpus, "within 30 days of the loss date", "within 40 days of the loss date")
    model.last_value = float("nan")  # the first UPDATE works, PostgreSQL refuses the second
    with pytest.raises(DataError, match="NaN not allowed"):
        ingest.ingest(corpus, config)
    assert _rows(test_db) == before


def test_the_command_reports_success_and_failure(
    monkeypatch, capsys, caplog, config, corpus
) -> None:
    monkeypatch.setenv("DATABASE_URL", config.database_url)
    monkeypatch.setenv("OLLAMA_BASE_URL", config.ollama_base_url)
    monkeypatch.setenv("EMBED_MODEL", MODEL)
    assert cli.main(["ingest-corpus", "--corpus", str(corpus)]) == 0
    assert f'"embedded": {CLAUSES}' in capsys.readouterr().out
    monkeypatch.delenv("EMBED_MODEL")
    assert cli.main(["ingest-corpus", "--corpus", str(corpus)]) == 1
    assert "missing environment variables: EMBED_MODEL" in caplog.text


def test_only_the_pipeline_role_may_load(test_db, config, corpus) -> None:
    app = test_db.sqlalchemy_url("claimpilot_app").replace("+psycopg", "", 1)
    with pytest.raises(PermissionError, match="must connect as claimpilot_pipeline"):
        ingest.ingest(corpus, IngestConfig(app, config.ollama_base_url, MODEL))
