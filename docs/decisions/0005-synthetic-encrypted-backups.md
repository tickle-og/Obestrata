# ADR 0005: Offline encrypted synthetic backups

Status: accepted as a development design; not approved for real research.

Decision: require the app to be stopped, snapshot SQLite, verify originals, build a manifest and uncompressed ZIP in restricted temporary storage, encrypt it with installed GnuPG symmetric AES-256, and restore only into a new synthetic directory after manifest, database, and asset verification. Use an incomplete marker to fail closed on interrupted restore.

Context: the repository needs a tested backup/restore path without adding a daemon, cloud provider, or custom cryptography. Alternatives considered: raw directory copy, unencrypted ZIP, and adding another encryption library. GnuPG is available on the target WSL host, and the standard library handles snapshot, hashing, and archive validation.

Consequences: synthetic backup tests cover round trip and failure cases. The tool is offline and bounded to 10,000 files and 2 GiB, but the running database remains unencrypted; plaintext staging, swap, filesystem snapshots, key handling, cross-machine portability, and operational restore are not yet covered. New archives use schema version 4; restore accepts versions 3 and 4, then startup migrates a restored version-3 database. Reconsider this design during the real-data gate.

Update, 2026-12-06: the geographic foundation advances the live schema and new backup archives to version 5. Restore accepts schema-3, schema-4, and schema-5 archives; older archives migrate on launch. The other limitations above remain.

Update, 2026-12-07: the broad geographic foundation advances the live schema and new archives to version 6. Restore also accepts schema-5 archives and migrates them on launch.
