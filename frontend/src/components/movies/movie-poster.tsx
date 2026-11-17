import { Clapperboard } from "lucide-react";
import type { Movie } from "@/data/movies";
import { cn } from "@/lib/utils";

export function MoviePoster({ movie, large = false }: { movie: Movie; large?: boolean }) {
  if (movie.posterUrl)
    return (
      <img
        className={cn("movie-poster", large && "movie-poster-large")}
        src={movie.posterUrl}
        alt={`Poster for ${movie.title}`}
        loading="lazy"
      />
    );
  return (
    <div className={cn("movie-poster movie-poster-fallback", large && "movie-poster-large")} role="img" aria-label={`No poster for ${movie.title}`}>
      <span className="poster-meta">
        <span>SF / DEMO</span>
        <span>Poster soon</span>
      </span>
      <Clapperboard aria-hidden="true" />
      <span className="movie-poster-fallback-title">{movie.title}</span>
    </div>
  );
}
