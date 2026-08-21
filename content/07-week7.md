<div class="page-break"></div>

# Week 7 — Databases: `database/sql`, pgx, sqlc

Coming from JPA, the biggest adjustment is cultural: **most production Go teams do not use an ORM.** They write SQL and generate type-safe Go from it. This is not primitivism; it is a deliberate trade that Go's error-handling and struct-scanning style makes pleasant.

## 7.1 The options, ranked by how often you'll see them

| Tool | Java analogue | Best for | Trade-off |
|---|---|---|---|
| **`database/sql` + `pgx`** | raw JDBC | full control, drivers, pooling | manual scanning is verbose |
| **`sqlc`** | jOOQ codegen / MyBatis generator | **the modern default** — write SQL, get typed Go | needs a schema at build time |
| **`sqlx`** | Spring `JdbcTemplate` | light struct scanning over `database/sql` | still hand-written SQL strings |
| **`pgx` native** | Postgres-specific driver | max Postgres performance, `COPY`, LISTEN/NOTIFY | Postgres only |
| **GORM** | Hibernate/JPA | CRUD-heavy apps, fast prototyping | magic, N+1s, reflection cost |
| **ent** | JPA metamodel + criteria | graph-shaped domains, codegen | strong opinions, learning curve |
| **Bun / SQLBoiler** | jOOQ / MyBatis | query-builder ergonomics | smaller communities |

**Recommendation for a Java developer:** learn `database/sql` this week so you understand what everything else wraps, then adopt **sqlc + pgx** for the capstone. Read the GORM section in Week 8 so you can work in a codebase that uses it — but reach for it only when your app really is CRUD-shaped.

## 7.2 `database/sql` — JDBC, essentially

```go
import (
	"database/sql"
	_ "github.com/jackc/pgx/v5/stdlib"   // blank import registers the driver
)

db, err := sql.Open("pgx", os.Getenv("DATABASE_URL"))
if err != nil {
	return fmt.Errorf("open db: %w", err)
}
defer db.Close()

// sql.Open does NOT connect. Verify eagerly:
ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
defer cancel()
if err := db.PingContext(ctx); err != nil {
	return fmt.Errorf("ping db: %w", err)
}

// Pool settings — this IS your HikariCP configuration
db.SetMaxOpenConns(25)                  // maximumPoolSize
db.SetMaxIdleConns(25)                  // keep equal to MaxOpenConns to avoid churn
db.SetConnMaxLifetime(5 * time.Minute)  // maxLifetime
db.SetConnMaxIdleTime(2 * time.Minute)  // idleTimeout
```

`*sql.DB` **is** the connection pool — safe for concurrent use, created once, injected everywhere. Creating one per request is the Go equivalent of `DriverManager.getConnection()` in a loop.

### Query one row

```go
func (r Repo) FindByID(ctx context.Context, id int64) (ledger.Account, error) {
	const q = `SELECT id, owner, currency, balance_minor, created_at
	           FROM accounts WHERE id = $1`

	var a ledger.Account
	err := r.db.QueryRowContext(ctx, q, id).Scan(
		&a.ID, &a.Owner, &a.Currency, &a.Balance, &a.CreatedAt,
	)
	switch {
	case errors.Is(err, sql.ErrNoRows):
		return ledger.Account{}, ledger.ErrNotFound   // translate at the boundary
	case err != nil:
		return ledger.Account{}, fmt.Errorf("find account %d: %w", id, err)
	}
	return a, nil
}
```

Note `$1` — PostgreSQL's placeholder. MySQL uses `?`. These are **prepared-statement parameters**, so string-concatenated SQL is as unnecessary here as it is in JDBC. Never build queries with `fmt.Sprintf`.

### Query many rows

```go
func (r Repo) ListByOwner(ctx context.Context, owner string) ([]ledger.Account, error) {
	const q = `SELECT id, owner, currency, balance_minor FROM accounts
	           WHERE owner = $1 ORDER BY id`

	rows, err := r.db.QueryContext(ctx, q, owner)
	if err != nil {
		return nil, fmt.Errorf("list accounts: %w", err)
	}
	defer rows.Close()                       // MANDATORY — leaks a connection otherwise

	var out []ledger.Account
	for rows.Next() {
		var a ledger.Account
		if err := rows.Scan(&a.ID, &a.Owner, &a.Currency, &a.Balance); err != nil {
			return nil, fmt.Errorf("scan account: %w", err)
		}
		out = append(out, a)
	}
	if err := rows.Err(); err != nil {       // easy to forget; catches mid-stream failures
		return nil, fmt.Errorf("iterate accounts: %w", err)
	}
	return out, nil
}
```

Three obligations on every `Query`: `defer rows.Close()`, scan inside the loop, and check `rows.Err()` after. Forget the first and you exhaust the pool under load — the single most common Go database bug in production.

### Writes

```go
res, err := db.ExecContext(ctx, `UPDATE accounts SET owner = $1 WHERE id = $2`, owner, id)
if err != nil {
	return fmt.Errorf("update account: %w", err)
}
n, _ := res.RowsAffected()
if n == 0 {
	return ledger.ErrNotFound
}

// Insert returning the generated key — Postgres style
var id int64
err = db.QueryRowContext(ctx,
	`INSERT INTO accounts (owner, currency) VALUES ($1, $2) RETURNING id`,
	owner, currency,
).Scan(&id)
```

### NULL handling

There is no `Optional`, and `nil` doesn't scan into a `string`. Use the `sql.Null*` types or pointers:

```go
type Account struct {
	ID        int64
	Owner     string
	ClosedAt  *time.Time      // nil == NULL, marshals to JSON null
	Nickname  sql.NullString  // {String, Valid}
}

if a.Nickname.Valid {
	fmt.Println(a.Nickname.String)
}
```

Go 1.22+ also gives you `sql.Null[T]` — a generic version: `sql.Null[time.Time]`.

## 7.3 `sqlc` — write SQL, get typed Go

This is the tool that makes the "no ORM" position comfortable. You write schema + queries; `sqlc` generates structs and methods with compile-time-checked types. It is jOOQ's guarantee without jOOQ's DSL.

**`db/schema.sql`**

```sql
CREATE TABLE accounts (
    id            BIGSERIAL PRIMARY KEY,
    owner         TEXT        NOT NULL,
    currency      CHAR(3)     NOT NULL,
    balance_minor BIGINT      NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE entries (
    id           BIGSERIAL PRIMARY KEY,
    account_id   BIGINT      NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    amount_minor BIGINT      NOT NULL,
    memo         TEXT        NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_entries_account_created ON entries (account_id, created_at DESC);
```

**`db/query.sql`**

```sql
-- name: GetAccount :one
SELECT * FROM accounts WHERE id = $1;

-- name: ListAccountsByOwner :many
SELECT * FROM accounts WHERE owner = $1 ORDER BY id LIMIT $2 OFFSET $3;

-- name: CreateAccount :one
INSERT INTO accounts (owner, currency) VALUES ($1, $2) RETURNING *;

-- name: AddEntry :one
INSERT INTO entries (account_id, amount_minor, memo)
VALUES ($1, $2, $3) RETURNING *;

-- name: AdjustBalance :exec
UPDATE accounts SET balance_minor = balance_minor + $2 WHERE id = $1;

-- name: GetAccountForUpdate :one
SELECT * FROM accounts WHERE id = $1 FOR NO KEY UPDATE;
```

**`sqlc.yaml`**

```yaml
version: "2"
sql:
  - engine: "postgresql"
    schema: "db/schema.sql"
    queries: "db/query.sql"
    gen:
      go:
        package: "db"
        out: "internal/db"
        sql_package: "pgx/v5"
        emit_pointers_for_null_types: true
```

```bash
sqlc generate
```

You now have generated code you call like this:

```go
queries := db.New(pool)

acct, err := queries.CreateAccount(ctx, db.CreateAccountParams{
	Owner:    "Ada",
	Currency: "USD",
})

entries, err := queries.ListEntries(ctx, db.ListEntriesParams{
	AccountID: acct.ID,
	Limit:     50,
	Offset:    0,
})
```

**Why this beats an ORM for most services:** the SQL is right there in a `.sql` file where a DBA can review it, `sqlc` fails the build if a query doesn't match the schema, there is no reflection at runtime, no lazy-loading proxies, no `LazyInitializationException`, no N+1 surprises, and the generated code is plain, readable Go you can step through.

**Where it's weak:** dynamic queries (filters that vary at runtime). Solutions: write a handful of query variants, use `sqlc`'s `sqlc.narg`/`@` named params with `COALESCE` patterns, or drop to `squirrel`/plain SQL for that one search endpoint.

## 7.4 `pgx` native — when Postgres is the only target

```go
import "github.com/jackc/pgx/v5/pgxpool"

pool, err := pgxpool.New(ctx, os.Getenv("DATABASE_URL"))
defer pool.Close()

var balance int64
err = pool.QueryRow(ctx, `SELECT balance_minor FROM accounts WHERE id = $1`, id).
	Scan(&balance)

// Bulk load — dramatically faster than looped inserts
_, err = pool.CopyFrom(ctx,
	pgx.Identifier{"entries"},
	[]string{"account_id", "amount_minor", "memo"},
	pgx.CopyFromSlice(len(rows), func(i int) ([]any, error) {
		return []any{rows[i].AccountID, rows[i].Amount, rows[i].Memo}, nil
	}),
)
```

pgx's native interface gives you `COPY`, LISTEN/NOTIFY, native array and JSONB types, and better performance than the `database/sql` wrapper. Use `sqlc` with `sql_package: pgx/v5` and you get both.

## 7.5 Migrations

Flyway/Liquibase equivalents, all fine:

| Tool | Style |
|---|---|
| **`golang-migrate`** | numbered up/down SQL files — closest to Flyway, most common |
| **`goose`** | SQL or Go migrations, annotations in-file |
| **`atlas`** | declarative schema diffing (like Liquibase's model, more modern) |

```
db/migrations/
├── 000001_create_accounts.up.sql
├── 000001_create_accounts.down.sql
├── 000002_create_entries.up.sql
└── 000002_create_entries.down.sql
```

```bash
migrate -path db/migrations -database "$DATABASE_URL" up
migrate -path db/migrations -database "$DATABASE_URL" down 1
```

Or run them at startup from Go (convenient for containers, but be careful with multiple replicas — use an advisory lock or a separate migration Job in Kubernetes; Week 11 covers the Job pattern).

## 7.6 Repository pattern, done Go-style

```go
// internal/ledger/ports.go — the DOMAIN declares what it needs
package ledger

type AccountRepository interface {
	Create(ctx context.Context, owner, currency string) (Account, error)
	FindByID(ctx context.Context, id int64) (Account, error)
	Transfer(ctx context.Context, from, to int64, amount int64) error
}
```

```go
// internal/postgres/accounts.go — the ADAPTER implements it
package postgres

type AccountRepo struct {
	q    *db.Queries      // sqlc-generated
	pool *pgxpool.Pool
}

func NewAccountRepo(pool *pgxpool.Pool) *AccountRepo {
	return &AccountRepo{q: db.New(pool), pool: pool}
}

func (r *AccountRepo) FindByID(ctx context.Context, id int64) (ledger.Account, error) {
	row, err := r.q.GetAccount(ctx, id)
	if errors.Is(err, pgx.ErrNoRows) {
		return ledger.Account{}, ledger.ErrNotFound
	}
	if err != nil {
		return ledger.Account{}, fmt.Errorf("get account %d: %w", id, err)
	}
	return toDomain(row), nil                 // map DB row → domain type
}
```

That `toDomain` mapping is deliberate. Unlike JPA entities, generated DB structs are **not** your domain model — keeping them separate is what stops persistence concerns from leaking into business logic. For simple CRUD it feels like duplication; the first time you change a column name without touching your API contract, it pays for itself.

## 7.7 Week 7 exercise — put Ledger on PostgreSQL

1. Run Postgres in Docker: `docker run -e POSTGRES_PASSWORD=dev -p 5432:5432 -d postgres:17`.
2. Write migrations with `golang-migrate` for `accounts` and `entries`.
3. Generate a data layer with `sqlc` (pgx/v5).
4. Implement `AccountRepository` in `internal/postgres`, translating `pgx.ErrNoRows` → `ledger.ErrNotFound` at the boundary.
5. Wire the pool in `main` with explicit pool limits and a startup ping; fail fast if the DB is unreachable.
6. Add a `/readyz` endpoint that pings the DB (distinct from `/healthz`, which should not).
7. Integration tests behind `//go:build integration` using `testcontainers-go`.

**Verify:** kill the database mid-run and confirm your API returns 503 from `/readyz` and 500 with a useful log line — not a panic.
