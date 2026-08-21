<div class="page-break"></div>

# Week 3 — Concurrency

This is the week where Go stops feeling like "Java with less typing" and starts feeling like a different language. Take it slowly; the patterns here are what you will be paid for.

## 3.1 Goroutines

```go
go doWork()                      // fire and forget
go func(id int) {                // closure with an argument
	fmt.Println("worker", id)
}(7)
```

That is the entire API. No `Thread`, no `ExecutorService`, no `submit`. But three rules apply immediately:

1. **`main` returning kills every goroutine.** No daemon/non-daemon distinction. You must wait explicitly.
2. **A panic in any goroutine crashes the whole process.** There is no per-thread uncaught-exception handler that isolates it. Recover inside long-lived goroutines you don't control.
3. **A goroutine that blocks forever leaks.** There is no `Thread.stop()`. Cancellation is cooperative, via `context`.

```go
// Rule 3 in action — the most common Go memory leak
func leak() {
	ch := make(chan int)
	go func() { ch <- 1 }()  // blocks forever if nobody reads; goroutine never dies
}
```

Go 1.26 ships an experimental **goroutine leak profile** that finds exactly these — goroutines blocked on synchronization primitives nothing can reach any more. Worth turning on in your test suite.

## 3.2 Channels

A channel is a typed, blocking queue that is also a synchronization primitive.

```go
ch := make(chan int)        // unbuffered: send blocks until a receiver is ready
buf := make(chan int, 100)  // buffered: like ArrayBlockingQueue(100)

ch <- 42                    // send
v := <-ch                   // receive
v, ok := <-ch               // ok == false once the channel is closed and drained

close(ch)                   // only the SENDER closes, and only once
for v := range ch { ... }   // ranges until closed
```

| Java | Go |
|---|---|
| `BlockingQueue.put/take` | `ch <- v` / `<-ch` |
| `SynchronousQueue` | unbuffered channel |
| `ArrayBlockingQueue(n)` | `make(chan T, n)` |
| poison pill to stop consumers | `close(ch)` |
| `CompletableFuture<T>` | `ch := make(chan T, 1)` returned from a function |

**Channel axioms** (memorize these — they explain every deadlock you will write):

- Send on a nil channel: blocks forever. Receive on nil: blocks forever.
- Send on a closed channel: **panic**. Close a closed channel: **panic**.
- Receive from a closed channel: returns the zero value immediately, `ok == false`.
- Only the sender should close, because only the sender knows when it's done.

## 3.3 `select` — the multiplexer

```go
select {
case v := <-work:
	process(v)
case res := <-results:
	handle(res)
case <-time.After(2 * time.Second):
	return errors.New("timeout")
case <-ctx.Done():
	return ctx.Err()
default:
	// runs if NO other case is ready — makes the select non-blocking
}
```

`select` has no Java equivalent at all. It is what makes timeouts, cancellation, and fan-in composable instead of framework features.

## 3.4 `context.Context` — the spine of every Go service

`Context` carries a deadline, a cancellation signal, and request-scoped values across API boundaries. Every function that does I/O should take one as its **first parameter**.

```go
func (s Service) Charge(ctx context.Context, id int64) error { ... }
```

Java has no single equivalent; it is roughly `ThreadLocal` + `Future.cancel()` + a request-scoped timeout, made explicit and passed by hand.

```go
// Timeout — the most common use
ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
defer cancel()                        // ALWAYS defer cancel — leaks otherwise

rows, err := db.QueryContext(ctx, "SELECT ...")   // aborts at 3s

// Manual cancellation
ctx, cancel := context.WithCancel(parent)
go worker(ctx)
cancel()                              // worker's <-ctx.Done() fires

// Request-scoped values — use sparingly, and with a private key type
type ctxKey struct{}
ctx = context.WithValue(ctx, ctxKey{}, requestID)
id, _ := ctx.Value(ctxKey{}).(string)
```

**Context rules**

- First parameter, always named `ctx`. Never store it in a struct.
- Never pass `nil`; use `context.Background()` at the top (main, tests) and `context.TODO()` when you haven't wired it yet.
- Values are for request-scoped metadata (request ID, auth subject, trace span) — **not** for passing your dependencies. That is what struct fields are for.
- Respect it: in any loop that might run long, `select { case <-ctx.Done(): return ctx.Err(); default: }`.

## 3.5 `sync` — when channels are the wrong tool

> "Don't communicate by sharing memory; share memory by communicating." — and yet, sometimes a mutex is simply correct. Use a mutex for protecting state; use channels for transferring ownership of data.

```go
type Counter struct {
	mu sync.Mutex
	n  map[string]int
}

func (c *Counter) Inc(key string) {
	c.mu.Lock()
	defer c.mu.Unlock()      // your synchronized block
	c.n[key]++
}

var once sync.Once           // lazy singleton init
once.Do(func() { conn = connect() })

var rw sync.RWMutex          // ReadWriteLock
rw.RLock(); defer rw.RUnlock()

var wg sync.WaitGroup        // CountDownLatch
for _, u := range urls {
	wg.Add(1)
	go func() {              // Go 1.22+: no loop-variable capture bug
		defer wg.Done()
		fetch(u)
	}()
}
wg.Wait()

atomic.AddInt64(&hits, 1)    // AtomicLong
var flag atomic.Bool         // typed atomics (Go 1.19+)
```

<div class="callout">
<strong>Loop-variable gotcha, now fixed:</strong> before Go 1.22, <code>for _, u := range urls { go func(){ fetch(u) }() }</code> captured a single shared <code>u</code> and every goroutine saw the last value — the exact bug Java's "effectively final" rule prevents by refusing to compile. Since Go 1.22 each iteration gets a fresh variable. If you read older tutorials that pass the variable as an argument, that is why.
</div>

## 3.6 The five patterns you will actually use

### 1. Worker pool (bounded parallelism)

```go
jobs := make(chan Job)
results := make(chan Result)

for w := 0; w < runtime.NumCPU(); w++ {
	go func() {
		for j := range jobs {       // exits when jobs is closed
			results <- process(j)
		}
	}()
}
```

### 2. `errgroup` — the one dependency worth adding

`golang.org/x/sync/errgroup` is `WaitGroup` + first-error propagation + context cancellation. It is what you actually want 90% of the time.

```go
import "golang.org/x/sync/errgroup"

g, ctx := errgroup.WithContext(ctx)
g.SetLimit(10)                       // bound concurrency, like a fixed thread pool

results := make([]Page, len(urls))
for i, url := range urls {
	g.Go(func() error {
		p, err := fetch(ctx, url)    // ctx is cancelled as soon as ANY task errors
		if err != nil {
			return fmt.Errorf("fetch %s: %w", url, err)
		}
		results[i] = p               // safe: distinct indices, no shared slice header
		return nil
	})
}
if err := g.Wait(); err != nil {     // returns the FIRST error
	return err
}
```

This is `CompletableFuture.allOf` with sane cancellation, in nine lines.

### 3. Fan-out / fan-in

```go
func merge(chans ...<-chan Result) <-chan Result {
	out := make(chan Result)
	var wg sync.WaitGroup
	for _, c := range chans {
		wg.Add(1)
		go func() { defer wg.Done(); for v := range c { out <- v } }()
	}
	go func() { wg.Wait(); close(out) }()
	return out
}
```

### 4. Pipeline with cancellation

```go
func gen(ctx context.Context, nums ...int) <-chan int {
	out := make(chan int)
	go func() {
		defer close(out)
		for _, n := range nums {
			select {
			case out <- n:
			case <-ctx.Done():   // downstream gave up — don't leak
				return
			}
		}
	}()
	return out
}
```

### 5. Timeout with a result

```go
func fetchWithTimeout(ctx context.Context, url string) (Page, error) {
	ctx, cancel := context.WithTimeout(ctx, 2*time.Second)
	defer cancel()

	type res struct {
		p   Page
		err error
	}
	ch := make(chan res, 1)          // BUFFERED — so the goroutine can exit on timeout
	go func() { p, err := fetch(url); ch <- res{p, err} }()

	select {
	case r := <-ch:
		return r.p, r.err
	case <-ctx.Done():
		return Page{}, ctx.Err()
	}
}
```

That buffer of 1 is not decoration. With an unbuffered channel, if the timeout fires first, nobody ever receives and the goroutine blocks forever — a textbook leak.

## 3.7 The race detector

Java gives you `volatile`, the JMM, and hope. Go gives you a race detector that is genuinely reliable:

```bash
go test -race ./...
go run -race ./cmd/api
```

It instruments memory access and reports the two conflicting goroutines with full stacks. Run your entire test suite with `-race` in CI. It costs ~5–10× CPU and ~5× memory, so it is a CI/test tool, not a production flag.

## 3.8 Week 3 exercise — concurrent link checker

**Requirements**

1. `checker.Check(ctx context.Context, urls []string, concurrency int) ([]Result, error)`
2. Use `errgroup` with `SetLimit(concurrency)`.
3. Each request gets a per-request timeout via `context.WithTimeout`; the whole run respects the caller's `ctx`.
4. `Result` records URL, status code, latency (`time.Duration`), and error.
5. Aggregate counts safely — either a mutex-protected map or a results channel drained by one goroutine.
6. Handle `ctx.Done()` so pressing Ctrl-C (`signal.NotifyContext`) stops everything within 100 ms.

```go
ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
defer stop()
```

**Skills checked:** goroutines, channels, `select`, context propagation, `errgroup`, graceful shutdown, race-free aggregation.

**Verify:** `go test -race ./...` must be clean, and the tool must exit promptly on Ctrl-C rather than hanging.
