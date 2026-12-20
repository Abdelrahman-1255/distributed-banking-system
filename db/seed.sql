-- Sample data: 50 customers, each with 2 accounts holding 10,000.00 EGP.
-- Total money in the system = 100 accounts * 10,000 = 1,000,000.00.
-- The load test checks that this total never changes (money is never created
-- or lost, no matter how many transfers run concurrently or retry).
USE bank;

INSERT INTO customers (full_name, email)
SELECT 'Customer ' || i, 'customer' || i || '@bank.example'
FROM generate_series(1, 50) AS g(i)
ON CONFLICT (email) DO NOTHING;

INSERT INTO accounts (customer_id, currency, balance)
SELECT c.id, 'EGP', 10000.00
FROM customers AS c, generate_series(1, 2)
WHERE NOT EXISTS (SELECT 1 FROM accounts AS a WHERE a.customer_id = c.id);
