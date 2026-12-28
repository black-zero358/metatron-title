"""Prepare a self-hosted Pyodide distribution for the original renderer."""

import base64
import gzip
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import which
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".work/runtime/cache"
DIST = ROOT / ".work/runtime/dist"
LOCK = json.loads(Path(__file__).with_name("pyodide-lock.json").read_text("utf-8"))
PART_SIZE = 2_300_000


def cached(name, url, sha256):
    path = CACHE / name
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256:
        return path
    print(f"Downloading {name}", flush=True)
    temp = path.with_suffix(path.suffix + ".part")
    subprocess.run(["curl", "-fsSL", "--retry", "3", "--connect-timeout", "15",
                    "--max-time", "180", "-o", str(temp), url], check=True)
    if hashlib.sha256(temp.read_bytes()).hexdigest() != sha256:
        temp.unlink()
        raise ValueError(f"SHA-256 mismatch for {name}")
    temp.replace(path)
    return path


def split(path):
    data = path.read_bytes()
    if path.suffix == ".wasm":
        data = gzip.compress(data, compresslevel=9, mtime=0)
    parts = []
    for offset in range(0, len(data), PART_SIZE):
        part = data[offset:offset + PART_SIZE]
        digest = hashlib.sha256(part)
        name = f"py-{digest.hexdigest()[:16]}.bin"
        (DIST / name).write_bytes(part)
        integrity = "sha256-" + base64.b64encode(digest.digest()).decode("ascii")
        parts.append({"name": name, "integrity": integrity})
    return parts


def build():
    CACHE.mkdir(parents=True, exist_ok=True)
    DIST.mkdir(parents=True, exist_ok=True)
    rustc = which("rustc") or Path.home() / ".cargo/bin/rustc"
    subprocess.run([
        rustc, "--target", "wasm32-unknown-unknown", "--edition", "2021", "--crate-type", "cdylib",
        "-Copt-level=3", "-Ctarget-feature=+simd128", "-Cpanic=abort", "-Cstrip=symbols",
        ROOT / "tools/matmul.rs", "-o", DIST / "matmul.wasm",
    ], check=True)
    base = LOCK["base"]
    # "index" is the subset of the upstream pyodide-lock.json used at runtime.
    selected = LOCK["index"]["packages"]
    for pkg in selected.values():
        if missing := set(pkg["depends"]) - selected.keys():
            raise ValueError(f"Missing dependencies for {pkg['name']}: {missing}")
    wheels = {pkg["file_name"]: pkg["sha256"] for pkg in selected.values()}
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = [pool.submit(cached, name, base + name, sha)
                for name, sha in (LOCK["files"] | wheels).items()]
        jobs += [pool.submit(cached, name, **spec) for name, spec in LOCK["licenses"].items()]
        for job in jobs:
            job.result()

    parts = {name: split(CACHE / name) for name in ("pyodide.asm.wasm", "python_stdlib.zip", *wheels)}
    # Both the bootstrap and package manager use fetch. Bind it in their shared
    # module scope only, leaving the worker's global fetch untouched.
    module = "\n".join([
        "let fetch",
        "export function useAssetFetch(loader) { fetch = loader }",
        f"export const assets = {json.dumps(parts)}",
        f"export const lock = {json.dumps(LOCK['index'])}",
        (CACHE / "pyodide.asm.js").read_text("utf-8"),
        (CACHE / "pyodide.mjs").read_text("utf-8"),
    ])
    if len(module.encode()) > PART_SIZE:
        raise ValueError("Pyodide bootstrap exceeds the static file limit")
    (DIST / "pyodide.js").write_text(module, encoding="utf-8", newline="\n")
    names = {part["name"] for group in parts.values() for part in group}
    for old in DIST.glob("py-*.bin"):
        if old.name not in names:
            old.unlink()

    notices = [f"{name}\n{spec['url']}\n{(CACHE / name).read_text('utf-8')}"
               for name, spec in LOCK["licenses"].items()]
    for name in wheels:
        with ZipFile(CACHE / name) as wheel:
            docs = dict.fromkeys(wheel.read(p).decode("utf-8") for p in wheel.namelist()
                                 if Path(p).name.startswith("LICENSE"))
            notices.extend([base + name, *docs])
    (DIST / "pyodide-licenses.txt").write_text("\n\n".join(notices), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    build()
