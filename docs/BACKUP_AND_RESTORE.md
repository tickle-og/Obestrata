# Encrypted backup and verified restore — synthetic data only

This offline tool uses the existing GnuPG installation and Python standard library. New archives use schema version 9. Archives made with supported schema versions 3 through 8 can be restored and then migrate to version 9 when the app starts. The tool accepts only `/tmp/bme-synthetic-*` data directories and `/tmp/bme-synthetic-backup-*.gpg` archives. The application must be stopped first; a directory lock refuses a backup while another BME process is using that data. No network service or package download is involved in backup or restore.

## WSL Bash commands

Stop BME with Ctrl+C, then create a backup. The destination archive must not already exist:

```bash
cd /home/tickle/bme/projects/maps-edge
python3 -m backend.backup create --data-dir /tmp/bme-synthetic-work --output /tmp/bme-synthetic-backup-sample.gpg
```

The command prompts twice for a passphrase without putting it in shell history or command arguments. Keep the passphrase separately; there is no recovery if it is lost. Restore into a **new** directory:

```bash
python3 -m backend.backup restore --input /tmp/bme-synthetic-backup-sample.gpg --data-dir /tmp/bme-synthetic-restored-sample
BME_SYNTHETIC_DIR=/tmp/bme-synthetic-restored-sample ./run-dev.sh
```

The restore rejects an existing destination, wrong passphrase, malformed archive, traversal path, symlink entry, changed file hash, damaged SQLite database, or changed original asset. It leaves a `.restore-incomplete` marker if failure occurs after destination creation; the application refuses to launch that directory. Preserve it for review rather than deleting it automatically.

## Format and checks

Backup takes a SQLite snapshot, checks SQLite integrity and every recorded original's SHA-256, and includes staged interrupted imports. Files are streamed into an uncompressed ZIP with a manifest of paths, sizes, and SHA-256 hashes. GnuPG encrypts that ZIP using its AES-256 symmetric mode. The resulting archive is mode 0600 and is created without overwriting an existing file. Restore decrypts into a restricted temporary directory, rejects unexpected ZIP entries, streams and hashes each file, verifies SQLite and originals, and only then clears the incomplete marker. The tool limits archives to 10,000 files and 2 GiB of unencrypted content.

This is a **synthetic development backup**, not a real-data protection claim. The live SQLite database, geographic boundaries, map notes, probability models, reference layers, and originals remain unencrypted. Plaintext backup staging exists briefly in mode-0700 temporary directories and is removed on normal completion; OS swap, filesystem snapshots, crashes, and same-user processes are not isolated. The restore path currently accepts schema versions 3 through 9 and is not yet tested on another machine. Do not use it for confidential research until encryption at rest, key management, operational restore testing, and threat-model review are complete.
