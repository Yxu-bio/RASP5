# Separate tutorial diagnostics; this script does not alter RASP5 estimates.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args) == 2)
out <- args[1]
burnin <- as.numeric(args[2])
library(coda)
for (stage in c("model_build", "node_estimate")) {
  chains <- lapply(1:2, function(i) {
    x <- read.csv(file.path(out, paste0(stage, "_chain_", i, ".csv")), check.names=FALSE)
    x[x$Iteration > burnin, , drop=FALSE]
  })
  stopifnot(nrow(chains[[1]]) > 10, nrow(chains[[1]]) == nrow(chains[[2]]),
            identical(names(chains[[1]]), names(chains[[2]])))
  if ("Model No" %in% names(chains[[1]])) {
    counts <- vapply(chains, function(x) length(unique(x[["Model No"]])), integer(1))
    write.csv(data.frame(chain=1:2, distinct_logged_models=counts),
              file.path(out, paste0(stage, "_model_sampling.csv")), row.names=FALSE)
    if (any(counts < 2)) cat(stage, ": fixed Model No observed; investigate the loaded-model sampling before interpreting node intervals.\n")
  }
  parameters <- setdiff(names(chains[[1]]), c("Iteration", "Tree No", "Model No", "Harmonic Mean", "HMean"))
  parameters <- parameters[vapply(parameters, function(p) all(vapply(chains, function(x) is.numeric(x[[p]]), logical(1))), logical(1))]
  rows <- lapply(parameters, function(p) {
    samples <- lapply(chains, function(x) x[[p]])
    varying <- all(vapply(samples, function(x) all(is.finite(x)) && var(x) > 0, logical(1)))
    if (!varying) return(data.frame(parameter=p, ESS_chain_1=NA, ESS_chain_2=NA,
      classic_PSRF=NA, PSRF_upper_95=NA, status="constant or non-finite; not diagnosed"))
    z <- mcmc.list(lapply(samples, mcmc))
    ess <- vapply(z, function(x) as.numeric(effectiveSize(x)), numeric(1))
    psrf <- gelman.diag(z, autoburnin=FALSE, multivariate=FALSE)$psrf[1, ]
    data.frame(parameter=p, ESS_chain_1=ess[1], ESS_chain_2=ess[2],
               classic_PSRF=psrf[1], PSRF_upper_95=psrf[2], status="estimated")
  })
  stopifnot(length(rows) > 0)
  write.csv(do.call(rbind, rows), file.path(out, paste0(stage, "_diagnostics.csv")), row.names=FALSE)
  pdf(file.path(out, paste0(stage, "_traces.pdf")), width=9, height=8)
  par(mfrow=c(4, 1), mar=c(3, 4, 2, 1))
  for (p in parameters) {
    values <- unlist(lapply(chains, function(x) x[[p]]))
    if (!all(is.finite(values))) next
    plot(chains[[1]]$Iteration, chains[[1]][[p]], type="l", col="#2166ac", ylim=range(values),
         xlab="Iteration (after burn-in)", ylab=p, main=p)
    lines(chains[[2]]$Iteration, chains[[2]][[p]], col="#b2182b")
    legend("topright", c("Chain 1", "Chain 2"), col=c("#2166ac", "#b2182b"), lty=1, bty="n")
  }
  dev.off()
  cat(stage, ":", nrow(chains[[1]]), "retained rows per chain\n")
}
writeLines(capture.output(sessionInfo()), file.path(out, "diagnostic_session.txt"))
cat("ESS and classic Gelman-Rubin PSRF are diagnostics, not proof of convergence.\n")
