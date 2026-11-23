import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { DemoProvider } from "@/lib/demo-context";
import { AuthProvider } from "@/lib/auth";
import { config, isApiMode } from "@/lib/config";
import { AppShell } from "@/components/layout/app-shell";
import { Button } from "@/components/ui/button";
import { PageState } from "@/components/page-state";
import { DiscoverPage } from "@/pages/discover-page";
import { EventPage, NotFound } from "@/pages/event-page";
import { CheckoutPage, ConfirmationPage } from "@/pages/checkout-page";
import { ComponentsPage } from "@/pages/components-page";
import { AccountPage, LoginPage, RegisterPage, RequireAccount } from "@/pages/auth-pages";

export default function App() {
  if (config.mode === "invalid") return <ConfigError problem={config.problem} />;
  return (
    <BrowserRouter>
      <AuthProvider>
      <DemoProvider>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<DiscoverPage />} />
            <Route
              path="saved"
              element={isApiMode ? <NotYetInApi title="Saved events need an account." /> : <DiscoverPage savedOnly />}
            />
            <Route path="events/:eventId" element={<EventPage />} />
            <Route
              path="checkout/:eventId"
              element={isApiMode ? <NotYetInApi title="Booking isn’t available yet." /> : <CheckoutPage />}
            />
            <Route
              path="confirmation"
              element={isApiMode ? <NotYetInApi title="Booking isn’t available yet." /> : <ConfirmationPage />}
            />
            <Route path="login" element={<LoginPage />} />
            <Route path="register" element={<RegisterPage />} />
            <Route
              path="account"
              element={
                <RequireAccount>
                  <AccountPage />
                </RequireAccount>
              }
            />
            <Route path="components" element={<ComponentsPage />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </DemoProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}

function NotYetInApi({ title }: { title: string }) {
  return (
    <div className="container page-section">
      <PageState
        title={title}
        description="This part of Seat Freak isn’t connected to the API yet. You can still browse events and their prices."
        action={
          <Button render={<Link to="/" />} nativeButton={false}>
            Explore events
            <ArrowRight data-icon="inline-end" />
          </Button>
        }
      />
    </div>
  );
}

function ConfigError({ problem }: { problem: string }) {
  return (
    <main className="container page-section config-error">
      <PageState
        title="Seat Freak isn’t configured correctly."
        description={`${problem} Fix the frontend environment and restart the dev server.`}
      />
    </main>
  );
}
