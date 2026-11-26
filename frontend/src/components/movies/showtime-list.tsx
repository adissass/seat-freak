import { MapPin } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { formatMoney } from "@/data/events";
import { FORMAT_LABELS, SHOWTIME_TIMEZONE_LABEL, formatClock } from "@/data/movies";
import type { TheaterShowtimes } from "@/data/movie-source";

export function ShowtimePrice({ priceCents }: { priceCents: number | null }) {
  if (priceCents === null) return <span className="showtime-price showtime-price-unknown">Price unavailable</span>;
  return (
    <span className="showtime-price">
      {formatMoney(priceCents)}
      <span className="price-unit"> est.</span>
    </span>
  );
}

export function ShowtimeList({ theaters }: { theaters: TheaterShowtimes[] }) {
  return (
    <ul className="showtime-theaters" aria-label="Nearby showtimes">
      {theaters.map(({ theater, miles, showtimes }) => (
        <li key={theater.id} className="showtime-theater">
          <div className="showtime-theater-heading">
            <h3>{theater.name}</h3>
            <p className="event-location">
              <MapPin aria-hidden="true" />
              {theater.city} · {miles.toFixed(1)} mi
            </p>
          </div>
          <ul className="showtime-rows">
            {showtimes.map((s) => (
              <li key={s.id} className="showtime-row">
                <span className="showtime-time">
                  {formatClock(s.time)} {SHOWTIME_TIMEZONE_LABEL}
                </span>
                <Badge variant="outline">{FORMAT_LABELS[s.format]}</Badge>
                <ShowtimePrice priceCents={s.priceCents} />
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ul>
  );
}
