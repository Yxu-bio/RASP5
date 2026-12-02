# Run only the deposited disparity function, not the authors' full analysis.
args <- commandArgs(trailingOnly = TRUE)
library(phytools)
library(jsonlite)
request <- fromJSON(args[1], simplifyVector = FALSE)
expressions <- parse(args[2], encoding = "UTF-8")
name <- "disparity_analyses_with_gradual_equal_split"
found <- Filter(function(expr) is.call(expr) && identical(expr[[1]], as.name("<-")) &&
                 identical(expr[[2]], as.name(name)), as.list(expressions))
stopifnot(length(found) == 1L)
eval(found[[1]])
tree <- read.tree(request$tree)
traits <- read.csv(request$traits)
x <- setNames(traits$value, traits$taxon)[tree$tip.label]
anc <- fastAnc(tree, x)
values <- c(x, anc)
names(values) <- as.character(seq_along(values))
saved <- read.delim(request$nodes)
stopifnot(max(abs(saved$value - values[as.character(saved$node)])) < 1e-10)
heights <- nodeHeights(tree)
node_age <- cbind(as.vector(tree$edge), as.vector(max(heights) - heights))
node_age <- unique(data.frame(node = node_age[, 1], time = node_age[, 2]))
full <- data.frame(node_ID = seq_along(values), continuous = as.numeric(values))
times <- unlist(request$times)
set.seed(request$seed)
reference <- disparity_analyses_with_gradual_equal_split(tree, node_age, full,
              request$config$youngest_tip_age, times, request$config$bootstrap_count)
field <- if (request$config$split_method == "gradual") "gradual_summary" else "equal_summary"
expected <- reference[[field]]
actual <- read.delim(request$output)
stopifnot(isTRUE(all.equal(actual$time, expected$time_slice_marker)))
stopifnot(length(actual$total) == length(expected$variance_trait))
error <- max(abs(actual$total - expected$variance_trait))
stopifnot(error < 1e-10)
# Independently reconstruct the draws and apply base R's weighted ANOVA identity.
branches <- read.csv(request$branches)
desc <- function(node) if (node <= length(x)) tree$tip.label[node] else
    unlist(lapply(tree$edge[tree$edge[,1] == node, 2], desc), use.names = FALSE)
keys <- vapply(tree$edge[,2], function(node) paste(sort(desc(node)), collapse = "|"), "")
labels <- branches$group[match(keys, branches$clade)]
ages <- max(heights) + request$config$youngest_tip_age - heights
set.seed(request$seed)
position <- 0L
max_decomposition_error <- 0
for (t in times) {
  crossed <- which(ages[,1] >= t & ages[,2] <= t)
  n <- length(crossed)
  for (b in if (n >= 5L) n:5L else n) for (r in seq_len(request$config$bootstrap_count)) {
    sampled <- sample(seq_len(n), b, replace = TRUE)
    gradual <- equal <- integer(b)
    for (p in seq_len(b)) {
      k <- crossed[sampled[p]]
      weights <- c(ages[k,1] - t, t - ages[k,2]) / tree$edge.length[k]
      gradual[p] <- sample(tree$edge[k,], 1, prob = weights)
      equal[p] <- sample(tree$edge[k,], 1)
    }
    y <- values[as.character(if (request$config$split_method == "gradual") gradual else equal)]
    g <- labels[crossed[sampled]]
    split_y <- split(y, g)
    within <- sum(vapply(split_y, function(z) sum((z - mean(z))^2), 0.0)) / (b - 1)
    between <- sum(vapply(split_y, function(z) length(z)*(mean(z) - mean(y))^2, 0.0)) / (b - 1)
    position <- position + 1L
    max_decomposition_error <- max(max_decomposition_error, abs(within - actual$within[position]),
                                  abs(between - actual$between[position]))
  }
}
stopifnot(max_decomposition_error < 1e-10)
cat(sprintf("PASS: %d paper-matched replicates; max variance error %.17g; decomposition error %.17g\n",
            nrow(actual), error, max_decomposition_error))
