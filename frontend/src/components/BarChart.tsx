import { formatCount, formatMoney, formatShare } from "../format";

export interface Bar {
  label: string;
  colour: string; // a class in styles.css, e.g. "fast_track"
  claim_count: number;
  avg_estimate: string;
  indicator_rate: string;
}

interface Props {
  heading: string; // what the rows are, e.g. "Loss type"
  bars: Bar[]; // in the order in which they are shown
}

// The longest bar fills its table cell; the others are in proportion to it.
export function ShareBar({
  count,
  largest,
  colour,
}: {
  count: number;
  largest: number; // more than zero
  colour: string;
}) {
  return (
    <svg className="bar" style={{ width: `${(count / largest) * 100}%` }} aria-hidden="true">
      <rect className={colour} width="100%" height="100%" />
    </svg>
  );
}

// A bar chart and its numbers in one table: the bar shows the size at a glance, the cells
// beside it give the exact values. So nothing depends on seeing colours or using a mouse.
export function BarChart({ heading, bars }: Props) {
  const largest = Math.max(...bars.map((bar) => bar.claim_count));

  return (
    <table className="bar-chart">
      <thead>
        <tr>
          <th>{heading}</th>
          <th className="num">Claims</th>
          <th className="num">Average estimate</th>
          <th className="num">With an indicator</th>
        </tr>
      </thead>
      <tbody>
        {bars.map((bar) => (
          <tr key={bar.label}>
            <th scope="row">
              {bar.label}
              <ShareBar count={bar.claim_count} largest={largest} colour={bar.colour} />
            </th>
            <td className="num">{formatCount(bar.claim_count)}</td>
            <td className="num">{formatMoney(bar.avg_estimate)}</td>
            <td className="num">{formatShare(bar.indicator_rate)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
