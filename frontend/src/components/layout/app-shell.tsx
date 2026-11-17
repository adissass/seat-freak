import { useEffect, useRef } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { Bookmark, ArrowUpRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useDemo } from "@/lib/demo-context";
import { cn } from "@/lib/utils";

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
            <NavLink to="/" end aria-label="Explore events">
              <span className="nav-full">Explore events</span>
              <span className="nav-short" aria-hidden="true">
                Events
              </span>
            </NavLink>
            <NavLink to="/movies">Movies</NavLink>
            <NavLink to="/saved">
              <Bookmark aria-hidden="true" />
              Saved<span className="saved-count">{saved.size}</span>
            </NavLink>
          </nav>
          <Badge variant="secondary">Demo mode</Badge>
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
          <p>
            Fictional events and movies. Illustrative USD prices.
            <br />
            No payments, reservations, or backend connection.
          </p>
          <Link to="/components">
            Component library <ArrowUpRight aria-hidden="true" />
          </Link>
        </div>
      </footer>
    </>
  );
}
