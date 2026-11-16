import { Bookmark, BookmarkCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useDemo } from "@/lib/demo-context";

export function SaveButton({
  eventId,
  compact = false,
}: {
  eventId: string;
  compact?: boolean;
}) {
  const { saved, toggleSaved } = useDemo();
  const isSaved = saved.has(eventId);
  const Icon = isSaved ? BookmarkCheck : Bookmark;
  return (
    <Button
      variant="outline"
      size={compact ? "icon" : "default"}
      aria-label={
        compact ? (isSaved ? "Unsave event" : "Save event") : undefined
      }
      aria-pressed={isSaved}
      onClick={() => toggleSaved(eventId)}
    >
      <Icon data-icon="inline-start" />
      {!compact && (isSaved ? "Event saved" : "Save event")}
    </Button>
  );
}
