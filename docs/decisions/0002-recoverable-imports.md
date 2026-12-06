# ADR 0002: Atomic migrations and recoverable original imports

Status: accepted for the synthetic development milestone.

Decision: place each migration's `user_version` update inside its schema transaction. Recognize only an exact complete version-1 schema with a missing version marker from the initial release. Add a version-2 import journal, staged files, checksummed restart recovery, and a single-instance directory lock. Preserve incomplete and mismatched bytes for review.

Context: the initial schema and version marker were committed separately, and an import could leave an original file without a database record after interruption. Alternatives considered: delete orphan files at startup; rely on file scanning alone; or record a journal before writing. The journal retains provenance needed for safe completion. File deletion cannot distinguish an original from an accidental leftover.

Consequences: imports and startup perform additional SQLite writes, file flushes, and a sequential recovery scan of the synthetic data directory. A sealed file can be completed after interruption. Unsealed or mismatched files require manual review, and pre-journal untracked files are reported without removal. The lock protects against another cooperating BME process, not a malicious same-user process. Storage remains unencrypted and backup/restore remains pending. Reconsider the design when real-data protections or larger asset workloads are introduced.
