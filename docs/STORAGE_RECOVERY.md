# Storage recovery (synthetic development data only)

The application now uses database schema version 9. Migrations change the schema and its version marker in one SQLite transaction. Existing version-1 through version-8 databases upgrade automatically. A complete version-1 schema left with version marker 0 by the original release is recognized and upgraded; an unknown or partial schema stops startup without repair.

An import first creates a database journal row, writes a staged file, flushes it, stores its SHA-256, publishes the file, and commits the final asset row while removing the journal row. A single-instance lock prevents two application processes from recovering and importing against the same data directory concurrently. Startup checks every sealed journal entry. If a staged or published file has the expected size and SHA-256, it completes the asset record. The file is then available for normal checksum verification.

If an upload stopped before its checksum was recorded, or its bytes differ from the recorded checksum, startup leaves both the journal entry and any file untouched. A file without an asset or journal record is counted as untracked and left untouched. The browser status message and `/api/health` show recovery counts; the message reports no filenames or contents. These cases need manual review because the application cannot prove which bytes were intended. Do not delete a reported file simply to clear the warning.

In the browser, select the investigation and open **Review & history**, then use **Interrupted file imports** to record a decision and review note. Each review is retained; it does not clear the pending import or modify any file. The **Activity log** records that a review occurred without copying its note into the audit event. The original and any incomplete bytes remain in the synthetic data directory.

For a synthetic directory you created, stop the app with Ctrl+C and inspect metadata in WSL Bash without opening file contents:

```bash
python3 - <<'PY'
import sqlite3
from pathlib import Path
root = Path('/tmp/bme-synthetic-work')
with sqlite3.connect(root / 'bme.sqlite3') as db:
    for ident, inv, size, sha in db.execute('SELECT id, investigation_id, size, sha256 FROM asset_imports'):
        print('import', ident, 'investigation', inv, 'expected bytes', size, 'sealed', bool(sha))
PY
```

Use only the exact synthetic directory you selected at launch. The app does not currently offer an automatic cleanup or restoration command for unresolved entries. Preserve the directory and ask for a reviewed repair if needed. Encrypted synthetic backups are available, but there is still no real-data recovery guarantee.
