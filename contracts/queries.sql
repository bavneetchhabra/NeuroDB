-- SQLAlchemy named binds. Assemble the CTE plus exactly one fixed SELECT by template ID.
-- The base marks the observed state at any version. Preview scenarios get an isolated overlay.
WITH base AS (
  SELECT c.payment_id, c.merchant, c.amount_paise, c.captured_at, o.city
  FROM capture c
  LEFT JOIN resolution r ON r.dataset_id=c.dataset_id AND r.payment_id=c.payment_id
    AND r.version_no=:version_no
  JOIN store_order o ON o.dataset_id=c.dataset_id
    AND o.order_id=COALESCE(r.assigned_order_id,c.observed_order_id)
  WHERE c.dataset_id=:dataset_id AND NOT COALESCE(r.excluded,false)
    AND c.captured_at >= :start_utc AND c.captured_at < :end_utc
)
-- Q1. One city's captured amount.
SELECT COALESCE(SUM(amount_paise),0) AS total_paise FROM base WHERE city=:city;
-- Q2. Use the same CTE before this SELECT. Report grouped by order city.
SELECT city,COUNT(*) AS captures,SUM(amount_paise) AS total_paise
FROM base GROUP BY city ORDER BY city;
-- Q3. Use the same CTE before this SELECT. A merchant's linked capture ledger.
SELECT payment_id,captured_at,city,amount_paise FROM base
WHERE merchant=:merchant ORDER BY captured_at,payment_id;
