# Independent reference: the installed phytools occupancy/D implementation.
args <- commandArgs(trailingOnly=TRUE)
suppressPackageStartupMessages(library(phytools))
suppressPackageStartupMessages(library(jsonlite))
x <- fromJSON(args[1], simplifyVector=FALSE)
for (case in x$cases) {
  build <- function(key) {
    edges <- do.call(rbind, lapply(case$edges, function(e) c(e$parent, e$child)))
    maps <- lapply(case$edges, function(e) {
      values <- e[[key]]
      setNames(vapply(values, function(v) v$duration, numeric(1)),
               vapply(values, function(v) v$state, character(1)))
    })
    # Zero-duration endpoints have no occupancy; native overlap skips them.
    maps <- lapply(maps, function(m) m[m > 0])
    states <- unlist(case[[if (key == "x") "xs" else "ys"]])
    mapped <- matrix(0, length(maps), length(states), dimnames=list(NULL, states))
    for (i in seq_along(maps)) for (s in names(maps[[i]]))
      mapped[i,s] <- sum(maps[[i]][names(maps[[i]]) == s])
    structure(list(edge=edges, edge.length=rowSums(mapped), maps=maps,
      mapped.edge=mapped, tip.label=unlist(x$tips), Nnode=length(unique(edges[,1]))),
      class=c("simmap", "phylo"), map.order="right-to-left")
  }
  a <- build("x")
  b <- build("y")
  actual <- phytools:::calcD(list(a), list(b))
  stopifnot(abs(actual$E_DX - case$D) < 1e-10)
  expected <- do.call(rbind, lapply(case$departure, unlist))
  dimnames(expected) <- list(unlist(case$xs), unlist(case$ys))
  observed <- actual$E_Dij
  stopifnot(max(abs(observed - expected[rownames(observed), colnames(observed), drop=FALSE])) < 1e-10)
}
cat("PASS:", length(x$cases), "real pairs match phytools Map.Overlap/calcD\n")
