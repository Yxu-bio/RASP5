# Run the delivered source-attribution validation against RASP5's bundled R package.
# Only dependency setup changes; validation expressions remain the delivered ones.
.libPaths(c(Sys.getenv("RASP_R_LIBRARY"), .libPaths()))
expressions <- parse(Sys.getenv("RASP_SOURCE_COMPARISON"), encoding="UTF-8")
for (expr in expressions) {
  if (is.call(expr) && as.character(expr[[1]]) %in% c("source", "configure_project_r")) next
  eval(expr, envir=.GlobalEnv)
}
