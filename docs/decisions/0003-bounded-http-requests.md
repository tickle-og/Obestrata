# ADR 0003: Bound local HTTP request concurrency

Status: accepted for the synthetic development milestone.

Decision: use a semaphore around Python HTTP request threads, with four concurrent requests and a 15-second idle socket read timeout by default. Return HTTP 503 when all slots are occupied. Validate configurable limits at startup.

Context: `ThreadingHTTPServer` otherwise starts a thread for every accepted client. Slow or stalled local clients could consume memory on the two-CPU WSL host. Alternatives considered: a single-threaded server, a fixed worker pool, and a different web framework. A semaphore preserves the existing simple architecture and keeps ordinary requests responsive while bounding thread growth.

Consequences: at most the configured number of requests execute concurrently. A saturated request can be retried after an HTTP 503. A client that continuously sends data before each idle timeout can still occupy a slot; this is not a total request deadline or a substitute for OS isolation. Reconsider a dedicated bounded server or asynchronous stack if workload measurements show the current design is insufficient.
