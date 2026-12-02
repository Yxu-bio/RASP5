command_args <- commandArgs(trailingOnly = FALSE)
file_args <- command_args[grepl("^--file=", command_args)]
if (length(file_args) > 0) {
  script_path <- sub("^--file=", "", file_args[[1]])
  script_dir <- dirname(normalizePath(script_path, winslash = "/", mustWork = TRUE))
} else {
  script_dir <- normalizePath(getwd(), winslash = "/", mustWork = TRUE)
}
site_lib <- normalizePath(
  file.path(script_dir, "..", "R", "site-library"),
  winslash = "/",
  mustWork = FALSE
)
dir.create(site_lib, recursive = TRUE, showWarnings = FALSE)

.libPaths(c(site_lib, .libPaths()))

biogeobears_ref <- "71274118551b4299f13c0783df51c1829e8e93aa"
biogeobears_build_root <- tempfile("BioGeoBEARS-source-")
dir.create(biogeobears_build_root, recursive = TRUE, showWarnings = FALSE)
biogeobears_archive <- file.path(biogeobears_build_root, "BioGeoBEARS.zip")
download.file(
  paste0(
    "https://codeload.github.com/nmatzke/BioGeoBEARS/zip/",
    biogeobears_ref
  ),
  biogeobears_archive,
  mode = "wb"
)
unzip(biogeobears_archive, exdir = biogeobears_build_root)
biogeobears_source_dirs <- list.dirs(
  biogeobears_build_root,
  recursive = FALSE,
  full.names = TRUE
)
if (length(biogeobears_source_dirs) != 1) {
  stop("Could not identify the pinned BioGeoBEARS source directory.")
}

description_source <- file.path(
  biogeobears_source_dirs[[1]],
  "DESCRIPTION"
)
description_fields <- read.dcf(description_source)
import_names <- trimws(strsplit(description_fields[1, "Imports"], ",")[[1]])
import_names <- sub("[[:space:]]*\\(.*\\)$", "", import_names)
required_packages <- unique(import_names)
missing_packages <- required_packages[
  !vapply(required_packages, requireNamespace, logical(1), quietly = TRUE)
]
if (length(missing_packages) > 0) {
  stop(
    paste0(
      "The fixed RASP R library is incomplete; missing packages: ",
      paste(missing_packages, collapse = ", "),
      ". Restore the matching engine bundle before rebuilding BioGeoBEARS."
    )
  )
}

# Backport the BSM range-contraction fix without upgrading the analysis engine.
summary_source <- file.path(
  biogeobears_source_dirs[[1]],
  "R",
  "summarize_BSM_tables_v1.R"
)
summary_lines <- readLines(summary_source, warn = FALSE)
extirpation_line <- which(
  trimws(summary_lines) ==
    "TF = events_df2$extirpation_from == areanames[i]"
)
if (length(extirpation_line) != 1) {
  stop("Pinned BioGeoBEARS source no longer matches the extirpation patch.")
}
summary_lines[extirpation_line] <-
  "\t\t# Range-switching (a) also records an area lost, but is not an e event."
summary_lines <- append(
  summary_lines,
  paste0(
    "\t\tTF = (extirp_df2$extirpation_from == areanames[i]) & ",
    "(extirp_df2$event_type == \"e\")"
  ),
  after = extirpation_line
)
total_line <- which(
  trimws(summary_lines) == "e_totals_list[i] = sum(e_counts_df)"
)
if (length(total_line) != 1) {
  stop("Pinned BioGeoBEARS source no longer matches the event-total patch.")
}
summary_lines <- append(
  summary_lines,
  "\t\t\t\tana_totals_list[i] = ana_totals_list[i] + e_totals_list[i]",
  after = total_line
)
writeLines(summary_lines, summary_source, useBytes = TRUE)
summary_md5 <- tolower(unname(tools::md5sum(summary_source)))
if (!identical(summary_md5, "53360e04142093901d2e0d1f56db079f")) {
  stop(
    paste0(
      "Patched BioGeoBEARS summary source does not match the reviewed file: ",
      summary_md5
    )
  )
}

description_lines <- readLines(description_source, warn = FALSE)
description_lines <- c(
  description_lines,
  "RemoteType: github",
  "RemoteHost: api.github.com",
  "RemoteRepo: BioGeoBEARS",
  "RemoteUsername: nmatzke",
  paste0("RemoteSha: ", biogeobears_ref),
  "GithubRepo: BioGeoBEARS",
  "GithubUsername: nmatzke",
  paste0("GithubSHA1: ", biogeobears_ref),
  "RASP-Patch: BSM range-contraction counts; upstream PR nmatzke/BioGeoBEARS#19"
)
writeLines(description_lines, description_source, useBytes = TRUE)

install_status <- system2(
  file.path(R.home("bin"), "R.exe"),
  c(
    "CMD",
    "INSTALL",
    "--no-multiarch",
    shQuote(paste0("--library=", site_lib)),
    shQuote(biogeobears_source_dirs[[1]])
  ),
  env = paste0("R_LIBS=", site_lib),
  stdout = "",
  stderr = ""
)
if (!identical(install_status, 0L)) {
  stop("R CMD INSTALL failed for the patched BioGeoBEARS source.")
}

cat("libPaths:\n")
print(.libPaths())

cat("\nInstalled versions:\n")
library(ape, lib.loc = site_lib)
library(jsonlite, lib.loc = site_lib)
library(rexpokit, lib.loc = site_lib)
library(cladoRcpp, lib.loc = site_lib)
library(BioGeoBEARS, lib.loc = site_lib)

patch_fixture <- data.frame(
  abs_event_time = 1:5,
  event_type = c("e", "e", "e", "d", "a"),
  current_rangetxt = c("AB", "AC", "AB", "A", "B"),
  new_rangetxt = c("B", "C", "A", "AB", "C"),
  ana_dispersal_from = c("-", "-", "-", "A", "B"),
  dispersal_to = c("-", "-", "-", "B", "C"),
  extirpation_from = c("A", "A", "B", "-", "B"),
  stringsAsFactors = FALSE
)
patch_counts <- count_ana_dispersal_events(
  patch_fixture,
  c("A", "B", "C")
)
stopifnot(
  identical(as.numeric(patch_counts$e_counts_df[1, ]), c(2, 1, 0)),
  sum(patch_counts$d_counts_df) == 1,
  sum(patch_counts$a_counts_df) == 1
)
switch_counts <- count_ana_dispersal_events(
  patch_fixture[patch_fixture$event_type == "a", ],
  c("A", "B", "C")
)
stopifnot(
  sum(switch_counts$e_counts_df) == 0,
  sum(switch_counts$a_counts_df) == 1
)
patch_clado_fixture <- data.frame(
  time_bp = 6:9,
  clado_event_type = c(
    "sympatry (y)",
    "subset (s)",
    "vicariance (v)",
    "founder (j)"
  ),
  clado_event_txt = c("A->A,A", "AB->A,AB", "AB->A,B", "A->A,B"),
  clado_dispersal_from = c("", "", "", "A"),
  clado_dispersal_to = c("", "", "", "B"),
  stringsAsFactors = FALSE
)
invisible(capture.output(
  aggregate_counts <- count_ana_clado_events(
    list(patch_clado_fixture),
    list(patch_fixture),
    c("A", "B", "C"),
    c("A", "B", "C")
  )
))
stopifnot(
  identical(aggregate_counts$e_totals_list, 3),
  identical(aggregate_counts$ana_totals_list, 5),
  identical(aggregate_counts$all_totals_list, 9)
)

biogeobears_package_dir <- find.package("BioGeoBEARS", lib.loc = site_lib)
package_files <- list.files(
  biogeobears_package_dir,
  all.files = FALSE,
  recursive = TRUE,
  include.dirs = FALSE
)
package_files <- package_files[package_files != "MD5"]
package_md5 <- tools::md5sum(file.path(biogeobears_package_dir, package_files))
writeLines(
  paste(unname(package_md5), paste0("*", package_files)),
  file.path(biogeobears_package_dir, "MD5"),
  useBytes = TRUE
)
stopifnot(tools::checkMD5sums("BioGeoBEARS", dir = biogeobears_package_dir))
unlink(biogeobears_build_root, recursive = TRUE, force = TRUE)

cat("ape: ", as.character(packageVersion("ape")), "\n", sep = "")
cat("jsonlite: ", as.character(packageVersion("jsonlite")), "\n", sep = "")
cat("rexpokit: ", as.character(packageVersion("rexpokit")), "\n", sep = "")
cat("cladoRcpp: ", as.character(packageVersion("cladoRcpp")), "\n", sep = "")
cat("BioGeoBEARS: ", as.character(packageVersion("BioGeoBEARS")), "\n", sep = "")
cat("BioGeoBEARS BSM contraction-count patch: verified\n")
cat("BioGeoBEARS installed-file MD5 inventory: verified\n")
