-- Read-only teaching queries. Use the guarded isolated test database, never private credentials in SQL.
BEGIN TRANSACTION READ ONLY;

-- INNER JOIN: actual role grants; COUNT does not disclose account identities.
SELECT r.code, count(*) AS grants
FROM roles r INNER JOIN user_roles ur ON ur.role_id = r.id
GROUP BY r.code HAVING count(*) > 0;

-- LEFT/RIGHT JOIN: retain catalog roles even when no synthetic account has a grant.
SELECT r.code, count(ur.user_id) AS grants
FROM roles r LEFT JOIN user_roles ur ON ur.role_id = r.id GROUP BY r.code ORDER BY r.code;
SELECT r.code, count(ur.user_id) AS grants
FROM user_roles ur RIGHT JOIN roles r ON ur.role_id = r.id GROUP BY r.code ORDER BY r.code;

-- FULL OUTER JOIN: catalog/grant reconciliation; FKs prohibit orphan grants.
SELECT count(*) FILTER (WHERE r.id IS NULL) AS orphan_grants,
       count(*) FILTER (WHERE ur.user_id IS NULL) AS roles_without_grants
FROM roles r FULL OUTER JOIN user_roles ur ON ur.role_id = r.id;

-- CTE and window function: published product versions, independent of customer data.
WITH versions AS (
  SELECT code, version, status,
         row_number() OVER (PARTITION BY code ORDER BY version DESC) AS version_rank
  FROM loan_products
)
SELECT code, version FROM versions WHERE status='PUBLISHED' AND version_rank=1 ORDER BY code;

-- Subquery and aggregation: unknown policy references should never exist.
SELECT count(*) AS executions_without_policy
FROM decision_executions e
WHERE NOT EXISTS (SELECT 1 FROM decision_policies p WHERE p.id=e.policy_id);

-- Index/view catalogs. Presence is not measured workload performance or a recovery demonstration.
SELECT tablename, indexname FROM pg_indexes WHERE schemaname='public' ORDER BY tablename,indexname;
SELECT viewname FROM pg_views WHERE schemaname='public' ORDER BY viewname;
EXPLAIN (FORMAT JSON) SELECT id FROM loan_applications WHERE application_number='QA-NONEXISTENT';

ROLLBACK;
