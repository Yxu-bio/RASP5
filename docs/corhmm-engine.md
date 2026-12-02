# Bundled corHMM

The only runtime is the author's unmodified [corHMM 2.10.5 source at
03a93238](https://github.com/thej022214/corHMM/tree/03a93238fb5a72dc3c70fb4157327436fb2b20ce).
The private Windows R 4.5.3 library also contains RTMB 2.0, TMB 1.9.25,
RcppEigen 0.3.4.0.2 and lhs 1.3.0 in addition to its pre-existing dependencies.
Do not install to the user's R library, overlay locally patched R sources, or
use an earlier engine ZIP with the new application.

## Reinstall for development

In a clean checkout of the author repository on D:, verify both
`git rev-parse HEAD` (full SHA above) and `git status --porcelain` (empty).
Install the listed Windows R 4.5 dependencies in the RASP private
`engines/R/site-library` first. In PowerShell, from the RASP root:

```powershell
$lib = (Resolve-Path engines/R/site-library).Path
$env:R_LIBS = $env:R_LIBS_SITE = $env:R_LIBS_USER = $lib
# Use existing private scratch/source directories on the build drive.
$env:TEMP = $env:TMP = $env:TMPDIR = 'D:/corhmm-build/tmp'
& engines/R/bin/R.exe CMD INSTALL "--library=$lib" 'D:/corhmm-build/source'
if ($LASTEXITCODE -ne 0) { throw 'corHMM installation failed' }
& engines/R/bin/Rscript.exe --vanilla -e "library(corHMM); stopifnot(packageVersion('corHMM')=='2.10.5'); print(find.package('corHMM'))"
& engines/R/bin/Rscript.exe --vanilla tools/corhmm_native_engine_checks.R D:/corhmm-build/native-check
```

Use a fresh test directory. A deliberately rebuilt library must be revalidated
before updating the release fingerprint. RASP records the hashes of the actual
package code and selected native fit. Archived scripts are evidence, not
executable adapters. Viewing completed results needs no R runtime. Starting
new histories requires a fit from the current engine and never runs an optimizer.
