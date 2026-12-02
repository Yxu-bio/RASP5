# The native rejection sampler substitutes a shortest path at its attempt cap.
# Stop at that boundary, without modifying the installed namespace or the draws.
strict_simmap <- function() {
    ns <- asNamespace("corHMM")
    scope <- new.env(parent=ns)
    for (key in c("makeSimmap", "simSubstHistory", "simSingleSubstHistory", "simBranchSubstHistory")) {
        f <- get(key, envir=ns, inherits=FALSE)
        environment(f) <- scope
        scope[[key]] <- f
    }
    scope$FloydWalshAlg <- function(model, init, final) {
        msg <- sprintf("Sampling step limit reached on a branch (%s -> %s); no shortest-path substitute was used.", init, final)
        stop(structure(list(message=msg, call=NULL), class=c("corhmm_attempt_limit","error","condition")))
    }
    scope$makeSimmap
}
