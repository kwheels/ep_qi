#!/usr/bin/env python3
"""Create a relocatable, identifiable HRS analysis handoff on Armis2.

Python 3.6+, standard library only. No uploads, de-identification, or analysis
execution. Inputs are copied unchanged, and every packaged file is checksummed.
See docs/AMRISH_SHARE.md for the contents and replacement behavior.
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

PACKAGE_NAME = "amrish_share"
FORMAT = "ep_qi_amrish_share_v1"


def safe_child(root, relative):
    """Reject absolute/traversing paths and symlinks resolving outside root."""
    relative = str(relative).replace("\\", "/")
    parts = relative.split("/")
    if relative.startswith("/") or ".." in parts or ":" in parts[0]:
        raise ValueError("Unsafe package-relative path: " + relative)
    path = (root / relative).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError:
        raise ValueError("Path escapes its intended folder: " + relative)
    return path


def digest(path):
    """Stream large narrative CSVs instead of loading them into memory."""
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def git_info(repo):
    def git(*args):
        try:
            return subprocess.check_output(["git", "-C", str(repo)] + list(args), stderr=subprocess.DEVNULL).decode().strip()
        except (OSError, subprocess.CalledProcessError):
            return "unavailable"
    return dict(commit=git("rev-parse", "HEAD"), working_tree_status=git("status", "--short"))


def plan_package(repo, data_dir, output_dir, demographic_dir, notes_file, comorbidities_file=None):
    """Explicit input allowlist; do not sweep the source data directory."""
    plan, missing, optional = {}, [], []

    def add(source, target, role, why, required=True):
        source = Path(source)
        if not source.is_file():
            (missing if required else optional).append(str(source))
            return
        target = str(target).replace("\\", "/")
        if target in plan and plan[target][0].resolve() != source.resolve():
            raise ValueError("Two sources map to package path " + target)
        plan[target] = (source, role, why)

    for name, why in [
        ("Micropuncture.xlsx", "Original MiHeart procedure/access baseline"),
        ("manual_procedure_review.xlsx", "Additional manually reviewed procedures"),
        ("access_technique_reviewed.csv", "Adjudicated note access flags; preserves manual corrections"),
        ("ptx_patients_clean.csv", "PTX events and dates for outcome assignment")]:
        add(data_dir / name, "data/" + name, "analysis_input", why)
    add(demographic_dir / "patients.csv", "data/demographic_extraction_output/patients.csv", "analysis_input",
        "MRN/PatientID mapping, patient demographics and collapsed history")
    field_map = output_dir / "demographic_field_map.csv"
    add(field_map, "snapshot/demographic_field_map.csv", "reviewed_configuration", "Reviewed demographic source/column selections")
    if field_map.is_file():
        with field_map.open(newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                relative = (row.get("source_file") or "").strip()
                if relative and relative.upper() not in {"NA", "NULL", "N/A"}:
                    source = safe_child(demographic_dir, relative)
                    add(source, "data/demographic_extraction_output/" + relative.replace("\\", "/"),
                        "analysis_input", "Source selected by demographic_field_map.csv")
    candidates_file = output_dir / "shareable/field_candidates.csv"
    if candidates_file.is_file():
        with candidates_file.open(newline="", encoding="utf-8-sig") as handle:
            for row in csv.DictReader(handle):
                relative = (row.get("source_file") or "").strip()
                if relative and relative.upper() not in {"NA", "NULL", "N/A"}:
                    add(safe_child(demographic_dir, relative), "data/demographic_extraction_output/" + relative.replace("\\", "/"),
                        "analysis_input", "Demographic candidate source; preserves field-discovery choices on rerun")
    paths = [demographic_dir / "long/Comorbidities.csv", demographic_dir / "Comorbidities.csv", data_dir / "Comorbidities.csv"]
    comorbidities_file = Path(comorbidities_file) if comorbidities_file else next((p for p in paths if p.is_file()), paths[0])
    add(comorbidities_file, "data/demographic_extraction_output/long/Comorbidities.csv", "analysis_input",
        "Encounter-level 0/1 obesity flags collapsed by MRN")
    add(notes_file, "data/procedure_notes.csv", "narrative_source",
        "Selected source notes for regenerating technique, eligibility and lead-count extraction")
    add(data_dir / "procedure_categories_v1/procedure_eligibility.csv", "data/procedure_categories_v1/procedure_eligibility.csv",
        "analysis_input", "Reviewed procedure inclusion/exclusion and category flags")
    for folder in ("procedure_inventory_v1", "procedure_categories_v1"):
        for source in sorted((data_dir / folder).glob("*.csv")):
            add(source, "data/" + folder + "/" + source.name, "extraction_audit", "Procedure/lead inventory, categories, conflicts and source-row references")
    if not (data_dir / "procedure_inventory_v1/lead_counts.csv").is_file():
        optional.append(str(data_dir / "procedure_inventory_v1/lead_counts.csv") + " (can regenerate from packaged notes)")
    add(output_dir / "private/final_procedure_dataset.csv", "snapshot/private/final_procedure_dataset.csv", "saved_analysis",
        "Current included procedure-level analysis dataset")
    for folder in ("private", "shareable"):
        root = output_dir / folder
        for source in sorted(root.rglob("*")) if root.is_dir() else []:
            if source.is_file() and source.suffix.lower() in {".csv", ".png", ".pdf", ".txt", ".json"}:
                add(source, "snapshot/" + folder + "/" + source.relative_to(root).as_posix(), "saved_analysis",
                    "Current results, cohort/PTX audits, figures or R session information")
    # Preserve the exact inference subset; never recreate it from a new cohort.
    frozen = output_dir / "private/fluoroscopy_assumption_subset.csv"
    fallback = output_dir / "private/noteonly_no_access_listed.csv"
    if frozen.is_file():
        add(frozen, "data/fluoroscopy_assumption_subset.csv", "reviewed_configuration", "Frozen membership for scoped fluoroscopy assumptions")
    for name in ("sheet_summary.csv", "qc_issues.csv", "summary.json"):
        add(demographic_dir / name, "data/demographic_extraction_output/" + name, "extraction_audit",
            "Demographic extraction classification/mapping QC", required=False)
    # Code/docs/tests only: never copy .git, .env, caches or unrelated workbooks.
    try:
        tracked = subprocess.check_output(["git", "-C", str(repo), "ls-files", "-z"], stderr=subprocess.DEVNULL).decode().split("\0")
        code_files = [repo / name for name in tracked if name]
    except (OSError, subprocess.CalledProcessError):
        # Exported code tree without Git: only direct files in the named code
        # folders, preventing a recursive sweep of runtime/test output folders.
        code_files = [p for folder in ("analysis", "scripts", "tests", "docs", "demographic_extraction")
                      for p in (repo / folder).glob("*")] + list(repo.glob("*.py"))
    for folder, extensions in [("analysis", {".R"}), ("scripts", {".py"}), ("tests", {".R", ".py"}),
                               ("docs", {".md"}), ("demographic_extraction", {".py", ".md", ".txt"})]:
        for source in sorted(code_files):
            if source.relative_to(repo).parts[0] == folder and source.is_file() and not source.is_symlink() and source.suffix in extensions:
                add(source, "code/" + source.relative_to(repo).as_posix(), "code_or_documentation", "Versioned analysis, extraction, documentation or synthetic checks")
    for source in sorted(code_files):
        if len(source.relative_to(repo).parts) == 1 and source.suffix == ".py" and source.is_file() and not source.is_symlink():
            add(source, "code/" + source.name, "code_or_documentation", "Existing compatibility entry point used by scripts/tests")
    for name in ("README.md", "CHANGELOG.md", "AGENTS.md", "requirements.txt"):
        add(repo / name, "code/" + name, "code_or_documentation", "Project instructions, history and dependencies")
    for name in ("hrs_abstract_analysis.R", "note_merge_helpers.R", "abstract_helpers.R", "predictor_helpers.R", "access_figures.R"):
        add(repo / "analysis" / name, "code/analysis/" + name, "code_or_documentation", "Required main R analysis/helper")
    if missing:
        raise FileNotFoundError("Required files missing; package not created:\n" + "\n".join(missing))
    return plan, optional, frozen, fallback


RUNNER = '''# Relocatable handoff runner. R 4.5.1; run: Rscript run_analysis.R
# Existing snapshot/ and data/ are preserved; new results go to rerun_results/.
cli <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE))
sourced <- as.character(unlist(lapply(sys.frames(), function(frame) frame$ofile), use.names = FALSE))
locations <- c(getOption("amrish.bundle_dir", character()), dirname(rev(sourced)), dirname(cli), ".")
locations <- locations[vapply(locations, function(p) file.exists(file.path(p, "PACKAGE_INFO.json")), logical(1))]
if (!length(locations)) stop("Source run_analysis.R by full path or set options(amrish.bundle_dir='/path/to/amrish_share').")
bundle <- normalizePath(locations[1], mustWork = TRUE)
needed <- c("dplyr", "tidyr", "stringr", "lubridate", "readr", "readxl", "janitor", "ggplot2")
missing <- needed[!vapply(needed, requireNamespace, logical(1), quietly = TRUE)]
if (length(missing)) stop("Install missing R packages: ", paste(missing, collapse=", "), ". See install_dependencies.R.")
result_dir <- file.path(bundle, "rerun_results")
dir.create(result_dir, recursive = TRUE, showWarnings = FALSE)
# Use this package's reviewed map on every run, not a stale prior rerun map.
map <- file.path(result_dir, "demographic_field_map.csv")
if (!file.copy(file.path(bundle, "snapshot/demographic_field_map.csv"), map, overwrite=TRUE)) stop("Cannot seed demographic map.")
options(hrs.analysis_dir = file.path(bundle, "code/analysis"),
  hrs.data_dir = file.path(bundle, "data"), hrs.output_dir = result_dir,
  hrs.demographic_dir = file.path(bundle, "data/demographic_extraction_output"),
  hrs.eligibility_file = file.path(bundle, "data/procedure_categories_v1/procedure_eligibility.csv"),
  hrs.comorbidities_file = file.path(bundle, "data/demographic_extraction_output/long/Comorbidities.csv"),
  hrs.lead_count_file = file.path(bundle, "data/procedure_inventory_v1/lead_counts.csv"),
  hrs.fluoroscopy_assumption_subset = file.path(bundle, "data/fluoroscopy_assumption_subset.csv"),
  hrs.unconfirmed_revision_policy = "access_flag", hrs.dob_encoding = "auto", hrs.make_figures = TRUE)
source(file.path(bundle, "code/analysis/hrs_abstract_analysis.R"))
'''

VERIFIER = '''#!/usr/bin/env python3
"""Verify packaged bytes against manifest.csv (Python 3.6+, no packages)."""
import csv
import hashlib
from pathlib import Path
root = Path(__file__).resolve().parent
failures = []
with (root / "manifest.csv").open(newline="", encoding="utf-8") as handle:
    for row in csv.DictReader(handle):
        path = (root / row["path"]).resolve()
        try:
            path.relative_to(root)
            sha = hashlib.sha256()
            with path.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    sha.update(block)
            if path.stat().st_size != int(row["bytes"]) or sha.hexdigest() != row["sha256"]:
                failures.append(row["path"])
        except (OSError, ValueError):
            failures.append(row["path"])
if failures:
    raise SystemExit("Missing/changed package files: " + ", ".join(failures))
print("All manifested package files verified.")
'''


def build_package(repo, data_dir, output_dir, demographic_dir=None, notes_file=None, comorbidities_file=None, replace=False):
    repo, data_dir, output_dir = (Path(p).resolve() for p in (repo, data_dir, output_dir))
    demographic_dir = Path(demographic_dir).resolve() if demographic_dir else data_dir / "demographic_extraction_output"
    notes_file = Path(notes_file).resolve() if notes_file else data_dir / "device_procedure_note_reconstruction/device_procedure_note_reconstruction/04_best_device_procedure_note_per_index_procedure.csv"
    destination = output_dir / PACKAGE_NAME
    if destination.is_symlink():
        raise ValueError("Package destination must not be a symlink.")
    plan, optional, frozen, fallback = plan_package(repo, data_dir, output_dir, demographic_dir, notes_file, comorbidities_file)
    old_paths = set()
    if destination.exists() and any(destination.iterdir()):
        if not replace:
            raise FileExistsError("amrish_share exists. Use --replace to refresh managed files; unrelated files are preserved.")
        marker = destination / "PACKAGE_INFO.json"
        if not marker.is_file() or json.loads(marker.read_text(encoding="utf-8")).get("format") != FORMAT:
            raise ValueError("Refusing to replace a folder not created by this packager.")
        with (destination / "manifest.csv").open(newline="", encoding="utf-8") as handle:
            old_paths = {row["path"] for row in csv.DictReader(handle)}
        old_paths.update({"manifest.csv", "PACKAGE_INFO.json"})
        for relative in old_paths:
            safe_child(destination, relative)
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".amrish_build_", dir=str(output_dir)) as temporary:
        stage = Path(temporary).resolve()
        stage.relative_to(output_dir)  # Controlled cleanup stays in named output root.
        manifest = []

        def record(relative, role, why, source="generated"):
            target = safe_child(stage, relative)
            manifest.append(dict(path=relative, role=role, why_included=why, bytes=target.stat().st_size,
                                 sha256=digest(target), source_path=str(source)))

        for relative, (source, role, why) in sorted(plan.items()):
            target = safe_child(stage, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            before = digest(source)
            shutil.copy2(str(source), str(target))
            if digest(target) != before:
                raise RuntimeError("Source changed or copy verification failed: " + str(source))
            record(relative, role, why, source)
        if not frozen.is_file():
            target = stage / "data/fluoroscopy_assumption_subset.csv"
            with target.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=["mrn", "procedure_date"])
                writer.writeheader()
                if fallback.is_file():
                    with fallback.open(newline="", encoding="utf-8-sig") as source:
                        reader = csv.DictReader(source)
                        if not {"mrn", "procedure_date"} <= set(reader.fieldnames or []):
                            raise ValueError("No-access QC fallback is missing MRN/date keys.")
                        for row in reader:
                            writer.writerow({key: row[key] for key in ("mrn", "procedure_date")})
            record("data/fluoroscopy_assumption_subset.csv", "reviewed_configuration",
                   "Freeze existing no-access QC membership, or empty set when no prior subset exists", fallback if fallback.is_file() else "generated empty subset")
        generated = {
            "run_analysis.R": RUNNER,
            "verify_package.py": VERIFIER,
            "run_analysis.sh": '#!/usr/bin/env bash\n# Run from any directory; original data/snapshot stay unchanged.\nset -euo pipefail\npackage_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"\nexec Rscript "$package_dir/run_analysis.R"\n',
            "install_dependencies.R": '# Optional one-time dependency installation; no dataset reads.\npackages <- c("dplyr", "tidyr", "stringr", "lubridate", "readr", "readxl", "janitor", "ggplot2")\nmissing <- packages[!vapply(packages, requireNamespace, logical(1), quietly=TRUE)]\nif (length(missing)) install.packages(missing, repos="https://cloud.r-project.org")\n',
            "README.md": package_readme(optional),
        }
        for relative, text in generated.items():
            (stage / relative).write_text(text, encoding="utf-8")
            record(relative, "handoff_instructions", "Portable execution and documented package contents")
        info = dict(format=FORMAT, created_utc=datetime.now(timezone.utc).isoformat(), identifiable_data=True,
                    source_repository=str(repo), git=git_info(repo), source_data_dir=str(data_dir),
                    source_output_dir=str(output_dir), optional_missing=optional, packaged_file_count=len(manifest),
                    note="File hashes describe this snapshot, not proof the saved outputs were generated from these exact inputs. Review recorded session/definitions and rerun to verify.")
        (stage / "PACKAGE_INFO.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
        with (stage / "manifest.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["path", "role", "why_included", "bytes", "sha256", "source_path"])
            writer.writeheader()
            writer.writerows(manifest)
        new_paths = {r["path"] for r in manifest} | {"manifest.csv", "PACKAGE_INFO.json"}
        # Fail before publishing if a new managed path would clobber a user's file.
        for relative in new_paths:
            target = safe_child(destination, relative)
            if target.exists() and relative not in old_paths:
                raise FileExistsError("Unmanaged file would be overwritten: " + str(target))
        destination.mkdir(parents=True, exist_ok=True)
        for relative in sorted(new_paths - {"PACKAGE_INFO.json", "manifest.csv"}) + ["manifest.csv", "PACKAGE_INFO.json"]:
            target = safe_child(destination, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(str(stage / relative), str(target))
        for relative in old_paths - new_paths:
            target = safe_child(destination, relative)
            if target.is_file():
                target.unlink()  # Only previously manifested files, never recursive deletion.
    print("Package ready: {} ({} files plus manifest/metadata)".format(destination, len(manifest)))
    print("Contains identifiable research data; nothing was uploaded or sent.")
    return destination


def package_readme(optional):
    return '''# Amrish HRS analysis handoff

This is an identifiable research package: MRNs, dates, DOBs and clinical notes
may be present. Keep it on Armis2 or an institutionally approved research-data
location. Packaging does not upload, email, encrypt or de-identify anything.

## Contents and purpose
- code/: R analyses/helpers, Python parsers/extractors, project docs and synthetic
  tests. The current main entry point is code/analysis/hrs_abstract_analysis.R.
- data/: original MiHeart and manual-review workbooks; reviewed access CSV;
  PTX events; reviewed eligibility and inventories; extracted demographics and
  mapped source tables; Comorbidities.csv; selected source notes; frozen
  fluoroscopy-assumption membership. These preserve inputs/adjudications.
- snapshot/: the current saved analysis datasets, aggregate tables, figures,
  exclusion/PTX/obesity/lead QC, demographic field map and recorded R session.
  These are reference results and are not overwritten by the supplied runner.
- manifest.csv: per-file reason, original path, bytes and SHA-256 hash.
- PACKAGE_INFO.json: creation time, source locations and Git commit/dirty state.
- run_analysis.R / run_analysis.sh: relocate paths and write rerun_results/.
- install_dependencies.R: optional missing-package installation from CRAN.
- verify_package.py: streamed verification of all manifested files.

## Run
Use R 4.5.1 on Armis2. Required: dplyr >=1.1, ggplot2 >=3.4, tidyr, stringr,
lubridate, readr, readxl and janitor. From this folder:
```
module load R/4.5.1
python3 verify_package.py
# Only if packages are missing:
Rscript install_dependencies.R
bash run_analysis.sh
```
In RStudio source run_analysis.R by its full path. All input paths are relative
to this package; no original user home path is needed. New outputs are written
to rerun_results/, with the reviewed demographic map seeded from snapshot/.
The frozen inference subset is reused, never expanded from a new cohort.

Raw-note regeneration (Python 3.6+, standard library) is optional:
```
python3 code/scripts/extract_lead_counts.py data/procedure_notes.csv --output data/procedure_inventory_v1/lead_counts.csv
```
This replaces named count outputs. Preserve manual count corrections first.
The full demographic XLSX extractor additionally needs openpyxl and optionally
msoffcrypto-tool; those requirements are in code/demographic_extraction/.
The encrypted demographics workbook/password are not needed for this rerun and
are not automatically included. Unused medication/encounter tables, patient
folders, Git history, credentials and unrelated data files are not swept in.

## Interpretation/reproducibility
The primary abstract cohort requires eligible procedures with matched notes.
Access is combined across reviewed notes/database sources. Venogram takes
priority over exclusive fluoroscopy. Scoped fluoroscopy assumptions remain
separate from documentation. Tunneled-only procedures are excluded and audited.
Obesity is any recorded encounter flag=1, not necessarily pre-procedure. New
lead_count includes attempted insertions and excludes removed/existing leads.
See code/docs/HRS_ABSTRACT_ANALYSIS.md for full definitions and limitations.

This is a copy of files currently present, not a fresh analysis run or a claim
that saved results match the current code/inputs. Inspect snapshot session info
and rerun to establish that. Manifest hashes detect later file changes.

## Optional items absent at packaging
''' + ("\n".join("- " + name for name in optional) if optional else "None") + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("/home/kwheels/cied_complications"))
    parser.add_argument("--analysis-output-dir", type=Path, help="Defaults to DATA_DIR/hrs_abstract_output; amrish_share is created inside.")
    parser.add_argument("--demographic-dir", type=Path)
    parser.add_argument("--notes-file", type=Path)
    parser.add_argument("--comorbidities-file", type=Path)
    parser.add_argument("--replace", action="store_true", help="Replace only previously managed package files; preserve unrelated files.")
    args = parser.parse_args()
    build_package(Path(__file__).resolve().parents[1], args.data_dir,
                  args.analysis_output_dir or args.data_dir / "hrs_abstract_output",
                  args.demographic_dir, args.notes_file, args.comorbidities_file, args.replace)


if __name__ == "__main__":
    main()
