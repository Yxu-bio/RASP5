# Test-only observer around the current RASP5 wrapper; no production code changes.
args <- commandArgs(trailingOnly=TRUE)
wrapper <- Sys.getenv("RASP_PARITY_WRAPPER")
exprs <- parse(file=wrapper, encoding="UTF-8")
for (expr in exprs) {
  if (is.call(expr) && identical(expr[[1]], as.name("<-")) &&
      is.call(expr[[3]]) && identical(expr[[3]][[1]], as.name("function"))) {
    eval(expr, envir=.GlobalEnv)
  }
}
argv <- parse_args(args)
.libPaths(c(argv[["lib"]], .libPaths()))
suppressPackageStartupMessages({
  library(ape); library(rexpokit); library(cladoRcpp); library(BioGeoBEARS); library(jsonlite)
})
options(digits=17)
outdir <- dirname(argv[["out"]])
original_extract <- extract_optim_summary
extract_optim_summary <- function(res) {
  saveRDS(res, file.path(outdir, "fit.rds"))
  write.table(res$outputs@params_table, file.path(outdir, "params.tsv"),
              sep="\t", quote=FALSE, col.names=NA)
  settings <- list(
    package_version=as.character(packageVersion("BioGeoBEARS")),
    r_version=R.version.string, min_branchlength=res$inputs$min_branchlength,
    root= res$inputs$root, root_probabilities=res$inputs$root_probabilities,
    use_optimx=res$inputs$use_optimx, cores=res$inputs$num_cores_to_use)
  write_json(settings, file.path(outdir, "runtime.json"), auto_unbox=TRUE, pretty=TRUE)
  original_extract(res)
}
if (!is.null(argv[["fixed"]])) {
  fixed_values <- read_json(argv[["fixed"]], simplifyVector=TRUE)
  run_configured_bgb_optimization <- function(runobj, model_name, nested_start_cache=NULL, cache_key=NULL) {
    runobj <- configure_bgb_model(runobj, model_name)
    for (nm in names(fixed_values)) {
      if (!(nm %in% rownames(runobj$BioGeoBEARS_model_object@params_table))) stop(paste("Unknown parameter",nm))
      runobj$BioGeoBEARS_model_object@params_table[nm,"type"] <- "fixed"
      runobj$BioGeoBEARS_model_object@params_table[nm,"init"] <- fixed_values[[nm]]
      runobj$BioGeoBEARS_model_object@params_table[nm,"est"] <- fixed_values[[nm]]
    }
    # optimx rejects a zero-dimensional parameter vector; optim supports evaluation.
    runobj$use_optimx <- FALSE
    res <- bears_optim_run(runobj)
    list(runobj=runobj,res=res,nested_start=NULL)
  }
}
run_bgb_job(argv)
