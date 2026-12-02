suppressPackageStartupMessages(library(corHMM))
d <- data.frame(taxon=letters[1:5], X=c("1","1","2","2","?"), Y=c("1","2","1","2","1&2"))
str(getStateMat4Dat(d, collapse=FALSE))
cat(deparse(getStateMat4Dat), sep="\n")
cat(deparse(makeSimmap), sep="\n")
cat(deparse(corHMM), sep="\n")
cat(deparse(corHMM:::corProcessData), sep="\n")
for(n in c("dev.corhmm","ancRECON","getConditionalNodeLik")) {
    lines<-deparse(get(n,asNamespace("corHMM")))
    cat(n,lines,sep="\n")
}
