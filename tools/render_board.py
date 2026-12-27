#!/usr/bin/env python3
"""The board as it will look, ray-traced, for README.md: docs/images/render_*.jpg.

    python3 tools/render_board.py                 every view of VIEWS (tools/render_blender.py) at full size
    python3 tools/render_board.py --quick hero    the views named, small and coarse, into build/figures, to look at while changing something
    python3 tools/render_board.py --keep ...      with the files of the run before: only the light, the camera or the size changed

1. A copy of the board in build/figures gets KiCad's own model for every part, or that of another part with the same body (ALIKE). hardware/ is not touched.
   KiCad exports the parts as glTF, and plots copper, mask openings and lettering, which become one picture a side.
2. The firmware's simulated board (firmware/test) is given the commands of SHOW. The lit LEDs of the pictures are what it then drives them with, and the routes
   that glow are the copper between the switches that its `trace` names. Nothing of that is painted by hand.
3. Blender (4.2 or later, Cycles on the processor; tools/render_blender.py) puts it together and renders: a slab with the real outline and holes, the SMA jacks
   drawn from Amphenol's drawing 132322 with their thread, the LEDs, and the printed case from mech/*.stl.
Needs KiCad 10, Blender, Pillow ($BENCHRF_EM's Python), and Intel's Open Image Denoise, which Debian's Blender lacks:
    python3 -m venv build/figures/oidn && build/figures/oidn/bin/pip install oidn numpy pillow
The bodies are for the pictures only; mfg/footprint_check.py is what checks a part against its land. After ECP5-white-rabbit's tools of the same names.
"""
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(ROOT, "gen"), os.path.join(ROOT, "firmware", "test")]
import board_info as BI                                                 # noqa: E402
import kienv                                                            # noqa: E402
import rfplan as RP                                                     # noqa: E402
import stack as ST                                                      # noqa: E402
from sexp import parse, kids, kid, val                                  # noqa: E402

EM = os.environ.get("BENCHRF_EM") or os.path.expanduser("~/.local/micromamba/envs/em/bin/python")
WORK, OUT = os.path.join(ROOT, "build", "figures"), os.path.join(ROOT, "docs", "images")
CLEAN = os.path.join(WORK, "oidn", "bin", "python")
SHOW = (":ROUTe 1,B3", ":ROUTe 2,B6", ":ROUTe 3,B1", ":ROUTe 4,B8")     # README.md shows these lines beside the picture: main() compares them
MIDDLE, DOTS = (150.0, 97.0), 42                                        # the board's middle on KiCad's page (gen/board.py), and dots a mm of its faces
GROUPS = {"parts_chips": "U*,Y*,D*,L*,J*,SW*", "parts_r": "R*", "parts_c": "C*"}
P = "Package_DFN_QFN.3dshapes/"
ALIKE = {"TQFN-32-1EP_5x5mm_P0.5mm_EP3.1x3.1mm": P + "QFN-32-1EP_5x5mm_P0.5mm_EP3.3x3.3mm.step", "RP2350A_QFN-60_7x7mm_P0.4mm_RPi": P + "QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm.step",
         "Infineon_TSLP-2-20": "Diode_SMD.3dshapes/D_SOD-882.step", "L_Abracon_AOTA-B201610_RPi": "Inductor_SMD.3dshapes/L_Wuerth_PMFI-201610.step",
         "USB_C_Receptacle_HRO_TYPE-C-31-M-12": "Connector_USB.3dshapes/USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal.step"}
DRAWN = ("SMA_EndLaunch", "LED_WS2812B", "DHVQFN-16", "Oscillator_SMD_SiT", "Nexperia_DSN0603")      # by tools/render_blender.py: KiCad has none of these bodies

INSIDE = """
import json, pcbnew, sys
job = json.load(open(sys.argv[1])); b = pcbnew.LoadBoard(job["board"]); mm = pcbnew.ToMM; out = {"parts": [], "holes": []}
for f in b.GetFootprints():
    kind, at = str(f.GetFPID().GetLibItemName()), f.GetPosition()
    out["parts"].append((f.GetReference(), kind, mm(at.x), mm(at.y), f.GetOrientationDegrees()))
    out["holes"] += [(mm(p.GetPosition().x), mm(p.GetPosition().y), mm(p.GetDrillSize().x), mm(p.GetDrillSize().y), p.GetOrientationDegrees()) for p in f.Pads() if p.GetDrillSize().x >= pcbnew.FromMM(0.5)]
    if kind in job["alike"] or kind.startswith(tuple(job["drawn"])):
        f.Models().clear()
    if kind in job["alike"]:
        m = pcbnew.FP_3DMODEL(); m.m_Filename = job["stock"] + "/" + job["alike"][kind]; m.m_Show = True; f.Models().append(m)
b.Save(job["out"]); json.dump(out, open(job["said"], "w")); print("DONE")
"""


def inside():
    """The copy of the board with other models, and where every part and hole is."""
    said, job = os.path.join(WORK, "parts.json"), os.path.join(WORK, "job.json")
    json.dump(dict(board=BI.PCB, out=os.path.join(WORK, "render.kicad_pcb"), said=said, alike=ALIKE, drawn=DRAWN, stock=os.path.join(kienv.share(), "3dmodels")), open(job, "w"))
    r = subprocess.run(["nice"] + kienv.python() + ["-c", INSIDE, job], text=True, capture_output=True)
    if "DONE" not in r.stdout:
        raise SystemExit("KiCad's Python: " + r.stderr[-800:])
    return json.load(open(said))


def simulated():
    """What the simulated board does when it is sent SHOW: ({LED: 0xRRGGBB at full scale}, [(colour, nets of the route)], the replies in words)."""
    import circuit as CI
    from simboard import Board
    c = CI.build()
    pins = lambda ref: {q.name: str(q.num) for q in c.parts[ref].type.pins}                                  # noqa: E731
    with Board() as b:
        for line in SHOW:
            b.do(line)
        b.side("advance 0.2")
        leds = b.state()["leds"]
        routes = []
        for line in SHOW:
            i, port = line.split()[1].split(",")
            way, end = b.side("trace I" + i)["trace"].split(" > ")
            assert end == port, (line, way, end)
            nets = {CI.JACK_NETS["I" + i][0], CI.JACK_NETS[port][0], CI.JACK_NETS["I" + i][1], CI.JACK_NETS[port][1]}
            for hop in way.split():
                sw, throw = hop.split(".")
                ref = CI.REF[sw]
                nets |= {c.parts[ref].net[pins(ref)[throw]], c.parts[ref].net[pins(ref)["RFC"]]}
            routes.append(("I" + i, nets, "%s: %s > %s" % (line, way, end)))
    colour = {}
    for k, name in enumerate(CI.LED_ORDER):                                                                   # on the wire green comes first, then red, then blue
        g, r, bl = leds[k] >> 16 & 255, leds[k] >> 8 & 255, leds[k] & 255
        top = max(g, r, bl)
        colour[name] = tuple(v / top for v in (r, g, bl)) if top else None
    refs = {"D%d" % (101 + k): colour[name] for k, name in enumerate(CI.LED_ORDER)}
    return refs, [(colour[j], n, w) for j, n, w in routes]


PAINT = """
import json, sys
from PIL import Image, ImageDraw
job = json.load(open(sys.argv[1])); im = Image.new("RGB", job["size"]); d = ImageDraw.Draw(im); k = job["dots"]
for layer in (0, 1):                                     # what runs on the far side first, and dimmer
    for col, top, w, pts in job["lines"]:
        if top == layer:
            c = tuple(int(255 * v * (1 if top else 0.30)) for v in col); r = w * k / 2; q = [(x * k, y * k) for x, y in pts]
            d.line(q, fill=c, width=int(2 * r))
            for x, y in q: d.ellipse((x - r, y - r, x + r, y + r), fill=c)
im.save(sys.argv[2])
"""


def paint(routes):
    """The copper of the routes, each in its instrument's colour, as a picture that lies on the board's top. The lines are drawn 0.8 mm wide, not 0.32, to be seen."""
    doc = parse(open(BI.PCB, encoding="utf-8").read())[0]
    names, lines, x0, y0 = {val(n, 1): val(n, 2) for n in kids(doc, "net")}, [], MIDDLE[0] - RP.W / 2, MIDDLE[1] - RP.H / 2
    xy = lambda n: (float(val(n, 1)) - x0, float(val(n, 2)) - y0)                                             # noqa: E731
    found = set()
    for s in kids(doc, "segment"):
        net = names.get(val(kid(s, "net"), 1), val(kid(s, "net"), 1)).lstrip("/")
        for col, nets, _ in routes:
            if net in nets:
                found.add(net)
                lines.append((col, int(val(kid(s, "layer"), 1) == "F.Cu"), 0.8, (xy(kid(s, "start")), xy(kid(s, "end")))))
    lost = set().union(*[n for _, n, _ in routes]) - found
    if lost:
        raise SystemExit("no copper found for %s" % ", ".join(sorted(lost)))
    job = os.path.join(WORK, "paint.json")
    json.dump(dict(size=(int(RP.W * DOTS / 2), int(RP.H * DOTS / 2)), dots=DOTS / 2, lines=lines), open(job, "w"))
    subprocess.check_call([EM, "-c", PAINT, job, os.path.join(WORK, "routes.png")])


def export(name):
    """One group of parts as a glTF file; kicad-cli says little when a model fails, so its words are kept."""
    out, t, own = os.path.join(WORK, name + ".glb"), time.time(), os.path.join(WORK, "tmp_" + name)
    mine = os.path.join(own, name + ".glb")
    os.makedirs(own, exist_ok=True)                                                                            # it writes a temporary file of a fixed name beside its output: two at once would spoil each other
    r = subprocess.run(["nice"] + kienv.cli() + ["pcb", "export", "glb", "--force", "--user-origin", "%gx%gmm" % MIDDLE, "--no-board-body", "--component-filter", GROUPS[name],
                        "-o", mine, os.path.join(WORK, "render.kicad_pcb")], text=True, capture_output=True, env=dict(os.environ, TMPDIR=own))
    open(os.path.join(WORK, name + ".log"), "w").write(r.stdout + r.stderr)
    if r.returncode or not os.path.exists(mine):
        raise SystemExit("%s: %s" % (name, (r.stdout + r.stderr)[-500:]))
    os.replace(mine, out)
    return "%s.glb %.0f MB in %.0f s" % (name, os.path.getsize(out) / 1e6, time.time() - t)


JOIN = """
import sys
from PIL import Image, ImageOps
w, out = sys.argv[1], sys.argv[2]
Image.merge("RGB", [ImageOps.invert(Image.open("%s/%s.png" % (w, n)).convert("L")) for n in sys.argv[3:6]]).save(out, compress_level=1)
"""


def face(side):
    """One picture of a side, as seen from above through the board: red where the mask is open, green the lettering, blue the copper."""
    t, names = time.time(), ["%s.%s" % (side, n) for n in ("Mask", "Silkscreen", "Cu")]

    def plot(n):
        pdf = os.path.join(WORK, n + ".pdf")
        kienv.run_cli(["pcb", "export", "pdf", "--mode-single", "--black-and-white", "--drill-shape-opt", "0", "--subtract-soldermask", "-l", n, "-o", pdf, BI.PCB])
        x, y = (int((m - s / 2) * DOTS) for m, s in zip(MIDDLE, (RP.W, RP.H)))
        subprocess.check_call(["nice", "pdftoppm", "-r", "%g" % (DOTS * 25.4), "-x", str(x), "-y", str(y), "-W", str(int(RP.W * DOTS)), "-H", str(int(RP.H * DOTS)), "-gray", "-png", "-singlefile", pdf, pdf[:-4]])
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(plot, names))
    subprocess.check_call(["nice", EM, "-c", JOIN, WORK, os.path.join(WORK, "face_%s.png" % side[0])] + names)
    return "face_%s.png in %.0f s" % (side[0], time.time() - t)


FINISH = """
import sys, numpy as np
from PIL import Image
a = np.ascontiguousarray(np.asarray(Image.open(sys.argv[1]).convert("RGB"), dtype=np.float32) / 255); out = np.zeros_like(a)
import oidn
d = oidn.NewDevice(); oidn.CommitDevice(d); f = oidn.NewFilter(d, "RT")
oidn.SetSharedFilterImage(f, "color", a, oidn.FORMAT_FLOAT3, a.shape[1], a.shape[0]); oidn.SetSharedFilterImage(f, "output", out, oidn.FORMAT_FLOAT3, a.shape[1], a.shape[0])
oidn.CommitFilter(f); oidn.ExecuteFilter(f)
im = Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype("uint8"))
im.save(sys.argv[2], **(dict(quality=88, optimize=True, progressive=True) if sys.argv[2].endswith("jpg") else {}))
"""


def prepare():
    said = inside()
    leds, routes = simulated()
    print("\n".join("   " + w for _, _, w in routes))
    here = lambda x, y: (x - MIDDLE[0], MIDDLE[1] - y)                                                        # noqa: E731
    scene = dict(size=(RP.W, RP.H), thick=ST.THICKNESS, jacks=[], leds=[], blocks=[], usb=None, holes=[(*here(x, y), a, b, t) for x, y, a, b, t in said["holes"]])
    for ref, kind, x, y, turn in said["parts"]:
        x, y = here(x, y)
        if kind.startswith("SMA_EndLaunch"):
            scene["jacks"].append((x, y, turn))
        elif kind.startswith("LED_WS2812B"):
            scene["leds"].append((x, y, turn, leds[ref]))
        elif kind.startswith(DRAWN):
            scene["blocks"].append((x, y, turn, *((2.5, 3.5, 0.95) if kind.startswith("DHVQFN") else (3.2, 2.5, 0.75) if kind.startswith("Osc") else (0.6, 0.3, 0.3))))
        elif kind.startswith("USB_C"):
            scene["usb"] = (ref, x, y)
    assert (len(scene["jacks"]), len(scene["leds"])) == (24, 23), scene
    json.dump(scene, open(os.path.join(WORK, "scene.json"), "w"))
    with ThreadPoolExecutor(6) as pool:
        jobs = [pool.submit(paint, routes)] + [pool.submit(face, s) for s in ("F", "B")] + [pool.submit(export, k) for k in GROUPS]
        for j in jobs:
            print("   " + (j.result() or "routes.png"))


def main(argv):
    quick, keep, want = "--quick" in argv, "--keep" in argv, [a for a in argv if not a.startswith("--")]
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    if not os.path.exists(CLEAN):
        raise SystemExit("no denoiser: see the head of this file")
    if not keep:
        prepare()
    import render_blender

    def shoot(v):
        t = time.time()
        r = subprocess.run(["nice", "blender", "-b", "-t", "8", "--factory-startup", "-P", os.path.join(HERE, "render_blender.py"), "--", v, "quick" if quick else "full", WORK, os.path.join(ROOT, "mech")],
                           text=True, capture_output=True)
        open(os.path.join(WORK, "blender_%s.log" % v), "w").write(r.stdout + r.stderr)
        png = os.path.join(WORK, "%s%s.png" % (v, "_quick" if quick else ""))
        if "RENDERED" not in r.stdout:
            raise SystemExit("Blender, %s: %s" % (v, (r.stdout + r.stderr)[-1500:]))
        out = png if quick else os.path.join(OUT, "render_%s.jpg" % v)
        subprocess.check_call(["nice", CLEAN, "-c", FINISH, png, out])
        return "%s, %.0f s, %.0f kB" % (os.path.relpath(out, ROOT), time.time() - t, os.path.getsize(out) / 1e3)
    with ThreadPoolExecutor(2) as pool:
        for x in pool.map(shoot, want or list(render_blender.VIEWS)):
            print("   " + x)
    text = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    lost = [line for line in SHOW if line not in text]
    if lost:
        print("README.md does not show the commands that the pictures are of: " + ", ".join(lost))
    return 1 if lost and not quick else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
