BEGIN;
ALTER TABLE orders ADD COLUMN payment_method text NOT NULL DEFAULT 'online'
  CHECK (payment_method IN ('online','counter'));
-- Block Supabase's public Data API; the FastAPI connection (table owner) is unaffected.
DO $$ DECLARE t text; BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
  END LOOP;
END $$;
COMMIT;
