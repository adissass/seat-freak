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
    CONSTRAINT ck_booking_orders_status_valid CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'completed'::character varying, 'failed'::character varying, 'cancelled'::character varying])::text[]))),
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
    CONSTRAINT ck_events_booking_type_valid CHECK (((event_type)::text = ANY ((ARRAY['movie'::character varying, 'concert'::character varying, 'sports'::character varying])::text[]))),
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
-- Name: payments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.payments (
    id bigint NOT NULL,
    order_id bigint NOT NULL,
    amount numeric(10,2) NOT NULL,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    payment_method character varying(30) DEFAULT 'simulated'::character varying NOT NULL,
    CONSTRAINT ck_payments_amount_nonneg CHECK (((amount >= (0)::numeric) AND (amount <> 'NaN'::numeric))),
    CONSTRAINT ck_payments_method_valid CHECK (((payment_method)::text = ANY ((ARRAY['simulated'::character varying, 'stripe_test'::character varying])::text[]))),
    CONSTRAINT ck_payments_status_valid CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'succeeded'::character varying, 'failed'::character varying])::text[])))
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
    CONSTRAINT ck_resales_status_valid CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'sold'::character varying, 'cancelled'::character varying])::text[])))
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
    CONSTRAINT ck_reserve_seat_status_valid CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'completed'::character varying, 'expired'::character varying, 'cancelled'::character varying])::text[])))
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
    CONSTRAINT ck_sections_type_valid CHECK (((section_type)::text = ANY ((ARRAY['assigned'::character varying, 'ga'::character varying])::text[])))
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
    CONSTRAINT ck_tickets_status_valid CHECK (((status)::text = ANY ((ARRAY['available'::character varying, 'sold'::character varying, 'cancelled'::character varying])::text[])))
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


--
-- Reference data
--

INSERT INTO public.sources VALUES ('ticketmaster', 'Ticketmaster', 'events');
INSERT INTO public.sources VALUES ('seatgeek', 'SeatGeek', 'events');
INSERT INTO public.sources VALUES ('tmdb', 'The Movie Database', 'movies');
INSERT INTO public.sources VALUES ('movieglu', 'MovieGlu', 'movies');
INSERT INTO public.sources VALUES ('seed', 'Seed data (estimates)', 'internal');
