# Developer-only native kernels. No likelihood fitting or conditional histories.
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 4) stop("Expected design.json, output-dir, R-library, wrapper.R")
.libPaths(c(args[3], .libPaths()))
suppressPackageStartupMessages({
  library(ape)
  library(BioGeoBEARS)
  library(cladoRcpp)
  library(jsonlite)
})
options(digits = 17)
cfg <- read_json(args[1], simplifyVector = TRUE)
out <- args[2]
# Reuse the application's reviewed preset configuration, without executing its job.
env <- new.env(parent = globalenv())
for (expr in parse(file = args[4], encoding = "UTF-8")) {
  if (is.call(expr) && identical(expr[[1]], as.name("<-")) &&
      is.call(expr[[3]]) && identical(expr[[3]][[1]], as.name("function"))) {
    eval(expr, envir = env)
  }
}
tr <- read.tree(cfg$tree)
if (inherits(tr, "multiPhylo") || !is.rooted(tr) || !is.binary(tr))
  stop("Forward v1 requires one rooted bifurcating tree.")
if (anyDuplicated(tr$tip.label) || any(!nzchar(tr$tip.label)) ||
    any(grepl("[[:space:]]", tr$tip.label))) stop("Invalid or whitespace-containing tip label.")
if (is.null(tr$edge.length) || any(!is.finite(tr$edge.length)) || any(tr$edge.length <= 0))
  stop("All non-root branch lengths must be explicit, finite and positive.")
if (!is.null(tr$root.edge) && tr$root.edge != 0) stop("A root stem is not supported.")
depth <- node.depth.edgelength(tr)
ages <- max(depth[seq_len(Ntip(tr))]) - depth
root <- setdiff(tr$edge[,1], tr$edge[,2])
if (length(root) != 1) stop("Non-unique root")
nodes <- lapply(seq_along(depth), function(i) list(
  id = i, age = ages[i], tip = if (i <= Ntip(tr)) tr$tip.label[i] else "",
  children = as.list(tr$edge[tr$edge[,1] == i, 2])))

# The native helper reads geography only to establish its area dictionary.
# These placeholders are not observations and never condition the kernels.
geog <- file.path(out, "kernel-area-dictionary.data")
line <- paste0("1", paste(rep("0", length(cfg$areas) - 1), collapse = ""))
writeLines(c(paste(Ntip(tr), length(cfg$areas),
                   paste0("(", paste(cfg$areas, collapse = " "), ")")),
             paste(tr$tip.label, line)), geog, useBytes = TRUE)
run <- define_BioGeoBEARS_run()
run$trfn <- cfg$tree
run$geogfn <- geog
run$max_range_size <- cfg$max_range_size
run$include_null_range <- cfg$include_null_range
run$force_sparse <- FALSE
run <- env$configure_bgb_model(run, cfg$model)
for (nm in c("d", "e", "j")) {
  run$BioGeoBEARS_model_object@params_table[nm, "init"] <- cfg[[nm]]
  run$BioGeoBEARS_model_object@params_table[nm, "est"] <- cfg[[nm]]
}
run$BioGeoBEARS_model_object <- calc_linked_params_BioGeoBEARS_model_object(
  run$BioGeoBEARS_model_object)
periods <- lapply(seq_len(nrow(cfg$periods)), function(p) {
  dm <- as.matrix(cfg$periods$dispersal[[p]])
  run$list_of_dispersal_multipliers_mats <- list(dm)
  native <- get_Qmat_COOmat_from_BioGeoBEARS_run_object(run,
    include_null_range = cfg$include_null_range)
  states <- native$states_list
  bits <- vapply(states, function(s) if (anyNA(s)) 0 else sum(2^s), numeric(1))
  unit <- function(d, e) rcpp_states_list_to_DEmat(
    areas_list = native$areas_list, states_list = states,
    dmat = dm * d, elist = rep(e, length(cfg$areas)),
    amat = dm * 0, include_null_range = cfg$include_null_range,
    normalize_TF = TRUE, makeCOO_TF = FALSE)
  qd <- unit(1, 0)
  qe <- unit(0, 1)
  # cladoRcpp returns rates rounded through single-precision storage.
  component_error <- max(abs(native$Qmat - (cfg$d * qd + cfg$e * qe)))
  component_tolerance <- 8 * 2^-23 * max(1, abs(native$Qmat))
  if (component_error > component_tolerance) {
    stop("Native Q disagrees with its d/e component kernels.")
  }
  coo <- native$COO_weights_columnar
  list(younger = cfg$periods$younger[p], older = cfg$periods$older[p],
       bits = as.list(bits), q_d = qd, q_e = qe, q_actual = native$Qmat,
       coo = coo, coo_rowsums = as.list(native$Rsp_rowsums),
       native_component_max_error = component_error,
       native_component_tolerance = component_tolerance,
       effective_parameters = run$BioGeoBEARS_model_object@params_table)
})
write_json(list(format = "rasp5-weave-forward-native-kernels-v1",
  r_version = R.version.string,
  biogeobears_version = as.character(packageVersion("BioGeoBEARS")),
  cladorcpp_version = as.character(packageVersion("cladoRcpp")),
  source_function = "get_Qmat_COOmat_from_BioGeoBEARS_run_object",
  conditional_on_tips = FALSE, root = root, nodes = nodes, periods = periods),
  file.path(out, "native-kernels.json"), digits = 17, auto_unbox = TRUE,
  pretty = TRUE, null = "null", na = "null")
