# Prioritized roadmap

1. **Next: real-data gate design and synthetic hardening.** The review workflow, audit and record change history, metadata editing and guarded removal, investigation archive/restore, access code, encrypted synthetic backup/restore, browser end-to-end test, and normal-operation benchmark are implemented. Next, add encryption at rest, enforceable outbound isolation, stronger same-user access controls, an absolute request deadline, a controlled repair or quarantine process for unresolved bytes, and a safely designed permanent purge if needed. Verify backup portability and restore on a separate machine before considering real data.
2. **Real-data authorization gate.** Review dependency and file-import risks, test encrypted backup restoration under operational conditions, document safe handling, and obtain explicit authorization before ingesting confidential research.
3. **Document research.** Add local viewing and text extraction, provenance-rich annotations, SQLite full-text search, and reproducible text experiments with synthetic controls.
4. **Image and GIS workspaces.** Add non-destructive local image processing and local map data, with windowed raster processing and no automatic tile requests.
5. **Optional imagery and AI.** Add scoped provider authorization and cost caps before any external use; evaluate local inference only if the hardware supports it.

The long-term phased requirements and later analytical workspaces are preserved in `MASTER_SPEC.md`.
