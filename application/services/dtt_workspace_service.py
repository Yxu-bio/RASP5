"""Identity and compatibility rules for saved, source-linked DTT results."""
import json


class DTTWorkspaceService:
    @staticmethod
    def config_key(config):
        data = config.to_preset_dict()
        for key in ("scope_name", "dated_tree_confirmed", "threads"):
            data.pop(key, None)
        data["scope_taxa"] = sorted(data["scope_taxa"])
        if not data["partition"] or not data["groups"]:
            data.update(partition=False, groups=[])
        else:
            data["groups"] = [dict(group, taxa=sorted(group["taxa"])) for group in data["groups"]]
        return json.dumps(data, sort_keys=True, separators=(",", ":"))

    @staticmethod
    def title(result):
        scope = result.config.scope_name.split(" | ")[0] if result.config.scope_taxa else "Whole tree"
        return scope + (" / Variance groups" if result.has_groups else "")

    @staticmethod
    def same_source(left, right):
        a, b = left.method.get("reconstruction", {}), right.method.get("reconstruction", {})
        return bool(a.get("sha256") and a.get("sha256") == b.get("sha256") and
                    a.get("source_result_object_id") == b.get("source_result_object_id") and
                    a.get("source_result_sha256") == b.get("source_result_sha256"))

    @classmethod
    def comparison_compatible(cls, selected, baseline):
        if (not selected.config.scope_taxa or baseline.config.scope_taxa or baseline.has_groups or
                selected.input_tree_count != 1 or baseline.input_tree_count != 1 or
                not selected.method.get("interactive_plot") or not baseline.method.get("interactive_plot") or
                not cls.same_source(selected, baseline)):
            return False
        # Different windows are expected for subclades; absolute reference ages remain unchanged.
        fields = ("trait_column", "transform", "split_method", "time_unit", "youngest_tip_age",
                  "time_step", "bootstrap_count", "seed")
        return (all(getattr(selected.config, key) == getattr(baseline.config, key) for key in fields) and
                all(json.dumps(selected.method.get(key), sort_keys=True) == json.dumps(baseline.method.get(key), sort_keys=True) for key in
                    ("bootstrap", "split_weights", "node_boundary", "summary", "versions")))
