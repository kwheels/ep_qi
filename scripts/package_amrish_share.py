#!/usr/bin/env python3
"""Package only the code and finalized inputs needed for the HRS abstract.

Python 3.6+, standard library. Replaces this tool's previous managed files on
--replace, so old snapshots/QC/tests disappear without touching source data.
The generated paths.R and run_analysis.R are portable across machines.
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

FORMAT = "ep_qi_amrish_share_minimal_v1"
LEGACY_FORMAT = "ep_qi_amrish_share_v1"
MARKER = ".package_manifest.json"
CODE = ("hrs_abstract_analysis.R", "note_merge_helpers.R", "abstract_helpers.R", "predictor_helpers.R", "access_figures.R")


def safe_child(root, relative):
    """Allow only children of root, including when resolving existing symlinks."""
    relative = str(relative).replace("\\", "/")
    parts = relative.split("/")
    if relative.startswith("/") or ".." in parts or ":" in parts[0]:
        raise ValueError("Unsafe relative path: " + relative)
    path = (root / relative).resolve()
    path.relative_to(root.resolve())
    return path


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def plan_package(repo, data_dir, output_dir, demographic_dir, comorbidities_file):
    """Exact dependency list: no directory sweeps or pre-existing results."""
    plan = {}
    def add(source, relative):
        source = Path(source)
        if not source.is_file():
            raise FileNotFoundError("Required abstract input/code is missing: " + str(source))
        plan[relative] = source
    for name in ("Micropuncture.xlsx", "manual_procedure_review.xlsx", "access_technique_reviewed.csv", "ptx_patients_clean.csv"):
        add(data_dir / name, "data/" + name)
    add(data_dir / "procedure_categories_v1/procedure_eligibility.csv", "data/procedure_categories_v1/procedure_eligibility.csv")
    add(data_dir / "procedure_inventory_v1/lead_counts.csv", "data/procedure_inventory_v1/lead_counts.csv")
    add(demographic_dir / "patients.csv", "data/demographic_extraction_output/patients.csv")
    field_map = output_dir / "demographic_field_map.csv"
    add(field_map, "data/demographic_field_map.csv")
    with field_map.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            relative = (row.get("source_file") or "").strip()
            if relative and relative.upper() not in {"NA", "NULL", "N/A"}:
                add(safe_child(demographic_dir, relative), "data/demographic_extraction_output/" + relative.replace("\\", "/"))
    candidates = [demographic_dir / "long/Comorbidities.csv", demographic_dir / "Comorbidities.csv", data_dir / "Comorbidities.csv"]
    comorbidities_file = Path(comorbidities_file) if comorbidities_file else next((p for p in candidates if p.is_file()), candidates[0])
    add(comorbidities_file, "data/demographic_extraction_output/long/Comorbidities.csv")
    for name in CODE:
        add(repo / "analysis" / name, "code/analysis/" + name)
    frozen = output_dir / "private/fluoroscopy_assumption_subset.csv"
    fallback = output_dir / "private/noteonly_no_access_listed.csv"
    if frozen.is_file():
        add(frozen, "data/fluoroscopy_assumption_subset.csv")
    return plan, frozen, fallback


PATHS = r'''# EDIT THIS FILE if your input/output folders differ from the package layout.
# Leave defaults unchanged when you move the complete amrish_share folder.
# Relative paths are relative to amrish_share, never RStudio's working folder.
# Absolute examples: "C:/Research/amrish_data" (Windows), "/project/data" (Linux).
# Use forward slashes in R strings. NULL derives a path from data_dir below.
amrish_paths <- list(
  data_dir = "data",                       # Folder with the two XLSX and reviewed CSV inputs
  output_dir = "rerun_results",            # New results; may be an absolute writable folder
  analysis_dir = "code/analysis",          # Packaged R scripts/helpers
  demographic_map_file = NULL,             # DATA_DIR/demographic_field_map.csv
  demographic_dir = NULL,                  # DATA_DIR/demographic_extraction_output
  eligibility_file = NULL,                 # DATA_DIR/procedure_categories_v1/procedure_eligibility.csv
  comorbidities_file = NULL,                # DEMOGRAPHIC_DIR/long/Comorbidities.csv
  lead_count_file = NULL,                   # DATA_DIR/procedure_inventory_v1/lead_counts.csv
  fluoroscopy_subset_file = NULL            # DATA_DIR/fluoroscopy_assumption_subset.csv
)
'''

RUNNER = r'''# Portable R/RStudio runner. R 4.5.1+; no Armis2 module commands required.
# Run: Rscript run_analysis.R, or source this file by its full path in RStudio.
# Edit paths.R for custom folders; otherwise move the entire package unchanged.
# Inputs are preserved; only abstract tables and figures are produced.
cli <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE))
sourced <- as.character(unlist(lapply(sys.frames(), function(frame) frame$ofile), use.names = FALSE))
locations <- c(getOption("amrish.bundle_dir", character()), Sys.getenv("AMRISH_SHARE_DIR", unset=""), dirname(rev(sourced)), dirname(cli), ".")
locations <- locations[!is.na(locations) & nzchar(locations)]
locations <- locations[vapply(locations, function(p) file.exists(file.path(p, ".package_manifest.json")), logical(1))]
if (!length(locations)) stop("Source run_analysis.R by full path or set options(amrish.bundle_dir='/path/to/amrish_share').")
bundle <- normalizePath(locations[1], mustWork = TRUE)
config <- new.env(parent = baseenv())
source(file.path(bundle, "paths.R"), local = config)
paths <- config$amrish_paths
allowed <- c("data_dir", "output_dir", "analysis_dir", "snapshot_dir", "demographic_map_file", "demographic_dir", "eligibility_file", "comorbidities_file", "lead_count_file", "fluoroscopy_subset_file")
if (!is.list(paths) || any(!names(paths) %in% allowed)) stop("Invalid paths.R settings; see its documented amrish_paths list.")
resolve <- function(value, fallback) {
  if (is.null(value)) return(fallback)
  if (!is.character(value) || length(value) != 1L || is.na(value) || !nzchar(value)) stop("Each configured path must be a single string or NULL.")
  value <- path.expand(chartr(intToUtf8(92), "/", value))
  if (grepl("^(/|[A-Za-z]:/)", value)) value else file.path(bundle, value)
}
data_dir <- resolve(paths$data_dir, file.path(bundle, "data"))
result_dir <- resolve(paths$output_dir, file.path(bundle, "rerun_results"))
analysis_dir <- resolve(paths$analysis_dir, file.path(bundle, "code/analysis"))
map_file <- resolve(paths$demographic_map_file, file.path(data_dir, "demographic_field_map.csv"))
demographic_dir <- resolve(paths$demographic_dir, file.path(data_dir, "demographic_extraction_output"))
eligibility_file <- resolve(paths$eligibility_file, file.path(data_dir, "procedure_categories_v1/procedure_eligibility.csv"))
comorbidities_file <- resolve(paths$comorbidities_file, file.path(demographic_dir, "long/Comorbidities.csv"))
lead_count_file <- resolve(paths$lead_count_file, file.path(data_dir, "procedure_inventory_v1/lead_counts.csv"))
subset_file <- resolve(paths$fluoroscopy_subset_file, file.path(data_dir, "fluoroscopy_assumption_subset.csv"))
required <- c(file.path(data_dir, c("Micropuncture.xlsx", "manual_procedure_review.xlsx", "access_technique_reviewed.csv", "ptx_patients_clean.csv")),
  file.path(demographic_dir, "patients.csv"), eligibility_file, comorbidities_file, subset_file,
  map_file, file.path(analysis_dir, "hrs_abstract_analysis.R"))
if (any(!file.exists(required))) stop("Configured files are missing. Edit paths.R:\n", paste(required[!file.exists(required)], collapse="\n"))
needed <- c("dplyr", "tidyr", "stringr", "lubridate", "readr", "readxl", "janitor", "ggplot2")
missing <- needed[!vapply(needed, requireNamespace, logical(1), quietly = TRUE)]
if (length(missing)) stop("Install missing R packages: ", paste(missing, collapse=", "), ". See install_dependencies.R.")
if (packageVersion("dplyr") < "1.1.0" || packageVersion("ggplot2") < "3.4.0") stop("Update dplyr to >=1.1 and ggplot2 to >=3.4.")
dir.create(result_dir, recursive = TRUE, showWarnings = FALSE)
message("Analysis code: ", analysis_dir, "\nInput data: ", data_dir, "\nNew results: ", result_dir)
options(hrs.analysis_dir = analysis_dir, hrs.data_dir = data_dir, hrs.output_dir = result_dir,
  hrs.demographic_dir = demographic_dir, hrs.eligibility_file = eligibility_file,
  hrs.demographic_map_file = map_file, hrs.use_reviewed_map = TRUE, hrs.write_qc = FALSE,
  hrs.comorbidities_file = comorbidities_file, hrs.lead_count_file = lead_count_file,
  hrs.fluoroscopy_assumption_subset = subset_file,
  hrs.unconfirmed_revision_policy = "access_flag", hrs.dob_encoding = "auto", hrs.make_figures = TRUE)
source(file.path(analysis_dir, "hrs_abstract_analysis.R"))
'''

README = r'''# Amrish: reproduce the HRS abstract

This folder contains only the required R analysis scripts, finalized input
files, and run instructions. It contains identifiable research data; use an
approved research-data location. Nothing is uploaded automatically.

## Run on any machine
Use R 4.5.1 or a compatible newer version. No Armis2 paths/modules are required.
Keep code/, data/, paths.R and run_analysis.R together. From this folder:

    Rscript install_dependencies.R   # only if needed
    Rscript run_analysis.R

Windows RStudio example (replace with your actual location):

    source("C:/Research/amrish_share/run_analysis.R")

Moving the complete folder needs no path edits. To store inputs/results
elsewhere, edit only paths.R; relative paths are relative to this folder.
For example, change the list entries data_dir="D:/CIED/input_data" and
output_dir="D:/CIED/results". Use forward slashes in Windows R strings.
Preserve input filenames/subfolders; NULL file settings derive from data_dir.

## Included
- code/analysis/: main script and its four required helper files only.
- data/: MiHeart/manual workbooks, reviewed note access, PTX events, finalized
  eligibility and lead counts, patient demographics, mapped source tables,
  encounter-level Obesity flags, reviewed demographic map and frozen inference
  subset. These are the inputs actually read by the analysis.
- paths.R/run_analysis.R/install_dependencies.R: portable configuration/entry.
- .package_manifest.json: internal bookkeeping for safe package replacement.

No raw notes, parser code, previous results, QC/review lists, tests or synthetic
results are included. Running writes abstract tables/figures into rerun_results/;
QC generation is disabled. Reviewed inputs are read unchanged.

## Analysis definitions
The abstract includes qualifying procedures with matched notes. Obesity is any
recorded encounter Obesity=1; missing usable values remain unknown. lead_count
includes inserted and attempted permanent transvenous leads, not removed or
previously present leads. Scoped inferred fluoroscopy remains separately flagged.

The main script actively produces obesity/lead summaries and separate PTX tests.
Its optional adjusted-regression section is commented out and produces nothing
by default. To explore later, install logistf and uncomment the two indicated
lines. Those exploratory Firth models adjust each access technique separately
for documented obesity and numeric inserted/attempted lead count. Continuous
BMI is not used. Read the main script comments before enabling these models.
'''

INSTALL = r'''# Required packages for abstract reproduction; optional logistf is not needed.
packages <- c("dplyr", "tidyr", "stringr", "lubridate", "readr", "readxl", "janitor", "ggplot2")
missing <- packages[!vapply(packages, requireNamespace, logical(1), quietly=TRUE)]
minimum <- c(dplyr="1.1.0", ggplot2="3.4.0")
outdated <- names(minimum)[vapply(names(minimum), function(p) requireNamespace(p, quietly=TRUE) && packageVersion(p) < package_version(minimum[[p]]), logical(1))]
if (length(unique(c(missing,outdated)))) install.packages(unique(c(missing,outdated)), repos="https://cloud.r-project.org")
# Only for the disabled exploratory models: install.packages("logistf")
'''


def old_managed_paths(destination):
    """Recognize both the old full package and this minimal format for cleanup."""
    marker = destination / MARKER
    if marker.is_file():
        info = json.loads(marker.read_text(encoding="utf-8"))
        if info.get("format") != FORMAT:
            raise ValueError("Unrecognized package format.")
        return {row["path"] for row in info["files"]} | {MARKER}
    legacy = destination / "PACKAGE_INFO.json"
    if legacy.is_file() and json.loads(legacy.read_text(encoding="utf-8")).get("format") == LEGACY_FORMAT:
        with (destination / "manifest.csv").open(newline="", encoding="utf-8") as handle:
            return {row["path"] for row in csv.DictReader(handle)} | {"manifest.csv", "PACKAGE_INFO.json"}
    raise ValueError("Refusing to replace a folder not created by this packager.")


def build_package(repo, data_dir, output_dir, demographic_dir=None, comorbidities_file=None, replace=False):
    repo, data_dir, output_dir = (Path(p).resolve() for p in (repo, data_dir, output_dir))
    demographic_dir = Path(demographic_dir).resolve() if demographic_dir else data_dir / "demographic_extraction_output"
    destination = output_dir / "amrish_share"
    if destination.is_symlink():
        raise ValueError("Package destination must not be a symlink.")
    plan, frozen, fallback = plan_package(repo, data_dir, output_dir, demographic_dir, comorbidities_file)
    old_paths = set()
    if destination.exists() and any(destination.iterdir()):
        if not replace:
            raise FileExistsError("Package exists; use --replace to refresh managed files.")
        old_paths = old_managed_paths(destination)
        for relative in old_paths:
            safe_child(destination, relative)
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".amrish_build_", dir=str(output_dir)) as temporary:
        stage = Path(temporary).resolve()
        stage.relative_to(output_dir)
        for relative, source in sorted(plan.items()):
            target = safe_child(stage, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            before = digest(source)
            shutil.copy2(str(source), str(target))
            if digest(target) != before:
                raise RuntimeError("Copy verification failed: " + str(source))
        subset_path = "data/fluoroscopy_assumption_subset.csv"
        if not frozen.is_file():
            with (stage / subset_path).open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=["mrn", "procedure_date"])
                writer.writeheader()
                if fallback.is_file():
                    with fallback.open(newline="", encoding="utf-8-sig") as source:
                        reader = csv.DictReader(source)
                        if not {"mrn", "procedure_date"} <= set(reader.fieldnames or []):
                            raise ValueError("The existing no-access subset requires MRN/date keys.")
                        for row in reader:
                            writer.writerow({key: row[key] for key in ("mrn", "procedure_date")})
        generated = {"run_analysis.R": RUNNER, "paths.R": PATHS,
          "README.md": README,
          "install_dependencies.R": INSTALL}
        for relative, text in generated.items():
            if relative == "paths.R" and relative in old_paths and (destination / relative).is_file():
                shutil.copy2(str(destination / relative), str(stage / relative))
            else:
                (stage / relative).write_text(text, encoding="utf-8")
        files = []
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                files.append(dict(path=path.relative_to(stage).as_posix(), sha256=digest(path), bytes=path.stat().st_size))
        (stage / MARKER).write_text(json.dumps(dict(format=FORMAT, files=files), indent=2) + "\n", encoding="utf-8")
        new_paths = {row["path"] for row in files} | {MARKER}
        for relative in new_paths:
            target = safe_child(destination, relative)
            if target.exists() and relative not in old_paths:
                raise FileExistsError("Unmanaged file would be overwritten: " + str(target))
        destination.mkdir(parents=True, exist_ok=True)
        for relative in sorted(new_paths - {MARKER}) + [MARKER]:
            target = safe_child(destination, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(str(stage / relative), str(target))
        stale_directories = set()
        for relative in old_paths - new_paths:
            target = safe_child(destination, relative)
            if target.is_file():
                target.unlink()  # Only files named by the previous package manifest.
            stale_directories.update(p for p in target.parents if p != destination and destination in p.parents)
        for directory in sorted(stale_directories, key=lambda p: len(p.parts), reverse=True):
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()  # Empty former code/test/QC folders only.
    print("Minimal abstract package: {} ({} code/data/instruction files)".format(destination, len(files)))
    print("Contains identifiable data. No uploads or analysis execution performed.")
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("/home/kwheels/cied_complications"))
    parser.add_argument("--analysis-output-dir", type=Path)
    parser.add_argument("--demographic-dir", type=Path)
    parser.add_argument("--comorbidities-file", type=Path)
    parser.add_argument("--replace", action="store_true", help="Replace managed files and remove old packaged QC/snapshots/tests; preserve unrelated files.")
    args = parser.parse_args()
    build_package(Path(__file__).resolve().parents[1], args.data_dir, args.analysis_output_dir or args.data_dir / "hrs_abstract_output",
                  args.demographic_dir, args.comorbidities_file, args.replace)


if __name__ == "__main__":
    main()
