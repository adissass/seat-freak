--
-- PostgreSQL database dump
--



SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: ticket_listings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ticket_listings (
    id bigint NOT NULL,
    event_id bigint,
    showtime_id bigint,
    source_code character varying(32) NOT NULL,
    min_price numeric(10,2) NOT NULL,
    max_price numeric(10,2),
    currency character varying(3) DEFAULT 'USD'::character varying NOT NULL,
    url text,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_ticket_listings_currency_iso CHECK (((currency)::text ~ '^[A-Z]{3}$'::text)),
    CONSTRAINT ck_ticket_listings_exactly_one_target CHECK ((num_nonnulls(event_id, showtime_id) = 1)),
    CONSTRAINT ck_ticket_listings_max_gte_min CHECK (((max_price IS NULL) OR (max_price >= min_price))),
    CONSTRAINT ck_ticket_listings_min_price_nonneg CHECK ((min_price >= (0)::numeric))
);


--
-- Name: current_listings; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.current_listings AS
 SELECT DISTINCT ON (event_id, showtime_id, source_code) id,
    event_id,
    showtime_id,
    source_code,
    min_price,
    max_price,
    currency,
    url,
    fetched_at
   FROM public.ticket_listings
  ORDER BY event_id, showtime_id, source_code, fetched_at DESC, id DESC;


--
-- Name: event_sources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.event_sources (
    id bigint NOT NULL,
    event_id bigint NOT NULL,
    source_code character varying(32) NOT NULL,
    external_id character varying(100) NOT NULL,
    url text,
    sale_status character varying(16) DEFAULT 'unknown'::character varying NOT NULL,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL,
    status character varying(16) DEFAULT 'scheduled'::character varying NOT NULL,
    CONSTRAINT ck_event_sources_sale_status_valid CHECK (((sale_status)::text = ANY ((ARRAY['onsale'::character varying, 'offsale'::character varying, 'soldout'::character varying, 'cancelled'::character varying, 'unknown'::character varying])::text[]))),
    CONSTRAINT ck_event_sources_status_valid CHECK (((status)::text = ANY ((ARRAY['scheduled'::character varying, 'cancelled'::character varying, 'postponed'::character varying, 'rescheduled'::character varying])::text[])))
);


--
-- Name: available_listings; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.available_listings AS
 SELECT id,
    event_id,
    showtime_id,
    source_code,
    min_price,
    max_price,
    currency,
    url,
    fetched_at
   FROM public.current_listings cl
  WHERE ((event_id IS NULL) OR (NOT (EXISTS ( SELECT 1
           FROM public.event_sources es
          WHERE ((es.event_id = cl.event_id) AND ((es.source_code)::text = (cl.source_code)::text) AND ((es.sale_status)::text = ANY ((ARRAY['offsale'::character varying, 'soldout'::character varying, 'cancelled'::character varying])::text[])))))) OR (EXISTS ( SELECT 1
           FROM public.event_sources es
          WHERE ((es.event_id = cl.event_id) AND ((es.source_code)::text = (cl.source_code)::text) AND ((es.sale_status)::text <> ALL ((ARRAY['offsale'::character varying, 'soldout'::character varying, 'cancelled'::character varying])::text[]))))));


--
-- Name: categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.categories (
    id integer NOT NULL,
    name character varying(100) NOT NULL,
    parent_id integer
);


--
-- Name: categories_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.categories ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.categories_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: event_performers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.event_performers (
    event_id bigint NOT NULL,
    performer_id bigint NOT NULL,
    billing_order smallint DEFAULT '1'::smallint NOT NULL,
    is_headliner boolean DEFAULT false NOT NULL,
    CONSTRAINT ck_event_performers_billing_order_positive CHECK ((billing_order >= 1))
);


--
-- Name: event_sources_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.event_sources ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.event_sources_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.events (
    id bigint NOT NULL,
    name character varying(300) NOT NULL,
    description text,
    category_id integer,
    venue_id bigint NOT NULL,
    starts_at timestamp with time zone NOT NULL,
    ends_at timestamp with time zone,
    timezone character varying(64),
    status character varying(16) DEFAULT 'scheduled'::character varying NOT NULL,
    image_url text,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    time_tba boolean DEFAULT false NOT NULL,
    available_until timestamp with time zone GENERATED ALWAYS AS (
CASE
    WHEN time_tba THEN timezone((COALESCE(timezone, 'America/New_York'::character varying))::text, (date_trunc('day'::text, timezone((COALESCE(timezone, 'America/New_York'::character varying))::text, starts_at)) + '1 day'::interval))
    ELSE starts_at
END) STORED,
    CONSTRAINT ck_events_ends_after_start CHECK (((ends_at IS NULL) OR (ends_at >= starts_at))),
    CONSTRAINT ck_events_status_valid CHECK (((status)::text = ANY ((ARRAY['scheduled'::character varying, 'cancelled'::character varying, 'postponed'::character varying, 'rescheduled'::character varying])::text[])))
);


--
-- Name: events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.events ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.events_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: genres; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.genres (
    id integer NOT NULL,
    tmdb_id integer,
    name text NOT NULL
);


--
-- Name: genres_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.genres ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.genres_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: movie_genres; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.movie_genres (
    movie_id bigint NOT NULL,
    genre_id integer NOT NULL
);


--
-- Name: movie_sources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.movie_sources (
    id bigint NOT NULL,
    movie_id bigint NOT NULL,
    source_code character varying(32) NOT NULL,
    external_id character varying(100) NOT NULL,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: movie_sources_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.movie_sources ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.movie_sources_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: movies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.movies (
    id bigint NOT NULL,
    tmdb_id integer,
    imdb_id character varying(16),
    title character varying(300) NOT NULL,
    original_title character varying(300),
    overview text,
    poster_path character varying(200),
    backdrop_path character varying(200),
    release_date date,
    runtime_minutes integer,
    vote_average numeric(3,1),
    vote_count integer,
    original_language character varying(8),
    metadata_fetched_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_movies_runtime_positive CHECK (((runtime_minutes IS NULL) OR (runtime_minutes > 0))),
    CONSTRAINT ck_movies_vote_average_range CHECK (((vote_average IS NULL) OR ((vote_average >= (0)::numeric) AND (vote_average <= (10)::numeric)))),
    CONSTRAINT ck_movies_vote_count_nonneg CHECK (((vote_count IS NULL) OR (vote_count >= 0)))
);


--
-- Name: movies_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.movies ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.movies_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: orders; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.orders (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    listing_id bigint NOT NULL,
    quantity integer NOT NULL,
    unit_price numeric(10,2) NOT NULL,
    currency character varying(3) NOT NULL,
    status character varying(16) DEFAULT 'confirmed'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    idempotency_key character varying(128),
    CONSTRAINT ck_orders_currency_iso CHECK (((currency)::text ~ '^[A-Z]{3}$'::text)),
    CONSTRAINT ck_orders_quantity_range CHECK (((quantity >= 1) AND (quantity <= 10))),
    CONSTRAINT ck_orders_status_valid CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'confirmed'::character varying, 'cancelled'::character varying])::text[]))),
    CONSTRAINT ck_orders_unit_price_nonneg CHECK ((unit_price >= (0)::numeric))
);


--
-- Name: orders_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.orders ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.orders_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: performer_sources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.performer_sources (
    id bigint NOT NULL,
    performer_id bigint NOT NULL,
    source_code character varying(32) NOT NULL,
    external_id character varying(100) NOT NULL,
    url text,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: performer_sources_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.performer_sources ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.performer_sources_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: performers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.performers (
    id bigint NOT NULL,
    name character varying(200) NOT NULL,
    performer_type character varying(50),
    image_url text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: performers_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.performers ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.performers_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: price_alerts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_alerts (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    event_id bigint,
    movie_id bigint,
    target_price numeric(10,2) NOT NULL,
    currency character varying(3) DEFAULT 'USD'::character varying NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    triggered_at timestamp with time zone,
    triggered_listing_id bigint,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_price_alerts_currency_iso CHECK (((currency)::text ~ '^[A-Z]{3}$'::text)),
    CONSTRAINT ck_price_alerts_exactly_one_target CHECK ((num_nonnulls(event_id, movie_id) = 1)),
    CONSTRAINT ck_price_alerts_target_price_positive CHECK ((target_price > (0)::numeric)),
    CONSTRAINT ck_price_alerts_trigger_fields_together CHECK (((triggered_at IS NULL) = (triggered_listing_id IS NULL)))
);


--
-- Name: price_alerts_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.price_alerts ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.price_alerts_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: saved_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.saved_items (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    event_id bigint,
    movie_id bigint,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_saved_items_exactly_one_target CHECK ((num_nonnulls(event_id, movie_id) = 1))
);


--
-- Name: saved_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.saved_items ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.saved_items_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: showtimes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.showtimes (
    id bigint NOT NULL,
    theater_id bigint NOT NULL,
    movie_id bigint NOT NULL,
    starts_at timestamp with time zone NOT NULL,
    format character varying(16) DEFAULT 'standard'::character varying NOT NULL,
    source_code character varying(32) NOT NULL,
    external_id character varying(100),
    booking_url text,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_showtimes_format_valid CHECK (((format)::text = ANY ((ARRAY['standard'::character varying, '3d'::character varying, 'imax'::character varying, 'dolby'::character varying])::text[])))
);


--
-- Name: showtimes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.showtimes ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.showtimes_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: sources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sources (
    code character varying(32) NOT NULL,
    name character varying(100) NOT NULL,
    kind character varying(16) NOT NULL,
    CONSTRAINT ck_sources_kind_valid CHECK (((kind)::text = ANY ((ARRAY['events'::character varying, 'movies'::character varying, 'internal'::character varying])::text[])))
);


--
-- Name: sync_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sync_runs (
    id bigint NOT NULL,
    source_code character varying(32) NOT NULL,
    area character varying(150) NOT NULL,
    started_at timestamp with time zone DEFAULT now() NOT NULL,
    finished_at timestamp with time zone,
    status character varying(16) DEFAULT 'running'::character varying NOT NULL,
    items_upserted integer DEFAULT 0 NOT NULL,
    message text,
    latitude numeric(9,6),
    longitude numeric(9,6),
    radius_miles integer,
    CONSTRAINT ck_sync_runs_finished_after_start CHECK (((finished_at IS NULL) OR (finished_at >= started_at))),
    CONSTRAINT ck_sync_runs_items_nonneg CHECK ((items_upserted >= 0)),
    CONSTRAINT ck_sync_runs_status_valid CHECK (((status)::text = ANY ((ARRAY['running'::character varying, 'ok'::character varying, 'skipped'::character varying, 'failed'::character varying])::text[])))
);


--
-- Name: sync_runs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.sync_runs ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.sync_runs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: theaters; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.theaters (
    id bigint NOT NULL,
    source_code character varying(32) NOT NULL,
    external_id character varying(100) NOT NULL,
    name character varying(200) NOT NULL,
    address character varying(200),
    city character varying(100),
    state character varying(50),
    postal_code character varying(20),
    latitude numeric(9,6),
    longitude numeric(9,6),
    fetched_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_theaters_latitude_range CHECK (((latitude IS NULL) OR ((latitude >= ('-90'::integer)::numeric) AND (latitude <= (90)::numeric)))),
    CONSTRAINT ck_theaters_longitude_range CHECK (((longitude IS NULL) OR ((longitude >= ('-180'::integer)::numeric) AND (longitude <= (180)::numeric))))
);


--
-- Name: theaters_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.theaters ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.theaters_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: ticket_listings_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.ticket_listings ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.ticket_listings_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id bigint NOT NULL,
    email character varying(320) NOT NULL,
    password_hash character varying(100) NOT NULL,
    display_name character varying(100) NOT NULL,
    home_city character varying(100),
    is_admin boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.users ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.users_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: venue_sources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.venue_sources (
    id bigint NOT NULL,
    venue_id bigint NOT NULL,
    source_code character varying(32) NOT NULL,
    external_id character varying(100) NOT NULL,
    url text,
    fetched_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: venue_sources_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.venue_sources ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.venue_sources_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: venues; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.venues (
    id bigint NOT NULL,
    name character varying(200) NOT NULL,
    address character varying(200),
    city character varying(100) NOT NULL,
    state character varying(50),
    postal_code character varying(20),
    country character varying(2) DEFAULT 'US'::character varying NOT NULL,
    latitude numeric(9,6),
    longitude numeric(9,6),
    capacity integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_venues_capacity_positive CHECK (((capacity IS NULL) OR (capacity > 0))),
    CONSTRAINT ck_venues_latitude_range CHECK (((latitude IS NULL) OR ((latitude >= ('-90'::integer)::numeric) AND (latitude <= (90)::numeric)))),
    CONSTRAINT ck_venues_longitude_range CHECK (((longitude IS NULL) OR ((longitude >= ('-180'::integer)::numeric) AND (longitude <= (180)::numeric))))
);


--
-- Name: venues_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.venues ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.venues_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: categories pk_categories; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT pk_categories PRIMARY KEY (id);


--
-- Name: event_performers pk_event_performers; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_performers
    ADD CONSTRAINT pk_event_performers PRIMARY KEY (event_id, performer_id);


--
-- Name: event_sources pk_event_sources; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_sources
    ADD CONSTRAINT pk_event_sources PRIMARY KEY (id);


--
-- Name: events pk_events; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT pk_events PRIMARY KEY (id);


--
-- Name: genres pk_genres; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.genres
    ADD CONSTRAINT pk_genres PRIMARY KEY (id);


--
-- Name: movie_genres pk_movie_genres; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movie_genres
    ADD CONSTRAINT pk_movie_genres PRIMARY KEY (movie_id, genre_id);


--
-- Name: movie_sources pk_movie_sources; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movie_sources
    ADD CONSTRAINT pk_movie_sources PRIMARY KEY (id);


--
-- Name: movies pk_movies; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movies
    ADD CONSTRAINT pk_movies PRIMARY KEY (id);


--
-- Name: orders pk_orders; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT pk_orders PRIMARY KEY (id);


--
-- Name: performer_sources pk_performer_sources; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performer_sources
    ADD CONSTRAINT pk_performer_sources PRIMARY KEY (id);


--
-- Name: performers pk_performers; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performers
    ADD CONSTRAINT pk_performers PRIMARY KEY (id);


--
-- Name: price_alerts pk_price_alerts; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_alerts
    ADD CONSTRAINT pk_price_alerts PRIMARY KEY (id);


--
-- Name: saved_items pk_saved_items; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_items
    ADD CONSTRAINT pk_saved_items PRIMARY KEY (id);


--
-- Name: showtimes pk_showtimes; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.showtimes
    ADD CONSTRAINT pk_showtimes PRIMARY KEY (id);


--
-- Name: sources pk_sources; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sources
    ADD CONSTRAINT pk_sources PRIMARY KEY (code);


--
-- Name: sync_runs pk_sync_runs; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sync_runs
    ADD CONSTRAINT pk_sync_runs PRIMARY KEY (id);


--
-- Name: theaters pk_theaters; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.theaters
    ADD CONSTRAINT pk_theaters PRIMARY KEY (id);


--
-- Name: ticket_listings pk_ticket_listings; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_listings
    ADD CONSTRAINT pk_ticket_listings PRIMARY KEY (id);


--
-- Name: users pk_users; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT pk_users PRIMARY KEY (id);


--
-- Name: venue_sources pk_venue_sources; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.venue_sources
    ADD CONSTRAINT pk_venue_sources PRIMARY KEY (id);


--
-- Name: venues pk_venues; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.venues
    ADD CONSTRAINT pk_venues PRIMARY KEY (id);


--
-- Name: categories uq_categories_parent_id_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT uq_categories_parent_id_name UNIQUE NULLS NOT DISTINCT (parent_id, name);


--
-- Name: event_sources uq_event_sources_source_code_external_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_sources
    ADD CONSTRAINT uq_event_sources_source_code_external_id UNIQUE (source_code, external_id);


--
-- Name: genres uq_genres_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.genres
    ADD CONSTRAINT uq_genres_name UNIQUE (name);


--
-- Name: genres uq_genres_tmdb_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.genres
    ADD CONSTRAINT uq_genres_tmdb_id UNIQUE (tmdb_id);


--
-- Name: movie_sources uq_movie_sources_source_code_external_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movie_sources
    ADD CONSTRAINT uq_movie_sources_source_code_external_id UNIQUE (source_code, external_id);


--
-- Name: movies uq_movies_imdb_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movies
    ADD CONSTRAINT uq_movies_imdb_id UNIQUE (imdb_id);


--
-- Name: movies uq_movies_tmdb_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movies
    ADD CONSTRAINT uq_movies_tmdb_id UNIQUE (tmdb_id);


--
-- Name: orders uq_orders_user_id_idempotency_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT uq_orders_user_id_idempotency_key UNIQUE (user_id, idempotency_key);


--
-- Name: performer_sources uq_performer_sources_source_code_external_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performer_sources
    ADD CONSTRAINT uq_performer_sources_source_code_external_id UNIQUE (source_code, external_id);


--
-- Name: price_alerts uq_price_alerts_user_id_event_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_alerts
    ADD CONSTRAINT uq_price_alerts_user_id_event_id UNIQUE (user_id, event_id);


--
-- Name: price_alerts uq_price_alerts_user_id_movie_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_alerts
    ADD CONSTRAINT uq_price_alerts_user_id_movie_id UNIQUE (user_id, movie_id);


--
-- Name: saved_items uq_saved_items_user_id_event_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_items
    ADD CONSTRAINT uq_saved_items_user_id_event_id UNIQUE (user_id, event_id);


--
-- Name: saved_items uq_saved_items_user_id_movie_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_items
    ADD CONSTRAINT uq_saved_items_user_id_movie_id UNIQUE (user_id, movie_id);


--
-- Name: showtimes uq_showtimes_theater_id_movie_id_starts_at_format; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.showtimes
    ADD CONSTRAINT uq_showtimes_theater_id_movie_id_starts_at_format UNIQUE (theater_id, movie_id, starts_at, format);


--
-- Name: theaters uq_theaters_source_code_external_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.theaters
    ADD CONSTRAINT uq_theaters_source_code_external_id UNIQUE (source_code, external_id);


--
-- Name: venue_sources uq_venue_sources_source_code_external_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.venue_sources
    ADD CONSTRAINT uq_venue_sources_source_code_external_id UNIQUE (source_code, external_id);


--
-- Name: ix_event_performers_performer_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_event_performers_performer_id ON public.event_performers USING btree (performer_id);


--
-- Name: ix_event_sources_event_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_event_sources_event_id ON public.event_sources USING btree (event_id);


--
-- Name: ix_event_sources_fetched_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_event_sources_fetched_at ON public.event_sources USING btree (fetched_at);


--
-- Name: ix_events_category_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_events_category_id ON public.events USING btree (category_id);


--
-- Name: ix_events_starts_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_events_starts_at ON public.events USING btree (starts_at);


--
-- Name: ix_events_venue_starts_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_events_venue_starts_at ON public.events USING btree (venue_id, starts_at);


--
-- Name: ix_movie_genres_genre_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_movie_genres_genre_id ON public.movie_genres USING btree (genre_id);


--
-- Name: ix_movie_sources_movie_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_movie_sources_movie_id ON public.movie_sources USING btree (movie_id);


--
-- Name: ix_movies_release_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_movies_release_date ON public.movies USING btree (release_date);


--
-- Name: ix_movies_title_lower; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_movies_title_lower ON public.movies USING btree (lower((title)::text));


--
-- Name: ix_orders_listing_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_orders_listing_id ON public.orders USING btree (listing_id);


--
-- Name: ix_orders_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_orders_user_id ON public.orders USING btree (user_id);


--
-- Name: ix_performer_sources_performer_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_performer_sources_performer_id ON public.performer_sources USING btree (performer_id);


--
-- Name: ix_performers_name_lower; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_performers_name_lower ON public.performers USING btree (lower((name)::text));


--
-- Name: ix_price_alerts_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_price_alerts_pending ON public.price_alerts USING btree (event_id, movie_id) WHERE (is_active AND (triggered_at IS NULL));


--
-- Name: ix_price_alerts_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_price_alerts_user_id ON public.price_alerts USING btree (user_id);


--
-- Name: ix_saved_items_event_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_saved_items_event_id ON public.saved_items USING btree (event_id);


--
-- Name: ix_saved_items_movie_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_saved_items_movie_id ON public.saved_items USING btree (movie_id);


--
-- Name: ix_showtimes_movie_starts_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_showtimes_movie_starts_at ON public.showtimes USING btree (movie_id, starts_at);


--
-- Name: ix_showtimes_theater_starts_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_showtimes_theater_starts_at ON public.showtimes USING btree (theater_id, starts_at);


--
-- Name: ix_sync_runs_lookup; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_sync_runs_lookup ON public.sync_runs USING btree (source_code, lower((area)::text), started_at DESC);


--
-- Name: ix_theaters_city_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_theaters_city_state ON public.theaters USING btree (lower((city)::text), state);


--
-- Name: ix_theaters_postal_code; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_theaters_postal_code ON public.theaters USING btree (postal_code);


--
-- Name: ix_ticket_listings_event_history; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_listings_event_history ON public.ticket_listings USING btree (event_id, showtime_id, source_code, fetched_at DESC, id DESC) INCLUDE (min_price, currency);


--
-- Name: ix_ticket_listings_min_price; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_listings_min_price ON public.ticket_listings USING btree (min_price);


--
-- Name: ix_ticket_listings_showtime_history; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_ticket_listings_showtime_history ON public.ticket_listings USING btree (showtime_id, event_id, source_code, fetched_at DESC, id DESC) INCLUDE (min_price, currency);


--
-- Name: ix_venue_sources_venue_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_venue_sources_venue_id ON public.venue_sources USING btree (venue_id);


--
-- Name: ix_venues_city_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_venues_city_state ON public.venues USING btree (lower((city)::text), state);


--
-- Name: ix_venues_postal_code; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_venues_postal_code ON public.venues USING btree (postal_code);


--
-- Name: uq_users_email_lower; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_users_email_lower ON public.users USING btree (lower((email)::text));


--
-- Name: categories fk_categories_parent_id_categories; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT fk_categories_parent_id_categories FOREIGN KEY (parent_id) REFERENCES public.categories(id) ON DELETE RESTRICT;


--
-- Name: event_performers fk_event_performers_event_id_events; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_performers
    ADD CONSTRAINT fk_event_performers_event_id_events FOREIGN KEY (event_id) REFERENCES public.events(id) ON DELETE CASCADE;


--
-- Name: event_performers fk_event_performers_performer_id_performers; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_performers
    ADD CONSTRAINT fk_event_performers_performer_id_performers FOREIGN KEY (performer_id) REFERENCES public.performers(id) ON DELETE CASCADE;


--
-- Name: event_sources fk_event_sources_event_id_events; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_sources
    ADD CONSTRAINT fk_event_sources_event_id_events FOREIGN KEY (event_id) REFERENCES public.events(id) ON DELETE CASCADE;


--
-- Name: event_sources fk_event_sources_source_code_sources; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_sources
    ADD CONSTRAINT fk_event_sources_source_code_sources FOREIGN KEY (source_code) REFERENCES public.sources(code);


--
-- Name: events fk_events_category_id_categories; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT fk_events_category_id_categories FOREIGN KEY (category_id) REFERENCES public.categories(id);


--
-- Name: events fk_events_venue_id_venues; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT fk_events_venue_id_venues FOREIGN KEY (venue_id) REFERENCES public.venues(id);


--
-- Name: movie_genres fk_movie_genres_genre_id_genres; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movie_genres
    ADD CONSTRAINT fk_movie_genres_genre_id_genres FOREIGN KEY (genre_id) REFERENCES public.genres(id) ON DELETE CASCADE;


--
-- Name: movie_genres fk_movie_genres_movie_id_movies; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movie_genres
    ADD CONSTRAINT fk_movie_genres_movie_id_movies FOREIGN KEY (movie_id) REFERENCES public.movies(id) ON DELETE CASCADE;


--
-- Name: movie_sources fk_movie_sources_movie_id_movies; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movie_sources
    ADD CONSTRAINT fk_movie_sources_movie_id_movies FOREIGN KEY (movie_id) REFERENCES public.movies(id) ON DELETE CASCADE;


--
-- Name: movie_sources fk_movie_sources_source_code_sources; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.movie_sources
    ADD CONSTRAINT fk_movie_sources_source_code_sources FOREIGN KEY (source_code) REFERENCES public.sources(code);


--
-- Name: orders fk_orders_listing_id_ticket_listings; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT fk_orders_listing_id_ticket_listings FOREIGN KEY (listing_id) REFERENCES public.ticket_listings(id) ON DELETE RESTRICT;


--
-- Name: orders fk_orders_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT fk_orders_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: performer_sources fk_performer_sources_performer_id_performers; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performer_sources
    ADD CONSTRAINT fk_performer_sources_performer_id_performers FOREIGN KEY (performer_id) REFERENCES public.performers(id) ON DELETE CASCADE;


--
-- Name: performer_sources fk_performer_sources_source_code_sources; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.performer_sources
    ADD CONSTRAINT fk_performer_sources_source_code_sources FOREIGN KEY (source_code) REFERENCES public.sources(code);


--
-- Name: price_alerts fk_price_alerts_event_id_events; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_alerts
    ADD CONSTRAINT fk_price_alerts_event_id_events FOREIGN KEY (event_id) REFERENCES public.events(id) ON DELETE CASCADE;


--
-- Name: price_alerts fk_price_alerts_movie_id_movies; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_alerts
    ADD CONSTRAINT fk_price_alerts_movie_id_movies FOREIGN KEY (movie_id) REFERENCES public.movies(id) ON DELETE CASCADE;


--
-- Name: price_alerts fk_price_alerts_triggered_listing_id_ticket_listings; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_alerts
    ADD CONSTRAINT fk_price_alerts_triggered_listing_id_ticket_listings FOREIGN KEY (triggered_listing_id) REFERENCES public.ticket_listings(id) ON DELETE SET NULL;


--
-- Name: price_alerts fk_price_alerts_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_alerts
    ADD CONSTRAINT fk_price_alerts_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: saved_items fk_saved_items_event_id_events; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_items
    ADD CONSTRAINT fk_saved_items_event_id_events FOREIGN KEY (event_id) REFERENCES public.events(id) ON DELETE CASCADE;


--
-- Name: saved_items fk_saved_items_movie_id_movies; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_items
    ADD CONSTRAINT fk_saved_items_movie_id_movies FOREIGN KEY (movie_id) REFERENCES public.movies(id) ON DELETE CASCADE;


--
-- Name: saved_items fk_saved_items_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_items
    ADD CONSTRAINT fk_saved_items_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: showtimes fk_showtimes_movie_id_movies; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.showtimes
    ADD CONSTRAINT fk_showtimes_movie_id_movies FOREIGN KEY (movie_id) REFERENCES public.movies(id) ON DELETE CASCADE;


--
-- Name: showtimes fk_showtimes_source_code_sources; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.showtimes
    ADD CONSTRAINT fk_showtimes_source_code_sources FOREIGN KEY (source_code) REFERENCES public.sources(code);


--
-- Name: showtimes fk_showtimes_theater_id_theaters; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.showtimes
    ADD CONSTRAINT fk_showtimes_theater_id_theaters FOREIGN KEY (theater_id) REFERENCES public.theaters(id) ON DELETE CASCADE;


--
-- Name: sync_runs fk_sync_runs_source_code_sources; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sync_runs
    ADD CONSTRAINT fk_sync_runs_source_code_sources FOREIGN KEY (source_code) REFERENCES public.sources(code);


--
-- Name: theaters fk_theaters_source_code_sources; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.theaters
    ADD CONSTRAINT fk_theaters_source_code_sources FOREIGN KEY (source_code) REFERENCES public.sources(code);


--
-- Name: ticket_listings fk_ticket_listings_event_id_events; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_listings
    ADD CONSTRAINT fk_ticket_listings_event_id_events FOREIGN KEY (event_id) REFERENCES public.events(id) ON DELETE CASCADE;


--
-- Name: ticket_listings fk_ticket_listings_showtime_id_showtimes; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_listings
    ADD CONSTRAINT fk_ticket_listings_showtime_id_showtimes FOREIGN KEY (showtime_id) REFERENCES public.showtimes(id) ON DELETE CASCADE;


--
-- Name: ticket_listings fk_ticket_listings_source_code_sources; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ticket_listings
    ADD CONSTRAINT fk_ticket_listings_source_code_sources FOREIGN KEY (source_code) REFERENCES public.sources(code);


--
-- Name: venue_sources fk_venue_sources_source_code_sources; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.venue_sources
    ADD CONSTRAINT fk_venue_sources_source_code_sources FOREIGN KEY (source_code) REFERENCES public.sources(code);


--
-- Name: venue_sources fk_venue_sources_venue_id_venues; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.venue_sources
    ADD CONSTRAINT fk_venue_sources_venue_id_venues FOREIGN KEY (venue_id) REFERENCES public.venues(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--



--
-- Reference data
--

INSERT INTO public.sources VALUES ('ticketmaster', 'Ticketmaster', 'events');
INSERT INTO public.sources VALUES ('seatgeek', 'SeatGeek', 'events');
INSERT INTO public.sources VALUES ('tmdb', 'The Movie Database', 'movies');
INSERT INTO public.sources VALUES ('movieglu', 'MovieGlu', 'movies');
INSERT INTO public.sources VALUES ('seed', 'Seed data (estimates)', 'internal');
