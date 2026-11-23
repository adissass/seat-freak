import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowRight, CircleAlert, Info, LogOut } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { PageState } from "@/components/page-state";
import { errorText } from "@/lib/api";
import { isApiMode } from "@/lib/config";
import { safeNext, signInPath, useAuth } from "@/lib/auth";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const encoder = new TextEncoder();

type Errors = Partial<Record<string, string>>;

function passwordProblem(password: string) {
  if (password.length < 8) return "Use at least 8 characters.";
  if (encoder.encode(password).length > 72) return "Use at most 72 bytes (fewer for emoji or accented letters).";
  return undefined;
}

function TextField({
  id,
  label,
  error,
  hint,
  ...input
}: { id: string; label: string; error?: string; hint?: string } & React.ComponentProps<typeof Input>) {
  const described = [error && `${id}-error`, hint && `${id}-hint`].filter(Boolean).join(" ") || undefined;
  return (
    <Field data-invalid={error ? true : undefined}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input id={id} aria-invalid={error ? true : undefined} aria-describedby={described} {...input} />
      {hint && !error && (
        <p id={`${id}-hint`} className="fine-print">
          {hint}
        </p>
      )}
      {error && <FieldError id={`${id}-error`}>{error}</FieldError>}
    </Field>
  );
}

function AuthLayout({ title, intro, children }: { title: string; intro: string; children: ReactNode }) {
  if (!isApiMode)
    return (
      <div className="container page-section">
        <PageState
          title="Accounts need API mode."
          description="The demo runs without a backend, so there’s nothing to sign in to. Set VITE_DATA_MODE=api to use accounts."
          action={
            <Button render={<Link to="/" />} nativeButton={false}>
              Explore events
              <ArrowRight data-icon="inline-end" />
            </Button>
          }
        />
      </div>
    );
  return (
    <div className="container page-section auth-page">
      <h1>{title}</h1>
      <p className="auth-intro">{intro}</p>
      {children}
    </div>
  );
}

function SubmitError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <Alert variant="destructive" role="alert">
      <CircleAlert aria-hidden="true" />
      <AlertTitle>{message}</AlertTitle>
    </Alert>
  );
}

function StorageNote() {
  const { persistent } = useAuth();
  if (persistent) return null;
  return (
    <Alert>
      <Info aria-hidden="true" />
      <AlertDescription>This browser blocks session storage, so reloading the page will sign you out.</AlertDescription>
    </Alert>
  );
}

export function LoginPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (auth.status === "signed-in" && !busy) return <Navigate to={next} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    const found: Errors = {};
    if (!EMAIL.test(email.trim())) found.email = "Enter an email address like name@example.com.";
    if (!password) found.password = "Enter your password.";
    setErrors(found);
    setFailure(null);
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      await auth.login(email.trim(), password);
      navigate(next, { replace: true });
    } catch (error) {
      setFailure(errorText(error));
      setPassword("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout title="Sign in." intro="Sign in to save events, set price alerts and book when it’s available.">
      {auth.notice && (
        <Alert role="status">
          <Info aria-hidden="true" />
          <AlertTitle>{auth.notice}</AlertTitle>
        </Alert>
      )}
      <StorageNote />
      <form className="auth-form" aria-label="Sign in" noValidate onSubmit={submit}>
        <FieldGroup>
          <TextField id="login-email" label="Email" type="email" autoComplete="email" value={email} error={errors.email} onChange={(e) => setEmail(e.target.value)} />
          <TextField
            id="login-password"
            label="Password"
            type="password"
            autoComplete="current-password"
            value={password}
            error={errors.password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <SubmitError message={failure} />
          <Button type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </Button>
        </FieldGroup>
      </form>
      <p className="auth-switch">
        New to Seat Freak? <Link to={`/register?next=${encodeURIComponent(next)}`}>Create an account</Link>
      </p>
    </AuthLayout>
  );
}

export function RegisterPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const [form, setForm] = useState({ display_name: "", email: "", password: "", home_city: "" });
  const [errors, setErrors] = useState<Errors>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value });

  if (auth.status === "signed-in" && !busy) return <Navigate to={next} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    const found: Errors = {};
    const name = form.display_name.trim();
    if (!name) found.display_name = "Enter a name to show on your account.";
    else if (name.length > 100) found.display_name = "Use at most 100 characters.";
    if (!EMAIL.test(form.email.trim())) found.email = "Enter an email address like name@example.com.";
    found.password = passwordProblem(form.password);
    if (form.home_city.trim().length > 100) found.home_city = "Use at most 100 characters.";
    for (const key of Object.keys(found)) if (!found[key]) delete found[key];
    setErrors(found);
    setFailure(null);
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      await auth.register({
        display_name: name,
        email: form.email.trim(),
        password: form.password,
        ...(form.home_city.trim() ? { home_city: form.home_city.trim() } : {}),
      });
      navigate(next, { replace: true });
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout title="Create an account." intro="One account for saved events, price alerts and simulated bookings.">
      <StorageNote />
      <form className="auth-form" aria-label="Create an account" noValidate onSubmit={submit}>
        <FieldGroup>
          <TextField id="register-name" label="Name" autoComplete="name" value={form.display_name} error={errors.display_name} onChange={set("display_name")} />
          <TextField id="register-email" label="Email" type="email" autoComplete="email" value={form.email} error={errors.email} onChange={set("email")} />
          <TextField
            id="register-password"
            label="Password"
            type="password"
            autoComplete="new-password"
            value={form.password}
            error={errors.password}
            hint="At least 8 characters."
            onChange={set("password")}
          />
          <TextField
            id="register-city"
            label="Home city (optional)"
            autoComplete="address-level2"
            value={form.home_city}
            error={errors.home_city}
            onChange={set("home_city")}
          />
          <SubmitError message={failure} />
          <Button type="submit" disabled={busy}>
            {busy ? "Creating account…" : "Create account"}
          </Button>
        </FieldGroup>
      </form>
      <p className="auth-switch">
        Already have an account? <Link to={`/login?next=${encodeURIComponent(next)}`}>Sign in</Link>
      </p>
    </AuthLayout>
  );
}

/** Renders children only for a verified account; otherwise sends the user to sign in and back. */
export function RequireAccount({ children }: { children: ReactNode }) {
  const { status, notice, retry } = useAuth();
  const location = useLocation();
  const wasSignedIn = useRef(false);
  if (status === "signed-in") wasSignedIn.current = true;
  if (status === "checking")
    return (
      <div className="container page-section" aria-busy="true" aria-label="Checking your account">
        <Skeleton className="h-12 w-1/3" />
        <Skeleton className="mt-6 h-32 w-full" />
      </div>
    );
  if (status === "unverified")
    return (
      <div className="container page-section">
        <PageState
          title="We couldn’t check your account."
          description="The API didn’t respond. Your account details stay hidden until it does."
          action={<Button onClick={retry}>Try again</Button>}
        />
      </div>
    );
  if (status === "signed-out") {
    const signedOutHere = wasSignedIn.current && !notice;
    return <Navigate to={signedOutHere ? "/" : signInPath(`${location.pathname}${location.search}`)} replace />;
  }
  return children;
}

export function AccountPage() {
  const { account, logout, refresh } = useAuth();
  useEffect(() => {
    refresh().catch(() => {});
  }, [refresh]);
  if (!account) return null;
  return (
    <div className="container page-section auth-page">
      <h1>Your account.</h1>
      <dl className="event-facts account-facts">
        <div>
          <dt>Name</dt>
          <dd>{account.display_name}</dd>
        </div>
        <div>
          <dt>Email</dt>
          <dd>{account.email}</dd>
        </div>
        <div>
          <dt>Home city</dt>
          <dd>{account.home_city ?? "Not set"}</dd>
        </div>
        <div>
          <dt>Member since</dt>
          <dd>{new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" }).format(new Date(account.created_at))}</dd>
        </div>
      </dl>
      <p className="fine-print">
        Saved events, alerts and bookings will appear here as they connect to the API. Signing out clears this browser
        tab’s session.
      </p>
      <Button
        variant="outline"
        onClick={logout}
      >
        <LogOut data-icon="inline-start" />
        Sign out
      </Button>
    </div>
  );
}
