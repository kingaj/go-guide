<div class="page-break"></div>

# Week 4 — HTTP with the Standard Library

Resist the urge to `go get github.com/gin-gonic/gin` this week. Every Go framework is a thin layer over the two interfaces you are about to learn, and understanding them is what separates Go developers from Java developers writing Go.

## 4.1 The two interfaces that are the whole web stack

```go
type Handler interface {
	ServeHTTP(w http.ResponseWriter, r *http.Request)
}

type HandlerFunc func(http.ResponseWriter, *http.Request)  // adapter: a func IS a Handler
```

That is it. `http.ResponseWriter` is your `HttpServletResponse`, `*http.Request` is your `HttpServletRequest`, and `ServeHTTP` is `doGet`/`doPost` merged. Spring MVC, Gin, Echo, and Chi are all elaborate ways of producing an `http.Handler`.

## 4.2 A real server, stdlib only

Since Go 1.22, `http.ServeMux` supports **methods and path variables**, which removed the main reason people used to reach for a router library.

```go
package main

import (
	"context"
	"encoding/json"
	"errors"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"
)

func main() {
	logger := slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{
		Level: slog.LevelInfo,
	}))

	svc := NewAccountService()
	mux := http.NewServeMux()

	// Method + wildcard patterns — Go 1.22+
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("ok"))
	})
	mux.HandleFunc("GET /v1/accounts/{id}", handleGetAccount(svc, logger))
	mux.HandleFunc("POST /v1/accounts", handleCreateAccount(svc, logger))

	// Middleware is just wrapping
	handler := RequestID(Logging(logger, Recover(logger, mux)))

	srv := &http.Server{
		Addr:              ":8080",
		Handler:           handler,
		ReadHeaderTimeout: 5 * time.Second,   // set these; the zero value is NO timeout
		ReadTimeout:       15 * time.Second,
		WriteTimeout:      30 * time.Second,
		IdleTimeout:       60 * time.Second,
	}

	// Graceful shutdown — the Go equivalent of a Spring shutdown hook
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	go func() {
		logger.Info("listening", "addr", srv.Addr)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			logger.Error("server failed", "err", err)
			os.Exit(1)
		}
	}()

	<-ctx.Done()
	logger.Info("shutting down")

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	if err := srv.Shutdown(shutdownCtx); err != nil {
		logger.Error("forced shutdown", "err", err)
	}
}
```

<div class="callout">
<strong>Production rule:</strong> <code>http.ListenAndServe(":8080", mux)</code> is fine in tutorials and wrong in production — the default server has <em>no timeouts at all</em>, so a slow client can hold a connection indefinitely. Always construct an <code>&amp;http.Server{}</code> with explicit timeouts.
</div>

## 4.3 Handlers, dependencies, and the closure pattern

In Spring you inject dependencies into a `@RestController`. In Go, the cleanest equivalent is a function that *returns* a handler, closing over what it needs:

```go
func handleGetAccount(svc *AccountService, log *slog.Logger) http.HandlerFunc {
	// one-time setup can go here — it runs at wiring time, not per request
	return func(w http.ResponseWriter, r *http.Request) {
		idStr := r.PathValue("id")            // Go 1.22+ path variable
		id, err := strconv.ParseInt(idStr, 10, 64)
		if err != nil {
			writeError(w, http.StatusBadRequest, "invalid id")
			return
		}

		acct, err := svc.Get(r.Context(), id) // ALWAYS propagate r.Context()
		switch {
		case errors.Is(err, ErrNotFound):
			writeError(w, http.StatusNotFound, "account not found")
			return
		case err != nil:
			log.ErrorContext(r.Context(), "get account", "id", id, "err", err)
			writeError(w, http.StatusInternalServerError, "internal error")
			return
		}

		writeJSON(w, http.StatusOK, acct)
	}
}
```

The alternative — a struct with methods — is equally idiomatic and better when several handlers share the same dependencies:

```go
type API struct {
	svc *AccountService
	log *slog.Logger
}

func (a *API) GetAccount(w http.ResponseWriter, r *http.Request) { ... }
func (a *API) CreateAccount(w http.ResponseWriter, r *http.Request) { ... }

// wiring
api := &API{svc: svc, log: logger}
mux.HandleFunc("GET /v1/accounts/{id}", api.GetAccount)
```

### JSON helpers you should write once

```go
func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)                    // MUST come after headers, before body
	if err := json.NewEncoder(w).Encode(v); err != nil {
		// too late to change the status — just log it
		slog.Error("encode response", "err", err)
	}
}

type errorBody struct {
	Error string `json:"error"`
}

func writeError(w http.ResponseWriter, status int, msg string) {
	writeJSON(w, status, errorBody{Error: msg})
}

func decodeJSON[T any](r *http.Request) (T, error) {
	var v T
	dec := json.NewDecoder(http.MaxBytesReader(nil, r.Body, 1<<20)) // cap at 1 MB
	dec.DisallowUnknownFields()
	if err := dec.Decode(&v); err != nil {
		return v, fmt.Errorf("decode body: %w", err)
	}
	return v, nil
}
```

Order matters: set headers → `WriteHeader(status)` → write body. Calling `WriteHeader` twice logs a warning and ignores the second call; writing the body first implicitly sends a 200.

## 4.4 Middleware — Go's filter chain

A middleware is a function `func(http.Handler) http.Handler`. That is the entire contract, and it is why middleware from unrelated libraries composes.

```go
func Logging(log *slog.Logger, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		rec := &statusRecorder{ResponseWriter: w, status: http.StatusOK}

		next.ServeHTTP(rec, r)

		log.InfoContext(r.Context(), "request",
			"method", r.Method,
			"path", r.URL.Path,
			"status", rec.status,
			"duration_ms", time.Since(start).Milliseconds(),
			"request_id", RequestIDFrom(r.Context()),
		)
	})
}

// To capture the status code you must wrap ResponseWriter
type statusRecorder struct {
	http.ResponseWriter
	status int
}

func (r *statusRecorder) WriteHeader(code int) {
	r.status = code
	r.ResponseWriter.WriteHeader(code)
}

func Recover(log *slog.Logger, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		defer func() {
			if rec := recover(); rec != nil {
				log.Error("panic", "err", rec, "stack", string(debug.Stack()))
				writeError(w, http.StatusInternalServerError, "internal error")
			}
		}()
		next.ServeHTTP(w, r)
	})
}

func RequestID(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		id := r.Header.Get("X-Request-Id")
		if id == "" {
			id = uuid.NewString()
		}
		ctx := context.WithValue(r.Context(), reqIDKey{}, id)
		w.Header().Set("X-Request-Id", id)
		next.ServeHTTP(w, r.WithContext(ctx))
	})
}
```

Chaining reads inside-out, which gets ugly fast. A tiny helper fixes it:

```go
type Middleware func(http.Handler) http.Handler

func Chain(h http.Handler, mw ...Middleware) http.Handler {
	for i := len(mw) - 1; i >= 0; i-- {
		h = mw[i](h)
	}
	return h
}

handler := Chain(mux, RequestIDMW, LoggingMW(logger), RecoverMW(logger), CORS)
```

| Spring | Go |
|---|---|
| `Filter` / `HandlerInterceptor` | `func(http.Handler) http.Handler` |
| `@ControllerAdvice` exception handler | recover middleware + error mapping helper |
| `@RequestMapping` | `mux.HandleFunc("GET /path/{id}", ...)` |
| `@PathVariable` | `r.PathValue("id")` |
| `@RequestParam` | `r.URL.Query().Get("q")` |
| `@RequestBody` | `json.NewDecoder(r.Body).Decode(&v)` |
| `@ResponseStatus` | `w.WriteHeader(code)` |
| `ResponseEntity<T>` | `writeJSON(w, status, v)` |

## 4.5 Validation

Go has no `@Valid`/JSR-380 in the stdlib. Two approaches:

**Hand-written (idiomatic, zero dependencies):**

```go
type CreateAccountRequest struct {
	Owner    string `json:"owner"`
	Currency string `json:"currency"`
}

func (r CreateAccountRequest) Validate() error {
	var errs []error
	if strings.TrimSpace(r.Owner) == "" {
		errs = append(errs, &ValidationError{Field: "owner", Reason: "required"})
	}
	if len(r.Currency) != 3 {
		errs = append(errs, &ValidationError{Field: "currency", Reason: "must be ISO-4217"})
	}
	return errors.Join(errs...)
}
```

**Tag-based (`go-playground/validator`, what Gin uses under the hood):**

```go
type CreateAccountRequest struct {
	Owner    string `json:"owner"    validate:"required,min=2,max=120"`
	Currency string `json:"currency" validate:"required,len=3,uppercase"`
	Email    string `json:"email"    validate:"omitempty,email"`
}

validate := validator.New()
if err := validate.Struct(req); err != nil { ... }
```

If you miss Bean Validation, use the tag-based library. If you value explicitness and want validation errors you fully control, hand-write it — most production Go codebases do a mix: tags for shape, hand-written for business rules.

## 4.6 The HTTP client (you will need it in Week 9)

```go
// Never use http.DefaultClient in production — it has no timeout.
var client = &http.Client{
	Timeout: 10 * time.Second,
	Transport: &http.Transport{
		MaxIdleConns:        100,
		MaxIdleConnsPerHost: 10,     // default is 2 — far too low for microservices
		IdleConnTimeout:     90 * time.Second,
	},
}

func fetchAccount(ctx context.Context, id int64) (Account, error) {
	url := fmt.Sprintf("https://api.internal/accounts/%d", id)
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return Account{}, err
	}
	req.Header.Set("Accept", "application/json")

	resp, err := client.Do(req)
	if err != nil {
		return Account{}, fmt.Errorf("call accounts: %w", err)
	}
	defer resp.Body.Close()            // ALWAYS — otherwise you leak connections

	if resp.StatusCode != http.StatusOK {
		return Account{}, fmt.Errorf("accounts returned %d", resp.StatusCode)
	}

	var a Account
	if err := json.NewDecoder(resp.Body).Decode(&a); err != nil {
		return Account{}, fmt.Errorf("decode account: %w", err)
	}
	return a, nil
}
```

Two rules: **always `defer resp.Body.Close()`**, and **reuse one `*http.Client`** (it is safe for concurrent use and pools connections — creating one per request destroys keep-alive, which is the Go version of `new RestTemplate()` in a loop).

## 4.7 Configuration

Twelve-factor style, no `application.yml` needed:

```go
type Config struct {
	Port        string
	DatabaseURL string
	LogLevel    slog.Level
	Timeout     time.Duration
}

func Load() (Config, error) {
	c := Config{
		Port:     getEnv("PORT", "8080"),
		LogLevel: slog.LevelInfo,
		Timeout:  15 * time.Second,
	}
	c.DatabaseURL = os.Getenv("DATABASE_URL")
	if c.DatabaseURL == "" {
		return c, errors.New("DATABASE_URL is required")
	}
	if d := os.Getenv("HTTP_TIMEOUT"); d != "" {
		parsed, err := time.ParseDuration(d)
		if err != nil {
			return c, fmt.Errorf("HTTP_TIMEOUT: %w", err)
		}
		c.Timeout = parsed
	}
	return c, nil
}
```

Popular libraries if you want layered config: `spf13/viper` (files + env + flags, the closest thing to Spring's `@ConfigurationProperties`), `kelseyhightower/envconfig` (struct tags → env), `caarlos0/env`. Start with plain `os.Getenv`; add a library when you have three environments and real precedence rules.

## 4.8 Week 4 exercise — Ledger API v0

Build the capstone's first version with **zero third-party dependencies**.

**Endpoints**

```
GET    /healthz
POST   /v1/accounts              {"owner":"Ada","currency":"USD"}
GET    /v1/accounts/{id}
GET    /v1/accounts?owner=Ada    (query filter)
POST   /v1/accounts/{id}/entries {"amount_minor":-2500,"memo":"coffee"}
GET    /v1/accounts/{id}/balance
```

**Requirements**

1. In-memory store guarded by a `sync.RWMutex` (Postgres arrives in Week 7).
2. Middleware chain: request ID → logging (`slog` JSON) → recover → the mux.
3. Full timeouts on `http.Server`, graceful shutdown on SIGTERM within 15 s.
4. Consistent error envelope; map sentinel errors to status codes in one place.
5. Body size limit, `DisallowUnknownFields`, and validation on every write endpoint.
6. `r.Context()` propagated into every service call.

**Verify:** `curl` each endpoint; confirm the process exits cleanly on Ctrl-C mid-request, and that a panic in a handler returns 500 rather than killing the server.
