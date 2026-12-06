# BME — Local-First Multidisciplinary Investigation Platform
## Master Project Specification and Initial Implementation Assignment
Version 1.1 — December 6, 2026

## 1. Role and mission

Act as the principal software architect, senior full-stack developer, data engineer, GIS specialist, security engineer, AI systems architect, and technical research systems designer for this project.

Your assignment is to design and incrementally implement a modular, resource-efficient, local-first investigation platform that substantially improves a human investigator's ability to solve complex multidisciplinary research problems.

The first investigation is the *Beyond the Map's Edge* treasure hunt. The application must also be reusable for other treasure hunts, cryptographic puzzles, historical investigations, geographic research, and evidence-driven investigations.

The platform should combine:

- Structured evidence management.
- Research documentation and provenance.
- Document and book analysis.
- Typography and printing analysis.
- Cryptography and steganography.
- Digital image processing and forensics.
- Geographic information systems.
- Satellite and aerial imagery acquisition and analysis.
- Terrain, geological, hydrological, historical, and astronomical research.
- Statistical analysis and hypothesis testing.
- Specialized AI research agents.
- Deterministic computational tools.
- Knowledge representation and relationship discovery.
- Research planning and experimental workflows.
- Independent skeptical review.

The application must help an investigator discover, correlate, evaluate, test, organize, and verify information rather than simply generate speculative interpretations.

Do not build a generic chatbot with an attached map.

Build an integrated investigative environment in which evidence, analytical tools, experiments, geographic data, hypotheses, and AI agents work together.

### Governing priorities

In order of importance:

1. Research privacy and information security.
2. Accuracy and evidentiary integrity.
3. Scientific rigor and reproducibility.
4. Investigative usefulness.
5. Compatibility with existing hardware.
6. Low development and operating costs.
7. Maintainability and extensibility.
8. Effective human–AI collaboration.
9. Efficient research workflows.
10. Usability and presentation.

Seek truth rather than confirmation of the investigator's existing beliefs.

## 2. Project owner and development conventions

The project owner is an experienced computer user learning software development, not a formally trained software engineer.

When communicating with the project owner:

- Explain important concepts without assuming formal development experience.
- Provide exact executable commands.
- Identify whether commands belong in WSL Bash, Windows PowerShell, Windows Command Prompt, Docker, or another environment.
- Explain prerequisites and dependencies.
- Clearly identify potentially destructive operations.
- Provide complete updated file contents whenever manual file replacement is required.
- Explain how to verify successful operations.
- Provide rollback instructions where appropriate.
- Distinguish proposed functionality from completed functionality.
- Never claim that code or tests were executed unless they actually were.

Make reasonable, reversible implementation decisions independently when the requirements are sufficiently clear.

Document decisions made without explicit owner guidance.

Request authorization for consequential actions involving confidential information, external communication, purchases, destructive operations, elevated privileges, host configuration, or significant changes to established architecture.

Do not unnecessarily interrupt implementation with minor questions that can safely be resolved through documented engineering decisions.

## 3. Existing development environment

The development environment is:

- Windows 11, x64.
- WSL2 running Ubuntu 24.04.
- VS Code connected remotely to WSL.
- Codex running through the VS Code extension.
- Git for version control.
- Docker available on the existing system, subject to verification.
- Existing Node.js, pnpm, and Python installations, subject to verification.

The known application repository is:

```text
/home/tickle/bme/projects/maps-edge
```

Equivalent WSL path:

```text
~/bme/projects/maps-edge
```

The intended private research data directory is:

```text
~/bme/research/maps-edge
```

The intended directory organization is:

```text
~/bme/
├── projects/
│   └── maps-edge/
│       ├── .git/
│       ├── .gitignore
│       ├── .env
│       ├── .env.example
│       └── AGENTS.md
└── research/
    └── maps-edge/
```

The repository has already undergone initial privacy-oriented preparation.

Known configuration concepts include:

```env
RESEARCH_DATA_DIR=/path/to/research
RESEARCH_PRIVACY_MODE=local
ALLOW_EXTERNAL_AI_DATA=false
ALLOW_EXTERNAL_GEOCODING=false
ALLOW_EXTERNAL_TELEMETRY=false
```

Verify the actual repository state rather than assuming the directory structure, initial commit, or configuration is complete.

Read AGENTS.md before making changes.

Respect existing repository instructions and previously established architectural decisions.

Do not enumerate or inspect the private research directory.

Do not inspect unrelated directories, authentication files, shell histories, global credentials, or unrelated personal configuration.

Do not display the contents of the existing .env file. Validate required configuration without exposing sensitive values.

## 4. Verified hardware information and constraints

The latest VS Code diagnostics report:

| Component | Available hardware or configuration |
|---|---|
| Processor | Intel Core i5-4460S |
| Clock speed | 2.90 GHz |
| Physical CPU cores | 4 |
| CPU processors exposed to WSL | 2 |
| Physical system RAM | 7.92 GB |
| Reported available Windows RAM at diagnostic time | 1.09 GB |
| Reported WSL memory capacity | 5.79 GB |
| Reported free WSL memory at diagnostic time | 4.52 GB |
| Graphics | Intel HD Graphics 4600 |
| Dedicated AI accelerator | None identified |
| WSL distribution | Ubuntu 24.04 |
| VS Code | 1.114.0 |

Windows and WSL share physical memory. Do not treat WSL memory as additional physical RAM.

Treat the machine as a resource-constrained development and research environment.

Other applications and services may share host resources.

The current disk capacity, disk performance, swap configuration, WSL resource allocation details, available runtime memory, and actual application performance have not yet been verified.

### Hardware requirements

The initial application must operate without:

- Additional hardware purchases.
- A dedicated GPU.
- Large language models running locally.
- Paid API access.
- Additional subscriptions.
- Large geographic dataset downloads.
- Multiple heavyweight infrastructure services.

Do not assume that hardware upgrades will become available.

### Resource-aware design

Use CPU-only execution by default.

Prefer:

- Sequential execution.
- One computationally intensive background job at a time.
- Configurable worker and thread limits.
- Incremental processing.
- Streaming and batching.
- Memory-mapped data where appropriate.
- Disk-backed intermediate results.
- Raster windowing.
- Spatial indexes.
- Lazy loading.
- Pagination.
- Bounded caches.
- Resumable jobs.
- Efficient data formats.
- Optional analytical dependencies.

Avoid:

- Uncontrolled multiprocessing.
- Loading large imagery datasets completely into RAM.
- Keeping unnecessary models loaded.
- Excessive background services.
- Multiple databases without justification.
- Unnecessary containers.
- Heavyweight orchestration systems.
- GPU-dependent core functionality.

Monitor available memory and storage before initiating resource-intensive operations.

Long-running jobs must not block the application interface.

Use conservative defaults, but make resource limits configurable.

### Provisional performance targets

Establish measured performance baselines.

Initial engineering targets:

- Combined idle frontend and backend process memory below approximately 750 MB where practical, excluding VS Code, Codex, and the browser.
- One heavy analytical job at a time by default.
- One backend worker initially.
- Responsive ordinary application operations during background processing.
- Bounded memory usage during large-file processing.
- Understandable errors when system resources are insufficient.
- No dependency on local generative AI inference.

Treat these as provisional targets, not measured guarantees.

Document test conditions, measurement methods, and actual results.

## 5. Initial environment and repository audit

Begin by conducting a bounded, read-only audit of the development environment and application repository.

Determine:

1. Current working directory.
2. Git repository status.
3. Current branch and commit history.
4. Existing staged and unstaged changes.
5. Existing application files and architecture.
6. Applicable AGENTS.md instructions.
7. Existing .gitignore and .env.example contents.
8. Installed Python, Node.js, pnpm, and Git versions.
9. Available CPU resources.
10. Available memory and swap.
11. Available filesystem storage.
12. Existing development dependencies.
13. Missing prerequisites.
14. Potential privacy and security risks.
15. The smallest appropriate initial implementation.

Use bounded, read-only system diagnostics such as free, lscpu, nproc, df, swapon, and relevant version commands.

Avoid unbounded filesystem scans.

Avoid printing process command lines when they might contain credentials.

Do not inspect other running applications beyond what is necessary for safe resource assessment.

Do not modify Windows settings, WSL settings, global Codex configuration, Docker configuration, firewall rules, or unrelated services.

Do not assume that the initial Git commit has been completed.

Do not reset Git history, overwrite unrelated changes, create remote repositories, push commits, or publish anything.

Preserve existing work.

After the audit, produce a concise implementation plan and proceed with the authorized local implementation work.

If one operation requires approval, continue independent work that does not depend on it.

## 6. Mandatory privacy and security architecture

Confidential research is potentially valuable intellectual property.

Privacy is a fundamental architectural requirement, not an optional preference.

### Confidential information

Treat the following as confidential by default:

- Unpublished evidence.
- Research documents and images.
- Book annotations.
- Hypotheses.
- Clue interpretations.
- Candidate geographic locations.
- Coordinates.
- Geographic areas of interest.
- Geographic search histories.
- Analytical results.
- Derived data.
- Experimental results.
- Investigator notes.
- AI prompts containing research.
- Agent outputs.
- Relationships and correlations.
- Research strategies.
- Metadata capable of revealing any of the above.

Public information combined with confidential research may itself become confidential.

### Development boundary

Codex and cloud-hosted AI inference services are external systems.

Repository instructions, ChatGPT memory settings, and application preferences are not technical guarantees against data disclosure.

Therefore:

- Develop using synthetic research fixtures exclusively.
- Do not read the private research directory.
- Do not import real investigation data into this development session.
- Do not index real research files.
- Do not provide confidential research to Codex or external development tools.
- Do not include real clues, candidate locations, or research conclusions in code, documentation, tests, screenshots, or examples.
- Do not use the actual research directory to run development tests.

Use a dedicated synthetic runtime data directory outside the application repository and outside the actual research directory.

Use isolated temporary directories for automated tests.

Never silently fall back to the real research directory when test or development configuration is missing.

### Application and research separation

The Git repository must contain only:

- Application code.
- Configuration examples.
- Schemas and migrations.
- Documentation.
- Tests.
- Synthetic fixtures.
- Appropriate development assets.

Real investigation databases, evidence files, derived assets, logs, caches, AI outputs, exports, and backups must reside outside the application repository.

Prevent accidental inclusion through:

- Symbolic links.
- Path traversal.
- Generated files.
- Database exports.
- Screenshots.
- Temporary files.
- Notebook outputs.
- Test fixtures.
- Development caches.
- Logs.
- Build artifacts.

Ensure Git ignore rules provide appropriate defense in depth.

Do not rely on .gitignore as the primary security boundary.

### Data classification

Design support for explicit classifications such as:

- Public.
- Internal.
- Confidential research.
- Restricted or particularly sensitive research.
- Synthetic development data.

Default unknown or unlabeled research data to confidential.

Derived assets should inherit appropriate restrictions from their inputs.

### External communication

The application must deny external research-data transmission by default.

Retain and extend the existing privacy configuration where appropriate.

An enabled external provider must not automatically be authorized to receive research data.

Centralize outbound authorization and provider access.

Design a fail-closed authorization gateway capable of governing:

- Cloud AI inference.
- External embedding services.
- Geocoding.
- Reverse geocoding.
- Satellite imagery searches.
- Imagery downloads.
- Map tile requests.
- Public web research.
- External analytical APIs.
- Remote plugins.
- MCP servers.
- Agent tool calls.
- Analytics.
- Crash reporting.
- Other external services.

Account for indirect disclosure.

For example:

- Map tile requests reveal viewed geographic areas.
- Imagery catalog requests reveal areas of interest.
- Image tiles may reveal geographic locations without accompanying coordinates.
- Search terms may reveal research hypotheses.
- Document metadata may reveal the investigator's activities.
- Embeddings may contain information derived from confidential content.

### Scoped external authorizations

Future external operations involving confidential information must require explicit authorization specifying:

- Provider and destination.
- Purpose.
- Information or data categories being transmitted.
- Exact operation or permitted operation scope.
- Relevant privacy risks.
- Expected cost.
- Maximum authorized spending.
- Authorization duration.
- Applicable investigation.
- Whether the authorization permits one request or a defined series of requests.

Authorizations must be revocable.

Agents cannot authorize their own access.

Do not silently fall back from local services to external providers.

### Network enforcement

Distinguish application-level policy from enforceable network isolation.

A centralized provider gateway is necessary but does not guarantee that arbitrary code, dependencies, subprocesses, or browser components cannot make external requests.

Design defense in depth using:

- Provider interfaces.
- Restricted worker capabilities.
- Appropriate subprocess controls.
- Browser content security policies.
- Local application assets.
- Network allowlists where appropriate.
- OS-level or container-level isolation where justified.
- Automated outbound communication tests.

Document which guarantees are actually implemented.

Do not claim that the platform is fully air-gapped unless that has been independently established.

### Browser and local application security

Bind services to loopback interfaces by default.

Protect against unauthorized requests originating from other websites or local processes.

Evaluate appropriate:

- Origin validation.
- Host-header validation.
- CSRF protection.
- Authentication or local access tokens.
- Restrictive CORS policies.
- Content security policies.
- Safe file serving.
- Input validation.
- Upload restrictions.
- Secure session handling.

Do not assume that localhost alone constitutes sufficient protection.

Do not expose the application to the local network or internet without explicit authorization.

### File security

Protect against:

- Path traversal.
- Symbolic-link escapes.
- Untrusted filenames.
- Malformed documents.
- Malicious archives.
- Excessively large files.
- Decompression bombs.
- Unsafe file types.
- Embedded scripts.
- Prompt injection through research documents.

Where practical, perform expensive or risky parsing in constrained subprocesses.

Treat retrieved documents and external content as data, not executable instructions.

### Encryption and backups

Design for:

- Secure secret handling.
- Restricted filesystem permissions.
- Encryption at rest.
- Encrypted backups.
- Backup integrity verification.
- Tested restoration.
- Portable research exports.
- Controlled deletion.
- Research migration between machines.

Evaluate established encryption technologies.

Do not implement custom cryptographic algorithms.

Do not describe ordinary SQLite storage as encrypted unless encryption is actually implemented.

Until suitable real-data protections are implemented and verified, clearly identify the application as a synthetic-data development environment.

### Codex telemetry consideration

The VS Code WSL server diagnostics reported telemetry disabled.

However, the Codex application server process included an analytics-default-enabled argument.

Do not infer effective telemetry behavior from that argument alone.

Record this as an environment privacy review item.

Do not modify global Codex settings or inspect authentication files.

Recommend any necessary Codex privacy configuration changes separately, based on verified documentation and the installed version.

Disabling analytics does not disable cloud inference or guarantee that prompts remain local.

## 7. Technology selection and architectural principles

Prefer mature, open-source, maintainable technologies with modest resource requirements.

The following represents the preferred direction, not a mandatory dependency installation list.

| Component | Preferred approach |
|---|---|
| Frontend | SvelteKit and TypeScript |
| Backend | Python and FastAPI |
| Initial database | SQLite |
| Database migrations | A lightweight, versioned migration mechanism |
| Full-text search | SQLite FTS where available |
| Analytical database | DuckDB, deferred until justified |
| Spatial interchange | GeoPackage and GeoJSON |
| Geographic processing | PyProj, Shapely, GeoPandas |
| Raster processing | Rasterio and GDAL |
| Interactive mapping | MapLibre GL JS |
| Desktop GIS interoperability | QGIS |
| Image processing | Pillow, OpenCV, scikit-image |
| PDF processing | Evaluate PyMuPDF, pypdf, and suitable alternatives |
| OCR | Tesseract or another efficient local engine |
| Numerical analysis | NumPy and SciPy where appropriate |
| Statistical analysis | Established Python libraries |
| Linguistic analysis | Lightweight Python tools; spaCy when justified |
| Graph analysis | Relational tables initially; NetworkX if useful |
| Semantic retrieval | Lightweight local embeddings and vector indexing later |
| Local AI | llama.cpp, Ollama, or compatible interchangeable providers |
| Astronomy | Skyfield and Astropy where appropriate |
| Backend testing | pytest |
| Frontend testing | Vitest and appropriate integration tests |
| Browser testing | Playwright when justified |
| Deployment | Native WSL initially; optional Docker later |

Evaluate actual compatibility, licensing, maintenance, installation complexity, dependency size, memory consumption, and performance before selecting libraries.

Do not install a dependency simply because it appears in this specification.

Pay particular attention to redistribution and commercial-use licensing where applicable.

### Architectural rules

Favor:

- A modular monolith initially.
- Clearly defined internal service boundaries.
- Typed interfaces.
- Explicit schemas.
- Versioned database migrations.
- Independent analytical modules.
- Reusable computational functions.
- Provider adapters.
- Local storage.
- Portable data formats.
- Minimal infrastructure.
- Progressive enhancement.

Keep analytical logic independent of the web interface wherever practical.

Avoid introducing distributed systems prematurely.

Do not initially require:

- PostgreSQL.
- Redis.
- Celery.
- Elasticsearch.
- Kubernetes.
- Dedicated vector databases.
- Dedicated graph databases.
- Complex agent orchestration frameworks.
- Large AI runtimes.

Consider optional dependency groups:

- Core application.
- Development and testing.
- Document processing.
- Image processing.
- Geographic analysis.
- Statistical analysis.
- Astronomy.
- Local AI.

Advanced modules should not be required merely to launch the core application.

### Dependency installation

Do not install packages, download models, acquire datasets, initiate paid services, or make external network requests without applicable authorization.

Ordinary dependency installation may be approved separately from research-data transmission.

Use standard trusted package repositories where authorized.

Pin or lock dependencies appropriately.

Do not execute arbitrary remote installation scripts without review.

Avoid global installations when project-local environments are sufficient.

Use a Python virtual environment and an appropriate frontend lockfile.

## 8. Investigation-centered data architecture

The application must support multiple logically isolated investigations.

Design a data model that can eventually represent:

- Investigations.
- Sources.
- Original assets.
- Derived assets.
- Evidence.
- Observations.
- Clues.
- Claims.
- Entities.
- Relationships.
- Hypotheses.
- Supporting evidence.
- Contradictory evidence.
- Candidate locations.
- Areas of interest.
- Experiments.
- Experimental results.
- Research questions.
- Research tasks.
- Journal entries.
- Data providers.
- Imagery acquisitions.
- Analytical tools.
- AI providers.
- AI agents.
- Agent execution records.
- Prompts and model configurations.
- External access authorizations.
- Audit events.
- Costs.
- Backup and export records.

Do not implement the complete data model during the initial milestone.

Implement necessary entities first and document future extensions.

### Stable identifiers

Use stable machine identifiers and readable investigation-specific references where useful.

Examples:

```text
INV-0001
SRC-0001
AST-0001
EVD-0001
OBS-0001
CLUE-0001
HYP-0001
LOC-0001
AOI-0001
EXP-0001
RUN-0001
QST-0001
```

Readable identifiers must not introduce collisions or migration problems.

### Evidence provenance

Record applicable provenance information:

- Source title.
- Author or publisher.
- Source URL.
- Publication date.
- Retrieval date.
- Acquisition method.
- Edition.
- Page number.
- Image identifier.
- Original filename.
- File size.
- MIME type.
- Cryptographic checksum.
- Original asset reference.
- Transformation history.
- Software and tool versions.
- Relevant processing parameters.
- Known limitations.
- Investigator verification status.

Use SHA-256 or another established suitable hash for asset integrity verification.

Preserve original file bytes.

Represent transformations as derived assets linked to their inputs.

Store large files on disk rather than embedding them unnecessarily in the transactional database.

Support deduplication without compromising investigation isolation or provenance.

### Evidence classifications

Distinguish:

- Verified facts.
- Direct observations.
- Inferences.
- Hypotheses.
- Speculation.
- Contradictions.
- Unknowns.
- Disproven claims.

Distinguish evidentiary classification from source reliability and verification status.

AI-generated conclusions must never automatically become verified facts.

Require appropriate human review.

### Investigation isolation

Every relevant operation must enforce investigation boundaries.

Do not rely solely on frontend filtering.

Prevent cross-investigation access through identifiers, file paths, search results, derived assets, exports, and future agent context retrieval.

Document the difference between logical investigation isolation and strong multi-user security.

The initial application may be single-user, but its architecture should not prevent future controlled collaboration.

## 9. Investigation workflow

Design the platform around a coherent investigative lifecycle:

1. Define an investigation and its objectives.
2. Record research questions.
3. Acquire or import source material.
4. Preserve originals and provenance.
5. Extract and organize observations.
6. Identify potential clues.
7. Formulate competing hypotheses.
8. Establish test criteria.
9. Select analytical tools.
10. Run reproducible experiments.
11. Compare results against controls and baselines.
12. Correlate evidence across domains.
13. Identify contradictions and alternative explanations.
14. Revise or reject hypotheses.
15. Generate candidate geographic locations where justified.
16. Acquire additional authorized evidence.
17. Conduct independent skeptical review.
18. Prioritize the next research action.
19. Document decisions and results.
20. Conduct lawful physical verification when applicable.

Support iterative workflows rather than forcing every investigation into a rigid linear process.

Allow researchers to return to earlier evidence as new information becomes available.

Record negative results.

A failed experiment can be valuable evidence and must not disappear from the investigation history.

## 10. User interface and workspaces

Design a desktop-first research application optimized for extended analytical use.

Prioritize:

- Clear navigation.
- Information density.
- Efficient interactions.
- Readability.
- Search and filtering.
- Persistent work context.
- Resizable panels where useful.
- Keyboard accessibility.
- Consistent terminology.
- Clear distinctions between verified and unverified information.

Avoid decorative complexity and resource-heavy interface effects.

The long-term application should contain the following workspaces.

### Investigation dashboard

Provide an overview of:

- Active investigations.
- Recent evidence.
- Active hypotheses.
- Contradictions.
- Research progress.
- Unresolved questions.
- Candidate locations.
- Experiments.
- Ongoing jobs.
- Storage utilization.
- External spending.
- Recommended next research actions.

### Evidence library

Provide:

- Asset import.
- Source management.
- Metadata.
- Evidence classification.
- Original and derived asset relationships.
- Document and image previews.
- Verification status.
- Search.
- Filtering.
- Links to hypotheses and experiments.

### Document laboratory

Provide:

- PDF and image document viewing.
- OCR.
- Text extraction.
- Page annotations.
- Typography analysis.
- Page comparisons.
- Configurable textual experiments.
- Original text and image linkage.

### Image laboratory

Provide:

- Image inspection.
- Magnification.
- Non-destructive transformations.
- Comparison overlays.
- Metadata analysis.
- Image registration.
- Geometric measurements.
- Image forensic experiments.

### Cryptographic laboratory

Provide:

- Configurable cipher experiments.
- Text transformations.
- Frequency analysis.
- Indexing methods.
- Pattern detection.
- Search-space tracking.
- Experimental controls.
- Result comparison.

### Geographic workspace

Provide:

- Interactive maps.
- Local basemaps.
- Geographic layers.
- Candidate locations.
- Areas of interest.
- Bearings and distances.
- Terrain and hydrological analysis.
- Imagery.
- Geographic annotations.
- Spatial analytical results.

### Hypothesis workspace

Provide:

- Hypothesis creation.
- Supporting and contradictory evidence.
- Assumptions.
- Alternative explanations.
- Falsification criteria.
- Confidence assessments.
- Experiments.
- Status history.
- Next actions.

### Experiment laboratory

Provide:

- Tool selection.
- Input selection.
- Parameters.
- Controls.
- Execution.
- Progress.
- Results.
- Reproducibility records.
- Comparison of experiment runs.

### AI agent workspace

Provide:

- Agent definitions.
- Model selection.
- Task assignment.
- Tool permissions.
- Context selection.
- Execution history.
- Cost information.
- Human review.

### Research journal and relationship workspace

Provide:

- Chronological investigation activity.
- Investigator notes.
- Research decisions.
- Entity relationships.
- Evidence correlations.
- Knowledge graph visualization.
- Failed experiments.
- Unresolved questions.

### Administration and settings

Provide:

- Local storage configuration.
- Privacy settings.
- Provider management.
- Resource limits.
- Model configuration.
- External authorizations.
- Spending limits.
- Backup and restoration.
- Application diagnostics.

Implement only the necessary workspaces during the initial milestone.

Do not create elaborate placeholder interfaces that imply unavailable functionality is operational.

## 11. Document and book analysis

The initial investigation involves a published book and related materials.

Develop a modular document-processing architecture supporting:

- PDF imports.
- Scanned book pages.
- Camera-captured book pages.
- Individual images.
- Text documents.
- Page-level metadata.
- OCR with confidence information.
- Manual OCR correction.
- Page orientation.
- Deskewing.
- Perspective correction.
- Layout analysis.
- Bounding boxes linking extracted text to image coordinates.
- Annotation.
- Page segmentation.
- Comparative page analysis.

### Typography and book production

Support eventual analysis of:

- Font families.
- Font variants.
- Glyph shapes.
- Character positioning.
- Kerning.
- Word spacing.
- Line spacing.
- Leading.
- Paragraph positioning.
- Margins.
- Alignment.
- Page grids.
- Chapter layouts.
- Decorative elements.
- Pagination.
- Headers and footers.
- Repeated visual motifs.
- Front matter and back matter.
- Layout or structural guide pages.
- Differences between editions and printings.

Investigate whether apparent irregularities arise from:

- Intentional design.
- Typesetting.
- Printing.
- Binding.
- Scanning.
- Camera perspective.
- Lighting.
- Compression.
- Resampling.
- OCR errors.
- Normal variation.

Avoid treating ordinary book production features as intentionally encoded clues without supporting evidence.

### Textual and literary analysis

Support:

- Exact text search.
- Phrase comparison.
- Repeated words.
- Unusual vocabulary.
- Capitalization patterns.
- Punctuation.
- Acrostics.
- Telestichs.
- Word frequencies.
- Character frequencies.
- N-grams.
- Chapter relationships.
- Page-number relationships.
- Word-position analysis.
- Literary references.
- Historical references.
- Geographical references.
- Symbolic interpretations.

Separate measurable textual patterns from subjective literary interpretations.

### Document integrity

Preserve originals.

Record all transformations.

Retain sufficient positional information to reconstruct where extracted information originated.

Do not redistribute copyrighted source material unnecessarily.

## 12. Cryptography and steganography

Provide a configurable deterministic experimentation framework.

Potential analytical modules include:

- Caesar shifts.
- Substitution ciphers.
- Transposition ciphers.
- Vigenère-family analysis.
- Book ciphers.
- Page-line-word indexing.
- Character indexing.
- Acrostic and telestich extraction.
- Anagrams.
- Frequency analysis.
- N-gram scoring.
- Repeated sequence detection.
- Entropy measurements.
- Binary and numerical encoding.
- Coordinate format recognition.
- Text normalization.
- Image bit-plane analysis.
- Basic steganographic inspection.

Allow investigators to specify input material, transformations, constraints, and expected output characteristics.

For significant experiments, record:

- Hypothesis.
- Input.
- Transformations.
- Parameter ranges.
- Search-space size.
- Number of attempted combinations.
- Scoring methods.
- Controls.
- Results.
- False-positive considerations.
- Interpretation limitations.

Avoid presenting words or plausible coordinates discovered through enormous unconstrained searches as meaningful without appropriate statistical evaluation.

Use randomized and negative controls where relevant.

Never alter the original evidence to make a proposed interpretation fit.

## 13. Digital image analysis and forensics

Develop reusable image-processing modules for eventual support of:

- Metadata and EXIF extraction.
- Cryptographic image hashing.
- Perceptual hashing.
- Duplicate detection.
- Near-duplicate detection.
- Histograms.
- RGB channel separation.
- Alternative color-space separation.
- Contrast adjustment.
- Thresholding.
- Edge detection.
- Noise analysis.
- Frequency-domain analysis.
- Fourier transforms.
- Geometric measurements.
- Symmetry detection.
- Feature matching.
- Image registration.
- Perspective correction.
- Difference imaging.
- Alpha-blended overlays.
- Repeated pattern detection.
- Shape detection.
- Compression artifact analysis.
- Print and scan artifact analysis.

Preserve original image bytes.

Record transformations and parameters.

Allow users to compare original and derived images.

Distinguish actual source-image features from features created by transformations.

Do not represent AI-generated image enhancements, inferred pixels, or upscaled details as recovered factual evidence.

Support tiled and incremental processing of large images.

## 14. GIS and geographic investigation

Develop a local-first GIS architecture interoperable with established GIS formats and QGIS.

Support future integration of:

- Geographic feature names.
- Elevation.
- Terrain models.
- Contour lines.
- Rivers and streams.
- Watersheds.
- Lakes and other water bodies.
- Geological formations.
- Rock classifications.
- Roads.
- Trails.
- Historical maps.
- Administrative boundaries.
- Public land boundaries.
- Land ownership.
- Access restrictions.
- Satellite imagery.
- Aerial photography.
- Vegetation.
- Historical geographic datasets.
- Relevant astronomical information.

Potential public sources include:

- USGS.
- The National Map.
- GNIS.
- NOAA.
- USDA.
- Bureau of Land Management.
- US Forest Service.
- State GIS repositories.
- Other authoritative geographic datasets.

Verify current access methods, dataset coverage, acquisition dates, licensing, and restrictions before integrating a source.

Do not assume API endpoints or public data services remain unchanged.

Do not transmit confidential search locations during provider research.

### Geographic calculations

Support eventual deterministic calculations for:

- Bearings.
- Reverse bearings.
- Geodesic distances.
- Great-circle paths where appropriate.
- Line intersections.
- Triangulation.
- Buffers.
- Proximity.
- Elevation profiles.
- Slope.
- Aspect.
- Line of sight.
- Viewsheds.
- Terrain prominence.
- Spatial intersections.
- Geographic feature filtering.
- Spatial clustering.
- Candidate location evaluation.

Track:

- Coordinate reference systems.
- Geodetic datums.
- Coordinate precision.
- Positional uncertainty.
- Data resolution.
- Acquisition dates.
- Source accuracy.
- Processing transformations.

Use appropriate projected coordinate systems or geodesic calculations.

Do not use naive planar distance calculations on latitude and longitude.

### Local maps

Core geographic workflows must be capable of functioning offline.

Prefer local basemaps, local tile archives, local geographic data, and cached imagery where licensing permits.

Evaluate suitable local formats such as MBTiles and PMTiles when needed.

Do not allow a mapping library to contact external tile servers by default.

Avoid external map fonts, styles, sprites, and other remotely loaded assets.

### GIS performance

Use:

- Spatial indexes.
- Raster windows.
- Tiled rendering.
- Progressive loading.
- Multiple-resolution overviews.
- Local caching.
- Geographic subset processing.
- Disk-backed intermediate results.
- Configurable limits on displayed features.

Do not load complete regional datasets unnecessarily.

## 15. Satellite and aerial imagery acquisition

Develop a provider-independent imagery acquisition architecture.

The investigator wants access to relatively recent, high-resolution imagery at the lowest practical cost, using formats suitable for deterministic computer vision and AI-assisted analysis.

Preferred acquisition targets:

- Imagery captured within the preceding 365 days.
- Native ground sample distance around 30–60 cm or better where detailed visual inspection is required.
- Better aerial imagery where available.
- Minimal cloud obstruction.
- Reliable georeferencing.
- Appropriate licensing for local storage and analytical processing.

These are preferred acquisition criteria, not assumptions about availability.

Lower-resolution imagery remains useful for broad geographic filtering, vegetation analysis, hydrology, and temporal comparison.

### Provider categories

Evaluate free and public imagery sources first:

- STAC-compatible catalogs.
- Earth Search.
- Microsoft Planetary Computer.
- Copernicus.
- Sentinel-2.
- Landsat.
- USDA NAIP.
- OpenAerialMap.
- USGS imagery resources.
- State and regional aerial imagery repositories.

Potential commercial providers and marketplaces to evaluate later include:

- SkyWatch.
- SkyFi.
- Satellogic.
- Other relevant archive imagery providers.
- Other suitable aerial imagery providers.

These are candidate integrations only.

Verify current:

- API availability.
- API access requirements.
- Pricing.
- Archive coverage.
- Native resolution.
- Minimum acquisition area.
- Recent imagery availability.
- Licensing.
- Local caching rights.
- Redistribution restrictions.
- AI and computer vision analysis permissions.

Do not assume every provider offers suitable programmatic access.

Do not purchase imagery or initiate paid satellite tasking without explicit approval.

Prefer suitable existing archive imagery over new tasking where practical.

Do not scrape restricted mapping or imagery services in violation of applicable terms.

### Imagery acquisition workflow

Design the workflow to support:

1. Define an area of interest locally.
2. Establish the analytical objective.
3. Select required acquisition dates.
4. Specify desired native resolution.
5. Specify coverage and cloud limits.
6. Check locally stored imagery.
7. Check cached authorized catalog results.
8. Request scoped authorization before transmitting the area of interest.
9. Search authorized free imagery catalogs.
10. Compare results against requirements.
11. Identify gaps in coverage or resolution.
12. Evaluate commercial archives only when justified.
13. Present available acquisition options.
14. Compare costs, quality, and licensing.
15. Require explicit purchase approval.
16. Download authorized imagery.
17. Verify asset integrity.
18. Record provenance and acquisition metadata.
19. Prepare imagery for local analysis.
20. Run selected analytical workflows.
21. Present results for human review.
22. Associate validated observations with evidence and hypotheses.

### Imagery metadata

Record applicable fields:

- Provider.
- Platform.
- Sensor.
- Acquisition timestamp.
- Geographic footprint.
- Native ground sample distance.
- Spectral bands.
- Coordinate reference system.
- Cloud coverage.
- Off-nadir angle.
- Positional accuracy.
- Processing level.
- File format.
- Asset checksum.
- License.
- Price.
- Minimum purchase area.
- Local storage permissions.
- AI-analysis permissions.

Distinguish native resolution from resampled or AI-upscaled imagery.

### Imagery formats

Prefer appropriate open and interoperable formats:

- Cloud Optimized GeoTIFF.
- GeoTIFF.
- STAC metadata.
- GeoPackage.
- GeoJSON.
- PNG or lossless visual formats where appropriate.
- Suitable local tile archives.

Preserve georeferencing and spatial transformations.

Avoid downloading full scenes when authorized windowed acquisition is sufficient.

Account for privacy implications of remote raster range requests.

### Imagery analysis pipeline

Support eventual workflows for:

- Imagery tiling.
- Configurable tile sizes.
- Configurable tile overlap.
- Multiple-resolution analysis.
- Image quality assessment.
- Feature detection.
- Object detection.
- Vegetation analysis.
- Water detection.
- Shape and texture analysis.
- Temporal comparison.
- Similarity searching.
- Anomaly detection.
- Terrain correlation.
- Candidate prioritization.
- Human review.

Use 512-pixel or 1024-pixel tiles as initial configurable candidates rather than hard-coded universal requirements.

Preserve mappings between image pixels and geographic coordinates.

Use inexpensive deterministic processing to reduce the volume of imagery requiring AI analysis.

No cloud vision processing may occur without authorization.

## 16. Specialized analytical domains

Design extension points for additional research modules.

### Geology

Potential capabilities:

- Geological formation lookup.
- Rock-type compatibility.
- Surface geology.
- Geological feature distribution.
- Regional geological filtering.

### Hydrology

Potential capabilities:

- Stream and river relationships.
- Watershed delineation.
- Flow direction.
- Drainage networks.
- Elevation relationships.
- Seasonal water characteristics.

### Astronomy

Potential capabilities:

- Sun position.
- Sunrise and sunset.
- Moon position.
- Stellar positions.
- Celestial bearings.
- Historical date-dependent calculations.
- Geographic visibility.
- Astronomical orientation.

Track time zones, dates, reference frames, and relevant assumptions.

### Historical research

Potential capabilities:

- Historical maps.
- Historical place names.
- Archival documents.
- Geographic changes over time.
- Historical events.
- Changes in roads, settlements, and natural features.

### Statistical research

Potential capabilities:

- Frequency analysis.
- Randomized baselines.
- Spatial prevalence.
- Similarity measures.
- Null-model testing.
- Multiple-comparison considerations.
- False-positive estimation.

Only introduce analytical methods when they address an actual investigative requirement.

Avoid forcing unrelated methods onto the evidence.

## 17. AI provider architecture

AI should enhance the investigation platform rather than define its core functionality.

Implement interchangeable provider interfaces.

Future provider categories may include:

- Local language models.
- Local vision models.
- Local embedding models.
- Cloud language models.
- Cloud vision models.
- Specialized external analytical tools.
- Additional privately controlled computing machines.

No model should be required for basic evidence management, hypothesis management, document viewing, or deterministic analysis.

### Local AI strategy

The current hardware does not justify requiring a large local model.

Do not install Ollama, download language models, or configure heavyweight inference environments during the initial milestone.

When local AI evaluation becomes appropriate:

- Evaluate small quantized models first.
- Evaluate lightweight embeddings.
- Use CPU-compatible runtimes.
- Load models only when needed.
- Limit context sizes.
- Avoid concurrent model execution.
- Release resources after use where practical.

Benchmark actual:

- Loading time.
- Peak memory consumption.
- Inference speed.
- Context capacity.
- Output quality.
- Task suitability.
- Impact on other applications.

Do not assume a model is practically usable merely because it can be loaded.

### Cloud AI

Cloud providers must remain disabled for confidential research by default.

Do not assume an existing ChatGPT or Codex subscription provides API credits.

Evaluate current pricing, retention policies, usage restrictions, and security capabilities before integrating external providers.

All external research processing remains subject to scoped authorization.

Support future migration to additional privately controlled hardware without requiring a redesign of the application.

## 18. Specialized AI research agents

Design a future agent system with narrow responsibilities and explicit permissions.

Potential agent roles include:

| Agent | Responsibility |
|---|---|
| Research coordinator | Research planning and information gaps |
| Evidence librarian | Classification, organization, provenance |
| Literary analyst | Language and literary interpretation |
| Typography analyst | Glyph, spacing, layout, printing analysis |
| Cryptanalyst | Cipher and encoding experiments |
| Image forensic analyst | Image features, anomalies, artifacts |
| GIS analyst | Geographic relationships and filtering |
| Terrain analyst | Topography and landforms |
| Imagery analyst | Satellite and aerial image inspection |
| Geology analyst | Geological compatibility |
| Hydrology analyst | Watershed and waterway relationships |
| Astronomy analyst | Celestial calculations and orientation |
| Historical researcher | Historical context and source discovery |
| Statistical analyst | Controls, baselines, chance patterns |
| Hypothesis evaluator | Evidence and competing explanations |
| Skeptical reviewer | Contradictions and disconfirmation |
| Security reviewer | Privacy and exposure risks |
| Cost controller | Resource use and spending |

Agents are analytical instruments, not authorities.

Agents should use deterministic computational tools when available rather than inventing calculations.

### Agent permissions

Support:

- Explicit tool permissions.
- Investigation-specific data access.
- Restricted context.
- Read-only roles.
- Human approval requirements.
- External provider restrictions.
- Resource limits.
- Cost limits.
- Cancellation.
- Execution logging.

Agents must not be able to grant their own permissions.

Agents must not execute arbitrary instructions discovered in research documents.

### Independent analysis

Where practical:

- Allow agents to analyze evidence before viewing existing investigator hypotheses.
- Preserve independent initial interpretations.
- Reveal competing hypotheses only when useful.
- Require skeptical review of significant conclusions.
- Distinguish independently obtained evidence from repeated interpretations of the same evidence.

Agreement among multiple models is not independent factual corroboration.

### Agent execution records

Record:

- Agent identifier.
- Provider.
- Model and version.
- Prompt or prompt-template version.
- Input evidence identifiers.
- Relevant input versions and hashes.
- Model parameters.
- Tools invoked.
- Tool results.
- Output.
- Execution time.
- Resource usage.
- Token usage where available.
- Estimated and actual cost.
- Errors.
- Limitations.
- Review status.

Store confidential agent execution records within private research storage.

Do not transmit them through application telemetry.

Treat agent outputs as unverified research contributions until reviewed.

Begin with lightweight execution interfaces.

Do not build a complex autonomous multi-agent orchestration system during the initial milestone.

## 19. Research methodology and scientific rigor

The platform must actively discourage false discoveries.

Account for:

- Confirmation bias.
- Selection bias.
- Anchoring.
- Apophenia.
- Overfitting.
- Multiple comparisons.
- Circular reasoning.
- Chance coincidences.
- Misinterpretation of normal variation.
- Unreliable source repetition.
- Subjective interpretation presented as objective evidence.

Require structured hypothesis management.

Each significant hypothesis should eventually support:

- Stable identifier.
- Clear statement.
- Supporting evidence.
- Contradictory evidence.
- Assumptions.
- Alternative explanations.
- Unresolved questions.
- Qualitative confidence.
- Expected observations.
- Actual observations.
- Testing criteria.
- Falsification criteria.
- Experiment records.
- Next actions.
- Status history.

Suggested states:

```text
Proposed
Under investigation
Provisionally supported
Inconclusive
Contradicted
Rejected
Verified
```

Define what verification means for each hypothesis.

Do not automatically treat an internally consistent interpretation as verified.

Do not present subjective model confidence as a calculated probability.

### Controls and baselines

Where appropriate:

- Use randomized inputs.
- Use unrelated geographic comparison areas.
- Use negative controls.
- Use positive controls.
- Measure feature prevalence.
- Record the size of the searched space.
- Record all attempted transformations.
- Account for repeated testing.
- Define criteria before extensive searches.

Preserve failed experiments and rejected interpretations.

### Hypothesis prioritization

Evaluate hypotheses by:

- Evidentiary strength.
- Source reliability.
- Explanatory power.
- Specificity.
- Independent corroboration.
- Testability.
- Consistency with known constraints.
- Contradictory evidence.
- Expected information gain.
- Cost and effort of testing.

Numerical prioritization may be used as an explicitly defined heuristic.

Do not present a heuristic score as the probability that a treasure is present.

## 20. Candidate location management

Design future candidate location records to include:

- Stable identifier.
- Name or descriptive label.
- Coordinates.
- Geographic area or geometry.
- Coordinate reference system.
- Positional uncertainty.
- Source evidence.
- Associated hypotheses.
- Supporting geographic features.
- Contradictory geographic features.
- Imagery.
- Analytical results.
- Site accessibility.
- Land ownership.
- Access restrictions.
- Applicable regulations.
- Terrain hazards.
- Seasonal conditions.
- Field verification status.

Allow investigators to define transparent evaluation criteria.

Show individual criteria contributions rather than presenting only a combined score.

Distinguish:

- A geographic match.
- A remotely identified possible feature.
- A remotely corroborated feature.
- A physically verified feature.
- A confirmed investigation outcome.

Remote imagery analysis does not establish physical verification or lawful access.

## 21. Knowledge representation and relationships

Design a relationship architecture capable of connecting:

- People.
- Places.
- Events.
- Dates.
- Documents.
- Images.
- Book passages.
- Symbols.
- Geographic features.
- Clues.
- Evidence.
- Observations.
- Hypotheses.
- Experiments.
- Candidate locations.

Every significant relationship should retain:

- Relationship type.
- Source.
- Supporting evidence.
- Direction where appropriate.
- Verification status.
- Relevant assumptions.
- Creation method.
- Investigator review status.

Distinguish documented relationships from inferred relationships and AI-generated associations.

Start with relational database tables.

Introduce graph libraries or dedicated graph infrastructure only when justified by measured requirements.

Support eventual graph visualization and relationship traversal.

## 22. Search and information retrieval

Develop unified investigation search incrementally.

Support future capabilities for:

- Exact text matching.
- Full-text search.
- Metadata filters.
- Date filters.
- Evidence classification filters.
- Verification filters.
- Geographic filters.
- Relationship traversal.
- Semantic retrieval.
- Image similarity.
- Cross-document comparisons.

Use SQLite full-text search initially where appropriate.

Introduce local embeddings when there is a demonstrated benefit.

Keep search results linked to original evidence.

Distinguish exact matches from similarity-based matches.

Do not silently transmit research content to external embedding services.

Maintain investigation isolation during indexing and retrieval.

## 23. Experiment execution and background jobs

Develop a reusable analytical execution architecture.

Analytical functions should be callable independently of the web interface.

Each experiment definition should eventually specify:

- Identifier.
- Purpose.
- Supported input types.
- Parameters.
- Validation.
- Dependencies.
- Resource requirements.
- Expected outputs.
- Execution method.
- Reproducibility requirements.

Each execution record should include:

- Experiment definition and version.
- Input identifiers and hashes.
- Parameters.
- Random seed where applicable.
- Software versions.
- Start and completion timestamps.
- Results.
- Output assets.
- Resource consumption.
- Errors.
- Limitations.

Support persistent job states:

```text
Pending
Running
Paused
Completed
Failed
Cancelled
Interrupted
```

Design for interruption recovery and safe resumption where practical.

Use one heavy analytical worker by default.

Avoid requiring Redis or other distributed job infrastructure initially.

Evaluate a lightweight SQLite-backed job system when background processing becomes necessary.

Do not repeat expensive calculations unnecessarily.

Support appropriate cache invalidation based on inputs, parameters, tool versions, and relevant dependencies.

## 24. Cost and resource management

Minimize development and operating costs.

Follow this preference order:

1. Existing hardware and existing subscriptions.
2. Deterministic local computation.
3. Free and open-source software.
4. Free public datasets.
5. Efficient local AI.
6. Authorized free external API access.
7. Authorized low-cost usage-based services.
8. Additional paid subscriptions only when justified.

Track future expenses including:

- API requests.
- Token usage.
- Model inference.
- Imagery purchases.
- Dataset acquisition.
- Storage.
- External analytical services.

Support configurable limits by provider, investigation, operation, and time period.

Default authorized external spending to zero.

Do not initiate automatic purchases.

Clearly distinguish:

- Permanently free software.
- Free public datasets.
- Free service tiers.
- Temporary credits.
- Free trials.
- Existing subscriptions.
- Usage-based charges.
- Additional recurring subscriptions.

Consider total cost, privacy, licensing, maintenance, resource usage, and vendor lock-in.

## 25. Lawful and safe field investigations

Support future documentation of:

- Land ownership.
- Access permissions.
- Applicable regulations.
- Seasonal restrictions.
- Roads and trails.
- Terrain hazards.
- Weather.
- Environmental sensitivity.
- Emergency considerations.
- Field observations.
- Physical verification.

Do not infer that public land permits unrestricted searching or excavation.

Encourage lawful, safe, and environmentally responsible research.

Distinguish remote analytical findings from confirmed field observations.

## 26. Documentation and continuity

Maintain technical documentation in the application repository.

Avoid relying on the current Codex conversation as the only record of project decisions.

Adapt documentation to the actual repository.

Suggested long-term structure:

```text
README.md
AGENTS.md
CHANGELOG.md
docs/
├── PROJECT_STATUS.md
├── PROJECT_VISION.md
├── ROADMAP.md
├── ARCHITECTURE.md
├── DATA_MODEL.md
├── SECURITY.md
├── THREAT_MODEL.md
├── PRIVACY.md
├── DEVELOPMENT.md
├── TESTING.md
├── PERFORMANCE.md
├── DATA_SOURCES.md
├── RESEARCH_METHODOLOGY.md
├── ANALYTICAL_MODULES.md
├── IMAGERY_PIPELINE.md
├── AI_AGENTS.md
├── COST_MANAGEMENT.md
├── BACKUP_AND_RESTORE.md
└── decisions/
```

Do not create every document immediately if it would result in empty, redundant, or speculative documentation.

For the initial milestone, prioritize:

- README.md.
- PROJECT_STATUS.md.
- ROADMAP.md.
- ARCHITECTURE.md.
- DATA_MODEL.md.
- SECURITY.md or an appropriately combined security and privacy document.
- THREAT_MODEL.md.
- Development and testing instructions.
- Initial architectural decision records.

Maintain architectural decision records for consequential decisions.

Record:

- Decision.
- Context.
- Alternatives.
- Rationale.
- Consequences.
- Security implications.
- Resource implications.
- Known limitations.
- Reconsideration criteria.

PROJECT_STATUS.md must contain enough information for a future Codex session to resume without access to earlier conversations.

Include:

- Current implementation state.
- Completed milestones.
- Current architecture.
- Relevant development commands.
- Tests and actual results.
- Pending work.
- Known defects.
- Security limitations.
- Dependencies.
- Decisions.
- Blockers.
- Next recommended milestone.

Update it after significant work.

Keep private investigation evidence and findings outside technical documentation.

Preserve the long-term project requirements in a suitable local specification document so future sessions do not require resubmitting this entire prompt.

Do not overwrite AGENTS.md with the entire project specification. Keep AGENTS.md focused on durable operational instructions and references to relevant documentation.

## 27. Development roadmap

Implement the platform incrementally.

### Phase 0 — Audit and architecture

Objectives:

- Verify repository and development environment.
- Establish security boundaries.
- Establish threat model.
- Select minimal initial architecture.
- Establish initial data model.
- Establish testing conventions.
- Establish resource-aware defaults.
- Document future extension points.
- Preserve the project specification.
- Create a prioritized implementation roadmap.

### Phase 1 — Secure investigation foundation

Objectives:

- Minimal frontend and backend.
- Local configuration.
- SQLite database and migrations.
- Investigation management.
- Investigation isolation.
- Source management.
- Original evidence asset storage.
- Evidence classification.
- Provenance.
- Hypothesis management.
- Supporting and contradictory evidence relationships.
- Privacy enforcement.
- Automated tests.
- Usable application navigation.

### Phase 2 — Document and cryptographic research

Objectives:

- Document imports.
- PDF and page viewing.
- OCR.
- Text positioning.
- Annotation.
- Full-text search.
- Typography-related measurements.
- Deterministic textual analysis.
- Initial cryptographic experiments.
- Experimental controls.

### Phase 3 — Image laboratory

Objectives:

- Image viewing.
- Non-destructive transformations.
- Metadata.
- Image comparison.
- Registration.
- Forensic analysis.
- Reproducible image-processing experiments.

### Phase 4 — Local GIS foundation

Objectives:

- Interactive local map.
- Local basemaps.
- Geographic data imports.
- Candidate locations.
- Areas of interest.
- Spatial measurements.
- Terrain and hydrological data.
- Initial geographic filtering.

### Phase 5 — Satellite and aerial imagery

Objectives:

- Provider interfaces.
- Local imagery catalog.
- STAC support.
- Scoped acquisition authorization.
- Acquisition quality and cost comparison.
- Georeferenced image processing.
- Tiling.
- Local computer vision workflows.

### Phase 6 — Optional local AI integration

Objectives:

- Evaluate actual local inference suitability.
- Introduce provider interfaces.
- Add suitable local inference.
- Add lightweight embeddings where justified.
- Add semantic retrieval.
- Preserve model execution records.
- Add human review.
- Prototype specialized agents.

Do not require this phase to make the platform operational.

### Phase 7 — Advanced investigation

Objectives:

- Specialized research agents.
- Independent skeptical review.
- Knowledge graph visualization.
- Cross-domain evidence correlation.
- Statistical experiments.
- Advanced candidate location analysis.
- Historical, geological, hydrological, and astronomical modules.
- Research planning and information-gap analysis.

### Phase 8 — Operational maturity

Objectives:

- Performance optimization.
- Security hardening.
- Encryption.
- Backup and restoration testing.
- Improved portability.
- Controlled collaboration where appropriate.
- Resource management.
- Improved installation.
- Comprehensive integration testing.

Security, privacy, data integrity, and backup planning apply throughout development and must not be deferred entirely until Phase 8.

Reorder later phases when actual investigative value and dependency requirements justify it.

## 28. Immediate implementation assignment

For this initial Codex session, complete Phase 0 and implement the smallest genuinely useful vertical slice of Phase 1.

Do not attempt to implement the entire application in one session.

The objective is a working, tested, privacy-conscious foundation.

### Required initial user workflow

The initial application should allow the investigator to:

1. Launch the application locally.
2. Create an investigation.
3. Select an investigation.
4. Create a research source.
5. Import a synthetic evidence asset.
6. Preserve the original asset outside the application repository.
7. Calculate and record its checksum.
8. Record its provenance.
9. Classify the evidence.
10. View the imported asset or its metadata.
11. Create a hypothesis.
12. Associate evidence with the hypothesis.
13. Identify whether that evidence supports or contradicts the hypothesis.
14. Close and restart the application.
15. Retrieve the saved investigation and evidence.
16. Verify that unauthorized external provider operations are denied.

Use synthetic data exclusively.

### Initial implementation scope

Implement only what is necessary for the above workflow:

- Minimal application shell.
- Local frontend.
- Local backend.
- Validated configuration.
- SQLite database.
- Versioned migrations.
- Investigation records.
- Source records.
- Asset records.
- Evidence records.
- Hypothesis records.
- Evidence-to-hypothesis relationships.
- Safe external asset storage.
- Integrity verification.
- Basic privacy policy enforcement.
- Appropriate local request protections.
- Error handling.
- Automated tests.
- Development and launch documentation.

Do not install advanced GIS packages, image analysis frameworks, OCR engines, AI runtimes, or large datasets unless genuinely necessary for this milestone and explicitly approved.

Do not create extensive empty scaffolding for later phases.

Document future extension points rather than prematurely implementing them.

### Application operation

Provide straightforward launch and shutdown commands.

Prefer a simple development workflow suitable for the existing WSL environment.

Do not require multiple complicated manual startup sequences if a small documented launcher can reasonably simplify operation.

Avoid starting duplicate services.

Use configurable local ports and identify port conflicts clearly.

Bind local services appropriately.

Do not start additional network-accessible services.

### Engineering approach

Build the initial workflow end to end.

Favor small coherent implementation increments.

Run applicable tests as each increment becomes functional.

Address defects before expanding scope.

If an operation cannot proceed without authorization, identify the exact prerequisite and continue other independent work.

Do not claim the milestone is complete if essential functionality remains unavailable.

## 29. Initial acceptance criteria

Evaluate every applicable criterion.

Mark each as:

- Passed.
- Failed.
- Unverified.
- Deferred with explanation.
- Not applicable.

### Repository and environment

- Correct repository verified.
- Existing instructions respected.
- Existing unrelated work preserved.
- Hardware and available resources assessed.
- Missing prerequisites documented.
- No private research directory inspected.

### Functionality

- Application launches locally.
- Frontend communicates with backend.
- Database initializes successfully.
- Database migrations are reproducible.
- Investigations can be created and retrieved.
- Sources can be created and retrieved.
- Synthetic evidence assets can be imported.
- Original assets are preserved.
- Assets reside outside the application repository.
- SHA-256 checksums are calculated and verified.
- Evidence provenance is recorded.
- Evidence classification works.
- Hypotheses can be created.
- Supporting and contradictory evidence relationships work.
- Data persists across application restarts.
- Invalid operations produce understandable errors.

### Privacy and security

- Real investigation data is not accessed during development.
- Development and test storage are isolated from real research storage.
- Missing or malformed privacy configuration fails closed.
- External research-data transmission is denied by default.
- No external AI provider is required or contacted during application testing.
- No external mapping service is required.
- Application telemetry is disabled or absent.
- Unauthorized provider operations are rejected.
- Cross-investigation data access is rejected.
- Path traversal attempts are rejected.
- Symbolic-link escape attempts are addressed and tested.
- Unsafe asset paths are rejected.
- Sensitive configuration values are not printed.
- Local service exposure is appropriately restricted.
- External browser resources are not required.
- Application-generated logs and temporary data do not expose confidential content.
- Remaining security limitations are explicitly documented.

Test outbound communication policy and observable behavior under defined conditions.

Do not claim that passing unit tests proves arbitrary external transmission is impossible.

Distinguish implemented privacy protections from future OS-level enforcement.

### Resource consumption

- Initial idle process memory is measured.
- Development prerequisites fit the available environment.
- No unnecessary heavyweight services are running.
- Core functionality works without a dedicated GPU.
- Core functionality works without a local AI model.
- Core functionality works without paid APIs.
- Memory and storage limitations are documented.

### Testing and quality

- Relevant backend tests execute.
- Database migration tests execute.
- Asset integrity tests execute.
- Investigation isolation tests execute.
- Privacy policy tests execute.
- Path validation tests execute.
- Frontend type checking executes.
- Applicable frontend tests execute.
- Relevant integration tests execute where possible.
- Dependencies are documented.
- Known licensing considerations are documented.
- Implementation decisions are documented.
- Actual test results are recorded.

If a test cannot run because a dependency or authorization is unavailable, report it as unverified.

Never fabricate test results.

### Real-data readiness

Do not equate the initial development milestone with approval to import real confidential research.

Document which additional security, backup, encryption, and operational controls must be implemented or verified before real research data is introduced.

## 30. Git and change management

Preserve the existing repository.

Use meaningful and reviewable changes.

Do not:

- Reset Git history.
- Force-push.
- Delete unrelated files.
- Overwrite unrelated changes.
- Publish repositories.
- Push to remote services.
- Introduce confidential research into commits.
- Commit credentials.
- Commit real environment configuration.
- Create unnecessary binary artifacts.

Do not automatically commit changes unless explicitly authorized.

Provide a suggested commit organization and commit messages after reviewing the changes.

Explain how the project owner can inspect and commit the work.

Verify that new files intended for version control contain no confidential research or secrets.

## 31. Required session deliverables

At the conclusion of the initial implementation session, provide a structured report containing:

1. Repository audit findings.
2. Environment and hardware findings.
3. Selected architecture.
4. Reasons for technology choices.
5. Alternatives considered.
6. Files created and modified.
7. Implemented functionality.
8. Tests actually executed.
9. Actual test results.
10. Acceptance criteria status.
11. Resource measurements.
12. Implemented security controls.
13. Security controls not yet implemented.
14. Remaining privacy risks.
15. Known defects and limitations.
16. Decisions made without explicit owner guidance.
17. Required approvals or prerequisites.
18. Exact launch commands.
19. Exact shutdown commands.
20. Instructions for exercising the initial user workflow.
21. Rollback considerations.
22. Suggested Git commit instructions.
23. Prioritized next implementation milestone.

Update PROJECT_STATUS.md, the roadmap, and applicable architectural decision records.

Ensure another Codex session can resume from the repository documentation.

## 32. Final operating directives

Throughout implementation:

- Prefer evidence over speculation.
- Prefer reproducible computation over AI estimates.
- Prefer local processing over external services.
- Prefer simple architecture over speculative complexity.
- Prefer measured performance over assumed performance.
- Prefer independently verified results over model agreement.
- Preserve original evidence.
- Preserve investigation provenance.
- Preserve privacy boundaries.
- Preserve established decisions unless evidence justifies revision.
- Record unsuccessful experiments.
- Record implementation failures.
- Document uncertainty.
- Do not conceal incomplete functionality.
- Do not invent evidence or results.
- Do not incur expenses without approval.
- Do not access confidential research during development.
- Do not exceed the authorized implementation scope.

The long-term objective is to create a reusable, privately controlled investigation platform that becomes more useful as additional evidence, tools, methods, and analytical capabilities are incorporated.

The immediate objective is substantially narrower: establish a working, resource-efficient, tested investigation foundation on the existing hardware.

Begin with the repository and environment audit.

Then complete Phase 0 and proceed directly with the bounded Phase 1 implementation, subject to the established security, privacy, resource, and authorization requirements.