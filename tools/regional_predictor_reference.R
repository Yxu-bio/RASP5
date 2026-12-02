# Independent direct INLA fit: no application runner and no prediction rows.
args <- commandArgs(TRUE)
library(INLA)
library(jsonlite)
d <- read.csv(args[1], fileEncoding="UTF-8-BOM")
x <- c("area", "isolation", "total_branch_length")
for (name in x) d[[name]] <- as.numeric(scale(log(d[[name]])))
d$group <- match(d$taxon, sort(unique(d$taxon)))
result <- list()
for (response in c("immigration", "emigration")) {
    y <- log(pmax(d[[response]], 1))
    # The test data have integer counts, hence pmax agrees with replacing zero.
    prior <- list(prec=list(prior="loggamma", param=c(1,2)))
    model <- inla(y ~ area + isolation + total_branch_length + f(group, model="iid", hyper=prior),
        family="gaussian", data=d, num.threads="2",
        control.family=list(hyper=prior),
        control.fixed=list(mean=0,prec=.001,mean.intercept=0,prec.intercept=0))
    s <- model$summary.fixed
    result[[response]] <- data.frame(term=rownames(s), mean=s$mean, low=s[["0.025quant"]], high=s[["0.975quant"]])
}
write_json(result,args[2],digits=17,pretty=TRUE)
