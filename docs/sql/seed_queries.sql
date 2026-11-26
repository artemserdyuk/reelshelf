INSERT INTO users (id, username, password_hash, created_at)
SELECT
    md5('bench-user-' || n)::uuid,
    'bench-' || n,
    'benchmark-only',
    timestamptz '2026-01-01 00:00:00+00'
FROM generate_series(1, 100) AS u(n);

INSERT INTO watchlist_entries (
    id, user_id, title, release_year, status, rating, created_at, updated_at
)
SELECT
    md5('bench-entry-' || u || '-' || n)::uuid,
    md5('bench-user-' || u)::uuid,
    'Film ' || n,
    2000,
    CASE WHEN n % 2 = 0 THEN 'watched' ELSE 'planned' END,
    CASE WHEN n % 4 = 0 THEN 8 ELSE NULL END,
    timestamptz '2026-01-01 00:00:00+00' + (n / 2) * interval '1 minute',
    timestamptz '2026-01-01 00:00:00+00' + (n / 2) * interval '1 minute'
FROM generate_series(1, 100) AS owners(u)
CROSS JOIN generate_series(1, 200) AS films(n);

INSERT INTO refresh_sessions (jti, family_id, user_id, expires_at, used_at, revoked_at)
SELECT
    md5('bench-token-' || u || '-' || n)::uuid,
    md5('bench-family-' || u)::uuid,
    md5('bench-user-' || u)::uuid,
    timestamptz '2030-01-01 00:00:00+00',
    NULL,
    CASE WHEN n = 1 THEN timestamptz '2026-01-02 00:00:00+00' ELSE NULL END
FROM generate_series(1, 100) AS owners(u)
CROSS JOIN generate_series(1, 20) AS tokens(n);

ANALYZE users;
ANALYZE watchlist_entries;
ANALYZE refresh_sessions;