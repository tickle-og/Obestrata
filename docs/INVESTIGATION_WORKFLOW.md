# Investigation workflow and current input limits

This document describes the running local UI and API. **The current build accepts synthetic development records only.** Its live SQLite database and imported originals are unencrypted. Do not enter actual research or confidential evidence until the real-data gate in `SECURITY.md` is implemented, verified, and authorized.

## Start an investigation

1. Launch `run-dev.sh` with a dedicated `/tmp/bme-synthetic-*` directory and enter the access code printed in the terminal. The code is required for every API read and write.
2. Create an investigation with a short title and an objective that states the question or scope. Select it from the active-investigation list. Each investigation is isolated by its ID in the database and gets its own original-file directory.
3. You may draft a hypothesis immediately: write a statement and test criteria that describe what observations would support or challenge it. A hypothesis does not need evidence at creation.
4. Add sources. A source describes the origin of records: title, creator, locator or public URL, and acquisition method. The locator is stored as text; the app does not fetch it.
5. Import a local synthetic file under its source, then use **Verify original** to recalculate its SHA-256. The app stores the bytes without parsing them.
6. Create an evidence entry tied to that source and one of its imported originals. Give it a title, information classification, evidence kind, and a provenance note explaining how the record bears on the investigation.
7. Link the evidence to a hypothesis as **supports** or **contradicts**. One evidence item can be linked to several hypotheses; a hypothesis can have several evidence items. The current schema permits one link for a given evidence/hypothesis pair; edit its relation to change the assessment.

You can edit descriptive metadata after creation. Previous and new values are retained in **Record change history**, and actions appear in **Audit history**. Original file bytes, import reviews, audit events, and change-history entries are immutable through the UI. A source can be deleted only if no asset, pending import, or evidence refers to it. Evidence and hypotheses can be deleted only after their links are removed. Removing an investigation from the active list **archives it**: all records, files, and history remain on disk and can be restored. There is no permanent investigation purge in this build.

## How records connect

| Record | Required relationship | What it stores |
|---|---|---|
| Investigation | Root workspace | Title and objective |
| Source | One investigation | Origin, creator, locator, acquisition method |
| Original asset | One source in the same investigation | Local file bytes, filename, MIME type, size, SHA-256 |
| Evidence | One source and one original from that same source | Title, classification, evidence kind, provenance note |
| Hypothesis | One investigation | Statement and test criteria |
| Evidence relationship | One evidence item and one hypothesis in the same investigation | Supports or contradicts |
| Import review | One unresolved import | Append-only decision and note |
| Audit and change history | One investigation | Action metadata and prior/new record snapshots for edits/removals |

The backend checks investigation ownership and source/asset matching. SQLite foreign keys prevent cross-investigation references. Deleting a link does not delete its evidence, hypothesis, source, or original.

## Evidence kinds and classifications

Evidence kind is an investigator-entered description of the claim, not a verification result: **fact**, **observation**, **inference**, **speculation**, **contradiction**, **unknown**, or **disproven**. The `supports`/`contradicts` link describes its relationship to a specific hypothesis. Information classification is a separate handling label: **synthetic**, **public**, **internal**, **confidential**, or **restricted**. The app does not independently establish that a claim is true or that a classification is appropriate.

## Inputs, file types, and physical material

The UI imports one local file at a time through the browser file picker. The server accepts nonempty files up to **20 MiB** with MIME type `text/plain`, `application/pdf`, `image/png`, `image/jpeg`, or `application/octet-stream`. These commonly correspond to `.txt`, `.pdf`, `.png`, `.jpg`/`.jpeg`, or opaque files. The last type stores bytes when the browser provides no more specific type; it does not imply the app can read or safely process that format. The server trusts the supplied MIME label and does not inspect the file format. Filenames must be simple and at most 200 characters. The browser sends the file bytes to the loopback service, which streams them into a restricted staging file, hashes them, and publishes an immutable original after verification. The original filename is metadata; the disk filename is generated from an opaque ID.

There is no direct evidence-text entry without a file. For a synthetic note, create a local plain-text file and import it under a source, then add an evidence entry. PDF and images are stored and hashed but not rendered, searched, OCRed, or analyzed. Other file formats, bulk import, camera capture, URL downloading, and remote uploads are not implemented as workflows.

A physical object cannot be imported into software. A scan or photograph can be a digital original under a source that describes a **synthetic stand-in** for the object. This build has no accession number, custody transfer, storage-location, condition, seal, or chain-of-custody controls. Do not treat its source fields or a photo as a physical-evidence management system.

## Review and recovery

Interrupted imports appear in **Interrupted imports**. A review decision records `investigate`, `reimport`, or `retain` with a note; it never deletes or modifies staged bytes. A sealed import may be completed automatically after a restart if its size and hash match. The audit pane records actions without embedding research content, while record change history retains before/after metadata inside the local data directory. Read `STORAGE_RECOVERY.md` before manually repairing an unresolved import.

## Official workspace

Start on **Official** to read cited statements, open recent captures, and review proposed rules. **Library** holds sources and captures, **Clues** compares interpretations, and **Map** holds places and visits. Earlier evidence, geographic models, and probability tools are under **Advanced**.

1. Use **+ Add → Capture** to paste text or upload one or more local originals. For a later capture of the same material, choose the same source, edition, and series. The Library shows added and removed text. Set a different edition for material whose differences are intentional.
2. In a text capture, select a passage and choose **Fact**, **Idea**, or **Place**. A fact can begin as a title-only draft. Publishing needs a statement, source, and locator. A fact can cite a source without a saved file, while rules and official clue statuses need a qualifying capture. The app records trust and any manually reviewed official link with the capture. It reads saved HTML as inert text. For PDF, image, and binary originals, enter excerpts and locators manually.
3. Add a clue and group readings under it. Link a published fact as supporting or challenging a reading. A checkpoint claim needs an official checkpoint citation and a reason. A reported-solved clue needs an official solved citation. Use the fact type to distinguish an intentional edition difference from an erratum.
4. In **Map**, pick a region and choose **Drop pin** or **Draw area**. Select a saved draft first to plot it. Drag to pan or use the arrow keys when the map has focus. The regional rectangle is a coordinate guide. In **Official**, create and approve a rule against an official fact and supply reviewed GeoJSON for geographic checks. A new approval becomes current for its region and check and records which existing places changed status.
5. Review each check in the place inspector. Search-map and distance-exclusion geometry run locally. A supplied distance exclusion can rule out a place. Clearance needs evidence of coverage. Where a place straddles a rule boundary, search status is **Unknown** and the eligible overlap is outlined. Public ownership and legal access are separate checks in one card. Source-based structure, access, route, and distance assessments are pass, fail, or unknown. Editing a place or approving a new rule for an assessment means the earlier assessment needs review again.
6. Review the trip checklist and log the visit date, route, coverage, conditions, and outcome. A visit keeps the check statuses as they were at the time. An optional GPX track keeps the verified original and displays parsed track segments.
7. **Export** downloads a ZIP folder with verified originals, a manifest, CSV tables, and KML. **Facts CSV** and **Selected place KML** are smaller transfers. Store the export where you intend to keep a copy of the workspace contents. Use the encrypted backup workflow for a restorable workspace.

This workflow uses invented material. The app classifies authority from the source and link evidence you record. It does not contact sites, derive land access from a map color, or certify a route. Review the conditions and access evidence for a specific visit.
