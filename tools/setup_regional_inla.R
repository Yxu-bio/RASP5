args <- commandArgs(TRUE)
if (length(args) != 2L) stop("Usage: setup_regional_inla.R LIBRARY DOWNLOAD_DIRECTORY")
lib <- normalizePath(args[[1]], mustWork=TRUE)
downloads <- normalizePath(args[[2]], mustWork=TRUE)
.libPaths(c(lib, .libPaths()))
options(timeout=600, repos=c(CRAN="https://cloud.r-project.org",
                            INLA="https://inla.r-inla-download.org/R/stable"))
install.packages("INLA", lib=lib, dependencies=c("Depends", "Imports", "LinkingTo"),
                 destdir=downloads, type="win.binary")
if (!requireNamespace("INLA", quietly=TRUE)) stop("INLA installation failed")
cat("Installed INLA", as.character(packageVersion("INLA")), "\n")
