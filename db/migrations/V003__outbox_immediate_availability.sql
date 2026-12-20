-- New outbox rows are available immediately, independent of the database clock; retries set an explicit
-- next_attempt_at. (The dispatcher compares against its own clock so tests and simulations stay
-- deterministic.)
ALTER TABLE outbox ALTER COLUMN next_attempt_at SET DEFAULT '1970-01-01T00:00:00Z';
