import math


def approximate_ess(values, max_lag=500):
    count = len(values)
    if count < 3:
        return float(count)
    mean = sum(values) / float(count)
    variance = sum((value - mean) ** 2 for value in values) / float(count)
    if variance <= 0.0:
        return float(count)

    rho_sum = 0.0
    for lag in range(1, min(int(max_lag), count - 1) + 1):
        covariance = sum(
            (values[index] - mean) * (values[index - lag] - mean)
            for index in range(lag, count)
        ) / float(count - lag)
        rho = covariance / variance
        if rho <= 0.0:
            break
        rho_sum += rho
    return max(1.0, min(float(count), float(count) / (1.0 + 2.0 * rho_sum)))


def split_rhat(chains):
    split_chains = []
    for values in chains:
        midpoint = len(values) // 2
        if midpoint < 2:
            return None
        split_chains.append(list(values[:midpoint]))
        split_chains.append(list(values[-midpoint:]))
    sample_count = min(len(values) for values in split_chains)
    if sample_count < 2:
        return None
    split_chains = [values[-sample_count:] for values in split_chains]
    means = [sum(values) / float(sample_count) for values in split_chains]
    variances = [
        sum((value - mean) ** 2 for value in values) / float(sample_count - 1)
        for values, mean in zip(split_chains, means)
    ]
    within = sum(variances) / float(len(variances))
    if within <= 0.0:
        return 1.0 if max(means) == min(means) else float("inf")
    grand_mean = sum(means) / float(len(means))
    between = sample_count * sum((mean - grand_mean) ** 2 for mean in means) / float(len(means) - 1)
    variance = ((sample_count - 1.0) / sample_count) * within + between / sample_count
    return max(1.0, math.sqrt(max(0.0, variance / within)))
