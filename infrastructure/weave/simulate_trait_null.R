suppressPackageStartupMessages(library(phytools))
suppressPackageStartupMessages(library(jsonlite))
options(digits = 17)
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1) stop("Expected one versioned request JSON.")
request <- fromJSON(args[[1]], simplifyVector = FALSE)
if (!identical(request$format, "rasp5-weave-null-simulation-v2") ||
    !identical(request$acceptance_condition, "both_tip_states"))
    stop("Unknown null simulation request format.")
fit <- readRDS(request$fit_rds)
spec <- fromJSON(request$fit_json, simplifyVector = FALSE)
expected_edges <- do.call(rbind, lapply(spec$edges, function(e) c(e$parent, e$child)))
expected_lengths <- vapply(spec$edges, function(e) as.numeric(e$length), 0.)
expected_labels <- vapply(spec$nodes[seq_len(Ntip(fit$tree))], function(n) n$label, "")
tips <- read.csv(request$traits, colClasses = "character", stringsAsFactors = FALSE,
    fileEncoding = "UTF-8", na.strings = NULL)
if (!identical(unname(fit$tree$edge), expected_edges) ||
    !isTRUE(all.equal(unname(fit$tree$edge.length), expected_lengths, tolerance = 1e-12)) ||
    !identical(fit$tree$tip.label, expected_labels) || anyDuplicated(tips$taxon) ||
    !setequal(names(fit$x), tips$taxon) ||
    !identical(unname(fit$x[tips$taxon]), tips$value))
    stop("Native fitted tree or observations disagree with the validated public fit.")
Q <- do.call(rbind, lapply(spec$Q, unlist))
labels <- unlist(spec$states)
if (!identical(dim(Q), c(2L, 2L)) || !all(is.finite(Q)) ||
    any(Q[row(Q) != col(Q)] < 0) || any(abs(rowSums(Q)) > 1e-10))
    stop("A valid binary row-to-column rate matrix is required.")
if (!identical(colnames(fit$Q), labels) || !identical(rownames(fit$Q), labels) ||
    !isTRUE(all.equal(unname(fit$Q), unname(Q), tolerance = 1e-12)))
    stop("Saved native and public fitted matrices disagree.")
if (!is.null(request$known_Q)) {
    Q <- do.call(rbind, lapply(request$known_Q, unlist))
    if (!identical(dim(Q), c(2L, 2L)) || any(!is.finite(Q)) ||
        any(Q[row(Q) != col(Q)] < 0) || any(abs(rowSums(Q)) > 1e-12) ||
        Q[1, 2] + Q[2, 1] <= 0) stop("Invalid developer known-Q generator.")
}
dimnames(Q) <- list(labels, labels)
if (identical(request$root, "equal")) {
    root <- setNames(c(0.5, 0.5), labels)
} else if (identical(request$root, "stationary")) {
    rate_sum <- Q[1, 2] + Q[2, 1]
    if (rate_sum <= 0) stop("Zero Q has no uniquely determined stationary root distribution.")
    root <- setNames(c(Q[2, 1], Q[1, 2]) / rate_sum, labels)
} else stop("Unknown generative root distribution.")
simulations <- list()
accepted <- 0L
for (i in seq_along(request$attempts)) {
    entry <- request$attempts[[i]]
    set.seed(as.integer(entry$seed))
    simulated <- phytools::sim.history(fit$tree, Q, anc = root, nsim = 1,
        direction = "row_to_column", message = FALSE)
    stem <- sprintf("attempt-%06d", entry$attempt)
    write.csv(data.frame(taxon = names(simulated$states), value = unname(simulated$states)),
        paste0(stem, ".csv"), row.names = FALSE, fileEncoding = "UTF-8")
    saveRDS(simulated, paste0(stem, ".rds"), version = 2)
    observed_states <- sort(unique(unname(simulated$states)))
    eligible <- setequal(observed_states, labels)
    if (eligible) accepted <- accepted + 1L
    simulations[[i]] <- list(attempt = entry$attempt, seed = entry$seed,
        replicate = if (eligible) accepted else NULL,
        status = if (eligible) "accepted" else "rejected_monomorphic",
        observed_states = as.list(observed_states),
        tips = paste0(stem, ".csv"), true_history = paste0(stem, ".rds"))
    if (accepted == request$replicates) break
}
write_json(list(format = "rasp5-weave-null-simulations-v2", simulations = simulations,
    acceptance_condition = request$acceptance_condition,
    root_probabilities = as.list(root), Q_direction = "row_to_column",
    Q = if (is.null(request$known_Q)) spec$Q else request$known_Q,
    states = as.list(labels), backend = "phytools::sim.history",
    phytools_version = as.character(packageVersion("phytools")),
    r_version = as.character(getRversion())), "simulations.json",
    auto_unbox = TRUE, pretty = TRUE, digits = NA, null = "null")
