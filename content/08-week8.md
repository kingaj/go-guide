<div class="page-break"></div>

# Week 8 — Transactions, GORM, Caching

## 8.1 Transactions without `@Transactional`

Spring's `@Transactional` is convenient and invisible; Go's is verbose and obvious. After a month you will stop missing the annotation, mostly because you will stop debugging proxy-boundary surprises and silent rollback-only states.

```go
func (r *AccountRepo) Transfer(ctx context.Context, from, to int64, amount int64) error {
	tx, err := r.pool.Begin(ctx)
	if err != nil {
		return fmt.Errorf("begin tx: %w", err)
	}
	defer tx.Rollback(ctx)     // no-op if already committed — the key idiom

	q := r.q.WithTx(tx)        // sqlc: bind generated queries to this transaction

	// Lock in a deterministic order to avoid deadlocks
	first, second := from, to
	if second < first {
		first, second = second, first
	}
	if _, err := q.GetAccountForUpdate(ctx, first); err != nil {
		return fmt.Errorf("lock account %d: %w", first, err)
	}
	if _, err := q.GetAccountForUpdate(ctx, second); err != nil {
		return fmt.Errorf("lock account %d: %w", second, err)
	}

	src, err := q.GetAccount(ctx, from)
	if err != nil {
		return fmt.Errorf("get source: %w", err)
	}
	if src.BalanceMinor < amount {
		return ledger.ErrInsufficient      // deferred Rollback fires
	}

	if err := q.AdjustBalance(ctx, db.AdjustBalanceParams{ID: from, Amount: -amount}); err != nil {
		return fmt.Errorf("debit: %w", err)
	}
	if err := q.AdjustBalance(ctx, db.AdjustBalanceParams{ID: to, Amount: amount}); err != nil {
		return fmt.Errorf("credit: %w", err)
	}
	if _, err := q.AddEntry(ctx, db.AddEntryParams{AccountID: from, AmountMinor: -amount}); err != nil {
		return fmt.Errorf("entry debit: %w", err)
	}
	if _, err := q.AddEntry(ctx, db.AddEntryParams{AccountID: to, AmountMinor: amount}); err != nil {
		return fmt.Errorf("entry credit: %w", err)
	}

	if err := tx.Commit(ctx); err != nil {
		return fmt.Errorf("commit: %w", err)
	}
	return nil
}
```

**`defer tx.Rollback(ctx)` immediately after `Begin`** is the pattern. Once `Commit` succeeds, the deferred rollback returns `ErrTxClosed`, which you ignore. Every early return — including a panic — rolls back correctly.

### A reusable transaction helper

If the boilerplate bothers you, wrap it once:

```go
func (r *AccountRepo) inTx(ctx context.Context, fn func(*db.Queries) error) error {
	tx, err := r.pool.Begin(ctx)
	if err != nil {
		return fmt.Errorf("begin: %w", err)
	}
	defer tx.Rollback(ctx)

	if err := fn(r.q.WithTx(tx)); err != nil {
		return err
	}
	return tx.Commit(ctx)
}

// usage
err := r.inTx(ctx, func(q *db.Queries) error {
	if err := q.AdjustBalance(ctx, ...); err != nil { return err }
	return q.AdjustBalance(ctx, ...)
})
```

That closure is your `@Transactional` — explicit, testable, with the boundary visible in the code rather than in an annotation processor.

### Isolation levels and retries

```go
tx, err := pool.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.Serializable})
```

Serializable transactions can fail with a serialization error (`40001`) and **must be retried**. Java's frameworks often hide this; in Go you write it:

```go
func withRetry(ctx context.Context, attempts int, fn func() error) error {
	var err error
	for i := range attempts {
		if err = fn(); err == nil {
			return nil
		}
		var pgErr *pgconn.PgError
		if !errors.As(err, &pgErr) || pgErr.Code != "40001" {
			return err                        // not retryable
		}
		time.Sleep(time.Duration(1<<i) * 10 * time.Millisecond)  // backoff
	}
	return fmt.Errorf("after %d attempts: %w", attempts, err)
}
```

## 8.2 GORM — when you want Hibernate energy

GORM is the most popular Go ORM and will feel familiar. Use it knowingly.

```go
import (
	"gorm.io/gorm"
	"gorm.io/driver/postgres"
)

type Account struct {
	ID        int64     `gorm:"primaryKey"`
	Owner     string    `gorm:"size:120;not null;index"`
	Currency  string    `gorm:"type:char(3);not null"`
	Balance   int64     `gorm:"column:balance_minor;not null;default:0"`
	Entries   []Entry   `gorm:"foreignKey:AccountID"`   // has-many
	CreatedAt time.Time
	UpdatedAt time.Time
	DeletedAt gorm.DeletedAt `gorm:"index"`             // soft delete
}

db, err := gorm.Open(postgres.Open(dsn), &gorm.Config{
	Logger: logger.Default.LogMode(logger.Warn),
})

// CRUD
db.WithContext(ctx).Create(&acct)
db.WithContext(ctx).First(&acct, id)                       // WHERE id = ?
db.WithContext(ctx).Where("owner = ?", owner).Find(&accts)
db.WithContext(ctx).Model(&acct).Update("owner", "Grace")
db.WithContext(ctx).Delete(&acct, id)                      // soft delete

// Eager loading — the fix for N+1
db.WithContext(ctx).Preload("Entries").First(&acct, id)

// Transactions
err = db.WithContext(ctx).Transaction(func(tx *gorm.DB) error {
	if err := tx.Model(&Account{}).Where("id = ?", from).
		Update("balance_minor", gorm.Expr("balance_minor - ?", amt)).Error; err != nil {
		return err                    // returning an error rolls back
	}
	return tx.Model(&Account{}).Where("id = ?", to).
		Update("balance_minor", gorm.Expr("balance_minor + ?", amt)).Error
})
```

| Hibernate/JPA | GORM |
|---|---|
| `@Entity`, `@Table` | struct + `TableName()` method |
| `@Id @GeneratedValue` | `gorm:"primaryKey"` |
| `@Column(nullable=false)` | `gorm:"not null"` |
| `@OneToMany`/`@ManyToOne` | `gorm:"foreignKey:..."` |
| `FetchType.LAZY` + `JOIN FETCH` | `Preload` / `Joins` (no lazy loading at all — this is good) |
| `@Transactional` | `db.Transaction(func(tx *gorm.DB) error {...})` |
| `@Where` soft delete | `gorm.DeletedAt` |
| JPQL / Criteria API | chained builder methods |
| `EntityManager.flush()` | no dirty-checking session — writes are explicit |
| Hibernate `@Version` | `gorm:"optimisticLock"` (via plugin) |

**Honest GORM assessment for a Java developer:**

*Good:* fastest path from zero to CRUD; associations and migrations built in; familiar shape; solid for admin panels and internal tools.

*Watch out:* GORM has no persistence context, so there is no dirty checking or first-level cache — an unfamiliar difference that actually removes a whole class of Hibernate bugs. Errors surface as `.Error` on the chain and are easy to forget to check (`errcheck` will not catch it). Reflection makes it noticeably slower than sqlc. Complex queries end up as strings anyway, at which point the abstraction is costing you without paying. And **`AutoMigrate` should not run in production** — use real migrations.

## 8.3 Caching with Redis

```go
import "github.com/redis/go-redis/v9"

rdb := redis.NewClient(&redis.Options{
	Addr:         os.Getenv("REDIS_ADDR"),
	PoolSize:     20,
	DialTimeout:  3 * time.Second,
	ReadTimeout:  2 * time.Second,
	WriteTimeout: 2 * time.Second,
})

func (c *CachedRepo) FindByID(ctx context.Context, id int64) (ledger.Account, error) {
	key := fmt.Sprintf("account:%d", id)

	if b, err := c.rdb.Get(ctx, key).Bytes(); err == nil {
		var a ledger.Account
		if json.Unmarshal(b, &a) == nil {
			return a, nil                       // cache hit
		}
	} else if !errors.Is(err, redis.Nil) {
		c.log.WarnContext(ctx, "cache read failed", "err", err)   // degrade, don't fail
	}

	a, err := c.next.FindByID(ctx, id)          // decorator over the real repo
	if err != nil {
		return a, err
	}
	if b, err := json.Marshal(a); err == nil {
		c.rdb.Set(ctx, key, b, 5*time.Minute)
	}
	return a, nil
}
```

Because `CachedRepo` satisfies the same `AccountRepository` interface, caching is a decorator you wire in `main` — no `@Cacheable`, no proxy, no surprises about self-invocation not being intercepted.

**In-process caching** (the Caffeine/Guava equivalent): `sync.Map` for simple cases, or `hashicorp/golang-lru` for bounded LRU. `singleflight` (from `golang.org/x/sync`) collapses concurrent identical cache misses into one upstream call — the cache-stampede fix:

```go
var g singleflight.Group

v, err, _ := g.Do(key, func() (any, error) {
	return repo.FindByID(ctx, id)     // only ONE of N concurrent callers executes this
})
```

## 8.4 The performance rules that differ from Java

1. **Money is `int64` minor units.** No `BigDecimal` in the stdlib; `float64` is wrong. Use `shopspring/decimal` only when you need arbitrary precision arithmetic.
2. **Batch your writes.** `pgx.CopyFrom` for bulk inserts, or multi-row `INSERT ... VALUES ($1,$2),($3,$4)`.
3. **Always paginate.** No lazy collections means an unbounded `SELECT *` loads every row into memory. Keyset pagination (`WHERE id > $1 ORDER BY id LIMIT $2`) beats OFFSET at scale.
4. **Prepared statements are per-connection**, handled by the driver. Don't cache `*sql.Stmt` across a pool manually unless you have measured a reason.
5. **Set pool limits to match your database's `max_connections` divided by replica count.** A Kubernetes deployment with 10 replicas × 25 connections = 250 connections; Postgres defaults to 100.

## 8.5 Week 8 exercise — money moves correctly

1. Implement `POST /v1/transfers` with `{"from":1,"to":2,"amount_minor":2500}` in a single transaction: two balance updates + two ledger entries, all-or-nothing.
2. Enforce a `CHECK (balance_minor >= 0)` constraint and map the resulting constraint violation to a clean 409 response (`errors.As` on `*pgconn.PgError`, code `23514`).
3. Add deterministic lock ordering and prove it: run 200 concurrent transfers in both directions between the same two accounts with `go test -race`; the total balance must be invariant and nothing may deadlock.
4. Add an idempotency key header so a retried POST doesn't double-charge (store the key in a unique-indexed table inside the same transaction).
5. Add a Redis-backed `CachedRepo` decorator with `singleflight`, and invalidate on write.
6. Implement the same `Transfer` once with GORM on a branch. Compare line counts, generated SQL (`db.Debug()`), and benchmark both with `go test -bench`.

**Verify:** a concurrency test that transfers 1 unit back and forth 1000 times across 50 goroutines ends with exactly the starting balances.
