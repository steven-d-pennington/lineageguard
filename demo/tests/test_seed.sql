DO $$
BEGIN
  IF (SELECT count(*) FROM commerce.orders) <> 12 THEN
    RAISE EXCEPTION 'Expected 12 seeded orders';
  END IF;
  IF (SELECT count(*) FROM commerce.customers) <> 6 THEN
    RAISE EXCEPTION 'Expected 6 seeded customers';
  END IF;
END $$;
