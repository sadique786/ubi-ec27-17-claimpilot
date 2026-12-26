import { useState } from "react";
import { ROUTES, type MonthMetrics, type Route } from "../api/types";
import { formatCount, formatMonth, humanize } from "../format";

const HEIGHT = 200; // of the drawing area in pixels
const GAP = 2; // between two parts of a column

interface Month {
  month: string; // "2026-08-01"
  counts: Record<Route, number>;
  total: number;
}

// One entry per calendar month from the first to the last. The API has no rows for a month
// without claims; leaving such a month out would hide the gap.
export function everyMonth(rows: MonthMetrics[]): Month[] {
  const names = rows.map((row) => row.month).sort();
  const last = names[names.length - 1];
  const months: Month[] = [];
  for (let month = names[0]; month <= last; month = nextMonth(month)) {
    const count = (route: Route) =>
      rows.find((row) => row.month === month && row.preliminary_route === route)?.claim_count ?? 0;
    const counts = {
      FAST_TRACK: count("FAST_TRACK"),
      STANDARD: count("STANDARD"),
      COMPLEX: count("COMPLEX"),
    };
    months.push({ month, counts, total: counts.FAST_TRACK + counts.STANDARD + counts.COMPLEX });
  }
  return months;
}

// "2025-12-01" -> "2026-01-01"
function nextMonth(month: string): string {
  const date = new Date(month);
  date.setUTCMonth(date.getUTCMonth() + 1);
  return date.toISOString().slice(0, 10);
}

// The smallest round step (1, 2, 5, 10, 20, 50, ...) that needs at most five of them.
export function gridStep(largest: number): number {
  for (let power = 1; ; power *= 10) {
    for (const factor of [1, 2, 5]) {
      if (factor * power * 5 >= largest) return factor * power;
    }
  }
}

interface Props {
  rows: MonthMetrics[]; // at least one
}

// Claims per month as stacked columns. Horizontal positions are percentages, so the drawing
// fits any screen width while the text keeps its size.
export function MonthChart({ rows }: Props) {
  const [selected, setSelected] = useState<Month | null>(null); // the month under the mouse
  const months = everyMonth(rows);

  const largest = Math.max(...months.map((m) => m.total));
  const step = gridStep(largest);
  const top = Math.ceil(largest / step) * step; // the count at the upper edge
  const gridLines = Array.from({ length: top / step + 1 }, (_, i) => i * step);
  const pixels = (count: number) => (count / top) * HEIGHT;
  const slot = 100 / months.length; // the width of one month in percent

  const countOf = (route: Route) =>
    selected ? selected.counts[route] : months.reduce((sum, m) => sum + m.counts[route], 0);

  return (
    <>
      <p className="legend">
        <span>{selected ? formatMonth(selected.month) : "All months"}</span>
        {ROUTES.map((route) => (
          <span key={route}>
            <svg className="swatch" aria-hidden="true">
              <rect className={route.toLowerCase()} width="100%" height="100%" />
            </svg>
            {humanize(route)} {formatCount(countOf(route))}
          </span>
        ))}
      </p>

      <svg
        className="month-chart"
        height={HEIGHT + 40}
        role="img"
        aria-label="Claims reported per month, stacked by suggested route. The table below has the numbers."
        onPointerLeave={() => setSelected(null)}
      >
        {/* Move the drawing down a little, so the top label is not cut off. */}
        <g transform="translate(0, 8)">
          {gridLines.map((count) => (
            <g key={count}>
              <rect className="grid" y={HEIGHT - pixels(count)} width="100%" height="1" />
              <text x="-6" y={HEIGHT - pixels(count) + 4} textAnchor="end">
                {formatCount(count)}
              </text>
            </g>
          ))}
          {months.map((m, i) => (
            <g key={m.month}>
              <g opacity={selected === null || selected.month === m.month ? 1 : 0.5}>
                <Column month={m} left={(i + 0.22) * slot} width={0.56 * slot} pixels={pixels} />
              </g>
              {/* The labels are three months apart, so that they fit on a phone. */}
              {["01", "04", "07", "10"].includes(m.month.slice(5, 7)) && (
                <text x={`${(i + 0.5) * slot}%`} y={HEIGHT + 16} textAnchor="middle">
                  {formatMonth(m.month).slice(0, 3)}
                </text>
              )}
              {m.month.slice(5, 7) === "01" && (
                <text x={`${(i + 0.5) * slot}%`} y={HEIGHT + 30} textAnchor="middle">
                  {m.month.slice(0, 4)}
                </text>
              )}
              {/* Invisible, and as large as the whole slot: a small column is easy to hit. */}
              <rect
                data-testid={m.month}
                x={`${i * slot}%`}
                width={`${slot}%`}
                height={HEIGHT}
                fill="transparent"
                onPointerEnter={() => setSelected(m)}
              />
            </g>
          ))}
        </g>
      </svg>

      <details>
        <summary>Show the numbers as a table</summary>
        <table>
          <thead>
            <tr>
              <th>Month</th>
              {ROUTES.map((route) => (
                <th key={route} className="num">
                  {humanize(route)}
                </th>
              ))}
              <th className="num">Total</th>
            </tr>
          </thead>
          <tbody>
            {months.map((m) => (
              <tr key={m.month}>
                <th scope="row">{formatMonth(m.month)}</th>
                {ROUTES.map((route) => (
                  <td key={route} className="num">
                    {formatCount(m.counts[route])}
                  </td>
                ))}
                <td className="num">{formatCount(m.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </>
  );
}

// From the bottom: fast track, standard, complex.
function Column({
  month,
  left,
  width,
  pixels,
}: {
  month: Month;
  left: number; // percent
  width: number; // percent
  pixels: (count: number) => number;
}) {
  return ROUTES.map((route, i) => {
    const below = ROUTES.slice(0, i).reduce((sum, r) => sum + month.counts[r], 0);
    const height = pixels(month.counts[route]);
    // A white gap separates this part from the one below. A very small part has no room.
    const gap = below > 0 && height > 2 * GAP ? GAP : 0;
    return (
      <rect
        key={route}
        className={route.toLowerCase()}
        x={`${left}%`}
        width={`${width}%`}
        y={HEIGHT - pixels(below) - height}
        height={height - gap}
      />
    );
  });
}
