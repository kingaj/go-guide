<div class="page-break"></div>

# Week 6 — Testing, Logging, Project Layout

## 6.1 Testing: JUnit muscle memory, rewired

Go's test framework is in the standard library, needs no annotations, and has no assertion DSL by design.

```go
// account_test.go — same package, file ends in _test.go
package ledger

import "testing"

func TestBalance(t *testing.T) {
	acct := Account{Balance: 1000}
	acct.Apply(Entry{Amount: -250})

	if got, want := acct.Balance, int64(750); got != want {
		t.Errorf("Balance = %d, want %d", got, want)   // t.Errorf continues
	}
}
```

| JUnit | Go |
|---|---|
| `@Test` | `func TestXxx(t *testing.T)` |
| `assertEquals(a, b)` | `if got != want { t.Errorf(...) }` |
| `assertThrows` | check the returned `error` |
| `@BeforeEach` | a helper called at the top, or `t.Cleanup` |
| `@AfterEach` | `t.Cleanup(func(){...})` — runs even on failure |
| `@BeforeAll` | `func TestMain(m *testing.M)` |
| `@ParameterizedTest` | table-driven tests (below) |
| `@Disabled` | `t.Skip("reason")` |
| Mockito | hand-written fakes satisfying your interface |
| `@SpringBootTest` | `httptest.NewServer` |
| Testcontainers | `testcontainers-go` (same project, Go client) |
| JaCoCo | `go test -cover -coverprofile=c.out` |
| JMH | `func BenchmarkXxx(b *testing.B)` |

`t.Errorf` records a failure and continues; `t.Fatalf` stops the test immediately (use it when continuing would panic, e.g. after a failed setup).

### Table-driven tests — the dominant Go idiom

This replaces `@ParameterizedTest` and most of your test-class boilerplate:

```go
func TestTransfer(t *testing.T) {
	tests := []struct {
		name    string
		from    Account
		amount  int64
		wantErr error
	}{
		{"happy path", Account{Balance: 1000}, 500, nil},
		{"exact balance", Account{Balance: 500}, 500, nil},
		{"insufficient", Account{Balance: 100}, 500, ErrInsufficient},
		{"negative amount", Account{Balance: 100}, -5, ErrInvalidAmount},
		{"zero amount", Account{Balance: 100}, 0, ErrInvalidAmount},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {     // subtests: run one with -run 'TestTransfer/exact'
			t.Parallel()                         // subtests run concurrently
			err := tt.from.Withdraw(tt.amount)
			if !errors.Is(err, tt.wantErr) {
				t.Fatalf("Withdraw() error = %v, want %v", err, tt.wantErr)
			}
		})
	}
}
```

Adding a case is one line. Go developers will expect this shape in code review.

### Mocking without a mocking framework

Because interfaces are implicit, a fake is just a struct:

```go
type fakeRepo struct {
	accounts map[int64]Account
	calls    int
	err      error         // inject a failure
}

func (f *fakeRepo) FindByID(ctx context.Context, id int64) (Account, error) {
	f.calls++
	if f.err != nil {
		return Account{}, f.err
	}
	a, ok := f.accounts[id]
	if !ok {
		return Account{}, ErrNotFound
	}
	return a, nil
}

func TestChargeNotFound(t *testing.T) {
	svc := Service{Accounts: &fakeRepo{accounts: map[int64]Account{}}}
	err := svc.Charge(context.Background(), 42, 100)
	if !errors.Is(err, ErrNotFound) {
		t.Fatalf("got %v, want ErrNotFound", err)
	}
}
```

A function-field fake is even lighter when you need per-test behavior:

```go
type stubFinder struct {
	findByID func(context.Context, int64) (Account, error)
}
func (s stubFinder) FindByID(ctx context.Context, id int64) (Account, error) {
	return s.findByID(ctx, id)
}
```

If you want Mockito ergonomics, `go.uber.org/mock` (the maintained fork of gomock) generates mocks from interfaces via `go generate`. Use it for wide interfaces you don't own; hand-written fakes for your own small ones.

### Testing HTTP handlers

```go
func TestGetAccount(t *testing.T) {
	api := &API{svc: NewAccountService()}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /v1/accounts/{id}", api.GetAccount)

	req := httptest.NewRequest(http.MethodGet, "/v1/accounts/1", nil)
	rec := httptest.NewRecorder()

	mux.ServeHTTP(rec, req)          // no port, no network, no Spring context

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, body = %s", rec.Code, rec.Body.String())
	}
	var got Account
	if err := json.Unmarshal(rec.Body.Bytes(), &got); err != nil {
		t.Fatal(err)
	}
	if got.ID != 1 {
		t.Errorf("id = %d, want 1", got.ID)
	}
}
```

This runs in microseconds. A Go project's entire HTTP test suite typically runs faster than Spring's context startup — which changes how you work: you run the whole suite on every save.

For a real server (needed when testing clients or middleware that inspects the connection):

```go
srv := httptest.NewServer(handler)
defer srv.Close()
resp, err := http.Get(srv.URL + "/healthz")
```

### Golden files, fuzzing, benchmarks

```go
// Benchmark — JMH built in
func BenchmarkAnalyze(b *testing.B) {
	data := strings.Repeat("the quick brown fox ", 1000)
	b.ReportAllocs()
	for b.Loop() {                    // Go 1.24+ form; older code uses for i := 0; i < b.N; i++
		_, _ = Analyze(strings.NewReader(data))
	}
}

// Fuzzing — built in since 1.18, genuinely finds bugs in parsers
func FuzzParseAmount(f *testing.F) {
	f.Add("12.34")
	f.Add("-0.01")
	f.Fuzz(func(t *testing.T, s string) {
		_, _ = ParseAmount(s)          // must never panic
	})
}
```

```bash
go test ./...                      # all tests
go test -race ./...                # with race detector — do this in CI
go test -run TestTransfer/exact    # one subtest
go test -cover ./...               # coverage summary
go test -coverprofile=c.out ./... && go tool cover -html=c.out
go test -bench=. -benchmem ./...   # benchmarks with allocation counts
go test -fuzz=FuzzParseAmount      # fuzz until you stop it
```

### Integration tests with real dependencies

```go
//go:build integration

package postgres_test

func TestRepoIntegration(t *testing.T) { ... }
```

```bash
go test -tags=integration ./...
```

Build tags keep slow tests out of the default run. Combine with `testcontainers-go` to spin up a real PostgreSQL in Docker — the same pattern you already use in Java, same project, Go client.

## 6.2 Structured logging with `slog`

Go 1.21 added `log/slog` to the standard library, which ended the Logback-vs-Log4j-equivalent debate before it started. No dependency, no XML.

```go
logger := slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{
	Level:     slog.LevelInfo,
	AddSource: false,
}))
slog.SetDefault(logger)                       // package-level slog.Info now uses it

slog.Info("account created", "id", acct.ID, "owner", acct.Owner)
slog.Error("charge failed", "id", id, "err", err)

// Child loggers with permanent fields — like MDC, but explicit and safe
reqLog := logger.With("request_id", rid, "route", "POST /v1/accounts")
reqLog.Info("handling")

// Context-aware variants let handlers pull trace IDs automatically
slog.InfoContext(ctx, "charging", "amount", amt)
```

Output:

```json
{"time":"2026-08-21T10:12:03.221Z","level":"INFO","msg":"account created","id":42,"owner":"Ada"}
```

| SLF4J/Logback | slog |
|---|---|
| `LoggerFactory.getLogger(X.class)` | `slog.Default()` or an injected `*slog.Logger` |
| `log.info("x={}", x)` | `log.Info("msg", "x", x)` |
| MDC | `logger.With(...)` or a context-aware handler |
| `logback.xml` levels | `HandlerOptions.Level`, or a `slog.LevelVar` you flip at runtime |
| appenders | any `io.Writer` |
| Marker/structured encoders | `slog.Group`, custom `Handler` |

**Practices worth adopting immediately:** log in JSON in production and text locally; pass a `*slog.Logger` into your structs rather than reaching for a global; never log-and-return an error; put the request ID and trace ID on a child logger at the middleware layer so every downstream line carries them.

## 6.3 Project layout

There is no Maven archetype. The community converged on this, and it is what reviewers expect:

```
ledger/
├── cmd/
│   ├── api/main.go            # one directory per binary
│   └── worker/main.go
├── internal/                  # ← compiler-enforced private to this module
│   ├── ledger/                # domain: entities + business rules, no HTTP, no SQL
│   │   ├── account.go
│   │   ├── entry.go
│   │   ├── service.go
│   │   └── errors.go
│   ├── http/                  # transport: handlers, middleware, routing
│   │   ├── handler.go
│   │   ├── middleware.go
│   │   └── router.go
│   ├── postgres/              # adapter: repository implementations
│   │   ├── repo.go
│   │   └── migrations/
│   └── config/config.go
├── pkg/                       # optional: code you intend OTHER modules to import
├── api/                       # openapi.yaml, .proto files
├── deploy/                    # Dockerfile, k8s manifests, Helm chart
├── go.mod
├── go.sum
├── Makefile
└── README.md
```

**`internal/` is a real language feature**, not a convention: any package under `internal/` can only be imported by code rooted at its parent. It gives you module-level `private`, enforced by the compiler. Put everything there by default; promote to `pkg/` only when an external consumer genuinely exists.

**Layout rules that matter more than the folder names:**

1. **Dependencies point inward.** `internal/http` and `internal/postgres` both import `internal/ledger`. `internal/ledger` imports neither. This is hexagonal architecture, and Go's import cycle *error* (not warning) enforces it for you.
2. **No `models` or `utils` packages.** A package named for what it contains rather than what it does becomes a junk drawer. `internal/ledger` holds `Account`; there is no separate `entity` package.
3. **`main` is the composition root.** All wiring lives in `cmd/api/main.go`, explicitly.
4. **Package name = directory name, singular, lowercase, no underscores.** You will write `ledger.Account`, so don't name the package `ledgerdomain` — stuttering (`ledger.LedgerAccount`) is a review comment.

<div class="callout">
<strong>Skip <code>kubernetes/kubernetes</code>-scale layouts.</strong> Start with <code>main.go</code> in the root. Split into <code>internal/</code> packages when a file crosses ~500 lines or a second binary appears. Premature package structure is the most common way Java architects make a Go codebase unpleasant.
</div>

## 6.4 The Makefile every Go project has

```makefile
.PHONY: build test lint run docker

build:
	go build -o bin/api ./cmd/api

test:
	go test -race -cover ./...

lint:
	gofmt -l .
	go vet ./...
	golangci-lint run

tidy:
	go mod tidy
	go fix ./...        # Go 1.26 modernizers: updates code to current idioms

run:
	go run ./cmd/api

docker:
	docker build -t ledger:latest -f deploy/Dockerfile .
```

Add `golangci-lint` (an aggregator running staticcheck, errcheck, govet, and ~50 more) to CI on day one. It is the SpotBugs + Checkstyle + Error Prone of Go, with none of the configuration.

## 6.5 Week 6 exercise — make v1 trustworthy

1. Table-driven tests for every business rule in `internal/ledger`, including error cases. Target **>80% coverage** on that package (`go test -cover`).
2. `httptest`-based tests for every endpoint: happy path, 400, 404, and the panic → 500 path.
3. One hand-written fake repository; then generate a mock with `go.uber.org/mock` and compare the ergonomics.
4. Replace all logging with `slog`, JSON handler, request ID on a child logger in middleware.
5. Restructure to the `cmd/` + `internal/` layout above; verify `internal/ledger` imports nothing from `net/http` or `database/sql`.
6. Add the Makefile; make `make lint test` pass with zero findings.

**Verify:** `go test -race -cover ./...` green, `golangci-lint run` clean, and your domain package compiles with the HTTP layer deleted.
