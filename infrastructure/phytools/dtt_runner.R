# Time-slicing and rarefaction follow Yu et al. (2026), aeb0801.
# Both gradual variants sample endpoints, not an interpolated trait trajectory.
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1L) stop("DTT requires one request JSON path.")
library(ape)
library(phytools)
library(jsonlite)
request <- fromJSON(args[1], simplifyVector = FALSE)
if (!identical(request$format, "rasp5_dtt_request_v1")) stop("Unsupported DTT request format.")
config <- request$config
if (!config$split_method %in% c("gradual_corrected", "gradual", "equal"))
  stop("Unsupported DTT time-slicing method.")
tree <- read.tree(request$tree)
traits <- read.csv(request$traits, stringsAsFactors = FALSE, check.names = FALSE,
                   fileEncoding = "UTF-8", colClasses = c("character", "numeric"))
x <- setNames(traits$value, traits$taxon)[tree$tip.label]
if (any(!is.finite(x))) stop("DTT requires complete finite trait values.")
heights <- nodeHeights(tree)
ages <- max(heights) + config$youngest_tip_age - heights
descendants <- function(node) {
  if (node <= length(tree$tip.label)) return(tree$tip.label[node])
  unlist(lapply(tree$edge[tree$edge[, 1] == node, 2], descendants), use.names = FALSE)
}
saved_asr <- !is.null(request$reconstruction_format)
if (saved_asr) {
  if (!identical(request$reconstruction_format, "rasp5_dtt_reconstruction_v1"))
    stop("Unsupported saved DTT reconstruction format.")
  supplied <- read.csv(request$reconstruction_nodes, stringsAsFactors = FALSE, check.names = FALSE,
    fileEncoding = "UTF-8", colClasses = c("character", "numeric"))
  internal <- seq.int(Ntip(tree) + 1L, Ntip(tree) + Nnode(tree))
  clades <- vapply(internal, function(node)
    paste(sort(enc2utf8(descendants(node)), method = "radix"), collapse = "|"), "")
  mapping <- match(clades, supplied$clade)
  if (!identical(names(supplied), c("clade", "value")) || anyNA(mapping) ||
      anyDuplicated(supplied$clade) || nrow(supplied) != length(internal) || any(!is.finite(supplied$value)))
    stop("Saved DTT node estimates are incomplete or ambiguous.")
  anc <- setNames(supplied$value[mapping], as.character(internal))
} else anc <- fastAnc(tree, x)
values <- c(x, setNames(as.numeric(anc), names(anc)))
names(values)[seq_along(x)] <- as.character(seq_along(x))
# Match Python's Unicode ordering rather than the user's collation locale.
keys <- vapply(tree$edge[, 2], function(node)
  paste(sort(enc2utf8(descendants(node)), method = "radix"), collapse = "|"), "")
branches <- read.csv(request$branches, stringsAsFactors = FALSE, fileEncoding = "UTF-8",
                     colClasses = c("character", "integer", "integer"))
map <- match(keys, branches$clade)
if (anyNA(map) || anyDuplicated(keys)) stop("DTT branch mapping is incomplete or ambiguous.")
groups <- branches$group[map]
enabled <- branches$enabled[map] == 1L
write.table(data.frame(node = names(values), value = as.numeric(values)), request$nodes,
            sep = "\t", quote = FALSE, row.names = FALSE)
point_count <- 0L
if (!is.null(request$points)) {
  selected_nodes <- sort(unique(as.integer(tree$edge[enabled, ])))
  node_ages <- max(heights) + config$youngest_tip_age - node.depth.edgelength(tree)
  point_groups <- vapply(selected_nodes, function(node) {
    taxa <- descendants(node)
    candidates <- if (config$partition) which(vapply(config$groups,
      function(group) all(taxa %in% unlist(group$taxa)), FALSE)) else integer(0)
    if (!length(candidates)) return(0L)
    sizes <- vapply(config$groups[candidates], function(group) length(group$taxa), 0L)
    as.integer(candidates[which.min(sizes)])
  }, 0L)
  point_values <- as.numeric(values[as.character(selected_nodes)])
  points <- data.frame(node_id = selected_nodes,
    kind = ifelse(selected_nodes <= Ntip(tree), "observed_tip",
                  if (saved_asr) "reconstruction_node" else "fastAnc_node"),
    age = formatC(node_ages[selected_nodes], digits = 17, format = "g"),
    analysis_value = formatC(point_values, digits = 17, format = "g"),
    group_id = point_groups,
    taxon = vapply(selected_nodes, function(node)
      if (node <= Ntip(tree)) tree$tip.label[node] else "", ""))
  write.table(points, request$points, sep = "\t", quote = TRUE, qmethod = "double",
              row.names = FALSE, fileEncoding = "UTF-8")
  point_count <- nrow(points)
}
columns <- c("time", "lineage_count", "sample_size", "replicate", "total", "within", "between",
             paste0("within_g", seq_len(request$group_count) - 1L))
out <- file(request$output, "w", encoding = "UTF-8")
writeLines(paste(columns, collapse = "\t"), out)
sample_rows <- sample_occurrences <- 0
sample_out <- NULL
if (!is.null(request$slice_samples)) {
  sample_out <- file(request$slice_samples, "w", encoding = "UTF-8")
  writeLines("time\tbranch_id\tselected_node\tgroup_id\tfrequency\tanalysis_value", sample_out)
  branch_map <- data.frame(branch_id = which(enabled),
    ancestor_node = tree$edge[enabled, 1], descendant_node = tree$edge[enabled, 2],
    ancestor_age = formatC(ages[enabled, 1], digits = 17, format = "g"),
    descendant_age = formatC(ages[enabled, 2], digits = 17, format = "g"),
    group_id = groups[enabled])
  write.table(branch_map, request$sample_branches, sep = "\t", quote = FALSE,
              row.names = FALSE, fileEncoding = "UTF-8")
}
times <- unlist(request$times)
progress_out <- if (!is.null(request$progress)) file(request$progress, "w", encoding = "UTF-8") else NULL
last_progress <- -Inf
report_progress <- function(completed, drawn = 0L, draws = 0L, force = FALSE) {
  if (is.null(progress_out)) return(invisible(NULL))
  now <- proc.time()[["elapsed"]]
  if (!force && now - last_progress < 0.2) return(invisible(NULL))
  writeLines(sprintf("rasp5_dtt_progress_v1\t%d\t%d\t%d\t%d",
                     completed, length(times), drawn, draws), progress_out)
  flush(progress_out)
  last_progress <<- now
}
report_progress(0L, force = TRUE)
set.seed(request$seed)
slice_info <- list()
for (slice_index in seq_along(times)) {
  time <- times[slice_index]
  # Inclusive endpoints must not lose a root due to last-bit summation error.
  tolerance <- 8 * .Machine$double.eps * max(abs(ages), abs(time), .Machine$double.xmin)
  crossed <- which(enabled & ages[, 1] + tolerance >= time & ages[, 2] - tolerance <= time)
  n <- length(crossed)
  cat(sprintf("DTT slice %.17g: %d branches\n", time, n))
  flush.console()
  slice_info[[length(slice_info) + 1L]] <- list(time = time, lineages = n, replicates_per_size = config$bootstrap_count,
      group_counts = as.list(tabulate(groups[crossed] + 1L, nbins = request$group_count)))
  if (n < 2L) {
    report_progress(slice_index, force = TRUE)
    next
  }
  sizes <- if (n >= 5L) seq.int(n, 5L) else n
  if (length(sizes) * config$bootstrap_count * length(columns) > 1e7)
    stop("DTT slice exceeds the in-memory draw limit. Reduce bootstrap replicates or select a smaller lineage.")
  # Authors compute both split variants using the same interleaved RNG stream.
  probability <- cbind((ages[crossed, 1] - time) / tree$edge.length[crossed],
                       (time - ages[crossed, 2]) / tree$edge.length[crossed])
  if (config$split_method == "gradual_corrected") probability <- probability[, 2:1, drop = FALSE]
  probability[] <- pmax(0, pmin(1, probability))
  records <- matrix(NA_real_, length(sizes) * config$bootstrap_count, length(columns))
  endpoint_counts <- if (!is.null(sample_out)) matrix(0, n, 2) else NULL
  row <- 0L
  for (b in sizes) for (replicate in seq_len(config$bootstrap_count)) {
    boot <- sample(seq_len(n), b, replace = TRUE)
    gradual_nodes <- equal_nodes <- integer(b)
    for (p in seq_len(b)) {
      edge <- tree$edge[crossed[boot[p]], ]
      gradual_nodes[p] <- sample(edge, 1L, prob = probability[boot[p], ])
      equal_nodes[p] <- sample(edge, 1L)
    }
    selected <- if (config$split_method == "equal") equal_nodes else gradual_nodes
    observed <- values[as.character(selected)]
    if (!is.null(sample_out)) {
      endpoint <- ifelse(selected == tree$edge[crossed[boot], 1], 1L, 2L)
      # Count realized selections without additional RNG calls; duplicates retain their frequency.
      endpoint_counts <- endpoint_counts +
        matrix(tabulate((boot - 1L) * 2L + endpoint, nbins = 2L * n), nrow = n, byrow = TRUE)
    }
    labels <- groups[crossed[boot]]
    overall <- mean(observed)
    within_groups <- numeric(request$group_count)
    between <- 0
    for (g in unique(labels)) {
      subset <- observed[labels == g]
      within_groups[g + 1L] <- sum((subset - mean(subset))^2) / (b - 1L)
      between <- between + length(subset) * (mean(subset) - overall)^2 / (b - 1L)
    }
    row <- row + 1L
    records[row, ] <- c(time, n, b, replicate, var(observed), sum(within_groups), between, within_groups)
    if (row %% 100L == 0L) report_progress(slice_index - 1L, row, nrow(records))
  }
  write.table(records, out, sep = "\t", quote = FALSE, row.names = FALSE, col.names = FALSE)
  flush(out)
  if (!is.null(sample_out)) {
    used <- which(endpoint_counts > 0, arr.ind = TRUE)
    counts <- endpoint_counts[used]
    nodes <- tree$edge[cbind(crossed[used[, 1]], used[, 2])]
    sample_rows <- sample_rows + nrow(used)
    sample_occurrences <- sample_occurrences + sum(counts)
    if (sample_rows > 1e6) stop("DTT slice-sample table exceeds the saved-point limit.")
    write.table(data.frame(time = formatC(rep(time, nrow(used)), digits = 17, format = "g"),
      branch_id = crossed[used[, 1]], selected_node = nodes, group_id = groups[crossed[used[, 1]]],
      frequency = formatC(counts, digits = 0, format = "f"),
      analysis_value = formatC(as.numeric(values[as.character(nodes)]), digits = 17, format = "g")),
      sample_out, sep = "\t", quote = FALSE, row.names = FALSE, col.names = FALSE)
    flush(sample_out)
  }
  report_progress(slice_index, force = TRUE)
}
close(out)
if (!is.null(sample_out)) close(sample_out)
if (!is.null(progress_out)) close(progress_out)
write_json(list(format = "rasp5_dtt_tree_v1", status = "completed", slices = slice_info,
                split_method = config$split_method,
                node_estimator = if (saved_asr) "saved_reconstruction" else "phytools::fastAnc",
                seed = request$seed, r_version = R.version.string,
                phytools_version = as.character(packageVersion("phytools")),
                points_format = if (!is.null(request$points)) "rasp5_dtt_trait_points_v1" else NULL,
                points_rows = point_count,
                slice_samples_format = if (!is.null(sample_out)) "rasp5_dtt_slice_samples_v1" else NULL,
                slice_samples_rows = sample_rows, slice_sample_occurrences = sample_occurrences,
                slice_age_scale = max(abs(ages)),
                sample_branches_rows = if (!is.null(sample_out)) sum(enabled) else 0L),
           request$completion, auto_unbox = TRUE, pretty = TRUE, digits = NA)
