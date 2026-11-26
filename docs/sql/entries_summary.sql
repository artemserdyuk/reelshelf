SELECT
    count(*) AS total,
    count(*) FILTER (WHERE status = 'planned') AS planned,
    count(*) FILTER (WHERE status = 'watched') AS watched,
    avg(rating) AS average_rating
FROM watchlist_entries
WHERE user_id = :owner_id