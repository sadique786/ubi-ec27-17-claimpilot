"""Read the Markdown corpus (policy wording and claims manual) as numbered clauses.

Each clause is a level-3 heading that starts with its permanent ID, then a line naming
the cover types it applies to, then its text:

    ### PW-B.3 Theft of the vehicle
    Applies to: TPFT, COMP

    We cover loss of or damage to ...

The format is strict on purpose: a clause that cannot be read fails loudly here instead
of quietly missing from citations. M5 turns each clause into search chunks.
"""

import re
from dataclasses import dataclass

COVER_TYPES = ("TPO", "TPFT", "COMP")
CLAUSE_ID = re.compile(r"(?:PW|CM)-(?:[A-Z]|\d+)\.\d+")
_HEADING = re.compile(rf"^### ({CLAUSE_ID.pattern}) (\S.*)$")
_APPLIES_TO = "Applies to: "


@dataclass(frozen=True)
class Clause:
    clause_id: str
    title: str
    section: str
    cover_types: tuple[str, ...]
    text: str


def parse_clauses(markdown: str) -> list[Clause]:
    """Split one corpus document into its clauses, in document order.

    Raises ValueError for a malformed clause heading, a missing or unknown cover type,
    an empty clause, a clause outside any section, or a repeated clause ID.
    """
    clauses: list[Clause] = []
    section = ""
    heading: tuple[str, str] | None = None
    body: list[str] = []

    def close() -> None:
        if heading is not None:
            clauses.append(_clause(heading, section, body))

    for line in markdown.splitlines():
        if line.startswith("## "):
            close()
            heading, section = None, line[3:].strip()
        elif line.startswith("### "):
            close()
            match = _HEADING.match(line)
            if match is None:
                raise ValueError(f"heading without a valid clause ID: {line!r}")
            heading, body = (match[1], match[2].strip()), []
        elif heading is not None:
            body.append(line)
    close()

    seen: set[str] = set()
    for clause in clauses:
        if clause.clause_id in seen:
            raise ValueError(f"{clause.clause_id}: used more than once")
        seen.add(clause.clause_id)
    return clauses


def _clause(heading: tuple[str, str], section: str, body: list[str]) -> Clause:
    clause_id, title = heading
    if not section:
        raise ValueError(f"{clause_id}: not inside a section")
    if not body or not body[0].startswith(_APPLIES_TO):
        raise ValueError(f"{clause_id}: the line after the heading must be 'Applies to: ...'")
    cover_types = tuple(part.strip() for part in body[0][len(_APPLIES_TO) :].split(","))
    unknown = [cover for cover in cover_types if cover not in COVER_TYPES]
    if unknown:
        raise ValueError(f"{clause_id}: unknown cover type {', '.join(unknown)}")
    text = "\n".join(body[1:]).strip()
    if not text:
        raise ValueError(f"{clause_id}: empty clause")
    return Clause(clause_id, title, section, cover_types, text)
