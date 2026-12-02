"""Configuration and saved result views for regional batch and paper analyses."""
import csv
from copy import deepcopy
from dataclasses import asdict
import os
from pathlib import Path

from PyQt5.QtCore import QByteArray, Qt
from PyQt5.QtGui import QImage, QPainter, QPixmap
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTabWidget,
    QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from application.services.regional_batch_service import range_matrix
from application.services.regional_node_service import NODE_COLUMNS, MAPPED_EVENT_COLUMNS
from application.services.regional_predictor_service import COLUMNS as PREDICTOR_COLUMNS
from domain.models.biogeo_rs_config import BiogeoRSConfig
from gui.dialogs.biogeo_rs_config_dialog import BiogeoRSConfigDialog
from gui.file_dialog_paths import get_open_file_name, get_save_file_name
from gui.icons import icon
from gui.widgets.figure_preview import FigurePreview
from gui.widgets.regional_assembly_plot import render_regional_series


def integer(value, low=0, high=10000):
    widget = QSpinBox()
    widget.setRange(low, high)
    widget.setValue(value)
    return widget


def real(value, low=0, high=1000000, decimals=6):
    widget = QDoubleSpinBox()
    widget.setDecimals(decimals)
    widget.setRange(low, high)
    widget.setValue(value)
    return widget


def buttons(dialog, layout, label="Analyze"):
    bar = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bar.button(QDialogButtonBox.Ok).setText(label)
    bar.button(QDialogButtonBox.Ok).setIcon(icon("Play"))
    bar.accepted.connect(dialog.accept)
    bar.rejected.connect(dialog.reject)
    layout.addWidget(bar)


def tool(layout, symbol, tip, slot):
    button = QToolButton()
    button.setIcon(icon(symbol))
    button.setToolTip(tip)
    button.clicked.connect(slot)
    layout.addWidget(button)
    return button


class CladeDialog(QDialog):
    def __init__(self, host, row=None):
        super().__init__(host)
        self.host = host
        self.setWindowTitle("Regional batch: clade")
        self.resize(750, 660)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.clade, self.group, self.columns = QLineEdit(), QLineEdit(), QLineEdit()
        self.tree, self.matrix = QComboBox(), QComboBox()
        self.model_config = None
        for name, combo, types in (("Tree / tree set", self.tree, ("tree", "tree_set")),
                                    ("Distribution", self.matrix, ("range_matrix",))):
            for item in host.current_project.objects:
                if item.object_type in types:
                    combo.addItem(item.name, item.object_id)
            bar = QHBoxLayout()
            bar.addWidget(combo, 1)
            tool(bar, "FolderOpen", "Add %s from file..." % name.lower(),
                 lambda checked=False, c=combo, ts=types: self.import_input(c, ts))
            form.addRow(name, bar)
        form.addRow("Clade", self.clade)
        form.addRow("Taxonomic group", self.group)
        self.columns.setPlaceholderText("Automatic")
        self.columns.setToolTip("Optional exact distribution columns separated by |")
        form.addRow("Distribution columns", self.columns)
        self.burnin, self.thin, self.count = integer(0), integer(1,1), integer(0)
        self.count.setSpecialValueText("All remaining trees")
        self.scale = real(1, .00000001, decimals=8)
        self.present_tolerance = real(0, decimals=8)
        self.present_tolerance.setSpecialValueText("Off")
        self.present_tolerance.setToolTip("Regional summary only: keep tips within this many Ma of the present resident to 0 Ma. Use only for known rounding errors, not genuinely older tips; no tree or fitted model is changed.")
        for name, control in (("Discard first trees", self.burnin), ("Keep every Nth tree", self.thin),
                              ("Random sample of trees", self.count), ("Ma / tree unit", self.scale),
                              ("Present-day tolerance (Ma)", self.present_tolerance)):
            form.addRow(name, control)
        self.model_button = QPushButton(icon("SlidersHorizontal"), "Model and parameters...")
        self.model_button.clicked.connect(self.edit_model)
        form.addRow("Engine", QLabel("biogeo-rs"))
        form.addRow("Model", self.model_button)
        layout.addLayout(form)
        self.areas = QTableWidget(0,2)
        self.areas.setHorizontalHeaderLabels(["Native area", "Shared area"])
        self.areas.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.areas,1)
        buttons(self,layout,"Use clade")
        self.matrix.currentIndexChanged.connect(self.reset_matrix)
        self.columns.editingFinished.connect(self.reset_matrix)
        if row:
            self.tree.setCurrentIndex(self.tree.findData(row["tree_object_id"]))
            self.matrix.setCurrentIndex(self.matrix.findData(row["matrix_object_id"]))
            self.clade.setText(row["clade"])
            self.group.setText(row["group"])
            self.columns.setText("|".join(row["columns"]))
            for control, key in ((self.burnin,"burnin"),(self.thin,"thin"),(self.count,"tree_count"),(self.scale,"ma_per_unit")):
                control.setValue(row[key])
            tolerance = row.get("present_day_tolerance_ma", 0.)
            from domain.models.regional_assembly_config import present_day_tolerance
            present_day_tolerance(row)
            if tolerance > self.present_tolerance.maximum() or round(tolerance, 8) != tolerance:
                raise ValueError("Saved present-day tolerance cannot be edited without changing its value.")
            self.present_tolerance.setValue(tolerance)
        self.reset_matrix()
        if row:
            self.model_config = BiogeoRSConfig(**row["model_config"])
            for i in range(self.areas.rowCount()):
                key = self.areas.item(i,0).text()
                self.areas.item(i,1).setText(row["area_mapping"].get(key,key))
            self.model_label()

    def import_input(self, combo, types):
        trees = "tree" in types
        path,_ = get_open_file_name(self, "Add Tree or Tree Set" if trees else "Add Range Matrix", "",
            "Tree Files (*.nex *.nexus *.tre *.tree *.trees *.nwk *.newick *.txt);;All Files (*)" if trees
            else "Table Files (*.csv *.tsv *.txt *.xlsx);;All Files (*)")
        if not path:
            return
        try:
            kind = types[0]
            if trees:
                from application.services.regional_batch_service import selected_trees
                count = len(selected_trees(path,0,1,0,1))
                kind = "tree_set" if count>1 else "tree"
            else:
                range_matrix(path)
            item = self.host._register_project_input(path, kind)
            if combo.findData(item.object_id) < 0:
                combo.addItem(item.name,item.object_id)
            combo.setCurrentIndex(combo.findData(item.object_id))
            self.host._refresh_project_explorer()
        except Exception as exc:
            QMessageBox.warning(self,"Input import failed",str(exc))

    def matrix_data(self):
        item = self.host.current_project.object_by_id(self.matrix.currentData())
        if item is None:
            raise ValueError("Select a distribution matrix.")
        return range_matrix(self.host.project_service.verify_object_path(self.host.current_project,item),
                            [s.strip() for s in self.columns.text().split("|") if s.strip()])[0]

    def reset_matrix(self):
        key = (self.matrix.currentData(), tuple(s.strip() for s in self.columns.text().split("|") if s.strip()))
        if getattr(self, "_matrix_key", None) == key and self.model_config is not None:
            return
        self._matrix_key = key
        self.model_config = None
        self.areas.setRowCount(0)
        try:
            areas = self.matrix_data().state_columns
        except Exception:
            self.model_button.setText("Model and parameters...")
            return
        for i,area in enumerate(areas):
            self.areas.insertRow(i)
            self.areas.setItem(i,0,QTableWidgetItem(area))
            self.areas.item(i,0).setFlags(Qt.ItemIsEnabled|Qt.ItemIsSelectable)
            self.areas.setItem(i,1,QTableWidgetItem(area))
        self.model_config = self.host.biogeo_rs_single_service.default_config(len(areas))
        self.model_label()

    def model_label(self):
        if self.model_config:
            c = self.model_config
            self.model_button.setText("%s | max %s | null %s | root %s..." % (c.selected_model,c.max_range_size,"include" if c.include_null_range else "exclude",c.root_prior))

    def edit_model(self):
        try:
            matrix = self.matrix_data()
            dialog = BiogeoRSConfigDialog(self.host.biogeo_rs_single_service,len(matrix.state_columns),
                self.model_config,self,single_model=True,area_names=matrix.state_columns)
            bar = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            def collect():
                try:
                    dialog.selected_config = dialog._collect_config()
                    dialog.accept()
                except ValueError as exc:
                    QMessageBox.warning(dialog,"Model settings",str(exc))
            bar.accepted.connect(collect)
            bar.rejected.connect(dialog.reject)
            dialog.layout().addWidget(bar)
            if dialog.exec_():
                self.model_config = dialog.selected_config
                self.model_label()
        except Exception as exc:
            QMessageBox.warning(self,"Model settings",str(exc))

    @property
    def row(self):
        if self.model_config is None:
            self.matrix_data()
            raise ValueError("Configure the fitted model.")
        self.model_config.validate()
        result = dict(clade=self.clade.text().strip(),group=self.group.text().strip(),
            tree_object_id=self.tree.currentData(),matrix_object_id=self.matrix.currentData(),
            columns=[s.strip() for s in self.columns.text().split("|") if s.strip()],
            burnin=self.burnin.value(),thin=self.thin.value(),tree_count=self.count.value(),
            ma_per_unit=self.scale.value(),model_config=asdict(self.model_config),
            area_mapping={self.areas.item(i,0).text():self.areas.item(i,1).text().strip() for i in range(self.areas.rowCount())})
        if self.present_tolerance.value():
            result["present_day_tolerance_ma"] = self.present_tolerance.value()
        return result

    def accept(self):
        try:
            row=self.row
            if not row["clade"] or not row["tree_object_id"]:
                raise ValueError("Select trees and name the clade.")
        except Exception as exc:
            QMessageBox.warning(self,"Clade settings",str(exc))
            return
        super().accept()


class RegionalBatchDialog(QDialog):
    def __init__(self,host):
        super().__init__(host)
        self.host,self.clades=host,[]
        self.setWindowTitle("Regional Assembly: Batch from Trees")
        self.resize(1000,750)
        layout=QVBoxLayout(self)
        bar=QHBoxLayout()
        self.clade_count = QLabel("Clades (0)")
        bar.addWidget(self.clade_count)
        self.saved_batch=QComboBox()
        self.saved_batch.addItem("Saved batch settings", None)
        for run in reversed(host.current_project.runs):
            if run.method == "Regional Assembly Batch" and run.requested_config.get("clades"):
                self.saved_batch.addItem(run.run_id, run.run_id)
        bar.addWidget(self.saved_batch, 1)
        tool(bar,"FolderOpen","Load selected batch settings",self.load_saved_batch)
        for sym,tip,slot in (("FolderPlus","Add clade",self.add_clade),("SlidersHorizontal","Edit selected clade",self.edit_clade),("Trash2","Remove selected clade",self.remove_clade)):
            tool(bar,sym,tip,slot)
        bar.addStretch()
        layout.addLayout(bar)
        self.table=QTableWidget(0,5)
        self.table.setHorizontalHeaderLabels(["Clade","Group","Trees","Distribution","Model"])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table,1)
        bar=QHBoxLayout()
        bar.addWidget(QLabel("Regions"))
        bar.addStretch()
        tool(bar,"FolderPlus","Add region",lambda:self.add_region("",[]))
        tool(bar,"Trash2","Remove selected region",lambda:self.regions.removeRow(self.regions.currentRow()))
        layout.addLayout(bar)
        self.regions=QTableWidget(0,2)
        self.regions.setHorizontalHeaderLabels(["Region","Shared area members (|)"])
        self.regions.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.regions.setMaximumHeight(170)
        layout.addWidget(self.regions)
        form=QFormLayout()
        self.width,self.age=real(1,.0001,decimals=4),real(0)
        self.age.setSpecialValueText("Full tree span")
        self.replicates,self.samples=integer(100,1),integer(100,1,100000)
        self.seed=integer(1,0,2147483646)
        self.workers=integer(min(4,os.cpu_count() or 1),1,256)
        self.cores=integer(min(256,os.cpu_count() or 1),1,256)
        for label,w in (("Time bin (Ma)",self.width),("Oldest displayed age",self.age),("Joint histories",self.replicates),
                        ("Histories per tree",self.samples),("Seed",self.seed),("Parallel trees",self.workers),("Total CPU budget",self.cores)):
            form.addRow(label,w)
        layout.addLayout(form)
        buttons(self,layout,"Run batch")

    def restore_config(self, config):
        """Restore settings only; execution and input-file checks remain in the worker."""
        from domain.models.regional_assembly_config import RegionalAssemblyConfig
        expected={"clades","regions","bin_width","max_age","replicates","histories_per_tree","seed","workers","cores"}
        if not isinstance(config,dict) or set(config)!=expected or not config["clades"]:
            raise ValueError("Unknown or incomplete saved batch settings.")
        saved=deepcopy(config)
        controls={"bin_width":self.width,"max_age":self.age,"replicates":self.replicates,
                  "histories_per_tree":self.samples,"seed":self.seed,"workers":self.workers,"cores":self.cores}
        import math
        for key,widget in controls.items():
            value=saved[key]
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
                raise ValueError("Invalid saved control: "+key)
            if isinstance(widget,QSpinBox) and type(value) is not int:
                raise ValueError("Saved integer control is not an integer: "+key)
            if not widget.minimum()<=value<=widget.maximum() or (isinstance(widget,QDoubleSpinBox) and round(value,widget.decimals())!=value):
                raise ValueError("Saved control cannot be represented without changing its value: "+key)
        sources=[]
        names=set()
        for i,row in enumerate(saved["clades"]):
            required={"clade","group","tree_object_id","matrix_object_id","columns","area_mapping","ma_per_unit","burnin","thin","tree_count","model_config"}
            if not isinstance(row,dict) or not required <= set(row) or set(row)-required-{"present_day_tolerance_ma"}:
                raise ValueError("Unknown or incomplete saved clade.")
            if row["clade"] in names:
                raise ValueError("Duplicate saved clade.")
            names.add(row["clade"])
            for key,types in (("tree_object_id",("tree","tree_set")),("matrix_object_id",("range_matrix",))):
                item=self.host.current_project.object_by_id(row[key])
                if item is None or item.object_type not in types:
                    raise ValueError("Saved input is no longer present in this project: "+str(row[key]))
            model=row["model_config"]
            if not isinstance(model,dict) or set(model)!=set(BiogeoRSConfig.__dataclass_fields__):
                raise ValueError("Saved model settings are incomplete; no defaults will be substituted.")
            BiogeoRSConfig(**model).validate()
            sources.append(dict(object_id=str(i),clade=row["clade"],group=row["group"],
                area_mapping=row["area_mapping"],ma_per_unit=row["ma_per_unit"]))
            if "present_day_tolerance_ma" in row:
                sources[-1]["present_day_tolerance_ma"] = row["present_day_tolerance_ma"]
        RegionalAssemblyConfig(sources=sources,regions=saved["regions"],bin_width=saved["bin_width"],
            max_age=saved["max_age"],replicates=saved["replicates"],seed=saved["seed"]).validate()
        if any("|" in member for members in saved["regions"].values() for member in members):
            raise ValueError("Saved area names containing | cannot be restored without changing region membership.")
        self.clades=saved["clades"]
        self.regions.setRowCount(0)
        self.refresh()
        for name,members in saved["regions"].items():
            self.add_region(name,members)
        for key,widget in controls.items():
            widget.setValue(saved[key])

    def load_saved_batch(self):
        run=self.host.current_project.run_by_id(self.saved_batch.currentData())
        if run is None:
            return
        if self.clades and QMessageBox.question(self,"Replace batch settings",
                "Replace the current inputs and settings with this saved batch? No calculation will start.",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        try:
            self.restore_config(run.requested_config)
        except (ValueError,TypeError,KeyError) as exc:
            QMessageBox.warning(self,"Saved batch settings",str(exc))

    def add_region(self,name,members):
        i=self.regions.rowCount()
        self.regions.insertRow(i)
        self.regions.setItem(i,0,QTableWidgetItem(name))
        self.regions.setItem(i,1,QTableWidgetItem("|".join(members)))

    def refresh(self):
        self.clade_count.setText("Clades (%d)" % len(self.clades))
        self.table.setRowCount(len(self.clades))
        for i,row in enumerate(self.clades):
            values=[row["clade"],row["group"],self.host.current_project.object_by_id(row["tree_object_id"]).name,
                    self.host.current_project.object_by_id(row["matrix_object_id"]).name,row["model_config"]["selected_model"]]
            for j,value in enumerate(values):
                self.table.setItem(i,j,QTableWidgetItem(value))

    def add_clade(self):
        d=CladeDialog(self.host)
        if d.exec_():
            row = d.row
            if not self.clades and not self.regions.rowCount():
                for shared in dict.fromkeys(row["area_mapping"].values()):
                    self.add_region(shared, [shared])
            self.clades.append(row)
            self.refresh()

    def edit_clade(self):
        i=self.table.currentRow()
        if i>=0:
            d=CladeDialog(self.host,self.clades[i])
            if d.exec_():
                self.clades[i]=d.row
                self.refresh()

    def remove_clade(self):
        i=self.table.currentRow()
        if i>=0:
            self.clades.pop(i)
            self.refresh()

    @property
    def config(self):
        regions={}
        for i in range(self.regions.rowCount()):
            name=self.regions.item(i,0).text().strip()
            if name in regions:
                raise ValueError("Duplicate region name.")
            regions[name]=[s.strip() for s in self.regions.item(i,1).text().split("|") if s.strip()]
        return dict(clades=deepcopy(self.clades),regions=regions,bin_width=self.width.value(),max_age=self.age.value(),
            replicates=self.replicates.value(),histories_per_tree=self.samples.value(),seed=self.seed.value(),
            workers=self.workers.value(),cores=self.cores.value())

    def accept(self):
        try:
            c=self.config
            if not c["clades"] or not c["regions"]:
                raise ValueError("Add clades and shared regions.")
        except ValueError as exc:
            QMessageBox.warning(self,"Batch inputs",str(exc))
            return
        if QMessageBox.question(self,"Confirm geography and dated trees",
            "Do these trees have time-duration branch lengths, with the youngest tip at the present (0 Ma), "
            "and do the shared-area names identify the same regions across clades?\n\n"
            "If a present-day tolerance is enabled, confirm that ALL tips within it are extant tips affected by rounding, not genuinely older samples.",
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:
            super().accept()


class RegionalStudyConfigDialog(QDialog):
    def __init__(self,kind,parent=None):
        super().__init__(parent)
        self.kind=kind
        self.setWindowTitle("Regional Node Randomization" if kind=="node_randomization" else "Regional Geographic Predictors")
        self.resize(780,420)
        layout=QVBoxLayout(self)
        form=QFormLayout()
        self.files={}
        definitions=(("nodes_file","Candidate internal nodes",NODE_COLUMNS),("events_file","Node-mapped events",MAPPED_EVENT_COLUMNS)) if kind=="node_randomization" else (("data_file","Geographic predictors",PREDICTOR_COLUMNS),)
        for key,label,columns in definitions:
            line=QLineEdit()
            line.setReadOnly(True)
            self.files[key]=line
            bar=QHBoxLayout()
            bar.addWidget(line,1)
            tool(bar,"FolderOpen","Import "+label.lower(),lambda checked=False,w=line:self.browse(w))
            tool(bar,"Download","Export CSV template",lambda checked=False,c=columns,k=key:self.template(c,k))
            form.addRow(label,bar)
        if kind=="node_randomization":
            self.replicates,self.seed=integer(100,2),integer(1,0,2147483646)
            self.width,self.age=real(1,.0001,decimals=4),real(0)
            self.age.setSpecialValueText("Full candidate-node span")
            self.smoothing=integer(5,1,101)
            self.smoothing.setSingleStep(2)
            for label,w in (("Randomizations",self.replicates),("Seed",self.seed),("Time bin (Ma)",self.width),("Oldest age (Ma)",self.age),("Smoothing bins",self.smoothing)):
                form.addRow(label,w)
        else:
            self.base=QComboBox()
            self.base.addItem("Natural logarithm","e")
            self.base.addItem("Log10","10")
            self.scale=real(.5,.000001)
            self.threads=integer(min(256,os.cpu_count() or 1),1,256)
            form.addRow("Engine",QLabel("R-INLA"))
            form.addRow("Logarithm",self.base)
            form.addRow("Precision prior: Gamma shape",QLabel("1"))
            form.addRow("Precision prior: Gamma scale",self.scale)
            form.addRow("CPU threads",self.threads)
        layout.addLayout(form)
        layout.addStretch()
        buttons(self,layout)

    def browse(self,line):
        path,_=get_open_file_name(self,"Import CSV","","CSV (*.csv)")
        if path:
            line.setText(path)

    def template(self,columns,name):
        path,_=get_save_file_name(self,"Export input template",name+".csv","CSV (*.csv)")
        if path:
            try:
                with Path(path).open("w",encoding="utf-8-sig",newline="") as f:
                    csv.writer(f).writerow(columns)
            except OSError as exc:
                QMessageBox.warning(self,"Template export",str(exc))

    @property
    def config(self):
        c={k:w.text() for k,w in self.files.items()}
        if not all(c.values()):
            raise ValueError("Select every input CSV.")
        if self.kind=="node_randomization":
            c.update(replicates=self.replicates.value(),seed=self.seed.value(),bin_width=self.width.value(),
                     max_age=self.age.value(),smoothing_bins=self.smoothing.value())
            from application.services.regional_node_service import validate_controls
            validate_controls(c["replicates"],c["seed"],c["bin_width"],c["max_age"],c["smoothing_bins"])
        else:
            c.update(log_base=self.base.currentData(),precision_prior_scale=self.scale.value(),threads=self.threads.value())
        return c

    def accept(self):
        try:
            c=self.config
            if self.kind=="node_randomization":
                from application.services.regional_node_service import inputs
                inputs(c["nodes_file"],c["events_file"])
                text="Does the candidate table contain ALL eligible internal nodes of each original clade tree, not only the nodes with observed events?"
            else:
                from application.services.regional_predictor_service import validate_input
                validate_input(c["data_file"])
                text="Does total_branch_length contain marginal-probability-weighted lineage time in each region, and are area/isolation/perimeter values expressed in consistent units?"
            if QMessageBox.question(self,"Confirm scientific inputs",text,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
                return
        except Exception as exc:
            QMessageBox.warning(self,"Regional inputs",str(exc))
            return
        super().accept()


class RegionalStudyResultDialog(QDialog):
    def __init__(self,result,path,parent=None):
        super().__init__(parent)
        self.result,self.path=result,Path(path)
        self.setWindowTitle("Regional Node Randomization" if result["study_type"]=="node_randomization" else "Regional Geographic Predictors")
        self.resize(1150,800)
        self.setWindowFlags(self.windowFlags()|Qt.WindowMinMaxButtonsHint)
        layout=QVBoxLayout(self)
        bar=QHBoxLayout()
        self.charts=QComboBox()
        self.charts.addItems([c["title"] for c in result["charts"]])
        bar.addWidget(self.charts,1)
        self.export_format=QComboBox()
        self.export_format.addItems(["SVG","PDF","PNG","CSV"])
        bar.addWidget(self.export_format)
        tool(bar,"Download","Export selected figure or table",self.export)
        layout.addLayout(bar)
        self.tabs=QTabWidget()
        self.preview=FigurePreview()
        self.tabs.addTab(self.preview,"Figure")
        self.table_widgets=[]
        for t in result["tables"]:
            table=QTableWidget(min(1000,len(t["rows"])),len(t["columns"]))
            table.setEditTriggers(QTableWidget.NoEditTriggers)
            table.setHorizontalHeaderLabels(t["columns"])
            # Full tables are exported; a bounded preview keeps large randomizations responsive.
            table.setRowCount(min(1000,len(t["rows"])))
            for i,row in enumerate(t["rows"][:1000]):
                for j,key in enumerate(t["columns"]):
                    table.setItem(i,j,QTableWidgetItem("NA" if row[key] is None else str(row[key])))
            table.resizeColumnsToContents()
            self.tabs.addTab(table,t["title"]+ (" (first 1000)" if len(t["rows"])>1000 else ""))
            self.table_widgets.append(table)
        note=QLabel(result["definition"])
        note.setWordWrap(True)
        note.setTextFormat(Qt.PlainText)
        note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        note.setAlignment(Qt.AlignTop)
        self.tabs.addTab(note,"Interpretation")
        layout.addWidget(self.tabs,1)
        self.charts.currentIndexChanged.connect(self.refresh)
        for i, chart in enumerate(result["charts"]):
            if any(r["median"] not in (0, None) for s in chart["series"] for r in s["rows"]):
                self.charts.setCurrentIndex(i)
                break
        self.refresh()

    def refresh(self):
        chart=self.result["charts"][self.charts.currentIndex()]
        self.svg,self.svg_size=render_regional_series([(s["name"],s["rows"]) for s in chart["series"]],
            chart["title"],chart["ylabel"],chart["note"],chart.get("xlabel","Age (Ma)"),chart["kind"]=="xy")
        image=QImage(self.svg_size,QImage.Format_ARGB32)
        image.fill(Qt.white)
        painter=QPainter(image)
        QSvgRenderer(QByteArray(self.svg)).render(painter)
        painter.end()
        self.preview.setPixmap(QPixmap.fromImage(image))

    def export_to(self,path,extension):
        from gui.regional_assembly import RegionalAssemblyResultDialog
        target=Path(path).resolve()
        if target==self.path.parent.resolve() or self.path.parent.resolve() in target.parents:
            raise ValueError("Exports cannot overwrite the saved analysis directory.")
        if extension=="csv":
            widget=self.tabs.currentWidget()
            i=self.table_widgets.index(widget) if widget in self.table_widgets else 0
            t=self.result["tables"][i]
            with target.open("w",encoding="utf-8-sig",newline="") as f:
                writer=csv.DictWriter(f,fieldnames=t["columns"])
                writer.writeheader()
                writer.writerows({k:"NA" if v is None else v for k,v in r.items()} for r in t["rows"])
        else:
            RegionalAssemblyResultDialog.export_to(self,target,extension)

    def export(self):
        ext=self.export_format.currentText().lower()
        path,_=get_save_file_name(self,"Export regional study","regional-study."+ext,ext.upper()+" (*."+ext+")")
        if path:
            try:
                self.export_to(path if Path(path).suffix.lower()=="."+ext else path+"."+ext,ext)
            except Exception as exc:
                QMessageBox.warning(self,"Regional export",str(exc))
