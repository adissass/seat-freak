import { BrowserRouter, Route, Routes } from "react-router-dom";
import { DemoProvider } from "@/lib/demo-context";
import { AppShell } from "@/components/layout/app-shell";
import { DiscoverPage } from "@/pages/discover-page";
import { EventPage, NotFound } from "@/pages/event-page";
import { CheckoutPage, ConfirmationPage } from "@/pages/checkout-page";
import { ComponentsPage } from "@/pages/components-page";
import { MoviesPage } from "@/pages/movies-page";
import { MoviePage } from "@/pages/movie-page";
import { configurationError, dataMode } from "@/lib/api";
import { AuthProvider } from "@/lib/auth-context";
import { WatchlistProvider } from "@/components/api-common";
import { ActiveCheckoutsProvider } from "@/lib/active-checkouts";
import { ApiShell } from "@/components/layout/api-shell";
import { CatalogPage, ApiEventPage, ApiMoviePage } from "@/pages/api-catalog";
import {
  AlertsPage,
  LoginPage,
  OrdersPage,
  ReceiptPage,
  SavedPage,
} from "@/pages/api-account";
import { ApiCheckoutPage } from "@/pages/api-checkout";
import { PageState } from "@/components/page-state";
import { BookingPage } from "@/pages/booking-page";
import { BookingReceiptPage, MyTicketsPage } from "@/pages/booking-account";
import { ResalePage } from "@/pages/resale-page";
import { BookingAdminPage } from "@/pages/booking-admin";

export default function App() {
  if (configurationError)
    return (
      <div className="container page-section">
        <PageState
          title="Check the app configuration."
          description={configurationError}
        />
      </div>
    );
  if (dataMode === "api")
    return (
      <BrowserRouter>
        <AuthProvider>
          <ActiveCheckoutsProvider>
            <WatchlistProvider>
              <Routes>
                <Route element={<ApiShell />}>
                  <Route index element={<CatalogPage />} />
                  <Route path="events/:eventId" element={<ApiEventPage />} />
                  <Route path="movies" element={<CatalogPage movies />} />
                  <Route path="movies/:movieId" element={<ApiMoviePage />} />
                  <Route path="login" element={<LoginPage key="login" />} />
                  <Route
                    path="register"
                    element={<LoginPage key="register" register />}
                  />
                  <Route path="saved" element={<SavedPage />} />
                  <Route path="alerts" element={<AlertsPage />} />
                  <Route path="orders" element={<OrdersPage />} />
                  <Route
                    path="book/events/:eventId"
                    element={<BookingPage />}
                  />
                  <Route
                    path="bookings/:orderId"
                    element={<BookingReceiptPage />}
                  />
                  <Route path="my-tickets" element={<MyTicketsPage />} />
                  <Route path="resale" element={<ResalePage />} />
                  <Route path="resale/mine" element={<ResalePage mine />} />
                  <Route path="admin/booking" element={<BookingAdminPage />} />
                  <Route path="orders/:orderId" element={<ReceiptPage />} />
                  <Route
                    path="checkout/events/:itemId"
                    element={<ApiCheckoutPage />}
                  />
                  <Route
                    path="checkout/movies/:itemId"
                    element={<ApiCheckoutPage movie />}
                  />
                  <Route path="*" element={<NotFound />} />
                </Route>
              </Routes>
            </WatchlistProvider>
          </ActiveCheckoutsProvider>
        </AuthProvider>
      </BrowserRouter>
    );
  return <DemoApp />;
}

function DemoApp() {
  return (
    <BrowserRouter>
      <DemoProvider>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<DiscoverPage />} />
            <Route path="saved" element={<DiscoverPage savedOnly />} />
            <Route path="events/:eventId" element={<EventPage />} />
            <Route path="checkout/:eventId" element={<CheckoutPage />} />
            <Route path="confirmation" element={<ConfirmationPage />} />
            <Route path="movies" element={<MoviesPage />} />
            <Route path="movies/:movieId" element={<MoviePage />} />
            <Route path="components" element={<ComponentsPage />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </DemoProvider>
    </BrowserRouter>
  );
}
