# Export the actual saved BSM model; no optimization or history sampling.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args) == 2)
suppressPackageStartupMessages(library(BioGeoBEARS))
suppressPackageStartupMessages(library(jsonlite))
env <- new.env(parent=globalenv())
load(args[1], envir=env)
x <- env$stochastic_mapping_inputs_list
if (is.null(x$Qmat) || !identical(x$stratified, FALSE)) {
  stop("This reader currently requires a homogeneous saved R BSM input object.")
}
states <- lapply(x$state_indices_0based, function(s) as.integer(s[!is.na(s)]))
bits <- vapply(states, function(s) sum(2^s), numeric(1))
q <- as.matrix(x$Qmat)
if (nrow(q) != length(bits) || ncol(q) != length(bits) || any(!is.finite(q))) {
  stop("Saved BSM Q and state dictionary disagree.")
}
params <- x$res$outputs@params_table
d <- as.numeric(params["d", "est"])
reason <- ""
if (!is.finite(d) || d <= 0) reason <- "Saved R BSM has d=0; unit-d opportunity is not exported."
if ("b" %in% rownames(params) && abs(params["b", "est"] - 1) > 1e-12) {
  reason <- "Branch-length exponent requires branch-specific opportunity."
}
if (!is.null(x$res$inputs$trait)) reason <- "Trait-dependent geographic Q is not supported for this contrast."
omega <- rep(NA_real_, length(bits))
if (reason == "") {
  for (i in seq_along(bits)) {
    targets <- which(vapply(states, function(s) length(s) == length(states[[i]]) + 1 &&
      all(states[[i]] %in% s), logical(1)))
    omega[i] <- if (length(states[[i]]) == 0) 0 else sum(q[i, targets]) / d
  }
  if (any(!is.finite(omega)) || any(omega < 0)) stop("Invalid saved expansion opportunity.")
}
result <- list(format="rasp5-r-bsm-opportunity-v1", backend="BioGeoBEARS R saved Q",
  package_version=as.character(packageVersion("BioGeoBEARS")), r_version=R.version.string,
  d=d, areas=as.character(x$areas), states=bits, omega=omega, reason=reason,
  basis="saved_expansion_Q_divided_by_fitted_d", stratified=FALSE)
result$model_snapshot <- list(
  parameters=data.frame(parameter=rownames(params), params, row.names=NULL, check.names=FALSE),
  Q=q,
  root_settings=x$res$inputs[grep("root", names(x$res$inputs), ignore.case=TRUE)],
  root_settings_status=if (any(grepl("root", names(x$res$inputs), ignore.case=TRUE))) "native_fields" else "unknown",
  run_settings=x$res$inputs[intersect(c("include_null_range", "max_range_size", "min_branchlength",
    "force_sparse", "use_optimx", "calc_ancprobs"), names(x$res$inputs))])
write_json(result, args[2], auto_unbox=TRUE, digits=17, pretty=TRUE, na="null")
