# Independent draw replay for corrected endpoint-proximity sampling.
library(phytools)
library(jsonlite)
request <- fromJSON(commandArgs(trailingOnly = TRUE)[1], simplifyVector = FALSE)
stopifnot(request$config$split_method == "gradual_corrected")
tree <- read.tree(request$tree)
traits <- read.csv(request$traits, colClasses = c("character", "numeric"))
tip <- setNames(traits$value, traits$taxon)[tree$tip.label]
values <- c(tip, as.numeric(fastAnc(tree, tip)))
heights <- nodeHeights(tree)
ages <- max(heights) + request$config$youngest_tip_age - heights
branches <- read.csv(request$branches)
desc <- function(node) if (node <= Ntip(tree)) tree$tip.label[node] else
  unlist(lapply(tree$edge[tree$edge[, 1] == node, 2], desc), use.names = FALSE)
keys <- vapply(tree$edge[, 2], function(node)
  paste(sort(enc2utf8(desc(node)), method = "radix"), collapse = "|"), "")
mapping <- match(keys, branches$clade)
groups <- branches$group[mapping]
enabled <- branches$enabled[mapping] == 1
saved <- read.delim(request$output)
position <- 0L
selections <- list()
error <- 0
set.seed(request$seed)
for (time in unlist(request$times)) {
  tolerance <- 8 * .Machine$double.eps * max(abs(ages), abs(time), .Machine$double.xmin)
  crossed <- which(enabled & ages[, 1] + tolerance >= time & ages[, 2] - tolerance <= time)
  n <- length(crossed)
  if (n < 2) next
  for (b in if (n >= 5) n:5 else n) for (replicate in seq_len(request$config$bootstrap_count)) {
    boot <- sample(seq_len(n), b, replace = TRUE)
    chosen <- integer(b)
    for (i in seq_len(b)) {
      edge <- crossed[boot[i]]
      # Probability of the ancestor is one at the ancestor and zero at the descendant.
      ancestor_probability <- (time - ages[edge, 2]) / (ages[edge, 1] - ages[edge, 2])
      ancestor_probability <- max(0, min(1, ancestor_probability))
      chosen[i] <- sample(tree$edge[edge, ], 1, prob = c(ancestor_probability, 1 - ancestor_probability))
      sample(tree$edge[edge, ], 1) # Preserve the documented interleaved equal-split draw.
    }
    y <- values[chosen]
    split_y <- split(y, groups[crossed[boot]])
    within <- sum(vapply(split_y, function(g) sum((g - mean(g))^2), 0.0)) / (b - 1)
    between <- sum(vapply(split_y, function(g) length(g) * (mean(g) - mean(y))^2, 0.0)) / (b - 1)
    position <- position + 1L
    error <- max(error, abs(saved$total[position] - var(y)),
      abs(saved$within[position] - within), abs(saved$between[position] - between))
    selections[[position]] <- data.frame(time = time, branch_id = crossed[boot], selected_node = chosen)
  }
}
stopifnot(position == nrow(saved), error < 1e-10)
draws <- do.call(rbind, selections)
expected <- aggregate(rep(1, nrow(draws)), draws, sum)
names(expected)[4] <- "frequency"
actual <- read.delim(request$slice_samples)
key <- function(d) paste(formatC(d$time, digits = 17, format = "g"), d$branch_id, d$selected_node, sep = "|")
stopifnot(nrow(actual) == nrow(expected), setequal(key(actual), key(expected)),
  all(actual$frequency == expected$frequency[match(key(actual), key(expected))]))
at_ancestor <- abs(actual$time - ages[actual$branch_id, 1]) < 1e-12
at_descendant <- abs(actual$time - ages[actual$branch_id, 2]) < 1e-12
stopifnot(any(at_ancestor), any(at_descendant),
  all(actual$selected_node[at_ancestor] == tree$edge[actual$branch_id[at_ancestor], 1]),
  all(actual$selected_node[at_descendant] == tree$edge[actual$branch_id[at_descendant], 2]))
cat(sprintf("PASS: %d proximity-weighted draws and all endpoint frequencies; exact boundaries; max ANOVA error %.17g\n",
            position, error))
