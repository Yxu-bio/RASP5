"""Real native batch, exact random-node examples, R-INLA and desktop persistence."""
import argparse
import csv
from copy import deepcopy
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import subprocess
import threading
import time
import traceback
from unittest.mock import patch


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir",type=Path,required=True)
    parser.add_argument("--part",choices=("node","predictors","batch","gui","safety","review","all"),default="all")
    args=parser.parse_args()
    work=args.workdir.resolve()
    work.mkdir(parents=True,exist_ok=True)
    runtime=work/"runtime"
    runtime.mkdir(exist_ok=True)
    os.environ["TEMP"]=os.environ["TMP"]=os.environ["RASP5_DATA_HOME"]=str(runtime)
    os.environ["QT_QPA_PLATFORM"]="offscreen"
    os.environ["QT_FONT_DPI"]="96"
    repo=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(repo))
    from app.bootstrap import ApplicationBootstrap
    boot=ApplicationBootstrap()
    boot.inject_conda_dll_paths()
    boot.inject_vendor_packages()
    from application.services.regional_study_service import read_study
    from application.services.regional_node_service import NODE_COLUMNS,MAPPED_EVENT_COLUMNS,analyze as node_analyze,inputs as node_inputs
    from application.services.regional_predictor_service import COLUMNS,analyze as predictor_analyze
    from application.services.regional_assembly_service import read_json,write_json,digest,RegionalAssemblyService
    from application.services.project_service import ProjectService
    from infrastructure.task_cancellation import CancellationToken,cancellation_scope
    checks=[]
    uncaught=[]
    def exception_hook(kind,error,tb):
        message="".join(traceback.format_exception(kind,error,tb))
        uncaught.append(message)
        (work/("failure-"+args.part+".log")).write_text(message,encoding="utf-8")
        print(message,file=sys.__stderr__,flush=True)
    sys.excepthook=exception_hook
    def passed(message):
        print("PASS "+message,file=sys.__stdout__,flush=True)
        checks.append(message)
        write_json(work/("report-"+args.part+".json"),dict(checks=checks))
    def write_csv(path,columns,rows):
        with path.open("w",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)
    def reject(call,part):
        try:
            call()
        except Exception as exc:
            assert part in str(exc),str(exc)
        else:
            raise AssertionError("Expected failure: "+part)
    stamp=str(int(time.time()*1000000))
    if args.part in ("node","all"):
        nodes=[]
        for clade in ("one","two"):
            nodes += [dict(clade=clade,node_id=str(i),age_ma=float(i),lower_ma=float(i),upper_ma=float(i)) for i in range(1,6)]
        events=[]
        for clade,group in (("one","G1"),("two","G2")):
            for i in (1,2):
                for kind,region in (("immigration","A"),("emigration","B")):
                    events.append(dict(event_id=clade+str(i),clade=clade,group=group,event_kind=kind,region=region,
                                       age_ma=float(i),lower_ma=float(i),upper_ma=float(i),node_id=str(i)))
        write_csv(work/"nodes.csv",NODE_COLUMNS,nodes)
        write_csv(work/"mapped-events.csv",MAPPED_EVENT_COLUMNS,events)
        cfg=dict(nodes_file=str(work/"nodes.csv"),events_file=str(work/"mapped-events.csv"),replicates=100,seed=73,bin_width=1.,max_age=0.,smoothing_bins=1)
        path=node_analyze(cfg,work/("node-"+stamp))
        result=read_study(path)
        assignments=result["tables"][1]["rows"]
        assert len(assignments)==400
        for replicate in range(1,101):
            for clade in ("one","two"):
                selected=[r["node_id"] for r in assignments if r["replicate"]==replicate and r["clade"]==clade]
                assert len(selected)==len(set(selected))==2
        curves=result["tables"][0]["rows"]
        assert all(r["observed"]==0 for r in curves if r["younger_ma"]>=3)
        assert any(r["null_high"]>0 for r in curves if r["younger_ma"]>=3 and r["metric"].endswith("immigration"))
        again=read_study(node_analyze(cfg,work/("node-repeat-"+stamp)))
        assert result["tables"]==again["tables"]
        altered=deepcopy(events)
        altered[0]["node_id"]="missing"
        write_csv(work/"invalid-events.csv",MAPPED_EVENT_COLUMNS,altered)
        reject(lambda:node_inputs(work/"nodes.csv",work/"invalid-events.csv"),"map to a candidate")
        csvpath=path.parent/"node-curves.csv"
        original=csvpath.read_bytes()
        try:
            csvpath.write_bytes(original+b"changed")
            reject(lambda:read_study(path),"file changed")
        finally:
            csvpath.write_bytes(original)
        write_json(work/"node-path.json",dict(path=str(path)))
        passed("100 randomizations: within-clade counts, without replacement, shared route roles, common time support, deterministic replay and tamper rejection")
        from application.services.regional_node_service import calculate
        exact_nodes=[n for n in nodes if n["clade"]=="one" and n["node_id"] in ("1","2")]
        exact_events=[e for e in events if e["clade"]=="one"]
        curves,_,_=calculate(exact_nodes,exact_events,30,1,1.,0.,1)
        assert all(r["observed"]==r["null_low"]==r["null_high"] for r in curves)
        assert sum(r["observed"] for r in curves if r["group"]=="All clades" and r["region"]=="A" and r["metric"]=="interval_support_immigration")==2
        passed("Exhaustive two-node pool: exact hand-counted overlap curves; randomization cannot invent extra events")
    if args.part in ("predictors","all"):
        import random,math
        rng=random.Random(71)
        geography=[(10,20,15),(40,8,23),(18,35,50),(90,15,40),(65,60,70),(120,32,44)]
        rows=[]
        for clade in range(10):
            for region,(area,isolation,perimeter) in enumerate(geography):
                length=math.exp(rng.uniform(1,6))
                imm=max(0,round(math.exp(.4+.15*math.log(area)-.2*math.log(isolation)+.55*math.log(length)+rng.gauss(0,.2))))
                emi=max(0,round(math.exp(.2+.35*math.log(area)-.1*math.log(isolation)+.3*math.log(length)+rng.gauss(0,.2))))
                rows.append(dict(clade="Clade%s"%clade,taxon="Group%s"%(clade//2),region="R%s"%region,
                    immigration=imm,emigration=emi,area=area,isolation=isolation,total_branch_length=length,perimeter=perimeter))
        rows[0]["immigration"]=0
        write_csv(work/"predictors.csv",COLUMNS,rows)
        cfg=dict(data_file=str(work/"predictors.csv"),log_base="e",precision_prior_scale=.5,threads=4)
        path=predictor_analyze(cfg,work/("predictors-"+stamp),repo/"engines/R/bin/Rscript.exe",repo/"engines/R/site-library")
        result=read_study(path)
        assert result["engine"]["backend"]=="R-INLA" and result["engine"]["precision_prior_rate"]==2
        coefficients=result["tables"][0]["rows"]
        assert len(coefficients)==8
        assert all(r["mean"]>0 for r in coefficients if r["term"]=="total_branch_length")
        assert len(result["charts"])==6
        write_json(work/"predictor-path.json",dict(path=str(path)))
        passed("Native R-INLA: both responses, transformed inputs, variance priors scale-to-rate, coefficient intervals and six partial-fit curves")
        from infrastructure.r_runtime_environment import build_r_subprocess_environment
        from infrastructure.process_launch import no_console_creationflags
        env=build_r_subprocess_environment(repo/"engines/R/site-library")
        env.update(TMP=str(runtime),TEMP=str(runtime),TMPDIR=str(runtime))
        ref=work/("reference-"+stamp+".json")
        proc=subprocess.run([str(repo/"engines/R/bin/Rscript.exe"),"--vanilla",str(repo/"tools/regional_predictor_reference.R"),str(work/"predictors.csv"),str(ref)],
            env=env,cwd=str(work),stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=no_console_creationflags())
        assert proc.returncode==0,proc.stderr.decode(errors="replace")
        direct=read_json(ref)
        differences=[]
        scaled=[]
        for r in coefficients:
            other=next(q for q in direct[r["response"]] if q["term"]==r["term"])
            differences += [abs(r[k]-other[k]) for k in ("mean","low","high")]
            scaled += [abs(r[k]-other[k])/r["sd"] for k in ("mean","low","high")]
        write_json(work/"reference-comparison.json",dict(max_absolute_difference=max(differences),max_posterior_sd_fraction=max(scaled)))
        # INLA recomputes numerical integrations when prediction rows are added.
        assert max(differences)<.002 and max(scaled)<.005,(max(differences),max(scaled))
        passed("Independent direct INLA fit: maximum coefficient/interval difference %.6g (%.6g posterior SD)"%(max(differences),max(scaled)))
    if args.part in ("batch","all"):
        from application.services.regional_batch_service import RegionalBatchService,range_matrix
        from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
        projects=ProjectService()
        project=projects.create(work/("batch project \u4e2d\u6587 "+stamp))
        source=Path("D:/RASP5-Regional-Assembly-20261110/native-ensemble-01/Anolis regional project \u591a\u6811")
        clades=[]
        for tag,name in (("seven-mcc","Seven"),("twenty-nine-mcc","Twenty nine")):
            treepath=source/("data/trees/"+tag+".tree")
            if tag=="seven-mcc":
                treepath=work/"two posterior trees.nwk"
                treepath.write_text((source/"data/trees/seven-mcc.tree").read_text(encoding="utf-8")+"\n"+
                    (source/"data/trees/seven-posterior-1.tree").read_text(encoding="utf-8"),encoding="utf-8")
            tree=projects.import_data_object(project,treepath,"tree_set" if tag=="seven-mcc" else "tree")
            matrix=projects.import_data_object(project,source/("data/range_matrices/"+tag+".csv"),"range_matrix")
            model=BiogeoRSSingleModelService().default_config(4)
            model.root_prior="equal"
            model.optimization_max_iterations=1000
            clades.append(dict(clade=name,group="Anolis",tree_object_id=tree.object_id,matrix_object_id=matrix.object_id,
                columns=[],area_mapping={s:s for s in "ABCD"},ma_per_unit=1.,burnin=0,thin=1,tree_count=0,model_config=asdict(model)))
        cfg=dict(clades=clades,regions=dict(All=list("ABCD"),A=["A"]),bin_width=5.,max_age=0.,replicates=8,
                 seed=73,histories_per_tree=8,workers=2,cores=4)
        cfg["clades"][0]["present_day_tolerance_ma"] = .000005
        parent=projects.begin_analysis_run(project,"Regional Assembly Batch",[r[k] for r in clades for k in ("tree_object_id","matrix_object_id")],cfg)
        service=RegionalBatchService(projects)
        token=CancellationToken()
        try:
            with cancellation_scope(token):
                path=service.analyze(project,parent.run_id,cfg,lambda d,t,m:print(m,flush=True))
        finally:
            token.close()
        result=RegionalAssemblyService.read(path)
        assert len(result["pool_allocations"])==3 and len(result["pairings"])==16
        assert len(result["present_day_adjustments"]) == 2
        assert all(s["present_day_tolerance_ma"] == .000005 for s in result["config"]["sources"] if s["clade"] == "Seven")
        for replicate in range(1,9):
            selected=[r for r in result["joint_rows"] if r["replicate"]==replicate and r["region"]=="All" and r["group"]=="All clades"]
            assert sum(r["in_situ"] for r in selected)==34
        item=projects.register_result_object(project,parent.run_id,object_type="regional_assembly_result",name="Batch regional result",result_path=path)
        projects.complete_analysis_run(project,parent.run_id,effective_parameters=result["config"],generated_config_path=path.parent/"request.json")
        assert len([r for r in project.runs if r.status=="completed"])==10
        assert len([o for o in project.objects if o.object_type=="biogeo_rs_sources"])==3
        reopened=projects.open(project.root_path)
        assert RegionalAssemblyService.read(projects.verify_object_path(reopened,reopened.object_by_id(item.object_id)))==result
        write_json(work/"batch-path.json",dict(project=str(project.root_path),path=str(path),config=cfg))
        passed("Raw inputs -> three parallel tree fits -> saved BSM -> route probabilities -> two-clade summary; 10 standard completed project runs, offline replay")
    if args.part in ("safety","all"):
        from application.services.regional_batch_service import RegionalBatchService
        from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
        from application.services.regional_predictor_service import validate_input
        from infrastructure.task_cancellation import AnalysisCancelled
        batch=read_json(work/"batch-path.json")
        projects=ProjectService()
        project=projects.open(batch["project"])
        cfg=deepcopy(batch["config"])
        service=RegionalBatchService(projects)
        # Original modifier edits after staging must not affect any tree job.
        source=work/"modifier freeze"
        source.mkdir(exist_ok=True)
        (source/"matrix.tsv").write_text("area\tA\tB\nA\t0\t1\nB\t1\t0\n",encoding="utf-8")
        (source/"periods.tsv").write_text("oldest_age\tmatrix\n100\tmatrix.tsv\n",encoding="utf-8")
        staged_cfg=deepcopy(cfg)
        staged_cfg["clades"][0]["model_config"]["modifier_paths"]={"dispersal_strata":str(source/"periods.tsv")}
        jobs=service.prepare(project,staged_cfg)
        frozen=work/("frozen-"+stamp)
        frozen.mkdir()
        service.freeze_models(jobs,frozen)
        paths=[j["model"].modifier_paths["dispersal_strata"] for j in jobs[:2]]
        assert paths[0]==paths[1]
        (source/"matrix.tsv").write_text("changed",encoding="utf-8")
        assert "changed" not in (Path(paths[0]).parent/"matrix.tsv").read_text(encoding="utf-8")
        passed("All trees in a clade use one immutable snapshot of external periods and geographic matrices")
        cfg["histories_per_tree"]=100000
        parent=projects.begin_analysis_run(project,"Regional Assembly Batch",[],cfg)
        root=projects.resolve_relative_path(project,parent.run_directory)
        token=CancellationToken()
        outcome=[]
        def launch():
            try:
                with cancellation_scope(token):
                    service.analyze(project,parent.run_id,cfg)
            except BaseException as exc:
                outcome.append(exc)
        thread=threading.Thread(target=launch)
        thread.start()
        deadline=time.monotonic()+90
        try:
            while not any("model-bsm" in p.args and p.poll() is None for p in token._processes):
                assert thread.is_alive(),outcome
                assert time.monotonic()<deadline,"Native BSM did not start"
                time.sleep(.02)
            cancelled=time.monotonic()
            token.cancel()
            thread.join(20)
            assert not thread.is_alive(),"Cancellation did not return"
            assert len(outcome)==1 and isinstance(outcome[0],AnalysisCancelled),outcome
            assert all(p.poll() is not None for p in token._processes)
            assert read_json(root/"batch-progress.json")["status"]=="cancelled"
            assert not list(root.rglob("regional-assembly.json"))
            assert all(r.status!="running" for r in project.runs if r.requested_config.get("regional_batch_run_id")==parent.run_id)
            projects.cancel_analysis_run(project,parent.run_id,str(outcome[0]))
            passed("Cancel actual parallel Rust BSM subprocesses: no live child, no pooled output, elapsed %.3fs"%(time.monotonic()-cancelled))
        finally:
            token.cancel()
            thread.join(30)
            token.close()
            if parent.status=="running":
                projects.cancel_analysis_run(project,parent.run_id,"Cancellation test stopped")
        cfg=deepcopy(batch["config"])
        original=BiogeoRSSingleModelService.analyze
        def one_failure(self,*a,**kw):
            if len(kw["tree"])==29:
                raise ValueError("deliberate tree failure")
            return original(self,*a,**kw)
        parent=projects.begin_analysis_run(project,"Regional Assembly Batch",[],cfg)
        with patch.object(BiogeoRSSingleModelService,"analyze",one_failure):
            reject(lambda:service.analyze(project,parent.run_id,cfg),"Batch stopped without a pooled result")
        root=projects.resolve_relative_path(project,parent.run_directory)
        manifest=read_json(root/"batch-progress.json")
        assert manifest["status"]=="failed" and any(j["status"]=="completed" for j in manifest["jobs"])
        assert not (root/"assembly").exists()
        projects.fail_analysis_run(project,parent.run_id,"deliberate tree failure")
        passed("One failed tree stops pooling; successful fitted trees and histories remain individually available")
        rows=list(csv.DictReader((work/"predictors.csv").open(encoding="utf-8-sig")))
        rows[0]["total_branch_length"]=0
        write_csv(work/"invalid-predictors.csv",COLUMNS,rows)
        reject(lambda:validate_input(work/"invalid-predictors.csv"),"positive")
        rows=list(csv.DictReader((work/"predictors.csv").open(encoding="utf-8-sig")))
        for r in rows:
            r["isolation"]=r["area"]
        write_csv(work/"collinear.csv",COLUMNS,rows)
        bad=dict(data_file=str(work/"collinear.csv"),log_base="e",precision_prior_scale=.5,threads=2)
        directory=work/("failed-inla-"+stamp)
        reject(lambda:predictor_analyze(bad,directory,repo/"engines/R/bin/Rscript.exe",repo/"engines/R/site-library"),"rank deficient")
        assert not (directory/"regional-study.json").exists()
        assert (directory/"stderr.log").is_file()
        passed("Zero geographic exposure and rank-deficient models are rejected, with no successful study artifact")
    if args.part in ("review","all"):
        from application.services.regional_batch_service import RegionalBatchService
        from application.services.biogeo_rs_single_model_service import BiogeoRSSingleModelService
        rows=list(csv.DictReader((work/"predictors.csv").open(encoding="utf-8-sig")))
        labels=dict(zip(["Group%s"%i for i in range(5)],["01","1","02","2","NA"]))
        for row in rows:
            row["taxon"]=labels[row["taxon"]]
            row["clade"]={"Clade0":"01","Clade1":"1"}.get(row["clade"],row["clade"])
            row["region"]={"R0":"NA","R1":"01","R2":"1"}.get(row["region"],row["region"])
        write_csv(work/"label-predictors.csv",COLUMNS,rows)
        cfg=dict(data_file=str(work/"label-predictors.csv"),log_base="e",precision_prior_scale=.5,threads=4)
        result=read_study(predictor_analyze(cfg,work/("labels-"+stamp),repo/"engines/R/bin/Rscript.exe",repo/"engines/R/site-library"))
        assert set(result["engine"]["taxon_levels"])==set(labels.values())
        table=next(t["rows"] for t in result["tables"] if t["name"]=="fitted")
        assert {r["clade"] for r in table}=={r["clade"] for r in rows}
        assert {r["region"] for r in table}=={r["region"] for r in rows}
        baseline=read_study(read_json(work/"predictor-path.json")["path"])
        for expected,actual in zip(baseline["tables"][0]["rows"],result["tables"][0]["rows"]):
            assert expected["term"]==actual["term"] and expected["response"]==actual["response"]
            assert all(abs(expected[k]-actual[k])<.002 for k in ("mean","low","high")),(expected,actual)
        passed("Regression preserves 01 versus 1 and literal NA labels; pure relabeling retains the same fitted model")
        batch=read_json(work/"batch-path.json")
        projects=ProjectService()
        project=projects.open(batch["project"])
        cfg=deepcopy(batch["config"])
        cfg["clades"]=cfg["clades"][:1]
        cfg["clades"][0]["tree_count"]=1
        cfg["workers"]=1
        service=RegionalBatchService(projects)
        for point in ("begin", "progress"):
            parent=projects.begin_analysis_run(project,"Regional Assembly Batch",[],cfg)
            fired=[False]
            original_save=projects._save_run_record
            original_write=write_json
            def failed_save(p,r):
                if point=="begin" and not fired[0] and r.requested_config.get("regional_batch_run_id")==parent.run_id:
                    fired[0]=True
                    raise OSError("deliberate child start failure")
                return original_save(p,r)
            def failed_progress(path,payload):
                if point=="progress" and not fired[0] and Path(path).name=="batch-progress.pending.json" and any(j["status"]=="running" for j in payload["jobs"]):
                    fired[0]=True
                    raise OSError("deliberate child progress failure")
                return original_write(path,payload)
            with patch.object(projects,"_save_run_record",side_effect=failed_save), \
                 patch("application.services.regional_batch_service.write_json",side_effect=failed_progress), \
                 patch.object(BiogeoRSSingleModelService,"analyze",side_effect=AssertionError("Engine should not start")):
                reject(lambda:service.analyze(project,parent.run_id,cfg),"Batch stopped without a pooled result")
            assert fired[0]
            children=[r for r in project.runs if r.requested_config.get("regional_batch_run_id")==parent.run_id]
            assert len(children)==1 and children[0].status=="failed" and not children[0].output_object_ids
            progress=read_json(projects.resolve_relative_path(project,parent.run_directory)/"batch-progress.json")
            assert progress["jobs"][0]["status"]=="failed"
            assert progress["jobs"][0]["runs"]==[children[0].run_id]
            projects.fail_analysis_run(project,parent.run_id,"deliberate start failure")
        passed("Child start-record and first progress-save failures both mark child runs failed, not permanently running")
    if args.part in ("gui","all"):
        from PyQt5.QtCore import QCoreApplication,QEvent,QTimer
        from PyQt5.QtGui import QFont,QFontDatabase
        from PyQt5.QtTest import QTest
        from PyQt5.QtWidgets import QMessageBox,QDialogButtonBox
        from gui.main_window import MainWindow
        from gui.regional_workflows import RegionalBatchDialog,CladeDialog,RegionalStudyConfigDialog,RegionalStudyResultDialog
        from application.services.result_table_service import ResultTableService
        app=boot.build_qt_application()
        app.setQuitOnLastWindowClosed(False)
        for font in ("segoeui.ttf","arial.ttf","arialbd.ttf"):
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+font)
        app.setFont(QFont("Segoe UI",10))
        from infrastructure.tree.ete_renderer import EteTreeRenderer
        renderer=EteTreeRenderer()
        for text,names in (("(plain:1,other:2);",["plain","other"]),
                ("('O''Brien':0.12345678901234567,'tip[1], x':2);",["O'Brien","tip[1], x"])):
            renderer.load_tree(text)
            assert renderer.get_leaf_names()==names
        assert renderer.get_tree().children[0].dist==0.12345678901234567
        renderer.load_tree("('quoted tip':1[&&NHX:flag=retained],other:2);")
        assert renderer.get_tree().children[0].flag=="retained"
        assert renderer.get_leaf_names()==["quoted tip","other"]
        host=MainWindow()
        batch=read_json(work/"batch-path.json")
        host.current_project=host.project_service.open(batch["project"])
        host._refresh_project_explorer()
        dialogs=[]
        d=RegionalBatchDialog(host)
        d.clades=batch["config"]["clades"]
        d.refresh()
        dialogs.append(d)
        d.show()
        app.processEvents()
        d.grab().save(str(work/"batch-config.png"))
        c=CladeDialog(host,d.clades[0])
        assert c.row["model_config"]==d.clades[0]["model_config"]
        dialogs.append(c)
        def accept_model():
            dialog=app.activeModalWidget()
            assert dialog is not None
            dialog.findChildren(QDialogButtonBox)[-1].button(QDialogButtonBox.Ok).click()
        QTimer.singleShot(100,accept_model)
        c.edit_model()
        assert c.model_config.root_prior=="equal"
        c.reset_matrix()
        assert c.model_config.root_prior=="equal", "Focus change discarded model settings"
        for kind,file in (("node_randomization","node-path.json"),("geographic_predictors","predictor-path.json")):
            path=Path(read_json(work/file)["path"])
            result=read_study(path)
            result_dialog=RegionalStudyResultDialog(result,path,host)
            dialogs.append(result_dialog)
            result_dialog.show()
            app.processEvents()
            if kind=="node_randomization":
                result_dialog.charts.setCurrentIndex(next(i for i,c in enumerate(result["charts"]) if "immigration" in c["title"]))
            result_dialog.grab().save(str(work/(kind+"-view.png")))
            for extension in ("svg","pdf","png","csv"):
                result_dialog.export_to(work/(kind+"."+extension),extension)
                assert (work/(kind+"."+extension)).stat().st_size>100
            tables=ResultTableService().load(dict(type="regional_study_result",path=str(path)))
            assert len(tables["tables"])==len(result["tables"])
            config_dialog=RegionalStudyConfigDialog(kind,host)
            dialogs.append(config_dialog)
            config_dialog.show()
            app.processEvents()
            config_dialog.grab().save(str(work/(kind+"-config.png")))
        errors=[]
        def wait():
            deadline=time.monotonic()+120
            while host.regional_assembly_worker is not None:
                assert time.monotonic()<deadline,"Worker did not finish"
                QTest.qWait(20)
                assert not uncaught,uncaught
        ids=[]
        with patch.object(QMessageBox,"critical",side_effect=lambda *a:errors.append(str(a[-1]))):
            for kind,file in (("node_randomization","node-path.json"),("geographic_predictors","predictor-path.json")):
                config=read_study(read_json(work/file)["path"])["config"]
                host.regional_assembly.run_extended(kind,config)
                wait()
                assert not errors,errors
                assert host.current_project.runs[-1].status=="completed"
                ids.extend(host.current_project.runs[-1].output_object_ids)
                for window in list(host.regional_assembly.dialogs):
                    window.close()
            project_path=host.current_project.root_path
            fresh=MainWindow()
            fresh.current_project=fresh.project_service.open(project_path)
            fresh._refresh_project_explorer()
            with patch("subprocess.Popen",side_effect=AssertionError("Offline reopen invoked an engine")):
                parent_id=Path(batch["path"]).parent.parent.name
                fitted=[o for o in fresh.current_project.objects if o.object_type=="reconstruction_result"
                    and fresh.current_project.run_by_id(o.generated_by_run_id).requested_config.get("regional_batch_run_id")==parent_id]
                assert len(fitted)==3
                for item in fitted:
                    fresh._restore_project_reconstruction_result(item)
                    run=fresh.current_project.run_by_id(item.generated_by_run_id)
                    assert fresh.current_project.object_by_id(run.input_object_ids[0]).object_type=="tree"
                    fresh._reuse_analysis_parameters(run)
                    assert fresh.current_biogeo_rs_single_config.root_prior=="equal"
                    result=fresh._project_reconstruction_result_cache[item.object_id]["result"]
                    assert result.node_results and result.reference_tree.get_topology_id()==fresh.current_tree.get_topology_id()
                    fresh.open_result_window()
                    QTest.qWait(50)
                    assert fresh.current_result_window.isVisible()
                fresh._clear_project_reconstruction_selection()
                passed("Every batch single-tree reconstruction opens its selected tree offline and can reuse its model settings")
                for identity in ids:
                    item=fresh.current_project.object_by_id(identity)
                    fresh.regional_assembly.open_saved(item)
                    deadline=time.monotonic()+30
                    while fresh.regional_assembly_worker is not None:
                        assert time.monotonic()<deadline
                        QTest.qWait(20)
                    assert fresh.regional_assembly.dialogs,errors
                    fresh.workspace.show_run(item.generated_by_run_id)
                    while fresh.workspace.result_text.loading:
                        assert time.monotonic()<deadline
                        QTest.qWait(20)
                    assert fresh.workspace.result_text.model.rowCount()>0
                    for window in list(fresh.regional_assembly.dialogs):
                        window.close()
            fresh.deleteLater()
        passed("Actual GUI worker saves both studies; a fresh application window reopens results and project tables without R")
        with patch.object(QMessageBox,"critical",side_effect=lambda *a:errors.append(str(a[-1]))):
            cfg=deepcopy(read_study(read_json(work/"node-path.json")["path"])["config"])
            cfg["replicates"]=10000
            host.regional_assembly.run_extended("node_randomization",cfg)
            QTest.qWait(25)
            host._request_analysis_cancel(host.regional_assembly_worker)
            wait()
            assert host.current_project.runs[-1].status=="cancelled"
            assert not host.current_project.runs[-1].output_object_ids
            passed("GUI cancel interrupts real node randomization without a successful result")
            cfg=deepcopy(read_study(read_json(work/"predictor-path.json")["path"])["config"])
            host.regional_assembly.run_extended("geographic_predictors",cfg)
            worker=host.regional_assembly_worker
            deadline=time.monotonic()+40
            active_children=0
            try:
                while active_children<3:
                    assert host.regional_assembly_worker is not None,errors
                    assert time.monotonic()<deadline,"INLA descendants did not start"
                    for process in list(worker.cancellation._processes):
                        job=getattr(process,"_rasp_job",None)
                        if job and job.handle:
                            handles=job._member_handles()
                            active_children=max(active_children,len(handles))
                            for handle in handles:
                                job.api.CloseHandle(handle)
                    QTest.qWait(20)
                host._request_analysis_cancel(worker)
                wait()
                assert host.current_project.runs[-1].status=="cancelled"
                assert not host.current_project.runs[-1].output_object_ids
                assert all(p.poll() is not None for p in worker.cancellation._processes)
                assert not list(work.glob("rasp-inla-*"))
            finally:
                if host.regional_assembly_worker is not None:
                    host._request_analysis_cancel(host.regional_assembly_worker)
                    wait()
            passed("GUI cancel kills the R-INLA process family and cleans only its same-drive compatibility workspace")
            cfg=read_study(read_json(work/"node-path.json")["path"])["config"]
            object_count=len(host.current_project.objects)
            with patch.object(host.project_service,"complete_analysis_run",side_effect=OSError("deliberate save failure")):
                host.regional_assembly.run_extended("node_randomization",cfg)
                wait()
            assert host.current_project.runs[-1].status=="failed"
            assert not host.current_project.runs[-1].output_object_ids
            assert len(host.current_project.objects)==object_count
            assert len(errors)==1 and "deliberate save failure" in errors.pop(),errors
            passed("New study result registration rolls back after a project-save failure")
        for dialog in dialogs:
            dialog.close()
            dialog.deleteLater()
        host.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        passed("Desktop configuration, offline study views, tables and SVG/PDF/PNG/CSV exports")
    print("COMPLETE "+args.part,flush=True)


if __name__=="__main__":
    main()
