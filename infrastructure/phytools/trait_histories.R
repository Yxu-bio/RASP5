suppressPackageStartupMessages(library(ape))
suppressPackageStartupMessages(library(phytools))
suppressPackageStartupMessages(library(jsonlite))
options(digits = 17)
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1) stop("Expected one versioned request JSON path.")
request <- fromJSON(args[[1]], simplifyVector = FALSE)
if (!identical(request$format, "rasp5-trait-history-request") || request$version != 1L)
    stop("Unknown trait-history request format or version.")
tree <- reorder.phylo(read.tree(request$tree), "cladewise")
traits <- read.csv(request$traits, stringsAsFactors = FALSE, colClasses = "character",
                   check.names = FALSE, fileEncoding = "UTF-8", na.strings = NULL)
x <- setNames(traits$value, traits$taxon)[tree$tip.label]
if (anyNA(x) || anyDuplicated(tree$tip.label)) stop("Missing or duplicate tip observations.")
write_json <- function(value, path) jsonlite::write_json(
    value, path, auto_unbox = TRUE, pretty = TRUE, digits = NA, null = "null")
if (identical(request$phase, "fit")) {
    set.seed(as.integer(request$config$seed))
    fixed <- !is.null(request$fixed_Q)
    if (fixed) {
        Q <- do.call(rbind, lapply(request$fixed_Q, unlist))
        if (!identical(dim(Q), c(2L, 2L)) || any(!is.finite(Q)) ||
            Q[1,2] <= 0 || Q[2,1] <= 0 || any(abs(rowSums(Q)) > 1e-10) ||
            !identical(sort(unique(unname(x))), c("0", "1")) ||
            request$config$model != "ARD" || request$config$root_prior != "equal")
            stop("Invalid developer fixed-Q request.")
        dimnames(Q) <- list(c("0", "1"), c("0", "1"))
        initial <- list(Q = Q, logL = NULL)
    } else {
        initial <- make.simmap(tree, x, model = request$config$model, nsim = 1,
                           Q = "empirical", pi = request$config$root_prior,
                           tol = 0, message = FALSE)
        tree <- initial
    }
    conditional <- phytools::fitMk(tree, x, model = request$config$model,
        fixedQ = initial$Q, pi = request$config$root_prior, output.liks = FALSE)
    conditional_logL <- as.numeric(logLik(conditional))
    if (!is.finite(conditional_logL))
        stop(paste("The fitted Q has a non-finite conditional likelihood under root prior",
            request$config$root_prior,
            "(stationary priors can be degenerate for absorbing/reducible Q). Review the model or root prior."))
    n <- Ntip(tree) + tree$Nnode
    root <- setdiff(tree$edge[, 1], tree$edge[, 2])
    distance <- numeric(n)
    for (edge in seq_len(nrow(tree$edge))) {
        parent <- tree$edge[edge, 1]
        child <- tree$edge[edge, 2]
        distance[child] <- distance[parent] + tree$edge.length[edge]
    }
    height <- max(distance[seq_len(Ntip(tree))])
    nodes <- lapply(seq_len(n), function(node) list(
        node = node, label = if (node <= Ntip(tree)) tree$tip.label[node] else "",
        age = height - distance[node]))
    edges <- lapply(seq_len(nrow(tree$edge)), function(edge) list(
        edge = edge, parent = tree$edge[edge, 1], child = tree$edge[edge, 2],
        length = tree$edge.length[edge]))
    fit <- list(tree = tree, x = x, Q = initial$Q, config = request$config)
    saveRDS(fit, "fit.rds", version = 2)
    write_json(list(format = "rasp5-trait-history-fit", version = 1,
        backend = "phytools::make.simmap", phytools_version = as.character(packageVersion("phytools")),
        ape_version = as.character(packageVersion("ape")), r_version = as.character(getRversion()),
        root = root, height = height, nodes = nodes, edges = edges,
        states = as.list(colnames(initial$Q)),
        Q = lapply(seq_len(nrow(initial$Q)), function(i) as.list(unname(initial$Q[i, ]))),
        log_likelihood = conditional_logL, rate_fit_log_likelihood = initial$logL,
        config = request$config, root_prior = request$config$root_prior,
        uncertainty = if (fixed) "histories_conditional_on_known_Q" else "histories_conditional_on_fitted_Q",
        rate_matrix_mode = if (fixed) "fixed_developer" else "empirical"), "fit.json")
} else if (identical(request$phase, "sample")) {
    fit <- readRDS("fit.rds")
    samples <- request$samples
    maps <- vector("list", length(samples))
    exported <- vector("list", length(samples))
    progress_file <- paste0(request$chunk, ".progress")
    for (index in seq_along(samples)) {
        spec <- samples[[index]]
        set.seed(as.integer(spec$seed))
        mapped <- make.simmap(fit$tree, fit$x, model = fit$config$model, nsim = 1,
                              Q = fit$Q, pi = fit$config$root_prior, tol = 0, message = FALSE)
        if (!identical(mapped$edge, fit$tree$edge)) stop("Native edge order changed during sampling.")
        maps[[index]] <- mapped
        exported[[index]] <- list(sample = spec$sample, seed = spec$seed,
            log_likelihood = mapped$logL,
            maps = lapply(mapped$maps, function(segments) lapply(seq_along(segments), function(i)
                list(state = match(names(segments)[i], colnames(fit$Q)), duration = unname(segments[i])))))
        cat(spec$sample, "\n", file = progress_file, append = TRUE)
    }
    names(maps) <- vapply(samples, function(spec) as.character(spec$sample), "")
    saveRDS(maps, paste0(request$chunk, ".rds"), version = 2)
    write_json(list(format = "rasp5-trait-history-chunk", version = 1, samples = exported),
               paste0(request$chunk, ".json"))
} else stop("Unknown trait-history phase.")
