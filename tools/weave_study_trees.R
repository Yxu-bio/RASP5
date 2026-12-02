args <- commandArgs(trailingOnly=TRUE)
if (length(args) != 3L) stop("Expected output directory, tip count, outer count")
suppressPackageStartupMessages(library(phytools))
out <- args[[1]]
n <- as.integer(args[[2]])
outer <- as.integer(args[[3]])
stopifnot(n == 100L, outer >= 1L, outer <= 1000L)
RNGkind("Mersenne-Twister", "Inversion", "Rejection")
rows <- vector("list", outer)
for (i in seq_len(outer)) {
    seed <- 26000000L + n * 1000L + i
    set.seed(seed)
    # Avoid pbtree's default low-precision write.tree/read.tree round trip.
    tree <- phytools::pbtree(n=n, scale=3, ape=FALSE)
    tree$tip.label <- paste0("t", seq_len(n))
    stopifnot(ape::Ntip(tree) == n, ape::is.rooted(tree),
              ape::is.binary(tree), ape::is.ultrametric(tree),
              all(is.finite(tree$edge.length)), all(tree$edge.length > 0),
              abs(max(ape::node.depth.edgelength(tree)) - 3) < 1e-10)
    file <- sprintf("tree-%04d.nwk", i)
    ape::write.tree(tree, file=file.path(out, file), digits=17)
    back <- ape::read.tree(file.path(out, file))
    stopifnot(ape::Ntip(back) == n, ape::is.ultrametric(back),
              isTRUE(all.equal(tree, back, use.edge.length=TRUE, tolerance=1e-12)))
    rows[[i]] <- data.frame(outer_id=i, seed=seed, tips=n, height=3,
                           total_length=sum(tree$edge.length), file=file)
}
write.table(do.call(rbind, rows), file=file.path(out, "trees.tsv"),
            sep="\t", row.names=FALSE, quote=FALSE)
writeLines(capture.output(sessionInfo()), file.path(out, "tree-session.txt"))
