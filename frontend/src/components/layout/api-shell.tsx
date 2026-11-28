import { useEffect, useRef } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Brand } from "./app-shell";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useAuth } from "@/lib/auth-context";
import { ActiveCheckoutNotice } from "@/lib/active-checkouts";
import { safeReturn } from "@/lib/api";
import tmdbLogo from "@/assets/tmdb-logo.svg";

export function ApiShell() {
  const auth = useAuth(),
    { pathname, search } = useLocation();
  const destination = safeReturn(pathname + search);
  const main = useRef<HTMLElement>(null);
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
    main.current?.focus({ preventScroll: true });
    document.title = "Seat Freak — Find your next night";
  }, [pathname]);
  return (
    <>
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <header className="site-header">
        <div className="container header-inner api-header">
          <Link to="/" aria-label="Seat Freak home">
            <Brand stacked />
          </Link>
          <nav aria-label="Main navigation" className="main-nav">
            <NavLink to="/" end>
              Events
            </NavLink>
            <NavLink to="/movies">Movies</NavLink>
            <NavLink to="/saved">Saved</NavLink>
            <NavLink to="/my-tickets">My Tickets</NavLink>
            <NavLink to="/resale" end>
              Resale
            </NavLink>
            <NavLink to="/alerts">Alerts</NavLink>
            <NavLink to="/orders">Orders</NavLink>
            {auth.user?.is_admin && (
              <NavLink to="/admin/booking">Admin</NavLink>
            )}
          </nav>
          <div className="account-navigation">
            {auth.user ? (
              <>
                <span>{auth.user.display_name}</span>
                <Button variant="outline" onClick={auth.logout}>
                  Sign out
                </Button>
              </>
            ) : (
              <Link to={`/login?returnTo=${encodeURIComponent(destination)}`}>
                Sign in
              </Link>
            )}
          </div>
        </div>
      </header>
      {auth.notice && (
        <div className="container connection-notice" role="status">
          {auth.notice}{" "}
          {auth.canRetry && (
            <Button variant="outline" onClick={auth.recheck}>
              Retry account connection
            </Button>
          )}
        </div>
      )}
      <ActiveCheckoutNotice />
      <main id="main" ref={main} tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="container footer-inner">
          <Link to="/" aria-label="Seat Freak home">
            <Brand />
          </Link>
          <p>
            Stored catalog data. Seed prices are illustrative.
            <br />
            Simulated orders only. No payments or real tickets.
          </p>
          <Badge variant="secondary">API mode</Badge>
        </div>
        <section aria-label="Credits" className="container tmdb-credit">
          <a href="https://www.themoviedb.org" target="_blank" rel="noreferrer">
            <img width="140" height="10" src={tmdbLogo} alt="TMDB" />
          </a>
          <p>
            This product uses the TMDB API but is not endorsed or certified by
            TMDB.
          </p>
        </section>
      </footer>
    </>
  );
}
