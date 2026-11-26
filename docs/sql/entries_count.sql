SELECT count(*) AS total
FROM watchlist_entries
WHERE user_id = :owner_id
  AND status = :status