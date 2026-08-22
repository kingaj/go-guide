# Go for Java Developers — Zero to Hero in 12 Weeks

A practical, project-driven roadmap for engineers who already think in Java and want to be
productive in Go. Not "hello world" productive — *ship a service to production* productive.

**Read it online:** https://kingaj.github.io/go-guide/public/index.html
**Download the PDF:** [Go-for-Java-Developers.pdf](public/Go-for-Java-Developers.pdf) (109 pages)

Written against **Go 1.26**. Every chapter puts the Java you know next to its Go equivalent —
Spring MVC vs Gin, JPA vs sqlc, Resilience4j vs `context` + gobreaker, JFR vs pprof.

---

## What's covered

| Week | Theme | You build |
|---|---|---|
| 0 | The mental shift: composition, implicit interfaces, errors as values | — |
| 1 | Modules, syntax, structs, methods, slices, maps | CLI tool |
| 2 | Interfaces, errors, generics, the standard library | Text-analysis library |
| 3 | Goroutines, channels, `select`, `context`, `errgroup` | Concurrent link checker |
| 4 | `net/http`, middleware, JSON, graceful shutdown | Ledger API v0 (stdlib only) |
| 5 | Gin, Echo, Fiber, Chi compared; JWT, rate limiting, OpenAPI | Ledger API v1 |
| 6 | Table-driven tests, `httptest`, `slog`, project layout | Full test suite |
| 7 | `database/sql`, pgx, sqlc, migrations | Postgres-backed API |
| 8 | Transactions, GORM, Redis caching, idempotency | Atomic transfers |
| 9 | Protobuf, gRPC, interceptors, Connect RPC | Two services over gRPC |
| 10 | Kafka/NATS, transactional outbox, circuit breakers | Event pipeline |
| 11 | Docker, Kubernetes, `GOMEMLIMIT`, graceful drain | Containerized deploy |
| 12 | OpenTelemetry, Prometheus, pprof, CI/CD | Instrumented service |

Plus appendices: a full Java→Go cheat sheet, 20 gotchas that specifically bite Java developers,
the capstone checklist, resources, 20 interview questions, and a 30-day compressed track.

Everything converges on one capstone: **Ledger**, a double-entry accounting service that grows
from a single REST endpoint into two containerized gRPC services with Postgres, Kafka,
OpenTelemetry, and a CI pipeline.

## How to use it

Each week has the same shape: **read** (~1 hr) → **type every sample by hand** (~2 hrs) →
**build the exercise** (~3 hrs) → **review last week's code** (~30 min). Roughly 6–8 hours a
week for 12 weeks. Retype the code; don't copy-paste. The compiler is the teacher, and you only
get taught if you make the typos yourself.

The web version has checkboxes throughout that remember your progress in your browser.

---

## Repository layout

```
content/      the guide itself — 14 markdown chapters, the source of truth
scripts/      build scripts: markdown -> HTML site, markdown -> PDF
public/       what gets deployed: index.html (self-contained) + the PDF
```

`public/index.html` is a single file with the fonts, styles, and syntax highlighting all
embedded — it makes **zero network requests** and works offline. Save it anywhere and
double-click.

## Editing and rebuilding

Edit the markdown in `content/`, then rebuild both outputs:

```bash
pip install -r requirements.txt   # first time only
make                              # rebuilds public/index.html and the PDF
make serve                        # preview at http://localhost:8000
```

WeasyPrint (the PDF renderer) needs a couple of system libraries:

```bash
# Debian/Ubuntu
sudo apt-get install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0
# macOS
brew install pango
```

Commit the regenerated files in `public/` — that is what GitHub Pages serves.

> The site build embeds Poppins, Lora, and DejaVu Sans Mono if it finds them installed on the
> machine. If it can't, it falls back to loading the fonts from Google Fonts instead, and tells
> you so. Either way the page renders correctly.

## Deployment

Pushing to `main` publishes the site automatically via `.github/workflows/deploy.yml`.

One-time setup: **Settings → Pages → Build and deployment → Source: GitHub Actions**.

## License

The written content is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) —
share it, adapt it, teach from it, just keep the attribution. The build scripts are MIT.
