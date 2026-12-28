"""Pack the original Python renderer, its fitted parameters and the web font."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo
import zlib

from fontTools.merge import Merger
from fontTools.ttLib import TTFont

from tools.rust_assets import OUT as FONTS
from tools.web_assets import FONT, ROOT

OUT = ROOT / ".work/original"
MODULES = (
    "__init__", "decay", "engine", "impact", "layers", "letters", "material",
    "optics", "paint", "prism", "profile", "rays", "smalltype", "spark", "stars", "timeline",
)
ASSETS = (
    "caption.png", "subtitle.png", "facets.json", "glass.json", "glints.json",
    "profiles.npy", "lightfield.npy", "prism.npz", "impact.npz", "decay.npz", "stars.npz",
)


def web_font():
    # Pillow needs a single face to set a line containing both Latin and CJK.
    sources = [
        BytesIO(zlib.decompress((FONTS / name).read_bytes()))
        for name in ("latin.z", "serif.bin")
    ]
    face = Merger().merge(sources)
    face.recalcTimestamp = False
    head = TTFont(sources[0])["head"]
    face["head"].created, face["head"].modified = head.created, head.modified
    buf = BytesIO()
    face.save(buf)
    return buf.getvalue()


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        def add(name, data):
            compression = ZIP_STORED if name.endswith((".npz", ".png")) else ZIP_DEFLATED
            info = ZipInfo(name)
            info.create_system = 3
            archive.writestr(info, data, compress_type=compression, compresslevel=9)

        add("original.py", (ROOT / "web/original.py").read_bytes())
        for module in MODULES:
            source = f"bossfx/{module}.py"
            add(source, (ROOT / source).read_bytes())
        for name in ASSETS:
            add("assets/" + name, (ROOT / "assets" / name).read_bytes())
        add("assets/serif.ttf", web_font())
        add("assets/OFL.txt", (FONT / "LICENSE").read_bytes())

    target = OUT / "engine.zip"
    if not target.exists() or target.read_bytes() != buf.getvalue():
        target.write_bytes(buf.getvalue())


if __name__ == "__main__":
    build()
