-- Enable PostGIS and pgvector extensions for geospatial and semantic search.
-- Note: For pgvector in production or local Docker, either use an image with
-- both postgis + pgvector (e.g. ankane/pgvector + postgis) or install postgresql-16-pgvector.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS vector;
EXCEPTION
    WHEN undefined_file THEN
        RAISE NOTICE 'pgvector extension binary not installed in base image; skipping CREATE EXTENSION vector.';
END
$$;
