"""The corpus must be readable as clauses with unique, resolvable IDs (R5, ER-G)."""

from pathlib import Path

import pytest

from pipelines.corpus import CLAUSE_ID, parse_clauses, read_corpus

CORPUS = Path(__file__).resolve().parents[3] / "corpus"
DOCUMENTS = {"motor_policy_wording.md": "PW-", "claims_handling_manual.md": "CM-"}

VALID = "# Doc\n\n## Section B\n\n### PW-B.3 Theft\nApplies to: TPFT, COMP\n\nWe cover theft.\n"


def _text(name: str) -> str:
    return (CORPUS / name).read_text(encoding="utf-8")


def test_a_clause_is_read_with_all_its_parts() -> None:
    [clause] = parse_clauses(VALID)
    assert (clause.clause_id, clause.title, clause.section) == ("PW-B.3", "Theft", "Section B")
    assert clause.cover_types == ("TPFT", "COMP")
    assert clause.text == "We cover theft."


@pytest.mark.parametrize(
    ("broken", "message"),
    [
        (VALID.replace("PW-B.3 ", ""), "valid clause ID"),
        (VALID.replace("Applies to: TPFT, COMP\n", ""), "Applies to"),
        (VALID.replace("COMP", "FULL"), "unknown cover type FULL"),
        (VALID.replace("We cover theft.", ""), "empty clause"),
        (VALID.replace("## Section B\n", ""), "not inside a section"),
        (VALID + "\n" + VALID, "more than once"),
    ],
)
def test_a_malformed_clause_is_an_error(broken: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_clauses(broken)


@pytest.mark.parametrize(("name", "prefix"), DOCUMENTS.items())
def test_each_document_parses_and_uses_its_own_prefix(name: str, prefix: str) -> None:
    clauses = parse_clauses(_text(name))
    assert clauses
    assert all(clause.clause_id.startswith(prefix) for clause in clauses)


def test_every_clause_mentioned_in_the_corpus_exists() -> None:
    known = {c.clause_id for name in DOCUMENTS for c in parse_clauses(_text(name))}
    mentioned = {found for name in DOCUMENTS for found in CLAUSE_ID.findall(_text(name))}
    assert mentioned - known == set()


def test_read_corpus_gives_both_documents_and_the_text_to_embed() -> None:
    wording, manual = read_corpus(CORPUS)
    assert (wording.doc_id, wording.title) == ("motor_policy_wording", "Motor Policy Wording")
    assert (len(wording.clauses), len(manual.clauses)) == (45, 33)
    [clause] = parse_clauses(VALID)
    assert clause.search_text == "Section B\nTheft\nWe cover theft."
