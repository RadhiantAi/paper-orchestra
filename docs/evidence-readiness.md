# Source readiness, cohort flow and paired agreement

New blinded trials assess their primary evidence before freezing. Existing sealed
trials remain historical records; this change does not fill their gaps or rewrite
their candidates. Live model calls are unnecessary for every operation below.

## Source completeness

In **Sources and manuscript**, use **Check source completeness before freezing**.
Assess methods, cohort and exclusions, units and landmarks, acquisition or
production settings, original figures and legends, ethics, and references.

Each category records a reviewer, a reason, and one status:

* `available` requires an exact passage from a current, admitted source.
* `missing` records material still needed.
* `withheld` records a deliberate gap without opening the reference.
* `not_applicable` requires an explanation of why the category does not apply.

Unassessed categories and stale evidence block a new protocol freeze. Missing or
withheld material requires the separate **Proceed with the declared source gaps
as a limited trial** choice. The frozen protocol keeps the incomplete status and
the decisions. A technically valid pack cannot silently become source-complete.
Declared gaps remain pending in pack checks and block a submission-stage pack.

Availability is an operator assessment. A matching quotation does not establish
that a source contains an adequate protocol, a full literature review or lawful
ethics coverage. No author approval is created by this checklist.

CLI equivalents:

```text
research_project_cli.py --workspace PRIVATE source-readiness decision.json
research_project_cli.py --workspace PRIVATE readiness-check --output readiness.json
research_project_cli.py --workspace PRIVATE trial-protocol protocol.json --reviewer NAME --reason REASON
```

The last command accepts `--allow-incomplete` only after every category has an
explicit decision. `readiness-check` exits nonzero for blocked or incomplete
coverage. A decision has `id`, `status`, `reviewer`, `reason`, and optionally
`evidence`. Evidence uses the existing `source_id`, `source_sha256`, `locator`,
`quote` format. The source decisions cannot be revised after protocol freeze.

## Cohort counts

In **Results**, use **Reconcile participants, models and measurements**. Keep a
separate flow for each counting unit. A model count does not establish a
participant count; eight measurements from one person are not eight people.

Each stage has an ID, label, non-negative integer count and exact source
evidence. Exclusions belong to the transition into that stage and each has a
positive count, a reason and evidence. The check requires:

```text
previous stage count = next stage count + exclusions entering the next stage
```

For example, a synthetic study may have 6 models produced, 1 failed print and 5
models analysed. Enter separate exclusion rows for different reasons. No missing
reason, diagnostic category or participant identity is inferred.

Optionally bind the last count to `total` or `complete_pairs` for a named pair in
an agreement calculation. The counting unit must also match. Changed calculation
or source evidence reopens the discrepancy. Arithmetic or evidence failures block
pack release. The check covers registered flows only.

CLI: `cohort-flow flow.json` saves a record and `cohort-check --output flow-check.json`
checks it. An absent flow returns `not_checked` with a nonzero check exit status.
A flow has `id`, `unit`, `definition`, `reviewer`, `reason`, `stages`, and optionally
`analysis_link`. Each stage has `id`, `label`, `count`, `evidence`, `exclusions`.
Each exclusion has `count`, `reason`, `evidence`. The optional link has
`calculation_id`, `pair_id`, `field` (`total` or `complete_pairs`).

## Paired continuous agreement

Choose `paired_continuous_agreement` in the existing analysis panel. The CSV has
an anonymous `unit_id` and declared measurement columns. Each unit appears once;
each pair compares the same quantity in identical units. The tool rejects mixed
units, duplicate IDs, non-finite numbers and unsupported designs. Only a blank
measurement means missing. Each landmark uses its own complete pairs and reports
the excluded count. Landmarks are not pooled as independent participants.

Example recipe for synthetic independent models:

```json
{
  "name": "paired_continuous_agreement",
  "sampling_unit": "models",
  "independent_units_confirmed": true,
  "units": {"reference": "mm", "comparison": "mm"},
  "pairs": [{"id": "width", "label": "Width", "reference": "reference", "comparison": "comparison"}],
  "missingness_reason": "Describe missing observations, or state none",
  "icc_model": "two_way_mixed",
  "icc_measurement": "single",
  "normal_difference_assumption_confirmed": false,
  "constant_bias_assumption_confirmed": false,
  "confidence": 0.95,
  "seed": 1729,
  "bootstrap_iterations": 2000
}
```

The supported ICC models are `two_way_mixed` and `two_way_random`, with
single-measurement estimates only. The same two-way point formulas apply to both;
their intended generalisation must be reviewed. Both absolute agreement and
consistency are reported and labelled explicitly. With `k=2`, `n` complete units,
`MSs` the subject mean square, `MSm` the method mean square, and `MSe` the residual
mean square:

```text
ICC(A,1) = (MSs - MSe) / (MSs + (k-1)*MSe + k*(MSm-MSe)/n)
ICC(C,1) = (MSs - MSe) / (MSs + (k-1)*MSe)
residual SEM = sqrt(MSe)
signed bias = mean(comparison - reference)
95% limits of agreement = bias +/- 1.959963984540054 * SD(differences)
```

Limits are emitted only when approximate normality of differences and constant
bias/spread across measurement magnitude are explicitly confirmed. These choices
are declarations, not statistical assumption tests. At least three complete
pairs are required for estimates; small samples and missingness generate warnings.
Undefined ICC estimates remain null. Negative estimates are retained.

Confidence intervals use a paired-row percentile bootstrap with a recorded seed.
They are exploratory intervals, distinct from analytical F-based ICC intervals.
An interval is withheld when fewer than 95% of bootstrap estimates are finite.
The interval confidence level is independent of the fixed 95% limits coverage.
Limits describe estimated differences; confidence intervals describe uncertainty
in an estimate. No multiplicity correction or clinical acceptance threshold is
applied. The calculation never claims interchangeability or clinical adequacy.

`sem_residual` names this estimator explicitly. It measures residual scatter and
does not include systematic bias or set an upper error bound. Preserving an
earlier manuscript's SEM requires checking its original definition.

Register values through the existing continuous-result controls. Agreement
selectors use `{"kind":"agreement","pair_id":"width","field":"bias"}`.
Fields include `bias`, `sd_difference`, `sem_residual`, `icc_agreement`,
`icc_consistency`, `loa_lower`, `loa_upper`, their `_ci` intervals,
`limits_of_agreement`, and the counts `total`, `complete_pairs`, `missing_pairs`,
`larger`, `smaller`, `equal`. Unestimable values cannot be registered.

Technical review, manuscript mappings and figure records use the existing
evidence bindings. Point/interval figures support ICC, SEM and bias intervals.
A bias point can also select `limits_id`; its limits appear as a separately
labelled dashed range. Limits cannot be supplied as a confidence interval.
These are aggregate agreement summaries, not difference-versus-mean scatter
diagnostics. Assumption assessment still requires inspection of the source pairs.
Measurement rows and unit IDs are excluded from calculation output and plots.

The existing calculation interpretation review remains mandatory before a
submission-stage pack. It checks assumptions, missingness, interpretation and
limitations against a manuscript passage. None of these operations grants author
approval or replaces an original analysis silently. Code changes invalidate
calculation receipts by design: preserve historical sealed packs and rerun a
calculation in a new analysis folder when preparing a revised manuscript.

## Quantitative statements

Use **Link quantitative statements to their evidence** in Results, or the existing
`claim` command. Three new explicit claim kinds are supported:

* `universal_direction`: bind a quoted all/every/each claim to `calculation_id`,
  `pair_id`, and `direction` (`larger`, `smaller`, `equal`). Contradictory pairs
  create blocking errors; missing pairs require review.
* `metric_label`: bind `result_id` to the metric named in the quotation
  (`icc_agreement`, `icc_consistency`, `sem_residual`, `bias`). The stored field
  and rounded value must match. Label swaps cannot be dismissed with a review.
* `cohort_count`: bind `flow_id`, `stage_id`, `count`, and literal `unit` to a
  quoted sentence or table cell. Both the source flow and the wording are checked.

Every claim also has `id`, `kind`, `quote`. Its quotation must occur exactly once
in the checked manuscript. Include figure legends in that manuscript, or check
a separate document explicitly. Numeric mappings for supplements continue to use
the existing per-document continuous mappings.

Selected unregistered wording generates review candidates: universal comparisons,
ICC metric statements, `interclass correlation`, `p = 0.00`, SEM accuracy claims
and clinical-acceptance claims. No replacement p-value or clinical threshold is
invented. Acknowledgements bind to wording and evidence; edits reopen them.
These checks cover explicit mappings and selected wording patterns. They cannot
prove that every scientific claim is supported or that its population was mapped
correctly.

## Validation and method references

Offline tests include exact synthetic ANOVA values, known systematic offsets,
constant and missing measurements, paired-order invariance, rejected unsafe
designs, stale sources, wrong counts and units, ICC label swaps, confused limits
and intervals, protocol freezing, private recovery and review-interface actions.
Negative cases run with the positive cases. All model/network calls remain blocked
in tests; the Windows interface harness permits local loopback only.

If GitHub does not start automatic checks, run **Offline validation** manually
against the review branch. The manual trigger runs the same five offline jobs
with the same permissions and settings. Required checks remain in place.
For fork suspensions or missing PR checks, follow the [CI recovery guide](ci-recovery.md).
The [offline validation image](offline-validation.md) provides the portable local checks.

Method sources, accessed 4 December 2026. Both predate this implementation by more
than 12 months and are methodological references, not validation of a manuscript:

* [Liljequist, Elfving and Skavberg Roaldsen (2019), sections 2 and 7](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0219854): single-measurement two-way ICC estimators and their definitions.
* [Bland and Altman (1986), author-hosted corrected text](https://www-users.york.ac.uk/~mb55/meas/ba.htm): signed bias, variation in differences, limits of agreement and their assumptions.

The bootstrap procedure is explicitly identified as this implementation's
exploratory interval method. It does not reproduce a historical paper's confidence
intervals unless that paper used the same declared method.
