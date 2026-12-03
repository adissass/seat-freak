-- Seat Freak fictional catalog snapshot: 2026-12-03.
-- Fresh empty database only. See database/FICTIONAL_CATALOG.md.
-- Contains public demo accounts; no customer activity or private credentials.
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

--
-- Name: public; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA IF NOT EXISTS public;


--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA public IS 'standard public schema';


--
-- Name: booking_validate_publication(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.booking_validate_publication() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE configured_venue venues%ROWTYPE;
BEGIN
    IF NOT NEW.booking_enabled THEN RETURN NEW; END IF;
    SELECT * INTO configured_venue FROM venues WHERE id = NEW.venue_id FOR UPDATE;
    IF configured_venue.capacity IS NULL OR nullif(btrim(configured_venue.address), '') IS NULL
        OR NEW.time_tba OR NEW.starts_at <= CURRENT_TIMESTAMP THEN
        RAISE EXCEPTION 'Booking requires complete venue and known future start' USING ERRCODE = '23514';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM tickets WHERE event_id = NEW.id) THEN
        RAISE EXCEPTION 'Booking requires configured local ticket inventory' USING ERRCODE = '23514';
    END IF;
    IF NEW.event_type = 'movie' AND NOT EXISTS (
        SELECT 1 FROM showtimes s JOIN theaters t ON t.id = s.theater_id
        WHERE s.event_id = NEW.id AND s.starts_at = NEW.starts_at AND t.venue_id = NEW.venue_id
    ) OR EXISTS (
        SELECT 1 FROM showtimes s JOIN theaters t ON t.id = s.theater_id WHERE s.event_id = NEW.id
        AND (NEW.event_type IS DISTINCT FROM 'movie' OR s.starts_at <> NEW.starts_at
            OR t.venue_id IS DISTINCT FROM NEW.venue_id)
    ) THEN
        RAISE EXCEPTION 'Configured screening must match movie event venue and time' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;


--
-- Name: booking_validate_seat(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.booking_validate_seat() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE section_mode text; section_capacity integer;
BEGIN
    SELECT section_type, capacity INTO section_mode, section_capacity
        FROM sections WHERE id = NEW.section_id FOR UPDATE;
    IF section_mode IS DISTINCT FROM 'assigned' OR (
        SELECT count(*) FROM seats WHERE section_id = NEW.section_id AND id <> NEW.id
    ) >= section_capacity THEN
        RAISE EXCEPTION 'Seat requires assigned section with remaining layout capacity' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;


--
-- Name: booking_validate_section(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.booking_validate_section() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE venue_capacity integer;
BEGIN
    SELECT capacity INTO venue_capacity FROM venues WHERE id = NEW.venue_id FOR UPDATE;
    IF venue_capacity IS NULL OR NEW.capacity + coalesce((
        SELECT sum(capacity) FROM sections WHERE venue_id = NEW.venue_id AND id <> NEW.id
    ), 0) > venue_capacity THEN
        RAISE EXCEPTION 'Section capacities exceed configured venue capacity' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'UPDATE' AND NEW.section_type <> OLD.section_type AND (
        EXISTS (SELECT 1 FROM seats WHERE section_id = OLD.id) OR
        EXISTS (SELECT 1 FROM tickets WHERE section_id = OLD.id)
    ) THEN
        RAISE EXCEPTION 'Cannot change a populated section mode' USING ERRCODE = '23514';
    END IF;
    IF (SELECT count(*) FROM seats WHERE section_id = NEW.id) > NEW.capacity OR EXISTS (
        SELECT 1 FROM tickets WHERE section_id = NEW.id GROUP BY event_id HAVING count(*) > NEW.capacity
    ) THEN
        RAISE EXCEPTION 'Section capacity cannot be smaller than its seats or issued ticket units' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;


--
-- Name: booking_validate_ticket(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.booking_validate_ticket() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE section_mode text; section_capacity integer;
BEGIN
    IF TG_OP = 'UPDATE' AND ROW(NEW.event_id, NEW.section_id, NEW.seat_id)
        IS DISTINCT FROM ROW(OLD.event_id, OLD.section_id, OLD.seat_id) THEN
        RAISE EXCEPTION 'Ticket occurrence and seat identity are immutable' USING ERRCODE = '23514';
    END IF;
    SELECT section_type, capacity INTO section_mode, section_capacity
        FROM sections WHERE id = NEW.section_id FOR UPDATE;
    PERFORM 1 FROM event_sections WHERE event_id = NEW.event_id AND section_id = NEW.section_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Ticket requires an event section' USING ERRCODE = '23503';
    END IF;
    IF (section_mode = 'assigned') <> (NEW.seat_id IS NOT NULL) THEN
        RAISE EXCEPTION 'Assigned ticket requires a seat; GA ticket must not have one' USING ERRCODE = '23514';
    END IF;
    IF (SELECT count(*) FROM tickets WHERE event_id = NEW.event_id AND section_id = NEW.section_id AND id <> NEW.id)
        >= section_capacity THEN
        RAISE EXCEPTION 'Issued ticket units exceed section capacity' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;


--
-- Name: booking_validate_venue(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.booking_validate_venue() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM sections WHERE venue_id = NEW.id) AND (
        NEW.capacity IS NULL OR NEW.capacity < (SELECT sum(capacity) FROM sections WHERE venue_id = NEW.id)
    ) THEN
        RAISE EXCEPTION 'Venue capacity cannot be smaller than configured sections' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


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
    CONSTRAINT ck_event_sources_sale_status_valid CHECK (((sale_status)::text = ANY (ARRAY[('onsale'::character varying)::text, ('offsale'::character varying)::text, ('soldout'::character varying)::text, ('cancelled'::character varying)::text, ('unknown'::character varying)::text]))),
    CONSTRAINT ck_event_sources_status_valid CHECK (((status)::text = ANY (ARRAY[('scheduled'::character varying)::text, ('cancelled'::character varying)::text, ('postponed'::character varying)::text, ('rescheduled'::character varying)::text])))
);


--
-- Name: available_listings; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.available_listings AS
 SELECT cl.id,
    cl.event_id,
    cl.showtime_id,
    cl.source_code,
    cl.min_price,
    cl.max_price,
    cl.currency,
    cl.url,
    cl.fetched_at
   FROM (public.current_listings cl
     LEFT JOIN ( SELECT event_sources.event_id,
            event_sources.source_code
           FROM public.event_sources
          GROUP BY event_sources.event_id, event_sources.source_code
         HAVING bool_and(((event_sources.sale_status)::text = ANY (ARRAY[('offsale'::character varying)::text, ('soldout'::character varying)::text, ('cancelled'::character varying)::text])))) blocked ON (((blocked.event_id = cl.event_id) AND ((blocked.source_code)::text = (cl.source_code)::text))))
  WHERE (blocked.event_id IS NULL);


--
-- Name: booking_orders; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.booking_orders (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    event_id bigint NOT NULL,
    total_amount numeric(10,2) NOT NULL,
    currency character varying(3) DEFAULT 'USD'::character varying NOT NULL,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    idempotency_key character varying(128) NOT NULL,
    request_fingerprint character varying(64) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_booking_orders_currency_usd CHECK (((currency)::text = 'USD'::text)),
    CONSTRAINT ck_booking_orders_idempotency_key_valid CHECK (((idempotency_key)::text ~ '^[!-~]{1,128}$'::text)),
    CONSTRAINT ck_booking_orders_request_fingerprint_valid CHECK (((request_fingerprint)::text ~ '^[0-9a-f]{64}$'::text)),
    CONSTRAINT ck_booking_orders_status_valid CHECK (((status)::text = ANY (ARRAY[('pending'::character varying)::text, ('completed'::character varying)::text, ('failed'::character varying)::text, ('cancelled'::character varying)::text]))),
    CONSTRAINT ck_booking_orders_total_nonneg CHECK (((total_amount >= (0)::numeric) AND (total_amount <> 'NaN'::numeric)))
);


--
-- Name: booking_orders_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.booking_orders ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.booking_orders_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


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
-- Name: event_sections; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.event_sections (
    event_id bigint NOT NULL,
    section_id bigint NOT NULL,
    venue_id bigint NOT NULL,
    price numeric(10,2) NOT NULL,
    CONSTRAINT ck_event_sections_price_nonneg CHECK (((price >= (0)::numeric) AND (price <> 'NaN'::numeric)))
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
    event_type character varying(20),
    max_tickets_per_user integer,
    resale_enabled boolean,
    booking_enabled boolean DEFAULT false NOT NULL,
    CONSTRAINT ck_events_booking_configured CHECK (((NOT booking_enabled) OR ((event_type IS NOT NULL) AND (max_tickets_per_user IS NOT NULL) AND (resale_enabled IS NOT NULL) AND (NOT time_tba)))),
    CONSTRAINT ck_events_booking_limit_positive CHECK ((max_tickets_per_user > 0)),
    CONSTRAINT ck_events_booking_type_valid CHECK (((event_type)::text = ANY (ARRAY[('movie'::character varying)::text, ('concert'::character varying)::text, ('sports'::character varying)::text]))),
    CONSTRAINT ck_events_ends_after_start CHECK (((ends_at IS NULL) OR (ends_at >= starts_at))),
    CONSTRAINT ck_events_status_valid CHECK (((status)::text = ANY (ARRAY[('scheduled'::character varying)::text, ('cancelled'::character varying)::text, ('postponed'::character varying)::text, ('rescheduled'::character varying)::text])))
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
-- Name: order_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.order_items (
    id bigint NOT NULL,
    order_id bigint NOT NULL,
    ticket_id bigint NOT NULL,
    event_id bigint NOT NULL,
    resale_id bigint,
    price numeric(10,2) NOT NULL,
    CONSTRAINT ck_order_items_price_nonneg CHECK (((price >= (0)::numeric) AND (price <> 'NaN'::numeric)))
);


--
-- Name: order_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.order_items ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.order_items_id_seq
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
    CONSTRAINT ck_orders_status_valid CHECK (((status)::text = ANY (ARRAY[('pending'::character varying)::text, ('confirmed'::character varying)::text, ('cancelled'::character varying)::text]))),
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
-- Name: payments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.payments (
    id bigint NOT NULL,
    order_id bigint NOT NULL,
    amount numeric(10,2) NOT NULL,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    payment_method character varying(30) DEFAULT 'simulated'::character varying NOT NULL,
    CONSTRAINT ck_payments_amount_nonneg CHECK (((amount >= (0)::numeric) AND (amount <> 'NaN'::numeric))),
    CONSTRAINT ck_payments_method_valid CHECK (((payment_method)::text = ANY (ARRAY[('simulated'::character varying)::text, ('stripe_test'::character varying)::text]))),
    CONSTRAINT ck_payments_status_valid CHECK (((status)::text = ANY (ARRAY[('pending'::character varying)::text, ('succeeded'::character varying)::text, ('failed'::character varying)::text])))
);


--
-- Name: payments_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.payments ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.payments_id_seq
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
-- Name: resales; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resales (
    id bigint NOT NULL,
    seller_id bigint NOT NULL,
    ticket_id bigint NOT NULL,
    price numeric(10,2) NOT NULL,
    status character varying(20) DEFAULT 'active'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_resales_price_positive CHECK (((price > (0)::numeric) AND (price <> 'NaN'::numeric))),
    CONSTRAINT ck_resales_status_valid CHECK (((status)::text = ANY (ARRAY[('active'::character varying)::text, ('sold'::character varying)::text, ('cancelled'::character varying)::text])))
);


--
-- Name: resales_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.resales ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.resales_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: reserve_seat; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reserve_seat (
    id bigint NOT NULL,
    user_id bigint NOT NULL,
    ticket_id bigint NOT NULL,
    resale_id bigint,
    quoted_price numeric(10,2) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    status character varying(20) DEFAULT 'active'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_reserve_seat_expiry_after_creation CHECK ((expires_at > created_at)),
    CONSTRAINT ck_reserve_seat_quote_nonneg CHECK (((quoted_price >= (0)::numeric) AND (quoted_price <> 'NaN'::numeric))),
    CONSTRAINT ck_reserve_seat_status_valid CHECK (((status)::text = ANY (ARRAY[('active'::character varying)::text, ('completed'::character varying)::text, ('expired'::character varying)::text, ('cancelled'::character varying)::text])))
);


--
-- Name: reserve_seat_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.reserve_seat ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.reserve_seat_id_seq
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
-- Name: seats; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.seats (
    id bigint NOT NULL,
    section_id bigint NOT NULL,
    row_number character varying(10) NOT NULL,
    seat_number character varying(10) NOT NULL
);


--
-- Name: seats_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.seats ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.seats_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: sections; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sections (
    id bigint NOT NULL,
    venue_id bigint NOT NULL,
    name character varying(100) NOT NULL,
    section_type character varying(20) NOT NULL,
    capacity integer NOT NULL,
    CONSTRAINT ck_sections_capacity_positive CHECK ((capacity > 0)),
    CONSTRAINT ck_sections_type_valid CHECK (((section_type)::text = ANY (ARRAY[('assigned'::character varying)::text, ('ga'::character varying)::text])))
);


--
-- Name: sections_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.sections ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.sections_id_seq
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
    event_id bigint,
    CONSTRAINT ck_showtimes_format_valid CHECK (((format)::text = ANY (ARRAY[('standard'::character varying)::text, ('3d'::character varying)::text, ('imax'::character varying)::text, ('dolby'::character varying)::text])))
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
    CONSTRAINT ck_sources_kind_valid CHECK (((kind)::text = ANY (ARRAY[('events'::character varying)::text, ('movies'::character varying)::text, ('internal'::character varying)::text])))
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
    CONSTRAINT ck_sync_runs_status_valid CHECK (((status)::text = ANY (ARRAY[('running'::character varying)::text, ('ok'::character varying)::text, ('skipped'::character varying)::text, ('failed'::character varying)::text])))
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
    venue_id bigint,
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
-- Name: tickets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tickets (
    id bigint NOT NULL,
    event_id bigint NOT NULL,
    section_id bigint NOT NULL,
    seat_id bigint,
    owner_id bigint,
    price numeric(10,2) NOT NULL,
    status character varying(20) DEFAULT 'available'::character varying NOT NULL,
    CONSTRAINT ck_tickets_ownership_state CHECK (((((status)::text <> 'sold'::text) OR (owner_id IS NOT NULL)) AND (((status)::text <> 'available'::text) OR (owner_id IS NULL)))),
    CONSTRAINT ck_tickets_price_nonneg CHECK (((price >= (0)::numeric) AND (price <> 'NaN'::numeric))),
    CONSTRAINT ck_tickets_status_valid CHECK (((status)::text = ANY (ARRAY[('available'::character varying)::text, ('sold'::character varying)::text, ('cancelled'::character varying)::text])))
);


--
-- Name: tickets_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.tickets ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.tickets_id_seq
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
-- Data for Name: alembic_version; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.alembic_version (version_num) FROM stdin;
0009
\.


--
-- Data for Name: booking_orders; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.booking_orders (id, user_id, event_id, total_amount, currency, status, idempotency_key, request_fingerprint, created_at) FROM stdin;
\.


--
-- Data for Name: categories; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.categories (id, name, parent_id) FROM stdin;
1	Music	\N
2	Sports	\N
3	Arts & Theatre	\N
4	Bluegrass	1
5	Rock	1
6	Country	1
7	Classical	1
8	Football	2
9	Basketball	2
10	Theatre	3
11	Comedy	3
\.


--
-- Data for Name: event_performers; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.event_performers (event_id, performer_id, billing_order, is_headliner) FROM stdin;
2	5	1	t
2	7	2	f
3	6	1	t
3	7	2	f
6	8	1	t
6	9	2	f
7	9	1	t
9	4	1	t
11	5	1	t
11	7	2	f
12	8	1	t
13	3	1	t
14	4	1	t
\.


--
-- Data for Name: event_sections; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.event_sections (event_id, section_id, venue_id, price) FROM stdin;
2	5	2	25.00
2	7	2	24.00
3	9	4	24.00
6	9	4	39.50
7	10	5	29.50
9	8	3	42.00
10	8	3	35.00
11	6	1	32.00
12	7	2	39.50
13	9	4	27.50
14	10	5	47.00
17	9	4	29.50
18	6	1	32.00
19	7	2	22.50
20	8	3	35.00
21	9	4	24.00
25	10	5	39.50
27	11	7	11.50
28	11	7	14.00
29	11	7	14.00
30	11	7	11.50
31	11	7	14.00
32	11	7	14.00
33	11	7	11.50
34	11	7	14.00
35	11	7	14.00
36	11	7	11.50
37	11	7	14.00
38	11	7	14.00
39	11	7	11.50
40	11	7	14.00
41	11	7	14.00
42	11	7	11.50
43	11	7	14.00
44	11	7	14.00
45	11	7	11.50
46	11	7	14.00
47	11	7	14.00
\.


--
-- Data for Name: event_sources; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.event_sources (id, event_id, source_code, external_id, url, sale_status, fetched_at, status) FROM stdin;
30	2	box-office	fictional-event-2	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
31	3	box-office	fictional-event-3	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
32	6	box-office	fictional-event-6	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
33	7	box-office	fictional-event-7	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
34	9	box-office	fictional-event-9	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
35	10	box-office	fictional-event-10	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
36	11	box-office	fictional-event-11	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
37	12	box-office	fictional-event-12	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
38	13	box-office	fictional-event-13	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
39	14	box-office	fictional-event-14	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
40	17	box-office	fictional-event-17	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
41	18	box-office	fictional-event-18	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
42	19	box-office	fictional-event-19	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
43	20	box-office	fictional-event-20	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
44	21	box-office	fictional-event-21	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
45	25	box-office	fictional-event-25	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
46	27	box-office	fictional-event-27	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
47	28	box-office	fictional-event-28	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
48	29	box-office	fictional-event-29	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
49	30	box-office	fictional-event-30	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
50	31	box-office	fictional-event-31	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
51	32	box-office	fictional-event-32	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
52	33	box-office	fictional-event-33	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
53	34	box-office	fictional-event-34	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
54	35	box-office	fictional-event-35	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
55	36	box-office	fictional-event-36	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
56	37	box-office	fictional-event-37	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
57	38	box-office	fictional-event-38	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
58	39	box-office	fictional-event-39	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
59	40	box-office	fictional-event-40	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
60	41	box-office	fictional-event-41	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
61	42	box-office	fictional-event-42	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
62	43	box-office	fictional-event-43	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
63	44	box-office	fictional-event-44	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
64	45	box-office	fictional-event-45	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
65	46	box-office	fictional-event-46	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
66	47	box-office	fictional-event-47	\N	onsale	2026-12-03 14:23:10.421642-05	scheduled
81	26	box-office	fictional-event-26	\N	onsale	2026-12-03 14:26:03.180158-05	scheduled
\.


--
-- Data for Name: events; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.events (id, name, description, category_id, venue_id, starts_at, ends_at, timezone, status, image_url, updated_at, created_at, time_tba, event_type, max_tickets_per_user, resale_enabled, booking_enabled) FROM stdin;
26	metallica	\N	\N	6	2026-12-03 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-02 18:56:28.844431-05	2026-12-02 18:56:28.844431-05	f	concert	4	f	f
2	Bisons vs Sentinels	\N	9	2	2026-12-04 19:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	sports	4	t	t
3	Rails vs Sentinels	\N	9	4	2026-12-06 19:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	sports	4	t	t
6	Midnight Holler with Hollow Pines	\N	5	4	2026-12-08 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
7	Hollow Pines Acoustic	\N	6	5	2026-12-12 19:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
9	Valley Chamber Orchestra: Autumn Classics	\N	7	3	2026-12-05 19:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
10	A Midsummer Night's Dream	\N	10	3	2026-12-09 19:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
11	Bisons vs Sentinels (Football)	\N	8	1	2026-12-14 12:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	sports	4	t	t
12	Midnight Holler: Album Release	\N	5	2	2026-12-18 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
13	Star City Comedy: Holiday Special	\N	11	4	2026-12-23 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
14	Valley Chamber Orchestra: Winter Pops	\N	7	5	2026-12-26 19:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
17	Cedar Run & The Night Owls	An evening of live entertainment in the New River Valley. Choose your tickets and make a night of it.	6	4	2026-12-07 19:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
18	New River Foxes vs Ridgeway Rams	An evening of live entertainment in the New River Valley. Choose your tickets and make a night of it.	8	1	2026-12-06 15:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	sports	4	t	t
19	After Hours Comedy: Winter Showcase	An evening of live entertainment in the New River Valley. Choose your tickets and make a night of it.	11	2	2026-12-04 23:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
20	A Winter’s Tale: Opening Night	An evening of live entertainment in the New River Valley. Choose your tickets and make a night of it.	10	3	2026-12-05 19:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
21	Roanoke Rivermen vs Blue Ridge Bears	An evening of live entertainment in the New River Valley. Choose your tickets and make a night of it.	9	4	2026-12-11 19:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	sports	4	t	t
25	The Copperline Revival — Winter Tour	An evening of live entertainment in the New River Valley. Choose your tickets and make a night of it.	5	5	2026-12-03 19:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-11-27 23:05:43.844854-05	f	concert	4	t	t
27	Project Hail Mary — Matinee	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-04 13:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
28	The Dark Knight — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-04 16:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
40	Verity — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-08 16:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
29	Resident Evil — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-04 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
30	The Odyssey — Matinee	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-05 13:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
31	Heart of the Beast — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-05 16:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
32	Apocalypse Z: New World — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-05 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
33	Hope — Matinee	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-06 13:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
34	Spider-Man: Brand New Day — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-06 16:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
35	A Story of Derry — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-06 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
36	The Hotel New Hampshire — Matinee	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-07 13:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
37	Coco — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-07 16:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
38	Godzilla Minus Zero — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-07 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
39	The Mongoose — Matinee	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-08 13:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
41	The Awakening — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-08 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
42	Fall 2: Deadpoint — Matinee	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-09 13:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
43	Drive - The Pretenders — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-09 16:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
44	Beware Boiúna — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-09 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
45	Ramayana: Rise of a Legend — Matinee	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-10 13:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
46	La Bola Negra — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-10 16:30:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
47	The Last Light on Mercer Street — Evening Screening	A screening at New River Picturehouse. Reserved seating; arrive early for concessions.	10	7	2026-12-10 20:00:00-05	\N	America/New_York	scheduled	\N	2026-12-03 14:23:10.451625-05	2026-12-03 14:23:10.451625-05	f	movie	4	t	t
\.


--
-- Data for Name: genres; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.genres (id, tmdb_id, name) FROM stdin;
1	28	Action
2	12	Adventure
3	16	Animation
4	35	Comedy
5	80	Crime
6	99	Documentary
7	18	Drama
8	10751	Family
9	14	Fantasy
10	36	History
11	27	Horror
12	10402	Music
13	9648	Mystery
14	10749	Romance
15	878	Science Fiction
16	10770	TV Movie
17	53	Thriller
18	10752	War
19	37	Western
\.


--
-- Data for Name: movie_genres; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.movie_genres (movie_id, genre_id) FROM stdin;
1	2
1	15
2	1
2	5
2	17
3	2
3	11
3	15
4	1
4	2
4	9
5	2
5	17
6	1
6	11
6	17
7	1
7	13
7	15
8	1
8	2
8	15
9	7
9	11
9	13
10	4
10	7
11	2
11	3
11	8
11	12
12	1
12	11
12	15
13	1
13	17
14	13
14	17
15	1
15	9
15	11
15	17
15	18
16	17
17	14
17	17
18	1
18	11
18	17
19	1
19	2
19	9
20	7
20	18
\.


--
-- Data for Name: movie_sources; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.movie_sources (id, movie_id, source_code, external_id, fetched_at) FROM stdin;
\.


--
-- Data for Name: movies; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.movies (id, tmdb_id, imdb_id, title, original_title, overview, poster_path, backdrop_path, release_date, runtime_minutes, vote_average, vote_count, original_language, metadata_fetched_at, created_at) FROM stdin;
1	687163	\N	Project Hail Mary	Project Hail Mary	Science teacher Ryland Grace wakes up on a spaceship light years from home with no recollection of who he is or how he got there. As his memory returns, he begins to uncover his mission: solve the riddle of the mysterious substance causing the sun to die out. He must call on his scientific knowledge and unorthodox ideas to save everything on Earth from extinction.	/iOb2fjXLbpJgyQXe46n1WtGCnaa.jpg	/8Tfys3mDZVp4tNoH2ktm06a0Tau.jpg	2026-03-15	\N	8.6	8776	en	\N	2026-11-27 23:05:43.844854-05
2	155	\N	The Dark Knight	The Dark Knight	Batman raises the stakes in his war on crime. With the help of Lt. Jim Gordon and District Attorney Harvey Dent, Batman sets out to dismantle the remaining criminal organizations that plague the streets. The partnership proves to be effective, but they soon find themselves prey to a reign of chaos unleashed by a rising criminal mastermind known to the terrified citizens of Gotham as the Joker.	/qJ2tW6WMUDux911r6m7haRef0WH.jpg	/cfT29Im5VDvjE0RpyKOSdCKZal7.jpg	2008-07-16	\N	8.5	37303	en	\N	2026-11-27 23:05:43.844854-05
3	1423191	\N	Resident Evil	Resident Evil	Medical courier Bryan unwittingly finds himself fighting for survival as one fateful, horrifying night collapses around him in chaos.	/gAgWJhUSQWCgtKR8170nMkYlBda.jpg	/3icyRAqgakNcQn6aDVz9libFmBA.jpg	2026-09-16	\N	7.5	1941	en	\N	2026-11-27 23:05:43.844854-05
4	1368337	\N	The Odyssey	The Odyssey	Odysseus, the legendary King of Ithaca, embarks on a long and perilous journey home following the Trojan War. Throughout his voyage, he is forced to confront the whims of gods, mythological monsters, and trials that stretch both his cunning and his humanity to the breaking point.	/krVa7rKCQb4OBfsr2LTJv4rTz5q.jpg	/iDiTY1wA35YWzTmXLTtqaxtN6tc.jpg	2026-07-15	\N	8.0	4505	en	\N	2026-11-27 23:05:43.844854-05
5	1263337	\N	Heart of the Beast	Heart of the Beast	After a harrowing plane crash, Special Forces officer James Belmont and his combat dog, Odin, find themselves stranded deep in the Alaskan wilderness. Together, they are forced into a brutal fight for survival against the elements.	/6sYemVUn79UPKz1ZsSG6kPU4RVy.jpg	/kpqsljPQtWqPKJBTAEtoXtQZ9Ko.jpg	2026-09-19	\N	7.3	542	en	\N	2026-11-27 23:05:43.844854-05
6	1507696	\N	Apocalypse Z: New World	Apocalipsis Z: Nuevo mundo	The Canary Islands have become Europe’s last refuge following the outbreak of the TSJ virus. When a special mission sets out for the mainland in search of vital supplies, Roberto joins the team with questionable intentions. The dangerous operation turns into a desperate race for survival, and Roberto and his companions find themselves caught between hordes of infected and divided loyalties.	/wXln4DUrwcyjcFPwgQxFPYTlG1Z.jpg	/o3XwuDUj0n8qnK91p6q8LKfr6rj.jpg	2026-10-09	\N	6.2	172	es	\N	2026-11-27 23:05:43.844854-05
7	1058424	\N	Hope	호프	In the remote South Korean village of Hope Harbor, police chief Bum-seok and officer Sung-ae are called to investigate a mysterious creature wreaking havoc on the community. But all is not as it seems, and perceptions can be misleading. What begins as ignorance plants the seed of disaster, escalating through human conflict into a tragedy of cosmic proportions.	/6VY1ZKgpsc8CfGsQcCGiYEgHdH0.jpg	/j96rurZqmBjyY37Fncl3IB0qJNe.jpg	2026-07-15	\N	6.7	547	ko	\N	2026-11-27 23:05:43.844854-05
8	969681	\N	Spider-Man: Brand New Day	Spider-Man: Brand New Day	Fighting crime full-time as Spider-Man in a world that doesn't remember him—and the pressure of seeing his old friends move on without him—sparks a change in Peter Parker he may not have the power to control. But that transformation might also be the only thing that can stop a shocking new threat to the city and those he loves - a powerful villain no one can even see.	/bjiS5ipwxb9JFy3XRRN4OAilSeX.jpg	/subj7knTn4DeS6KS7qI66EQKe9i.jpg	2026-07-29	\N	8.5	6653	en	\N	2026-11-27 23:05:43.844854-05
9	1813355	\N	A Story of Derry	A Story of Derry	Hundreds of years before Pennywise, three youngsters venture into the Western Wood...where they encounter a terrifying ancient spirit.	/4PtzGcegF5Po1NmDAW9IklyvAUh.jpg	/8vky6e0D4dSZMlxHWXBIRRFP1Pb.jpg	2026-10-31	\N	6.9	98	en	\N	2026-11-27 23:05:43.844854-05
10	11308	\N	The Hotel New Hampshire	The Hotel New Hampshire	Over the course of several years beginning in the 1950s, a man and his oddball family run hotels in New England and Vienna, as unexpected events change their lives forever.	/9XGGGniMtBqhox7JAV5JujlUqFz.jpg	/6ja3HVez4A4XPNSMHhuOiu2UTXm.jpg	1984-03-09	\N	5.7	140	en	\N	2026-11-27 23:05:43.844854-05
11	354912	\N	Coco	Coco	Despite his family’s baffling generations-old ban on music, Miguel dreams of becoming an accomplished musician like his idol, Ernesto de la Cruz. Desperate to prove his talent, Miguel finds himself in the stunning and colorful Land of the Dead following a mysterious chain of events. Along the way, he meets charming trickster Hector, and together, they set off on an extraordinary journey to unlock the real story behind Miguel's family history.	/6Ryitt95xrO8KXuqRGm1fUuNwqF.jpg	/g7CHF8gTLGooTbP4GznIGwaqAGL.jpg	2017-10-27	\N	8.2	21834	en	\N	2026-11-27 23:05:43.844854-05
12	1381071	\N	Godzilla Minus Zero	ゴジラ-0.0	War reduced Japan to zero, and Godzilla plunged it into minus. Two years have passed since then, and the country has faced agonizing struggles to achieve recovery and finally reclaim its daily life. Just as humanity managed to cling to a hard-won peace, a new threat strikes, crushing hope in an instant. There is no third time. Everything ends here.	/hSmIJluOJmTWvJs4d7kHRxjc8s8.jpg	/oqrYIDH4tvfEzPe1yqT4jzmAWHQ.jpg	2026-11-03	\N	8.0	122	ja	\N	2026-11-27 23:05:43.844854-05
13	1294189	\N	The Mongoose	The Mongoose	A falsely accused war hero with nothing to lose leads police on an epic televised cross-country car chase, helped by members of his former Special Forces Army battalion and closely monitored by a fascinated public rooting for his safe getaway.	/eSS5mvSG84UUuvtbHel5Yu3Wik4.jpg	/bySCyjQXNPgsnLTlgJpSMnRazPD.jpg	2026-10-29	\N	5.6	98	en	\N	2026-11-27 23:05:43.844854-05
14	1283515	\N	Verity	Verity	Lowen Ashleigh, hired to ghostwrite for best-selling author Verity Crawford, uncovers Verity's autobiographical notes, and becomes involved in what may prove to be a lethal conspiracy.	/rmaNMA1seHqpjtnYKzyynFAr1g8.jpg	/cKetrF2dAnQ0AMV5i4BMOs41I5P.jpg	2026-09-30	\N	7.0	655	en	\N	2026-11-27 23:05:43.844854-05
15	1657630	\N	The Awakening	El despertar	An elite military unit on a mission in the South American jungle encounters a deadly supernatural force revealing an ancient presence that continues to claim anyone who dares enter its domain.	/7pUGiRg9Gq1JqmmNSJLLSonOKum.jpg	/4pYKqctQvvdyhuGjiK4szH9jEv9.jpg	2026-10-29	\N	6.5	115	es	\N	2026-11-27 23:05:43.844854-05
16	1101412	\N	Fall 2: Deadpoint	Fall 2: Deadpoint	On a perilous climb across Thailand's Mount Kwan, two climbers become trapped thousands of feet above the ground, where vertigo-inducing heights, sheer exposure, and impossible odds turn every moment into a fight for survival.	/fgSm5ylwiXbIHn8UbUXDjk9RRu4.jpg	/nGau0KBOaRILSK5MqFcuTfv7GMl.jpg	2026-09-01	\N	7.3	761	en	\N	2026-11-27 23:05:43.844854-05
17	1596275	\N	Drive - The Pretenders	Drive – The Pretenders	A young mechanic fakes an engagement with racing's most scandalous star — officially for his reputation, secretly for her own shot behind the wheel. But soon the lie threatens to destroy everything — including what's already become so much more than just a deal.	/s9syckECnUYhKePQ1A0DC0mFVZ9.jpg	/hbz4aeVsjnKb2HRoFbbr46Egh8y.jpg	2026-10-27	\N	7.7	150	de	\N	2026-11-27 23:05:43.844854-05
18	1244523	\N	Beware Boiúna	Beware Boiúna	A medical mission deep in the Amazon becomes a desperate fight for survival when a colossal ancient predator awakens, turning the jungle into a deadly battleground where nature decides who lives and dies.	/uW5YMPxJUzT9bkafrCKHXjPTCoQ.jpg	/9nU0FKNefmhbgi2xXlvZchZsqwm.jpg	2026-10-01	\N	6.3	47	en	\N	2026-11-27 23:05:43.844854-05
19	656908	\N	Ramayana: Rise of a Legend	रामायणम्	An ancient epic follows a young prince and princess whose marriage and subsequent exile mark the beginning of a legendary journey. Their story of love, duty and destiny sets the stage for greater challenges ahead.	/dPrtk4iNf6T5w8fWfg4uxDDbJSW.jpg	/yHVZncPRZr63mezRX20IyKLrSkv.jpg	2026-11-05	\N	7.7	28	hi	\N	2026-11-27 23:05:43.844854-05
20	1422041	\N	La Bola Negra	La bola negra	The intertwined lives of three men in three different eras, three lives intimately linked by sexuality and desire, pain, and legacy.	/7HwFQTMghL6HOvzEnXYUvyuZXeh.jpg	/bDsmYvrzto7xrEwqDpLC3SPhn9A.jpg	2026-09-25	\N	8.0	201	es	\N	2026-11-27 23:05:43.844854-05
21	\N	\N	The Last Light on Mercer Street	\N	A young photographer returns to her hometown and discovers a collection of letters that changes how she remembers her family.	\N	\N	2026-12-03	108	\N	\N	\N	\N	2026-11-27 23:05:43.844854-05
\.


--
-- Data for Name: order_items; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.order_items (id, order_id, ticket_id, event_id, resale_id, price) FROM stdin;
\.


--
-- Data for Name: orders; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.orders (id, user_id, listing_id, quantity, unit_price, currency, status, created_at, idempotency_key) FROM stdin;
\.


--
-- Data for Name: payments; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.payments (id, order_id, amount, status, payment_method) FROM stdin;
\.


--
-- Data for Name: performer_sources; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.performer_sources (id, performer_id, source_code, external_id, url, fetched_at) FROM stdin;
\.


--
-- Data for Name: performers; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.performers (id, name, performer_type, image_url, created_at) FROM stdin;
3	Star City Comedy Troupe	comedian	\N	2026-11-27 23:05:43.844854-05
4	Valley Chamber Orchestra	orchestra	\N	2026-11-27 23:05:43.844854-05
5	Blacksburg Bisons	team	\N	2026-11-27 23:05:43.844854-05
6	Roanoke Rails	team	\N	2026-11-27 23:05:43.844854-05
7	Salem Sentinels	team	\N	2026-11-27 23:05:43.844854-05
8	Midnight Holler	band	\N	2026-11-27 23:05:43.844854-05
9	Hollow Pines	band	\N	2026-11-27 23:05:43.844854-05
\.


--
-- Data for Name: price_alerts; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.price_alerts (id, user_id, event_id, movie_id, target_price, currency, is_active, triggered_at, triggered_listing_id, created_at) FROM stdin;
\.


--
-- Data for Name: resales; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.resales (id, seller_id, ticket_id, price, status, created_at) FROM stdin;
\.


--
-- Data for Name: reserve_seat; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.reserve_seat (id, user_id, ticket_id, resale_id, quoted_price, expires_at, status, created_at) FROM stdin;
\.


--
-- Data for Name: saved_items; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.saved_items (id, user_id, event_id, movie_id, created_at) FROM stdin;
\.


--
-- Data for Name: seats; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.seats (id, section_id, row_number, seat_number) FROM stdin;
17	6	A	1
18	6	A	2
19	6	A	3
20	6	A	4
21	6	A	5
22	6	A	6
23	6	A	7
24	6	A	8
25	6	A	9
26	6	A	10
27	6	A	11
28	6	A	12
29	6	B	1
30	6	B	2
31	6	B	3
32	6	B	4
33	6	B	5
34	6	B	6
35	6	B	7
36	6	B	8
37	6	B	9
38	6	B	10
39	6	B	11
40	6	B	12
41	6	C	1
42	6	C	2
43	6	C	3
44	6	C	4
45	6	C	5
46	6	C	6
47	6	C	7
48	6	C	8
49	6	C	9
50	6	C	10
51	6	C	11
52	6	C	12
53	6	D	1
54	6	D	2
55	6	D	3
56	6	D	4
57	6	D	5
58	6	D	6
59	6	D	7
60	6	D	8
61	6	D	9
62	6	D	10
63	6	D	11
64	6	D	12
65	6	E	1
66	6	E	2
67	6	E	3
68	6	E	4
69	6	E	5
70	6	E	6
71	6	E	7
72	6	E	8
73	6	E	9
74	6	E	10
75	6	E	11
76	6	E	12
77	6	F	1
78	6	F	2
79	6	F	3
80	6	F	4
81	6	F	5
82	6	F	6
83	6	F	7
84	6	F	8
85	6	F	9
86	6	F	10
87	6	F	11
88	6	F	12
89	6	G	1
90	6	G	2
91	6	G	3
92	6	G	4
93	6	G	5
94	6	G	6
95	6	G	7
96	6	G	8
97	6	G	9
98	6	G	10
99	6	G	11
100	6	G	12
101	6	H	1
102	6	H	2
103	6	H	3
104	6	H	4
105	6	H	5
106	6	H	6
107	6	H	7
108	6	H	8
109	6	H	9
110	6	H	10
111	6	H	11
112	6	H	12
113	6	I	1
114	6	I	2
115	6	I	3
116	6	I	4
117	6	I	5
118	6	I	6
119	6	I	7
120	6	I	8
121	6	I	9
122	6	I	10
123	6	I	11
124	6	I	12
125	6	J	1
126	6	J	2
127	6	J	3
128	6	J	4
129	6	J	5
130	6	J	6
131	6	J	7
132	6	J	8
133	6	J	9
134	6	J	10
135	6	J	11
136	6	J	12
137	6	K	1
138	6	K	2
139	6	K	3
140	6	K	4
141	6	K	5
142	6	K	6
143	6	K	7
144	6	K	8
145	6	K	9
146	6	K	10
147	6	K	11
148	6	K	12
149	6	L	1
150	6	L	2
151	6	L	3
152	6	L	4
153	6	L	5
154	6	L	6
155	6	L	7
156	6	L	8
157	6	L	9
158	6	L	10
159	6	L	11
160	6	L	12
161	7	A	1
162	7	A	2
163	7	A	3
164	7	A	4
165	7	A	5
166	7	A	6
167	7	A	7
168	7	A	8
169	7	A	9
170	7	A	10
171	7	A	11
172	7	A	12
173	7	B	1
174	7	B	2
175	7	B	3
176	7	B	4
177	7	B	5
178	7	B	6
179	7	B	7
180	7	B	8
181	7	B	9
182	7	B	10
183	7	B	11
184	7	B	12
185	7	C	1
186	7	C	2
187	7	C	3
188	7	C	4
189	7	C	5
190	7	C	6
191	7	C	7
192	7	C	8
193	7	C	9
194	7	C	10
195	7	C	11
196	7	C	12
197	7	D	1
198	7	D	2
199	7	D	3
200	7	D	4
201	7	D	5
202	7	D	6
203	7	D	7
204	7	D	8
205	7	D	9
206	7	D	10
207	7	D	11
208	7	D	12
209	7	E	1
210	7	E	2
211	7	E	3
212	7	E	4
213	7	E	5
214	7	E	6
215	7	E	7
216	7	E	8
217	7	E	9
218	7	E	10
219	7	E	11
220	7	E	12
221	7	F	1
222	7	F	2
223	7	F	3
224	7	F	4
225	7	F	5
226	7	F	6
227	7	F	7
228	7	F	8
229	7	F	9
230	7	F	10
231	7	F	11
232	7	F	12
233	7	G	1
234	7	G	2
235	7	G	3
236	7	G	4
237	7	G	5
238	7	G	6
239	7	G	7
240	7	G	8
241	7	G	9
242	7	G	10
243	7	G	11
244	7	G	12
245	7	H	1
246	7	H	2
247	7	H	3
248	7	H	4
249	7	H	5
250	7	H	6
251	7	H	7
252	7	H	8
253	7	H	9
254	7	H	10
255	7	H	11
256	7	H	12
257	7	I	1
258	7	I	2
259	7	I	3
260	7	I	4
261	7	I	5
262	7	I	6
263	7	I	7
264	7	I	8
265	7	I	9
266	7	I	10
267	7	I	11
268	7	I	12
269	7	J	1
270	7	J	2
271	7	J	3
272	7	J	4
273	7	J	5
274	7	J	6
275	7	J	7
276	7	J	8
277	7	J	9
278	7	J	10
279	7	J	11
280	7	J	12
281	8	A	1
282	8	A	2
283	8	A	3
284	8	A	4
285	8	A	5
286	8	A	6
287	8	A	7
288	8	A	8
289	8	A	9
290	8	A	10
291	8	B	1
292	8	B	2
293	8	B	3
294	8	B	4
295	8	B	5
296	8	B	6
297	8	B	7
298	8	B	8
299	8	B	9
300	8	B	10
301	8	C	1
302	8	C	2
303	8	C	3
304	8	C	4
305	8	C	5
306	8	C	6
307	8	C	7
308	8	C	8
309	8	C	9
310	8	C	10
311	8	D	1
312	8	D	2
313	8	D	3
314	8	D	4
315	8	D	5
316	8	D	6
317	8	D	7
318	8	D	8
319	8	D	9
320	8	D	10
321	8	E	1
322	8	E	2
323	8	E	3
324	8	E	4
325	8	E	5
326	8	E	6
327	8	E	7
328	8	E	8
329	8	E	9
330	8	E	10
331	8	F	1
332	8	F	2
333	8	F	3
334	8	F	4
335	8	F	5
336	8	F	6
337	8	F	7
338	8	F	8
339	8	F	9
340	8	F	10
341	10	A	1
342	10	A	2
343	10	A	3
344	10	A	4
345	10	A	5
346	10	A	6
347	10	A	7
348	10	A	8
349	10	A	9
350	10	A	10
351	10	B	1
352	10	B	2
353	10	B	3
354	10	B	4
355	10	B	5
356	10	B	6
357	10	B	7
358	10	B	8
359	10	B	9
360	10	B	10
361	10	C	1
362	10	C	2
363	10	C	3
364	10	C	4
365	10	C	5
366	10	C	6
367	10	C	7
368	10	C	8
369	10	C	9
370	10	C	10
371	10	D	1
372	10	D	2
373	10	D	3
374	10	D	4
375	10	D	5
376	10	D	6
377	10	D	7
378	10	D	8
379	10	D	9
380	10	D	10
381	10	E	1
382	10	E	2
383	10	E	3
384	10	E	4
385	10	E	5
386	10	E	6
387	10	E	7
388	10	E	8
389	10	E	9
390	10	E	10
391	10	F	1
392	10	F	2
393	10	F	3
394	10	F	4
395	10	F	5
396	10	F	6
397	10	F	7
398	10	F	8
399	10	F	9
400	10	F	10
401	10	G	1
402	10	G	2
403	10	G	3
404	10	G	4
405	10	G	5
406	10	G	6
407	10	G	7
408	10	G	8
409	10	G	9
410	10	G	10
411	10	H	1
412	10	H	2
413	10	H	3
414	10	H	4
415	10	H	5
416	10	H	6
417	10	H	7
418	10	H	8
419	10	H	9
420	10	H	10
421	11	A	1
422	11	A	2
423	11	A	3
424	11	A	4
425	11	A	5
426	11	A	6
427	11	A	7
428	11	A	8
429	11	B	1
430	11	B	2
431	11	B	3
432	11	B	4
433	11	B	5
434	11	B	6
435	11	B	7
436	11	B	8
437	11	C	1
438	11	C	2
439	11	C	3
440	11	C	4
441	11	C	5
442	11	C	6
443	11	C	7
444	11	C	8
445	11	D	1
446	11	D	2
447	11	D	3
448	11	D	4
449	11	D	5
450	11	D	6
451	11	D	7
452	11	D	8
453	11	E	1
454	11	E	2
455	11	E	3
456	11	E	4
457	11	E	5
458	11	E	6
459	11	E	7
460	11	E	8
461	11	F	1
462	11	F	2
463	11	F	3
464	11	F	4
465	11	F	5
466	11	F	6
467	11	F	7
468	11	F	8
469	11	G	1
470	11	G	2
471	11	G	3
472	11	G	4
473	11	G	5
474	11	G	6
475	11	G	7
476	11	G	8
477	11	H	1
478	11	H	2
479	11	H	3
480	11	H	4
481	11	H	5
482	11	H	6
483	11	H	7
484	11	H	8
\.


--
-- Data for Name: sections; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.sections (id, venue_id, name, section_type, capacity) FROM stdin;
6	1	East Stand	assigned	144
7	2	Lower Bowl	assigned	120
8	3	Orchestra	assigned	60
9	4	Main Floor	ga	180
10	5	Main Auditorium	assigned	80
11	7	Screen 1	assigned	64
5	2	General admission	ga	12
\.


--
-- Data for Name: showtimes; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.showtimes (id, theater_id, movie_id, starts_at, format, source_code, external_id, booking_url, fetched_at, created_at, event_id) FROM stdin;
164	4	1	2026-12-04 13:00:00-05	standard	box-office	fictional-showing-27	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	27
165	4	2	2026-12-04 16:30:00-05	standard	box-office	fictional-showing-28	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	28
166	4	3	2026-12-04 20:00:00-05	standard	box-office	fictional-showing-29	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	29
167	4	4	2026-12-05 13:00:00-05	standard	box-office	fictional-showing-30	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	30
168	4	5	2026-12-05 16:30:00-05	standard	box-office	fictional-showing-31	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	31
169	4	6	2026-12-05 20:00:00-05	standard	box-office	fictional-showing-32	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	32
170	4	7	2026-12-06 13:00:00-05	standard	box-office	fictional-showing-33	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	33
171	4	8	2026-12-06 16:30:00-05	standard	box-office	fictional-showing-34	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	34
172	4	9	2026-12-06 20:00:00-05	standard	box-office	fictional-showing-35	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	35
173	4	10	2026-12-07 13:00:00-05	standard	box-office	fictional-showing-36	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	36
174	4	11	2026-12-07 16:30:00-05	standard	box-office	fictional-showing-37	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	37
175	4	12	2026-12-07 20:00:00-05	standard	box-office	fictional-showing-38	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	38
176	4	13	2026-12-08 13:00:00-05	standard	box-office	fictional-showing-39	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	39
177	4	14	2026-12-08 16:30:00-05	standard	box-office	fictional-showing-40	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	40
178	4	15	2026-12-08 20:00:00-05	standard	box-office	fictional-showing-41	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	41
179	4	16	2026-12-09 13:00:00-05	standard	box-office	fictional-showing-42	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	42
180	4	17	2026-12-09 16:30:00-05	standard	box-office	fictional-showing-43	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	43
181	4	18	2026-12-09 20:00:00-05	standard	box-office	fictional-showing-44	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	44
182	4	19	2026-12-10 13:00:00-05	standard	box-office	fictional-showing-45	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	45
183	4	20	2026-12-10 16:30:00-05	standard	box-office	fictional-showing-46	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	46
184	4	21	2026-12-10 20:00:00-05	standard	box-office	fictional-showing-47	\N	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	47
\.


--
-- Data for Name: sources; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.sources (code, name, kind) FROM stdin;
ticketmaster	Ticketmaster	events
seatgeek	SeatGeek	events
tmdb	The Movie Database	movies
movieglu	MovieGlu	movies
seed	Seed data (estimates)	internal
demo-seller-a	Demo seller A (fictional estimates)	internal
demo-seller-b	Demo seller B (fictional estimates)	internal
box-office	Fictional Venue Box Office	internal
\.


--
-- Data for Name: sync_runs; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.sync_runs (id, source_code, area, started_at, finished_at, status, items_upserted, message, latitude, longitude, radius_miles) FROM stdin;
\.


--
-- Data for Name: theaters; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.theaters (id, source_code, external_id, name, address, city, state, postal_code, latitude, longitude, fetched_at, created_at, venue_id) FROM stdin;
4	box-office	new-river-picturehouse	New River Picturehouse	118 Mercer Street	Blacksburg	VA	24060	37.229600	-80.413900	2026-12-03 14:23:10.421642-05	2026-12-03 14:23:10.451625-05	7
\.


--
-- Data for Name: ticket_listings; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.ticket_listings (id, event_id, showtime_id, source_code, min_price, max_price, currency, url, fetched_at) FROM stdin;
244	2	\N	box-office	24.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
245	3	\N	box-office	24.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
246	6	\N	box-office	39.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
247	7	\N	box-office	29.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
248	9	\N	box-office	42.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
249	10	\N	box-office	35.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
250	11	\N	box-office	32.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
251	12	\N	box-office	39.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
252	13	\N	box-office	27.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
253	14	\N	box-office	47.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
254	17	\N	box-office	29.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
255	18	\N	box-office	32.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
256	19	\N	box-office	22.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
257	20	\N	box-office	35.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
258	21	\N	box-office	24.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
259	25	\N	box-office	39.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
260	27	\N	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
261	\N	164	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
262	28	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
263	\N	165	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
264	29	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
265	\N	166	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
266	30	\N	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
267	\N	167	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
268	31	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
269	\N	168	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
270	32	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
271	\N	169	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
272	33	\N	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
273	\N	170	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
274	34	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
275	\N	171	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
276	35	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
277	\N	172	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
278	36	\N	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
279	\N	173	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
280	37	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
281	\N	174	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
282	38	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
283	\N	175	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
284	39	\N	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
285	\N	176	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
286	40	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
287	\N	177	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
288	41	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
289	\N	178	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
290	42	\N	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
291	\N	179	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
292	43	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
293	\N	180	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
294	44	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
295	\N	181	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
296	45	\N	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
297	\N	182	box-office	11.50	\N	USD	\N	2026-12-03 14:23:10.421642-05
298	46	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
299	\N	183	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
300	47	\N	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
301	\N	184	box-office	14.00	\N	USD	\N	2026-12-03 14:23:10.421642-05
324	26	\N	box-office	65.00	\N	USD	\N	2026-12-03 14:26:03.180158-05
\.


--
-- Data for Name: tickets; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.tickets (id, event_id, section_id, seat_id, owner_id, price, status) FROM stdin;
2669	37	11	447	\N	14.00	available
23	2	5	\N	\N	25.00	available
24	2	5	\N	\N	25.00	available
25	2	5	\N	\N	25.00	available
26	2	5	\N	\N	25.00	available
27	2	5	\N	\N	25.00	available
28	2	5	\N	\N	25.00	available
29	2	5	\N	\N	25.00	available
30	2	5	\N	\N	25.00	available
31	2	5	\N	\N	25.00	available
32	2	5	\N	\N	25.00	available
33	2	5	\N	\N	25.00	available
34	2	5	\N	\N	25.00	available
35	2	7	161	\N	24.00	available
36	2	7	162	\N	24.00	available
37	2	7	163	\N	24.00	available
38	2	7	164	\N	24.00	available
39	2	7	165	\N	24.00	available
40	2	7	166	\N	24.00	available
41	2	7	167	\N	24.00	available
42	2	7	168	\N	24.00	available
43	2	7	169	\N	24.00	available
44	2	7	170	\N	24.00	available
45	2	7	171	\N	24.00	available
46	2	7	172	\N	24.00	available
47	2	7	173	\N	24.00	available
48	2	7	174	\N	24.00	available
49	2	7	175	\N	24.00	available
50	2	7	176	\N	24.00	available
51	2	7	177	\N	24.00	available
52	2	7	178	\N	24.00	available
53	2	7	179	\N	24.00	available
54	2	7	180	\N	24.00	available
55	2	7	181	\N	24.00	available
56	2	7	182	\N	24.00	available
57	2	7	183	\N	24.00	available
58	2	7	184	\N	24.00	available
59	2	7	185	\N	24.00	available
60	2	7	186	\N	24.00	available
61	2	7	187	\N	24.00	available
62	2	7	188	\N	24.00	available
63	2	7	189	\N	24.00	available
64	2	7	190	\N	24.00	available
65	2	7	191	\N	24.00	available
66	2	7	192	\N	24.00	available
67	2	7	193	\N	24.00	available
68	2	7	194	\N	24.00	available
69	2	7	195	\N	24.00	available
70	2	7	196	\N	24.00	available
71	2	7	197	\N	24.00	available
72	2	7	198	\N	24.00	available
73	2	7	199	\N	24.00	available
74	2	7	200	\N	24.00	available
75	2	7	201	\N	24.00	available
76	2	7	202	\N	24.00	available
77	2	7	203	\N	24.00	available
78	2	7	204	\N	24.00	available
79	2	7	205	\N	24.00	available
80	2	7	206	\N	24.00	available
81	2	7	207	\N	24.00	available
82	2	7	208	\N	24.00	available
83	2	7	209	\N	24.00	available
84	2	7	210	\N	24.00	available
85	2	7	211	\N	24.00	available
86	2	7	212	\N	24.00	available
87	2	7	213	\N	24.00	available
88	2	7	214	\N	24.00	available
89	2	7	215	\N	24.00	available
90	2	7	216	\N	24.00	available
91	2	7	217	\N	24.00	available
92	2	7	218	\N	24.00	available
93	2	7	219	\N	24.00	available
94	2	7	220	\N	24.00	available
95	2	7	221	\N	24.00	available
96	2	7	222	\N	24.00	available
97	2	7	223	\N	24.00	available
98	2	7	224	\N	24.00	available
99	2	7	225	\N	24.00	available
100	2	7	226	\N	24.00	available
101	2	7	227	\N	24.00	available
102	2	7	228	\N	24.00	available
103	2	7	229	\N	24.00	available
104	2	7	230	\N	24.00	available
105	2	7	231	\N	24.00	available
106	2	7	232	\N	24.00	available
107	2	7	233	\N	24.00	available
108	2	7	234	\N	24.00	available
109	2	7	235	\N	24.00	available
110	2	7	236	\N	24.00	available
111	2	7	237	\N	24.00	available
112	2	7	238	\N	24.00	available
113	2	7	239	\N	24.00	available
114	2	7	240	\N	24.00	available
115	2	7	241	\N	24.00	available
116	2	7	242	\N	24.00	available
117	2	7	243	\N	24.00	available
118	2	7	244	\N	24.00	available
119	2	7	245	\N	24.00	available
120	2	7	246	\N	24.00	available
121	2	7	247	\N	24.00	available
122	2	7	248	\N	24.00	available
123	2	7	249	\N	24.00	available
124	2	7	250	\N	24.00	available
125	2	7	251	\N	24.00	available
126	2	7	252	\N	24.00	available
127	2	7	253	\N	24.00	available
128	2	7	254	\N	24.00	available
129	2	7	255	\N	24.00	available
130	2	7	256	\N	24.00	available
131	2	7	257	\N	24.00	available
132	2	7	258	\N	24.00	available
133	2	7	259	\N	24.00	available
134	2	7	260	\N	24.00	available
135	2	7	261	\N	24.00	available
136	2	7	262	\N	24.00	available
137	2	7	263	\N	24.00	available
138	2	7	264	\N	24.00	available
139	2	7	265	\N	24.00	available
140	2	7	266	\N	24.00	available
141	2	7	267	\N	24.00	available
142	2	7	268	\N	24.00	available
143	2	7	269	\N	24.00	available
144	2	7	270	\N	24.00	available
145	2	7	271	\N	24.00	available
146	2	7	272	\N	24.00	available
147	2	7	273	\N	24.00	available
148	2	7	274	\N	24.00	available
149	2	7	275	\N	24.00	available
150	2	7	276	\N	24.00	available
151	2	7	277	\N	24.00	available
152	2	7	278	\N	24.00	available
153	2	7	279	\N	24.00	available
154	2	7	280	\N	24.00	available
155	3	9	\N	\N	24.00	available
156	3	9	\N	\N	24.00	available
157	3	9	\N	\N	24.00	available
158	3	9	\N	\N	24.00	available
159	3	9	\N	\N	24.00	available
160	3	9	\N	\N	24.00	available
161	3	9	\N	\N	24.00	available
162	3	9	\N	\N	24.00	available
163	3	9	\N	\N	24.00	available
164	3	9	\N	\N	24.00	available
165	3	9	\N	\N	24.00	available
166	3	9	\N	\N	24.00	available
167	3	9	\N	\N	24.00	available
168	3	9	\N	\N	24.00	available
169	3	9	\N	\N	24.00	available
170	3	9	\N	\N	24.00	available
171	3	9	\N	\N	24.00	available
172	3	9	\N	\N	24.00	available
173	3	9	\N	\N	24.00	available
174	3	9	\N	\N	24.00	available
175	3	9	\N	\N	24.00	available
176	3	9	\N	\N	24.00	available
177	3	9	\N	\N	24.00	available
178	3	9	\N	\N	24.00	available
179	3	9	\N	\N	24.00	available
180	3	9	\N	\N	24.00	available
181	3	9	\N	\N	24.00	available
182	3	9	\N	\N	24.00	available
183	3	9	\N	\N	24.00	available
184	3	9	\N	\N	24.00	available
185	3	9	\N	\N	24.00	available
186	3	9	\N	\N	24.00	available
187	3	9	\N	\N	24.00	available
188	3	9	\N	\N	24.00	available
189	3	9	\N	\N	24.00	available
190	3	9	\N	\N	24.00	available
191	3	9	\N	\N	24.00	available
192	3	9	\N	\N	24.00	available
193	3	9	\N	\N	24.00	available
194	3	9	\N	\N	24.00	available
195	3	9	\N	\N	24.00	available
196	3	9	\N	\N	24.00	available
197	3	9	\N	\N	24.00	available
198	3	9	\N	\N	24.00	available
199	3	9	\N	\N	24.00	available
200	3	9	\N	\N	24.00	available
201	3	9	\N	\N	24.00	available
202	3	9	\N	\N	24.00	available
203	3	9	\N	\N	24.00	available
204	3	9	\N	\N	24.00	available
205	3	9	\N	\N	24.00	available
206	3	9	\N	\N	24.00	available
207	3	9	\N	\N	24.00	available
208	3	9	\N	\N	24.00	available
209	3	9	\N	\N	24.00	available
210	3	9	\N	\N	24.00	available
211	3	9	\N	\N	24.00	available
212	3	9	\N	\N	24.00	available
213	3	9	\N	\N	24.00	available
214	3	9	\N	\N	24.00	available
215	3	9	\N	\N	24.00	available
216	3	9	\N	\N	24.00	available
217	3	9	\N	\N	24.00	available
218	3	9	\N	\N	24.00	available
219	3	9	\N	\N	24.00	available
220	3	9	\N	\N	24.00	available
221	3	9	\N	\N	24.00	available
222	3	9	\N	\N	24.00	available
223	3	9	\N	\N	24.00	available
224	3	9	\N	\N	24.00	available
225	3	9	\N	\N	24.00	available
226	3	9	\N	\N	24.00	available
227	3	9	\N	\N	24.00	available
228	3	9	\N	\N	24.00	available
229	3	9	\N	\N	24.00	available
230	3	9	\N	\N	24.00	available
231	3	9	\N	\N	24.00	available
232	3	9	\N	\N	24.00	available
233	3	9	\N	\N	24.00	available
234	3	9	\N	\N	24.00	available
235	3	9	\N	\N	24.00	available
236	3	9	\N	\N	24.00	available
237	3	9	\N	\N	24.00	available
238	3	9	\N	\N	24.00	available
239	3	9	\N	\N	24.00	available
240	3	9	\N	\N	24.00	available
241	3	9	\N	\N	24.00	available
242	3	9	\N	\N	24.00	available
243	3	9	\N	\N	24.00	available
244	3	9	\N	\N	24.00	available
245	3	9	\N	\N	24.00	available
246	3	9	\N	\N	24.00	available
247	3	9	\N	\N	24.00	available
248	3	9	\N	\N	24.00	available
249	3	9	\N	\N	24.00	available
250	3	9	\N	\N	24.00	available
251	3	9	\N	\N	24.00	available
252	3	9	\N	\N	24.00	available
253	3	9	\N	\N	24.00	available
254	3	9	\N	\N	24.00	available
255	3	9	\N	\N	24.00	available
256	3	9	\N	\N	24.00	available
257	3	9	\N	\N	24.00	available
258	3	9	\N	\N	24.00	available
259	3	9	\N	\N	24.00	available
260	3	9	\N	\N	24.00	available
261	3	9	\N	\N	24.00	available
262	3	9	\N	\N	24.00	available
263	3	9	\N	\N	24.00	available
264	3	9	\N	\N	24.00	available
265	3	9	\N	\N	24.00	available
266	3	9	\N	\N	24.00	available
267	3	9	\N	\N	24.00	available
268	3	9	\N	\N	24.00	available
269	3	9	\N	\N	24.00	available
270	3	9	\N	\N	24.00	available
271	3	9	\N	\N	24.00	available
272	3	9	\N	\N	24.00	available
273	3	9	\N	\N	24.00	available
274	3	9	\N	\N	24.00	available
275	3	9	\N	\N	24.00	available
276	3	9	\N	\N	24.00	available
277	3	9	\N	\N	24.00	available
278	3	9	\N	\N	24.00	available
279	3	9	\N	\N	24.00	available
280	3	9	\N	\N	24.00	available
281	3	9	\N	\N	24.00	available
282	3	9	\N	\N	24.00	available
283	3	9	\N	\N	24.00	available
284	3	9	\N	\N	24.00	available
285	3	9	\N	\N	24.00	available
286	3	9	\N	\N	24.00	available
287	3	9	\N	\N	24.00	available
288	3	9	\N	\N	24.00	available
289	3	9	\N	\N	24.00	available
290	3	9	\N	\N	24.00	available
291	3	9	\N	\N	24.00	available
292	3	9	\N	\N	24.00	available
293	3	9	\N	\N	24.00	available
294	3	9	\N	\N	24.00	available
295	3	9	\N	\N	24.00	available
296	3	9	\N	\N	24.00	available
297	3	9	\N	\N	24.00	available
298	3	9	\N	\N	24.00	available
299	3	9	\N	\N	24.00	available
300	3	9	\N	\N	24.00	available
301	3	9	\N	\N	24.00	available
302	3	9	\N	\N	24.00	available
303	3	9	\N	\N	24.00	available
304	3	9	\N	\N	24.00	available
305	3	9	\N	\N	24.00	available
306	3	9	\N	\N	24.00	available
307	3	9	\N	\N	24.00	available
308	3	9	\N	\N	24.00	available
309	3	9	\N	\N	24.00	available
310	3	9	\N	\N	24.00	available
311	3	9	\N	\N	24.00	available
312	3	9	\N	\N	24.00	available
313	3	9	\N	\N	24.00	available
314	3	9	\N	\N	24.00	available
315	3	9	\N	\N	24.00	available
316	3	9	\N	\N	24.00	available
317	3	9	\N	\N	24.00	available
318	3	9	\N	\N	24.00	available
319	3	9	\N	\N	24.00	available
320	3	9	\N	\N	24.00	available
321	3	9	\N	\N	24.00	available
322	3	9	\N	\N	24.00	available
323	3	9	\N	\N	24.00	available
324	3	9	\N	\N	24.00	available
325	3	9	\N	\N	24.00	available
326	3	9	\N	\N	24.00	available
327	3	9	\N	\N	24.00	available
328	3	9	\N	\N	24.00	available
329	3	9	\N	\N	24.00	available
330	3	9	\N	\N	24.00	available
331	3	9	\N	\N	24.00	available
332	3	9	\N	\N	24.00	available
333	3	9	\N	\N	24.00	available
334	3	9	\N	\N	24.00	available
335	6	9	\N	\N	39.50	available
336	6	9	\N	\N	39.50	available
337	6	9	\N	\N	39.50	available
338	6	9	\N	\N	39.50	available
339	6	9	\N	\N	39.50	available
340	6	9	\N	\N	39.50	available
341	6	9	\N	\N	39.50	available
342	6	9	\N	\N	39.50	available
343	6	9	\N	\N	39.50	available
344	6	9	\N	\N	39.50	available
345	6	9	\N	\N	39.50	available
346	6	9	\N	\N	39.50	available
347	6	9	\N	\N	39.50	available
348	6	9	\N	\N	39.50	available
349	6	9	\N	\N	39.50	available
350	6	9	\N	\N	39.50	available
351	6	9	\N	\N	39.50	available
352	6	9	\N	\N	39.50	available
353	6	9	\N	\N	39.50	available
354	6	9	\N	\N	39.50	available
355	6	9	\N	\N	39.50	available
356	6	9	\N	\N	39.50	available
357	6	9	\N	\N	39.50	available
358	6	9	\N	\N	39.50	available
359	6	9	\N	\N	39.50	available
360	6	9	\N	\N	39.50	available
361	6	9	\N	\N	39.50	available
362	6	9	\N	\N	39.50	available
363	6	9	\N	\N	39.50	available
364	6	9	\N	\N	39.50	available
365	6	9	\N	\N	39.50	available
366	6	9	\N	\N	39.50	available
367	6	9	\N	\N	39.50	available
368	6	9	\N	\N	39.50	available
369	6	9	\N	\N	39.50	available
370	6	9	\N	\N	39.50	available
371	6	9	\N	\N	39.50	available
372	6	9	\N	\N	39.50	available
373	6	9	\N	\N	39.50	available
374	6	9	\N	\N	39.50	available
375	6	9	\N	\N	39.50	available
376	6	9	\N	\N	39.50	available
377	6	9	\N	\N	39.50	available
378	6	9	\N	\N	39.50	available
379	6	9	\N	\N	39.50	available
380	6	9	\N	\N	39.50	available
381	6	9	\N	\N	39.50	available
382	6	9	\N	\N	39.50	available
383	6	9	\N	\N	39.50	available
384	6	9	\N	\N	39.50	available
385	6	9	\N	\N	39.50	available
386	6	9	\N	\N	39.50	available
387	6	9	\N	\N	39.50	available
388	6	9	\N	\N	39.50	available
389	6	9	\N	\N	39.50	available
390	6	9	\N	\N	39.50	available
391	6	9	\N	\N	39.50	available
392	6	9	\N	\N	39.50	available
393	6	9	\N	\N	39.50	available
394	6	9	\N	\N	39.50	available
395	6	9	\N	\N	39.50	available
396	6	9	\N	\N	39.50	available
397	6	9	\N	\N	39.50	available
398	6	9	\N	\N	39.50	available
399	6	9	\N	\N	39.50	available
400	6	9	\N	\N	39.50	available
401	6	9	\N	\N	39.50	available
402	6	9	\N	\N	39.50	available
403	6	9	\N	\N	39.50	available
404	6	9	\N	\N	39.50	available
405	6	9	\N	\N	39.50	available
406	6	9	\N	\N	39.50	available
407	6	9	\N	\N	39.50	available
408	6	9	\N	\N	39.50	available
409	6	9	\N	\N	39.50	available
410	6	9	\N	\N	39.50	available
411	6	9	\N	\N	39.50	available
412	6	9	\N	\N	39.50	available
413	6	9	\N	\N	39.50	available
414	6	9	\N	\N	39.50	available
415	6	9	\N	\N	39.50	available
416	6	9	\N	\N	39.50	available
417	6	9	\N	\N	39.50	available
418	6	9	\N	\N	39.50	available
419	6	9	\N	\N	39.50	available
420	6	9	\N	\N	39.50	available
421	6	9	\N	\N	39.50	available
422	6	9	\N	\N	39.50	available
423	6	9	\N	\N	39.50	available
424	6	9	\N	\N	39.50	available
425	6	9	\N	\N	39.50	available
426	6	9	\N	\N	39.50	available
427	6	9	\N	\N	39.50	available
428	6	9	\N	\N	39.50	available
429	6	9	\N	\N	39.50	available
430	6	9	\N	\N	39.50	available
431	6	9	\N	\N	39.50	available
432	6	9	\N	\N	39.50	available
433	6	9	\N	\N	39.50	available
434	6	9	\N	\N	39.50	available
435	6	9	\N	\N	39.50	available
436	6	9	\N	\N	39.50	available
437	6	9	\N	\N	39.50	available
438	6	9	\N	\N	39.50	available
439	6	9	\N	\N	39.50	available
440	6	9	\N	\N	39.50	available
441	6	9	\N	\N	39.50	available
442	6	9	\N	\N	39.50	available
443	6	9	\N	\N	39.50	available
444	6	9	\N	\N	39.50	available
445	6	9	\N	\N	39.50	available
446	6	9	\N	\N	39.50	available
447	6	9	\N	\N	39.50	available
448	6	9	\N	\N	39.50	available
449	6	9	\N	\N	39.50	available
450	6	9	\N	\N	39.50	available
451	6	9	\N	\N	39.50	available
452	6	9	\N	\N	39.50	available
453	6	9	\N	\N	39.50	available
454	6	9	\N	\N	39.50	available
455	6	9	\N	\N	39.50	available
456	6	9	\N	\N	39.50	available
457	6	9	\N	\N	39.50	available
458	6	9	\N	\N	39.50	available
459	6	9	\N	\N	39.50	available
460	6	9	\N	\N	39.50	available
461	6	9	\N	\N	39.50	available
462	6	9	\N	\N	39.50	available
463	6	9	\N	\N	39.50	available
464	6	9	\N	\N	39.50	available
465	6	9	\N	\N	39.50	available
466	6	9	\N	\N	39.50	available
467	6	9	\N	\N	39.50	available
468	6	9	\N	\N	39.50	available
469	6	9	\N	\N	39.50	available
470	6	9	\N	\N	39.50	available
471	6	9	\N	\N	39.50	available
472	6	9	\N	\N	39.50	available
473	6	9	\N	\N	39.50	available
474	6	9	\N	\N	39.50	available
475	6	9	\N	\N	39.50	available
476	6	9	\N	\N	39.50	available
477	6	9	\N	\N	39.50	available
478	6	9	\N	\N	39.50	available
479	6	9	\N	\N	39.50	available
480	6	9	\N	\N	39.50	available
481	6	9	\N	\N	39.50	available
482	6	9	\N	\N	39.50	available
483	6	9	\N	\N	39.50	available
484	6	9	\N	\N	39.50	available
485	6	9	\N	\N	39.50	available
486	6	9	\N	\N	39.50	available
487	6	9	\N	\N	39.50	available
488	6	9	\N	\N	39.50	available
489	6	9	\N	\N	39.50	available
490	6	9	\N	\N	39.50	available
491	6	9	\N	\N	39.50	available
492	6	9	\N	\N	39.50	available
493	6	9	\N	\N	39.50	available
494	6	9	\N	\N	39.50	available
495	6	9	\N	\N	39.50	available
496	6	9	\N	\N	39.50	available
497	6	9	\N	\N	39.50	available
498	6	9	\N	\N	39.50	available
499	6	9	\N	\N	39.50	available
500	6	9	\N	\N	39.50	available
501	6	9	\N	\N	39.50	available
502	6	9	\N	\N	39.50	available
503	6	9	\N	\N	39.50	available
504	6	9	\N	\N	39.50	available
505	6	9	\N	\N	39.50	available
506	6	9	\N	\N	39.50	available
507	6	9	\N	\N	39.50	available
508	6	9	\N	\N	39.50	available
509	6	9	\N	\N	39.50	available
510	6	9	\N	\N	39.50	available
511	6	9	\N	\N	39.50	available
512	6	9	\N	\N	39.50	available
513	6	9	\N	\N	39.50	available
514	6	9	\N	\N	39.50	available
515	7	10	341	\N	29.50	available
516	7	10	342	\N	29.50	available
517	7	10	343	\N	29.50	available
518	7	10	344	\N	29.50	available
519	7	10	345	\N	29.50	available
1773	21	9	\N	\N	24.00	available
520	7	10	346	\N	29.50	available
521	7	10	347	\N	29.50	available
522	7	10	348	\N	29.50	available
523	7	10	349	\N	29.50	available
524	7	10	350	\N	29.50	available
525	7	10	351	\N	29.50	available
526	7	10	352	\N	29.50	available
527	7	10	353	\N	29.50	available
528	7	10	354	\N	29.50	available
529	7	10	355	\N	29.50	available
530	7	10	356	\N	29.50	available
531	7	10	357	\N	29.50	available
532	7	10	358	\N	29.50	available
533	7	10	359	\N	29.50	available
534	7	10	360	\N	29.50	available
535	7	10	361	\N	29.50	available
536	7	10	362	\N	29.50	available
537	7	10	363	\N	29.50	available
538	7	10	364	\N	29.50	available
539	7	10	365	\N	29.50	available
540	7	10	366	\N	29.50	available
541	7	10	367	\N	29.50	available
542	7	10	368	\N	29.50	available
543	7	10	369	\N	29.50	available
544	7	10	370	\N	29.50	available
545	7	10	371	\N	29.50	available
546	7	10	372	\N	29.50	available
547	7	10	373	\N	29.50	available
548	7	10	374	\N	29.50	available
549	7	10	375	\N	29.50	available
550	7	10	376	\N	29.50	available
551	7	10	377	\N	29.50	available
552	7	10	378	\N	29.50	available
553	7	10	379	\N	29.50	available
554	7	10	380	\N	29.50	available
555	7	10	381	\N	29.50	available
556	7	10	382	\N	29.50	available
557	7	10	383	\N	29.50	available
558	7	10	384	\N	29.50	available
559	7	10	385	\N	29.50	available
560	7	10	386	\N	29.50	available
561	7	10	387	\N	29.50	available
562	7	10	388	\N	29.50	available
563	7	10	389	\N	29.50	available
564	7	10	390	\N	29.50	available
565	7	10	391	\N	29.50	available
566	7	10	392	\N	29.50	available
567	7	10	393	\N	29.50	available
568	7	10	394	\N	29.50	available
569	7	10	395	\N	29.50	available
570	7	10	396	\N	29.50	available
571	7	10	397	\N	29.50	available
572	7	10	398	\N	29.50	available
573	7	10	399	\N	29.50	available
574	7	10	400	\N	29.50	available
575	7	10	401	\N	29.50	available
576	7	10	402	\N	29.50	available
577	7	10	403	\N	29.50	available
578	7	10	404	\N	29.50	available
579	7	10	405	\N	29.50	available
580	7	10	406	\N	29.50	available
581	7	10	407	\N	29.50	available
582	7	10	408	\N	29.50	available
583	7	10	409	\N	29.50	available
584	7	10	410	\N	29.50	available
585	7	10	411	\N	29.50	available
586	7	10	412	\N	29.50	available
587	7	10	413	\N	29.50	available
588	7	10	414	\N	29.50	available
589	7	10	415	\N	29.50	available
590	7	10	416	\N	29.50	available
591	7	10	417	\N	29.50	available
592	7	10	418	\N	29.50	available
593	7	10	419	\N	29.50	available
594	7	10	420	\N	29.50	available
595	9	8	281	\N	42.00	available
596	9	8	282	\N	42.00	available
597	9	8	283	\N	42.00	available
598	9	8	284	\N	42.00	available
599	9	8	285	\N	42.00	available
600	9	8	286	\N	42.00	available
601	9	8	287	\N	42.00	available
602	9	8	288	\N	42.00	available
603	9	8	289	\N	42.00	available
604	9	8	290	\N	42.00	available
605	9	8	291	\N	42.00	available
606	9	8	292	\N	42.00	available
607	9	8	293	\N	42.00	available
608	9	8	294	\N	42.00	available
609	9	8	295	\N	42.00	available
610	9	8	296	\N	42.00	available
611	9	8	297	\N	42.00	available
612	9	8	298	\N	42.00	available
613	9	8	299	\N	42.00	available
614	9	8	300	\N	42.00	available
615	9	8	301	\N	42.00	available
616	9	8	302	\N	42.00	available
617	9	8	303	\N	42.00	available
618	9	8	304	\N	42.00	available
619	9	8	305	\N	42.00	available
620	9	8	306	\N	42.00	available
621	9	8	307	\N	42.00	available
622	9	8	308	\N	42.00	available
623	9	8	309	\N	42.00	available
624	9	8	310	\N	42.00	available
625	9	8	311	\N	42.00	available
626	9	8	312	\N	42.00	available
627	9	8	313	\N	42.00	available
628	9	8	314	\N	42.00	available
629	9	8	315	\N	42.00	available
630	9	8	316	\N	42.00	available
631	9	8	317	\N	42.00	available
632	9	8	318	\N	42.00	available
633	9	8	319	\N	42.00	available
634	9	8	320	\N	42.00	available
635	9	8	321	\N	42.00	available
636	9	8	322	\N	42.00	available
637	9	8	323	\N	42.00	available
638	9	8	324	\N	42.00	available
639	9	8	325	\N	42.00	available
640	9	8	326	\N	42.00	available
641	9	8	327	\N	42.00	available
642	9	8	328	\N	42.00	available
643	9	8	329	\N	42.00	available
644	9	8	330	\N	42.00	available
645	9	8	331	\N	42.00	available
646	9	8	332	\N	42.00	available
647	9	8	333	\N	42.00	available
648	9	8	334	\N	42.00	available
649	9	8	335	\N	42.00	available
650	9	8	336	\N	42.00	available
651	9	8	337	\N	42.00	available
652	9	8	338	\N	42.00	available
653	9	8	339	\N	42.00	available
654	9	8	340	\N	42.00	available
655	10	8	281	\N	35.00	available
656	10	8	282	\N	35.00	available
657	10	8	283	\N	35.00	available
658	10	8	284	\N	35.00	available
659	10	8	285	\N	35.00	available
660	10	8	286	\N	35.00	available
661	10	8	287	\N	35.00	available
662	10	8	288	\N	35.00	available
663	10	8	289	\N	35.00	available
664	10	8	290	\N	35.00	available
665	10	8	291	\N	35.00	available
666	10	8	292	\N	35.00	available
667	10	8	293	\N	35.00	available
668	10	8	294	\N	35.00	available
669	10	8	295	\N	35.00	available
670	10	8	296	\N	35.00	available
671	10	8	297	\N	35.00	available
672	10	8	298	\N	35.00	available
673	10	8	299	\N	35.00	available
674	10	8	300	\N	35.00	available
675	10	8	301	\N	35.00	available
676	10	8	302	\N	35.00	available
677	10	8	303	\N	35.00	available
678	10	8	304	\N	35.00	available
679	10	8	305	\N	35.00	available
680	10	8	306	\N	35.00	available
681	10	8	307	\N	35.00	available
682	10	8	308	\N	35.00	available
683	10	8	309	\N	35.00	available
684	10	8	310	\N	35.00	available
685	10	8	311	\N	35.00	available
686	10	8	312	\N	35.00	available
687	10	8	313	\N	35.00	available
688	10	8	314	\N	35.00	available
689	10	8	315	\N	35.00	available
690	10	8	316	\N	35.00	available
691	10	8	317	\N	35.00	available
692	10	8	318	\N	35.00	available
693	10	8	319	\N	35.00	available
694	10	8	320	\N	35.00	available
695	10	8	321	\N	35.00	available
696	10	8	322	\N	35.00	available
697	10	8	323	\N	35.00	available
698	10	8	324	\N	35.00	available
699	10	8	325	\N	35.00	available
700	10	8	326	\N	35.00	available
701	10	8	327	\N	35.00	available
702	10	8	328	\N	35.00	available
703	10	8	329	\N	35.00	available
704	10	8	330	\N	35.00	available
705	10	8	331	\N	35.00	available
706	10	8	332	\N	35.00	available
707	10	8	333	\N	35.00	available
708	10	8	334	\N	35.00	available
709	10	8	335	\N	35.00	available
710	10	8	336	\N	35.00	available
711	10	8	337	\N	35.00	available
712	10	8	338	\N	35.00	available
713	10	8	339	\N	35.00	available
714	10	8	340	\N	35.00	available
715	11	6	17	\N	32.00	available
716	11	6	18	\N	32.00	available
717	11	6	19	\N	32.00	available
718	11	6	20	\N	32.00	available
719	11	6	21	\N	32.00	available
720	11	6	22	\N	32.00	available
721	11	6	23	\N	32.00	available
722	11	6	24	\N	32.00	available
723	11	6	25	\N	32.00	available
724	11	6	26	\N	32.00	available
725	11	6	27	\N	32.00	available
726	11	6	28	\N	32.00	available
727	11	6	29	\N	32.00	available
728	11	6	30	\N	32.00	available
729	11	6	31	\N	32.00	available
730	11	6	32	\N	32.00	available
731	11	6	33	\N	32.00	available
732	11	6	34	\N	32.00	available
733	11	6	35	\N	32.00	available
734	11	6	36	\N	32.00	available
735	11	6	37	\N	32.00	available
736	11	6	38	\N	32.00	available
737	11	6	39	\N	32.00	available
738	11	6	40	\N	32.00	available
739	11	6	41	\N	32.00	available
740	11	6	42	\N	32.00	available
741	11	6	43	\N	32.00	available
742	11	6	44	\N	32.00	available
743	11	6	45	\N	32.00	available
744	11	6	46	\N	32.00	available
745	11	6	47	\N	32.00	available
746	11	6	48	\N	32.00	available
747	11	6	49	\N	32.00	available
748	11	6	50	\N	32.00	available
749	11	6	51	\N	32.00	available
750	11	6	52	\N	32.00	available
751	11	6	53	\N	32.00	available
752	11	6	54	\N	32.00	available
753	11	6	55	\N	32.00	available
754	11	6	56	\N	32.00	available
755	11	6	57	\N	32.00	available
756	11	6	58	\N	32.00	available
757	11	6	59	\N	32.00	available
758	11	6	60	\N	32.00	available
759	11	6	61	\N	32.00	available
760	11	6	62	\N	32.00	available
761	11	6	63	\N	32.00	available
762	11	6	64	\N	32.00	available
763	11	6	65	\N	32.00	available
764	11	6	66	\N	32.00	available
765	11	6	67	\N	32.00	available
766	11	6	68	\N	32.00	available
767	11	6	69	\N	32.00	available
768	11	6	70	\N	32.00	available
769	11	6	71	\N	32.00	available
770	11	6	72	\N	32.00	available
771	11	6	73	\N	32.00	available
772	11	6	74	\N	32.00	available
773	11	6	75	\N	32.00	available
774	11	6	76	\N	32.00	available
775	11	6	77	\N	32.00	available
776	11	6	78	\N	32.00	available
777	11	6	79	\N	32.00	available
778	11	6	80	\N	32.00	available
779	11	6	81	\N	32.00	available
780	11	6	82	\N	32.00	available
781	11	6	83	\N	32.00	available
782	11	6	84	\N	32.00	available
783	11	6	85	\N	32.00	available
784	11	6	86	\N	32.00	available
785	11	6	87	\N	32.00	available
786	11	6	88	\N	32.00	available
787	11	6	89	\N	32.00	available
788	11	6	90	\N	32.00	available
789	11	6	91	\N	32.00	available
790	11	6	92	\N	32.00	available
791	11	6	93	\N	32.00	available
792	11	6	94	\N	32.00	available
793	11	6	95	\N	32.00	available
794	11	6	96	\N	32.00	available
795	11	6	97	\N	32.00	available
796	11	6	98	\N	32.00	available
797	11	6	99	\N	32.00	available
798	11	6	100	\N	32.00	available
799	11	6	101	\N	32.00	available
800	11	6	102	\N	32.00	available
801	11	6	103	\N	32.00	available
802	11	6	104	\N	32.00	available
803	11	6	105	\N	32.00	available
804	11	6	106	\N	32.00	available
805	11	6	107	\N	32.00	available
806	11	6	108	\N	32.00	available
807	11	6	109	\N	32.00	available
808	11	6	110	\N	32.00	available
809	11	6	111	\N	32.00	available
810	11	6	112	\N	32.00	available
811	11	6	113	\N	32.00	available
812	11	6	114	\N	32.00	available
813	11	6	115	\N	32.00	available
814	11	6	116	\N	32.00	available
815	11	6	117	\N	32.00	available
816	11	6	118	\N	32.00	available
817	11	6	119	\N	32.00	available
818	11	6	120	\N	32.00	available
819	11	6	121	\N	32.00	available
820	11	6	122	\N	32.00	available
821	11	6	123	\N	32.00	available
822	11	6	124	\N	32.00	available
823	11	6	125	\N	32.00	available
824	11	6	126	\N	32.00	available
825	11	6	127	\N	32.00	available
826	11	6	128	\N	32.00	available
827	11	6	129	\N	32.00	available
828	11	6	130	\N	32.00	available
829	11	6	131	\N	32.00	available
830	11	6	132	\N	32.00	available
831	11	6	133	\N	32.00	available
832	11	6	134	\N	32.00	available
833	11	6	135	\N	32.00	available
834	11	6	136	\N	32.00	available
835	11	6	137	\N	32.00	available
836	11	6	138	\N	32.00	available
837	11	6	139	\N	32.00	available
838	11	6	140	\N	32.00	available
839	11	6	141	\N	32.00	available
840	11	6	142	\N	32.00	available
841	11	6	143	\N	32.00	available
842	11	6	144	\N	32.00	available
843	11	6	145	\N	32.00	available
844	11	6	146	\N	32.00	available
845	11	6	147	\N	32.00	available
846	11	6	148	\N	32.00	available
847	11	6	149	\N	32.00	available
848	11	6	150	\N	32.00	available
849	11	6	151	\N	32.00	available
850	11	6	152	\N	32.00	available
851	11	6	153	\N	32.00	available
852	11	6	154	\N	32.00	available
853	11	6	155	\N	32.00	available
854	11	6	156	\N	32.00	available
855	11	6	157	\N	32.00	available
856	11	6	158	\N	32.00	available
857	11	6	159	\N	32.00	available
858	11	6	160	\N	32.00	available
859	12	7	161	\N	39.50	available
860	12	7	162	\N	39.50	available
861	12	7	163	\N	39.50	available
862	12	7	164	\N	39.50	available
863	12	7	165	\N	39.50	available
864	12	7	166	\N	39.50	available
865	12	7	167	\N	39.50	available
866	12	7	168	\N	39.50	available
867	12	7	169	\N	39.50	available
868	12	7	170	\N	39.50	available
869	12	7	171	\N	39.50	available
870	12	7	172	\N	39.50	available
871	12	7	173	\N	39.50	available
872	12	7	174	\N	39.50	available
873	12	7	175	\N	39.50	available
874	12	7	176	\N	39.50	available
875	12	7	177	\N	39.50	available
876	12	7	178	\N	39.50	available
877	12	7	179	\N	39.50	available
878	12	7	180	\N	39.50	available
879	12	7	181	\N	39.50	available
880	12	7	182	\N	39.50	available
881	12	7	183	\N	39.50	available
882	12	7	184	\N	39.50	available
883	12	7	185	\N	39.50	available
884	12	7	186	\N	39.50	available
885	12	7	187	\N	39.50	available
886	12	7	188	\N	39.50	available
887	12	7	189	\N	39.50	available
888	12	7	190	\N	39.50	available
889	12	7	191	\N	39.50	available
890	12	7	192	\N	39.50	available
891	12	7	193	\N	39.50	available
892	12	7	194	\N	39.50	available
893	12	7	195	\N	39.50	available
894	12	7	196	\N	39.50	available
895	12	7	197	\N	39.50	available
896	12	7	198	\N	39.50	available
897	12	7	199	\N	39.50	available
898	12	7	200	\N	39.50	available
899	12	7	201	\N	39.50	available
900	12	7	202	\N	39.50	available
901	12	7	203	\N	39.50	available
902	12	7	204	\N	39.50	available
903	12	7	205	\N	39.50	available
904	12	7	206	\N	39.50	available
905	12	7	207	\N	39.50	available
906	12	7	208	\N	39.50	available
907	12	7	209	\N	39.50	available
908	12	7	210	\N	39.50	available
909	12	7	211	\N	39.50	available
910	12	7	212	\N	39.50	available
911	12	7	213	\N	39.50	available
912	12	7	214	\N	39.50	available
913	12	7	215	\N	39.50	available
914	12	7	216	\N	39.50	available
915	12	7	217	\N	39.50	available
916	12	7	218	\N	39.50	available
917	12	7	219	\N	39.50	available
918	12	7	220	\N	39.50	available
919	12	7	221	\N	39.50	available
920	12	7	222	\N	39.50	available
921	12	7	223	\N	39.50	available
922	12	7	224	\N	39.50	available
923	12	7	225	\N	39.50	available
924	12	7	226	\N	39.50	available
925	12	7	227	\N	39.50	available
926	12	7	228	\N	39.50	available
927	12	7	229	\N	39.50	available
928	12	7	230	\N	39.50	available
929	12	7	231	\N	39.50	available
930	12	7	232	\N	39.50	available
931	12	7	233	\N	39.50	available
932	12	7	234	\N	39.50	available
933	12	7	235	\N	39.50	available
934	12	7	236	\N	39.50	available
935	12	7	237	\N	39.50	available
936	12	7	238	\N	39.50	available
937	12	7	239	\N	39.50	available
938	12	7	240	\N	39.50	available
939	12	7	241	\N	39.50	available
940	12	7	242	\N	39.50	available
941	12	7	243	\N	39.50	available
942	12	7	244	\N	39.50	available
943	12	7	245	\N	39.50	available
944	12	7	246	\N	39.50	available
945	12	7	247	\N	39.50	available
946	12	7	248	\N	39.50	available
947	12	7	249	\N	39.50	available
948	12	7	250	\N	39.50	available
949	12	7	251	\N	39.50	available
950	12	7	252	\N	39.50	available
951	12	7	253	\N	39.50	available
952	12	7	254	\N	39.50	available
953	12	7	255	\N	39.50	available
954	12	7	256	\N	39.50	available
955	12	7	257	\N	39.50	available
956	12	7	258	\N	39.50	available
957	12	7	259	\N	39.50	available
958	12	7	260	\N	39.50	available
959	12	7	261	\N	39.50	available
960	12	7	262	\N	39.50	available
961	12	7	263	\N	39.50	available
962	12	7	264	\N	39.50	available
963	12	7	265	\N	39.50	available
964	12	7	266	\N	39.50	available
965	12	7	267	\N	39.50	available
966	12	7	268	\N	39.50	available
967	12	7	269	\N	39.50	available
968	12	7	270	\N	39.50	available
969	12	7	271	\N	39.50	available
970	12	7	272	\N	39.50	available
971	12	7	273	\N	39.50	available
972	12	7	274	\N	39.50	available
973	12	7	275	\N	39.50	available
974	12	7	276	\N	39.50	available
975	12	7	277	\N	39.50	available
976	12	7	278	\N	39.50	available
977	12	7	279	\N	39.50	available
978	12	7	280	\N	39.50	available
979	13	9	\N	\N	27.50	available
980	13	9	\N	\N	27.50	available
981	13	9	\N	\N	27.50	available
982	13	9	\N	\N	27.50	available
983	13	9	\N	\N	27.50	available
984	13	9	\N	\N	27.50	available
985	13	9	\N	\N	27.50	available
986	13	9	\N	\N	27.50	available
987	13	9	\N	\N	27.50	available
988	13	9	\N	\N	27.50	available
989	13	9	\N	\N	27.50	available
990	13	9	\N	\N	27.50	available
991	13	9	\N	\N	27.50	available
992	13	9	\N	\N	27.50	available
993	13	9	\N	\N	27.50	available
994	13	9	\N	\N	27.50	available
995	13	9	\N	\N	27.50	available
996	13	9	\N	\N	27.50	available
997	13	9	\N	\N	27.50	available
998	13	9	\N	\N	27.50	available
999	13	9	\N	\N	27.50	available
1000	13	9	\N	\N	27.50	available
1001	13	9	\N	\N	27.50	available
1002	13	9	\N	\N	27.50	available
1003	13	9	\N	\N	27.50	available
1004	13	9	\N	\N	27.50	available
1005	13	9	\N	\N	27.50	available
1006	13	9	\N	\N	27.50	available
1007	13	9	\N	\N	27.50	available
1008	13	9	\N	\N	27.50	available
1009	13	9	\N	\N	27.50	available
1010	13	9	\N	\N	27.50	available
1011	13	9	\N	\N	27.50	available
1012	13	9	\N	\N	27.50	available
1013	13	9	\N	\N	27.50	available
1014	13	9	\N	\N	27.50	available
1015	13	9	\N	\N	27.50	available
1016	13	9	\N	\N	27.50	available
1017	13	9	\N	\N	27.50	available
1018	13	9	\N	\N	27.50	available
1019	13	9	\N	\N	27.50	available
1020	13	9	\N	\N	27.50	available
1021	13	9	\N	\N	27.50	available
1022	13	9	\N	\N	27.50	available
1023	13	9	\N	\N	27.50	available
1024	13	9	\N	\N	27.50	available
1025	13	9	\N	\N	27.50	available
1026	13	9	\N	\N	27.50	available
1027	13	9	\N	\N	27.50	available
1028	13	9	\N	\N	27.50	available
1029	13	9	\N	\N	27.50	available
1030	13	9	\N	\N	27.50	available
1031	13	9	\N	\N	27.50	available
1032	13	9	\N	\N	27.50	available
1033	13	9	\N	\N	27.50	available
1034	13	9	\N	\N	27.50	available
1035	13	9	\N	\N	27.50	available
1036	13	9	\N	\N	27.50	available
1037	13	9	\N	\N	27.50	available
1038	13	9	\N	\N	27.50	available
1039	13	9	\N	\N	27.50	available
1040	13	9	\N	\N	27.50	available
1041	13	9	\N	\N	27.50	available
1042	13	9	\N	\N	27.50	available
1043	13	9	\N	\N	27.50	available
1044	13	9	\N	\N	27.50	available
1045	13	9	\N	\N	27.50	available
1046	13	9	\N	\N	27.50	available
1047	13	9	\N	\N	27.50	available
1048	13	9	\N	\N	27.50	available
1049	13	9	\N	\N	27.50	available
1050	13	9	\N	\N	27.50	available
1051	13	9	\N	\N	27.50	available
1052	13	9	\N	\N	27.50	available
1053	13	9	\N	\N	27.50	available
1054	13	9	\N	\N	27.50	available
1055	13	9	\N	\N	27.50	available
1056	13	9	\N	\N	27.50	available
1057	13	9	\N	\N	27.50	available
1058	13	9	\N	\N	27.50	available
1059	13	9	\N	\N	27.50	available
1060	13	9	\N	\N	27.50	available
1061	13	9	\N	\N	27.50	available
1062	13	9	\N	\N	27.50	available
1063	13	9	\N	\N	27.50	available
1064	13	9	\N	\N	27.50	available
1065	13	9	\N	\N	27.50	available
1066	13	9	\N	\N	27.50	available
1067	13	9	\N	\N	27.50	available
1068	13	9	\N	\N	27.50	available
1069	13	9	\N	\N	27.50	available
1070	13	9	\N	\N	27.50	available
1071	13	9	\N	\N	27.50	available
1072	13	9	\N	\N	27.50	available
1073	13	9	\N	\N	27.50	available
1074	13	9	\N	\N	27.50	available
1075	13	9	\N	\N	27.50	available
1076	13	9	\N	\N	27.50	available
1077	13	9	\N	\N	27.50	available
1078	13	9	\N	\N	27.50	available
1079	13	9	\N	\N	27.50	available
1080	13	9	\N	\N	27.50	available
1081	13	9	\N	\N	27.50	available
1082	13	9	\N	\N	27.50	available
1083	13	9	\N	\N	27.50	available
1084	13	9	\N	\N	27.50	available
1085	13	9	\N	\N	27.50	available
1086	13	9	\N	\N	27.50	available
1087	13	9	\N	\N	27.50	available
1088	13	9	\N	\N	27.50	available
1089	13	9	\N	\N	27.50	available
1090	13	9	\N	\N	27.50	available
1091	13	9	\N	\N	27.50	available
1092	13	9	\N	\N	27.50	available
1093	13	9	\N	\N	27.50	available
1094	13	9	\N	\N	27.50	available
1095	13	9	\N	\N	27.50	available
1096	13	9	\N	\N	27.50	available
1097	13	9	\N	\N	27.50	available
1098	13	9	\N	\N	27.50	available
1099	13	9	\N	\N	27.50	available
1100	13	9	\N	\N	27.50	available
1101	13	9	\N	\N	27.50	available
1102	13	9	\N	\N	27.50	available
1103	13	9	\N	\N	27.50	available
1104	13	9	\N	\N	27.50	available
1105	13	9	\N	\N	27.50	available
1106	13	9	\N	\N	27.50	available
1107	13	9	\N	\N	27.50	available
1108	13	9	\N	\N	27.50	available
1109	13	9	\N	\N	27.50	available
1110	13	9	\N	\N	27.50	available
1111	13	9	\N	\N	27.50	available
1112	13	9	\N	\N	27.50	available
1113	13	9	\N	\N	27.50	available
1114	13	9	\N	\N	27.50	available
1115	13	9	\N	\N	27.50	available
1116	13	9	\N	\N	27.50	available
1117	13	9	\N	\N	27.50	available
1118	13	9	\N	\N	27.50	available
1119	13	9	\N	\N	27.50	available
1120	13	9	\N	\N	27.50	available
1121	13	9	\N	\N	27.50	available
1122	13	9	\N	\N	27.50	available
1123	13	9	\N	\N	27.50	available
1124	13	9	\N	\N	27.50	available
1125	13	9	\N	\N	27.50	available
1126	13	9	\N	\N	27.50	available
1127	13	9	\N	\N	27.50	available
1128	13	9	\N	\N	27.50	available
1129	13	9	\N	\N	27.50	available
1130	13	9	\N	\N	27.50	available
1131	13	9	\N	\N	27.50	available
1132	13	9	\N	\N	27.50	available
1133	13	9	\N	\N	27.50	available
1134	13	9	\N	\N	27.50	available
1135	13	9	\N	\N	27.50	available
1136	13	9	\N	\N	27.50	available
1137	13	9	\N	\N	27.50	available
1138	13	9	\N	\N	27.50	available
1139	13	9	\N	\N	27.50	available
1140	13	9	\N	\N	27.50	available
1141	13	9	\N	\N	27.50	available
1142	13	9	\N	\N	27.50	available
1143	13	9	\N	\N	27.50	available
1144	13	9	\N	\N	27.50	available
1145	13	9	\N	\N	27.50	available
1146	13	9	\N	\N	27.50	available
1147	13	9	\N	\N	27.50	available
1148	13	9	\N	\N	27.50	available
1149	13	9	\N	\N	27.50	available
1150	13	9	\N	\N	27.50	available
1151	13	9	\N	\N	27.50	available
1152	13	9	\N	\N	27.50	available
1153	13	9	\N	\N	27.50	available
1154	13	9	\N	\N	27.50	available
1155	13	9	\N	\N	27.50	available
1156	13	9	\N	\N	27.50	available
1157	13	9	\N	\N	27.50	available
1158	13	9	\N	\N	27.50	available
1159	14	10	341	\N	47.00	available
1160	14	10	342	\N	47.00	available
1161	14	10	343	\N	47.00	available
1162	14	10	344	\N	47.00	available
1163	14	10	345	\N	47.00	available
1164	14	10	346	\N	47.00	available
1165	14	10	347	\N	47.00	available
1166	14	10	348	\N	47.00	available
1167	14	10	349	\N	47.00	available
1168	14	10	350	\N	47.00	available
1169	14	10	351	\N	47.00	available
1170	14	10	352	\N	47.00	available
1171	14	10	353	\N	47.00	available
1172	14	10	354	\N	47.00	available
1173	14	10	355	\N	47.00	available
1174	14	10	356	\N	47.00	available
1175	14	10	357	\N	47.00	available
1176	14	10	358	\N	47.00	available
1177	14	10	359	\N	47.00	available
1178	14	10	360	\N	47.00	available
1179	14	10	361	\N	47.00	available
1180	14	10	362	\N	47.00	available
1181	14	10	363	\N	47.00	available
1182	14	10	364	\N	47.00	available
1183	14	10	365	\N	47.00	available
1184	14	10	366	\N	47.00	available
1185	14	10	367	\N	47.00	available
1186	14	10	368	\N	47.00	available
1187	14	10	369	\N	47.00	available
1188	14	10	370	\N	47.00	available
1189	14	10	371	\N	47.00	available
1190	14	10	372	\N	47.00	available
1191	14	10	373	\N	47.00	available
1192	14	10	374	\N	47.00	available
1193	14	10	375	\N	47.00	available
1194	14	10	376	\N	47.00	available
1195	14	10	377	\N	47.00	available
1196	14	10	378	\N	47.00	available
1197	14	10	379	\N	47.00	available
1198	14	10	380	\N	47.00	available
1199	14	10	381	\N	47.00	available
1200	14	10	382	\N	47.00	available
1201	14	10	383	\N	47.00	available
1202	14	10	384	\N	47.00	available
1203	14	10	385	\N	47.00	available
1204	14	10	386	\N	47.00	available
1205	14	10	387	\N	47.00	available
1206	14	10	388	\N	47.00	available
1207	14	10	389	\N	47.00	available
1208	14	10	390	\N	47.00	available
1209	14	10	391	\N	47.00	available
1210	14	10	392	\N	47.00	available
1211	14	10	393	\N	47.00	available
1212	14	10	394	\N	47.00	available
1213	14	10	395	\N	47.00	available
1214	14	10	396	\N	47.00	available
1215	14	10	397	\N	47.00	available
1216	14	10	398	\N	47.00	available
1217	14	10	399	\N	47.00	available
1218	14	10	400	\N	47.00	available
1219	14	10	401	\N	47.00	available
1220	14	10	402	\N	47.00	available
1221	14	10	403	\N	47.00	available
1222	14	10	404	\N	47.00	available
1223	14	10	405	\N	47.00	available
1224	14	10	406	\N	47.00	available
1225	14	10	407	\N	47.00	available
1226	14	10	408	\N	47.00	available
1227	14	10	409	\N	47.00	available
1228	14	10	410	\N	47.00	available
1229	14	10	411	\N	47.00	available
1230	14	10	412	\N	47.00	available
1231	14	10	413	\N	47.00	available
1232	14	10	414	\N	47.00	available
1233	14	10	415	\N	47.00	available
1234	14	10	416	\N	47.00	available
1235	14	10	417	\N	47.00	available
1236	14	10	418	\N	47.00	available
1237	14	10	419	\N	47.00	available
1238	14	10	420	\N	47.00	available
1239	17	9	\N	\N	29.50	available
1240	17	9	\N	\N	29.50	available
1241	17	9	\N	\N	29.50	available
1242	17	9	\N	\N	29.50	available
1243	17	9	\N	\N	29.50	available
1244	17	9	\N	\N	29.50	available
1245	17	9	\N	\N	29.50	available
1246	17	9	\N	\N	29.50	available
1247	17	9	\N	\N	29.50	available
1248	17	9	\N	\N	29.50	available
1249	17	9	\N	\N	29.50	available
1250	17	9	\N	\N	29.50	available
1251	17	9	\N	\N	29.50	available
1252	17	9	\N	\N	29.50	available
1253	17	9	\N	\N	29.50	available
1254	17	9	\N	\N	29.50	available
1255	17	9	\N	\N	29.50	available
1256	17	9	\N	\N	29.50	available
1257	17	9	\N	\N	29.50	available
1258	17	9	\N	\N	29.50	available
1259	17	9	\N	\N	29.50	available
1260	17	9	\N	\N	29.50	available
1261	17	9	\N	\N	29.50	available
1262	17	9	\N	\N	29.50	available
1263	17	9	\N	\N	29.50	available
1264	17	9	\N	\N	29.50	available
1265	17	9	\N	\N	29.50	available
1266	17	9	\N	\N	29.50	available
1267	17	9	\N	\N	29.50	available
1268	17	9	\N	\N	29.50	available
1269	17	9	\N	\N	29.50	available
1270	17	9	\N	\N	29.50	available
1271	17	9	\N	\N	29.50	available
1272	17	9	\N	\N	29.50	available
1273	17	9	\N	\N	29.50	available
1274	17	9	\N	\N	29.50	available
1275	17	9	\N	\N	29.50	available
1276	17	9	\N	\N	29.50	available
1277	17	9	\N	\N	29.50	available
1278	17	9	\N	\N	29.50	available
1279	17	9	\N	\N	29.50	available
1280	17	9	\N	\N	29.50	available
1281	17	9	\N	\N	29.50	available
1282	17	9	\N	\N	29.50	available
1283	17	9	\N	\N	29.50	available
1284	17	9	\N	\N	29.50	available
1285	17	9	\N	\N	29.50	available
1286	17	9	\N	\N	29.50	available
1287	17	9	\N	\N	29.50	available
1288	17	9	\N	\N	29.50	available
1289	17	9	\N	\N	29.50	available
1290	17	9	\N	\N	29.50	available
1291	17	9	\N	\N	29.50	available
1292	17	9	\N	\N	29.50	available
1293	17	9	\N	\N	29.50	available
1294	17	9	\N	\N	29.50	available
1295	17	9	\N	\N	29.50	available
1296	17	9	\N	\N	29.50	available
1297	17	9	\N	\N	29.50	available
1298	17	9	\N	\N	29.50	available
1299	17	9	\N	\N	29.50	available
1300	17	9	\N	\N	29.50	available
1301	17	9	\N	\N	29.50	available
1302	17	9	\N	\N	29.50	available
1303	17	9	\N	\N	29.50	available
1304	17	9	\N	\N	29.50	available
1305	17	9	\N	\N	29.50	available
1306	17	9	\N	\N	29.50	available
1307	17	9	\N	\N	29.50	available
1308	17	9	\N	\N	29.50	available
1309	17	9	\N	\N	29.50	available
1310	17	9	\N	\N	29.50	available
1311	17	9	\N	\N	29.50	available
1312	17	9	\N	\N	29.50	available
1313	17	9	\N	\N	29.50	available
1314	17	9	\N	\N	29.50	available
1315	17	9	\N	\N	29.50	available
1316	17	9	\N	\N	29.50	available
1317	17	9	\N	\N	29.50	available
1318	17	9	\N	\N	29.50	available
1319	17	9	\N	\N	29.50	available
1320	17	9	\N	\N	29.50	available
1321	17	9	\N	\N	29.50	available
1322	17	9	\N	\N	29.50	available
1323	17	9	\N	\N	29.50	available
1324	17	9	\N	\N	29.50	available
1325	17	9	\N	\N	29.50	available
1326	17	9	\N	\N	29.50	available
1327	17	9	\N	\N	29.50	available
1328	17	9	\N	\N	29.50	available
1329	17	9	\N	\N	29.50	available
1330	17	9	\N	\N	29.50	available
1331	17	9	\N	\N	29.50	available
1332	17	9	\N	\N	29.50	available
1333	17	9	\N	\N	29.50	available
1334	17	9	\N	\N	29.50	available
1335	17	9	\N	\N	29.50	available
1336	17	9	\N	\N	29.50	available
1337	17	9	\N	\N	29.50	available
1338	17	9	\N	\N	29.50	available
1339	17	9	\N	\N	29.50	available
1340	17	9	\N	\N	29.50	available
1341	17	9	\N	\N	29.50	available
1342	17	9	\N	\N	29.50	available
1343	17	9	\N	\N	29.50	available
1344	17	9	\N	\N	29.50	available
1345	17	9	\N	\N	29.50	available
1346	17	9	\N	\N	29.50	available
1347	17	9	\N	\N	29.50	available
1348	17	9	\N	\N	29.50	available
1349	17	9	\N	\N	29.50	available
1350	17	9	\N	\N	29.50	available
1351	17	9	\N	\N	29.50	available
1352	17	9	\N	\N	29.50	available
1353	17	9	\N	\N	29.50	available
1354	17	9	\N	\N	29.50	available
1355	17	9	\N	\N	29.50	available
1356	17	9	\N	\N	29.50	available
1357	17	9	\N	\N	29.50	available
1358	17	9	\N	\N	29.50	available
1359	17	9	\N	\N	29.50	available
1360	17	9	\N	\N	29.50	available
1361	17	9	\N	\N	29.50	available
1362	17	9	\N	\N	29.50	available
1363	17	9	\N	\N	29.50	available
1364	17	9	\N	\N	29.50	available
1365	17	9	\N	\N	29.50	available
1366	17	9	\N	\N	29.50	available
1367	17	9	\N	\N	29.50	available
1368	17	9	\N	\N	29.50	available
1369	17	9	\N	\N	29.50	available
1370	17	9	\N	\N	29.50	available
1371	17	9	\N	\N	29.50	available
1372	17	9	\N	\N	29.50	available
1373	17	9	\N	\N	29.50	available
1374	17	9	\N	\N	29.50	available
1375	17	9	\N	\N	29.50	available
1376	17	9	\N	\N	29.50	available
1377	17	9	\N	\N	29.50	available
1378	17	9	\N	\N	29.50	available
1379	17	9	\N	\N	29.50	available
1380	17	9	\N	\N	29.50	available
1381	17	9	\N	\N	29.50	available
1382	17	9	\N	\N	29.50	available
1383	17	9	\N	\N	29.50	available
1384	17	9	\N	\N	29.50	available
1385	17	9	\N	\N	29.50	available
1386	17	9	\N	\N	29.50	available
1387	17	9	\N	\N	29.50	available
1388	17	9	\N	\N	29.50	available
1389	17	9	\N	\N	29.50	available
1390	17	9	\N	\N	29.50	available
1391	17	9	\N	\N	29.50	available
1392	17	9	\N	\N	29.50	available
1393	17	9	\N	\N	29.50	available
1394	17	9	\N	\N	29.50	available
1395	17	9	\N	\N	29.50	available
1396	17	9	\N	\N	29.50	available
1397	17	9	\N	\N	29.50	available
1398	17	9	\N	\N	29.50	available
1399	17	9	\N	\N	29.50	available
1400	17	9	\N	\N	29.50	available
1401	17	9	\N	\N	29.50	available
1402	17	9	\N	\N	29.50	available
1403	17	9	\N	\N	29.50	available
1404	17	9	\N	\N	29.50	available
1405	17	9	\N	\N	29.50	available
1406	17	9	\N	\N	29.50	available
1407	17	9	\N	\N	29.50	available
1408	17	9	\N	\N	29.50	available
1409	17	9	\N	\N	29.50	available
1410	17	9	\N	\N	29.50	available
1411	17	9	\N	\N	29.50	available
1412	17	9	\N	\N	29.50	available
1413	17	9	\N	\N	29.50	available
1414	17	9	\N	\N	29.50	available
1415	17	9	\N	\N	29.50	available
1416	17	9	\N	\N	29.50	available
1417	17	9	\N	\N	29.50	available
1418	17	9	\N	\N	29.50	available
1419	18	6	17	\N	32.00	available
1420	18	6	18	\N	32.00	available
1421	18	6	19	\N	32.00	available
1422	18	6	20	\N	32.00	available
1423	18	6	21	\N	32.00	available
1424	18	6	22	\N	32.00	available
1425	18	6	23	\N	32.00	available
1426	18	6	24	\N	32.00	available
1427	18	6	25	\N	32.00	available
1428	18	6	26	\N	32.00	available
1429	18	6	27	\N	32.00	available
1430	18	6	28	\N	32.00	available
1431	18	6	29	\N	32.00	available
1432	18	6	30	\N	32.00	available
1433	18	6	31	\N	32.00	available
1434	18	6	32	\N	32.00	available
1435	18	6	33	\N	32.00	available
1436	18	6	34	\N	32.00	available
1437	18	6	35	\N	32.00	available
1438	18	6	36	\N	32.00	available
1439	18	6	37	\N	32.00	available
1440	18	6	38	\N	32.00	available
1441	18	6	39	\N	32.00	available
1442	18	6	40	\N	32.00	available
1443	18	6	41	\N	32.00	available
1444	18	6	42	\N	32.00	available
1445	18	6	43	\N	32.00	available
1446	18	6	44	\N	32.00	available
1447	18	6	45	\N	32.00	available
1448	18	6	46	\N	32.00	available
1449	18	6	47	\N	32.00	available
1450	18	6	48	\N	32.00	available
1451	18	6	49	\N	32.00	available
1452	18	6	50	\N	32.00	available
1453	18	6	51	\N	32.00	available
1454	18	6	52	\N	32.00	available
1455	18	6	53	\N	32.00	available
1456	18	6	54	\N	32.00	available
1457	18	6	55	\N	32.00	available
1458	18	6	56	\N	32.00	available
1459	18	6	57	\N	32.00	available
1460	18	6	58	\N	32.00	available
1461	18	6	59	\N	32.00	available
1462	18	6	60	\N	32.00	available
1463	18	6	61	\N	32.00	available
1464	18	6	62	\N	32.00	available
1465	18	6	63	\N	32.00	available
1466	18	6	64	\N	32.00	available
1467	18	6	65	\N	32.00	available
1468	18	6	66	\N	32.00	available
1469	18	6	67	\N	32.00	available
1470	18	6	68	\N	32.00	available
1471	18	6	69	\N	32.00	available
1472	18	6	70	\N	32.00	available
1473	18	6	71	\N	32.00	available
1474	18	6	72	\N	32.00	available
1475	18	6	73	\N	32.00	available
1476	18	6	74	\N	32.00	available
1477	18	6	75	\N	32.00	available
1478	18	6	76	\N	32.00	available
1479	18	6	77	\N	32.00	available
1480	18	6	78	\N	32.00	available
1481	18	6	79	\N	32.00	available
1482	18	6	80	\N	32.00	available
1483	18	6	81	\N	32.00	available
1484	18	6	82	\N	32.00	available
1485	18	6	83	\N	32.00	available
1486	18	6	84	\N	32.00	available
1487	18	6	85	\N	32.00	available
1488	18	6	86	\N	32.00	available
1489	18	6	87	\N	32.00	available
1490	18	6	88	\N	32.00	available
1491	18	6	89	\N	32.00	available
1492	18	6	90	\N	32.00	available
1493	18	6	91	\N	32.00	available
1494	18	6	92	\N	32.00	available
1495	18	6	93	\N	32.00	available
1496	18	6	94	\N	32.00	available
1497	18	6	95	\N	32.00	available
1498	18	6	96	\N	32.00	available
1499	18	6	97	\N	32.00	available
1500	18	6	98	\N	32.00	available
1501	18	6	99	\N	32.00	available
1502	18	6	100	\N	32.00	available
1503	18	6	101	\N	32.00	available
1504	18	6	102	\N	32.00	available
1505	18	6	103	\N	32.00	available
1506	18	6	104	\N	32.00	available
1507	18	6	105	\N	32.00	available
1508	18	6	106	\N	32.00	available
1509	18	6	107	\N	32.00	available
1510	18	6	108	\N	32.00	available
1511	18	6	109	\N	32.00	available
1512	18	6	110	\N	32.00	available
1513	18	6	111	\N	32.00	available
1514	18	6	112	\N	32.00	available
1515	18	6	113	\N	32.00	available
1516	18	6	114	\N	32.00	available
1517	18	6	115	\N	32.00	available
1518	18	6	116	\N	32.00	available
1519	18	6	117	\N	32.00	available
1520	18	6	118	\N	32.00	available
1521	18	6	119	\N	32.00	available
1522	18	6	120	\N	32.00	available
1523	18	6	121	\N	32.00	available
1524	18	6	122	\N	32.00	available
1525	18	6	123	\N	32.00	available
1526	18	6	124	\N	32.00	available
1527	18	6	125	\N	32.00	available
1528	18	6	126	\N	32.00	available
1529	18	6	127	\N	32.00	available
1530	18	6	128	\N	32.00	available
1531	18	6	129	\N	32.00	available
1532	18	6	130	\N	32.00	available
1533	18	6	131	\N	32.00	available
1534	18	6	132	\N	32.00	available
1535	18	6	133	\N	32.00	available
1536	18	6	134	\N	32.00	available
1537	18	6	135	\N	32.00	available
1538	18	6	136	\N	32.00	available
1539	18	6	137	\N	32.00	available
1540	18	6	138	\N	32.00	available
1541	18	6	139	\N	32.00	available
1542	18	6	140	\N	32.00	available
1543	18	6	141	\N	32.00	available
1544	18	6	142	\N	32.00	available
1545	18	6	143	\N	32.00	available
1546	18	6	144	\N	32.00	available
1547	18	6	145	\N	32.00	available
1548	18	6	146	\N	32.00	available
1549	18	6	147	\N	32.00	available
1550	18	6	148	\N	32.00	available
1551	18	6	149	\N	32.00	available
1552	18	6	150	\N	32.00	available
1553	18	6	151	\N	32.00	available
1554	18	6	152	\N	32.00	available
1555	18	6	153	\N	32.00	available
1556	18	6	154	\N	32.00	available
1557	18	6	155	\N	32.00	available
1558	18	6	156	\N	32.00	available
1559	18	6	157	\N	32.00	available
1560	18	6	158	\N	32.00	available
1561	18	6	159	\N	32.00	available
1562	18	6	160	\N	32.00	available
1563	19	7	161	\N	22.50	available
1564	19	7	162	\N	22.50	available
1565	19	7	163	\N	22.50	available
1566	19	7	164	\N	22.50	available
1567	19	7	165	\N	22.50	available
1774	21	9	\N	\N	24.00	available
1568	19	7	166	\N	22.50	available
1569	19	7	167	\N	22.50	available
1570	19	7	168	\N	22.50	available
1571	19	7	169	\N	22.50	available
1572	19	7	170	\N	22.50	available
1573	19	7	171	\N	22.50	available
1574	19	7	172	\N	22.50	available
1575	19	7	173	\N	22.50	available
1576	19	7	174	\N	22.50	available
1577	19	7	175	\N	22.50	available
1578	19	7	176	\N	22.50	available
1579	19	7	177	\N	22.50	available
1580	19	7	178	\N	22.50	available
1581	19	7	179	\N	22.50	available
1582	19	7	180	\N	22.50	available
1583	19	7	181	\N	22.50	available
1584	19	7	182	\N	22.50	available
1585	19	7	183	\N	22.50	available
1586	19	7	184	\N	22.50	available
1587	19	7	185	\N	22.50	available
1588	19	7	186	\N	22.50	available
1589	19	7	187	\N	22.50	available
1590	19	7	188	\N	22.50	available
1591	19	7	189	\N	22.50	available
1592	19	7	190	\N	22.50	available
1593	19	7	191	\N	22.50	available
1594	19	7	192	\N	22.50	available
1595	19	7	193	\N	22.50	available
1596	19	7	194	\N	22.50	available
1597	19	7	195	\N	22.50	available
1598	19	7	196	\N	22.50	available
1599	19	7	197	\N	22.50	available
1600	19	7	198	\N	22.50	available
1601	19	7	199	\N	22.50	available
1602	19	7	200	\N	22.50	available
1603	19	7	201	\N	22.50	available
1604	19	7	202	\N	22.50	available
1605	19	7	203	\N	22.50	available
1606	19	7	204	\N	22.50	available
1607	19	7	205	\N	22.50	available
1608	19	7	206	\N	22.50	available
1609	19	7	207	\N	22.50	available
1610	19	7	208	\N	22.50	available
1611	19	7	209	\N	22.50	available
1612	19	7	210	\N	22.50	available
1613	19	7	211	\N	22.50	available
1614	19	7	212	\N	22.50	available
1615	19	7	213	\N	22.50	available
1616	19	7	214	\N	22.50	available
1836	21	9	\N	\N	24.00	available
1617	19	7	215	\N	22.50	available
1618	19	7	216	\N	22.50	available
1619	19	7	217	\N	22.50	available
1620	19	7	218	\N	22.50	available
1621	19	7	219	\N	22.50	available
1622	19	7	220	\N	22.50	available
1623	19	7	221	\N	22.50	available
1624	19	7	222	\N	22.50	available
1625	19	7	223	\N	22.50	available
1626	19	7	224	\N	22.50	available
1627	19	7	225	\N	22.50	available
1628	19	7	226	\N	22.50	available
1629	19	7	227	\N	22.50	available
1630	19	7	228	\N	22.50	available
1631	19	7	229	\N	22.50	available
1632	19	7	230	\N	22.50	available
1633	19	7	231	\N	22.50	available
1634	19	7	232	\N	22.50	available
1635	19	7	233	\N	22.50	available
1636	19	7	234	\N	22.50	available
1637	19	7	235	\N	22.50	available
1638	19	7	236	\N	22.50	available
1639	19	7	237	\N	22.50	available
1640	19	7	238	\N	22.50	available
1641	19	7	239	\N	22.50	available
1642	19	7	240	\N	22.50	available
1643	19	7	241	\N	22.50	available
1644	19	7	242	\N	22.50	available
1645	19	7	243	\N	22.50	available
1646	19	7	244	\N	22.50	available
1647	19	7	245	\N	22.50	available
1648	19	7	246	\N	22.50	available
1649	19	7	247	\N	22.50	available
1650	19	7	248	\N	22.50	available
1651	19	7	249	\N	22.50	available
1652	19	7	250	\N	22.50	available
1653	19	7	251	\N	22.50	available
1654	19	7	252	\N	22.50	available
1655	19	7	253	\N	22.50	available
1656	19	7	254	\N	22.50	available
1657	19	7	255	\N	22.50	available
1658	19	7	256	\N	22.50	available
1659	19	7	257	\N	22.50	available
1660	19	7	258	\N	22.50	available
1661	19	7	259	\N	22.50	available
1662	19	7	260	\N	22.50	available
1663	19	7	261	\N	22.50	available
1664	19	7	262	\N	22.50	available
1665	19	7	263	\N	22.50	available
1666	19	7	264	\N	22.50	available
1667	19	7	265	\N	22.50	available
1668	19	7	266	\N	22.50	available
1669	19	7	267	\N	22.50	available
1670	19	7	268	\N	22.50	available
1671	19	7	269	\N	22.50	available
1672	19	7	270	\N	22.50	available
1673	19	7	271	\N	22.50	available
1674	19	7	272	\N	22.50	available
1675	19	7	273	\N	22.50	available
1676	19	7	274	\N	22.50	available
1677	19	7	275	\N	22.50	available
1678	19	7	276	\N	22.50	available
1679	19	7	277	\N	22.50	available
1680	19	7	278	\N	22.50	available
1681	19	7	279	\N	22.50	available
1682	19	7	280	\N	22.50	available
1683	20	8	281	\N	35.00	available
1684	20	8	282	\N	35.00	available
1685	20	8	283	\N	35.00	available
1686	20	8	284	\N	35.00	available
1687	20	8	285	\N	35.00	available
1688	20	8	286	\N	35.00	available
1689	20	8	287	\N	35.00	available
1690	20	8	288	\N	35.00	available
1691	20	8	289	\N	35.00	available
1692	20	8	290	\N	35.00	available
1693	20	8	291	\N	35.00	available
1694	20	8	292	\N	35.00	available
1695	20	8	293	\N	35.00	available
1696	20	8	294	\N	35.00	available
1697	20	8	295	\N	35.00	available
1698	20	8	296	\N	35.00	available
1699	20	8	297	\N	35.00	available
1700	20	8	298	\N	35.00	available
1701	20	8	299	\N	35.00	available
1702	20	8	300	\N	35.00	available
1703	20	8	301	\N	35.00	available
1704	20	8	302	\N	35.00	available
1705	20	8	303	\N	35.00	available
1706	20	8	304	\N	35.00	available
1707	20	8	305	\N	35.00	available
1708	20	8	306	\N	35.00	available
1709	20	8	307	\N	35.00	available
1710	20	8	308	\N	35.00	available
1711	20	8	309	\N	35.00	available
1712	20	8	310	\N	35.00	available
1713	20	8	311	\N	35.00	available
1714	20	8	312	\N	35.00	available
1715	20	8	313	\N	35.00	available
1716	20	8	314	\N	35.00	available
1717	20	8	315	\N	35.00	available
1718	20	8	316	\N	35.00	available
1719	20	8	317	\N	35.00	available
1720	20	8	318	\N	35.00	available
1721	20	8	319	\N	35.00	available
1722	20	8	320	\N	35.00	available
1723	20	8	321	\N	35.00	available
1724	20	8	322	\N	35.00	available
1725	20	8	323	\N	35.00	available
1726	20	8	324	\N	35.00	available
1727	20	8	325	\N	35.00	available
1728	20	8	326	\N	35.00	available
1729	20	8	327	\N	35.00	available
1730	20	8	328	\N	35.00	available
1731	20	8	329	\N	35.00	available
1732	20	8	330	\N	35.00	available
1733	20	8	331	\N	35.00	available
1734	20	8	332	\N	35.00	available
1735	20	8	333	\N	35.00	available
1736	20	8	334	\N	35.00	available
1737	20	8	335	\N	35.00	available
1738	20	8	336	\N	35.00	available
1739	20	8	337	\N	35.00	available
1740	20	8	338	\N	35.00	available
1741	20	8	339	\N	35.00	available
1742	20	8	340	\N	35.00	available
1743	21	9	\N	\N	24.00	available
1744	21	9	\N	\N	24.00	available
1745	21	9	\N	\N	24.00	available
1746	21	9	\N	\N	24.00	available
1747	21	9	\N	\N	24.00	available
1748	21	9	\N	\N	24.00	available
1749	21	9	\N	\N	24.00	available
1750	21	9	\N	\N	24.00	available
1751	21	9	\N	\N	24.00	available
1752	21	9	\N	\N	24.00	available
1753	21	9	\N	\N	24.00	available
1754	21	9	\N	\N	24.00	available
1755	21	9	\N	\N	24.00	available
1756	21	9	\N	\N	24.00	available
1757	21	9	\N	\N	24.00	available
1758	21	9	\N	\N	24.00	available
1759	21	9	\N	\N	24.00	available
1760	21	9	\N	\N	24.00	available
1761	21	9	\N	\N	24.00	available
1762	21	9	\N	\N	24.00	available
1763	21	9	\N	\N	24.00	available
1764	21	9	\N	\N	24.00	available
1765	21	9	\N	\N	24.00	available
1766	21	9	\N	\N	24.00	available
1767	21	9	\N	\N	24.00	available
1768	21	9	\N	\N	24.00	available
1769	21	9	\N	\N	24.00	available
1770	21	9	\N	\N	24.00	available
1771	21	9	\N	\N	24.00	available
1772	21	9	\N	\N	24.00	available
1775	21	9	\N	\N	24.00	available
1776	21	9	\N	\N	24.00	available
1777	21	9	\N	\N	24.00	available
1778	21	9	\N	\N	24.00	available
1779	21	9	\N	\N	24.00	available
1780	21	9	\N	\N	24.00	available
1781	21	9	\N	\N	24.00	available
1782	21	9	\N	\N	24.00	available
1783	21	9	\N	\N	24.00	available
1784	21	9	\N	\N	24.00	available
1785	21	9	\N	\N	24.00	available
1786	21	9	\N	\N	24.00	available
1787	21	9	\N	\N	24.00	available
1788	21	9	\N	\N	24.00	available
1789	21	9	\N	\N	24.00	available
1790	21	9	\N	\N	24.00	available
1791	21	9	\N	\N	24.00	available
1792	21	9	\N	\N	24.00	available
1793	21	9	\N	\N	24.00	available
1794	21	9	\N	\N	24.00	available
1795	21	9	\N	\N	24.00	available
1796	21	9	\N	\N	24.00	available
1797	21	9	\N	\N	24.00	available
1798	21	9	\N	\N	24.00	available
1799	21	9	\N	\N	24.00	available
1800	21	9	\N	\N	24.00	available
1801	21	9	\N	\N	24.00	available
1802	21	9	\N	\N	24.00	available
1803	21	9	\N	\N	24.00	available
1804	21	9	\N	\N	24.00	available
1805	21	9	\N	\N	24.00	available
1806	21	9	\N	\N	24.00	available
1807	21	9	\N	\N	24.00	available
1808	21	9	\N	\N	24.00	available
1809	21	9	\N	\N	24.00	available
1810	21	9	\N	\N	24.00	available
1811	21	9	\N	\N	24.00	available
1812	21	9	\N	\N	24.00	available
1813	21	9	\N	\N	24.00	available
1814	21	9	\N	\N	24.00	available
1815	21	9	\N	\N	24.00	available
1816	21	9	\N	\N	24.00	available
1817	21	9	\N	\N	24.00	available
1818	21	9	\N	\N	24.00	available
1819	21	9	\N	\N	24.00	available
1820	21	9	\N	\N	24.00	available
1821	21	9	\N	\N	24.00	available
1822	21	9	\N	\N	24.00	available
1823	21	9	\N	\N	24.00	available
1824	21	9	\N	\N	24.00	available
1825	21	9	\N	\N	24.00	available
1826	21	9	\N	\N	24.00	available
1827	21	9	\N	\N	24.00	available
1828	21	9	\N	\N	24.00	available
1829	21	9	\N	\N	24.00	available
1830	21	9	\N	\N	24.00	available
1831	21	9	\N	\N	24.00	available
1832	21	9	\N	\N	24.00	available
1833	21	9	\N	\N	24.00	available
1834	21	9	\N	\N	24.00	available
1835	21	9	\N	\N	24.00	available
1837	21	9	\N	\N	24.00	available
1838	21	9	\N	\N	24.00	available
1839	21	9	\N	\N	24.00	available
1840	21	9	\N	\N	24.00	available
1841	21	9	\N	\N	24.00	available
1842	21	9	\N	\N	24.00	available
1843	21	9	\N	\N	24.00	available
1844	21	9	\N	\N	24.00	available
1845	21	9	\N	\N	24.00	available
1846	21	9	\N	\N	24.00	available
1847	21	9	\N	\N	24.00	available
1848	21	9	\N	\N	24.00	available
1849	21	9	\N	\N	24.00	available
1850	21	9	\N	\N	24.00	available
1851	21	9	\N	\N	24.00	available
1852	21	9	\N	\N	24.00	available
1853	21	9	\N	\N	24.00	available
1854	21	9	\N	\N	24.00	available
1855	21	9	\N	\N	24.00	available
1856	21	9	\N	\N	24.00	available
1857	21	9	\N	\N	24.00	available
1858	21	9	\N	\N	24.00	available
1859	21	9	\N	\N	24.00	available
1860	21	9	\N	\N	24.00	available
1861	21	9	\N	\N	24.00	available
1862	21	9	\N	\N	24.00	available
1863	21	9	\N	\N	24.00	available
1864	21	9	\N	\N	24.00	available
1865	21	9	\N	\N	24.00	available
1866	21	9	\N	\N	24.00	available
1867	21	9	\N	\N	24.00	available
1868	21	9	\N	\N	24.00	available
1869	21	9	\N	\N	24.00	available
1870	21	9	\N	\N	24.00	available
1871	21	9	\N	\N	24.00	available
1872	21	9	\N	\N	24.00	available
1873	21	9	\N	\N	24.00	available
1874	21	9	\N	\N	24.00	available
1875	21	9	\N	\N	24.00	available
1876	21	9	\N	\N	24.00	available
1877	21	9	\N	\N	24.00	available
1878	21	9	\N	\N	24.00	available
1879	21	9	\N	\N	24.00	available
1880	21	9	\N	\N	24.00	available
1881	21	9	\N	\N	24.00	available
1882	21	9	\N	\N	24.00	available
1883	21	9	\N	\N	24.00	available
1884	21	9	\N	\N	24.00	available
1885	21	9	\N	\N	24.00	available
1886	21	9	\N	\N	24.00	available
1887	21	9	\N	\N	24.00	available
1888	21	9	\N	\N	24.00	available
1889	21	9	\N	\N	24.00	available
1890	21	9	\N	\N	24.00	available
1891	21	9	\N	\N	24.00	available
1892	21	9	\N	\N	24.00	available
1893	21	9	\N	\N	24.00	available
1894	21	9	\N	\N	24.00	available
1895	21	9	\N	\N	24.00	available
1896	21	9	\N	\N	24.00	available
1897	21	9	\N	\N	24.00	available
1898	21	9	\N	\N	24.00	available
1899	21	9	\N	\N	24.00	available
1900	21	9	\N	\N	24.00	available
1901	21	9	\N	\N	24.00	available
1902	21	9	\N	\N	24.00	available
1903	21	9	\N	\N	24.00	available
1904	21	9	\N	\N	24.00	available
1905	21	9	\N	\N	24.00	available
1906	21	9	\N	\N	24.00	available
1907	21	9	\N	\N	24.00	available
1908	21	9	\N	\N	24.00	available
1909	21	9	\N	\N	24.00	available
1910	21	9	\N	\N	24.00	available
1911	21	9	\N	\N	24.00	available
1912	21	9	\N	\N	24.00	available
1913	21	9	\N	\N	24.00	available
1914	21	9	\N	\N	24.00	available
1915	21	9	\N	\N	24.00	available
1916	21	9	\N	\N	24.00	available
1917	21	9	\N	\N	24.00	available
1918	21	9	\N	\N	24.00	available
1919	21	9	\N	\N	24.00	available
1920	21	9	\N	\N	24.00	available
1921	21	9	\N	\N	24.00	available
1922	21	9	\N	\N	24.00	available
1923	25	10	341	\N	39.50	available
1925	25	10	343	\N	39.50	available
1926	25	10	344	\N	39.50	available
1927	25	10	345	\N	39.50	available
1928	25	10	346	\N	39.50	available
1929	25	10	347	\N	39.50	available
1930	25	10	348	\N	39.50	available
1931	25	10	349	\N	39.50	available
1932	25	10	350	\N	39.50	available
1933	25	10	351	\N	39.50	available
1934	25	10	352	\N	39.50	available
1935	25	10	353	\N	39.50	available
1936	25	10	354	\N	39.50	available
1937	25	10	355	\N	39.50	available
1938	25	10	356	\N	39.50	available
1939	25	10	357	\N	39.50	available
1940	25	10	358	\N	39.50	available
1941	25	10	359	\N	39.50	available
1942	25	10	360	\N	39.50	available
1943	25	10	361	\N	39.50	available
1944	25	10	362	\N	39.50	available
1945	25	10	363	\N	39.50	available
1946	25	10	364	\N	39.50	available
1947	25	10	365	\N	39.50	available
1948	25	10	366	\N	39.50	available
1949	25	10	367	\N	39.50	available
1950	25	10	368	\N	39.50	available
1951	25	10	369	\N	39.50	available
1952	25	10	370	\N	39.50	available
1953	25	10	371	\N	39.50	available
1954	25	10	372	\N	39.50	available
1955	25	10	373	\N	39.50	available
1956	25	10	374	\N	39.50	available
1957	25	10	375	\N	39.50	available
1958	25	10	376	\N	39.50	available
1959	25	10	377	\N	39.50	available
1960	25	10	378	\N	39.50	available
1961	25	10	379	\N	39.50	available
1962	25	10	380	\N	39.50	available
1963	25	10	381	\N	39.50	available
1964	25	10	382	\N	39.50	available
1965	25	10	383	\N	39.50	available
1966	25	10	384	\N	39.50	available
1967	25	10	385	\N	39.50	available
1968	25	10	386	\N	39.50	available
1969	25	10	387	\N	39.50	available
1970	25	10	388	\N	39.50	available
1971	25	10	389	\N	39.50	available
1972	25	10	390	\N	39.50	available
1973	25	10	391	\N	39.50	available
1974	25	10	392	\N	39.50	available
1975	25	10	393	\N	39.50	available
1976	25	10	394	\N	39.50	available
1977	25	10	395	\N	39.50	available
1978	25	10	396	\N	39.50	available
1979	25	10	397	\N	39.50	available
1980	25	10	398	\N	39.50	available
1981	25	10	399	\N	39.50	available
1982	25	10	400	\N	39.50	available
1983	25	10	401	\N	39.50	available
1984	25	10	402	\N	39.50	available
1985	25	10	403	\N	39.50	available
1986	25	10	404	\N	39.50	available
1987	25	10	405	\N	39.50	available
1988	25	10	406	\N	39.50	available
1989	25	10	407	\N	39.50	available
1990	25	10	408	\N	39.50	available
1991	25	10	409	\N	39.50	available
1992	25	10	410	\N	39.50	available
1993	25	10	411	\N	39.50	available
1994	25	10	412	\N	39.50	available
1995	25	10	413	\N	39.50	available
1996	25	10	414	\N	39.50	available
1997	25	10	415	\N	39.50	available
1998	25	10	416	\N	39.50	available
1999	25	10	417	\N	39.50	available
2000	25	10	418	\N	39.50	available
2001	25	10	419	\N	39.50	available
2002	25	10	420	\N	39.50	available
2003	27	11	421	\N	11.50	available
2004	27	11	422	\N	11.50	available
2005	27	11	423	\N	11.50	available
2006	27	11	424	\N	11.50	available
2007	27	11	425	\N	11.50	available
2008	27	11	426	\N	11.50	available
2009	27	11	427	\N	11.50	available
2010	27	11	428	\N	11.50	available
2011	27	11	429	\N	11.50	available
2012	27	11	430	\N	11.50	available
2013	27	11	431	\N	11.50	available
2014	27	11	432	\N	11.50	available
2015	27	11	433	\N	11.50	available
2016	27	11	434	\N	11.50	available
2017	27	11	435	\N	11.50	available
2018	27	11	436	\N	11.50	available
2019	27	11	437	\N	11.50	available
2020	27	11	438	\N	11.50	available
2021	27	11	439	\N	11.50	available
2022	27	11	440	\N	11.50	available
2023	27	11	441	\N	11.50	available
2024	27	11	442	\N	11.50	available
2025	27	11	443	\N	11.50	available
2026	27	11	444	\N	11.50	available
2027	27	11	445	\N	11.50	available
2028	27	11	446	\N	11.50	available
2029	27	11	447	\N	11.50	available
2030	27	11	448	\N	11.50	available
2031	27	11	449	\N	11.50	available
2032	27	11	450	\N	11.50	available
2033	27	11	451	\N	11.50	available
2034	27	11	452	\N	11.50	available
2035	27	11	453	\N	11.50	available
2036	27	11	454	\N	11.50	available
2037	27	11	455	\N	11.50	available
2038	27	11	456	\N	11.50	available
2039	27	11	457	\N	11.50	available
2040	27	11	458	\N	11.50	available
2041	27	11	459	\N	11.50	available
2042	27	11	460	\N	11.50	available
2043	27	11	461	\N	11.50	available
2044	27	11	462	\N	11.50	available
2045	27	11	463	\N	11.50	available
2046	27	11	464	\N	11.50	available
2047	27	11	465	\N	11.50	available
2048	27	11	466	\N	11.50	available
2049	27	11	467	\N	11.50	available
2050	27	11	468	\N	11.50	available
2051	27	11	469	\N	11.50	available
2052	27	11	470	\N	11.50	available
2053	27	11	471	\N	11.50	available
2054	27	11	472	\N	11.50	available
2055	27	11	473	\N	11.50	available
2056	27	11	474	\N	11.50	available
2057	27	11	475	\N	11.50	available
2058	27	11	476	\N	11.50	available
2059	27	11	477	\N	11.50	available
2060	27	11	478	\N	11.50	available
2061	27	11	479	\N	11.50	available
2062	27	11	480	\N	11.50	available
2063	27	11	481	\N	11.50	available
2064	27	11	482	\N	11.50	available
2065	27	11	483	\N	11.50	available
2066	27	11	484	\N	11.50	available
2067	28	11	421	\N	14.00	available
2068	28	11	422	\N	14.00	available
2069	28	11	423	\N	14.00	available
2070	28	11	424	\N	14.00	available
2071	28	11	425	\N	14.00	available
2072	28	11	426	\N	14.00	available
2073	28	11	427	\N	14.00	available
2074	28	11	428	\N	14.00	available
2075	28	11	429	\N	14.00	available
2076	28	11	430	\N	14.00	available
2077	28	11	431	\N	14.00	available
2078	28	11	432	\N	14.00	available
2079	28	11	433	\N	14.00	available
2080	28	11	434	\N	14.00	available
2081	28	11	435	\N	14.00	available
2082	28	11	436	\N	14.00	available
2083	28	11	437	\N	14.00	available
2084	28	11	438	\N	14.00	available
2085	28	11	439	\N	14.00	available
2086	28	11	440	\N	14.00	available
2087	28	11	441	\N	14.00	available
2088	28	11	442	\N	14.00	available
2089	28	11	443	\N	14.00	available
2090	28	11	444	\N	14.00	available
2091	28	11	445	\N	14.00	available
2092	28	11	446	\N	14.00	available
2093	28	11	447	\N	14.00	available
2094	28	11	448	\N	14.00	available
2095	28	11	449	\N	14.00	available
2096	28	11	450	\N	14.00	available
2097	28	11	451	\N	14.00	available
2098	28	11	452	\N	14.00	available
2099	28	11	453	\N	14.00	available
2100	28	11	454	\N	14.00	available
2101	28	11	455	\N	14.00	available
2102	28	11	456	\N	14.00	available
2103	28	11	457	\N	14.00	available
2104	28	11	458	\N	14.00	available
2105	28	11	459	\N	14.00	available
2106	28	11	460	\N	14.00	available
2107	28	11	461	\N	14.00	available
2108	28	11	462	\N	14.00	available
2109	28	11	463	\N	14.00	available
2110	28	11	464	\N	14.00	available
2111	28	11	465	\N	14.00	available
2112	28	11	466	\N	14.00	available
2113	28	11	467	\N	14.00	available
2114	28	11	468	\N	14.00	available
2115	28	11	469	\N	14.00	available
2116	28	11	470	\N	14.00	available
2117	28	11	471	\N	14.00	available
2118	28	11	472	\N	14.00	available
2119	28	11	473	\N	14.00	available
2120	28	11	474	\N	14.00	available
2121	28	11	475	\N	14.00	available
2122	28	11	476	\N	14.00	available
2123	28	11	477	\N	14.00	available
2124	28	11	478	\N	14.00	available
2125	28	11	479	\N	14.00	available
2126	28	11	480	\N	14.00	available
2127	28	11	481	\N	14.00	available
2128	28	11	482	\N	14.00	available
2129	28	11	483	\N	14.00	available
2130	28	11	484	\N	14.00	available
2131	29	11	421	\N	14.00	available
2132	29	11	422	\N	14.00	available
2133	29	11	423	\N	14.00	available
2134	29	11	424	\N	14.00	available
2135	29	11	425	\N	14.00	available
2136	29	11	426	\N	14.00	available
2137	29	11	427	\N	14.00	available
2138	29	11	428	\N	14.00	available
2139	29	11	429	\N	14.00	available
2140	29	11	430	\N	14.00	available
2141	29	11	431	\N	14.00	available
2142	29	11	432	\N	14.00	available
2143	29	11	433	\N	14.00	available
2144	29	11	434	\N	14.00	available
2145	29	11	435	\N	14.00	available
2146	29	11	436	\N	14.00	available
2147	29	11	437	\N	14.00	available
2148	29	11	438	\N	14.00	available
2149	29	11	439	\N	14.00	available
2150	29	11	440	\N	14.00	available
2151	29	11	441	\N	14.00	available
2152	29	11	442	\N	14.00	available
2153	29	11	443	\N	14.00	available
2154	29	11	444	\N	14.00	available
2155	29	11	445	\N	14.00	available
2156	29	11	446	\N	14.00	available
2157	29	11	447	\N	14.00	available
2158	29	11	448	\N	14.00	available
2159	29	11	449	\N	14.00	available
2160	29	11	450	\N	14.00	available
2161	29	11	451	\N	14.00	available
2162	29	11	452	\N	14.00	available
2163	29	11	453	\N	14.00	available
2164	29	11	454	\N	14.00	available
2165	29	11	455	\N	14.00	available
2166	29	11	456	\N	14.00	available
2167	29	11	457	\N	14.00	available
2168	29	11	458	\N	14.00	available
2169	29	11	459	\N	14.00	available
2170	29	11	460	\N	14.00	available
2171	29	11	461	\N	14.00	available
2172	29	11	462	\N	14.00	available
2173	29	11	463	\N	14.00	available
2174	29	11	464	\N	14.00	available
2175	29	11	465	\N	14.00	available
2176	29	11	466	\N	14.00	available
2177	29	11	467	\N	14.00	available
2178	29	11	468	\N	14.00	available
2179	29	11	469	\N	14.00	available
2180	29	11	470	\N	14.00	available
2181	29	11	471	\N	14.00	available
2182	29	11	472	\N	14.00	available
2183	29	11	473	\N	14.00	available
2184	29	11	474	\N	14.00	available
2185	29	11	475	\N	14.00	available
2186	29	11	476	\N	14.00	available
2187	29	11	477	\N	14.00	available
2188	29	11	478	\N	14.00	available
2189	29	11	479	\N	14.00	available
2190	29	11	480	\N	14.00	available
2191	29	11	481	\N	14.00	available
2192	29	11	482	\N	14.00	available
2193	29	11	483	\N	14.00	available
2194	29	11	484	\N	14.00	available
2195	30	11	421	\N	11.50	available
2196	30	11	422	\N	11.50	available
2197	30	11	423	\N	11.50	available
2198	30	11	424	\N	11.50	available
2199	30	11	425	\N	11.50	available
2200	30	11	426	\N	11.50	available
2201	30	11	427	\N	11.50	available
2202	30	11	428	\N	11.50	available
2203	30	11	429	\N	11.50	available
2204	30	11	430	\N	11.50	available
2205	30	11	431	\N	11.50	available
2206	30	11	432	\N	11.50	available
2207	30	11	433	\N	11.50	available
2208	30	11	434	\N	11.50	available
2209	30	11	435	\N	11.50	available
2210	30	11	436	\N	11.50	available
2211	30	11	437	\N	11.50	available
2212	30	11	438	\N	11.50	available
2213	30	11	439	\N	11.50	available
2214	30	11	440	\N	11.50	available
2215	30	11	441	\N	11.50	available
2216	30	11	442	\N	11.50	available
2217	30	11	443	\N	11.50	available
2218	30	11	444	\N	11.50	available
2219	30	11	445	\N	11.50	available
2220	30	11	446	\N	11.50	available
2221	30	11	447	\N	11.50	available
2222	30	11	448	\N	11.50	available
2223	30	11	449	\N	11.50	available
2224	30	11	450	\N	11.50	available
2225	30	11	451	\N	11.50	available
2226	30	11	452	\N	11.50	available
2227	30	11	453	\N	11.50	available
2228	30	11	454	\N	11.50	available
2229	30	11	455	\N	11.50	available
2230	30	11	456	\N	11.50	available
2231	30	11	457	\N	11.50	available
2232	30	11	458	\N	11.50	available
2233	30	11	459	\N	11.50	available
2234	30	11	460	\N	11.50	available
2235	30	11	461	\N	11.50	available
2236	30	11	462	\N	11.50	available
2237	30	11	463	\N	11.50	available
2238	30	11	464	\N	11.50	available
2239	30	11	465	\N	11.50	available
2240	30	11	466	\N	11.50	available
2241	30	11	467	\N	11.50	available
2242	30	11	468	\N	11.50	available
2243	30	11	469	\N	11.50	available
2244	30	11	470	\N	11.50	available
2245	30	11	471	\N	11.50	available
2246	30	11	472	\N	11.50	available
2247	30	11	473	\N	11.50	available
2248	30	11	474	\N	11.50	available
2249	30	11	475	\N	11.50	available
2250	30	11	476	\N	11.50	available
2251	30	11	477	\N	11.50	available
2252	30	11	478	\N	11.50	available
2253	30	11	479	\N	11.50	available
2254	30	11	480	\N	11.50	available
2255	30	11	481	\N	11.50	available
2256	30	11	482	\N	11.50	available
2257	30	11	483	\N	11.50	available
2258	30	11	484	\N	11.50	available
2259	31	11	421	\N	14.00	available
2260	31	11	422	\N	14.00	available
2261	31	11	423	\N	14.00	available
2262	31	11	424	\N	14.00	available
2263	31	11	425	\N	14.00	available
2264	31	11	426	\N	14.00	available
2265	31	11	427	\N	14.00	available
2266	31	11	428	\N	14.00	available
2267	31	11	429	\N	14.00	available
2268	31	11	430	\N	14.00	available
2269	31	11	431	\N	14.00	available
2270	31	11	432	\N	14.00	available
2271	31	11	433	\N	14.00	available
2272	31	11	434	\N	14.00	available
2273	31	11	435	\N	14.00	available
2274	31	11	436	\N	14.00	available
2275	31	11	437	\N	14.00	available
2276	31	11	438	\N	14.00	available
2277	31	11	439	\N	14.00	available
2278	31	11	440	\N	14.00	available
2279	31	11	441	\N	14.00	available
2280	31	11	442	\N	14.00	available
2281	31	11	443	\N	14.00	available
2282	31	11	444	\N	14.00	available
2283	31	11	445	\N	14.00	available
2284	31	11	446	\N	14.00	available
2285	31	11	447	\N	14.00	available
2286	31	11	448	\N	14.00	available
2287	31	11	449	\N	14.00	available
2288	31	11	450	\N	14.00	available
2289	31	11	451	\N	14.00	available
2290	31	11	452	\N	14.00	available
2291	31	11	453	\N	14.00	available
2292	31	11	454	\N	14.00	available
2293	31	11	455	\N	14.00	available
2294	31	11	456	\N	14.00	available
2295	31	11	457	\N	14.00	available
2296	31	11	458	\N	14.00	available
2297	31	11	459	\N	14.00	available
2298	31	11	460	\N	14.00	available
2299	31	11	461	\N	14.00	available
2300	31	11	462	\N	14.00	available
2301	31	11	463	\N	14.00	available
2302	31	11	464	\N	14.00	available
2303	31	11	465	\N	14.00	available
2304	31	11	466	\N	14.00	available
2305	31	11	467	\N	14.00	available
2306	31	11	468	\N	14.00	available
2307	31	11	469	\N	14.00	available
2308	31	11	470	\N	14.00	available
2309	31	11	471	\N	14.00	available
2310	31	11	472	\N	14.00	available
2311	31	11	473	\N	14.00	available
2312	31	11	474	\N	14.00	available
2313	31	11	475	\N	14.00	available
2314	31	11	476	\N	14.00	available
2315	31	11	477	\N	14.00	available
2316	31	11	478	\N	14.00	available
2317	31	11	479	\N	14.00	available
2318	31	11	480	\N	14.00	available
2319	31	11	481	\N	14.00	available
2320	31	11	482	\N	14.00	available
2321	31	11	483	\N	14.00	available
2322	31	11	484	\N	14.00	available
2323	32	11	421	\N	14.00	available
2324	32	11	422	\N	14.00	available
2325	32	11	423	\N	14.00	available
2326	32	11	424	\N	14.00	available
2327	32	11	425	\N	14.00	available
2328	32	11	426	\N	14.00	available
2329	32	11	427	\N	14.00	available
2330	32	11	428	\N	14.00	available
2331	32	11	429	\N	14.00	available
2332	32	11	430	\N	14.00	available
2333	32	11	431	\N	14.00	available
2334	32	11	432	\N	14.00	available
2335	32	11	433	\N	14.00	available
2336	32	11	434	\N	14.00	available
2337	32	11	435	\N	14.00	available
2338	32	11	436	\N	14.00	available
2339	32	11	437	\N	14.00	available
2340	32	11	438	\N	14.00	available
2341	32	11	439	\N	14.00	available
2342	32	11	440	\N	14.00	available
2343	32	11	441	\N	14.00	available
2344	32	11	442	\N	14.00	available
2345	32	11	443	\N	14.00	available
2346	32	11	444	\N	14.00	available
2347	32	11	445	\N	14.00	available
2348	32	11	446	\N	14.00	available
2349	32	11	447	\N	14.00	available
2350	32	11	448	\N	14.00	available
2351	32	11	449	\N	14.00	available
2352	32	11	450	\N	14.00	available
2353	32	11	451	\N	14.00	available
2354	32	11	452	\N	14.00	available
2355	32	11	453	\N	14.00	available
2356	32	11	454	\N	14.00	available
2357	32	11	455	\N	14.00	available
2358	32	11	456	\N	14.00	available
2359	32	11	457	\N	14.00	available
2360	32	11	458	\N	14.00	available
2361	32	11	459	\N	14.00	available
2362	32	11	460	\N	14.00	available
2363	32	11	461	\N	14.00	available
2364	32	11	462	\N	14.00	available
2365	32	11	463	\N	14.00	available
2366	32	11	464	\N	14.00	available
2367	32	11	465	\N	14.00	available
2368	32	11	466	\N	14.00	available
2369	32	11	467	\N	14.00	available
2370	32	11	468	\N	14.00	available
2371	32	11	469	\N	14.00	available
2372	32	11	470	\N	14.00	available
2373	32	11	471	\N	14.00	available
2374	32	11	472	\N	14.00	available
2375	32	11	473	\N	14.00	available
2376	32	11	474	\N	14.00	available
2377	32	11	475	\N	14.00	available
2378	32	11	476	\N	14.00	available
2379	32	11	477	\N	14.00	available
2380	32	11	478	\N	14.00	available
2381	32	11	479	\N	14.00	available
2382	32	11	480	\N	14.00	available
2383	32	11	481	\N	14.00	available
2384	32	11	482	\N	14.00	available
2385	32	11	483	\N	14.00	available
2386	32	11	484	\N	14.00	available
2387	33	11	421	\N	11.50	available
2388	33	11	422	\N	11.50	available
2389	33	11	423	\N	11.50	available
2390	33	11	424	\N	11.50	available
2391	33	11	425	\N	11.50	available
2392	33	11	426	\N	11.50	available
2393	33	11	427	\N	11.50	available
2394	33	11	428	\N	11.50	available
2395	33	11	429	\N	11.50	available
2396	33	11	430	\N	11.50	available
2397	33	11	431	\N	11.50	available
2398	33	11	432	\N	11.50	available
2399	33	11	433	\N	11.50	available
2400	33	11	434	\N	11.50	available
2401	33	11	435	\N	11.50	available
2402	33	11	436	\N	11.50	available
2403	33	11	437	\N	11.50	available
2404	33	11	438	\N	11.50	available
2405	33	11	439	\N	11.50	available
2406	33	11	440	\N	11.50	available
2407	33	11	441	\N	11.50	available
2408	33	11	442	\N	11.50	available
2409	33	11	443	\N	11.50	available
2410	33	11	444	\N	11.50	available
2411	33	11	445	\N	11.50	available
2412	33	11	446	\N	11.50	available
2413	33	11	447	\N	11.50	available
2414	33	11	448	\N	11.50	available
2415	33	11	449	\N	11.50	available
2416	33	11	450	\N	11.50	available
2417	33	11	451	\N	11.50	available
2418	33	11	452	\N	11.50	available
2419	33	11	453	\N	11.50	available
2420	33	11	454	\N	11.50	available
2421	33	11	455	\N	11.50	available
2422	33	11	456	\N	11.50	available
2423	33	11	457	\N	11.50	available
2424	33	11	458	\N	11.50	available
2425	33	11	459	\N	11.50	available
2426	33	11	460	\N	11.50	available
2427	33	11	461	\N	11.50	available
2428	33	11	462	\N	11.50	available
2429	33	11	463	\N	11.50	available
2430	33	11	464	\N	11.50	available
2431	33	11	465	\N	11.50	available
2432	33	11	466	\N	11.50	available
2433	33	11	467	\N	11.50	available
2434	33	11	468	\N	11.50	available
2435	33	11	469	\N	11.50	available
2436	33	11	470	\N	11.50	available
2437	33	11	471	\N	11.50	available
2438	33	11	472	\N	11.50	available
2439	33	11	473	\N	11.50	available
2440	33	11	474	\N	11.50	available
2441	33	11	475	\N	11.50	available
2442	33	11	476	\N	11.50	available
2443	33	11	477	\N	11.50	available
2444	33	11	478	\N	11.50	available
2445	33	11	479	\N	11.50	available
2446	33	11	480	\N	11.50	available
2447	33	11	481	\N	11.50	available
2448	33	11	482	\N	11.50	available
2449	33	11	483	\N	11.50	available
2450	33	11	484	\N	11.50	available
2451	34	11	421	\N	14.00	available
2452	34	11	422	\N	14.00	available
2453	34	11	423	\N	14.00	available
2454	34	11	424	\N	14.00	available
2455	34	11	425	\N	14.00	available
2456	34	11	426	\N	14.00	available
2457	34	11	427	\N	14.00	available
2458	34	11	428	\N	14.00	available
2459	34	11	429	\N	14.00	available
2460	34	11	430	\N	14.00	available
2461	34	11	431	\N	14.00	available
2462	34	11	432	\N	14.00	available
2463	34	11	433	\N	14.00	available
2464	34	11	434	\N	14.00	available
2465	34	11	435	\N	14.00	available
2466	34	11	436	\N	14.00	available
2467	34	11	437	\N	14.00	available
2468	34	11	438	\N	14.00	available
2469	34	11	439	\N	14.00	available
2470	34	11	440	\N	14.00	available
2471	34	11	441	\N	14.00	available
2472	34	11	442	\N	14.00	available
2473	34	11	443	\N	14.00	available
2474	34	11	444	\N	14.00	available
2475	34	11	445	\N	14.00	available
2476	34	11	446	\N	14.00	available
2477	34	11	447	\N	14.00	available
2478	34	11	448	\N	14.00	available
2479	34	11	449	\N	14.00	available
2480	34	11	450	\N	14.00	available
2481	34	11	451	\N	14.00	available
2482	34	11	452	\N	14.00	available
2483	34	11	453	\N	14.00	available
2484	34	11	454	\N	14.00	available
2485	34	11	455	\N	14.00	available
2486	34	11	456	\N	14.00	available
2487	34	11	457	\N	14.00	available
2488	34	11	458	\N	14.00	available
2489	34	11	459	\N	14.00	available
2490	34	11	460	\N	14.00	available
2491	34	11	461	\N	14.00	available
2492	34	11	462	\N	14.00	available
2493	34	11	463	\N	14.00	available
2494	34	11	464	\N	14.00	available
2495	34	11	465	\N	14.00	available
2496	34	11	466	\N	14.00	available
2497	34	11	467	\N	14.00	available
2498	34	11	468	\N	14.00	available
2499	34	11	469	\N	14.00	available
2500	34	11	470	\N	14.00	available
2501	34	11	471	\N	14.00	available
2502	34	11	472	\N	14.00	available
2503	34	11	473	\N	14.00	available
2504	34	11	474	\N	14.00	available
2505	34	11	475	\N	14.00	available
2506	34	11	476	\N	14.00	available
2507	34	11	477	\N	14.00	available
2508	34	11	478	\N	14.00	available
2509	34	11	479	\N	14.00	available
2510	34	11	480	\N	14.00	available
2511	34	11	481	\N	14.00	available
2512	34	11	482	\N	14.00	available
2513	34	11	483	\N	14.00	available
2514	34	11	484	\N	14.00	available
2515	35	11	421	\N	14.00	available
2516	35	11	422	\N	14.00	available
2517	35	11	423	\N	14.00	available
2518	35	11	424	\N	14.00	available
2519	35	11	425	\N	14.00	available
2520	35	11	426	\N	14.00	available
2521	35	11	427	\N	14.00	available
2522	35	11	428	\N	14.00	available
2523	35	11	429	\N	14.00	available
2524	35	11	430	\N	14.00	available
2525	35	11	431	\N	14.00	available
2526	35	11	432	\N	14.00	available
2527	35	11	433	\N	14.00	available
2528	35	11	434	\N	14.00	available
2529	35	11	435	\N	14.00	available
2530	35	11	436	\N	14.00	available
2531	35	11	437	\N	14.00	available
2532	35	11	438	\N	14.00	available
2533	35	11	439	\N	14.00	available
2534	35	11	440	\N	14.00	available
2535	35	11	441	\N	14.00	available
2536	35	11	442	\N	14.00	available
2537	35	11	443	\N	14.00	available
2538	35	11	444	\N	14.00	available
2539	35	11	445	\N	14.00	available
2540	35	11	446	\N	14.00	available
2541	35	11	447	\N	14.00	available
2542	35	11	448	\N	14.00	available
2543	35	11	449	\N	14.00	available
2544	35	11	450	\N	14.00	available
2545	35	11	451	\N	14.00	available
2546	35	11	452	\N	14.00	available
2547	35	11	453	\N	14.00	available
2548	35	11	454	\N	14.00	available
2549	35	11	455	\N	14.00	available
2550	35	11	456	\N	14.00	available
2551	35	11	457	\N	14.00	available
2552	35	11	458	\N	14.00	available
2553	35	11	459	\N	14.00	available
2554	35	11	460	\N	14.00	available
2555	35	11	461	\N	14.00	available
2556	35	11	462	\N	14.00	available
2557	35	11	463	\N	14.00	available
2558	35	11	464	\N	14.00	available
2559	35	11	465	\N	14.00	available
2560	35	11	466	\N	14.00	available
2561	35	11	467	\N	14.00	available
2562	35	11	468	\N	14.00	available
2563	35	11	469	\N	14.00	available
2564	35	11	470	\N	14.00	available
2565	35	11	471	\N	14.00	available
2566	35	11	472	\N	14.00	available
2567	35	11	473	\N	14.00	available
2568	35	11	474	\N	14.00	available
2569	35	11	475	\N	14.00	available
2570	35	11	476	\N	14.00	available
2571	35	11	477	\N	14.00	available
2572	35	11	478	\N	14.00	available
2573	35	11	479	\N	14.00	available
2574	35	11	480	\N	14.00	available
2575	35	11	481	\N	14.00	available
2576	35	11	482	\N	14.00	available
2577	35	11	483	\N	14.00	available
2578	35	11	484	\N	14.00	available
2579	36	11	421	\N	11.50	available
2580	36	11	422	\N	11.50	available
2581	36	11	423	\N	11.50	available
2582	36	11	424	\N	11.50	available
2583	36	11	425	\N	11.50	available
2584	36	11	426	\N	11.50	available
2585	36	11	427	\N	11.50	available
2586	36	11	428	\N	11.50	available
2587	36	11	429	\N	11.50	available
2588	36	11	430	\N	11.50	available
2589	36	11	431	\N	11.50	available
2590	36	11	432	\N	11.50	available
2591	36	11	433	\N	11.50	available
2592	36	11	434	\N	11.50	available
2593	36	11	435	\N	11.50	available
2594	36	11	436	\N	11.50	available
2595	36	11	437	\N	11.50	available
2596	36	11	438	\N	11.50	available
2597	36	11	439	\N	11.50	available
2598	36	11	440	\N	11.50	available
2599	36	11	441	\N	11.50	available
2600	36	11	442	\N	11.50	available
2601	36	11	443	\N	11.50	available
2602	36	11	444	\N	11.50	available
2603	36	11	445	\N	11.50	available
2604	36	11	446	\N	11.50	available
2605	36	11	447	\N	11.50	available
2606	36	11	448	\N	11.50	available
2607	36	11	449	\N	11.50	available
2608	36	11	450	\N	11.50	available
2609	36	11	451	\N	11.50	available
2610	36	11	452	\N	11.50	available
2611	36	11	453	\N	11.50	available
2612	36	11	454	\N	11.50	available
2613	36	11	455	\N	11.50	available
2614	36	11	456	\N	11.50	available
2615	36	11	457	\N	11.50	available
2616	36	11	458	\N	11.50	available
2617	36	11	459	\N	11.50	available
2618	36	11	460	\N	11.50	available
2619	36	11	461	\N	11.50	available
2620	36	11	462	\N	11.50	available
2621	36	11	463	\N	11.50	available
2622	36	11	464	\N	11.50	available
2623	36	11	465	\N	11.50	available
2624	36	11	466	\N	11.50	available
2625	36	11	467	\N	11.50	available
2626	36	11	468	\N	11.50	available
2627	36	11	469	\N	11.50	available
2628	36	11	470	\N	11.50	available
2629	36	11	471	\N	11.50	available
2630	36	11	472	\N	11.50	available
2631	36	11	473	\N	11.50	available
2632	36	11	474	\N	11.50	available
2633	36	11	475	\N	11.50	available
2634	36	11	476	\N	11.50	available
2635	36	11	477	\N	11.50	available
2636	36	11	478	\N	11.50	available
2637	36	11	479	\N	11.50	available
2638	36	11	480	\N	11.50	available
2639	36	11	481	\N	11.50	available
2640	36	11	482	\N	11.50	available
2641	36	11	483	\N	11.50	available
2642	36	11	484	\N	11.50	available
2643	37	11	421	\N	14.00	available
2644	37	11	422	\N	14.00	available
2645	37	11	423	\N	14.00	available
2646	37	11	424	\N	14.00	available
2647	37	11	425	\N	14.00	available
2648	37	11	426	\N	14.00	available
2649	37	11	427	\N	14.00	available
2650	37	11	428	\N	14.00	available
2651	37	11	429	\N	14.00	available
2652	37	11	430	\N	14.00	available
2653	37	11	431	\N	14.00	available
2654	37	11	432	\N	14.00	available
2655	37	11	433	\N	14.00	available
2656	37	11	434	\N	14.00	available
2657	37	11	435	\N	14.00	available
2658	37	11	436	\N	14.00	available
2659	37	11	437	\N	14.00	available
2660	37	11	438	\N	14.00	available
2661	37	11	439	\N	14.00	available
2662	37	11	440	\N	14.00	available
2663	37	11	441	\N	14.00	available
2664	37	11	442	\N	14.00	available
2665	37	11	443	\N	14.00	available
2666	37	11	444	\N	14.00	available
2667	37	11	445	\N	14.00	available
2668	37	11	446	\N	14.00	available
2670	37	11	448	\N	14.00	available
2671	37	11	449	\N	14.00	available
2672	37	11	450	\N	14.00	available
2673	37	11	451	\N	14.00	available
2674	37	11	452	\N	14.00	available
2675	37	11	453	\N	14.00	available
2676	37	11	454	\N	14.00	available
2677	37	11	455	\N	14.00	available
2678	37	11	456	\N	14.00	available
2679	37	11	457	\N	14.00	available
2680	37	11	458	\N	14.00	available
2681	37	11	459	\N	14.00	available
2682	37	11	460	\N	14.00	available
2683	37	11	461	\N	14.00	available
2684	37	11	462	\N	14.00	available
2685	37	11	463	\N	14.00	available
2686	37	11	464	\N	14.00	available
2687	37	11	465	\N	14.00	available
2688	37	11	466	\N	14.00	available
2689	37	11	467	\N	14.00	available
2690	37	11	468	\N	14.00	available
2691	37	11	469	\N	14.00	available
2692	37	11	470	\N	14.00	available
2693	37	11	471	\N	14.00	available
2694	37	11	472	\N	14.00	available
2695	37	11	473	\N	14.00	available
2696	37	11	474	\N	14.00	available
2697	37	11	475	\N	14.00	available
2698	37	11	476	\N	14.00	available
2699	37	11	477	\N	14.00	available
2700	37	11	478	\N	14.00	available
2701	37	11	479	\N	14.00	available
2702	37	11	480	\N	14.00	available
2703	37	11	481	\N	14.00	available
2704	37	11	482	\N	14.00	available
2705	37	11	483	\N	14.00	available
2706	37	11	484	\N	14.00	available
2707	38	11	421	\N	14.00	available
2708	38	11	422	\N	14.00	available
2709	38	11	423	\N	14.00	available
2710	38	11	424	\N	14.00	available
2711	38	11	425	\N	14.00	available
2712	38	11	426	\N	14.00	available
2713	38	11	427	\N	14.00	available
2714	38	11	428	\N	14.00	available
2715	38	11	429	\N	14.00	available
2716	38	11	430	\N	14.00	available
2717	38	11	431	\N	14.00	available
2718	38	11	432	\N	14.00	available
2719	38	11	433	\N	14.00	available
2720	38	11	434	\N	14.00	available
2721	38	11	435	\N	14.00	available
2722	38	11	436	\N	14.00	available
2723	38	11	437	\N	14.00	available
2724	38	11	438	\N	14.00	available
2725	38	11	439	\N	14.00	available
2726	38	11	440	\N	14.00	available
2727	38	11	441	\N	14.00	available
2728	38	11	442	\N	14.00	available
2729	38	11	443	\N	14.00	available
2730	38	11	444	\N	14.00	available
2731	38	11	445	\N	14.00	available
2732	38	11	446	\N	14.00	available
2733	38	11	447	\N	14.00	available
2734	38	11	448	\N	14.00	available
2735	38	11	449	\N	14.00	available
2736	38	11	450	\N	14.00	available
2737	38	11	451	\N	14.00	available
2738	38	11	452	\N	14.00	available
2739	38	11	453	\N	14.00	available
2740	38	11	454	\N	14.00	available
2741	38	11	455	\N	14.00	available
2742	38	11	456	\N	14.00	available
2743	38	11	457	\N	14.00	available
2744	38	11	458	\N	14.00	available
2745	38	11	459	\N	14.00	available
2746	38	11	460	\N	14.00	available
2747	38	11	461	\N	14.00	available
2748	38	11	462	\N	14.00	available
2749	38	11	463	\N	14.00	available
2750	38	11	464	\N	14.00	available
2751	38	11	465	\N	14.00	available
2752	38	11	466	\N	14.00	available
2753	38	11	467	\N	14.00	available
2754	38	11	468	\N	14.00	available
2755	38	11	469	\N	14.00	available
2756	38	11	470	\N	14.00	available
2757	38	11	471	\N	14.00	available
2758	38	11	472	\N	14.00	available
2759	38	11	473	\N	14.00	available
2760	38	11	474	\N	14.00	available
2761	38	11	475	\N	14.00	available
2762	38	11	476	\N	14.00	available
2763	38	11	477	\N	14.00	available
2764	38	11	478	\N	14.00	available
2765	38	11	479	\N	14.00	available
2766	38	11	480	\N	14.00	available
2767	38	11	481	\N	14.00	available
2768	38	11	482	\N	14.00	available
2769	38	11	483	\N	14.00	available
2770	38	11	484	\N	14.00	available
2771	39	11	421	\N	11.50	available
2772	39	11	422	\N	11.50	available
2773	39	11	423	\N	11.50	available
2774	39	11	424	\N	11.50	available
2775	39	11	425	\N	11.50	available
2776	39	11	426	\N	11.50	available
2777	39	11	427	\N	11.50	available
2778	39	11	428	\N	11.50	available
2779	39	11	429	\N	11.50	available
2780	39	11	430	\N	11.50	available
2781	39	11	431	\N	11.50	available
2782	39	11	432	\N	11.50	available
2783	39	11	433	\N	11.50	available
2784	39	11	434	\N	11.50	available
2785	39	11	435	\N	11.50	available
2786	39	11	436	\N	11.50	available
2787	39	11	437	\N	11.50	available
2788	39	11	438	\N	11.50	available
2789	39	11	439	\N	11.50	available
2790	39	11	440	\N	11.50	available
2791	39	11	441	\N	11.50	available
2792	39	11	442	\N	11.50	available
2793	39	11	443	\N	11.50	available
2794	39	11	444	\N	11.50	available
2795	39	11	445	\N	11.50	available
2796	39	11	446	\N	11.50	available
2797	39	11	447	\N	11.50	available
2798	39	11	448	\N	11.50	available
2799	39	11	449	\N	11.50	available
2800	39	11	450	\N	11.50	available
2801	39	11	451	\N	11.50	available
2802	39	11	452	\N	11.50	available
2803	39	11	453	\N	11.50	available
2804	39	11	454	\N	11.50	available
2805	39	11	455	\N	11.50	available
2806	39	11	456	\N	11.50	available
2807	39	11	457	\N	11.50	available
2808	39	11	458	\N	11.50	available
2809	39	11	459	\N	11.50	available
2810	39	11	460	\N	11.50	available
2811	39	11	461	\N	11.50	available
2812	39	11	462	\N	11.50	available
2813	39	11	463	\N	11.50	available
2814	39	11	464	\N	11.50	available
2815	39	11	465	\N	11.50	available
2816	39	11	466	\N	11.50	available
2817	39	11	467	\N	11.50	available
2818	39	11	468	\N	11.50	available
2819	39	11	469	\N	11.50	available
2820	39	11	470	\N	11.50	available
2821	39	11	471	\N	11.50	available
2822	39	11	472	\N	11.50	available
2823	39	11	473	\N	11.50	available
2824	39	11	474	\N	11.50	available
2825	39	11	475	\N	11.50	available
2826	39	11	476	\N	11.50	available
2827	39	11	477	\N	11.50	available
2828	39	11	478	\N	11.50	available
2829	39	11	479	\N	11.50	available
2830	39	11	480	\N	11.50	available
2831	39	11	481	\N	11.50	available
2832	39	11	482	\N	11.50	available
2833	39	11	483	\N	11.50	available
2834	39	11	484	\N	11.50	available
2835	40	11	421	\N	14.00	available
2836	40	11	422	\N	14.00	available
2837	40	11	423	\N	14.00	available
2838	40	11	424	\N	14.00	available
2839	40	11	425	\N	14.00	available
2840	40	11	426	\N	14.00	available
2841	40	11	427	\N	14.00	available
2842	40	11	428	\N	14.00	available
2843	40	11	429	\N	14.00	available
2844	40	11	430	\N	14.00	available
2845	40	11	431	\N	14.00	available
2846	40	11	432	\N	14.00	available
2847	40	11	433	\N	14.00	available
2848	40	11	434	\N	14.00	available
2849	40	11	435	\N	14.00	available
2850	40	11	436	\N	14.00	available
2851	40	11	437	\N	14.00	available
2852	40	11	438	\N	14.00	available
2853	40	11	439	\N	14.00	available
2854	40	11	440	\N	14.00	available
2855	40	11	441	\N	14.00	available
2856	40	11	442	\N	14.00	available
2857	40	11	443	\N	14.00	available
2858	40	11	444	\N	14.00	available
2859	40	11	445	\N	14.00	available
2860	40	11	446	\N	14.00	available
2861	40	11	447	\N	14.00	available
2862	40	11	448	\N	14.00	available
2863	40	11	449	\N	14.00	available
2864	40	11	450	\N	14.00	available
2865	40	11	451	\N	14.00	available
2866	40	11	452	\N	14.00	available
2867	40	11	453	\N	14.00	available
2868	40	11	454	\N	14.00	available
2869	40	11	455	\N	14.00	available
2870	40	11	456	\N	14.00	available
2871	40	11	457	\N	14.00	available
2872	40	11	458	\N	14.00	available
2873	40	11	459	\N	14.00	available
2874	40	11	460	\N	14.00	available
2875	40	11	461	\N	14.00	available
2876	40	11	462	\N	14.00	available
2877	40	11	463	\N	14.00	available
2878	40	11	464	\N	14.00	available
2879	40	11	465	\N	14.00	available
2880	40	11	466	\N	14.00	available
2881	40	11	467	\N	14.00	available
2882	40	11	468	\N	14.00	available
2883	40	11	469	\N	14.00	available
2884	40	11	470	\N	14.00	available
2885	40	11	471	\N	14.00	available
2886	40	11	472	\N	14.00	available
2887	40	11	473	\N	14.00	available
2888	40	11	474	\N	14.00	available
2889	40	11	475	\N	14.00	available
2890	40	11	476	\N	14.00	available
2891	40	11	477	\N	14.00	available
2892	40	11	478	\N	14.00	available
2893	40	11	479	\N	14.00	available
2894	40	11	480	\N	14.00	available
2895	40	11	481	\N	14.00	available
2896	40	11	482	\N	14.00	available
2897	40	11	483	\N	14.00	available
2898	40	11	484	\N	14.00	available
2899	41	11	421	\N	14.00	available
2900	41	11	422	\N	14.00	available
2901	41	11	423	\N	14.00	available
2902	41	11	424	\N	14.00	available
2903	41	11	425	\N	14.00	available
2904	41	11	426	\N	14.00	available
2905	41	11	427	\N	14.00	available
2906	41	11	428	\N	14.00	available
2907	41	11	429	\N	14.00	available
2908	41	11	430	\N	14.00	available
2909	41	11	431	\N	14.00	available
2910	41	11	432	\N	14.00	available
2911	41	11	433	\N	14.00	available
2912	41	11	434	\N	14.00	available
2913	41	11	435	\N	14.00	available
2914	41	11	436	\N	14.00	available
2915	41	11	437	\N	14.00	available
2916	41	11	438	\N	14.00	available
2917	41	11	439	\N	14.00	available
2918	41	11	440	\N	14.00	available
2919	41	11	441	\N	14.00	available
2920	41	11	442	\N	14.00	available
2921	41	11	443	\N	14.00	available
2922	41	11	444	\N	14.00	available
2923	41	11	445	\N	14.00	available
2924	41	11	446	\N	14.00	available
2925	41	11	447	\N	14.00	available
2926	41	11	448	\N	14.00	available
2927	41	11	449	\N	14.00	available
2928	41	11	450	\N	14.00	available
2929	41	11	451	\N	14.00	available
2930	41	11	452	\N	14.00	available
2931	41	11	453	\N	14.00	available
2932	41	11	454	\N	14.00	available
2933	41	11	455	\N	14.00	available
2934	41	11	456	\N	14.00	available
2935	41	11	457	\N	14.00	available
2936	41	11	458	\N	14.00	available
2937	41	11	459	\N	14.00	available
2938	41	11	460	\N	14.00	available
2939	41	11	461	\N	14.00	available
2940	41	11	462	\N	14.00	available
2941	41	11	463	\N	14.00	available
2942	41	11	464	\N	14.00	available
2943	41	11	465	\N	14.00	available
2944	41	11	466	\N	14.00	available
2945	41	11	467	\N	14.00	available
2946	41	11	468	\N	14.00	available
2947	41	11	469	\N	14.00	available
2948	41	11	470	\N	14.00	available
2949	41	11	471	\N	14.00	available
2950	41	11	472	\N	14.00	available
2951	41	11	473	\N	14.00	available
2952	41	11	474	\N	14.00	available
2953	41	11	475	\N	14.00	available
2954	41	11	476	\N	14.00	available
2955	41	11	477	\N	14.00	available
2956	41	11	478	\N	14.00	available
2957	41	11	479	\N	14.00	available
2958	41	11	480	\N	14.00	available
2959	41	11	481	\N	14.00	available
2960	41	11	482	\N	14.00	available
2961	41	11	483	\N	14.00	available
2962	41	11	484	\N	14.00	available
2963	42	11	421	\N	11.50	available
2964	42	11	422	\N	11.50	available
2965	42	11	423	\N	11.50	available
2966	42	11	424	\N	11.50	available
2967	42	11	425	\N	11.50	available
2968	42	11	426	\N	11.50	available
2969	42	11	427	\N	11.50	available
2970	42	11	428	\N	11.50	available
2971	42	11	429	\N	11.50	available
2972	42	11	430	\N	11.50	available
2973	42	11	431	\N	11.50	available
2974	42	11	432	\N	11.50	available
2975	42	11	433	\N	11.50	available
2976	42	11	434	\N	11.50	available
2977	42	11	435	\N	11.50	available
2978	42	11	436	\N	11.50	available
2979	42	11	437	\N	11.50	available
2980	42	11	438	\N	11.50	available
2981	42	11	439	\N	11.50	available
2982	42	11	440	\N	11.50	available
2983	42	11	441	\N	11.50	available
2984	42	11	442	\N	11.50	available
2985	42	11	443	\N	11.50	available
2986	42	11	444	\N	11.50	available
2987	42	11	445	\N	11.50	available
2988	42	11	446	\N	11.50	available
2989	42	11	447	\N	11.50	available
2990	42	11	448	\N	11.50	available
2991	42	11	449	\N	11.50	available
2992	42	11	450	\N	11.50	available
2993	42	11	451	\N	11.50	available
2994	42	11	452	\N	11.50	available
2995	42	11	453	\N	11.50	available
2996	42	11	454	\N	11.50	available
2997	42	11	455	\N	11.50	available
2998	42	11	456	\N	11.50	available
2999	42	11	457	\N	11.50	available
3000	42	11	458	\N	11.50	available
3001	42	11	459	\N	11.50	available
3002	42	11	460	\N	11.50	available
3003	42	11	461	\N	11.50	available
3004	42	11	462	\N	11.50	available
3005	42	11	463	\N	11.50	available
3006	42	11	464	\N	11.50	available
3007	42	11	465	\N	11.50	available
3008	42	11	466	\N	11.50	available
3009	42	11	467	\N	11.50	available
3010	42	11	468	\N	11.50	available
3011	42	11	469	\N	11.50	available
3012	42	11	470	\N	11.50	available
3013	42	11	471	\N	11.50	available
3014	42	11	472	\N	11.50	available
3015	42	11	473	\N	11.50	available
3016	42	11	474	\N	11.50	available
3017	42	11	475	\N	11.50	available
3018	42	11	476	\N	11.50	available
3019	42	11	477	\N	11.50	available
3020	42	11	478	\N	11.50	available
3021	42	11	479	\N	11.50	available
3022	42	11	480	\N	11.50	available
3023	42	11	481	\N	11.50	available
3024	42	11	482	\N	11.50	available
3025	42	11	483	\N	11.50	available
3026	42	11	484	\N	11.50	available
3027	43	11	421	\N	14.00	available
3028	43	11	422	\N	14.00	available
3029	43	11	423	\N	14.00	available
3030	43	11	424	\N	14.00	available
3031	43	11	425	\N	14.00	available
3032	43	11	426	\N	14.00	available
3033	43	11	427	\N	14.00	available
3034	43	11	428	\N	14.00	available
3035	43	11	429	\N	14.00	available
3036	43	11	430	\N	14.00	available
3037	43	11	431	\N	14.00	available
3038	43	11	432	\N	14.00	available
3039	43	11	433	\N	14.00	available
3040	43	11	434	\N	14.00	available
3041	43	11	435	\N	14.00	available
3042	43	11	436	\N	14.00	available
3043	43	11	437	\N	14.00	available
3044	43	11	438	\N	14.00	available
3045	43	11	439	\N	14.00	available
3046	43	11	440	\N	14.00	available
3047	43	11	441	\N	14.00	available
3048	43	11	442	\N	14.00	available
3049	43	11	443	\N	14.00	available
3050	43	11	444	\N	14.00	available
3051	43	11	445	\N	14.00	available
3052	43	11	446	\N	14.00	available
3053	43	11	447	\N	14.00	available
3054	43	11	448	\N	14.00	available
3055	43	11	449	\N	14.00	available
3056	43	11	450	\N	14.00	available
3057	43	11	451	\N	14.00	available
3058	43	11	452	\N	14.00	available
3059	43	11	453	\N	14.00	available
3060	43	11	454	\N	14.00	available
3061	43	11	455	\N	14.00	available
3062	43	11	456	\N	14.00	available
3063	43	11	457	\N	14.00	available
3064	43	11	458	\N	14.00	available
3065	43	11	459	\N	14.00	available
3066	43	11	460	\N	14.00	available
3067	43	11	461	\N	14.00	available
3068	43	11	462	\N	14.00	available
3069	43	11	463	\N	14.00	available
3070	43	11	464	\N	14.00	available
3071	43	11	465	\N	14.00	available
3072	43	11	466	\N	14.00	available
3073	43	11	467	\N	14.00	available
3074	43	11	468	\N	14.00	available
3075	43	11	469	\N	14.00	available
3076	43	11	470	\N	14.00	available
3077	43	11	471	\N	14.00	available
3078	43	11	472	\N	14.00	available
3079	43	11	473	\N	14.00	available
3080	43	11	474	\N	14.00	available
3081	43	11	475	\N	14.00	available
3082	43	11	476	\N	14.00	available
3083	43	11	477	\N	14.00	available
3084	43	11	478	\N	14.00	available
3085	43	11	479	\N	14.00	available
3086	43	11	480	\N	14.00	available
3087	43	11	481	\N	14.00	available
3088	43	11	482	\N	14.00	available
3089	43	11	483	\N	14.00	available
3090	43	11	484	\N	14.00	available
3091	44	11	421	\N	14.00	available
3092	44	11	422	\N	14.00	available
3093	44	11	423	\N	14.00	available
3094	44	11	424	\N	14.00	available
3095	44	11	425	\N	14.00	available
3096	44	11	426	\N	14.00	available
3097	44	11	427	\N	14.00	available
3098	44	11	428	\N	14.00	available
3099	44	11	429	\N	14.00	available
3100	44	11	430	\N	14.00	available
3101	44	11	431	\N	14.00	available
3102	44	11	432	\N	14.00	available
3103	44	11	433	\N	14.00	available
3104	44	11	434	\N	14.00	available
3105	44	11	435	\N	14.00	available
3106	44	11	436	\N	14.00	available
3107	44	11	437	\N	14.00	available
3108	44	11	438	\N	14.00	available
3109	44	11	439	\N	14.00	available
3110	44	11	440	\N	14.00	available
3111	44	11	441	\N	14.00	available
3112	44	11	442	\N	14.00	available
3113	44	11	443	\N	14.00	available
3114	44	11	444	\N	14.00	available
3115	44	11	445	\N	14.00	available
3116	44	11	446	\N	14.00	available
3117	44	11	447	\N	14.00	available
3118	44	11	448	\N	14.00	available
3119	44	11	449	\N	14.00	available
3120	44	11	450	\N	14.00	available
3121	44	11	451	\N	14.00	available
3122	44	11	452	\N	14.00	available
3123	44	11	453	\N	14.00	available
3124	44	11	454	\N	14.00	available
3125	44	11	455	\N	14.00	available
3126	44	11	456	\N	14.00	available
3127	44	11	457	\N	14.00	available
3128	44	11	458	\N	14.00	available
3129	44	11	459	\N	14.00	available
3130	44	11	460	\N	14.00	available
3131	44	11	461	\N	14.00	available
3132	44	11	462	\N	14.00	available
3133	44	11	463	\N	14.00	available
3134	44	11	464	\N	14.00	available
3135	44	11	465	\N	14.00	available
3136	44	11	466	\N	14.00	available
3137	44	11	467	\N	14.00	available
3138	44	11	468	\N	14.00	available
3139	44	11	469	\N	14.00	available
3140	44	11	470	\N	14.00	available
3141	44	11	471	\N	14.00	available
3142	44	11	472	\N	14.00	available
3143	44	11	473	\N	14.00	available
3144	44	11	474	\N	14.00	available
3145	44	11	475	\N	14.00	available
3146	44	11	476	\N	14.00	available
3147	44	11	477	\N	14.00	available
3148	44	11	478	\N	14.00	available
3149	44	11	479	\N	14.00	available
3150	44	11	480	\N	14.00	available
3151	44	11	481	\N	14.00	available
3152	44	11	482	\N	14.00	available
3153	44	11	483	\N	14.00	available
3154	44	11	484	\N	14.00	available
3155	45	11	421	\N	11.50	available
3156	45	11	422	\N	11.50	available
3157	45	11	423	\N	11.50	available
3158	45	11	424	\N	11.50	available
3159	45	11	425	\N	11.50	available
3160	45	11	426	\N	11.50	available
3161	45	11	427	\N	11.50	available
3162	45	11	428	\N	11.50	available
3163	45	11	429	\N	11.50	available
3164	45	11	430	\N	11.50	available
3165	45	11	431	\N	11.50	available
3166	45	11	432	\N	11.50	available
3167	45	11	433	\N	11.50	available
3168	45	11	434	\N	11.50	available
3169	45	11	435	\N	11.50	available
3170	45	11	436	\N	11.50	available
3171	45	11	437	\N	11.50	available
3172	45	11	438	\N	11.50	available
3173	45	11	439	\N	11.50	available
3174	45	11	440	\N	11.50	available
3175	45	11	441	\N	11.50	available
3176	45	11	442	\N	11.50	available
3177	45	11	443	\N	11.50	available
3178	45	11	444	\N	11.50	available
3179	45	11	445	\N	11.50	available
3180	45	11	446	\N	11.50	available
3181	45	11	447	\N	11.50	available
3182	45	11	448	\N	11.50	available
3183	45	11	449	\N	11.50	available
3184	45	11	450	\N	11.50	available
3185	45	11	451	\N	11.50	available
3186	45	11	452	\N	11.50	available
3187	45	11	453	\N	11.50	available
3188	45	11	454	\N	11.50	available
3189	45	11	455	\N	11.50	available
3190	45	11	456	\N	11.50	available
3191	45	11	457	\N	11.50	available
3192	45	11	458	\N	11.50	available
3193	45	11	459	\N	11.50	available
3194	45	11	460	\N	11.50	available
3195	45	11	461	\N	11.50	available
3196	45	11	462	\N	11.50	available
3197	45	11	463	\N	11.50	available
3198	45	11	464	\N	11.50	available
3199	45	11	465	\N	11.50	available
3200	45	11	466	\N	11.50	available
3201	45	11	467	\N	11.50	available
3202	45	11	468	\N	11.50	available
3203	45	11	469	\N	11.50	available
3204	45	11	470	\N	11.50	available
3205	45	11	471	\N	11.50	available
3206	45	11	472	\N	11.50	available
3207	45	11	473	\N	11.50	available
3208	45	11	474	\N	11.50	available
3209	45	11	475	\N	11.50	available
3210	45	11	476	\N	11.50	available
3211	45	11	477	\N	11.50	available
3212	45	11	478	\N	11.50	available
3213	45	11	479	\N	11.50	available
3214	45	11	480	\N	11.50	available
3215	45	11	481	\N	11.50	available
3216	45	11	482	\N	11.50	available
3217	45	11	483	\N	11.50	available
3218	45	11	484	\N	11.50	available
3219	46	11	421	\N	14.00	available
3220	46	11	422	\N	14.00	available
3221	46	11	423	\N	14.00	available
3222	46	11	424	\N	14.00	available
3223	46	11	425	\N	14.00	available
3224	46	11	426	\N	14.00	available
3225	46	11	427	\N	14.00	available
3226	46	11	428	\N	14.00	available
3227	46	11	429	\N	14.00	available
3228	46	11	430	\N	14.00	available
3229	46	11	431	\N	14.00	available
3230	46	11	432	\N	14.00	available
3231	46	11	433	\N	14.00	available
3232	46	11	434	\N	14.00	available
3233	46	11	435	\N	14.00	available
3234	46	11	436	\N	14.00	available
3235	46	11	437	\N	14.00	available
3236	46	11	438	\N	14.00	available
3237	46	11	439	\N	14.00	available
3238	46	11	440	\N	14.00	available
3239	46	11	441	\N	14.00	available
3240	46	11	442	\N	14.00	available
3241	46	11	443	\N	14.00	available
3242	46	11	444	\N	14.00	available
3243	46	11	445	\N	14.00	available
3244	46	11	446	\N	14.00	available
3245	46	11	447	\N	14.00	available
3246	46	11	448	\N	14.00	available
3247	46	11	449	\N	14.00	available
3248	46	11	450	\N	14.00	available
3249	46	11	451	\N	14.00	available
3250	46	11	452	\N	14.00	available
3251	46	11	453	\N	14.00	available
3252	46	11	454	\N	14.00	available
3253	46	11	455	\N	14.00	available
3254	46	11	456	\N	14.00	available
3255	46	11	457	\N	14.00	available
3256	46	11	458	\N	14.00	available
3257	46	11	459	\N	14.00	available
3258	46	11	460	\N	14.00	available
3259	46	11	461	\N	14.00	available
3260	46	11	462	\N	14.00	available
3261	46	11	463	\N	14.00	available
3262	46	11	464	\N	14.00	available
3263	46	11	465	\N	14.00	available
3264	46	11	466	\N	14.00	available
3265	46	11	467	\N	14.00	available
3266	46	11	468	\N	14.00	available
3267	46	11	469	\N	14.00	available
3268	46	11	470	\N	14.00	available
3269	46	11	471	\N	14.00	available
3270	46	11	472	\N	14.00	available
3271	46	11	473	\N	14.00	available
3272	46	11	474	\N	14.00	available
3273	46	11	475	\N	14.00	available
3274	46	11	476	\N	14.00	available
3275	46	11	477	\N	14.00	available
3276	46	11	478	\N	14.00	available
3277	46	11	479	\N	14.00	available
3278	46	11	480	\N	14.00	available
3279	46	11	481	\N	14.00	available
3280	46	11	482	\N	14.00	available
3281	46	11	483	\N	14.00	available
3282	46	11	484	\N	14.00	available
3283	47	11	421	\N	14.00	available
3284	47	11	422	\N	14.00	available
3285	47	11	423	\N	14.00	available
3286	47	11	424	\N	14.00	available
3287	47	11	425	\N	14.00	available
3288	47	11	426	\N	14.00	available
3289	47	11	427	\N	14.00	available
3290	47	11	428	\N	14.00	available
3291	47	11	429	\N	14.00	available
3292	47	11	430	\N	14.00	available
3293	47	11	431	\N	14.00	available
3294	47	11	432	\N	14.00	available
3295	47	11	433	\N	14.00	available
3296	47	11	434	\N	14.00	available
3297	47	11	435	\N	14.00	available
3298	47	11	436	\N	14.00	available
3299	47	11	437	\N	14.00	available
3300	47	11	438	\N	14.00	available
3301	47	11	439	\N	14.00	available
3302	47	11	440	\N	14.00	available
3303	47	11	441	\N	14.00	available
3304	47	11	442	\N	14.00	available
3305	47	11	443	\N	14.00	available
3306	47	11	444	\N	14.00	available
3307	47	11	445	\N	14.00	available
3308	47	11	446	\N	14.00	available
3309	47	11	447	\N	14.00	available
3310	47	11	448	\N	14.00	available
3311	47	11	449	\N	14.00	available
3312	47	11	450	\N	14.00	available
3313	47	11	451	\N	14.00	available
3314	47	11	452	\N	14.00	available
3315	47	11	453	\N	14.00	available
3316	47	11	454	\N	14.00	available
3317	47	11	455	\N	14.00	available
3318	47	11	456	\N	14.00	available
3319	47	11	457	\N	14.00	available
3320	47	11	458	\N	14.00	available
3321	47	11	459	\N	14.00	available
3322	47	11	460	\N	14.00	available
3323	47	11	461	\N	14.00	available
3324	47	11	462	\N	14.00	available
3325	47	11	463	\N	14.00	available
3326	47	11	464	\N	14.00	available
3327	47	11	465	\N	14.00	available
3328	47	11	466	\N	14.00	available
3329	47	11	467	\N	14.00	available
3330	47	11	468	\N	14.00	available
3331	47	11	469	\N	14.00	available
3332	47	11	470	\N	14.00	available
3333	47	11	471	\N	14.00	available
3334	47	11	472	\N	14.00	available
3335	47	11	473	\N	14.00	available
3336	47	11	474	\N	14.00	available
3337	47	11	475	\N	14.00	available
3338	47	11	476	\N	14.00	available
3339	47	11	477	\N	14.00	available
3340	47	11	478	\N	14.00	available
3341	47	11	479	\N	14.00	available
3342	47	11	480	\N	14.00	available
3343	47	11	481	\N	14.00	available
3344	47	11	482	\N	14.00	available
3345	47	11	483	\N	14.00	available
3346	47	11	484	\N	14.00	available
1924	25	10	342	\N	39.50	available
\.


--
-- Data for Name: users; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.users (id, email, password_hash, display_name, home_city, is_admin, created_at) FROM stdin;
1	demo@example.com	$2b$12$NaC9/hFKMyF3EuqlbYPuBukWwk3YZjMkNCvfyJUZsYW5ItxpMH6Nq	Demo User	Blacksburg	f	2026-12-03 14:47:14.468583-05
2	admin@example.com	$2b$12$ISJAX5FiSpMWS5U0Igj8pO15QoH4Kqg8Y7yFwv7iyhe3AHCNjybkS	Admin	Blacksburg	t	2026-12-03 14:47:14.468583-05
3	alex@example.com	$2b$12$oEGS4HZutiOGjBvQXCeEYuZPQQDJ8gm7.Ms41qQyKAJxaS2I5RfnW	Alex Rivera	Roanoke	f	2026-12-03 14:47:14.468583-05
4	jordan@example.com	$2b$12$hcNJVVQ0GnImA0.rtRHGiOm4Z0u5KKCNbH5dFSsOykl5.Xe2hBwjK	Jordan Lee	Christiansburg	f	2026-12-03 14:47:14.468583-05
5	sam@example.com	$2b$12$YqOWV34Ike/AwONDcoc7negFvRPAPFb3bIMVtU1OkCFV4/VewiwW6	Sam Patel	Blacksburg	f	2026-12-03 14:47:14.468583-05
6	casey@example.com	$2b$12$jcQhy2rlCMrHAcB/BMr4Cu999PArRZiAgXqCQghLVzLpyIql5oh6m	Casey Morgan	Salem	f	2026-12-03 14:47:14.468583-05
\.


--
-- Data for Name: venue_sources; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.venue_sources (id, venue_id, source_code, external_id, url, fetched_at) FROM stdin;
\.


--
-- Data for Name: venues; Type: TABLE DATA; Schema: public; Owner: -
--

COPY public.venues (id, name, address, city, state, postal_code, country, latitude, longitude, capacity, created_at) FROM stdin;
1	Lane Stadium	185 Beamer Way	Blacksburg	VA	24061	US	37.219900	-80.418000	65632	2026-11-27 23:05:43.844854-05
2	Cassell Coliseum	675 Washington St SW	Blacksburg	VA	24061	US	37.222400	-80.419600	8925	2026-11-27 23:05:43.844854-05
3	Moss Arts Center	190 Alumni Mall	Blacksburg	VA	24061	US	37.231600	-80.417600	1260	2026-11-27 23:05:43.844854-05
4	Berglund Center	710 Williamson Rd NE	Roanoke	VA	24016	US	37.283000	-79.933000	10000	2026-11-27 23:05:43.844854-05
5	Jefferson Center	541 Luck Ave SW	Roanoke	VA	24016	US	37.270700	-79.947900	900	2026-11-27 23:05:43.844854-05
6	The Lyric Theatre	135 College Ave	Blacksburg	VA	24060	US	\N	\N	8	2026-11-27 23:05:43.844854-05
7	New River Picturehouse	118 Mercer Street	Blacksburg	VA	24060	US	37.229600	-80.413900	64	2026-12-03 14:23:10.451625-05
\.


--
-- Name: booking_orders_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.booking_orders_id_seq', 1, false);


--
-- Name: categories_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.categories_id_seq', 11, true);


--
-- Name: event_sources_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.event_sources_id_seq', 81, true);


--
-- Name: events_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.events_id_seq', 47, true);


--
-- Name: genres_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.genres_id_seq', 19, true);


--
-- Name: movie_sources_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.movie_sources_id_seq', 1, false);


--
-- Name: movies_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.movies_id_seq', 21, true);


--
-- Name: order_items_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.order_items_id_seq', 1, false);


--
-- Name: orders_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.orders_id_seq', 1, false);


--
-- Name: payments_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.payments_id_seq', 1, false);


--
-- Name: performer_sources_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.performer_sources_id_seq', 1, false);


--
-- Name: performers_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.performers_id_seq', 9, true);


--
-- Name: price_alerts_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.price_alerts_id_seq', 1, false);


--
-- Name: resales_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.resales_id_seq', 1, false);


--
-- Name: reserve_seat_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.reserve_seat_id_seq', 1, false);


--
-- Name: saved_items_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.saved_items_id_seq', 1, false);


--
-- Name: seats_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.seats_id_seq', 484, true);


--
-- Name: sections_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.sections_id_seq', 11, true);


--
-- Name: showtimes_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.showtimes_id_seq', 184, true);


--
-- Name: sync_runs_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.sync_runs_id_seq', 1, false);


--
-- Name: theaters_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.theaters_id_seq', 4, true);


--
-- Name: ticket_listings_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.ticket_listings_id_seq', 324, true);


--
-- Name: tickets_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.tickets_id_seq', 3346, true);


--
-- Name: users_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.users_id_seq', 6, true);


--
-- Name: venue_sources_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.venue_sources_id_seq', 1, false);


--
-- Name: venues_id_seq; Type: SEQUENCE SET; Schema: public; Owner: -
--

SELECT pg_catalog.setval('public.venues_id_seq', 7, true);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: booking_orders pk_booking_orders; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.booking_orders
    ADD CONSTRAINT pk_booking_orders PRIMARY KEY (id);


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
-- Name: event_sections pk_event_sections; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_sections
    ADD CONSTRAINT pk_event_sections PRIMARY KEY (event_id, section_id);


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
-- Name: order_items pk_order_items; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_items
    ADD CONSTRAINT pk_order_items PRIMARY KEY (id);


--
-- Name: orders pk_orders; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT pk_orders PRIMARY KEY (id);


--
-- Name: payments pk_payments; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT pk_payments PRIMARY KEY (id);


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
-- Name: resales pk_resales; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resales
    ADD CONSTRAINT pk_resales PRIMARY KEY (id);


--
-- Name: reserve_seat pk_reserve_seat; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reserve_seat
    ADD CONSTRAINT pk_reserve_seat PRIMARY KEY (id);


--
-- Name: saved_items pk_saved_items; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.saved_items
    ADD CONSTRAINT pk_saved_items PRIMARY KEY (id);


--
-- Name: seats pk_seats; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.seats
    ADD CONSTRAINT pk_seats PRIMARY KEY (id);


--
-- Name: sections pk_sections; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sections
    ADD CONSTRAINT pk_sections PRIMARY KEY (id);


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
-- Name: tickets pk_tickets; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT pk_tickets PRIMARY KEY (id);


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
-- Name: booking_orders uq_booking_orders_id_event_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.booking_orders
    ADD CONSTRAINT uq_booking_orders_id_event_id UNIQUE (id, event_id);


--
-- Name: booking_orders uq_booking_orders_user_id_idempotency_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.booking_orders
    ADD CONSTRAINT uq_booking_orders_user_id_idempotency_key UNIQUE (user_id, idempotency_key);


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
-- Name: events uq_events_id_venue_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.events
    ADD CONSTRAINT uq_events_id_venue_id UNIQUE (id, venue_id);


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
-- Name: order_items uq_order_items_order_id_ticket_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_items
    ADD CONSTRAINT uq_order_items_order_id_ticket_id UNIQUE (order_id, ticket_id);


--
-- Name: orders uq_orders_user_id_idempotency_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT uq_orders_user_id_idempotency_key UNIQUE (user_id, idempotency_key);


--
-- Name: payments uq_payments_order_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT uq_payments_order_id UNIQUE (order_id);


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
-- Name: resales uq_resales_id_ticket_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resales
    ADD CONSTRAINT uq_resales_id_ticket_id UNIQUE (id, ticket_id);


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
-- Name: seats uq_seats_id_section_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.seats
    ADD CONSTRAINT uq_seats_id_section_id UNIQUE (id, section_id);


--
-- Name: seats uq_seats_section_id_row_number_seat_number; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.seats
    ADD CONSTRAINT uq_seats_section_id_row_number_seat_number UNIQUE (section_id, row_number, seat_number);


--
-- Name: sections uq_sections_id_venue_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sections
    ADD CONSTRAINT uq_sections_id_venue_id UNIQUE (id, venue_id);


--
-- Name: sections uq_sections_venue_id_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sections
    ADD CONSTRAINT uq_sections_venue_id_name UNIQUE (venue_id, name);


--
-- Name: showtimes uq_showtimes_event_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.showtimes
    ADD CONSTRAINT uq_showtimes_event_id UNIQUE (event_id);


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
-- Name: tickets uq_tickets_event_id_seat_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT uq_tickets_event_id_seat_id UNIQUE (event_id, seat_id);


--
-- Name: tickets uq_tickets_id_event_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT uq_tickets_id_event_id UNIQUE (id, event_id);


--
-- Name: venue_sources uq_venue_sources_source_code_external_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.venue_sources
    ADD CONSTRAINT uq_venue_sources_source_code_external_id UNIQUE (source_code, external_id);


--
-- Name: ix_booking_orders_event_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_booking_orders_event_id ON public.booking_orders USING btree (event_id);


--
-- Name: ix_booking_orders_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_booking_orders_user_id ON public.booking_orders USING btree (user_id);


--
-- Name: ix_event_performers_performer_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_event_performers_performer_id ON public.event_performers USING btree (performer_id);


--
-- Name: ix_event_sections_section_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_event_sections_section_id ON public.event_sections USING btree (section_id);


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
-- Name: ix_order_items_ticket_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_order_items_ticket_id ON public.order_items USING btree (ticket_id);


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
-- Name: ix_resales_seller_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_resales_seller_id ON public.resales USING btree (seller_id);


--
-- Name: ix_reserve_seat_user_status_expiry; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_reserve_seat_user_status_expiry ON public.reserve_seat USING btree (user_id, status, expires_at);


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
-- Name: ix_theaters_venue_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_theaters_venue_id ON public.theaters USING btree (venue_id);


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
-- Name: ix_tickets_event_section_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_tickets_event_section_status ON public.tickets USING btree (event_id, section_id, status);


--
-- Name: ix_tickets_owner_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_tickets_owner_id ON public.tickets USING btree (owner_id);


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
-- Name: uq_resales_active_ticket; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_resales_active_ticket ON public.resales USING btree (ticket_id) WHERE ((status)::text = 'active'::text);


--
-- Name: uq_reserve_seat_active_ticket; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_reserve_seat_active_ticket ON public.reserve_seat USING btree (ticket_id) WHERE ((status)::text = 'active'::text);


--
-- Name: uq_users_email_lower; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_users_email_lower ON public.users USING btree (lower((email)::text));


--
-- Name: events booking_publication_guard; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER booking_publication_guard BEFORE INSERT OR UPDATE OF booking_enabled, event_type, max_tickets_per_user, resale_enabled, time_tba, starts_at, venue_id ON public.events FOR EACH ROW EXECUTE FUNCTION public.booking_validate_publication();


--
-- Name: seats booking_seat_guard; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER booking_seat_guard BEFORE INSERT OR UPDATE ON public.seats FOR EACH ROW EXECUTE FUNCTION public.booking_validate_seat();


--
-- Name: sections booking_section_guard; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER booking_section_guard BEFORE INSERT OR UPDATE ON public.sections FOR EACH ROW EXECUTE FUNCTION public.booking_validate_section();


--
-- Name: tickets booking_ticket_guard; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER booking_ticket_guard BEFORE INSERT OR UPDATE OF event_id, section_id, seat_id ON public.tickets FOR EACH ROW EXECUTE FUNCTION public.booking_validate_ticket();


--
-- Name: venues booking_venue_guard; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER booking_venue_guard BEFORE UPDATE OF capacity ON public.venues FOR EACH ROW EXECUTE FUNCTION public.booking_validate_venue();


--
-- Name: booking_orders fk_booking_orders_event_id_events; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.booking_orders
    ADD CONSTRAINT fk_booking_orders_event_id_events FOREIGN KEY (event_id) REFERENCES public.events(id) ON DELETE RESTRICT;


--
-- Name: booking_orders fk_booking_orders_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.booking_orders
    ADD CONSTRAINT fk_booking_orders_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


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
-- Name: event_sections fk_event_sections_event_id_events; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_sections
    ADD CONSTRAINT fk_event_sections_event_id_events FOREIGN KEY (event_id, venue_id) REFERENCES public.events(id, venue_id) ON DELETE RESTRICT;


--
-- Name: event_sections fk_event_sections_section_id_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.event_sections
    ADD CONSTRAINT fk_event_sections_section_id_sections FOREIGN KEY (section_id, venue_id) REFERENCES public.sections(id, venue_id) ON DELETE RESTRICT;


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
-- Name: order_items fk_order_items_order_id_booking_orders; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_items
    ADD CONSTRAINT fk_order_items_order_id_booking_orders FOREIGN KEY (order_id, event_id) REFERENCES public.booking_orders(id, event_id) ON DELETE RESTRICT;


--
-- Name: order_items fk_order_items_resale_id_resales; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_items
    ADD CONSTRAINT fk_order_items_resale_id_resales FOREIGN KEY (resale_id, ticket_id) REFERENCES public.resales(id, ticket_id) ON DELETE RESTRICT;


--
-- Name: order_items fk_order_items_ticket_id_tickets; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.order_items
    ADD CONSTRAINT fk_order_items_ticket_id_tickets FOREIGN KEY (ticket_id, event_id) REFERENCES public.tickets(id, event_id) ON DELETE RESTRICT;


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
-- Name: payments fk_payments_order_id_booking_orders; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT fk_payments_order_id_booking_orders FOREIGN KEY (order_id) REFERENCES public.booking_orders(id) ON DELETE RESTRICT;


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
-- Name: resales fk_resales_seller_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resales
    ADD CONSTRAINT fk_resales_seller_id_users FOREIGN KEY (seller_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: resales fk_resales_ticket_id_tickets; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resales
    ADD CONSTRAINT fk_resales_ticket_id_tickets FOREIGN KEY (ticket_id) REFERENCES public.tickets(id) ON DELETE RESTRICT;


--
-- Name: reserve_seat fk_reserve_seat_resale_id_resales; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reserve_seat
    ADD CONSTRAINT fk_reserve_seat_resale_id_resales FOREIGN KEY (resale_id, ticket_id) REFERENCES public.resales(id, ticket_id) ON DELETE RESTRICT;


--
-- Name: reserve_seat fk_reserve_seat_ticket_id_tickets; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reserve_seat
    ADD CONSTRAINT fk_reserve_seat_ticket_id_tickets FOREIGN KEY (ticket_id) REFERENCES public.tickets(id) ON DELETE RESTRICT;


--
-- Name: reserve_seat fk_reserve_seat_user_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reserve_seat
    ADD CONSTRAINT fk_reserve_seat_user_id_users FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE RESTRICT;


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
-- Name: seats fk_seats_section_id_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.seats
    ADD CONSTRAINT fk_seats_section_id_sections FOREIGN KEY (section_id) REFERENCES public.sections(id) ON DELETE RESTRICT;


--
-- Name: sections fk_sections_venue_id_venues; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sections
    ADD CONSTRAINT fk_sections_venue_id_venues FOREIGN KEY (venue_id) REFERENCES public.venues(id) ON DELETE RESTRICT;


--
-- Name: showtimes fk_showtimes_event_id_events; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.showtimes
    ADD CONSTRAINT fk_showtimes_event_id_events FOREIGN KEY (event_id) REFERENCES public.events(id) ON DELETE RESTRICT;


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
-- Name: theaters fk_theaters_venue_id_venues; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.theaters
    ADD CONSTRAINT fk_theaters_venue_id_venues FOREIGN KEY (venue_id) REFERENCES public.venues(id) ON DELETE RESTRICT;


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
-- Name: tickets fk_tickets_event_id_event_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT fk_tickets_event_id_event_sections FOREIGN KEY (event_id, section_id) REFERENCES public.event_sections(event_id, section_id) ON DELETE RESTRICT;


--
-- Name: tickets fk_tickets_owner_id_users; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT fk_tickets_owner_id_users FOREIGN KEY (owner_id) REFERENCES public.users(id) ON DELETE RESTRICT;


--
-- Name: tickets fk_tickets_seat_id_seats; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tickets
    ADD CONSTRAINT fk_tickets_seat_id_seats FOREIGN KEY (seat_id, section_id) REFERENCES public.seats(id, section_id) ON DELETE RESTRICT;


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
