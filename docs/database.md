# ReelShelf database design

## Users

One row represents one registered user.

| Column | PostgreSQL type | Rules |
|---|---|---|
| id | uuid | Primary key |
| username | text | Required, unique; store the normalized username |
| password_hash | text | Required |
| created_at | timestamptz | Required |

## Watchlist entries

One row represents one entry in one user's personal watchlist.

| Column | PostgreSQL type | Rules |
|---|---|---|
| id | uuid | Primary key |
| user_id | uuid | Required; foreign key to users.id |
| title | text | Required |
| release_year | integer | Optional |
| status | text | Required; allowed values: planned, watched |
| rating | integer | Optional |
| created_at | timestamptz | Required |
| updated_at | timestamptz | Required |

A user can own multiple entries. Titles may repeat across users.
An entry without a rating is excluded from the average rating.

## Refresh sessions

One row records the state of one issued refresh token.

| Column | PostgreSQL type | Rules |
|---|---|---|
| jti | uuid | Primary key |
| family_id | uuid | Required; shared by tokens from the same login and its rotations |
| user_id | uuid | Required; foreign key to users.id |
| expires_at | timestamptz | Required |
| used_at | timestamptz | Optional; set when the token is consumed |
| revoked_at | timestamptz | Optional; set when the token is revoked |

## Query results

EntryPage is built from the filtered entries and their total count.
EntrySummary is calculated from the owner's entries.

## Schema migrations

Run `uv run --locked alembic upgrade head` from the repository root
to apply pending migrations to the configured database.
Use `uv run --locked alembic current` to see its applied revision.

Migration files live in `migrations/versions/`. Review generated upgrade
and downgrade operations before committing. Verify downgrades on a
disposable database because dropping a table also removes its rows.