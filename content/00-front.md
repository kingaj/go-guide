# How to Use This Guide

## Who this is for

You write Java. You know Spring Boot, Maven or Gradle, JPA/Hibernate, threads and executors, and you can read a stack trace at 2 a.m. You want to be productive in Go — not "hello world" productive, but *ship a service to production* productive.

This guide assumes exactly that. It never explains what a `for` loop is. It spends its time on the places where Go's model differs from Java's, because that is where Java developers actually get stuck.

## The three-hour rule

The plan below is built for **8–12 weeks at roughly 6–8 hours per week** — two weekday evenings plus a weekend session. If you have more time, compress it; the sequence matters more than the calendar.

Each week has the same shape:

| Block | Time | What you do |
|---|---|---|
| **Read** | ~1 hr | The chapter here, plus the linked official docs |
| **Type** | ~2 hrs | Retype every code sample by hand. Do not copy-paste. |
| **Build** | ~3 hrs | The week's exercise, committed to Git |
| **Review** | ~30 min | Re-read your own code from last week and refactor it |

The "type it by hand" instruction is not filler. Go's compiler is your teacher; you learn the idioms by arguing with it, and you only argue with it if you make the typos yourself.

## The capstone

Everything converges on one project: **Ledger** — a small double-entry accounting service. You start it in Week 4 as a single REST endpoint and finish it in Week 12 as two containerized services talking over gRPC, backed by PostgreSQL, instrumented with OpenTelemetry, deployed to Kubernetes with a CI pipeline. By the end you will have a repository you can point an interviewer at.

## A note on frameworks

Java taught you that a framework is the starting point — you begin with Spring Initializr and fill in the blanks. Go inverts this. The standard library is the starting point, and a framework is something you add when you can name the specific thing it saves you. This guide teaches `net/http` first and frameworks second, deliberately. Skipping ahead to Gin without understanding `http.Handler` is the single most common way Java developers end up writing bad Go.

<div class="page-break"></div>

# Week 0 — The Mental Shift

Before any syntax, spend an hour internalizing these seven differences. Nearly every mistake a Java developer makes in their first month of Go traces back to one of them.

## 1. Composition replaces inheritance — entirely

There is no `extends`. There are no abstract classes, no class hierarchies, no `super`. There is struct embedding (which is delegation with syntactic sugar) and there are interfaces.

```java
// Java: the shape you reach for automatically
public abstract class BaseService {
    protected final Logger log = LoggerFactory.getLogger(getClass());
    protected void audit(String action) { log.info("audit: {}", action); }
}

public class PaymentService extends BaseService {
    public void pay() { audit("pay"); }
}
```

```go
// Go: embed the thing you want to reuse
type Auditor struct{ log *slog.Logger }

func (a Auditor) Audit(action string) { a.log.Info("audit", "action", action) }

type PaymentService struct {
    Auditor // embedded — PaymentService now has an Audit method
}

func (p PaymentService) Pay() { p.Audit("pay") }
```

The embedded `Auditor` is a *field*, not a parent. There is no virtual dispatch back into `PaymentService`. If that sounds limiting, it is — deliberately. It also means you can always answer "which code runs?" by reading one file.

## 2. Interfaces are satisfied implicitly

In Java, a class declares the interfaces it implements. In Go, a type implements an interface simply by having the right methods. The interface does not know about the type; the type does not know about the interface.

```java
public interface Repository { User findById(long id); }
public class JdbcRepository implements Repository { ... }  // explicit
```

```go
type Repository interface {
    FindByID(ctx context.Context, id int64) (User, error)
}

type PostgresRepo struct{ db *sql.DB } // no "implements" keyword

func (r PostgresRepo) FindByID(ctx context.Context, id int64) (User, error) { ... }
// PostgresRepo now satisfies Repository. Automatically. Everywhere.
```

The consequence is cultural, not just syntactic: **interfaces are declared by the consumer, not the producer**. A Java codebase puts `Repository` next to `JdbcRepository` in a `repository` package. A Go codebase puts `Repository` in the package that *calls* it, listing only the methods that caller needs. Interfaces in Go are usually one to three methods long.

## 3. Errors are values, not control flow

There are no exceptions. No `throws`, no `try/catch`, no stack unwinding as a design tool. A function that can fail returns an error as its last return value, and the caller handles it immediately.

```java
try {
    User u = repo.findById(id);
    return enrich(u);
} catch (NotFoundException e) {
    return null;
} catch (SQLException e) {
    throw new ServiceException("lookup failed", e);
}
```

```go
u, err := repo.FindByID(ctx, id)
if err != nil {
    return User{}, fmt.Errorf("lookup user %d: %w", id, err)
}
return enrich(u), nil
```

Yes, this is more lines. In exchange, every failure path is visible at the call site, and you can never accidentally swallow an error in a `catch (Exception e) {}`. Go's `panic` exists, but it is for programmer bugs (nil map write, index out of range), not for expected failures — treat it like `Error`, not like `RuntimeException`.

## 4. Goroutines are not threads

A Java thread costs about 1 MB of stack and maps to an OS thread. You pool them because they are expensive. A goroutine starts at 2 KB, grows on demand, and is multiplexed onto a small number of OS threads by Go's scheduler. Starting 100,000 of them is normal.

| Java | Go |
|---|---|
| `new Thread(r).start()` | `go f()` |
| `ExecutorService` pool | usually unnecessary; use a semaphore if you need to bound work |
| `CompletableFuture<T>` | a channel, or `errgroup` |
| `BlockingQueue<T>` | `chan T` |
| `synchronized` / `ReentrantLock` | `sync.Mutex` |
| `ThreadLocal` | `context.Context`, passed explicitly |
| `Thread.interrupt()` | `context.WithCancel` |

Java 21's virtual threads brought the JVM much closer to this model — if you have used them, goroutines will feel familiar. The difference is that in Go this was never optional, so the entire standard library is written for it.

## 5. Zero values, not null

Every type has a useful zero value, and variables are always initialized. `""` for strings, `0` for numbers, `nil` for pointers/slices/maps/interfaces. There is no `NullPointerException` on a struct — only on an explicit pointer or interface dereference.

```go
var buf bytes.Buffer     // ready to use — no constructor needed
buf.WriteString("hi")

var mu sync.Mutex        // ready to lock
var s []string           // nil, but append works: s = append(s, "x")
var m map[string]int     // nil — reading is fine, WRITING PANICS
```

The last line is the one gotcha: a nil map is readable but not writable. Design your structs so the zero value is valid, and you will write far fewer constructors than you do in Java.

## 6. The package is the unit of encapsulation

There is no `private`, `protected`, or `public`. An identifier starting with a capital letter is exported from its package; lowercase is package-private. That's the whole system.

Packages are directories. A package's name should describe what it *provides*, not what it *contains* — `http`, not `httputils`; `store`, not `models`. Avoid the Java habit of `com.company.project.service.impl` layering. Go codebases are flat and shallow; three levels under `internal/` is usually plenty.

## 7. The tool is the toolchain

Maven, Gradle, Checkstyle, SpotBugs, JaCoCo, JUnit, JMH — one `go` command replaces all of them.

| Java | Go |
|---|---|
| `mvn clean install` | `go build ./...` |
| `mvn test` | `go test ./...` |
| `mvn dependency:tree` | `go mod graph` |
| Checkstyle / google-java-format | `go fmt ./...` (non-negotiable, no config) |
| SpotBugs / Error Prone | `go vet ./...`, `staticcheck` |
| JaCoCo | `go test -cover` |
| JMH | `go test -bench` (built in) |
| JProfiler / async-profiler | `go tool pprof` (built in) |

`gofmt` deserves special mention: Go has exactly one formatting style, it is not configurable, and every Go codebase on earth uses it. The formatting debates you have had in Java code review simply do not happen. Configure your editor to run `gofmt` on save on day one and never think about it again.

<div class="callout">
<strong>Do this now.</strong> Install Go 1.26 from <code>https://go.dev/dl/</code>, install the Go extension for VS Code (or the GoLand plugin you already have from JetBrains), and run <code>go version</code>. Then run <code>go tool</code> and read the list. That list is your entire build ecosystem.
</div>

<div class="page-break"></div>

# The 12-Week Map

| Week | Theme | You build | Java anchor |
|---|---|---|---|
| 1 | Syntax, types, structs, methods | CLI tool | POJOs, methods, packages |
| 2 | Interfaces, errors, generics, stdlib | Text-processing library | Interfaces, exceptions, generics |
| 3 | Concurrency: goroutines, channels, context | Concurrent URL fetcher | Threads, futures, executors |
| 4 | `net/http`, JSON, middleware, config | Ledger API v0 (stdlib only) | Servlets, Jackson, filters |
| 5 | Frameworks: Gin, Echo, Fiber, Chi | Ledger API v1 (Gin) | Spring Boot MVC |
| 6 | Testing, logging, project layout | Full test suite + `slog` | JUnit, Mockito, Logback |
| 7 | `database/sql`, pgx, sqlc, migrations | Postgres-backed Ledger | JDBC, MyBatis |
| 8 | GORM, transactions, caching, repository pattern | Transactional transfers | Hibernate/JPA, `@Transactional` |
| 9 | Protobuf, gRPC, interceptors, Connect | Ledger split into two services | REST templates, Feign |
| 10 | Messaging, resilience, service patterns | Kafka/NATS event flow | Spring Cloud Stream, Resilience4j |
| 11 | Docker, Kubernetes, config, graceful shutdown | Containerized deployment | Spring Boot actuator, Helm |
| 12 | OpenTelemetry, Prometheus, pprof, CI/CD | Instrumented + profiled service | Micrometer, Sleuth, JFR |
