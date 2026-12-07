# Normal-operation baseline — 2026-12-06

Measured once after the schema-4 metadata editing changes on the current WSL Ubuntu 24.04 environment with two exposed Intel i5-4460S CPUs. `scripts/measure_normal_operations.py` starts the application on loopback in a new `/tmp/bme-synthetic-*` directory, creates a small investigation through the HTTP API, imports a 1 MiB synthetic asset, creates evidence and a hypothesis link, verifies the original, lists evidence 20 times, and restarts the service. Startup includes TypeScript compilation. The script reads only its child backend process's RSS from `/proc/<pid>/status`. It deletes the synthetic temporary directory at the end. Browser, VS Code, Codex, and other host processes are excluded from memory numbers. Edit, archive, and delete latency are not included in this workload.

| Measurement | Observed |
|---|---:|
| Startup, including TypeScript compilation | 2,461.6 ms |
| Idle backend RSS | 23,196 KiB |
| Health | 40.53 ms |
| Create investigation | 140.01 ms |
| Create source | 141.41 ms |
| Import 1 MiB original | 826.34 ms |
| Create evidence | 158.04 ms |
| Create hypothesis | 425.74 ms |
| Link evidence | 231.75 ms |
| Verify 1 MiB original | 5.32 ms |
| Evidence list, median of 20 | 1.61 ms |
| Evidence list, p95 of 20 | 1.78 ms |
| Backend RSS after workflow | 23,556 KiB |
| Restart, including TypeScript compilation | 1,670.4 ms |
| Evidence list after restart | 2.20 ms |

Run again in WSL Bash with `python3 scripts/measure_normal_operations.py`. Values are one baseline under one synthetic workload, not latency or memory guarantees. The browser end-to-end test passed separately; browser memory and sustained or concurrent workloads have not been measured. The 2 GiB encrypted backup limit is a format guard, not a performance result.

## Geographic-window baseline — 2026-12-06

`scripts/measure_geographic_window.py` created one invented CONUS rectangle in a new temporary local directory, stored a 1 km grid with a 10% outside reserve, then requested a 19 km square window five times through direct `Service` calls. The window yielded the maximum permitted 400 intersecting candidate cells. This measures local projection, clipping, serialization preparation, and SQLite access; it excludes HTTP, browser rendering, cold Python startup, and sustained concurrent work. The reported RSS is for the benchmark process after loading the geographic libraries.

| Measurement | Observed |
|---|---:|
| Boundary creation | 762.07 ms |
| Grid creation | 359.96 ms |
| Grid detail | 10.40 ms |
| 400-cell window, median of five | 89.47 ms |
| 400-cell window, maximum of five | 121.71 ms |
| Process RSS after workload | 60,624 KiB |
| SQLite file size | 188,416 bytes |

The current machine exposed two CPUs for this run. Repeat with `.venv/bin/python scripts/measure_geographic_window.py`. These are one local baseline, not throughput or latency guarantees. No broad CONUS-scale grid materialization or interactive browser memory benchmark was performed.

## Broad two-region geographic baseline — 2026-12-07

`scripts/measure_broad_geography.py` used new temporary synthetic storage to create invented broad CONUS and Alaska rectangles plus one small CONUS exclusion. It created one combined model with 1 km virtual cells, weights 0.6/0.4, and a 10% outside reserve. The summary assigns 0.54 mass to CONUS, 0.36 to Alaska, and 0.10 outside; floating-point total was 1.0000000000000002. The script requested a 19 km square window with 400 cells five times per region through direct local `Service` calls. No million-cell table was materialized. HTTP, browser rendering, cold Python startup, and sustained concurrent work are excluded.

| Measurement | CONUS | Alaska |
|---|---:|---:|
| Eligible area | 3,776,076.97 km² | 2,634,263.55 km² |
| Candidate-cell upper bound at 1 km | 5,043,900 | 3,331,020 |
| Region detail | 17.49 ms | 48.43 ms |
| 400-cell window median of five | 98.30 ms | 194.07 ms |
| 400-cell window maximum of five | 128.29 ms | 205.32 ms |

Combined-model creation took 739.07 ms and summary read 0.87 ms. Process RSS after both workloads was 67,808 KiB; the SQLite file was 241,664 bytes. The machine exposed two CPUs. Repeat with `.venv/bin/python scripts/measure_broad_geography.py`. These are a single synthetic local baseline, not latency or memory guarantees. The candidate counts are bounding-box upper estimates, not materialized or exact polygon-cell counts. Browser memory, large GeoPackage import throughput, and concurrent map traffic remain unmeasured.

## Synthetic probability comparison — 2026-12-07

`scripts/measure_probability.py` created a temporary invented investigation, one CONUS map model, two ideas, two independent evidence sources, one accepted area note, and one outside-area update. It used direct local `Service` calls, with no HTTP or browser rendering. Results were normalized to 1; the map window returned 139 virtual squares. The benchmark process loaded the local geographic libraries.

| Measurement | Observed |
|---|---:|
| Comparison detail, median of 10 | 72.54 ms |
| 139-square result window, median of 10 | 235.25 ms |
| Leave-one-out sensitivity, median of 5 | 196.98 ms |
| Process peak RSS | 59,820 KiB |

Repeat with `.venv/bin/python scripts/measure_probability.py`. This is one synthetic workload on the target WSL machine. It does not measure worst-case six-update geometry overlap, browser rendering, concurrent users, or empirical likelihood calibration.
