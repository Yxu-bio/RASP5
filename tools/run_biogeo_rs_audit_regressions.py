"""Run existing integration checks in isolated processes with the host's old Qt runtime."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from infrastructure.process_launch import no_console_creationflags


if __name__=='__main__':
    out=Path(sys.argv[1])/'integration_regressions_corrected';out.mkdir(exist_ok=True)
    scripts=['run_biogeo_rs_integration_checks.py','run_biogeo_rs_posterior_checks.py',
        'run_biogeo_rs_single_model_checks.py','run_sbiogeo_rs_checks.py',
        'run_biogeo_rs_visual_geography_checks.py','run_biogeo_rs_source_gui_checks.py']
    records=[]
    for script in scripts:
        env=os.environ.copy();env['TEMP']=env['TMP']=str(out.parent/'tmp')
        env['QT_QPA_PLATFORM']='offscreen';env['QT_QPA_PLATFORM_PLUGIN_PATH']='E:/Anaconda3/Library/plugins/platforms'
        env['OMP_NUM_THREADS']=env['MKL_NUM_THREADS']=env['OPENBLAS_NUM_THREADS']='2'
        code=("import sys,runpy;sys.path.insert(0,%r);"
              "sys.path.insert(0,%r);import app.bootstrap as bootstrap;"
              "bootstrap.configure_qt_paths=lambda:None;"
              "from PyQt5.QtGui import QFontMetrics;"
              "QFontMetrics.horizontalAdvance=getattr(QFontMetrics,'horizontalAdvance',lambda self,text:QFontMetrics.width(self,text));"
              "sys.argv=[%r];runpy.run_path(%r,run_name='__main__')")%(
                  str(ROOT),str(ROOT/'infrastructure/tree/backend/ete3_vendor'),script,str(ROOT/'tools'/script))
        started=time.monotonic()
        with (out/(script+'.stdout.log')).open('w',encoding='utf-8') as stdout,(out/(script+'.stderr.log')).open('w',encoding='utf-8') as stderr:
            run=subprocess.run([sys.executable,'-c',code],cwd=str(ROOT),env=env,stdout=stdout,stderr=stderr,
                creationflags=no_console_creationflags())
        records.append({'script':script,'exit_code':run.returncode,'seconds':time.monotonic()-started,
            'runtime_note':'Qt offscreen; host Qt lacks horizontalAdvance, test-only compatibility alias; no GUI code changed.'})
        (out/'summary.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
        print(script,run.returncode,flush=True)
