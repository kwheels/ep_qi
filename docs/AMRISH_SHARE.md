# Amrish HRS handoff package

Run from the `ep_qi` checkout on Armis2:

```bash
git pull
python3 scripts/package_amrish_share.py
```

Default destination:

```text
/home/kwheels/cied_complications/hrs_abstract_output/amrish_share/
```

This copies the current files; it does not run the analysis, upload anything,
send a message, encrypt data, or de-identify the package. The package contains
MRNs, dates, DOBs and procedure narratives. Retain it on Armis2 or an approved
institutional research-data location. Do not commit the generated folder.

## Included files and why

| Package location | Source / purpose |
| --- | --- |
| `code/analysis/` | Current main abstract analysis, helpers, obesity/lead and combination runners, plots and other existing R analyses. |
| `code/scripts/`, root Python wrappers | Parsers, procedure categorization, reconciliation, lead-count extraction and packaging tools; preserve existing imports/entry points. |
| `code/demographic_extraction/` | Demographic extractor, encryption dependency list and instructions. |
| `code/tests/`, `code/docs/`, project README/changelog/requirements | Synthetic checks, definitions, usage and dependencies for review. Only tracked code files are selected from a Git checkout, using their current working-tree content. |
| `data/Micropuncture.xlsx` | Original MiHeart procedure/access baseline, retaining source-row references. |
| `data/manual_procedure_review.xlsx` | Additional reviewed procedures merged into the baseline. |
| `data/access_technique_reviewed.csv` | Adjudicated note-based technique flags; do not replace these with a fresh automatic extract. |
| `data/ptx_patients_clean.csv` | Reviewed PTX events/dates used for procedure assignment. |
| `data/procedure_categories_v1/*.csv` | Reviewed eligibility, component categories, excluded procedures and classification audits. |
| `data/procedure_inventory_v1/*.csv` | Source procedure inventories, insertion/attempted-lead counts, conflicts and count-review lists. Available files are copied; separate lead counts can be regenerated from notes. |
| `data/procedure_notes.csv` | The selected source-note reconstruction CSV, renamed within the package; supports regenerating parser/count/category results. Entire patient-folder trees are not copied. |
| `data/demographic_extraction_output/patients.csv` | MRN/PatientID linkage, patient-level demographic fields and collapsed medical history. |
| Demographic files selected by the reviewed field map or current field-candidates table | Preserve demographic values and candidate discovery without indiscriminately including unrelated medication/encounter tables. Source-relative paths are preserved. |
| `data/demographic_extraction_output/long/Comorbidities.csv` | Encounter-level obesity 0/1 values; any recorded 1 establishes documented obesity. |
| Available demographic `sheet_summary.csv`, `qc_issues.csv`, `summary.json` | Extraction classifications and mapping QC. Missing optional files are listed in metadata. |
| `data/fluoroscopy_assumption_subset.csv` | Exact frozen MRN/date inference membership. If no frozen file exists, it is derived only from the existing no-access QC file; if neither exists, an empty subset is explicitly created. |
| `snapshot/demographic_field_map.csv` | Reviewed demographic source/column selections. |
| `snapshot/private/` | Current saved patient/procedure datasets, PTX assignment, eligibility/exclusion and obesity/lead QC, plus other generated private result CSVs. |
| `snapshot/shareable/` | Current aggregate tables, figures, definitions, schemas and R session information. The overall package remains identifiable even though this subfolder contains aggregate outputs. |
| `manifest.csv` | Each file's purpose, source path, size and SHA-256 hash. Manifest and package metadata are bookkeeping and are not self-hashed. |
| `PACKAGE_INFO.json` | Package format, UTC creation time, Git commit/dirty state, source roots and optional omissions. |
| `README.md`, runners and dependency installer | Collaborator-facing instructions and relocation-safe execution. |
| `verify_package.py` | Check file sizes and hashes before rerunning or after transfer. |
| `paths.R` | Single editable collaborator path configuration; defaults are package-relative. |

The original encrypted demographics workbook/password, `.git`, `.env`, caches,
unrelated files and unused long demographic tables are not automatically included.
The extracted demographic sources are sufficient for the current R analysis.

## Re-run after moving the package

```bash
cd /approved/path/amrish_share
python3 verify_package.py
# Only if needed:
Rscript install_dependencies.R
Rscript run_analysis.R
```

No Armis2 account, original home paths or module system are required. Install R
4.5.1 or a compatible newer version on the destination system. On a cluster,
load its own R module if necessary; `module load R/4.5.1` is only an Armis2
example, not a required command for another machine. Linux/macOS users can also
use `bash run_analysis.sh`; Windows users can run Rscript or use RStudio.

For example, after placing the folder at `C:/Research/amrish_share`:

```r
source("C:/Research/amrish_share/install_dependencies.R") # only if needed
source("C:/Research/amrish_share/run_analysis.R")
```

Replace the example folder with Amrish's actual location. RStudio's current
working directory does not matter when sourcing by full path. Run the top-level
runner rather than an internal analysis script directly: the runner supplies
the portable `hrs.*` options that override the original Armis2 defaults.

The wrapper sets
all data/helper paths relative to its own location and refreshes the reviewed
demographic map from `snapshot/` on each run. New results go to `rerun_results/`;
the original `data/` and `snapshot/` remain unchanged. Default settings are the
current `access_flag` revision policy, automatic DOB encoding and figure export.
The runner reuses the frozen assumption subset. Dependencies are R 4.5.1,
dplyr >=1.1, ggplot2 >=3.4, tidyr, stringr, lubridate, readr, readxl and janitor.
Optional raw-note tools use Python 3.6+; demographic XLSX extraction also needs
the Python packages documented under `code/demographic_extraction/`.

## Amrish's input and output paths

**If moving the complete package:** no configuration edits are needed. Keep
`code/`, `data/`, `snapshot/`, `paths.R` and the runner together.

**If storing inputs or results elsewhere:** edit only `paths.R`. For example,
change these entries in its `amrish_paths` list on Windows:

```r
data_dir = "D:/CIED/input_data",
output_dir = "D:/CIED/amrish_results",
```

Or on Linux/macOS:

```r
data_dir = "/project/cied/input_data",
output_dir = "/project/cied/amrish_results",
```

Use forward slashes in Windows R strings. Relative paths are relative to the
package root; absolute paths refer to the stated external location. Preserve
the input filenames and subfolder structure. `NULL` entries automatically
derive demographic, eligibility, comorbidity, lead-count and frozen-subset paths
from `data_dir`. Individual file overrides are available if those inputs are
stored separately. `analysis_dir` and `snapshot_dir` normally remain unchanged.

The runner prints the resolved code/input/output paths and lists any missing
files with an instruction to correct `paths.R`. It refuses an output directory
inside `snapshot/`. Source data and reference results are not intentionally
overwritten. The verifier checks the bundled data/code; it does not validate a
different external data source configured by Amrish. Intentional `paths.R`
changes are reported separately without failing all data/code verification.

## Path overrides

```bash
python3 scripts/package_amrish_share.py --data-dir /path/to/cied_complications --analysis-output-dir /path/to/hrs_abstract_output --notes-file /path/to/selected_notes.csv
```

`--demographic-dir` and `--comorbidities-file` override those sources. The package
name remains `amrish_share` within the supplied analysis-output directory. The
default note path is the previously used nested reconstruction folder under
`device_procedure_note_reconstruction/`. Missing required inputs stop packaging
before the destination is created. Optional omissions are explicit in metadata.

## Replacing a package

```bash
python3 scripts/package_amrish_share.py --replace
```

Without `--replace`, an existing nonempty folder is refused. Replacement requires
a package marker from this tool. Only previously manifested files are replaced
or removed; unrelated collaborator notes and `rerun_results/` are preserved.
An unmanaged file conflicting with a new package path stops the operation.
An existing managed `paths.R` is retained, preserving collaborator settings.
No original source file is modified. Completed copies are verified in a temporary
build folder before publication; no recursive delete of an existing handoff is
performed. A final publication can still be interrupted by filesystem failures;
check the manifest/hashes before using a transfer.

## Reproducibility limits

The snapshot reflects files present at packaging time. Packaging does not prove
the saved results were generated from the current inputs or commit. The Git
dirty state and original R session are included, and hashes document the copied
bytes. Re-run the analysis and compare counts/tables to establish consistency.
Future changes to source files do not alter the packaged copies.

Synthetic checks exercise hash verification, selection/exclusions, required
inputs, path traversal, replacement/preservation and a complete relocated R
analysis. They are software checks, not validation of clinical classifications.
