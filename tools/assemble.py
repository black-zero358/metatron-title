"""Master the three alpha plates, silent previews and optional full-frame wipe."""

from cache import ROOT, START, END, store, read_raw
import argparse
from time import perf_counter
import numpy as np
from contextlib import ExitStack
from bossfx.export import writer, write_png
from bossfx.paint import composite
from bossfx.layers import apply_shade, shade, neutral, separate

DEST = ROOT / "output"
VIDEOS = ["BossTitle", "Caption", "Shade", "Preview", "Compare", "Isolated", "Pair"]
LAYERS = VIDEOS[:3]


def path(name):
    if name == "Pair":
        return ROOT / "viewer" / "Pair.mp4"
    return DEST / (name + (".mov" if name in LAYERS else ".mp4"))


def picture(base, fg, n):
    plate = apply_shade(base, n)
    return composite(plate, fg)


def generate(names=VIDEOS):
    layers = store("layers", 4)
    need_scene = bool({"Preview", "Compare", "Pair"} & set(names))
    if need_scene:
        plates = store("plate", 3)
        src = read_raw()
    tic = perf_counter()
    with ExitStack() as stack:
        outputs = {
            name: stack.enter_context(writer(path(name), 3840 if name == "Pair" else 1920))
            for name in names
        }
        for i, n in enumerate(range(START, END)):
            effect = layers[i]
            if "BossTitle" in outputs or "Isolated" in outputs:
                title = separate(effect, "title")
                if "BossTitle" in outputs:
                    outputs["BossTitle"](title)
                if "Isolated" in outputs:
                    outputs["Isolated"](composite(neutral(), title))
            if "Caption" in outputs:
                outputs["Caption"](separate(effect, "caption"))
            if "Shade" in outputs:
                outputs["Shade"](shade(n))
            if need_scene:
                out = picture(plates[i], effect, n)
                if "Preview" in outputs:
                    outputs["Preview"](out)
                if "Pair" in outputs:
                    outputs["Pair"](np.hstack([src[i], out]))
                if "Compare" in outputs:
                    # Same picture, same timestamp. No independently running clocks.
                    paired = np.vstack([src[i, 390:930], out[390:930]])
                    outputs["Compare"](paired)
                    if n == 135:
                        write_png(DEST / "Still.png", paired)
                if n == 135 and "BossTitle" in outputs:
                    write_png(DEST / "Title.png", title)
            if n % 15 == 0 or n == END - 1:
                print(f"F{n} / {END - 1}  {perf_counter() - tic:.1f}s", flush=True)
    for name in names:
        print(f"{path(name).name}   {path(name).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("names", nargs="*")
    args = p.parse_args()
    if not set(args.names) <= set(VIDEOS):
        p.error(f"选择 {VIDEOS} 中的一个或多个名称")
    generate(args.names or VIDEOS)
