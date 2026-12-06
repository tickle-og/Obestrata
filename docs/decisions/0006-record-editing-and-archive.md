# ADR 0006 — Descriptive edits and reversible investigation archive

Status: accepted for synthetic development, 2026-12-06.

Context: the initial UI only created records. A test investigation could not be removed from the active picker, and correcting a title or hypothesis required creating another row. Hard deletion of a workspace with originals, recovery journals, and append-only audit records would require a separate crash-safe purge design.

Decision: add schema version 4 with an investigation archive timestamp and append-only before/after record history. The UI can edit investigation, source, evidence, hypothesis, and relationship descriptions. Source and original-asset links of evidence remain fixed after creation; original bytes remain immutable. Guarded deletion is available for unused sources, unlinked evidence and hypotheses, and relationship rows. Every edit, deletion, archive, and restore writes an audit action and record-history snapshot in the same transaction. Archiving hides an investigation from the active list and blocks content changes until restoration; it does not remove files or rows.

Consequences: a synthetic test investigation can be removed from the active workflow and restored later. Prior values and deleted metadata remain in the local SQLite database. This is not a privacy erasure mechanism. Permanent workspace purge, including file deletion and crash recovery, requires its own design and tests. The synthetic-only gate remains in force.
