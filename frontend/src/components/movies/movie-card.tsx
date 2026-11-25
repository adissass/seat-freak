import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { MoviePoster } from "./movie-poster";
import { formatCalendarDate, type Movie } from "@/data/movies";

export function releaseLabel(movie: Movie) {
  return movie.releaseDate ? `Released ${formatCalendarDate(movie.releaseDate)}` : "Release date not announced";
}

export function MovieCard({ movie }: { movie: Movie }) {
  return (
    <article className="movie-card">
      <Link to={`/movies/${movie.id}`} aria-label={`View ${movie.title}`} className="poster-link">
        <MoviePoster movie={movie} />
      </Link>
      <h3>
        <Link to={`/movies/${movie.id}`}>{movie.title}</Link>
      </h3>
      <p className="event-time">{releaseLabel(movie)}</p>
      <div className="movie-genres">
        {movie.genres.length ? (
          movie.genres.map((genre) => (
            <Badge key={genre} variant="outline">
              {genre}
            </Badge>
          ))
        ) : (
          <span className="movie-muted">Genres not listed</span>
        )}
      </div>
      <Button role="link" variant="outline" className="w-full" nativeButton={false} render={<Link to={`/movies/${movie.id}`} />}>
        Showtimes
        <ArrowRight data-icon="inline-end" />
      </Button>
    </article>
  );
}
