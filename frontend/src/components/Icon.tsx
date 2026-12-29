// The app's own small set of outline icons: 20 x 20 units, one line width, the colour of the
// text beside them. They only decorate, so a screen reader skips them.
const PATHS = {
  brand: "M4 10.5l4 4 8-9",
  overview: "M3 3h6v6H3zM11 3h6v6h-6zM3 11h6v6H3zM11 11h6v6h-6z",
  queue: "M3 5h2M3 10h2M3 15h2M8 5h9M8 10h9M8 15h9",
  newClaim: "M10 4v12M4 10h12",
  approvals: "M3.5 10.5l4 4 9-9",
  chat: "M3 4h14v10H9l-4 3v-3H3z",
  quality: "M10 2.5l6.5 2.5v5c0 4-3 6.5-6.5 7.5C6.5 16.5 3.5 14 3.5 10V5z",
  menu: "M3 6h14M3 10h14M3 14h14",
  close: "M5 5l10 10M15 5L5 15",
  search: "M9 3.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11zM13 13l4 4",
  flag: "M5 17V3h10l-2.5 3.5L15 10H5",
  down: "M10 4v12M5 11l5 5 5-5",
  up: "M10 16V4M5 9l5-5 5 5",
};

export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 20 20" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
