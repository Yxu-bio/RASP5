args <- commandArgs(trailingOnly=TRUE)
if (length(args) != 1L) stop("Expected one corHMM request JSON path.")
suppressPackageStartupMessages(library(jsonlite))
request <- fromJSON(args[1], simplifyVector=FALSE)
if (!identical(request$format, "rasp5-corhmm-request") || request$version != 2L)
    stop("Unsupported corHMM request format.")
suppressPackageStartupMessages(library(corHMM))
if (as.character(packageVersion("corHMM")) != "2.10.5")
    stop("RASP requires corHMM 2.10.5. No other engine will be used.")
config <- request$config
if(isTRUE(config$lewis_ascertainment)) stop("Lewis ascertainment correction is unavailable in corHMM 2.10.5.")
if(length(config$fixed_nodes) && (config$rate_categories != 1L || config$node_method != "none"))
    stop("Fixed nodes require one rate category and None (fit only).")
phy <- ape::read.tree(request$tree)
dat <- read.csv(request$traits, colClasses="character", check.names=FALSE,
                fileEncoding="UTF-8", na.strings=NULL)
state.info <- corHMM::getStateMat4Dat(dat, model=config$model, collapse=config$collapse,
                                  indep=identical(config$dependence, "independent"))
legend <- colnames(state.info$rate.mat)
# In 2.10.5 $legend names the characters, not the states. Matrix dimnames
# give the actual order used by native fitting and by the index constraints.
code.order <- match(legend, chartr("_", "|", unlist(request$encoding$codes)))
if (!identical(legend, rownames(state.info$rate.mat)) || anyNA(code.order) ||
    !setequal(code.order, seq_along(request$encoding$codes)) || anyDuplicated(code.order))
    stop("Native state dictionary differs from encoded observations.")
n.states <- length(legend) * config$rate_categories
joint.order <- unlist(lapply(seq_len(config$rate_categories), function(i) code.order+(i-1L)*length(legend)))
category <- rep(seq_len(config$rate_categories), each=length(legend))
native.names <- rep(legend, config$rate_categories)
if (config$rate_categories > 1L) native.names <- paste0("R", category, " ", native.names)
if(length(config$fixed_nodes)) {
    phy$node.label <- rep(NA_integer_,phy$Nnode)
    descendants <- function(n) if(n<=length(phy$tip.label)) phy$tip.label[n] else unlist(lapply(phy$edge[phy$edge[,1]==n,2],descendants))
    for(constraint in config$fixed_nodes) {
        hits <- which(vapply(seq_len(phy$Nnode),function(i) setequal(descendants(i+length(phy$tip.label)),unlist(constraint$taxa)),TRUE))
        if(length(hits)!=1L) stop("Fixed node is not an exact clade.")
        phy$node.label[hits] <- match(constraint$state,joint.order)
    }
}
rate.mat <- NULL
active.indices <- NULL
if (identical(config$dependence, "independent")) {
    rate.mat <- state.info$rate.mat
    used <- !is.na(rate.mat) & rate.mat > 0
    active.indices <- sort(unique(rate.mat[used]))
    if (!length(active.indices)) stop("The selected independent model has no allowed transitions.")
    rate.mat[used] <- match(rate.mat[used], active.indices)
}
if (identical(config$dependence, "custom")) {
    rate.mat <- do.call(rbind, lapply(config$rate_matrix, unlist))
    if (!all(dim(rate.mat) == n.states)) stop("Custom rate matrix dimension differs from observed/hidden state space.")
    rate.mat <- rate.mat[joint.order,joint.order,drop=FALSE]
    dimnames(rate.mat) <- list(native.names, native.names)
}
native.index <- if (is.null(rate.mat)) corHMM:::rate.cat.set.corHMM.JDB(phy, dat,
    rate.cat=config$rate_categories, ntraits=length(legend), model=config$model,
    rate.mat=NULL, collapse=config$collapse)$index.matrix else rate.mat
np <- max(native.index, na.rm=TRUE)
fixed <- if(length(config$fixed_rates)) unlist(config$fixed_rates) else NULL
initial <- if(length(config$initial_rates)) unlist(config$initial_rates) else NULL
if ((!is.null(fixed) && length(fixed) != np) || (!is.null(initial) && !length(initial) %in% c(1L,np)))
    stop(sprintf("Expected %d fixed rates, or 1/%d initial rates in parameter-index order.",np,np))
root.prior <- config$root_prior
if (identical(root.prior, "equal")) {
    root.prior <- rep(1 / n.states, n.states)
}
if (identical(root.prior,"custom")) {
    root.prior <- unlist(config$root_weights)
    if(length(root.prior) != n.states) stop("Custom root vector has the wrong dimension.")
    root.prior <- root.prior[joint.order]
    if (any(!is.finite(root.prior)) || any(root.prior < 0) || abs(sum(root.prior)-1) > 1e-10)
        stop("Custom root weights must be a probability vector.")
}
if (!setequal(phy$tip.label, dat$taxon) || anyDuplicated(dat$taxon))
    stop("corHMM input taxa do not match.")
set.seed(request$seed)
warnings <- character()
fit <- withCallingHandlers(corHMM::corHMM(phy=phy, data=dat,
    rate.cat=config$rate_categories, model=config$model,
    node.states=config$node_method, get.tip.states=TRUE, root.p=root.prior,
    rate.mat=rate.mat, p=fixed, ip=initial,
    fixed.nodes=length(config$fixed_nodes)>0L,
    nstarts=1L, n.cores=1L, collapse=config$collapse,
    lewis.asc.bias=config$lewis_ascertainment,
    lower.bound=config$lower_bound, upper.bound=config$upper_bound,
    opts=list(algorithm="NLOPT_LN_SBPLX", maxeval=config$max_evaluations,
              ftol_rel=config$relative_tolerance)),
    warning=function(w) { warnings <<- c(warnings, conditionMessage(w)); invokeRestart("muffleWarning") })
if (length(fit$loglik)==1L && identical(as.numeric(fit$loglik), -1e6) &&
    !is.null(fixed) && is.null(rate.mat) && config$rate_categories > 1L)
    stop("Native corHMM rejected the fixed rates. Check its required hidden-category rate order and the enabled transitions.")
if (length(fit$loglik) != 1L || !is.finite(fit$loglik) || fit$loglik == -1e6)
    stop("corHMM did not produce a valid likelihood.")
probabilities <- fit$states
if (config$node_method == "joint") {
    chosen <- as.integer(fit$states)
    if(length(chosen) != phy$Nnode || anyNA(chosen) || any(chosen < 1 | chosen > n.states)) stop("Invalid joint ancestral assignments.")
    probabilities <- matrix(0, phy$Nnode, n.states)
    probabilities[cbind(seq_len(phy$Nnode), chosen)] <- 1
}
if (config$node_method != "none" && (!is.matrix(probabilities) || nrow(probabilities) != phy$Nnode ||
    any(!is.finite(probabilities)) || any(probabilities < 0) ||
    any(abs(rowSums(probabilities) - 1) > 1e-6)))
    stop("corHMM returned invalid ancestral probabilities.")
if (!identical(colnames(fit$solution), native.names) ||
    !identical(rownames(fit$solution), native.names) ||
    (is.matrix(fit$states) && config$node_method != "joint" && !identical(colnames(fit$states), native.names)))
    stop("Native fitted state order differs from the input rate matrix.")
dictionary <- lapply(seq_along(native.names), function(i)
    list(native=native.names[i], state=rep(code.order, config$rate_categories)[i], category=category[i]))
for (i in seq_len(nrow(fit$data.legend))) {
    code <- as.character(fit$data.legend[i,2])
    ids <- if(code == "?") seq_along(legend) else as.integer(strsplit(code, "&", fixed=TRUE)[[1]])
    expected <- unlist(request$encoding$observations[[as.character(fit$data.legend[i,1])]])
    if (!length(expected) || !setequal(code.order[ids], expected))
        stop("Native fitted tip-state coding differs from the requested observations.")
}
tips <- function(node) {
    if (node <= length(fit$phy$tip.label)) return(fit$phy$tip.label[node])
    unlist(lapply(fit$phy$edge[fit$phy$edge[,1] == node,2], tips), use.names=FALSE)
}
nodes <- if(config$node_method == "none") list() else lapply(seq_len(fit$phy$Nnode), function(i)
    list(ape_node=length(fit$phy$tip.label)+i,
         taxa=as.list(tips(length(fit$phy$tip.label)+i)),
         probabilities=as.list(unname(probabilities[i,]))))
np <- if(is.null(fixed)) max(fit$index.mat, na.rm=TRUE) else 0L
denominator <- length(phy$tip.label) - np - 1
rates <- fit$solution
rates[is.na(rates)] <- 0
diag(rates) <- -rowSums(rates)
saveRDS(fit, request$fit_rds)
output <- list(format="rasp5-corhmm-result", version=2L, status="completed",
    backend="corHMM", backend_version=as.character(packageVersion("corHMM")),
    R_version=R.version.string, config=config, seed=request$seed,
    log_likelihood=fit$loglik, parameters=np, AIC=-2*fit$loglik+2*np,
    AICc=if (denominator > 0) -2*fit$loglik+2*np+2*np*(np+1)/denominator else NULL,
    native_AIC=fit$AIC, native_AICc=if(is.finite(fit$AICc)) fit$AICc else NULL,
    optimization_converged=NULL, optimization_status=if(is.null(fixed)) "not_reported_by_engine" else "not_applicable_fixed_rates",
    parameter_indices=lapply(seq_len(nrow(fit$index.mat)), function(i) as.list(unname(replace(fit$index.mat[i,],is.na(fit$index.mat[i,]),0)))),
    native_active_rate_indices=if(is.null(active.indices)) NULL else as.list(active.indices),
    encoding=request$encoding,
    tip_probabilities=if(is.matrix(fit$tip.states)) lapply(seq_len(nrow(fit$tip.states)), function(i)
        list(taxon=rownames(fit$tip.states)[i], values=as.list(unname(fit$tip.states[i,])))) else list(),
    root_prior_weights=if (is.numeric(fit$root.p)) as.list(fit$root.p) else NULL,
    dictionary=dictionary, nodes=nodes,
    Q=lapply(seq_len(nrow(rates)), function(i) as.list(unname(rates[i,]))),
    branch_length_policy="offset_all_if_any_at_machine_epsilon",
    branch_length_offset=if(any(phy$edge.length <= .Machine$double.eps)) sqrt(.Machine$double.eps) else 0,
    adjusted_branch_count=if(any(phy$edge.length <= .Machine$double.eps)) length(phy$edge.length) else 0L,
    reconstruction_branch_floor=if(config$node_method != "none") 1e-5 else NULL,
    warnings=as.list(unique(warnings)))
write_json(output, request$output, auto_unbox=TRUE, pretty=TRUE, digits=NA, null="null")
