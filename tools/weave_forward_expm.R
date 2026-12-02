# Independent deterministic endpoint oracle; not used to generate histories.
args <- commandArgs(trailingOnly = TRUE)
.libPaths(c(args[3], .libPaths()))
suppressPackageStartupMessages({library(ape); library(jsonlite)})
x <- read_json(args[1], simplifyVector = TRUE)
if (is.null(x$stages)) {
  stages <- list(list(Q = x$Q, duration = x$duration))
} else {
  stages <- lapply(seq_len(nrow(x$stages)), function(i)
    list(Q = x$stages$Q[[i]], duration = x$stages$duration[i]))
}
p <- diag(nrow(as.matrix(stages[[1]]$Q)))
for (stage in stages) {
  q <- as.matrix(stage$Q)
  if (nrow(q) != ncol(q) || max(abs(rowSums(q))) > 1e-10) stop("Invalid oracle Q")
  p <- p %*% ape::matexpo(q * stage$duration)
}
if (min(p) < -1e-10 || max(abs(rowSums(p) - 1)) > 1e-8) stop("Invalid oracle transition matrix")
write_json(list(format = "rasp5-weave-forward-expm-reference-v1", P = p,
  method = "ape::matexpo", ape_version = as.character(packageVersion("ape"))),
  args[2], auto_unbox = TRUE, digits = 17, pretty = TRUE)
