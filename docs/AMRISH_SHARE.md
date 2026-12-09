# Minimal Amrish abstract package

From ep_qi on Armis2:

```bash
git pull
python3 scripts/package_amrish_share.py --replace
```

The same existing script creates/updates
`/home/kwheels/cied_complications/hrs_abstract_output/amrish_share`.
There is no second packager or alternate package version.

## Only required code and inputs

| Contents | Why |
| --- | --- |
| code/analysis/hrs_abstract_analysis.R | Main abstract analysis, including active obesity/lead summaries and tests; optional adjusted regression remains commented. |
| Four helpers: note_merge_helpers.R, abstract_helpers.R, predictor_helpers.R, access_figures.R | Actual dependencies of the main analysis. |
| MiHeart/manual workbooks, reviewed access CSV, PTX CSV | Baseline, adjudicated techniques and outcomes. |
| Reviewed procedure_eligibility.csv and lead_counts.csv | Final inclusion decisions and inserted/attempted lead count. |
| patients.csv, only mapped demographic source files, Comorbidities.csv | Demographics and ever-recorded documented obesity. |
| demographic_field_map.csv and frozen fluoroscopy_assumption_subset.csv | Preserve reviewed mappings and exact inference membership. These small configuration datasets are required inputs, not records awaiting review. |
| paths.R, run_analysis.R, install_dependencies.R and README.md | Portable path settings and execution instructions. |
| Hidden .package_manifest.json | Bookkeeping for verified copies and safe replacement. |

No raw procedure notes, Python parsers, unrelated R scripts, tests, synthetic
results, old output snapshots, QC/review lists or unused demographic tables are
included. This package contains identifiable inputs; keep it in an approved
research-data location. Packaging does not upload or execute an analysis.

The main script's default local study mode still supports QC through
`hrs.write_qc=TRUE`. The collaborator runner explicitly sets it FALSE and uses
the packaged reviewed demographic map without refreshing its selections.
Consequently the handoff generates aggregate abstract tables and figures only.
The default obesity and lead-count results include Pearson and two-sided Fisher
exact tests. Obesity is a documented 0/1 diagnosis flag, not continuous BMI.

## Amrish's machine

Use R 4.5.1 or a compatible newer version; no Armis2 login/module is required.
Move the complete folder without changing its structure. From the package:

```bash
Rscript install_dependencies.R  # only if required packages are missing/outdated
Rscript run_analysis.R
```

Windows RStudio example:

```r
source("C:/Research/amrish_share/run_analysis.R")
```

Use the actual folder location. Run the top-level runner rather than internal
scripts directly. No other path edit is needed for a complete moved package.
For data/results elsewhere, edit the existing `paths.R` list entries, for example
`data_dir="D:/CIED/input_data"` and `output_dir="D:/CIED/results"`. Use forward
slashes in R strings. Relative paths resolve against the package root, not the
working directory. NULL individual-file settings derive from data_dir. Original
input filenames/subfolders must be preserved unless their file settings are
explicitly overridden. Results go to rerun_results/ by default.

## Optional adjusted models

The main script contains two commented lines calling adjusted_access_models().
They are disabled and create no regression output in the current abstract run.
For later exploration, install logistf and uncomment those lines. Separate Firth
logistic models compare each access technique with non-use while adjusting for
documented obesity and numeric inserted/attempted lead count. Models report
complete-case N/PTX counts, adjusted odds ratios, profile-likelihood intervals
and p-values. They are exploratory, not cluster-adjusted and do not make the
small PTX event count unproblematic. Package documentation:
https://cran.r-project.org/web/packages/logistf/refman/logistf.html .

## Refreshing and cleanup

`--replace` recognizes packages produced by the previous full packager. It
removes their manifested raw notes, snapshots, QC and test files, then removes
empty former directories. It preserves managed paths.R settings and unrelated
collaborator files. It never removes source data. Previous generated rerun
outputs or manually added files were not part of the old manifest and are not
automatically deleted. If distributing a folder used for exploratory reruns,
keep those extra outputs outside the handoff.

Path overrides for building: --data-dir, --analysis-output-dir,
--demographic-dir and --comorbidities-file. Separate lead_counts.csv is required;
refresh it with scripts/extract_lead_counts.py before packaging if absent.
The packager freezes the existing inference subset or existing no-access subset
keys; it never derives broader membership from a new cohort. Copy hashes and
managed paths are stored internally. This is not proof that earlier saved
results corresponded to current inputs; reproduce results by running the code.

The packaged main R entry point is generated for the note-only cohort alone: separate venogram/fluoroscopy comparisons, technique combinations, one figure set, demographics, obesity and lead-count results. No complete-demographics sensitivity analyses or duplicate combined-imaging analyses run. The repository main Armis2 analysis remains unchanged. Existing rerun_results from earlier runs are preserved; use a clean output folder to avoid mistaking old files for new outputs.
