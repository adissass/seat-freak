"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-11-10 12:45:47.575084
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SOURCES = [
    {"code": "ticketmaster", "name": "Ticketmaster", "kind": "events"},
    {"code": "seatgeek", "name": "SeatGeek", "kind": "events"},
    {"code": "tmdb", "name": "The Movie Database", "kind": "movies"},
    {"code": "movieglu", "name": "MovieGlu", "kind": "movies"},
    {"code": "seed", "name": "Seed data (estimates)", "kind": "internal"},
]

CURRENT_LISTINGS = """
CREATE VIEW current_listings AS
SELECT DISTINCT ON (event_id, showtime_id, source_code)
       id, event_id, showtime_id, source_code, min_price, max_price, currency, url, fetched_at
FROM ticket_listings
ORDER BY event_id, showtime_id, source_code, fetched_at DESC, id DESC
"""


def upgrade() -> None:
    op.create_table('categories',
    sa.Column('id', sa.Integer(), sa.Identity(always=True), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('parent_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['parent_id'], ['categories.id'], name=op.f('fk_categories_parent_id_categories'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_categories')),
    sa.UniqueConstraint('parent_id', 'name', name=op.f('uq_categories_parent_id_name'), postgresql_nulls_not_distinct=True)
    )
    op.create_table('genres',
    sa.Column('id', sa.Integer(), sa.Identity(always=True), nullable=False),
    sa.Column('tmdb_id', sa.Integer(), nullable=True),
    sa.Column('name', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_genres')),
    sa.UniqueConstraint('name', name=op.f('uq_genres_name')),
    sa.UniqueConstraint('tmdb_id', name=op.f('uq_genres_tmdb_id'))
    )
    op.create_table('movies',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('tmdb_id', sa.Integer(), nullable=True),
    sa.Column('imdb_id', sa.String(length=16), nullable=True),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('original_title', sa.String(length=300), nullable=True),
    sa.Column('overview', sa.Text(), nullable=True),
    sa.Column('poster_path', sa.String(length=200), nullable=True),
    sa.Column('backdrop_path', sa.String(length=200), nullable=True),
    sa.Column('release_date', sa.Date(), nullable=True),
    sa.Column('runtime_minutes', sa.Integer(), nullable=True),
    sa.Column('vote_average', sa.Numeric(precision=3, scale=1), nullable=True),
    sa.Column('vote_count', sa.Integer(), nullable=True),
    sa.Column('original_language', sa.String(length=8), nullable=True),
    sa.Column('metadata_fetched_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('runtime_minutes IS NULL OR runtime_minutes > 0', name=op.f('ck_movies_runtime_positive')),
    sa.CheckConstraint('vote_average IS NULL OR vote_average BETWEEN 0 AND 10', name=op.f('ck_movies_vote_average_range')),
    sa.CheckConstraint('vote_count IS NULL OR vote_count >= 0', name=op.f('ck_movies_vote_count_nonneg')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_movies')),
    sa.UniqueConstraint('imdb_id', name=op.f('uq_movies_imdb_id')),
    sa.UniqueConstraint('tmdb_id', name=op.f('uq_movies_tmdb_id'))
    )
    op.create_index(op.f('ix_movies_release_date'), 'movies', ['release_date'], unique=False)
    op.create_index('ix_movies_title_lower', 'movies', [sa.literal_column('lower(title)')], unique=False)
    op.create_table('performers',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('performer_type', sa.String(length=50), nullable=True),
    sa.Column('image_url', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_performers'))
    )
    op.create_index('ix_performers_name_lower', 'performers', [sa.literal_column('lower(name)')], unique=False)
    op.create_table('sources',
    sa.Column('code', sa.String(length=32), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.CheckConstraint("kind IN ('events', 'movies', 'internal')", name=op.f('ck_sources_kind_valid')),
    sa.PrimaryKeyConstraint('code', name=op.f('pk_sources'))
    )
    op.create_table('users',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('email', sa.String(length=320), nullable=False),
    sa.Column('password_hash', sa.String(length=100), nullable=False),
    sa.Column('display_name', sa.String(length=100), nullable=False),
    sa.Column('home_city', sa.String(length=100), nullable=True),
    sa.Column('is_admin', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users'))
    )
    op.create_index('uq_users_email_lower', 'users', [sa.literal_column('lower(email)')], unique=True)
    op.create_table('venues',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('address', sa.String(length=200), nullable=True),
    sa.Column('city', sa.String(length=100), nullable=False),
    sa.Column('state', sa.String(length=50), nullable=True),
    sa.Column('postal_code', sa.String(length=20), nullable=True),
    sa.Column('country', sa.String(length=2), server_default='US', nullable=False),
    sa.Column('latitude', sa.Numeric(precision=9, scale=6), nullable=True),
    sa.Column('longitude', sa.Numeric(precision=9, scale=6), nullable=True),
    sa.Column('capacity', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('capacity IS NULL OR capacity > 0', name=op.f('ck_venues_capacity_positive')),
    sa.CheckConstraint('latitude IS NULL OR latitude BETWEEN -90 AND 90', name=op.f('ck_venues_latitude_range')),
    sa.CheckConstraint('longitude IS NULL OR longitude BETWEEN -180 AND 180', name=op.f('ck_venues_longitude_range')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_venues'))
    )
    op.create_index('ix_venues_city_state', 'venues', [sa.literal_column('lower(city)'), 'state'], unique=False)
    op.create_index('ix_venues_postal_code', 'venues', ['postal_code'], unique=False)
    op.create_table('events',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('name', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('category_id', sa.Integer(), nullable=True),
    sa.Column('venue_id', sa.BigInteger(), nullable=False),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ends_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('timezone', sa.String(length=64), nullable=True),
    sa.Column('status', sa.String(length=16), server_default='scheduled', nullable=False),
    sa.Column('image_url', sa.Text(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('scheduled', 'cancelled', 'postponed', 'rescheduled')", name=op.f('ck_events_status_valid')),
    sa.CheckConstraint('ends_at IS NULL OR ends_at >= starts_at', name=op.f('ck_events_ends_after_start')),
    sa.ForeignKeyConstraint(['category_id'], ['categories.id'], name=op.f('fk_events_category_id_categories')),
    sa.ForeignKeyConstraint(['venue_id'], ['venues.id'], name=op.f('fk_events_venue_id_venues')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_events'))
    )
    op.create_index(op.f('ix_events_category_id'), 'events', ['category_id'], unique=False)
    op.create_index(op.f('ix_events_starts_at'), 'events', ['starts_at'], unique=False)
    op.create_index('ix_events_venue_starts_at', 'events', ['venue_id', 'starts_at'], unique=False)
    op.create_table('movie_genres',
    sa.Column('movie_id', sa.BigInteger(), nullable=False),
    sa.Column('genre_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['genre_id'], ['genres.id'], name=op.f('fk_movie_genres_genre_id_genres'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['movie_id'], ['movies.id'], name=op.f('fk_movie_genres_movie_id_movies'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('movie_id', 'genre_id', name=op.f('pk_movie_genres'))
    )
    op.create_index(op.f('ix_movie_genres_genre_id'), 'movie_genres', ['genre_id'], unique=False)
    op.create_table('movie_sources',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('movie_id', sa.BigInteger(), nullable=False),
    sa.Column('source_code', sa.String(length=32), nullable=False),
    sa.Column('external_id', sa.String(length=100), nullable=False),
    sa.Column('fetched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['movie_id'], ['movies.id'], name=op.f('fk_movie_sources_movie_id_movies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_code'], ['sources.code'], name=op.f('fk_movie_sources_source_code_sources')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_movie_sources')),
    sa.UniqueConstraint('source_code', 'external_id', name=op.f('uq_movie_sources_source_code_external_id'))
    )
    op.create_index(op.f('ix_movie_sources_movie_id'), 'movie_sources', ['movie_id'], unique=False)
    op.create_table('performer_sources',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('performer_id', sa.BigInteger(), nullable=False),
    sa.Column('source_code', sa.String(length=32), nullable=False),
    sa.Column('external_id', sa.String(length=100), nullable=False),
    sa.Column('url', sa.Text(), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['performer_id'], ['performers.id'], name=op.f('fk_performer_sources_performer_id_performers'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_code'], ['sources.code'], name=op.f('fk_performer_sources_source_code_sources')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_performer_sources')),
    sa.UniqueConstraint('source_code', 'external_id', name=op.f('uq_performer_sources_source_code_external_id'))
    )
    op.create_index(op.f('ix_performer_sources_performer_id'), 'performer_sources', ['performer_id'], unique=False)
    op.create_table('sync_runs',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('source_code', sa.String(length=32), nullable=False),
    sa.Column('area', sa.String(length=150), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.String(length=16), server_default='running', nullable=False),
    sa.Column('items_upserted', sa.Integer(), server_default='0', nullable=False),
    sa.Column('message', sa.Text(), nullable=True),
    sa.CheckConstraint("status IN ('running', 'ok', 'skipped', 'failed')", name=op.f('ck_sync_runs_status_valid')),
    sa.CheckConstraint('finished_at IS NULL OR finished_at >= started_at', name=op.f('ck_sync_runs_finished_after_start')),
    sa.CheckConstraint('items_upserted >= 0', name=op.f('ck_sync_runs_items_nonneg')),
    sa.ForeignKeyConstraint(['source_code'], ['sources.code'], name=op.f('fk_sync_runs_source_code_sources')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sync_runs'))
    )
    op.create_index('ix_sync_runs_lookup', 'sync_runs', ['source_code', sa.literal_column('lower(area)'), sa.literal_column('started_at DESC')], unique=False)
    op.create_table('theaters',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('source_code', sa.String(length=32), nullable=False),
    sa.Column('external_id', sa.String(length=100), nullable=False),
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('address', sa.String(length=200), nullable=True),
    sa.Column('city', sa.String(length=100), nullable=True),
    sa.Column('state', sa.String(length=50), nullable=True),
    sa.Column('postal_code', sa.String(length=20), nullable=True),
    sa.Column('latitude', sa.Numeric(precision=9, scale=6), nullable=True),
    sa.Column('longitude', sa.Numeric(precision=9, scale=6), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('latitude IS NULL OR latitude BETWEEN -90 AND 90', name=op.f('ck_theaters_latitude_range')),
    sa.CheckConstraint('longitude IS NULL OR longitude BETWEEN -180 AND 180', name=op.f('ck_theaters_longitude_range')),
    sa.ForeignKeyConstraint(['source_code'], ['sources.code'], name=op.f('fk_theaters_source_code_sources')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_theaters')),
    sa.UniqueConstraint('source_code', 'external_id', name=op.f('uq_theaters_source_code_external_id'))
    )
    op.create_index('ix_theaters_city_state', 'theaters', [sa.literal_column('lower(city)'), 'state'], unique=False)
    op.create_index('ix_theaters_postal_code', 'theaters', ['postal_code'], unique=False)
    op.create_table('venue_sources',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('venue_id', sa.BigInteger(), nullable=False),
    sa.Column('source_code', sa.String(length=32), nullable=False),
    sa.Column('external_id', sa.String(length=100), nullable=False),
    sa.Column('url', sa.Text(), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['source_code'], ['sources.code'], name=op.f('fk_venue_sources_source_code_sources')),
    sa.ForeignKeyConstraint(['venue_id'], ['venues.id'], name=op.f('fk_venue_sources_venue_id_venues'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_venue_sources')),
    sa.UniqueConstraint('source_code', 'external_id', name=op.f('uq_venue_sources_source_code_external_id'))
    )
    op.create_index(op.f('ix_venue_sources_venue_id'), 'venue_sources', ['venue_id'], unique=False)
    op.create_table('event_performers',
    sa.Column('event_id', sa.BigInteger(), nullable=False),
    sa.Column('performer_id', sa.BigInteger(), nullable=False),
    sa.Column('billing_order', sa.SmallInteger(), server_default='1', nullable=False),
    sa.Column('is_headliner', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.CheckConstraint('billing_order >= 1', name=op.f('ck_event_performers_billing_order_positive')),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_event_performers_event_id_events'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['performer_id'], ['performers.id'], name=op.f('fk_event_performers_performer_id_performers'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('event_id', 'performer_id', name=op.f('pk_event_performers'))
    )
    op.create_index(op.f('ix_event_performers_performer_id'), 'event_performers', ['performer_id'], unique=False)
    op.create_table('event_sources',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('event_id', sa.BigInteger(), nullable=False),
    sa.Column('source_code', sa.String(length=32), nullable=False),
    sa.Column('external_id', sa.String(length=100), nullable=False),
    sa.Column('url', sa.Text(), nullable=True),
    sa.Column('sale_status', sa.String(length=16), server_default='unknown', nullable=False),
    sa.Column('fetched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("sale_status IN ('onsale', 'offsale', 'soldout', 'cancelled', 'unknown')", name=op.f('ck_event_sources_sale_status_valid')),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_event_sources_event_id_events'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_code'], ['sources.code'], name=op.f('fk_event_sources_source_code_sources')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_event_sources')),
    sa.UniqueConstraint('source_code', 'external_id', name=op.f('uq_event_sources_source_code_external_id'))
    )
    op.create_index(op.f('ix_event_sources_event_id'), 'event_sources', ['event_id'], unique=False)
    op.create_index(op.f('ix_event_sources_fetched_at'), 'event_sources', ['fetched_at'], unique=False)
    op.create_table('saved_items',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('event_id', sa.BigInteger(), nullable=True),
    sa.Column('movie_id', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('num_nonnulls(event_id, movie_id) = 1', name=op.f('ck_saved_items_exactly_one_target')),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_saved_items_event_id_events'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['movie_id'], ['movies.id'], name=op.f('fk_saved_items_movie_id_movies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_saved_items_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_saved_items')),
    sa.UniqueConstraint('user_id', 'event_id', name=op.f('uq_saved_items_user_id_event_id')),
    sa.UniqueConstraint('user_id', 'movie_id', name=op.f('uq_saved_items_user_id_movie_id'))
    )
    op.create_index('ix_saved_items_event_id', 'saved_items', ['event_id'], unique=False)
    op.create_index('ix_saved_items_movie_id', 'saved_items', ['movie_id'], unique=False)
    op.create_table('showtimes',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('theater_id', sa.BigInteger(), nullable=False),
    sa.Column('movie_id', sa.BigInteger(), nullable=False),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('format', sa.String(length=16), server_default='standard', nullable=False),
    sa.Column('source_code', sa.String(length=32), nullable=False),
    sa.Column('external_id', sa.String(length=100), nullable=True),
    sa.Column('booking_url', sa.Text(), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("format IN ('standard', '3d', 'imax', 'dolby')", name=op.f('ck_showtimes_format_valid')),
    sa.ForeignKeyConstraint(['movie_id'], ['movies.id'], name=op.f('fk_showtimes_movie_id_movies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_code'], ['sources.code'], name=op.f('fk_showtimes_source_code_sources')),
    sa.ForeignKeyConstraint(['theater_id'], ['theaters.id'], name=op.f('fk_showtimes_theater_id_theaters'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_showtimes')),
    sa.UniqueConstraint('theater_id', 'movie_id', 'starts_at', 'format', name=op.f('uq_showtimes_theater_id_movie_id_starts_at_format'))
    )
    op.create_index('ix_showtimes_movie_starts_at', 'showtimes', ['movie_id', 'starts_at'], unique=False)
    op.create_index('ix_showtimes_theater_starts_at', 'showtimes', ['theater_id', 'starts_at'], unique=False)
    op.create_table('ticket_listings',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('event_id', sa.BigInteger(), nullable=True),
    sa.Column('showtime_id', sa.BigInteger(), nullable=True),
    sa.Column('source_code', sa.String(length=32), nullable=False),
    sa.Column('min_price', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('max_price', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('currency', sa.String(length=3), server_default='USD', nullable=False),
    sa.Column('url', sa.Text(), nullable=True),
    sa.Column('fetched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name=op.f('ck_ticket_listings_currency_iso')),
    sa.CheckConstraint('max_price IS NULL OR max_price >= min_price', name=op.f('ck_ticket_listings_max_gte_min')),
    sa.CheckConstraint('min_price >= 0', name=op.f('ck_ticket_listings_min_price_nonneg')),
    sa.CheckConstraint('num_nonnulls(event_id, showtime_id) = 1', name=op.f('ck_ticket_listings_exactly_one_target')),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_ticket_listings_event_id_events'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['showtime_id'], ['showtimes.id'], name=op.f('fk_ticket_listings_showtime_id_showtimes'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_code'], ['sources.code'], name=op.f('fk_ticket_listings_source_code_sources')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ticket_listings'))
    )
    op.create_index('ix_ticket_listings_event_history', 'ticket_listings', ['event_id', 'showtime_id', 'source_code', sa.literal_column('fetched_at DESC'), sa.literal_column('id DESC')], unique=False, postgresql_include=['min_price', 'currency'])
    op.create_index('ix_ticket_listings_min_price', 'ticket_listings', ['min_price'], unique=False)
    op.create_index('ix_ticket_listings_showtime_history', 'ticket_listings', ['showtime_id', 'event_id', 'source_code', sa.literal_column('fetched_at DESC'), sa.literal_column('id DESC')], unique=False, postgresql_include=['min_price', 'currency'])
    op.create_table('orders',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('listing_id', sa.BigInteger(), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('unit_price', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=3), nullable=False),
    sa.Column('status', sa.String(length=16), server_default='confirmed', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name=op.f('ck_orders_currency_iso')),
    sa.CheckConstraint("status IN ('pending', 'confirmed', 'cancelled')", name=op.f('ck_orders_status_valid')),
    sa.CheckConstraint('quantity BETWEEN 1 AND 10', name=op.f('ck_orders_quantity_range')),
    sa.CheckConstraint('unit_price >= 0', name=op.f('ck_orders_unit_price_nonneg')),
    sa.ForeignKeyConstraint(['listing_id'], ['ticket_listings.id'], name=op.f('fk_orders_listing_id_ticket_listings'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_orders_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_orders'))
    )
    op.create_index(op.f('ix_orders_listing_id'), 'orders', ['listing_id'], unique=False)
    op.create_index(op.f('ix_orders_user_id'), 'orders', ['user_id'], unique=False)
    op.create_table('price_alerts',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('event_id', sa.BigInteger(), nullable=True),
    sa.Column('movie_id', sa.BigInteger(), nullable=True),
    sa.Column('target_price', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('currency', sa.String(length=3), server_default='USD', nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('triggered_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('triggered_listing_id', sa.BigInteger(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("currency ~ '^[A-Z]{3}$'", name=op.f('ck_price_alerts_currency_iso')),
    sa.CheckConstraint('(triggered_at IS NULL) = (triggered_listing_id IS NULL)', name=op.f('ck_price_alerts_trigger_fields_together')),
    sa.CheckConstraint('num_nonnulls(event_id, movie_id) = 1', name=op.f('ck_price_alerts_exactly_one_target')),
    sa.CheckConstraint('target_price > 0', name=op.f('ck_price_alerts_target_price_positive')),
    sa.ForeignKeyConstraint(['event_id'], ['events.id'], name=op.f('fk_price_alerts_event_id_events'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['movie_id'], ['movies.id'], name=op.f('fk_price_alerts_movie_id_movies'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['triggered_listing_id'], ['ticket_listings.id'], name=op.f('fk_price_alerts_triggered_listing_id_ticket_listings'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_price_alerts_user_id_users'), ondelete='CASCADE'),
    sa.UniqueConstraint('user_id', 'event_id', name=op.f('uq_price_alerts_user_id_event_id')),
    sa.UniqueConstraint('user_id', 'movie_id', name=op.f('uq_price_alerts_user_id_movie_id')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_price_alerts'))
    )
    op.create_index('ix_price_alerts_pending', 'price_alerts', ['event_id', 'movie_id'], unique=False, postgresql_where=sa.text('is_active AND triggered_at IS NULL'))
    op.create_index(op.f('ix_price_alerts_user_id'), 'price_alerts', ['user_id'], unique=False)
    op.execute(CURRENT_LISTINGS)
    sources = sa.table("sources", sa.column("code", sa.String(32)),
                       sa.column("name", sa.String(100)), sa.column("kind", sa.String(16)))
    op.bulk_insert(sources, SOURCES)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS current_listings")
    op.drop_index(op.f('ix_price_alerts_user_id'), table_name='price_alerts')
    op.drop_index('ix_price_alerts_pending', table_name='price_alerts', postgresql_where=sa.text('is_active AND triggered_at IS NULL'))
    op.drop_table('price_alerts')
    op.drop_index(op.f('ix_orders_user_id'), table_name='orders')
    op.drop_index(op.f('ix_orders_listing_id'), table_name='orders')
    op.drop_table('orders')
    op.drop_index('ix_ticket_listings_showtime_history', table_name='ticket_listings')
    op.drop_index('ix_ticket_listings_min_price', table_name='ticket_listings')
    op.drop_index('ix_ticket_listings_event_history', table_name='ticket_listings')
    op.drop_table('ticket_listings')
    op.drop_index('ix_showtimes_theater_starts_at', table_name='showtimes')
    op.drop_index('ix_showtimes_movie_starts_at', table_name='showtimes')
    op.drop_table('showtimes')
    op.drop_index('ix_saved_items_movie_id', table_name='saved_items')
    op.drop_index('ix_saved_items_event_id', table_name='saved_items')
    op.drop_table('saved_items')
    op.drop_index(op.f('ix_event_sources_fetched_at'), table_name='event_sources')
    op.drop_index(op.f('ix_event_sources_event_id'), table_name='event_sources')
    op.drop_table('event_sources')
    op.drop_index(op.f('ix_event_performers_performer_id'), table_name='event_performers')
    op.drop_table('event_performers')
    op.drop_index(op.f('ix_venue_sources_venue_id'), table_name='venue_sources')
    op.drop_table('venue_sources')
    op.drop_index('ix_theaters_postal_code', table_name='theaters')
    op.drop_index('ix_theaters_city_state', table_name='theaters')
    op.drop_table('theaters')
    op.drop_index('ix_sync_runs_lookup', table_name='sync_runs')
    op.drop_table('sync_runs')
    op.drop_index(op.f('ix_performer_sources_performer_id'), table_name='performer_sources')
    op.drop_table('performer_sources')
    op.drop_index(op.f('ix_movie_sources_movie_id'), table_name='movie_sources')
    op.drop_table('movie_sources')
    op.drop_index(op.f('ix_movie_genres_genre_id'), table_name='movie_genres')
    op.drop_table('movie_genres')
    op.drop_index('ix_events_venue_starts_at', table_name='events')
    op.drop_index(op.f('ix_events_starts_at'), table_name='events')
    op.drop_index(op.f('ix_events_category_id'), table_name='events')
    op.drop_table('events')
    op.drop_index('ix_venues_postal_code', table_name='venues')
    op.drop_index('ix_venues_city_state', table_name='venues')
    op.drop_table('venues')
    op.drop_index('uq_users_email_lower', table_name='users')
    op.drop_table('users')
    op.drop_table('sources')
    op.drop_index('ix_performers_name_lower', table_name='performers')
    op.drop_table('performers')
    op.drop_index('ix_movies_title_lower', table_name='movies')
    op.drop_index(op.f('ix_movies_release_date'), table_name='movies')
    op.drop_table('movies')
    op.drop_table('genres')
    op.drop_table('categories')
