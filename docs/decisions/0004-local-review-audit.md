# ADR 0004: Terminal access code and append-only investigation history

Status: accepted for synthetic development.

Decision: print a fresh random access code at service startup and require it on every API read and write. The browser keeps it only in tab memory; writes also require a matching Origin. Record append-only audit events for investigation mutations and append-only decisions and notes for unresolved imports in schema version 3.

Context: the previous write token was embedded in a publicly served page, so another local process could fetch it. Unresolved imports had no in-app review notes, and actions had no persistent audit trail. Alternatives considered: an OS keychain, persistent login account, cookies, and a full identity service. The one-time code fits the single-user local synthetic milestone without another service or persistent credential store.

Consequences: users must reenter the code after reload or restart. A same-user process with access to terminal output or browser memory may still obtain it. Audit rows are protected from ordinary SQL updates and deletes by triggers but are not cryptographically tamper-evident against database replacement. Review notes remain confidential metadata in the external SQLite file. This does not authorize real-data use. Reconsider when multi-user access or stronger local process isolation is required.
