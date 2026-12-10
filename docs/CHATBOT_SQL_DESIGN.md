# MoneyWise text-to-SQL demo

The existing skill and local paths remain available. Set `CHAT_SQL_ENABLED=true` to let the guarded router propose SQL for open-ended analytical questions. This feature uses synthetic, allowlisted accounts with free-tier text consent. Explicit edits, confirmations and known privacy or policy responses stay local. Known budget formulas, goal estimates, subscription inactivity and help continue to use skills.

## Request and trust boundary

1. The chat endpoint authenticates the account, applies consent and usage limits, and redacts the question and recent user turns.
2. Gemini receives the four virtual schemas, examples, the existing skill index, server-computed IST period anchors, and redacted user text. It chooses SQL, skill, edit, or clarification. It receives no server ledger rows, transaction IDs, action tokens, or computed figures.
3. SQLGlot parses the PostgreSQL dialect. The server validates the tree and produces SQLite SQL from it. The parser is pinned and ships as a pure-Python wheel, approximately 800 KB compressed in this version. Cold-start impact on Vercel remains unmeasured. [SQLGlot package](https://pypi.org/project/sqlglot/30.26.0/)
4. A trusted SQLAlchemy query binds the authenticated user to each source query. The application copies only approved fields into a new, private in-memory SQLite connection for that request. The model's SQL executes on that connection. The application database and its credentials are outside the SQL execution connection. PostgreSQL is used as a source in production and SQLite as a source in local tests.
5. The snapshot connection enables query-only mode and a SQLite authorizer. The authorizer allows only selects, reads of the requested virtual tables and approved functions. It denies catalog reads, attaching other databases, extension loading and writes. The connection is closed after every request. This design uses neither PostgreSQL session variables nor temporary objects on a pooled production connection.
6. The server renders a scalar, an empty result or a table with at most 20 rows and a match count. INR amounts use Indian digit grouping. Only allowlisted synthetic users can see the SQL disclosure when `CHAT_SQL_DISCLOSURE_ENABLED=true`. Model outputs and synthetic rows are absent from application logs.

## Virtual schemas

| Virtual table | Fields and interpretation |
| --- | --- |
| `my_transactions` | `amount_inr`, `direction` (debit or credit), `bucket`, `category`, `merchant_label`, `txn_date`, `txn_month` (YYYY-MM), `txn_week_start` (Monday), `txn_year`, and `is_recurring` (0 or 1). Excludes investment holdings and future-dated rows. Merchant labels may be absent. The table contains both inflows and expenses. Use a direction filter when the question calls for one. |
| `my_subscriptions` | `name`, `cost_inr`, `billing_day`, and `last_used_date` from tracked subscriptions. This table omits the inferred recurring items and the inactivity rule used by the skill. |
| `my_goals` | `name`, `target_inr`, `linked_split_percent`, and `created_date`. Contribution matching, observed savings, and ETA live in the goal skill. |
| `my_budget_profile` | `base_income_inr`, `needs_percent`, `wants_percent`, and `savings_percent`. Effective income, allocations, pace and dashboard available balance live in application logic. |

No view exposes raw bank messages, account identifiers, row IDs, credentials, audit information or categorization internals. A sanitized merchant label can still contain instruction-like language. It is stored as a bound value, rendered as text, and excluded from the provider context. Existing capture dates may be derived in UTC near midnight while chat period boundaries are IST. This change preserves the stored date.

## Validation and limits

- Allow one SELECT with at most two non-recursive CTEs. The AST allowlist blocks joins, subqueries, set operations, locks, DDL, writes, unapproved functions, catalogs, comments and multiple statements. The input is capped at 2,000 characters and 180 AST nodes. Unsupported syntax yields a fixed rejection code. Missing LIMIT defaults to 20. Invalid or excessive explicit limits are rejected.
- A source with more than 5,000 qualifying rows falls back. The in-memory query and result count share a 250 ms execution budget inside the existing ten-second request deadline. The database-source fetch remains subject to the app connection's existing limits.
- The route uses the existing atomic provider reservation and shared ten-call rolling-day cap. Hydrogen uses at most five SQL-router calls per rolling minute. One repair can run when the budget leaves two calls in reserve and time remains. Its only new information is a fixed rejection code. There is no model phrasing call. If the query still fails, the existing local skills and clarification remain available.
- The logged fields are route, validation or fixed rejection code, rows, latency and attempt count. Attempt count includes a reservation attempt that may be skipped for quota. Provider usage records remain the source for actual outbound call counts.

## Rollout and verification

No production database role, grants, URL, or Alembic migration is needed. The Alembic head stays `0006_chat_category_edit`. Keep the flag off for a normal deployment. For the synthetic demo, retain the existing Gemini and consent settings and add `CHAT_SQL_ENABLED=true`. Set `GEMINI_SQL_MODEL=gemini-3.5-flash-lite` or omit it to use the configured chat model. Optionally enable `CHAT_SQL_DISCLOSURE_ENABLED=true`. Keep public chat disabled.

Run the full suite with disposable SQLite and report pytest skips explicitly. For the optional Postgres source integration, provision an empty disposable database named `moneywise_sql_test` and enter its URL privately in a local shell. The test uses a temporary table, rolls back, and needs no migrations. Delete the disposable database after testing.

```bash
(
  set +x
  read -r -s -p 'Disposable PostgreSQL URL: ' MONEYWISE_SQL_TEST_POSTGRES_URL
  printf '\n'
  export MONEYWISE_SQL_TEST_POSTGRES_URL
  .venv/wsl/bin/python -m pytest backend/tests/test_chat_sql_postgres.py -rs
)
```

Run the live SQL smoke test locally with a synthetic-only free-tier project. It uses disposable seeded SQLite and the demo's provider cap. It stops on provider failure or HTTP 429 and reports call counts. Resume at a printed case number with `--sql-start-at N`. Live semantic accuracy and the proposed 90%/2% targets require a separate held-out benchmark with repeated live runs.

```bash
(
  set +x
  read -r -s -p 'Synthetic free-tier Gemini key: ' GEMINI_API_KEY
  printf '\n'
  export GEMINI_API_KEY
  .venv/wsl/bin/python -m backend.chat_demo --evaluate-sql
)
```
