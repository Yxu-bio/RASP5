from dataclasses import fields

from application.services.biogeographic_result_snapshot_service import (
    BiogeographicResultSnapshotService,
)
from domain.models.bayestraits_config import BayesTraitsConfig
from domain.models.biogeobears_result import BioGeoBEARSResult
from domain.models.continuous_trait_result import ContinuousTraitNodeResult, ContinuousTraitResult
from domain.models.phytools_config import PhytoolsConfig
from domain.models.corhmm_config import CorHMMConfig
from domain.models.trait_model_result import TraitModelResult


class TraitResultSnapshotService(BiogeographicResultSnapshotService):
    FORMAT = "rasp5_trait_result"
    CONFIG_TYPE_KEY = "__rasp5_trait_config__"
    CONFIG_CLASSES = {
        "BayesTraitsConfig": BayesTraitsConfig,
        "PhytoolsConfig": PhytoolsConfig,
        "CorHMMConfig": CorHMMConfig,
    }
    RESULT_FIELDS = tuple(dict.fromkeys(
        BiogeographicResultSnapshotService.RESULT_FIELDS + tuple(
            item.name
            for model in (ContinuousTraitResult, TraitModelResult)
            for item in fields(model)
            if item.name not in ("reference_tree", "node_results")
        )
    ))

    def read(self, file_path, reference_tree, project_root):
        result = super().read(file_path, reference_tree, project_root)
        # Older single-tree BayesTraits snapshots stored log rows as tree counts.
        # Correct only accounting metadata; never change the saved estimates.
        if isinstance(result.config, BayesTraitsConfig) and result.input_tree_count == 1:
            if (result.config.model == "MULTISTATE" and result.config.analysis_method == "MCMC"
                    and not result.config.use_tree_collection
                    and "bayestraits_chain_diagnostics" not in result.model_statistics):
                note = "No between-chain diagnostics were recorded for this saved reconstruction."
                if note not in result.parse_warnings:
                    result.parse_warnings.append(note)
            result.effective_tree_count = 1
            for name in ("effective_parameters", "model_statistics"):
                values = getattr(result, name, {})
                if "effective_tree_count" in values:
                    values["effective_tree_count"] = 1
            if isinstance(result, BioGeoBEARSResult):
                for node in result.node_results.values():
                    node.supporting_tree_count = 1
                    node.total_tree_count = 1
        return result

    def _result_type(self, result):
        if isinstance(result, ContinuousTraitResult):
            return "continuous_trait"
        if isinstance(result, TraitModelResult):
            return "trait_model_statistics"
        if isinstance(result, BioGeoBEARSResult):
            return "biogeobears"
        raise ValueError("Unsupported trait result snapshot type: %s" % type(result).__name__)

    def _result_classes(self, result_type):
        if result_type == "continuous_trait":
            return ContinuousTraitResult, ContinuousTraitNodeResult
        if result_type == "trait_model_statistics":
            return TraitModelResult, None
        if result_type == "biogeobears":
            return super()._result_classes(result_type)
        raise ValueError("Unsupported trait result snapshot type: %s" % result_type)

    def _portable_value(self, value, root):
        if isinstance(value, (BayesTraitsConfig, PhytoolsConfig, CorHMMConfig)):
            value = {
                self.CONFIG_TYPE_KEY: type(value).__name__,
                "values": dict(vars(value)),
            }
        return super()._portable_value(value, root)

    def _restore_value(self, value, root):
        if isinstance(value, dict) and set(value) == {self.CONFIG_TYPE_KEY, "values"}:
            config_class = self.CONFIG_CLASSES.get(value[self.CONFIG_TYPE_KEY])
            if config_class is None:
                raise ValueError("Unsupported trait snapshot config type: %s" % value[self.CONFIG_TYPE_KEY])
            data = super()._restore_value(value["values"], root)
            field_names = {item.name for item in fields(config_class)}
            config = config_class(**{
                name: item for name, item in data.items() if name in field_names
            })
            # Retain optional runtime settings without normalizing the saved config.
            for name, item in data.items():
                if name not in field_names:
                    setattr(config, name, item)
            return config
        return super()._restore_value(value, root)
