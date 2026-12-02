args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args) == 1L, dir.create(args[1], recursive=TRUE))
suppressPackageStartupMessages(library(corHMM))
stopifnot(as.character(packageVersion("corHMM")) == "2.10.5")
phy <- ape::read.tree(text="(((a:1,b:1):1,(c:1,d:1):1):1,((e:1,f:1):1,(g:1,h:1):1):1);")
phy <- ape::reorder.phylo(phy, "postorder")
root <- length(phy$tip.label)+1L

# An independent pruning calculation. Tip evidence comes from the input
# labels, not corHMM's recoding or its likelihood routines.
prune <- function(Q, tip.codes, prior) {
    labels <- sub("^R[0-9]+ ", "", colnames(Q))
    down <- up <- matrix(0, root-1L+phy$Nnode, nrow(Q))
    for (i in seq_along(tip.codes)) down[i,] <- labels == tip.codes[i]
    P <- lapply(phy$edge.length, function(t) expm::expm(Q*t))
    messages <- matrix(0, nrow(phy$edge), nrow(Q))
    parents <- unique(phy$edge[,1])
    for (node in parents) {
        edges <- which(phy$edge[,1] == node)
        for (e in edges) messages[e,] <- P[[e]] %*% down[phy$edge[e,2],]
        down[node,] <- apply(messages[edges,,drop=FALSE], 2, prod)
    }
    up[root,] <- prior
    for (node in rev(parents)) {
        edges <- which(phy$edge[,1] == node)
        for (e in edges) up[phy$edge[e,2],] <- t(P[[e]]) %*%
            (up[node,] * apply(messages[setdiff(edges,e),,drop=FALSE], 2, prod))
    }
    post <- up * down
    list(lnL=log(sum(down[root,]*prior)), posterior=post/rowSums(post))
}
max.ll <- max.node <- 0
for (missing in c("1|2","2|2")) {
    codes <- rep(setdiff(c("1|1","2|1","1|2","2|2"),missing), length.out=8)
    dat <- data.frame(taxon=phy$tip.label, X=substr(codes,1,1), Y=substr(codes,3,3))
    for (cats in 1:2) for (model in c("ER","SYM","ARD")) {
        index <- corHMM:::rate.cat.set.corHMM.JDB(phy,dat,cats,4,model,collapse=FALSE)$index.matrix
        prior <- seq_len(4*cats); prior <- prior/sum(prior)
        # The default model requires the first within-category rate in R1 >= R2.
        p <- .10+.01*seq_len(max(index,na.rm=TRUE))
        if(cats > 1) p <- rev(p)
        fit <- corHMM(phy,dat,cats,model=model,root.p=prior,collapse=FALSE,node.states="marginal",
            get.tip.states=TRUE,p=p)
        stopifnot(fit$loglik > -999999)
        Q <- fit$solution; Q[is.na(Q)] <- 0; diag(Q) <- 0; diag(Q) <- -rowSums(Q)
        ref <- prune(Q,codes,prior)
        max.ll <- max(max.ll,abs(fit$loglik-ref$lnL))
        max.node <- max(max.node,abs(fit$states-ref$posterior[root:nrow(ref$posterior),]))
        cond <- corHMM:::getConditionalNodeLik(fit$phy, corHMM:::getSimmapFitData(fit), Q, cats, prior, collapse=FALSE)$node.states[1,]
        stopifnot(max(abs(cond/sum(cond)-ref$posterior[root,]))<1e-9)
        set.seed(41)
        s <- makeSimmap(model=fit)[[1]]
        stopifnot(identical(colnames(s$mapped.edge),colnames(Q)), ncol(fit$tip.states)==4*cats)
    }
}
stopifnot(max.ll < 1e-9, max.node < 1e-8)
dat <- data.frame(taxon=phy$tip.label, X=rep(1:6,length.out=8))
Q <- matrix(0,12,12)
Q[1:6,1:6] <- Q[7:12,7:12] <- .2
diag(Q) <- 0; diag(Q) <- -rowSums(Q)
names <- paste(rep(c("R1","R2"),each=6), rep(1:6,2))
dimnames(Q) <- list(names,names)
set.seed(83)
map <- makeSimmap(phy,dat,Q,2,root.p=c(rep(0,6),rep(1/6,6)))[[1]]
stopifnot(identical(colnames(map$mapped.edge),names), all(map$mapped.edge[,1:6]==0),
    sum(map$mapped.edge[,10])>0)
for(j in 1:12) stopifnot(max(abs(map$mapped.edge[,j] -
    vapply(map$maps,function(x) sum(x[names(x)==names[j]]),0))) < 1e-12)
report <- list(engine=as.character(packageVersion("corHMM")), path=find.package("corHMM"),
    models=12, max_loglik_error=max.ll, max_node_error=max.node,
    checked="numeric roots, missing interior/final combination, and 12 ordered columns including 6 unvisited")

# Keep small, independently calculated witnesses for the disabled native options.
phy <- ape::reorder.phylo(ape::read.tree(text="((a:0.4,b:0.7):0.6,(c:0.5,d:0.9):0.8);"), "postorder")
root <- 5L
codes <- c("1","2","1","1")
dat <- data.frame(taxon=phy$tip.label,X=codes)
Q <- matrix(c(-.35,.35,.35,-.35),2,dimnames=list(c("1","2"),c("1","2")))
prior <- c(.5,.5)
unconditional <- prune(Q,codes,prior)$lnL
p.variable <- 1-sum(vapply(c("1","2"),function(code) exp(prune(Q,rep(code,4),prior)$lnL),0))
corrected <- unconditional-log(p.variable)
native <- function(..., tree=phy, categories=1L, rates=.35, weights=prior)
    corHMM(tree,dat,categories,model="ER",p=rates,root.p=weights,verbose=FALSE,...)
with.lewis <- native(lewis.asc.bias=TRUE,node.states="none")$loglik
stopifnot(abs(unconditional-native(node.states="none")$loglik)<1e-12, corrected>unconditional, with.lewis<unconditional)
clamped <- phy
clamped$node.label <- c(1L,NA_integer_,NA_integer_)
correct <- prune(Q,codes,c(1,0))
fixed.ll <- native(tree=clamped,fixed.nodes=TRUE,node.states="none")$loglik
marginal <- native(tree=clamped,fixed.nodes=TRUE,node.states="marginal")$states
scaled <- native(tree=clamped,fixed.nodes=TRUE,node.states="scaled")$states
witness <- max(abs(correct$posterior[5:7,]-marginal))
stopifnot(abs(fixed.ll-(correct$lnL+log(prior[1])))<1e-12, witness>1e-4, scaled[1,2]>0)
indices <- corHMM:::rate.cat.set.corHMM.JDB(phy,dat,2,2,"ER")$index.matrix
h <- native(tree=clamped,categories=2L,rates=rep(.35,max(indices,na.rm=TRUE)),weights=rep(.25,4),
            fixed.nodes=TRUE,node.states="none")
Q <- h$solution; Q[is.na(Q)] <- 0; diag(Q)<-0; diag(Q)<- -rowSums(Q)
joint.ll <- prune(Q,codes,c(1,0,0,0))$lnL+log(.25)
stopifnot(abs(h$loglik-joint.ll-log(2))<1e-10)
report$guard_evidence <- list(unconditional=unconditional, probability_variable=p.variable,
    correct_variable_tip_lnL=corrected, native_lewis_lnL=with.lewis,
    single_category_fixed_lnL=fixed.ll, marginal_error=witness,
    native_hidden_clamp_loglik_excess=h$loglik-joint.ll)
jsonlite::write_json(report,file.path(args[1],"report.json"),auto_unbox=TRUE,pretty=TRUE,digits=NA)
print(report)
