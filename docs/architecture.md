# How the store fits together

```text
browser ──> web ──HTTP (API_URL)──> api ──> Postgres <── worker
                                     │          ▲
                                     └─ jobs ───┘
```

- `web` renders the storefront and checkout. It never reads the database:
  everything comes from `api`, whose contract is `apps/api/openapi.yaml`.
- `api` owns orders, carts and shipping quotes, and the database schema.
  Work that can wait (emails, stock updates) becomes a row in the `jobs`
  table.
- `worker` picks up jobs and runs them. It shares the database with `api`
  and changes only the tables its jobs name.

A change to the contract lands in `api` first; `web` follows in its own pull
request, merged after.
