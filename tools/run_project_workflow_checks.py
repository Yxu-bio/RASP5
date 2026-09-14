import json
import os
import shutil
import sys
import time
import zipfile
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
VENDOR_ROOT = ROOT / "infrastructure" / "tree" / "backend" / "ete3_vendor"
if str(VENDOR_ROOT) not in sys.path:
    sys.path.insert(0, str(VENDOR_ROOT))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPointF
from PyQt5.QtWidgets import QApplication, QDialog, QMessageBox

from application.services.dec_analysis_service import DECAnalysisService
from application.services.project_service import ProjectService
from application.services.project_import_service import ProjectImportService
from domain.models.sdiva_config import infer_sdiva_area_names
from domain.models.sdiva_config import SDivaConfig
from domain.models.sdec_config import SDECConfig
from domain.models.sbgb_config import SBGBConfig
from domain.models.bayarea_config import BayAreaConfig
from domain.models.bbm_config import BBMConfig
from domain.models.spatial_data import SpatialDataProject
from gui.dialogs.bsm_network_map_editor_dialog import BSMNetworkMapEditorDialog
from gui.main_window import MainWindow
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from infrastructure.tree.ete_renderer import EteTreeRenderer
from infrastructure.tree.tree_reader import TreeReader


DATA_ROOT = ROOT / "data" / "benchmarks" / "psychotria"
TREE_PATH = DATA_ROOT / "Psychotria.tree"
MATRIX_PATH = DATA_ROOT / "distribution.csv"
ENGINE_PATH = ROOT / "engines" / "lagrange-ng" / "lagrange-ng.exe"


def load_tree(path):
    text = TreeReader().read_tree(str(path))
    renderer = EteTreeRenderer()
    renderer.load_tree(text)
    return renderer.get_tree()


def main():
    app = QApplication.instance() or QApplication([])
    service = ProjectService()

    with TemporaryDirectory(prefix="project_", dir=str(ROOT / "runs")) as temp_root:
        temp = Path(temp_root)
        original_root = temp / "RASP project original"
        moved_root = temp / "RASP project moved"

        project = service.create(original_root, name="Psychotria project")
        tree_item = service.import_data_object(project, TREE_PATH, "tree")
        tree_set_source = temp / "two_trees.nex"
        tree_newick = TreeReader().read_tree(str(TREE_PATH))
        tree_set_source.write_text(
            "#NEXUS\nBegin trees;\nTree first = %s\nTree second = %s\nEnd;\n"
            % (tree_newick, tree_newick),
            encoding="utf-8",
        )
        tree_set_item = service.import_data_object(project, tree_set_source, "tree_set")
        matrix_item = service.import_data_object(project, MATRIX_PATH, "range_matrix")
        matching_area_path = temp / "psychotria_areas.geojson"
        matching_area_path.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {
                                "area_code": area,
                                "display_name": "Area %s" % area,
                            },
                            "geometry": {
                                "type": "Polygon",
                                "coordinates": [[
                                    [index * 10.0, 0.0],
                                    [index * 10.0 + 8.0, 0.0],
                                    [index * 10.0 + 8.0, 8.0],
                                    [index * 10.0, 8.0],
                                    [index * 10.0, 0.0],
                                ]],
                            },
                        }
                        for index, area in enumerate(["A", "B", "C", "D"])
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        matching_area_item = service.import_data_object(
            project,
            matching_area_path,
            "area_definition",
            metadata={"area_count": 4, "area_codes": ["A", "B", "C", "D"]},
        )
        service.set_active_object(project, "tree", tree_item.object_id)
        service.set_active_object(project, "tree_set", tree_set_item.object_id)
        service.set_active_object(project, "range_matrix", matrix_item.object_id)

        assert not Path(tree_item.relative_path).is_absolute()
        assert not Path(matrix_item.relative_path).is_absolute()
        assert service.resolve_object_path(project, tree_item).is_file()
        assert service.resolve_object_path(project, matrix_item).is_file()

        tree = load_tree(service.resolve_object_path(project, tree_item))
        matrix = CsvMatrixReader().read(str(service.resolve_object_path(project, matrix_item)))
        tree_item.metadata["tip_count"] = len(tree.get_leaf_names())
        matrix_item.metadata["row_count"] = matrix.row_count()
        service.save(project)

        config = SDECConfig.default_for_areas(infer_sdiva_area_names(matrix))
        _leaf, root_age = tree.get_farthest_leaf()
        config.root_age = "%g" % float(root_age)
        requested_config = dict(config.to_preset_dict())
        requested_config["input_profile"] = {
            "mode": "encoded",
            "preferred_column": "State",
            "source_columns": ["State"],
            "area_names": ["A", "B", "C", "D"],
        }
        run = service.begin_analysis_run(
            project,
            "DEC",
            [tree_item.object_id, matrix_item.object_id],
            requested_config=requested_config,
        )
        dec_service = DECAnalysisService(
            engine_path=ENGINE_PATH,
            work_root=original_root / "runs",
        )
        result = dec_service.analyze(
            tree=tree,
            matrix=matrix,
            run_name=run.run_id,
            config=config,
            scale_tree_to_root_age=True,
        )
        result_item = service.register_result_object(
            project,
            run.run_id,
            object_type="reconstruction_result",
            name="DEC result",
            result_path=result.results_json_path,
            metadata={
                "method": "DEC",
                "area_names": list(result.area_order),
                "nodes_tree_path": service.relative_path(project, result.nodes_tree_path),
                "nodes_tree_sha256": service.sha256(result.nodes_tree_path),
            },
        )
        service.complete_analysis_run(
            project,
            run.run_id,
            effective_parameters=result.effective_parameters,
            generated_config_path=result.generated_config_path,
            log_paths=[result.log_path],
            engine={"path": result.engine_path},
        )
        service.set_active_object(project, "reconstruction_result", result_item.object_id)

        staging_window = MainWindow()
        staging_window._pending_bsm_project_run_id = "stale_previous_project_run"
        staging_window._set_current_project(project, restore=True)
        assert staging_window._pending_bsm_project_run_id == ""
        analysis_methods = [
            staging_window.project_explorer.analysis_combo.itemText(index)
            for index in range(staging_window.project_explorer.analysis_combo.count())
        ]
        assert "S-DIVA" in analysis_methods
        assert "S-DEC" in analysis_methods
        assert "S-BioGeoBEARS" in analysis_methods
        assert staging_window.current_tree_collection is not None
        assert staging_window.current_tree_collection.raw_tree_count == 2
        project_range_matrix = staging_window._current_range_matrix_view_silent()
        range_profile = staging_window._range_matrix_profile()
        assert project_range_matrix is not None
        staging_window.tree_collection_options.enable_random_sampling = False
        staging_window._recompute_tree_collection_state()
        assert len(staging_window.current_prepared_tree_entries) == 2

        diva_config = SDivaConfig.default_for_areas(range_profile["area_names"])
        diva_run_id = staging_window._begin_project_diva_run(diva_config)
        diva_result = staging_window.diva_service.run(
            tree=staging_window.current_tree,
            matrix=project_range_matrix,
            config=diva_config,
            run_name=diva_run_id,
        )
        staging_window._apply_diva_result(diva_result)
        diva_result_id = project.active_object_ids["reconstruction_result"]
        diva_result_item = project.object_by_id(diva_result_id)
        assert diva_result_item is not None
        assert diva_result_item.metadata["method"] == "DIVA"
        assert project.run_by_id(diva_run_id).status == "completed"
        assert staging_window.current_result is None
        staging_window.current_method_name = "DEC"
        staged_diva_context = staging_window._get_active_result_context()
        assert staged_diva_context["project_object_id"] == diva_result_id
        assert staged_diva_context["result"] is diva_result
        assert staging_window.current_result_window is None

        visible_result_window = QDialog(staging_window)
        visible_result_window.show()
        app.processEvents()
        staging_window.current_result_window = visible_result_window
        result_refreshes = []
        original_register_diva = staging_window._register_project_diva_result
        original_update_result_window = staging_window._update_result_window
        staging_window._register_project_diva_result = lambda _result: diva_result_item
        staging_window._update_result_window = lambda activate: result_refreshes.append(activate)
        try:
            staging_window._apply_diva_result(diva_result)
        finally:
            staging_window._register_project_diva_result = original_register_diva
            staging_window._update_result_window = original_update_result_window
            visible_result_window.close()
            staging_window.current_result_window = None
        assert result_refreshes == []

        failed_refresh_window = QDialog(staging_window)
        failed_refresh_window.show()
        app.processEvents()
        staging_window.current_result_window = failed_refresh_window
        staging_window._register_project_diva_result = lambda _result: diva_result_item
        staging_window._refresh_result_window_if_open = lambda: (_ for _ in ()).throw(
            RuntimeError("refresh probe")
        )
        try:
            staging_window._apply_diva_result(diva_result)
        finally:
            staging_window._register_project_diva_result = original_register_diva
            del staging_window._refresh_result_window_if_open
        assert project.run_by_id(diva_run_id).status == "completed"
        assert staging_window.current_result_window is failed_refresh_window
        assert "DIVA completed" in staging_window.statusBar().currentMessage()
        failed_refresh_window.close()
        staging_window.current_result_window = None

        stale_result_window = QDialog(staging_window)
        stale_result_window.show()
        app.processEvents()
        staging_window.current_result_window = stale_result_window
        staging_window.current_result = diva_result
        staging_window._clear_project_reconstruction_selection()
        assert project.active_object_ids.get("reconstruction_result", "") == ""
        assert staging_window.current_result_window is None
        assert staging_window._project_reconstruction_result_cache == {}
        missing_diva_context = staging_window._get_active_result_context()
        assert missing_diva_context["project_result_missing"]
        assert missing_diva_context["result"] is None
        assert staging_window._active_reconstruction_result() is None
        staging_window.current_result = None
        service.set_active_object(
            project,
            "reconstruction_result",
            diva_result_item.object_id,
        )

        staging_window._remember_project_reconstruction_result(
            diva_result_item,
            "DIVA",
            diva_result,
        )
        failed_activation_messages = []
        original_load_reconstruction = staging_window._load_project_reconstruction_result
        original_critical = QMessageBox.critical
        staging_window._load_project_reconstruction_result = lambda _item: (_ for _ in ()).throw(
            RuntimeError("activation probe")
        )
        QMessageBox.critical = lambda _parent, title, message: failed_activation_messages.append(
            (title, message)
        )
        try:
            staging_window._activate_project_object(diva_result_item.object_id)
        finally:
            staging_window._load_project_reconstruction_result = original_load_reconstruction
            QMessageBox.critical = original_critical
        assert failed_activation_messages
        assert project.active_object_ids.get("reconstruction_result", "") == ""
        assert staging_window._project_reconstruction_result_cache == {}
        service.set_active_object(
            project,
            "reconstruction_result",
            diva_result_item.object_id,
        )

        sdiva_config = SDivaConfig.default_for_areas(range_profile["area_names"])
        sdiva_run_id = staging_window._begin_project_sdiva_run(sdiva_config)
        sdiva_result = staging_window.sdiva_service.run(
            tree_entries=staging_window.current_prepared_tree_entries,
            matrix=project_range_matrix,
            reference_tree=staging_window.current_tree,
            config=sdiva_config,
            run_directory_name=sdiva_run_id,
        )
        staging_window._apply_sdiva_result(sdiva_result)
        sdiva_result_id = project.active_object_ids["reconstruction_result"]
        sdiva_result_item = project.object_by_id(sdiva_result_id)
        assert sdiva_result_item.metadata["method"] == "S-DIVA"
        assert project.run_by_id(sdiva_run_id).input_object_ids == [
            tree_item.object_id,
            tree_set_item.object_id,
            matrix_item.object_id,
        ]
        assert project.run_by_id(sdiva_run_id).status == "completed"
        assert json.loads(
            service.resolve_object_path(project, sdiva_result_item).read_text(encoding="utf-8")
        )["result_type"] == "sdiva"

        sdec_config = SDECConfig.default_for_areas(range_profile["area_names"])
        sdec_config.root_age = staging_window._estimate_root_age_for_config()
        sdec_run_id = staging_window._begin_project_sdec_run(sdec_config)
        sdec_result = staging_window.sdec_service.analyze(
            reference_tree=staging_window.current_tree,
            matrix=project_range_matrix,
            tree_entries=staging_window.current_prepared_tree_entries,
            run_name_prefix="%s/per_tree/sdec" % sdec_run_id,
            config=sdec_config,
            run_directory_name=sdec_run_id,
        )
        staging_window._apply_sdec_result(sdec_result)
        sdec_result_id = project.active_object_ids["reconstruction_result"]
        sdec_result_item = project.object_by_id(sdec_result_id)
        assert sdec_result_item.metadata["method"] == "S-DEC"
        assert project.run_by_id(sdec_run_id).status == "completed"
        assert project.run_by_id(sdec_run_id).effective_parameters["effective_tree_count"] == 2
        assert json.loads(
            service.resolve_object_path(project, sdec_result_item).read_text(encoding="utf-8")
        )["result_type"] == "sdec"

        sbgb_config = SBGBConfig.default_for_areas(
            range_profile["area_names"],
            range_profile["taxon_ranges"],
        )
        sbgb_config.root_age = staging_window._estimate_root_age_for_config()
        sbgb_config.test_j_models = False
        sbgb_run_id = staging_window._begin_project_sbgb_run(sbgb_config)
        sbgb_result = staging_window.sbgb_service.analyze(
            reference_tree=staging_window.current_tree,
            matrix=project_range_matrix,
            tree_entries=staging_window.current_prepared_tree_entries,
            config=sbgb_config,
            run_name_prefix="%s/per_tree/sbgb_dec" % sbgb_run_id,
            run_directory_name=sbgb_run_id,
        )
        staging_window._apply_biogeobears_result(sbgb_result)
        sbgb_result_id = project.active_object_ids["reconstruction_result"]
        sbgb_result_item = project.object_by_id(sbgb_result_id)
        assert sbgb_result_item.metadata["method"] == "S-BioGeoBEARS"
        assert project.run_by_id(sbgb_run_id).status == "completed"
        assert project.run_by_id(sbgb_run_id).effective_parameters["effective_tree_count"] == 2
        assert staging_window.current_result_window is None

        bgb_config = SBGBConfig.default_for_areas(
            range_profile["area_names"],
            range_profile["taxon_ranges"],
        )
        bgb_config.root_age = staging_window._estimate_root_age_for_config()
        bgb_config.test_j_models = False
        bgb_run_id = staging_window._begin_project_biogeobears_run(bgb_config)
        bgb_result = staging_window.biogeobears_service.analyze(
            tree=staging_window._copy_tree_for_worker(staging_window.current_tree),
            matrix=project_range_matrix,
            config=bgb_config,
            run_name=bgb_run_id,
        )
        staging_window._apply_biogeobears_result(bgb_result)
        bgb_result_id = project.active_object_ids["reconstruction_result"]
        bgb_result_item = project.object_by_id(bgb_result_id)
        assert bgb_result_item is not None
        assert bgb_result_item.metadata["method"] == "BioGeoBEARS"
        assert project.run_by_id(bgb_run_id).status == "completed"
        assert project.run_by_id(bgb_run_id).effective_parameters["engine_reported"]
        assert staging_window.current_result_window is None

        bsm_nummaps = 3
        bsm_seed = 24680
        bsm_maxtries = 40000
        bsm_run_id = staging_window._begin_project_bsm_run(
            bgb_config,
            bsm_nummaps,
            bsm_seed,
            bsm_maxtries,
        )
        bsm_result = staging_window.biogeobears_service.generate_bsm_events(
            tree=staging_window._copy_tree_for_worker(staging_window.current_tree),
            matrix=project_range_matrix,
            config=bgb_config,
            run_name=bsm_run_id,
            nummaps=bsm_nummaps,
            seed=bsm_seed,
            maxtries_per_branch=bsm_maxtries,
        )
        staging_window._on_biogeobears_bsm_finished(bsm_result)
        bsm_result_id = project.active_object_ids["bsm_event_set"]
        bsm_result_item = project.object_by_id(bsm_result_id)
        assert bsm_result_item is not None
        assert bsm_result_item.object_type == "bsm_event_set"
        assert bsm_result_item.metadata["source_reconstruction_object_id"] == bgb_result_id
        bsm_source_manifest = list(
            bsm_result_item.metadata.get("source_file_manifest", []) or []
        )
        assert bsm_source_manifest
        assert any(
            str(record.get("path", "")).endswith("bsm_ana_events.csv")
            for record in bsm_source_manifest
        )
        assert all(len(str(record.get("sha256", ""))) == 64 for record in bsm_source_manifest)
        assert project.run_by_id(bsm_run_id).input_object_ids == [bgb_result_id]
        assert project.run_by_id(bsm_run_id).status == "completed"
        assert project.run_by_id(bsm_run_id).effective_parameters["event_summary"]["nummaps"] == bsm_nummaps
        assert staging_window._current_bsm_project_object_id == bsm_result_id
        assert staging_window._attach_project_area_definition(
            matrix_item.object_id,
            matching_area_item.object_id,
        )
        attached_areas, attached_matrix = staging_window._bsm_visualization_context()
        attached_codes = [area.area_code for area in attached_areas]
        assert attached_codes == ["A", "B", "C", "D"], attached_codes
        assert attached_matrix is not None
        assert matrix_item.metadata["attached_area_definition_object_id"] == matching_area_item.object_id

        layout_dialog = BSMNetworkMapEditorDialog(
            bsm_result,
            area_records=attached_areas,
            range_matrix=attached_matrix,
            project_save_enabled=True,
        )
        layout_dialog.threshold_edit.setText("0")
        layout_dialog.refresh_network(reset_layout=False)
        assert layout_dialog.edge_layout
        layout_edge_key = sorted(layout_dialog.edge_layout)[0]
        layout_curve = layout_dialog.edge_layout[layout_edge_key]["curve"]
        layout_dialog.update_edge_control(
            layout_edge_key,
            "curve",
            QPointF(float(layout_curve[0]) + 21.0, float(layout_curve[1]) + 13.0),
        )
        layout_requests = []
        layout_dialog.save_to_project_requested.connect(layout_requests.append)
        layout_dialog._request_project_save()
        assert layout_requests
        assert not layout_dialog.save_to_project_button.isHidden()
        layout_item = staging_window._register_project_bsm_network_layout(
            layout_requests[-1],
            bsm_result_id,
        )
        layout_dialog.close()
        assert layout_item is not None
        assert layout_item.object_type == "bsm_network_layout"
        assert layout_item.metadata["source_bsm_event_set_object_id"] == bsm_result_id
        assert layout_item.metadata["source_range_matrix_object_id"] == matrix_item.object_id
        assert (
            layout_item.metadata["source_area_definition_object_id"]
            == matching_area_item.object_id
        )
        layout_run = project.run_by_id(layout_item.generated_by_run_id)
        assert layout_run.method == "BSM network layout"
        assert layout_run.input_object_ids == [
            bsm_result_id,
            matrix_item.object_id,
            matching_area_item.object_id,
        ]
        assert layout_run.output_object_ids == [layout_item.object_id]
        assert layout_run.status == "completed"
        layout_payload = json.loads(
            service.resolve_object_path(project, layout_item).read_text(encoding="utf-8")
        )
        assert layout_payload["format"] == "rasp5_bsm_network_layout"
        assert layout_payload["resolved_layout_mode"] == "map"
        saved_edge_layout = deepcopy(layout_payload["edges"][layout_edge_key])
        original_save = staging_window.project_service.save
        original_critical = QMessageBox.critical
        detach_errors = []

        def fail_project_save(_project):
            raise OSError("simulated project save failure")

        staging_window.project_service.save = fail_project_save
        QMessageBox.critical = lambda _parent, title, message: detach_errors.append(
            (title, message)
        )
        try:
            assert not staging_window._detach_project_area_definition(matrix_item.object_id)
        finally:
            staging_window.project_service.save = original_save
            QMessageBox.critical = original_critical
        assert detach_errors
        assert matrix_item.metadata["attached_area_definition_object_id"] == matching_area_item.object_id
        assert staging_window._detach_project_area_definition(matrix_item.object_id)
        detached_areas, detached_matrix = staging_window._bsm_visualization_context()
        assert detached_areas == []
        assert detached_matrix is not None
        assert "attached_area_definition_object_id" not in matrix_item.metadata

        bayarea_config = BayAreaConfig.default_for_areas(range_profile["area_names"])
        bayarea_config.coordinates = {
            area: (-30.0 + index * 20.0, -90.0 + index * 45.0)
            for index, area in enumerate(range_profile["area_names"])
        }
        bayarea_config.chain_length = 10
        bayarea_config.sample_frequency = 1
        bayarea_config.seed = 13579
        staging_window.current_bayarea_config = bayarea_config
        bayarea_run_id = staging_window._begin_project_bayarea_run(bayarea_config)
        bayarea_result = staging_window.bayarea_service.analyze(
            tree=staging_window.current_tree,
            matrix=project_range_matrix,
            config=bayarea_config,
            run_name=bayarea_run_id + "/bayarea",
        )
        staging_window._apply_biogeobears_result(bayarea_result)
        bayarea_result_id = project.active_object_ids["reconstruction_result"]
        bayarea_result_item = project.object_by_id(bayarea_result_id)
        assert bayarea_result_item.metadata["method"] == "BayArea"
        assert project.run_by_id(bayarea_run_id).status == "completed"
        assert project.run_by_id(bayarea_run_id).requested_config["coordinates"]
        assert service.resolve_object_path(project, bayarea_result_item).is_file()

        bbm_taxon_ids = staging_window.bbm_service.dataset_builder._collect_taxon_ids(
            project_range_matrix,
            list(staging_window.current_tree.get_leaf_names()),
        )
        bbm_node_records = staging_window.bbm_service.dataset_builder.build_node_records(
            staging_window.current_tree,
            bbm_taxon_ids,
        )
        bbm_config = BBMConfig.default_for_areas(
            range_profile["area_names"],
            node_ids=[str(bbm_node_records[0]["display_node_id"])],
        )
        bbm_config.chain_length = 200
        bbm_config.sample_frequency = 10
        bbm_config.discard_samples = 10
        bbm_config.chains = 2
        staging_window.current_bbm_config = bbm_config
        bbm_run_id = staging_window._begin_project_bbm_run(bbm_config)
        bbm_result = staging_window.bbm_service.analyze(
            tree=staging_window.current_tree,
            matrix=project_range_matrix,
            config=bbm_config,
            run_name=bbm_run_id + "/bbm",
        )
        staging_window._apply_biogeobears_result(bbm_result)
        bbm_result_id = project.active_object_ids["reconstruction_result"]
        bbm_result_item = project.object_by_id(bbm_result_id)
        assert bbm_result_item.metadata["method"] == "BBM"
        assert project.run_by_id(bbm_run_id).status == "completed"
        assert project.run_by_id(bbm_run_id).effective_parameters["result_node_count"] > 0
        assert service.resolve_object_path(project, bbm_result_item).is_file()

        spatial_fixture_root = ROOT / "data" / "fixtures" / "spatial"
        spatial_occurrence_path = spatial_fixture_root / "complex_antimeridian_occurrences.csv"
        spatial_area_path = spatial_fixture_root / "complex_antimeridian.geojson"
        occurrences, occurrence_issues = staging_window.spatial_data_service.import_occurrences_csv(
            str(spatial_occurrence_path)
        )
        areas, area_issues = staging_window.spatial_data_service.import_area_geojson(
            str(spatial_area_path)
        )
        areas[0].display_name = "Edited area definition"
        areas[0].color = "#123456"
        spatial_matrix, spatial_audit = staging_window.spatial_data_service.encode_occurrences_to_matrix(
            occurrences,
            areas,
            min_records_per_taxon_area=1,
        )
        spatial_project = SpatialDataProject(
            occurrences=occurrences,
            areas=areas,
            occurrence_source_path=str(spatial_occurrence_path),
            area_source_path=str(spatial_area_path),
            qa_issues=list(occurrence_issues) + list(area_issues),
            encoded_matrix=spatial_matrix,
            encoded_audit_rows=spatial_audit,
        )
        staging_window._apply_spatial_encoded_matrix(
            spatial_matrix,
            spatial_project,
            {"min_records_per_taxon_area": 1},
        )
        spatial_matrix_id = project.active_object_ids["range_matrix"]
        spatial_assignment_id = project.active_object_ids["spatial_assignment"]
        spatial_occurrence_id = project.active_object_ids["occurrence"]
        spatial_area_id = project.active_object_ids["area_definition"]
        assert spatial_matrix_id != matrix_item.object_id
        spatial_matrix_item = project.object_by_id(spatial_matrix_id)
        spatial_assignment_item = project.object_by_id(spatial_assignment_id)
        assert spatial_matrix_item.generated_by_run_id
        assert spatial_assignment_item.generated_by_run_id == spatial_matrix_item.generated_by_run_id
        spatial_probe_config = SDECConfig.default_for_areas(
            list(spatial_matrix.state_columns)
        )
        spatial_probe_run_id = staging_window._begin_project_dec_run(spatial_probe_config)
        spatial_probe_run = project.run_by_id(spatial_probe_run_id)
        assert spatial_probe_run.input_object_ids == [tree_item.object_id, spatial_matrix_id]
        spatial_encoding_run = project.run_by_id(spatial_matrix_item.generated_by_run_id)
        assert spatial_encoding_run.method == "Spatial range encoding"
        assert spatial_encoding_run.input_object_ids == [
            project.active_object_ids["occurrence"],
            project.active_object_ids["area_definition"],
        ]
        assert spatial_encoding_run.output_object_ids == [
            spatial_matrix_id,
            spatial_assignment_id,
        ]
        assert service.resolve_object_path(project, spatial_assignment_item).is_file()
        effective_occurrence_item = project.object_by_id(spatial_occurrence_id)
        assert effective_occurrence_item.metadata["effective_records_sha256"]
        embedded_records = deepcopy(occurrences)
        embedded_records[0].taxon += "_embedded"
        embedded_project = SpatialDataProject(
            occurrences=embedded_records,
            occurrence_source_path=str(
                service.resolve_object_path(project, effective_occurrence_item)
            ),
        )
        embedded_item = staging_window._register_project_spatial_source(
            embedded_project,
            "occurrence",
        )
        assert embedded_item.object_id != spatial_occurrence_id
        embedded_loaded, _embedded_issues = (
            staging_window.spatial_data_service.import_occurrences_csv(
                str(service.resolve_object_path(project, embedded_item))
            )
        )
        assert embedded_loaded[0].taxon == embedded_records[0].taxon
        service.set_active_object(project, "occurrence", spatial_occurrence_id)
        staging_window.current_spatial_project = spatial_project
        staging_window._fail_pending_project_dec_run("spatial matrix association probe")
        bgb_project_run = project.run_by_id(bgb_result_item.generated_by_run_id)
        original_bgb_inputs = list(bgb_project_run.input_object_ids)
        original_spatial_project = staging_window.current_spatial_project
        try:
            bgb_project_run.input_object_ids = [tree_item.object_id, spatial_matrix_id]
            staging_window.current_spatial_project = None
            staging_window._current_bsm_project_object_id = bsm_result_id
            linked_areas, linked_matrix = staging_window._bsm_visualization_context()
            assert len(linked_areas) == len(areas)
            assert linked_areas[0].display_name == "Edited area definition"
            assert linked_matrix is not None
        finally:
            bgb_project_run.input_object_ids = original_bgb_inputs
            staging_window.current_spatial_project = original_spatial_project
        service.set_active_object(project, "range_matrix", matrix_item.object_id)
        service.set_active_object(project, "spatial_assignment", "")
        staging_window._load_matrix_from_path(
            str(service.resolve_object_path(project, matrix_item))
        )

        external_bsm_bundle = temp / "external BSM bundle"
        shutil.copytree(Path(bsm_result.source_run_directory), external_bsm_bundle)
        service.set_active_object(project, "reconstruction_result", bgb_result_id)
        imported_bsm_run_id = staging_window._begin_project_bsm_import(
            external_bsm_bundle
        )
        imported_bsm_run = project.run_by_id(imported_bsm_run_id)
        imported_bsm_result = staging_window.biogeobears_service.stage_existing_bsm_events(
            external_bsm_bundle,
            service.resolve_relative_path(project, imported_bsm_run.run_directory),
        )
        staging_window._on_existing_biogeobears_bsm_loaded(imported_bsm_result)
        imported_bsm_result_id = project.active_object_ids["bsm_event_set"]
        imported_bsm_item = project.object_by_id(imported_bsm_result_id)
        assert imported_bsm_item is not None
        assert imported_bsm_item.metadata["source_reconstruction_object_id"] == ""
        assert imported_bsm_item.metadata["source_usage"] == "imported_existing_result"
        assert imported_bsm_run.input_object_ids == []
        assert imported_bsm_run.status == "completed"
        staging_window.close()
        app.processEvents()

        stale_run = service.begin_analysis_run(
            project,
            "Interrupted workflow probe",
            [tree_item.object_id],
            requested_config={"purpose": "recovery check"},
        )
        failed_run = service.begin_analysis_run(
            project,
            "DEC",
            [tree_item.object_id, matrix_item.object_id],
            requested_config=requested_config,
        )
        failed_run_dir = original_root / failed_run.run_directory
        failed_config = failed_run_dir / "run.conf"
        failed_log = failed_run_dir / "lagrange.log"
        failed_config.write_text("mode = optimize\n", encoding="utf-8")
        failed_log.write_text("deliberate workflow-check failure\n", encoding="utf-8")
        service.fail_analysis_run(
            project,
            failed_run.run_id,
            "deliberate workflow-check failure",
            generated_config_path=failed_config,
            log_paths=[failed_log],
            engine={"path": str(ENGINE_PATH)},
        )
        assert failed_run.status == "failed"
        assert failed_run.generated_config_path.endswith("run.conf")
        assert failed_run.log_paths[0].endswith("lagrange.log")

        changed_source = temp / "changed_occurrence.csv"
        changed_source.write_text("taxon,longitude,latitude\nA,1,2\n", encoding="utf-8")
        changed_item = service.import_data_object(project, changed_source, "occurrence")
        changed_project_path = service.resolve_object_path(project, changed_item)
        changed_project_path.write_text("taxon,longitude,latitude\nB,3,4\n", encoding="utf-8")
        try:
            service.verify_object_path(project, changed_item)
        except ValueError as exc:
            assert "has changed since it was registered" in str(exc)
        else:
            raise AssertionError("Changed project objects must fail hash verification.")
        repaired_item = service.import_data_object(
            project,
            changed_source,
            "occurrence",
        )
        assert repaired_item.object_id == changed_item.object_id
        assert service.verify_object_path(project, repaired_item).read_text(
            encoding="utf-8"
        ) == changed_source.read_text(encoding="utf-8")

        manifest_path = original_root / service.MANIFEST_FILENAME
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["format"] == "rasp5_project"
        assert manifest["schema_version"] == 1
        assert manifest["analysis_runs"][0]["status"] == "completed"
        assert manifest["analysis_runs"][0]["outputs"] == [result_item.object_id]
        assert manifest["analysis_runs"][0]["requested_config"]["area_names"] == ["A", "B", "C", "D"]
        assert manifest["analysis_runs"][0]["requested_config"]["input_profile"]["source_columns"] == [
            "State"
        ]
        assert manifest["analysis_runs"][0]["effective_parameters"]["engine_reported"]
        assert manifest["analysis_runs"][-1]["status"] == "failed"
        assert manifest["analysis_runs"][-1]["generated_config_path"].endswith("run.conf")
        assert manifest["analysis_runs"][-1]["log_paths"][0].endswith("lagrange.log")
        assert str(original_root) not in manifest_path.read_text(encoding="utf-8")
        assert (original_root / run.run_directory / "run.json").is_file()
        assert (original_root / run.run_directory / "summary.txt").is_file()

        shutil.move(str(original_root), str(moved_root))
        reopened = service.open(moved_root)
        assert Path(reopened.root_path) == moved_root.resolve()
        reopened_tree_item = reopened.object_by_id(tree_item.object_id)
        reopened_tree_set_item = reopened.object_by_id(tree_set_item.object_id)
        reopened_matrix_item = reopened.object_by_id(matrix_item.object_id)
        reopened_result_item = reopened.object_by_id(result_item.object_id)
        reopened_sdiva_item = reopened.object_by_id(sdiva_result_id)
        reopened_sdec_item = reopened.object_by_id(sdec_result_id)
        reopened_sbgb_item = reopened.object_by_id(sbgb_result_id)
        reopened_bayarea_item = reopened.object_by_id(bayarea_result_id)
        reopened_bbm_item = reopened.object_by_id(bbm_result_id)
        reopened_bsm_item = reopened.object_by_id(bsm_result_item.object_id)
        reopened_layout_item = reopened.object_by_id(layout_item.object_id)
        reopened_imported_bsm_item = reopened.object_by_id(imported_bsm_item.object_id)
        reopened_spatial_assignment_item = reopened.object_by_id(spatial_assignment_id)
        reopened_matching_area_item = reopened.object_by_id(matching_area_item.object_id)
        assert service.resolve_object_path(reopened, reopened_tree_item).is_file()
        assert service.resolve_object_path(reopened, reopened_tree_set_item).is_file()
        assert service.resolve_object_path(reopened, reopened_matrix_item).is_file()
        assert service.resolve_object_path(reopened, reopened_result_item).is_file()
        assert service.resolve_object_path(reopened, reopened_sdiva_item).is_file()
        assert service.resolve_object_path(reopened, reopened_sdec_item).is_file()
        assert service.resolve_object_path(reopened, reopened_sbgb_item).is_file()
        assert service.resolve_object_path(reopened, reopened_bayarea_item).is_file()
        assert service.resolve_object_path(reopened, reopened_bbm_item).is_file()
        assert service.resolve_object_path(reopened, reopened_bsm_item).is_file()
        assert service.resolve_object_path(reopened, reopened_layout_item).is_file()
        assert service.resolve_object_path(reopened, reopened_imported_bsm_item).is_file()
        assert service.resolve_object_path(reopened, reopened_spatial_assignment_item).is_file()
        assert service.resolve_object_path(reopened, reopened_matching_area_item).is_file()

        window = MainWindow()
        window._set_current_project(reopened, restore=True)
        assert reopened.run_by_id(stale_run.run_id).status == "interrupted"
        assert "previous RASP5 session ended" in reopened.run_by_id(stale_run.run_id).error_message
        assert window.current_tree is not None
        assert window.current_tree_collection is not None
        assert window.current_tree_collection.raw_tree_count == 2
        assert window.current_matrix is not None
        assert window.current_dec_result is None
        assert window.current_result_window is None
        assert window.project_explorer.run_analysis_button.isEnabled()
        service.set_active_object(reopened, "occurrence", spatial_occurrence_id)
        service.set_active_object(reopened, "area_definition", spatial_area_id)
        service.set_active_object(reopened, "range_matrix", spatial_matrix_id)
        service.set_active_object(reopened, "spatial_assignment", spatial_assignment_id)
        window._load_matrix_from_path(
            str(service.resolve_object_path(reopened, reopened.object_by_id(spatial_matrix_id)))
        )
        window.current_spatial_project = None
        restored_spatial = window._load_project_spatial_sources(force=True)
        assert len(restored_spatial.occurrences) == len(occurrences)
        assert len(restored_spatial.areas) == len(areas)
        assert len(restored_spatial.encoded_audit_rows) == len(spatial_audit)
        assert restored_spatial.encoded_matrix is window.current_matrix
        assert restored_spatial.areas[0].display_name == "Edited area definition"
        assert restored_spatial.areas[0].color == "#123456"
        Path(restored_spatial.occurrence_source_path).resolve().relative_to(moved_root.resolve())
        Path(restored_spatial.area_source_path).resolve().relative_to(moved_root.resolve())
        service.set_active_object(reopened, "range_matrix", matrix_item.object_id)
        service.set_active_object(reopened, "spatial_assignment", "")
        window._load_matrix_from_path(
            str(service.resolve_object_path(reopened, reopened_matrix_item))
        )
        window._load_project_spatial_sources(force=True)
        window._refresh_project_explorer()
        warning_messages = []
        original_warning = QMessageBox.warning
        QMessageBox.warning = lambda _parent, title, message: warning_messages.append((title, message))
        try:
            window._pending_dec_project_run_id = run.run_id
            window._refresh_project_explorer()
            assert not window.project_explorer.run_analysis_button.isEnabled()
            assert window._project_switch_blocked()
            window.run_dec()
            assert any("already running" in message for _title, message in warning_messages)
            window._pending_dec_project_run_id = ""
            window.sdiva_worker = object()
            assert window._project_switch_blocked()
            active_matrix_id = reopened.active_object_ids["range_matrix"]
            window._refresh_project_explorer()
            window.project_explorer.select_object(spatial_matrix_id)
            app.processEvents()
            assert not window.project_explorer.open_button.isEnabled()
            window._activate_project_object(spatial_matrix_id)
            assert reopened.active_object_ids["range_matrix"] == active_matrix_id
            chooser_called = []
            original_choose_file = window._choose_file
            window._choose_file = lambda *_args, **_kwargs: chooser_called.append(True)
            try:
                window.open_matrix_file()
            finally:
                window._choose_file = original_choose_file
            assert chooser_called == []
        finally:
            QMessageBox.warning = original_warning
            window._pending_dec_project_run_id = ""
            window.sdiva_worker = None
            window._refresh_project_explorer()
        assert window.project_explorer.run_analysis_button.isEnabled()
        assert "Psychotria project" in window.windowTitle()
        window._inspect_project_run(run.run_id)
        run_text = window.center_info.toPlainText()
        assert "Requested configuration" in run_text
        assert "Effective engine parameters" in run_text
        window._activate_project_object(result_item.object_id)
        assert window.current_dec_result is None
        reopened_dec_context = window._get_active_result_context()
        assert reopened_dec_context["project_object_id"] == result_item.object_id
        assert len(reopened_dec_context["result"].node_results) > 0
        assert window.current_result_window is not None
        assert window.current_result_window.isVisible()
        assert window.current_result_window.windowTitle().endswith("DEC")

        window._activate_project_object(diva_result_item.object_id)
        assert window.current_result is None
        assert reopened.active_object_ids["reconstruction_result"] == diva_result_item.object_id
        reopened_diva_context = window._get_active_result_context()
        assert reopened_diva_context["project_object_id"] == diva_result_item.object_id
        assert len(reopened_diva_context["result"].node_results) > 0
        assert window.current_result_window.windowTitle().endswith("DIVA")

        window.current_result_window.close()
        window.current_result_window = None
        window._project_reconstruction_result_cache.clear()
        window.current_method_name = "S-DEC"
        window.open_result_window()
        lazy_diva_context = window._get_active_result_context()
        assert lazy_diva_context["project_object_id"] == diva_result_item.object_id
        assert len(lazy_diva_context["result"].node_results) > 0
        assert window.current_result is None
        assert window.current_result_window.isVisible()
        assert window.current_result_window.windowTitle().endswith("DIVA")

        window._activate_project_object(result_item.object_id)
        switched_dec = window._get_active_result_context()
        assert switched_dec["project_object_id"] == result_item.object_id
        assert window.current_result_window.current_result is switched_dec["result"]
        assert switched_dec["result"].node_results == reopened_dec_context["result"].node_results
        assert window.current_result is None and window.current_dec_result is None

        window._activate_project_object(reopened_sdiva_item.object_id)
        sdiva_context = window._get_active_result_context()
        assert window.current_sdiva_result is None
        assert sdiva_context["result"].node_results
        assert sdiva_context["project_object_id"] == reopened_sdiva_item.object_id
        assert window.current_result_window.current_result is sdiva_context["result"]
        assert window.current_sdiva_config is not None
        assert sdiva_context["method_name"] == "S-DIVA"

        window._activate_project_object(reopened_sdec_item.object_id)
        sdec_context = window._get_active_result_context()
        assert window.current_sdec_result is None
        assert sdec_context["result"].node_results
        assert sdec_context["project_object_id"] == reopened_sdec_item.object_id
        assert window.current_result_window.current_result is sdec_context["result"]
        assert window.current_sdec_config is not None
        assert sdec_context["method_name"] == "S-DEC"

        window._activate_project_object(reopened_sbgb_item.object_id)
        sbgb_context = window._get_active_result_context()
        assert window.current_biogeobears_result is None
        assert sbgb_context["result"].node_results
        assert sbgb_context["project_object_id"] == reopened_sbgb_item.object_id
        assert window.current_result_window.current_result is sbgb_context["result"]
        assert window.current_sbgb_config is not None
        assert sbgb_context["method_name"].startswith("S-BioGeoBEARS-")

        window._activate_project_object(bgb_result_item.object_id)
        bgb_context = window._get_active_result_context()
        assert window.current_biogeobears_result is None
        assert bgb_context["result"].node_results
        assert bgb_context["project_object_id"] == bgb_result_item.object_id
        assert window.current_result_window.current_result is bgb_context["result"]
        assert bgb_context["method_name"].startswith("BioGeoBEARS-")
        assert window.current_biogeobears_config is not None
        assert window.current_biogeobears_config.model_name == bgb_config.model_name
        with patch.object(window, "open_result_window") as opened:
            try:
                window._apply_biogeobears_result(bgb_context["result"])
            except ValueError as exc:
                assert "not registered" in str(exc)
            else:
                raise AssertionError("A project result without a pending run must not use the legacy path")
            opened.assert_not_called()

        window._activate_project_object(reopened_bayarea_item.object_id)
        bayarea_context = window._get_active_result_context()
        assert bayarea_context["method_name"] == "BayArea"
        assert bayarea_context["project_object_id"] == reopened_bayarea_item.object_id
        assert window.current_result_window.current_result is bayarea_context["result"]
        assert window.current_bayarea_config is not None
        assert window.current_biogeobears_result is None
        assert bayarea_context["result"].node_results
        bayarea_parameters_path = str(
            bayarea_context["result"].model_statistics.get(
                "parameters_path",
                "",
            )
            or ""
        )
        assert Path(bayarea_parameters_path).is_file()
        Path(bayarea_parameters_path).resolve().relative_to(moved_root.resolve())

        window._activate_project_object(reopened_bbm_item.object_id)
        bbm_context = window._get_active_result_context()
        assert bbm_context["method_name"] == "BBM"
        assert bbm_context["project_object_id"] == reopened_bbm_item.object_id
        assert window.current_result_window.current_result is bbm_context["result"]
        assert window.current_bbm_config is not None
        assert window.current_biogeobears_result is None
        assert bbm_context["result"].node_results
        bbm_run1_path = str(
            bbm_context["result"].model_statistics.get("run1_p_path", "")
            or ""
        )
        assert Path(bbm_run1_path).is_file()
        Path(bbm_run1_path).resolve().relative_to(moved_root.resolve())

        window.current_bgb_bsm_event_result = None
        standalone_bsm = window._load_project_bsm_result(reopened_imported_bsm_item)
        assert int(standalone_bsm.summary.get("nummaps", 0) or 0) == bsm_nummaps
        assert standalone_bsm.summary.get("load_index_status") == "hit"
        assert window._bsm_visualization_context() == ([], None)

        window.project_explorer.select_object(bgb_result_item.object_id)
        app.processEvents()
        assert window.project_explorer.downstream_button.text() == "Generate BSM"
        assert window.project_explorer.downstream_button.isEnabled()
        window.project_explorer.select_object(reopened_bsm_item.object_id)
        app.processEvents()
        assert window.project_explorer.downstream_button.text() == "Open Network"
        assert window.project_explorer.downstream_button.isEnabled()

        window._activate_project_bsm_inputs(reopened_bsm_item)
        restored_bsm = window._load_project_bsm_result(reopened_bsm_item)
        assert window.current_bgb_bsm_event_result is restored_bsm
        assert int(restored_bsm.summary.get("nummaps", 0) or 0) == bsm_nummaps
        assert restored_bsm.summary.get("load_index_status") == "hit"
        assert window.current_biogeobears_config.model_name == bgb_config.model_name
        generated_areas, generated_matrix = window._bsm_visualization_context()
        assert generated_areas == []
        assert generated_matrix is not None

        window.project_explorer.select_object(reopened_layout_item.object_id)
        app.processEvents()
        assert window.project_explorer.open_button.isEnabled()
        assert window.project_explorer.export_run_button.isEnabled()
        assert window.project_explorer.delete_run_button.isEnabled()
        assert "edges" in window.project_explorer._object_status(reopened_layout_item)
        opened_layouts = []
        layout_count_before = len(reopened.objects_of_type("bsm_network_layout"))
        layout_save_errors = []
        original_editor_exec = BSMNetworkMapEditorDialog.exec_
        original_critical = QMessageBox.critical

        def capture_opened_layout(dialog):
            restored_payload = dialog.build_layout_payload()
            opened_layouts.append(
                {
                    "mode": dialog._active_layout_mode,
                    "projection": str(dialog.projection_combo.currentData() or ""),
                    "area_codes": [area.area_code for area in dialog.area_records],
                    "controls": deepcopy(restored_payload["controls"]),
                    "edge_layout": deepcopy(restored_payload["edges"][layout_edge_key]),
                }
            )
            dialog._request_project_save()
            return 0

        BSMNetworkMapEditorDialog.exec_ = capture_opened_layout
        QMessageBox.critical = lambda _parent, title, message: layout_save_errors.append(
            (title, message)
        )
        try:
            window._activate_project_object(reopened_layout_item.object_id)
        finally:
            BSMNetworkMapEditorDialog.exec_ = original_editor_exec
            QMessageBox.critical = original_critical
        assert not layout_save_errors
        assert opened_layouts
        assert opened_layouts[-1]["mode"] == "map"
        assert opened_layouts[-1]["projection"] == layout_payload["projection"]
        assert opened_layouts[-1]["area_codes"] == ["A", "B", "C", "D"]
        assert opened_layouts[-1]["controls"] == layout_payload["controls"]
        assert opened_layouts[-1]["edge_layout"] == saved_edge_layout
        layout_versions = reopened.objects_of_type("bsm_network_layout")
        assert len(layout_versions) == layout_count_before + 1
        resaved_layout = next(
            candidate
            for candidate in layout_versions
            if candidate.object_id != reopened_layout_item.object_id
        )
        assert (
            resaved_layout.metadata["source_area_definition_object_id"]
            == reopened_matching_area_item.object_id
        )
        assert (
            resaved_layout.metadata["source_range_matrix_object_id"]
            == reopened_matrix_item.object_id
        )
        service.resolve_object_path(reopened, reopened_layout_item).resolve().relative_to(
            moved_root.resolve()
        )
        assert reopened.active_object_ids["bsm_event_set"] == reopened_bsm_item.object_id
        assert window._current_bsm_project_object_id == reopened_bsm_item.object_id

        generated_manifest = list(
            reopened_bsm_item.metadata.get("source_file_manifest", []) or []
        )
        ana_record = next(
            record
            for record in generated_manifest
            if str(record.get("path", "")).endswith("bsm_ana_events.csv")
        )
        ana_path = service.resolve_relative_path(reopened, ana_record["path"])
        ana_bytes = ana_path.read_bytes()
        ana_stat = ana_path.stat()
        try:
            ana_path.write_bytes(ana_bytes + b"\n")
            try:
                window._load_project_bsm_result(reopened_bsm_item)
            except ValueError as exc:
                assert "files have changed" in str(exc)
            else:
                raise AssertionError("Modified BSM event data must fail project provenance verification.")
        finally:
            ana_path.write_bytes(ana_bytes)
            os.utime(
                str(ana_path),
                ns=(ana_stat.st_atime_ns, ana_stat.st_mtime_ns),
            )

        mixed_matrix_path = moved_root / "mixed_range_columns.csv"
        mixed_matrix_path.write_text(
            "Name,Primary,Alternate\nTaxon_1,A,B\nTaxon_2,B,A\n",
            encoding="utf-8",
        )
        window._load_matrix_from_path(str(mixed_matrix_path), preferred_column="Alternate")
        assert window.current_selected_trait_column == "Alternate"
        assert window._range_matrix_profile()["source_columns"] == ["Alternate"]
        alternate_profile = dict(window._range_matrix_profile())
        recorded_alternate_profile = {
            "mode": alternate_profile["mode"],
            "preferred_column": "Alternate",
            "source_columns": list(alternate_profile["source_columns"]),
            "area_names": list(alternate_profile["area_names"]),
        }
        window.current_selected_trait_column = "Primary"
        recorded_matrix = window._range_matrix_view_for_input_profile(
            recorded_alternate_profile
        )
        assert recorded_matrix.range_taxon_ranges == ["B", "A"]
        window.current_selected_trait_column = "Alternate"
        column_warnings = []
        original_warning = QMessageBox.warning
        window.sdiva_worker = object()
        QMessageBox.warning = lambda _parent, title, message: column_warnings.append(
            (title, message)
        )
        try:
            window._on_matrix_trait_column_selected("Primary")
        finally:
            window.sdiva_worker = None
            QMessageBox.warning = original_warning
        assert window.current_selected_trait_column == "Alternate"
        assert column_warnings and column_warnings[-1][0] == "Analysis Running"

        package_path = temp / "layout_run_package.zip"
        package_report = service.package_analysis_run(
            reopened,
            resaved_layout.generated_by_run_id,
            package_path,
        )
        assert package_report["run_count"] >= 3
        assert package_report["file_count"] > 0
        assert package_path.is_file()
        with zipfile.ZipFile(str(package_path), "r") as archive:
            package_manifest = json.loads(
                archive.read(service.RUN_PACKAGE_FILENAME).decode("utf-8")
            )
            archive_names = set(archive.namelist())
        assert package_manifest["format"] == service.RUN_PACKAGE_FORMAT
        assert (
            package_manifest["selected_run_id"]
            == resaved_layout.generated_by_run_id
        )
        packaged_run_ids = {
            item["id"] for item in package_manifest["analysis_runs"]
        }
        assert resaved_layout.generated_by_run_id in packaged_run_ids
        assert reopened_bsm_item.generated_by_run_id in packaged_run_ids
        assert "project/%s" % resaved_layout.relative_path in archive_names
        assert "project/%s" % reopened_bsm_item.relative_path in archive_names
        assert "project/%s" % reopened_matrix_item.relative_path in archive_names
        assert "project/%s" % reopened_matching_area_item.relative_path in archive_names
        assert all(
            "project/%s" % record["path"] in archive_names
            for record in reopened_bsm_item.metadata["source_file_manifest"]
        )

        duplicate_run = service.begin_analysis_run(
            reopened,
            "Import BioGeoBEARS BSM",
            [],
            requested_config={"source_path": "already managed"},
        )
        duplicate_bsm_item = service.register_result_object(
            reopened,
            duplicate_run.run_id,
            object_type="bsm_event_set",
            name="Duplicate managed BSM reference",
            result_path=service.resolve_object_path(reopened, reopened_bsm_item),
            metadata={"source_usage": "imported_existing_result"},
        )
        external_config = moved_root / "derived" / "duplicate_import.conf"
        external_log = moved_root / "derived" / "duplicate_import.log"
        foreign_run_log = (
            service.resolve_relative_path(
                reopened,
                reopened.run_by_id(
                    reopened_bsm_item.generated_by_run_id
                ).run_directory,
            )
            / "shared_unregistered.log"
        )
        external_config.write_text("mode = import\n", encoding="utf-8")
        external_log.write_text("import complete\n", encoding="utf-8")
        foreign_run_log.write_text("owned by the BSM run\n", encoding="utf-8")
        service.complete_analysis_run(
            reopened,
            duplicate_run.run_id,
            generated_config_path=external_config,
            log_paths=[external_log, foreign_run_log],
        )
        duplicate_package_path = temp / "duplicate_reference_package.zip"
        service.package_analysis_run(
            reopened,
            duplicate_run.run_id,
            duplicate_package_path,
        )
        with zipfile.ZipFile(str(duplicate_package_path), "r") as archive:
            duplicate_archive_names = set(archive.namelist())
        assert "project/derived/duplicate_import.conf" in duplicate_archive_names
        assert "project/derived/duplicate_import.log" in duplicate_archive_names
        duplicate_delete = service.delete_analysis_run(
            reopened,
            duplicate_run.run_id,
        )
        assert not duplicate_delete["undeleted_paths"]
        assert reopened.object_by_id(duplicate_bsm_item.object_id) is None
        assert service.resolve_object_path(reopened, reopened_bsm_item).is_file()
        assert not external_config.exists()
        assert not external_log.exists()
        assert foreign_run_log.is_file()

        try:
            service.delete_analysis_run(
                reopened,
                reopened_bsm_item.generated_by_run_id,
            )
        except ValueError as exc:
            assert "downstream runs" in str(exc)
        else:
            raise AssertionError("A BSM result used by saved layouts must not be deleted.")

        cache_file = moved_root / service.CACHE_DIRECTORY / "previews" / "thumb.bin"
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_bytes(b"rebuildable cache")
        preserved_bsm_run = reopened.run_by_id(
            reopened_bsm_item.generated_by_run_id
        )
        preserved_run_file = (
            service.resolve_relative_path(
                reopened,
                preserved_bsm_run.run_directory,
            )
            / "must_remain.txt"
        )
        preserved_run_file.write_text("complete run artifact\n", encoding="utf-8")
        matrix_before_cache_clear = window.current_matrix
        window.clear_current_project_cache()
        assert window.project_cache_clear_worker is not None
        deadline = time.time() + 10.0
        while window.project_cache_clear_worker is not None and time.time() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert window.project_cache_clear_worker is None
        assert not cache_file.exists()
        assert preserved_run_file.is_file()
        assert window.current_matrix is matrix_before_cache_clear

        deleted_layout_path = service.resolve_object_path(reopened, resaved_layout)
        deleted_layout_run_dir = service.resolve_relative_path(
            reopened,
            reopened.run_by_id(resaved_layout.generated_by_run_id).run_directory,
        )
        original_save = service.save

        def fail_deletion_save(_project):
            raise OSError("simulated deletion manifest save failure")

        service.save = fail_deletion_save
        try:
            try:
                service.delete_analysis_run(
                    reopened,
                    resaved_layout.generated_by_run_id,
                )
            except OSError as exc:
                assert "simulated deletion manifest save failure" in str(exc)
            else:
                raise AssertionError("Deletion must report a manifest save failure.")
        finally:
            service.save = original_save
        assert reopened.object_by_id(resaved_layout.object_id) is not None
        assert reopened.run_by_id(resaved_layout.generated_by_run_id) is not None
        assert deleted_layout_path.is_file()
        assert deleted_layout_run_dir.is_dir()

        delete_report = service.delete_analysis_run(
            reopened,
            resaved_layout.generated_by_run_id,
        )
        assert not delete_report["undeleted_paths"]
        assert reopened.object_by_id(resaved_layout.object_id) is None
        assert reopened.run_by_id(resaved_layout.generated_by_run_id) is None
        assert not deleted_layout_path.exists()
        assert not deleted_layout_run_dir.exists()
        assert service.resolve_object_path(reopened, reopened_layout_item).is_file()
        assert service.resolve_object_path(reopened, reopened_bsm_item).is_file()
        assert preserved_run_file.is_file()

        ui_delete_run = service.begin_analysis_run(
            reopened,
            "UI delete probe",
            [],
        )
        ui_delete_run_dir = service.resolve_relative_path(
            reopened,
            ui_delete_run.run_directory,
        )
        ui_delete_result_path = ui_delete_run_dir / "leaf_result.json"
        ui_delete_result_path.write_text("{}\n", encoding="utf-8")
        ui_delete_item = service.register_result_object(
            reopened,
            ui_delete_run.run_id,
            object_type="bsm_network_layout",
            name="UI delete probe result",
            result_path=ui_delete_result_path,
        )
        service.complete_analysis_run(reopened, ui_delete_run.run_id)
        window._refresh_project_explorer(select_object_id=ui_delete_item.object_id)
        unrelated_result_window = QDialog(window)
        unrelated_result_window.show()
        window.current_result_window = unrelated_result_window
        matrix_before_ui_delete = window.current_matrix
        original_question = QMessageBox.question
        QMessageBox.question = lambda *_args, **_kwargs: QMessageBox.Yes
        try:
            window._delete_project_run(ui_delete_run.run_id)
            assert window.project_run_delete_worker is not None
            deadline = time.time() + 10.0
            while window.project_run_delete_worker is not None and time.time() < deadline:
                app.processEvents()
                time.sleep(0.01)
        finally:
            QMessageBox.question = original_question
        assert window.project_run_delete_worker is None
        assert reopened.run_by_id(ui_delete_run.run_id) is None
        assert reopened.object_by_id(ui_delete_item.object_id) is None
        assert not ui_delete_run_dir.exists()
        assert unrelated_result_window.isVisible()
        assert window.current_matrix is matrix_before_ui_delete
        unrelated_result_window.close()
        window.current_result_window = None
        window.close()
        app.processEvents()

        recovery_root = temp / "deletion recovery project"
        recovery_project = service.create(recovery_root, name="Deletion recovery")
        recovery_run = service.begin_analysis_run(
            recovery_project,
            "Recovery probe",
            [],
        )
        recovery_run_dir = service.resolve_relative_path(
            recovery_project,
            recovery_run.run_directory,
        )
        recovery_result_path = recovery_run_dir / "result.json"
        recovery_result_path.write_text("{}\n", encoding="utf-8")
        service.register_result_object(
            recovery_project,
            recovery_run.run_id,
            object_type="reconstruction_result",
            name="Recovery probe result",
            result_path=recovery_result_path,
        )
        service.complete_analysis_run(recovery_project, recovery_run.run_id)

        def stage_interrupted_deletion(project, run):
            run_dir = service.resolve_relative_path(project, run.run_directory)
            stage_root = (
                Path(project.root_path)
                / service.CACHE_DIRECTORY
                / "deletions"
                / (run.run_id + "_crash_probe")
            )
            stage_root.mkdir(parents=True)
            (stage_root / service.DELETION_JOURNAL_FILENAME).write_text(
                json.dumps(
                    {
                        "format": "rasp5_run_deletion",
                        "run_id": run.run_id,
                        "run_directory": run.run_directory,
                        "external_artifacts": [],
                    }
                ) + "\n",
                encoding="utf-8",
            )
            shutil.move(str(run_dir), str(stage_root / "run"))
            return stage_root, run_dir

        open_recovery_stage, open_recovery_run_dir = stage_interrupted_deletion(
            recovery_project,
            recovery_run,
        )
        recovered_project = service.open(recovery_root)
        assert recovered_project.run_by_id(recovery_run.run_id) is not None
        assert open_recovery_run_dir.is_dir()
        assert not open_recovery_stage.exists()

        cache_recovery_stage, cache_recovery_run_dir = stage_interrupted_deletion(
            recovered_project,
            recovered_project.run_by_id(recovery_run.run_id),
        )
        service.clear_project_cache(recovered_project)
        assert cache_recovery_run_dir.is_dir()
        assert not cache_recovery_stage.exists()
        assert recovery_result_path.is_file()

        protected_cache_file = (
            recovery_root / service.CACHE_DIRECTORY / "legacy_registered.log"
        )
        protected_cache_file.write_text("registered log\n", encoding="utf-8")
        recovered_run = recovered_project.run_by_id(recovery_run.run_id)
        recovered_run.log_paths = ["cache/legacy_registered.log"]
        service.save(recovered_project)
        try:
            service.clear_project_cache(recovered_project)
        except ValueError as exc:
            assert "manifest still references" in str(exc)
        else:
            raise AssertionError("Cache cleanup must preserve manifest-recorded files.")
        assert protected_cache_file.is_file()
        recovered_run.log_paths = []
        service.save(recovered_project)
        service.clear_project_cache(recovered_project)
        assert not protected_cache_file.exists()

        cache_guard_run = service.begin_analysis_run(
            recovered_project,
            "Cache registration guard",
            [],
        )
        guarded_log = recovery_root / service.CACHE_DIRECTORY / "guarded.log"
        guarded_log.write_text("must not be registered\n", encoding="utf-8")
        try:
            service.complete_analysis_run(
                recovered_project,
                cache_guard_run.run_id,
                log_paths=[guarded_log],
            )
        except ValueError as exc:
            assert "cannot be stored in the project cache" in str(exc)
        else:
            raise AssertionError("Persistent run logs must not be registered in cache.")
        assert cache_guard_run.status == "running"
        try:
            service.build_file_manifest(recovered_project, [guarded_log])
        except ValueError as exc:
            assert "cannot be registered from the cache" in str(exc)
        else:
            raise AssertionError("Source manifests must reject project cache files.")
        guarded_log.unlink()
        service.fail_analysis_run(
            recovered_project,
            cache_guard_run.run_id,
            "cache guard verified",
        )

        source_owner_run = service.begin_analysis_run(
            recovered_project,
            "Source owner",
            [],
        )
        source_owner_dir = service.resolve_relative_path(
            recovered_project,
            source_owner_run.run_directory,
        )
        owned_source_path = source_owner_dir / "owned_source.csv"
        owned_result_path = source_owner_dir / "owner_result.json"
        owned_source_path.write_text("source\n", encoding="utf-8")
        owned_result_path.write_text("{}\n", encoding="utf-8")
        service.register_result_object(
            recovered_project,
            source_owner_run.run_id,
            object_type="reconstruction_result",
            name="Source owner result",
            result_path=owned_result_path,
        )
        service.complete_analysis_run(recovered_project, source_owner_run.run_id)

        source_consumer_run = service.begin_analysis_run(
            recovered_project,
            "Source manifest consumer",
            [],
        )
        source_consumer_dir = service.resolve_relative_path(
            recovered_project,
            source_consumer_run.run_directory,
        )
        consumer_result_path = source_consumer_dir / "consumer_result.json"
        consumer_result_path.write_text("{}\n", encoding="utf-8")
        service.register_result_object(
            recovered_project,
            source_consumer_run.run_id,
            object_type="bsm_event_set",
            name="Source manifest consumer result",
            result_path=consumer_result_path,
            metadata={
                "source_file_manifest": service.build_file_manifest(
                    recovered_project,
                    [owned_source_path],
                )
            },
        )
        service.complete_analysis_run(recovered_project, source_consumer_run.run_id)
        try:
            service.delete_analysis_run(recovered_project, source_owner_run.run_id)
        except ValueError as exc:
            assert "source manifest" in str(exc)
        else:
            raise AssertionError(
                "A run directory used by another object's source manifest must be kept."
            )
        assert owned_source_path.is_file()
        service.delete_analysis_run(recovered_project, source_consumer_run.run_id)
        service.delete_analysis_run(recovered_project, source_owner_run.run_id)
        assert not source_owner_dir.exists()

    dore_inputs = ROOT / "data" / "benchmarks" / "dore_ponerinae" / "final_inputs"
    import_plan = ProjectImportService().scan(dore_inputs)
    assert any(Path(item.path).suffix.lower() == ".xlsx" for item in import_plan.matrix_candidates)

    print(
        "Project workflow checks passed: portable spatial/DIVA/S-DIVA/DEC/S-DEC/"
        "BioGeoBEARS/S-BioGeoBEARS/BayArea/BBM/BSM object restore, persistent BSM layouts, "
        "run packaging/deletion, cache-only cleanup, and explicit area attachment."
    )


if __name__ == "__main__":
    def unexpected_critical(_parent, title, message):
        raise AssertionError("%s: %s" % (title, message))

    # Report unexpected GUI errors directly instead of opening offscreen modals.
    with patch.object(QMessageBox, "critical", side_effect=unexpected_critical):
        main()
