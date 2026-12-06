# BME Investigation Lab

A local, synthetic-data development foundation for evidence-led investigations. This milestone provides investigation, source, original asset, evidence, hypothesis, and evidence relationship records. It does **not** have the encryption, backup, or network isolation needed for real confidential research.

## Run in WSL Bash

Prerequisites: Python 3.12 and TypeScript compiler `tsc` (tested with Node 22 and TypeScript compiler available at `/usr/bin/tsc`). No package download, container, AI model, map service, or paid API is needed.

```bash
cd /home/tickle/bme/projects/maps-edge
mkdir -p -m 700 /tmp/bme-synthetic-work
printf 'Invented sample evidence.\n' > /tmp/bme-synthetic-fixture.txt
BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh
```

Open `http://127.0.0.1:8765/` in a browser on the same machine. To stop, press **Ctrl+C** in the launching terminal. To restart and retrieve saved synthetic work, run the same `BME_SYNTHETIC_DIR=... ./run-dev.sh` command. Change the port with `BME_PORT=18765`; the server reports a port conflict rather than starting a duplicate on that port.

The service permits four simultaneous requests by default and closes idle socket reads after 15 seconds. If all slots are busy, a new request receives HTTP 503 and can be retried. `BME_MAX_CONNECTIONS` accepts 1–16; `BME_READ_TIMEOUT_SECONDS` accepts 1–120. These limits are intended for the current resource-constrained WSL machine.

The sample workflow is: create an investigation; select it; create a source; import `/tmp/bme-synthetic-fixture.txt`; create evidence linked to its source and asset; choose `Synthetic` classification and record a provenance note; create a hypothesis; link evidence as supporting or contradictory; press **Verify original** to recalculate SHA-256. Reload or restart to check persistence. The original bytes live below `/tmp/bme-synthetic-work/workspaces/`, and SQLite metadata lives in the same external directory.

On restart, the service finishes fully written imports whose size and checksum match the journal. The browser reports incomplete imports or untracked files without deleting their bytes. See [storage recovery](docs/STORAGE_RECOVERY.md) before changing any reported file.

Run checks in WSL Bash:

```bash
python3 -m unittest discover -s tests -v
/usr/bin/tsc -p frontend/tsconfig.json --noEmit
```

The HTTP guard test binds only to `127.0.0.1`; a sandbox that denies socket binding may require local permission to execute that test. See [development instructions](docs/DEVELOPMENT.md), [project status](docs/PROJECT_STATUS.md), and the [master specification](docs/MASTER_SPEC.md).
