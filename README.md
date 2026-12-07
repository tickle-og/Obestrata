# BME Investigation Lab

A local, synthetic-data development foundation for evidence-led investigations. The UI supports investigation, source, original asset, evidence, hypothesis, and evidence relationship records, with metadata edits, guarded removal, and investigation archive/restore. The geographic workspace adds versioned synthetic boundaries, combined CONUS/Alaska prior models, exclusions, offline reference layers, GeoPackage extraction, map drawing, and cell inspection. It does **not** have the live-data encryption, operational backup validation, or network isolation needed for real confidential research.

## Run in WSL Bash

Core prerequisites: Python 3.12 and TypeScript compiler `tsc` (tested with Node 22 and TypeScript compiler available at `/usr/bin/tsc`). The geographic workspace also needs the pinned, project-local packages in `requirements-geo.txt`; install them as shown in [geographic workspace setup](docs/GEO_WORKSPACE.md). No container, AI model, map service, or paid API is needed at runtime.

```bash
cd /home/tickle/bme/projects/maps-edge
mkdir -p -m 700 /tmp/bme-synthetic-work
printf 'Invented sample evidence.\n' > /tmp/bme-synthetic-fixture.txt
BME_SYNTHETIC_DIR=/tmp/bme-synthetic-work ./run-dev.sh
```

Open `http://127.0.0.1:8765/` in a browser on the same machine. Enter the **local access code printed by the launcher**. The code is held only in the browser tab's memory; reenter the newly printed code after a page reload or server restart. Do not put the code in a URL or save it in `.env`. To stop, press **Ctrl+C** in the launching terminal. To restart and retrieve saved synthetic work, run the same `BME_SYNTHETIC_DIR=... ./run-dev.sh` command. Change the port with `BME_PORT=18765`; the server reports a port conflict rather than starting a duplicate on that port.

The service permits four simultaneous requests by default and closes idle socket reads after 15 seconds. If all slots are busy, a new request receives HTTP 503 and can be retried. `BME_MAX_CONNECTIONS` accepts 1–16; `BME_READ_TIMEOUT_SECONDS` accepts 1–120. These limits are intended for the current resource-constrained WSL machine.

The sample workflow is: create an investigation; select it; create a source; import `/tmp/bme-synthetic-fixture.txt`; create evidence linked to its source and asset; choose `Synthetic` classification and record a provenance note; create a hypothesis; link evidence as supporting or contradictory; press **Verify original** to recalculate SHA-256. Reload or restart to check persistence. The original bytes live below `/tmp/bme-synthetic-work/workspaces/`, and SQLite metadata lives in the same external directory. The [investigation workflow](docs/INVESTIGATION_WORKFLOW.md) explains the relationships, accepted formats, evidence kinds, and physical-material limits.

On restart, the service finishes fully written imports whose size and checksum match the journal. The browser reports incomplete imports or untracked files without deleting their bytes. See [storage recovery](docs/STORAGE_RECOVERY.md) before changing any reported file.

The **Interrupted imports** panel records append-only review decisions and notes without deleting or moving bytes. The **Audit history** panel lists recent actions; **Record change history** retains prior and new metadata values. **Remove from active list** archives an investigation and keeps its data on disk; restore it from the same panel. Original files cannot be edited or deleted in the UI. An offline encrypted backup and verified restore are available for synthetic data only; see [backup and restore](docs/BACKUP_AND_RESTORE.md).

The [synthetic geographic workspace](docs/GEO_WORKSPACE.md) explains boundary entry, supported GeoJSON/GeoPackage subsets, combined regional models, exclusions, offline reference layers, drawing, virtual grid cells, and outside-region probability reserve. Geographic probabilities are an uncalibrated initial model; geographic evidence assessment, search ranking, and autonomous agents remain future milestones in the [roadmap](docs/ROADMAP.md).

Run checks in WSL Bash:

```bash
.venv/bin/python -m unittest discover -s tests -v
/usr/bin/tsc -p frontend/tsconfig.json --noEmit
npm run test:browser
python3 scripts/measure_normal_operations.py
.venv/bin/python scripts/measure_geographic_window.py
.venv/bin/python scripts/measure_broad_geography.py
```

Browser tests require the optional project-local Playwright dependency and headless Chromium shell; setup is in [development instructions](docs/DEVELOPMENT.md). The HTTP and browser tests bind only to `127.0.0.1`; a restricted sandbox may require local permission. See [project status](docs/PROJECT_STATUS.md), [performance measurements](docs/PERFORMANCE.md), and the [master specification](docs/MASTER_SPEC.md).
