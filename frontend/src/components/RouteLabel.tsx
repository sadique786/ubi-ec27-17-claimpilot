import { ROUTES, type Disposition } from "../api/types";
import { humanize } from "../format";
import { Icon } from "./Icon";

// A queue or route with its sign: one, two or three bars from fast track to complex, a flag
// for a special investigation. The word is always there, so nothing depends on the colour.
export function RouteLabel({ route }: { route: Disposition }) {
  return (
    <span className="route">
      {route === "SIU_REFERRAL" ? (
        <Icon name="flag" />
      ) : (
        <svg className="level" viewBox="0 0 14 12" aria-hidden="true">
          {ROUTES.map((step, i) => (
            <rect
              key={step}
              className={i <= ROUTES.indexOf(route) ? route.toLowerCase() : "unused"}
              x={i * 5}
              y={8 - i * 4}
              width="4"
              height={4 + i * 4}
              rx="1"
            />
          ))}
        </svg>
      )}
      {humanize(route)}
    </span>
  );
}
