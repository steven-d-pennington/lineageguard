CREATE SCHEMA commerce;

CREATE TABLE commerce.customers (
  customer_id bigint PRIMARY KEY,
  customer_name text NOT NULL,
  email text NOT NULL UNIQUE,
  created_at timestamptz NOT NULL
);

CREATE TABLE commerce.products (
  product_id bigint PRIMARY KEY,
  product_name text NOT NULL,
  unit_price numeric(12,2) NOT NULL CHECK (unit_price >= 0)
);

CREATE TABLE commerce.orders (
  order_id bigint PRIMARY KEY,
  customer_id bigint NOT NULL REFERENCES commerce.customers(customer_id),
  product_id bigint NOT NULL REFERENCES commerce.products(product_id),
  order_total numeric(12,2) NOT NULL CHECK (order_total >= 0),
  status text NOT NULL,
  created_at timestamptz NOT NULL
);

CREATE TABLE commerce.payments (
  payment_id bigint PRIMARY KEY,
  order_id bigint NOT NULL UNIQUE REFERENCES commerce.orders(order_id),
  amount numeric(12,2) NOT NULL CHECK (amount >= 0),
  payment_status text NOT NULL,
  paid_at timestamptz NOT NULL
);

CREATE TABLE commerce.shipments (
  shipment_id bigint PRIMARY KEY,
  order_id bigint NOT NULL UNIQUE REFERENCES commerce.orders(order_id),
  shipment_status text NOT NULL,
  shipped_at timestamptz
);

INSERT INTO commerce.customers (customer_id, customer_name, email, created_at) VALUES
  (1, 'Ada Lovelace', 'ada@northstar.example', '2025-01-01 09:00:00+00'),
  (2, 'Grace Hopper', 'grace@northstar.example', '2025-01-02 09:00:00+00'),
  (3, 'Katherine Johnson', 'katherine@northstar.example', '2025-01-03 09:00:00+00'),
  (4, 'Margaret Hamilton', 'margaret@northstar.example', '2025-01-04 09:00:00+00'),
  (5, 'Annie Easley', 'annie@northstar.example', '2025-01-05 09:00:00+00'),
  (6, 'Mary Jackson', 'mary@northstar.example', '2025-01-06 09:00:00+00');

INSERT INTO commerce.products (product_id, product_name, unit_price) VALUES
  (1, 'Orion Notebook', 24.00),
  (2, 'Atlas Pen', 8.50),
  (3, 'Nova Mug', 15.00),
  (4, 'Pioneer Tote', 32.00),
  (5, 'Beacon Lamp', 48.00),
  (6, 'Summit Clock', 60.00);

INSERT INTO commerce.orders (order_id, customer_id, product_id, order_total, status, created_at) VALUES
  (101, 1, 1, 24.00, 'completed', '2025-02-01 10:00:00+00'),
  (102, 2, 2, 17.00, 'completed', '2025-02-01 11:00:00+00'),
  (103, 3, 3, 15.00, 'completed', '2025-02-02 10:00:00+00'),
  (104, 4, 4, 32.00, 'completed', '2025-02-02 11:00:00+00'),
  (105, 5, 5, 48.00, 'completed', '2025-02-03 10:00:00+00'),
  (106, 6, 6, 60.00, 'completed', '2025-02-03 11:00:00+00'),
  (107, 1, 2, 8.50, 'completed', '2025-02-04 10:00:00+00'),
  (108, 2, 3, 30.00, 'completed', '2025-02-04 11:00:00+00'),
  (109, 3, 4, 64.00, 'completed', '2025-02-05 10:00:00+00'),
  (110, 4, 5, 48.00, 'completed', '2025-02-05 11:00:00+00'),
  (111, 5, 6, 60.00, 'completed', '2025-02-06 10:00:00+00'),
  (112, 6, 1, 24.00, 'completed', '2025-02-06 11:00:00+00');

INSERT INTO commerce.payments (payment_id, order_id, amount, payment_status, paid_at) VALUES
  (201, 101, 24.00, 'paid', '2025-02-01 10:05:00+00'),
  (202, 102, 17.00, 'paid', '2025-02-01 11:05:00+00'),
  (203, 103, 15.00, 'paid', '2025-02-02 10:05:00+00'),
  (204, 104, 32.00, 'paid', '2025-02-02 11:05:00+00'),
  (205, 105, 48.00, 'paid', '2025-02-03 10:05:00+00'),
  (206, 106, 60.00, 'paid', '2025-02-03 11:05:00+00'),
  (207, 107, 8.50, 'paid', '2025-02-04 10:05:00+00'),
  (208, 108, 30.00, 'paid', '2025-02-04 11:05:00+00'),
  (209, 109, 64.00, 'paid', '2025-02-05 10:05:00+00'),
  (210, 110, 48.00, 'paid', '2025-02-05 11:05:00+00'),
  (211, 111, 60.00, 'paid', '2025-02-06 10:05:00+00'),
  (212, 112, 24.00, 'paid', '2025-02-06 11:05:00+00');

INSERT INTO commerce.shipments (shipment_id, order_id, shipment_status, shipped_at) VALUES
  (301, 101, 'shipped', '2025-02-01 12:00:00+00'),
  (302, 102, 'shipped', '2025-02-01 13:00:00+00'),
  (303, 103, 'shipped', '2025-02-02 12:00:00+00'),
  (304, 104, 'shipped', '2025-02-02 13:00:00+00'),
  (305, 105, 'shipped', '2025-02-03 12:00:00+00'),
  (306, 106, 'shipped', '2025-02-03 13:00:00+00'),
  (307, 107, 'shipped', '2025-02-04 12:00:00+00'),
  (308, 108, 'shipped', '2025-02-04 13:00:00+00'),
  (309, 109, 'shipped', '2025-02-05 12:00:00+00'),
  (310, 110, 'shipped', '2025-02-05 13:00:00+00'),
  (311, 111, 'shipped', '2025-02-06 12:00:00+00'),
  (312, 112, 'shipped', '2025-02-06 13:00:00+00');
