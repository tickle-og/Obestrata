# Initial threat model

Protected assets: original evidence, derived research, source metadata, hypotheses, investigative activity, and credentials. Current development data is synthetic, but the system is designed to treat unknown future research as confidential.

Trust boundaries: browser to loopback HTTP service; HTTP service to SQLite and external file store; application to any future provider; developer tools to source and runtime data. The current app implements no provider connection. A malicious website may try cross-origin requests or DNS rebinding; Host, Origin, write token, and CSP reduce this risk. A same-user local process can bypass these browser controls and access files, so it remains in scope for later hardening. A malicious uploaded file can contain scripts or parser exploits; the app stores bytes and metadata but does not render or parse file contents. A malicious filename or path can attempt traversal; storage names are generated and path inputs are restricted.

Tests cover invalid privacy config, path traversal names, symlinked data paths, cross-investigation links and asset access, tamper detection, and rejected browser writes. Tests do not establish that arbitrary code or dependencies cannot transmit data. OS-level isolation, dependency review, and outbound monitoring are future work.
