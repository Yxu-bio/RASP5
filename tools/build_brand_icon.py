"""Encode the approved PNG as multi-resolution Windows/Qt icons; no artwork edits."""
import json
import hashlib
from pathlib import Path

from PIL import Image


def main():
    folder = Path(__file__).resolve().parents[1] / "resources" / "branding"
    source = folder / "rasp5-source.png"
    image = Image.open(str(source)).convert("RGBA")
    if image.width != image.height or image.getextrema()[3][0] != 0:
        raise ValueError("The approved source must be square and have transparent corners.")
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    image.save(str(folder / "rasp5.ico"), sizes=[(s, s) for s in sizes])
    (folder / "manifest.json").write_text(json.dumps({
        "design": "Approved R monogram with binary trait-reconstruction tree",
        "approved_on": "2026-11-16", "source": source.name,
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "icon": "rasp5.ico", "sizes": sizes,
        "icon_sha256": hashlib.sha256((folder / "rasp5.ico").read_bytes()).hexdigest(),
    }, indent=2) + "\n", encoding="utf-8")
    print("Built rasp5.ico: " + ", ".join(map(str, sizes)))


if __name__ == "__main__":
    main()
