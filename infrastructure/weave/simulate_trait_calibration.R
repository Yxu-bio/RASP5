suppressPackageStartupMessages(library(phytools))
suppressPackageStartupMessages(library(jsonlite))
options(digits = 17)
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1) stop("Expected one calibration generation request.")
request <- fromJSON(args[[1]], simplifyVector = FALSE)
if (!identical(request$format, "rasp5-weave-null-simulation-v2") ||
    !identical(request$generating_model_origin, "known_fixed_Q") ||
    !identical(request$acceptance_condition, "both_tip_states"))
    stop("Unknown calibration generation protocol.")
tree <- ape::read.tree(request$tree)
labels <- unlist(request$states)
Q <- do.call(rbind, lapply(request$Q, unlist))
if (length(labels) != 2 || anyDuplicated(labels) || !identical(dim(Q), c(2L, 2L)) ||
    any(!is.finite(Q)) || any(Q[row(Q) != col(Q)] < 0) || any(abs(rowSums(Q)) > 1e-12))
    stop("Invalid known binary Q.")
dimnames(Q) <- list(labels, labels)
if (identical(request$root, "equal")) {
    root <- setNames(c(.5, .5), labels)
} else if (identical(request$root, "stationary") && Q[1, 2] + Q[2, 1] > 0) {
    root <- setNames(c(Q[2, 1], Q[1, 2]) / (Q[1, 2] + Q[2, 1]), labels)
} else stop("Invalid generative root distribution.")
simulations <- list()
accepted <- 0L
for (i in seq_along(request$attempts)) {
    entry <- request$attempts[[i]]
    set.seed(as.integer(entry$seed))
    simulated <- phytools::sim.history(tree, Q, anc = root, nsim = 1,
        direction = "row_to_column", message = FALSE)
    stem <- sprintf("attempt-%06d", entry$attempt)
    write.csv(data.frame(taxon = names(simulated$states), value = unname(simulated$states)),
        paste0(stem, ".csv"), row.names = FALSE, fileEncoding = "UTF-8")
    saveRDS(simulated, paste0(stem, ".rds"), version = 2)
    states <- sort(unique(unname(simulated$states)))
    eligible <- setequal(states, labels)
    if (eligible) accepted <- accepted + 1L
    simulations[[i]] <- list(attempt = entry$attempt, seed = entry$seed,
        replicate = if (eligible) accepted else NULL,
        status = if (eligible) "accepted" else "rejected_monomorphic",
        observed_states = as.list(states), tips = paste0(stem, ".csv"),
        true_history = paste0(stem, ".rds"))
    if (accepted == request$replicates) break
}
write_json(list(format = "rasp5-weave-null-simulations-v2", simulations = simulations,
    acceptance_condition = request$acceptance_condition, root_probabilities = as.list(root),
    Q_direction = "row_to_column", Q = request$Q, states = as.list(labels),
    backend = "phytools::sim.history", phytools_version = as.character(packageVersion("phytools")),
    r_version = as.character(getRversion()), generating_model_origin = "known_fixed_Q"),
    "simulations.json", auto_unbox = TRUE, pretty = TRUE, digits = NA, null = "null")
