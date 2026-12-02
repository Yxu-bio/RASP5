"""Fetch small public inputs from a large ZIP without downloading its results."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import time
import urllib.request
import zipfile
import zlib


class RemoteZipFile(io.RawIOBase):
    def __init__(self, url, size):
        self.url, self.size, self.position = url, size, 0
        self.downloaded = 0
        self.cache = []

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self.position = offset + (0 if whence == 0 else self.position if whence == 1 else self.size)
        if self.position < 0:
            raise ValueError("Negative seek")
        return self.position

    def read(self, length=-1):
        start = self.position
        end = self.size if length < 0 else min(self.size, start + length)
        if start >= end:
            return b""
        for lo, hi, data in self.cache:
            if lo <= start and end <= hi:
                self.position = end
                return data[start-lo:end-lo]
        hi = min(self.size, max(end, start + 65536))
        request = urllib.request.Request(self.url, headers={"Range": "bytes=%d-%d" % (start, hi-1),
                                                          "User-Agent": "RASP5-public-data-validation"})
        with urllib.request.urlopen(request, timeout=90) as response:
            expected = "bytes %d-%d/%d" % (start, hi-1, self.size)
            if response.status != 206 or response.headers.get("Content-Range") != expected:
                raise ValueError("Server did not honor byte range: " + str(response.headers))
            data = response.read(hi-start+1)
        if len(data) != hi-start:
            raise ValueError("Truncated range response")
        self.downloaded += len(data)
        self.cache.append((start, hi, data))
        self.cache = self.cache[-4:]
        self.position = end
        return data[:end-start]


def checked_existing(path, member, receipt):
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    entry = next((row for row in receipt["files"] if row["member"] == member.filename), None)
    if (len(data) != member.file_size or zlib.crc32(data) & 0xffffffff != member.CRC
            or entry is None or entry["bytes"] != len(data) or entry["sha256"] != sha):
        raise ValueError("Existing input has no matching verified receipt: " + member.filename)


def member_target(root, name):
    inputs = (root / "inputs").resolve()
    target = (inputs / name).resolve()
    if inputs not in target.parents:
        raise ValueError("Unsafe archive path")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--extract", nargs="*", default=[])
    parser.add_argument("--pattern", default="")
    args = parser.parse_args()
    root = Path(args.output).resolve()
    root.mkdir(parents=True, exist_ok=True)
    metadata_path = root / "figshare-21897003.json"
    if not metadata_path.exists():
        with urllib.request.urlopen("https://api.figshare.com/v2/articles/21897003", timeout=60) as response:
            metadata_path.write_bytes(response.read())
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    entry = next(f for f in metadata["files"] if f["id"] == 40183348)
    remote = RemoteZipFile(entry["download_url"], entry["size"])
    receipt_path = root / "receipt.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.exists() else {
        "source": metadata["doi"], "license": metadata["license"], "files": []}
    with zipfile.ZipFile(remote) as archive:
        listing = [dict(name=f.filename, size=f.file_size, compressed=f.compress_size, crc32=f.CRC)
                   for f in archive.infolist()]
        (root / "archive-index.json").write_text(json.dumps(listing, indent=2), encoding="utf-8")
        selected = [f for f in archive.infolist() if not f.is_dir() and
                    (any(f.filename.startswith(prefix) for prefix in args.extract) or
                     (args.pattern and re.search(args.pattern, f.filename)))]
        if sum(f.file_size for f in selected) > 100000000:
            raise ValueError("Selection exceeds 100 MB safety limit; narrow input prefixes")
        for f in selected:
            target = member_target(root, f.filename)
            if target.exists():
                checked_existing(target, f, receipt)
                continue
            data = archive.read(f)  # zipfile verifies each selected member's CRC.
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            receipt["files"].append(dict(member=f.filename, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()))
            receipt["retrieved_unix"] = int(time.time())
            receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
            print("FETCH " + f.filename, flush=True)
    print("INDEX %d members; downloaded %d bytes" % (len(listing), remote.downloaded), flush=True)


if __name__ == "__main__":
    main()
