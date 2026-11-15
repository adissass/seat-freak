import type { Event } from "@/data/events";
import { formatDate } from "@/data/events";
import { cn } from "@/lib/utils";

export function EventPoster({
  event,
  large = false,
}: {
  event: Event;
  large?: boolean;
}) {
  return (
    <div
      className={cn(
        "event-poster",
        `poster-${event.color}`,
        large && "poster-large",
      )}
      aria-hidden="true"
    >
      <div className="poster-meta">
        <span>{event.category}</span>
        <span>SF / DEMO</span>
      </div>
      <div className="poster-title">
        {event.posterTitle.map((line) => (
          <span key={line}>{line}</span>
        ))}
      </div>
      <div className="poster-meta">
        <span>{formatDate(event.startsAt)}</span>
        <span>One night. Live.</span>
      </div>
    </div>
  );
}
