"""Build existing parameter editors from explicit project inputs, without activation."""
import json
from copy import deepcopy
from dataclasses import fields

from domain.models.bayestraits_config import BayesTraitsConfig
from domain.models.bayarea_config import BayAreaConfig
from domain.models.bbm_config import BBMConfig
from domain.models.phytools_config import (
    PhytoolsConfig, PHYTOOLS_CONTINUOUS_METHODS, PHYTOOLS_DISCRETE_METHODS,
    PHYTOOLS_TREESET_CONTINUOUS_METHODS,
)
from domain.models.sbgb_config import SBGBConfig
from domain.models.biogeo_rs_config import BiogeoRSConfig
from domain.models.dtt_config import DTTConfig
from domain.models.trait_history_config import TraitHistoryConfig, TRAIT_HISTORY_METHOD
from domain.models.corhmm_config import CorHMMConfig
from gui.dialogs.corhmm_config_dialog import CorHMMConfigDialog
from gui.dialogs.trait_history_config_dialog import TraitHistoryConfigDialog
from gui.dialogs.dtt_config_dialog import DTTConfigDialog
from domain.models.sdec_config import SDECConfig
from domain.models.sdiva_config import SDivaConfig
from gui.dialogs.bayestraits_config_dialog import BayesTraitsConfigDialog
from gui.dialogs.bayarea_config_dialog import BayAreaConfigDialog
from gui.dialogs.bbm_config_dialog import BBMConfigDialog
from gui.dialogs.dec_config_dialog import DECConfigDialog
from gui.dialogs.phytools_config_dialog import PhytoolsConfigDialog
from gui.dialogs.sbgb_config_dialog import SBGBConfigDialog
from gui.dialogs.biogeo_rs_config_dialog import BiogeoRSConfigDialog
from gui.dialogs.sdec_config_dialog import SDECConfigDialog
from gui.dialogs.sdiva_config_dialog import SDivaConfigDialog


CONFIG_TYPES = {
    "corHMM": CorHMMConfig,
    TRAIT_HISTORY_METHOD: TraitHistoryConfig,
    "DEC": SDECConfig, "S-DEC": SDECConfig,
    "DIVA": SDivaConfig, "S-DIVA": SDivaConfig,
    "BioGeoBEARS": SBGBConfig, "S-BioGeoBEARS": SBGBConfig,
    "BioGeoBEARS Model Test": SBGBConfig,
    "biogeo-rs Model Test": BiogeoRSConfig,
    "biogeo-rs": BiogeoRSConfig,
    "S-biogeo-rs": BiogeoRSConfig,
    "BayArea": BayAreaConfig, "BBM": BBMConfig, "BayesTraits": BayesTraitsConfig,
    "S-BayesTraits": BayesTraitsConfig,
    "ape": PhytoolsConfig, "phytools": PhytoolsConfig,
    "S-ape": PhytoolsConfig, "S-phytools": PhytoolsConfig,
    "DTT": DTTConfig, "S-DTT": DTTConfig,
}


def restored_config(method, matrix, run):
    if run is None:
        return None
    cls = CONFIG_TYPES[method]
    payload = deepcopy(run.requested_config)
    if cls is SDivaConfig:
        return cls.from_preset_dict(payload)
    if cls is BiogeoRSConfig:
        return cls.from_preset_dict(payload)
    if cls in (PhytoolsConfig, DTTConfig, TraitHistoryConfig, CorHMMConfig):
        names = {field.name for field in fields(cls)}
        return cls(**{key: value for key, value in payload.items() if key in names})
    keywords = {"trait_columns" if cls is BayesTraitsConfig else "area_names": matrix.state_columns}
    return cls.from_preset_json_text(json.dumps(payload), **keywords)


def build_parameter_editor(host, selection, tree, matrix, source_run, parent):
    method = selection["method"]
    config = restored_config(method, matrix, source_run)
    series = method.startswith("S-")
    names = list(matrix.state_columns)
    taxon_ranges = list(getattr(matrix, "range_taxon_ranges", []) or [])
    _leaf, distance = tree.get_farthest_leaf()
    root_age = "%g" % float(distance) if float(distance) > 0 else ""

    if method in ("DTT", "S-DTT"):
        return DTTConfigDialog(tree=tree, trait_column=selection["input_profile"]["preferred_column"],
                               config=config, tree_set=series, parent=parent)

    if method == TRAIT_HISTORY_METHOD:
        column = selection["input_profile"]["preferred_column"]
        config = config or TraitHistoryConfig(names, column)
        config.trait_columns, config.trait_column = names, column
        return TraitHistoryConfigDialog(names, config, parent)

    if method == "corHMM":
        column = selection["input_profile"]["preferred_column"]
        config = config or CorHMMConfig(names, column)
        config.trait_columns, config.trait_column = names, column
        return CorHMMConfigDialog(names, config, parent, matrix=matrix)

    if method in ("DEC", "S-DEC"):
        editor_class = SDECConfigDialog if series else DECConfigDialog
        return editor_class(area_names=names, taxon_names=matrix.taxa_names,
                            taxon_ranges=taxon_ranges, root_age=root_age,
                            config=config, parent=parent, tree=tree)
    if method in ("BioGeoBEARS", "S-BioGeoBEARS", "BioGeoBEARS Model Test"):
        compare = method == "BioGeoBEARS Model Test"
        return SBGBConfigDialog(
            area_names=names, taxon_ranges=taxon_ranges, root_age=root_age,
            config=config, parent=parent, cores_label="Threads" if series else "Cores",
            show_model_selector=not compare, show_test_j_models=compare,
            tree=tree,
            title="Compare Models Using BioGeoBEARS" if compare else method)
    if method in ("biogeo-rs", "S-biogeo-rs", "biogeo-rs Model Test"):
        return BiogeoRSConfigDialog(host.biogeo_rs_single_service if method != "biogeo-rs Model Test"
                                   else host.biogeo_rs_service, len(names), config=config,
                                   parent=parent, single_model=method != "biogeo-rs Model Test",
                                   tree_set=series,
                                   area_names=names)
    if method in ("DIVA", "S-DIVA"):
        lazy = host._tree_taxon_count_for_config(tree) >= 500
        loader = lambda: host._sdiva_fossil_nodes_for_config(tree, matrix)
        nodes = [] if lazy else loader()
        config = host._prepare_sdiva_config_for_fossil_nodes(config, names, nodes)
        return SDivaConfigDialog(
            area_names=names, config=config, parent=parent, title=method,
            fossil_count=host._count_internal_nodes_for_config(tree), fossil_nodes=nodes,
            final_tree_available=series and host._is_sdiva_final_tree_available(tree),
            show_final_tree=series, show_threads=series, lazy_fossils=lazy, fossil_loader=loader)
    if method == "BayArea":
        return BayAreaConfigDialog(area_names=names, config=config, parent=parent)
    if method in ("BBM", "BayesTraits", "S-BayesTraits"):
        builder = host.bbm_service.dataset_builder if method == "BBM" else host.bayestraits_service.dataset_builder
        taxon_names = tree.get_leaf_names()
        taxon_ids = builder._collect_taxon_ids(matrix, taxon_names)
        nodes = builder.build_node_records(tree, taxon_ids)
        node_ids = [str(node["display_node_id"]) for node in nodes]
        if config is None:
            config = (BBMConfig.default_for_areas(names, node_ids=node_ids) if method == "BBM"
                      else BayesTraitsConfig.default_for_columns(names, node_ids=node_ids))
        if method == "BBM":
            return BBMConfigDialog(area_names=names, node_records=nodes, config=config, parent=parent)
        column = selection["input_profile"]["preferred_column"]
        config.trait_column = column
        if column not in config.selected_trait_columns:
            config.selected_trait_columns = [column]
        return BayesTraitsConfigDialog(trait_columns=names, node_records=nodes,
                                       config=config, tree_set_available=series, parent=parent,
                                       runner=host.bayestraits_service.runner)

    methods = (PHYTOOLS_DISCRETE_METHODS if method in ("ape", "S-ape") else
               PHYTOOLS_TREESET_CONTINUOUS_METHODS if series else PHYTOOLS_CONTINUOUS_METHODS)
    if config is None:
        config = PhytoolsConfig.default_for_columns(names)
    if config.method not in methods:
        config.method = next(iter(methods))
    config.trait_column = selection["input_profile"]["preferred_column"]
    return PhytoolsConfigDialog(trait_columns=names, config=config, parent=parent,
                                show_threads=series, title=method, method_keys=list(methods))


def collect_parameter_config(editor):
    if isinstance(editor, (DTTConfigDialog, BayesTraitsConfigDialog)):
        return editor.validated_config()
    if isinstance(editor, (SDECConfigDialog, SBGBConfigDialog)):
        return editor.validated_config()
    config = editor._collect_config()
    if not isinstance(config, SDivaConfig):
        config.validate()
    return config
