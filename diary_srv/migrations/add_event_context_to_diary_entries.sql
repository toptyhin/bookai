-- Add event_context column to diary_entries (excerpt from book describing the event)
-- Run: psql -U postgres -d diary -f migrations/add_event_context_to_diary_entries.sql
ALTER TABLE diary_entries ADD COLUMN IF NOT EXISTS event_context TEXT;
