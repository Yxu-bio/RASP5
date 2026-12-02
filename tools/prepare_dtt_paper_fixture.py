"""Read the published XLSX without modifying it; prepare D: smoke-test inputs."""
import argparse
import csv
from pathlib import Path
import shutil
import openpyxl


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    work = Path(args.workdir).resolve()
    if work.drive.upper() != "D:":
        parser.error("Use a dedicated D: test directory.")
    work.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).resolve().parents[1] / "runs/source_data"
    workbook = openpyxl.load_workbook(source / "Data_S1_auxiliary_supplementary_data_and_data_description.xlsx",
                                     read_only=True, data_only=True)
    rows = workbook["Dataset"].iter_rows(min_row=3, values_only=True)
    with (work / "observed_skull_length.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Name", "Skull length (mm)"])
        count = 0
        for row in rows:
            if row[0] and isinstance(row[3], (int, float)) and row[3] > 0:
                writer.writerow([row[0], row[3]])
                count += 1
    workbook.close()
    tree_dir = source / "sup_result/sup_result/Bodysize/bodysize_subtrees/Topology1"
    for index in (1, 2):
        shutil.copyfile(str(tree_dir / ("Tone_%dbs.nex" % index)), str(work / ("tree_%d.nex" % index)))
    print("Prepared %d observed positive skull lengths and two published dated trees." % count)


if __name__ == "__main__":
    main()
