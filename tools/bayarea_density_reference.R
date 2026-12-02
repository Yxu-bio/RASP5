# Independent validation only. RASP5 does not call R for distance-effect reports.
args <- commandArgs(trailingOnly = TRUE)
data <- read.csv(args[1])
result <- lapply(split(data, data$case), function(d) {
  x <- d$value
  h <- bw.nrd0(x)
  positive <- d$positive[1] == 1
  p0 <- mean(dnorm(0, mean = x, sd = h)) * ifelse(positive, 2, 1)
  prior0 <- dcauchy(0, scale = d$scale[1]) * ifelse(positive, 2, 1)
  fit <- density(if (positive) c(x, -x) else x, bw = h, n = 16384,
                 from = min(0, x) - 3*h, to = max(0, x) + 3*h)
  grid0 <- approx(fit$x, fit$y, xout = 0)$y * ifelse(positive, 2, 1)
  data.frame(case = d$case[1], bandwidth = h, posterior0 = p0,
             prior0 = prior0, log_bf = log(prior0) - log(p0), fft_posterior0 = grid0)
})
write.csv(do.call(rbind, result), args[2], row.names = FALSE)
