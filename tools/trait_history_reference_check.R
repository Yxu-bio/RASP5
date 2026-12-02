suppressPackageStartupMessages(library(phytools))
suppressPackageStartupMessages(library(jsonlite))
args <- commandArgs(trailingOnly = TRUE)
setwd(args[[1]])
fit <- readRDS("fit.rds")
request <- fromJSON("request.json", simplifyVector = FALSE)
for (path in list.files(pattern = "^history-[0-9]+[.]rds$")) {
    original <- readRDS(path)
    chunk <- fromJSON(sub("[.]rds$", ".json", path), simplifyVector = FALSE)
    for (spec in chunk$samples) {
        set.seed(as.integer(spec$seed))
        direct <- make.simmap(fit$tree, fit$x, model = fit$config$model, nsim = 1,
                              Q = fit$Q, pi = fit$config$root_prior, tol = 0, message = FALSE)
        stored <- original[[as.character(spec$sample)]]
        stopifnot(identical(direct$maps, stored$maps), identical(direct$edge, stored$edge),
                  identical(direct$Q, stored$Q), identical(direct$logL, stored$logL))
    }
}
cat("PASS: direct make.simmap replay exactly matches every saved native history\n")
