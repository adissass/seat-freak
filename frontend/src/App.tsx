import { BrowserRouter, Route, Routes } from "react-router-dom";
import { DemoProvider } from "@/lib/demo-context";
import { AppShell } from "@/components/layout/app-shell";
import { DiscoverPage } from "@/pages/discover-page";
import { EventPage, NotFound } from "@/pages/event-page";
import { CheckoutPage, ConfirmationPage } from "@/pages/checkout-page";
import { ComponentsPage } from "@/pages/components-page";
import { MoviesPage } from "@/pages/movies-page";
import { MoviePage } from "@/pages/movie-page";

export default function App() {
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
