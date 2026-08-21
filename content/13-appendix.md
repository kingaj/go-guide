<div class="page-break"></div>

# Appendix A — Java → Go Cheat Sheet

## Syntax

| Java | Go |
|---|---|
| `int x = 5;` | `x := 5` or `var x int = 5` |
| `final int x = 5;` | `const x = 5` (compile-time) |
| `String s = "a" + b;` | `s := "a" + b` |
| `if (x > 0) { }` | `if x > 0 { }` |
| `for (int i=0;i<n;i++)` | `for i := 0; i < n; i++` |
| `for (T t : list)` | `for _, t := range list` |
| `while (c) { }` | `for c { }` |
| `switch` with `break` | `switch` (no break; use `fallthrough` to chain) |
| `x instanceof Foo f` | `f, ok := x.(Foo)` |
| `(Foo) x` | `x.(Foo)` (panics if wrong) |
| `try/catch/finally` | `if err != nil` / `defer` |
| `throw new X()` | `return errors.New(...)` |
| `try (var r = ...)` | `defer r.Close()` |
| `synchronized(o){}` | `mu.Lock(); defer mu.Unlock()` |
| `new Thread(r).start()` | `go f()` |
| `x == null` | `x == nil` |
| `Objects.equals(a,b)` | `a == b` (structs compare field-wise if comparable) |
| `list.stream().map(f)` | a `for` loop, or a generic `Map` helper |
| `Optional<T>` | `(T, bool)`, `(T, error)`, or `*T` |
| `@Override` | nothing — implicit |
| `implements I` | nothing — implicit |
| `extends C` | embed the struct |
| `private` | lowercase name |
| `public` | Uppercase name |
| `package com.a.b;` | `package b` (directory = package) |
| `import com.a.B;` | `import "github.com/a/b"` |
| `static` method | package-level function |
| `static final` field | package-level `var`/`const` |
| `enum` | `type X int` + `iota`, or a string type |
| `record Point(int x, int y)` | `type Point struct{ X, Y int }` |
| `interface { default m() }` | embed a struct with the method |
| `Iterable<T>` | `iter.Seq[T]` (Go 1.23+ range-over-func) |
| `AutoCloseable` | a `Close() error` method |
| `toString()` | `String() string` |
| `equals`/`hashCode` | `==` for comparable structs; write your own `Equal` otherwise |
| `Comparable<T>` | `func(a, b T) int` passed to `slices.SortFunc` |

## Libraries and tools

| Java | Go |
|---|---|
| Maven / Gradle | `go` command + `go.mod` |
| Maven Central | Git hosts + `proxy.golang.org` |
| Spring Boot | Gin / Chi / Echo + explicit wiring |
| Spring DI | struct fields set in `main` |
| Spring Data JPA | sqlc / GORM / pgx |
| Hibernate | GORM or ent |
| Flyway / Liquibase | golang-migrate / goose / atlas |
| Jackson | `encoding/json` |
| SLF4J + Logback | `log/slog` |
| JUnit 5 | `testing` (table-driven) |
| Mockito | hand-written fakes / `go.uber.org/mock` |
| AssertJ | plain `if` checks, or `testify/assert` |
| Testcontainers | `testcontainers-go` |
| Lombok | struct tags (no annotation processing) |
| MapStruct | hand-written mapping functions |
| Micrometer | `prometheus/client_golang` |
| Sleuth / Micrometer Tracing | OpenTelemetry SDK |
| Resilience4j | `gobreaker`, `x/time/rate`, `context` |
| Feign / RestTemplate / WebClient | `net/http` client, generated gRPC clients |
| Netty | `net/http` + goroutines |
| Guava | stdlib + `slices`/`maps`/`x/sync` |
| Apache Commons | stdlib (`strings`, `strconv`, `slices`) |
| JMH | `go test -bench` |
| JProfiler / async-profiler / JFR | `net/http/pprof`, `go tool trace` |
| Checkstyle / SpotBugs | `gofmt`, `go vet`, `golangci-lint` |
| OWASP dependency-check | `govulncheck` (reachability-aware) |
| Swagger / springdoc | `oapi-codegen`, `swaggo/swag` |
| protobuf-maven-plugin | `buf` |
| Spring Kafka | `segmentio/kafka-go`, `confluent-kafka-go` |
| Quartz / `@Scheduled` | `time.Ticker` in a goroutine, `robfig/cron` |
| Redisson / Lettuce | `redis/go-redis` |

## Concurrency

| Java | Go |
|---|---|
| `Thread` / virtual thread | goroutine |
| `ExecutorService` | goroutines + `errgroup.SetLimit` |
| `Future` / `CompletableFuture` | channel or `errgroup` |
| `CountDownLatch` | `sync.WaitGroup` |
| `Semaphore` | buffered channel or `x/sync/semaphore` |
| `BlockingQueue` | `chan T` |
| `ConcurrentHashMap` | `sync.Map`, or map + `sync.RWMutex` |
| `AtomicInteger` | `atomic.Int64` |
| `ReentrantLock` | `sync.Mutex` (not reentrant!) |
| `ReadWriteLock` | `sync.RWMutex` |
| `ThreadLocal` | `context.Context` values |
| `volatile` | `sync/atomic` |
| `Thread.interrupt()` | `context.WithCancel` |
| `CompletableFuture.allOf` | `errgroup.Wait` |
| `CompletableFuture.anyOf` | `select` |
| Thread pool sizing | usually nothing to size |

<div class="page-break"></div>

# Appendix B — The 20 Gotchas That Bite Java Developers

**1. Nil map writes panic.**
`var m map[string]int; m["a"] = 1` → panic. Always `make` or use a literal.

**2. `append` returns a new slice header.**
`append(s, x)` without assigning does nothing useful. Always `s = append(s, x)`.

**3. Sub-slices share the backing array.**
`b := a[1:3]; b[0] = 9` mutates `a`. Use `slices.Clone` when handing out data you keep.

**4. Typed nil in an interface is not nil.**
Returning a `*MyErr` that is nil produces a non-nil `error`. Return literal `nil`.

**5. `defer` arguments evaluate immediately.**
`defer fmt.Println(i)` captures `i` at defer time, not at return time.

**6. `defer` in a loop accumulates.**
Deferred calls run at *function* exit, not block exit. Extract a function.

**7. Range copies the element.**
`for _, a := range accounts { a.Balance = 0 }` modifies a copy. Use `accounts[i]`.

**8. Map iteration order is randomized.**
Deliberately. Sort keys if you need determinism.

**9. Struct copies are deep for values, shallow for pointers/slices/maps.**
Assigning a struct with a `[]string` field copies the header, not the elements.

**10. `sync.Mutex` is not reentrant.**
A method that locks and calls another method that locks will deadlock. Split into locked/unlocked variants.

**11. Copying a struct containing a mutex breaks it.**
Use pointer receivers on any type with a `sync.` field. `go vet` catches this.

**12. Unbuffered channel sends block until received.**
`ch <- v` with no reader deadlocks. Buffer size 1 for fire-and-forget results.

**13. Closing a channel twice panics; sending on a closed channel panics.**
Only the sender closes, exactly once.

**14. Goroutines leak silently.**
Any goroutine blocked on a channel nothing will write to lives forever. Always have a `ctx.Done()` exit.

**15. `time.After` in a loop leaks timers.**
Use `time.NewTimer` and `Stop()`, or `time.NewTicker`, in long-running loops.

**16. Not closing `resp.Body` / `rows` exhausts the connection pool.**
`defer resp.Body.Close()` and `defer rows.Close()`, every time.

**17. `http.DefaultClient` has no timeout.**
Neither does `http.ListenAndServe`. Always construct your own with explicit timeouts.

**18. `len(s)` on a string counts bytes, not characters.**
`len("héllo") == 6`. Use `utf8.RuneCountInString` or `for _, r := range s`.

**19. Integer division truncates, and there is no implicit numeric conversion.**
`int64(x) + y` — the compiler will not widen for you. This is a feature.

**20. `GOMAXPROCS`/`GOMEMLIMIT` ignorance in containers.**
The GC does not know your memory limit unless you tell it. Set `GOMEMLIMIT`.

<div class="page-break"></div>

# Appendix C — Idioms Reviewers Will Ask For

**Return early, keep the happy path unindented.**

```go
// Go style: errors go left, the happy path goes down
if err != nil {
	return err
}
if !ok {
	return ErrNotFound
}
return process(v)
```

**Name your error variables `err` and check immediately.** Never `if err := f(); err != nil { }` when you need `err` later; never assign an error you don't check (`errcheck` will flag it).

**Accept interfaces, return structs.**

**Zero values should be useful.** Design so `var s Service` is either valid or obviously invalid; avoid two-phase initialization.

**`ctx` first, `error` last.** `func Do(ctx context.Context, a A) (B, error)`.

**Don't export what you don't have to.** Start lowercase; capitalize when a second package genuinely needs it.

**Package names: short, lowercase, no plurals, no `util`.** `store`, not `storeutils`. Avoid stuttering: `ledger.Account`, not `ledger.LedgerAccount`.

**One `main`, all wiring visible.** No reflection-based DI. If `main` gets long, extract a `newServer()` constructor that still reads top to bottom.

**Table-driven tests with subtests.**

**Comment exported identifiers, starting with the name.**

```go
// Transfer moves amount minor units from one account to another atomically.
// It returns ErrInsufficient if the source balance is too low.
func Transfer(ctx context.Context, from, to int64, amount int64) error
```

**Prefer `any` over `interface{}`** in new code, and prefer neither.

**Group `var`/`const` declarations** at the top of the file, not scattered.

<div class="page-break"></div>

# Appendix D — The Capstone: Ledger

By Week 12 you should have this repository. It is a portfolio piece and a complete answer to "have you built anything real in Go?"

## Architecture

```
                    ┌──────────────┐
   HTTP/JSON  ────► │  ledger-api  │ ──── gRPC ────┐
                    │  (Gin/Chi)   │               │
                    └──────┬───────┘               ▼
                           │                ┌──────────────┐
                           │                │   accounts   │
                           ▼                │   service    │
                    ┌──────────────┐        └──────┬───────┘
                    │  PostgreSQL  │ ◄─────────────┘
                    │   + outbox   │
                    └──────┬───────┘
                           │ relay
                           ▼
                    ┌──────────────┐        ┌──────────────┐
                    │ Kafka / NATS │ ─────► │  projector   │
                    └──────────────┘        │  (read model)│
                                            └──────────────┘

  Cross-cutting: OpenTelemetry traces → Jaeger · metrics → Prometheus/Grafana
  Deployment: distroless images → Kubernetes · CI: GitHub Actions
```

## Requirements checklist

**Domain**

- [ ] Double-entry: every transfer creates two entries that sum to zero
- [ ] Balances never go negative (DB constraint **and** application check)
- [ ] Money as `int64` minor units, currency validated as ISO-4217
- [ ] Idempotency keys on all write endpoints

**API**

- [ ] REST: accounts CRUD, entries, transfers, balance
- [ ] gRPC: the same operations, plus a server-streaming entry feed
- [ ] Consistent error envelope; sentinel errors mapped centrally
- [ ] OpenAPI spec generated or hand-written and validated in CI

**Data**

- [ ] Migrations under version control, run as a Kubernetes Job
- [ ] sqlc-generated queries, pgx pool with tuned limits
- [ ] Transactional transfers with deterministic lock ordering
- [ ] Transactional outbox for events
- [ ] Redis cache decorator with `singleflight`

**Quality**

- [ ] >80% coverage on the domain package
- [ ] `go test -race` clean
- [ ] Integration tests with testcontainers behind a build tag
- [ ] `golangci-lint` and `govulncheck` clean in CI
- [ ] A load test script and a recorded baseline (p99, throughput)

**Operations**

- [ ] Distroless image under 25 MB
- [ ] `/healthz` and `/readyz` semantics correct
- [ ] Graceful shutdown with readiness drain; zero 5xx during rolling restart
- [ ] `GOMEMLIMIT` and `GOMAXPROCS` set from resource limits
- [ ] Traces, metrics, and logs correlated by trace ID
- [ ] README with architecture diagram, run instructions, and design decisions

## The README section that impresses reviewers

Write 500 words titled **"Design decisions and trade-offs"** covering: why sqlc over GORM, why the outbox instead of dual writes, why lock ordering, what you would do differently at 100× the traffic, and what you deliberately left out. Engineers who can articulate trade-offs get hired; engineers who list technologies do not.

<div class="page-break"></div>

# Appendix E — Resources

## Official and free (read these first)

| Resource | Why |
|---|---|
| **A Tour of Go** — `go.dev/tour` | Interactive, 2–3 hours, do it in Week 1 |
| **Effective Go** — `go.dev/doc/effective_go` | The style bible; read it twice, in Week 2 and Week 6 |
| **Go Code Review Comments** — `go.dev/wiki/CodeReviewComments` | Exactly what reviewers will say. Read before your first PR |
| **Go by Example** — `gobyexample.com` | Quick reference for "how do I do X" |
| **The Go Blog** — `go.dev/blog` | Especially "Go Concurrency Patterns", "Share Memory By Communicating", "Errors are values" |
| **Standard library docs** — `pkg.go.dev/std` | Genuinely readable source. Read `net/http`'s server.go once |
| **Go Proverbs** — `go-proverbs.github.io` | Rob Pike's design philosophy in 20 lines |
| **Uber Go Style Guide** — `github.com/uber-go/guide` | The most widely adopted style guide beyond Effective Go |
| **Google Go Style Guide** — `google.github.io/styleguide/go` | Decision rationale from the largest Go codebase |

## Books

- **The Go Programming Language** — Donovan & Kernighan. The K&R of Go; dated on generics but unmatched on fundamentals.
- **Learning Go (2nd ed.)** — Jon Bodner. The best modern introduction; covers generics and modules properly.
- **100 Go Mistakes and How to Avoid Them** — Teiva Harsanyi. **Read this in Week 6.** It is the highest-value book for an experienced developer switching languages.
- **Concurrency in Go** — Katherine Cox-Buday. Deep on patterns; pairs with Week 3.
- **Let's Go / Let's Go Further** — Alex Edwards. Two practical books that build a real web service with the stdlib. Excellent Week 4–8 companions.

## Practice

- **Exercism Go track** — 140 exercises with human mentorship, free
- **Gophercises** — `gophercises.com`, small realistic projects
- **Advent of Code in Go** — good for stdlib fluency
- **Read real code:** `golang-migrate`, `chi`, `sqlc`, `kubernetes/client-go`. Reading production Go is the fastest way to absorb idiom.

## Communities

- **Gophers Slack** (`invite.slack.golangbridge.org`) — `#newbies`, `#general`, framework channels
- **r/golang** — active, high signal
- **Go Forum** — `forum.golangbridge.org`
- **Newsletters:** Golang Weekly, Go Newsletter

## Certifications and signals

There is no meaningful Go certification (and no equivalent to OCP). What signals competence to hiring managers, in order: a real repository you can walk through, open-source contributions, and the ability to explain goroutine leaks, `context` propagation, and interface design in an interview.

<div class="page-break"></div>

# Appendix F — Interview Preparation

The questions that come up repeatedly for mid/senior Go roles. If you can answer all of these from your capstone experience, you are ready.

**Language**

1. What is the difference between an array and a slice? What happens when `append` exceeds capacity?
2. When do you use a pointer receiver vs a value receiver?
3. How do interfaces work at runtime? Why can an interface holding a nil pointer be non-nil?
4. What does `defer` cost, and when do its arguments evaluate?
5. Why is `map` iteration order randomized?
6. How does `%w` differ from `%v` in `fmt.Errorf`? When would you use `errors.Is` vs `errors.As`?
7. What are the limits of Go generics compared to Java's?

**Concurrency**

8. What is a goroutine leak? Show three ways to cause one and how you'd detect it.
9. Explain `context.Context` propagation. What happens to an in-flight SQL query when the context is cancelled?
10. When would you choose a mutex over a channel?
11. What does the race detector do, and why don't you run it in production?
12. Implement a worker pool with bounded concurrency and first-error cancellation.
13. Why must the result channel be buffered in the timeout pattern?

**Systems and design**

14. How do you structure a Go service? Why `internal/`?
15. How do you do dependency injection without a framework?
16. Walk me through a graceful shutdown in Kubernetes. Why the sleep before draining?
17. Why set `GOMEMLIMIT`? What happens if you don't?
18. Explain the transactional outbox. What problem does it solve?
19. How do you make a consumer idempotent?
20. sqlc vs GORM — which would you pick for this codebase and why?

**Coding exercises to practice**

- LRU cache with TTL, concurrency-safe
- Rate limiter (token bucket) from scratch
- Fan-in/fan-out pipeline with cancellation
- Worker pool that respects a context deadline
- Retry with exponential backoff and jitter, context-aware
- Parse a large file concurrently and aggregate results without a race

<div class="page-break"></div>

# Appendix G — The 30-Day Sprint (If You Can't Wait 12 Weeks)

Same material, compressed for 3 hours a day. Cut depth, not sequence.

| Days | Focus | Deliverable |
|---|---|---|
| 1–2 | Tour of Go + modules, syntax, structs, methods | CLI tool |
| 3–4 | Interfaces, errors, generics | Text-analysis library |
| 5–7 | Concurrency: goroutines, channels, context, errgroup | Concurrent fetcher |
| 8–10 | `net/http`, middleware, JSON, config | REST API, stdlib only |
| 11–12 | Gin + validation + JWT | Same API on Gin |
| 13–14 | Testing, `slog`, project layout | Test suite >80% |
| 15–17 | Postgres: sqlc, pgx, migrations, transactions | Persistent API |
| 18–19 | GORM, caching, idempotency | Transfers endpoint |
| 20–22 | Protobuf, gRPC, interceptors | Two services over gRPC |
| 23–24 | Kafka/NATS, outbox, resilience | Event pipeline |
| 25–27 | Docker, Kubernetes, graceful shutdown | Deployed to kind |
| 28–30 | OTel, Prometheus, pprof, CI | Instrumented + profiled |

**What to skip if you fall behind:** Fiber and Echo (learn Gin + Chi only), Kubernetes operators, fuzzing, Connect RPC. **What never to skip:** concurrency week, error handling, `context`, testing, graceful shutdown.

<div class="page-break"></div>

# Appendix H — Weekly Progress Tracker

Print this. Tick the boxes. The completion rate for self-directed learning roughly doubles when progress is visible.

| Week | Topic | Read | Typed | Built | Reviewed |
|---|---|---|---|---|---|
| 0 | Mental shift, setup | ☐ | ☐ | ☐ | ☐ |
| 1 | Language basics | ☐ | ☐ | ☐ | ☐ |
| 2 | Interfaces, errors, generics | ☐ | ☐ | ☐ | ☐ |
| 3 | Concurrency | ☐ | ☐ | ☐ | ☐ |
| 4 | net/http | ☐ | ☐ | ☐ | ☐ |
| 5 | Frameworks | ☐ | ☐ | ☐ | ☐ |
| 6 | Testing, logging, layout | ☐ | ☐ | ☐ | ☐ |
| 7 | Databases | ☐ | ☐ | ☐ | ☐ |
| 8 | Transactions, caching | ☐ | ☐ | ☐ | ☐ |
| 9 | gRPC | ☐ | ☐ | ☐ | ☐ |
| 10 | Messaging, resilience | ☐ | ☐ | ☐ | ☐ |
| 11 | Containers, Kubernetes | ☐ | ☐ | ☐ | ☐ |
| 12 | Observability, performance | ☐ | ☐ | ☐ | ☐ |

## Self-assessment: are you actually a Go developer yet?

You are ready to take a Go role when you can, without looking anything up:

- [ ] Write an HTTP handler with proper error mapping and context propagation
- [ ] Explain why a piece of code leaks goroutines, and fix it
- [ ] Design a package layout where the domain has no infrastructure imports
- [ ] Write a table-driven test with subtests and a hand-written fake
- [ ] Wire a transaction with correct rollback semantics
- [ ] Read a pprof flame graph and name the hot function
- [ ] Explain to a Java colleague why Go has no exceptions, and defend it
- [ ] Ship a container that starts in under 100 ms and survives a rolling restart with zero errors

---

<div class="closing">

<strong>One last thing.</strong>

The hardest part of this transition is not the syntax — you will have that in a week. It is unlearning the instinct to build abstractions before you need them. Go rewards writing the boring, obvious version first: the explicit <code>if err != nil</code>, the hand-written mapping function, the <code>main</code> that wires everything by hand. Every Java developer's first Go codebase has too many interfaces, too many layers, and a <code>utils</code> package. Your second one won't.

Write the simple version. Then measure. Then, only if the measurement demands it, make it clever.

</div>
