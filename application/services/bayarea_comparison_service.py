"""Savage-Dickey postprocessing for the RASP-patched BayArea engine."""
import csv
import json
import math
import re
from pathlib import Path


class BayAreaComparisonService:
    KEY = "bayarea_distance_comparison"
    VERSION = 1

    def attach(self, result):
        report = self.calculate(result)
        result.model_statistics[self.KEY] = report
        return report

    def calculate(self, result):
        stats = dict(getattr(result, "model_statistics", {}) or {})
        report = {
            "version": self.VERSION, "status": "unavailable", "warnings": [],
            "null_model": "No distance effect (beta = 0)",
            "direction": "BF distance / no distance; values above 1 favor the distance model",
            "method": "Savage-Dickey; Gaussian KDE at zero; R bw.nrd0 bandwidth rule",
            "burnin": int(stats.get("burnin", 0) or 0),
            "burnin_rule": "Retain logged cycle >= burn-in (RASP BayArea convention)",
        }
        try:
            if stats.get("bayarea_model_type") != "DISTANCE_NORM":
                raise ValueError("Distance-effect comparison requires a DISTANCE NORM result, not INDEPENDENCE.")
            paths = list(stats.get("bayarea_chain_parameters_paths", []) or [])
            if not paths:
                paths = [stats.get("parameters_path", "")]
            if not paths or any(not str(path or "").strip() for path in paths):
                raise ValueError("Original parameter files are missing. Restore the analysis package.")
            if len(paths) != int(stats.get("bayarea_chain_count", len(paths))):
                raise ValueError("The saved parameter-file list does not include every chain.")
            if len({str(Path(path).resolve()) for path in paths}) != len(paths):
                raise ValueError("The same parameter file is listed more than once.")
            settings = [self._source_settings(Path(path)) for path in paths]
            if any(item != settings[0] for item in settings[1:]):
                raise ValueError("Chain settings or input data differ; these chains cannot be pooled.")
            scale, positive, gain_prior, loss_prior = settings[0][:4]
            report.update({
                "prior_scale": scale, "positive_only": positive,
                "prior": "Half-Cauchy(0, scale)" if positive else "Cauchy(0, scale)",
                "alternative_model": "Distance penalty (beta > 0)" if positive else "Distance effect (beta != 0)",
                "boundary": "Reflection at zero; right-hand density" if positive else "Zero is an interior point",
                "gain_prior": gain_prior, "loss_prior": loss_prior,
                "source_paths": [str(path) for path in paths],
            })
            rows = [self._read_trace(Path(path), report["burnin"]) for path in paths]
            chains = [[row["distP"] for row in chain] for chain in rows]
            report.update(self.estimate(chains, scale, positive))
            report["diagnostics"] = self._diagnostics(rows)
            report["warnings"].extend(report["diagnostics"]["warnings"])
            if report["status"] == "estimated" and report["warnings"]:
                report["status"] = "provisional"
        except (OSError, ValueError, TypeError, OverflowError) as exc:
            report["status"] = "unavailable"
            report["log_bf_distance_null"] = None
            report["bf_distance_null"] = None
            report["warnings"].append(str(exc))
        return report

    def _source_settings(self, path):
        directory = path.parent
        payload = json.loads((directory / "bayarea_manifest.json").read_text(encoding="utf-8-sig"))
        runtime = dict(payload.get("runtime", {}) or {})
        stdout = (directory / "bayarea_stdout.log").read_text(encoding="utf-8", errors="replace")
        if "BayArea v1.0.3 (RASP patched)" not in stdout:
            raise ValueError("This run does not identify the repaired BayArea engine. Its actual distance prior is unknown.")
        required = ("model_type", "distance_power_prior", "geo_distance_power_positive",
                    "geo_distance_truncate", "gain_prior", "loss_prior", "other_options")
        if any(key not in runtime for key in required):
            raise ValueError("The original manifest lacks model/prior settings; current GUI defaults cannot replace them.")
        if runtime["model_type"] != "DISTANCE_NORM":
            raise ValueError("The source run is not DISTANCE NORM.")
        if runtime["geo_distance_truncate"]:
            raise ValueError("Comparison is not supported for truncated distances. The untruncated model is required.")
        if str(runtime["other_options"] or "").strip():
            raise ValueError("This run has raw engine options. Model comparison cannot assume an unmodified posterior/ prior.")
        scale = float(runtime["distance_power_prior"])
        positive = runtime["geo_distance_power_positive"]
        if not isinstance(positive, bool) or not math.isfinite(scale) or scale <= 0:
            raise ValueError("The saved distance prior settings are invalid.")
        expected = {"Model type": "3", "Distance power positive": str(positive), "Geo. distance truncate": "False"}
        for label, value in expected.items():
            match = re.search(r"\*\s*" + re.escape(label) + r"\s*=\s*(\S+)", stdout)
            if match is None or match.group(1) != value:
                raise ValueError("The engine log and manifest disagree about %s." % label)
        for label, value in (("Distance power prior", scale), ("Area gain prior", runtime["gain_prior"]),
                             ("Area loss prior", runtime["loss_prior"])):
            match = re.search(r"\*\s*" + label + r"\s*=\s*(\S+)", stdout)
            if match is None or not math.isclose(float(match.group(1)), float(value), rel_tol=5e-6):
                raise ValueError("The engine log and manifest disagree about %s." % label)
        # Pool only chains of the same analysis, including the same nuisance priors.
        inputs = tuple((directory / name).read_text(encoding="utf-8-sig") for name in
                       ("bayarea.areas.txt", "bayarea.geo.txt", "bayarea.tree.txt"))
        coordinates = [tuple(map(float, line.split())) for line in inputs[1].splitlines()
                       if line.strip() and not line.lstrip().startswith("#")]
        if len(set(coordinates)) != len(coordinates):
            raise ValueError("Coincident area coordinates give singular distance weights; comparison is unavailable.")
        return scale, positive, float(runtime["gain_prior"]), float(runtime["loss_prior"]), inputs

    def _read_trace(self, path, burnin):
        required = ("n", "lnL", "gain", "loss", "distP")
        rows = []
        previous = -1
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter="\t")
            if not reader.fieldnames or any(key not in reader.fieldnames for key in required):
                raise ValueError("Parameter file lacks n/lnL/gain/loss/distP: %s" % path)
            for line, raw in enumerate(reader, 2):
                try:
                    row = {key: float(raw[key]) for key in required}
                    if not all(math.isfinite(value) for value in row.values()):
                        raise ValueError("Non-finite value")
                    cycle = row["n"]
                    if cycle != int(cycle) or cycle <= previous:
                        raise ValueError("Non-increasing cycle")
                    previous = cycle
                except (TypeError, ValueError):
                    raise ValueError("Invalid parameter sample at %s:%d; no samples were silently discarded." % (path, line))
                if cycle >= burnin:
                    rows.append(row)
        if len(rows) < 2:
            raise ValueError("Fewer than two retained samples in %s. Check burn-in." % path)
        return rows

    @staticmethod
    def bandwidth(values):
        ordered = sorted(values)
        count = len(ordered)
        if count < 2 or ordered[0] == ordered[-1]:
            raise ValueError("A constant/empty distP trace cannot estimate a posterior density.")
        def quantile(p):
            index = (count - 1) * p
            lo = int(index)
            return ordered[lo] + (ordered[min(lo + 1, count - 1)] - ordered[lo]) * (index - lo)
        mean = math.fsum(ordered) / count
        sd = math.sqrt(math.fsum((x - mean) ** 2 for x in ordered) / (count - 1))
        spread = min(sd, (quantile(0.75) - quantile(0.25)) / 1.34) or sd
        width = 0.9 * spread * count ** -0.2
        if not math.isfinite(width) or width <= 0:
            raise ValueError("Could not determine a finite positive density bandwidth.")
        return width

    @staticmethod
    def log_density_zero(values, bandwidth, positive):
        exponents = [-0.5 * (value / bandwidth) ** 2 for value in values]
        peak = max(exponents)
        if not math.isfinite(peak):
            raise ValueError("Density at zero cannot be resolved numerically.")
        # Reflection doubles both the half-line posterior and prior at the boundary.
        return (peak + math.log(math.fsum(math.exp(x - peak) for x in exponents))
                - math.log(len(values)) - math.log(bandwidth) - 0.5 * math.log(2 * math.pi)
                + (math.log(2) if positive else 0.0))

    def estimate(self, chains, scale, positive):
        values = [x for chain in chains for x in chain]
        if not chains or any(len(chain) < 2 for chain in chains):
            raise ValueError("Every chain needs at least two retained samples.")
        if not math.isfinite(scale) or scale <= 0 or any(not math.isfinite(x) for x in values):
            raise ValueError("Non-finite samples or invalid prior scale.")
        if positive and min(values) < 0:
            raise ValueError("Negative distP samples conflict with a positive-only prior.")
        widths = [self.bandwidth(chain) for chain in chains]
        width = self.bandwidth(values)
        log_prior = -math.log(math.pi * scale) + (math.log(2) if positive else 0.0)
        near = sum(abs(x) <= width for x in values)
        report = {
            "status": "estimated", "warnings": [], "sample_counts": [len(chain) for chain in chains],
            "sample_count": len(values), "bandwidth": width, "near_zero_count": near,
            "prior_density_zero": math.exp(log_prior), "bandwidth_sensitivity": [], "chains": [],
            "log_bf_distance_null": None, "bf_distance_null": None, "posterior_density_zero": None,
        }
        if near < 20:
            report["status"] = "not_estimable"
            report["warnings"].append(
                "Only %d samples lie within one bandwidth of zero. No numeric Bayes factor is reported; "
                "a near-zero KDE tail is not reliable evidence for an arbitrarily large BF." % near)
            return report
        for factor in (0.5, 1.0, 2.0):
            log_posterior = self.log_density_zero(values, width * factor, positive)
            report["bandwidth_sensitivity"].append({"factor": factor, "bandwidth": width * factor,
                                                     "log_bf_distance_null": log_prior - log_posterior})
        log_posterior = self.log_density_zero(values, width, positive)
        log_bf = log_prior - log_posterior
        report.update({"log_bf_distance_null": log_bf,
                       "bf_distance_null": math.exp(log_bf) if -700 < log_bf < 700 else None,
                       "posterior_density_zero": math.exp(log_posterior)})
        log_values = [item["log_bf_distance_null"] for item in report["bandwidth_sensitivity"]]
        if max(log_values) - min(log_values) > math.log(2):
            report["warnings"].append("BF changes by more than 2-fold across bandwidths 0.5h, h and 2h; the density estimate is sensitive.")
        if min(log_values) < 0 < max(log_values):
            report["warnings"].append("Bandwidth choice changes which model is favored.")
        from infrastructure.bayarea.bayarea_output_parser import BayAreaOutputParser
        parser = BayAreaOutputParser()
        for index, (chain, h) in enumerate(zip(chains, widths)):
            count_near = sum(abs(x) <= h for x in chain)
            density_weights = [math.exp(-0.5 * (x / width) ** 2) for x in chain]
            diagnostic = parser._trace_diagnostic(density_weights)
            weight_sum = math.fsum(density_weights)
            squared_sum = math.fsum(x * x for x in density_weights)
            # Kish contribution count, reduced by autocorrelation in the KDE weights.
            effective = (weight_sum ** 2 / squared_sum * min(1.0, diagnostic["ess_approx"] /
                         diagnostic["ess_diagnostic_sample_count"])) if squared_sum else 0.0
            item = {"chain": index + 1, "samples": len(chain), "bandwidth": h,
                    "near_zero_count": count_near, "effective_kernel_contributions": effective,
                    "log_bf_distance_null": None}
            if count_near >= 20:
                item["log_bf_distance_null"] = log_prior - self.log_density_zero(chain, h, positive)
            else:
                report["warnings"].append("Chain %d has fewer than 20 samples near zero; its individual BF is withheld." % (index + 1))
            if effective < 20:
                report["warnings"].append("Chain %d has fewer than 20 approximate effective kernel contributions near zero." % (index + 1))
            report["chains"].append(item)
        if len(chains) == 1:
            report["warnings"].append("Only one chain is available; independent-chain agreement has not been checked.")
        chain_bfs = [item["log_bf_distance_null"] for item in report["chains"] if item["log_bf_distance_null"] is not None]
        if chain_bfs and max(chain_bfs) - min(chain_bfs) > math.log(2):
            report["warnings"].append("Individual-chain BF estimates differ by more than 2-fold.")
        if report["warnings"]:
            report["status"] = "provisional"
        return report

    def _diagnostics(self, rows):
        from infrastructure.bayarea.bayarea_output_parser import BayAreaOutputParser
        from application.services.bayarea_analysis_service import BayAreaAnalysisService
        parser = BayAreaOutputParser()
        service = BayAreaAnalysisService()
        report = {"warnings": [], "parameters": {}}
        for name in ("lnL", "gain", "loss", "distP"):
            chains = [[row[name] for row in chain] for chain in rows]
            diagnostics = [parser._trace_diagnostic(chain) for chain in chains]
            rhat = service._split_rhat(chains) if len(chains) > 1 else None
            report["parameters"][name] = {"chains": diagnostics, "split_rhat": rhat if rhat is None or math.isfinite(rhat) else None}
            if any(item["ess_approx"] < 100 or item["standard_deviation"] == 0 or
                   item["standardized_half_shift"] > 0.25 for item in diagnostics):
                report["warnings"].append("%s: low ESS, constant samples or within-chain drift; inspect traces and extend sampling." % name)
            if len(chains) > 1 and (rhat is None or not math.isfinite(rhat) or rhat > 1.05):
                report["warnings"].append("%s: independent-chain convergence is not established (split-Rhat)." % name)
        return report
