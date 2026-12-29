import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigationType } from "react-router";
import { useAuth } from "../auth/AuthContext";
import { roleLabel } from "../format";
import { Icon, type IconName } from "./Icon";

interface Screen {
  to: string;
  label: string;
  icon: IconName;
  end?: boolean; // active only at exactly this address
  teamLeaderOnly?: boolean;
  startsGroup?: boolean; // a thin line stands before it
}

// The menu: first the screens for working on claims, then those for looking something up.
// A screen is added when it is built.
const SCREENS: Screen[] = [
  { to: "/overview", label: "Overview", icon: "overview" },
  { to: "/claims", label: "Claims queue", icon: "queue", end: true },
  { to: "/claims/new", label: "New claim", icon: "newClaim" },
  // Only a convenience: the server refuses the list to anyone else.
  { to: "/approvals", label: "Approvals", icon: "approvals", teamLeaderOnly: true },
  { to: "/chat", label: "Wording chat", icon: "chat", startsGroup: true },
  { to: "/data-quality", label: "Data quality", icon: "quality" },
];

// The frame around every signed-in screen: menu, user and sign out. <Outlet /> is where
// React Router puts the current screen.
export function Layout() {
  const { session, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false); // matters only on narrow screens
  const header = useRef<HTMLElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);

  // A link to another screen starts at its top. After Back or Forward ("POP") the browser
  // decides the position itself.
  const { pathname } = useLocation();
  const navigationType = useNavigationType();
  useEffect(() => {
    if (navigationType !== "POP") window.scrollTo(0, 0);
  }, [pathname, navigationType]);

  // The open menu covers the page. So it closes on Escape, and when a click or the keyboard
  // focus goes to the page behind it.
  useEffect(() => {
    if (!menuOpen) return;
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      setMenuOpen(false);
      menuButton.current?.focus();
    }
    function closeWhenLeft(event: Event) {
      if (!header.current?.contains(event.target as Node)) setMenuOpen(false);
    }
    document.addEventListener("keydown", closeOnEscape);
    document.addEventListener("pointerdown", closeWhenLeft);
    document.addEventListener("focusin", closeWhenLeft);
    return () => {
      document.removeEventListener("keydown", closeOnEscape);
      document.removeEventListener("pointerdown", closeWhenLeft);
      document.removeEventListener("focusin", closeWhenLeft);
    };
  }, [menuOpen]);

  const screens = SCREENS.filter(
    (screen) => !screen.teamLeaderOnly || session?.user.role === "team_leader",
  );

  return (
    <>
      <header className="topbar" ref={header}>
        <span className="brand">
          <Icon name="brand" />
          ClaimPilot
        </span>
        <button
          ref={menuButton}
          type="button"
          className="menu-button"
          aria-expanded={menuOpen}
          aria-controls="main-menu"
          onClick={() => setMenuOpen(!menuOpen)}
        >
          <Icon name={menuOpen ? "close" : "menu"} />
          Menu
        </button>
        <div id="main-menu" className={menuOpen ? "menu open" : "menu"}>
          <nav aria-label="Main">
            {screens.map(({ to, label, icon, end, startsGroup }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={startsGroup ? "starts-group" : undefined}
                onClick={() => setMenuOpen(false)}
              >
                <Icon name={icon} />
                {label}
              </NavLink>
            ))}
          </nav>
          {session && (
            <div className="user">
              <span>
                {session.user.username} ({roleLabel(session.user.role)})
              </span>
              <button type="button" onClick={() => logout()}>
                Sign out
              </button>
            </div>
          )}
        </div>
      </header>
      <main className="page">
        <Outlet />
      </main>
    </>
  );
}
