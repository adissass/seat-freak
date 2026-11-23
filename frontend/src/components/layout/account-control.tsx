import { Link, useLocation } from "react-router-dom";
import { CircleUser, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { signInPath, useAuth } from "@/lib/auth";

export function AccountControl() {
  const { status, account, retry } = useAuth();
  const { pathname, search } = useLocation();
  if (status === "checking") return <span className="account-control account-checking">Checking account…</span>;
  if (status === "unverified")
    return (
      <Button variant="ghost" size="sm" className="account-control" onClick={retry}>
        <RotateCcw data-icon="inline-start" />
        Retry account
      </Button>
    );
  if (status === "signed-in" && account)
    return (
      <Link to="/account" className="account-control" aria-label={`Account: ${account.display_name}`}>
        <CircleUser aria-hidden="true" />
        <span className="account-name">{account.display_name}</span>
      </Link>
    );
  const onAuthPage = pathname === "/login" || pathname === "/register";
  return (
    <Link to={onAuthPage ? `/login${search}` : signInPath(`${pathname}${search}`)} className="account-control">
      <CircleUser aria-hidden="true" />
      Sign in
    </Link>
  );
}
