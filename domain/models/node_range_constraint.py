"""Geographic evidence for an internal node, independent of engine numbering."""
from dataclasses import dataclass, field, replace


@dataclass
class NodeRangeConstraint:
    taxon1: str
    taxon2: str
    range_name: str
    mode: str = "fixed"
    clade_tips: list = field(default_factory=list)

    @classmethod
    def from_dict(cls, data):
        return cls(str(data.get("taxon1") or ""), str(data.get("taxon2") or ""),
                   str(data.get("range_name") or ""), str(data.get("mode") or "fixed"),
                   list(data.get("clade_tips") or []))

    def validate(self, areas):
        if self.mode not in ("fixed", "include"):
            raise ValueError("Unknown node constraint mode: %s" % self.mode)
        if not self.taxon1 or not self.taxon2 or self.taxon1 == self.taxon2:
            raise ValueError("A node constraint requires two distinct reference taxa.")
        if not self.range_name or not set(self.range_name).issubset(areas):
            raise ValueError("Invalid node constraint range: %s" % self.range_name)

    def resolve(self, tree):
        names = self.clade_tips or [self.taxon1, self.taxon2]
        found = {name: [] for name in names}
        for tip in tree.iter_leaves():
            if tip.name in found:
                found[tip.name].append(tip)
        if len(found) < 2 or any(len(matches) != 1 for matches in found.values()):
            raise ValueError("Node constraint taxa must occur exactly once in the analysis tree: %s, %s."
                             % (self.taxon1, self.taxon2))
        node = tree.get_common_ancestor([matches[0] for matches in found.values()])
        if self.clade_tips and set(node.get_leaf_names()) != set(self.clade_tips):
            raise ValueError("The selected clade is not present in the analysis tree: %s, %s."
                             % (self.taxon1, self.taxon2))
        return node

    @staticmethod
    def representative_pair(node):
        return tuple(min(child.get_leaf_names()) for child in node.children[:2])


def check_node_clades_across_trees(constraints, reference, trees):
    frozen = [replace(row, clade_tips=sorted(row.resolve(reference).get_leaf_names())) for row in constraints]
    for i, tree in enumerate(trees, 1):
        for constraint in frozen:
            try:
                constraint.resolve(tree)
            except ValueError as exc:
                raise ValueError("Ancestral range constraint in tree %d: %s" % (i, exc)) from exc
    return frozen
