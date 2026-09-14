# First Import Without an Open Project

## Behavior

- Users can start with Import Tree or Import Range Matrix from the empty workspace.
- The selected file is validated before asking for a project. The project name is
  suggested from the filename; the location is the remembered project parent.
- Create and Import creates the project, stores the input, opens the project and
  displays the imported data. The file does not need to be selected again.
- Cancel leaves no new project or imported data. Invalid files fail before project
  creation. A failed first-file copy/save leaves no empty project and can be retried.
- Imports into an existing project retain their existing behavior.
- Trait datasets and tree sets use the same first-import rule. Folder imports
  confirm all selected inputs together, not once per file.
- Spatial Data Manager prompts after parsing the first occurrence/area input,
  before adopting it. Spatial project bundles and the region builder use the same
  rule. Cancellation preserves the previous spatial data and reports no success.
- No persistent unnamed projects, separate projectless analysis mode, scientific
  parameter changes or format changes were introduced.

## Verification

Run with the repository's RASP Python environment and a fresh output folder:

```powershell
python -B tools/run_first_import_project_checks.py --workdir D:/RASP-tests/first-import
python -B tools/run_new_project_checks.py --workdir D:/RASP-tests/new-project
python -B tools/run_analysis_flow_checks.py --workdir D:/RASP-tests/analysis-flow
```

The shown Qt tests exercise the real event loop and widgets. The first tree import
uses the actual file picker; most other file choices are supplied by the test.
Spatial parsers run in real workers. Write failures are injected deliberately.
All inputs copied for testing, settings, projects, logs and screenshots stay under
the specified output folder. Bytecode generation should be disabled for imports.

Verified on 2026-09-10: 10 first-import check groups, 8 New Project groups and 7
analysis-flow groups, including three real small DEC runs in total and first
import/navigation with the 1534-taxon tree (without rerunning a large analysis).
The 10 first-import groups also passed at 150% display scale. The independent
final diff review found no actionable issues.
Evidence: `D:/Temp1/RASP5_First_Import_20260910/`.

These checks use current source code, not a rebuilt release executable.
