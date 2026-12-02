"""Unconditioned binary CTMC simulation under a known, absolute-age schedule.

This supplies developer null experiments, not epoch likelihood fitting or SIMMAP.
"""
import hashlib
import math
import random

from infrastructure.task_cancellation import check_cancelled

FORMAT = "rasp5-weave-known-epochs-v1"


def validate_model(model):
    if (not isinstance(model, dict) or set(model) != {"format", "root", "periods"}
            or model["format"] != FORMAT):
        raise ValueError("Unknown known-epoch trait model")
    root = model["root"]
    finite = lambda x: type(x) in (int, float) and math.isfinite(x)
    if (not isinstance(root, list) or len(root) != 2 or
            any(not finite(v) or v < 0 for v in root) or
            not math.isclose(sum(root), 1., rel_tol=0, abs_tol=1e-12)):
        raise ValueError("Explicit normalized binary root probabilities required")
    if not isinstance(model["periods"], list) or not model["periods"]:
        raise ValueError("At least one explicit period is required")
    previous = 0.
    for period in model["periods"]:
        if not isinstance(period, dict) or set(period) != {"younger", "older", "Q"}:
            raise ValueError("Unknown trait epoch fields")
        young, old, q = period["younger"], period["older"], period["Q"]
        if not finite(young) or not finite(old) or young != previous or old <= young:
            raise ValueError("Epochs must be contiguous, recent to old, starting at zero")
        if (not isinstance(q, list) or len(q) != 2 or
                any(not isinstance(row, list) or len(row) != 2 for row in q) or
                any(not finite(v) for row in q for v in row) or
                q[0][1] < 0 or q[1][0] < 0 or
                any(not math.isclose(row[i], -row[1-i], rel_tol=0, abs_tol=1e-12)
                    for i, row in enumerate(q))):
            raise ValueError("Each epoch requires a finite row-to-column binary Q")
        previous = old
    return model


def tree_order(nodes, root):
    if root not in nodes:
        raise ValueError("Missing tree root")
    order, clades, seen = [], {}, set()
    def visit(node):
        if node not in nodes or node in seen:
            raise ValueError("Disconnected, cyclic or multiply parented tree")
        seen.add(node)
        order.append(node)
        row = nodes[node]
        age = row["age"]
        if type(age) not in (int, float) or not math.isfinite(age) or age < 0:
            raise ValueError("Invalid tree age")
        leaves = []
        for child in row["children"]:
            if child not in nodes or nodes[child]["age"] >= age:
                raise ValueError("Explicit positive branch durations required")
            visit(child)
            leaves.extend(clades[child])
        if not row["children"]:
            if not isinstance(row["tip"], str) or not row["tip"]:
                raise ValueError("A named tip is required")
            leaves = [row["tip"]]
        clades[node] = tuple(sorted(leaves))
    visit(root)
    if seen != set(nodes) or len(set(clades[root])) != len(clades[root]):
        raise ValueError("Disconnected tree or duplicate tip labels")
    return order, clades


def branch(model, older, younger, state, rng, budget=100000):
    """Exact competing waiting times; an exact boundary uses the younger epoch."""
    if older <= younger or younger < 0 or state not in (0, 1):
        raise ValueError("Invalid branch or starting trait")
    cursor, rows, events = older, [], []
    while cursor > younger:
        check_cancelled()
        index = next((i for i, p in enumerate(model["periods"])
                      if p["younger"] < cursor <= p["older"]), None)
        if index is None:
            raise ValueError("Epochs do not cover the branch")
        period = model["periods"][index]
        end = max(younger, period["younger"])
        rate = period["Q"][state][1-state]
        wait = rng.expovariate(rate) if rate else float("inf")
        event = wait < cursor-end
        next_age = cursor-wait if event else end
        if next_age >= cursor:
            raise ValueError("Rate/age combination exceeds floating-point time resolution")
        rows.append(dict(older=cursor, younger=next_age, state=state, period=index))
        if event:
            if len(events) >= budget:
                raise ValueError("Trait event budget exceeded; no truncated sample accepted")
            events.append(dict(age=next_age, before=state, after=1-state, period=index))
            state = 1-state
        cursor = next_age
    return state, rows, events


def simulate(nodes, root, model, seed, event_budget=100000):
    validate_model(model)
    if type(seed) is not int or seed < 0 or type(event_budget) is not int or event_budget < 1:
        raise ValueError("Nonnegative integer seed and positive event budget required")
    order, clades = tree_order(nodes, root)
    if nodes[root]["age"] > model["periods"][-1]["older"]:
        raise ValueError("Epochs do not cover the tree root")
    def stream(name):
        key = ("weave-known-epochs-v1:%d:%s" % (seed, name)).encode("utf-8")
        return random.Random(int(hashlib.sha256(key).hexdigest(), 16))
    states = {root: int(stream("root").random() >= model["root"][0])}
    paths, used = [], 0
    for parent in order:
        for child in nodes[parent]["children"]:
            check_cancelled()
            state, rows, events = branch(model, nodes[parent]["age"], nodes[child]["age"],
                                        states[parent], stream("branch:%s" % child), event_budget-used)
            used += len(events)
            states[child] = state
            paths.append(dict(parent=parent, child=child, clade=list(clades[child]),
                              intervals=rows, events=events))
    tips = {nodes[n]["tip"]: str(states[n]) for n in order if not nodes[n]["children"]}
    return dict(format="rasp5-weave-epoch-truth-v1", seed=seed, root_state=states[root],
                tips=tips, both_tip_states=set(tips.values()) == {"0", "1"},
                branches=paths, event_count=used)


def intervals(history):
    if history.get("format") != "rasp5-weave-epoch-truth-v1":
        raise ValueError("Unknown epoch history")
    return {tuple(row["clade"]): row["intervals"] for row in history["branches"]}


def time_average_model(nodes, root, model):
    """Known homogeneous comparator; weights are tree exposure, not observed X."""
    validate_model(model)
    order, _ = tree_order(nodes, root)
    if nodes[root]["age"] > model["periods"][-1]["older"]:
        raise ValueError("Epochs do not cover the tree root")
    exposure = [sum(max(0., min(nodes[parent]["age"], p["older"])
                               - max(nodes[child]["age"], p["younger"]))
                    for parent in order for child in nodes[parent]["children"])
                for p in model["periods"]]
    total = sum(exposure)
    if total <= 0:
        raise ValueError("Positive lineage-time required")
    q = [[sum(w*p["Q"][i][j] for w, p in zip(exposure, model["periods"])) / total
          for j in range(2)] for i in range(2)]
    return dict(format=FORMAT, root=list(model["root"]), periods=[dict(
        younger=0., older=model["periods"][-1]["older"], Q=q)])
