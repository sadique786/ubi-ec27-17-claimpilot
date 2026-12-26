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
