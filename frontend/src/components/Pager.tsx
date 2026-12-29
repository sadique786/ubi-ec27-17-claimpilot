import { formatCount } from "../format";

interface Props {
  data: { page: number; size: number; total: number }; // any paginated API answer
  what: string; // singular name of the items, e.g. "claim"
  onPage: (page: number) => void;
}

// Use it only when there is at least one item (total > 0).
export function Pager({ data, what, onPage }: Props) {
  const { page, size, total } = data;
  const totalPages = Math.ceil(total / size);

  // The page number comes from the URL, so it can point past the end.
  if (page > totalPages) {
    return (
      <p>
        There is no page {formatCount(page)}.{" "}
        <button type="button" className="link" onClick={() => onPage(totalPages)}>
          Go to the last page ({formatCount(totalPages)})
        </button>
      </p>
    );
  }

  return (
    <nav className="pager" aria-label="Pagination">
      <button
        type="button"
        className="secondary"
        disabled={page <= 1}
        onClick={() => onPage(page - 1)}
      >
        Previous
      </button>
      <span>
        Page {formatCount(page)} of {formatCount(totalPages)} ({formatCount(total)}{" "}
        {total === 1 ? what : `${what}s`})
      </span>
      <button
        type="button"
        className="secondary"
        disabled={page >= totalPages}
        onClick={() => onPage(page + 1)}
      >
        Next
      </button>
    </nav>
  );
}
