# ADR 0001: Dependency-free local slice

Status: accepted for the synthetic development milestone.

Decision: use Python's HTTP server and SQLite plus a compiled TypeScript browser interface for the first vertical slice. Keep metadata and original assets in an explicitly configured external directory. Require all external flags to deny transmission and synthetic-only mode to be enabled.

Context: the repository was otherwise empty, FastAPI, Uvicorn, and pytest were unavailable, and the user did not authorize dependency downloads. The host exposes two WSL CPUs and limited shared RAM. Alternatives considered: install FastAPI and SvelteKit now; use a single Python backend with plain HTML/JS; use containers. The chosen variant supplies typed frontend source and the full required workflow without downloads or multiple processes.

Consequences: setup and idle memory are small; testing can use the standard library. HTTP routing and UI ergonomics are basic and should be reconsidered as workspaces expand. No local AI or advanced GIS dependency is present. Privacy benefits from an explicit data root and no provider adapters; this is still not network isolation. Reconsider this decision if a richer frontend or API validation burden outweighs the dependency cost, after reviewing resources, licensing, and security.
