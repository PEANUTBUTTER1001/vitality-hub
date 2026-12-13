CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS venues (
    id text PRIMARY KEY, doc jsonb NOT NULL, raw jsonb NOT NULL,
    words text NOT NULL, priority int NOT NULL, lat float8, lng float8,
    point geography(Point,4326)
);
CREATE INDEX IF NOT EXISTS venue_words ON venues USING gin(words gin_trgm_ops);
CREATE INDEX IF NOT EXISTS venue_geo ON venues USING gist(point);
ALTER TABLE venues ADD COLUMN IF NOT EXISTS concepts vector(16);
CREATE TABLE IF NOT EXISTS refresh_state (
    singleton boolean PRIMARY KEY CHECK(singleton),
    updated timestamptz NOT NULL, origin text NOT NULL, counts integer[] NOT NULL
);
