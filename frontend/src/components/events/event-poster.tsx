import { useState } from "react";
import { eventWhen, type EventView } from "@/data/catalog";
import { cn } from "@/lib/utils";

export function EventPoster({ event, large = false }: { event: EventView; large?: boolean }) {
  const [imageFailed, setImageFailed] = useState(false);
  if (event.imageUrl && !imageFailed)
    return (
      <img
        className={cn("event-poster event-image", large && "poster-large")}
        src={event.imageUrl}
        alt=""
        loading="lazy"
        referrerPolicy="no-referrer"
        onError={() => setImageFailed(true)}
      />
    );
  return (
    <div className={cn("event-poster", `poster-${event.color}`, large && "poster-large")} aria-hidden="true">
      <div className="poster-meta">
        <span>{event.category ?? "Live event"}</span>
        <span>{event.priceKind === "demo" ? "SF / DEMO" : "SF / LIVE"}</span>
      </div>
      <div className="poster-title">
        {event.posterTitle.map((line, i) => (
          <span key={i}>{line}</span>
        ))}
      </div>
      <div className="poster-meta">
        <span>{eventWhen(event).date}</span>
        <span>One night. Live.</span>
      </div>
    </div>
  );
}
