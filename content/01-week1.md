<div class="page-break"></div>

# Week 1 — The Language, Fast

## 1.1 Your first module

Maven has `pom.xml`; Go has `go.mod`. It is 4 lines long, not 400.

```bash
mkdir ledger && cd ledger
go mod init github.com/yourname/ledger
```

```
module github.com/yourname/ledger

go 1.26
```

The module path is a URL because that is literally how dependencies are fetched — there is no central repository like Maven Central, just Git hosts plus a caching proxy (`proxy.golang.org`) and a checksum database (`sum.golang.org`) that Go uses automatically.

Adding a dependency:

```bash
go get github.com/gin-gonic/gin       # adds to go.mod, records hash in go.sum
go mod tidy                            # removes unused, adds missing — run this constantly
go mod why github.com/some/pkg         # "why is this in my build?"
go mod vendor                          # optional: commit dependencies into ./vendor
```

`go.sum` is the equivalent of a lockfile plus checksums. Commit both files.

<div class="callout">
<strong>Java habit to drop:</strong> there are no version ranges and no dependency-mediation surprises. Go uses <em>minimal version selection</em> — your build gets the lowest version that satisfies all requirements, so builds are reproducible without a lockfile ceremony. Upgrade explicitly with <code>go get -u ./...</code>.
</div>

## 1.2 The whole syntax in one file

```go
package main

import (
	"fmt"
	"strings"
)

// Constants — untyped by default, which makes them flexible.
const MaxRetries = 3

// A struct is a POJO with no boilerplate. Tags replace annotations.
type Account struct {
	ID      int64  `json:"id"`
	Owner   string `json:"owner"`
	Balance int64  `json:"balance_minor"` // money in minor units — never float
	closed  bool   // lowercase = package-private
}

// A method. The (a Account) part is the receiver — Go's version of `this`.
func (a Account) Label() string {
	return fmt.Sprintf("%s (#%d)", a.Owner, a.ID)
}

// Pointer receiver: needed to MUTATE the value.
func (a *Account) Close() {
	a.closed = true
}

// Multiple return values — the workhorse of Go APIs.
func Divide(a, b int) (int, error) {
	if b == 0 {
		return 0, fmt.Errorf("division by zero")
	}
	return a / b, nil
}

func main() {
	acct := Account{ID: 1, Owner: "Ada", Balance: 25_000}
	acct.Close() // Go auto-takes the address; no &acct needed here

	fmt.Println(acct.Label())
	fmt.Println(strings.ToUpper(acct.Owner))

	if q, err := Divide(10, 2); err == nil {
		fmt.Println("quotient:", q)
	}
}
```

Things a Java developer will notice immediately:

- **No semicolons, no parentheses around conditions.** The compiler inserts semicolons at line ends, which is why `{` must be on the same line as `if`/`func`. This is not style — putting it on the next line is a compile error.
- **Types come after names**: `owner string`, not `String owner`. Read declarations left to right: "owner is a string".
- **`:=` declares and infers**; `var x int` declares with a zero value. Use `:=` inside functions, `var` at package level.
- **Unused imports and unused local variables are compile errors.** Not warnings. This feels hostile for about two days and then you stop writing dead code.

## 1.3 Types: what's different from Java

| Java | Go | Note |
|---|---|---|
| `int` (32-bit) | `int` | 64-bit on modern platforms; use `int64` when the width matters (DB IDs, wire formats) |
| `long` | `int64` | |
| `double` | `float64` | Never use for money — use `int64` minor units or `shopspring/decimal` |
| `boolean` | `bool` | |
| `String` (UTF-16) | `string` (UTF-8 bytes, immutable) | `len(s)` is **bytes**, not characters |
| `char` | `rune` (alias for `int32`) | one Unicode code point |
| `byte[]` | `[]byte` | |
| `T[]` | `[N]T` (array) / `[]T` (slice) | you almost always want a slice |
| `List<T>` | `[]T` | |
| `Map<K,V>` | `map[K]V` | |
| `Optional<T>` | `(T, bool)` or `*T` | |
| `enum` | `const` + `iota` + a named type | |
| `null` | `nil` | only for pointers, slices, maps, channels, funcs, interfaces |

### Enums, the Go way

```go
type Status int

const (
	StatusPending Status = iota // 0
	StatusPosted                // 1
	StatusVoided                // 2
)

func (s Status) String() string {
	switch s {
	case StatusPending:
		return "PENDING"
	case StatusPosted:
		return "POSTED"
	case StatusVoided:
		return "VOIDED"
	default:
		return fmt.Sprintf("Status(%d)", int(s))
	}
}
```

Implementing `String() string` makes your type print nicely everywhere — it is Go's `toString()`, and it is an interface (`fmt.Stringer`) you satisfy implicitly. Tools like `stringer` generate that switch for you: `go tool stringer -type=Status`.

For string-valued enums (safer across the wire), use a defined string type:

```go
type Currency string

const (
	USD Currency = "USD"
	EUR Currency = "EUR"
	INR Currency = "INR"
)
```

## 1.4 Slices — the one thing you must actually understand

A slice is a three-word header: pointer to a backing array, length, capacity. `ArrayList` hides this; Go does not, and the consequences show up in real bugs.

```go
s := make([]int, 0, 10) // len 0, cap 10 — like new ArrayList<>(10)
s = append(s, 1, 2, 3)  // append RETURNS a new header — always reassign
fmt.Println(len(s), cap(s)) // 3 10

sub := s[1:3]           // shares the SAME backing array — no copy
sub[0] = 99             // mutates s too!
fmt.Println(s)          // [1 99 3]

cp := make([]int, len(s))
copy(cp, s)             // explicit copy when you need independence

// Idiomatic iteration
for i, v := range s {
	fmt.Println(i, v)
}
for _, v := range s {   // _ discards the index
	fmt.Println(v)
}
```

Three rules that prevent 90% of slice bugs:

1. **Always write `s = append(s, x)`.** Ignoring the return value is the classic beginner bug.
2. **A sub-slice aliases its parent.** If you return `s[1:3]` from a function and the caller appends to it, they may stomp on your data. Use `slices.Clone` when handing out slices you still hold.
3. **`append` may or may not reallocate.** Never rely on aliasing behavior; it depends on capacity.

Since Go 1.21+ the `slices` and `maps` packages give you the Stream-like helpers you miss:

```go
import "slices"

slices.Contains(s, 99)                          // true
slices.Sort(s)
slices.SortFunc(accts, func(a, b Account) int { // like Comparator
	return int(a.Balance - b.Balance)
})
idx, found := slices.BinarySearch(s, 3)
s = slices.Delete(s, 1, 2)
```

## 1.5 Maps

```go
balances := map[string]int64{"ada": 100, "alan": 250}

balances["grace"] = 400
v, ok := balances["nobody"] // v == 0, ok == false — the Optional pattern
delete(balances, "alan")

if v, ok := balances["ada"]; ok {
	fmt.Println(v)
}

for k, v := range balances { // ITERATION ORDER IS RANDOMIZED, by design
	fmt.Println(k, v)
}
```

Map gotchas for Java developers:

- Reading a missing key returns the **zero value**, not null and not an exception. Use the two-value form when absence matters.
- Iteration order is deliberately randomized on every run. If you need order, collect keys and sort them (`slices.Sorted(maps.Keys(m))` in Go 1.23+).
- **A nil map panics on write.** `var m map[string]int; m["a"] = 1` → panic. Always `m := map[string]int{}` or `make(map[string]int)`.
- Maps are **not** concurrency-safe. Concurrent read+write triggers a runtime throw (Go detects it and crashes loudly). Use `sync.Mutex` or `sync.Map`.

## 1.6 Pointers without the fear

Go has pointers but no pointer arithmetic. Think of them exactly like Java references, with one addition: you get to choose whether a value is copied or shared.

```go
func rename(a Account)  { a.Owner = "X" }  // operates on a COPY — caller unaffected
func rename2(a *Account) { a.Owner = "X" } // operates on the original

acct := Account{Owner: "Ada"}
rename(acct)          // still "Ada"
rename2(&acct)        // now "X"
```

**When to use a pointer receiver** (`func (a *Account) ...`):

- the method mutates the receiver, **or**
- the struct is large (copying is wasteful), **or**
- the type contains a `sync.Mutex` or similar (copying a mutex is a bug — `go vet` catches it)

**Consistency rule:** if any method on a type needs a pointer receiver, give *all* its methods pointer receivers. Mixed receivers create subtle interface-satisfaction surprises.

## 1.7 Control flow

```go
// if with an initializer — scopes the variable to the if
if err := doThing(); err != nil {
	return err
}

// switch: no fallthrough by default, no break needed
switch status {
case StatusPending, StatusPosted:   // multiple values, no chaining
	fmt.Println("active")
default:
	fmt.Println("inactive")
}

// switch with no expression = clean if/else chain
switch {
case balance < 0:
	return ErrOverdrawn
case balance == 0:
	return ErrEmpty
}

// the ONLY loop keyword
for i := 0; i < 10; i++ { }        // classic
for cond { }                        // while
for { break }                       // infinite
for i := range 10 { fmt.Println(i) }// Go 1.22+: range over int
for k, v := range m { }             // range

// defer — runs when the function returns. Like try-with-resources, but explicit.
f, err := os.Open("data.txt")
if err != nil {
	return err
}
defer f.Close()
```

`defer` is your `finally`. Deferred calls run LIFO, they run even if the function panics, and their arguments are evaluated *at defer time*, not at run time — a classic gotcha:

```go
for _, name := range files {
	f, _ := os.Open(name)
	defer f.Close()   // BUG: all files stay open until the function returns
}

// Fix: extract a function, or close explicitly in the loop
for _, name := range files {
	func() {
		f, _ := os.Open(name)
		defer f.Close()
		process(f)
	}()
}
```

## 1.8 Week 1 exercise — `gledger` CLI

Build a command-line tool that reads a CSV of transactions and prints a balance summary.

**Requirements**

1. `gledger summarize --file txns.csv --currency USD`
2. Parse flags with the stdlib `flag` package (no third-party CLI library yet).
3. Define `type Transaction struct` with an amount in `int64` minor units and a `Status` enum with a `String()` method.
4. Read the CSV with `encoding/csv`, aggregate per account into a `map[string]int64`.
5. Print a table sorted by account name — deterministic output.
6. Exit with a non-zero status and a message on `os.Stderr` if the file is missing.

**Skills checked:** modules, structs, methods, slices, maps, `iota` enums, errors as values, `defer`.

**Stretch:** add `--json` to emit the summary as JSON (preview of Week 4), and make the aggregation a separate package `internal/ledger` so you practice the package boundary.

<div class="callout">
<strong>Verify yourself:</strong> run <code>go vet ./...</code> and <code>gofmt -l .</code> — both should be silent. Then run <code>go test ./...</code>; even with no tests it should say <em>no test files</em> rather than fail to build.
</div>
