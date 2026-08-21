<div class="page-break"></div>

# Week 9 — gRPC and Protobuf

Go and gRPC grew up together — gRPC's reference implementation, Kubernetes, etcd, and most of the CNCF landscape are Go. This is where Go's advantage over Java is most visible: the tooling is simpler, the binaries are smaller, and startup is instant.

## 9.1 Define the contract

**`api/proto/ledger/v1/ledger.proto`**

```protobuf
syntax = "proto3";

package ledger.v1;

option go_package = "github.com/yourname/ledger/gen/ledger/v1;ledgerv1";

import "google/protobuf/timestamp.proto";

service LedgerService {
  rpc GetAccount(GetAccountRequest) returns (Account);
  rpc CreateAccount(CreateAccountRequest) returns (Account);
  rpc Transfer(TransferRequest) returns (TransferResponse);
  rpc WatchEntries(WatchEntriesRequest) returns (stream Entry);   // server streaming
}

message Account {
  int64 id = 1;
  string owner = 2;
  string currency = 3;
  int64 balance_minor = 4;
  google.protobuf.Timestamp created_at = 5;
}

message GetAccountRequest { int64 id = 1; }

message CreateAccountRequest {
  string owner = 1;
  string currency = 2;
}

message TransferRequest {
  int64 from_account_id = 1;
  int64 to_account_id = 2;
  int64 amount_minor = 3;
  string idempotency_key = 4;
}

message TransferResponse {
  int64 transfer_id = 1;
  int64 from_balance_minor = 2;
  int64 to_balance_minor = 3;
}

message Entry {
  int64 id = 1;
  int64 account_id = 2;
  int64 amount_minor = 3;
  string memo = 4;
  google.protobuf.Timestamp created_at = 5;
}
```

Rules that survive from your Java protobuf experience: field numbers are the contract (never reuse or renumber), everything is optional on the wire, and adding fields is backward compatible.

## 9.2 Generate the code

Use **buf** — it is what the ecosystem standardized on, and it replaces the `protoc` plugin juggling you may remember from Maven.

**`buf.yaml`**

```yaml
version: v2
modules:
  - path: api/proto
lint:
  use: [STANDARD]
breaking:
  use: [FILE]
```

**`buf.gen.yaml`**

```yaml
version: v2
plugins:
  - remote: buf.build/protocolbuffers/go
    out: gen
    opt: paths=source_relative
  - remote: buf.build/grpc/go
    out: gen
    opt: paths=source_relative
```

```bash
buf lint                 # style rules
buf breaking --against '.git#branch=main'   # CI gate: no breaking changes
buf generate
```

That `buf breaking` check in CI is worth adopting on day one — it is the guarantee that makes independent service deploys safe.

## 9.3 The server

```go
package grpcserver

import (
	ledgerv1 "github.com/yourname/ledger/gen/ledger/v1"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"
	"google.golang.org/protobuf/types/known/timestamppb"
)

type Server struct {
	ledgerv1.UnimplementedLedgerServiceServer   // embed for forward compatibility
	svc *ledger.Service
	log *slog.Logger
}

func (s *Server) GetAccount(ctx context.Context, req *ledgerv1.GetAccountRequest) (*ledgerv1.Account, error) {
	if req.GetId() <= 0 {
		return nil, status.Error(codes.InvalidArgument, "id must be positive")
	}

	a, err := s.svc.Get(ctx, req.GetId())
	switch {
	case errors.Is(err, ledger.ErrNotFound):
		return nil, status.Errorf(codes.NotFound, "account %d not found", req.GetId())
	case err != nil:
		s.log.ErrorContext(ctx, "get account", "id", req.GetId(), "err", err)
		return nil, status.Error(codes.Internal, "internal error")
	}

	return &ledgerv1.Account{
		Id:           a.ID,
		Owner:        a.Owner,
		Currency:     a.Currency,
		BalanceMinor: a.Balance,
		CreatedAt:    timestamppb.New(a.CreatedAt),
	}, nil
}

// Server streaming — push entries as they happen
func (s *Server) WatchEntries(req *ledgerv1.WatchEntriesRequest, stream ledgerv1.LedgerService_WatchEntriesServer) error {
	ch, unsub := s.svc.Subscribe(req.GetAccountId())
	defer unsub()

	for {
		select {
		case <-stream.Context().Done():        // client hung up
			return stream.Context().Err()
		case e := <-ch:
			if err := stream.Send(toProtoEntry(e)); err != nil {
				return err
			}
		}
	}
}
```

Always embed `UnimplementedLedgerServiceServer`: it means adding an RPC to the proto won't break your build, only fail at runtime with `Unimplemented` until you write it.

**Serving:**

```go
lis, err := net.Listen("tcp", ":9090")
if err != nil {
	return fmt.Errorf("listen: %w", err)
}

srv := grpc.NewServer(
	grpc.ChainUnaryInterceptor(
		recoveryInterceptor(logger),
		loggingInterceptor(logger),
		authInterceptor(secret),
	),
	grpc.StatsHandler(otelgrpc.NewServerHandler()),   // OpenTelemetry, Week 12
	grpc.KeepaliveParams(keepalive.ServerParameters{
		MaxConnectionIdle: 5 * time.Minute,
		Time:              30 * time.Second,
		Timeout:           10 * time.Second,
	}),
)

ledgerv1.RegisterLedgerServiceServer(srv, &Server{svc: svc, log: logger})
healthpb.RegisterHealthServer(srv, health.NewServer())   // standard health protocol
reflection.Register(srv)                                  // enables grpcurl

go func() { _ = srv.Serve(lis) }()

<-ctx.Done()
srv.GracefulStop()   // drains in-flight RPCs
```

## 9.4 Interceptors — middleware for gRPC

```go
func loggingInterceptor(log *slog.Logger) grpc.UnaryServerInterceptor {
	return func(
		ctx context.Context,
		req any,
		info *grpc.UnaryServerInfo,
		handler grpc.UnaryHandler,
	) (any, error) {
		start := time.Now()
		resp, err := handler(ctx, req)

		log.InfoContext(ctx, "rpc",
			"method", info.FullMethod,
			"code", status.Code(err).String(),
			"duration_ms", time.Since(start).Milliseconds(),
		)
		return resp, err
	}
}

func authInterceptor(secret []byte) grpc.UnaryServerInterceptor {
	return func(ctx context.Context, req any, info *grpc.UnaryServerInfo, handler grpc.UnaryHandler) (any, error) {
		md, ok := metadata.FromIncomingContext(ctx)   // gRPC metadata == HTTP headers
		if !ok {
			return nil, status.Error(codes.Unauthenticated, "missing metadata")
		}
		tokens := md.Get("authorization")
		if len(tokens) == 0 {
			return nil, status.Error(codes.Unauthenticated, "missing token")
		}
		claims, err := verify(strings.TrimPrefix(tokens[0], "Bearer "), secret)
		if err != nil {
			return nil, status.Error(codes.Unauthenticated, "invalid token")
		}
		return handler(context.WithValue(ctx, subjectKey{}, claims.Subject), req)
	}
}
```

Interceptors are to gRPC what `func(http.Handler) http.Handler` is to HTTP — and what `HandlerInterceptor` is to Spring MVC.

## 9.5 The client

```go
conn, err := grpc.NewClient(
	"dns:///ledger.default.svc.cluster.local:9090",
	grpc.WithTransportCredentials(insecure.NewCredentials()),   // use TLS in production
	grpc.WithDefaultServiceConfig(`{
		"loadBalancingConfig": [{"round_robin":{}}],
		"methodConfig": [{
			"name": [{"service": "ledger.v1.LedgerService"}],
			"retryPolicy": {
				"maxAttempts": 4,
				"initialBackoff": "0.1s",
				"maxBackoff": "2s",
				"backoffMultiplier": 2,
				"retryableStatusCodes": ["UNAVAILABLE", "RESOURCE_EXHAUSTED"]
			}
		}]
	}`),
	grpc.WithChainUnaryInterceptor(clientLogging(logger)),
	grpc.WithStatsHandler(otelgrpc.NewClientHandler()),
)
if err != nil {
	return fmt.Errorf("dial ledger: %w", err)
}
defer conn.Close()

client := ledgerv1.NewLedgerServiceClient(conn)

ctx, cancel := context.WithTimeout(ctx, 2*time.Second)
defer cancel()

acct, err := client.GetAccount(ctx, &ledgerv1.GetAccountRequest{Id: 42})
if err != nil {
	if status.Code(err) == codes.NotFound {
		return ledger.ErrNotFound
	}
	return fmt.Errorf("get account: %w", err)
}
```

Three things this gives you for free that you would configure separately in Java: **client-side load balancing** across all DNS-resolved backends (no service mesh required for basic round-robin), **declarative retries** via service config, and **deadline propagation** — the deadline you set here travels in the metadata, and downstream services see it in their `ctx`.

**Create one `*grpc.ClientConn` per service, at startup, and share it.** It multiplexes all calls over HTTP/2 streams. Creating one per request is a severe performance bug.

## 9.6 Status codes ↔ HTTP

| gRPC code | HTTP | Use for |
|---|---|---|
| `OK` | 200 | success |
| `InvalidArgument` | 400 | validation failure |
| `Unauthenticated` | 401 | missing/bad credentials |
| `PermissionDenied` | 403 | authenticated but not allowed |
| `NotFound` | 404 | missing resource |
| `AlreadyExists` | 409 | duplicate key |
| `FailedPrecondition` | 409/422 | business rule violated (insufficient funds) |
| `ResourceExhausted` | 429 | rate limited / quota |
| `Internal` | 500 | your bug |
| `Unavailable` | 503 | dependency down — **retryable** |
| `DeadlineExceeded` | 504 | timeout |

Only `Unavailable`, `ResourceExhausted`, and sometimes `Aborted` should be retried. Marking `Internal` retryable is how you turn one bug into an outage.

## 9.7 Connect RPC — gRPC that also speaks HTTP/JSON

`connectrpc.com/connect` implements the gRPC, gRPC-Web, and its own HTTP/JSON protocol **on a single `http.Handler`**. That means `curl` works, browsers work without a proxy, and your existing `net/http` middleware works.

```go
mux := http.NewServeMux()
path, handler := ledgerv1connect.NewLedgerServiceHandler(&Server{svc: svc})
mux.Handle(path, handler)

// Same server also serves REST, metrics, health — one port, ordinary net/http
mux.Handle("/metrics", promhttp.Handler())
```

```bash
curl -X POST http://localhost:8080/ledger.v1.LedgerService/GetAccount \
  -H "Content-Type: application/json" -d '{"id": 42}'
```

**Choose Connect when** your services are called by browsers or by teams who want plain JSON, and you want stdlib-native handlers. **Choose vanilla gRPC when** you need the full gRPC ecosystem (xDS, complex streaming, existing infrastructure). Both use the same `.proto` files, so this is reversible.

## 9.8 Java comparison

| Java | Go |
|---|---|
| `protobuf-maven-plugin` | `buf generate` |
| `@GrpcService` (Spring Boot starter) | `RegisterXServer(srv, impl)` in `main` |
| `ManagedChannelBuilder` | `grpc.NewClient` |
| `StreamObserver<T>` callbacks | plain return values; streams as `Send`/`Recv` loops |
| `ServerInterceptor` | `grpc.UnaryServerInterceptor` |
| Feign / RestTemplate | generated typed client |
| Ribbon / Spring Cloud LoadBalancer | built-in `round_robin` service config |
| Resilience4j retry | `retryPolicy` in service config |
| Hystrix timeouts | `context.WithTimeout` (propagates automatically) |

Notice how many Spring Cloud components collapse into gRPC's built-in configuration. This is the single biggest operational simplification Go teams report over Java microservices.

## 9.9 Week 9 exercise — split the monolith

1. Split Ledger into **two services**: `accounts` (owns accounts + balances) and `transfers` (orchestrates moves, calls `accounts` over gRPC).
2. Define both contracts in `.proto`; generate with `buf`; add `buf lint` and `buf breaking` to your Makefile.
3. Implement server interceptors: recovery, logging, auth. Implement a client interceptor that injects the request ID into metadata.
4. Set deadlines on every client call and confirm propagation: make `accounts` sleep 3 s and verify the caller's 2 s deadline surfaces as `DeadlineExceeded` on **both** sides.
5. Add the gRPC health service and verify with `grpc_health_probe`.
6. Add server streaming: `WatchEntries` pushes new entries; test with `grpcurl`.
7. On a branch, expose the same service via Connect and call it with plain `curl`.

**Verify:** `grpcurl -plaintext localhost:9090 list` shows your services (reflection is on), and killing `accounts` makes `transfers` return `Unavailable`, not a panic.
