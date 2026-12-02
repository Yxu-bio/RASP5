"""Offline source-integrity and input-normalization tests for real Weave data."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import zlib

from prepare_weave_real_data import phylip
from weave_public_data import RemoteZipFile, checked_existing, member_target


class InputChecks(unittest.TestCase):
    def test_literal_states_and_rejections(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"traits.data"
            path.write_text("2 2 (F T)\na 10\nb 01", encoding="utf-8")
            labels, values = phylip(path)
            self.assertEqual(labels, ["F", "T"])
            self.assertEqual(values, {"a": "10", "b": "01"})
            for text in ("", "2 2 (F F)\na 10\nb 01", "2 2 (F T)\na 10\na 01",
                         "2 2 (F T)\na 1?\nb 01", "3 2 (F T)\na 10\nb 01"):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    phylip(path)

    def test_cached_source_and_path_safety(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = member_target(root, "nested/source.txt")
            path.parent.mkdir(parents=True)
            path.write_bytes(b"verified original")
            member = zipfile.ZipInfo("nested/source.txt")
            member.file_size, member.CRC = path.stat().st_size, zlib.crc32(path.read_bytes()) & 0xffffffff
            receipt = {"files": [dict(member=member.filename, bytes=member.file_size,
                                     sha256=hashlib.sha256(path.read_bytes()).hexdigest())]}
            checked_existing(path, member, receipt)
            with self.assertRaises(ValueError):
                checked_existing(path, member, {"files": []})
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                checked_existing(path, member, receipt)
            for name in ("../../escape.txt", str(root/"outside.txt")):
                with self.assertRaises(ValueError):
                    member_target(root, name)

    def test_http_range_and_cache(self):
        data = bytes(range(256))*1000
        def response(request, timeout):
            lo, hi = (int(x) for x in request.get_header("Range").split("=")[1].split("-"))
            stream = io.BytesIO(data[lo:hi+1])
            stream.status = 206
            stream.headers = {"Content-Range": "bytes %d-%d/%d" % (lo, hi, len(data))}
            return stream
        with patch("urllib.request.urlopen", side_effect=response) as opened:
            remote = RemoteZipFile("https://example.invalid/fixture.zip", len(data))
            self.assertEqual(remote.read(10), data[:10])
            remote.seek(5)
            self.assertEqual(remote.read(20), data[5:25])
            self.assertEqual(opened.call_count, 1)
            remote.seek(-17, 2)
            self.assertEqual(remote.read(), data[-17:])
            self.assertEqual(remote.read(10), b"")
        for status, headers, content in ((200, {}, b"abc"),
                                        (206, {"Content-Range": "bytes 0-2/3"}, b"a")):
            stream = io.BytesIO(content)
            stream.status, stream.headers = status, headers
            with patch("urllib.request.urlopen", return_value=stream):
                with self.assertRaises(ValueError):
                    RemoteZipFile("https://example.invalid/a", 3).read()


def audit_sources(root):
    source = root/"sources/tetrapods"
    receipt = json.loads((source/"receipt.json").read_text(encoding="utf-8"))
    index = {r["name"]: r for r in json.loads((source/"archive-index.json").read_text(encoding="utf-8"))}
    for row in receipt["files"]:
        item = index[row["member"]]
        member = zipfile.ZipInfo(row["member"])
        member.file_size, member.CRC = item["size"], item["crc32"]
        checked_existing(member_target(source, member.filename), member, receipt)
    plant = root/"sources/cirsium"
    plant_receipt = json.loads((plant/"receipt.json").read_text(encoding="utf-8"))
    for row in plant_receipt["files"]:
        assert hashlib.sha256((plant/row["path"]).read_bytes()).hexdigest() == row["sha256"]
    catalog = json.loads((root/"catalog.json").read_text(encoding="utf-8"))
    assert len({r["id"] for r in catalog}) == len(catalog)
    for record in catalog:
        for name, expected in record["normalized_sha256"].items():
            path = Path(record["prepared_directory"])/name
            assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
        areas, original = phylip(Path(record["range_source"]))
        with (Path(record["prepared_directory"])/"ranges.csv").open(encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        assert rows[0][1:] == areas
        for row in rows[1:]:
            assert "".join(row[1:]) == original[row[0]]
        assert len(rows)-1 == record["tips"]
    return dict(status="passed", tetrapod_source_files=len(receipt["files"]),
                plant_source_files=len(plant_receipt["files"]), catalog_variants=len(catalog),
                ready_variants=sum(r["status"] == "ready" for r in catalog),
                geography_roundtrips=len(catalog), root=str(root))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    args = parser.parse_args()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(InputChecks))
    if not result.wasSuccessful():
        return 1
    root = Path(args.root).resolve()
    report = audit_sources(root)
    report["unit_tests"] = result.testsRun
    (root/"source-integrity-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
