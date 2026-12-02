args <- commandArgs(trailingOnly=TRUE)
library(jsonlite)
request <- fromJSON(args[1])
library(corHMM)
cfg <- request$config
set.seed(request$seed)
tree <- ape::read.tree(request$tree)
data <- read.csv(request$traits, colClasses="character", na.strings=NULL, fileEncoding="UTF-8")
if ("state" %in% names(data)) data$state <- as.integer(data$state)
root.prior <- cfg$root_prior
collapse <- if(is.null(cfg$collapse)) TRUE else cfg$collapse
info <- getStateMat4Dat(data,model=cfg$model,collapse=collapse,indep=identical(cfg$dependence,"independent"))
states <- colnames(info$rate.mat)
idx <- match(states, chartr("_","|",request$encoding$codes))
stopifnot(!anyNA(idx), !anyDuplicated(idx))
order <- unlist(lapply(seq_len(cfg$rate_categories),function(i) idx+(i-1)*length(idx)))
if(length(cfg$fixed_nodes)) {
    tree$node.label<-rep(NA_integer_,tree$Nnode)
    for(i in seq_len(nrow(cfg$fixed_nodes))) {
        node<-ape::getMRCA(tree,unlist(cfg$fixed_nodes$taxa[[i]]))
        tree$node.label[node-length(tree$tip.label)]<-match(cfg$fixed_nodes$state[i],order)
    }
}
rate.mat <- if(identical(cfg$dependence,"independent")) info$rate.mat else NULL
if(!is.null(rate.mat)){
    active <- sort(unique(rate.mat[!is.na(rate.mat) & rate.mat>0]))
    for(i in seq_along(active)) rate.mat[!is.na(info$rate.mat) & info$rate.mat==active[i]] <- i
}
if(identical(cfg$dependence,"custom")) {
    rate.mat <- cfg$rate_matrix[order,order,drop=FALSE]
    labels <- if(cfg$rate_categories==1) states else unlist(lapply(seq_len(cfg$rate_categories),function(i) paste0("R",i," ",states)))
    dimnames(rate.mat) <- list(labels,labels)
}
if (root.prior %in% c("equal", "flat")) {
    n.states <- length(order)
    root.prior <- rep(1 / n.states, n.states)
}
if(identical(cfg$root_prior,"custom")) {
    root.prior <- cfg$root_weights[order]
}
fit <- corHMM::corHMM(tree, data, rate.cat=cfg$rate_categories, model=cfg$model,
    node.states=if(is.null(cfg$node_method)) "marginal" else cfg$node_method, get.tip.states=TRUE, root.p=root.prior,
    rate.mat=rate.mat, p=if(length(cfg$fixed_rates)) cfg$fixed_rates else NULL,
    fixed.nodes=length(cfg$fixed_nodes)>0,
    ip=if(length(cfg$initial_rates)) cfg$initial_rates else NULL,
    nstarts=1, n.cores=1, collapse=collapse, lower.bound=cfg$lower_bound, upper.bound=cfg$upper_bound,
    lewis.asc.bias=cfg$lewis_ascertainment,
    opts=list(algorithm="NLOPT_LN_SBPLX", maxeval=cfg$max_evaluations, ftol_rel=cfg$relative_tolerance))
saved <- readRDS(request$fit_rds)
if (cfg$root_prior %in% c("equal", "flat")) stopifnot(is.numeric(saved$root.p),
    isTRUE(all.equal(saved$root.p, root.prior, tolerance=1e-15)))
stopifnot(isTRUE(all.equal(fit$loglik, saved$loglik, tolerance=1e-12)),
          isTRUE(all.equal(fit$states, saved$states, tolerance=1e-12)),
          isTRUE(all.equal(fit$solution, saved$solution, tolerance=1e-12)))
cat("Direct corHMM reference agrees: lnL, node probabilities, fitted rates\n")
