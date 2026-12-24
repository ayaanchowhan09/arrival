BEGIN;
CREATE TYPE order_status AS ENUM ('payment_pending','awaiting_acceptance','accepted','scheduled',
 'preparing','ready','completed','rejected','cancelled','refund_pending','refunded');

CREATE TABLE users (
 id uuid PRIMARY KEY,               -- Supabase auth user id
 name text, phone text UNIQUE,
 is_admin boolean NOT NULL DEFAULT false,
 created_at timestamptz NOT NULL DEFAULT now());

CREATE TABLE restaurants (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 name text NOT NULL, address text NOT NULL,
 latitude double precision NOT NULL CHECK (latitude BETWEEN -90 AND 90),
 longitude double precision NOT NULL CHECK (longitude BETWEEN -180 AND 180),
 cuisines text[] NOT NULL DEFAULT '{}',
 verified_at timestamptz,
 accepting_orders boolean NOT NULL DEFAULT false,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX ON restaurants (latitude, longitude) WHERE verified_at IS NOT NULL;
CREATE INDEX ON restaurants USING gin (cuisines);

CREATE TABLE restaurant_staff (
 restaurant_id uuid REFERENCES restaurants, user_id uuid REFERENCES users,
 role text NOT NULL CHECK (role IN ('owner','staff')),
 PRIMARY KEY (restaurant_id, user_id));
CREATE INDEX ON restaurant_staff (user_id);

CREATE TABLE operating_hours (
 restaurant_id uuid REFERENCES restaurants,
 weekday smallint CHECK (weekday BETWEEN 0 AND 6),
 opens time NOT NULL, closes time NOT NULL,  -- closes < opens means past midnight (IST)
 PRIMARY KEY (restaurant_id, weekday, opens));

CREATE TABLE kitchen_stations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 restaurant_id uuid NOT NULL REFERENCES restaurants,
 name text NOT NULL, capacity int NOT NULL CHECK (capacity > 0),
 UNIQUE (id, restaurant_id));

CREATE TABLE menu_categories (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 restaurant_id uuid NOT NULL REFERENCES restaurants,
 name text NOT NULL, position int NOT NULL DEFAULT 0,
 UNIQUE (id, restaurant_id));

CREATE TABLE menu_items (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 restaurant_id uuid NOT NULL, category_id uuid NOT NULL, station_id uuid NOT NULL,
 name text NOT NULL,
 price_paise int NOT NULL CHECK (price_paise >= 0),
 base_prep_seconds int NOT NULL CHECK (base_prep_seconds > 0),
 batch_size int NOT NULL DEFAULT 1 CHECK (batch_size > 0),
 options jsonb NOT NULL DEFAULT '[]',   -- customisation groups, validated by the API
 available boolean NOT NULL DEFAULT true,
 UNIQUE (id, restaurant_id),
 FOREIGN KEY (category_id, restaurant_id) REFERENCES menu_categories (id, restaurant_id),
 FOREIGN KEY (station_id, restaurant_id) REFERENCES kitchen_stations (id, restaurant_id));
CREATE INDEX ON menu_items (restaurant_id, category_id);

CREATE TABLE orders (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 restaurant_id uuid NOT NULL REFERENCES restaurants,
 customer_id uuid NOT NULL REFERENCES users,
 status order_status NOT NULL DEFAULT 'payment_pending',
 version int NOT NULL DEFAULT 1,        -- optimistic locking
 total_paise int NOT NULL CHECK (total_paise > 0),
 requested_ready_at timestamptz NOT NULL,
 estimated_ready_at timestamptz NOT NULL,
 hold_expires_at timestamptz,
 idempotency_key text NOT NULL, request_hash text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (customer_id, idempotency_key),
 UNIQUE (id, restaurant_id));
CREATE INDEX ON orders (restaurant_id, status, estimated_ready_at);
CREATE INDEX ON orders (customer_id, created_at DESC);

CREATE FUNCTION keep_requested_time() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.requested_ready_at <> OLD.requested_ready_at THEN
  RAISE EXCEPTION 'requested_ready_at is immutable';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER orders_requested_time BEFORE UPDATE ON orders
 FOR EACH ROW EXECUTE FUNCTION keep_requested_time();

CREATE TABLE order_items (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 order_id uuid NOT NULL, restaurant_id uuid NOT NULL, menu_item_id uuid NOT NULL,
 name text NOT NULL, unit_price_paise int NOT NULL,  -- snapshot at purchase
 quantity int NOT NULL CHECK (quantity > 0),
 selected_options jsonb NOT NULL DEFAULT '[]',
 FOREIGN KEY (order_id, restaurant_id) REFERENCES orders (id, restaurant_id),
 FOREIGN KEY (menu_item_id, restaurant_id) REFERENCES menu_items (id, restaurant_id));
CREATE INDEX ON order_items (order_id);

CREATE TABLE order_status_history (
 id bigserial PRIMARY KEY, order_id uuid NOT NULL REFERENCES orders,
 from_status order_status, to_status order_status NOT NULL,
 actor_id uuid REFERENCES users, reason text,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX ON order_status_history (order_id);

CREATE TABLE payments (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 order_id uuid NOT NULL REFERENCES orders,
 razorpay_order_id text NOT NULL UNIQUE, razorpay_payment_id text UNIQUE,
 amount_paise int NOT NULL CHECK (amount_paise > 0),
 status text NOT NULL CHECK (status IN ('created','captured','failed')),
 created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX ON payments (order_id);

CREATE TABLE refunds (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 payment_id uuid NOT NULL REFERENCES payments,
 razorpay_refund_id text UNIQUE, idempotency_key text NOT NULL UNIQUE,
 amount_paise int NOT NULL CHECK (amount_paise > 0),
 status text NOT NULL CHECK (status IN ('pending','processed','failed')),
 created_at timestamptz NOT NULL DEFAULT now());

CREATE TABLE webhook_events (
 provider text, event_id text, payload jsonb NOT NULL, processed_at timestamptz,
 PRIMARY KEY (provider, event_id));

CREATE TABLE pos_integrations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 restaurant_id uuid NOT NULL REFERENCES restaurants,
 provider text NOT NULL, encrypted_credentials bytea NOT NULL,
 enabled boolean NOT NULL DEFAULT false,
 UNIQUE (restaurant_id, provider));

CREATE TABLE offline_orders (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 restaurant_id uuid NOT NULL REFERENCES restaurants,
 source text NOT NULL, external_id text NOT NULL,
 status text NOT NULL CHECK (status IN ('queued','preparing','ready','cancelled')),
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (restaurant_id, source, external_id),
 UNIQUE (id, restaurant_id));

CREATE TABLE preparation_jobs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 restaurant_id uuid NOT NULL, station_id uuid NOT NULL,
 order_id uuid, offline_order_id uuid, menu_item_id uuid NOT NULL,
 quantity int NOT NULL CHECK (quantity > 0),
 duration_seconds int NOT NULL CHECK (duration_seconds > 0),
 planned_start timestamptz NOT NULL,
 actual_start timestamptz, actual_ready timestamptz,
 cancelled_at timestamptz,
 CHECK (num_nonnulls(order_id, offline_order_id) = 1),
 CHECK (actual_ready IS NULL OR (actual_start IS NOT NULL AND actual_ready >= actual_start)),
 FOREIGN KEY (station_id, restaurant_id) REFERENCES kitchen_stations (id, restaurant_id),
 FOREIGN KEY (menu_item_id, restaurant_id) REFERENCES menu_items (id, restaurant_id),
 FOREIGN KEY (order_id, restaurant_id) REFERENCES orders (id, restaurant_id),
 FOREIGN KEY (offline_order_id, restaurant_id) REFERENCES offline_orders (id, restaurant_id));
CREATE INDEX ON preparation_jobs (station_id, planned_start)
 WHERE actual_ready IS NULL AND cancelled_at IS NULL;

CREATE TABLE preparation_history (
 job_id uuid PRIMARY KEY REFERENCES preparation_jobs,
 queue_depth int NOT NULL, estimated_seconds int NOT NULL, actual_seconds int NOT NULL);

CREATE TABLE notifications (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 user_id uuid NOT NULL REFERENCES users, order_id uuid REFERENCES orders,
 dedupe_key text NOT NULL UNIQUE, body text NOT NULL,
 sent_at timestamptz, created_at timestamptz NOT NULL DEFAULT now());
COMMIT;
