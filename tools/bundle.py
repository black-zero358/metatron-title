"""Bundle the source and README previews, excluding full videos, caches and environments."""

from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]


def build():
    dest = ROOT / "output/BossTitle-source.zip"
    dest.parent.mkdir(exist_ok=True)
    scratch = ROOT / ".work"
    scratch.mkdir(exist_ok=True)
    files = [
        ROOT / name
        for name in (
            "render.py",
            "pyproject.toml",
            "uv.lock",
            "README.md",
            "AGENTS.md",
            "index.html",
            ".gitignore",
            "viewer/player.css",
            "viewer/player.js",
        )
    ]
    for folder in ("bossfx", "tools", "tests"):
        files.extend((ROOT / folder).glob("*.py"))
    files.extend(
        f
        for f in (ROOT / "docs/media").iterdir()
        if f.is_file() and f.suffix in {".png", ".jpg", ".webp"}
    )
    for folder in ("docs", "assets"):
        files.extend(
            f
            for f in (ROOT / folder).iterdir()
            if f.is_file() and f.suffix in {".csv", ".json", ".png", ".npy", ".npz", ".svg", ".md"}
        )
    files = sorted(files)
    with TemporaryDirectory(dir=scratch) as tmp:
        path = Path(tmp) / dest.name
        with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=8) as output:
            for f in files:
                output.write(f, f.relative_to(ROOT).as_posix())
        with ZipFile(path) as z:
            assert z.testzip() is None
            assert len(z.namelist()) == len(files)
            for f in files:
                assert z.read(f.relative_to(ROOT).as_posix()) == f.read_bytes()
        path.replace(dest)
    print(dest, len(files), "files", dest.stat().st_size, "bytes")


if __name__ == "__main__":
    build()
