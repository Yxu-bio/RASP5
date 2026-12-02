# Project data imports

An import registers a persistent project object. Selecting an input references an object in an analysis draft. Neither operation starts an analysis.

| Entry | Decision | Destination |
| --- | --- | --- |
| Data > Import Files, project sidebar, or a data-file drop | Use the native file picker for commands; drops already supply paths. Ask for interpretation only when necessary. | Current project, last imported data object selected. Existing analysis inputs remain unchanged. |
| Data > Import by Type | The command supplies the role. Validate the selected file for that role. | Current project. |
| Data > Import Data Folder | Scan the directory and resolve candidate inputs. | Current project. |
| New Analysis > an input field | Select an existing project object, or use Add from File in that row. The field supplies the role. | Same draft, imported object selected in that field. |

- Do not guess whether a table represents ranges or traits. Never take the first posterior tree as a reference tree. Generic multi-tree import distinguishes a tree set from individual project trees.
- A cancelled picker changes nothing. Cancelling an analysis discards the draft but keeps registered data. A batch interpretation error keeps the other file choices available for correction.
- Remember import directories per project, independently of export and project-opening locations. Opening a project is not an import side effect.
- Folder scanning and spatial imports can require their own settings. Do not introduce those steps into ordinary tree and table imports.

See the [worked project tutorial](tutorials/zh-CN/02-projects.md).
