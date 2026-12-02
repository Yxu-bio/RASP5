args <- commandArgs(trailingOnly=TRUE)
if (length(args) != 1L) stop("Expected one corHMM history request.")
suppressPackageStartupMessages(library(jsonlite))
suppressPackageStartupMessages(library(corHMM))
request <- fromJSON(args[1], simplifyVector=FALSE)
if (!identical(request$format, "rasp5-corhmm-history-request") || request$version != 1L)
    stop("Unknown corHMM history request.")
engine.version <- as.character(packageVersion("corHMM"))
if (engine.version != "2.10.5") stop("RASP requires corHMM 2.10.5.")
source("strict_simmap.R", encoding="UTF-8")
sample.fit <- strict_simmap()
write <- function(data, file) write_json(data, file, auto_unbox=TRUE, pretty=TRUE, digits=NA, null="null")
fit <- readRDS("source/fit.rds")
saved <- fromJSON("source/corhmm_result.json", simplifyVector=FALSE)
if (!identical(saved$backend_version, engine.version) || saved$version != 2L ||
    !inherits(fit, "corhmm")) stop("Only a saved fit from the current corHMM engine can be sampled.")
config <- saved$config
labels <- unlist(fromJSON("source/states.json", simplifyVector=FALSE), use.names=FALSE)
dat <- read.csv("source/traits.csv", colClasses="character", check.names=FALSE,
                fileEncoding="UTF-8", na.strings=NULL)
original <- ape::read.tree("source/tree.nwk")
phy <- fit$phy
q <- fit$solution
q[is.na(q)] <- 0
diag(q) <- 0
diag(q) <- -rowSums(q)
saved.q <- do.call(rbind, lapply(saved$Q, unlist))
if (!isTRUE(all.equal(unname(q), unname(saved.q), tolerance=1e-13)) ||
    !isTRUE(all.equal(as.numeric(fit$loglik), saved$log_likelihood, tolerance=1e-13)))
    stop("Saved corHMM fit and Q/likelihood metadata disagree.")
if (!identical(dim(fit$data), dim(dat)) ||
    any(vapply(seq_len(ncol(dat)), function(i) !identical(as.character(fit$data[,i]), as.character(dat[,i])), TRUE)))
    stop("Saved corHMM fit and tip observations disagree.")
offset <- if(any(original$edge.length <= .Machine$double.eps)) sqrt(.Machine$double.eps) else 0
if (!identical(saved$branch_length_policy, "offset_all_if_any_at_machine_epsilon") ||
    !isTRUE(all.equal(offset, saved$branch_length_offset, tolerance=1e-13)) ||
    saved$adjusted_branch_count != (if(offset > 0) nrow(original$edge) else 0L))
    stop("Saved corHMM branch adjustment differs from the original tree.")
original$edge.length <- original$edge.length + offset
if (!isTRUE(all.equal(phy, original, use.edge.length=TRUE, use.tip.label=TRUE, tolerance=1e-12)))
    stop("Saved corHMM effective tree differs from its input and branch policy.")
dictionary <- saved$dictionary
if (!identical(colnames(fit$solution), vapply(dictionary, function(x) x$native, "")))
    stop("Saved corHMM fit and state dictionary disagree.")
native.names <- colnames(fit$solution)
root.prior <- if (!is.null(saved$root_prior_weights)) unlist(saved$root_prior_weights) else config$root_prior
if (!isTRUE(all.equal(unname(fit$root.p), unname(root.prior), tolerance=1e-13)))
    stop("Saved corHMM native fit and effective root prior disagree.")
allowed <- setNames(lapply(seq_len(nrow(fit$data.legend)), function(i) {
    code <- as.character(fit$data.legend[i,2])
    ids <- if(code == "?") seq_along(labels) else as.integer(strsplit(code, "&", fixed=TRUE)[[1]])
    if(anyNA(ids)) stop("Unknown native ambiguous observation encoding.")
    as.list(vapply(ids, function(j) dictionary[[j]]$state, 1L))
}), as.character(fit$data.legend[,1]))
if (identical(request$phase, "prepare")) {
    conditional <- corHMM:::getConditionalNodeLik(phy, corHMM:::getSimmapFitData(fit), q,
        fit$rate.cat, root.prior, collapse=FALSE)
    if (any(!is.finite(conditional$node.states)) || any(conditional$node.states < 0) ||
        any(rowSums(conditional$node.states) <= 0)) stop("Invalid corHMM node conditioning probabilities.")
    depths <- ape::node.depth.edgelength(phy)
    height <- max(depths[seq_along(phy$tip.label)])
    root <- setdiff(phy$edge[,1], phy$edge[,2])
    if (length(root) != 1L || height <= 0) stop("Invalid corHMM history tree.")
    nodes <- lapply(seq_along(depths), function(i) list(node=i,
        label=if (i <= length(phy$tip.label)) phy$tip.label[i] else "", age=height-depths[i]))
    edges <- lapply(seq_len(nrow(phy$edge)), function(i)
        list(edge=i, parent=phy$edge[i,1], child=phy$edge[i,2], length=phy$edge.length[i]))
    joint <- lapply(seq_along(dictionary), function(i) {
        d <- dictionary[[i]]
        list(state=i, observed_state=d$state, category=d$category,
             label=sprintf("%s [R%d]", labels[d$state], d$category), native=native.names[i])
    })
    ape::write.tree(phy, "tree.nwk", digits=17)
    write.csv(data.frame(taxon=dat$taxon, value=vapply(dat$taxon, function(t) paste(labels[unlist(allowed[[t]])],collapse=" & "), "")), "traits.csv", row.names=FALSE,
              fileEncoding="UTF-8")
    write(list(format="rasp5-corhmm-history-fit", version=1L, backend="corHMM::makeSimmap",
        backend_version=as.character(packageVersion("corHMM")), r_version=R.version.string,
        fit_config=config, log_likelihood=fit$loglik, Q=saved$Q, dictionary=joint,
        observed_labels=as.list(labels), allowed_observations=allowed, root_prior=config$root_prior,
        sampling_root_prior=if (is.numeric(root.prior)) as.list(root.prior) else root.prior,
        root=root, height=height, nodes=nodes, edges=edges,
        branch_length_policy=saved$branch_length_policy, branch_length_offset=offset,
        adjusted_branch_count=saved$adjusted_branch_count, conditioning="saved_native_fit",
        sampling_method="rejection", fallback_policy="fail_without_substitution"), "fit.json")
} else if (identical(request$phase, "sample")) {
    sampled <- list()
    raw <- list()
    for (spec in request$samples) {
        set.seed(spec$seed)
        mapped <- tryCatch(sample.fit(model=fit, nSim=1L, nCores=1L, method="rejection",
            max.attempt=request$config$max_attempt)[[1]],
            error=function(e) {
                write(list(format="rasp5-corhmm-history-failure", version=1L, status="failed",
                    code=if (inherits(e, "corhmm_attempt_limit")) "sampling_step_limit" else "native_error",
                    sample=spec$sample, seed=spec$seed, max_attempt=request$config$max_attempt,
                    message=conditionMessage(e)), paste0(request$chunk, ".failure.json"))
                stop(e)
            })
        if (!identical(mapped$edge, phy$edge) || !identical(mapped$edge.length, phy$edge.length) ||
            !identical(colnames(mapped$Q), native.names) || !identical(colnames(mapped$mapped.edge), native.names))
            stop("Native history topology or state order changed.")
        maps <- lapply(mapped$maps, function(segment) {
            ids <- match(names(segment), native.names)
            if (anyNA(ids) || any(!is.finite(segment)) || any(segment < 0)) stop("Invalid native state intervals.")
            lapply(seq_along(segment), function(i) list(state=ids[i], duration=unname(segment[i])))
        })
        sampled[[length(sampled)+1L]] <- mapped
        raw[[length(raw)+1L]] <- list(sample=spec$sample, seed=spec$seed,
            log_likelihood=fit$loglik, maps=maps)
        cat(spec$sample, "\n", file=paste0(request$chunk, ".progress"), append=TRUE)
    }
    saveRDS(sampled, paste0(request$chunk, ".rds"))
    write(list(format="rasp5-corhmm-history-chunk", version=1L, status="complete", samples=raw),
          paste0(request$chunk, ".json"))
} else stop("Unknown corHMM history phase.")
