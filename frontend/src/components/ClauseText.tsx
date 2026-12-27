import type { CitedClause } from "../api/types";

// One source: closed it shows the clause ID and title, open the text. The text comes from
// the database, not from the model, so the user can check an answer against it.
export function ClauseSource({ clause, origin }: { clause: CitedClause; origin?: string }) {
  return (
    <details>
      <summary>
        <strong>{clause.clause_id}</strong> {clause.title}
      </summary>
      {origin && <p className="small">{origin}</p>}
      <ClauseText text={clause.text} />
    </details>
  );
}

// Shows a clause as it looks in the document. The documents use two kinds of Markdown that
// would be hard to read as plain text: tables and bold words. Everything stays text for
// React, so nothing in a clause can run as HTML.
export function ClauseText({ text }: { text: string }) {
  // A group in split() keeps the match, so every second part is a table.
  const parts = text.split(/((?:^\|.*(?:\n|$))+)/m);
  return parts.map((part, i) =>
    i % 2 === 1 ? (
      <Table key={i} lines={part.trim().split("\n")} />
    ) : part.trim() === "" ? null : (
      <p key={i} className="free-text">
        <Bold text={part.trim()} />
      </p>
    ),
  );
}

function Table({ lines }: { lines: string[] }) {
  const cellsOf = (line: string) => line.trim().slice(1, -1).split("|");
  const [head, , ...rows] = lines; // the second line only separates the head
  return (
    <table>
      <thead>
        <tr>
          {cellsOf(head).map((cell, i) => (
            <th key={i}>{cell.trim()}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i}>
            {cellsOf(row).map((cell, j) => (
              <td key={j}>
                <Bold text={cell.trim()} />
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Bold({ text }: { text: string }) {
  return text
    .split(/\*\*(.+?)\*\*/)
    .map((part, i) => (i % 2 === 1 ? <strong key={i}>{part}</strong> : part));
}
