<div class="page-break"></div>

# Week 2 — Interfaces, Errors, Generics

## 2.1 Interfaces: small, consumer-defined, implicit

The single biggest design shift from Java. In Spring you define `UserRepository`, annotate an implementation, and wire it. In Go the interface belongs to whoever *uses* it.

```go
// package billing — the CONSUMER declares what it needs
package billing

type AccountFinder interface {
	FindByID(ctx context.Context, id int64) (Account, error)
}

type Service struct {
	accounts AccountFinder // depends on behavior, not on a package
}

func (s Service) Charge(ctx context.Context, id int64, amt int64) error {
	acct, err := s.accounts.FindByID(ctx, id)
	if err != nil {
		return fmt.Errorf("charge %d: %w", id, err)
	}
	...
}
```

```go
// package postgres — the PRODUCER knows nothing about billing
package postgres

type Repo struct{ db *sql.DB }

func (r Repo) FindByID(ctx context.Context, id int64) (billing.Account, error) { ... }
```

`postgres` does not import `billing`'s interface. `billing` does not import `postgres`. Wiring happens in `main`:

```go
func main() {
	repo := postgres.New(db)
	svc := billing.Service{Accounts: repo}   // this is your entire DI container
	...
}
```

**This is Go's dependency injection.** No Spring context, no annotations, no reflection, no startup scanning. A `main.go` that is 100 lines of explicit construction is idiomatic and considered a feature: you can read the whole object graph in one place, and it is checked at compile time.

### The interface design rules

1. **Keep them tiny.** `io.Reader` has one method and is the most reused abstraction in the language. If your interface has 8 methods, you have written a Java interface.
2. **Accept interfaces, return structs.** Functions take the narrowest interface they need and return concrete types, so callers keep full information.
3. **Don't define an interface until you have a second implementation or a test double that needs one.** Premature `FooService`/`FooServiceImpl` pairs are the most common Go code smell in codebases written by Java teams.

### The empty interface and `any`

`any` (alias for `interface{}`) matches every type — Go's `Object`. Getting a concrete type back requires a type assertion:

```go
var v any = "hello"

s, ok := v.(string)      // safe form; ok == false instead of panicking
if !ok { ... }

switch x := v.(type) {   // type switch — like instanceof pattern matching
case string:
	fmt.Println("string of length", len(x))
case int:
	fmt.Println("int", x)
case error:
	fmt.Println("error", x)
default:
	fmt.Printf("unhandled %T\n", x)
}
```

Since generics arrived, `any` should be rare in your own APIs. Reach for it only at true boundaries (JSON, logging).

### The nil-interface trap

The single nastiest gotcha in Go, and it bites Java developers who return a typed nil:

```go
type MyErr struct{}
func (e *MyErr) Error() string { return "boom" }

func bad() error {
	var e *MyErr = nil
	return e            // an interface holding (type=*MyErr, value=nil)
}

func main() {
	if bad() != nil {   // TRUE! The interface itself is not nil.
		fmt.Println("surprise")
	}
}
```

Rule: **never declare a concrete error variable and return it.** Return `nil` literally, or return the error from a call.

## 2.2 Errors in depth

### Creating errors

```go
errors.New("account not found")                  // static
fmt.Errorf("charge account %d: %w", id, err)     // wrapped, with context
```

`%w` wraps — it preserves the original error for later inspection, exactly like exception chaining with `initCause`. Use `%w` when the caller might care about the underlying cause; use `%v` when you are deliberately hiding it.

### Sentinel errors — your checked exceptions

```go
var (
	ErrNotFound     = errors.New("account not found")
	ErrInsufficient = errors.New("insufficient funds")
)

func (s Service) Withdraw(...) error {
	if bal < amt {
		return fmt.Errorf("withdraw %d from %d: %w", amt, id, ErrInsufficient)
	}
	...
}

// Caller — the equivalent of catch (InsufficientFundsException e)
if err := svc.Withdraw(ctx, id, amt); err != nil {
	switch {
	case errors.Is(err, ErrInsufficient):
		http.Error(w, "insufficient funds", http.StatusPaymentRequired)
	case errors.Is(err, ErrNotFound):
		http.Error(w, "no such account", http.StatusNotFound)
	default:
		http.Error(w, "internal error", http.StatusInternalServerError)
	}
	return
}
```

`errors.Is` walks the whole `%w` chain — it is `instanceof` for sentinel values.

### Custom error types — exceptions with fields

```go
type ValidationError struct {
	Field  string
	Reason string
}

func (e *ValidationError) Error() string {
	return fmt.Sprintf("invalid %s: %s", e.Field, e.Reason)
}

// Extracting it: errors.As is instanceof + cast
var ve *ValidationError
if errors.As(err, &ve) {
	fmt.Println("bad field:", ve.Field)
}
```

Go 1.26 adds the generic, type-safe form, which reads much better:

```go
if ve, ok := errors.AsType[*ValidationError](err); ok {
	fmt.Println("bad field:", ve.Field)
}
```

Joining multiple errors (validation of many fields at once):

```go
var errs []error
if u.Email == "" { errs = append(errs, &ValidationError{"email", "required"}) }
if u.Age < 0    { errs = append(errs, &ValidationError{"age", "must be >= 0"}) }
return errors.Join(errs...)   // nil if errs is empty — a nice property
```

### The error-handling style guide

| Situation | Do |
|---|---|
| You can't handle it here | `return fmt.Errorf("doing X: %w", err)` — add context, don't log |
| You handled it | log at the boundary (HTTP handler / worker loop), once |
| It's a programmer bug (nil map, impossible state) | `panic` — and only here |
| It's expected and the caller must branch on it | sentinel error or custom type |
| Deep in a library, at every level | **don't log and return** — that double-reports; choose one |

The "add context and return" habit gives you stack-trace-equivalent information without stack traces: `charge account 42: query balances: dial tcp 10.0.0.5:5432: connect: connection refused` tells you more than most Java stack traces do.

## 2.3 Generics

Go got generics in 1.18. They cover the 80% case (containers, utility functions) and deliberately omit the rest.

```go
// Type parameters look like Java's, with constraints instead of `extends`
func Map[T, U any](in []T, f func(T) U) []U {
	out := make([]U, 0, len(in))
	for _, v := range in {
		out = append(out, f(v))
	}
	return out
}

names := Map(accounts, func(a Account) string { return a.Owner })
```

Constraints are interfaces that may list types as well as methods:

```go
type Number interface {
	~int | ~int64 | ~float64   // ~ means "any type whose underlying type is this"
}

func Sum[T Number](vs []T) T {
	var total T
	for _, v := range vs {
		total += v
	}
	return total
}
```

The `golang.org/x/exp/constraints` package (and the stdlib `cmp` package) provides `Ordered`, `cmp.Compare`, and friends.

**What Go generics do NOT have**, and the workarounds:

| Java | Go | Workaround |
|---|---|---|
| Generic methods on a type | ❌ methods can't add type params | make it a package-level function |
| Wildcards `? extends T` | ❌ | design a constraint interface |
| Type erasure + reflection tricks | ❌ | code generation (`go generate`) or `any` |
| Generic struct with method constraints | partial | constrain at the function |

**Idiomatic advice:** most Go code does not need generics. Use them for containers and small helpers; use interfaces for behavior. A codebase heavy in type parameters usually signals a Java or C# design being transplanted.

## 2.4 The standard library tour you actually need

| Package | Replaces (Java) | Use it for |
|---|---|---|
| `fmt` | `String.format`, `System.out` | formatting, `Stringer` |
| `strings` / `strconv` | `String`, `Integer.parseInt` | manipulation, parsing |
| `bytes` | `ByteArrayOutputStream` | byte buffers |
| `errors` | exception plumbing | `Is`, `As`, `Join` |
| `io` | `InputStream`/`OutputStream` | `Reader`/`Writer` interfaces |
| `os` | `System`, `File` | env, files, args, signals |
| `time` | `java.time` | durations, timers, formatting |
| `encoding/json` | Jackson | marshal/unmarshal |
| `net/http` | Servlet API + HttpClient | server **and** client |
| `context` | (no equivalent) | cancellation + deadlines |
| `sync` / `sync/atomic` | `java.util.concurrent` | mutexes, once, waitgroups |
| `log/slog` | SLF4J + Logback | structured logging |
| `testing` | JUnit | tests, benchmarks, fuzzing |
| `slices` / `maps` | Stream API (partly) | sort, search, transform |
| `database/sql` | JDBC | SQL access |

### `time` — one gotcha worth calling out

Go's reference-time formatting is unlike anything in Java:

```go
t := time.Now()
t.Format("2006-01-02 15:04:05")   // the layout IS an example timestamp
t.Format(time.RFC3339)            // prefer the named constants

d := 250 * time.Millisecond       // durations are typed, not longs
time.Sleep(d)
deadline := time.Now().Add(5 * time.Second)
```

The magic numbers spell out `01/02 03:04:05PM '06 -0700` — month, day, hour, minute, second, year, zone. Use the `time.RFC3339` constants and you will rarely need to remember it.

### JSON

```go
type Account struct {
	ID      int64     `json:"id"`
	Owner   string    `json:"owner"`
	Balance int64     `json:"balance_minor"`
	Closed  bool      `json:"closed,omitempty"`  // omit when false/zero
	Secret  string    `json:"-"`                 // never serialized
	Created time.Time `json:"created_at"`
}

b, err := json.Marshal(acct)          // like ObjectMapper.writeValueAsBytes
var a2 Account
err = json.Unmarshal(b, &a2)          // note the & — unmarshal needs a pointer
```

Differences from Jackson that trip people up:

- Only **exported** (capitalized) fields are serialized. A lowercase field is invisible to `encoding/json`.
- Unknown JSON fields are silently ignored by default. To reject them, use `json.Decoder` with `DisallowUnknownFields()`.
- There are no annotations for date formats; implement `MarshalJSON`/`UnmarshalJSON` on a custom type if you need one.
- Missing vs zero is ambiguous unless you use a pointer field (`*string`) — the Go equivalent of Jackson's `Optional` handling.

## 2.5 Week 2 exercise — a text-analysis library

Write a package `textstat` that a *different* package consumes, to force good boundaries.

**Requirements**

1. `func Analyze(r io.Reader) (Report, error)` — take an `io.Reader`, not a filename. (This is the single most important Go API habit: your function now works with files, HTTP bodies, strings, and test fixtures for free.)
2. `Report` holds word count, unique words, top-10 words by frequency, average word length.
3. Define `ErrEmptyInput` as a sentinel and a `ParseError` custom type with a `Line` field; use `errors.Is` and `errors.As` in the consuming package.
4. Write a generic `TopN[T any](items map[T]int, n int) []Pair[T]` helper.
5. Provide a `String()` method on `Report`.

**Skills checked:** consumer-defined interfaces, `io.Reader`, sentinel + typed errors, wrapping, generics, `Stringer`.

**Stretch:** add a second implementation that streams with `bufio.Scanner` and benchmark both with `go test -bench`.
