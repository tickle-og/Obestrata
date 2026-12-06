# Initial data model

Schema version 1 is in `backend/001_initial.sql`; version 2 adds the import journal in `backend/002_import_journal.sql`. `investigations` own `sources`, `assets`, `evidence`, and `hypotheses`. `evidence_hypotheses` links evidence and hypotheses with `supports` or `contradicts`. Composite foreign keys include the investigation ID to prevent cross-investigation links. Each record has an opaque ID and creation timestamp.

A source has a title, creator, locator, and acquisition method. An original asset has its source, original filename, MIME type, size, SHA-256, and disk role. Evidence references both its source and original asset, and records title, information classification, evidentiary kind, and a provenance note. The application checks that the evidence source matches the asset source. A hypothesis has a statement and test criteria. Unknown evidence classification defaults to `confidential`; the development UI lets the user explicitly choose `synthetic`. Evidence kind is separate from information classification.

There is no version history, edit workflow, verification status, audit log, deduplication, full-text search, or derived asset model yet. Later migrations should add those without rewriting originals or silently changing classifications.

`asset_imports` records an import before bytes are written. Its nullable SHA-256 distinguishes an incomplete upload from a sealed staged original. Once the sealed file is published and its `assets` row is committed, the journal row is deleted in the same database transaction. On restart, sealed journal rows are checked against their expected size and hash and completed when safe. Incomplete or mismatched rows remain for review.
