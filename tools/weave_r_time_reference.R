args <- commandArgs(trailingOnly=TRUE)
ns <- asNamespace("BioGeoBEARS")
if (length(args) == 2 && args[1] == "--contract") {
  fixtures <- lapply(c(
    "(a:1.00000015,b:1.00000015);",
    "(a:1.00000005,b:1.00000005);",
    "(a:1.00000025,b:1.00000025);",
    "(a:0.00000015,b:0.00000015);",
    "((a:0.876543219,b:0.876543197):1.234567891,c:1.654321987);"
  ), function(text) {
    tab <- get("prt", ns)(ape::read.tree(text=text), get_tipnames=TRUE)
    nonroot <- tab[tab$node.type != "root", , drop=FALSE]
    list(tree=text,
         nodes=data.frame(id=tab$node, label=ifelse(tab$node.type == "tip", tab$label, ""),
                          native_age=tab$time_bp),
         edges=data.frame(id=nonroot$parent_br, parent=nonroot$ancestor,
                          child=nonroot$node, length=nonroot$edge.length))
  })
  jsonlite::write_json(list(
    package_version=as.character(packageVersion("BioGeoBEARS")),
    r_version=R.version.string,
    node_time_rounding_digits=as.integer(formals(get("prt", ns))$time_bp_digits),
    prt_source=paste(deparse(get("prt", ns)), collapse="\n"),
    rounding_fixtures=fixtures
  ), args[2], auto_unbox=TRUE, pretty=TRUE, digits=17)
} else if (length(args) == 0) {
  matches <- ls(ns)[vapply(ls(ns), function(n) {
    f <- get(n, ns)
    is.function(f) && any(grepl("time_bp|fossils", deparse(body(f))))
  }, logical(1))]
  print(matches)
} else {
  for (name in args) {
    cat("FUNCTION", name, "\n")
    writeLines(deparse(get(name, ns)))
  }
}
