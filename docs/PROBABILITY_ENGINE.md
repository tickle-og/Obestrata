# Synthetic probability comparisons

This engine is for invented development records only. It reads the existing local investigation workspace and uses no network service. The live database and original files are still unencrypted, so it is not authorized for real research.

## Start a comparison

1. Create a map model in **Map & areas**. It can contain the lower 48 states, Alaska, or both, plus an explicit outside share.
2. Create at least one idea to test in **Evidence & ideas**.
3. In **Compare ideas and locations**, choose the map model and one to four ideas. Give each idea a starting share; the idea shares must add to 1.
4. For each idea, give every included mapped part and **Outside mapped areas** a starting share. Those location shares must add to 1. The form starts with the map model's shares, which you can change to express a different assumption.
5. Save the starting version. Its result matches the starting shares until evidence is added.

Each idea can have a different starting location distribution. The engine treats the eligible area in each mapped part uniformly within that idea. It uses the map model's versioned boundaries and exclusions, including each part's own equal-area projection. It does not create a database row for every map square.

## Add evidence and review results

An update must select one evidence entry, a dependency group, a written explanation of the likelihood ratios and possible overlap, and a ratio for every idea. The ratio is the relative likelihood of seeing that evidence **in the selected target** compared with the rest of the model. A ratio of 1 leaves the target unchanged; above 1 favors it; below 1 weighs against it. The accepted range is 0.0001–10,000. The rest of the modeled locations have factor 1 for that update.

The target can be:

- **Inside a reviewed map area:** select the current accepted polygon map-note version linked to that same evidence entry. Its area must overlap a part in the chosen map model. Missing information cannot supply an update.
- **Outside all mapped areas:** use an evidence entry without a map note to update the separate outside bucket.

One snapshot can use an evidence entry, its source, and its dependency group only once. This conservative gate prevents obvious duplicate counting. Records that share an underlying source or observation need a joint assessment instead of multiple independent updates. The app cannot prove that two separately named sources are independent; the written explanation remains part of the model's provenance.

Each change saves a **new immutable version** with a reason and a parent link. Removing an update or changing starting shares creates another version. Earlier versions remain inspectable; revising or withdrawing a map note blocks its old geometry in new versions while leaving historical results intact. The **What changes if an update is left out?** panel recalculates the full result, the starting result, and one result per omitted update.

## Meaning of the numbers

For idea `h`, start with idea share `q_h` and location share `r_h,j` for mapped part `j` or the outside bucket. Inside each mapped part, the start density is uniform over its eligible area. An area update multiplies density inside its reviewed polygon by its entered ratio for that idea; an outside update multiplies the outside bucket. The engine sums the resulting mass over all ideas and locations and divides every result by that total. Overlapping areas are partitioned locally so each combination of updates is counted once. At most four ideas and six updates are allowed per version.

The output is a **normalized conditional model result**. It is mathematically Bayesian under the supplied priors and likelihood factors. It is not an empirically calibrated containment probability or a verified chance of finding anything. Review acceptance confirms that a map note was considered; it does not calibrate a likelihood ratio. No automatic ratio is inferred from an evidence kind, source, map color, or subjective grade.

The purple map squares show their result share when a saved comparison is selected. The square inspector shows the starting and result shares under the same comparison assumptions. The starting share is the comparison’s regional prior multiplied by the fraction of eligible area covered by the square. Without updates, the two values agree, including at edges and exclusions. The base map inspector still shows the geographic model’s prior. The viewport remains limited to 400 candidate squares. A model version with one region still retains an outside bucket.

When the installed geographic engine changes, **Re-validate comparison** creates a new version under the current engine. The new version retains the previous comparison’s assumptions and links to it. The app re-validates the underlying map model and reports its area changes. Area updates still require current accepted map notes with unchanged geometry and evidence. See [geographic engine upgrades](GEO_WORKSPACE.md#re-validate-saved-geography-after-an-engine-upgrade).

## Validation and limits

The synthetic test suite checks an exact two-idea outside update, mass normalization across regions and outside, area-square integration, review gates, cross-workspace references, source and dependency duplication, reversible versions, and a two-outcome Bayesian calibration identity. The identity verifies the arithmetic against an invented generating model; it is not evidence of real-world calibration.

On the target WSL machine, a synthetic comparison with two ideas, two updates, and 139 returned map squares took medians of **72.54 ms** for a model summary, **235.25 ms** for the square window, and **196.98 ms** for leave-one-out sensitivity over 10, 10, and 5 direct local calls respectively. Peak process RSS was **59,820 KiB**. Run `.venv/bin/python scripts/measure_probability.py` to repeat this measurement on invented temporary data. Results depend on hardware, geometry, library versions, and load; the benchmark does not measure browser rendering or large overlapping geometries.

No empirical likelihood calibration, independent reviewer identity, automatic source-dependency detection, large raster evidence, or posterior candidate ranking is included. Real research remains behind the separate real-data security gate.
