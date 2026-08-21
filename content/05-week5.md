<div class="page-break"></div>

# Week 5 — Frameworks: Gin, Echo, Fiber, Chi

Now that you can write a service without one, here is what each framework actually buys you.

## 5.1 The landscape in 2026

| | **Gin** | **Echo** | **Fiber** | **Chi** | **stdlib** |
|---|---|---|---|---|---|
| GitHub stars | ~80k | ~31k | ~37k | ~20k | — |
| Built on | `net/http` | `net/http` | fasthttp | `net/http` | — |
| Throughput (hello world) | ~80k rps | ~80k rps | ~130k rps | ~80k rps | ~80k rps |
| Middleware ecosystem | largest | good | own ecosystem only | any `net/http` middleware | any |
| HTTP/2, HTTP/3 | yes | yes | **no HTTP/2** | yes | yes |
| Validation built in | yes (validator) | yes | yes | no | no |
| Learning curve | low | low | low (Express-like) | lowest | lowest |
| Feels like | Spring MVC lite | Spring MVC lite | Express.js | stdlib + router | — |

**How to choose, honestly:**

- **Gin** — the default. Biggest ecosystem, most Stack Overflow answers, most job postings. Pick it unless you have a reason not to. This is Go's "Spring Boot" in terms of gravitational pull, though it's ~5% the size.
- **Chi** — pick when you want stdlib compatibility above all. Chi handlers *are* `http.Handler`, so every piece of middleware ever written for `net/http` works, and you can delete Chi later with a small diff. My recommendation for services you expect to maintain for five years.
- **Echo** — pick if you prefer its error-handling model (handlers return `error`, one central handler maps it). Genuinely nice design, smaller community.
- **Fiber** — pick only if you have benchmarked and *proved* you need fasthttp's throughput. The 60% headline gain vanishes behind one database round-trip, and you give up HTTP/2, `net/http` middleware compatibility, and `context.Context` ergonomics.
- **stdlib** — completely viable since 1.22. Many teams now ship production services with `net/http` + a few helpers.

<div class="callout">
<strong>The framework question is much smaller in Go than in Java.</strong> Switching from Gin to Chi is a day of work on a mid-sized service, because the handler signature underneath is the same. Do not agonize.
</div>

## 5.2 The same endpoint, four ways

### Gin

```go
r := gin.New()
r.Use(gin.Recovery(), RequestIDMiddleware(), LoggerMiddleware(logger))

v1 := r.Group("/v1")
v1.Use(AuthMiddleware(jwtSecret))          // group-scoped, like a Spring interceptor path
{
	v1.GET("/accounts/:id", func(c *gin.Context) {
		id, err := strconv.ParseInt(c.Param("id"), 10, 64)
		if err != nil {
			c.JSON(http.StatusBadRequest, gin.H{"error": "invalid id"})
			return
		}
		acct, err := svc.Get(c.Request.Context(), id)   // note: c.Request.Context()
		if errors.Is(err, ErrNotFound) {
			c.JSON(http.StatusNotFound, gin.H{"error": "not found"})
			return
		}
		if err != nil {
			c.Error(err)
			c.JSON(http.StatusInternalServerError, gin.H{"error": "internal"})
			return
		}
		c.JSON(http.StatusOK, acct)
	})

	v1.POST("/accounts", func(c *gin.Context) {
		var req CreateAccountRequest
		if err := c.ShouldBindJSON(&req); err != nil {   // binding + validator tags
			c.JSON(http.StatusBadRequest, gin.H{"error": err.Error()})
			return
		}
		acct, err := svc.Create(c.Request.Context(), req)
		if err != nil {
			c.JSON(http.StatusInternalServerError, gin.H{"error": "internal"})
			return
		}
		c.JSON(http.StatusCreated, acct)
	})
}

srv := &http.Server{Addr: ":8080", Handler: r, ReadHeaderTimeout: 5 * time.Second}
```

Gin's `*gin.Context` bundles request, response, params, binding, and per-request key/value storage. It is convenient and it is also the reason Gin handlers aren't `http.Handler` — a real trade-off.

**Gin middleware:**

```go
func RequestIDMiddleware() gin.HandlerFunc {
	return func(c *gin.Context) {
		id := c.GetHeader("X-Request-Id")
		if id == "" { id = uuid.NewString() }
		c.Set("request_id", id)                   // per-request storage
		c.Header("X-Request-Id", id)
		c.Next()                                  // call the rest of the chain
	}
}

func AuthMiddleware(secret []byte) gin.HandlerFunc {
	return func(c *gin.Context) {
		tok := strings.TrimPrefix(c.GetHeader("Authorization"), "Bearer ")
		claims, err := verify(tok, secret)
		if err != nil {
			c.AbortWithStatusJSON(http.StatusUnauthorized, gin.H{"error": "unauthorized"})
			return                                 // Abort stops the chain
		}
		c.Set("subject", claims.Subject)
		c.Next()
	}
}
```

### Chi — stdlib handlers, better routing

```go
r := chi.NewRouter()
r.Use(middleware.RequestID)
r.Use(middleware.RealIP)
r.Use(middleware.Recoverer)
r.Use(middleware.Timeout(30 * time.Second))
r.Use(LoggingMW(logger))                     // your own net/http middleware works as-is

r.Route("/v1", func(r chi.Router) {
	r.Use(AuthMW(jwtSecret))
	r.Get("/accounts/{id}", api.GetAccount)   // plain http.HandlerFunc
	r.Post("/accounts", api.CreateAccount)
	r.Route("/accounts/{id}/entries", func(r chi.Router) {
		r.Post("/", api.AddEntry)
		r.Get("/", api.ListEntries)
	})
})

// inside the handler:
id := chi.URLParam(r, "id")
```

Everything you wrote in Week 4 keeps working. That is the whole pitch.

### Echo — handlers return errors

```go
e := echo.New()
e.Use(echomw.Recover(), echomw.RequestID(), echomw.Logger())

e.GET("/v1/accounts/:id", func(c echo.Context) error {
	id, err := strconv.ParseInt(c.Param("id"), 10, 64)
	if err != nil {
		return echo.NewHTTPError(http.StatusBadRequest, "invalid id")
	}
	acct, err := svc.Get(c.Request().Context(), id)
	if errors.Is(err, ErrNotFound) {
		return echo.NewHTTPError(http.StatusNotFound, "not found")
	}
	if err != nil {
		return err                                // central handler maps it
	}
	return c.JSON(http.StatusOK, acct)
})

e.HTTPErrorHandler = func(err error, c echo.Context) { ... }   // like @ControllerAdvice
```

Returning `error` from handlers is objectively cleaner than remembering to `return` after writing a response — a real class of Gin bug that Echo's design eliminates.

### Fiber — Express in Go

```go
app := fiber.New(fiber.Config{ReadTimeout: 10 * time.Second})
app.Use(recover.New(), requestid.New(), fiberlogger.New())

app.Get("/v1/accounts/:id", func(c *fiber.Ctx) error {
	id, err := strconv.ParseInt(c.Params("id"), 10, 64)
	if err != nil {
		return fiber.NewError(fiber.StatusBadRequest, "invalid id")
	}
	acct, err := svc.Get(c.Context(), id)         // note: fasthttp context, NOT context.Context
	if err != nil {
		return err
	}
	return c.Status(fiber.StatusOK).JSON(acct)
})
```

Watch that context line. `c.Context()` returns a `*fasthttp.RequestCtx`; for a real `context.Context` you need `c.UserContext()`. Mismatches here are the most common Fiber bug in services that also use `database/sql` or gRPC.

## 5.3 Spring Boot → Gin translation table

| Spring Boot | Gin |
|---|---|
| `@RestController` | a struct with handler methods, or a group of closures |
| `@GetMapping("/x/{id}")` | `r.GET("/x/:id", h)` |
| `@PathVariable` | `c.Param("id")` |
| `@RequestParam` | `c.Query("q")` / `c.DefaultQuery("q", "")` |
| `@RequestBody @Valid` | `c.ShouldBindJSON(&req)` with `binding:"required"` tags |
| `@ResponseStatus(CREATED)` | `c.JSON(http.StatusCreated, v)` |
| `@ControllerAdvice` | a final error-mapping middleware, or Echo's `HTTPErrorHandler` |
| `@Autowired` | struct fields set in `main` |
| `@Value("${x}")` | `os.Getenv("X")` / viper |
| `@Transactional` | explicit `tx, _ := db.BeginTx(...)` (Week 8) |
| `application.yml` profiles | env vars per environment |
| Actuator `/health` | a `GET /healthz` handler you write in 5 lines |
| Actuator `/metrics` | `promhttp.Handler()` (Week 12) |
| Spring Security | middleware + a JWT library |
| Tomcat thread pool tuning | nothing — goroutine per request, no pool to size |

## 5.4 Auth: JWT middleware in practice

```go
import "github.com/golang-jwt/jwt/v5"

type Claims struct {
	jwt.RegisteredClaims
	Roles []string `json:"roles"`
}

func Auth(secret []byte) gin.HandlerFunc {
	return func(c *gin.Context) {
		raw := strings.TrimPrefix(c.GetHeader("Authorization"), "Bearer ")
		if raw == "" {
			c.AbortWithStatusJSON(401, gin.H{"error": "missing token"})
			return
		}

		var claims Claims
		tok, err := jwt.ParseWithClaims(raw, &claims, func(t *jwt.Token) (any, error) {
			if _, ok := t.Method.(*jwt.SigningMethodHMAC); !ok {   // reject alg confusion
				return nil, fmt.Errorf("unexpected signing method %v", t.Header["alg"])
			}
			return secret, nil
		}, jwt.WithValidMethods([]string{"HS256"}))

		if err != nil || !tok.Valid {
			c.AbortWithStatusJSON(401, gin.H{"error": "invalid token"})
			return
		}

		c.Set("subject", claims.Subject)
		c.Set("roles", claims.Roles)
		c.Next()
	}
}
```

The `WithValidMethods` line matters: accepting whatever `alg` the token claims is the classic JWT vulnerability, and unlike Spring Security nothing here protects you by default.

## 5.5 Rate limiting, CORS, compression

```go
// Rate limit with golang.org/x/time/rate — a token bucket per client
func RateLimit(rps float64, burst int) gin.HandlerFunc {
	var mu sync.Mutex
	limiters := map[string]*rate.Limiter{}

	return func(c *gin.Context) {
		ip := c.ClientIP()
		mu.Lock()
		lim, ok := limiters[ip]
		if !ok {
			lim = rate.NewLimiter(rate.Limit(rps), burst)
			limiters[ip] = lim
		}
		mu.Unlock()

		if !lim.Allow() {
			c.AbortWithStatusJSON(http.StatusTooManyRequests, gin.H{"error": "rate limited"})
			return
		}
		c.Next()
	}
}
```

(In production, evict idle limiters or use a Redis-backed limiter so the map doesn't grow forever.)

CORS and gzip are one-liners: `gin-contrib/cors`, `gin-contrib/gzip`; Chi has `go-chi/cors`; Echo and Fiber ship theirs.

## 5.6 OpenAPI

Two directions, both used in production:

- **Code first:** annotate handlers with comments and generate a spec with `swaggo/swag` (closest to springdoc-openapi).
- **Spec first (recommended):** write `openapi.yaml`, generate server interfaces and typed models with **`oapi-codegen`**, and implement the generated interface. The compiler then guarantees your handlers match the contract — a stronger guarantee than Spring's annotation-derived docs.

```bash
go tool oapi-codegen -generate gin,types -package api openapi.yaml > api/gen.go
```

Go 1.24+ lets you pin such tools in `go.mod` via `go get -tool`, so `go tool oapi-codegen` uses the exact version your team agreed on — the Maven plugin experience without the XML.

## 5.7 Week 5 exercise — Ledger API v1

Port Week 4's service to **Gin**, then port the router (only) to **Chi** on a branch.

**Requirements**

1. Route groups: `/v1` public, `/v1/admin` requiring a `admin` role via JWT middleware.
2. Bind + validate request bodies with `binding:"required,..."` tags.
3. Central error mapping: one function `respondError(c, err)` that translates sentinel errors → status codes. No status codes scattered through handlers.
4. Add rate limiting (10 rps, burst 20) and CORS.
5. Keep `*http.Server` with explicit timeouts and graceful shutdown — do **not** use `r.Run()`.
6. On the Chi branch, reuse your Week 4 middleware unchanged and note how much code you deleted.

**Reflect:** write a paragraph in your README on which you'd pick for a 5-year service and why. This is a real interview question.
