import { useEffect, useRef } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { AccountControl } from "./account-control";
import { Bookmark, ArrowUpRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useDemo } from "@/lib/demo-context";
import { cn } from "@/lib/utils";
import { isApiMode } from "@/lib/config";

export function Brand({ stacked = false }: { stacked?: boolean }) {
  return (
    <span className={cn("brand", stacked && "brand-stacked")}>
      SEAT{stacked ? <br /> : " "}FREAK
    </span>
  );
}
export function AppShell() {
  const { saved } = useDemo();
  const { pathname } = useLocation();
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
        <div className="container header-inner">
          <Link to="/" aria-label="Seat Freak home">
            <Brand stacked />
          </Link>
          <nav aria-label="Main navigation" className="main-nav">
            <NavLink to="/" end>
              Explore events
            </NavLink>
            <NavLink to="/saved">
              <Bookmark aria-hidden="true" />
              Saved{!isApiMode && <span className="saved-count">{saved.size}</span>}
            </NavLink>
          </nav>
          {isApiMode ? (
            <div className="header-account">
              <Badge variant="secondary">Live catalog</Badge>
              <AccountControl />
            </div>
          ) : (
            <Badge variant="secondary">Demo mode</Badge>
          )}
        </div>
      </header>
      <main id="main" ref={main} tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="container footer-inner">
          <Link to="/" aria-label="Seat Freak home">
            <Brand />
          </Link>
          {isApiMode ? (
            <p>
              Events and stored prices from the Seat Freak API.
              <br />
              No payments, reservations, or provider bookings.
            </p>
          ) : (
            <p>
              Fictional events. Illustrative USD prices.
              <br />
              No payments, reservations, or backend connection.
            </p>
          )}
          <Link to="/components">
            Component library <ArrowUpRight aria-hidden="true" />
          </Link>
        </div>
      </footer>
    </>
  );
}
