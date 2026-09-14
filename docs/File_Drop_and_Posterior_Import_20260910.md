# File Drops and Single-Tree Input Validation

## File Drops

Drop local files onto the main RASP5 window, including its project navigation,
workspace and matrix viewport. Drops copy/import data; they never move source files.

- Single-tree files use the existing tree importer.
- Tables offer Range matrix / Trait dataset; CSV/TSV also offer Occurrences.
  Coordinate column names suggest Occurrences, but the choice remains explicit.
- Multiple files share an Import Files confirmation table, with an optional Skip
  per file. A new project is confirmed once for the selected ordinary inputs.
- Occurrence and area files open Spatial Data Manager and use its asynchronous
  parsers. A cancelled first project stops the remaining spatial queue.
- A project folder or `rasp5-project.json` opens that project. A data folder uses
  the existing folder importer. Drop folders separately from individual inputs.
- Analysis-in-progress, modal/busy, remote URL and move-only drops are rejected.
- Unknown file formats are reported, not silently ignored or executed.

Successful imports remain saved if a later file fails; the import stops and reports
the error. Mixed ordinary/spatial imports are not an all-or-nothing transaction.

## Posterior File Bug

The reported `Ponerinae_all_posteriors_phylogeny_1534t.tree` is 85,284,667 bytes
and contains 1000 Newick tree records, each with 1534 tips. It is not one large tree.

A bounded reproduction used the real GUI import entry and intercepted the renderer:
the old reader handed all 1000 records to the single-tree parser. Parsing just two
real records with ETE produced one 3068-tip object rather than rejecting the input.
The complete 1000-record render was deliberately not attempted.

The single-tree reader now checks Newick record boundaries before rendering and
rejects multiple records, including multi-tree NEXUS inputs. It does not silently
take the first tree. Newick scanning stops at the second record, keeping this error
path small even for the 81 MB file. Quotes and comments do not count as separators.

Use `Ponerinae_phylogeny_MCC_1534t.tree` to view the single MCC tree. The existing
tree-set importer still requires NEXUS; this change does not add a multi-Newick
posterior analysis pipeline or alter scientific analysis defaults.

## Checks

Tests send Qt drag/drop events to shown widgets; this is not a Windows Explorer
mouse-drag certification. Existing parsers and spatial workers run normally.

```powershell
python -B tools/run_file_drop_checks.py --workdir D:/RASP-tests/drop
python -B tools/run_posterior_import_checks.py --workdir D:/RASP-tests/posterior
python -B tools/run_first_import_project_checks.py --workdir D:/RASP-tests/first-import
python -B tools/run_analysis_flow_checks.py --workdir D:/RASP-tests/analysis-flow
```

All generated evidence is under `D:/Temp1/RASP5_Drop_Import_20260910/`.
The posterior guard completed in about 0.1 seconds on this machine. The tests also
cover genuine 1534-tip MCC import, cancellation, duplicates, ambiguous table types,
small import dialog size, project reopening and nested spatial/project dialogs.
Final checks passed: 10 drag/drop groups and 13 record-boundary cases. The existing
10 first-import groups and 7 analysis-flow groups also passed, including three real
small DEC runs. Independent review identified two further cases, both fixed and
tested: nested NEXUS comments/UTREE commands, and a worker finishing inside the
spatial close confirmation (both Yes and No responses).
Source changes are not yet repackaged into a release executable.
