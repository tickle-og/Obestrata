# Prioritized roadmap

1. **Next: harden the synthetic foundation.** Add a controlled review workflow for unresolved imports, audit history, stronger local access control, and a tested backup/restore design. Add browser end-to-end coverage and measure normal operations on the target machine. Atomic migrations, sealed-import restart recovery, bounded request concurrency, and idle read timeouts are implemented.
2. **Real-data gate.** Select established encryption-at-rest and encrypted backup tools, verify restore, isolate outbound traffic, review dependency and file-import risks, and document safe operating procedure. Do not ingest real research before this gate.
3. **Document research.** Add local viewing and text extraction, provenance-rich annotations, SQLite full-text search, and reproducible text experiments with synthetic controls.
4. **Image and GIS workspaces.** Add non-destructive local image processing and local map data, with windowed raster processing and no automatic tile requests.
5. **Optional imagery and AI.** Add scoped provider authorization and cost caps before any external use; evaluate local inference only if the hardware supports it.

The long-term phased requirements and later analytical workspaces are preserved in `MASTER_SPEC.md`.
