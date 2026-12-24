\set ON_ERROR_STOP on
BEGIN;
INSERT INTO users(id) VALUES ('00000000-0000-0000-0000-000000000001');
INSERT INTO restaurants(id,name,address,latitude,longitude)
 VALUES ('00000000-0000-0000-0000-00000000000a','Test','Pune',18.5,73.8);
INSERT INTO orders(restaurant_id,customer_id,total_paise,requested_ready_at,estimated_ready_at,idempotency_key,request_hash)
 VALUES ('00000000-0000-0000-0000-00000000000a','00000000-0000-0000-0000-000000000001',100,now(),now(),'k1','h');
DO $$ BEGIN
 BEGIN UPDATE orders SET requested_ready_at = now() + interval '1 hour';
  RAISE 'FAIL: requested time changed';
 EXCEPTION WHEN raise_exception THEN
  IF SQLERRM LIKE 'FAIL%' THEN RAISE; END IF; END;
 BEGIN INSERT INTO orders(restaurant_id,customer_id,total_paise,requested_ready_at,estimated_ready_at,idempotency_key,request_hash)
  SELECT restaurant_id,customer_id,100,now(),now(),'k1','h' FROM orders;
  RAISE 'FAIL: duplicate order';
 EXCEPTION WHEN unique_violation THEN NULL; END;
END $$;
ROLLBACK;
\echo constraint tests passed
