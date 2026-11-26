SELECT id, user_id, title, release_year, status, rating, created_at, updated_at
FROM watchlist_entries
WHERE user_id = :owner_id
  AND status = :status
ORDER BY created_at DESC, id DESC
LIMIT :page_size OFFSET :page_offset