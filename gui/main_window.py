from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QKeySequence, QTextCursor
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QFileDialog,
    QDockWidget,
    QDialog,
    QGroupBox,
    QLabel,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QMainWindow,
    QMessageBox,
    QTextEdit,
    QWidget,
)

from collections import Counter
from copy import deepcopy
from dataclasses import asdict, fields, replace
from pathlib import Path
from tempfile import TemporaryDirectory
import json


from application.services.diva_analysis_service import DivaAnalysisService
from application.services.sdiva_analysis_service import SDivaAnalysisService
from application.services.dec_analysis_service import DECAnalysisService
from application.services.sdec_analysis_service import SDECAnalysisService
from application.services.biogeobears_analysis_service import BioGeoBEARSAnalysisService
from application.services.sbgb_analysis_service import SBGBAnalysisService
from application.services.bayarea_analysis_service import BayAreaAnalysisService
from application.services.bbm_analysis_service import BBMAnalysisService
from application.services.bayestraits_analysis_service import BayesTraitsAnalysisService
from application.services.phytools_analysis_service import PhytoolsAnalysisService
from application.services.sphytools_analysis_service import SPhytoolsAnalysisService
from application.services.dtt_analysis_service import DTTAnalysisService
from application.services.taxon_match_service import TaxonMatchService
from application.services.tree_collection_prepare_service import TreeCollectionPrepareService
from application.services.biogeobears_model_test_service import BioGeoBEARSModelTestService
from application.services.biogeo_rs_model_service import BiogeoRSModelService
from application.services.biogeo_rs_bsm_service import BiogeoRSBSMService
from application.services.biogeo_rs_source_service import BiogeoRSSourceService
from application.services.biogeo_rs_posterior_service import BiogeoRSPosteriorService
from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
from application.services.sbiogeo_rs_analysis_service import SBiogeoRSAnalysisService
from gui.workers.sbiogeo_rs_run_worker import SBiogeoRSRunWorker
from application.services.project_import_service import ProjectImportService
from application.services.project_edit_lock import ProjectEditLock, ProjectInUseError
from application.services.project_service import ProjectService
from application.services.biogeographic_result_snapshot_service import (
    BiogeographicResultSnapshotService,
)
from application.services.trait_result_snapshot_service import TraitResultSnapshotService
from application.services.model_comparison_snapshot_service import ModelComparisonSnapshotService
from application.services.result_schema_adapter import ResultSchemaAdapterFactory
from application.services.heuristic_event_summary_service import HeuristicEventSummaryService
from application.services.preflight_validation_service import PreflightValidationService
from application.services.spatial_data_service import SpatialDataService


from gui.workers.diva_run_worker import DivaRunWorker
from gui.workers.sdiva_run_worker import SDivaRunWorker
from gui.workers.dec_run_worker import DECRunWorker
from gui.workers.sdec_run_worker import SDECRunWorker
from gui.workers.biogeobears_run_worker import BioGeoBEARSRunWorker
from gui.workers.biogeobears_bsm_event_worker import BioGeoBEARSBSMEventWorker
from gui.workers.biogeobears_bsm_load_worker import BioGeoBEARSBSMLoadWorker
from gui.workers.sbgb_run_worker import SBGBRunWorker
from gui.workers.bayarea_run_worker import BayAreaRunWorker
from gui.workers.bbm_run_worker import BBMRunWorker
from gui.workers.bayestraits_run_worker import BayesTraitsRunWorker
from gui.workers.phytools_run_worker import PhytoolsRunWorker
from gui.workers.sphytools_run_worker import SPhytoolsRunWorker
from gui.workers.dtt_run_worker import DTTRunWorker
from gui.workers.biogeobears_model_test_worker import BioGeoBEARSModelTestWorker
from gui.workers.biogeo_rs_model_worker import BiogeoRSModelWorker
from gui.workers.biogeo_rs_bsm_worker import BiogeoRSBSMWorker
from gui.workers.biogeo_rs_posterior_worker import BiogeoRSPosteriorWorker
from gui.workers.project_cache_clear_worker import ProjectCacheClearWorker
from gui.workers.project_run_delete_worker import ProjectRunDeleteWorker
from gui.workers.project_run_package_worker import ProjectRunPackageWorker


from domain.models.sdiva_config import SDivaConfig, infer_sdiva_area_names
from domain.models.sdec_config import SDECConfig
from domain.models.diva_result import DivaRunArtifacts
from domain.models.sbgb_config import SBGBConfig, SBGB_MODEL_DISPLAY
from domain.models.biogeo_rs_config import BiogeoRSConfig
from domain.models.bayarea_config import BayAreaConfig
from domain.models.bbm_config import BBMConfig
from domain.models.bayestraits_config import BayesTraitsConfig
from domain.models.phytools_config import PhytoolsConfig
from domain.models.phytools_config import (
    PHYTOOLS_CONTINUOUS_METHODS,
    PHYTOOLS_DISCRETE_METHODS,
    PHYTOOLS_TREESET_CONTINUOUS_METHODS,
)
from gui.dialogs.sdiva_config_dialog import SDivaConfigDialog
from gui.dialogs.dec_config_dialog import DECConfigDialog
from gui.dialogs.sdec_config_dialog import SDECConfigDialog
from gui.dialogs.sbgb_config_dialog import SBGBConfigDialog
from gui.dialogs.bayarea_config_dialog import BayAreaConfigDialog
from gui.dialogs.bayarea_tracer_dialog import BayAreaTracerDialog
from gui.dialogs.bbm_config_dialog import BBMConfigDialog
from gui.dialogs.bayestraits_config_dialog import BayesTraitsConfigDialog
from gui.dialogs.trait_model_statistics_dialog import TraitModelStatisticsDialog
from gui.dialogs.phytools_config_dialog import PhytoolsConfigDialog
from gui.dialogs.dtt_config_dialog import DTTConfigDialog
from gui.dialogs.dtt_result_dialog import DTTResultDialog
from gui.dialogs.project_import_dialog import ProjectImportDialog
from gui.dialogs.new_project_dialog import NewProjectDialog
from gui.dialogs.result_view_window import LINEAGE_RANGE_DYNAMICS_ENABLED, ResultViewWindow
from gui.dialogs.bsm_event_table_dialog import BSMEventTableDialog
from gui.dialogs.bsm_network_map_editor_dialog import BSMNetworkMapEditorDialog
from gui.dialogs.bsm_run_config_dialog import BSMRunConfigDialog
from gui.dialogs.spatial_data_manager_dialog import SpatialDataManagerDialog
from gui.dialogs.region_geojson_builder_dialog import RegionGeoJsonBuilderDialog
from gui.window_behavior import configure_resizable_window
from gui.file_dialog_paths import DATA_FILE_FILTERS, initial_path, remember_path, get_open_file_name, recent_projects
from gui.widgets.matrix_preview_table import MatrixPreviewTable
from gui.widgets.progress_panel import ProgressPanel
from gui.presentation import code_font
from gui.widgets.project_explorer import ProjectExplorerWidget
from gui.widgets.project_workspace import ProjectWorkspace
from gui.dialogs.project_analysis_inputs_dialog import ProjectAnalysisInputsDialog
from gui.widgets.tree_collection_info_panel import TreeCollectionInfoPanel
from domain.models.tree_collection_options import TreeCollectionOptions
from domain.models.state_matrix import StateMatrix
from domain.services.range_state_color_mapper import RangeStateColorMapper
from domain.models.spatial_data import AreaSpatialRecord, SpatialDataProject

from visualization.renderers.diva_result_renderer import DivaResultRenderer
from visualization.renderers.sdiva_result_renderer import SDivaResultRenderer
from visualization.renderers.dec_result_renderer import DECResultRenderer
from visualization.renderers.sdec_result_renderer import SDECResultRenderer
from visualization.renderers.biogeobears_result_renderer import BioGeoBEARSResultRenderer
from visualization.renderers.continuous_trait_result_renderer import ContinuousTraitResultRenderer
from infrastructure.tree.tree_reader import TreeReader
from infrastructure.io.csv_matrix_reader import CsvMatrixReader
from app.paths import ApplicationPaths



class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RASP5")
        self.setFont(QFont("Segoe UI", 10))
        self.resize(1200, 800)
        self.setDockNestingEnabled(True)

        # ---------------- 基础服务 ----------------
        self.matrix_reader = CsvMatrixReader()
        self.tree_reader = TreeReader()
        self.taxon_match_service = TaxonMatchService()
        self.tree_collection_prepare_service = TreeCollectionPrepareService()
        self.project_import_service = ProjectImportService()
        self.project_service = ProjectService()
        self.biogeographic_result_snapshot_service = BiogeographicResultSnapshotService()
        self.trait_result_snapshot_service = TraitResultSnapshotService()
        self.model_comparison_snapshot_service = ModelComparisonSnapshotService()
        self.heuristic_event_summary_service = HeuristicEventSummaryService()
        self.preflight_validation_service = PreflightValidationService()
        self.spatial_data_service = SpatialDataService()

        project_root = Path(__file__).resolve().parents[1]
        self.application_paths = ApplicationPaths.discover(project_root)
        runs_root = self.application_paths.runs_root

        self.diva_service = DivaAnalysisService(
            project_root=project_root,
            work_root=runs_root / "diva",
        )
        self.sdiva_service = SDivaAnalysisService(
            project_root=project_root,
            work_root=runs_root / "sdiva",
        )

        default_dec_engine = project_root / "engines" / "lagrange-ng" / "lagrange-ng.exe"
        default_dec_work_root = runs_root / "dec"
        self.dec_service = DECAnalysisService(
            engine_path=default_dec_engine,
            work_root=default_dec_work_root,
        )
        self.sdec_service = SDECAnalysisService(
            self.dec_service,
            project_root=project_root,
            work_root=runs_root / "sdec",
        )

        default_bgb_work_root = runs_root / "biogeobears"
        default_bgb_wrapper = project_root / "engines" / "biogeobears" / "bgb_runner.R"
        default_bgb_rscript = project_root / "engines" / "R" / "bin" / "Rscript.exe"
        default_bgb_site_lib = project_root / "engines" / "R" / "site-library"

        self.biogeobears_service = BioGeoBEARSAnalysisService(
            rscript_path=default_bgb_rscript,
            wrapper_script_path=default_bgb_wrapper,
            work_root=default_bgb_work_root,
            site_library_path=default_bgb_site_lib,
        )
        self.sbgb_service = SBGBAnalysisService(
            self.biogeobears_service,
            project_root=project_root,
            work_root=runs_root / "sbgb",
        )

        self.biogeobears_model_test_service = BioGeoBEARSModelTestService(self.biogeobears_service)
        self.biogeo_rs_service = BiogeoRSModelService()
        self.biogeo_rs_bsm_service = BiogeoRSBSMService()
        self.biogeo_rs_source_service = BiogeoRSSourceService()
        self.biogeo_rs_posterior_service = BiogeoRSPosteriorService()
        self.biogeo_rs_single_service = BiogeoRSSingleModelService()
        self.sbiogeo_rs_service = SBiogeoRSAnalysisService()

        default_bayarea_engine = project_root / "engines" / "bayarea" / "bin" / "bayarea.exe"
        default_bayarea_work_root = runs_root / "bayarea"
        self.bayarea_service = BayAreaAnalysisService(
            executable_path=default_bayarea_engine,
            work_root=default_bayarea_work_root,
        )

        default_mrbayes_engine = project_root / "engines" / "mrbayes" / "mb.3.2.7-win32.exe"
        default_bbm_work_root = runs_root / "bbm"
        self.bbm_service = BBMAnalysisService(
            executable_path=default_mrbayes_engine,
            work_root=default_bbm_work_root,
        )

        default_bayestraits_engine = project_root / "engines" / "bayestraits" / "BayesTraitsV5.exe"
        default_bayestraits_work_root = runs_root / "bayestraits"
        self.bayestraits_service = BayesTraitsAnalysisService(
            executable_path=default_bayestraits_engine,
            work_root=default_bayestraits_work_root,
        )

        default_phytools_work_root = runs_root / "phytools"
        self.phytools_service = PhytoolsAnalysisService(
            rscript_path=default_bgb_rscript,
            site_library_path=default_bgb_site_lib,
            work_root=default_phytools_work_root,
        )
        default_sphytools_work_root = runs_root / "sphytools"
        self.sphytools_service = SPhytoolsAnalysisService(
            self.phytools_service,
            work_root=default_sphytools_work_root,
        )
        self.dtt_service = DTTAnalysisService(self.phytools_service.runner, runs_root / "dtt")
        self._dtt_windows = {}
        from gui.analysis_links import AnalysisLinkController
        self.analysis_links = AnalysisLinkController(self)
        self.analysis_link_worker = None
        from gui.trait_histories import TraitHistoryController
        self.trait_histories = TraitHistoryController(self)
        self.trait_history_worker = None
        from gui.weave import WeaveController
        self.weave = WeaveController(self)
        self.weave_worker = None
        self._pending_weave_run_id = ""
        from gui.regional_assembly import RegionalAssemblyController
        self.regional_assembly = RegionalAssemblyController(self)
        self.regional_assembly_worker = None
        self._pending_regional_assembly_run_id = ""
        from gui.corhmm import CorHMMController
        self.corhmm = CorHMMController(self)
        from gui.corhmm_histories import CorHMMHistoryController
        self.corhmm_histories = CorHMMHistoryController(self)
        self.corhmm_worker = None


        # ---------------- 当前单树、矩阵、结果、树集合状态 ----------------
        self.current_tree = None
        self.current_tree_path = ""
        self.current_matrix = None
        self.current_matrix_profiles = {}
        self.current_method_name = "DIVA"
        self.current_result_window = None
        self.current_trait_statistics_dialog = None
        self.current_tree_collection = None
        self.current_tree_collection_path = ""
        self.current_spatial_project = None
        self.current_project = None
        self._project_edit_lock = None
        self._pending_diva_project_run_id = ""
        self._pending_sdiva_project_run_id = ""
        self._pending_dec_project_run_id = ""
        self._pending_sdec_project_run_id = ""
        self._pending_biogeobears_project_run_id = ""
        self._pending_sbgb_project_run_id = ""
        self._pending_bayarea_project_run_id = ""
        self._pending_bbm_project_run_id = ""
        self._pending_bsm_project_run_id = ""
        self._pending_trait_project_run_id = ""
        self._pending_model_comparison_project_run_id = ""
        self._pending_biogeo_rs_posterior_run_id = ""
        self._pending_sbiogeo_rs_run_id = ""
        self._pending_biogeo_rs_single_run_id = ""
        self._biogeo_rs_posterior_open_id = ""
        self._pending_biogeo_rs_bsm_run_id = ""
        self._pending_biogeo_rs_sources_run_id = ""
        self._biogeo_rs_source_open_request = None
        self._current_bsm_project_object_id = ""
        self.tree_collection_options = TreeCollectionOptions()
        self.current_prepared_tree_entries = []
        self.current_loaded_entries = []
        self.current_loaded_bifurcating_entries = []
        self.current_loaded_parse_error_count = 0

        self.biogeobears_worker = None
        self.biogeobears_bsm_worker = None
        self.biogeobears_bsm_load_worker = None
        self.diva_worker = None
        self.sdiva_worker = None
        self.dec_worker = None
        self.sdec_worker = None
        self.biogeobears_model_test_worker = None
        self.biogeo_rs_model_worker = None
        self.biogeo_rs_bsm_worker = None
        self.biogeo_rs_sources_worker = None
        self.biogeo_rs_posterior_worker = None
        self.biogeo_rs_single_worker = None
        self.sbiogeo_rs_worker = None
        self.sbgb_worker = None
        self.bayarea_worker = None
        self.bbm_worker = None
        self.bayestraits_worker = None
        self.phytools_worker = None
        self.sphytools_worker = None
        self.dtt_worker = None
        self.ape_worker = None
        self.sape_worker = None
        self.project_cache_clear_worker = None
        self.project_run_delete_worker = None
        self.project_run_package_worker = None
        self._project_reconstruction_result_cache = {}

        self.current_result = None
        self.current_diva_config = None
        self.current_sdiva_result = None
        self.current_sdiva_config = None
        self.current_dec_result = None
        self.current_dec_config = None
        self.current_sdec_result = None
        self.current_sdec_config = None
        self.current_sbgb_config = None
        self.current_biogeobears_config = None
        self.current_biogeobears_result = None
        self.current_bgb_bsm_event_result = None
        self.current_biogeobears_model_test_config = None
        self.current_biogeo_rs_model_config = None
        self.current_biogeo_rs_single_config = None
        self.current_sbiogeo_rs_config = None
        self.current_biogeobears_model_test_result = None
        self._model_comparison_dialog = None
        self.current_bayarea_config = None
        self.current_bbm_config = None
        self.current_bayestraits_config = None
        self.current_sbayestraits_config = None
        self.current_phytools_config = None
        self.current_corhmm_config = None
        self.current_sphytools_config = None
        self.current_ape_config = None
        self.current_sape_config = None
        self.current_trait_result = None
        self.current_selected_trait_column = ""
        self._series_progress_log_buckets = {}
        self._analysis_input_draft = None
        self._logging_run_id = ""
        self._run_log_write_error = ""
        self._last_task_run_id = ""
        self._task_error_uses_run_log = False


        # ---------------- 主工作台：矩阵 + 日志 + 状态 ----------------
        self.center_info = QTextEdit()
        self.center_info.setReadOnly(True)
        self.center_info.setPlainText(
            "Main workspace for file import, configuration, task execution, and result dispatch.\n"
            "Use View -> Open Result Window to inspect reconstructed trees."
        )

        self.matrix_preview = MatrixPreviewTable()
        self.matrix_preview.trait_column_selected.connect(self._on_matrix_trait_column_selected)
        self.run_log_box = QTextEdit()
        self.run_log_box.setFont(code_font())
        self.run_log_box.setReadOnly(True)
        self.run_log_box.setLineWrapMode(QTextEdit.NoWrap)
        self.run_log_box.setPlaceholderText("Run log will appear here.")

        self.match_info_box = QTextEdit()
        self.match_info_box.setReadOnly(True)
        self.match_info_box.setPlaceholderText("Analysis taxon matching appears after importing a tree and a matrix.")

        # ---------------- 树集合信息面板 ----------------
        self.tree_collection_panel = TreeCollectionInfoPanel()
        self.tree_collection_panel.set_options(
            pre_burnin=self.tree_collection_options.pre_burnin,
            post_burnin=self.tree_collection_options.post_burnin,
            enable_sampling=self.tree_collection_options.enable_random_sampling,
            sample_size=self.tree_collection_options.random_sample_size,
        )
        self.tree_collection_panel.set_tree_summary(
            raw_tree_count=0,
            parse_error_count=0,
            bifurcating_count=0,
            loaded_count=0,
            analysis_count=0,
        )
        self.tree_collection_panel.set_consensus_tree_summary('Not imported')

        # These adapters feed existing configuration windows, not the inspected object page.
        for widget in (self.matrix_preview, self.center_info, self.match_info_box, self.tree_collection_panel):
            widget.setParent(self)
            widget.hide()

        # ---------------- 持久化项目对象 ----------------
        self.project_explorer = ProjectExplorerWidget(self)
        self.project_explorer.import_requested.connect(self.import_data_files)
        self.project_explorer.new_analysis_requested.connect(self.new_project_analysis)
        self.project_explorer.object_selected.connect(self._inspect_project_object)
        self.project_explorer.run_selected.connect(self._inspect_project_run)
        self.project_explorer.object_activated.connect(self._open_workspace_object)
        self.project_explorer.run_diva_requested.connect(self.run_diva)
        self.project_explorer.run_sdiva_requested.connect(self.run_sdiva)
        self.project_explorer.run_dec_requested.connect(self.run_dec)
        self.project_explorer.run_sdec_requested.connect(self.run_sdec)
        self.project_explorer.run_biogeobears_requested.connect(self.run_biogeobears)
        self.project_explorer.run_sbgb_requested.connect(self.run_sbgb)
        self.project_explorer.run_bayarea_requested.connect(self.run_bayarea)
        self.project_explorer.run_bbm_requested.connect(self.run_bbm)
        self.project_explorer.run_model_comparison_requested.connect(self.run_biogeobears_model_test)
        self.project_explorer.run_rust_comparison_requested.connect(
            lambda: self.new_project_analysis("biogeo-rs Model Test"))
        self.project_explorer.run_rust_series_requested.connect(
            lambda: self.new_project_analysis("S-biogeo-rs"))
        self.project_explorer.run_rust_single_requested.connect(
            lambda: self.new_project_analysis("biogeo-rs"))
        self.project_explorer.run_trait_requested.connect(self._run_project_trait_method)
        self.project_explorer.generate_corhmm_histories_requested.connect(self.corhmm_histories.run_for_result)
        self.project_explorer.generate_bsm_requested.connect(
            self._generate_project_bsm_for_result
        )
        self.project_explorer.open_bsm_network_requested.connect(
            self._open_project_bsm_network
        )
        self.project_explorer.attach_area_definition_requested.connect(
            self._attach_project_area_definition
        )
        self.project_explorer.detach_area_definition_requested.connect(
            self._detach_project_area_definition
        )
        self.project_explorer.export_run_requested.connect(
            self._export_project_run_package
        )
        self.project_explorer.delete_run_requested.connect(
            self._delete_project_run
        )
        self.project_explorer.delete_object_requested.connect(self._delete_project_data)
        self.project_dock = QDockWidget("Project", self)
        self.project_dock.setObjectName("projectDock")
        self.project_dock.setWidget(self.project_explorer)
        self.project_dock.setFeatures(QDockWidget.NoDockWidgetFeatures)
        self.project_dock.setAllowedAreas(Qt.LeftDockWidgetArea)
        self.project_dock.toggleViewAction().setVisible(False)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.project_dock)
        self.project_dock.setMinimumWidth(280)
        self.project_dock.setMaximumWidth(600)
        self.resizeDocks([self.project_dock], [370], Qt.Horizontal)
        self.workspace = ProjectWorkspace(self)
        self.setCentralWidget(self.workspace)
        self.application_log_dock = QDockWidget("Application Log", self)
        self.application_log_dock.setWidget(self.run_log_box)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.application_log_dock)
        self.application_log_dock.hide()

        # ---------------- 任务进度 ----------------
        self.progress_panel = ProgressPanel()
        self.progress_dock = QDockWidget("Tasks", self)
        self.progress_dock.setWidget(self.progress_panel)
        self.progress_dock.setFeatures(QDockWidget.NoDockWidgetFeatures)
        self.progress_dock.setAllowedAreas(Qt.BottomDockWidgetArea)
        self.progress_dock.toggleViewAction().setVisible(False)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.progress_dock)
        self.progress_panel.set_idle('Idle')
        self.task_details_button = QPushButton("Open Analysis", self)
        from gui.presentation import button_style
        button_style(self.task_details_button, "FileText", "accent")
        self.task_details_button.hide()
        self.task_details_button.clicked.connect(self._open_task_details)
        self.progress_panel.layout().addWidget(self.task_details_button)
        self.dismiss_task_button = QPushButton("Dismiss", self)
        button_style(self.dismiss_task_button, "X")
        self.dismiss_task_button.hide()
        self.dismiss_task_button.clicked.connect(lambda: self.progress_panel.set_idle())
        self.progress_panel.layout().addWidget(self.dismiss_task_button)
        self.progress_panel.activity_changed.connect(self._on_task_activity)
        status_bar = self.statusBar()
        status_bar.messageChanged.connect(lambda text: status_bar.setVisible(bool(text)))
        status_bar.hide()

        # ---------------- 信号绑定 ----------------
        self.tree_collection_panel.pre_burnin_changed.connect(self._on_pre_burnin_changed)
        self.tree_collection_panel.post_burnin_changed.connect(self._on_post_burnin_changed)
        self.tree_collection_panel.enable_random_sampling_changed.connect(self._on_enable_random_sampling_changed)
        self.tree_collection_panel.random_sample_size_changed.connect(self._on_random_sample_size_changed)

        # ---------------- 菜单构建 ----------------
        self._build_menu()
        self.project_dock.hide()
        self.progress_dock.hide()
        self._set_data_import_available(False)
        self._connect_project_analysis_actions()

        # ---------------- 初始界面刷新 ----------------
        self._refresh_consensus_tree_summary()
        self._recompute_tree_collection_state()
        self.append_run_log("RASP5 workspace initialized.")
        from gui.file_drop_import import FileDropImport
        self.file_drop_import = FileDropImport(self)

    def _set_task_run(self, run=None, *, use_run_log=True):
        self._last_task_run_id = run.run_id if run is not None else ""
        self._task_error_uses_run_log = run is not None and use_run_log
        context = "%s - %s" % (run.method, run.started_at) if run is not None else ""
        self.task_details_button.setToolTip(context)
        self.progress_panel.set_task_context(context)
        self._sync_task_details()

    def _sync_task_details(self):
        activity = self.progress_panel.activity
        has_run = bool(self._last_task_run_id)
        self.task_details_button.setVisible(activity == "failed" or (activity == "running" and has_run))
        if activity == "failed":
            self.task_details_button.setText("Open Analysis Log" if self._task_error_uses_run_log else "Application Log")
        else:
            self.task_details_button.setText("Open Analysis")

    def _open_task_details(self):
        project = self.current_project
        failed = self.progress_panel.activity == "failed"
        if failed and not self._task_error_uses_run_log:
            self.application_log_dock.show()
            return
        if project and project.run_by_id(self._last_task_run_id):
            self.project_explorer.select_run(self._last_task_run_id)
            if failed:
                self.workspace.show_run_record()
        elif failed:
            self.application_log_dock.show()

    def _on_task_activity(self, activity, message):
        self._sync_task_details()
        self.dismiss_task_button.setVisible(activity == "failed")
        self.progress_dock.setVisible(activity in ("running", "failed"))
        self.statusBar().clearMessage()
        if activity == "completed" or (activity == "idle" and message != "Idle"):
            self._set_status_message(message)

    def closeEvent(self, event):
        if (
            self.project_run_package_worker is not None
            or self.project_run_delete_worker is not None
            or self.project_cache_clear_worker is not None
        ):
            QMessageBox.information(
                self,
                "Project File Operation in Progress",
                "Wait for the current project file operation to finish before closing RASP5.",
            )
            event.ignore()
            return
        if self._project_reconstruction_running():
            QMessageBox.information(
                self,
                "Analysis Running",
                "An analysis or result-loading task is still running. "
                "Wait for it to finish before closing RASP5.",
            )
            event.ignore()
            return
        if self.current_project is not None:
            try:
                self.project_service.save(self.current_project)
            except OSError as exc:
                QMessageBox.critical(
                    self, "Cannot Save Project",
                    "The project could not be saved. RASP5 will remain open.\n"
                    "Check free disk space and write permission for the project folder, "
                    "then try again.\n\n%s" % exc,
                )
                event.ignore()
                return
        if not self._dispose_result_window():
            event.ignore()
            return
        self.workspace.close_tree_windows()
        self._close_dtt_windows()
        super().closeEvent(event)
        if event.isAccepted() and self._project_edit_lock is not None:
            self._project_edit_lock.close()
            self._project_edit_lock = None
            self.current_project = None

    def _wrap_workspace_panel(self, title, widget):
        group = QGroupBox(str(title or ""), self)
        layout = QVBoxLayout(group)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(widget)
        return group

    def _preserve_workspace_split(self):
        return

    def _build_menu(self):
        menubar = self.menuBar()

        file_menu = menubar.addMenu("File")
        data_menu = menubar.addMenu("Data")
        biogeography_menu = menubar.addMenu("Biogeography")
        reconstruction_menu = biogeography_menu.addMenu("Ancestral Range Reconstruction")
        consensus_tree_menu = reconstruction_menu.addMenu("Single Tree")
        trees_menu = reconstruction_menu.addMenu("Tree Set")
        model_test_menu = biogeography_menu.addMenu("Model Comparisons")
        event_menu = biogeography_menu.addMenu("Stochastic Histories")
        trait_menu = menubar.addMenu("Traits")
        regional_menu = menubar.addMenu("Regional Assembly")
        self.run_regional_assembly_action = QAction("Regional Assembly Workspace...", self)
        self.run_regional_assembly_action.triggered.connect(lambda: self.regional_assembly.open_workspace())
        regional_menu.addAction(self.run_regional_assembly_action)
        for label, stage in (("1  Study data...", 0), ("2  Assembly history...", 1),
                            ("3  Statistical tests...", 2), ("4  Geographic associations...", 3)):
            action = QAction(label, self)
            action.triggered.connect(lambda checked=False, s=stage: self.regional_assembly.open_workspace(s))
            regional_menu.addAction(action)
        trait_reconstruction_menu = trait_menu.addMenu("Ancestral Trait Reconstruction")
        trait_history_menu = trait_menu.addMenu("Stochastic Histories")
        dynamics_menu = trait_menu.addMenu("Disparity Through Time (DTT)")
        view_menu = menubar.addMenu("View")
        view_menu.addAction(self.application_log_dock.toggleViewAction())
        help_menu = menubar.addMenu("Help")
        from gui.project_home_resources import open_guide, show_about
        tutorial_action = QAction("Tutorials...", self)
        tutorial_action.triggered.connect(lambda: open_guide(self))
        help_menu.addAction(tutorial_action)
        examples_action = QAction("Example Data...", self)
        examples_action.triggered.connect(lambda: open_guide(self, "data-index.html"))
        help_menu.addAction(examples_action)
        about_action = QAction("About RASP5...", self)
        about_action.triggered.connect(lambda: show_about(self))
        help_menu.addAction(about_action)
        self.new_analysis_action = QAction("New Analysis...", self)
        self.new_analysis_action.triggered.connect(self.new_project_analysis)
        file_menu.addAction(self.new_analysis_action)

        self.new_rasp_project_action = QAction("New RASP5 Project...", self)
        self.new_rasp_project_action.triggered.connect(self.create_rasp_project)
        file_menu.addAction(self.new_rasp_project_action)

        self.open_rasp_project_action = QAction("Open RASP5 Project...", self)
        self.open_rasp_project_action.setShortcut(QKeySequence.Open)
        self.open_rasp_project_action.triggered.connect(self.open_rasp_project)
        file_menu.addAction(self.open_rasp_project_action)

        self.recent_projects_menu = file_menu.addMenu("Recent Projects")
        self.recent_projects_menu.setToolTipsVisible(True)
        self.recent_projects_menu.aboutToShow.connect(self._refresh_recent_projects_menu)
        self.project_explorer.project_picker.setMenu(self.recent_projects_menu)

        self.save_rasp_project_action = QAction("Save Project", self)
        self.save_rasp_project_action.triggered.connect(self.save_rasp_project)
        self.save_rasp_project_action.setEnabled(False)
        file_menu.addAction(self.save_rasp_project_action)

        self.clear_project_cache_action = QAction("Clear Project Cache", self)
        self.clear_project_cache_action.triggered.connect(
            self.clear_current_project_cache
        )
        self.clear_project_cache_action.setEnabled(False)
        file_menu.addAction(self.clear_project_cache_action)
        file_menu.addSeparator()

        self.import_files_action = QAction("Import Files...", self)
        self.import_files_action.triggered.connect(self.import_data_files)
        data_menu.addAction(self.import_files_action)
        self.import_menu = data_menu.addMenu("Import by Type")
        self.open_tree_action = QAction("Tree...", self)
        self.open_tree_action.triggered.connect(self.open_tree_file)
        self.import_menu.addAction(self.open_tree_action)

        self.open_tree_collection_action = QAction("Tree Set...", self)
        self.open_tree_collection_action.triggered.connect(self.open_tree_collection_file)
        self.import_menu.addAction(self.open_tree_collection_action)

        self.open_matrix_action = QAction("Range Matrix...", self)
        self.open_matrix_action.triggered.connect(self.open_matrix_file)
        self.import_menu.addAction(self.open_matrix_action)

        self.open_trait_matrix_action = QAction("Trait Dataset...", self)
        self.open_trait_matrix_action.triggered.connect(self.open_trait_matrix_file)
        self.import_menu.addAction(self.open_trait_matrix_action)
        file_menu.addSeparator()

        self.exit_action = QAction("Exit", self)
        self.exit_action.triggered.connect(self.close)
        file_menu.addAction(self.exit_action)

        file_menu.addSeparator()
        self.open_project_action = QAction("Import Data Folder...", self)
        self.open_project_action.triggered.connect(self.open_project_folder)
        data_menu.addAction(self.open_project_action)

        self.open_spatial_data_manager_action = QAction("Spatial Data Manager...", self)
        self.open_spatial_data_manager_action.triggered.connect(self.open_spatial_data_manager)
        data_menu.addSeparator()
        data_menu.addAction(self.open_spatial_data_manager_action)
        self.open_region_geojson_builder_action = QAction("Region GeoJSON Builder...", self)
        self.open_region_geojson_builder_action.triggered.connect(self.open_region_geojson_builder)
        data_menu.addAction(self.open_region_geojson_builder_action)

        self.run_diva_action = QAction("DIVA", self)
        self.run_diva_action.triggered.connect(self.run_diva)
        consensus_tree_menu.addAction(self.run_diva_action)

        self.run_sdiva_action = QAction("S-DIVA", self)
        self.run_sdiva_action.triggered.connect(self.run_sdiva)
        trees_menu.addAction(self.run_sdiva_action)

        self.run_dec_action = QAction("DEC", self)
        self.run_dec_action.triggered.connect(self.run_dec)
        consensus_tree_menu.addAction(self.run_dec_action)

        self.run_sdec_action = QAction("S-DEC", self)
        self.run_sdec_action.triggered.connect(self.run_sdec)
        trees_menu.addAction(self.run_sdec_action)

        self.run_bayarea_action = QAction("BayArea", self)
        self.run_bayarea_action.triggered.connect(self.run_bayarea)
        consensus_tree_menu.addAction(self.run_bayarea_action)

        self.run_bbm_action = QAction("BBM", self)
        self.run_bbm_action.triggered.connect(self.run_bbm)
        consensus_tree_menu.addAction(self.run_bbm_action)

        self.run_bayestraits_action = QAction("BayesTraits", self)
        self.run_bayestraits_action.triggered.connect(self.run_bayestraits)

        self.run_sbayestraits_action = QAction("S-BayesTraits", self)
        self.run_sbayestraits_action.triggered.connect(self.run_sbayestraits)

        self.run_phytools_action = QAction("phytools", self)
        self.run_phytools_action.triggered.connect(self.run_phytools)
        self.run_trait_histories_action = QAction("phytools (Fit and Sample)...", self)
        self.run_trait_histories_action.triggered.connect(self.run_trait_histories)
        trait_history_menu.addAction(self.run_trait_histories_action)
        self.generate_corhmm_histories_action = QAction("corHMM (From Selected Fit)...", self)
        self.generate_corhmm_histories_action.triggered.connect(self._generate_selected_corhmm_histories)
        trait_history_menu.addAction(self.generate_corhmm_histories_action)
        self.run_corhmm_action = QAction("corHMM", self)
        self.run_corhmm_action.triggered.connect(self.run_corhmm)
        self.run_weave_action = QAction("State x Event (PhyloWeave)", self)
        self.run_weave_action.triggered.connect(lambda: self.weave.run(comparison="descriptive"))
        self.run_weave_action.setVisible(False)
        self.run_weave_state_state_action = QAction("State Coexistence (PhyloWeave)...", self)
        self.run_weave_state_state_action.triggered.connect(lambda: self.weave.run(comparison="state_state"))
        trait_menu.addAction(self.run_weave_state_state_action)
        self.run_dtt_action = QAction("From Continuous Reconstruction...", self)
        self.run_dtt_action.triggered.connect(self.run_dtt)
        dynamics_menu.addAction(self.run_dtt_action)
        self.run_sdtt_action = QAction("Across a Tree Set (S-DTT)...", self)
        self.run_sdtt_action.triggered.connect(self.run_sdtt)
        dynamics_menu.addAction(self.run_sdtt_action)

        self.run_ape_action = QAction("ape", self)
        self.run_ape_action.triggered.connect(self.run_ape)
        self.run_ape_action.setVisible(False)

        self.run_sphytools_action = QAction("S-phytools", self)
        self.run_sphytools_action.triggered.connect(self.run_sphytools)
        trait_single_menu = trait_reconstruction_menu.addMenu("Single Tree")
        for action in (self.run_phytools_action, self.run_corhmm_action, self.run_bayestraits_action):
            trait_single_menu.addAction(action)
        trait_set_menu = trait_reconstruction_menu.addMenu("Tree Set")
        for action in (self.run_sphytools_action, self.run_sbayestraits_action):
            trait_set_menu.addAction(action)

        self.run_sape_action = QAction("S-ape", self)
        self.run_sape_action.triggered.connect(self.run_sape)
        self.run_sape_action.setVisible(False)

        self.run_sbgb_action = QAction("S-BioGeoBEARS", self)
        self.run_sbgb_action.triggered.connect(self.run_sbgb)
        trees_menu.addAction(self.run_sbgb_action)
        self.run_sbiogeo_rs_action = QAction("S-biogeo-rs", self)
        self.run_sbiogeo_rs_action.triggered.connect(
            lambda: self.new_project_analysis("S-biogeo-rs"))
        trees_menu.addAction(self.run_sbiogeo_rs_action)

        self.run_bgb_action = QAction("BioGeoBEARS", self)
        self.run_bgb_action.triggered.connect(lambda: self.run_biogeobears())
        consensus_tree_menu.addAction(self.run_bgb_action)

        self.run_biogeo_rs_single_action = QAction("biogeo-rs", self)
        self.run_biogeo_rs_single_action.triggered.connect(
            lambda: self.new_project_analysis("biogeo-rs"))
        consensus_tree_menu.addAction(self.run_biogeo_rs_single_action)

        self.run_bgb_model_test_action = QAction("Compare Models Using BioGeoBEARS", self)
        self.run_bgb_model_test_action.triggered.connect(self.run_biogeobears_model_test)
        model_test_menu.addAction(self.run_bgb_model_test_action)
        self.run_biogeo_rs_model_action = QAction("Compare Models Using biogeo-rs", self)
        self.run_biogeo_rs_model_action.triggered.connect(
            lambda: self.new_project_analysis("biogeo-rs Model Test"))
        model_test_menu.addAction(self.run_biogeo_rs_model_action)

        self.generate_bgb_bsm_action = QAction("Generate BSM from Selected Result...", self)
        self.generate_bgb_bsm_action.triggered.connect(lambda: self._selected_bsm_action("generate"))
        event_menu.addAction(self.generate_bgb_bsm_action)

        self.load_existing_bgb_bsm_action = QAction("Load Existing BioGeoBEARS BSM Result...", self)
        self.load_existing_bgb_bsm_action.triggered.connect(self.load_existing_biogeobears_bsm_result)
        event_menu.addAction(self.load_existing_bgb_bsm_action)
        event_menu.addSeparator()

        self.open_bsm_event_table_action = QAction("Open Selected Events", self)
        self.open_bsm_event_table_action.triggered.connect(lambda: self._selected_bsm_action("events"))
        event_menu.addAction(self.open_bsm_event_table_action)

        self.open_bsm_network_map_editor_action = QAction("Open Selected Network", self)
        self.open_bsm_network_map_editor_action.triggered.connect(lambda: self._selected_bsm_action("network"))
        event_menu.addAction(self.open_bsm_network_map_editor_action)

        self.open_result_action = QAction("Open Result Window", self)
        self.open_result_action.triggered.connect(self.open_result_window)
        view_menu.addAction(self.open_result_action)
        self.project_context_action = QAction("Project Context / Data Flow...", self)
        self.project_context_action.triggered.connect(self.show_project_context_dialog)
        view_menu.addAction(self.project_context_action)

        from gui.icons import icon
        for action, name, tone in (
            (self.new_analysis_action, "Play", "accent"),
            (self.new_rasp_project_action, "FolderPlus", "muted"),
            (self.open_rasp_project_action, "FolderOpen", "muted"),
            (self.save_rasp_project_action, "Save", "muted"),
            (self.clear_project_cache_action, "Trash2", "muted"),
            (self.open_tree_action, "Network", "tree"),
            (self.open_tree_collection_action, "FileStack", "tree"),
            (self.open_matrix_action, "Table2", "matrix"),
            (self.open_trait_matrix_action, "Dna", "trait"),
            (self.open_project_action, "FolderOpen", "muted"),
            (self.open_spatial_data_manager_action, "Map", "spatial"),
            (self.open_region_geojson_builder_action, "MapPin", "spatial"),
            (self.run_bgb_model_test_action, "SlidersHorizontal", "accent"),
            (self.run_biogeo_rs_model_action, "SlidersHorizontal", "accent"),
            (self.generate_bgb_bsm_action, "Play", "accent"),
            (self.load_existing_bgb_bsm_action, "FolderOpen", "muted"),
            (self.open_bsm_event_table_action, "Table2", "matrix"),
            (self.open_bsm_network_map_editor_action, "ChartNetwork", "accent"),
            (self.open_result_action, "Network", "tree"),
            (self.project_context_action, "FolderTree", "muted"),
        ):
            action.setIcon(icon(name, tone))

    def _selected_bsm_action(self, operation):
        explorer = self.project_explorer
        item = explorer._action_object(*explorer._selected_identity())
        valid = item is not None and (
            item.object_type == "reconstruction_result" and item.metadata.get("method") in ("BioGeoBEARS", "biogeo-rs")
            if operation == "generate" else
            item.object_type in ("bsm_event_set", "biogeo_rs_bsm", "biogeo_rs_sources"))
        if not valid:
            message = ("Select a saved BioGeoBEARS or biogeo-rs reconstruction result first."
                       if operation == "generate" else "Select a saved BSM event result first.")
            QMessageBox.information(self, "Select a Result", message)
            return
        if operation == "generate":
            self._generate_project_bsm_for_result(item.object_id)
        elif operation == "network":
            self._open_project_bsm_network(item.object_id)
        else:
            self._open_workspace_object(item.object_id)

    def _generate_selected_corhmm_histories(self):
        explorer = self.project_explorer
        item = explorer._action_object(*explorer._selected_identity())
        if item is None or item.object_type != "trait_result" or item.metadata.get("method") != "corHMM":
            QMessageBox.information(self, "Select a corHMM Fit", "Select a saved corHMM result first.")
            return
        self.corhmm_histories.run_for_result(item.object_id)

    def _choose_file(self, title, file_filter):
        return get_open_file_name(self, title, name_filter=file_filter)[0]

    def _choose_directory(self, title, operation="project"):
        from gui.dialogs.workspace_folder_dialog import WorkspaceFolderDialog
        dialog = WorkspaceFolderDialog(self, title, initial_path(self, operation),
                                       self.project_service.MANIFEST_FILENAME if operation == "project" else None)
        if dialog.exec_() != QDialog.Accepted:
            return ""
        if operation != "project":
            remember_path(self, operation, dialog.folder, directory=True)
        return dialog.folder

    def _choose_save_file(self, title, suggested_path, file_filter):
        dialog = QFileDialog(self, title, initial_path(self, "package", str(suggested_path or "")))
        dialog.setOption(QFileDialog.DontUseNativeDialog, True)
        dialog.setAcceptMode(QFileDialog.AcceptSave)
        dialog.setFileMode(QFileDialog.AnyFile)
        dialog.setNameFilter(file_filter)
        dialog.setDefaultSuffix("zip")
        dialog.setMinimumSize(640, 420)
        dialog.resize(860, 560)
        configure_resizable_window(dialog)
        if dialog.exec_() != QDialog.Accepted:
            return ""
        selected = dialog.selectedFiles()
        return remember_path(self, "package", selected[0] if selected else "")

    def create_rasp_project(self):
        if self._project_switch_blocked():
            return
        dialog = NewProjectDialog(self.project_service, initial_path(self, "project_create"), self)
        if dialog.exec_() != QDialog.Accepted:
            return
        try:
            if self._set_current_project(dialog.created_project.root_path, restore=False):
                remember_path(self, "project_create", dialog.created_project.root_path)
        except Exception as exc:
            QMessageBox.critical(self, "Create Project Failed", str(exc))

    def open_rasp_project(self):
        if self._project_switch_blocked():
            return
        folder_path = self._choose_directory("Open RASP5 Project Folder")
        if not folder_path:
            return
        self._open_rasp_project_path(folder_path)

    def _open_rasp_project_path(self, folder_path):
        if self._project_switch_blocked():
            return
        try:
            if self._set_current_project(folder_path, restore=True):
                remember_path(self, "project", self.current_project.root_path)
        except ProjectInUseError as exc:
            QMessageBox.warning(self, "Project in Use", str(exc))
        except Exception as exc:
            QMessageBox.critical(self, "Open Project Failed", str(exc))

    def _refresh_recent_projects_menu(self):
        from gui.icons import icon

        menu = self.recent_projects_menu
        menu.clear()
        entries = recent_projects()
        project = self.current_project
        active_path = Path(project.root_path) if project else None
        if project and not any(Path(entry["path"]) == active_path for entry in entries):
            entries.append({"path": project.root_path, "name": project.name})
        names = Counter(entry["name"].casefold() for entry in entries)
        labels = set()
        for entry in entries:
            path = Path(entry["path"])
            current = path == active_path
            try:
                available = (path / self.project_service.MANIFEST_FILENAME).is_file()
            except OSError:
                available = False
            name = entry["name"]
            label = "%s | %s" % (name, path) if names[name.casefold()] > 1 else name
            short_label = menu.fontMetrics().elidedText(label, Qt.ElideMiddle, 480)
            label, suffix = short_label, 1
            while label.casefold() in labels:
                suffix += 1
                label = "%s [%d]" % (short_label, suffix)
            labels.add(label.casefold())
            label = label.replace("&", "&&")
            if current:
                label += " (Current)"
            elif not available:
                label += " (Unavailable)"
            symbol = icon("MapPin", "accent") if entry.get("pinned") else icon("FolderOpen")
            action = menu.addAction(symbol, label)
            action.setData(str(path))
            action.setToolTip(str(path))
            action.setEnabled(available and not current)
            if current:
                action.setCheckable(True)
                action.setChecked(True)
            else:
                action.triggered.connect(lambda checked=False, folder=str(path): self._open_rasp_project_path(folder))
        if not entries:
            menu.addAction("No recent projects").setEnabled(False)
        menu.addSeparator()
        menu.addAction(self.open_rasp_project_action)

    def _create_project_for_import(self, inputs, name_hint, *, protected_root=None):
        if self._project_switch_blocked():
            return False
        dialog = NewProjectDialog(
            self.project_service, initial_path(self, "project_create"),
            QApplication.activeModalWidget() or self,
            name_hint=name_hint, initial_inputs=inputs, protected_root=protected_root)
        if dialog.exec_() != QDialog.Accepted:
            return False
        try:
            if not self._set_current_project(dialog.created_project.root_path, restore=False):
                return False
            remember_path(self, "project_create", dialog.created_project.root_path)
            return True
        except Exception as exc:
            QMessageBox.critical(self, "Open Project Failed", str(exc))
            return False

    def save_rasp_project(self):
        if self.current_project is None:
            return
        try:
            manifest = self.project_service.save(self.current_project)
            self._refresh_project_explorer()
            self._set_status_message("Project saved: %s" % manifest)
        except Exception as exc:
            QMessageBox.critical(self, "Save Project Failed", str(exc))

    def _export_project_run_package(self, run_id):
        if self.current_project is None or self._analysis_input_change_blocked():
            return
        run = self.current_project.run_by_id(str(run_id or ""))
        if run is None:
            return
        suggested = (
            Path(self.current_project.root_path).resolve().parent
            / ("%s_%s.zip" % (Path(self.current_project.root_path).name, run.run_id))
        )
        destination = self._choose_save_file(
            "Export %s Package with Source Analyses and Inputs" % (
                "Figure" if run.method in ("Tree figure", "BSM network layout") else "Analysis"),
            suggested,
            "RASP5 run package (*.zip)",
        )
        if not destination:
            return

        worker = ProjectRunPackageWorker(
            service=self.project_service,
            project=self.current_project,
            run_id=run.run_id,
            destination_path=destination,
        )

        def on_success(report):
            self.append_run_log(
                "Run package exported: %s (%s file(s), %s run(s))."
                % (report["path"], report["file_count"], report["run_count"])
            )
            self.progress_panel.set_done("Run package exported")
            QMessageBox.information(
                self,
                "Run Package Exported",
                "Package: %s\nIncluded runs: %s\nIncluded files: %s"
                % (report["path"], report["run_count"], report["file_count"]),
            )

        def on_failed(message):
            self.append_run_log("Run package export failed: %s" % message)
            self.progress_panel.set_error("Run package export failed")
            QMessageBox.critical(self, "Run Package Export Failed", message)

        def on_finished():
            current = self.project_run_package_worker
            if current is not None:
                current.deleteLater()
            self.project_run_package_worker = None
            self.project_explorer.set_busy(False)
            self.clear_project_cache_action.setEnabled(
                self.current_project is not None
            )
            self.save_rasp_project_action.setEnabled(
                self.current_project is not None
            )

        self.project_run_package_worker = worker
        self._set_task_run(run, use_run_log=False)
        self.project_explorer.set_busy(True)
        self.clear_project_cache_action.setEnabled(False)
        self.save_rasp_project_action.setEnabled(False)
        self.progress_panel.set_busy_indeterminate("Exporting run package")
        self.append_run_log("Exporting run package for %s ..." % run.run_id)
        worker.succeeded.connect(on_success)
        worker.failed.connect(on_failed)
        worker.finished.connect(on_finished)
        worker.start()

    def _delete_project_data(self, object_id):
        if self.current_project is None or self._analysis_input_change_blocked():
            return
        item = self.current_project.object_by_id(object_id)
        if item is None:
            return
        try:
            blockers = self.project_service.data_object_deletion_blockers(self.current_project, object_id)
            if blockers:
                QMessageBox.warning(self, "Data Is Still in Use",
                                    "%s is used by:\n%s\n\nRemove the dependent records or detach their links first."
                                    % (item.name, "\n".join(blockers)))
                return
            answer = QMessageBox.question(
                self, "Delete Data", "Delete %s from this project?\n\n"
                "Its imported copy under data/ will be removed unless another object shares the file. "
                "Files elsewhere and existing analyses will be kept."
                % item.name, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
            report = self.project_service.delete_data_object(self.current_project, object_id)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Delete Data", str(exc))
            return
        self.workspace.forget_object(object_id)
        cleared = set(report["cleared_active_roles"])
        if "tree" in cleared:
            self.current_tree = None
            self.current_tree_path = ""
            self._refresh_consensus_tree_summary()
            if (self.current_result_window is not None
                    and self.current_result_window.current_result is None):
                self._dispose_result_window()
        if "tree_set" in cleared:
            self.current_tree_collection = None
            self.current_tree_collection_path = ""
            self.tree_collection_panel.set_tree_summary(0, 0, 0, 0, 0)
        if cleared.intersection(("range_matrix", "trait_dataset")):
            self.current_matrix = None
            self.current_matrix_profiles = {}
            self.current_selected_trait_column = ""
            self.matrix_preview.clear()
            self.matrix_preview.setRowCount(0)
            self.matrix_preview.setColumnCount(0)
        if cleared.intersection(("occurrence", "area_definition", "spatial_assignment")):
            self.current_spatial_project = None
        if cleared.intersection(("tree", "range_matrix", "trait_dataset")):
            self._update_taxon_match()
        self._refresh_project_explorer()
        self._set_status_message("Deleted data: %s" % item.name)
        if report["undeleted_paths"]:
            QMessageBox.warning(self, "Data Removed with File Warning",
                                "The record was removed, but this unused project copy could not be deleted:\n%s"
                                % "\n".join(report["undeleted_paths"]))

    def _delete_project_run(self, run_id):
        if self.current_project is None or self._analysis_input_change_blocked():
            return
        run = self.current_project.run_by_id(str(run_id or ""))
        if run is None:
            return
        output_names = [
            item.name
            for item in self.current_project.objects
            if item.object_id in set(run.output_object_ids or [])
        ]
        message = (
            "Delete %s run %s and its %s generated output object(s)?\n\n"
            "The run folder and generated output files will be removed. "
            "Input data and unrelated runs will be kept."
            % (run.method, run.run_id, len(output_names))
        )
        if output_names:
            message += "\n\nOutputs:\n" + "\n".join(output_names)
        figure_run = run.method in ("Tree figure", "BSM network layout")
        if figure_run:
            message = ("Delete the saved figure(s) below and their layout / preview files?\n\n"
                       "Source analyses and input data will be kept.\n\nFigures:\n"
                       + "\n".join(output_names) + "\n\nFigure record: " + run.run_id)
        answer = QMessageBox.question(
            self,
            "Delete Saved Figure" if figure_run else "Delete Analysis and Outputs",
            message,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        worker = ProjectRunDeleteWorker(
            service=self.project_service,
            project=self.current_project,
            run_id=run.run_id,
        )

        def on_success(report):
            cleared_roles = set(report.get("cleared_active_roles", []) or [])
            removed_object_ids = set(report.get("removed_object_ids", []) or [])
            if self._model_comparison_dialog is not None and self._model_comparison_dialog.project_object_id in removed_object_ids:
                self._model_comparison_dialog.close()
                self._model_comparison_dialog.deleteLater()
                self._model_comparison_dialog = None
            for object_id in removed_object_ids:
                self._project_reconstruction_result_cache.pop(object_id, None)
            data_roles = {
                "tree",
                "tree_set",
                "range_matrix",
                "trait_dataset",
                "occurrence",
                "area_definition",
                "spatial_assignment",
            }
            if cleared_roles.intersection(data_roles):
                self._restore_project_state()
            else:
                if "reconstruction_result" in cleared_roles:
                    self._dispose_result_window()
                    self._clear_analysis_results(clear_diva=True, clear_sdiva=True)
                    self.current_method_name = "DIVA"
                if "bsm_event_set" in cleared_roles:
                    self.current_bgb_bsm_event_result = None
                    self._current_bsm_project_object_id = ""
                self._set_center_info(
                    "Project: %s\nFolder: %s\nData objects: %s\nAnalysis runs: %s"
                    % (
                        self.current_project.name,
                        self.current_project.root_path,
                        len(self.current_project.objects),
                        len(self.current_project.runs),
                    )
                )
            self._refresh_project_explorer()
            self.append_run_log("Deleted project run: %s" % run.run_id)
            self.progress_panel.set_done("Project run deleted")
            if report["undeleted_paths"]:
                QMessageBox.warning(
                    self,
                    "Run Removed with Cache Warning",
                    "The run was removed from the project, but its temporary deletion cache could not be cleared:\n%s"
                    % "\n".join(report["undeleted_paths"]),
                )
            else:
                self._set_status_message(
                    "Deleted run and generated outputs: %s" % run.run_id
                )

        def on_failed(message):
            self.append_run_log("Project run deletion failed: %s" % message)
            self.progress_panel.set_error("Project run deletion failed")
            QMessageBox.warning(self, "Cannot Delete Run", message)

        def on_finished():
            current = self.project_run_delete_worker
            if current is not None:
                current.deleteLater()
            self.project_run_delete_worker = None
            self.project_explorer.set_busy(False)
            self.clear_project_cache_action.setEnabled(
                self.current_project is not None
            )
            self.save_rasp_project_action.setEnabled(
                self.current_project is not None
            )

        self.project_run_delete_worker = worker
        self._set_task_run()
        self.project_explorer.set_busy(True)
        self.clear_project_cache_action.setEnabled(False)
        self.save_rasp_project_action.setEnabled(False)
        self.progress_panel.set_busy_indeterminate("Deleting project run")
        self.append_run_log("Deleting project run %s ..." % run.run_id)
        worker.succeeded.connect(on_success)
        worker.failed.connect(on_failed)
        worker.finished.connect(on_finished)
        worker.start()

    def clear_current_project_cache(self):
        if self.current_project is None or self._analysis_input_change_blocked():
            return
        worker = ProjectCacheClearWorker(
            service=self.project_service,
            project=self.current_project,
        )

        def on_success(report):
            self.append_run_log(
                "Project cache cleared: %s file(s), %s byte(s). Complete run folders were kept."
                % (report["file_count"], report["byte_count"])
            )
            self.progress_panel.set_done("Project cache cleared")
            self._set_status_message(
                "Project cache cleared; analysis runs and results were kept."
            )

        def on_failed(message):
            self.append_run_log("Project cache cleanup failed: %s" % message)
            self.progress_panel.set_error("Project cache cleanup failed")
            QMessageBox.critical(self, "Clear Project Cache Failed", message)

        def on_finished():
            current = self.project_cache_clear_worker
            if current is not None:
                current.deleteLater()
            self.project_cache_clear_worker = None
            self.project_explorer.set_busy(False)
            self.clear_project_cache_action.setEnabled(
                self.current_project is not None
            )
            self.save_rasp_project_action.setEnabled(
                self.current_project is not None
            )

        self.project_cache_clear_worker = worker
        self._set_task_run()
        self.project_explorer.set_busy(True)
        self.clear_project_cache_action.setEnabled(False)
        self.save_rasp_project_action.setEnabled(False)
        self.progress_panel.set_busy_indeterminate("Clearing project cache")
        self.append_run_log("Clearing rebuildable project cache ...")
        worker.succeeded.connect(on_success)
        worker.failed.connect(on_failed)
        worker.finished.connect(on_finished)
        worker.start()

    def _set_current_project(self, project, restore):
        from_path = isinstance(project, (str, Path))
        if from_path:
            path = Path(project).resolve()
            manifest = (path / self.project_service.MANIFEST_FILENAME if path.is_dir() else path).resolve()
            if not manifest.is_file():
                raise FileNotFoundError("RASP5 project manifest was not found: %s" % manifest)
            root = manifest.parent
        else:
            root = Path(project.root_path).resolve()
        previous = self._project_edit_lock
        if previous is not None and previous.root == root:
            if from_path:
                return True
            lease = previous
        else:
            lease = ProjectEditLock(root)
        old_project = self.current_project
        try:
            # Even open() can recover staged deletions; it must run under ownership.
            if from_path:
                project = self.project_service.open(manifest)
            if self.current_project is not None and self.current_project is not project:
                self.project_service.save(self.current_project)
            if not self._dispose_result_window():
                return False
            interrupted = self.project_service.recover_interrupted_runs(project) if restore else []
            self._close_dtt_windows()
            if self.current_project is not project:
                for window in self.findChildren(QDialog):
                    if window.property("rustHistoryWindow"):
                        window.close()
            self.current_project = project
            self._project_edit_lock = lease
            try:
                self._show_current_project(project, restore, interrupted)
            except Exception:
                self.current_project = old_project
                self._project_edit_lock = previous
                if old_project is not None:
                    self._show_current_project(old_project, True, [])
                else:
                    self.project_explorer.set_project(None)
                    self._clear_loaded_project_session()
                    self.save_rasp_project_action.setEnabled(False)
                    self.clear_project_cache_action.setEnabled(False)
                    self.project_dock.hide()
                    self.setWindowTitle("RASP5")
                raise
            if previous is not None and previous is not lease:
                previous.close()
            return True
        finally:
            if self._project_edit_lock is not lease:
                lease.close()

    def _show_current_project(self, project, restore, interrupted_runs):
        from gui.file_dialog_paths import last_inspection
        inspection = last_inspection(project) if restore else ("", "")
        if self.regional_assembly.workspace is not None:
            self.regional_assembly.workspace.refresh()
        from gui.file_dialog_paths import remember_project
        remember_project(project)
        self.project_dock.show()
        self._pending_diva_project_run_id = ""
        self._pending_sdiva_project_run_id = ""
        self._pending_dec_project_run_id = ""
        self._pending_sdec_project_run_id = ""
        self._pending_biogeobears_project_run_id = ""
        self._pending_sbgb_project_run_id = ""
        self._pending_bayarea_project_run_id = ""
        self._pending_bbm_project_run_id = ""
        self._pending_bsm_project_run_id = ""
        self._pending_trait_project_run_id = ""
        self._pending_model_comparison_project_run_id = ""
        self._current_bsm_project_object_id = ""
        self._pending_sbiogeo_rs_run_id = ""
        self._pending_biogeo_rs_posterior_run_id = ""
        self._pending_biogeo_rs_single_run_id = ""
        self._biogeo_rs_posterior_open_id = ""
        self.diva_service.work_root = Path(project.root_path) / "runs"
        self.sdiva_service.work_root = Path(project.root_path) / "runs"
        self.dec_service.work_root = Path(project.root_path) / "runs"
        self.sdec_service.work_root = Path(project.root_path) / "runs"
        self.biogeobears_service.work_root = Path(project.root_path) / "runs"
        self.sbgb_service.work_root = Path(project.root_path) / "runs"
        self.bayarea_service.work_root = Path(project.root_path) / "runs"
        self.bbm_service.work_root = Path(project.root_path) / "runs"
        self.bayestraits_service.work_root = Path(project.root_path) / "runs"
        self.phytools_service.work_root = Path(project.root_path) / "runs"
        self.sphytools_service.work_root = Path(project.root_path) / "runs"
        self.dtt_service.work_root = Path(project.root_path) / "runs"
        self.save_rasp_project_action.setEnabled(True)
        self.clear_project_cache_action.setEnabled(True)
        self.setWindowTitle("RASP5 - %s" % project.name)
        self.project_explorer.set_project(project)
        if restore:
            self._restore_project_state()
        else:
            self._clear_loaded_project_session()
            self._set_center_info(
                "Project: %s\nFolder: %s\nData objects: 0\nAnalysis runs: 0"
                % (project.name, project.root_path)
            )
        self._refresh_project_explorer()
        self.project_explorer.restore_inspection(*inspection)
        self.append_run_log("Project opened: %s" % (Path(project.root_path) / self.project_service.MANIFEST_FILENAME))
        if interrupted_runs:
            self.append_run_log(
                "Recovered %d interrupted project run(s) from the previous session."
                % len(interrupted_runs)
            )

    def _project_switch_blocked(self):
        if not self._project_reconstruction_running():
            return False
        QMessageBox.warning(
            self,
            "Analysis Running",
            "Wait for the current analysis to finish before creating or opening another project.",
        )
        return True

    def _analysis_input_change_blocked(self):
        if not self._project_reconstruction_running():
            return False
        QMessageBox.warning(
            self,
            "Analysis Running",
            "Wait for the current analysis to finish before changing its input data or opening another result.",
        )
        return True

    def _project_reconstruction_running(self):
        worker_names = (
            "regional_assembly_worker",
            "weave_worker",
            "trait_history_worker",
            "corhmm_worker",
            "analysis_link_worker",
            "diva_worker",
            "sdiva_worker",
            "dec_worker",
            "sdec_worker",
            "biogeobears_worker",
            "sbgb_worker",
            "biogeobears_model_test_worker",
            "biogeo_rs_model_worker",
            "biogeo_rs_bsm_worker",
            "biogeo_rs_sources_worker",
            "biogeo_rs_posterior_worker",
            "biogeo_rs_single_worker",
            "sbiogeo_rs_worker",
            "biogeobears_bsm_worker",
            "biogeobears_bsm_load_worker",
            "bayarea_worker",
            "bbm_worker",
            "bayestraits_worker",
            "phytools_worker",
            "sphytools_worker",
            "dtt_worker",
            "ape_worker",
            "sape_worker",
            "project_cache_clear_worker",
            "project_run_delete_worker",
            "project_run_package_worker",
        )
        workers_running = any(
            getattr(self, name, None) is not None for name in worker_names
        )
        return bool(
            workers_running
            or self._pending_diva_project_run_id
            or self._pending_sdiva_project_run_id
            or self._pending_dec_project_run_id
            or self._pending_sdec_project_run_id
            or self._pending_biogeobears_project_run_id
            or self._pending_sbgb_project_run_id
            or self._pending_sbiogeo_rs_run_id
            or self._pending_bayarea_project_run_id
            or self._pending_bbm_project_run_id
            or self._pending_bsm_project_run_id
            or self._pending_trait_project_run_id
            or self._pending_model_comparison_project_run_id
        )

    def _restore_project_state(self):
        project = self.current_project
        if project is None:
            return
        self._clear_loaded_project_session()

        tree_item = project.object_by_id(project.active_object_ids.get("tree", ""))
        tree_set_item = project.object_by_id(project.active_object_ids.get("tree_set", ""))
        matrix_item = project.object_by_id(project.active_object_ids.get("range_matrix", ""))
        if matrix_item is None:
            matrix_item = project.object_by_id(project.active_object_ids.get("trait_dataset", ""))
        restore_issues = []
        if tree_item is not None:
            try:
                tree_path = self.project_service.verify_object_path(project, tree_item)
                self._load_tree_from_path(str(tree_path))
            except Exception as exc:
                restore_issues.append(str(exc))
        if tree_set_item is not None:
            try:
                tree_set_path = self.project_service.verify_object_path(project, tree_set_item)
                self._load_tree_collection_from_path(str(tree_set_path))
            except Exception as exc:
                restore_issues.append(str(exc))
        if matrix_item is not None:
            try:
                matrix_path = self.project_service.verify_object_path(project, matrix_item)
                self._load_matrix_from_path(str(matrix_path))
            except Exception as exc:
                restore_issues.append(str(exc))

        summary = (
            "Project: %s\nFolder: %s\nData objects: %s\nAnalysis runs: %s"
            % (project.name, project.root_path, len(project.objects), len(project.runs))
        )
        if restore_issues:
            summary += "\n\nObjects not restored:\n" + "\n".join(restore_issues)
            for issue in restore_issues:
                self.append_run_log("Project restore warning: %s" % issue)
        self._set_center_info(summary)

    def _clear_loaded_project_session(self):
        self.workspace.show_project(self.current_project)
        self._logging_run_id = ""
        self._run_log_write_error = ""
        self._set_task_run()
        self.progress_panel.set_idle()
        self._project_reconstruction_result_cache.clear()
        if self._model_comparison_dialog is not None:
            self._model_comparison_dialog.close()
            self._model_comparison_dialog.deleteLater()
            self._model_comparison_dialog = None
        self.current_biogeobears_model_test_config = None
        self.current_biogeobears_model_test_result = None
        self.current_tree = None
        self.current_tree_path = ""
        self.current_matrix = None
        self.current_matrix_profiles = {}
        self.current_tree_collection = None
        self.current_tree_collection_path = ""
        self.current_spatial_project = None
        self._current_bsm_project_object_id = ""
        self.current_selected_trait_column = ""
        self.current_diva_config = None
        self.current_sdiva_config = None
        self.current_dec_config = None
        self.current_sdec_config = None
        self.current_biogeobears_config = None
        self.current_sbgb_config = None
        self.current_bayarea_config = None
        self.current_bbm_config = None
        self.current_bayestraits_config = None
        self.current_sbayestraits_config = None
        self.current_phytools_config = None
        self.current_corhmm_config = None
        self.current_sphytools_config = None
        self.current_ape_config = None
        self.current_sape_config = None
        self.matrix_preview.clear()
        self.matrix_preview.setRowCount(0)
        self.matrix_preview.setColumnCount(0)
        self.match_info_box.clear()
        self._clear_analysis_results(clear_diva=True, clear_sdiva=True)
        self.current_method_name = "DIVA"

    def _clear_project_reconstruction_selection(self, *, close_window=True):
        if self.current_project is None:
            return
        if close_window and not self._dispose_result_window():
            return False
        self.project_service.set_active_object(
            self.current_project,
            "reconstruction_result",
            "",
        )
        self._project_reconstruction_result_cache.clear()
        if self.current_trait_statistics_dialog is not None:
            self.current_trait_statistics_dialog.close()
            self.current_trait_statistics_dialog = None
        return True

    def _import_and_load_tree(self, file_path):
        return self._import_project_data(file_path, "tree")

    def _import_and_load_matrix(self, file_path, object_type="range_matrix"):
        object_type = str(object_type or "range_matrix")
        if object_type not in ("range_matrix", "trait_dataset"):
            raise ValueError("Unsupported matrix project object type: %s" % object_type)
        return self._import_project_data(file_path, object_type)

    def _import_project_data(self, file_path, object_type):
        """Add and preview a dataset without changing any analysis inputs."""
        item = self._register_project_input(file_path, object_type)
        if item is None:
            return False
        self._refresh_project_explorer(select_object_id=item.object_id)
        return item

    def _register_project_input(self, file_path, object_type):
        """Import validated data, leaving existing project selections unchanged."""
        metadata = self._validate_project_input(file_path, object_type)
        if self.current_project is None:
            if not self._create_project_for_import(
                [{"source_path": str(file_path), "object_type": object_type, "metadata": metadata}],
                Path(file_path).stem,
            ):
                return None
        return self.project_service.import_data_object(
            self.current_project, file_path, object_type, metadata=metadata)

    def _validate_project_input(self, file_path, object_type):
        if object_type == "tree":
            from infrastructure.tree.ete_renderer import EteTreeRenderer
            renderer = EteTreeRenderer()
            renderer.load_tree(self.tree_reader.read_tree(file_path))
            metadata = {"tip_count": len(renderer.get_tree().get_leaf_names())}
        elif object_type == "tree_set":
            collection = self.tree_reader.read_tree_collection(file_path)
            if not collection.raw_tree_count:
                raise ValueError("The tree set contains no trees.")
            errors = [entry for entry in collection.entries if entry.parse_error]
            if len(errors) == collection.raw_tree_count:
                raise ValueError("No readable trees. %s: %s" % (errors[0].tree_name, errors[0].parse_error))
            metadata = {"tree_count": int(collection.raw_tree_count), "parse_error_count": len(errors)}
        elif object_type in ("range_matrix", "trait_dataset"):
            matrix = self.matrix_reader.read(file_path)
            if not matrix.row_count() or not matrix.state_columns:
                raise ValueError("The table needs taxa and at least one data column.")
            metadata = {"row_count": int(matrix.row_count()),
                        "state_columns": list(matrix.state_columns),
                        "matrix_role": "range" if object_type == "range_matrix" else "trait"}
            if object_type == "range_matrix":
                from application.services.range_input_detection import detect_range_input
                try:
                    metadata["range_input"] = detect_range_input(matrix, self.dec_service.dataset_builder)
                    metadata["range_input_sha256"] = self.project_service.sha256(Path(file_path))
                except ValueError:
                    pass
        else:
            raise ValueError("Unsupported input type: %s" % object_type)
        return metadata

    def _import_and_load_tree_collection(self, file_path):
        return self._import_project_data(file_path, "tree_set")

    def _set_data_import_available(self, available):
        for action in (self.import_files_action, self.import_menu, self.open_project_action):
            action.setEnabled(available)

    def _refresh_project_explorer(self, select_object_id=""):
        self.project_explorer.set_project(self.current_project)
        self._set_data_import_available(self.current_project is not None and not self._project_reconstruction_running())
        trait_active = bool(
            self.current_project is not None
            and self.current_project.active_object_ids.get("trait_dataset")
        )
        available = bool(
            self.current_project is not None
            and self.current_tree is not None
            and self.current_matrix is not None
            and self.current_project.active_object_ids.get("tree")
            and (
                trait_active
                or (
                    self.current_project.active_object_ids.get("range_matrix")
                    and bool(self._range_matrix_profile())
                )
            )
            and not self._project_reconstruction_running()
        )
        methods = (
            ProjectExplorerWidget.TRAIT_METHODS if trait_active
            else ProjectExplorerWidget.RANGE_METHODS
        )
        self.project_explorer.set_analysis_available(available, methods=methods)
        self.project_explorer.set_busy(self._project_reconstruction_running())
        selected = self.project_explorer._selected_identity()
        item = self.current_project.object_by_id(select_object_id) if self.current_project else None
        if select_object_id and (not selected[1] or (
            item is not None and item.object_type not in ProjectExplorerWidget.RESULT_TYPES)):
            self.project_explorer.select_object(select_object_id)
        if not self.project_explorer._selected_identity()[1]:
            self.workspace.show_project(self.current_project)
        self.new_analysis_action.setEnabled(self.current_project is not None and not self._project_reconstruction_running())

    def _inspect_project_object(self, object_id):
        if self.current_project is None:
            return
        item = self.current_project.object_by_id(object_id)
        if item is None:
            return
        lines = [
            item.name,
            "",
            "Type: %s" % item.object_type.replace("_", " "),
            "Project path: %s" % item.relative_path,
            "Created: %s" % item.created_at,
        ]
        if item.generated_by_run_id:
            lines.append("Generated by: %s" % item.generated_by_run_id)
        for key, value in sorted(dict(item.metadata or {}).items()):
            if key == "imported_from":
                continue
            lines.append("%s: %s" % (str(key).replace("_", " ").title(), value))
        self._set_center_info("\n".join(lines))
        self.workspace.show_object(object_id)

    def _inspect_project_run(self, run_id):
        if self.current_project is None:
            return
        run = self.current_project.run_by_id(run_id)
        if run is None:
            return
        lines = [
            "%s analysis" % run.method,
            "",
            "Run ID: %s" % run.run_id,
            "Status: %s" % run.status,
            "Started: %s" % run.started_at,
            "Finished: %s" % (run.finished_at or "in progress"),
            "Inputs: %s" % ", ".join(run.input_object_ids),
            "Outputs: %s" % (", ".join(run.output_object_ids) or "none"),
            "Run folder: %s" % run.run_directory,
        ]
        if run.generated_config_path:
            lines.append("Generated configuration: %s" % run.generated_config_path)
        if run.error_message:
            lines.extend(["", "Error:", run.error_message])
        if run.requested_config:
            lines.extend(
                [
                    "",
                    "Requested configuration",
                    "-----------------------",
                    json.dumps(run.requested_config, ensure_ascii=False, indent=2, sort_keys=True),
                ]
            )
        if run.effective_parameters:
            lines.extend(
                [
                    "",
                    "Effective engine parameters",
                    "---------------------------",
                    json.dumps(run.effective_parameters, ensure_ascii=False, indent=2, sort_keys=True),
                ]
            )
        self._set_center_info("\n".join(lines))
        self.workspace.show_run(run_id)

    def _connect_project_analysis_actions(self):
        methods = {
            "run_diva_action": "DIVA", "run_sdiva_action": "S-DIVA", "run_dec_action": "DEC",
            "run_sdec_action": "S-DEC", "run_bgb_action": "BioGeoBEARS", "run_sbgb_action": "S-BioGeoBEARS",
            "run_bayarea_action": "BayArea", "run_bbm_action": "BBM", "run_bgb_model_test_action": "BioGeoBEARS Model Test",
            "run_biogeo_rs_model_action": "biogeo-rs Model Test",
            "run_biogeo_rs_single_action": "biogeo-rs",
            "run_sbiogeo_rs_action": "S-biogeo-rs",
            "run_bayestraits_action": "BayesTraits", "run_phytools_action": "phytools", "run_ape_action": "ape",
            "run_sbayestraits_action": "S-BayesTraits",
            "run_sphytools_action": "S-phytools", "run_sape_action": "S-ape",
            "run_dtt_action": "DTT", "run_sdtt_action": "S-DTT",
            "run_trait_histories_action": "Discrete Trait Histories",
            "run_corhmm_action": "corHMM",
        }
        for name, method in methods.items():
            action = getattr(self, name)
            action.triggered.disconnect()
            if method == "DTT":
                action.triggered.connect(lambda _checked=False: self.run_dtt())
            else:
                action.triggered.connect(lambda _checked=False, value=method: self.new_project_analysis(value))

    def _analysis_handler(self, method):
        return {
            "DIVA": self.run_diva, "S-DIVA": self.run_sdiva, "DEC": self.run_dec, "S-DEC": self.run_sdec,
            "BioGeoBEARS": self.run_biogeobears, "S-BioGeoBEARS": self.run_sbgb,
            "BayArea": self.run_bayarea, "BBM": self.run_bbm,
            "BioGeoBEARS Model Test": self.run_biogeobears_model_test,
            "biogeo-rs Model Test": self.run_biogeo_rs_model_test,
            "biogeo-rs": self.run_biogeo_rs_single,
            "S-biogeo-rs": self.run_sbiogeo_rs,
            "BayesTraits": self.run_bayestraits, "phytools": self.run_phytools, "ape": self.run_ape,
            "S-BayesTraits": self.run_sbayestraits,
            "S-phytools": self.run_sphytools, "S-ape": self.run_sape,
            "DTT": self.run_dtt, "S-DTT": self.run_sdtt,
            "Discrete Trait Histories": self.run_trait_histories,
            "corHMM": self.run_corhmm,
        }[method]

    def new_project_analysis(self, method="", source_run_id=""):
        method = str(method or "")
        if method in ("ape", "S-ape"):
            QMessageBox.information(self, "New Analysis", "The ape analysis entry has been retired. Saved results remain available.")
            return
        if self.current_project is None:
            QMessageBox.information(self, "New Analysis", "Create or open a RASP5 project first.")
            return
        if self._analysis_input_change_blocked():
            return
        defaults = {}
        source_run = self.current_project.run_by_id(source_run_id)
        if method == "DTT" or (source_run is not None and source_run.method == "DTT"):
            if source_run is not None:
                for identity in source_run.output_object_ids:
                    item = self.current_project.object_by_id(identity)
                    if item is not None and item.object_type == "dtt_result":
                        self._open_project_dtt_result(item)
                        return
                source_id = source_run.requested_config.get("source_result_object_id")
                source_item = self.current_project.object_by_id(source_id) if source_id else None
                if source_item is not None:
                    if not self._restore_project_reconstruction_result(source_item):
                        return
            self.run_dtt()
            return
        if source_run is not None:
            method = ProjectExplorerWidget.analysis_method_for_run(source_run.method)
            if not method:
                QMessageBox.information(self, "New Analysis", "This analysis cannot be configured from this entry.")
                return
            defaults["input_profile"] = deepcopy(source_run.requested_config.get("input_profile", {}))
            tree_set_profile = source_run.requested_config.get("tree_set_profile", {})
            defaults["tree_set_options"] = {
                "pre_burnin": tree_set_profile.get("pre_burnin", 0),
                "post_burnin": tree_set_profile.get("post_burnin", 0),
                "enable_random_sampling": tree_set_profile.get("random_sampling", False),
                "random_sample_size": tree_set_profile.get("requested_sample_size", 100),
            }
            for source_id in source_run.input_object_ids:
                source = self.current_project.object_by_id(source_id)
                if source:
                    defaults[source.object_type] = source_id
        kind, identity = self.project_explorer._selected_identity()
        item = self.current_project.object_by_id(identity) if kind == "object" else None
        if item is not None and item.object_type in ProjectExplorerWidget.DATA_TYPES:
            defaults[item.object_type] = item.object_id
            column = (self.workspace.selected_column(item.object_id)
                      if item.object_type == "trait_dataset" else "")
            if column:
                defaults["input_profile"] = {"preferred_column": column}
            if not method and item.object_type == "trait_dataset":
                method = "phytools"
        from gui.dialogs.project_analysis_dialog import ProjectAnalysisDialog
        dialog = ProjectAnalysisDialog(self, method=method, defaults=defaults, source_run=source_run)
        if dialog.exec_() != QDialog.Accepted:
            return
        selection = dialog.selection()
        try:
            self._apply_analysis_input_draft(selection)
            self._analysis_handler(selection["method"])(prepared_config=dialog.prepared_config)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Configure Analysis", str(exc))
        finally:
            self._analysis_input_draft = None

    def _can_reuse_analysis_parameters(self, run, selection):
        if run is None or ProjectExplorerWidget.analysis_method_for_run(run.method) != selection["method"]:
            return False
        for identity in run.input_object_ids:
            item = self.current_project.object_by_id(identity)
            if item is None or selection.get(item.object_type) != identity:
                return False
        previous = run.requested_config.get("input_profile", {})
        selected = selection.get("input_profile", {})
        if previous.get("mode") == selected.get("mode") == "trait":
            return previous.get("preferred_column") == selected.get("preferred_column")
        return all(previous.get(key) == selected.get(key) for key in ("mode", "source_columns", "area_names"))

    def _open_workspace_object(self, object_id):
        item = self.current_project.object_by_id(object_id) if self.current_project else None
        if item is None:
            return
        if item.object_type in ("tree", "tree_set", "range_matrix", "trait_dataset"):
            try:
                self._inspect_project_object(object_id)
                if item.object_type == "tree":
                    self.workspace.open_tree_window(item)
                elif item.object_type == "tree_set":
                    self.workspace.open_tree_set_window(item)
            except Exception as exc:
                QMessageBox.critical(self, "Open Data Failed", str(exc))
        else:
            self._activate_project_object(object_id)

    def _reuse_analysis_parameters(self, run):
        payload = deepcopy(run.requested_config)
        payload.pop("input_profile", None)
        payload.pop("tree_set_profile", None)
        method = run.method
        if method == "biogeo-rs" and "regional_batch_run_id" in payload:
            for key in ("regional_batch_run_id", "regional_batch_job_index", "selected_tree_index"):
                payload.pop(key, None)
        definitions = {
            "DIVA": (SDivaConfig, "current_diva_config"), "S-DIVA": (SDivaConfig, "current_sdiva_config"),
            "DEC": (SDECConfig, "current_dec_config"), "S-DEC": (SDECConfig, "current_sdec_config"),
            "BioGeoBEARS": (SBGBConfig, "current_biogeobears_config"), "S-BioGeoBEARS": (SBGBConfig, "current_sbgb_config"),
            "BioGeoBEARS Model Test": (SBGBConfig, "current_biogeobears_model_test_config"),
            "biogeo-rs Model Test": (BiogeoRSConfig, "current_biogeo_rs_model_config"),
            "biogeo-rs": (BiogeoRSConfig, "current_biogeo_rs_single_config"),
            "S-biogeo-rs": (BiogeoRSConfig, "current_sbiogeo_rs_config"),
            "BayArea": (BayAreaConfig, "current_bayarea_config"), "BBM": (BBMConfig, "current_bbm_config"),
            "BayesTraits": (BayesTraitsConfig, "current_bayestraits_config"),
            "S-BayesTraits": (BayesTraitsConfig, "current_sbayestraits_config"),
            "phytools": (PhytoolsConfig, "current_phytools_config"), "ape": (PhytoolsConfig, "current_ape_config"),
            "S-phytools": (PhytoolsConfig, "current_sphytools_config"), "S-ape": (PhytoolsConfig, "current_sape_config"),
        }
        cls, attribute = definitions[method]
        text = json.dumps(payload, ensure_ascii=False)
        if cls is BiogeoRSConfig:
            config = cls.from_preset_dict(payload)
        elif cls is SDivaConfig:
            config = cls.from_preset_dict(payload)
        elif cls is PhytoolsConfig:
            names = {field.name for field in fields(cls)}
            config = cls(**{key: value for key, value in payload.items() if key in names})
        elif cls is BayesTraitsConfig:
            config = cls.from_preset_json_text(text, trait_columns=self.current_matrix.state_columns)
        else:
            areas = self._current_range_matrix_view_silent().state_columns
            config = cls.from_preset_json_text(text, area_names=areas)
        setattr(self, attribute, config)

    def _apply_analysis_input_draft(self, selection):
        draft = deepcopy(selection)
        project = self.current_project
        role = "trait_dataset" if draft.get("trait_dataset") else "range_matrix"
        paths = {}
        for key in ("tree", role) + (("tree_set",) if draft.get("tree_set") else ()):
            item = project.object_by_id(draft.get(key))
            if item is None or item.object_type != key:
                raise ValueError("Select a valid %s." % key)
            paths[key] = self.project_service.verify_object_path(project, item)
        self._analysis_input_draft = draft
        self._load_tree_from_path(str(paths["tree"]))
        self._load_matrix_from_path(str(paths[role]), preferred_column=draft["input_profile"].get("preferred_column"))
        if role == "range_matrix":
            self.current_matrix_profiles["range"] = deepcopy(draft["input_profile"])
        for key in paths:
            self.project_service.set_active_object(project, key, draft[key])
        self.project_service.set_active_object(project, "trait_dataset" if role == "range_matrix" else "range_matrix", "")
        if "tree_set" in paths:
            self.tree_collection_options = TreeCollectionOptions(**draft["tree_set_options"])
            self.tree_collection_panel.set_options(
                pre_burnin=self.tree_collection_options.pre_burnin,
                post_burnin=self.tree_collection_options.post_burnin,
                enable_sampling=self.tree_collection_options.enable_random_sampling,
                sample_size=self.tree_collection_options.random_sample_size,
            )
            self._load_tree_collection_from_path(str(paths["tree_set"]))
        if role == "range_matrix":
            self._set_active_spatial_assignment_for_range(project.object_by_id(draft[role]))
        self._refresh_project_explorer()

    def _exec_analysis_config(self, dialog):
        if self._analysis_input_draft:
            draft = self._analysis_input_draft
            lines = []
            for role in ("tree", "range_matrix", "trait_dataset", "tree_set"):
                item = self.current_project.object_by_id(draft.get(role))
                if item:
                    lines.append("%s: %s" % (role.replace("_", " ").title(), item.name))
            if draft.get("range_matrix"):
                lines.append("Using columns: " + ", ".join(draft["input_profile"].get("source_columns", [])))
            if draft.get("tree_set"):
                options = draft["tree_set_options"]
                lines.append("Tree-set burn-in: %s before / %s after; sample: %s" % (
                    options["pre_burnin"], options["post_burnin"],
                    options["random_sample_size"] if options["enable_random_sampling"] else "all"))
            label = QLabel("\n".join(lines), dialog)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            label.setStyleSheet("padding: 6px; border-bottom: 1px solid #c7cdd4;")
            dialog.layout().insertWidget(0, label)
        return dialog.exec_()

    def _activate_project_object(self, object_id):
        if self.current_project is None:
            return
        if self._analysis_input_change_blocked():
            return
        item = self.current_project.object_by_id(object_id)
        if item is None:
            return
        if item.object_type in ('tree', 'range_matrix', 'trait_dataset', 'spatial_assignment'):
            if not self._dispose_result_window():
                return
        try:
            if item.object_type == "tree":
                self._load_tree_from_path(str(self.project_service.verify_object_path(self.current_project, item)))
                self.project_service.set_active_object(self.current_project, "tree", item.object_id)
                self._clear_project_reconstruction_selection()
                self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
            elif item.object_type == "tree_set":
                self._load_tree_collection_from_path(str(self.project_service.verify_object_path(self.current_project, item)))
                self.project_service.set_active_object(self.current_project, "tree_set", item.object_id)
            elif item.object_type == "range_matrix":
                self._load_matrix_from_path(str(self.project_service.verify_object_path(self.current_project, item)))
                self.project_service.set_active_object(self.current_project, "range_matrix", item.object_id)
                self.project_service.set_active_object(self.current_project, "trait_dataset", "")
                self._set_active_spatial_assignment_for_range(item)
                self._clear_project_reconstruction_selection()
                self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
            elif item.object_type == "trait_dataset":
                self._load_matrix_from_path(str(self.project_service.verify_object_path(self.current_project, item)))
                self.project_service.set_active_object(self.current_project, "trait_dataset", item.object_id)
                self.project_service.set_active_object(self.current_project, "range_matrix", "")
                self.project_service.set_active_object(self.current_project, "spatial_assignment", "")
                self._clear_project_reconstruction_selection()
                self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
            elif item.object_type in ("occurrence", "area_definition"):
                self.project_service.set_active_object(
                    self.current_project,
                    item.object_type,
                    item.object_id,
                )
                self._load_project_spatial_sources(force=True)
                self.open_spatial_data_manager()
            elif item.object_type == "spatial_assignment":
                self._activate_project_spatial_assignment(item)
                self.open_spatial_data_manager()
            elif item.object_type in ("reconstruction_result", "trait_result"):
                if self._restore_project_reconstruction_result(item):
                    self.open_result_window()
            elif item.object_type == "bsm_event_set":
                self._activate_project_bsm_inputs(item)
                self._load_project_bsm_result(item)
                self.project_service.set_active_object(
                    self.current_project,
                    "bsm_event_set",
                    item.object_id,
                )
                self.open_bsm_event_table_viewer()
            elif item.object_type == "bsm_network_layout":
                self._open_project_bsm_network_layout(item)
            elif item.object_type == "model_comparison":
                self._open_project_model_comparison(item)
            elif item.object_type == "dtt_result":
                self._open_project_dtt_result(item)
            elif item.object_type in ("regional_assembly_result", "regional_study_result"):
                self.regional_assembly.open_saved(item)
                return
            elif item.object_type in ("weave_result", "weave_null_result", "weave_state_state_result"):
                self.workspace.show_run(item.generated_by_run_id)
            elif item.object_type == "analysis_link":
                self.analysis_links.open_saved(item)
            elif item.object_type == "trait_history_set":
                self.trait_histories.open_saved(item)
            elif item.object_type == "corhmm_history_set":
                self.corhmm_histories.open_saved(item)
            elif item.object_type in ("biogeo_rs_sources", "biogeo_rs_bsm"):
                self._open_project_biogeo_rs_bsm_events(item)
                return
            elif item.object_type == "tree_figure":
                self._open_project_tree_figure(item)
            self.project_service.save(self.current_project)
            self._refresh_project_explorer(select_object_id=item.object_id)
        except Exception as exc:
            QMessageBox.critical(self, "Open Project Object Failed", str(exc))

    def _set_active_spatial_assignment_for_range(self, range_item):
        assignment_id = str(
            dict(getattr(range_item, "metadata", {}) or {}).get(
                "spatial_assignment_object_id",
                "",
            )
            or ""
        )
        assignment_item = self.current_project.object_by_id(assignment_id)
        if (
            assignment_item is None
            or assignment_item.object_type != "spatial_assignment"
            or str(dict(assignment_item.metadata or {}).get("range_matrix_object_id", "") or "")
            != range_item.object_id
        ):
            assignment_id = ""
        self.project_service.set_active_object(
            self.current_project,
            "spatial_assignment",
            assignment_id,
        )

    def _activate_project_spatial_assignment(self, assignment_item):
        metadata = dict(assignment_item.metadata or {})
        range_item = self.current_project.object_by_id(
            str(metadata.get("range_matrix_object_id", "") or "")
        )
        if range_item is None or range_item.object_type != "range_matrix":
            raise ValueError("The spatial assignment's range matrix is missing from the project.")
        self._load_matrix_from_path(
            str(self.project_service.verify_object_path(self.current_project, range_item))
        )
        self.project_service.set_active_object(
            self.current_project,
            "range_matrix",
            range_item.object_id,
        )
        self.project_service.set_active_object(self.current_project, "trait_dataset", "")
        self.project_service.set_active_object(
            self.current_project,
            "spatial_assignment",
            assignment_item.object_id,
        )
        range_metadata = dict(range_item.metadata or {})
        for role, key in (
            ("occurrence", "generated_from_occurrence_object_id"),
            ("area_definition", "generated_from_area_definition_object_id"),
        ):
            source_item = self.current_project.object_by_id(
                str(range_metadata.get(key, "") or "")
            )
            self.project_service.set_active_object(
                self.current_project,
                role,
                source_item.object_id if source_item is not None else "",
            )
        self._clear_project_reconstruction_selection()
        self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
        self._load_project_spatial_sources(force=True)

    def _restore_project_reconstruction_result(self, item, *, refresh_visible_window=False):
        keep_window = (
            refresh_visible_window
            and self.current_result_window is not None
            and self.current_result_window.isVisible()
        )
        if keep_window and not self.current_result_window.confirm_figure_close():
            return False
        if self._clear_project_reconstruction_selection(close_window=not keep_window) is False:
            return False
        try:
            self._activate_result_inputs(item)
            self._load_project_reconstruction_result(item)
            self.project_service.set_active_object(
                self.current_project, "reconstruction_result", item.object_id
            )
            if keep_window:
                self._update_result_window(activate=False, discard_confirmed=True)
        except Exception:
            self._clear_project_reconstruction_selection()
            raise

        return True

    def _activate_result_inputs(self, result_item):
        run = self.current_project.run_by_id(result_item.generated_by_run_id)
        if run is None:
            raise ValueError("The result's analysis run is missing from the project.")
        for object_id in run.input_object_ids:
            item = self.current_project.object_by_id(object_id)
            if item is None:
                continue
            if item.object_type == "tree":
                self._load_tree_from_path(str(self.project_service.verify_object_path(self.current_project, item)))
                self.current_project.active_object_ids["tree"] = item.object_id
            elif item.object_type == "tree_set":
                self._load_tree_collection_from_path(
                    str(self.project_service.verify_object_path(self.current_project, item))
                )
                self.current_project.active_object_ids["tree_set"] = item.object_id
            elif item.object_type == "range_matrix":
                input_profile = dict(run.requested_config.get("input_profile", {}) or {})
                self._load_matrix_from_path(
                    str(self.project_service.verify_object_path(self.current_project, item)),
                    preferred_column=input_profile.get("preferred_column", ""),
                )
                self.current_project.active_object_ids["range_matrix"] = item.object_id
                self.current_project.active_object_ids.pop("trait_dataset", None)
                self._set_active_spatial_assignment_for_range(item)
            elif item.object_type == "trait_dataset":
                profile = dict(run.requested_config.get("input_profile", {}) or {})
                self._load_matrix_from_path(
                    str(self.project_service.verify_object_path(self.current_project, item)),
                    preferred_column=profile.get("preferred_column", ""),
                )
                self.current_project.active_object_ids["trait_dataset"] = item.object_id
                self.current_project.active_object_ids.pop("range_matrix", None)
                self.current_project.active_object_ids.pop("spatial_assignment", None)

    def _project_bsm_source_result(self, item, required=True):
        metadata = dict(item.metadata or {})
        source_id = str(metadata.get("source_reconstruction_object_id", "") or "")
        source_item = self.current_project.object_by_id(source_id) if source_id else None
        if source_item is None:
            run = self.current_project.run_by_id(item.generated_by_run_id)
            for object_id in list(getattr(run, "input_object_ids", []) or []):
                candidate = self.current_project.object_by_id(object_id)
                if candidate is not None and candidate.object_type == "reconstruction_result":
                    source_item = candidate
                    break
        if source_item is None:
            if required:
                raise ValueError("The BSM event set is not linked to a reconstruction result.")
            return None
        if dict(source_item.metadata or {}).get("method") != "BioGeoBEARS":
            raise ValueError("BSM event sets require a BioGeoBEARS reconstruction result.")
        return source_item

    def _activate_project_bsm_inputs(self, item):
        source_item = self._project_bsm_source_result(item, required=False)
        if source_item is None:
            return
        self._restore_project_reconstruction_result(source_item, refresh_visible_window=True)

    def _project_bsm_layout_source(self, item):
        if item.object_type != "bsm_network_layout":
            raise ValueError("The selected project object is not a BSM network layout.")
        metadata = dict(item.metadata or {})
        source_id = str(metadata.get("source_bsm_object_id") or
                        metadata.get("source_bsm_event_set_object_id") or "")
        source_item = self.current_project.object_by_id(source_id) if source_id else None
        if source_item is None or source_item.object_type not in ("bsm_event_set", "biogeo_rs_bsm", "biogeo_rs_sources"):
            raise ValueError("The BSM network layout's source event set is missing.")
        return source_item

    def _project_bsm_visualization_objects(
        self,
        bsm_item,
        range_object_id=None,
        area_object_id=None,
    ):
        if bsm_item.object_type in ("biogeo_rs_bsm", "biogeo_rs_sources"):
            return self._project_biogeo_rs_bsm_visualization_objects(
                bsm_item, range_object_id, area_object_id)
        source_item = self._project_bsm_source_result(bsm_item, required=False)
        if source_item is None:
            if range_object_id or area_object_id:
                raise ValueError(
                    "A standalone BSM event set cannot use project spatial dependencies."
                )
            return None, None, None
        source_run = self.current_project.run_by_id(source_item.generated_by_run_id)
        if source_run is None:
            raise ValueError("The BSM source reconstruction run is missing.")

        if range_object_id is None:
            range_item = None
            for object_id in list(source_run.input_object_ids or []):
                candidate = self.current_project.object_by_id(object_id)
                if candidate is not None and candidate.object_type == "range_matrix":
                    range_item = candidate
                    break
        else:
            range_item = self.current_project.object_by_id(str(range_object_id or ""))
            if range_item is not None and range_item.object_id not in list(
                source_run.input_object_ids or []
            ):
                raise ValueError(
                    "The saved layout's range matrix is not an input of its BSM source reconstruction."
                )
        if range_item is None or range_item.object_type != "range_matrix":
            raise ValueError("The BSM source reconstruction has no range matrix input.")

        if area_object_id is None:
            range_metadata = dict(range_item.metadata or {})
            area_id = str(
                range_metadata.get("generated_from_area_definition_object_id", "")
                or range_metadata.get("attached_area_definition_object_id", "")
                or ""
            )
        else:
            area_id = str(area_object_id or "")
        area_item = self.current_project.object_by_id(area_id) if area_id else None
        if area_id and (area_item is None or area_item.object_type != "area_definition"):
            raise ValueError("The BSM visualization refers to a missing area definition object.")
        return source_run, range_item, area_item

    def _load_project_bsm_result(self, item):
        run = self.current_project.run_by_id(item.generated_by_run_id)
        if run is None:
            raise ValueError("The BSM event set's project run is missing.")
        self.project_service.verify_object_path(self.current_project, item)
        metadata = dict(item.metadata or {})
        if not str(metadata.get("bsm_directory", "") or "").strip():
            raise ValueError("The BSM event set does not record its event directory.")
        bsm_directory = self.project_service.resolve_relative_path(
            self.current_project,
            metadata.get("bsm_directory", ""),
        )
        source_output_path = None
        if str(metadata.get("source_output_json_path", "") or "").strip():
            source_output_path = self.project_service.resolve_relative_path(
                self.current_project,
                metadata.get("source_output_json_path", ""),
            )
        source_paths = self.biogeobears_service.bsm_provenance_source_paths(
            bsm_directory,
            output_json_path=source_output_path,
        )
        self.project_service.verify_file_manifest(
            self.current_project,
            metadata.get("source_file_manifest", []),
            source_paths,
            label="BioGeoBEARS BSM source",
        )
        result = self.biogeobears_service.load_existing_bsm_events(str(bsm_directory))
        result.requested_config = dict(run.requested_config or {})
        result.effective_parameters = dict(run.effective_parameters or {})
        result.result_index_path = str(
            self.project_service.resolve_object_path(self.current_project, item)
        )
        result.generated_config_path = str(
            self.project_service.resolve_relative_path(
                self.current_project,
                run.generated_config_path,
            )
        ) if run.generated_config_path else ""
        result.log_paths = [
            str(self.project_service.resolve_relative_path(self.current_project, path))
            for path in list(run.log_paths or [])
        ]
        result.engine_paths = {
            str(name): str(dict(record or {}).get("path", "") or "")
            for name, record in dict(run.engine or {}).items()
            if isinstance(record, dict)
        }
        self.current_bgb_bsm_event_result = result
        self._current_bsm_project_object_id = item.object_id
        self._refresh_result_window_if_open()
        return result

    def _generate_project_bsm_for_result(self, object_id):
        if self.current_project is None:
            return
        if self._project_reconstruction_running():
            QMessageBox.warning(self, "Analysis Running", "An analysis is already running.")
            return
        item = self.current_project.object_by_id(object_id)
        if item is None:
            return
        if dict(item.metadata or {}).get("method") == "biogeo-rs":
            try:
                if not self._restore_project_reconstruction_result(item):
                    return
            except Exception as exc:
                QMessageBox.critical(self, "Cannot Generate BSM", str(exc))
                return
            metadata = dict(item.metadata or {})
            if metadata.get("source_comparison_object_id"):
                self._start_biogeo_rs_bsm(
                    metadata["source_comparison_object_id"], metadata.get("source_model"), posterior_id=object_id)
            else:
                self._start_biogeo_rs_bsm(object_id)
            return
        try:
            if dict(item.metadata or {}).get("method") != "BioGeoBEARS":
                raise ValueError("Select a BioGeoBEARS reconstruction result to generate BSM events.")
            if not self._restore_project_reconstruction_result(item, refresh_visible_window=True):
                return
            self._refresh_project_explorer(select_object_id=item.object_id)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Generate BSM", str(exc))
            return
        self.generate_biogeobears_bsm_events()

    def _open_project_bsm_network(self, object_id):
        if self.current_project is None:
            return
        item = self.current_project.object_by_id(object_id)
        if item is None:
            return
        if item.object_type in ("biogeo_rs_bsm", "biogeo_rs_sources"):
            self._open_project_biogeo_rs_bsm_network(item)
            return
        try:
            self._activate_project_bsm_inputs(item)
            self._load_project_bsm_result(item)
            self.project_service.set_active_object(
                self.current_project,
                "bsm_event_set",
                item.object_id,
            )
            self.project_service.save(self.current_project)
            self._refresh_project_explorer(select_object_id=item.object_id)
        except Exception as exc:
            QMessageBox.critical(self, "Open BSM Network Failed", str(exc))
            return
        self.open_bsm_network_map_editor(source_bsm_object_id=item.object_id)

    def _open_project_bsm_network_layout(self, item):
        layout_path = self.project_service.verify_object_path(self.current_project, item)
        source_item = self._project_bsm_layout_source(item)
        metadata = dict(item.metadata or {})
        resolved_mode = str(metadata.get("resolved_layout_mode", "") or "")
        range_object_id = str(metadata.get("source_range_matrix_object_id", "") or "")
        area_object_id = str(metadata.get("source_area_definition_object_id", "") or "")
        if resolved_mode == "map" and not area_object_id:
            raise ValueError("The saved map layout has no area definition dependency.")
        if source_item.object_type in ("biogeo_rs_bsm", "biogeo_rs_sources"):
            self._open_project_biogeo_rs_bsm_network(
                source_item, initial_layout_path=str(layout_path),
                range_object_id=range_object_id, area_object_id=area_object_id)
            return
        self._activate_project_bsm_inputs(source_item)
        self._load_project_bsm_result(source_item)
        self.project_service.set_active_object(
            self.current_project,
            "bsm_event_set",
            source_item.object_id,
        )
        visualization_context = self._bsm_visualization_context(
            bsm_item=source_item,
            range_object_id=range_object_id,
            area_object_id=area_object_id,
        )
        self.open_bsm_network_map_editor(
            initial_layout_path=str(layout_path),
            source_bsm_object_id=source_item.object_id,
            source_range_object_id=range_object_id,
            source_area_object_id=area_object_id,
            visualization_context=visualization_context,
        )

    def _open_project_tree_figure(self, item):
        try:
            path = self.project_service.verify_object_path(self.current_project, item)
            payload = json.loads(path.read_text(encoding="utf-8-sig"))
            ResultViewWindow.validate_figure_payload(payload)
            source_id = str(item.metadata.get("source_result_object_id", ""))
            source = self.current_project.object_by_id(source_id)
            run = self.current_project.run_by_id(item.generated_by_run_id)
            if (source is None or source.object_type not in ("reconstruction_result", "trait_result")
                    or run is None or source_id not in run.input_object_ids
                    or payload.get("source_result_object_id") != source_id):
                raise ValueError("The saved tree figure has no matching source result.")
            if not self._restore_project_reconstruction_result(source):
                return
            self._update_result_window(activate=True, saved_figure=payload)
            if self.current_result_window is None or self.current_result_window.project_source_object_id != source_id:
                raise ValueError("The source result has no reconstructable tree view.")
            self._refresh_project_explorer(select_object_id=item.object_id)
        except Exception:
            self._clear_project_reconstruction_selection()
            raise

    def _register_project_tree_figure(self, payload, source_result_id):
        if self.current_project is None or self._analysis_input_change_blocked():
            return None
        run = None
        try:
            ResultViewWindow.validate_figure_payload(payload)
            source = self.current_project.object_by_id(source_result_id)
            if (source is None or source.object_type not in ("reconstruction_result", "trait_result")
                    or payload.get("source_result_object_id") != source_result_id):
                raise ValueError("The source tree result is no longer in this project.")
            self.project_service.verify_object_path(self.current_project, source)
            inputs = [source_result_id]
            if payload["controls"].get("detail") == "occupancy":
                from application.services.bsm_branch_occupancy import linked_histories
                history_id = payload["controls"]["occupancy_source"]
                if history_id not in {item.object_id for item in linked_histories(self.current_project, source_result_id)}:
                    raise ValueError("The BSM histories used for this tree figure are no longer available.")
                inputs.append(history_id)
            run = self.project_service.begin_analysis_run(
                self.current_project, "Tree figure", inputs,
                requested_config=dict(payload["controls"]),
            )
            directory = Path(self.current_project.root_path) / "derived" / "tree_figures"
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / (run.run_id + ".tree-figure.json")
            path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            item = self.project_service.register_result_object(
                self.current_project, run.run_id, object_type="tree_figure",
                name="%s tree figure %s" % (source.name, run.started_at.replace("T", " ")),
                result_path=path,
                metadata={
                    "source_result_object_id": source_result_id,
                    "circular": payload["controls"]["circular"],
                    "result_type": payload["result_type"],
                    "layout_format": payload["format"], "layout_version": payload["version"],
                },
            )
            if self.current_result_window is not None and self.current_result_window.project_source_object_id == source_result_id:
                graph = self.current_result_window.tree_panel
                self._save_project_figure_preview(item, graph)
            self.project_service.complete_analysis_run(self.current_project, run.run_id)
        except Exception as exc:
            if run is not None and run.status == "running":
                self._record_project_run_failure(self.current_project, run.run_id, str(exc))
            QMessageBox.critical(self, "Save Tree Figure Failed", str(exc))
            return None
        self._refresh_project_explorer(select_object_id=item.object_id)
        self.current_result_window.mark_figure_clean(saved=True)
        self.current_result_window.statusBar().showMessage("Saved tree figure under its source analysis.")
        return item

    def _save_project_figure_preview(self, item, widget):
        run = self.current_project.run_by_id(item.generated_by_run_id)
        path = self.project_service.resolve_relative_path(self.current_project, run.run_directory) / "preview.png"
        image = widget.preview_image() if hasattr(widget, "preview_image") else widget.grab()
        if image.save(str(path)):
            item.metadata["preview_path"] = self.project_service.relative_path(self.current_project, path)
        else:
            self.append_run_log("The layout was saved, but its preview image could not be written.")

    def _load_project_reconstruction_result(self, item):
        if item.object_type == "trait_result":
            return self._load_project_trait_result(item)
        method = str(dict(item.metadata or {}).get("method", "") or "")
        if method == "DIVA":
            self._load_project_diva_result(item)
            return
        if method == "DEC":
            self._load_project_dec_result(item)
            return
        if method in ("S-DIVA", "S-DEC", "S-BioGeoBEARS", "S-biogeo-rs"):
            self._load_project_series_result(item, method)
            return
        if method == "BioGeoBEARS":
            self._load_project_biogeobears_result(item)
            return
        if method == "biogeo-rs":
            self._load_project_biogeo_rs_posterior(item)
            return
        if method in ("BayArea", "BBM"):
            self._load_project_snapshot_result(item, method)
            return
        raise ValueError("Unsupported project reconstruction result: %s" % (method or "unknown"))

    def _load_project_biogeo_rs_posterior(self, item):
        if self.current_tree is None:
            raise ValueError("The biogeo-rs result's reference tree is unavailable.")
        cached = self._project_reconstruction_result_cache.get(item.object_id)
        if cached is not None:
            return cached["result"]
        path = self.project_service.verify_object_path(self.current_project, item)
        result = self.biogeographic_result_snapshot_service.read(
            path, reference_tree=self.current_tree,
            project_root=self.current_project.root_path)
        artifact = Path(str(result.model_statistics.get("artifact_path", "")))
        project_root = Path(self.current_project.root_path).resolve()
        if (not artifact.is_dir() or project_root not in artifact.resolve().parents or
                not (artifact / "posteriors" / "metadata.tsv").is_file()):
            raise ValueError("The saved biogeo-rs posterior artifact is missing.")
        from infrastructure.biogeo_rs.posteriors import artifact_sha256_files
        expected = dict(result.model_statistics.get("artifact_sha256", {}) or {})
        if not expected or artifact_sha256_files(artifact) != expected:
            raise ValueError("The saved biogeo-rs posterior artifact changed after the result tree was created.")
        self._remember_project_reconstruction_result(item, "biogeo-rs", result)
        self._update_analysis_feedback("biogeo-rs", result)
        return result

    def _load_project_snapshot_result(self, item, method):
        if self.current_tree is None:
            raise ValueError("The %s result's tree is not active." % method)
        run = self.current_project.run_by_id(item.generated_by_run_id)
        if run is None:
            raise ValueError("The %s result's analysis run is missing from the project." % method)
        result_path = self.project_service.verify_object_path(self.current_project, item)
        cached = self._project_reconstruction_result_cache.get(item.object_id)
        if cached is not None:
            result = cached["result"]
            self._update_analysis_feedback(cached["method_name"], result)
            return result
        result = self.biogeographic_result_snapshot_service.read(
            result_path,
            reference_tree=self.current_tree,
            project_root=self.current_project.root_path,
        )
        config_payload = dict(run.requested_config or {})
        config_payload.pop("input_profile", None)
        area_names = list(getattr(result, "area_order", []) or [])
        if not area_names:
            range_matrix = self._current_range_matrix_view_silent()
            area_names = list(getattr(range_matrix, "state_columns", []) or [])
        if method == "BayArea":
            # Burn-in can be chosen after sampling, before the result is registered.
            if "burnin" in result.model_statistics:
                config_payload["burnin"] = result.model_statistics["burnin"]
            config = BayAreaConfig.from_preset_json_text(
                json.dumps({"config": config_payload}),
                area_names=area_names,
            )
            self.current_bayarea_config = config
            self.current_bbm_config = None
        else:
            config = BBMConfig.from_preset_json_text(
                json.dumps({"config": config_payload}),
                area_names=area_names,
            )
            self.current_bbm_config = config
            self.current_bayarea_config = None
        result.config = config
        result.run_directory = str(
            self.project_service.resolve_relative_path(
                self.current_project,
                run.run_directory,
            )
        )
        result.generated_config_path = (
            str(
                self.project_service.resolve_relative_path(
                    self.current_project,
                    run.generated_config_path,
                )
            )
            if run.generated_config_path
            else ""
        )
        result.log_paths = [
            str(self.project_service.resolve_relative_path(self.current_project, path))
            for path in list(run.log_paths or [])
        ]
        result.requested_config = dict(run.requested_config or {})
        result.effective_parameters = dict(run.effective_parameters or {})
        engine = dict(run.engine or {})
        if "path" in engine:
            result.engine_paths = {"engine": str(engine.get("path", "") or "")}
        result = self._attach_heuristic_event_summary(
            result,
            method,
            input_profile=dict(run.requested_config.get("input_profile", {}) or {}),
        )
        self.current_biogeobears_config = None
        self.current_bgb_bsm_event_result = None
        self._current_bsm_project_object_id = ""
        self._remember_project_reconstruction_result(item, method, result)
        self._update_analysis_feedback(method, result)
        return result

    def _load_project_series_result(self, item, method):
        if self.current_tree is None:
            raise ValueError("The %s result's reference tree is not active." % method)
        if self.current_tree_collection is None:
            raise ValueError("The %s result's tree set is not active." % method)
        run = self.current_project.run_by_id(item.generated_by_run_id)
        if run is None:
            raise ValueError("The %s result's analysis run is missing from the project." % method)

        result_path = self.project_service.verify_object_path(self.current_project, item)
        cached = self._project_reconstruction_result_cache.get(item.object_id)
        if cached is not None:
            result = cached["result"]
            self._update_analysis_feedback(cached["method_name"], result)
            return result
        result = self.biogeographic_result_snapshot_service.read(
            result_path,
            reference_tree=self.current_tree,
            project_root=self.current_project.root_path,
        )
        config_payload = dict(run.requested_config or {})
        input_profile = dict(config_payload.pop("input_profile", {}) or {})
        config_payload.pop("tree_set_profile", None)
        range_matrix = self._current_range_matrix_view_silent()
        area_names = list(getattr(result, "area_order", []) or [])
        if not area_names and range_matrix is not None:
            area_names = list(getattr(range_matrix, "state_columns", []) or [])

        if method == "S-DIVA":
            config = SDivaConfig.from_preset_dict(config_payload)
            self.current_sdiva_config = config
        elif method == "S-DEC":
            config = SDECConfig.from_preset_json_text(
                json.dumps({"config": config_payload}),
                area_names=area_names,
            )
            self.current_sdec_config = config
        elif method == "S-biogeo-rs":
            config = BiogeoRSConfig.from_preset_dict(config_payload)
            self.current_sbiogeo_rs_config = config
        else:
            if range_matrix is None:
                raise ValueError("The S-BioGeoBEARS result's range matrix cannot be restored.")
            config = SBGBConfig.from_preset_json_text(
                json.dumps({"config": config_payload}),
                area_names=list(getattr(range_matrix, "state_columns", []) or area_names),
                taxon_ranges=list(getattr(range_matrix, "range_taxon_ranges", []) or []),
            )
            self.current_sbgb_config = config
            self.current_biogeobears_config = None
            self.current_bgb_bsm_event_result = None
            self._current_bsm_project_object_id = ""

        result.config = config
        run_directory = str(
            self.project_service.resolve_relative_path(
                self.current_project,
                run.run_directory,
            )
        )
        result.run_directory = run_directory
        result.run_dir = run_directory
        result.generated_config_path = (
            str(
                self.project_service.resolve_relative_path(
                    self.current_project,
                    run.generated_config_path,
                )
            )
            if run.generated_config_path
            else ""
        )
        result.log_paths = [
            str(self.project_service.resolve_relative_path(self.current_project, path))
            for path in list(run.log_paths or [])
        ]
        result.requested_config = dict(run.requested_config or {})
        result.effective_parameters = dict(run.effective_parameters or {})
        result.engine_paths = {
            str(name): str(dict(record or {}).get("path", "") or "")
            for name, record in dict(run.engine or {}).items()
            if isinstance(record, dict)
        }
        display_method = str(getattr(result, "model_name", "") or method)
        result = self._attach_heuristic_event_summary(
            result,
            display_method,
            input_profile=input_profile,
        )
        self._remember_project_reconstruction_result(item, display_method, result)
        self._update_analysis_feedback(display_method, result)
        return result

    def _load_project_diva_result(self, item):
        if self.current_tree is None:
            raise ValueError("The DIVA result's tree is not active.")
        run = self.current_project.run_by_id(item.generated_by_run_id)
        if run is None:
            raise ValueError("The DIVA result's analysis run is missing from the project.")
        console_log = self.project_service.verify_object_path(self.current_project, item)
        config_payload = dict(run.requested_config or {})
        config_payload.pop("input_profile", None)
        self.current_diva_config = SDivaConfig.from_preset_dict(config_payload)
        cached = self._project_reconstruction_result_cache.get(item.object_id)
        if cached is not None and cached.get("method_name") == "DIVA":
            result = cached.get("result")
            self._update_analysis_feedback("DIVA", result)
            return result
        range_matrix = self._current_range_matrix_view_silent()
        if range_matrix is None:
            raise ValueError("The DIVA result's range matrix cannot be restored.")

        metadata = dict(item.metadata or {})
        tree_name = str(metadata.get("tree_name", "t1") or "t1")
        distribution_name = str(metadata.get("distribution_name", "d1") or "d1")
        dataset = self.diva_service.dataset_builder.build(
            tree=self.current_tree,
            matrix=range_matrix,
            tree_name=tree_name,
            distribution_name=distribution_name,
        )
        result = self.diva_service.output_parser.parse_log_file(str(console_log), dataset)
        self.diva_service._attach_pie_chart_data(result)
        run_dir = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
        batch_path = (
            self.project_service.resolve_relative_path(self.current_project, run.generated_config_path)
            if run.generated_config_path
            else run_dir / ("%s_%s.diva.txt" % (tree_name, distribution_name))
        )
        wrapper_path = self.project_service.resolve_relative_path(
            self.current_project,
            metadata.get("wrapper_path", ""),
        ) if metadata.get("wrapper_path") else Path("")
        result.artifacts = DivaRunArtifacts(
            run_dir=str(run_dir),
            batch_file=str(batch_path),
            wrapper_file=str(wrapper_path) if metadata.get("wrapper_path") else "",
            console_log=str(console_log),
            return_code=int(metadata.get("return_code", 0) or 0),
        )
        result.requested_config = dict(run.requested_config or {})
        result.effective_parameters = dict(run.effective_parameters or {})
        result.engine_path = str(dict(run.engine or {}).get("path", "") or "")
        result = self._attach_heuristic_event_summary(
            result,
            "DIVA",
            input_profile=dict(run.requested_config.get("input_profile", {}) or {}),
        )
        self._remember_project_reconstruction_result(item, "DIVA", result)
        self._update_analysis_feedback("DIVA", result)
        return result

    def _load_project_dec_result(self, item):
        if self.current_tree is None:
            raise ValueError("The DEC result's tree is not active.")
        run = self.current_project.run_by_id(item.generated_by_run_id)
        if run is None:
            raise ValueError("The DEC result's analysis run is missing from the project.")
        metadata = dict(item.metadata or {})
        area_names = [str(value) for value in list(metadata.get("area_names", []) or [])]
        nodes_path = self.project_service.verify_relative_file(
            self.current_project,
            metadata.get("nodes_tree_path", ""),
            expected_sha256=metadata.get("nodes_tree_sha256", ""),
            label="DEC node tree",
        )
        result_path = self.project_service.verify_object_path(self.current_project, item)
        cached = self._project_reconstruction_result_cache.get(item.object_id)
        if cached is not None and cached.get("method_name") == "DEC":
            result = cached["result"]
            self._update_analysis_feedback("DEC", result)
            return result
        result = self.dec_service.output_parser.parse(
            reference_tree=self.current_tree,
            area_names=area_names,
            results_json_path=result_path,
            nodes_tree_path=nodes_path,
        )
        result.run_directory = str(self.project_service.resolve_relative_path(self.current_project, run.run_directory))
        result.results_json_path = str(result_path)
        result.nodes_tree_path = str(nodes_path)
        result.generated_config_path = str(
            self.project_service.resolve_relative_path(self.current_project, run.generated_config_path)
        ) if run.generated_config_path else ""
        result.log_path = str(
            self.project_service.resolve_relative_path(self.current_project, run.log_paths[0])
        ) if run.log_paths else ""
        result.requested_config = dict(run.requested_config or {})
        result.effective_parameters = dict(run.effective_parameters or {})
        result = self._attach_heuristic_event_summary(
            result,
            "DEC",
            input_profile=dict(run.requested_config.get("input_profile", {}) or {}),
        )
        self._remember_project_reconstruction_result(item, "DEC", result)
        self._update_analysis_feedback("DEC", result)
        return result

    def _load_project_biogeobears_result(self, item):
        if self.current_tree is None:
            raise ValueError("The BioGeoBEARS result's tree is not active.")
        run = self.current_project.run_by_id(item.generated_by_run_id)
        if run is None:
            raise ValueError("The BioGeoBEARS result's analysis run is missing from the project.")
        metadata = dict(item.metadata or {})
        result_path = self.project_service.verify_object_path(self.current_project, item)
        cached = self._project_reconstruction_result_cache.get(item.object_id)
        if cached is not None:
            result = cached["result"]
            self._update_analysis_feedback(cached["method_name"], result)
            return result
        area_names = [str(value) for value in list(metadata.get("area_names", []) or [])]
        result = self.biogeobears_service.output_parser.parse(
            reference_tree=self.current_tree,
            output_json_path=result_path,
            area_names=area_names,
        )
        result.run_directory = str(
            self.project_service.resolve_relative_path(
                self.current_project, metadata.get("model_run_directory", run.run_directory)
            )
        )
        result.results_json_path = str(result_path)
        generated_config = metadata.get("generated_config_path", run.generated_config_path)
        result.generated_config_path = str(
            self.project_service.resolve_relative_path(self.current_project, generated_config)
        ) if generated_config else ""
        result.log_paths = [
            str(self.project_service.resolve_relative_path(self.current_project, path))
            for path in list(run.log_paths or [])
        ]
        result.requested_config = dict(run.requested_config or {})
        result.effective_parameters = dict(metadata.get("effective_parameters", run.effective_parameters) or {})
        result.engine_paths = {
            str(name): str(dict(record or {}).get("path", "") or "")
            for name, record in dict(run.engine or {}).items()
            if isinstance(record, dict)
        }
        config_payload = self._project_biogeobears_config_payload(item)
        range_matrix = self._current_range_matrix_view_silent()
        if range_matrix is None:
            raise ValueError("The BioGeoBEARS result's range matrix cannot be restored.")
        self.current_biogeobears_config = SBGBConfig.from_preset_json_text(
            json.dumps({"config": config_payload}),
            area_names=list(getattr(range_matrix, "state_columns", []) or area_names),
            taxon_ranges=list(getattr(range_matrix, "range_taxon_ranges", []) or []),
        )
        result.config = self.current_biogeobears_config
        result.result_note += " workdir=%s" % result.run_directory
        result = self._attach_heuristic_event_summary(
            result,
            result.model_name,
            input_profile=dict(run.requested_config.get("input_profile", {}) or {}),
        )
        self.current_bgb_bsm_event_result = None
        self._current_bsm_project_object_id = ""
        self._remember_project_reconstruction_result(item, result.model_name, result)
        self._update_analysis_feedback(result.model_name, result)
        return result

    def _project_biogeobears_config_payload(self, item):
        run = self.current_project.run_by_id(item.generated_by_run_id)
        payload = dict(run.requested_config or {})
        payload.pop("input_profile", None)
        if run.method == "BioGeoBEARS Model Test":
            model = str(item.metadata.get("model_key", ""))
            if model not in BioGeoBEARSModelTestService.MODEL_NAMES:
                raise ValueError("The comparison result does not identify its BioGeoBEARS model.")
            payload["model_name"] = model
        return payload

    def _register_project_model_comparison(self, result):
        run = self.current_project.run_by_id(self._pending_model_comparison_project_run_id)
        if run is None:
            raise ValueError("The model comparison has no pending project run.")
        run_dir = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
        if getattr(result, "backend", "") == "biogeo-rs":
            snapshot = self.model_comparison_snapshot_service.write(
                result, run_dir / "model_comparison.json", self.current_project.root_path)
            item = self.project_service.register_result_object(
                self.current_project, run.run_id, object_type="model_comparison",
                name="biogeo-rs model comparison %s" % run.started_at.replace("T", " "),
                result_path=snapshot,
                metadata={
                    "backend": "biogeo-rs", "engine_version": result.engine_version,
                    "exe_sha256": result.engine_sha256, "best_model": result.best_model_name,
                    "criterion": result.criterion_used,
                    "effective_model_count": result.effective_model_count,
                    "failed_model_count": result.failed_model_count,
                    "artifact_path": self.project_service.relative_path(
                        self.current_project, run_dir / "biogeo-rs" / "workflow-result"),
                })
            effective = {
                "backend": "biogeo-rs", "engine_version": result.engine_version,
                "exe_sha256": result.engine_sha256,
                "best_model": result.best_model_name,
                "criterion": result.criterion_used,
                "effective_model_count": result.effective_model_count,
                "failed_model_count": result.failed_model_count,
            }
            provenance = {"biogeo_cli": {
                "path": str(self.biogeo_rs_service.cli.executable),
                "sha256": result.engine_sha256, "version": result.engine_version}}
            if result.effective_model_count:
                self.project_service.complete_analysis_run(
                    self.current_project, run.run_id, effective_parameters=effective,
                    generated_config_path=result.generated_config_path,
                    log_paths=result.log_paths, engine=provenance)
            else:
                self.project_service.fail_analysis_run(
                    self.current_project, run.run_id,
                    "No candidate model was eligible; the diagnostic comparison is saved.",
                    effective_parameters=effective,
                    generated_config_path=result.generated_config_path,
                    log_paths=result.log_paths, engine=provenance)
            self._pending_model_comparison_project_run_id = ""
            self._refresh_project_explorer(select_object_id=item.object_id)
            return item
        for row in result.rows:
            if not row.success:
                continue
            model_result = result.model_results[row.model_name]
            model_item = self.project_service.register_result_object(
                self.current_project, run.run_id,
                object_type="reconstruction_result", name="%s result %s" % (row.display_name, run.run_id),
                result_path=row.output_json_path,
                metadata={
                    "method": "BioGeoBEARS", "model_name": row.display_name,
                    "model_key": row.model_name,
                    "area_names": list(model_result.area_order),
                    "model_run_directory": self.project_service.relative_path(self.current_project, row.workdir),
                    "generated_config_path": self.project_service.relative_path(
                        self.current_project, model_result.generated_config_path,
                    ),
                    "effective_parameters": {
                        "model_name": row.model_name, "log_likelihood": row.log_likelihood,
                        "num_params": row.num_params, "sample_size": row.sample_size,
                    },
                },
            )
            result.model_result_object_ids[row.model_name] = model_item.object_id
        snapshot = self.model_comparison_snapshot_service.write(
            result, run_dir / "model_comparison.json", self.current_project.root_path,
        )
        item = self.project_service.register_result_object(
            self.current_project, run.run_id, object_type="model_comparison",
            name="BioGeoBEARS model comparison %s" % run.started_at.replace("T", " "),
            result_path=snapshot,
            metadata={
                "best_model": result.best_model_name, "criterion": result.criterion_used,
                "effective_model_count": result.effective_model_count,
                "failed_model_count": result.failed_model_count,
                "model_result_object_ids": dict(result.model_result_object_ids),
            },
        )
        engine = {
            name: {"path": path, "sha256": self.project_service.sha256(path)}
            for name, path in result.engine_paths.items()
        }
        parameters = {
            "best_model": result.best_model_name, "criterion": result.criterion_used,
            "effective_model_count": result.effective_model_count,
            "failed_model_count": result.failed_model_count,
        }
        if result.effective_model_count:
            self.project_service.complete_analysis_run(
                self.current_project, run.run_id, effective_parameters=parameters,
                generated_config_path=result.generated_config_path, log_paths=result.log_paths, engine=engine,
            )
        else:
            self.project_service.fail_analysis_run(
                self.current_project, run.run_id, "No candidate model completed successfully; see the comparison report.",
                effective_parameters=parameters, generated_config_path=result.generated_config_path,
                log_paths=result.log_paths, engine=engine,
            )
        self._pending_model_comparison_project_run_id = ""
        self._refresh_project_explorer(select_object_id=item.object_id)
        return item

    def _open_project_model_comparison(self, item):
        if self._model_comparison_dialog is not None:
            self._model_comparison_dialog.close()
            self._model_comparison_dialog.deleteLater()
            self._model_comparison_dialog = None
        path = self.project_service.verify_object_path(self.current_project, item)
        result = self.model_comparison_snapshot_service.read(path, self.current_project.root_path)
        for model, identity in result.model_result_object_ids.items():
            child = self.current_project.object_by_id(identity)
            if (child is None or child.object_type != "reconstruction_result"
                    or child.generated_by_run_id != item.generated_by_run_id
                    or child.metadata.get("model_key") != model):
                raise ValueError("The comparison's model result is missing or unrelated: %s" % model)
        self._show_biogeobears_model_test_dialog(result, project_item=item)

    def _fail_pending_project_model_comparison(self, message):
        if self.current_project is not None and self._pending_model_comparison_project_run_id:
            run = self.current_project.run_by_id(self._pending_model_comparison_project_run_id)
            if run is not None and run.method == "biogeo-rs Model Test":
                self._fail_pending_project_series_run(
                    "_pending_model_comparison_project_run_id", message,
                    {"biogeo_cli": str(self.biogeo_rs_service.cli.executable)})
                return
        runner = self.biogeobears_service.runner
        self._fail_pending_project_series_run(
            "_pending_model_comparison_project_run_id", message,
            {"rscript_executable": runner.rscript_path, "biogeobears_wrapper": runner.wrapper_script_path},
        )

    def _project_requested_range_config(self, config_payload):
        requested_config = dict(config_payload or {})
        range_profile = self._range_matrix_profile()
        requested_config["input_profile"] = {
            "mode": str(range_profile.get("mode", "") or ""),
            "preferred_column": str(self.current_selected_trait_column or ""),
            "source_columns": list(range_profile.get("source_columns", []) or []),
            "area_names": list(range_profile.get("area_names", []) or []),
        }
        if self._analysis_input_draft:
            requested_config["input_profile"]["taxon_matching_summary"] = self._analysis_input_draft.get("matching_summary", "")
        return requested_config

    def _begin_project_range_run(self, method, config_payload, pending_attr):
        if self.current_project is None:
            return ""
        inputs = self._analysis_input_draft or self.current_project.active_object_ids
        tree_id = inputs.get("tree", "")
        matrix_id = inputs.get("range_matrix", "")
        if not tree_id or not matrix_id:
            raise ValueError(
                "The active tree and range matrix must both be project objects before running %s."
                % method
            )
        tree_item = self.current_project.object_by_id(tree_id)
        matrix_item = self.current_project.object_by_id(matrix_id)
        if tree_item is None or matrix_item is None:
            raise ValueError("The active project inputs no longer exist in the manifest.")
        self.project_service.verify_object_path(self.current_project, tree_item)
        self.project_service.verify_object_path(self.current_project, matrix_item)
        run = self.project_service.begin_analysis_run(
            self.current_project,
            method,
            [tree_id, matrix_id],
            requested_config=self._project_requested_range_config(config_payload),
        )
        setattr(self, pending_attr, run.run_id)
        self._refresh_project_explorer()
        return run.run_id

    def _begin_project_series_run(self, method, config_payload, pending_attr):
        if self.current_project is None:
            return ""
        inputs = self._analysis_input_draft or self.current_project.active_object_ids
        tree_id = inputs.get("tree", "")
        tree_set_id = inputs.get("tree_set", "")
        matrix_id = inputs.get("range_matrix", "")
        if not tree_id or not tree_set_id or not matrix_id:
            raise ValueError(
                "The active reference tree, tree set, and range matrix must all be "
                "project objects before running %s." % method
            )
        input_ids = [tree_id, tree_set_id, matrix_id]
        for object_id in input_ids:
            item = self.current_project.object_by_id(object_id)
            if item is None:
                raise ValueError("An active project input no longer exists in the manifest.")
            self.project_service.verify_object_path(self.current_project, item)

        requested_config = self._project_requested_range_config(config_payload)
        requested_config["tree_set_profile"] = self._project_tree_set_profile()
        run = self.project_service.begin_analysis_run(
            self.current_project,
            method,
            input_ids,
            requested_config=requested_config,
        )
        setattr(self, pending_attr, run.run_id)
        self._refresh_project_explorer()
        return run.run_id

    def _project_tree_set_profile(self):
        source_positions = {
            id(entry): index
            for index, entry in enumerate(
                list(getattr(self.current_tree_collection, "entries", []) or []),
                start=1,
            )
        }
        selected_indices = [
            source_positions[id(entry)]
            for entry in list(self.current_prepared_tree_entries or [])
            if id(entry) in source_positions
        ]
        return {
            "pre_burnin": int(self.tree_collection_options.pre_burnin),
            "post_burnin": int(self.tree_collection_options.post_burnin),
            "random_sampling": bool(self.tree_collection_options.enable_random_sampling),
            "requested_sample_size": int(self.tree_collection_options.random_sample_size),
            "selected_tree_count": len(self.current_prepared_tree_entries),
            "selected_source_indices": selected_indices,
        }

    def _begin_project_diva_run(self, config):
        return self._begin_project_range_run(
            "DIVA",
            config.to_preset_dict(),
            "_pending_diva_project_run_id",
        )

    def _begin_project_dec_run(self, config):
        return self._begin_project_range_run(
            "DEC",
            config.to_preset_dict(),
            "_pending_dec_project_run_id",
        )

    def _begin_project_sdiva_run(self, config):
        return self._begin_project_series_run(
            "S-DIVA",
            config.to_preset_dict(),
            "_pending_sdiva_project_run_id",
        )

    def _begin_project_sdec_run(self, config):
        return self._begin_project_series_run(
            "S-DEC",
            config.to_preset_dict(),
            "_pending_sdec_project_run_id",
        )

    def _begin_project_biogeobears_run(self, config):
        return self._begin_project_range_run(
            "BioGeoBEARS-%s" % str(config.model_name or "DEC"),
            config.to_preset_dict(),
            "_pending_biogeobears_project_run_id",
        )

    def _begin_project_sbgb_run(self, config):
        return self._begin_project_series_run(
            "S-BioGeoBEARS-%s" % str(config.model_name or "DEC"),
            config.to_preset_dict(),
            "_pending_sbgb_project_run_id",
        )

    def _begin_project_bayarea_run(self, config):
        return self._begin_project_range_run(
            "BayArea-%s" % str(config.model_type or "DISTANCE_NORM"),
            config.to_preset_dict(),
            "_pending_bayarea_project_run_id",
        )

    def _begin_project_bbm_run(self, config):
        return self._begin_project_range_run(
            "BBM",
            config.to_preset_dict(),
            "_pending_bbm_project_run_id",
        )

    def _begin_project_bsm_run(self, config, nummaps, seed, maxtries_per_branch):
        if self.current_project is None:
            return ""
        source_id = str(
            self.current_project.active_object_ids.get("reconstruction_result", "") or ""
        )
        source_item = self.current_project.object_by_id(source_id) if source_id else None
        if (
            source_item is None
            or source_item.object_type != "reconstruction_result"
            or dict(source_item.metadata or {}).get("method") != "BioGeoBEARS"
        ):
            raise ValueError(
                "Select or run a BioGeoBEARS reconstruction result before generating BSM events."
            )
        run = self.project_service.begin_analysis_run(
            self.current_project,
            "BioGeoBEARS-%s-BSM" % str(config.model_name or "DEC"),
            [source_item.object_id],
            requested_config={
                "model_config": dict(config.to_preset_dict()),
                "bsm_nummaps": int(nummaps),
                "bsm_seed": int(seed),
                "bsm_maxtries_per_branch": int(maxtries_per_branch),
            },
        )
        self._pending_bsm_project_run_id = run.run_id
        self._refresh_project_explorer()
        return run.run_id

    def _begin_project_bsm_import(self, source_path):
        if self.current_project is None:
            return ""
        run = self.project_service.begin_analysis_run(
            self.current_project,
            "Import BioGeoBEARS BSM",
            [],
            requested_config={"source_path": str(Path(source_path).resolve())},
        )
        self._pending_bsm_project_run_id = run.run_id
        self._refresh_project_explorer()
        return run.run_id

    def _run_project_trait_method(self, method):
        {
            "corHMM": self.run_corhmm,
            "Discrete Trait Histories": self.run_trait_histories,
            "BayesTraits": self.run_bayestraits,
            "S-BayesTraits": self.run_sbayestraits,
            "phytools": self.run_phytools,
            "ape": self.run_ape,
            "S-phytools": self.run_sphytools,
            "S-ape": self.run_sape,
            "DTT": self.run_dtt,
            "S-DTT": self.run_sdtt,
        }[method]()

    def run_trait_histories(self, _checked=False, *, prepared_config=None):
        self.trait_histories.run(prepared_config)

    def run_corhmm(self, _checked=False, *, prepared_config=None):
        self.corhmm.run(prepared_config)

    def _begin_project_trait_run(self, method, config):
        if self.current_project is None:
            return ""
        config.validate()
        roles = ["tree", "trait_dataset"]
        if method in ("S-BayesTraits", "S-phytools", "S-ape", "S-DTT"):
            roles.insert(1, "tree_set")
            if not self.current_prepared_tree_entries:
                raise ValueError("Prepare a tree set before running %s." % method)
        input_ids = []
        inputs = self._analysis_input_draft or self.current_project.active_object_ids
        for role in roles:
            item = self.current_project.object_by_id(
                inputs.get(role, "")
            )
            if item is None or item.object_type != role:
                raise ValueError("Activate a project %s before running %s." % (role.replace("_", " "), method))
            self.project_service.verify_object_path(self.current_project, item)
            input_ids.append(item.object_id)
        columns = (
            list(config.selected_trait_columns) if method in ("BayesTraits", "S-BayesTraits")
            else list(config.columns) if method == "corHMM"
            else [config.trait_column]
        )
        missing = [column for column in columns if column not in self.current_matrix.state_columns]
        if missing:
            raise ValueError("Trait columns are not present in the active dataset: %s" % ", ".join(missing))
        payload = config.to_preset_dict() if method in ("BayesTraits", "S-BayesTraits") else asdict(config)
        payload["input_profile"] = {
            "mode": "trait",
            "preferred_column": config.trait_column,
            "source_columns": columns,
        }
        if self._analysis_input_draft:
            payload["input_profile"]["taxon_matching_summary"] = self._analysis_input_draft.get("matching_summary", "")
        if "tree_set" in roles:
            payload["tree_set_profile"] = self._project_tree_set_profile()
        run = self.project_service.begin_analysis_run(
            self.current_project, method, input_ids, requested_config=payload,
        )
        self._pending_trait_project_run_id = run.run_id
        self._refresh_project_explorer()
        return run.run_id

    def _project_trait_engine_paths(self, method):
        if method in ("BayesTraits", "S-BayesTraits"):
            return {"bayestraits_executable": self.bayestraits_service.runner.executable_path}
        return {"rscript_executable": self.phytools_service.runner.rscript_path}

    def _register_project_trait_result(self, result):
        run = self.current_project.run_by_id(self._pending_trait_project_run_id)
        if run is None:
            raise ValueError("The trait result has no pending project analysis run.")
        kind = (
            "trait_model_statistics" if self._is_trait_statistics_result(result)
            else "continuous_trait" if type(result).__name__ == "ContinuousTraitResult"
            else "discrete_trait"
        )
        if kind != "trait_model_statistics" and not self._trait_result_has_nodes(result):
            raise ValueError(self._trait_reconstruction_failure_message(result))
        run_dir = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
        configs, logs = self._project_series_run_artifacts(run_dir, result)
        result.run_directory = str(run_dir)
        result.requested_config = deepcopy(run.requested_config)
        result.generated_config_path = configs[0] if configs else ""
        result.log_paths = logs
        result.config = deepcopy(result.config)
        result.engine_paths = {
            name: str(path or "")
            for name, path in self._project_trait_engine_paths(run.method).items()
        }
        stats = dict(getattr(result, "model_statistics", {}) or {})
        if run.method in ("BayesTraits", "S-BayesTraits") and stats.get("executable_path"):
            result.engine_paths["bayestraits_executable"] = stats["executable_path"]
        result.effective_parameters = {
            "model_name": result.model_name,
            "result_kind": kind,
            "trait_columns": list(run.requested_config["input_profile"]["source_columns"]),
            "input_tree_count": int(getattr(result, "input_tree_count", 1)),
            "effective_tree_count": int(getattr(result, "effective_tree_count", 1)),
            "result_node_count": len(getattr(result, "node_results", {}) or {}),
        }
        # Preserve engine-reported values without mixing file paths into the parameter summary.
        for key, value in stats.items():
            if isinstance(value, (bool, int, float)) or key in (
                "analysis_method", "uncertainty_kind", "trait_transform", "r_method",
                "phytools_method", "trait_display_scale", "trait_plot_scale",
                "backend", "backend_version", "R_version", "optimization_status",
                "root_prior_weights", "rate_sampler",
            ):
                result.effective_parameters[key] = value
        snapshot_path = run_dir / "trait_result.json"
        self.trait_result_snapshot_service.write(
            result, snapshot_path, project_root=self.current_project.root_path,
        )
        item = self.project_service.register_result_object(
            self.current_project, run.run_id,
            object_type="trait_result", name="%s result %s" % (result.model_name, run.run_id),
            result_path=snapshot_path,
            metadata=dict(result.effective_parameters, method=run.method),
        )
        engine = {}
        for name, path in result.engine_paths.items():
            engine[name] = {"path": path}
            if name == "bayestraits_executable" and stats.get("executable_sha256"):
                engine[name]["sha256"] = stats["executable_sha256"]
            elif path and Path(path).is_file():
                engine[name]["sha256"] = self.project_service.sha256(path)
        self.project_service.complete_analysis_run(
            self.current_project, run.run_id,
            effective_parameters=result.effective_parameters,
            generated_config_path=result.generated_config_path,
            log_paths=logs, engine=engine,
        )
        self.project_service.set_active_object(self.current_project, "reconstruction_result", item.object_id)
        self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
        self._pending_trait_project_run_id = ""
        self.current_bgb_bsm_event_result = None
        self._current_bsm_project_object_id = ""
        self._remember_project_reconstruction_result(item, result.model_name, result)
        self._refresh_project_explorer(select_object_id=item.object_id)
        return item

    def _load_project_trait_result(self, item):
        run = self.current_project.run_by_id(item.generated_by_run_id)
        if run is None:
            raise ValueError("The trait result's project run is missing.")
        path = self.project_service.verify_object_path(self.current_project, item)
        profile = dict(run.requested_config.get("input_profile", {}) or {})
        columns = list(profile.get("source_columns", []) or [])
        if self.current_tree is None or self.current_matrix is None:
            raise ValueError("The trait result's tree and dataset are not active.")
        if not columns or any(column not in self.current_matrix.state_columns for column in columns):
            raise ValueError("The recorded trait columns cannot be restored.")
        cached = self._project_reconstruction_result_cache.get(item.object_id)
        if cached is not None:
            return cached["result"]
        result = self.trait_result_snapshot_service.read(
            path, reference_tree=self.current_tree, project_root=self.current_project.root_path,
        )
        config = result.config
        config.validate()
        config_attr = {
            "corHMM": "current_corhmm_config",
            "BayesTraits": "current_bayestraits_config", "phytools": "current_phytools_config",
            "S-BayesTraits": "current_sbayestraits_config",
            "ape": "current_ape_config", "S-phytools": "current_sphytools_config", "S-ape": "current_sape_config",
        }[run.method]
        setattr(self, config_attr, deepcopy(config))
        if not self._is_trait_statistics_result(result) and not self._trait_result_has_nodes(result):
            raise ValueError(self._trait_reconstruction_failure_message(result))
        self._remember_project_reconstruction_result(item, result.model_name, result)
        self._update_analysis_feedback(result.model_name, result)
        return result

    def _fail_pending_project_trait_run(self, message):
        if self.current_project is None or not self._pending_trait_project_run_id:
            return
        run = self.current_project.run_by_id(self._pending_trait_project_run_id)
        paths = self._project_trait_engine_paths(run.method)
        if run.method in ("BayesTraits", "S-BayesTraits"):
            from infrastructure.bayestraits.bayestraits_runner import recorded_bayestraits_engines
            run_dir = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
            engines = recorded_bayestraits_engines(run_dir)
            if not engines and paths.get("bayestraits_executable"):
                engines["configured_bayestraits_executable"] = {"path": str(paths["bayestraits_executable"])}
            self._fail_pending_project_series_run("_pending_trait_project_run_id", message, {}, engine_record=engines)
            return
        self._fail_pending_project_series_run(
            "_pending_trait_project_run_id", message, paths,
        )

    def _register_project_diva_result(self, result):
        if self.current_project is None or not self._pending_diva_project_run_id:
            return None
        run_id = self._pending_diva_project_run_id
        artifacts = result.artifacts
        metadata = {
            "method": "DIVA",
            "area_names": list(getattr(result, "area_order", []) or []),
            "tree_name": str(getattr(result.dataset, "tree_name", "t1") or "t1"),
            "distribution_name": str(
                getattr(result.dataset, "distribution_name", "d1") or "d1"
            ),
            "wrapper_path": self.project_service.relative_path(
                self.current_project,
                artifacts.wrapper_file,
            ) if artifacts.wrapper_file else "",
            "return_code": int(artifacts.return_code),
        }
        item = self.project_service.register_result_object(
            self.current_project,
            run_id,
            object_type="reconstruction_result",
            name="DIVA result %s" % run_id,
            result_path=artifacts.console_log,
            metadata=metadata,
        )
        engine_text = str(getattr(result, "engine_path", "") or "")
        engine_record = {"path": engine_text}
        if engine_text and Path(engine_text).is_file():
            engine_record["sha256"] = self.project_service.sha256(engine_text)
        self.project_service.complete_analysis_run(
            self.current_project,
            run_id,
            effective_parameters=dict(getattr(result, "effective_parameters", {}) or {}),
            generated_config_path=artifacts.batch_file,
            log_paths=[artifacts.console_log, artifacts.wrapper_file],
            engine=engine_record,
        )
        self.project_service.set_active_object(
            self.current_project,
            "reconstruction_result",
            item.object_id,
        )
        self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
        self._pending_diva_project_run_id = ""
        self._refresh_project_explorer(select_object_id=item.object_id)
        return item

    def _register_project_dec_result(self, result):
        if self.current_project is None or not self._pending_dec_project_run_id:
            return None
        run_id = self._pending_dec_project_run_id
        metadata = {
            "method": "DEC",
            "area_names": list(getattr(result, "area_order", []) or []),
            "nodes_tree_path": self.project_service.relative_path(
                self.current_project,
                result.nodes_tree_path,
            ),
            "nodes_tree_sha256": self.project_service.sha256(result.nodes_tree_path),
        }
        item = self.project_service.register_result_object(
            self.current_project,
            run_id,
            object_type="reconstruction_result",
            name="DEC result %s" % run_id,
            result_path=result.results_json_path,
            metadata=metadata,
        )
        engine_text = str(getattr(result, "engine_path", "") or "")
        engine_path = Path(engine_text) if engine_text else None
        engine_record = {"path": engine_text}
        if engine_path is not None and engine_path.is_file():
            engine_record["sha256"] = self.project_service.sha256(engine_path)
        self.project_service.complete_analysis_run(
            self.current_project,
            run_id,
            effective_parameters=dict(getattr(result, "effective_parameters", {}) or {}),
            generated_config_path=str(getattr(result, "generated_config_path", "") or ""),
            log_paths=[str(getattr(result, "log_path", "") or "")],
            engine=engine_record,
        )
        self.project_service.set_active_object(
            self.current_project,
            "reconstruction_result",
            item.object_id,
        )
        self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
        self._pending_dec_project_run_id = ""
        self._refresh_project_explorer(select_object_id=item.object_id)
        return item

    def _register_project_biogeobears_result(self, result):
        if self.current_project is None or not self._pending_biogeobears_project_run_id:
            return None
        run_id = self._pending_biogeobears_project_run_id
        metadata = {
            "method": "BioGeoBEARS",
            "model_name": str(getattr(result, "model_name", "BioGeoBEARS") or "BioGeoBEARS"),
            "area_names": list(getattr(result, "area_order", []) or []),
        }
        item = self.project_service.register_result_object(
            self.current_project,
            run_id,
            object_type="reconstruction_result",
            name="%s result %s" % (metadata["model_name"], run_id),
            result_path=result.results_json_path,
            metadata=metadata,
        )
        engine_record = {}
        for name, path_text in dict(getattr(result, "engine_paths", {}) or {}).items():
            text = str(path_text or "")
            record = {"path": text}
            if text and Path(text).is_file():
                record["sha256"] = self.project_service.sha256(text)
            engine_record[str(name)] = record
        self.project_service.complete_analysis_run(
            self.current_project,
            run_id,
            effective_parameters=dict(getattr(result, "effective_parameters", {}) or {}),
            generated_config_path=str(getattr(result, "generated_config_path", "") or ""),
            log_paths=list(getattr(result, "log_paths", []) or []),
            engine=engine_record,
        )
        self.project_service.set_active_object(
            self.current_project,
            "reconstruction_result",
            item.object_id,
        )
        self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
        self._pending_biogeobears_project_run_id = ""
        self._refresh_project_explorer(select_object_id=item.object_id)
        return item

    def _register_project_series_result(
        self,
        result,
        *,
        method,
        pending_attr,
        snapshot_name,
        engine_paths,
    ):
        if self.current_project is None:
            return None
        run_id = str(getattr(self, pending_attr, "") or "")
        if not run_id:
            return None
        run = self.current_project.run_by_id(run_id)
        if run is None:
            raise ValueError("The pending %s project run is missing." % method)
        run_dir = self.project_service.resolve_relative_path(
            self.current_project,
            run.run_directory,
        )
        snapshot_path = run_dir / snapshot_name
        self.biogeographic_result_snapshot_service.write(
            result,
            snapshot_path,
            project_root=self.current_project.root_path,
        )
        metadata = {
            "method": method,
            "model_name": str(getattr(result, "model_name", method) or method),
            "area_names": list(getattr(result, "area_order", []) or []),
            "node_count": len(dict(getattr(result, "node_results", {}) or {})),
            "input_tree_count": int(getattr(result, "input_tree_count", 0) or 0),
            "effective_tree_count": int(getattr(result, "effective_tree_count", 0) or 0),
            "snapshot_format": self.biogeographic_result_snapshot_service.FORMAT,
        }
        item = self.project_service.register_result_object(
            self.current_project,
            run_id,
            object_type="reconstruction_result",
            name="%s result %s" % (metadata["model_name"], run_id),
            result_path=snapshot_path,
            metadata=metadata,
        )

        config_candidates, logs = self._project_series_run_artifacts(
            run_dir,
            result=result,
        )

        engine_record = {}
        for name, value in dict(engine_paths or {}).items():
            text = str(value or "")
            record = {"path": text}
            if text and Path(text).is_file():
                record["sha256"] = self.project_service.sha256(text)
            engine_record[str(name)] = record
        effective = dict(getattr(result, "model_statistics", {}) or {})
        if method == "S-biogeo-rs" and "biogeo_cli" in engine_record:
            engine_record["biogeo_cli"]["version"] = effective.get("engine_version", "")
        effective.update(
            {
                "input_tree_count": int(getattr(result, "input_tree_count", 0) or 0),
                "effective_tree_count": int(getattr(result, "effective_tree_count", 0) or 0),
                "failed_tree_count": int(getattr(result, "failed_tree_count", 0) or 0),
                "unmatched_tree_count": int(getattr(result, "unmatched_tree_count", 0) or 0),
                "unmatched_clade_count": int(getattr(result, "unmatched_clade_count", 0) or 0),
                "result_node_count": len(dict(getattr(result, "node_results", {}) or {})),
            }
        )
        self.project_service.complete_analysis_run(
            self.current_project,
            run_id,
            effective_parameters=effective,
            generated_config_path=(str(config_candidates[0]) if config_candidates else ""),
            log_paths=logs,
            engine=engine_record,
        )
        self.project_service.set_active_object(
            self.current_project,
            "reconstruction_result",
            item.object_id,
        )
        self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
        setattr(self, pending_attr, "")
        self._refresh_project_explorer(select_object_id=item.object_id)
        return item

    def _project_series_run_artifacts(self, run_dir, result=None):
        config_names = {
            "series-request.json",
            "sdiva_config.txt", "run.conf", "areas.json", "run_config.json",
            "trait.ini", "trait_estimate_nodes.ini", "trait_save_models.ini", "phytools_manifest.json",
            "model_comparison_manifest.json",
            "dtt_request.json", "request.json", "dtt_plot_request.json",
        }
        config_candidates = []
        log_candidates = []
        if result is not None:
            config_path = Path(str(getattr(result, "config_path", "") or ""))
            if config_path.is_file():
                config_candidates.append(config_path)
            for value in (
                getattr(result, "analysis_log_path", ""),
                getattr(result, "console_log", ""),
                getattr(result, "output_log_path", ""),
            ):
                path = Path(str(value or ""))
                if path.is_file():
                    log_candidates.append(path)
        for path in Path(run_dir).rglob("*"):
            if not path.is_file():
                continue
            if path.name in config_names:
                config_candidates.append(path)
            if path.suffix.lower() == ".log":
                log_candidates.append(path)
        configs = list(dict.fromkeys(str(path.resolve()) for path in config_candidates))
        logs = list(dict.fromkeys(str(path.resolve()) for path in log_candidates))
        return configs, logs

    def _register_project_sdiva_result(self, result):
        if self.current_project is None or not self._pending_sdiva_project_run_id:
            return None
        return self._register_project_series_result(
            result,
            method="S-DIVA",
            pending_attr="_pending_sdiva_project_run_id",
            snapshot_name="sdiva_result.json",
            engine_paths={"diva_executable": self.sdiva_service.diva_exe_path},
        )

    def _register_project_sdec_result(self, result):
        if self.current_project is None or not self._pending_sdec_project_run_id:
            return None
        return self._register_project_series_result(
            result,
            method="S-DEC",
            pending_attr="_pending_sdec_project_run_id",
            snapshot_name="sdec_result.json",
            engine_paths={
                "lagrange_ng_executable": self.dec_service.runner.resolve_engine_path()
            },
        )

    def _register_project_sbgb_result(self, result):
        if self.current_project is None or not self._pending_sbgb_project_run_id:
            return None
        runner = self.biogeobears_service.runner
        return self._register_project_series_result(
            result,
            method="S-BioGeoBEARS",
            pending_attr="_pending_sbgb_project_run_id",
            snapshot_name="sbgb_result.json",
            engine_paths={
                "rscript_executable": runner.resolve_rscript_path(),
                "biogeobears_wrapper": runner.resolve_wrapper_script_path(),
            },
        )

    def _register_project_snapshot_result(
        self,
        result,
        *,
        method,
        pending_attr,
        snapshot_name,
        manifest_name,
        engine_path,
    ):
        if self.current_project is None:
            return None
        run_id = str(getattr(self, pending_attr, "") or "")
        if not run_id:
            return None
        run = self.current_project.run_by_id(run_id)
        if run is None:
            raise ValueError("The pending %s project run is missing." % method)
        run_dir = self.project_service.resolve_relative_path(
            self.current_project,
            run.run_directory,
        )
        snapshot_path = run_dir / snapshot_name
        self.biogeographic_result_snapshot_service.write(
            result,
            snapshot_path,
            project_root=self.current_project.root_path,
        )
        statistics = dict(getattr(result, "model_statistics", {}) or {})
        metadata = {
            "method": method,
            "model_name": str(getattr(result, "model_name", method) or method),
            "area_names": list(getattr(result, "area_order", []) or []),
            "node_count": len(dict(getattr(result, "node_results", {}) or {})),
            "snapshot_format": self.biogeographic_result_snapshot_service.FORMAT,
        }
        if method == "BayArea":
            metadata["model_type"] = str(
                statistics.get("bayarea_model_type", "") or ""
            )
        item = self.project_service.register_result_object(
            self.current_project,
            run_id,
            object_type="reconstruction_result",
            name="%s result %s" % (method, run_id),
            result_path=snapshot_path,
            metadata=metadata,
        )
        manifests = sorted(run_dir.rglob(manifest_name))
        logs = sorted(path for path in run_dir.rglob("*.log") if path.is_file())
        engine_text = str(engine_path or "")
        engine_record = {"path": engine_text}
        if engine_text and Path(engine_text).is_file():
            engine_record["sha256"] = self.project_service.sha256(engine_text)
        self.project_service.complete_analysis_run(
            self.current_project,
            run_id,
            effective_parameters=self._project_result_effective_summary(
                result,
                method,
            ),
            generated_config_path=str(manifests[0]) if manifests else "",
            log_paths=[str(path) for path in logs],
            engine=engine_record,
        )
        self.project_service.set_active_object(
            self.current_project,
            "reconstruction_result",
            item.object_id,
        )
        self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
        setattr(self, pending_attr, "")
        self._refresh_project_explorer(select_object_id=item.object_id)
        return item

    def _project_result_effective_summary(self, result, method):
        statistics = dict(getattr(result, "model_statistics", {}) or {})
        if method == "BayArea":
            keys = (
                "model_name",
                "bayarea_model_type",
                "chain_length",
                "sample_frequency",
                "burnin",
                "sampled_lnL_count",
                "last_lnL",
                "seed",
                "bayarea_chain_count",
                "bayarea_chain_seeds",
                "bayarea_split_rhat",
                "bayarea_trace_diagnostics",
                "bayarea_trace_diagnostics_by_chain",
                "bayarea_last_gain",
                "bayarea_last_loss",
                "bayarea_last_num_gain",
                "bayarea_last_num_loss",
                "bayarea_max_num_gain",
                "bayarea_max_num_loss",
            )
        else:
            keys = (
                "model_name",
                "chain_length",
                "sample_frequency",
                "discard_samples",
                "chains",
                "temperature",
                "selected_node_count",
                "output_node_count",
                "node_count",
            )
        effective = {
            key: statistics[key]
            for key in keys
            if key in statistics
        }
        if method == "BBM" and statistics.get("sample_accounting"):
            effective["sample_accounting"] = list(
                dict(statistics["sample_accounting"]).values()
            )
        effective["result_node_count"] = len(
            dict(getattr(result, "node_results", {}) or {})
        )
        return effective

    def _register_project_bayarea_result(self, result):
        if self.current_project is None or not self._pending_bayarea_project_run_id:
            return None
        return self._register_project_snapshot_result(
            result,
            method="BayArea",
            pending_attr="_pending_bayarea_project_run_id",
            snapshot_name="bayarea_result.json",
            manifest_name="bayarea_manifest.json",
            engine_path=self.bayarea_service.runner.resolve_executable_path(),
        )

    def _register_project_bbm_result(self, result):
        if self.current_project is None or not self._pending_bbm_project_run_id:
            return None
        return self._register_project_snapshot_result(
            result,
            method="BBM",
            pending_attr="_pending_bbm_project_run_id",
            snapshot_name="bbm_result.json",
            manifest_name="bbm_manifest.json",
            engine_path=self.bbm_service.runner.resolve_executable_path(),
        )

    def _register_project_bsm_result(self, result):
        if self.current_project is None or not self._pending_bsm_project_run_id:
            return None
        run_id = self._pending_bsm_project_run_id
        run = self.current_project.run_by_id(run_id)
        source_id = ""
        for object_id in list(run.input_object_ids or []):
            candidate = self.current_project.object_by_id(object_id)
            if candidate is not None and candidate.object_type == "reconstruction_result":
                source_id = candidate.object_id
                break
        index_path = Path(str(getattr(result, "result_index_path", "") or ""))
        if not index_path.is_file():
            index_path = Path(
                str(dict(getattr(result, "summary", {}) or {}).get("load_index_path", "") or "")
            )
        if not index_path.is_file():
            raise FileNotFoundError("BioGeoBEARS BSM event index was not created.")
        bsm_directory = index_path.parent
        summary = dict(getattr(result, "summary", {}) or {})
        source_output_path = Path(
            str(getattr(result, "source_output_json_path", "") or "")
        )
        source_output_relative = ""
        if source_output_path.is_file():
            source_output_relative = self.project_service.relative_path(
                self.current_project,
                source_output_path,
            )
        source_paths = self.biogeobears_service.bsm_provenance_source_paths(
            bsm_directory,
            output_json_path=(source_output_path if source_output_path.is_file() else None),
        )
        metadata = {
            "method": "BioGeoBEARS-BSM",
            "source_reconstruction_object_id": source_id,
            "source_usage": (
                "imported_existing_result"
                if str(run.method).startswith("Import ")
                else "configuration_and_inputs_refit_before_bsm"
            ),
            "source_model_name": str(
                getattr(result, "source_model_name", "BioGeoBEARS") or "BioGeoBEARS"
            ),
            "bsm_directory": self.project_service.relative_path(
                self.current_project,
                bsm_directory,
            ),
            "source_output_json_path": source_output_relative,
            "source_file_manifest": self.project_service.build_file_manifest(
                self.current_project,
                source_paths,
            ),
            "nummaps": int(summary.get("nummaps", 0) or 0),
            "event_rows": int(summary.get("ana_rows", 0) or 0)
            + int(summary.get("clado_rows", 0) or 0),
            "area_names": list(summary.get("area_names", []) or []),
        }
        item = self.project_service.register_result_object(
            self.current_project,
            run_id,
            object_type="bsm_event_set",
            name="%s BSM events %s" % (metadata["source_model_name"], run_id),
            result_path=index_path,
            metadata=metadata,
        )
        engine_record = {}
        for name, path_text in dict(getattr(result, "engine_paths", {}) or {}).items():
            text = str(path_text or "")
            record = {"path": text}
            if text and Path(text).is_file():
                record["sha256"] = self.project_service.sha256(text)
            engine_record[str(name)] = record
        self.project_service.complete_analysis_run(
            self.current_project,
            run_id,
            effective_parameters=dict(getattr(result, "effective_parameters", {}) or {}),
            generated_config_path=str(
                getattr(result, "generated_config_path", "") or ""
            ),
            log_paths=list(getattr(result, "log_paths", []) or []),
            engine=engine_record,
        )
        self.project_service.set_active_object(
            self.current_project,
            "bsm_event_set",
            item.object_id,
        )
        self._current_bsm_project_object_id = item.object_id
        self._pending_bsm_project_run_id = ""
        self._refresh_project_explorer(select_object_id=item.object_id)
        return item

    def _register_project_bsm_network_layout(
        self,
        payload,
        source_bsm_object_id,
        source_range_object_id=None,
        source_area_object_id=None,
        preview_widget=None,
    ):
        if self.current_project is None:
            return None
        source_item = self.current_project.object_by_id(str(source_bsm_object_id or ""))
        if source_item is None or source_item.object_type not in ("bsm_event_set", "biogeo_rs_bsm", "biogeo_rs_sources"):
            QMessageBox.critical(
                self,
                "Save Layout Failed",
                "The source BSM event set is no longer available in this project.",
            )
            return None
        run = None
        try:
            BSMNetworkMapEditorDialog.validate_layout_payload(payload)
            if str(payload.get("format", "") or "") != BSMNetworkMapEditorDialog.LAYOUT_FORMAT:
                raise ValueError("The editor did not produce a RASP5 BSM network layout.")
            requested = {
                "layout_mode": str(payload.get("layout_mode", "auto") or "auto"),
                "projection": str(payload.get("projection", "equirectangular") or "equirectangular"),
                "controls": dict(payload.get("controls", {}) or {}),
            }
            if source_range_object_id is None and source_area_object_id is None:
                _source_run, range_item, area_item = self._project_bsm_visualization_objects(
                    source_item
                )
            else:
                _source_run, range_item, area_item = self._project_bsm_visualization_objects(
                    source_item,
                    range_object_id=str(source_range_object_id or ""),
                    area_object_id=str(source_area_object_id or ""),
                )
            resolved_mode = str(
                payload.get("resolved_layout_mode", payload.get("layout_mode", "auto"))
                or "auto"
            )
            if resolved_mode == "map" and area_item is None:
                raise ValueError(
                    "A map layout can only be saved to the project when its area definition is a project object."
                )
            input_object_ids = [source_item.object_id]
            if range_item is not None:
                input_object_ids.append(range_item.object_id)
            if area_item is not None:
                input_object_ids.append(area_item.object_id)
            run = self.project_service.begin_analysis_run(
                self.current_project,
                "BSM network layout",
                input_object_ids,
                requested_config=requested,
            )
            layout_dir = Path(self.current_project.root_path) / "derived" / "bsm_network_layouts"
            layout_dir.mkdir(parents=True, exist_ok=True)
            layout_path = layout_dir / (run.run_id + ".bsm-network-layout.json")
            layout_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            network_ref = dict(payload.get("network_ref", {}) or {})
            edge_count = len(dict(payload.get("edges", {}) or {}))
            item = self.project_service.register_result_object(
                self.current_project,
                run.run_id,
                object_type="bsm_network_layout",
                name="BSM network layout %s" % run.started_at.replace("T", " "),
                result_path=layout_path,
                metadata={
                    "source_bsm_object_id": source_item.object_id,
                    "source_bsm_event_set_object_id": (
                        source_item.object_id if source_item.object_type == "bsm_event_set" else ""),
                    "source_range_matrix_object_id": (
                        range_item.object_id if range_item is not None else ""
                    ),
                    "source_area_definition_object_id": (
                        area_item.object_id if area_item is not None else ""
                    ),
                    "layout_mode": str(payload.get("layout_mode", "auto") or "auto"),
                    "resolved_layout_mode": resolved_mode,
                    "projection": str(payload.get("projection", "equirectangular") or "equirectangular"),
                    "edge_count": edge_count,
                    "nummaps": network_ref.get("nummaps", ""),
                    "layout_format": BSMNetworkMapEditorDialog.LAYOUT_FORMAT,
                    "layout_version": int(payload.get("version", 1) or 1),
                },
            )
            if preview_widget is not None:
                self._save_project_figure_preview(item, preview_widget)
            self.project_service.complete_analysis_run(
                self.current_project,
                run.run_id,
                effective_parameters={
                    "resolved_layout_mode": resolved_mode,
                    "projection": str(payload.get("projection", "equirectangular") or "equirectangular"),
                    "edge_count": edge_count,
                },
            )
        except Exception as exc:
            if run is not None and run.status == "running":
                self._record_project_run_failure(
                    self.current_project,
                    run.run_id,
                    str(exc),
                )
            QMessageBox.critical(self, "Save Layout Failed", str(exc))
            return None
        self._refresh_project_explorer(select_object_id=item.object_id)
        self._set_status_message("Saved BSM network layout to the current project.")
        return item

    def _record_project_run_failure(self, project, run_id, message, **metadata):
        try:
            return self.project_service.fail_analysis_run(project, run_id, message, **metadata)
        except OSError as exc:
            QMessageBox.critical(
                self, "Cannot Save Failure Record",
                "The task failed, and its failure record could not be fully saved. "
                "The failure remains visible in this session. Check free disk space "
                "and write permission, then use File > Save Project to save the "
                "project state. Separate run files may remain incomplete.\n\n"
                "Task error: %s\n\nSave error: %s" % (message, exc),
            )
            return None

    def _fail_pending_project_diva_run(self, message):
        if self.current_project is None or not self._pending_diva_project_run_id:
            return
        run = self.current_project.run_by_id(self._pending_diva_project_run_id)
        run_dir = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
        batch_path = run_dir / "t1_d1.diva.txt"
        wrapper_path = run_dir / "t1_d1.diva.wrapper.txt"
        log_path = run_dir / "t1_d1.diva.console.log"
        engine_path = Path(self.diva_service.diva_exe_path)
        engine_record = {"path": str(engine_path)}
        if engine_path.is_file():
            engine_record["sha256"] = self.project_service.sha256(engine_path)
        self._record_project_run_failure(
            self.current_project,
            self._pending_diva_project_run_id,
            message,
            generated_config_path=str(batch_path) if batch_path.is_file() else "",
            log_paths=[str(path) for path in (log_path, wrapper_path) if path.is_file()],
            engine=engine_record,
        )
        self._pending_diva_project_run_id = ""
        self._refresh_project_explorer()

    def _fail_pending_project_dec_run(self, message):
        if self.current_project is None or not self._pending_dec_project_run_id:
            return
        run = self.current_project.run_by_id(self._pending_dec_project_run_id)
        run_dir = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
        config_path = run_dir / "run.conf"
        log_path = run_dir / "lagrange.log"
        engine_text = str(self.dec_service.runner.resolve_engine_path())
        engine_path = Path(engine_text)
        engine_record = {"path": engine_text}
        if engine_path.is_file():
            engine_record["sha256"] = self.project_service.sha256(engine_path)
        self._record_project_run_failure(
            self.current_project,
            self._pending_dec_project_run_id,
            message,
            generated_config_path=str(config_path) if config_path.is_file() else "",
            log_paths=[str(log_path)] if log_path.is_file() else [],
            engine=engine_record,
        )
        self._pending_dec_project_run_id = ""
        self._refresh_project_explorer()

    def _fail_pending_project_biogeobears_run(self, message):
        if self.current_project is None or not self._pending_biogeobears_project_run_id:
            return
        run = self.current_project.run_by_id(self._pending_biogeobears_project_run_id)
        run_dir = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
        config_path = run_dir / "areas.json"
        log_paths = [
            str(path)
            for path in (run_dir / "bgb_stdout.log", run_dir / "bgb_stderr.log")
            if path.is_file()
        ]
        engine_record = {}
        for name, resolver in (
            ("rscript", self.biogeobears_service.runner.resolve_rscript_path),
            ("wrapper", self.biogeobears_service.runner.resolve_wrapper_script_path),
        ):
            try:
                path = Path(resolver())
            except Exception:
                continue
            record = {"path": str(path)}
            if path.is_file():
                record["sha256"] = self.project_service.sha256(path)
            engine_record[name] = record
        self._record_project_run_failure(
            self.current_project,
            self._pending_biogeobears_project_run_id,
            message,
            generated_config_path=str(config_path) if config_path.is_file() else "",
            log_paths=log_paths,
            engine=engine_record,
        )
        self._pending_biogeobears_project_run_id = ""
        self._refresh_project_explorer()

    def _fail_pending_project_series_run(self, pending_attr, message, engine_paths, engine_record=None):
        if self.current_project is None:
            return
        run_id = str(getattr(self, pending_attr, "") or "")
        if not run_id:
            return
        run = self.current_project.run_by_id(run_id)
        run_dir = self.project_service.resolve_relative_path(
            self.current_project,
            run.run_directory,
        )
        config_candidates, logs = self._project_series_run_artifacts(run_dir)
        engine_record = dict(engine_record or {})
        for name, value in dict(engine_paths or {}).items():
            text = str(value or "")
            record = {"path": text}
            if text and Path(text).is_file():
                record["sha256"] = self.project_service.sha256(text)
            engine_record[str(name)] = record
        self._record_project_run_failure(
            self.current_project,
            run_id,
            message,
            generated_config_path=(str(config_candidates[0]) if config_candidates else ""),
            log_paths=logs,
            engine=engine_record,
        )
        setattr(self, pending_attr, "")
        self._refresh_project_explorer()

    def _fail_pending_project_sdiva_run(self, message):
        self._fail_pending_project_series_run(
            "_pending_sdiva_project_run_id",
            message,
            {"diva_executable": self.sdiva_service.diva_exe_path},
        )

    def _fail_pending_project_sdec_run(self, message):
        self._fail_pending_project_series_run(
            "_pending_sdec_project_run_id",
            message,
            {"lagrange_ng_executable": self.dec_service.runner.resolve_engine_path()},
        )

    def _fail_pending_project_sbgb_run(self, message):
        runner = self.biogeobears_service.runner
        self._fail_pending_project_series_run(
            "_pending_sbgb_project_run_id",
            message,
            {
                "rscript_executable": runner.resolve_rscript_path(),
                "biogeobears_wrapper": runner.resolve_wrapper_script_path(),
            },
        )

    def _fail_pending_project_bsm_run(self, message):
        if self.current_project is None or not self._pending_bsm_project_run_id:
            return
        run = self.current_project.run_by_id(self._pending_bsm_project_run_id)
        run_dir = self.project_service.resolve_relative_path(
            self.current_project,
            run.run_directory,
        )
        config_path = run_dir / "areas.json"
        log_paths = [
            str(path)
            for path in (run_dir / "bgb_stdout.log", run_dir / "bgb_stderr.log")
            if path.is_file()
        ]
        engine_record = {}
        for name, resolver in (
            ("rscript", self.biogeobears_service.runner.resolve_rscript_path),
            ("wrapper", self.biogeobears_service.runner.resolve_wrapper_script_path),
        ):
            try:
                path = Path(resolver())
            except Exception:
                continue
            record = {"path": str(path)}
            if path.is_file():
                record["sha256"] = self.project_service.sha256(path)
            engine_record[name] = record
        self._record_project_run_failure(
            self.current_project,
            self._pending_bsm_project_run_id,
            message,
            generated_config_path=str(config_path) if config_path.is_file() else "",
            log_paths=log_paths,
            engine=engine_record,
        )
        self._pending_bsm_project_run_id = ""
        self._refresh_project_explorer()

    def _fail_pending_project_external_range_run(
        self,
        pending_attr,
        message,
        manifest_name,
        engine_path,
    ):
        if self.current_project is None:
            return
        run_id = str(getattr(self, pending_attr, "") or "")
        if not run_id:
            return
        run = self.current_project.run_by_id(run_id)
        run_dir = self.project_service.resolve_relative_path(
            self.current_project,
            run.run_directory,
        )
        manifests = sorted(run_dir.rglob(manifest_name))
        logs = sorted(path for path in run_dir.rglob("*.log") if path.is_file())
        engine_text = str(engine_path or "")
        engine_record = {"path": engine_text}
        if engine_text and Path(engine_text).is_file():
            engine_record["sha256"] = self.project_service.sha256(engine_text)
        self._record_project_run_failure(
            self.current_project,
            run_id,
            message,
            generated_config_path=str(manifests[0]) if manifests else "",
            log_paths=[str(path) for path in logs],
            engine=engine_record,
        )
        setattr(self, pending_attr, "")
        self._refresh_project_explorer()

    def _fail_pending_project_bayarea_run(self, message):
        if self.current_project is None or not self._pending_bayarea_project_run_id:
            return
        self._fail_pending_project_external_range_run(
            "_pending_bayarea_project_run_id",
            message,
            "bayarea_manifest.json",
            self.bayarea_service.runner.resolve_executable_path(),
        )

    def _fail_pending_project_bbm_run(self, message):
        if self.current_project is None or not self._pending_bbm_project_run_id:
            return
        self._fail_pending_project_external_range_run(
            "_pending_bbm_project_run_id",
            message,
            "bbm_manifest.json",
            self.bbm_service.runner.resolve_executable_path(),
        )

    def append_run_log(self, text=""):
        if not hasattr(self, "run_log_box") or self.run_log_box is None:
            return
        value = str(text or "")
        self.run_log_box.moveCursor(QTextCursor.End)
        if self.current_project is not None and self._logging_run_id:
            run = self.current_project.run_by_id(self._logging_run_id)
            if run is not None:
                path = self.project_service.resolve_relative_path(self.current_project, run.run_directory) / "rasp.log"
                try:
                    with path.open("a", encoding="utf-8") as stream:
                        stream.write(value + "\n")
                except OSError as exc:
                    if not self._run_log_write_error:
                        self._run_log_write_error = "%s\n%s" % (path, exc)
                        self.run_log_box.insertPlainText(
                            "WARNING: Cannot write the run log. Some lines will only "
                            "be available in Application Log.\n%s\n" % self._run_log_write_error)
                    self._set_status_message("Cannot write the run log. See View > Application Log.")
        self.run_log_box.insertPlainText(value + "\n")
        self.run_log_box.moveCursor(QTextCursor.End)

    def append_run_section(self, title):
        label = str(title or "").strip()
        if not label:
            return
        self.append_run_log("")
        self.append_run_log("*******************************************")
        self.append_run_log("*%s*" % label)
        self.append_run_log("*******************************************")

    def _current_timestamp(self):
        from datetime import datetime
        return datetime.now().strftime("%Y/%m/%d %H:%M:%S")

    def _run_ui_task(
        self,
        *,
        progress_text,
        done_text,
        error_progress_text,
        error_title,
        task,
    ):
        self._set_task_run()
        try:
            self.append_run_log(progress_text + " ...")
            self.progress_panel.set_progress(10, progress_text)
            if task() is False:
                self.progress_panel.set_idle("Import cancelled")
                self.append_run_log("Import cancelled.")
                return False
            self.append_run_log(done_text)
            self.progress_panel.set_done(done_text)
            return True
        except Exception as exc:
            self.append_run_log(error_progress_text + ": " + str(exc))
            self.progress_panel.set_error(error_progress_text)
            QMessageBox.critical(self, error_title, str(exc))

    def _set_center_info(self, text):
        self.center_info.setPlainText(text or "")

    def _set_status_message(self, text):
        if self.progress_panel.activity == "running" and text == self.progress_panel.message:
            return
        self.statusBar().showMessage(text or "", 5000)

    def _clear_analysis_results(
            self,
            clear_diva=True,
            clear_sdiva=True,
            clear_dec=True,
            clear_sdec=True,
            clear_biogeobears=True,
            clear_trait=True,
    ):
        if clear_diva:
            self.current_result = None

        if clear_sdiva:
            self.current_sdiva_result = None

        if clear_dec:
            self.current_dec_result = None

        if clear_sdec:
            self.current_sdec_result = None

        if clear_biogeobears:
            self.current_biogeobears_result = None
            self.current_bgb_bsm_event_result = None
            self._current_bsm_project_object_id = ""
        if clear_trait:
            self.current_trait_result = None
            if self.current_trait_statistics_dialog is not None:
                self.current_trait_statistics_dialog.close()
                self.current_trait_statistics_dialog = None

        if self.current_method_name == "S-DIVA" and self.current_sdiva_result is None:
            self.current_method_name = "DIVA"

        if self.current_method_name == "DEC" and self.current_dec_result is None:
            self.current_method_name = "DIVA"

        if self.current_method_name == "S-DEC" and self.current_sdec_result is None:
            self.current_method_name = "DIVA"

        if self._is_biogeobears_method(self.current_method_name) and self.current_biogeobears_result is None:
            self.current_method_name = "DIVA"
        if self._is_trait_method(self.current_method_name) and self.current_trait_result is None:
            self.current_method_name = "DIVA"

    def _is_biogeobears_method(self, method_name):
        text = str(method_name or "")
        return (
            text.startswith("BioGeoBEARS")
            or text.startswith("S-BioGeoBEARS")
            or text.startswith("S-biogeo-rs")
            or text.startswith("BayArea")
            or text.startswith("BBM")
        )

    def _is_trait_method(self, method_name):
        text = str(method_name or "")
        return (
            text.startswith("BayesTraits")
            or text.startswith("S-BayesTraits")
            or text.startswith("phytools")
            or text.startswith("S-phytools")
            or text.startswith("ape")
            or text.startswith("S-ape")
        )

    def _remember_project_reconstruction_result(self, item, method_name, result):
        if self.current_project is None or item is None:
            return
        self._project_reconstruction_result_cache = {
            item.object_id: {
                "method_name": str(method_name or ""),
                "result": result,
            }
        }

    def _active_project_reconstruction_context(self, load_if_needed=False):
        if self.current_project is None:
            return None
        object_id = str(
            self.current_project.active_object_ids.get("reconstruction_result", "")
            or ""
        )
        item = self.current_project.object_by_id(object_id) if object_id else None
        if item is None or item.object_type not in ("reconstruction_result", "trait_result"):
            return {
                "method_name": "",
                "result": None,
                "renderer_cls": DivaResultRenderer,
                "project_object_id": "",
                "project_result_missing": True,
            }
        method = str(dict(item.metadata or {}).get("method", "") or "")
        renderer_cls = {
            "DIVA": DivaResultRenderer,
            "DEC": DECResultRenderer,
            "S-DIVA": SDivaResultRenderer,
            "S-DEC": SDECResultRenderer,
            "S-BioGeoBEARS": BioGeoBEARSResultRenderer,
            "S-biogeo-rs": BioGeoBEARSResultRenderer,
            "BioGeoBEARS": BioGeoBEARSResultRenderer,
            "biogeo-rs": BioGeoBEARSResultRenderer,
            "BayArea": BioGeoBEARSResultRenderer,
            "BBM": BioGeoBEARSResultRenderer,
        }.get(method)
        is_trait = item.object_type == "trait_result"
        if is_trait:
            renderer_cls = (
                ContinuousTraitResultRenderer
                if item.metadata.get("result_kind") == "continuous_trait"
                else BioGeoBEARSResultRenderer
            )
        if renderer_cls is None:
            return None
        cached = self._project_reconstruction_result_cache.get(item.object_id)
        if cached is None and load_if_needed:
            if not self._restore_project_reconstruction_result(item):
                raise ValueError('Result switch cancelled; the previous figure remains open.')
            self._refresh_project_explorer(select_object_id=item.object_id)
            cached = self._project_reconstruction_result_cache.get(item.object_id)
        return {
            "method_name": (
                str(item.metadata.get("model_name", "") or method)
                if is_trait or method in ("BioGeoBEARS", "S-BioGeoBEARS", "biogeo-rs", "S-biogeo-rs") else method
            ),
            "result": cached.get("result") if cached is not None else None,
            "renderer_cls": renderer_cls,
            "project_object_id": item.object_id,
            "project_method": method,
            "project_object_type": item.object_type,
        }

    def _current_bsm_result(self):
        return self.current_bgb_bsm_event_result

    def _copy_tree_for_worker(self, tree):
        if tree is None:
            return None
        if hasattr(tree, "copy"):
            try:
                return tree.copy(method="deepcopy")
            except TypeError:
                try:
                    return tree.copy()
                except Exception:
                    pass
        return deepcopy(tree)

    def _get_active_result_context(self):
        project_context = self._active_project_reconstruction_context()
        if project_context is not None:
            return project_context
        if (
            self._is_trait_method(self.current_method_name)
            and self.current_trait_result is not None
            and not self._trait_result_has_nodes(self.current_trait_result)
        ):
            raise ValueError(self._trait_reconstruction_failure_message(self.current_trait_result))

        if (
            self.current_trait_result is not None
            and type(self.current_trait_result).__name__ == "ContinuousTraitResult"
            and self._trait_result_has_nodes(self.current_trait_result)
        ):
            return {
                "method_name": str(getattr(self.current_trait_result, "model_name", "") or self.current_method_name or "Trait Reconstruction"),
                "result": self.current_trait_result,
                "renderer_cls": ContinuousTraitResultRenderer,
            }

        if (
            self._is_trait_method(self.current_method_name)
            and self.current_trait_result is not None
            and self._trait_result_has_nodes(self.current_trait_result)
        ):
            return {
                "method_name": str(self.current_method_name),
                "result": self.current_trait_result,
                "renderer_cls": BioGeoBEARSResultRenderer,
            }

        if self._is_biogeobears_method(self.current_method_name) and self.current_biogeobears_result is not None:
            return {
                "method_name": str(self.current_method_name),
                "result": self.current_biogeobears_result,
                "renderer_cls": BioGeoBEARSResultRenderer,
            }

        if self.current_method_name == "S-DEC" and self.current_sdec_result is not None:
            return {
                "method_name": "S-DEC",
                "result": self.current_sdec_result,
                "renderer_cls": SDECResultRenderer,
            }

        if self.current_method_name == "DEC" and self.current_dec_result is not None:
            return {
                "method_name": "DEC",
                "result": self.current_dec_result,
                "renderer_cls": DECResultRenderer,
            }

        if self.current_method_name == "S-DIVA" and self.current_sdiva_result is not None:
            return {
                "method_name": "S-DIVA",
                "result": self.current_sdiva_result,
                "renderer_cls": SDivaResultRenderer,
            }

        if self.current_method_name == "DIVA" and self.current_result is not None:
            return {
                "method_name": "DIVA",
                "result": self.current_result,
                "renderer_cls": DivaResultRenderer,
            }

        if self.current_biogeobears_result is not None and self.current_result is None and self.current_sdiva_result is None and self.current_dec_result is None and self.current_sdec_result is None:
            return {
                "method_name": str(getattr(self.current_biogeobears_result, "model_name", "") or "BioGeoBEARS"),
                "result": self.current_biogeobears_result,
                "renderer_cls": BioGeoBEARSResultRenderer,
            }

        if (
            self.current_trait_result is not None
            and self._trait_result_has_nodes(self.current_trait_result)
            and self.current_result is None
            and self.current_sdiva_result is None
            and self.current_dec_result is None
            and self.current_sdec_result is None
        ):
            return {
                "method_name": str(getattr(self.current_trait_result, "model_name", "") or "Trait Reconstruction"),
                "result": self.current_trait_result,
                "renderer_cls": ContinuousTraitResultRenderer if type(self.current_trait_result).__name__ == "ContinuousTraitResult" else BioGeoBEARSResultRenderer,
            }

        if self.current_sdec_result is not None and self.current_result is None and self.current_sdiva_result is None and self.current_dec_result is None:
            return {
                "method_name": "S-DEC",
                "result": self.current_sdec_result,
                "renderer_cls": SDECResultRenderer,
            }

        if self.current_dec_result is not None and self.current_result is None and self.current_sdiva_result is None:
            return {
                "method_name": "DEC",
                "result": self.current_dec_result,
                "renderer_cls": DECResultRenderer,
            }

        if self.current_sdiva_result is not None and self.current_result is None:
            return {
                "method_name": "S-DIVA",
                "result": self.current_sdiva_result,
                "renderer_cls": SDivaResultRenderer,
            }

        return {
            "method_name": "DIVA",
            "result": self.current_result,
            "renderer_cls": DivaResultRenderer,
        }

    def _build_active_renderer(self, leaf_state_map, state_colors, context=None, *, legacy_geometry=False):
        ctx = context or self._get_active_result_context()
        from domain.services.comparison_palette import apply_comparison_palette
        apply_comparison_palette(ctx['result'], leaf_state_map.values())
        if ctx['result'] is not None and type(ctx['result']).__name__ != 'ContinuousTraitResult':
            state_colors = dict(getattr(ctx['result'], 'state_colors', {}) or state_colors)

        renderer = ctx["renderer_cls"]()
        tree = self.current_tree
        stats = getattr(ctx["result"], "model_statistics", {}) or {}
        rust_single = stats.get("backend") == "biogeo-rs" and bool(stats.get("artifact_path"))
        scaled_series = (stats.get("backend") == "biogeo-rs" and "per_tree_fits" in stats
                         and bool(stats.get("root_age")))
        fitted = rust_single and not legacy_geometry
        scaled_reference = scaled_series and not legacy_geometry
        changed = False
        if fitted:
            from infrastructure.biogeo_rs.posteriors import fitted_display_tree
            tree, changed = fitted_display_tree(tree, stats)
        elif scaled_reference:
            from infrastructure.biogeo_rs.posteriors import scaled_reference_display_tree
            tree, changed = scaled_reference_display_tree(tree, ctx["result"].reference_tree)
        if rust_single:
            renderer.branch_geometry = "fitted" if fitted else "input"
        elif scaled_series:
            renderer.branch_geometry = "input" if legacy_geometry else "scaled_reference"
        from domain.services.tree_branch_scale import TIME_UNITS, input_tree_units
        unit = getattr(self.current_tree, "_rasp_branch_unit", "unknown")
        if self.current_project and tree is not None:
            source = self.current_project.object_by_id(ctx.get("project_object_id", ""))
            if source is not None:
                units = input_tree_units(self.current_project, source, effective=fitted or scaled_reference)
                unit = next(iter(units)) if len(units) == 1 else "non_time" if "non_time" in units else "unknown"
        if (fitted or scaled_reference) and unit in TIME_UNITS:
            config = getattr(ctx["result"], "requested_config", {}) or {}
            if config.get("root_age") or (changed and "root_age" not in config):
                unit = "unknown"
        if tree is not None:
            tree._rasp_branch_unit = unit
        renderer.set_tree(tree)
        renderer.apply_leaf_states(leaf_state_map, state_colors)

        if ctx["result"] is not None:
            renderer.set_result(ctx["result"])

        return ctx, renderer

    def _refresh_result_window_if_open(self):
        window = self.current_result_window
        statistics = self.current_trait_statistics_dialog
        if (window is not None and window.isVisible()) or (
            self.current_project is not None and statistics is not None and statistics.isVisible()
        ):
            self._update_result_window(activate=False)

    def _build_leaf_state_payload_from_matrix(self):
        if self.current_matrix is None:
            return {}, {}

        project_context = self._active_project_reconstruction_context()
        if project_context is not None and project_context.get("project_object_id"):
            if project_context.get("project_object_type") == "trait_result":
                result = project_context.get("result")
                if result is None or type(result).__name__ == "ContinuousTraitResult" or self._is_trait_statistics_result(result):
                    return {}, {}
                item = self.current_project.object_by_id(project_context["project_object_id"])
                run = self.current_project.run_by_id(item.generated_by_run_id)
                column = run.requested_config["input_profile"]["preferred_column"]
                return self._build_trait_leaf_state_payload(column, result=result)
            return self._build_range_leaf_state_payload_from_matrix()

        if str(self.current_method_name).startswith(("BayesTraits", "S-BayesTraits")):
            config = (self.current_sbayestraits_config if str(self.current_method_name).startswith("S-")
                      else self.current_bayestraits_config)
            if str(getattr(config, "model", "MULTISTATE") or "MULTISTATE") != "MULTISTATE":
                return {}, {}
            return self._build_trait_leaf_state_payload(str(getattr(config, "trait_column", "") or ""))

        if self._is_trait_method(self.current_method_name) and (
            str(self.current_method_name).startswith("phytools")
            or str(self.current_method_name).startswith("S-phytools")
            or str(self.current_method_name).startswith("ape")
            or str(self.current_method_name).startswith("S-ape")
        ):
            config = getattr(self, "current_phytools_config", None)
            if str(self.current_method_name).startswith("S-phytools"):
                config = getattr(self, "current_sphytools_config", None)
            elif str(self.current_method_name).startswith("ape"):
                config = getattr(self, "current_ape_config", None)
            elif str(self.current_method_name).startswith("S-ape"):
                config = getattr(self, "current_sape_config", None)
            if str(getattr(config, "method", "") or "") == "FASTANC":
                return {}, {}
            return self._build_trait_leaf_state_payload(str(getattr(config, "trait_column", "") or ""))

        return self._build_range_leaf_state_payload_from_matrix()

    def _build_trait_leaf_state_payload(self, trait_column, result=None):
        trait_column = str(trait_column or "").strip()
        if not trait_column or self.current_matrix is None:
            return {}, {}
        leaf_state_map = {}
        states = []
        for row in self.current_matrix.rows:
            taxon_name = str(row.get("Name", "")).strip()
            if not taxon_name:
                continue
            state = str(row.get(trait_column, "") or "").strip()
            if not state:
                continue
            leaf_state_map[taxon_name] = state
            if state not in states:
                states.append(state)
        states.sort(key=lambda x: (len(x), x))
        preferred_colors = {}
        result = self.current_trait_result if result is None else result
        if result is not None and getattr(result, "state_colors", None):
            preferred_colors = dict(result.state_colors)
        palette = [
            "#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00",
            "#ffff33", "#a65628", "#f781bf", "#999999", "#66c2a5",
            "#fc8d62", "#8da0cb", "#e78ac3", "#a6d854", "#ffd92f",
            "#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e",
        ]
        state_colors = {
            state: preferred_colors.get(state, palette[i % len(palette)])
            for i, state in enumerate(states)
        }
        return leaf_state_map, state_colors

    def _build_range_leaf_state_payload_from_matrix(self):
        if self.current_matrix is None:
            return {}, {}

        project_context = self._active_project_reconstruction_context()
        if project_context is not None and project_context.get("project_object_id"):
            item = self.current_project.object_by_id(project_context["project_object_id"])
            run = self.current_project.run_by_id(item.generated_by_run_id)
            if run is None:
                raise ValueError("The result's analysis run is missing from the project.")
            matrix = self._range_matrix_view_for_input_profile(
                dict(run.requested_config.get("input_profile", {}) or {})
            )
        else:
            matrix = self._current_range_matrix_view_silent()
            if matrix is None:
                matrix = self._current_range_matrix_view_silent(preferred_column="")
        if matrix is None:
            return {}, {}
        leaf_state_map = {}
        states = []

        for row in matrix.rows:
            taxon_name = str(row.get("Name", "")).strip()
            if not taxon_name:
                continue

            state_parts = []
            for col in matrix.state_columns:
                if col in ("ID", "Name"):
                    continue
                value = str(row.get(col, "")).strip()
                if value in ("1", "True", "true", "T", "t", "yes", "Y"):
                    state_parts.append(col)

            state = "".join(state_parts) if state_parts else "empty"
            leaf_state_map[taxon_name] = state
            if state not in states:
                states.append(state)

        states.sort(key=lambda x: (len(x), x))

        preferred_result = (
            project_context.get("result") if project_context is not None else None
        )
        if project_context is None:
            if self._is_biogeobears_method(self.current_method_name) and self.current_biogeobears_result is not None:
                preferred_result = self.current_biogeobears_result
            elif self.current_method_name == "S-DEC" and self.current_sdec_result is not None:
                preferred_result = self.current_sdec_result
            elif self.current_method_name == "DEC" and self.current_dec_result is not None:
                preferred_result = self.current_dec_result
            elif self.current_method_name == "S-DIVA" and self.current_sdiva_result is not None:
                preferred_result = self.current_sdiva_result
            elif self.current_result is not None:
                preferred_result = self.current_result

        base_colors = {}
        if preferred_result is not None:
            base_colors = dict(getattr(preferred_result, "area_colors", {}) or {})
        color_palette = RangeStateColorMapper.build(
            states,
            area_order=[
                str(column).strip()
                for column in list(getattr(matrix, "state_columns", []) or [])
                if str(column).strip() and str(column).strip() not in ("ID", "Name")
            ],
            base_colors=base_colors,
        )
        state_colors = color_palette.state_colors

        return leaf_state_map, state_colors

    def _dispose_result_window(self):
        window = self.current_result_window
        if window is not None:
            if not window.close():
                return False
            # close() only hides a reusable window. Dispose discarded windows
            # in Qt's event loop, before Python collects their callback cycles.
            window.deleteLater()
            self.current_result_window = None
        return True

    def open_result_window(self):
        return self._update_result_window(activate=True)

    def _update_result_window(self, activate, discard_confirmed=False, *, saved_figure=None):
        project_context = self._active_project_reconstruction_context()
        if (
            project_context is not None
            and project_context.get("project_result_missing")
        ):
            self._dispose_result_window()
            if activate:
                QMessageBox.warning(
                    self,
                    "Cannot Open Result Window",
                    "Select a reconstruction or trait result in Project Explorer first.",
                )
            return
        if project_context is None and self._is_trait_statistics_result(self.current_trait_result):
            self._show_trait_statistics_result(self.current_trait_result)
            return
        if (
            project_context is None
            and self._is_trait_method(self.current_method_name)
            and self.current_trait_result is not None
            and not self._trait_result_has_nodes(self.current_trait_result)
        ):
            QMessageBox.warning(
                self,
                "Trait reconstruction unavailable",
                self._trait_reconstruction_failure_message(self.current_trait_result),
            )
            return

        if project_context is not None and activate:
            if (
                project_context.get("result") is None
                and self._analysis_input_change_blocked()
            ):
                return
            try:
                project_context = self._active_project_reconstruction_context(
                    load_if_needed=True
                )
            except Exception as exc:
                self.append_run_log("Could not restore the selected result: %s" % exc)
                QMessageBox.warning(self, "Cannot Open Result Window", str(exc))
                return

        if project_context is not None and self._is_trait_statistics_result(project_context.get("result")):
            self._show_trait_statistics_result(project_context["result"], activate=activate)
            return

        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot Open Result Window", "Import a consensus tree first.")
            return

        if self.current_result_window is None:
            self.current_result_window = ResultViewWindow()
            self.current_result_window.save_to_project_requested.connect(self._register_project_tree_figure)
            self.current_result_window.bayarea_comparison_ready.connect(self._save_bayarea_comparison)
            self.current_result_window.dtt_run_requested.connect(self._run_result_tree_dtt)
            self.current_result_window.dtt_cancel_requested.connect(self._cancel_result_tree_dtt)
            self.current_result_window.dtt_results_requested.connect(self._load_result_tree_dtt_results)
            self.current_result_window.corhmm_histories_requested.connect(self.corhmm_histories.run_for_result)
        if self.current_trait_statistics_dialog is not None:
            self.current_trait_statistics_dialog.close()
            self.current_trait_statistics_dialog = None

        ctx = project_context or self._get_active_result_context()
        source_id = str(ctx.get("project_object_id", "") or "")
        retained_figure = None
        same_result = (self.current_result_window.project_source_object_id == source_id
                       and self.current_result_window.current_result is ctx['result'])
        if not same_result and self.current_result_window.has_unsaved_figure() and not discard_confirmed:
            # Background completion must not replace the figure being edited.
            if not activate or not self.current_result_window.confirm_figure_close():
                return
        if saved_figure is None and source_id and same_result:
            retained_figure = self.current_result_window.figure_payload()
        figure = saved_figure if saved_figure is not None else retained_figure
        leaf_state_map, state_colors = self._build_leaf_state_payload_from_matrix()
        try:
            ctx, renderer = self._build_active_renderer(
                leaf_state_map, state_colors, context=ctx,
                legacy_geometry=figure is not None and figure["controls"].get("branch_geometry", "input") == "input",
            )
            if figure is not None:
                ResultViewWindow.validate_figure_target(figure, renderer, ctx["result"], source_id)
        except (ValueError, OSError) as exc:
            if saved_figure is not None:
                raise
            self.append_run_log("Could not open the result tree: %s" % exc)
            if activate:
                QMessageBox.warning(self, "Cannot Open Result Tree", str(exc))
            return
        self.current_result_window.set_project_source(source_id)
        self.current_result_window.project_root_path = getattr(self.current_project, "root_path", "")
        from application.services.bsm_branch_occupancy import linked_histories, read_occupancy
        project = self.current_project
        sources = [(item.object_id, "%s%s | %s" % (item.name, " (refitted model)" if
                    item.metadata.get("source_usage") == "configuration_and_inputs_refit_before_bsm" else "",
                    item.generated_by_run_id))
                   for item in linked_histories(project, source_id)]
        self.current_result_window.set_occupancy_sources(sources, lambda identity, progress:
            read_occupancy(self.project_service, project, source_id, identity, renderer.adapter.tree,
                           self.phytools_service.runner, progress))
        self.current_result_window.set_analysis_context(self._build_project_context_text())
        if LINEAGE_RANGE_DYNAMICS_ENABLED:
            spatial_areas = []
            if self.current_spatial_project is not None:
                spatial_areas = list(getattr(self.current_spatial_project, "areas", []) or [])
            if not spatial_areas and str(ctx["method_name"] or "").startswith("BayArea"):
                config = self.current_bayarea_config
                if config is not None:
                    for area_code in list(getattr(config, "area_names", []) or []):
                        latitude, longitude = dict(getattr(config, "coordinates", {}) or {}).get(
                            area_code,
                            (None, None),
                        )
                        if latitude is None or longitude is None:
                            continue
                        spatial_areas.append(AreaSpatialRecord(
                            area_code=str(area_code),
                            geometry_id="bayarea-coordinate-%s" % area_code,
                            display_name=str(area_code),
                            centroid_lon=float(longitude),
                            centroid_lat=float(latitude),
                            source="BayArea coordinates",
                        ))
            range_matrix = self._current_range_matrix_view_silent()
            if range_matrix is None:
                range_matrix = self.current_matrix
            self.current_result_window.set_temporal_playback_context(
                area_records=spatial_areas,
                range_matrix=range_matrix,
                bsm_result=self.current_bgb_bsm_event_result,
                reference_tree=renderer.adapter.tree,
            )
        self.current_result_window.show_reconstruction(
            renderer, ctx["result"], ctx["method_name"], leaf_state_map,
            figure=figure,
            saved=saved_figure is not None,
        )

        if not self.current_result_window.isVisible():
            self.current_result_window.show()
        if activate:
            self.current_result_window.raise_()
            self.current_result_window.activateWindow()

    def _save_bayarea_comparison(self, result, object_id, project_root):
        from application.services.bayarea_comparison_service import BayAreaComparisonService
        if self.current_project is None or str(self.current_project.root_path) != project_root:
            return
        item = self.current_project.object_by_id(object_id)
        if item is None or item.metadata.get("method") != "BayArea":
            return
        original = None
        path = temporary = None
        old_hash = item.sha256
        replaced = False
        try:
            path = self.project_service.verify_object_path(self.current_project, item)
            original = path.read_bytes()
            payload = json.loads(original.decode("utf-8-sig"))
            key = BayAreaComparisonService.KEY
            payload.setdefault("model_statistics", {})[key] = self.biogeographic_result_snapshot_service._portable_value(
                result.model_statistics[key], Path(project_root).resolve())
            temporary = path.with_suffix(path.suffix + ".comparison.tmp")
            temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            temporary.replace(path)
            replaced = True
            item.sha256 = self.project_service.sha256(path)
            self.project_service.save(self.current_project)
        except Exception as exc:
            item.sha256 = old_hash
            if replaced:
                try:
                    temporary.write_bytes(original)
                    temporary.replace(path)
                except OSError as restore_error:
                    exc = RuntimeError("%s\nCould not restore the original snapshot: %s" % (exc, restore_error))
            QMessageBox.warning(self, "Comparison Not Saved", "The comparison is available in the window, but could not be saved to the project.\n%s" % exc)
            return
        self.statusBar().showMessage("BayArea distance-effect comparison saved to its analysis", 5000)
        if (self.workspace.identity == ("run", item.generated_by_run_id)
                and self.workspace.result_combo.currentData() == object_id):
            self.workspace._result_changed()

    @staticmethod
    def _trait_result_has_nodes(result):
        return bool(getattr(result, "node_results", {}) or {})

    @staticmethod
    def _is_trait_statistics_result(result):
        if result is None:
            return False
        if type(result).__name__ == "TraitModelResult":
            return True
        metadata = dict(getattr(result, "metadata", {}) or {})
        return str(metadata.get("result_kind", "") or "") == "trait_model_statistics"

    def _show_trait_statistics_result(self, result, activate=True):
        if result is None:
            return
        if self.current_result_window is not None:
            self.current_result_window.hide()
        if self.current_trait_statistics_dialog is not None:
            self.current_trait_statistics_dialog.close()
        self.current_trait_statistics_dialog = TraitModelStatisticsDialog(result=result, parent=self)
        self.current_trait_statistics_dialog.show()
        if activate:
            self.current_trait_statistics_dialog.raise_()
            self.current_trait_statistics_dialog.activateWindow()

    @staticmethod
    def _trait_reconstruction_failure_message(result):
        warnings = [
            str(item).strip()
            for item in list(getattr(result, "parse_warnings", []) or [])
            if str(item).strip()
        ]
        message = (
            "The analysis did not produce any internal-node estimates that could be "
            "mapped to the reference tree. No ancestral tree view was created."
        )
        if warnings:
            message += "\n\nDetails:\n" + "\n".join("- " + item for item in warnings[:10])
        return message

    def open_bsm_event_table_viewer(self):
        result = self._current_bsm_result()
        if result is None:
            QMessageBox.information(
                self,
                "BSM Event Table",
                "No BioGeoBEARS BSM event table is available. Select a saved reconstruction result and choose Generate BSM.",
            )
            return
        spatial_areas, range_matrix = self._bsm_visualization_context()
        dialog = BSMEventTableDialog(
            result,
            area_records=spatial_areas,
            range_matrix=range_matrix,
            parent=self,
        )
        self._bsm_events_dialog = dialog
        self.analysis_links.attach(dialog, self._current_bsm_project_object_id)
        dialog.show()

    def open_bsm_network_map_editor(
        self,
        *_args,
        initial_layout_path="",
        source_bsm_object_id="",
        source_range_object_id=None,
        source_area_object_id=None,
        visualization_context=None,
    ):
        result = self._current_bsm_result()
        if result is None:
            QMessageBox.information(
                self,
                "BSM Network Map Editor",
                "No BioGeoBEARS BSM event result is available. Select a saved reconstruction result and choose Generate BSM.",
            )
            return
        if visualization_context is None:
            try:
                spatial_areas, range_matrix = self._bsm_visualization_context()
            except Exception as exc:
                QMessageBox.critical(self, "Open BSM Network Failed", str(exc))
                return
        else:
            spatial_areas, range_matrix = visualization_context
        source_id = str(source_bsm_object_id or "")
        if not source_id and self.current_project is not None:
            source_id = str(self._current_bsm_project_object_id or "")
        source_item = (
            self.current_project.object_by_id(source_id)
            if self.current_project is not None and source_id
            else None
        )
        project_save_enabled = bool(
            source_item is not None and source_item.object_type == "bsm_event_set"
        )
        if project_save_enabled and source_range_object_id is None and source_area_object_id is None:
            _source_run, source_range_item, source_area_item = (
                self._project_bsm_visualization_objects(source_item)
            )
            source_range_object_id = (
                source_range_item.object_id if source_range_item is not None else ""
            )
            source_area_object_id = (
                source_area_item.object_id if source_area_item is not None else ""
            )
        try:
            dialog = BSMNetworkMapEditorDialog(
                result,
                area_records=spatial_areas,
                range_matrix=range_matrix,
                parent=self,
                initial_layout_path=initial_layout_path,
                project_save_enabled=project_save_enabled,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Open BSM Network Failed", str(exc))
            return
        if project_save_enabled:
            dialog.save_to_project_requested.connect(
                lambda payload,
                object_id=source_item.object_id,
                range_id=str(source_range_object_id or ""),
                area_id=str(source_area_object_id or ""): (
                    self._register_project_bsm_network_layout(
                        payload,
                        object_id,
                        source_range_object_id=range_id,
                        source_area_object_id=area_id,
                        preview_widget=dialog,
                    )
                )
            )
        dialog.exec_()

    def _attach_project_area_definition(self, range_object_id, area_object_id):
        if self.current_project is None or self._analysis_input_change_blocked():
            return False
        range_item = self.current_project.object_by_id(str(range_object_id or ""))
        area_item = self.current_project.object_by_id(str(area_object_id or ""))
        if range_item is None or range_item.object_type != "range_matrix":
            QMessageBox.warning(self, "Cannot Attach Area Map", "Select a range matrix first.")
            return False
        if area_item is None or area_item.object_type != "area_definition":
            QMessageBox.warning(self, "Cannot Attach Area Map", "Select an area definition first.")
            return False
        range_metadata = dict(range_item.metadata or {})
        if range_metadata.get("generated_from_area_definition_object_id"):
            QMessageBox.information(
                self,
                "Area Map Already Defined",
                "This range matrix was generated from a spatial area definition. Its provenance link cannot be replaced.",
            )
            return False
        try:
            matrix_path = self.project_service.verify_object_path(
                self.current_project,
                range_item,
            )
            area_path = self.project_service.verify_object_path(
                self.current_project,
                area_item,
            )
            if (
                self.current_project.active_object_ids.get("range_matrix")
                == range_item.object_id
                and self.current_matrix is not None
            ):
                matrix = self.current_matrix
                preferred_column = self.current_selected_trait_column
            else:
                matrix = self.matrix_reader.read(str(matrix_path))
                preferred_column = ""
            profile = self._build_matrix_profiles(
                matrix,
                preferred_column=preferred_column,
            )
            area_names = list(
                dict(profile.get("range") or {}).get("area_names", []) or []
            )
            areas, _issues = self.spatial_data_service.import_area_geojson(
                str(area_path)
            )
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Attach Area Map", str(exc))
            return False
        if not area_names:
            QMessageBox.warning(
                self,
                "Cannot Attach Area Map",
                "The selected matrix has no unambiguous biogeographic range representation.",
            )
            return False
        area_codes = {
            str(getattr(area, "area_code", "") or "").strip()
            for area in areas
            if str(getattr(area, "area_code", "") or "").strip()
        }
        missing = [name for name in area_names if name not in area_codes]
        if missing:
            QMessageBox.warning(
                self,
                "Cannot Attach Area Map",
                "The area definition does not contain polygon codes for: %s"
                % ", ".join(missing),
            )
            return False
        previous_metadata = dict(range_item.metadata or {})
        previous_active_area = str(
            self.current_project.active_object_ids.get("area_definition", "") or ""
        )
        try:
            range_item.metadata["attached_area_definition_object_id"] = area_item.object_id
            range_item.metadata["attached_area_codes"] = list(area_names)
            self.current_project.active_object_ids["area_definition"] = area_item.object_id
            self.project_service.save(self.current_project)
        except Exception as exc:
            range_item.metadata = previous_metadata
            if previous_active_area:
                self.current_project.active_object_ids["area_definition"] = previous_active_area
            else:
                self.current_project.active_object_ids.pop("area_definition", None)
            QMessageBox.critical(self, "Cannot Attach Area Map", str(exc))
            return False
        self.current_spatial_project = None
        self._refresh_project_explorer(select_object_id=range_item.object_id)
        self._set_status_message(
            "Attached area definition '%s' to range matrix '%s'."
            % (area_item.name, range_item.name)
        )
        return True

    def _detach_project_area_definition(self, range_object_id):
        if self.current_project is None or self._analysis_input_change_blocked():
            return False
        range_item = self.current_project.object_by_id(str(range_object_id or ""))
        if range_item is None or range_item.object_type != "range_matrix":
            return False
        if dict(range_item.metadata or {}).get(
            "generated_from_area_definition_object_id"
        ):
            return False
        previous_metadata = dict(range_item.metadata or {})
        try:
            range_item.metadata.pop("attached_area_definition_object_id", None)
            range_item.metadata.pop("attached_area_codes", None)
            self.project_service.save(self.current_project)
        except Exception as exc:
            range_item.metadata = previous_metadata
            QMessageBox.critical(self, "Cannot Detach Area Map", str(exc))
            return False
        self.current_spatial_project = None
        self._refresh_project_explorer(select_object_id=range_item.object_id)
        self._set_status_message(
            "Detached the area definition from range matrix '%s'." % range_item.name
        )
        return True

    def _bsm_visualization_context(
        self,
        bsm_item=None,
        range_object_id=None,
        area_object_id=None,
    ):
        if self.current_project is not None and (
            bsm_item is not None or self._current_bsm_project_object_id
        ):
            item = bsm_item or self.current_project.object_by_id(
                self._current_bsm_project_object_id
            )
            if item is None:
                return [], None
            source_run, range_item, area_item = self._project_bsm_visualization_objects(
                item,
                range_object_id=range_object_id,
                area_object_id=area_object_id,
            )
            if source_run is None or range_item is None:
                return [], None
            if (
                self.current_project.active_object_ids.get("range_matrix")
                == range_item.object_id
                and self.current_matrix is not None
            ):
                source_matrix = self.current_matrix
            else:
                source_matrix = self.matrix_reader.read(
                    str(self.project_service.verify_object_path(self.current_project, range_item))
                )
            input_profile = dict(source_run.requested_config.get("input_profile", {}) or {})
            profiles = self._build_matrix_profiles(
                source_matrix,
                preferred_column=input_profile.get("preferred_column", ""),
            )
            range_profile = dict(profiles.get("range") or {})
            if range_profile:
                range_matrix = self._make_coded_range_matrix(
                    range_profile,
                    source_matrix=source_matrix,
                )
            else:
                source_columns = list(
                    getattr(source_matrix, "state_columns", []) or []
                )
                source_rows = list(getattr(source_matrix, "rows", []) or [])
                binary_table = bool(source_columns and source_rows) and all(
                    self.dec_service.dataset_builder._is_binary_like(
                        row.get(column, "")
                    )
                    for row in source_rows
                    for column in source_columns
                )
                if not binary_table:
                    raise ValueError(
                        "The BSM source range matrix representation cannot be restored."
                    )
                range_matrix = source_matrix
            if area_item is None:
                return [], range_matrix
            area_path = self.project_service.verify_object_path(
                self.current_project,
                area_item,
            )
            current_spatial = self.current_spatial_project
            if (
                current_spatial is not None
                and list(getattr(current_spatial, "areas", []) or [])
                and Path(str(getattr(current_spatial, "area_source_path", "") or "")).resolve()
                == area_path.resolve()
            ):
                spatial_areas = list(current_spatial.areas or [])
            else:
                spatial_areas, _issues = self.spatial_data_service.import_area_geojson(
                    str(area_path)
                )
            matrix_area_codes = {
                str(value)
                for value in list(getattr(range_matrix, "state_columns", []) or [])
                if str(value)
            }
            if matrix_area_codes:
                spatial_areas = [
                    area
                    for area in spatial_areas
                    if str(getattr(area, "area_code", "") or "") in matrix_area_codes
                ]
            return spatial_areas, range_matrix
        spatial_areas = []
        if self.current_spatial_project is not None:
            spatial_areas = list(
                getattr(self.current_spatial_project, "areas", []) or []
            )
        return spatial_areas, self.current_matrix

    def show_project_context_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Project Context / Data Flow")
        dialog.resize(860, 680)
        configure_resizable_window(dialog)
        layout = QVBoxLayout(dialog)
        text = QTextEdit(dialog)
        text.setReadOnly(True)
        text.setPlainText(self._build_project_context_text())
        layout.addWidget(text)
        dialog.exec_()

    def _build_project_context_text(self):
        project = self.current_project
        lines = [
            "RASP project context / data flow",
            "",
            "Persistent project: %s" % (project.name if project is not None else "none (legacy session)"),
            "Project folder: %s" % (project.root_path if project is not None else "not applicable"),
            "Registered objects: %s" % (len(project.objects) if project is not None else 0),
            "Registered analysis runs: %s" % (len(project.runs) if project is not None else 0),
            "",
            "1. Data preparation",
            "-------------------",
        ]

        tree_leaf_count = self._current_tree_leaf_count()
        lines.append("Consensus tree: %s" % ("loaded, %d taxa" % tree_leaf_count if tree_leaf_count is not None else "not loaded"))
        tree_collection_count = len(getattr(self.current_tree_collection, "trees", []) or []) if self.current_tree_collection is not None else 0
        if tree_collection_count:
            lines.append("Tree collection: loaded, %d tree(s)" % tree_collection_count)
        else:
            loaded_entries = len(getattr(self, "current_loaded_entries", []) or [])
            lines.append("Tree collection: %s" % ("loaded/prepared, %d entry(s)" % loaded_entries if loaded_entries else "not loaded"))

        matrix = self.current_matrix
        matrix_taxa = len(getattr(matrix, "taxa_names", []) or []) if matrix is not None else 0
        matrix_columns = [str(col) for col in list(getattr(matrix, "state_columns", []) or [])] if matrix is not None else []
        lines.append(
            "Current matrix: %s"
            % (
                "loaded, %d taxa, %d state/trait column(s)" % (matrix_taxa, len(matrix_columns))
                if matrix is not None else "not loaded"
            )
        )
        if matrix_columns:
            lines.append("  columns: %s" % ", ".join(matrix_columns[:24]) + (" ..." if len(matrix_columns) > 24 else ""))
        if matrix is not None:
            lines.append("  source: %s" % (str(getattr(matrix, "source_path", "") or "unknown")))

        spatial_project = self.current_spatial_project
        spatial_areas = list(getattr(spatial_project, "areas", []) or []) if spatial_project is not None else []
        spatial_occurrences = list(getattr(spatial_project, "occurrences", []) or []) if spatial_project is not None else []
        encoded_matrix = getattr(spatial_project, "encoded_matrix", None) if spatial_project is not None else None
        encoded_audit_rows = list(getattr(spatial_project, "encoded_audit_rows", []) or []) if spatial_project is not None else []
        lines.extend([
            "",
            "Spatial project: %s" % ("loaded" if spatial_project is not None else "not loaded"),
            "  area polygons: %d" % len(spatial_areas),
            "  occurrence records: %d" % len(spatial_occurrences),
            "  encoded matrix: %s" % ("available" if encoded_matrix is not None else "not available"),
            "  encoding audit rows: %d" % len(encoded_audit_rows),
        ])
        if spatial_project is not None:
            lines.append("  area source: %s" % (str(getattr(spatial_project, "area_source_path", "") or "unknown")))
            lines.append("  occurrence source: %s" % (str(getattr(spatial_project, "occurrence_source_path", "") or "unknown")))

        lines.extend([
            "",
            "2. Ancestral reconstruction result",
            "---------------------------------",
        ])
        project_context = self._active_project_reconstruction_context()
        if project_context is not None:
            active_method = str(project_context.get("method_name", "") or "")
        else:
            active_method = str(getattr(self, "current_method_name", "") or "")
        active_result = self._active_reconstruction_result()
        lines.append("Active method: %s" % (active_method or "none"))
        lines.append("Active result: %s" % ("available" if active_result is not None else "not available"))
        if active_result is not None:
            result_nodes = len(getattr(active_result, "node_results", []) or getattr(active_result, "nodes", []) or [])
            if result_nodes:
                lines.append("  node result rows: %d" % result_nodes)
            warnings = list(getattr(active_result, "parse_warnings", []) or [])
            if warnings:
                lines.append("  result warnings: %d" % len(warnings))

        lines.extend([
            "",
            "3. Biogeographic event analysis",
            "-------------------------------",
        ])
        bgb_result = getattr(self, "current_biogeobears_result", None)
        bgb_config = getattr(self, "current_biogeobears_config", None)
        if project_context is not None:
            project_method = project_context.get("project_method", "")
            bgb_result = active_result if project_method in ("BioGeoBEARS", "S-BioGeoBEARS") else None
            bgb_config = (
                getattr(active_result, "config", None)
                if project_method == "BioGeoBEARS" else None
            )
        bsm_result = self._current_bsm_result()
        lines.append("Current BioGeoBEARS result: %s" % ("available" if bgb_result is not None else "not available"))
        if bgb_config is not None:
            lines.append("  BioGeoBEARS config model: %s" % str(getattr(bgb_config, "model_name", "unknown") or "unknown"))
        lines.append("Current BioGeoBEARS BSM result: %s" % ("available" if bsm_result is not None else "not available"))
        if bsm_result is not None:
            summary = dict(getattr(bsm_result, "summary", {}) or {})
            raw_tables = dict(getattr(bsm_result, "raw_tables", {}) or {})
            event_rows = len(getattr(bsm_result, "events", []) or [])
            maps = summary.get("nummaps", "unknown")
            raw_row_count = int(summary.get("ana_rows", 0) or 0) + int(summary.get("clado_rows", 0) or 0)
            lines.append("  stochastic maps: %s" % maps)
            lines.append("  parsed preview event rows: %d" % event_rows)
            lines.append("  raw event rows: %d" % raw_row_count)
            if raw_tables:
                lines.append("  raw tables: %s" % ", ".join(sorted(raw_tables.keys())[:12]))

        lines.extend([
            "",
            "4. Active connections",
            "---------------------",
            "Spatial Data -> reconstruction matrix: %s" % self._spatial_matrix_connection_label(spatial_project, matrix),
            "BioGeoBEARS result -> BSM generation: %s" % ("ready" if bgb_result is not None and bgb_config is not None else "not ready"),
            "BSM result -> BSM Event Table: %s" % ("ready" if bsm_result is not None else "not ready"),
            "BSM result + spatial areas -> BSM Network Map: %s" % ("map mode ready" if bsm_result is not None and spatial_areas else "circle network only or not ready"),
            "BSM result + current matrix -> network node richness: %s" % ("available" if bsm_result is not None and matrix is not None else "not available"),
            "",
            "5. Interpretation boundary",
            "--------------------------",
            "Result View Information/Time: old-RASP-style heuristic events inferred from node reconstructions.",
            "Biogeographic histories: events summarized from BioGeoBEARS stochastic histories.",
            "These two event layers are intentionally separate and should not be treated as the same data source.",
        ])

        warnings = self._project_context_warnings(
            matrix=matrix,
            spatial_areas=spatial_areas,
            bgb_result=bgb_result,
            bsm_result=bsm_result,
        )
        if warnings:
            lines.extend(["", "6. Context warnings", "-------------------"])
            for warning in warnings:
                lines.append("- %s" % warning)

        return "\n".join(lines)

    def _current_tree_leaf_count(self):
        if self.current_tree is None:
            return None
        try:
            return len(self.current_tree.get_leaf_names())
        except Exception:
            return None

    def _active_reconstruction_result(self):
        project_context = self._active_project_reconstruction_context()
        if project_context is not None:
            return project_context.get("result")
        method = str(getattr(self, "current_method_name", "") or "")
        if self._is_biogeobears_method(method):
            return self.current_biogeobears_result
        if method == "S-DIVA":
            return self.current_sdiva_result
        if method == "DEC":
            return self.current_dec_result
        if method == "S-DEC":
            return self.current_sdec_result
        return self.current_result

    def _spatial_matrix_connection_label(self, spatial_project, matrix):
        if spatial_project is None:
            return "not active, no spatial project"
        encoded_matrix = getattr(spatial_project, "encoded_matrix", None)
        if encoded_matrix is None:
            return "not active, spatial project has no encoded matrix"
        if matrix is encoded_matrix:
            return "active, current matrix is the spatial encoded matrix"
        return "not active, current matrix is not the spatial encoded matrix"

    def _project_context_warnings(self, matrix=None, spatial_areas=None, bgb_result=None, bsm_result=None):
        warnings = []
        spatial_areas = list(spatial_areas or [])
        if bsm_result is not None and not spatial_areas:
            warnings.append("A BSM result is loaded, but no spatial areas are loaded; BSM Network Map will use circle-network layout only.")
        if bsm_result is not None and matrix is None:
            warnings.append("A BSM result is loaded, but no current matrix is loaded; network node richness cannot be computed from the matrix.")
        if bgb_result is not None and bsm_result is None:
            warnings.append("A BioGeoBEARS result is available, but no BSM event result is loaded/generated yet.")
        if matrix is not None and spatial_areas:
            matrix_columns = [str(col) for col in list(getattr(matrix, "state_columns", []) or []) if str(col)]
            area_codes = [str(getattr(area, "area_code", "") or "") for area in spatial_areas]
            area_names = [str(getattr(area, "display_name", "") or "") for area in spatial_areas]
            if matrix_columns and not self._matrix_columns_match_spatial_areas(matrix_columns, area_codes, area_names):
                warnings.append("Current matrix columns do not obviously match loaded spatial area codes/names; BSM map labels may need area mapping checks.")
        return warnings

    def _matrix_columns_match_spatial_areas(self, matrix_columns, area_codes, area_names):
        if not matrix_columns:
            return True
        normalized_areas = set()
        for value in list(area_codes or []) + list(area_names or []):
            normalized = self._normalize_context_token(value)
            if normalized:
                normalized_areas.add(normalized)
        if not normalized_areas:
            return False
        matched = 0
        for column in matrix_columns:
            if self._normalize_context_token(column) in normalized_areas:
                matched += 1
        return matched >= max(1, min(len(matrix_columns), len(normalized_areas)) // 2)

    def _normalize_context_token(self, value):
        text = str(value or "").strip().lower()
        return "".join(ch for ch in text if ch.isalnum())

    def _build_tree_loaded_summary_text(self, file_path, leaf_count):
        return (
            f"Tree file loaded: {file_path}\n"
            f"Tips: {leaf_count}\n"
            "Open View > Open Result Window to view the tree."
        )

    def _build_tree_collection_summary_text(
        self,
        raw_count,
        loaded_count,
        parse_error_count,
        bifurcating_count,
        analysis_count,
    ):
        sampling_text = 'Enabled' if self.tree_collection_options.enable_random_sampling else 'Disabled'

        return (
            f"Tree set file:\n{self.current_tree_collection_path or 'Not imported'}\n\n"
            f"Total trees in file: {raw_count}\n"
            f"Pre-import burn-in: {self.tree_collection_options.pre_burnin} (reimport the tree set to apply changes)\n"
            f"Loaded trees: {loaded_count}\n"
            f"Parse failures: {parse_error_count}\n"
            f"Imported bifurcating trees: {bifurcating_count}\n"
            f"Post-import burn-in: {self.tree_collection_options.post_burnin}\n"
            f"Random tree sampling: {sampling_text}\n"
            f"Random sample size: {self.tree_collection_options.random_sample_size}\n"
            f"Analysis trees: {analysis_count}\n\n"
            f"Consensus tree:\n{self._get_consensus_tree_summary_text()}"
        )

    def _build_tree_collection_import_status_text(self, file_path, raw_count, bifurcating_count):
        return (
            f"Tree set imported: {file_path} | Total trees={raw_count} | "
            f"Imported bifurcating trees={bifurcating_count}"
        )

    def _build_diva_summary_text(self, result):
        node_count = len(getattr(result, "node_results", {}) or {})
        warning_count = len(getattr(result, "parse_warnings", []) or [])

        return (
            f"DIVA completed\n\n"
            f"Parsed nodes: {node_count}\n"
            f"Warnings: {warning_count}\n\n"
            f"Consensus tree:\n{self._get_consensus_tree_summary_text()}"
        )

    def _build_sdiva_summary_text(self, result):
        warning_count = len(getattr(result, "parse_warnings", []) or [])
        node_count = len(getattr(result, "node_results", {}) or {})
        config_path = str(getattr(result, "config_path", "") or "").strip()

        lines = [
            "S-DIVA completed",
            "",
        ]
        lines.extend(self._tree_set_accounting_lines(result))
        lines.extend([
            f"Aggregated nodes: {node_count}",
            f"Warnings: {warning_count}",
        ])
        if config_path:
            lines.append(f"Configuration file: {config_path}")
        lines.extend([
            "",
            "Consensus tree:",
            self._get_consensus_tree_summary_text(),
        ])

        return "\n".join(lines)

    def _build_dec_summary_text(self, result):
        node_count = len(getattr(result, "node_results", {}) or {})
        warning_count = len(getattr(result, "parse_warnings", []) or [])
        model_name = str(getattr(result, "model_name", "DEC") or "DEC")

        return (
            f"{model_name} completed\n\n"
            f"Parsed nodes: {node_count}\n"
            f"Warnings: {warning_count}\n\n"
            f"Consensus tree:\n{self._get_consensus_tree_summary_text()}"
        )

    def _build_sdec_summary_text(self, result):
        node_count = len(getattr(result, "node_results", {}) or {})
        warning_count = len(getattr(result, "parse_warnings", []) or [])
        lines = ["S-DEC completed", ""]
        lines.extend(self._tree_set_accounting_lines(result))
        lines.extend([
            f"Parsed nodes: {node_count}",
            f"Warnings: {warning_count}",
            "",
            "Consensus tree:",
            self._get_consensus_tree_summary_text(),
        ])
        return "\n".join(lines)

    def _build_biogeobears_summary_text(self, result):
        node_count = len(getattr(result, "node_results", {}) or {})
        warning_count = len(getattr(result, "parse_warnings", []) or [])
        method_name = str(getattr(result, "model_name", "") or "BioGeoBEARS")
        input_tree_count = int(getattr(result, "input_tree_count", 1) or 1)
        effective_tree_count = int(getattr(result, "effective_tree_count", 1) or 1)
        tree_lines = ""
        if input_tree_count > 1 or method_name.startswith(("S-BioGeoBEARS", "S-biogeo-rs")):
            tree_lines = "\n".join(self._tree_set_accounting_lines(result)) + "\n"
        stats_lines = self._build_model_statistic_summary_lines(result, limit=8)
        if stats_lines:
            tree_lines += "\nStatistics:\n" + "\n".join(stats_lines) + "\n"

        return (
            f"{method_name} completed\n\n"
            f"{tree_lines}"
            f"Parsed nodes: {node_count}\n"
            f"Warnings: {warning_count}\n\n"
            f"Consensus tree:\n{self._get_consensus_tree_summary_text()}"
        )

    def _build_trait_summary_text(self, result):
        method_name = str(getattr(result, "model_name", "") or "Trait Reconstruction")
        node_count = len(getattr(result, "node_results", {}) or {})
        warning_count = len(getattr(result, "parse_warnings", []) or [])
        stats_lines = self._build_model_statistic_summary_lines(result, limit=8)
        lines = [method_name + " completed", ""]
        if self._is_trait_statistics_result(result):
            lines.append("Output: model-level statistics (no internal-node ancestral estimates)")
        else:
            lines.append("Reconstructed internal nodes: %s" % node_count)
        if stats_lines:
            lines.extend(["", "Statistics:"])
            lines.extend(stats_lines)
        lines.extend([
            "",
            "Warnings: %s" % warning_count,
            "",
            "Current reference tree:",
            self._get_consensus_tree_summary_text(),
        ])
        return "\n".join(lines)

    def _tree_set_accounting_lines(self, result):
        legacy_count = int(getattr(result, "tree_count_total", 0) or 0)
        input_count = int(getattr(result, "input_tree_count", 0) or legacy_count)
        effective_count = int(getattr(result, "effective_tree_count", 0) or legacy_count)
        lines = [
            "Input trees: %s" % input_count,
            "Effective trees: %s" % effective_count,
            "Failed trees: %s" % int(getattr(result, "failed_tree_count", 0) or 0),
            "Trees with no reference-node contributions: %s" % int(getattr(result, "unmatched_tree_count", 0) or 0),
            "Unmatched clade-tree records: %s" % int(
                getattr(result, "unmatched_clade_count", 0) or 0
            ),
        ]
        failure_reasons = list(getattr(result, "tree_failure_reasons", []) or [])
        if failure_reasons:
            lines.append("Failure reasons:")
            lines.extend("  - %s" % str(reason) for reason in failure_reasons[:5])
            if len(failure_reasons) > 5:
                lines.append("  - ... See Information / Log for %s additional entries" % (len(failure_reasons) - 5))
        return lines

    def _build_model_statistic_summary_lines(self, result, limit=8):
        stats = dict(getattr(result, "model_statistics", {}) or {})
        summaries = stats.get("numeric_summaries", {})
        if not summaries:
            return []
        skip = {"Tree No", "Iteration"}
        lines = []
        for name, summary in summaries.items():
            if str(name) in skip:
                continue
            try:
                mean = self._fmt_float(summary.get("mean"))
                min_value = self._fmt_float(summary.get("min"))
                max_value = self._fmt_float(summary.get("max"))
                n = str(summary.get("n", ""))
            except Exception:
                continue
            lines.append("%s: mean=%s, min=%s, max=%s, n=%s" % (name, mean, min_value, max_value, n))
            if len(lines) >= int(limit):
                break
        return lines

    def _build_biogeobears_model_test_summary_text(self, result):
        best_row = self._get_bgb_model_test_best_row(result)
        criterion = str(getattr(result, "criterion_used", "") or "AICc")
        model_count = len(getattr(result, "rows", []) or [])
        model_count = len(getattr(result, "rows", []) or [])
        model_count = len(getattr(result, "rows", []) or [])

        lines = []
        lines.append("%s model comparison completed" % getattr(result, "backend", "BioGeoBEARS R"))
        lines.append("")
        rust = getattr(result, "backend", "") == "biogeo-rs"
        lines.append(f"{'Eligible' if rust else 'Successful'} models: {result.effective_model_count}")
        lines.append(f"{'Not eligible' if rust else 'Failed'} models: {result.failed_model_count}")
        lines.append(f"Comparison criterion: {criterion}")

        if best_row is not None:
            delta_value = self._get_bgb_model_test_delta(best_row, criterion)
            lines.append(f"Recommended model: {best_row.display_name}")
            lines.append(f"Model weight: {self._fmt_float(best_row.weight)}")
            lines.append(f"Δ{criterion}: {self._fmt_float(delta_value)}")
            lines.append("")
            lines.append(
                f"Interpretation: among the {model_count} candidate models, this model has the highest support "
                "after accounting for fit and model complexity."
            )
        else:
            lines.append("Recommended model: None")
            lines.append("")
            lines.append("Interpretation: no recommended model could be determined. Check the run diagnostics.")

        lines.append("")
        lines.append("Notes:")
        lines.append("Lower AICc is better; a smaller delta AICc indicates a model closer to the best model.")
        lines.append("Model weights represent relative support within the current candidate set.")

        return "\n".join(lines)

    def _fmt_float(self, value, digits=4):
        if value is None:
            return ""
        try:
            return f"{float(value):.{digits}f}"
        except Exception:
            return str(value)



    def _build_diva_status_text(self, result):
        node_count = len(getattr(result, "node_results", {}) or {})
        warning_count = len(getattr(result, "parse_warnings", []) or [])
        return f"DIVA completed: nodes={node_count}, warnings={warning_count}"

    def _build_sdiva_status_text(self, result):
        warning_count = len(getattr(result, "parse_warnings", []) or [])
        node_count = len(getattr(result, "node_results", {}) or {})
        legacy_count = int(getattr(result, "tree_count_total", 0) or 0)
        input_count = int(getattr(result, "input_tree_count", 0) or legacy_count)
        effective_count = int(getattr(result, "effective_tree_count", 0) or legacy_count)
        failed_count = int(getattr(result, "failed_tree_count", 0) or 0)
        return (
            f"S-DIVA completed: effective trees={effective_count}/{input_count}, "
            f"failed={failed_count}, nodes={node_count}, warnings={warning_count}"
        )

    def _build_dec_status_text(self, result):
        node_count = len(getattr(result, "node_results", {}) or {})
        warning_count = len(getattr(result, "parse_warnings", []) or [])
        model_name = str(getattr(result, "model_name", "DEC") or "DEC")
        return f"{model_name} completed: nodes={node_count}, warnings={warning_count}"

    def _build_sdec_status_text(self, result):
        input_tree_count = int(getattr(result, "input_tree_count", 0) or 0)
        effective_tree_count = int(getattr(result, "effective_tree_count", 0) or 0)
        failed_tree_count = int(getattr(result, "failed_tree_count", 0) or 0)
        node_count = len(getattr(result, "node_results", {}) or {})
        return (
            f"S-DEC completed: effective trees={effective_tree_count}/{input_tree_count}, "
            f"failed={failed_tree_count}, nodes={node_count}"
        )

    def _build_biogeobears_status_text(self, result):
        method_name = str(getattr(result, "model_name", "") or "BioGeoBEARS")
        node_count = len(getattr(result, "node_results", {}) or {})
        input_tree_count = int(getattr(result, "input_tree_count", 1) or 1)
        effective_tree_count = int(getattr(result, "effective_tree_count", 1) or 1)
        if input_tree_count > 1 or method_name.startswith(("S-BioGeoBEARS", "S-biogeo-rs")):
            failed_tree_count = int(getattr(result, "failed_tree_count", 0) or 0)
            return (
                f"{method_name} completed: effective trees={effective_tree_count}/{input_tree_count}, "
                f"failed={failed_tree_count}, nodes={node_count}"
            )
        return f"{method_name} completed: nodes={node_count}"

    def _build_trait_status_text(self, result):
        method_name = str(getattr(result, "model_name", "") or "Trait Reconstruction")
        warning_count = len(getattr(result, "parse_warnings", []) or [])
        if self._is_trait_statistics_result(result):
            sample_count = int(dict(getattr(result, "model_statistics", {}) or {}).get("sample_count", 0) or 0)
            return "%s completed: statistics rows=%s, warnings=%s" % (
                method_name,
                sample_count,
                warning_count,
            )
        node_count = len(getattr(result, "node_results", {}) or {})
        return "%s completed: nodes=%s, warnings=%s" % (method_name, node_count, warning_count)

    def _update_analysis_feedback(self, method_name, result):
        if self._is_trait_method(method_name):
            self._set_center_info(self._build_trait_summary_text(result))
            self._set_status_message(self._build_trait_status_text(result))
        elif self._is_biogeobears_method(method_name):
            self._set_center_info(self._build_biogeobears_summary_text(result))
            self._set_status_message(self._build_biogeobears_status_text(result))
        elif method_name == "S-DEC":
            self._set_center_info(self._build_sdec_summary_text(result))
            self._set_status_message(self._build_sdec_status_text(result))
        elif method_name == "DEC":
            self._set_center_info(self._build_dec_summary_text(result))
            self._set_status_message(self._build_dec_status_text(result))
        elif method_name == "S-DIVA":
            self._set_center_info(self._build_sdiva_summary_text(result))
            self._set_status_message(self._build_sdiva_status_text(result))
        else:
            self._set_center_info(self._build_diva_summary_text(result))
            self._set_status_message(self._build_diva_status_text(result))

    def _get_consensus_tree_summary_text(self):
        if self.current_tree is None:
            return 'Not imported'

        try:
            leaf_count = len(self.current_tree.get_leaf_names())
        except Exception:
            leaf_count = 0

        tree_name = self.current_tree_path if self.current_tree_path else 'Imported'
        return f"{tree_name} | tips={leaf_count}"

    def _refresh_consensus_tree_summary(self):
        self.tree_collection_panel.set_consensus_tree_summary(
            self._get_consensus_tree_summary_text()
        )

    def _update_taxon_match(self):
        if not self.current_tree or not self.current_matrix:
            self.match_info_box.setPlainText("Import both a tree and a matrix to inspect taxon matching.")
            return

        tree_taxa = self.current_tree.get_leaf_names()
        matrix_taxa = self.current_matrix.taxa_names if self.current_matrix else []
        result = self.taxon_match_service.match(tree_taxa, matrix_taxa)

        ambiguous = result.get("ambiguous") or []
        unmatched = result.get("unmatched") or []
        only_in_matrix = result.get("only_in_matrix") or []
        lines = [
            "Analysis taxon matching",
            "Mode: normalized + unique prefix",
            "Matched tree taxa: %d" % result["matched_count"],
            "  exact: %d" % result.get("exact_count", 0),
            "  normalized: %d" % result.get("normalized_count", 0),
            "  prefix: %d" % result.get("prefix_count", 0),
            "Taxon-name ambiguous tree taxa: %d" % result.get("ambiguous_count", 0),
            "Taxon-name unmatched tree taxa: %d" % result.get("unmatched_count", 0),
            "Matrix taxa not matched by tree: %d" % result["only_in_matrix_count"],
        ]
        if ambiguous:
            lines.extend(["", "Taxon-name ambiguous tree taxa:"])
            for row in ambiguous[:50]:
                lines.append("  %s -> %s" % (row.get("source_taxon", ""), row.get("candidates", "")))
            if len(ambiguous) > 50:
                lines.append("  ... %d more" % (len(ambiguous) - 50))
        if unmatched:
            lines.extend(["", "Taxon-name unmatched tree taxa:"])
            lines.extend("  %s" % name for name in [row.get("source_taxon", "") for row in unmatched[:50]])
            if len(unmatched) > 50:
                lines.append("  ... %d more" % (len(unmatched) - 50))
        if only_in_matrix:
            lines.extend(["", "Matrix taxa not matched by tree:"])
            lines.extend("  %s" % name for name in only_in_matrix[:50])
            if len(only_in_matrix) > 50:
                lines.append("  ... %d more" % (len(only_in_matrix) - 50))
        self.match_info_box.setPlainText("\n".join(lines))

    def _load_tree_from_path(self, file_path):
        newick_text = self.tree_reader.read_tree(file_path)

        from infrastructure.tree.ete_renderer import EteTreeRenderer
        renderer = EteTreeRenderer()
        renderer.load_tree(newick_text)

        self.current_tree = renderer.get_tree()
        self.current_tree_path = file_path
        self.current_dec_config = None
        self.current_bayestraits_config = None
        self.current_phytools_config = None
        self.current_corhmm_config = None
        self.current_sphytools_config = None
        self.current_ape_config = None
        self.current_sape_config = None
        self._clear_analysis_results(clear_diva=True, clear_sdiva=True)

        leaf_count = len(renderer.get_leaf_names())
        self.append_run_log("Load tree successfully: %s" % file_path)
        self.append_run_log("Using Tree: %s" % newick_text.strip())
        self._set_center_info(self._build_tree_loaded_summary_text(file_path, leaf_count))

        if self.current_matrix is not None:
            self._update_taxon_match()

        self._refresh_consensus_tree_summary()
        if self.current_project is None:
            self._refresh_result_window_if_open()
        QTimer.singleShot(0, self._preserve_workspace_split)

    def _load_matrix_from_path(self, file_path, preferred_column=None):
        matrix = self.matrix_reader.read(file_path)
        self.current_matrix = matrix
        state_columns = [
            str(col).strip()
            for col in list(getattr(matrix, "state_columns", []) or [])
            if str(col).strip()
        ]
        preferred = str(preferred_column or "").strip()
        self.current_selected_trait_column = (
            preferred if preferred in state_columns else (state_columns[0] if state_columns else "")
        )
        self.current_matrix_profiles = self._build_matrix_profiles(
            matrix,
            preferred_column=self.current_selected_trait_column,
        )
        self.current_sdiva_config = None
        self.current_dec_config = None
        self.current_bayestraits_config = None
        self.current_phytools_config = None
        self.current_corhmm_config = None
        self.current_sphytools_config = None
        self.current_ape_config = None
        self.current_sape_config = None
        self._clear_analysis_results(clear_diva=True, clear_sdiva=True)

        self.matrix_preview.load_matrix(matrix, selected_trait_column=self.current_selected_trait_column)
        self.append_run_log("Load States Successfully: %s" % file_path)
        self._update_taxon_match()
        # Project callers update object IDs and clear the old result after loading.
        if self.current_project is None:
            self._refresh_result_window_if_open()
        QTimer.singleShot(0, self._preserve_workspace_split)

    def _load_project_spatial_sources(self, force=False):
        if self.current_project is None:
            if self.current_spatial_project is None:
                self.current_spatial_project = SpatialDataProject()
            return self.current_spatial_project

        active_occurrence_id = self.current_project.active_object_ids.get("occurrence", "")
        active_area_id = self.current_project.active_object_ids.get("area_definition", "")
        active_range_id = self.current_project.active_object_ids.get("range_matrix", "")
        active_assignment_id = self.current_project.active_object_ids.get(
            "spatial_assignment",
            "",
        )
        occurrence_item = self.current_project.object_by_id(
            active_occurrence_id
        )
        area_item = self.current_project.object_by_id(
            active_area_id
        )
        range_item = self.current_project.object_by_id(active_range_id)
        assignment_item = self.current_project.object_by_id(
            active_assignment_id
        )
        if occurrence_item is None and area_item is None:
            if self.current_spatial_project is None:
                self.current_spatial_project = SpatialDataProject()
            return self.current_spatial_project

        occurrence_path = (
            self.project_service.verify_object_path(self.current_project, occurrence_item)
            if occurrence_item is not None
            else None
        )
        area_path = (
            self.project_service.verify_object_path(self.current_project, area_item)
            if area_item is not None
            else None
        )
        current = self.current_spatial_project
        if current is not None and not force:
            occurrence_matches = (
                occurrence_path is None
                and not list(getattr(current, "occurrences", []) or [])
            ) or (
                occurrence_path is not None
                and Path(str(getattr(current, "occurrence_source_path", "") or "")).resolve()
                == occurrence_path.resolve()
            )
            area_matches = (
                area_path is None
                and not list(getattr(current, "areas", []) or [])
            ) or (
                area_path is not None
                and Path(str(getattr(current, "area_source_path", "") or "")).resolve()
                == area_path.resolve()
            )
            identity_matches = all(
                (
                    str(getattr(current, "_project_occurrence_object_id", "") or "")
                    == str(active_occurrence_id or ""),
                    str(getattr(current, "_project_area_object_id", "") or "")
                    == str(active_area_id or ""),
                    str(getattr(current, "_project_range_matrix_object_id", "") or "")
                    == str(active_range_id or ""),
                    str(getattr(current, "_project_assignment_object_id", "") or "")
                    == str(active_assignment_id or ""),
                )
            )
            if occurrence_matches and area_matches and identity_matches:
                return current

        spatial_project = SpatialDataProject()
        if occurrence_path is not None:
            records, issues = self.spatial_data_service.import_occurrences_csv(
                str(occurrence_path)
            )
            spatial_project.occurrences = records
            spatial_project.occurrence_source_path = str(occurrence_path)
            spatial_project.qa_issues.extend(issues)
        if area_path is not None:
            areas, issues = self.spatial_data_service.import_area_geojson(str(area_path))
            spatial_project.areas = areas
            spatial_project.area_source_path = str(area_path)
            spatial_project.qa_issues.extend(issues)

        range_metadata = dict(getattr(range_item, "metadata", {}) or {})
        range_matches_sources = (
            range_item is not None
            and self.current_matrix is not None
            and range_metadata.get("generated_from_occurrence_object_id")
            == (occurrence_item.object_id if occurrence_item is not None else "")
            and range_metadata.get("generated_from_area_definition_object_id")
            == (area_item.object_id if area_item is not None else "")
        )
        if range_matches_sources:
            spatial_project.encoded_matrix = self.current_matrix
            assignment_metadata = dict(getattr(assignment_item, "metadata", {}) or {})
            if (
                assignment_item is not None
                and assignment_item.object_type == "spatial_assignment"
                and assignment_metadata.get("range_matrix_object_id") == range_item.object_id
                and assignment_item.generated_by_run_id == range_item.generated_by_run_id
            ):
                assignment_path = self.project_service.verify_object_path(
                    self.current_project,
                    assignment_item,
                )
                spatial_project.encoded_audit_rows = (
                    self.spatial_data_service.read_encoding_audit_csv(
                        str(assignment_path)
                    )
                )
        spatial_project._project_occurrence_object_id = str(active_occurrence_id or "")
        spatial_project._project_area_object_id = str(active_area_id or "")
        spatial_project._project_range_matrix_object_id = str(active_range_id or "")
        spatial_project._project_assignment_object_id = str(active_assignment_id or "")
        self.current_spatial_project = spatial_project
        return spatial_project

    def open_spatial_data_manager(self, initial_imports=None):
        if self._analysis_input_change_blocked():
            return
        if self.current_project is not None:
            try:
                self._load_project_spatial_sources()
            except Exception as exc:
                QMessageBox.critical(self, "Open Spatial Data Failed", str(exc))
                return
        tree_taxa = []
        if self.current_tree is not None:
            try:
                tree_taxa = list(self.current_tree.get_leaf_names())
            except Exception:
                tree_taxa = []
        matrix_taxa = list(getattr(self.current_matrix, "taxa_names", []) or []) if self.current_matrix is not None else []
        matching_source_names = {}
        if self.current_project is not None:
            for role, key in (("tree", "active_tree"), ("range_matrix", "active_matrix")):
                item = self.current_project.object_by_id(self.current_project.active_object_ids.get(role, ""))
                if item is not None:
                    matching_source_names[key] = item.name
            matching_source_names["tree"] = matching_source_names.get("active_tree", "")
        if self.current_matrix is not None and not matching_source_names.get("active_matrix"):
            matching_source_names["active_matrix"] = str(getattr(self.current_matrix, "source_path", ""))
        def prepare_import(project, path):
            if not self._prepare_spatial_import(project, path):
                return False
            if initial_imports:
                for role in ("occurrence", "area_definition"):
                    self._register_project_spatial_source(project, role)
                self._refresh_project_explorer()
            return True

        dialog = SpatialDataManagerDialog(
            service=self.spatial_data_service,
            project=self.current_spatial_project,
            tree_taxa=tree_taxa,
            matrix_taxa=matrix_taxa,
            apply_matrix_callback=self._apply_spatial_encoded_matrix,
            prepare_import_callback=prepare_import,
            initial_imports=initial_imports if isinstance(initial_imports, (list, tuple)) else None,
            matching_source_names=matching_source_names,
            parent=self,
        )
        dialog.exec_()
        self.current_spatial_project = dialog.project()
        if self.current_project is not None:
            try:
                self._register_project_spatial_source(
                    self.current_spatial_project,
                    "occurrence",
                )
                self._register_project_spatial_source(
                    self.current_spatial_project,
                    "area_definition",
                )
                self.project_service.save(self.current_project)
                self._refresh_project_explorer()
            except Exception as exc:
                QMessageBox.critical(self, "Save Spatial Data Failed", str(exc))

    def open_region_geojson_builder(self):
        if self._analysis_input_change_blocked():
            return
        dialog = RegionGeoJsonBuilderDialog(
            spatial_service=self.spatial_data_service,
            load_areas_callback=self._load_spatial_areas_from_builder,
            parent=self,
        )
        dialog.exec_()

    def _load_spatial_areas_from_builder(self, areas, source_path, issues):
        previous = self.current_spatial_project or SpatialDataProject()
        candidate = replace(previous, areas=list(areas or []), area_source_path=str(source_path or ""),
                            qa_issues=list(previous.qa_issues) + list(issues or []),
                            encoded_matrix=None, encoded_audit_rows=[])
        if not self._prepare_spatial_import(candidate, source_path):
            return False
        self.current_spatial_project = candidate
        self.append_run_log(
            "Loaded region GeoJSON areas into spatial project: %s area(s) from %s"
            % (len(self.current_spatial_project.areas), source_path)
        )
        if self.current_project is not None:
            self._register_project_spatial_source(
                self.current_spatial_project,
                "area_definition",
            )
            self._refresh_project_explorer()
        return True

    def _prepare_spatial_import(self, spatial_project, source_path):
        if self.current_project is not None:
            return True
        if not spatial_project.occurrences and not spatial_project.areas:
            raise ValueError("No occurrence records or area polygons were found. Choose a file containing spatial data.")
        inputs = []
        with TemporaryDirectory(prefix="rasp5_spatial_") as temporary:
            if spatial_project.occurrences:
                path = Path(temporary) / "occurrences.csv"
                self.spatial_data_service.write_occurrences_csv(spatial_project.occurrences, path)
                origin = spatial_project.occurrence_source_path or str(source_path)
                inputs.append({
                    "source_path": str(path), "display_path": origin, "object_type": "occurrence",
                    "name": Path(origin).stem,
                    "metadata": {
                        "record_count": len(spatial_project.occurrences),
                        "representation": "effective_occurrence_records",
                        "effective_records_sha256": self.spatial_data_service.occurrence_records_fingerprint(
                            spatial_project.occurrences),
                        "source_origin": origin, "imported_from": origin,
                    },
                })
            if spatial_project.areas:
                path = Path(temporary) / "areas.geojson"
                self.spatial_data_service.write_area_geojson(spatial_project.areas, path)
                origin = spatial_project.area_source_path or str(source_path)
                inputs.append({
                    "source_path": str(path), "display_path": origin, "object_type": "area_definition",
                    "name": Path(origin).stem,
                    "metadata": {
                        "area_count": len(spatial_project.areas),
                        "area_codes": [area.area_code for area in spatial_project.areas],
                        "representation": "effective_geometry_labels_and_colors",
                        "source_origin": origin, "imported_from": origin,
                    },
                })
            if not self._create_project_for_import(inputs, Path(source_path).stem):
                return False
        for role, attribute in (("occurrence", "occurrence_source_path"),
                                ("area_definition", "area_source_path")):
            item = self.current_project.object_by_id(self.current_project.active_object_ids.get(role, ""))
            if item is not None:
                setattr(spatial_project, attribute, str(self.project_service.resolve_object_path(self.current_project, item)))
        self.current_spatial_project = spatial_project
        self._refresh_project_explorer()
        return True

    def _register_project_spatial_source(self, spatial_project, object_type):
        if self.current_project is None or spatial_project is None:
            return None
        if object_type == "occurrence":
            source_text = str(getattr(spatial_project, "occurrence_source_path", "") or "")
            records = list(getattr(spatial_project, "occurrences", []) or [])
            if not records:
                return None
            metadata = {
                "record_count": len(records),
                "representation": "effective_occurrence_records",
                "effective_records_sha256": (
                    self.spatial_data_service.occurrence_records_fingerprint(records)
                ),
            }
            role = "occurrence"
            suffix = ".csv"
        elif object_type == "area_definition":
            source_text = str(getattr(spatial_project, "area_source_path", "") or "")
            areas = list(getattr(spatial_project, "areas", []) or [])
            if not areas:
                return None
            metadata = {
                "area_count": len(areas),
                "area_codes": [str(getattr(area, "area_code", "") or "") for area in areas],
                "representation": "effective_geometry_labels_and_colors",
            }
            role = "area_definition"
            suffix = ".geojson"
        else:
            raise ValueError("Unsupported spatial project object type: %s" % object_type)
        source_name = Path(source_text).stem if source_text else object_type.replace("_", " ")
        source_path = Path(source_text) if source_text else None
        if source_path is not None and not source_path.is_absolute():
            source_path = Path(self.current_project.root_path) / source_path
        active_source_item = self.current_project.object_by_id(
            self.current_project.active_object_ids.get(role, "")
        )
        use_source_file = False
        if (
            object_type == "occurrence"
            and source_path is not None
            and source_path.is_file()
            and active_source_item is not None
            and dict(active_source_item.metadata or {}).get("representation")
            == "effective_occurrence_records"
            and dict(active_source_item.metadata or {}).get("effective_records_sha256")
            == metadata["effective_records_sha256"]
        ):
            try:
                active_source_path = self.project_service.verify_object_path(
                    self.current_project,
                    active_source_item,
                )
                use_source_file = active_source_path.resolve() == source_path.resolve()
            except (FileNotFoundError, ValueError):
                use_source_file = False
        if use_source_file:
            item = self.project_service.import_data_object(
                self.current_project,
                source_path,
                object_type,
                name=source_name,
                metadata=metadata,
            )
        else:
            with TemporaryDirectory(prefix="rasp5_spatial_") as temporary_root:
                normalized_path = Path(temporary_root) / ("effective" + suffix)
                if object_type == "occurrence":
                    self.spatial_data_service.write_occurrences_csv(records, normalized_path)
                else:
                    self.spatial_data_service.write_area_geojson(areas, normalized_path)
                item = self.project_service.import_data_object(
                    self.current_project,
                    normalized_path,
                    object_type,
                    name=source_name,
                    metadata=metadata,
                )
        item.metadata.update(metadata)
        item.metadata.setdefault("source_origin", source_text)
        if item.metadata.get("source_origin"):
            item.metadata["imported_from"] = item.metadata["source_origin"]
        managed_path = self.project_service.resolve_object_path(self.current_project, item)
        if object_type == "occurrence":
            spatial_project.occurrence_source_path = str(managed_path)
        else:
            spatial_project.area_source_path = str(managed_path)
        self.project_service.set_active_object(self.current_project, role, item.object_id)
        return item

    def _apply_spatial_encoded_matrix(self, matrix, spatial_project=None, encoding_config=None):
        if spatial_project is not None:
            self.current_spatial_project = spatial_project
        project_item = None
        assignment_item = None
        matrix_path = ""
        if self.current_project is not None:
            if self.current_spatial_project is None:
                raise ValueError("Spatial occurrences and area definitions are not loaded.")
            occurrence_item = self._register_project_spatial_source(
                self.current_spatial_project,
                "occurrence",
            )
            area_item = self._register_project_spatial_source(
                self.current_spatial_project,
                "area_definition",
            )
            input_ids = [
                item.object_id
                for item in (occurrence_item, area_item)
                if item is not None
            ]
            requested_config = dict(encoding_config or {})
            requested_config["area_codes"] = list(
                getattr(matrix, "state_columns", []) or []
            )
            run = self.project_service.begin_analysis_run(
                self.current_project,
                "Spatial range encoding",
                input_ids,
                requested_config=requested_config,
            )
            try:
                run_dir = self.project_service.resolve_relative_path(
                    self.current_project,
                    run.run_directory,
                )
                matrix_path = str(run_dir / "range_matrix.csv")
                assignment_path = str(run_dir / "spatial_assignment.csv")
                self.spatial_data_service.write_state_matrix_csv(matrix, matrix_path)
                audit_rows = list(
                    getattr(self.current_spatial_project, "encoded_audit_rows", []) or []
                )
                self.spatial_data_service.write_encoding_audit_csv(
                    audit_rows,
                    assignment_path,
                )
                diagnostics = self.spatial_data_service.build_encoding_diagnostics(
                    occurrences=list(
                        getattr(self.current_spatial_project, "occurrences", []) or []
                    ),
                    areas=list(getattr(self.current_spatial_project, "areas", []) or []),
                    matrix=matrix,
                    audit_rows=audit_rows,
                )
                project_item = self.project_service.register_result_object(
                    self.current_project,
                    run.run_id,
                    object_type="range_matrix",
                    name="Spatial range matrix %s" % run.run_id,
                    result_path=matrix_path,
                    metadata={
                        "row_count": int(matrix.row_count()),
                        "state_columns": list(getattr(matrix, "state_columns", []) or []),
                        "matrix_role": "range",
                        "generated_from_occurrence_object_id": (
                            occurrence_item.object_id if occurrence_item is not None else ""
                        ),
                        "generated_from_area_definition_object_id": (
                            area_item.object_id if area_item is not None else ""
                        ),
                    },
                )
                assignment_item = self.project_service.register_result_object(
                    self.current_project,
                    run.run_id,
                    object_type="spatial_assignment",
                    name="Spatial assignment %s" % run.run_id,
                    result_path=assignment_path,
                    metadata={
                        "row_count": len(audit_rows),
                        "status_counts": dict(diagnostics.get("status_counts", {}) or {}),
                        "range_matrix_object_id": project_item.object_id,
                    },
                )
                project_item.metadata["spatial_assignment_object_id"] = assignment_item.object_id
                self.project_service.complete_analysis_run(
                    self.current_project,
                    run.run_id,
                    effective_parameters={
                        "taxon_count": int(matrix.row_count()),
                        "area_count": len(list(getattr(matrix, "state_columns", []) or [])),
                        "area_codes": list(getattr(matrix, "state_columns", []) or []),
                        "assignment_diagnostics": diagnostics,
                    },
                    engine={"name": "RASP5 spatial encoder"},
                )
            except Exception as exc:
                self._record_project_run_failure(
                    self.current_project,
                    run.run_id,
                    str(exc),
                )
                raise
            self._load_matrix_from_path(matrix_path)
            self.project_service.set_active_object(
                self.current_project,
                "range_matrix",
                project_item.object_id,
            )
            self.project_service.set_active_object(
                self.current_project,
                "spatial_assignment",
                assignment_item.object_id,
            )
            self.project_service.set_active_object(self.current_project, "trait_dataset", "")
            self._clear_project_reconstruction_selection()
            self.project_service.set_active_object(self.current_project, "bsm_event_set", "")
            self.project_service.save(self.current_project)
            self.current_spatial_project.encoded_matrix = self.current_matrix
            self._refresh_project_explorer(select_object_id=project_item.object_id)
        else:
            self.current_matrix = matrix
            state_columns = [
                str(col).strip()
                for col in list(getattr(matrix, "state_columns", []) or [])
                if str(col).strip()
            ]
            self.current_selected_trait_column = state_columns[0] if state_columns else ""
            self.current_matrix_profiles = self._build_matrix_profiles(
                matrix,
                preferred_column=self.current_selected_trait_column,
            )
            self.current_sdiva_config = None
            self.current_dec_config = None
            self.current_bayestraits_config = None
            self.current_phytools_config = None
            self.current_corhmm_config = None
            self.current_sphytools_config = None
            self.current_ape_config = None
            self.current_sape_config = None
            self._clear_analysis_results(clear_diva=True, clear_sdiva=True)
            self.matrix_preview.load_matrix(
                matrix,
                selected_trait_column=self.current_selected_trait_column,
            )

        self.append_run_log(
            "Apply spatial encoded matrix: %s"
            % str(matrix_path or getattr(matrix, "source_path", "") or "spatial://encoded_occurrences")
        )
        self._set_center_info(
            "Spatial encoded matrix applied.\n"
            "Taxa: %d\n"
            "Areas: %d\n"
            "Columns: %s"
            % (
                len(getattr(matrix, "taxa_names", []) or []),
                len(getattr(matrix, "state_columns", []) or []),
                ", ".join(getattr(matrix, "state_columns", []) or []),
            )
        )
        self._update_taxon_match()
        self._refresh_result_window_if_open()
        QTimer.singleShot(0, self._preserve_workspace_split)

    def _on_matrix_trait_column_selected(self, column_name):
        column = str(column_name or "").strip()
        if not column:
            return
        if self.current_matrix is None:
            return
        state_columns = [
            str(col).strip()
            for col in list(getattr(self.current_matrix, "state_columns", []) or [])
            if str(col).strip()
        ]
        if column not in state_columns:
            return
        if column == str(self.current_selected_trait_column or ""):
            return
        if self._analysis_input_change_blocked():
            return
        self.current_selected_trait_column = column
        if self.current_bayestraits_config is not None and column in list(getattr(self.current_bayestraits_config, "trait_columns", []) or []):
            self.current_bayestraits_config.trait_column = column
        if self.current_sbayestraits_config is not None and column in list(self.current_sbayestraits_config.trait_columns):
            self.current_sbayestraits_config.trait_column = column
        if self.current_phytools_config is not None and column in list(getattr(self.current_phytools_config, "trait_columns", []) or []):
            self.current_phytools_config.trait_column = column
        if self.current_sphytools_config is not None and column in list(getattr(self.current_sphytools_config, "trait_columns", []) or []):
            self.current_sphytools_config.trait_column = column
        if self.current_ape_config is not None and column in list(getattr(self.current_ape_config, "trait_columns", []) or []):
            self.current_ape_config.trait_column = column
        if self.current_sape_config is not None and column in list(getattr(self.current_sape_config, "trait_columns", []) or []):
            self.current_sape_config.trait_column = column
        self.current_matrix_profiles = self._build_matrix_profiles(
            self.current_matrix,
            preferred_column=column,
        )
        self.append_run_log("Selected trait column: %s" % column)

    def _build_matrix_profiles(self, matrix, preferred_column=None):
        profile = {
            "trait_columns": [
                str(col).strip()
                for col in list(getattr(matrix, "state_columns", []) or [])
                if str(col).strip()
            ],
            "range": None,
            "range_error": "",
            "preferred_column": str(preferred_column or "").strip(),
        }
        try:
            range_profile = self._detect_range_profile(
                matrix,
                preferred_column=preferred_column,
            )
            if range_profile:
                profile["range"] = range_profile
        except Exception as exc:
            profile["range_error"] = str(exc)
        return profile

    def _detect_range_profile(self, matrix, preferred_column=None):
        from application.services.range_input_detection import binary_columns, detect_range_input
        builder = self.dec_service.dataset_builder
        preferred = str(preferred_column or "").strip()
        if preferred and preferred in matrix.state_columns:
            binary = binary_columns(matrix, builder)
            if preferred in binary:
                return self._binary_range_profile(matrix.rows, binary)
            if self._column_looks_numeric(matrix.rows, preferred):
                raise ValueError("Selected column '%s' appears to be numeric/continuous, not an encoded range." % preferred)
            return self._encoded_range_profile(matrix, [preferred])
        detected = detect_range_input(matrix, builder)
        if detected["mode"] == "binary":
            return self._binary_range_profile(matrix.rows, detected["source_columns"])
        return self._encoded_range_profile(matrix, detected["source_columns"])

    def _column_looks_numeric(self, rows, column):
        values = [
            str(row.get(column, "") or "").strip()
            for row in list(rows or [])
            if str(row.get(column, "") or "").strip()
        ]
        if not values:
            return False
        numeric_count = 0
        for value in values:
            try:
                float(value)
                numeric_count += 1
            except Exception:
                pass
        return numeric_count == len(values)

    def _binary_range_profile(self, rows, binary_columns):
        builder = self.dec_service.dataset_builder
        bit_rows = []
        taxon_ranges = []
        for row in rows:
            taxon = str(row.get("Name", "") or "").strip()
            if not taxon:
                continue
            bits = "".join(builder._normalize_presence_value(row.get(col, "")) for col in binary_columns)
            if "1" not in bits:
                raise ValueError("Taxon '%s' has an empty range in binary area columns." % taxon)
            bit_rows.append((taxon, bits))
            taxon_ranges.append("".join(area for area, bit in zip(binary_columns, bits) if bit == "1"))
        if not bit_rows:
            raise ValueError("No valid taxa were found in the binary area columns.")
        return {
            "mode": "binary",
            "area_names": list(binary_columns),
            "rows": bit_rows,
            "taxon_ranges": taxon_ranges,
            "source_columns": list(binary_columns),
        }

    def _area_code_sequence(self, count):
        if int(count or 0) > 26:
            raise ValueError(
                "Area-code mapping currently supports up to 26 areas for legacy range engines; "
                "detected %d areas." % int(count or 0)
            )
        return [chr(ord("A") + index) for index in range(int(count or 0))]

    def _is_single_area_code(self, value):
        text = str(value or "").strip()
        return len(text) == 1 and text.isalnum() and text.upper() == text

    def _build_area_code_mapping(self, area_names):
        labels = [str(area).strip() for area in list(area_names or []) if str(area).strip()]
        if not labels:
            return [], {}, {}
        if len(set(labels)) != len(labels):
            raise ValueError("Duplicate area names detected: %s" % ", ".join(labels))

        if all(self._is_single_area_code(area) for area in labels):
            codes = [area.upper() for area in labels]
            if len(set(codes)) == len(codes):
                return codes, dict(zip(labels, codes)), dict(zip(codes, labels))

        codes = self._area_code_sequence(len(labels))
        return codes, dict(zip(labels, codes)), dict(zip(codes, labels))

    def _coded_taxon_ranges(self, bit_rows, area_codes):
        return [
            "".join(code for code, bit in zip(area_codes, str(bits or "")) if str(bit) == "1")
            for _taxon, bits in list(bit_rows or [])
        ]

    def _make_coded_range_matrix(self, profile, source_matrix=None):
        area_names = list(profile.get("area_names") or [])
        bit_rows = list(profile.get("rows") or [])
        area_codes, label_to_code, code_to_label = self._build_area_code_mapping(area_names)
        source_matrix = source_matrix if source_matrix is not None else self.current_matrix

        row_by_name = {
            str(row.get("Name", "") or "").strip(): row
            for row in list(getattr(source_matrix, "rows", []) or [])
        }
        rows = []
        ids = []
        taxa_names = []
        for taxon, bits in bit_rows:
            source_row = row_by_name.get(str(taxon), {})
            row_id = str(source_row.get("ID", "") or len(rows) + 1)
            row = {"ID": row_id, "Name": str(taxon)}
            for code, bit in zip(area_codes, str(bits or "")):
                row[code] = str(bit)
            rows.append(row)
            ids.append(row_id)
            taxa_names.append(str(taxon))

        matrix = StateMatrix(
            ids=ids,
            taxa_names=taxa_names,
            state_columns=list(area_codes),
            rows=rows,
            source_path=str(getattr(source_matrix, "source_path", "") or ""),
        )
        matrix.area_label_to_code = dict(label_to_code)
        matrix.area_code_to_label = dict(code_to_label)
        matrix.area_display_names = list(area_names)
        matrix.area_code_mapping_enabled = list(area_codes) != list(area_names)
        matrix.range_taxon_ranges = self._coded_taxon_ranges(bit_rows, area_codes)
        return matrix

    def _log_area_code_mapping(self, matrix):
        if not bool(getattr(matrix, "area_code_mapping_enabled", False)):
            return
        mapping = dict(getattr(matrix, "area_code_to_label", {}) or {})
        if not mapping:
            return
        key = tuple(sorted((str(code), str(label)) for code, label in mapping.items()))
        if getattr(self, "_last_logged_area_code_mapping", None) == key:
            return
        self._last_logged_area_code_mapping = key
        parts = ["%s=%s" % (code, label) for code, label in sorted(mapping.items())]
        self.append_run_log(
            "Range matrix area labels were mapped to engine-safe codes: %s"
            % "; ".join(parts)
        )

    def _encoded_range_profile(self, matrix, encoded_columns):
        builder = self.dec_service.dataset_builder
        rows = []
        for row in list(getattr(matrix, "rows", []) or []):
            taxon = str(row.get("Name", "") or "").strip()
            if not taxon:
                continue
            clean_row = {
                "ID": str(row.get("ID", "") or ""),
                "Name": taxon,
            }
            for column in encoded_columns:
                clean_row[column] = str(row.get(column, "") or "").strip()
            rows.append(clean_row)
        temp = StateMatrix(
            ids=[str(row.get("ID", "") or "") for row in rows],
            taxa_names=[str(row.get("Name", "") or "") for row in rows],
            state_columns=list(encoded_columns),
            rows=rows,
            source_path=str(getattr(matrix, "source_path", "") or ""),
        )
        bit_rows, area_names = builder._collect_encoded_rows(temp.rows, temp.state_columns)
        taxon_ranges = [
            "".join(area for area, bit in zip(area_names, bits) if bit == "1")
            for _taxon, bits in bit_rows
        ]
        return {
            "mode": "encoded",
            "area_names": list(area_names),
            "rows": list(bit_rows),
            "taxon_ranges": taxon_ranges,
            "source_columns": list(encoded_columns),
        }

    def _range_matrix_profile(self):
        draft = self._analysis_input_draft
        if draft and draft.get("range_matrix"):
            return dict(draft.get("input_profile") or {})
        return dict((self.current_matrix_profiles or {}).get("range") or {})

    def _aligned_bit_rows_for_current_tree(self, bit_rows):
        rows = list(bit_rows or [])
        if self.current_tree is None or not rows:
            return rows
        try:
            tree_taxa = [
                str(name).strip()
                for name in list(self.current_tree.get_leaf_names() or [])
                if str(name).strip()
            ]
        except Exception:
            tree_taxa = []
        if not tree_taxa:
            return rows

        matrix_taxa = [str(taxon).strip() for taxon, _bits in rows if str(taxon).strip()]
        bits_by_taxon = dict((str(taxon).strip(), bits) for taxon, bits in rows if str(taxon).strip())
        aligned = []
        unmatched = []
        ambiguous = []
        for tree_taxon, match in self.taxon_match_service.match_names_to_candidates(tree_taxa, matrix_taxa):
            if match["status"] in self.taxon_match_service.MATCHED_STATUSES:
                aligned.append((tree_taxon, bits_by_taxon[match["matched_name"]]))
            elif match["status"] == "ambiguous":
                ambiguous.append("%s -> %s" % (tree_taxon, ", ".join(match["candidates"])))
            else:
                unmatched.append(tree_taxon)

        if len(aligned) == len(tree_taxa):
            return aligned
        if aligned:
            message = [
                "Tree and matrix taxa could not be fully aligned.",
                "RASP tried exact, normalized, and unique-prefix taxon matching.",
            ]
            if unmatched:
                message.append("Unmatched tree taxa: %s" % ", ".join(unmatched[:20]))
            if ambiguous:
                message.append("Ambiguous tree taxa: %s" % "; ".join(ambiguous[:20]))
            if len(unmatched) > 20 or len(ambiguous) > 20:
                message.append("Only the first 20 names are shown.")
            raise ValueError("\n".join(message))
        return rows

    def _current_range_matrix_view(self, title="Cannot configure"):
        if self.current_matrix is None:
            QMessageBox.warning(self, title, "Please import a matrix first.")
            return None
        self.current_matrix_profiles = self._build_matrix_profiles(
            self.current_matrix,
            preferred_column=getattr(self, "current_selected_trait_column", ""),
        )
        profile = self._range_matrix_profile()
        area_names = list(profile.get("area_names") or [])
        bit_rows = list(profile.get("rows") or [])
        if not area_names or not bit_rows:
            detail = str((self.current_matrix_profiles or {}).get("range_error", "") or "")
            QMessageBox.warning(
                self,
                title,
                "The current matrix has no usable range profile.\n\n"
                "Biogeographic reconstruction methods use the currently selected matrix column. "
                "Select an encoded range column with values like A, B, AB, or BCD; "
                "or use binary area columns such as A/B/C/D with 0/1 values.\n\n"
                "Continuous trait columns may stay in the same file, but they cannot be used by these methods."
                + (("\n\nDetails: %s" % detail) if detail else ""),
            )
            return None
        try:
            bit_rows = self._aligned_bit_rows_for_current_tree(bit_rows)
        except Exception as exc:
            QMessageBox.warning(self, title, str(exc))
            return None
        profile = dict(profile)
        profile["rows"] = bit_rows
        try:
            return self._make_coded_range_matrix(profile)
        except Exception as exc:
            QMessageBox.warning(self, title, str(exc))
            return None

    def _current_range_matrix_view_silent(self, preferred_column=None):
        if self.current_matrix is None:
            return None
        try:
            self.current_matrix_profiles = self._build_matrix_profiles(
                self.current_matrix,
                preferred_column=(
                    getattr(self, "current_selected_trait_column", "")
                    if preferred_column is None
                    else preferred_column
                ),
            )
            profile = self._range_matrix_profile()
            area_names = list(profile.get("area_names") or [])
            bit_rows = list(profile.get("rows") or [])
            if not area_names or not bit_rows:
                return None
            bit_rows = self._aligned_bit_rows_for_current_tree(bit_rows)
            profile = dict(profile)
            profile["rows"] = bit_rows
            return self._make_coded_range_matrix(profile)
        except Exception:
            return None

    def _run_range_preflight(self, method_name, range_matrix, config=None, tree_entries=None):
        report = self.preflight_validation_service.validate_range_analysis(
            method_name=method_name,
            tree=self.current_tree,
            matrix=range_matrix,
            config=config,
            tree_entries=tree_entries,
        )
        if report.blockers:
            lines = ["%s preflight failed:" % method_name, ""]
            for issue in report.blockers[:12]:
                lines.append("[%s] %s" % (issue.code, issue.message))
            if len(report.blockers) > 12:
                lines.append("... %d more blocker(s)" % (len(report.blockers) - 12))
            QMessageBox.warning(self, "%s preflight failed" % method_name, "\n\n".join(lines))
            return False

        if report.warnings:
            self.append_run_log("%s preflight warnings:" % method_name)
            for issue in report.warnings:
                self.append_run_log("  [%s] %s" % (issue.code, issue.message))
        return True

    def _load_tree_collection_from_path(self, file_path):
        self.append_run_log("Loading Trees Dataset ...")
        collection = self.tree_reader.read_tree_collection(file_path)

        self.current_tree_collection = collection
        self.current_tree_collection_path = file_path
        self._clear_analysis_results(clear_diva=False, clear_sdiva=True)

        self._load_tree_collection_into_memory(collection)
        self._recompute_tree_collection_state()

        self._set_status_message(
            self._build_tree_collection_import_status_text(
                file_path=file_path,
                raw_count=collection.raw_tree_count,
                bifurcating_count=len(self.current_loaded_bifurcating_entries),
            )
        )
        self.append_run_log("Load %s Successfully!" % file_path)
        QTimer.singleShot(0, self._preserve_workspace_split)

    def _select_project_import_paths(self, plan):
        if plan.is_unambiguous():
            return (
                plan.selected_consensus_tree,
                plan.selected_tree_collection,
                plan.selected_matrix,
            )

        dialog = ProjectImportDialog(plan, self)
        if dialog.exec_() != QDialog.Accepted:
            return None
        return (
            dialog.selected_consensus_tree(),
            dialog.selected_tree_collection(),
            dialog.selected_matrix(),
        )

    def _validate_project_import_paths(self, consensus_tree_path, tree_collection_path, matrix_path):
        if consensus_tree_path:
            self.tree_reader.read_tree(consensus_tree_path)
        if tree_collection_path:
            self.tree_reader.read_tree_collection(tree_collection_path)
        if matrix_path:
            self.matrix_reader.read(matrix_path)

    def _load_project_from_paths(self, consensus_tree_path, tree_collection_path, matrix_path):
        if not consensus_tree_path and not tree_collection_path and not matrix_path:
            raise ValueError("No files have been selected for import.")

        self._validate_project_import_paths(
            consensus_tree_path=consensus_tree_path,
            tree_collection_path=tree_collection_path,
            matrix_path=matrix_path,
        )

        if self.current_project is None:
            inputs = [
                {"source_path": str(path), "object_type": role,
                 "metadata": self._validate_project_input(path, role)}
                for path, role in ((consensus_tree_path, "tree"),
                                   (tree_collection_path, "tree_set"),
                                   (matrix_path, "range_matrix")) if path
            ]
            if not self._create_project_for_import(inputs, Path(inputs[0]["source_path"]).parent.name):
                return False

        imported = []
        if consensus_tree_path:
            self._import_and_load_tree(consensus_tree_path)
            imported.append("Consensus tree: %s" % consensus_tree_path)
        if tree_collection_path:
            self._import_and_load_tree_collection(tree_collection_path)
            imported.append("Tree set: %s" % tree_collection_path)
        if matrix_path:
            self._import_and_load_matrix(matrix_path)
            imported.append("Range matrix: %s" % matrix_path)

        self._set_center_info("Folder import completed\n\n" + "\n".join(imported))
        self._set_status_message("Folder import completed")

    def open_project_folder(self):
        if self._analysis_input_change_blocked():
            return
        folder_path = self._choose_directory("Import Data Folder", "import")
        if not folder_path:
            return
        self._import_data_folder(folder_path)

    def _import_data_folder(self, folder_path):
        if self._analysis_input_change_blocked():
            return
        try:
            plan = self.project_import_service.scan(folder_path)
            if not plan.has_any_candidates():
                QMessageBox.warning(self, "No Importable Files Found", "No tree, tree set, or range matrix was recognized in the selected folder.")
                return
            selected = self._select_project_import_paths(plan)
            if selected is None:
                return
            consensus_tree_path, tree_collection_path, matrix_path = selected
        except Exception as exc:
            QMessageBox.critical(self, "Scan Failed", str(exc))
            return

        self._run_ui_task(
            progress_text="Importing project folder",
            done_text="Project import completed",
            error_progress_text="Project import failed",
            error_title="Quick Import Failed",
            task=lambda: self._load_project_from_paths(
                consensus_tree_path,
                tree_collection_path,
                matrix_path,
            ),
        )

    def import_data_files(self):
        if self.current_project is None or self._analysis_input_change_blocked():
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Import Files", initial_path(self, "import"),
            "Data Files (*.tre *.tree *.trees *.nwk *.newick *.nex *.nexus *.csv *.tsv *.txt *.xlsx *.geojson *.json);;All Files (*)")
        if not paths:
            return
        try:
            self.file_drop_import.import_paths(paths, files_only=True)
        except Exception as exc:
            QMessageBox.critical(self, "Import Failed", str(exc))

    def open_tree_file(self):
        if self._analysis_input_change_blocked():
            return
        file_path = self._choose_file(
            "Import Tree", DATA_FILE_FILTERS["tree"],
        )
        if not file_path:
            return

        self._run_ui_task(
            progress_text="Reading tree file",
            done_text="Tree file loaded",
            error_progress_text="Tree file loading failed",
            error_title="Open Failed",
            task=lambda: self._import_and_load_tree(file_path),
        )

    def open_matrix_file(self):
        if self._analysis_input_change_blocked():
            return
        file_path = self._choose_file(
            "Import Range Matrix", DATA_FILE_FILTERS["range_matrix"],
        )
        if not file_path:
            return

        self._run_ui_task(
            progress_text="Reading matrix file",
            done_text="Matrix file loaded",
            error_progress_text="Matrix file loading failed",
            error_title="Open Failed",
            task=lambda: self._import_and_load_matrix(file_path),
        )

    def open_trait_matrix_file(self):
        if self._analysis_input_change_blocked():
            return
        file_path = self._choose_file(
            "Import Trait Dataset",
            DATA_FILE_FILTERS["trait_dataset"],
        )
        if not file_path:
            return

        self._run_ui_task(
            progress_text="Reading trait data",
            done_text="Trait data loaded",
            error_progress_text="Trait data loading failed",
            error_title="Trait Dataset Import Failed",
            task=lambda: self._import_and_load_matrix(file_path, object_type="trait_dataset"),
        )

    def open_tree_collection_file(self):
        if self._analysis_input_change_blocked():
            return
        file_path = self._choose_file(
            "Import Tree Set",
            DATA_FILE_FILTERS["tree_set"],
        )
        if not file_path:
            return

        self._run_ui_task(
            progress_text="Importing tree set",
            done_text="Tree set imported",
            error_progress_text="Tree set import failed",
            error_title="Tree Set Import Failed",
            task=lambda: self._import_and_load_tree_collection(file_path),
        )

    def _on_pre_burnin_changed(self, value: int):
        self.tree_collection_options.pre_burnin = max(0, int(value))
        self._recompute_tree_collection_state()
        self._set_status_message("Pre-import burn-in updated. Reimport the tree set to apply it.")

    def _on_post_burnin_changed(self, value: int):
        self.tree_collection_options.post_burnin = max(0, int(value))
        self._recompute_tree_collection_state()

    def _on_enable_random_sampling_changed(self, checked: bool):
        self.tree_collection_options.enable_random_sampling = bool(checked)
        self._recompute_tree_collection_state()

    def _on_random_sample_size_changed(self, value: int):
        self.tree_collection_options.random_sample_size = max(0, int(value))
        self._recompute_tree_collection_state()

    def _recompute_tree_collection_state(self):
        self._refresh_consensus_tree_summary()

        if self.current_tree_collection is None:
            self.current_prepared_tree_entries = []

            self.tree_collection_panel.set_options(
                pre_burnin=self.tree_collection_options.pre_burnin,
                post_burnin=self.tree_collection_options.post_burnin,
                enable_sampling=self.tree_collection_options.enable_random_sampling,
                sample_size=self.tree_collection_options.random_sample_size,
            )

            self.tree_collection_panel.set_tree_summary(
                raw_tree_count=0,
                parse_error_count=0,
                bifurcating_count=0,
                loaded_count=0,
                analysis_count=0,
            )
            return

        raw_count = self.current_tree_collection.raw_tree_count
        loaded_entries = self.current_loaded_entries
        parse_error_count = self.current_loaded_parse_error_count

        prepared = self.tree_collection_prepare_service.prepare_loaded_entries(
            self.current_loaded_entries,
            post_burnin=self.tree_collection_options.post_burnin,
            enable_random_sampling=self.tree_collection_options.enable_random_sampling,
            random_sample_size=self.tree_collection_options.random_sample_size,
        )

        self.tree_collection_options.post_burnin = prepared.corrected_post_burnin
        self.tree_collection_options.random_sample_size = prepared.corrected_random_sample_size

        bif_count = prepared.bifurcating_count
        analysis_entries = prepared.analysis_entries

        self.current_prepared_tree_entries = analysis_entries

        self.tree_collection_panel.set_options(
            pre_burnin=self.tree_collection_options.pre_burnin,
            post_burnin=self.tree_collection_options.post_burnin,
            enable_sampling=self.tree_collection_options.enable_random_sampling,
            sample_size=self.tree_collection_options.random_sample_size,
        )

        self.tree_collection_panel.set_tree_summary(
            raw_tree_count=raw_count,
            parse_error_count=parse_error_count,
            bifurcating_count=bif_count,
            loaded_count=len(loaded_entries),
            analysis_count=len(analysis_entries),
        )

        self._set_center_info(
            self._build_tree_collection_summary_text(
                raw_count=raw_count,
                loaded_count=len(loaded_entries),
                parse_error_count=parse_error_count,
                bifurcating_count=bif_count,
                analysis_count=len(analysis_entries),
            )
        )

    def _load_tree_collection_into_memory(self, collection):
        """
        仅在“导入树集合”时调用。
        pre_burnin 在这里生效一次，决定哪些树真正载入内存。
        导入完成后，二歧树数量应固定，不再随 pre_burnin 编辑而变化。
        """
        if collection is None:
            self.current_loaded_entries = []
            self.current_loaded_bifurcating_entries = []
            self.current_loaded_parse_error_count = 0
            return

        pre_burnin = max(0, int(self.tree_collection_options.pre_burnin))

        raw_count = collection.raw_tree_count
        if pre_burnin > raw_count:
            pre_burnin = raw_count
            self.tree_collection_options.pre_burnin = pre_burnin

        loaded_entries = collection.get_loaded_entries(pre_burnin=pre_burnin)
        bifurcating_entries = collection.get_bifurcating_entries(pre_burnin=pre_burnin)

        parse_error_count = sum(
            1 for x in loaded_entries if str(getattr(x, "parse_error", "")).strip()
        )

        self.current_loaded_entries = loaded_entries
        self.current_loaded_bifurcating_entries = bifurcating_entries
        self.current_loaded_parse_error_count = parse_error_count

    def _start_analysis_worker(
        self,
        *,
        worker_attr_name,
        worker,
        action,
        busy_text,
        on_success,
        on_failed,
        on_finished,
        on_progress=None,
        bind_running_run=True,
    ):
        self._set_task_run()
        run = None
        if not bind_running_run:
            self._logging_run_id = ""
        elif self.current_project is not None:
            run = next((run for run in reversed(self.current_project.runs) if run.status == "running"), None)
            if run is not None:
                self._logging_run_id = run.run_id
                self._set_task_run(run)
                self.append_run_log("Analysis: %s\nRun: %s" % (run.method, run.run_id))
                for identity in run.input_object_ids:
                    item = self.current_project.object_by_id(identity)
                    if item:
                        self.append_run_log("%s: %s (%s)" % (item.object_type, item.name, item.relative_path))
                if self._analysis_input_draft:
                    self.append_run_log(self._analysis_input_draft.get("matching_summary", ""))
                self.append_run_log("Requested parameters:\n" + json.dumps(run.requested_config, ensure_ascii=False, indent=2))
        action.setEnabled(False)
        self.progress_panel.set_busy_indeterminate(busy_text)
        self._series_progress_log_buckets = {}
        method_label = ""
        try:
            method_label = str(action.text() or "").strip()
        except Exception:
            method_label = ""
        if not method_label:
            method_label = str(busy_text or "Analysis").strip()
        self.append_run_section("%s Analysis" % method_label)
        self.append_run_log("Process begin at %s" % self._current_timestamp())

        setattr(self, worker_attr_name, worker)
        worker._rasp_project = self.current_project
        worker._rasp_run_id = run.run_id if run is not None else ""
        worker._rasp_cancel_requested = False
        worker._rasp_terminal = False
        worker._rasp_on_success = on_success
        worker._rasp_on_failed = on_failed
        worker._rasp_on_progress = on_progress
        worker.succeeded.connect(self._analysis_worker_succeeded)
        worker.failed.connect(self._analysis_worker_failed)
        if hasattr(worker, "cancelled"):
            worker.cancelled.connect(self._analysis_worker_cancelled)
        worker.finished.connect(on_finished)
        if on_progress is not None and hasattr(worker, "progress"):
            worker.progress.connect(self._analysis_worker_progress)
        if hasattr(worker, "cancel"):
            self.progress_panel.set_cancel_handler(lambda: self._request_analysis_cancel(worker))
        if run is not None:
            self.project_explorer.select_run(run.run_id)
        worker.start()

    def _request_analysis_cancel(self, worker):
        if worker._rasp_terminal or worker._rasp_cancel_requested:
            return
        worker._rasp_cancel_requested = True
        self.append_run_log("Cancellation requested by user; stopping computation.")
        self.progress_panel.set_cancelling()
        if worker is getattr(self, "dtt_worker", None):
            origin = getattr(self, "_dtt_origin_window", None)
            if origin is not None and origin is self.current_result_window:
                origin.dtt_panel.set_cancelling()
        worker.cancel()

    def _analysis_worker_progress(self, *args):
        worker = self.sender()
        if not worker._rasp_cancel_requested and not worker._rasp_terminal:
            worker._rasp_on_progress(*args)

    def _analysis_worker_succeeded(self, result):
        worker = self.sender()
        if worker._rasp_cancel_requested:
            self._record_analysis_cancellation(worker)
        elif not worker._rasp_terminal:
            worker._rasp_terminal = True
            worker._rasp_on_success(result)

    def _analysis_worker_failed(self, message):
        worker = self.sender()
        if worker._rasp_cancel_requested:
            self._record_analysis_cancellation(worker)
        elif not worker._rasp_terminal:
            worker._rasp_terminal = True
            if not worker._rasp_run_id:
                self.append_run_log("Task failed: %s" % message)
            worker._rasp_on_failed(message)

    def _analysis_worker_cancelled(self, message):
        self._record_analysis_cancellation(self.sender(), message)

    def _record_analysis_cancellation(self, worker, message="Analysis cancelled by the user."):
        if worker._rasp_terminal:
            return
        worker._rasp_terminal = True
        project, run_id = worker._rasp_project, worker._rasp_run_id
        if project is not None and run_id:
            run = project.run_by_id(run_id)
            directory = self.project_service.resolve_relative_path(project, run.run_directory)
            configs, logs = self._project_series_run_artifacts(directory)
            existing_logs = [self.project_service.resolve_relative_path(project, path)
                             for path in run.log_paths]
            config = (self.project_service.resolve_relative_path(project, run.generated_config_path)
                      if run.generated_config_path else (configs[0] if configs else ""))
            try:
                self.project_service.cancel_analysis_run(
                    project, run_id, message,
                    generated_config_path=config,
                    log_paths=list(dict.fromkeys(existing_logs + list(logs))))
            except OSError as exc:
                run.status = "cancelled"
                QMessageBox.critical(self, "Cannot Save Cancellation",
                    "Computation stopped, but the cancellation record could not be saved. "
                    "Check disk space and write permission, then save the project.\n\n%s" % exc)
            for name, value in list(vars(self).items()):
                if name.startswith("_pending_") and name.endswith("run_id") and value == run_id:
                    setattr(self, name, "")
        self.append_run_log(message)
        self.progress_panel.set_cancelled("Task cancelled; inputs and logs kept")
        self._refresh_project_explorer()

    def _finish_analysis_worker(self, worker_attr_name, action):
        self.progress_panel.clear_cancel_handler()
        save_error = ""
        try:
            if self.current_project is not None and self._logging_run_id:
                run = self.current_project.run_by_id(self._logging_run_id)
                if run is not None:
                    self.append_run_log("Status: %s" % run.status)
                    if run.error_message:
                        self.append_run_log(run.error_message)
                    log = str(Path(run.run_directory) / "rasp.log").replace("\\", "/")
                    if log not in run.log_paths:
                        run.log_paths.append(log)
                    self.project_service.save(self.current_project)
        except OSError as exc:
            save_error = str(exc)
        self._logging_run_id = ""
        worker = getattr(self, worker_attr_name, None)
        if worker is not None:
            try:
                worker.deleteLater()
            except Exception:
                pass
        setattr(self, worker_attr_name, None)

        if action is not None:
            action.setEnabled(True)
        self._refresh_project_explorer()
        log_error = self._run_log_write_error
        self._run_log_write_error = ""
        if save_error or log_error:
            details = []
            if save_error:
                details.append(
                    "The final project record could not be saved. Check free disk space "
                    "and write permission, then use File > Save Project to retry the "
                    "project save.\n\n%s" % save_error)
            if log_error:
                details.append(
                    "Some run-log lines could not be saved to disk. They remain in "
                    "View > Application Log; saving the project does not recover missing log lines.\n\n%s"
                    % log_error)
            QMessageBox.critical(
                self, "Cannot Save Run Record",
                "The background task has ended.\n\n" + "\n\n".join(details),
            )

    def _append_analysis_result_to_run_log(self, method_name, result):
        payloads = []
        try:
            adapter = ResultSchemaAdapterFactory.create(result)
            standard = adapter.to_standard_result(result=result, method_name=str(method_name or ""))
            payloads = list(standard.node_payloads.values())
        except Exception as exc:
            if not self._is_trait_statistics_result(result):
                self.append_run_log("Could not summarize result in run log: %s" % exc)
                return

        if not payloads:
            for line in self._build_model_statistic_summary_lines(result, limit=20):
                self.append_run_log("Statistic " + line)

        for payload in sorted(payloads, key=self._node_payload_sort_key):
            self.append_run_log(self._format_node_payload_log_line(payload))

        self.append_run_log("Process end at %s" % self._current_timestamp())
        if self._is_trait_statistics_result(result):
            self.append_run_log("Trait model statistics are available in the statistics result window")
        else:
            self.append_run_log("Open [View -> Open Result Window] to see the result")

    def _node_payload_sort_key(self, payload):
        text = str(getattr(payload, "display_node_id", "") or "").strip()
        try:
            return (0, int(text))
        except Exception:
            return (1, text or str(getattr(payload, "clade_key", "") or ""))

    def _format_node_payload_log_line(self, payload):
        display_id = str(getattr(payload, "display_node_id", "") or "").strip()
        if not display_id:
            display_id = str(getattr(payload, "clade_key", "") or "").strip() or "?"

        raw = dict(getattr(payload, "raw_method_payload", {}) or {})
        terminal_spec = (
            str(raw.get("terminal_spec", "") or "").strip()
            or str(raw.get("terminal_span", "") or "").strip()
        )
        prefix = "node %s" % display_id
        if terminal_spec:
            prefix += " (anc. of terminals %s)" % terminal_spec
        prefix += ":"

        supports = dict(getattr(payload, "state_supports", {}) or {})
        labels = [
            str(x).strip()
            for x in list(getattr(payload, "state_labels", []) or [])
            if str(x).strip()
        ]
        if supports:
            if labels:
                items = [
                    (state, float(supports.get(state, 0.0)))
                    for state in labels
                    if state in supports
                ]
            else:
                items = [(str(k), float(v)) for k, v in supports.items()]
            items.sort(key=lambda item: (-float(item[1]), item[0]))
            detail = " ".join("%s %.2f" % (state, value) for state, value in items)
        else:
            detail = str(getattr(payload, "state_text", "") or getattr(payload, "state_summary", "") or "").strip()

        return prefix + (" " + detail if detail else "")

    def _pending_project_range_input_profile(self):
        if self.current_project is None:
            return {}
        for attr_name in (
            "_pending_diva_project_run_id",
            "_pending_sdiva_project_run_id",
            "_pending_dec_project_run_id",
            "_pending_sdec_project_run_id",
            "_pending_biogeobears_project_run_id",
            "_pending_sbgb_project_run_id",
            "_pending_bayarea_project_run_id",
            "_pending_bbm_project_run_id",
        ):
            run_id = str(getattr(self, attr_name, "") or "")
            run = self.current_project.run_by_id(run_id) if run_id else None
            if run is None:
                continue
            profile = dict(run.requested_config.get("input_profile", {}) or {})
            if profile:
                return profile
        return {}

    def _range_matrix_view_for_input_profile(self, input_profile):
        if self.current_matrix is None:
            raise ValueError("The analysis input matrix is not active.")
        recorded = dict(input_profile or {})
        profiles = self._build_matrix_profiles(
            self.current_matrix,
            preferred_column=recorded.get("preferred_column", ""),
        )
        profile = dict(profiles.get("range") or {})
        if recorded.get("mode") == "binary" and recorded.get("source_columns"):
            profile = self._binary_range_profile(self.current_matrix.rows, recorded["source_columns"])
        if not profile.get("area_names") or not profile.get("rows"):
            raise ValueError("The recorded range-matrix representation is no longer available.")
        for key in ("mode", "source_columns", "area_names"):
            expected = recorded.get(key)
            if expected in (None, "", []):
                continue
            actual = profile.get(key)
            if isinstance(expected, list):
                expected = [str(value) for value in expected]
                actual = [str(value) for value in list(actual or [])]
            else:
                expected = str(expected)
                actual = str(actual or "")
            if actual != expected:
                raise ValueError(
                    "The active matrix no longer matches the analysis input profile (%s)."
                    % key
                )
        profile["rows"] = self._aligned_bit_rows_for_current_tree(profile["rows"])
        return self._make_coded_range_matrix(profile)

    def _attach_heuristic_event_summary(self, result, method_name, input_profile=None):
        if result is None:
            return result
        actual_name = str(getattr(result, "model_name", "") or method_name or "")
        if (
            actual_name.startswith("BayesTraits")
            or actual_name.startswith("S-BayesTraits")
            or actual_name.startswith("phytools")
            or actual_name.startswith("S-phytools")
            or actual_name.startswith("ape")
            or actual_name.startswith("S-ape")
            or type(result).__name__ == "ContinuousTraitResult"
        ):
            return result

        recorded_profile = (
            self._pending_project_range_input_profile()
            if input_profile is None
            else dict(input_profile or {})
        )
        if recorded_profile:
            try:
                range_matrix = self._range_matrix_view_for_input_profile(recorded_profile)
            except Exception as exc:
                try:
                    warnings = list(getattr(result, "parse_warnings", []) or [])
                    warnings.append(
                        "Heuristic event summary skipped: the analysis input profile "
                        "could not be restored (%s)." % exc
                    )
                    result.parse_warnings = warnings
                except Exception:
                    pass
                return result
        else:
            range_matrix = self._current_range_matrix_view_silent()
            if range_matrix is None:
                range_matrix = self._current_range_matrix_view_silent(preferred_column="")
        if range_matrix is None:
            try:
                warnings = list(getattr(result, "parse_warnings", []) or [])
                warnings.append("Heuristic event summary skipped: no usable range matrix is currently selected.")
                result.parse_warnings = warnings
            except Exception:
                pass
            return result

        try:
            return self.heuristic_event_summary_service.attach(
                result=result,
                tree=self.current_tree,
                range_matrix=range_matrix,
                method_name=actual_name or method_name,
            )
        except Exception as exc:
            try:
                warnings = list(getattr(result, "parse_warnings", []) or [])
                warnings.append("Heuristic event summary failed: %s" % exc)
                result.parse_warnings = warnings
            except Exception:
                pass
            return result

    def _apply_diva_result(self, result):
        result = self._attach_heuristic_event_summary(result, "DIVA")
        project_item = self._register_project_diva_result(result)
        if self.current_project is None:
            self.current_result = result
            self.current_method_name = "DIVA"
        self._finish_range_result(result, "DIVA", project_item)

    def _finish_range_result(self, result, method_name, project_item):
        if self.current_project is not None:
            if project_item is None:
                raise ValueError(
                    "The %s result was not registered in the active project." % method_name
                )
            self._remember_project_reconstruction_result(
                project_item, method_name, result
            )

        self.progress_panel.set_done("%s completed" % method_name)
        self._update_analysis_feedback(method_name, result)
        self._append_analysis_result_to_run_log(method_name, result)
        if self.current_project is None:
            self.open_result_window()
        else:
            self._set_status_message("%s completed. Select its analysis to view the results." % method_name)

    def _apply_sdiva_result(self, result):
        result = self._attach_heuristic_event_summary(result, "S-DIVA")
        project_item = self._register_project_sdiva_result(result)
        if self.current_project is None:
            self.current_sdiva_result = result
            self.current_method_name = "S-DIVA"
        self._finish_range_result(result, "S-DIVA", project_item)

    def _apply_dec_result(self, result):
        result = self._attach_heuristic_event_summary(result, "DEC")
        project_item = self._register_project_dec_result(result)
        if self.current_project is None:
            self.current_dec_result = result
            self.current_method_name = "DEC"
        self._finish_range_result(result, "DEC", project_item)

    def _apply_sdec_result(self, result):
        result = self._attach_heuristic_event_summary(result, "S-DEC")
        project_item = self._register_project_sdec_result(result)
        if self.current_project is None:
            self.current_sdec_result = result
            self.current_method_name = "S-DEC"
        self._finish_range_result(result, "S-DEC", project_item)

    def _apply_biogeobears_result(self, result):
        result = self._attach_heuristic_event_summary(result, str(getattr(result, "model_name", "") or "BioGeoBEARS"))
        display_method = str(getattr(result, "model_name", "") or "BioGeoBEARS")
        project_item = self._register_project_sbgb_result(result)
        if project_item is None:
            project_item = self._register_project_biogeobears_result(result)
        if project_item is None:
            project_item = self._register_project_bayarea_result(result)
        if project_item is None:
            project_item = self._register_project_bbm_result(result)
        if self.current_project is None:
            self.current_biogeobears_result = result
            self.current_method_name = display_method
        self.current_bgb_bsm_event_result = None
        self._current_bsm_project_object_id = ""
        self._finish_range_result(result, display_method, project_item)

    def _apply_trait_result(self, result):
        if self.current_project is not None:
            project_item = self._register_project_trait_result(result)
            self._finish_range_result(result, result.model_name, project_item)
            return
        self.current_trait_result = result
        self.current_method_name = str(getattr(result, "model_name", "") or "Trait Reconstruction")
        self.progress_panel.set_done("%s run finished" % self.current_method_name)
        self._update_analysis_feedback(self.current_method_name, result)
        self._append_analysis_result_to_run_log(self.current_method_name, result)
        if self._is_trait_statistics_result(result):
            self._show_trait_statistics_result(result)
        elif self._trait_result_has_nodes(result):
            self.open_result_window()
        else:
            self.progress_panel.set_error("%s produced no mappable node estimates" % self.current_method_name)
            QMessageBox.warning(
                self,
                "Trait reconstruction unavailable",
                self._trait_reconstruction_failure_message(result),
            )

    def _complete_trait_run(self, result):
        try:
            self._apply_trait_result(result)
        except Exception as exc:
            self._fail_pending_project_trait_run(str(exc))
            self.progress_panel.set_error("Trait result registration failed")
            QMessageBox.critical(self, "Trait Result Registration Failed", str(exc))

    def _open_diva_config_dialog(self):
        range_context = self._current_range_matrix_context("Cannot configure")
        if range_context is None:
            return None
        area_names, _taxon_ranges = range_context
        range_matrix_for_fossils = self._current_range_matrix_view_silent() or self.current_matrix

        taxon_count = self._tree_taxon_count_for_config(self.current_tree)
        lazy_fossils = taxon_count >= 500
        fossil_nodes = [] if lazy_fossils else self._sdiva_fossil_nodes_for_config(
            self.current_tree,
            range_matrix_for_fossils,
        )
        current_config = self._prepare_sdiva_config_for_fossil_nodes(
            self.current_diva_config,
            area_names,
            fossil_nodes,
        )
        if lazy_fossils:
            self.append_run_log(
                "DIVA config opened in large-tree mode: Fossil nodes are loaded on demand for %d taxa."
                % taxon_count
            )

        dialog = SDivaConfigDialog(
            area_names=area_names,
            config=current_config,
            fossil_count=self._count_internal_nodes_for_config(self.current_tree),
            fossil_nodes=fossil_nodes,
            final_tree_available=False,
            parent=self,
            title="DIVA",
            show_final_tree=False,
            show_threads=False,
            lazy_fossils=lazy_fossils,
            fossil_loader=lambda: self._sdiva_fossil_nodes_for_config(
                self.current_tree,
                self._current_range_matrix_view_silent() or self.current_matrix,
            ),
        )
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def run_diva(self, *, prepared_config=None):
        if self.diva_worker is not None or (
            self.current_project is not None and self._project_reconstruction_running()
        ):
            QMessageBox.warning(self, "Analysis Running", "A reconstruction analysis is already running.")
            return
        if not self.current_tree:
            QMessageBox.warning(self, "Cannot Run", "Import a tree file first.")
            return
        if not self.current_matrix:
            QMessageBox.warning(self, "Cannot Run", "Import a matrix file first.")
            return

        config = prepared_config if prepared_config is not None else self._open_diva_config_dialog()
        if config is None:
            return
        self.current_diva_config = config
        range_matrix = self._current_range_matrix_view("Cannot run")
        if range_matrix is None:
            return
        if not self._run_range_preflight("DIVA", range_matrix, config=config):
            return

        try:
            project_run_id = self._begin_project_diva_run(config)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Start DIVA", str(exc))
            return

        worker = DivaRunWorker(
            service=self.diva_service,
            tree=self.current_tree,
            matrix=range_matrix,
            tree_name="t1",
            distribution_name="d1",
            config=config,
            run_name=project_run_id or None,
        )

        self._start_analysis_worker(
            worker_attr_name="diva_worker",
            worker=worker,
            action=self.run_diva_action,
            busy_text="Running DIVA",
            on_success=self._on_diva_finished,
            on_failed=self._on_diva_failed,
            on_finished=self._on_diva_worker_finished,
        )

    def _on_diva_finished(self, result):
        try:
            self._apply_diva_result(result)
        except Exception as exc:
            self._fail_pending_project_diva_run(str(exc))
            self.progress_panel.set_error("DIVA result registration failed")
            QMessageBox.critical(self, "DIVA Result Registration Failed", str(exc))

    def _on_diva_failed(self, message):
        self._fail_pending_project_diva_run(message)
        self.progress_panel.set_error("DIVA failed")
        QMessageBox.critical(self, "DIVA Run Failed", message)

    def _on_diva_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="diva_worker",
            action=self.run_diva_action,
        )

    def _open_sdiva_config_dialog(self):
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Configure", "Import a state matrix first.")
            return None

        range_context = self._current_range_matrix_context("Cannot configure")
        if range_context is None:
            return None
        area_names, _taxon_ranges = range_context
        if not area_names:
            QMessageBox.warning(self, "Cannot Configure", "No areas could be identified in the state matrix.")
            return None

        range_matrix_for_fossils = self._current_range_matrix_view_silent() or self.current_matrix

        taxon_count = self._tree_taxon_count_for_config(self.current_tree)
        lazy_fossils = taxon_count >= 500
        fossil_nodes = [] if lazy_fossils else self._sdiva_fossil_nodes_for_config(
            self.current_tree,
            range_matrix_for_fossils,
        )
        current_config = self._prepare_sdiva_config_for_fossil_nodes(
            self.current_sdiva_config,
            area_names,
            fossil_nodes,
        )
        if lazy_fossils:
            self.append_run_log(
                "S-DIVA config opened in large-tree mode: Fossil nodes are loaded on demand for %d taxa."
                % taxon_count
            )

        dialog = SDivaConfigDialog(
            area_names=area_names,
            config=current_config,
            fossil_count=self._count_internal_nodes_for_config(self.current_tree),
            fossil_nodes=fossil_nodes,
            final_tree_available=self._is_sdiva_final_tree_available(self.current_tree),
            parent=self,
            lazy_fossils=lazy_fossils,
            fossil_loader=lambda: self._sdiva_fossil_nodes_for_config(
                self.current_tree,
                self._current_range_matrix_view_silent() or self.current_matrix,
            ),
        )
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def _open_dec_config_dialog(self):
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a range matrix first.")
            return None

        range_context = self._current_range_matrix_context("Cannot configure")
        if range_context is None:
            return None
        area_names, _taxon_ranges = range_context
        if not area_names:
            QMessageBox.warning(self, "Cannot configure", "No areas were detected from the matrix.")
            return None

        current_config = self.current_dec_config
        if current_config is not None and list(getattr(current_config, "area_names", []) or []) != area_names:
            current_config = None

        dialog = DECConfigDialog(
            area_names=area_names,
            taxon_names=list(getattr(self.current_matrix, "taxa_names", []) or []),
            taxon_ranges=self._infer_taxon_ranges_for_config(area_names),
            root_age=self._estimate_root_age_for_config(),
            config=current_config,
            parent=self,
            tree=self.current_tree,
        )
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def _open_sdec_config_dialog(self):
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a range matrix first.")
            return None

        range_context = self._current_range_matrix_context("Cannot configure")
        if range_context is None:
            return None
        area_names, _taxon_ranges = range_context
        if not area_names:
            QMessageBox.warning(self, "Cannot configure", "No areas were detected from the matrix.")
            return None

        current_config = self.current_sdec_config
        if current_config is not None and list(getattr(current_config, "area_names", []) or []) != area_names:
            current_config = None

        dialog = SDECConfigDialog(
            area_names=area_names,
            taxon_names=list(getattr(self.current_matrix, "taxa_names", []) or []),
            taxon_ranges=self._infer_taxon_ranges_for_config(area_names),
            root_age=self._estimate_root_age_for_config(),
            config=current_config,
            parent=self,
            tree=self.current_tree,
        )
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def _open_bayarea_config_dialog(self):
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a range matrix first.")
            return None

        range_context = self._current_range_matrix_context("Cannot configure")
        if range_context is None:
            return None
        area_names, _taxon_ranges = range_context
        if not area_names:
            QMessageBox.warning(self, "Cannot configure", "No areas were detected from the matrix.")
            return None

        current_config = self.current_bayarea_config
        if current_config is not None and list(getattr(current_config, "area_names", []) or []) != area_names:
            current_config = None
        dialog_config = deepcopy(current_config) if current_config is not None else BayAreaConfig.default_for_areas(area_names)

        dialog = BayAreaConfigDialog(
            area_names=area_names,
            config=dialog_config,
            parent=self,
        )
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def _open_bbm_config_dialog(self):
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a range matrix first.")
            return None
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a consensus tree first.")
            return None

        range_context = self._current_range_matrix_context("Cannot configure")
        if range_context is None:
            return None
        area_names, _taxon_ranges = range_context
        if not area_names:
            QMessageBox.warning(self, "Cannot configure", "No areas were detected from the matrix.")
            return None

        try:
            node_records = self._bbm_node_records_for_config()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot configure BBM", str(exc))
            return None

        current_config = self.current_bbm_config
        if current_config is not None and list(getattr(current_config, "area_names", []) or []) != area_names:
            current_config = None

        node_ids = [
            str(record.get("display_node_id", "")).strip()
            for record in list(node_records or [])
            if str(record.get("display_node_id", "")).strip()
        ]
        dialog_config = deepcopy(current_config) if current_config is not None else BBMConfig.default_for_areas(area_names, node_ids=node_ids)
        if current_config is not None:
            valid_ids = set(node_ids)
            selected_ids = [
                str(value).strip()
                for value in list(getattr(dialog_config, "selected_node_ids", []) or [])
                if str(value).strip() in valid_ids
            ]
            dialog_config.selected_node_ids = selected_ids or list(node_ids)

        dialog = BBMConfigDialog(
            area_names=area_names,
            node_records=node_records,
            config=dialog_config,
            parent=self,
        )
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def _bbm_node_records_for_config(self):
        builder = self.bbm_service.dataset_builder
        range_matrix = self._current_range_matrix_view("Cannot configure BBM")
        if range_matrix is None:
            raise ValueError("No range profile is available for BBM.")
        area_names, rows = builder._dec_builder._collect_area_names_and_rows(range_matrix)
        builder._dec_builder._validate_tree_and_matrix(self.current_tree, rows)
        taxon_names = [taxon for taxon, _bits in rows]
        taxon_id_map = builder._collect_taxon_ids(range_matrix, taxon_names)
        return builder.build_node_records(self.current_tree, taxon_id_map)

    def _open_bayestraits_config_dialog(self, *, tree_set=False):
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a trait matrix first.")
            return None
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a reference/consensus tree first.")
            return None

        trait_columns = [
            str(x).strip()
            for x in list(getattr(self.current_matrix, "state_columns", []) or [])
            if str(x).strip()
        ]
        if not trait_columns:
            QMessageBox.warning(self, "Cannot configure", "No trait/state columns were detected from the matrix.")
            return None

        try:
            node_records = self._bayestraits_node_records_for_config()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot configure BayesTraits", str(exc))
            return None

        current_config = self.current_sbayestraits_config if tree_set else self.current_bayestraits_config
        if current_config is not None and list(getattr(current_config, "trait_columns", []) or []) != trait_columns:
            current_config = None

        node_ids = [
            str(record.get("display_node_id", "")).strip()
            for record in list(node_records or [])
            if str(record.get("display_node_id", "")).strip()
        ]
        dialog_config = deepcopy(current_config) if current_config is not None else BayesTraitsConfig.default_for_columns(trait_columns, node_ids=node_ids)
        selected_trait_column = str(getattr(self, "current_selected_trait_column", "") or "").strip()
        if selected_trait_column in trait_columns:
            dialog_config.trait_column = selected_trait_column
            if selected_trait_column not in list(getattr(dialog_config, "selected_trait_columns", []) or []):
                dialog_config.selected_trait_columns = [selected_trait_column]
        if current_config is not None:
            valid_ids = set(node_ids)
            selected_ids = [
                str(value).strip()
                for value in list(getattr(dialog_config, "selected_node_ids", []) or [])
                if str(value).strip() in valid_ids
            ]
            dialog_config.selected_node_ids = selected_ids or list(node_ids)

        try:
            dialog = BayesTraitsConfigDialog(
                trait_columns=trait_columns, node_records=node_records, config=dialog_config,
                tree_set_available=tree_set, runner=self.bayestraits_service.runner, parent=self,
            )
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot configure BayesTraits", str(exc))
            return None
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def _bayestraits_node_records_for_config(self):
        builder = self.bayestraits_service.dataset_builder
        taxon_names = list(self.current_tree.get_leaf_names())
        taxon_id_map = builder._collect_taxon_ids(self.current_matrix, taxon_names)
        return builder.build_node_records(self.current_tree, taxon_id_map)

    def _open_phytools_config_dialog(
        self,
        *,
        tree_set=False,
        current_config=None,
        method_keys=None,
        title="phytools",
    ):
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a trait matrix first.")
            return None
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a reference/consensus tree first.")
            return None
        trait_columns = [
            str(x).strip()
            for x in list(getattr(self.current_matrix, "state_columns", []) or [])
            if str(x).strip()
        ]
        if not trait_columns:
            QMessageBox.warning(self, "Cannot configure", "No trait columns were detected from the matrix.")
            return None

        if current_config is not None and list(getattr(current_config, "trait_columns", []) or []) != trait_columns:
            current_config = None
        dialog_config = deepcopy(current_config) if current_config is not None else PhytoolsConfig.default_for_columns(trait_columns)
        allowed_methods = [str(x) for x in list(method_keys or []) if str(x)]
        if allowed_methods and str(getattr(dialog_config, "method", "") or "") not in allowed_methods:
            dialog_config.method = allowed_methods[0]
        selected_trait_column = str(getattr(self, "current_selected_trait_column", "") or "").strip()
        if selected_trait_column in trait_columns:
            dialog_config.trait_column = selected_trait_column

        dialog = PhytoolsConfigDialog(
            trait_columns=trait_columns,
            config=dialog_config,
            parent=self,
            show_threads=tree_set,
            title=title,
            method_keys=allowed_methods,
        )
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def _open_sbgb_config_dialog(self):
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a range matrix first.")
            return None

        range_context = self._current_range_matrix_context("Cannot configure")
        if range_context is None:
            return None
        area_names, _taxon_ranges = range_context
        if not area_names:
            QMessageBox.warning(self, "Cannot configure", "No areas were detected from the matrix.")
            return None

        current_config = self.current_sbgb_config
        if current_config is not None and list(getattr(current_config, "area_names", []) or []) != area_names:
            current_config = None
        dialog_config = deepcopy(current_config) if current_config is not None else None

        dialog = SBGBConfigDialog(
            area_names=area_names,
            taxon_ranges=self._infer_taxon_ranges_for_config(area_names),
            root_age=self._estimate_root_age_for_config(),
            config=dialog_config,
            cores_label="Threads",
            parent=self,
            title="S-BioGeoBEARS",
            tree=self.current_tree,
        )
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def _open_biogeobears_config_dialog(self, model_name=None):
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a range matrix first.")
            return None

        range_context = self._current_range_matrix_context("Cannot configure")
        if range_context is None:
            return None
        area_names, _taxon_ranges = range_context
        if not area_names:
            QMessageBox.warning(self, "Cannot configure", "No areas were detected from the matrix.")
            return None

        current_config = self.current_biogeobears_config
        if current_config is not None and list(getattr(current_config, "area_names", []) or []) != area_names:
            current_config = None

        if current_config is None:
            taxon_ranges = self._infer_taxon_ranges_for_config(area_names)
            dialog_config = SBGBConfig.default_for_areas(area_names, taxon_ranges)
            dialog_config.root_age = self._estimate_root_age_for_config()
        else:
            dialog_config = deepcopy(current_config)

        if model_name:
            dialog_config.model_name = model_name
        dialog = SBGBConfigDialog(
            area_names=area_names,
            taxon_ranges=self._infer_taxon_ranges_for_config(area_names),
            root_age=self._estimate_root_age_for_config(),
            config=dialog_config,
            cores_label="Cores",
            show_cores_control=True,
            parent=self,
            title="BioGeoBEARS",
            tree=self.current_tree,
        )
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def _open_biogeobears_model_test_config_dialog(self):
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot configure", "Please import a range matrix first.")
            return None

        range_context = self._current_range_matrix_context("Cannot configure")
        if range_context is None:
            return None
        area_names, _taxon_ranges = range_context
        if not area_names:
            QMessageBox.warning(self, "Cannot configure", "No areas were detected from the matrix.")
            return None

        current_config = self.current_biogeobears_model_test_config
        if current_config is not None and list(getattr(current_config, "area_names", []) or []) != area_names:
            current_config = None

        if current_config is None:
            taxon_ranges = self._infer_taxon_ranges_for_config(area_names)
            dialog_config = SBGBConfig.default_for_areas(area_names, taxon_ranges)
            dialog_config.root_age = self._estimate_root_age_for_config()
            dialog_config.test_j_models = True
        else:
            dialog_config = deepcopy(current_config)

        dialog = SBGBConfigDialog(
            area_names=area_names,
            taxon_ranges=self._infer_taxon_ranges_for_config(area_names),
            root_age=self._estimate_root_age_for_config(),
            config=dialog_config,
            cores_label="Cores",
            show_cores_control=True,
            show_model_selector=False,
            show_test_j_models=True,
            parent=self,
            title="Compare Models Using BioGeoBEARS",
            tree=self.current_tree,
        )
        if self._exec_analysis_config(dialog) != QDialog.Accepted:
            return None
        return dialog.config()

    def _current_range_matrix_context(self, title):
        range_matrix = self._current_range_matrix_view(title)
        if range_matrix is None:
            return None

        self._log_area_code_mapping(range_matrix)
        area_names = list(getattr(range_matrix, "state_columns", []) or [])
        taxon_ranges = list(getattr(range_matrix, "range_taxon_ranges", []) or [])
        if not area_names:
            QMessageBox.warning(self, title, "No areas were detected from the matrix.")
            return None

        return list(area_names), [value for value in taxon_ranges if value]

    def _infer_taxon_ranges_for_config(self, area_names):
        range_matrix = self._current_range_matrix_view_silent()
        if range_matrix is not None and list(getattr(range_matrix, "state_columns", []) or []) == list(area_names or []):
            return [
                value
                for value in list(getattr(range_matrix, "range_taxon_ranges", []) or [])
                if value
            ]
        return []

    def _estimate_root_age_for_config(self):
        tree = self.current_tree
        if tree is None:
            return ""
        try:
            _leaf, distance = tree.get_farthest_leaf()
            if float(distance) > 0:
                return "%g" % float(distance)
        except Exception:
            pass
        return ""

    def _count_internal_nodes_for_config(self, tree):
        if tree is None:
            return 0
        try:
            return sum(1 for node in tree.traverse() if not node.is_leaf())
        except Exception:
            return 0

    def _tree_taxon_count_for_config(self, tree):
        if tree is None:
            return 0
        try:
            return len(list(tree.iter_leaves()))
        except Exception:
            try:
                return len(list(tree.get_leaf_names()))
            except Exception:
                return 0

    def _is_sdiva_final_tree_available(self, tree):
        if tree is None:
            return False
        try:
            for node in tree.traverse():
                if node.is_leaf():
                    continue
                if len(getattr(node, "children", []) or []) != 2:
                    return False
            return True
        except Exception:
            return False

    def _sdiva_fossil_nodes_for_config(self, tree, matrix):
        if tree is None or matrix is None:
            return []
        rows = list(getattr(matrix, "rows", []) or [])
        name_to_index = {}
        for idx, row in enumerate(rows, start=1):
            name = str(row.get("Name", "")).strip()
            if name:
                name_to_index[name] = idx
        if not name_to_index:
            return []

        nodes = []
        taxon_count = len(name_to_index)
        counter = 0
        try:
            iterator = tree.traverse("postorder")
        except TypeError:
            iterator = tree.traverse()
        for node in iterator:
            if node.is_leaf():
                continue
            counter += 1
            members = []
            for leaf in node.iter_leaves():
                name = str(leaf.name).strip()
                members.append(str(name_to_index.get(name, name)))
            nodes.append({
                "node_id": str(taxon_count + counter),
                "member": ",".join(members),
            })
        return nodes

    def _sdiva_fossil_node_signature(self, fossil_nodes):
        signature = []
        for node in list(fossil_nodes or []):
            if isinstance(node, dict):
                node_id = str(node.get("node_id", "")).strip()
                member = str(node.get("member", "")).strip()
            else:
                node_id = str(node).strip()
                member = ""
            signature.append("%s|%s" % (node_id, member))
        return signature

    def _prepare_sdiva_config_for_fossil_nodes(self, config, area_names, fossil_nodes):
        if config is None:
            return None
        if list(getattr(config, "area_names", []) or []) != list(area_names or []):
            return None

        current_signature = self._sdiva_fossil_node_signature(fossil_nodes)
        stored_signature = [
            str(value).strip()
            for value in list(getattr(config, "fossil_node_signature", []) or [])
        ]
        fossil_values = list(getattr(config, "fossil_values", []) or [])
        has_fossils = any(str(value).strip() for value in fossil_values)

        if stored_signature == current_signature:
            return config

        sanitized = deepcopy(config)
        sanitized.fossil_node_signature = current_signature
        if has_fossils:
            sanitized.fossil_values = [""] * len(current_signature)
        return sanitized

    def run_sdiva(self, *, prepared_config=None):
        if self.sdiva_worker is not None or (
            self.current_project is not None and self._project_reconstruction_running()
        ):
            QMessageBox.warning(self, "Analysis Running", "A reconstruction analysis is already running.")
            return
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Import a state matrix first.")
            return

        if not self.current_prepared_tree_entries:
            QMessageBox.warning(self, "Cannot Run", "No tree set is available for analysis.")
            return

        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot Run", "Import a consensus tree first.")
            return

        config = prepared_config if prepared_config is not None else self._open_sdiva_config_dialog()
        if config is None:
            return
        self.current_sdiva_config = config
        range_matrix = self._current_range_matrix_view("Cannot run")
        if range_matrix is None:
            return
        if not self._run_range_preflight(
            "S-DIVA",
            range_matrix,
            config=config,
            tree_entries=self.current_prepared_tree_entries,
        ):
            return

        try:
            project_run_id = self._begin_project_sdiva_run(config)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Start S-DIVA", str(exc))
            return

        worker = SDivaRunWorker(
            service=self.sdiva_service,
            tree_entries=self.current_prepared_tree_entries,
            matrix=range_matrix,
            reference_tree=self.current_tree,
            distribution_name="d1",
            config=config,
            run_directory_name=project_run_id or None,
        )

        self._start_analysis_worker(
            worker_attr_name="sdiva_worker",
            worker=worker,
            action=self.run_sdiva_action,
            busy_text="Running S-DIVA...",
            on_success=self._on_sdiva_finished,
            on_failed=self._on_sdiva_failed,
            on_finished=self._on_sdiva_worker_finished,
            on_progress=self._on_sdiva_progress,
        )

    def _on_sdiva_finished(self, result):
        try:
            self._apply_sdiva_result(result)
        except Exception as exc:
            self._fail_pending_project_sdiva_run(str(exc))
            self.progress_panel.set_error("S-DIVA result registration failed")
            QMessageBox.critical(self, "S-DIVA Result Registration Failed", str(exc))

    def _on_sdiva_failed(self, message):
        self._fail_pending_project_sdiva_run(message)
        self.progress_panel.set_error("S-DIVA failed")
        QMessageBox.critical(self, "S-DIVA Run Failed", message)

    def _on_sdiva_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="sdiva_worker",
            action=self.run_sdiva_action,
        )

    def _on_sdiva_progress(self, done, total, message):
        self._on_series_progress("S-DIVA", done, total, message)

    def run_dec(self, *, prepared_config=None):
        if self.dec_worker is not None or (
            self.current_project is not None and self._project_reconstruction_running()
        ):
            QMessageBox.warning(self, "Analysis Running", "A reconstruction analysis is already running.")
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot Run", "Import a consensus tree first.")
            return

        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Import an area presence/absence matrix first.")
            return

        engine_path = Path(self.dec_service.runner.resolve_engine_path())
        if not engine_path.exists():
            QMessageBox.warning(self, "Cannot Run", "lagrange-ng.exe was not found. Configure the DEC engine first.")
            return

        config = prepared_config if prepared_config is not None else self._open_dec_config_dialog()
        if config is None:
            return
        self.current_dec_config = config
        range_matrix = self._current_range_matrix_view("Cannot run")
        if range_matrix is None:
            return
        if not self._run_range_preflight("DEC", range_matrix, config=config):
            return

        try:
            project_run_id = self._begin_project_dec_run(config)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Start DEC", str(exc))
            return

        worker = DECRunWorker(
            service=self.dec_service,
            tree=self.current_tree,
            matrix=range_matrix,
            run_name=project_run_id or None,
            config=config,
            scale_tree_to_root_age=True,
        )

        self._start_analysis_worker(
            worker_attr_name="dec_worker",
            worker=worker,
            action=self.run_dec_action,
            busy_text="Running DEC",
            on_success=self._on_dec_finished,
            on_failed=self._on_dec_failed,
            on_finished=self._on_dec_worker_finished,
        )

    def _on_dec_finished(self, result):
        try:
            self._apply_dec_result(result)
        except Exception as exc:
            self._fail_pending_project_dec_run(str(exc))
            self.progress_panel.set_error("DEC result registration failed")
            QMessageBox.critical(self, "DEC Result Registration Failed", str(exc))

    def _on_dec_failed(self, message):
        self._fail_pending_project_dec_run(message)
        self.progress_panel.set_error("DEC failed")
        QMessageBox.critical(self, "DEC Run Failed", message)

    def _on_dec_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="dec_worker",
            action=self.run_dec_action,
        )


    def run_sdec(self, *, prepared_config=None):
        if self.sdec_worker is not None or (
            self.current_project is not None and self._project_reconstruction_running()
        ):
            QMessageBox.warning(self, "Analysis Running", "A reconstruction analysis is already running.")
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot Run", "Import a consensus tree first.")
            return

        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Import a range matrix first.")
            return

        tree_entries = list(getattr(self, "current_prepared_tree_entries", []) or [])
        if not tree_entries:
            QMessageBox.warning(self, "Cannot Run", "Import a tree set and prepare the analysis trees first.")
            return

        engine_path = Path(self.dec_service.runner.resolve_engine_path())
        if not engine_path.exists():
            QMessageBox.warning(self, "Cannot Run", "lagrange-ng.exe was not found. Configure the DEC engine first.")
            return

        config = prepared_config if prepared_config is not None else self._open_sdec_config_dialog()
        if config is None:
            return
        self.current_sdec_config = config
        range_matrix = self._current_range_matrix_view("Cannot run")
        if range_matrix is None:
            return
        if not self._run_range_preflight(
            "S-DEC",
            range_matrix,
            config=config,
            tree_entries=tree_entries,
        ):
            return

        try:
            project_run_id = self._begin_project_sdec_run(config)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Start S-DEC", str(exc))
            return

        worker = SDECRunWorker(
            service=self.sdec_service,
            reference_tree=self.current_tree,
            matrix=range_matrix,
            tree_entries=tree_entries,
            run_name_prefix=(
                "%s/per_tree/sdec" % project_run_id
                if project_run_id
                else "sdec_debug"
            ),
            config=config,
            run_directory_name=project_run_id or None,
        )

        self._start_analysis_worker(
            worker_attr_name="sdec_worker",
            worker=worker,
            action=self.run_sdec_action,
            busy_text="Running S-DEC",
            on_success=self._on_sdec_finished,
            on_failed=self._on_sdec_failed,
            on_finished=self._on_sdec_worker_finished,
            on_progress=self._on_sdec_progress,
        )

    def _on_sdec_finished(self, result):
        try:
            self._apply_sdec_result(result)
        except Exception as exc:
            self._fail_pending_project_sdec_run(str(exc))
            self.progress_panel.set_error("S-DEC result registration failed")
            QMessageBox.critical(self, "S-DEC Result Registration Failed", str(exc))

    def _on_sdec_failed(self, message):
        self._fail_pending_project_sdec_run(message)
        self.progress_panel.set_error("S-DEC failed")
        QMessageBox.critical(self, "S-DEC Run Failed", message)

    def _on_sdec_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="sdec_worker",
            action=self.run_sdec_action,
        )

    def _on_sdec_progress(self, done, total, message):
        self._on_series_progress("S-DEC", done, total, message)


    def run_bayarea(self, *, prepared_config=None):
        if self.bayarea_worker is not None or (
            self.current_project is not None and self._project_reconstruction_running()
        ):
            QMessageBox.warning(self, "Analysis Running", "A reconstruction analysis is already running.")
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot Run", "Import a tree with branch lengths first.")
            return

        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Import a range matrix first.")
            return

        try:
            self.bayarea_service.runner.resolve_executable_path()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Run", str(exc))
            return

        config = prepared_config if prepared_config is not None else self._open_bayarea_config_dialog()
        if config is None:
            return
        self.current_bayarea_config = config
        range_matrix = self._current_range_matrix_view("Cannot run")
        if range_matrix is None:
            return

        if not self._run_range_preflight("BayArea", range_matrix, config=config):
            return

        try:
            project_run_id = self._begin_project_bayarea_run(config)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Start BayArea", str(exc))
            return

        worker = BayAreaRunWorker(
            service=self.bayarea_service,
            tree=self.current_tree,
            matrix=range_matrix,
            config=config,
            run_name=(project_run_id + "/bayarea") if project_run_id else None,
        )

        self._start_analysis_worker(
            worker_attr_name="bayarea_worker",
            worker=worker,
            action=self.run_bayarea_action,
            busy_text="Running BayArea",
            on_success=self._on_bayarea_finished,
            on_failed=self._on_bayarea_failed,
            on_finished=self._on_bayarea_worker_finished,
            on_progress=self._on_bayarea_progress,
        )

    def _on_bayarea_progress(self, percent, message):
        self.progress_panel.set_progress(int(percent), str(message or "Running BayArea"))

    def _cancel_bayarea(self):
        worker = self.bayarea_worker
        if worker is None:
            return
        worker.cancel()
        self.progress_panel.set_busy_indeterminate("Stopping BayArea ...")

    def _on_bayarea_cancelled(self, message):
        self._fail_pending_project_bayarea_run(
            str(message or "BayArea run cancelled.")
        )
        self.progress_panel.set_idle("BayArea cancelled")
        self.append_run_log(str(message or "BayArea run cancelled."))

    def _on_bayarea_finished(self, result):
        try:
            result = self._prompt_bayarea_burnin(result)
            self._warn_bayarea_convergence(result)
            self._apply_biogeobears_result(result)
        except Exception as exc:
            self._fail_pending_project_bayarea_run(str(exc))
            self.progress_panel.set_error("BayArea result registration failed")
            QMessageBox.critical(self, "BayArea Result Registration Failed", str(exc))

    def _warn_bayarea_convergence(self, result):
        stats = dict(getattr(result, "model_statistics", {}) or {})
        rhat = dict(stats.get("bayarea_split_rhat", {}) or {})
        failed = []
        for name, value in rhat.items():
            try:
                number = float(value)
            except Exception:
                continue
            if number > 1.05:
                failed.append("%s=%s" % (name, "infinite" if number == float("inf") else "%.3f" % number))
        if failed:
            QMessageBox.warning(
                self,
                "BayArea convergence warning",
                "The BayArea run completed, but the independent chains did not converge "
                "(split-Rhat above 1.05: %s).\n\n"
                "The reconstruction will remain available for diagnosis, but it should not be used "
                "as a final inference. Increase chain length and inspect every parameter trace."
                % ", ".join(failed),
            )
            return

        warnings = list(getattr(result, "parse_warnings", []) or [])
        convergence_warnings = [
            warning for warning in warnings
            if "low approximate single-chain ESS" in str(warning)
            or "first and second retained halves" in str(warning)
        ]
        if convergence_warnings:
            QMessageBox.warning(
                self,
                "BayArea convergence warning",
                "The BayArea run completed, but at least one parameter trace has low ESS or strong "
                "within-chain drift. The result will be displayed for diagnosis; inspect the Tracer "
                "view and run independent chains before final interpretation.",
            )

    def _prompt_bayarea_burnin(self, result):
        stats = dict(getattr(result, "model_statistics", {}) or {})
        parameters_path = str(stats.get("parameters_path", "") or "").strip()
        parameters_paths = [
            str(path).strip()
            for path in list(stats.get("bayarea_chain_parameters_paths", []) or [])
            if str(path).strip()
        ]
        if not parameters_paths and parameters_path:
            parameters_paths = [parameters_path]
        if not parameters_paths:
            return result

        try:
            dialog = BayAreaTracerDialog(
                parameters_path=parameters_paths,
                sample_frequency=int(stats.get("sample_frequency", 0) or 0),
                chain_length=int(stats.get("chain_length", 0) or 0),
                burnin=int(stats.get("burnin", 0) or 0),
                parent=self,
            )
        except Exception as exc:
            QMessageBox.warning(self, "BayArea tracer", str(exc))
            return result

        if dialog.exec_() != QDialog.Accepted:
            return result

        burnin = dialog.selected_burnin()
        try:
            reparsed = self.bayarea_service.reparse_existing_result(
                reference_tree=self.current_tree,
                result=result,
                burnin=burnin,
            )
        except Exception as exc:
            QMessageBox.warning(self, "BayArea tracer", str(exc))
            return result

        self.current_bayarea_config = getattr(reparsed, "config", self.current_bayarea_config)
        return reparsed

    def _on_bayarea_failed(self, message):
        self._fail_pending_project_bayarea_run(message)
        self.progress_panel.set_error("BayArea failed")
        QMessageBox.critical(self, "BayArea Run Failed", message)

    def _on_bayarea_worker_finished(self):
        self.progress_panel.clear_cancel_handler()
        self._finish_analysis_worker(
            worker_attr_name="bayarea_worker",
            action=self.run_bayarea_action,
        )

    def run_bbm(self, *, prepared_config=None):
        if self.bbm_worker is not None or (
            self.current_project is not None and self._project_reconstruction_running()
        ):
            QMessageBox.warning(self, "Analysis Running", "A reconstruction analysis is already running.")
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot Run", "Import a consensus tree first.")
            return

        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Import a range matrix first.")
            return

        try:
            self.bbm_service.runner.resolve_executable_path()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Run", str(exc))
            return

        config = prepared_config if prepared_config is not None else self._open_bbm_config_dialog()
        if config is None:
            return
        self.current_bbm_config = config
        range_matrix = self._current_range_matrix_view("Cannot run")
        if range_matrix is None:
            return

        if not self._run_range_preflight("BBM", range_matrix, config=config):
            return

        try:
            project_run_id = self._begin_project_bbm_run(config)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Start BBM", str(exc))
            return

        worker = BBMRunWorker(
            service=self.bbm_service,
            tree=self.current_tree,
            matrix=range_matrix,
            run_name=(project_run_id + "/bbm") if project_run_id else "bbm_debug",
            config=config,
        )

        self._start_analysis_worker(
            worker_attr_name="bbm_worker",
            worker=worker,
            action=self.run_bbm_action,
            busy_text="Running BBM",
            on_success=self._on_bbm_finished,
            on_failed=self._on_bbm_failed,
            on_finished=self._on_bbm_worker_finished,
        )

    def _on_bbm_finished(self, result):
        try:
            self._apply_biogeobears_result(result)
        except Exception as exc:
            self._fail_pending_project_bbm_run(str(exc))
            self.progress_panel.set_error("BBM result registration failed")
            QMessageBox.critical(self, "BBM Result Registration Failed", str(exc))

    def _on_bbm_failed(self, message):
        self._fail_pending_project_bbm_run(message)
        self.progress_panel.set_error("BBM failed")
        QMessageBox.critical(self, "BBM Run Failed", message)

    def _on_bbm_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="bbm_worker",
            action=self.run_bbm_action,
        )

    def run_sbayestraits(self, *, prepared_config=None):
        self.run_bayestraits(prepared_config=prepared_config, tree_set=True)

    def run_bayestraits(self, *, prepared_config=None, tree_set=False):
        method = "S-BayesTraits" if tree_set else "BayesTraits"
        if self.current_project is not None and self._analysis_input_change_blocked():
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot Run", "Import a reference or consensus tree first.")
            return

        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Import a trait matrix first.")
            return

        tree_entries = list(self.current_prepared_tree_entries or []) if tree_set else []
        if tree_set and not tree_entries:
            QMessageBox.warning(self, "Cannot Run S-BayesTraits", "Import a tree set and prepare analyzable trees first.")
            return

        try:
            self.bayestraits_service.runner.resolve_executable_path()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Run", str(exc))
            return

        config = prepared_config if prepared_config is not None else self._open_bayestraits_config_dialog(tree_set=tree_set)
        if config is None:
            return
        config.use_tree_collection = tree_set
        try:
            config.validate()
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot Start " + method, str(exc))
            return
        if tree_set:
            self.current_sbayestraits_config = config
        else:
            self.current_bayestraits_config = config
        trait_column = str(getattr(config, "trait_column", "") or "").strip()
        if trait_column:
            self.current_selected_trait_column = trait_column
            self.matrix_preview.set_selected_trait_column(trait_column)

        if not self._confirm_bayestraits_runtime(config):
            return

        try:
            project_run_id = self._begin_project_trait_run(method, config)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Start " + method, str(exc))
            return

        worker = BayesTraitsRunWorker(
            service=self.bayestraits_service,
            reference_tree=self._copy_tree_for_worker(self.current_tree),
            matrix=deepcopy(self.current_matrix),
            tree_entries=tree_entries,
            run_name=project_run_id or ("sbayestraits_debug" if tree_set else "bayestraits_debug"),
            config=deepcopy(config),
        )
        action = self.run_sbayestraits_action if tree_set else self.run_bayestraits_action
        worker._rasp_bayestraits_action = action
        worker._rasp_bayestraits_method = method

        self._start_analysis_worker(
            worker_attr_name="bayestraits_worker",
            worker=worker,
            action=action,
            busy_text=("Running %s | %s | %s trees" % (method, config.analysis_method, len(tree_entries))
                       if tree_set else "Running BayesTraits"),
            on_success=self._on_bayestraits_finished,
            on_failed=self._on_bayestraits_failed,
            on_finished=self._on_bayestraits_worker_finished,
            on_progress=self._on_bayestraits_progress,
        )

    def _on_bayestraits_progress(self, done, total, message):
        self.progress_panel.set_progress(min(99, int(100 * done / max(1, total))), message)
        self._set_status_message(message)

    def _on_bayestraits_finished(self, result):
        self._complete_trait_run(result)

    def _on_bayestraits_failed(self, message):
        method = getattr(self.bayestraits_worker, "_rasp_bayestraits_method", "BayesTraits")
        self._fail_pending_project_trait_run(message)
        self.progress_panel.set_error(method + " failed")
        QMessageBox.critical(self, method + " Run Failed", message)

    def _on_bayestraits_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="bayestraits_worker",
            action=getattr(self.bayestraits_worker, "_rasp_bayestraits_action", self.run_bayestraits_action),
        )

    def _confirm_bayestraits_runtime(self, config):
        if not bool(getattr(config, "continuous_asr", False)):
            return True

        tip_count, internal_count = self._bayestraits_tree_size(self.current_tree)
        iterations = max(0, int(getattr(config, "iterations", 0) or 0))
        sample_frequency = max(1, int(getattr(config, "sample_frequency", 1) or 1))
        burnin = max(0, int(getattr(config, "burnin", 0) or 0))
        retained_samples = max(0, int((max(0, iterations - burnin) // sample_frequency) + 1))
        total_node_tags = internal_count
        tree_count = len(self.current_prepared_tree_entries or []) if config.use_tree_collection else 1
        total_node_tags *= tree_count

        warnings = []
        if tree_count > 1:
            warnings.append(
                "Each of the %s selected trees runs both native MCMC stages, with up to %s parallel trees. "
                "Memory and total computation grow with tree size, tree count and retained samples; "
                "use tree sampling or fewer parallel trees for large datasets."
                % (tree_count, min(config.threads, tree_count)))
        if retained_samples < 100:
            warnings.append(
                "Retained posterior samples are fewer than 100; this is suitable for a smoke test, "
                "not for interpreting continuous node values."
            )
        if internal_count >= 200:
            warnings.append(
                "The reference tree has %s internal nodes. BayesTraits Continuous ASR estimates "
                "one unknown value per internal node, so this is a large Bayesian job." % internal_count
            )
        if internal_count >= 300 and iterations >= 5000000:
            warnings.append(
                "This is a large BayesTraits job. It can still take a long time on "
                "tetrapod-sized trees."
            )

        if not warnings:
            return True

        message = (
            "BayesTraits Continuous ASR runtime check\n\n"
            "Tips: %s\n"
            "Internal nodes / estimated node tags per run: %s\n"
            "Iterations: %s\n"
            "Sample period: %s\n"
            "BurnIn: %s\n"
            "Retained samples per run: about %s\n"
            "Total node tags in this run: %s\n\n"
            "%s\n\n"
            "Continue?"
            % (
                tip_count,
                internal_count,
                iterations,
                sample_frequency,
                burnin,
                retained_samples,
                total_node_tags,
                "\n".join("- " + item for item in warnings),
            )
        )
        reply = QMessageBox.warning(
            self,
            "Large BayesTraits job",
            message,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        return reply == QMessageBox.Yes

    def _bayestraits_tree_size(self, tree):
        if tree is None:
            return 0, 0
        tips = 0
        internals = 0
        for node in tree.traverse():
            if node.is_leaf():
                tips += 1
            else:
                internals += 1
        return tips, internals

    def run_sdtt(self, *, prepared_config=None):
        self.run_dtt(prepared_config=prepared_config, tree_set=True)

    def run_dtt(self, *, prepared_config=None, tree_set=False):
        if self._analysis_input_change_blocked():
            return
        if prepared_config is None and not tree_set:
            self.open_result_window()
            view = self.current_result_window
            if view is None or not view._is_continuous_result():
                QMessageBox.information(self, "DTT", "Open a continuous ancestral reconstruction first.")
                return
            view.dtt_action.setChecked(True)
            return
        self._dtt_origin_window = None
        method = "S-DTT" if tree_set else "DTT"
        try:
            if self.current_tree is None or self.current_matrix is None:
                raise ValueError("Select a reference time tree and a continuous trait dataset.")
            if tree_set and not self.current_prepared_tree_entries:
                raise ValueError("Prepare a tree set before running S-DTT.")
            self.dtt_service.runner.resolve_rscript_path()
            config = prepared_config
            if config is None:
                column = self.current_selected_trait_column or self.current_matrix.state_columns[0]
                dialog = DTTConfigDialog(tree=self.current_tree, trait_column=column,
                                         tree_set=tree_set, parent=self)
                if dialog.exec_() != QDialog.Accepted:
                    return
                config = dialog._collect_config()
            config.validate()
            self.dtt_service.validate_tree(self.current_tree, config)
            self.dtt_service._trait_values(self.current_tree, self.current_matrix, config)
            project_run_id = self._begin_project_trait_run(method, config)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Start " + method, str(exc))
            return
        self._dtt_action = self.run_sdtt_action if tree_set else self.run_dtt_action
        worker = DTTRunWorker(
            service=self.dtt_service, tree=self._copy_tree_for_worker(self.current_tree),
            matrix=deepcopy(self.current_matrix), config=deepcopy(config),
            tree_entries=deepcopy(self.current_prepared_tree_entries) if tree_set else None,
            run_name=project_run_id or None,
        )
        self._start_analysis_worker(
            worker_attr_name="dtt_worker", worker=worker, action=self._dtt_action,
            busy_text="Running " + method, on_success=self._on_dtt_finished,
            on_failed=self._on_dtt_failed, on_finished=self._on_dtt_worker_finished,
            on_progress=self._on_dtt_progress,
        )

    def _load_result_tree_dtt_results(self, view):
        project = self.current_project
        if project is None or str(getattr(view, "project_root_path", "")) != str(project.root_path):
            return
        source = project.object_by_id(view.project_source_object_id)
        if source is None:
            return
        loaded, errors = [], []
        try:
            self.project_service.verify_object_path(project, source)
        except (OSError, ValueError) as exc:
            view.dtt_panel.status.setText("Saved DTT results unavailable: %s" % exc)
            return
        for item in project.objects:
            if item.object_type != "dtt_result" or item.metadata.get("source_result_object_id") != source.object_id:
                continue
            try:
                path = self.project_service.verify_object_path(project, item)
                result = self.dtt_service.read(path)
                origin = result.method.get("reconstruction", {})
                if (origin.get("source_result_object_id") != source.object_id or
                        origin.get("source_result_sha256") != source.sha256):
                    raise ValueError("Ancestral reconstruction fingerprint differs")
                loaded.append(result)
            except (OSError, ValueError, RuntimeError, KeyError) as exc:
                errors.append("%s: %s" % (item.name, exc))
        view.dtt_panel.load_results(loaded)
        if errors:
            view.dtt_panel.status.setText("%s saved DTT result(s) unavailable; see run log" % len(errors))
            self.append_run_log("DTT result restoration:\n" + "\n".join(errors))

    def _run_result_tree_dtt(self, config, view):
        if self._analysis_input_change_blocked():
            return
        try:
            config.validate()
            source_id = view.project_source_object_id
            source_sha256 = ""
            source_item = None
            if self.current_project is not None:
                if str(getattr(view, "project_root_path", "")) != str(self.current_project.root_path):
                    raise ValueError("This result tree belongs to a different project.")
                source_item = self.current_project.object_by_id(source_id)
                if source_item is None or source_item.object_type != "trait_result":
                    raise ValueError("Save the source reconstruction to this project before running DTT.")
                self.project_service.verify_object_path(self.current_project, source_item)
                source_sha256 = source_item.sha256
            tree, matrix, source = self.dtt_service.reconstruction_input(view.current_result, source_id, source_sha256)
            if source_item is not None:
                from domain.services.tree_branch_scale import input_tree_units, require_time_tree
                for unit in input_tree_units(self.current_project, source_item):
                    require_time_tree(unit, tree, confirmed=config.dated_tree_confirmed)
                    if unit == "years" and config.time_unit == "Ma":
                        raise ValueError("The source tree uses years, not Ma.")
            self.dtt_service.validate_reconstruction(source, tree, matrix, config)
            self.dtt_service.validate_tree(tree, config)
            self.dtt_service.validate_time_window(tree, config)
            self.dtt_service.runner.resolve_rscript_path()
            project_run_id = ""
            if self.current_project is not None:
                requested = dict(config.to_preset_dict(), source_result_object_id=source_id,
                                 source_result_sha256=source_sha256, estimator=source["model"],
                                 input_profile={"mode": "saved_reconstruction", "preferred_column": config.trait_column})
                run = self.project_service.begin_analysis_run(self.current_project, "DTT", [source_id],
                                                               requested_config=requested)
                project_run_id = self._pending_trait_project_run_id = run.run_id
                self._refresh_project_explorer()
            self._dtt_origin_window = view
            self._dtt_origin_result = view.current_result
            self._dtt_action = self.run_dtt_action
            worker = DTTRunWorker(service=self.dtt_service, tree=tree, matrix=matrix,
                config=deepcopy(config), reconstruction=deepcopy(source), run_name=project_run_id or None)
            view.dtt_panel.set_busy(True, "Running DTT | %s | %s" % (config.scope_name, source["model"]))
            self._start_analysis_worker(worker_attr_name="dtt_worker", worker=worker, action=self._dtt_action,
                busy_text="Running DTT", on_success=self._on_dtt_finished, on_failed=self._on_dtt_failed,
                on_finished=self._on_dtt_worker_finished, on_progress=self._on_result_tree_dtt_progress)
        except Exception as exc:
            view.dtt_panel.set_busy(False, "Cannot start DTT: %s" % exc)
            if self._pending_trait_project_run_id:
                self._fail_pending_project_trait_run(str(exc))

    def _on_dtt_progress(self, done, total, message):
        if total > 0:
            self.progress_panel.set_progress(max(0, min(99, int(100 * done / total))), message)
        else:
            self.progress_panel.set_busy_indeterminate(message, keep_cancel=True)
            self.append_run_log(message)
        self._set_status_message(message)

    def _on_result_tree_dtt_progress(self, done, total, message):
        self._on_dtt_progress(done, total, message)
        view = getattr(self, "_dtt_origin_window", None)
        if view is self.current_result_window and view.current_result is self._dtt_origin_result:
            view.dtt_panel.update_progress(done, total, message)

    def _cancel_result_tree_dtt(self):
        worker = self.dtt_worker
        if worker is not None:
            self._request_analysis_cancel(worker)

    def _on_dtt_finished(self, result):
        try:
            directory = Path(result.run_directory)
            item = None
            if self.current_project is not None:
                run_id = self._pending_trait_project_run_id
                run = self.current_project.run_by_id(run_id)
                if run is None:
                    raise ValueError("The DTT result has no pending project run.")
                expected = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
                if expected.resolve() != directory.resolve():
                    raise ValueError("The DTT output does not belong to this project run.")
                effective = dict(result.config.to_preset_dict(), result_kind="dtt", method=run.method,
                                 input_tree_count=result.input_tree_count, scientific_method=result.method)
                if result.method.get("reconstruction"):
                    effective.update(source_result_object_id=result.method["reconstruction"]["source_result_object_id"])
                item = self.project_service.register_result_object(
                    self.current_project, run_id, object_type="dtt_result",
                    name="%s | %s | %s%s" % (run.method, result.config.trait_column,
                        result.config.scope_name.split(" | ")[0], " | Variance groups" if result.has_groups else ""),
                    result_path=directory / "dtt_result.json", metadata=effective,
                )
                _, logs = self._project_series_run_artifacts(directory)
                engine = {}
                for name, path in (("rscript_executable", self.dtt_service.runner.resolve_rscript_path()),
                                   ("dtt_runner_script", directory / "per_tree/tree_0001/dtt_runner.R"),
                                   ("dtt_plot_script", directory / "dtt_plot.R")):
                    engine[name] = {"path": str(path), "sha256": self.project_service.sha256(path)}
                self.project_service.complete_analysis_run(
                    self.current_project, run_id, effective_parameters=effective,
                    generated_config_path=directory / "dtt_request.json", log_paths=logs, engine=engine,
                )
                self._pending_trait_project_run_id = ""
                self._refresh_project_explorer(select_object_id=item.object_id)
                self.workspace.show_run(run_id)
            self.progress_panel.set_done("DTT completed")
            self.append_run_log("DTT completed: %s tree(s), %s time slices. Total = within + between.\n%s" % (
                result.input_tree_count, len(result.rows), result.method["note"]))
            origin = getattr(self, "_dtt_origin_window", None)
            if origin is not None:
                if origin is self.current_result_window and origin.current_result is self._dtt_origin_result:
                    origin.show_dtt_result(result)
            else:
                self._show_dtt_result(result, item.object_id if item else result.run_directory)
        except Exception as exc:
            self._on_dtt_failed("Cannot register or open the DTT result: %s" % exc)

    def _on_dtt_failed(self, message):
        self._fail_pending_project_trait_run(message)
        self.progress_panel.set_error("DTT failed")
        origin = getattr(self, "_dtt_origin_window", None)
        if origin is not None and origin is self.current_result_window:
            origin.dtt_panel.set_busy(False, "DTT failed: %s" % message)
        QMessageBox.critical(self, "DTT Failed", message)

    def _on_dtt_worker_finished(self):
        worker = self.dtt_worker
        origin = getattr(self, "_dtt_origin_window", None)
        if origin is not None and origin is self.current_result_window:
            origin.dtt_panel.set_busy(False, "DTT cancelled; no completed result was imported"
                if worker is not None and worker._rasp_cancel_requested else "")
        self._finish_analysis_worker("dtt_worker", self._dtt_action)
        self._dtt_origin_window = None

    def _open_project_dtt_result(self, item):
        path = self.project_service.verify_object_path(self.current_project, item)
        result = self.dtt_service.read(path)
        source = result.method.get("reconstruction")
        if source:
            source_item = self.current_project.object_by_id(source["source_result_object_id"])
            if source_item is not None and source_item.sha256 == source["source_result_sha256"]:
                try:
                    if not self._restore_project_reconstruction_result(source_item):
                        return
                except (OSError, ValueError, RuntimeError, KeyError) as exc:
                    result.warnings.append("The source reconstruction could not be restored: %s" % exc)
                else:
                    self.open_result_window()
                    self.current_result_window.show_dtt_result(result, restore_config=True)
                    return
            else:
                result.warnings.append("The source reconstruction is unavailable or has changed.")
            self.statusBar().showMessage("Source tree unavailable; opened the saved DTT independently.", 8000)
        self._show_dtt_result(result, item.object_id)

    def _show_dtt_result(self, result, identity):
        window = self._dtt_windows.get(identity)
        if window is None:
            window = DTTResultDialog(result, self)
            window.setAttribute(Qt.WA_DeleteOnClose)
            window.setProperty("dttIdentity", identity)
            self._dtt_windows[identity] = window
            window.finished.connect(self._forget_dtt_window)
        window.show()
        window.raise_()
        window.activateWindow()

    def _forget_dtt_window(self, _result):
        window = self.sender()
        identity = window.property("dttIdentity")
        if self._dtt_windows.get(identity) is window:
            self._dtt_windows.pop(identity, None)

    def _close_dtt_windows(self):
        self.analysis_links.close_all()
        self.trait_histories.close_all()
        self.corhmm_histories.close_all()
        for window in list(self._dtt_windows.values()):
            window.close()
        self._dtt_windows.clear()

    def run_phytools(self, *, prepared_config=None):
        if self.current_project is not None and self._analysis_input_change_blocked():
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot run", "Please import a reference/consensus tree first.")
            return
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot run", "Please import a trait matrix first.")
            return
        try:
            self.phytools_service.runner.resolve_rscript_path()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot run", str(exc))
            return

        config = prepared_config if prepared_config is not None else self._open_phytools_config_dialog(
            current_config=self.current_phytools_config,
            method_keys=list(PHYTOOLS_CONTINUOUS_METHODS.keys()),
            title="phytools",
        )
        if config is None:
            return
        self.current_phytools_config = config
        trait_column = str(getattr(config, "trait_column", "") or "").strip()
        if trait_column:
            self.current_selected_trait_column = trait_column
            self.matrix_preview.set_selected_trait_column(trait_column)

        try:
            project_run_id = self._begin_project_trait_run("phytools", config)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Start phytools", str(exc))
            return
        worker = PhytoolsRunWorker(
            service=self.phytools_service,
            tree=self._copy_tree_for_worker(self.current_tree),
            matrix=deepcopy(self.current_matrix),
            config=deepcopy(config),
            run_name=project_run_id or "phytools_debug",
        )
        self._start_analysis_worker(
            worker_attr_name="phytools_worker",
            worker=worker,
            action=self.run_phytools_action,
            busy_text="Running phytools",
            on_success=self._on_phytools_finished,
            on_failed=self._on_phytools_failed,
            on_finished=self._on_phytools_worker_finished,
        )

    def _on_phytools_finished(self, result):
        self._complete_trait_run(result)

    def _on_phytools_failed(self, message):
        self._fail_pending_project_trait_run(message)
        self.progress_panel.set_error("phytools run failed")
        QMessageBox.critical(self, "phytools run failed", message)

    def _on_phytools_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="phytools_worker",
            action=self.run_phytools_action,
        )

    def run_ape(self, *, prepared_config=None):
        if self.current_project is not None and self._analysis_input_change_blocked():
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot run", "Please import a reference/consensus tree first.")
            return
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot run", "Please import a trait matrix first.")
            return
        try:
            self.phytools_service.runner.resolve_rscript_path()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot run", str(exc))
            return

        config = prepared_config if prepared_config is not None else self._open_phytools_config_dialog(
            current_config=self.current_ape_config,
            method_keys=list(PHYTOOLS_DISCRETE_METHODS.keys()),
            title="ape",
        )
        if config is None:
            return
        self.current_ape_config = config
        trait_column = str(getattr(config, "trait_column", "") or "").strip()
        if trait_column:
            self.current_selected_trait_column = trait_column
            self.matrix_preview.set_selected_trait_column(trait_column)

        try:
            project_run_id = self._begin_project_trait_run("ape", config)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Start ape", str(exc))
            return
        worker = PhytoolsRunWorker(
            service=self.phytools_service,
            tree=self._copy_tree_for_worker(self.current_tree),
            matrix=deepcopy(self.current_matrix),
            config=deepcopy(config),
            run_name=project_run_id or "ape_debug",
        )
        self._start_analysis_worker(
            worker_attr_name="ape_worker",
            worker=worker,
            action=self.run_ape_action,
            busy_text="Running ape",
            on_success=self._on_ape_finished,
            on_failed=self._on_ape_failed,
            on_finished=self._on_ape_worker_finished,
        )

    def _on_ape_finished(self, result):
        self._complete_trait_run(result)

    def _on_ape_failed(self, message):
        self._fail_pending_project_trait_run(message)
        self.progress_panel.set_error("ape run failed")
        QMessageBox.critical(self, "ape run failed", message)

    def _on_ape_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="ape_worker",
            action=self.run_ape_action,
        )

    def run_sphytools(self, *, prepared_config=None):
        if self.current_project is not None and self._analysis_input_change_blocked():
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot run", "Please import a reference/consensus tree first.")
            return
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot run", "Please import a trait matrix first.")
            return
        tree_entries = list(getattr(self, "current_prepared_tree_entries", []) or [])
        if not tree_entries:
            QMessageBox.warning(self, "Cannot run", "Please import a tree set and prepare analyzable trees first.")
            return
        try:
            self.phytools_service.runner.resolve_rscript_path()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot run", str(exc))
            return

        config = prepared_config if prepared_config is not None else self._open_phytools_config_dialog(
            tree_set=True,
            current_config=self.current_sphytools_config,
            method_keys=list(PHYTOOLS_TREESET_CONTINUOUS_METHODS.keys()),
            title="S-phytools",
        )
        if config is None:
            return
        self.current_sphytools_config = config
        trait_column = str(getattr(config, "trait_column", "") or "").strip()
        if trait_column:
            self.current_selected_trait_column = trait_column
            self.matrix_preview.set_selected_trait_column(trait_column)

        try:
            project_run_id = self._begin_project_trait_run("S-phytools", config)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Start S-phytools", str(exc))
            return
        worker = SPhytoolsRunWorker(
            service=self.sphytools_service,
            reference_tree=self._copy_tree_for_worker(self.current_tree),
            matrix=deepcopy(self.current_matrix),
            tree_entries=tree_entries,
            config=deepcopy(config),
            run_name_prefix="sphytools_debug",
            run_directory_name=project_run_id or None,
        )
        self._start_analysis_worker(
            worker_attr_name="sphytools_worker",
            worker=worker,
            action=self.run_sphytools_action,
            busy_text="Running S-phytools",
            on_success=self._on_sphytools_finished,
            on_failed=self._on_sphytools_failed,
            on_finished=self._on_sphytools_worker_finished,
            on_progress=self._on_sphytools_progress,
        )

    def _on_sphytools_finished(self, result):
        self._complete_trait_run(result)

    def _on_sphytools_failed(self, message):
        self._fail_pending_project_trait_run(message)
        self.progress_panel.set_error("S-phytools run failed")
        QMessageBox.critical(self, "S-phytools run failed", message)

    def _on_sphytools_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="sphytools_worker",
            action=self.run_sphytools_action,
        )

    def _on_sphytools_progress(self, done, total, message):
        self._on_series_progress("S-phytools", done, total, message)

    def run_sape(self, *, prepared_config=None):
        if self.current_project is not None and self._analysis_input_change_blocked():
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot run", "Please import a reference/consensus tree first.")
            return
        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot run", "Please import a trait matrix first.")
            return
        tree_entries = list(getattr(self, "current_prepared_tree_entries", []) or [])
        if not tree_entries:
            QMessageBox.warning(self, "Cannot run", "Please import a tree set and prepare analyzable trees first.")
            return
        try:
            self.phytools_service.runner.resolve_rscript_path()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot run", str(exc))
            return

        config = prepared_config if prepared_config is not None else self._open_phytools_config_dialog(
            tree_set=True,
            current_config=self.current_sape_config,
            method_keys=list(PHYTOOLS_DISCRETE_METHODS.keys()),
            title="S-ape",
        )
        if config is None:
            return
        self.current_sape_config = config
        trait_column = str(getattr(config, "trait_column", "") or "").strip()
        if trait_column:
            self.current_selected_trait_column = trait_column
            self.matrix_preview.set_selected_trait_column(trait_column)

        try:
            project_run_id = self._begin_project_trait_run("S-ape", config)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Start S-ape", str(exc))
            return
        worker = SPhytoolsRunWorker(
            service=self.sphytools_service,
            reference_tree=self._copy_tree_for_worker(self.current_tree),
            matrix=deepcopy(self.current_matrix),
            tree_entries=tree_entries,
            config=deepcopy(config),
            run_name_prefix="sape_debug",
            run_directory_name=project_run_id or None,
        )
        self._start_analysis_worker(
            worker_attr_name="sape_worker",
            worker=worker,
            action=self.run_sape_action,
            busy_text="Running S-ape",
            on_success=self._on_sape_finished,
            on_failed=self._on_sape_failed,
            on_finished=self._on_sape_worker_finished,
            on_progress=self._on_sape_progress,
        )

    def _on_sape_finished(self, result):
        self._complete_trait_run(result)

    def _on_sape_failed(self, message):
        self._fail_pending_project_trait_run(message)
        self.progress_panel.set_error("S-ape run failed")
        QMessageBox.critical(self, "S-ape run failed", message)

    def _on_sape_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="sape_worker",
            action=self.run_sape_action,
        )

    def _on_sape_progress(self, done, total, message):
        self._on_series_progress("S-ape", done, total, message)


    def run_sbgb(self, *, prepared_config=None):
        if self.sbgb_worker is not None or (
            self.current_project is not None and self._project_reconstruction_running()
        ):
            QMessageBox.warning(self, "Analysis Running", "A reconstruction analysis is already running.")
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot Run", "Import a consensus tree first.")
            return

        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Import a range matrix first.")
            return

        tree_entries = list(getattr(self, "current_prepared_tree_entries", []) or [])
        if not tree_entries:
            QMessageBox.warning(self, "Cannot Run", "Import a tree set and prepare the analysis trees first.")
            return

        try:
            self.biogeobears_service.runner.resolve_rscript_path()
            self.biogeobears_service.runner.resolve_wrapper_script_path()
            self.biogeobears_service.runner.resolve_site_library_path()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Run", str(exc))
            return

        config = prepared_config if prepared_config is not None else self._open_sbgb_config_dialog()
        if config is None:
            return
        self.current_sbgb_config = config
        range_matrix = self._current_range_matrix_view("Cannot run")
        if range_matrix is None:
            return

        model_name = str(config.model_name)
        display_model = SBGB_MODEL_DISPLAY.get(model_name, model_name)
        if not bool(config.include_null_range):
            display_model = "%s (no null range)" % display_model

        if not self._run_range_preflight(
            "S-BioGeoBEARS",
            range_matrix,
            config=config,
            tree_entries=tree_entries,
        ):
            return

        try:
            project_run_id = self._begin_project_sbgb_run(config)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Start S-BioGeoBEARS", str(exc))
            return

        worker = SBGBRunWorker(
            service=self.sbgb_service,
            reference_tree=self.current_tree,
            matrix=range_matrix,
            tree_entries=tree_entries,
            run_name_prefix=(
                "%s/per_tree/sbgb_%s" % (project_run_id, model_name.lower())
                if project_run_id
                else f"sbgb_{model_name.lower()}"
            ),
            config=config,
            run_directory_name=project_run_id or None,
        )

        self._start_analysis_worker(
            worker_attr_name="sbgb_worker",
            worker=worker,
            action=self.run_sbgb_action,
            busy_text=f"Running S-BGB-{display_model}",
            on_success=self._on_sbgb_finished,
            on_failed=self._on_sbgb_failed,
            on_finished=self._on_sbgb_worker_finished,
            on_progress=self._on_sbgb_progress,
        )

    def _on_sbgb_finished(self, result):
        try:
            self._apply_biogeobears_result(result)
        except Exception as exc:
            self._fail_pending_project_sbgb_run(str(exc))
            self.progress_panel.set_error("S-BioGeoBEARS result registration failed")
            QMessageBox.critical(self, "S-BioGeoBEARS Result Registration Failed", str(exc))

    def _on_sbgb_failed(self, message):
        self._fail_pending_project_sbgb_run(message)
        self.progress_panel.set_error("S-BGB failed")
        QMessageBox.critical(self, "S-BioGeoBEARS Run Failed", message)

    def _on_sbgb_progress(self, completed, total, _message):
        self._on_series_progress(
            "S-BGB",
            completed,
            total,
            _message or "S-BGB tree %s/%s finished" % (completed, total),
        )
        return
        total = max(1, int(total or 1))
        completed = max(0, int(completed or 0))
        percent = int(100.0 * completed / total)
        text = "S-BGB running: %s/%s trees completed" % (completed, total)
        self.progress_panel.set_progress(percent, text)
        self._set_status_message(text)

    def _on_series_progress(self, key, done, total, message):
        total = max(1, int(total or 1))
        done = max(0, min(int(done or 0), total))
        percent = int(100.0 * done / total)
        label = str(key or "S-series")
        text = str(message or "%s %s/%s finished" % (label, done, total))
        self.progress_panel.set_progress(percent, text)
        self._set_status_message(text)

        bucket = int(percent / 5) * 5
        if done >= total:
            bucket = 100
        if bucket <= 0:
            return
        last_bucket = int(self._series_progress_log_buckets.get(label, 0) or 0)
        if bucket > last_bucket:
            self._series_progress_log_buckets[label] = bucket
            self.append_run_log("%s progress: %s%% (%s/%s)" % (label, bucket, done, total))

    def _on_sbgb_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="sbgb_worker",
            action=self.run_sbgb_action,
        )


    def run_biogeobears(self, model_name=None, *, prepared_config=None):
        if isinstance(model_name, bool):
            model_name = None

        if self.biogeobears_worker is not None or (
            self.current_project is not None and self._project_reconstruction_running()
        ):
            QMessageBox.warning(self, "Analysis Running", "A reconstruction analysis is already running.")
            return

        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot Run", "Import a consensus tree first.")
            return

        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Import a range matrix first.")
            return

        try:
            self.biogeobears_service.runner.resolve_wrapper_script_path()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Run", str(exc))
            return

        config = prepared_config if prepared_config is not None else self._open_biogeobears_config_dialog(model_name)
        if config is None:
            return
        self.current_biogeobears_config = config
        range_matrix = self._current_range_matrix_view("Cannot run")
        if range_matrix is None:
            return

        effective_model_name = str(config.model_name)
        display_model = SBGB_MODEL_DISPLAY.get(effective_model_name, effective_model_name)
        if not bool(config.include_null_range):
            display_model = "%s (no null range)" % display_model

        if not self._run_range_preflight("BioGeoBEARS", range_matrix, config=config):
            return

        if effective_model_name not in {
            "DEC",
            "DECJ",
            "DIVALIKE",
            "DIVALIKEJ",
            "BAYAREALIKE",
            "BAYAREALIKEJ",
        }:
            QMessageBox.warning(self, "Cannot Run", f"Unknown BioGeoBEARS model: {model_name}")
            return

        try:
            project_run_id = self._begin_project_biogeobears_run(config)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Start BioGeoBEARS", str(exc))
            return

        worker = BioGeoBEARSRunWorker(
            service=self.biogeobears_service,
            tree=self._copy_tree_for_worker(self.current_tree),
            matrix=range_matrix,
            run_name=project_run_id or None,
            config=config,
        )

        self._start_analysis_worker(
            worker_attr_name="biogeobears_worker",
            worker=worker,
            action=self.run_bgb_action,
            busy_text=f"Running BioGeoBEARS-{display_model}",
            on_success=self._on_biogeobears_finished,
            on_failed=self._on_biogeobears_failed,
            on_finished=self._on_biogeobears_worker_finished,
        )

    def _on_biogeobears_finished(self, result):
        try:
            self._apply_biogeobears_result(result)
        except Exception as exc:
            self._fail_pending_project_biogeobears_run(str(exc))
            self.progress_panel.set_error("BioGeoBEARS result registration failed")
            QMessageBox.critical(self, "BioGeoBEARS Result Registration Failed", str(exc))

    def _on_biogeobears_failed(self, message):
        self._fail_pending_project_biogeobears_run(message)
        self.progress_panel.set_error("BioGeoBEARS failed")
        QMessageBox.critical(self, "BioGeoBEARS Run Failed", message)

    def _on_biogeobears_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="biogeobears_worker",
            action=self.run_bgb_action,
        )

    def generate_biogeobears_bsm_events(self):
        if self.biogeobears_bsm_worker is not None or (
            self.current_project is not None and self._project_reconstruction_running()
        ):
            QMessageBox.warning(self, "Analysis Running", "An analysis is already running.")
            return
        source_config = self.current_biogeobears_config
        range_matrix = None
        if self.current_project is not None:
            context = self._active_project_reconstruction_context()
            if context is None or context.get("project_method") != "BioGeoBEARS":
                QMessageBox.information(
                    self,
                    "BioGeoBEARS BSM Events",
                    "Select a single-tree BioGeoBEARS result in Project Explorer first.",
                )
                return
            try:
                context = self._active_project_reconstruction_context(load_if_needed=True)
                source_item = self.current_project.object_by_id(context["project_object_id"])
                source_run = self.current_project.run_by_id(source_item.generated_by_run_id)
                range_matrix = self._range_matrix_view_for_input_profile(
                    dict(source_run.requested_config.get("input_profile", {}) or {})
                )
                config_payload = self._project_biogeobears_config_payload(source_item)
                source_config = SBGBConfig.from_preset_json_text(
                    json.dumps({"config": config_payload}),
                    area_names=list(range_matrix.state_columns),
                    taxon_ranges=list(range_matrix.range_taxon_ranges),
                )
            except Exception as exc:
                QMessageBox.warning(self, "Cannot Prepare BSM", str(exc))
                return
        if source_config is not None and source_config.node_constraints:
            QMessageBox.information(self, "Stochastic Mapping Unavailable",
                                    "BioGeoBEARS BSM is not enabled for results with ancestral range constraints.")
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot run", "Please import a consensus tree first.")
            return

        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot run", "Please import a range matrix first.")
            return

        if source_config is None:
            QMessageBox.information(
                self,
                "BioGeoBEARS BSM Events",
                "Please run BioGeoBEARS once first. BSM events are generated from the current BioGeoBEARS model configuration.",
            )
            return

        try:
            self.biogeobears_service.runner.resolve_wrapper_script_path()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot run", str(exc))
            return

        dialog = BSMRunConfigDialog(source_config, self)
        if self.current_project is not None:
            inputs = [self.current_project.object_by_id(value) for value in source_run.input_object_ids]
            dialog.set_source_summary("Source result: %s\n%s" % (source_item.name, "\n".join(
                "%s: %s" % (item.object_type.replace("_", " ").title(), item.name)
                for item in inputs if item is not None)))
        if dialog.exec_() != QDialog.Accepted:
            return

        if self.current_project is None:
            range_matrix = self._current_range_matrix_view("Cannot run")
        if range_matrix is None:
            return

        bsm_config = deepcopy(source_config)
        values = dialog.values()
        bsm_nummaps = int(values["bsm_nummaps"])
        bsm_seed = int(values["bsm_seed"])
        bsm_maxtries = int(values["bsm_maxtries_per_branch"])

        effective_model_name = str(bsm_config.model_name)
        display_model = SBGB_MODEL_DISPLAY.get(effective_model_name, effective_model_name)
        if effective_model_name not in {
            "DEC",
            "DECJ",
            "DIVALIKE",
            "DIVALIKEJ",
            "BAYAREALIKE",
            "BAYAREALIKEJ",
        }:
            QMessageBox.warning(self, "Cannot run", "Unknown BioGeoBEARS model: %s" % effective_model_name)
            return

        if not self._run_range_preflight("BioGeoBEARS BSM Events", range_matrix, config=bsm_config):
            return

        try:
            project_run_id = self._begin_project_bsm_run(
                bsm_config,
                bsm_nummaps,
                bsm_seed,
                bsm_maxtries,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Cannot Start BSM", str(exc))
            return

        worker = BioGeoBEARSBSMEventWorker(
            service=self.biogeobears_service,
            tree=self._copy_tree_for_worker(self.current_tree),
            matrix=range_matrix,
            run_name=(
                project_run_id
                or "bgb_%s_bsm_events" % effective_model_name.lower()
            ),
            config=bsm_config,
            nummaps=bsm_nummaps,
            seed=bsm_seed,
            maxtries_per_branch=bsm_maxtries,
        )

        self._start_analysis_worker(
            worker_attr_name="biogeobears_bsm_worker",
            worker=worker,
            action=self.generate_bgb_bsm_action,
            busy_text="Generating BioGeoBEARS-%s BSM events" % display_model,
            on_success=self._on_biogeobears_bsm_finished,
            on_failed=self._on_biogeobears_bsm_failed,
            on_finished=self._on_biogeobears_bsm_worker_finished,
            on_progress=self._on_biogeobears_bsm_index_progress,
        )

    def _on_biogeobears_bsm_finished(self, result):
        self.current_bgb_bsm_event_result = result
        try:
            project_item = self._register_project_bsm_result(result)
        except Exception as exc:
            self._fail_pending_project_bsm_run(str(exc))
            self.progress_panel.set_error("BioGeoBEARS BSM result registration failed")
            QMessageBox.critical(self, "BSM Result Registration Failed", str(exc))
            return
        summary = dict(getattr(result, "summary", {}) or {})
        event_count = int(summary.get("normalized_event_count", len(getattr(result, "events", []) or [])) or 0)
        self.progress_panel.set_done("BioGeoBEARS BSM events generated")
        self.append_run_log("BioGeoBEARS BSM events generated: %d" % event_count)
        if self.current_project is None:
            self.append_run_log("Select the saved BSM result and choose Open Events to inspect events.")
        elif project_item is not None:
            self._set_status_message("BSM event set added to project. Double-click it to inspect events.")
        self._refresh_result_window_if_open()

    def _on_biogeobears_bsm_failed(self, message):
        self._fail_pending_project_bsm_run(message)
        self.progress_panel.set_error("BioGeoBEARS BSM failed")
        QMessageBox.critical(self, "BioGeoBEARS BSM failed", message)

    def _on_biogeobears_bsm_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="biogeobears_bsm_worker",
            action=self.generate_bgb_bsm_action,
        )

    def _on_biogeobears_bsm_index_progress(self, completed, total, message):
        self._update_bsm_load_progress(completed, total, message)

    def load_existing_biogeobears_bsm_result(self):
        if self.biogeobears_bsm_load_worker is not None or (
            self.current_project is not None and self._project_reconstruction_running()
        ):
            QMessageBox.warning(self, "Analysis Running", "An analysis is already running.")
            return
        default_path = str(self._default_bsm_result_open_path())
        source_path, _selected_filter = get_open_file_name(
            self,
            "Load Existing BioGeoBEARS BSM Result",
            default_path,
            "BioGeoBEARS BSM files (*.json *.csv *.Rdata *.rds);;All files (*)",
        )
        if not source_path:
            return

        destination_directory = None
        if self.current_project is not None:
            try:
                source_bsm_dir = self.biogeobears_service._resolve_existing_bsm_directory(
                    Path(source_path)
                )
                if source_bsm_dir is None:
                    raise FileNotFoundError(
                        "Could not find BSM event tables in the selected result."
                    )
                project_run_id = self._begin_project_bsm_import(source_path)
                try:
                    self.project_service.relative_path(
                        self.current_project,
                        source_bsm_dir,
                    )
                    source_is_managed = True
                except ValueError:
                    source_is_managed = False
                if not source_is_managed:
                    run = self.current_project.run_by_id(project_run_id)
                    destination_directory = str(
                        self.project_service.resolve_relative_path(
                            self.current_project,
                            run.run_directory,
                        )
                    )
            except Exception as exc:
                self._fail_pending_project_bsm_run(str(exc))
                QMessageBox.critical(self, "Cannot Import BSM", str(exc))
                return

        worker = BioGeoBEARSBSMLoadWorker(
            service=self.biogeobears_service,
            source_path=source_path,
            destination_directory=destination_directory,
        )
        self._start_analysis_worker(
            worker_attr_name="biogeobears_bsm_load_worker",
            worker=worker,
            action=self.load_existing_bgb_bsm_action,
            busy_text="Loading existing BioGeoBEARS BSM result",
            on_success=self._on_existing_biogeobears_bsm_loaded,
            on_failed=self._on_existing_biogeobears_bsm_load_failed,
            on_finished=self._on_existing_biogeobears_bsm_load_worker_finished,
            on_progress=self._on_existing_biogeobears_bsm_load_progress,
        )

    def _default_bsm_result_open_path(self):
        root = Path("runs") / "biogeobears"
        candidates = []
        if root.exists():
            for directory in root.rglob("*"):
                if not directory.is_dir():
                    continue
                if (
                    (directory / "bsm_ana_events.csv").exists()
                    or (directory / "RES_ana_events_tables.Rdata").exists()
                    or (directory / "bsm_summary.json").exists()
                ):
                    candidates.append(directory)
        if candidates:
            candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
            newest = candidates[0]
            for filename in (
                "bsm_summary.json",
                "bsm_ana_events.csv",
                "RES_ana_events_tables.Rdata",
                "RES_clado_events_tables.Rdata",
            ):
                path = newest / filename
                if path.exists():
                    return path
            return newest
        return root

    def _on_existing_biogeobears_bsm_loaded(self, result):
        self.current_bgb_bsm_event_result = result
        try:
            project_item = self._register_project_bsm_result(result)
        except Exception as exc:
            self._fail_pending_project_bsm_run(str(exc))
            self.progress_panel.set_error("BSM import registration failed")
            QMessageBox.critical(self, "BSM Import Registration Failed", str(exc))
            return
        preview_count = len(getattr(result, "events", []) or [])
        summary = dict(getattr(result, "summary", {}) or {})
        maps = summary.get("nummaps", "")
        total_rows = int(summary.get("ana_rows", 0) or 0) + int(summary.get("clado_rows", 0) or 0)
        index_status_code = str(summary.get("load_index_status", "") or "unknown")
        index_status = {
            "hit": "reused cached index",
            "rebuilt": "built index from source tables",
            "rebuilt_not_saved": "built index but could not save it",
        }.get(index_status_code, index_status_code)
        elapsed = float(summary.get("load_elapsed_seconds", 0.0) or 0.0)
        self.progress_panel.set_done("Existing BioGeoBEARS BSM result loaded")
        self.append_run_log(
            "Existing BioGeoBEARS BSM result loaded: preview_events=%d, raw_event_rows=%d, maps=%s, index=%s, load_seconds=%.3f"
            % (preview_count, total_rows, maps or "unknown", index_status, elapsed)
        )
        self.append_run_log("Select the saved BSM result and choose Open Events or Open Network.")
        self._refresh_result_window_if_open()
        if self.current_project is None:
            QMessageBox.information(
                self,
                "BioGeoBEARS BSM loaded",
                "Loaded existing BSM result.\n"
                "Stochastic maps: %s\n"
                "Raw event rows: %d\n"
                "Event table preview rows: %d\n"
                "Event index: %s\n"
                "Load time: %.3f seconds"
                % (maps or "unknown", total_rows, preview_count, index_status, elapsed),
            )
        elif project_item is not None:
            self._set_status_message(
                "Existing BSM result imported into the project. Double-click it to inspect events."
            )

    def _on_existing_biogeobears_bsm_load_progress(self, completed, total, message):
        self._update_bsm_load_progress(completed, total, message)

    def _update_bsm_load_progress(self, completed, total, message):
        total = int(total or 0)
        completed = int(completed or 0)
        text = str(message or "Loading BioGeoBEARS BSM result")
        if total > 0:
            percent = int(100.0 * max(0, min(completed, total)) / total)
            self.progress_panel.set_progress(percent, text)
        else:
            self.progress_panel.set_busy_indeterminate(text, keep_cancel=True)
        self._set_status_message(text)

    def _on_existing_biogeobears_bsm_load_failed(self, message):
        self._fail_pending_project_bsm_run(message)
        self.progress_panel.set_error("Load existing BioGeoBEARS BSM failed")
        QMessageBox.critical(self, "Load existing BioGeoBEARS BSM failed", message)

    def _on_existing_biogeobears_bsm_load_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="biogeobears_bsm_load_worker",
            action=self.load_existing_bgb_bsm_action,
        )

    def run_biogeobears_model_test(self, *, prepared_config=None):
        if self._analysis_input_change_blocked():
            return
        if self.current_tree is None:
            QMessageBox.warning(self, "Cannot Run", "Import a consensus tree first.")
            return

        if self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Import a range matrix first.")
            return

        config = prepared_config if prepared_config is not None else self._open_biogeobears_model_test_config_dialog()
        if config is None:
            return
        self.current_biogeobears_model_test_config = config
        range_matrix = self._current_range_matrix_view("Cannot run")
        if range_matrix is None:
            return
        if not self._run_range_preflight("BioGeoBEARS Model Test", range_matrix, config=config):
            return

        try:
            project_run_id = self._begin_project_range_run(
                "BioGeoBEARS Model Test", config.to_preset_dict(), "_pending_model_comparison_project_run_id",
            )
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Start Model Comparison", str(exc))
            return
        worker = BioGeoBEARSModelTestWorker(
            service=self.biogeobears_model_test_service,
            tree=self._copy_tree_for_worker(self.current_tree),
            matrix=deepcopy(range_matrix),
            run_name_prefix="bgb_model_test_debug",
            config=deepcopy(config),
            run_directory_name=project_run_id or None,
        )

        self._start_analysis_worker(
            worker_attr_name="biogeobears_model_test_worker",
            worker=worker,
            action=self.run_bgb_model_test_action,
            busy_text="Running BioGeoBEARS model comparison",
            on_success=self._on_biogeobears_model_test_finished,
            on_failed=self._on_biogeobears_model_test_failed,
            on_finished=self._on_biogeobears_model_test_worker_finished,
            on_progress=self._on_biogeobears_model_test_progress,
        )

    def run_sbiogeo_rs(self, *, prepared_config=None):
        if self._analysis_input_change_blocked():
            return
        if prepared_config is None:
            self.new_project_analysis("S-biogeo-rs")
            return
        entries = list(self.current_prepared_tree_entries or [])
        if self.current_project is None or self.current_tree is None or not entries:
            QMessageBox.warning(self, "Cannot Run", "Select a reference tree, range matrix and tree set first.")
            return
        matrix = self._current_range_matrix_view("Cannot run")
        if matrix is None:
            return
        config = prepared_config
        self.current_sbiogeo_rs_config = config
        try:
            config.validate()
            run_id = self._begin_project_series_run(
                "S-biogeo-rs", config.to_preset_dict(), "_pending_sbiogeo_rs_run_id")
            run = self.current_project.run_by_id(run_id)
            directory = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
            self.sbiogeo_rs_service.reset_cancel()
            worker = SBiogeoRSRunWorker(
                self.sbiogeo_rs_service, reference_tree=self._copy_tree_for_worker(self.current_tree),
                matrix=deepcopy(matrix), tree_entries=entries, config=deepcopy(config),
                run_directory=str(directory))
            self._start_analysis_worker(
                worker_attr_name="sbiogeo_rs_worker", worker=worker, action=self.run_sbiogeo_rs_action,
                busy_text="Running S-biogeo-rs " + config.selected_model,
                on_success=self._on_sbiogeo_rs_finished, on_failed=self._on_sbiogeo_rs_failed,
                on_finished=self._on_sbiogeo_rs_worker_finished,
                on_progress=lambda done, total, message: self._on_series_progress(
                    "S-biogeo-rs", done, total, message))
        except Exception as exc:
            self._on_sbiogeo_rs_failed(str(exc))

    def _cancel_sbiogeo_rs(self):
        if self.sbiogeo_rs_worker is not None:
            self.sbiogeo_rs_worker.cancel()
            self.progress_panel.set_busy_indeterminate("Stopping S-biogeo-rs...")

    def _on_sbiogeo_rs_finished(self, result):
        if self.sbiogeo_rs_service.cancel_requested:
            self._on_sbiogeo_rs_cancelled("Cancelled before the aggregate was saved.")
            return
        try:
            item = self._register_project_series_result(
                result, method="S-biogeo-rs", pending_attr="_pending_sbiogeo_rs_run_id",
                snapshot_name="sbiogeo_rs_result.json",
                engine_paths=result.engine_paths)
            if item is None:
                raise ValueError("The S-biogeo-rs analysis run is missing.")
            text = "S-biogeo-rs: %s/%s eligible trees; %s failed" % (
                result.effective_tree_count, result.input_tree_count, result.failed_tree_count)
            self.progress_panel.set_done(text)
            self.append_run_log(text)
            self._biogeo_rs_posterior_open_id = item.object_id
        except Exception as exc:
            self._on_sbiogeo_rs_failed(str(exc))

    def _on_sbiogeo_rs_failed(self, message):
        self._fail_pending_project_series_run(
            "_pending_sbiogeo_rs_run_id", message,
            {"biogeo_cli": str(self.sbiogeo_rs_service.cli.executable)})
        self.progress_panel.set_error("S-biogeo-rs failed")
        QMessageBox.critical(self, "S-biogeo-rs Failed", message)

    def _on_sbiogeo_rs_cancelled(self, message):
        run_id = self._pending_sbiogeo_rs_run_id
        if self.current_project is not None and run_id:
            run = self.current_project.run_by_id(run_id)
            if run is not None and run.status == "running":
                directory = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
                configs, logs = self._project_series_run_artifacts(directory)
                self.project_service.cancel_analysis_run(
                    self.current_project, run_id, message,
                    generated_config_path=configs[0] if configs else "", log_paths=logs,
                    engine={"biogeo_cli": {"path": str(self.sbiogeo_rs_service.cli.executable)}})
        self._pending_sbiogeo_rs_run_id = ""
        self.progress_panel.set_idle("S-biogeo-rs cancelled")

    def _on_sbiogeo_rs_worker_finished(self):
        self.progress_panel.clear_cancel_handler()
        self._finish_analysis_worker(worker_attr_name="sbiogeo_rs_worker", action=self.run_sbiogeo_rs_action)
        object_id = self._biogeo_rs_posterior_open_id
        self._biogeo_rs_posterior_open_id = ""
        if object_id:
            self._activate_project_object(object_id)

    def run_biogeo_rs_single(self, *, prepared_config=None):
        if self._analysis_input_change_blocked():
            return
        if self.current_project is None or self.current_tree is None or self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Select a project tree and range matrix first.")
            return
        if prepared_config is None:
            self.new_project_analysis("biogeo-rs")
            return
        matrix = self._current_range_matrix_view("Cannot run")
        if matrix is None:
            return
        config = prepared_config
        self.current_biogeo_rs_single_config = config
        try:
            run_id = self._begin_project_range_run(
                "biogeo-rs", config.to_preset_dict(), "_pending_biogeo_rs_single_run_id")
            run = self.current_project.run_by_id(run_id)
            source = self.current_project.object_by_id(run.input_object_ids[0])
            tree_path = self.project_service.verify_object_path(self.current_project, source)
            run_path = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Start biogeo-rs", str(exc))
            return
        self.biogeo_rs_single_service.cli.reset_cancel()
        worker = BiogeoRSPosteriorWorker(
            self.biogeo_rs_single_service,
            tree=self._copy_tree_for_worker(self.current_tree), matrix=deepcopy(matrix),
            source_tree_path=str(tree_path), config=deepcopy(config), run_directory=str(run_path))
        self._start_analysis_worker(
            worker_attr_name="biogeo_rs_single_worker", worker=worker,
            action=self.run_biogeo_rs_single_action,
            busy_text="Running biogeo-rs %s" % config.selected_model,
            on_success=self._on_biogeo_rs_single_finished,
            on_failed=self._on_biogeo_rs_single_failed,
            on_finished=self._on_biogeo_rs_single_worker_finished)

    def _on_biogeo_rs_single_finished(self, result):
        if self.biogeo_rs_single_service.cli.cancel_requested:
            self._on_biogeo_rs_single_cancelled("Cancelled before the result was saved.")
            return
        run_id = self._pending_biogeo_rs_single_run_id
        try:
            run = self.current_project.run_by_id(run_id)
            directory = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
            snapshot = directory / "result.json"
            self.biogeographic_result_snapshot_service.write(result, snapshot, self.current_project.root_path)
            item = self.project_service.register_result_object(
                self.current_project, run_id, object_type="reconstruction_result",
                name="biogeo-rs %s result" % result.model_name, result_path=snapshot,
                metadata={"method": "biogeo-rs", "model_name": result.model_name,
                          "source_model": run.requested_config["selected_model"],
                          "area_names": result.area_order, "node_count": len(result.node_results),
                          "snapshot_format": self.biogeographic_result_snapshot_service.FORMAT})
            self.project_service.complete_analysis_run(
                self.current_project, run_id, effective_parameters=result.effective_parameters,
                generated_config_path=result.generated_config_path, log_paths=result.log_paths,
                engine={"biogeo_cli": {"path": str(self.biogeo_rs_single_service.cli.executable),
                                        "version": result.effective_parameters["engine_version"],
                                        "sha256": result.effective_parameters["exe_sha256"]}})
            self._pending_biogeo_rs_single_run_id = ""
            self.progress_panel.set_done("biogeo-rs %s completed" % result.model_name)
            self._biogeo_rs_posterior_open_id = item.object_id
        except Exception as exc:
            self._on_biogeo_rs_single_failed(str(exc))

    def _on_biogeo_rs_single_failed(self, message):
        run_id = self._pending_biogeo_rs_single_run_id
        if self.current_project is not None and run_id:
            run = self.current_project.run_by_id(run_id)
            if run is not None and run.status == "running":
                directory = self.project_service.resolve_relative_path(
                    self.current_project, run.run_directory) / "biogeo-rs-single"
                self.project_service.fail_analysis_run(
                    self.current_project, run_id, message,
                    generated_config_path=str(directory / "analysis.tsv")
                    if (directory / "analysis.tsv").is_file() else "",
                    log_paths=[str(path) for path in directory.glob("*.log")])
            self._pending_biogeo_rs_single_run_id = ""
        self.progress_panel.set_error("biogeo-rs single-model analysis failed")
        QMessageBox.critical(self, "biogeo-rs Single Model Failed", message)

    def _on_biogeo_rs_single_cancelled(self, message):
        run_id = self._pending_biogeo_rs_single_run_id
        if self.current_project is not None and run_id:
            run = self.current_project.run_by_id(run_id)
            if run is not None and run.status == "running":
                self.project_service.cancel_analysis_run(self.current_project, run_id, message)
            self._pending_biogeo_rs_single_run_id = ""
        self.progress_panel.set_idle("biogeo-rs cancelled")

    def _on_biogeo_rs_single_worker_finished(self):
        self.progress_panel.clear_cancel_handler()
        self._finish_analysis_worker(
            worker_attr_name="biogeo_rs_single_worker", action=self.run_biogeo_rs_single_action)
        object_id = self._biogeo_rs_posterior_open_id
        self._biogeo_rs_posterior_open_id = ""
        if object_id:
            self._activate_project_object(object_id)

    def run_biogeo_rs_model_test(self, *, prepared_config=None):
        if self._analysis_input_change_blocked():
            return
        if self.current_project is None or self.current_tree is None or self.current_matrix is None:
            QMessageBox.warning(self, "Cannot Run", "Select a project tree and range matrix first.")
            return
        config = prepared_config
        if config is None:
            self.new_project_analysis("biogeo-rs Model Test")
            return
        matrix = self._current_range_matrix_view("Cannot run")
        if matrix is None:
            return
        self.current_biogeo_rs_model_config = config
        try:
            run_id = self._begin_project_range_run(
                "biogeo-rs Model Test", config.to_preset_dict(),
                "_pending_model_comparison_project_run_id")
            run = self.current_project.run_by_id(run_id)
            source = self.current_project.object_by_id(run.input_object_ids[0])
            source_path = self.project_service.verify_object_path(self.current_project, source)
            run_path = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Start biogeo-rs", str(exc))
            return
        self.biogeo_rs_service.cli.reset_cancel()
        worker = BiogeoRSModelWorker(
            service=self.biogeo_rs_service, tree=self._copy_tree_for_worker(self.current_tree),
            matrix=deepcopy(matrix), source_tree_path=str(source_path), config=deepcopy(config),
            run_directory=str(run_path))
        self._start_analysis_worker(
            worker_attr_name="biogeo_rs_model_worker", worker=worker,
            action=self.run_biogeo_rs_model_action,
            busy_text="Running biogeo-rs six-model comparison",
            on_success=self._on_biogeobears_model_test_finished,
            on_failed=self._on_biogeo_rs_model_failed,
            on_finished=self._on_biogeo_rs_model_worker_finished,
            on_progress=self._on_biogeo_rs_model_progress)

    def _cancel_biogeo_rs_model(self):
        worker = self.biogeo_rs_model_worker
        if worker is not None:
            worker.cancel()
            self.progress_panel.set_busy_indeterminate("Stopping biogeo-rs...")

    def _on_biogeo_rs_model_cancelled(self, message):
        run_id = self._pending_model_comparison_project_run_id
        if self.current_project is not None and run_id:
            run = self.current_project.run_by_id(run_id)
            run_dir = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
            rust = run_dir / "biogeo-rs"
            self.project_service.cancel_analysis_run(
                self.current_project, run_id, message,
                generated_config_path=str(rust / "workflow.tsv") if (rust / "workflow.tsv").is_file() else "",
                log_paths=[str(path) for path in rust.glob("*.log")],
                engine={"biogeo_cli": {"path": str(self.biogeo_rs_service.cli.executable)}})
            self._pending_model_comparison_project_run_id = ""
        self.progress_panel.set_idle("biogeo-rs cancelled")
        self.append_run_log(message)

    def _on_biogeo_rs_model_failed(self, message):
        self._fail_pending_project_model_comparison(message)
        self.progress_panel.set_error("biogeo-rs model comparison failed")
        QMessageBox.critical(self, "biogeo-rs Model Comparison Failed", message)

    def _on_biogeo_rs_model_progress(self, completed, total, message):
        if not total:
            text = "biogeo-rs: %s" % message
            self.progress_panel.set_busy_indeterminate(text, keep_cancel=True)
            self._set_status_message(text)
            return
        total = max(1, int(total or 1))
        completed = max(0, int(completed or 0))
        text = "biogeo-rs: %s/%s models finished | %s" % (completed, total, message)
        self.progress_panel.set_progress(int(100.0 * completed / total), text)
        self._set_status_message(text)

    def _on_biogeo_rs_model_worker_finished(self):
        self.progress_panel.clear_cancel_handler()
        self._finish_analysis_worker(
            worker_attr_name="biogeo_rs_model_worker", action=self.run_biogeo_rs_model_action)
        self._refresh_project_explorer()

    def _open_or_generate_biogeo_rs_tree(self, comparison_id, model_name):
        if self.current_project is None or self._analysis_input_change_blocked():
            return
        for candidate in self.current_project.objects:
            metadata = dict(candidate.metadata or {})
            if (candidate.object_type == "reconstruction_result" and
                    metadata.get("method") == "biogeo-rs" and
                    metadata.get("source_comparison_object_id") == comparison_id and
                    metadata.get("source_model") == model_name):
                self._activate_project_object(candidate.object_id)
                return
        item = self.current_project.object_by_id(comparison_id)
        if item is None or item.object_type != "model_comparison":
            QMessageBox.warning(self, "Cannot Generate Tree", "Select a saved biogeo-rs comparison.")
            return
        comparison = self.model_comparison_snapshot_service.read(
            self.project_service.verify_object_path(self.current_project, item),
            self.current_project.root_path)
        selected = next((row for row in comparison.rows if row.model_name == model_name), None)
        if (comparison.backend != "biogeo-rs" or selected is None or
                not selected.success or not selected.converged or not selected.artifact_path):
            QMessageBox.warning(self, "Cannot Generate Tree", "Select a converged biogeo-rs fitted model.")
            return
        source_run = self.current_project.run_by_id(item.generated_by_run_id)
        if source_run is None:
            QMessageBox.warning(self, "Cannot Generate Tree", "The source comparison run is missing.")
            return
        try:
            run = self.project_service.begin_analysis_run(
                self.current_project, "biogeo-rs Single Model Tree",
                [comparison_id] + list(source_run.input_object_ids),
                requested_config={"backend": "biogeo-rs", "source_model": model_name,
                                  "source_comparison_object_id": comparison_id,
                                  "evaluation": "fixed_saved_parameters",
                                  "ancestral_probabilities": True, "split_probabilities": True})
            self._pending_biogeo_rs_posterior_run_id = run.run_id
            self.biogeo_rs_posterior_service.cli.reset_cancel()
            worker = BiogeoRSPosteriorWorker(
                self.biogeo_rs_posterior_service,
                comparison_directory=str(self.project_service.resolve_relative_path(
                    self.current_project, source_run.run_directory)),
                fitted_result=selected.artifact_path, model_name=model_name,
                run_directory=str(self.project_service.resolve_relative_path(
                    self.current_project, run.run_directory)))
            self._start_analysis_worker(
                worker_attr_name="biogeo_rs_posterior_worker", worker=worker,
                action=self.run_biogeo_rs_model_action,
                busy_text="Evaluating saved biogeo-rs model posteriors",
                on_success=self._on_biogeo_rs_posterior_finished,
                on_failed=self._on_biogeo_rs_posterior_failed,
                on_finished=self._on_biogeo_rs_posterior_worker_finished)
        except Exception as exc:
            if self._pending_biogeo_rs_posterior_run_id:
                self._on_biogeo_rs_posterior_failed(str(exc))
            else:
                QMessageBox.critical(self, "Cannot Generate Tree", str(exc))

    def _on_biogeo_rs_posterior_finished(self, result):
        if self.biogeo_rs_posterior_service.cli.cancel_requested:
            self._on_biogeo_rs_posterior_cancelled("Cancelled before the result tree was saved.")
            return
        run_id = self._pending_biogeo_rs_posterior_run_id
        try:
            run = self.current_project.run_by_id(run_id)
            directory = self.project_service.resolve_relative_path(self.current_project, run.run_directory)
            snapshot = directory / "result.json"
            self.biogeographic_result_snapshot_service.write(
                result, snapshot, self.current_project.root_path)
            metadata = {"method": "biogeo-rs", "model_name": result.model_name,
                        "source_model": run.requested_config["source_model"],
                        "source_comparison_object_id": run.requested_config["source_comparison_object_id"],
                        "area_names": result.area_order,
                        "node_count": len(result.node_results),
                        "snapshot_format": self.biogeographic_result_snapshot_service.FORMAT}
            item = self.project_service.register_result_object(
                self.current_project, run_id, object_type="reconstruction_result",
                name="%s result tree" % result.model_name,
                result_path=snapshot, metadata=metadata)
            self.project_service.complete_analysis_run(
                self.current_project, run_id,
                effective_parameters=result.effective_parameters,
                generated_config_path=result.generated_config_path,
                log_paths=result.log_paths,
                engine={"biogeo_cli": {"path": self.biogeo_rs_posterior_service.cli.executable.as_posix(),
                                        "version": result.effective_parameters["engine_version"],
                                        "sha256": result.effective_parameters["exe_sha256"]}})
            self._pending_biogeo_rs_posterior_run_id = ""
            self.progress_panel.set_done("Single-model result tree completed")
            self._biogeo_rs_posterior_open_id = item.object_id
        except Exception as exc:
            self._on_biogeo_rs_posterior_failed(str(exc))

    def _on_biogeo_rs_posterior_failed(self, message):
        run_id = self._pending_biogeo_rs_posterior_run_id
        if self.current_project is not None and run_id:
            run = self.current_project.run_by_id(run_id)
            if run is not None and run.status == "running":
                directory = self.project_service.resolve_relative_path(
                    self.current_project, run.run_directory) / "biogeo-rs-posterior"
                self.project_service.fail_analysis_run(
                    self.current_project, run_id, message,
                    generated_config_path=str(directory / "analysis.tsv")
                    if (directory / "analysis.tsv").is_file() else "",
                    log_paths=[str(path) for path in directory.glob("*.log")])
            self._pending_biogeo_rs_posterior_run_id = ""
        self.progress_panel.set_error("Single-model result tree failed")
        QMessageBox.critical(self, "biogeo-rs Result Tree Failed", message)

    def _on_biogeo_rs_posterior_cancelled(self, message):
        run_id = self._pending_biogeo_rs_posterior_run_id
        if self.current_project is not None and run_id:
            run = self.current_project.run_by_id(run_id)
            if run is not None and run.status == "running":
                self.project_service.cancel_analysis_run(self.current_project, run_id, message)
            self._pending_biogeo_rs_posterior_run_id = ""
        self.progress_panel.set_idle("Single-model result tree cancelled")

    def _on_biogeo_rs_posterior_worker_finished(self):
        self.progress_panel.clear_cancel_handler()
        self._finish_analysis_worker(
            worker_attr_name="biogeo_rs_posterior_worker", action=self.run_biogeo_rs_model_action)
        object_id = self._biogeo_rs_posterior_open_id
        self._biogeo_rs_posterior_open_id = ""
        if object_id:
            self._activate_project_object(object_id)

    def _start_biogeo_rs_bsm(self, comparison_id, model_name=None, *, posterior_id=None):
        from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QSpinBox, QVBoxLayout

        if self._analysis_input_change_blocked() or self.current_project is None:
            return
        item = self.current_project.object_by_id(comparison_id)
        if item is None or item.object_type not in ("model_comparison", "reconstruction_result"):
            QMessageBox.warning(self, "Cannot Run", "Select a saved biogeo-rs fit or comparison.")
            return
        if item.object_type == "model_comparison":
            snapshot = self.project_service.verify_object_path(self.current_project, item)
            comparison = self.model_comparison_snapshot_service.read(snapshot, self.current_project.root_path)
            if comparison.backend != "biogeo-rs":
                QMessageBox.warning(self, "Cannot Run", "This comparison did not use biogeo-rs.")
                return
            selected = next((row for row in comparison.rows if row.model_name == model_name), None)
            if selected is None or not selected.success or not selected.converged or not selected.artifact_path:
                QMessageBox.warning(self, "Cannot Run", "Select an eligible, converged fitted model.")
                return
            fitted_result = selected.artifact_path
        else:
            if dict(item.metadata or {}).get("method") != "biogeo-rs":
                QMessageBox.warning(self, "Cannot Run", "Select a biogeo-rs reconstruction result.")
                return
            snapshot = self.project_service.verify_object_path(self.current_project, item)
            source_result = self.biogeographic_result_snapshot_service.read(
                snapshot, reference_tree=self.current_tree, project_root=self.current_project.root_path)
            fitted_result = str(source_result.model_statistics.get("artifact_path", ""))
            model_name = str(dict(item.metadata or {}).get("source_model") or source_result.model_name)
        try:
            self.biogeo_rs_bsm_service.select_cli(fitted_result)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Run", str(exc))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Biogeographic Stochastic Histories")
        dialog.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        samples = QSpinBox(dialog)
        samples.setRange(1, 1000000)
        samples.setValue(100)
        seed = QSpinBox(dialog)
        seed.setRange(0, 2147483647)
        seed.setValue(1)
        threads = QSpinBox(dialog)
        threads.setRange(0, 256)
        threads.setValue(0)
        form.addRow("Histories", samples)
        form.addRow("Seed", seed)
        form.addRow("Threads (0 = auto)", threads)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, dialog)
        buttons.button(QDialogButtonBox.Ok).setText("Run")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec_() != QDialog.Accepted:
            return
        options = {
            "fitted_result": fitted_result,
            "samples": samples.value(), "seed": seed.value(),
            "threads": "auto" if threads.value() == 0 else str(threads.value()),
        }
        run = self.project_service.begin_analysis_run(
            self.current_project, "biogeo-rs Stochastic Histories", [item.object_id] + ([posterior_id] if posterior_id else []),
            requested_config={"backend": "biogeo-rs", "source_model": model_name,
                              "source_posterior_object_id": posterior_id,
                              "source_object_id": item.object_id,
                              "samples": options["samples"], "seed": options["seed"],
                              "threads": options["threads"], "output_level": "compact"})
        self._pending_biogeo_rs_bsm_run_id = run.run_id
        self.biogeo_rs_bsm_service.cli.reset_cancel()
        options["run_directory"] = str(self.project_service.resolve_relative_path(
            self.current_project, run.run_directory))
        worker = BiogeoRSBSMWorker(self.biogeo_rs_bsm_service, **options)
        self._start_analysis_worker(
            worker_attr_name="biogeo_rs_bsm_worker", worker=worker,
            action=self.run_biogeo_rs_model_action,
            busy_text="Sampling biogeographic stochastic histories",
            on_success=self._on_biogeo_rs_bsm_finished,
            on_failed=self._on_biogeo_rs_bsm_failed,
            on_finished=self._on_biogeo_rs_bsm_worker_finished)

    def _on_biogeo_rs_bsm_finished(self, result):
        if self.biogeo_rs_bsm_service.cli.cancel_requested:
            self._on_biogeo_rs_bsm_cancelled("Cancelled before the BSM result was registered.")
            return
        run_id = self._pending_biogeo_rs_bsm_run_id
        try:
            run = self.current_project.run_by_id(run_id)
            source_id = run.input_object_ids[0]
            item = self.project_service.register_result_object(
                self.current_project, run_id, object_type="biogeo_rs_bsm",
                name="Stochastic histories | %s" % run.requested_config["source_model"],
                result_path=result["metadata_path"],
                metadata={"backend": "biogeo-rs",
                          "source_object_id": source_id,
                          "source_posterior_object_id": run.requested_config.get("source_posterior_object_id"),
                          "source_model": run.requested_config["source_model"],
                          "completed_samples": result["completed_samples"],
                          "result_format": result["result_format"],
                          "completed_anagenetic_events": result["completed_anagenetic_events"]})
            self.project_service.complete_analysis_run(
                self.current_project, run_id,
                effective_parameters={"backend": "biogeo-rs", "source_model": run.requested_config["source_model"],
                                      "samples": result["completed_samples"], "seed": run.requested_config["seed"],
                                      "threads": run.requested_config["threads"], "output_level": "compact",
                                      "engine_version": result["engine_version"],
                                      "exe_sha256": result["exe_sha256"]},
                generated_config_path=result["request_path"], log_paths=result["log_paths"],
                engine={"biogeo_cli": {"path": str(self.biogeo_rs_bsm_service.cli.executable),
                                        "version": result["engine_version"],
                                        "sha256": result["exe_sha256"]}})
            self._pending_biogeo_rs_bsm_run_id = ""
            self.progress_panel.set_done("Stochastic histories completed")
            self._refresh_project_explorer(select_object_id=item.object_id)
        except Exception as exc:
            self._on_biogeo_rs_bsm_failed(str(exc))

    def _on_biogeo_rs_bsm_failed(self, message):
        run_id = self._pending_biogeo_rs_bsm_run_id
        if self.current_project is not None and run_id:
            run = self.current_project.run_by_id(run_id)
            directory = self.project_service.resolve_relative_path(
                self.current_project, run.run_directory) / "biogeo-rs-bsm"
            self.project_service.fail_analysis_run(
                self.current_project, run_id, message,
                generated_config_path=str(directory / "request.json")
                if (directory / "request.json").is_file() else "",
                log_paths=[str(path) for path in directory.glob("*.log")])
            self._pending_biogeo_rs_bsm_run_id = ""
        self.progress_panel.set_error("Stochastic histories failed")
        QMessageBox.critical(self, "biogeo-rs Stochastic Histories Failed", message)

    def _on_biogeo_rs_bsm_cancelled(self, message):
        run_id = self._pending_biogeo_rs_bsm_run_id
        if self.current_project is not None and run_id:
            run = self.current_project.run_by_id(run_id)
            directory = self.project_service.resolve_relative_path(
                self.current_project, run.run_directory) / "biogeo-rs-bsm"
            self.project_service.cancel_analysis_run(
                self.current_project, run_id, message,
                generated_config_path=str(directory / "request.json")
                if (directory / "request.json").is_file() else "",
                log_paths=[str(path) for path in directory.glob("*.log")])
            self._pending_biogeo_rs_bsm_run_id = ""
        self.progress_panel.set_idle("Stochastic histories cancelled")

    def _on_biogeo_rs_bsm_worker_finished(self):
        self.progress_panel.clear_cancel_handler()
        self._finish_analysis_worker(
            worker_attr_name="biogeo_rs_bsm_worker", action=self.run_biogeo_rs_model_action)

    def _biogeo_rs_sources_options(self, item):
        if item.object_type == "biogeo_rs_sources":
            run = self.current_project.run_by_id(item.generated_by_run_id)
            request_path = self.project_service.resolve_relative_path(
                self.current_project, run.run_directory) / "biogeo-rs-sources" / "request.json"
            request = json.loads(request_path.read_text(encoding="utf-8"))
            if request.get("format") not in ("rasp5_biogeo_rs_sources_request_v1",
                                             "rasp5_biogeo_rs_sources_request_v2"):
                raise ValueError("Unknown source attribution request format.")
            source_item = self.current_project.object_by_id(item.metadata.get("source_bsm_object_id"))
            if source_item is None or source_item.object_type != "biogeo_rs_bsm":
                raise ValueError("The source stochastic histories are missing.")
            original = self._biogeo_rs_sources_options(source_item)
            if (request["source_fit"] != original["fitted_result"] or
                    request["source_bsm"] != original["bsm_result"]):
                raise ValueError("Source attribution inputs disagree with the saved histories.")
            path = self.project_service.verify_object_path(self.current_project, item)
            original["source_result"] = str(path.parent)
            original["allocation_mode"] = request.get("allocation_mode", "sample")
            return original
        if item.object_type != "biogeo_rs_bsm":
            raise ValueError("Select saved biogeo-rs stochastic histories.")
        run = self.current_project.run_by_id(item.generated_by_run_id)
        request_path = self.project_service.resolve_relative_path(
            self.current_project, run.run_directory) / "biogeo-rs-bsm" / "request.json"
        request = json.loads(request_path.read_text(encoding="utf-8"))
        if request.get("format") != "rasp5_biogeo_rs_bsm_request_v1":
            raise ValueError("Unknown stochastic-history request format.")
        bsm = self.project_service.verify_object_path(self.current_project, item).parent
        return {"fitted_result": request["source_fit"],
                "bsm_result": bsm.relative_to(Path(self.current_project.root_path)).as_posix(),
                "project_root": self.current_project.root_path}

    def _start_biogeo_rs_sources(self, item):
        from PyQt5.QtWidgets import (
            QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QSpinBox, QVBoxLayout,
        )
        if self._analysis_input_change_blocked() or self.current_project is None:
            return
        try:
            options = self._biogeo_rs_sources_options(item)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot Assign Sources", str(exc))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("BSM Source Allocation")
        dialog.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        layout = QVBoxLayout(dialog)
        parent_run = self.current_project.run_by_id(item.generated_by_run_id)
        bsm_seed = parent_run.effective_parameters.get("seed", parent_run.requested_config.get("seed"))
        note = QLabel("%s  |  BSM seed: %s" % (item.name, bsm_seed if bsm_seed is not None else "not recorded"), dialog)
        note.setTextFormat(Qt.PlainText)
        note.setWordWrap(True)
        layout.addWidget(note)
        form = QFormLayout()
        mode = QComboBox(dialog)
        mode.addItem("Sample one source per event", "sample")
        mode.addItem("Conditional route probabilities", "probabilities")
        mode.setToolTip("Probabilities retains all positive source-target routes, including multi-area founder events; no source seed is used.")
        seed = QLineEdit("29", dialog)
        seed.setToolTip("Used only when sampling one source per event.")
        threads = QSpinBox(dialog)
        threads.setRange(0, 4096)
        threads.setSpecialValueText("Auto")
        form.addRow("Allocation", mode)
        form.addRow("Source seed", seed)
        form.addRow("Threads", threads)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel, dialog)
        def update_mode():
            probability = mode.currentData() == "probabilities"
            seed.setEnabled(not probability)
            buttons.button(QDialogButtonBox.Ok).setText(
                "Calculate Route Probabilities" if probability else "Assign Sources")
        mode.currentIndexChanged.connect(update_mode)
        update_mode()
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec_() != QDialog.Accepted:
            return
        try:
            allocation_mode = mode.currentData()
            source_seed = None
            if allocation_mode == "sample":
                value = seed.text().strip()
                if not value.isdecimal() or not 0 <= int(value) < 2 ** 64:
                    raise ValueError("Source seed must be an unsigned 64-bit integer.")
                source_seed = int(value)
            options.update(seed=source_seed, allocation_mode=allocation_mode,
                           threads="auto" if threads.value() == 0 else str(threads.value()))
            run = self.project_service.begin_analysis_run(
                self.current_project, "biogeo-rs Source Attribution", [item.object_id],
                requested_config={"source_bsm_object_id": item.object_id, "bsm_seed": bsm_seed,
                                  "source_seed": source_seed, "allocation_mode": allocation_mode,
                                  "threads": options["threads"],
                                  "backend": "biogeo-rs"})
            self._pending_biogeo_rs_sources_run_id = run.run_id
            options["run_directory"] = str(self.project_service.resolve_relative_path(
                self.current_project, run.run_directory))
            self._launch_biogeo_rs_sources(options)
        except Exception as exc:
            self._on_biogeo_rs_sources_failed(str(exc))

    def _inspect_project_biogeo_rs_sources(self, item, target, **view_options):
        if self._analysis_input_change_blocked() or self.current_project is None:
            return
        try:
            options = self._biogeo_rs_sources_options(item)
            self._biogeo_rs_source_open_request = (item.object_id, target, view_options)
            self._launch_biogeo_rs_sources(options)
        except Exception as exc:
            self._on_biogeo_rs_sources_failed(str(exc))

    def _launch_biogeo_rs_sources(self, options):
        self.biogeo_rs_source_service.cli.reset_cancel()
        worker = BiogeoRSBSMWorker(self.biogeo_rs_source_service, **options)
        self._start_analysis_worker(
            worker_attr_name="biogeo_rs_sources_worker", worker=worker,
            action=self.run_biogeo_rs_model_action,
            busy_text=("Checking saved source attribution" if options.get("source_result")
                       else ("Calculating and checking route probabilities" if
                             options.get("allocation_mode") == "probabilities" else
                             "Assigning and checking BSM sources")),
            on_success=self._on_biogeo_rs_sources_finished,
            on_failed=self._on_biogeo_rs_sources_failed,
            on_finished=self._on_biogeo_rs_sources_worker_finished)

    def _on_biogeo_rs_sources_finished(self, result):
        if self.biogeo_rs_source_service.cli.cancel_requested:
            self._on_biogeo_rs_sources_cancelled("Cancelled before opening or registering sources.")
            return
        try:
            if self._biogeo_rs_source_open_request:
                object_id, target, options = self._biogeo_rs_source_open_request
                self._biogeo_rs_source_open_request = None
                item = self.current_project.object_by_id(object_id)
                self.progress_panel.set_done("Source attribution verified")
                if target == "network":
                    self._open_project_biogeo_rs_bsm_network(item, source_reader=result["reader"], **options)
                elif target == "events":
                    self._open_project_biogeo_rs_bsm_events(item, source_reader=result["reader"], **options)
                return
            run_id = self._pending_biogeo_rs_sources_run_id
            run = self.current_project.run_by_id(run_id)
            probability = result["allocation_mode"] == "probabilities"
            item = self.project_service.register_result_object(
                self.current_project, run_id, object_type="biogeo_rs_sources",
                name=("Conditional route probabilities" if probability else
                      "Source attribution | seed %s" % result["source_seed"]),
                result_path=result["metadata_path"],
                metadata={"backend": "biogeo-rs", "source_bsm_object_id": run.input_object_ids[0],
                          "source_seed": result["source_seed"], "events": result["events"],
                          "allocation_mode": result["allocation_mode"], "route_rows": result["route_rows"],
                          "completed_samples": result["completed_samples"],
                          "undetermined_events": result["undetermined_events"],
                          "engine_version": result["engine_version"], "exe_sha256": result["exe_sha256"]})
            effective = dict(result["reader"].metadata)
            effective.update(threads=run.requested_config["threads"], actual_workers=result["actual_workers"],
                             engine_version=result["engine_version"], exe_sha256=result["exe_sha256"])
            self.project_service.complete_analysis_run(
                self.current_project, run_id, effective_parameters=effective,
                generated_config_path=result["request_path"], log_paths=result["log_paths"],
                engine={"biogeo_cli": {"path": str(self.biogeo_rs_source_service.cli.executable),
                                      "version": result["engine_version"], "sha256": result["exe_sha256"]}})
            self._pending_biogeo_rs_sources_run_id = ""
            self.progress_panel.set_done(
                ("Route probabilities saved; %d undetermined events" if probability else
                 "Sources assigned; %d undetermined events") % result["undetermined_events"])
            self._refresh_project_explorer(select_object_id=item.object_id)
        except Exception as exc:
            self._on_biogeo_rs_sources_failed(str(exc))

    def _end_biogeo_rs_sources(self, message, cancelled):
        self._biogeo_rs_source_open_request = None
        run_id = self._pending_biogeo_rs_sources_run_id
        if self.current_project is not None and run_id:
            run = self.current_project.run_by_id(run_id)
            directory = self.project_service.resolve_relative_path(
                self.current_project, run.run_directory) / "biogeo-rs-sources"
            end = (self.project_service.cancel_analysis_run if cancelled
                   else self.project_service.fail_analysis_run)
            end(self.current_project, run_id, message,
                generated_config_path=str(directory / "request.json")
                if (directory / "request.json").is_file() else "",
                log_paths=[str(path) for path in directory.glob("*") if path.suffix in (".log", ".tsv")])
        self._pending_biogeo_rs_sources_run_id = ""

    def _on_biogeo_rs_sources_failed(self, message):
        self._end_biogeo_rs_sources(message, False)
        self.progress_panel.set_error("Source attribution failed")
        QMessageBox.critical(self, "biogeo-rs Source Attribution Failed", message)

    def _on_biogeo_rs_sources_cancelled(self, message):
        self._end_biogeo_rs_sources(message, True)
        self.progress_panel.set_idle("Source attribution cancelled")

    def _on_biogeo_rs_sources_worker_finished(self):
        self.progress_panel.clear_cancel_handler()
        self._finish_analysis_worker(
            worker_attr_name="biogeo_rs_sources_worker", action=self.run_biogeo_rs_model_action)


    def _show_counts_if_no_history_events(self, reader, item):
        if not reader.supports_events:
            self.workspace.show_run(item.generated_by_run_id)
            self.statusBar().showMessage("This result contains counts only. No individual events or routes are available.", 8000)
            return True
        return False

    def _open_project_biogeo_rs_bsm_events(self, item, source_reader=None, initial_reason="", initial_sample="", initial_status=""):
        from gui.dialogs.biogeo_rs_bsm_events_dialog import BiogeoRSBSMEventsDialog
        from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader

        if item.object_type == "biogeo_rs_sources" and source_reader is None:
            self._inspect_project_biogeo_rs_sources(item, "events", initial_reason=initial_reason, initial_status=initial_status, initial_sample=initial_sample)
            return
        try:
            path = self.project_service.verify_object_path(self.current_project, item)
            from infrastructure.biogeo_rs.cli import BiogeoCLI
            schemas = BiogeoCLI.current().executable.parent / "schemas"
            reader = source_reader or BiogeoRSBSMReader(path.parent, schemas)
            if source_reader is None and self._show_counts_if_no_history_events(reader, item):
                return
            dialog = BiogeoRSBSMEventsDialog(
                reader, parent=self,
                initial_reason=initial_reason, initial_sample=initial_sample, initial_status=initial_status)
            dialog.setWindowTitle(dialog.windowTitle() + " | " + self.project_explorer.run_label(self.current_project.run_by_id(item.generated_by_run_id)))
            dialog.setAttribute(Qt.WA_DeleteOnClose)
            dialog.setProperty("rustHistoryWindow", True)
        except Exception as exc:
            QMessageBox.critical(self, "Open biogeo-rs Events Failed", str(exc))
            return
        self._biogeo_rs_bsm_events_dialog = dialog
        self.analysis_links.attach(dialog, item.object_id)
        dialog.show()

    def _project_biogeo_rs_bsm_visualization_objects(
            self, item, range_object_id=None, area_object_id=None):
        if item.object_type == "biogeo_rs_sources":
            item = self.current_project.object_by_id(item.metadata.get("source_bsm_object_id"))
            if item is None or item.object_type != "biogeo_rs_bsm":
                raise ValueError("The source allocation's stochastic histories are missing.")
        source_id = str(dict(item.metadata or {}).get("source_object_id", ""))
        source = self.current_project.object_by_id(source_id) if source_id else None
        source_run = self.current_project.run_by_id(source.generated_by_run_id) if source else None
        if source_run is None:
            raise ValueError("The biogeo-rs BSM source run is missing.")
        ranges = [self.current_project.object_by_id(object_id)
                  for object_id in source_run.input_object_ids]
        range_item = next((candidate for candidate in ranges
                           if candidate is not None and candidate.object_type == "range_matrix"), None)
        if range_item is None:
            raise ValueError("The biogeo-rs BSM source has no range matrix input.")
        if range_object_id is not None and str(range_object_id) != range_item.object_id:
            raise ValueError("The saved layout's range matrix is not the source input.")
        metadata = dict(range_item.metadata or {})
        source_area_id = str(metadata.get("generated_from_area_definition_object_id") or
                             metadata.get("attached_area_definition_object_id") or "")
        if area_object_id is not None and str(area_object_id) != source_area_id:
            raise ValueError("The saved layout's area definition is no longer attached.")
        area_item = self.current_project.object_by_id(source_area_id) if source_area_id else None
        if source_area_id and (area_item is None or area_item.object_type != "area_definition"):
            raise ValueError("The biogeo-rs BSM area definition is missing.")
        return source_run, range_item, area_item

    def _open_project_biogeo_rs_bsm_network(
            self, item, initial_layout_path="", range_object_id=None, area_object_id=None,
            source_reader=None):
        from PyQt5.QtWidgets import QApplication, QProgressDialog
        from infrastructure.biogeo_rs.bsm import BiogeoRSBSMReader

        if item.object_type == "biogeo_rs_sources" and source_reader is None:
            self._inspect_project_biogeo_rs_sources(
                item, "network", initial_layout_path=initial_layout_path,
                range_object_id=range_object_id, area_object_id=area_object_id)
            return
        progress = QProgressDialog("Aggregating BSM network events...", "Cancel", 0, 0, self)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(500)
        def update_progress(count):
            progress.setLabelText("Aggregated %d sampled events..." % count)
            QApplication.processEvents()
            if progress.wasCanceled():
                raise InterruptedError("Network aggregation cancelled")
        try:
            metadata_path = self.project_service.verify_object_path(self.current_project, item)
            from infrastructure.biogeo_rs.cli import BiogeoCLI
            schemas = BiogeoCLI.current().executable.parent / "schemas"
            project = self.current_project
            reader = source_reader or BiogeoRSBSMReader(metadata_path.parent, schemas)
            if source_reader is None and self._show_counts_if_no_history_events(reader, item):
                return
            result = reader.network_result(progress_callback=update_progress)
            if project is not self.current_project:
                return
            _source_run, range_item, area_item = self._project_biogeo_rs_bsm_visualization_objects(
                item, range_object_id, area_object_id)
            areas, range_matrix = self._bsm_visualization_context(
                bsm_item=item, range_object_id=range_item.object_id,
                area_object_id=area_item.object_id if area_item else "")
            progress.close()
            dialog = BSMNetworkMapEditorDialog(
                result, area_records=areas, range_matrix=range_matrix, parent=self,
                initial_layout_path=initial_layout_path, project_save_enabled=True)
            dialog.setAttribute(Qt.WA_DeleteOnClose)
            dialog.setProperty("rustHistoryWindow", True)
            dialog.setWindowTitle(dialog.windowTitle() + " | " + self.project_explorer.run_label(self.current_project.run_by_id(item.generated_by_run_id)))
            dialog.save_to_project_requested.connect(
                lambda payload: self._register_project_bsm_network_layout(
                    payload, item.object_id,
                    source_range_object_id=range_item.object_id,
                    source_area_object_id=area_item.object_id if area_item else "",
                    preview_widget=dialog) if project is self.current_project else None)
            if item.object_type == "biogeo_rs_sources":
                dialog.source_reason_requested.connect(
                    lambda reason: self._open_project_biogeo_rs_bsm_events(
                        item, source_reader=source_reader, initial_reason=reason))
        except InterruptedError:
            return
        except Exception as exc:
            QMessageBox.critical(self, "Open biogeo-rs Network Failed", str(exc))
            return
        finally:
            progress.close()
        self._biogeo_rs_bsm_network_dialog = dialog
        dialog.show()

    def _on_biogeobears_model_test_finished(self, result):
        if (getattr(result, "backend", "") == "biogeo-rs" and
                self.biogeo_rs_service.cli.cancel_requested):
            self._on_biogeo_rs_model_cancelled(
                "Cancelled before the model comparison was registered.")
            return
        if self.current_project is not None:
            try:
                item = self._register_project_model_comparison(result)
            except Exception as exc:
                self._fail_pending_project_model_comparison(str(exc))
                self.progress_panel.set_error("Model comparison could not be saved")
                QMessageBox.critical(self, "Model Comparison Save Failed", str(exc))
                return
            self._set_center_info(self._build_biogeobears_model_test_summary_text(result))
            if result.effective_model_count:
                self.progress_panel.set_done("Model comparison completed")
            else:
                self.progress_panel.set_error(
                    "No eligible models; diagnostic comparison report saved"
                    if getattr(result, "backend", "") == "biogeo-rs"
                    else "All candidate models failed; comparison report saved")
            if getattr(result, "backend", "") == "biogeo-rs":
                self.append_run_log("Model comparison saved: %s eligible, %s not eligible" % (
                    result.effective_model_count, result.failed_model_count))
            else:
                self.append_run_log("Model comparison saved: %s successful, %s failed models" % (
                    result.effective_model_count, result.failed_model_count))
            return
        self.current_biogeobears_model_test_result = result
        self.progress_panel.set_done("BioGeoBEARS model comparison completed")
        self._set_center_info(self._build_biogeobears_model_test_summary_text(result))
        self._set_status_message(
            f"BioGeoBEARS model comparison completed: best model={result.best_display_name or 'None'}"
        )
        self.append_run_log("Best model: %s" % (result.best_display_name or "None"))
        self.append_run_log("Process end at %s" % self._current_timestamp())
        self.append_run_log("Open [Model Test -> Compare Models Using BioGeoBEARS] to run another comparison")
        self._show_biogeobears_model_test_dialog(result)

    def _on_biogeobears_model_test_failed(self, message):
        self._fail_pending_project_model_comparison(message)
        self.progress_panel.set_error("BioGeoBEARS model comparison failed")
        QMessageBox.critical(self, "BioGeoBEARS Model Test Failed", message)

    def _on_biogeobears_model_test_progress(self, completed, total, _message):
        total = max(1, int(total or 1))
        completed = max(0, int(completed or 0))
        percent = int(100.0 * completed / total)
        text = "BioGeoBEARS model test: %s/%s models finished" % (completed, total)
        self.progress_panel.set_progress(percent, text)
        self._set_status_message(text)

    def _on_biogeobears_model_test_worker_finished(self):
        self._finish_analysis_worker(
            worker_attr_name="biogeobears_model_test_worker", action=self.run_bgb_model_test_action,
        )
        self._refresh_project_explorer()

    def _show_biogeobears_model_test_dialog(self, result, project_item=None, activate=True):
        from PyQt5.QtGui import QFont
        from PyQt5.QtCore import Qt
        from PyQt5.QtWidgets import (
            QDialog,
            QDialogButtonBox,
            QTabWidget,
            QVBoxLayout,
            QHBoxLayout,
            QComboBox,
            QPushButton,
        )

        if self._model_comparison_dialog is not None:
            self._model_comparison_dialog.close()
            self._model_comparison_dialog.deleteLater()
            self._model_comparison_dialog = None
        dialog = QDialog(self)
        dialog.result = result
        dialog.project_object_id = project_item.object_id if project_item is not None else ""
        rust_backend = getattr(result, "backend", "") == "biogeo-rs"
        dialog.setWindowTitle("biogeo-rs Model Comparison" if rust_backend
                              else "Compare Models Using BioGeoBEARS")
        dialog.resize(1120, 700)
        configure_resizable_window(dialog)

        font = QFont("Microsoft YaHei UI", 10)
        dialog.setFont(font)

        dialog.setStyleSheet("""
            QDialog {
                background-color: #f6f7f9;
            }

            QTabWidget::pane {
                border: 1px solid #d9dde3;
                background: #ffffff;
                border-radius: 8px;
            }

            QTabBar {
                font-size: 10.5pt;
            }

            QTabBar::tab {
                background: #e9edf2;
                color: #333333;
                padding: 9px 18px;
                margin-right: 3px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
            }

            QTabBar::tab:selected {
                background: #ffffff;
                color: #111111;
                border: 1px solid #d9dde3;
                border-bottom: 1px solid #ffffff;
            }

            QLabel {
                color: #222222;
                font-size: 10.5pt;
            }

            QTableWidget {
                background: #ffffff;
                alternate-background-color: #f7f9fc;
                gridline-color: #e0e4ea;
                selection-background-color: #dbeafe;
                selection-color: #111111;
                font-size: 10pt;
            }

            QHeaderView::section {
                background-color: #eef1f5;
                color: #222222;
                padding: 7px 10px;
                border: 0px;
                border-right: 1px solid #d9dde3;
                border-bottom: 1px solid #d9dde3;
                font-weight: 600;
            }

            QPushButton {
                padding: 6px 18px;
                font-size: 10pt;
            }
        """)

        main_layout = QVBoxLayout(dialog)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(12)

        tabs = QTabWidget(dialog)
        tabs.addTab(self._build_bgb_model_test_lrt_tab(result), "LRT")
        tabs.addTab(self._build_bgb_model_test_overview_tab(result), "Overview")
        comparison_index = tabs.addTab(self._build_bgb_model_test_table_tab(result), "Model Comparison")
        if rust_backend and result.model_average_path:
            from gui.widgets.analysis_result_summary import AnalysisResultSummary

            ancestral = AnalysisResultSummary(tabs)
            ancestral.setObjectName("comparisonAncestralRanges")
            ancestral_index = tabs.addTab(ancestral, "Ancestral Ranges")
            request = {"type": "biogeo_rs_ancestral_ranges", "path": str(result.model_average_path),
                       "criterion": result.criterion_used}

            def load_ancestral(index):
                if index == ancestral_index:
                    ancestral.load_request("comparison-ancestral-ranges", request)

            tabs.currentChanged.connect(load_ancestral)
        if rust_backend:
            tabs.setCurrentIndex(comparison_index)
        tabs.addTab(self._build_bgb_model_test_explain_tab(result), "Model Guide")
        tabs.addTab(self._build_bgb_model_test_diagnostics_tab(result), "Diagnostics")
        main_layout.addWidget(tabs)

        if project_item is not None and result.model_result_object_ids:
            model_actions = QHBoxLayout()
            model_combo = QComboBox(dialog)
            model_combo.setObjectName("comparisonModel")
            for row in result.rows:
                identity = result.model_result_object_ids.get(row.model_name, "")
                if identity:
                    model_combo.addItem(row.display_name, identity)
                    if row.model_name == result.best_model_name:
                        model_combo.setCurrentIndex(model_combo.count() - 1)
            view_button = QPushButton("View Tree", dialog)
            view_button.setObjectName("viewComparisonTree")
            view_button.setEnabled(model_combo.count() > 0)
            view_button.clicked.connect(lambda: self._activate_project_object(str(model_combo.currentData() or "")))
            bsm_button = QPushButton("Generate BSM", dialog)
            bsm_button.setEnabled(model_combo.count() > 0)
            bsm_button.clicked.connect(lambda: self._generate_project_bsm_for_result(str(model_combo.currentData() or "")))
            model_actions.addWidget(model_combo, 1)
            model_actions.addWidget(view_button)
            model_actions.addWidget(bsm_button)
            main_layout.addLayout(model_actions)

        if rust_backend and project_item is not None:
            model_actions = QHBoxLayout()
            model_combo = QComboBox(dialog)
            model_combo.setObjectName("rustFittedModel")
            for row in result.rows:
                if row.success and row.converged and row.artifact_path:
                    model_combo.addItem(row.display_name, row.model_name)
                    if row.model_name == result.best_model_name:
                        model_combo.setCurrentIndex(model_combo.count() - 1)
            tree_button = QPushButton("Generate Result Tree...", dialog)
            tree_button.setObjectName("rustSingleModelTree")
            tree_button.setEnabled(model_combo.count() > 0)
            def update_tree_button():
                model = str(model_combo.currentData() or "")
                saved = any(
                    candidate.object_type == "reconstruction_result" and
                    dict(candidate.metadata or {}).get("method") == "biogeo-rs" and
                    dict(candidate.metadata or {}).get("source_comparison_object_id") == project_item.object_id and
                    dict(candidate.metadata or {}).get("source_model") == model
                    for candidate in self.current_project.objects
                )
                tree_button.setText("Open Result Tree" if saved else "Generate Result Tree...")
            model_combo.currentIndexChanged.connect(update_tree_button)
            update_tree_button()
            tree_button.clicked.connect(
                lambda: self._open_or_generate_biogeo_rs_tree(
                    project_item.object_id, str(model_combo.currentData() or "")))
            bsm_button = QPushButton("Generate Stochastic Histories...", dialog)
            bsm_button.setEnabled(model_combo.count() > 0)
            bsm_button.clicked.connect(
                lambda: self._start_biogeo_rs_bsm(project_item.object_id,
                                                   str(model_combo.currentData() or "")))
            model_actions.addWidget(model_combo, 1)
            model_actions.addWidget(tree_button)
            model_actions.addWidget(bsm_button)
            main_layout.addLayout(model_actions)

        button_box = QDialogButtonBox(QDialogButtonBox.Close, dialog)
        button_box.rejected.connect(dialog.reject)
        main_layout.addWidget(button_box)

        if project_item is not None:
            self._model_comparison_dialog = dialog
            dialog.show()
            if activate:
                dialog.raise_()
                dialog.activateWindow()
        else:
            dialog.exec_()

    def _build_bgb_model_test_overview_tab(self, result):
        from PyQt5.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(0)

        best_row = self._get_bgb_model_test_best_row(result)
        model_count = len(result.rows)
        criterion = str(getattr(result, "criterion_used", "") or "AICc")

        card, card_layout = self._make_bgb_card()
        card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        card_layout.addWidget(self._make_bgb_section_title("Comparison Result"))
        card_layout.addSpacing(8)

        if best_row is not None:
            delta_value = self._get_bgb_model_test_delta(best_row, criterion)
            support_label = self._classify_bgb_model_support(delta_value)
            card_layout.setSpacing(8)

            card_layout.addWidget(self._make_bgb_inline_label(
                f"<b>Recommended model: </b>{best_row.display_name}"
            ))
            card_layout.addSpacing(8)

            # 比较准则、模型权重、ΔAICc 竖版排列
            card_layout.addWidget(self._make_bgb_inline_label(
                f"<b>Comparison criterion: </b>{criterion}"
            ))
            card_layout.addSpacing(8)

            card_layout.addWidget(self._make_bgb_inline_label(
                f"<b>Model weight: </b>{self._fmt_float(best_row.weight)}"
            ))
            card_layout.addSpacing(8)

            card_layout.addWidget(self._make_bgb_inline_label(
                f"<b>Δ{criterion}: </b>{self._fmt_float(delta_value)}"
            ))
            card_layout.addSpacing(8)

            card_layout.addWidget(self._make_bgb_inline_label(
                f"<b>Support: </b>{support_label}"
            ))
            card_layout.addSpacing(8)

            card_layout.addWidget(self._make_bgb_inline_label(
                f"<span style='color:#374151;'>Among the {model_count} BioGeoBEARS candidate models, "
                f"<b>{best_row.display_name}</b> provides the best balance between fit and model complexity.</span>"
            ))
        else:
            card_layout.addWidget(self._make_bgb_paragraph(
                "No recommended model could be determined. All models may have failed, or comparison metrics may be missing. See Diagnostics."
            ))

        if getattr(result, "warnings", None):
            warning_html = "".join(
                f"<p style='margin: 0 0 8px 0;'>• {str(w)}</p>"
                for w in result.warnings
            )
            card_layout.addWidget(self._make_bgb_section_title('Warnings'))
            card_layout.addWidget(self._make_bgb_html_label(
                f"<div style='line-height:160%; color:#92400e;'>{warning_html}</div>"
            ))

        card_layout.addStretch(1)
        layout.addWidget(card)

        return content

    def _build_bgb_model_test_table_tab(self, result):
        from PyQt5.QtWidgets import (
            QAbstractItemView,
            QHeaderView,
            QTableWidget,
            QTableWidgetItem,
            QVBoxLayout,
            QWidget,
        )

        widget = QWidget()
        layout = QVBoxLayout(widget)

        headers = [
            'Model',
            "lnL",
            "Parameters (k)",
            "Converged",
            "AIC",
            "AICc",
            "ΔAIC",
            "ΔAICc",
            "Model weight",
            "Support",
            'Status',
        ]



        table = QTableWidget(widget)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setDefaultSectionSize(34)
        table.verticalHeader().setVisible(False)
        table.setColumnCount(len(headers))
        table.setRowCount(len(result.rows))
        table.setHorizontalHeaderLabels(headers)
        table.setStyleSheet("""
                            QTableWidget {
                                border: 1px solid #d9dde3;
                                border-radius: 8px;
                                background: #ffffff;
                                font-size: 10pt;
                            }

                            QTableWidget::item {
                                padding: 6px 8px;
                            }
                        """)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)


        criterion = str(getattr(result, "criterion_used", "") or "AICc")
        rust_comparison = getattr(result, "backend", "") == "biogeo-rs"
        def criterion_value(value):
            return "Unavailable" if rust_comparison and value is None else self._fmt_float(value)

        for r, row in enumerate(result.rows):
            delta_for_support = self._get_bgb_model_test_delta(row, criterion)
            support_label = self._classify_bgb_model_support(delta_for_support)

            values = [
                row.display_name,
                self._fmt_float(row.log_likelihood),
                "" if row.num_params is None else str(row.num_params),
                "" if row.converged is None else ("Yes" if row.converged else "No"),
                self._fmt_float(row.aic),
                criterion_value(row.aicc),
                self._fmt_float(row.delta_aic),
                criterion_value(row.delta_aicc),
                criterion_value(row.weight),
                support_label,
                ('Eligible' if row.success else 'Not eligible') if getattr(result, "backend", "") == "biogeo-rs"
                else ('Succeeded' if row.success else 'Failed'),
            ]

            for c, value in enumerate(values):
                table.setItem(r, c, QTableWidgetItem(value))

        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)

        layout.addWidget(table)
        return widget

    def _build_bgb_model_test_lrt_tab(self, result):
        from PyQt5.QtWidgets import (
            QAbstractItemView,
            QLabel,
            QHeaderView,
            QTableWidget,
            QTableWidgetItem,
            QVBoxLayout,
            QWidget,
        )

        widget = QWidget()
        layout = QVBoxLayout(widget)

        path = str(getattr(result, "teststable_path", "") or "")
        if path:
            note = QLabel(("Engine comparison: " if getattr(result, "backend", "") == "biogeo-rs"
                           else "teststable.txt: ") + path, widget)
            note.setTextInteractionFlags(Qt.TextSelectableByMouse)
            layout.addWidget(note)

        headers = [
            "Alternative",
            "Null",
            "lnL alt",
            "lnL null",
            "k alt",
            "k null",
            "df",
            "LRT",
            "p-value",
            "Status",
            "Note",
        ]

        entries = list(getattr(result, "lrt_entries", []) or [])
        table = QTableWidget(widget)
        table.setAlternatingRowColors(True)
        table.verticalHeader().setDefaultSectionSize(34)
        table.verticalHeader().setVisible(False)
        table.setColumnCount(len(headers))
        table.setRowCount(len(entries))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)

        for r, entry in enumerate(entries):
            values = [
                entry.alt_display_name,
                entry.null_display_name,
                self._fmt_float(entry.alt_log_likelihood),
                self._fmt_float(entry.null_log_likelihood),
                "" if entry.alt_num_params is None else str(entry.alt_num_params),
                "" if entry.null_num_params is None else str(entry.null_num_params),
                "" if entry.df is None else str(entry.df),
                self._fmt_float(entry.lrt_statistic),
                self._fmt_float(entry.p_value),
                "Success" if entry.success else ("Failed: %s" % entry.error_message),
                entry.error_message if entry.success else "",
            ]
            for c, value in enumerate(values):
                table.setItem(r, c, QTableWidgetItem(value))

        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(table)
        return widget

    def _build_bgb_model_test_explain_tab(self, result):
        from PyQt5.QtWidgets import QVBoxLayout, QWidget

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(18)

        metric_card, metric_layout = self._make_bgb_card()
        metric_layout.addWidget(self._make_bgb_section_title("Interpreting Metrics"))

        metric_layout.setSpacing(8)

        metric_layout.addWidget(self._make_bgb_inline_label(
            "<b>lnL</b>: log likelihood. Higher values indicate a better fit to the data."
        ))
        metric_layout.addWidget(self._make_bgb_inline_label(
            "<b>k</b>: number of free parameters. More parameters mean greater model complexity."
        ))
        metric_layout.addWidget(self._make_bgb_inline_label(
            "<b>AIC</b>: model selection criterion combining fit and complexity. Lower is better."
        ))
        metric_layout.addWidget(self._make_bgb_inline_label(
            "<b>AICc</b>: small-sample correction to AIC, generally preferred for smaller taxon samples."
        ))
        metric_layout.addWidget(self._make_bgb_inline_label(
            "<b>ΔAICc</b>: AICc difference from the best model. The best model has delta AICc = 0."
        ))
        metric_layout.addWidget(self._make_bgb_inline_label(
            "<b>Model weight</b>: relative support within the candidate model set, not an absolute probability of being true."
        ))
        layout.addWidget(metric_card)

        rule_card, rule_layout = self._make_bgb_card()
        rule_layout.addWidget(self._make_bgb_section_title("Interpreting Support"))

        rule_layout.setSpacing(8)

        rule_layout.addWidget(self._make_bgb_inline_label(
            "<b>Δ ≤ 2</b>: strong support, or little difference from the best model."
        ))
        rule_layout.addWidget(self._make_bgb_inline_label(
            "<b>2 &lt; Δ ≤ 4</b>: moderate support."
        ))
        rule_layout.addWidget(self._make_bgb_inline_label(
            "<b>4 &lt; Δ ≤ 10</b>: weak support."
        ))
        rule_layout.addWidget(self._make_bgb_inline_label(
            "<b>Δ > 10</b>: very low support."
        ))
        layout.addWidget(rule_card)

        layout.addStretch(1)
        return self._build_bgb_scroll_tab(content)

    def _build_bgb_model_test_diagnostics_tab(self, result):
        from PyQt5.QtWidgets import QTextEdit, QVBoxLayout, QWidget

        widget = QWidget()
        layout = QVBoxLayout(widget)

        lines = []
        lines.append("BioGeoBEARS Model Comparison Diagnostics")
        lines.append("")
        rust = getattr(result, "backend", "") == "biogeo-rs"
        lines.append(f"{'Eligible' if rust else 'Successful'} models: {getattr(result, 'effective_model_count', 0)}")
        lines.append(f"{'Not eligible' if rust else 'Failed'} models: {getattr(result, 'failed_model_count', 0)}")
        lines.append(f"Comparison criterion: {getattr(result, 'criterion_used', '')}")
        lines.append(f"Best model: {getattr(result, 'best_display_name', '') or 'None'}")
        lines.append(f"Backend: {getattr(result, 'backend', 'BioGeoBEARS R')}")
        if getattr(result, "engine_version", ""):
            lines.append(f"Engine version: {result.engine_version}")
            lines.append(f"Executable SHA256: {result.engine_sha256}")
        lines.append("")

        for row in result.rows:
            lines.append("=" * 60)
            lines.append(f"Model: {row.display_name}")
            lines.append(f"Internal name: {row.model_name}")
            lines.append(f"Status: {'Succeeded' if row.success else 'Failed'}")
            lines.append(f"workdir: {row.workdir}")
            if row.artifact_path:
                lines.append(f"Fitted result: {row.artifact_path}")
                lines.append(f"Optimization converged: {row.converged}")
                lines.append(f"Converged starts: {row.converged_starts}")
                lines.append("Resolved parameters: " + json.dumps(row.parameters, sort_keys=True))
            else:
                lines.append(f"output_json: {row.output_json_path}")
            if row.error_message:
                lines.append("Error:")
                lines.append(row.error_message)
            lines.append("")

        if getattr(result, "warnings", None):
            lines.append("=" * 60)
            lines.append("Warnings:")
            for warning in result.warnings:
                lines.append(f"- {warning}")

        text = QTextEdit(widget)
        text.setReadOnly(True)
        text.setPlainText("\n".join(lines))
        text.setStyleSheet("""
            QTextEdit {
                background: #ffffff;
                border: 1px solid #d9dde3;
                border-radius: 8px;
                padding: 12px;
                font-family: "Consolas", "Microsoft YaHei UI";
                font-size: 10pt;
                line-height: 150%;
            }
        """)
        layout.addWidget(text)

        return widget

    def _get_bgb_model_test_best_row(self, result):
        best_name = str(getattr(result, "best_model_name", "") or "")
        if best_name:
            for row in result.rows:
                if row.model_name == best_name:
                    return row

        criterion = str(getattr(result, "criterion_used", "") or "AICc")
        success_rows = [row for row in result.rows if row.success]

        if not success_rows:
            return None

        if criterion == "AICc":
            rows = [row for row in success_rows if row.aicc is not None]
            if rows:
                return min(rows, key=lambda x: float(x.aicc))

        rows = [row for row in success_rows if row.aic is not None]
        if rows:
            return min(rows, key=lambda x: float(x.aic))

        return None

    def _get_bgb_model_test_delta(self, row, criterion):
        criterion = str(criterion or "").upper()
        if criterion == "AICC":
            return row.delta_aicc
        return row.delta_aic

    def _classify_bgb_model_support(self, delta_value):
        if delta_value is None:
            return "Not available"

        try:
            delta = float(delta_value)
        except Exception:
            return "Not available"

        if delta == 0:
            return "Best model"
        if delta <= 2:
            return "Strong support"
        if delta <= 4:
            return "Moderate support"
        if delta <= 10:
            return "Weak support"
        return "Very low support"

    def _build_bgb_scroll_tab(self, inner_widget):
        from PyQt5.QtWidgets import QScrollArea, QVBoxLayout, QWidget

        outer = QWidget()
        layout = QVBoxLayout(outer)
        layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(outer)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(inner_widget)

        layout.addWidget(scroll)
        return outer

    def _make_bgb_card(self):
        from PyQt5.QtWidgets import QFrame, QVBoxLayout

        card = QFrame()
        card.setObjectName("bgbCard")
        card.setStyleSheet("""
            QFrame#bgbCard {
                background: #ffffff;
                border: 1px solid #e1e5eb;
                border-radius: 10px;
            }
        """)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        return card, layout

    def _make_bgb_html_label(self, html):
        from PyQt5.QtCore import Qt
        from PyQt5.QtWidgets import QLabel

        label = QLabel()
        label.setTextFormat(Qt.RichText)
        label.setWordWrap(True)
        label.setText(html)
        label.setStyleSheet("""
            QLabel {
                font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", Arial;
                font-size: 10.5pt;
                line-height: 150%;
                color: #222222;
            }
        """)
        return label

    def _make_bgb_section_title(self, text):
        return self._make_bgb_html_label(
            f"""
            <div style="
                font-size: 15pt;
                font-weight: 700;
                color: #111827;
                margin-bottom: 8px;
            ">{text}</div>
            """
        )

    def _make_bgb_paragraph(self, text):
        return self._make_bgb_html_label(
            f"""
            <div style="
                line-height: 165%;
                margin: 0;
            ">{text}</div>
            """
        )

    def _make_bgb_inline_label(self, html):
        from PyQt5.QtCore import Qt
        from PyQt5.QtWidgets import QLabel

        label = QLabel()
        label.setTextFormat(Qt.RichText)
        label.setWordWrap(True)
        label.setText(html)
        label.setStyleSheet("""
            QLabel {
                font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", Arial;
                font-size: 10.5pt;
                color: #222222;
                margin: 0px;
                padding: 0px;
            }
        """)
        return label
