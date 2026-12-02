"""Native extended discrete corHMM integration, not synthetic fitted outputs."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import subprocess
import shutil
import time
from unittest.mock import patch


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--workdir", required=True)
    args=parser.parse_args()
    work=Path(args.workdir)
    work.mkdir(parents=True,exist_ok=False)
    os.environ["TEMP"]=os.environ["TMP"]=os.environ["RASP5_DATA_HOME"]=str(work)
    os.environ["QT_QPA_PLATFORM"]="offscreen"
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root))
    from app.bootstrap import ApplicationBootstrap
    boot=ApplicationBootstrap(); boot.inject_conda_dll_paths(); boot.inject_vendor_packages()
    from ete3 import Tree
    from domain.models.state_matrix import StateMatrix
    from domain.models.corhmm_config import CorHMMConfig
    from domain.models.corhmm_history_config import CorHMMHistoryConfig
    from application.services.corhmm_analysis_service import CorHMMAnalysisService
    from application.services.corhmm_history_service import CorHMMHistoryService
    from application.services.trait_result_snapshot_service import TraitResultSnapshotService
    from infrastructure.phytools.phytools_runner import PhytoolsRunner
    from infrastructure.corhmm.history_reader import CorHMMHistoryReader
    from infrastructure.r_runtime_environment import build_r_subprocess_environment
    from infrastructure.process_launch import no_console_creationflags
    runner=PhytoolsRunner(root/"engines/R/bin/Rscript.exe",root/"engines/R/site-library")
    fits, histories=CorHMMAnalysisService(runner),CorHMMHistoryService(runner)
    tree=Tree("(((a:1,b:1):1,(c:1,d:1):1):1,((e:1,f:1):1,(g:1,h:1):1):1);",format=1)
    x=["F","F","T","T","F&T","?","F","T"]
    y=["small","large","small","large","large","small","?","small&large"]
    matrix=StateMatrix(ids=list(map(str,range(8))),taxa_names=list("abcdefgh"),state_columns=["X","Y"],
        rows=[dict(Name=n,X=a,Y=b) for n,a,b in zip("abcdefgh",x,y)],source_path="")
    checks=[]
    def passed(s):
        checks.append(s); print("PASS "+s,flush=True)
        (work/"report.json").write_text(json.dumps(dict(checks=checks)),encoding="utf-8")
    configs=[("dependent",dict(selected_traits=["X","Y"],collapse=False)),
        ("independent",dict(selected_traits=["X","Y"],collapse=False,dependence="independent")),
        ("custom-fixed",dict(selected_traits=["X","Y"],collapse=False,dependence="custom",
             rate_matrix=[[0,1,2,0],[1,0,0,2],[2,0,0,1],[0,2,1,0]],fixed_rates=[.1,.2],root_prior="custom",root_weights=[.1,.2,.3,.4000000000426789])),
        ("joint",dict(node_method="joint",initial_rates=[.1])),
        ("scaled",dict(node_method="scaled")),("none",dict(node_method="none")),
        ("hidden",dict(rate_categories=2,model="ER",root_prior="equal")),
        ("multi-hidden",dict(selected_traits=["X","Y"],collapse=False,rate_categories=2,model="ER",root_prior="equal")),
        ("unobserved-full",dict(selected_traits=["X","Y"],collapse=False)),
        ("unobserved-collapse",dict(selected_traits=["X","Y"],collapse=True)),
        ("independent-sparse",dict(selected_traits=["X","Y"],dependence="independent")),
        ("fixed-node",dict(node_method="none",fixed_nodes=[dict(taxa=["a","b"],state=1)]))]
    for label, changes in configs:
        cfg=CorHMMConfig(["X","Y"],"X",starts=1,threads=2,max_evaluations=1000,**changes)
        active_matrix=deepcopy(matrix)
        if label=="independent-sparse":
            for i,row in enumerate(active_matrix.rows):
                row["X"],row["Y"]=[("F","a"),("F","b"),("T","b"),("T","c")][i%4]
        if label.startswith("unobserved-"):
            for i,row in enumerate(active_matrix.rows):
                row["X"],row["Y"]=[("F","large"),("F","small"),("T","large")][i%3]
        result=fits.analyze(tree=tree,matrix=active_matrix,config=cfg,directory=work/label)
        direct=subprocess.run([str(runner.resolve_rscript_path()),"--vanilla",str(root/"tools/corhmm_reference_check.R"),
            str(work/label/"start_001/request.json")],env=build_r_subprocess_environment(root/"engines/R/site-library"),
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=no_console_creationflags(),timeout=180)
        (work/(label+"-reference.log")).write_bytes(direct.stdout)
        assert direct.returncode==0,direct.stdout.decode("utf-8",errors="replace")
        assert len(result.node_results)==(0 if cfg.node_method=="none" else 7)
        if label=="independent-sparse":
            stats=result.model_statistics
            assert len(stats["native_active_rate_indices"])==stats["parameters"]==6
            assert max(stats["native_active_rate_indices"])>6
            assert abs(stats["AIC"]-(-2*stats["log_likelihood"]+12))<1e-10
            assert abs(stats["AICc"]-stats["AIC"]-84)<1e-10
        if cfg.fixed_rates:
            if cfg.root_prior == "custom":
                assert abs(sum(result.model_statistics["root_prior_weights"])-1)<1e-13
            assert result.model_statistics["parameters"]==0
            assert result.model_statistics["optimization_status"]=="not_applicable_fixed_rates"
            changed = json.loads((work/label/"corhmm_result.json").read_text(encoding="utf-8"))
            changed["root_prior_weights"]=[1.,0.,0.,0.]
            try:
                histories.verify_snapshot(changed, json.loads((work/label/"states.json").read_text(encoding="utf-8")), result.model_statistics)
            except ValueError as exc:
                assert "root_prior_weights" in str(exc)
            else:
                raise AssertionError("Modified source root prior was accepted")
        path=work/(label+".snapshot.json")
        snap=TraitResultSnapshotService(); snap.write(result,path,project_root=work)
        restored=snap.read(path,reference_tree=tree,project_root=work)
        assert restored.config==cfg and restored.node_results.keys()==result.node_results.keys()
        if cfg.fixed_nodes:
            assert not result.node_results
            try:
                histories.source_files(work/label)
            except ValueError as exc:
                assert "node-constrained" in str(exc)
            else:
                raise AssertionError("Unsupported fixed-node history conditioning accepted")
            passed("One-category fixed-node fit only: no unconditioned reconstructions or histories published")
            continue
        h=histories.analyze(source_directory=work/label,config=CorHMMHistoryConfig(histories=2,threads=2),directory=work/(label+"-histories"))
        assert h.sample_count==2
        for i in (1,2): h.sample(i)
        passed(label+": native fit, snapshot and histories with ambiguous/missing tips")
        if label=="custom-fixed":
            bad=work/"modified-root-source"
            shutil.copytree(str(work/label),str(bad))
            for filename in ("corhmm_result.json","request.json"):
                data=json.loads((bad/filename).read_text(encoding="utf-8"))
                data["config"]["root_weights"]=[1.,0.,0.,0.]
                if filename=="corhmm_result.json": data["root_prior_weights"]=[1.,0.,0.,0.]
                (bad/filename).write_text(json.dumps(data),encoding="utf-8")
            try:
                histories.analyze(source_directory=bad,config=CorHMMHistoryConfig(histories=1),directory=work/"modified-root-history")
            except RuntimeError as exc:
                assert "effective root prior disagree" in str(exc),str(exc)
            else:
                raise AssertionError("Root prior changed from native RDS was accepted")
            bad=work/"modified-observations"
            shutil.copytree(str(h.root),str(bad))
            data=json.loads((bad/"fit.json").read_text(encoding="utf-8"))
            data["allowed_observations"]["a"]=[1,2,3,4]
            (bad/"fit.json").write_text(json.dumps(data),encoding="utf-8")
            from infrastructure.phytools.trait_history_reader import sha256
            meta=json.loads((bad/"corhmm-histories.json").read_text(encoding="utf-8"))
            for item in meta["files"]:
                if item["path"]=="fit.json":
                    item.update(size=(bad/"fit.json").stat().st_size,sha256=sha256(bad/"fit.json"))
            (bad/"corhmm-histories.json").write_text(json.dumps(meta),encoding="utf-8")
            try:
                CorHMMHistoryReader(bad/"corhmm-histories.json")
            except ValueError as exc:
                assert "allowed observations" in str(exc),str(exc)
            else:
                raise AssertionError("Rehashed altered observations were accepted")
            passed("Changed root priors and rehashed allowed observations are rejected")
    hidden_rates=CorHMMConfig(["X"],"X",model="ER",rate_categories=2,starts=1,root_prior="equal")
    k=max(max(row) for row in json.loads((work/"hidden/corhmm_result.json").read_text())["parameter_indices"])
    hidden_rates.fixed_rates=[.1+.01*i for i in range(1,k+1)]
    try:
        fits.analyze(tree=tree,matrix=matrix,config=hidden_rates,directory=work/"invalid-hidden-order")
    except RuntimeError as exc:
        assert "fixed rates" in str(exc) and not (work/"invalid-hidden-order/corhmm_result.json").exists()
    else:
        raise AssertionError("Native failure score treated as a valid fit")
    passed("Invalid fixed hidden-category rates do not produce a successful fit")
    for invalid,reason in [(dict(lewis_ascertainment=True),"Lewis"), (dict(fixed_nodes=[dict(taxa=["a","b"],state=1)]),"Fixed nodes"),
            (dict(node_method="none",rate_categories=2,fixed_nodes=[dict(taxa=["a","b"],state=3)]),"Fixed nodes")]:
        cfg=CorHMMConfig(["X"],"X",**invalid)
        cfg.validate()  # This saved configuration is still readable.
        try:
            fits.analyze(tree=tree,matrix=matrix,config=cfg,directory=work/"unsupported-native")
        except ValueError as exc:
            assert reason in str(exc) and not (work/"unsupported-native").exists()
        else:
            raise AssertionError("Invalid native scientific setting was executed")
    passed("Unsafe Lewis/hidden or reconstructed fixed-node settings rejected before job creation")
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtGui import QFont, QFontDatabase
    from gui.dialogs.corhmm_config_dialog import CorHMMConfigDialog
    app=QApplication.instance() or QApplication([])
    font_id=QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
    assert font_id >= 0
    app.setFont(QFont(QFontDatabase.applicationFontFamilies(font_id)[0],10))
    dialog=CorHMMConfigDialog(matrix.state_columns,CorHMMConfig(["X","Y"],"X",selected_traits=["X","Y"]),matrix=matrix)
    dialog.show(); app.processEvents(); dialog.grab().save(str(work/"gui.png"))
    assert dialog._collect_config().selected_traits==["X","Y"]
    dialog.vectors["root_weights"].setText("0.25, 0.25, 0.25, 0.25")
    dialog.controls["rate_categories"].setValue(2)
    try:
        dialog._collect_config()
    except ValueError as exc:
        assert "state definition changed" in str(exc)
    else:
        raise AssertionError("Stale state-index constraints were accepted")
    dialog.close()
    passed("GUI multi-character configuration round trip")
    from gui.main_window import MainWindow
    from PyQt5.QtWidgets import QMessageBox
    from PyQt5.QtTest import QTest
    import csv
    host=MainWindow()
    project=host.project_service.create(work/"standalone-project",name="Extended corHMM")
    host._set_current_project(project,restore=False)
    (work/"input.nwk").write_text(tree.write(format=1),encoding="utf-8")
    with (work/"input.csv").open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=["Name","X","Y"]); writer.writeheader(); writer.writerows(matrix.rows)
    for file,kind in (("input.nwk","tree"),("input.csv","trait_dataset")):
        item=host._register_project_input(work/file,kind); host._activate_project_object(item.object_id)
    errors=[]
    with patch.object(QMessageBox,"critical",side_effect=lambda *a:errors.append(str(a[1:]))), patch.object(QMessageBox,"warning",side_effect=lambda *a:errors.append(str(a[1:]))):
        for mode in ("marginal","joint","none"):
            config=CorHMMConfig(["X","Y"],"X",selected_traits=["X","Y"],starts=1,threads=2,max_evaluations=1000,node_method=mode)
            host.run_corhmm(prepared_config=config)
            deadline=time.monotonic()+180
            while host._project_reconstruction_running():
                assert time.monotonic()<deadline
                QTest.qWait(30)
            QTest.qWait(100)
            assert not errors,errors
        runs=[r for r in project.runs if r.method=="corHMM"]
        assert len(runs)==3 and all(r.status=="completed" for r in runs)
        assert all(r.requested_config["input_profile"]["source_columns"]==["X","Y"] for r in runs)
    if host.current_result_window is not None:
        host.current_result_window.close()
        host.current_result_window.deleteLater()
    host.close()
    host.deleteLater()
    dialog.deleteLater()
    QTest.qWait(150)
    passed("Standalone GUI multi-trait marginal/joint/fit-only runs persist both selected columns")
    (work/"report.json").write_text(json.dumps(dict(status="passed",checks=checks)),encoding="utf-8")


if __name__=="__main__":
    import traceback
    import gc
    errors=[]
    def report_exception(kind,value,tb):
        message="".join(traceback.format_exception(kind,value,tb))
        errors.append(message)
        print(message,file=sys.__stderr__,flush=True)
    sys.excepthook=report_exception
    main()
    gc.collect()
    assert not errors,errors
