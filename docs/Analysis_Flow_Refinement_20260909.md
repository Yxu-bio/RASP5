# Analysis Flow Refinement - 2026-09-09

Follow-up to the real-window DEC walkthrough on 2026-09-08. This is a
presentation and interaction change, not an engine or model change.

## Implemented

- The task strip shows the analysis method and start time together with its
  current operation. Open Analysis points to that same analysis.
- Exporting an older analysis binds the task shortcut to that export's source,
  not the most recently executed analysis. Unrelated file operations clear the
  analysis shortcut; switching projects also clears the old task state.
- Starting an analysis selects its run after the initial log is available.
  Later progress and completion preserve any subsequent user selection.
- Empty input drafts show neutral required-input status. Check Matching is
  unavailable until the tree, matrix and relevant columns are selected.
- Input labels distinguish range matrices from trait datasets. Matching reports
  have a bounded height; long reports remain scrollable.
- The shared DEC/S-DEC parameter form keeps Maximum areas, Root age and Workers
  or Threads at the top. State Preview and Time Strata have separate sub-tabs.
  Parameter tables scroll independently instead of forcing a wide outer page.
- The unified DEC window is 940 x 660 initially. At an actual 900 x 650 size,
  the tested four-area form needs no outer horizontal or vertical scrolling,
  and Reset and the main action buttons remain visible.
- The Settings menu names Save Settings and Load Settings explicitly.

## Preserved

Model definitions, numeric defaults, parameter collection, file formats, input
mapping, engine execution, validation and result semantics are unchanged.
Returning to Inputs preserves parameter edits for the same inputs. Changing
inputs still requires confirmation before discarding edited parameters.
Repeating an analysis creates a new record rather than overwriting the old one.

## Verification

Use the repository Python environment, with all test artifacts on D:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
& E:/Anaconda3/envs/RASP/python.exe -B tools/run_analysis_flow_checks.py --workdir D:/Temp1/RASP5_Flow_Check
```

The shown-Qt checks exercise button events and actual DEC execution. File-picker
returns are substituted in this automated suite; it is not a native Windows
file-dialog usability test. Screenshots are actual Qt window renders.

Coverage includes two real 19-taxon DEC runs, source-bound package export,
invalid/empty/duplicate/cancelled imports, parameter retention and reset,
missing-engine feedback, real window dimensions, time-strata control bounds,
trait/tree-set input handoff, and 1534-taxon configuration navigation. A large
1534-taxon analysis is not executed for this UI regression.

The project-workspace regression also checks a real fixed-rate DEC run,
selection isolation, separate failure logs, reopening/moving projects and
large input previews.

## Not Included

Other engines still use their existing configuration handoff. Consolidating
all outer method menus and reorganizing result metadata remain separate work;
this change does not claim the whole GUI migration is finished.
