# Normal-operation baseline — 2026-12-06

Measured once on the current WSL Ubuntu 24.04 environment with two exposed Intel i5-4460S CPUs. `scripts/measure_normal_operations.py` starts the application on loopback in a new `/tmp/bme-synthetic-*` directory, creates a small investigation through the HTTP API, imports a 1 MiB synthetic asset, creates evidence and a hypothesis link, verifies the original, lists evidence 20 times, and restarts the service. Startup includes TypeScript compilation. The script reads only its child backend process's RSS from `/proc/<pid>/status`. It deletes the synthetic temporary directory at the end. Browser, VS Code, Codex, and other host processes are excluded from memory numbers.

| Measurement | Observed |
|---|---:|
| Startup, including TypeScript compilation | 2,928.4 ms |
| Idle backend RSS | 22,740 KiB |
| Create investigation | 158.32 ms |
| Create source | 307.68 ms |
| Import 1 MiB original | 954.03 ms |
| Create evidence | 199.48 ms |
| Create hypothesis | 157.77 ms |
| Link evidence | 213.87 ms |
| Verify 1 MiB original | 5.40 ms |
| Evidence list, median of 20 | 1.90 ms |
| Evidence list, p95 of 20 | 4.24 ms |
| Backend RSS after workflow | 23,064 KiB |
| Restart, including TypeScript compilation | 2,023.2 ms |
| Evidence list after restart | 2.27 ms |

Run again in WSL Bash with `python3 scripts/measure_normal_operations.py`. Values are one baseline under one synthetic workload, not latency or memory guarantees. The browser end-to-end test passed separately; browser memory and sustained or concurrent workloads have not been measured. The 2 GiB encrypted backup limit is a format guard, not a performance result.
