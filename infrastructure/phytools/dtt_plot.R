library(jsonlite)
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 2L) stop("DTT plotting requires a result JSON and an output directory.")
p <- fromJSON(args[1], simplifyVector = FALSE)
slice_cloud <- identical(p$method$figure_format, "rasp5_dtt_figures_v3")
observed_only <- identical(p$method$figure_format, "rasp5_dtt_figures_v4")
if (!observed_only && !slice_cloud && !identical(p$method$figure_format, "rasp5_dtt_figures_v2"))
  stop("Unsupported DTT figure format.")
destination <- args[2]
dir.create(destination, recursive = TRUE, showWarnings = FALSE)
field <- function(name) vapply(p$rows, function(row) if (is.null(row[[name]])) NA_real_ else row[[name]], 0.0)
x <- field("time")
has_groups <- isTRUE(p$config$partition) && length(p$config$groups) > 0L
palette <- c("#5498c0", "#8c78b2", "#65a878", "#cd8a3b", "#be628c", "#527faa", "#6d6660")
group_colors <- rep(palette, length.out = length(p$method$groups))
group_names <- vapply(p$method$groups, function(g) g$name, "")
root <- dirname(normalizePath(args[1], winslash = "/", mustWork = TRUE))
cloud <- if (observed_only) {
  source <- p$method$observed_points
  if (!identical(source$format, "rasp5_dtt_observed_points_v1") ||
      !identical(source$age_basis, "reference_tree_tip_age")) stop("Unsupported DTT observation source.")
  data <- read.delim(file.path(root, source$path), fileEncoding = "UTF-8", check.names = FALSE,
    colClasses = c("character", "numeric", "numeric", "integer"), na.strings = NULL)
  if (!identical(names(data), c("taxon", "age", "analysis_value", "group_id")) ||
      nrow(data) != source$rows || anyDuplicated(data$taxon) ||
      any(!is.finite(data$age)) || any(!is.finite(data$analysis_value)))
    stop("Invalid DTT observed-point table.")
  data
} else do.call(rbind, lapply(p$per_tree, function(item) {
  if (slice_cloud) {
    if (!identical(item$slice_samples_format, "rasp5_dtt_slice_samples_v1"))
      stop("Unsupported DTT slice-sample format.")
    data <- read.delim(file.path(root, item$slice_samples), fileEncoding = "UTF-8",
      check.names = FALSE, colClasses = c("numeric", "integer", "integer", "integer", "numeric", "numeric"))
    if (!identical(names(data), c("time", "branch_id", "selected_node", "group_id", "frequency", "analysis_value")) ||
        nrow(data) != item$slice_samples_rows || any(!is.finite(as.matrix(data))) ||
        any(data$frequency <= 0 | data$frequency != floor(data$frequency)))
      stop("Invalid DTT slice-sample table.")
    data$tree_index <- rep(item$tree_index, nrow(data))
    return(data)
  }
  if (!identical(item$points_format, "rasp5_dtt_trait_points_v1"))
    stop("Unsupported DTT trait-point format.")
  data <- read.delim(file.path(root, item$points), fileEncoding = "UTF-8", check.names = FALSE,
    colClasses = c("integer", "character", "character", "character", "integer", "character"),
    na.strings = NULL)
  if (!identical(names(data), c("node_id", "kind", "age", "analysis_value", "group_id", "taxon")) ||
      nrow(data) != item$points_rows) stop("Invalid DTT trait-point table.")
  data$age <- as.numeric(data$age)
  data$analysis_value <- as.numeric(data$analysis_value)
  if (any(!is.finite(data$age)) || any(!is.finite(data$analysis_value)))
    stop("Invalid DTT trait-point numeric values.")
  data$tree_index <- item$tree_index
  data
}))
# The plotted log10 coordinate is independent of the saved variance transform.
cloud$log10_value <- if (p$config$transform == "log10") cloud$analysis_value else
  if (p$config$transform == "log") cloud$analysis_value / log(10) else
    log10(ifelse(cloud$analysis_value > 0, cloud$analysis_value, NA_real_))
if (!slice_cloud) {
  tolerance <- 8 * .Machine$double.eps * max(abs(cloud$age), abs(x), .Machine$double.xmin)
  cloud <- cloud[cloud$age >= p$config$youngest_slice - tolerance &
                 cloud$age <= p$config$oldest_slice + tolerance, ]
}
omitted <- if (slice_cloud) sum(cloud$frequency[!is.finite(cloud$log10_value)]) else
  sum(!is.finite(cloud$log10_value))
points_data <- cloud[is.finite(cloud$log10_value), ]
interactive <- !is.null(p$method$interactive_plot)
range_values <- points_data$log10_value
if (interactive) {
  if (!identical(p$method$interactive_plot$format, "rasp5_dtt_interactive_plot_v1"))
    stop("Unsupported interactive DTT plot.")
  endpoints <- read.delim(file.path(root, p$per_tree[[1]]$points), fileEncoding = "UTF-8",
    check.names = FALSE, na.strings = NULL)
  values <- as.numeric(endpoints$analysis_value)
  values <- if (p$config$transform == "log10") values else
    if (p$config$transform == "log") values / log(10) else log10(ifelse(values > 0, values, NA_real_))
  range_values <- c(range_values, values[is.finite(values)])
  display_range <- unlist(p$method$interactive_plot$log10_range, use.names = FALSE)
  if (length(display_range) && (length(display_range) != 2L || any(!is.finite(display_range))))
    stop("Invalid historical-estimate display range.")
  range_values <- c(range_values, display_range)
}
if (slice_cloud) {
  # Preserve full precision in the audit table; combine only identical display positions.
  for (name in c("time", "analysis_value", "log10_value"))
    points_data[[name]] <- formatC(points_data[[name]], digits = 17, format = "g")
}
saved_points <- points_data
if (observed_only) for (name in c("age", "analysis_value", "log10_value"))
  saved_points[[name]] <- formatC(saved_points[[name]], digits = 17, format = "g")
write.table(saved_points, file.path(destination, "plotted_points.tsv"), sep = "\t",
            quote = TRUE, qmethod = "double", row.names = FALSE, fileEncoding = "UTF-8")
if (slice_cloud) {
  displayed <- if (nrow(points_data)) aggregate(frequency ~ time + log10_value + group_id,
      data = points_data, FUN = sum) else
    data.frame(time = character(), log10_value = character(), group_id = integer(), frequency = numeric())
  slice_totals <- if (nrow(cloud)) aggregate(frequency ~ time,
    data = transform(cloud, time = formatC(time, digits = 17, format = "g")), FUN = sum) else NULL
  displayed$relative_frequency <- if (nrow(displayed))
    displayed$frequency / slice_totals$frequency[match(displayed$time, slice_totals$time)] else numeric()
  write.table(displayed, file.path(destination, "displayed_samples.tsv"), sep = "\t",
              quote = TRUE, qmethod = "double", row.names = FALSE, fileEncoding = "UTF-8")
  for (name in c("time", "log10_value")) displayed[[name]] <- as.numeric(displayed[[name]])
  points_data <- displayed
}

band <- function(lo, hi, color, coordinates) {
  valid <- is.finite(lo) & is.finite(hi)
  if (!any(valid)) return(invisible(NULL))
  segments <- split(seq_along(x)[valid], cumsum(c(TRUE, diff(which(valid)) != 1)))
  for (idx in segments) if (length(idx) >= 2L) polygon(c(x[idx], rev(x[idx])),
      coordinates(c(lo[idx], rev(hi[idx]))), border = NA, col = adjustcolor(color, alpha.f = 0.14))
}
draw <- function(mode) {
  fraction <- mode == "fractions"
  par(mar = c(5, 5.4, 4.5, if (fraction) 1 else 5.4), las = 1, family = "sans", cex = 1)
  keys <- if (mode == "total") "total" else if (mode == "partition") c("total", "within", "between") else
          if (fraction) c("within_fraction", "between_fraction") else
              paste0("within_g", seq_along(p$method$groups) - 1L)
  labels <- if (mode == "groups") group_names else
            if (fraction) c("Within-group contribution", "Between-group contribution") else
                c(total = "Total", within = "Within groups", between = "Between groups")[keys]
  colors <- if (mode == "total") "#b95870" else if (mode == "partition") c("#b95870", "#177b83", "#be802d") else
            if (mode == "groups") group_colors else c("#177b83", "#be802d")
  means <- lapply(keys, function(k) field(if (fraction) k else paste0(k, "_mean")))
  hi <- if (fraction) 1 else max(unlist(lapply(keys, function(k)
    c(field(paste0(k, "_upper")), field(paste0(k, "_mean"))))), na.rm = TRUE)
  if (!is.finite(hi) || hi <= 0) hi <- 1
  right_range <- c(0, if (fraction) 1 else max(pretty(c(0, hi * 1.3))))
  title <- c(total = "Disparity Through Time", partition = "Variance Decomposition Through Time",
             fractions = "Variance Contribution Fractions", groups = "Within-Group Variance Contributions")[mode]
  left_range <- if (fraction) c(0, 1) else if (length(range_values)) range(range_values) else c(0, 1)
  if (!fraction) {
    span <- max(diff(left_range), 0.2)
    left_range <- left_range + c(-0.08, 0.30) * span
  }
  plot(c(p$config$oldest_slice, p$config$youngest_slice), left_range, type = "n",
       xlim = c(p$config$oldest_slice, p$config$youngest_slice), ylim = left_range,
       xlab = paste0("Age (", p$config$time_unit, ")"), ylab = "", axes = FALSE, main = title)
  axis(1)
  if (fraction || nrow(points_data)) axis(2)
  box(bty = "l")
  mtext(if (fraction) "Fraction of total variance" else paste0("log10(", p$config$trait_column, ")"),
        side = 2, line = 3.7, las = 0)
  abline(h = pretty(left_range), col = "#e8ebed", lwd = 0.6)
  coordinates <- if (fraction) identity else function(y)
    left_range[1] + y / right_range[2] * diff(left_range)
  if (!fraction) {
    ticks <- pretty(right_range)
    ticks <- ticks[ticks >= 0 & ticks <= right_range[2]]
    axis(4, at = coordinates(ticks), labels = format(ticks, trim = TRUE),
         lwd = 0, lwd.ticks = par("lwd"))
    frame <- par("usr")
    segments(frame[2], frame[3], frame[2], frame[4], xpd = NA)
    scale <- c(none = "original trait", log = "ln trait", log10 = "log10 trait")[p$config$transform]
    mtext(paste0("Variance (", scale, ")"), side = 4, line = 3.7, las = 0)
    for (i in seq_along(keys))
      band(field(paste0(keys[i], "_lower")), field(paste0(keys[i], "_upper")), colors[i], coordinates)
    if (nrow(points_data)) {
      if (slice_cloud) {
        alpha <- 0.15 + 0.70 * sqrt(points_data$relative_frequency)
        colors_by_point <- vapply(seq_len(nrow(points_data)), function(i)
          adjustcolor(group_colors[points_data$group_id[i] + 1L], alpha.f = alpha[i]), "")
        points(points_data$time, points_data$log10_value, col = colors_by_point, pch = 16, cex = 0.75)
      } else if (observed_only) points(points_data$age, points_data$log10_value,
        col = adjustcolor(group_colors[points_data$group_id + 1L], alpha.f = 0.72), pch = 16, cex = 0.65)
      else points(points_data$age, points_data$log10_value,
        col = adjustcolor(group_colors[points_data$group_id + 1L], alpha.f = 0.72),
        pch = ifelse(points_data$kind == "observed_tip", 16, 1), cex = 0.8)
    }
    if (has_groups && mode != "groups") {
      present <- sort(unique(if (interactive) c(points_data$group_id, endpoints$group_id)
                             else points_data$group_id)) + 1L
      if (length(present)) legend("topleft", legend = group_names[present], col = group_colors[present],
        pch = 16, bty = "n", cex = 0.73, ncol = max(1, ceiling(length(present) / 4)))
    } else if (!has_groups && nrow(points_data)) {
      legend("topleft", legend = if (observed_only) "Observed taxa" else
               if (slice_cloud) "Slice endpoint samples" else c("Observed tips", "Estimated nodes"),
             col = group_colors[1], pch = if (observed_only || slice_cloud) 16 else c(16, 1), bty = "n", cex = 0.76)
    }
    point_annotation <- if (!nrow(points_data)) (if (interactive) "No observed taxa in this window" else
      "No log10 trait points in this window") else
      if (observed_only) NULL else if (slice_cloud) "Darker: higher within-slice sampling frequency" else
        if (has_groups) "Filled: observed tips   Open: fastAnc nodes" else NULL
    if (!is.null(point_annotation)) mtext(point_annotation, side = 3, line = 0.2, adj = 0,
      cex = 0.68, col = if (nrow(points_data)) "#52616b" else "#a52c2c")
    if (omitted) mtext(paste0(omitted, " non-positive ", if (slice_cloud) "sample occurrences" else "points",
                             " omitted (log10 undefined)"),
                      side = 1, line = 3.6, cex = 0.68, col = "#a52c2c")
  }
  isolated_counts <- setNames(integer(length(keys)), keys)
  marker <- rep(NA_integer_, length(keys))
  for (i in seq_along(keys)) {
    lines(x, coordinates(means[[i]]), col = colors[i], lwd = if (keys[i] == "total") 2.7 else 2)
    valid <- is.finite(means[[i]])
    isolated <- which(valid & !(c(FALSE, head(valid, -1L)) | c(tail(valid, -1L), FALSE)))
    isolated_counts[i] <- length(isolated)
    if (length(isolated)) {
      if (!fraction) segments(x[isolated], coordinates(field(paste0(keys[i], "_lower"))[isolated]),
        x[isolated], coordinates(field(paste0(keys[i], "_upper"))[isolated]),
        col = adjustcolor(colors[i], alpha.f = 0.45), lwd = 1.2)
      points(x[isolated], coordinates(means[[i]][isolated]), col = colors[i], pch = 18, cex = 0.85)
      marker[i] <- 18L
    }
  }
  legend("topright", legend = labels, col = colors, lwd = 2, pch = marker, bty = "n", cex = 0.76,
         ncol = max(1, ceiling(length(labels) / 4)))
  list(left_axis = if (fraction) "fraction" else "log10 trait", right_axis = if (fraction) NULL else scale,
       left_range = left_range, right_range = if (fraction) NULL else right_range,
       left_axis_line_ylim = par("usr")[3:4],
       right_axis_line_ylim = if (fraction) NULL else par("usr")[3:4],
       plotted_points = if (fraction) 0L else nrow(points_data), omitted_points = if (fraction) 0L else omitted,
       point_kind = if (observed_only) "observed_taxa" else if (slice_cloud) "time_slice_endpoint_samples" else "nodes_and_tips",
       age_basis = if (observed_only) "reference_tree_tip_age" else NULL,
       point_annotation = if (fraction) NULL else point_annotation,
       sample_occurrences = if (slice_cloud && !fraction) sum(points_data$frequency) else NULL,
       curves = as.list(keys), isolated_variance_markers = as.list(isolated_counts))
}
modes <- if (has_groups) c("total", "partition", "fractions", "groups") else "total"
manifest <- list(format = if (observed_only) "rasp5_dtt_plot_manifest_v3" else
                   if (slice_cloud) "rasp5_dtt_plot_manifest_v2" else "rasp5_dtt_plot_manifest_v1",
                 figures = list())
for (mode in modes) {
  png(file.path(destination, paste0(mode, ".png")), width = 1400, height = 900, res = 150, type = "cairo")
  manifest$figures[[mode]] <- draw(mode); dev.off()
  svg(file.path(destination, paste0(mode, ".svg")), width = 9.33, height = 6)
  vector <- draw(mode)
  if (interactive) {
    vector$geometry <- list(format = "rasp5_dtt_plot_geometry_v1",
      plot_rect = as.list(par("plt")), user_bounds = as.list(par("usr")))
    manifest$figures[[mode]]$svg_geometry <- vector$geometry
  }
  dev.off()
  cairo_pdf(file.path(destination, paste0(mode, ".pdf")), width = 9.33, height = 6)
  draw(mode); dev.off()
}
write_json(manifest, file.path(destination, "plot_manifest.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA)
