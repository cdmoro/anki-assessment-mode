"""Build the installable Assessment Mode archive."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "anki_exam_mode"
ARCHIVE = ROOT / "dist" / "anki-assessment-mode.ankiaddon"


def build_addon():
    ARCHIVE.parent.mkdir(exist_ok=True)
    with ZipFile(ARCHIVE, "w", compression=ZIP_DEFLATED) as package:
        for path in [*sorted(SOURCE.glob("*.py")), SOURCE / "manifest.json"]:
            package.write(path, path.name)
    print(ARCHIVE.relative_to(ROOT))


if __name__ == "__main__":
    build_addon()
