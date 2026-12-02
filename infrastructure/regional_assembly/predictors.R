args <- commandArgs(TRUE)
if (length(args) != 3L) stop("Usage: predictors.R INPUT_CSV SETTINGS_JSON OUTPUT_JSON")
if (!requireNamespace("INLA", quietly=TRUE)) stop("R-INLA is not installed in the configured R library.")
library(INLA)
library(jsonlite)
settings <- fromJSON(args[[2]])
dat <- read.csv(args[[1]], colClasses="character", na.strings=character(),
                check.names=FALSE, fileEncoding="UTF-8-BOM")
names_required <- c("clade", "taxon", "region", "immigration", "emigration", "area", "isolation", "total_branch_length", "perimeter")
stopifnot(setequal(names(dat), names_required))
dat <- dat[names_required]
for (name in names_required[4:9]) dat[[name]] <- as.numeric(dat[[name]])
predictors <- c("area", "isolation", "total_branch_length")
logarithm <- if (settings$log_base == "e") log else log10
transformed <- as.data.frame(lapply(dat[c(predictors, "perimeter")], logarithm))
means <- vapply(transformed, mean, numeric(1))
sds <- vapply(transformed, sd, numeric(1))
if (any(!is.finite(sds)) || any(sds <= 0)) stop("Every predictor must vary across observations.")
z <- as.data.frame(scale(transformed, center=means, scale=sds))
vifs <- function(frame, stage) {
    data.frame(stage=stage, predictor=names(frame), vif=vapply(names(frame), function(n) {
        fit <- lm(reformulate(setdiff(names(frame), n), response=n), data=frame)
        r2 <- summary(fit)$r.squared
        if (r2 >= 1-1e-12) NA_real_ else 1/(1-r2)
    }, numeric(1)), row.names=NULL)
}
vif <- rbind(vifs(z, "before perimeter removal"), vifs(z[predictors], "final model"))
correlations <- as.data.frame(as.table(cor(z)), stringsAsFactors=FALSE)
names(correlations) <- c("predictor_x", "predictor_y", "pearson_r")
if (qr(cbind(1, as.matrix(z[predictors])))$rank != length(predictors)+1L) stop("Final predictor matrix is rank deficient.")
dat$taxon_id <- as.integer(factor(dat$taxon))
rows <- nrow(dat)
coefs <- partial <- fitted <- hypers <- data.frame()
fits <- list()
for (response in c("immigration", "emigration")) {
    message("Fitting ", response, " with R-INLA")
    d <- z[predictors]
    d$taxon_id <- dat$taxon_id
    # The paper replaces zero responses with one; positive counts are unchanged.
    d$y <- logarithm(ifelse(dat[[response]] == 0, 1, dat[[response]]))
    pred <- do.call(rbind, lapply(predictors, function(p) {
        x <- seq(min(z[[p]]), max(z[[p]]), length.out=41)
        a <- as.data.frame(matrix(0, nrow=length(x), ncol=3, dimnames=list(NULL,predictors)))
        a[[p]] <- x
        a$taxon_id <- NA_integer_
        a$y <- NA_real_
        a
    }))
    data <- rbind(d, pred)
    prior <- list(prec=list(prior="loggamma", param=c(1, 1/settings$precision_prior_scale)))
    formula <- y ~ 1 + area + isolation + total_branch_length + f(taxon_id, model="iid", hyper=prior)
    fit <- inla(formula, data=data, family="gaussian", num.threads=as.character(settings$threads),
                control.family=list(hyper=prior),
                control.fixed=list(mean=0, prec=0.001, mean.intercept=0, prec.intercept=0),
                control.predictor=list(compute=TRUE), control.compute=list(config=TRUE))
    if (!is.null(fit$mode$status) && fit$mode$status != 0) stop("INLA optimization did not complete successfully")
    s <- fit$summary.fixed
    if (any(!is.finite(as.matrix(s[c("mean","sd","0.025quant","0.975quant")])))) stop("Non-finite INLA coefficients")
    coefs <- rbind(coefs, data.frame(response=response, term=rownames(s), mean=s$mean, sd=s$sd,
        low=s[["0.025quant"]], high=s[["0.975quant"]],
        excludes_zero=s[["0.025quant"]] > 0 | s[["0.975quant"]] < 0, row.names=NULL))
    p <- tail(fit$summary.linear.predictor, nrow(pred))
    partial <- rbind(partial, data.frame(response=response, predictor=rep(predictors, each=41),
        x=unlist(lapply(predictors, function(n) pred[[n]][rep(predictors,each=41)==n])),
        mean=p$mean, low=p[["0.025quant"]], high=p[["0.975quant"]], row.names=NULL))
    f <- head(fit$summary.linear.predictor, rows)
    fitted <- rbind(fitted, data.frame(response=response, clade=dat$clade, taxon=dat$taxon,
        region=dat$region, observed_log=d$y, fitted_log=f$mean, residual_log=d$y-f$mean,
        low=f[["0.025quant"]], high=f[["0.975quant"]]))
    h <- fit$summary.hyperpar
    hypers <- rbind(hypers, data.frame(response=response, parameter=rownames(h), mean=h$mean,
        low=h[["0.025quant"]], high=h[["0.975quant"]], row.names=NULL))
    fits[[response]] <- fit
}
saveRDS(fits, file=file.path(dirname(args[[3]]), "inla-fits.rds"))
payload <- list(format="rasp5-regional-inla-v1", status="completed",
    coefficients=coefs, partial=partial, fitted=fitted, hyperparameters=hypers,
    correlations=correlations, vif=vif,
    transformations=data.frame(predictor=names(means), mean_log=means, sd_log=sds),
    zero_counts=list(immigration=sum(dat$immigration==0), emigration=sum(dat$emigration==0)),
    engine=list(backend="R-INLA", version=as.character(packageVersion("INLA")),
                R=R.version.string, precision_prior_shape=1,
                precision_prior_scale=settings$precision_prior_scale,
                precision_prior_rate=1/settings$precision_prior_scale,
                fixed_effect_precision=0.001, intercept_precision=0, log_base=settings$log_base,
                threads=settings$threads, taxon_levels=levels(factor(dat$taxon))))
write_json(payload, args[[3]], auto_unbox=TRUE, pretty=TRUE, digits=17, na="null")
