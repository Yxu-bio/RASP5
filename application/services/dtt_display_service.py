"""Display-only interpolation; never feeds the DTT variance calculation."""
import csv
import json
import math
from pathlib import Path

from application.services.dtt_analysis_service import DTTAnalysisService


class DTTDisplayService:
    PALETTE = ("#5498c0", "#8c78b2", "#65a878", "#cd8a3b", "#be628c", "#527faa", "#6d6660")
    VIEW_FORMAT = "rasp5_dtt_view_v1"

    def __init__(self, result):
        self.result = result
        self.root = Path(result.run_directory).resolve()
        metadata = result.method["interactive_plot"]
        if metadata.get("format") != DTTAnalysisService.INTERACTIVE_FORMAT or result.input_tree_count != 1:
            raise ValueError("Unsupported interactive DTT display source.")
        path = self.checked_path(metadata["manifest"], metadata["manifest_sha256"])
        self.manifest = json.loads(path.read_text(encoding="utf-8"))
        if self.manifest.get("format") != "rasp5_dtt_plot_manifest_v3":
            raise ValueError("Unsupported interactive DTT plot geometry.")
        item = result.per_tree[0]
        DTTAnalysisService._validate_points(self.root, item, result.config, len(result.method["groups"]))
        DTTAnalysisService._validate_slice_samples(self.root, item, result.config, len(result.method["groups"]))
        with self.checked_path(item["points"], item["points_sha256"]).open(encoding="utf-8", newline="") as stream:
            self.nodes = {int(row["node_id"]): float(row["analysis_value"]) for row in csv.DictReader(stream, delimiter="\t")}
        with self.checked_path(item["sample_branches"], item["sample_branches_sha256"]).open(encoding="utf-8", newline="") as stream:
            self.branches = [{key: float(value) if key.endswith("_age") else int(value)
                              for key, value in row.items()} for row in csv.DictReader(stream, delimiter="\t")]

    def checked_path(self, path, sha256):
        target = (self.root / path).resolve()
        if self.root not in target.parents or not target.is_file() or DTTAnalysisService.sha256(target) != sha256:
            raise ValueError("DTT display source is missing or modified: %s" % target)
        return target

    def geometry(self, mode):
        geometry = self.manifest["figures"][mode]["svg_geometry"]
        if geometry.get("format") != "rasp5_dtt_plot_geometry_v1":
            raise ValueError("Unsupported DTT plot coordinates.")
        rect, bounds = geometry["plot_rect"], geometry["user_bounds"]
        if (len(rect) != 4 or len(bounds) != 4 or
                any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in rect + bounds) or
                not (0 <= rect[0] < rect[1] <= 1 and 0 <= rect[2] < rect[3] <= 1) or
                not (bounds[0] > bounds[1] and bounds[2] < bounds[3])):
            raise ValueError("Invalid DTT plot coordinates.")
        return rect, bounds

    def estimates(self, slice_count):
        points, self.omitted_estimates = self.interpolate(self.nodes, self.branches, self.result.config, slice_count)
        return points

    @staticmethod
    def interpolate(nodes, branches, config, slice_count):
        if type(slice_count) is not int or not 2 <= slice_count <= 30:
            raise ValueError("Historical display needs 2-30 slices.")
        span = config.oldest_slice - config.youngest_slice
        output = []
        omitted = 0
        for index in range(slice_count):
            time = config.oldest_slice - (index + 0.5) * span / slice_count
            for branch in branches:
                oldest, youngest = branch["ancestor_age"], branch["descendant_age"]
                if not youngest <= time < oldest:
                    continue
                fraction = (oldest - time) / (oldest - youngest)
                value = ((1 - fraction) * nodes[branch["ancestor_node"]] +
                         fraction * nodes[branch["descendant_node"]])
                if config.transform == "none" and value <= 0:
                    omitted += 1
                    continue
                log10 = value if config.transform == "log10" else value / math.log(10) if config.transform == "log" else math.log10(value)
                output.append(dict(time=time, analysis_value=value, log10_value=log10,
                                   branch_id=branch["branch_id"], group_id=branch["group_id"]))
        return output, omitted

    def load_view(self):
        path = self.root / "dtt_view.json"
        if not path.exists():
            return {"mode": "total", "historical_estimates": False, "slice_count": 10}
        data = json.loads(path.read_text(encoding="utf-8"))
        self.validate_view(data)
        return data

    def validate_view(self, data):
        if (data.get("format") != self.VIEW_FORMAT or
                data.get("result_sha256") != DTTAnalysisService.sha256(self.root / "dtt_result.json") or
                data.get("mode") not in self.result.figure_modes or
                type(data.get("compare_whole_tree", False)) is not bool or
                type(data.get("historical_estimates")) is not bool or
                type(data.get("slice_count")) is not int or not 2 <= data["slice_count"] <= 30):
            raise ValueError("Unsupported or mismatched DTT display settings.")

    def save_view(self, mode, enabled, count, compare_whole_tree=False):
        data = dict(format=self.VIEW_FORMAT, result_sha256=DTTAnalysisService.sha256(self.root / "dtt_result.json"),
                    mode=mode, historical_estimates=enabled, slice_count=count, compare_whole_tree=compare_whole_tree)
        self.validate_view(data)
        target = self.root / "dtt_view.json"
        temporary = target.with_suffix(".json.tmp")
        DTTAnalysisService.write_json(temporary, data)
        temporary.replace(target)

    def export_estimates(self, path, count):
        target = Path(path).resolve()
        if self.root == target or self.root in target.parents:
            raise ValueError("DTT exports cannot overwrite files inside the saved analysis.")
        with target.open("w", encoding="utf-8-sig", newline="") as stream:
            columns = ("time", "branch_id", "group_id", "analysis_value", "log10_value")
            writer = csv.DictWriter(stream, columns)
            writer.writeheader()
            writer.writerows(self.estimates(count))
