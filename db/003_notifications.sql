BEGIN;
CREATE TABLE device_tokens (
 token text PRIMARY KEY,
 user_id uuid NOT NULL REFERENCES users,
 updated_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX ON device_tokens (user_id);
ALTER TABLE device_tokens ENABLE ROW LEVEL SECURITY;

-- One notification per order status, whichever code path changed it.
CREATE FUNCTION queue_status_notification() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE msg text;
BEGIN
 msg := CASE NEW.status
  WHEN 'scheduled' THEN 'accepted your order'
  WHEN 'preparing' THEN 'is preparing your order'
  WHEN 'ready' THEN 'has your order ready for pickup'
  WHEN 'rejected' THEN 'could not accept your order'
  WHEN 'cancelled' THEN 'order was cancelled'
  WHEN 'refunded' THEN 'order was refunded' END;
 IF msg IS NOT NULL AND NEW.status <> OLD.status THEN
  INSERT INTO notifications(user_id, order_id, dedupe_key, body)
  SELECT NEW.customer_id, NEW.id, NEW.id || ':' || NEW.status, r.name || ': ' || msg
  FROM restaurants r WHERE r.id = NEW.restaurant_id
  ON CONFLICT (dedupe_key) DO NOTHING;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER orders_notify AFTER UPDATE OF status ON orders
 FOR EACH ROW EXECUTE FUNCTION queue_status_notification();
COMMIT;
