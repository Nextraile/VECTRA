-- VECTRA PostgreSQL schema.
-- Executed automatically by the postgres container on first initialization
-- via /docker-entrypoint-initdb.d/01-init.sql, and lazily by the backend
-- (idempotently) so existing volumes receive new tables too.

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'admin'
        CHECK (role IN ('admin', 'superadmin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS question_logs (
    id BIGSERIAL PRIMARY KEY,
    question TEXT UNIQUE NOT NULL,
    confidence VARCHAR(10) NOT NULL
        CHECK (confidence IN ('confident', 'unsure')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_question_logs_confidence_created_at
    ON question_logs (confidence, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_question_logs_created_at
    ON question_logs (created_at DESC);

CREATE TABLE IF NOT EXISTS answer_stats (
    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    confident_count BIGINT NOT NULL DEFAULT 0 CHECK (confident_count >= 0),
    unsure_count BIGINT NOT NULL DEFAULT 0 CHECK (unsure_count >= 0),
    total_count BIGINT NOT NULL DEFAULT 0 CHECK (total_count >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO answer_stats (id) VALUES (1)
ON CONFLICT (id) DO NOTHING;
