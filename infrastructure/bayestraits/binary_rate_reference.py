"""Integrate rates and native AddNode estimates for the unconditioned binary MultiState model."""
import math

from infrastructure.task_cancellation import check_cancelled


TIP_LIMIT = 128
VERIFIED_ENGINES = {
    "standard": "caf64a7979e20b81db3dbfb603ce3333c0cf8b5620a518eb7629d59350a4f997",
    "mixed_binary": "cff248907944ef16f84824387303b0b7991271d49cb26f7d1b56fe15faf21293",
}
Q_MIN, Q_MAX = 1e-8, 100.
MIN_BRANCH = 1e-7  # BayesTraits 5.0.2: discrete SetMinBL, excluding the root.


def _unavailable(reason):
    return {"status": "unavailable", "reason": reason}


def _pruning_plan(tree, observations, states):
    plan, positions = [], {}
    for node in tree.traverse("postorder"):
        positions[node] = len(plan)
        if node.is_leaf():
            plan.append((states.index(observations[node.name]), ()))
        else:
            plan.append((None, tuple((positions[c], max(MIN_BRANCH, float(c.dist))) for c in node.children)))
    return plan


def _log_likelihood(plan, speed, p, np, node_indices):
    partials = {}
    node_probs = []
    for i, (state, children) in enumerate(plan):
        if not children:
            partials[i] = (float(state == 0), float(state == 1), 0.)
            continue
        a, b, scale = 1., 1., 0.
        for j, length in children:
            x, y, child_scale = partials.pop(j)
            if length:
                stay = np.exp(-speed * length)
                move = -np.expm1(-speed * length)
                a = a * (((1-p) + p*stay)*x + p*move*y)
                b = b * ((1-p)*move*x + (p + (1-p)*stay)*y)
            else:
                a, b = a*x, b*y
            # Scale after each child, including multifurcations. A zero vector
            # stays impossible; its likelihood must not be rescued by a floor.
            norm = np.maximum(a, b)
            safe = np.where(norm > 0, norm, 1.)
            a, b, scale = a/safe, b/safe, scale + child_scale + np.log(safe)
        partials[i] = (a, b, scale)
        if i in node_indices:
            # Native AddNode normalizes the two descendant likelihoods at this rate pair.
            node_probs.append(np.divide(b, a+b, out=np.zeros_like(b), where=(a+b) > 0))
    # Native Pis None supplies [1, 1] at the root.
    with np.errstate(divide="ignore"):
        return np.log(a+b) + scale, node_probs


def _integrate(plan, max_sampled_speed, order, np, node_indices):
    grid, weights = np.polynomial.legendre.leggauss(order)
    lo, hi = 2 * Q_MIN, 2 * Q_MAX
    # s=q01+q10, p=q01/s. In (log(s),p) the raw-rate Jacobian is s^2.
    cuts = sorted({lo, Q_MAX + Q_MIN, min(hi, max(lo, max_sampled_speed)), hi})
    totals = np.zeros(6 + len(node_indices))
    peak = -np.inf
    for left, right in zip(cuts, cuts[1:]):
        x1, x2 = math.log(left), math.log(right)
        if x2 <= x1:
            continue
        logs = x1 + (grid+1)*(x2-x1)/2
        for start in range(0, order, 16):
            check_cancelled()
            sl = slice(start, start+16)
            x = logs[sl, None]
            s = np.exp(x)
            pmin = np.maximum(Q_MIN/s, 1-Q_MAX/s)
            pmax = np.minimum(Q_MAX/s, 1-Q_MIN/s)
            width = pmax-pmin
            p = pmin + (grid[None, :]+1)*width/2
            with np.errstate(divide="ignore"):
                likelihood, node_probs = _log_likelihood(plan, s, p, np, node_indices)
                logw = (likelihood + 2*x +
                        np.log(weights[sl, None]*(x2-x1)/2) + np.log(weights[None, :]*width/2))
            if np.isnan(logw).any():
                return None
            high = float(np.max(logw))
            if not math.isfinite(high):
                continue
            next_peak = max(high, peak)
            totals *= math.exp(peak-next_peak)
            w = np.exp(logw-next_peak)
            block = np.array([w.sum(), (w*s*p).sum(), (w*s*(1-p)).sum()])
            totals[:3] += block
            if left >= max_sampled_speed:
                totals[3:6] += block
            totals[6:] += [(w * probability).sum() for probability in node_probs]
            peak = next_peak
    if not np.all(np.isfinite(totals)) or np.min(totals[:3]) <= 0:
        return None
    return np.r_[totals[1:3]/totals[0], totals[3:6]/totals[:3], totals[6:]/totals[0]]


def rate_reference(newick, observations, states, chains, *, selected_clades=None):
    """Use only fully observed states, the default raw-rate priors and native branch units."""
    if len(observations) > TIP_LIMIT:
        return _unavailable("Numerical rate estimates are limited to %d tips." % TIP_LIMIT)
    if len(states) != 2 or set(observations.values()) != set(states):
        return _unavailable("Numerical rate estimates require two unambiguous observed states and no missing tips.")
    try:
        from ete3 import Tree
        import numpy as np
    except ImportError:
        return _unavailable("The numerical rate integration dependencies are not installed.")

    tree = Tree(newick, format=1)
    tips = tree.get_leaf_names()
    if len(tips) != len(observations) or set(tips) != set(observations):
        return _unavailable("Tip names differ between the native tree and the observation table.")
    lengths = [c.dist for c in tree.traverse() if not c.is_root()]
    if any(not math.isfinite(length) or length < 0 for length in lengths):
        return _unavailable("Branch lengths must be finite and non-negative.")
    names = ["q"+states[0]+states[1], "q"+states[1]+states[0]]
    means = [[], []]
    maximum = 0.
    for trace in chains:
        if not all(n in trace for n in names):
            return _unavailable("The native rate draws are missing.")
        pair = [np.asarray(trace[n]) for n in names]
        if (pair[0].ndim != 1 or pair[0].size == 0 or pair[0].shape != pair[1].shape or
                any(not np.isfinite(x).all() or np.min(x) < 0 or np.max(x) > Q_MAX for x in pair)):
            return _unavailable("The native rate draws are missing or outside the supported bounds.")
        maximum = max(maximum, float(np.max(pair[0]+pair[1])))
        for values, avg in zip(pair, means):
            avg.append(float(np.mean(values)))
    if not means[0]:
        return _unavailable("No retained rate draws.")
    selected_clades = selected_clades or {}
    node_indices = {}
    for i, node in enumerate(tree.traverse("postorder")):
        if selected_clades and not node.is_leaf():
            clade = frozenset(node.get_leaf_names())
            if clade in selected_clades:
                node_indices[i] = selected_clades[clade]
    if len(node_indices) != len(selected_clades) or len(set(node_indices.values())) != len(node_indices):
        return _unavailable("The requested node clades do not uniquely match the numerical reference tree.")
    plan = _pruning_plan(tree, observations, states)
    previous = None
    for order in (32, 64, 96, 144, 216):
        result = _integrate(plan, maximum, order, np, node_indices)
        if result is None:
            return _unavailable("The observations have no numerically supported likelihood on this tree.")
        if previous is not None and np.allclose(previous, result, rtol=2e-5, atol=1e-10):
            estimates = []
            for i, name in enumerate(names):
                estimates.append(dict(rate=name, source=states[i], target=states[1-i],
                                      integrated_mean=float(result[i]), chain_means=means[i],
                                      mean_fraction_above_sample_max=float(result[i+3])))
            return dict(status="available", orders=[last_order, order], rates=estimates,
                        node_state=states[1], node_probabilities=dict(zip(
                            (node_indices[i] for i in sorted(node_indices)), map(float, result[5:]))),
                        prior="independent uniform raw rates", rate_bounds=[Q_MIN, Q_MAX],
                        minimum_branch_length=MIN_BRANCH, short_branches_adjusted=sum(t < MIN_BRANCH for t in lengths),
                        root_weights=[1., 1.], max_sampled_total_rate=maximum,
                        probability_above_sample_max=float(result[2]))
        previous, last_order = result, order
    return _unavailable("The numerical rate estimates did not stabilize under grid refinement.")
