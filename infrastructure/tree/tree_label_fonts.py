"""Figure-local font overrides for a label group or an individual label."""
from PyQt5.QtGui import QFont


KINDS = ("names", "lengths", "support")


def label_key(node, clade_key):
    # Unary ancestors share the same descendant tips, but label different edges.
    return clade_key if len(node.children) != 1 else clade_key + "\x1f" + node._rasp_id


def validate_label_fonts(groups, individual):
    def check_group(group):
        if not isinstance(group, dict) or set(group) - set(KINDS):
            raise ValueError("Invalid tree label font target.")
        for font in group.values():
            if (not isinstance(font, dict) or set(font) != {"family", "size", "bold", "italic"}
                    or not isinstance(font["family"], str) or not font["family"].strip()
                    or len(font["family"]) > 256 or type(font["size"]) is not int
                    or not 4 <= font["size"] <= 72
                    or not all(type(font[k]) is bool for k in ("bold", "italic"))):
                raise ValueError("Invalid tree label font.")
    check_group(groups)
    if not isinstance(individual, dict):
        raise ValueError("Invalid individual tree label fonts.")
    for key, group in individual.items():
        if not isinstance(key, str):
            raise ValueError("Invalid tree label key.")
        check_group(group)


def label_font(state, kind, key, circular, overview):
    spec = state.get("node_label_fonts", {}).get(key, {}).get(kind) or state.get("label_fonts", {}).get(kind)
    if spec:
        return QFont(spec["family"], spec["size"], QFont.Bold if spec["bold"] else QFont.Normal, spec["italic"])
    if kind == "names" and not circular:
        return QFont("Verdana", 6 if overview else 9)
    return QFont("Arial", 9 if kind == "names" else 8)
