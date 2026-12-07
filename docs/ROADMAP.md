# Prioritized roadmap

The geographic program is split into independently testable steps in [GEO_PLAN.md](GEO_PLAN.md). The existing synthetic-only evidence workflow, import recovery, access code, audit, encrypted synthetic backup/restore, and browser tests remain the base.

1. **Geographic foundation, first slice (implemented).** Versioned synthetic GeoJSON boundaries, local equal-area projection, virtual grid cells, a normalized area-weighted initial prior with an outside reserve, and an offline boundary/grid map with cell inspection. Viewport work is bounded to 400 candidate cells. This is a map and prior foundation, not a calibrated treasure probability model.
2. **Complete the geographic foundation (next).** Support broad multi-CRS investigations spanning CONUS and Alaska, alternative boundaries and grid resolutions, scalable regional aggregation, locally hosted basemap data, GeoPackage import, and drawing tools. Verify projection and area behavior on realistic broad synthetic boundaries before modeling millions of cells.
3. **Geographic evidence and annotations.** Add versioned map geometries, evidence and hypothesis links, human review, region management, and audit; keep missing data distinct from contradictions and exclusions.
4. **Probability engine.** Add reversible Bayesian likelihood operations, correlation/dependency controls, model versions, competing hypothesis distributions, sensitivity analysis, and calibration tests. No subjective grade is presented as containment probability.
5. **Local GIS and imagery pipeline.** Add approved local dataset registry, reproducible spatial queries, windowed raster and imagery processing, georeferencing, and provenance-rich observations. External data acquisition remains disabled until separately authorized.
6. **Resumable investigation scheduler.** Add bounded local jobs, checkpoints, budgets defaulting to zero external spend, proposal review, and permission enforcement. Agents may propose, but cannot self-authorize consequential updates or external transmission.
7. **Real-data gate, cross-cutting.** Before any actual research is ingested, implement and verify encryption at rest, independent outbound isolation, operational restore on another machine, safe file handling, stronger same-user controls, and explicit owner authorization. The present build remains synthetic-only.

The long-term requirements and advanced targets remain in `MASTER_SPEC.md` and the user's geographic-system brief. Later steps should reuse existing workspaces and audit tables instead of replacing the application.
