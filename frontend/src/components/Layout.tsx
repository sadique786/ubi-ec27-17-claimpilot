import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigationType } from "react-router";
import { useAuth } from "../auth/AuthContext";
import { roleLabel } from "../format";

// The frame around every signed-in screen: menu, user and sign out. <Outlet /> is where
// React Router puts the current screen. A screen is added to the menu when it is built.
export function Layout() {
  const { session, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false); // matters only on narrow screens

  // A link to another screen starts at its top. After Back or Forward ("POP") the browser
  // decides the position itself.
  const { pathname } = useLocation();
  const navigationType = useNavigationType();
  useEffect(() => {
    if (navigationType !== "POP") window.scrollTo(0, 0);
  }, [pathname, navigationType]);

  return (
    <>
      <header className="topbar">
        <span className="brand">ClaimPilot</span>
        <button
          type="button"
          className="secondary narrow-only"
          aria-expanded={menuOpen}
          aria-controls="main-menu"
          onClick={() => setMenuOpen(!menuOpen)}
        >
          Menu
        </button>
        <div id="main-menu" className={menuOpen ? "menu open" : "menu"}>
          <nav aria-label="Main">
            <NavLink to="/claims" end onClick={() => setMenuOpen(false)}>
              Claims queue
            </NavLink>
            <NavLink to="/claims/new" onClick={() => setMenuOpen(false)}>
              New claim
            </NavLink>
            {/* Only a convenience: the server refuses the list to anyone else. */}
            {session?.user.role === "team_leader" && (
              <NavLink to="/approvals" onClick={() => setMenuOpen(false)}>
                Approvals
              </NavLink>
            )}
            <NavLink to="/chat" onClick={() => setMenuOpen(false)}>
              Wording chat
            </NavLink>
            <NavLink to="/overview" onClick={() => setMenuOpen(false)}>
              Overview
            </NavLink>
            <NavLink to="/data-quality" onClick={() => setMenuOpen(false)}>
              Data quality
            </NavLink>
          </nav>
          {session && (
            <div className="user">
              <span>
                {session.user.username} ({roleLabel(session.user.role)})
              </span>
              <button type="button" className="secondary" onClick={() => logout()}>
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
