args <- commandArgs(trailingOnly=TRUE)
setwd(args[1])
suppressPackageStartupMessages(library(corHMM))
suppressPackageStartupMessages(library(jsonlite))
source("strict_simmap.R")
fit <- readRDS("source/fit.rds")
dat <- fit$data.legend
meta <- fromJSON("corhmm-histories.json", simplifyVector=FALSE)
cfg <- meta$fit_config
prior <- fit$root.p
q <- fit$solution
q[is.na(q)] <- 0
diag(q) <- 0
diag(q) <- -rowSums(q)

# Independent postorder pruning checks all root choices, including numeric equal.
tree <- ape::reorder.phylo(fit$phy, "postorder")
k <- nrow(q)
lik <- matrix(1, length(tree$tip.label)+tree$Nnode, k)
obs <- match(tree$tip.label, dat[,1])
for (i in seq_along(obs)) {
    code <- as.character(dat[obs[i],2])
    if(code != "?") lik[i,] <- rep(seq_len(k/cfg$rate_categories) %in% as.integer(strsplit(code,"&",fixed=TRUE)[[1]]), cfg$rate_categories)
}
for (parent in unique(tree$edge[,1])) {
    rows <- which(tree$edge[,1] == parent)
    value <- rep(1, k)
    for (edge in rows) value <- value * as.vector(expm::expm(q*tree$edge.length[edge], method="Ward77") %*% lik[tree$edge[edge,2],])
    lik[parent,] <- value / sum(value)
}
root <- setdiff(tree$edge[,1], tree$edge[,2])
weights <- if (is.numeric(prior)) prior else if (prior == "maddfitz") lik[root,] else {
    system <- t(q)
    system[k,] <- 1
    as.vector(solve(system, c(rep(0,k-1),1)))
}
expected <- lik[root,] * weights
expected <- expected / sum(expected)
conditional <- corHMM:::getConditionalNodeLik(fit$phy, corHMM:::getSimmapFitData(fit), q, cfg$rate_categories, prior, collapse=FALSE)
actual <- conditional$node.states[1,]
stopifnot(max(abs(expected - actual/sum(actual))) < 1e-9)

for (part in meta$parts) {
    maps <- readRDS(part$native)
    request <- fromJSON(sub(".rds$", ".request.json", part$native), simplifyVector=FALSE)
    for (i in seq_along(maps)) {
        spec <- request$samples[[i]]
        set.seed(spec$seed)
        native <- corHMM::makeSimmap(model=fit, nSim=1, nCores=1, method="rejection", max.attempt=meta$config$max_attempt)[[1]]
        stopifnot(identical(native, maps[[i]]))
        direct <- native$maps
        state.names <- colnames(fit$solution)
        stopifnot(identical(colnames(native$mapped.edge), state.names))
        for (j in seq_along(state.names)) stopifnot(all(abs(maps[[i]]$mapped.edge[,j] -
            vapply(direct, function(x) sum(x[names(x)==state.names[j]]), numeric(1))) < 1e-12))
    }
}
limit <- tryCatch(environment(strict_simmap())$simBranchSubstHistory(1,2,1,matrix(c(-1,1,1,-1),2), c(1,1),0), error=identity)
stopifnot(inherits(limit, "corhmm_attempt_limit"))
native <- corHMM:::simBranchSubstHistory(1,2,1,matrix(c(-1,1,1,-1),2), c(1,1),0)
stopifnot(length(native)==2L, all(native==0.5))
cat("PASS root conditioning, direct seeded histories, strict limit and unchanged package\n")
