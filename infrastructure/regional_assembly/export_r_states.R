# Read the saved native state dictionary only. No fitting or stochastic mapping.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args) == 2)
suppressPackageStartupMessages(library(BioGeoBEARS))
suppressPackageStartupMessages(library(jsonlite))
env <- new.env(parent=globalenv())
load(args[1], envir=env)
x <- env$stochastic_mapping_inputs_list
period_count <- 1L
if (is.null(x$state_indices_0based) && is.list(x) && length(x) > 0 &&
    all(vapply(x, function(p) is.list(p) && isTRUE(p$stratified), logical(1)))) {
  period_count <- length(x)
  if (!all(vapply(x, function(p) identical(p$areas, x[[1]]$areas) &&
                 identical(p$state_indices_0based, x[[1]]$state_indices_0based), logical(1)))) {
    stop("Regional assembly does not yet support R periods with different native state dictionaries.")
  }
  x <- x[[1]]
}
if (is.null(x$state_indices_0based) || is.null(x$areas)) {
  stop("The saved R BSM object lacks an explicit state dictionary.")
}
states <- lapply(x$state_indices_0based, function(s) as.integer(s[!is.na(s)]))
if (any(vapply(states, function(s) any(s < 0 | s >= length(x$areas)), logical(1)))) {
  stop("State dictionary and area dictionary disagree.")
}
write_json(list(format="rasp5-regional-r-states-v1", areas=as.character(x$areas),
  period_count=period_count,
  states=vapply(states, function(s) sum(2^s), numeric(1)),
  package_version=as.character(packageVersion("BioGeoBEARS")), r_version=R.version.string),
  args[2], auto_unbox=TRUE, digits=17, pretty=TRUE)
