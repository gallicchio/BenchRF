"""Shapes, materials, lights and camera for tools/render_board.py, which runs this inside Blender:

    blender -b -P tools/render_blender.py -- view quick|full folder mech

Frame: x right, y away from the reader (KiCad's y, negated), z up, millimetres in this file and metres in Blender; the origin is the middle of the board's underside.
"""
import json
import math
import os
import sys

MM = 0.001
# view -> the camera (mm; `wide`: a parallel view that many mm wide), its lens, the picture's size; night: the room is dimmed and the routes glow
VIEWS = {
    "hero": dict(at=(-150, -330, 262), target=(-3, -5, 0), lens=67, size=(2000, 1060)),
    "routes": dict(at=(0, 0, 500), target=(0, 0, 0), wide=226, size=(2000, 900), night=True),
    "top": dict(at=(0, 0, 500), target=(0, 0, 0), wide=226, size=(2000, 900)),
    "bottom": dict(at=(0, 0, -500), target=(0, 0, 0), wide=226, size=(2000, 900)),
    "jacks": dict(at=(-62, -128, 62), target=(0, -19, 0), lens=60, size=(2000, 1080)),
    "case": dict(at=(-190, -345, 250), target=(-2, 0, 17), lens=62, size=(2000, 1250), case=True),
}
FILES = ("parts_chips", "parts_r", "parts_c")
RADIUS = 2.0                                                            # the outline's corners (gen/board.py)


def main():
    import bpy
    import mathutils
    view, how, folder, mech = sys.argv[sys.argv.index("--") + 1:][:4]
    V, quick, D = VIEWS[view], how == "quick", json.load(open(os.path.join(folder, "scene.json")))
    W, H = D["size"]
    T = D["thick"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene

    def material(name, col, metal=0.0, rough=0.4, glow=0.0, alpha=1.0):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        q = m.node_tree.nodes["Principled BSDF"].inputs
        q["Base Color"].default_value, q["Metallic"].default_value, q["Roughness"].default_value = (*col, 1), metal, rough
        if glow:
            q["Emission Color"].default_value, q["Emission Strength"].default_value = (*col, 1), glow
            q["Base Color"].default_value, q["Specular IOR Level"].default_value = (0, 0, 0, 1), 0        # a lamp's colour is its own: what the room adds makes it pale
        return m

    def solid(name, pts, faces, mat, smooth=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata([[v * MM for v in p] for p in pts], [], faces)
        me.materials.append(mat)
        if smooth:
            me.shade_smooth()
        return me

    def place(me, x=0, y=0, z=0, turn=0, bevel=0.0):
        o = bpy.data.objects.new(me.name, me)
        sc.collection.objects.link(o)
        o.location, o.rotation_euler = (x * MM, y * MM, z * MM), (0, 0, math.radians(turn))
        if bevel:
            b = o.modifiers.new("bevel", "BEVEL")
            b.width, b.segments = bevel * MM, 2
        return o

    def boxes(name, B, mat):
        pts, faces = [], []
        for x0, y0, z0, x1, y1, z1 in B:
            k = len(pts)
            pts += [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
            faces += [tuple(k + i for i in f) for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3))]
        return solid(name, pts, faces, mat)

    def turned(name, profile, axis, mat, n=48, helix=None):
        """A profile of (x, radius) turned about the line y = 0, z = axis; helix(x, angle) adds to the radius."""
        pts = [(x, (r + (helix(x, 2 * math.pi * k / n) if helix else 0)) * math.cos(2 * math.pi * k / n), axis + (r + (helix(x, 2 * math.pi * k / n) if helix else 0)) * math.sin(2 * math.pi * k / n))
               for x, r in profile for k in range(n)]
        faces = [(j * n + k, j * n + (k + 1) % n, (j + 1) * n + (k + 1) % n, (j + 1) * n + k) for j in range(len(profile) - 1) for k in range(n)]
        return solid(name, pts, faces, mat, True)

    # ---- the parts that KiCad has models of
    for f in FILES:
        bpy.ops.import_scene.gltf(filepath=os.path.join(folder, f + ".glb"))
    bpy.context.view_layer.update()
    world = lambda obs: [q.matrix_world @ mathutils.Vector(c) for q in obs if q.type == "MESH" for c in q.bound_box]          # noqa: E731
    ref, x, y = D["usb"]                                                # another maker's body: its middle where ours is, with the mouth 1.2 mm past the edge as the order's drawing has it
    usb = [o for o in bpy.data.objects if o.name.split("_")[0].split(".")[0] == ref]
    top = [o for o in usb if o.parent not in usb]
    P = world([q for o in top for q in [o] + list(o.children_recursive)])
    d = mathutils.Vector(((-W / 2 - 1.2) * MM - min(p.x for p in P), y * MM - (min(p.y for p in P) + max(p.y for p in P)) / 2, 0))
    for o in top:
        m = o.matrix_world.copy()
        m.translation += d
        o.matrix_world = m
    print("PARTS stand from z = %.2f mm; the USB jack was moved by %.2f, %.2f" % (min(p.z for p in world(bpy.data.objects)) / MM, d.x / MM, d.y / MM))
    seen = {}
    for m in bpy.data.materials:                                        # KiCad calls every body a metal
        b = m.node_tree.nodes.get("Principled BSDF") if m.use_nodes else None
        if not b:
            continue
        q = b.inputs
        r, g, bl, _ = q["Base Color"].default_value
        metal = q["Metallic"].default_value
        seen[m.name] = (round(r, 3), round(g, 3), round(bl, 3), round(metal, 2), m.users)
        if metal > 0.3 and r > 0.6 and bl < 0.35 and r > bl + 0.25:
            q["Base Color"].default_value, q["Metallic"].default_value, q["Roughness"].default_value = (0.93, 0.68, 0.30, 1), 1, 0.24
        elif metal > 0.3 and max(r, g, bl) - min(r, g, bl) < 0.08 and r > 0.42:
            q["Metallic"].default_value, q["Roughness"].default_value = 1, 0.28
        elif metal > 0.3:
            q["Metallic"].default_value, q["Roughness"].default_value = 0, 0.42
    if quick:
        for k, v in sorted(seen.items(), key=lambda a: -a[1][-1])[:30]:
            print("MATERIAL", k, v)

    gold, teflon, black, dark = material("gold", (0.93, 0.66, 0.28), 1, 0.22), material("teflon", (0.86, 0.86, 0.83), 0, 0.45), material("black", (0.018, 0.018, 0.02), 0, 0.42), material("bore", (0.02, 0.015, 0.01), 0, 0.8)

    # ---- the SMA jack: Amphenol 132322's drawing; 1/4-36 thread. Its own frame has the board's edge at x = 0 and the jack at x > 0; z = 0 is the board's top
    axis, pitch, end = 0.38, 25.4 / 36, 9.52
    body = boxes("jack body", [(0, -3.175, axis - 3.175, 1.65, 3.175, axis + 3.175)] + [(-3.81, s * 2.77 - 0.405, z0, 0.1, s * 2.77 + 0.405, z1) for s in (-1, 1) for z0, z1 in ((0, 1.02), (-T - 1.02, -T))], gold)
    pin = boxes("jack pin", [(-3.81, -0.38, 0.0, 0.1, 0.38, 0.76)], gold)
    fade = lambda x: max(0.0, min(1.0, (x - 3.9) / 0.5, (end - 0.35 - x) / 0.35))                                               # noqa: E731
    ridge = lambda x, a: -0.42 * fade(x) * (0.5 - abs(((x / pitch - a / (2 * math.pi)) % 1.0) - 0.5)) * 2                        # noqa: E731
    steps = [3.9 + 0.05 * k for k in range(int((end - 0.3 - 3.9) / 0.05) + 1)]
    barrel = turned("jack barrel", [(1.65, 2.62), (3.7, 2.62), (3.9, 3.05)] + [(x, 3.175) for x in steps] + [(end - 0.05, 2.86), (end, 2.75), (end, 2.35), (end - 0.1, 2.3), (end - 1.95, 2.3)], axis, gold, helix=ridge)
    ptfe = turned("jack ptfe", [(end - 1.93, 2.3), (end - 1.93, 0.64)], axis, teflon)
    tube = turned("jack contact", [(end - 1.95, 0.635), (end - 1.80, 0.635), (end - 1.80, 0.47), (end - 3.5, 0.47)], axis, gold, 24)
    back = turned("jack bore", [(end - 3.0, 0.47), (end - 3.0, 0.0)], axis, dark, 24)
    for x, y, turn in D["jacks"]:
        for me, bevel in ((body, 0.10), (pin, 0.08), (barrel, 0), (ptfe, 0), (tube, 0), (back, 0)):
            place(me, x, y, T, turn, bevel)

    # ---- the LEDs, as the simulated board drives them; the chips and diodes without a model
    white, resin = material("LED body", (0.80, 0.80, 0.78), 0, 0.5), material("LED off", (0.62, 0.60, 0.48), 0, 0.25)
    case = boxes("LED", [(-1.1, -1.0, 0.03, 1.1, 1.0, 0.84)], white)
    for x, y, turn, col in D["leds"]:
        place(case, x, y, T, turn, 0.08)
        lit = tuple(max(v, 0.004) ** 2.2 for v in col) if col else None
        me = turned("LED window", [(0.0, 0.82), (0.0, 0.0)], 0, material("lit", lit, 0, 0.3, 2.0 if V.get("night") else 1.5) if lit else resin, 32)
        o = place(me, x, y, T + 0.855)
        o.rotation_euler = (0, -math.pi / 2, 0)
    for x, y, turn, a, b, h in D["blocks"]:
        place(boxes("block", [(-a / 2, -b / 2, 0.02, a / 2, b / 2, h)], black), x, y, T, turn, 0.04)
        if a > 2:
            place(turned("dot", [(0.0, 0.16), (0.0, 0.0)], 0, material("dot", (0.35, 0.35, 0.35)), 20), 0, 0, 0).matrix_world = (
                mathutils.Matrix.Translation((x * MM, y * MM, (T + h + 0.004) * MM)) @ mathutils.Matrix.Rotation(math.radians(turn), 4, "Z")
                @ mathutils.Matrix.Translation(((-a / 2 + 0.42) * MM, (b / 2 - 0.42) * MM * (1 if b > 3 else -1), 0)) @ mathutils.Matrix.Rotation(-math.pi / 2, 4, "Y"))
    slab(bpy, D, folder, 1.15 if V.get("night") else 0.0)

    up = -1 if V["at"][2] < 0 else 1
    floor = -(2.795 - T + 0.02)                                         # the flanges stand 1.24 mm under the board
    if V.get("case"):
        shell, lidm = material("base", (0.030, 0.034, 0.040), 0, 0.55), material("lid", (0.085, 0.15, 0.24), 0, 0.5)
        for name, mat, z in (("base", shell, 0), ("lid", lidm, 50), ("buttons", material("buttons", (0.75, 0.25, 0.04), 0, 0.5), 50)):
            bpy.ops.wm.stl_import(filepath=os.path.join(mech, name + ".stl"), global_scale=MM)
            o = bpy.context.selected_objects[0]
            o.data.materials.clear()
            o.data.materials.append(mat)
            o.location = (0, H / 2 * MM, (T + z) * MM)
            if name == "base":
                floor = min((o.matrix_basis @ v.co).z for v in o.data.vertices) / MM - 0.02

    def aim(o, target):
        o.rotation_euler = (mathutils.Vector([v * MM for v in target]) - o.location).to_track_quat("-Z", "Y").to_euler()

    def lamp(name, at, size, power, tint=(1, 1, 1)):
        d = bpy.data.lights.new(name, "AREA")
        d.shape, d.size, d.energy, d.color = "DISK", size * MM, power, tint
        o = bpy.data.objects.new(name, d)
        sc.collection.objects.link(o)
        o.location = [v * MM for v in at]
        aim(o, (0, 0, 0))
    dim = 0.13 if V.get("night") else 1.0
    lamp("key", (-300, 140, 420 * up), 300, 4.8 * dim, (1, 0.97, 0.92))
    lamp("fill", (360, -160, 330 * up), 380, 1.7 * dim, (0.92, 0.96, 1))
    lamp("back", (520, -40, 230 * up), 200, 1.6 * dim)                    # from the side: behind the board it would shine back at the camera from the mask
    # the table, without an end, so that the picture stands on the page
    bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, (floor if up > 0 else 40.0) * MM))
    bpy.context.active_object.data.materials.append(material("table", (0.012, 0.014, 0.018) if V.get("night") else (0.86, 0.87, 0.88), 0, 0.55))
    w = bpy.data.worlds.new("world")
    sc.world, w.use_nodes = w, True
    q = w.node_tree.nodes["Background"].inputs
    q["Color"].default_value, q["Strength"].default_value = (0.93, 0.95, 1, 1), 0.42 * dim

    sc.render.engine, sc.cycles.device = "CYCLES", "CPU"
    sc.cycles.samples, sc.cycles.use_adaptive_sampling, sc.cycles.adaptive_threshold = 24 if quick else 64, True, 0.05 if quick else 0.02
    sc.cycles.use_denoising, sc.cycles.max_bounces, sc.cycles.sample_clamp_indirect = False, 8, 4.0
    sc.view_settings.view_transform, sc.view_settings.look = "AgX", "AgX - High Contrast"
    sc.render.resolution_x, sc.render.resolution_y = V["size"]
    sc.render.resolution_percentage = 50 if quick else 100
    c = bpy.data.cameras.new("camera")
    cam = bpy.data.objects.new("camera", c)
    sc.collection.objects.link(cam)
    sc.camera, c.clip_start, c.clip_end, cam.location = cam, 0.005, 10, [v * MM for v in V["at"]]
    if "wide" in V:
        c.type, c.ortho_scale = "ORTHO", V["wide"] * MM
        cam.rotation_euler = (0, 0, 0) if up > 0 else (math.pi, 0, math.pi)                                                       # the bottom as it looks when the board is turned over sideways
    else:
        c.lens = V["lens"]
        aim(cam, V["target"])
    sc.render.filepath = os.path.join(folder, view + ("_quick" if quick else "") + ".png")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", sc.render.filepath)


def slab(bpy, D, folder, glow):
    """The bare board: its outline and holes as a solid, its two faces from the plots (red: mask open, green: lettering, blue: copper), and the routes as light on the top."""
    (W, H), T, r = D["size"], D["thick"], RADIUS
    cu = bpy.data.curves.new("board", "CURVE")
    cu.dimensions, cu.fill_mode, cu.extrude = "2D", "BOTH", T / 2 * MM

    def loop(pts):
        s = cu.splines.new("POLY")
        s.points.add(len(pts) - 1)
        s.use_cyclic_u = True
        for q, (x, y) in zip(s.points, pts):
            q.co = (x * MM, y * MM, 0, 1)
    w, h = W / 2, H / 2
    loop([(cx + r * math.cos(a), cy + r * math.sin(a)) for cx, cy, a0 in ((w - r, h - r, 0), (r - w, h - r, 90), (r - w, r - h, 180), (w - r, r - h, 270)) for a in (math.radians(a0 + 9 * k) for k in range(11))])
    for x, y, dx, dy, turn in D["holes"]:
        q, long, a0, n = min(dx, dy) / 2, abs(dx - dy) / 2, math.radians(turn + (0 if dx >= dy else 90)), 24
        loop([(x + math.cos(a0) * long * s + q * math.cos(a0 + a), y + math.sin(a0) * long * s + q * math.sin(a0 + a)) for s, b in ((1, -90), (-1, 90)) for a in (math.radians(b + 180 * k / n) for k in range(n + 1))])
    o = bpy.data.objects.new("board", cu)
    bpy.context.scene.collection.objects.link(o)
    o.location = (0, 0, T / 2 * MM)
    m = bpy.data.materials.new("board")
    m.use_nodes = True
    N, link = m.node_tree.nodes, m.node_tree.links.new
    b = N["Principled BSDF"]

    def node(kind, **k):
        n = N.new("ShaderNode" + kind)
        for a, v in k.items():
            setattr(n, a, v)
        return n

    def calc(op, x, y):
        n = node("Math", operation=op, use_clamp=True)
        for i, v in enumerate((x, y)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                link(v, n.inputs[i])
        return n.outputs[0]

    def mix(f, x, y):
        n = node("Mix", data_type="RGBA")
        link(f, n.inputs[0])
        for i, v in ((6, x), (7, y)):
            if isinstance(v, tuple):
                n.inputs[i].default_value = (*v, 1)
            else:
                link(v, n.inputs[i])
        return n.outputs[2]
    at, spread = node("TexCoord"), node("Mapping")
    link(at.outputs["Object"], spread.inputs[0])
    spread.inputs["Scale"].default_value, spread.inputs["Location"].default_value = (1000 / W, 1000 / H, 0), (0.5, 0.5, 0)

    def picture(name, colour="Non-Color"):
        n = node("TexImage", extension="CLIP", interpolation="Cubic")
        n.image = bpy.data.images.load(os.path.join(folder, name))
        n.image.colorspace_settings.name = colour
        link(spread.outputs[0], n.inputs[0])
        return n.outputs[0]
    way = node("SeparateXYZ")
    link(node("NewGeometry").outputs["True Normal"], way.inputs[0])
    up, split = way.outputs[2], node("SeparateColor")
    top = calc("GREATER_THAN", up, 0.5)
    link(mix(top, picture("face_B.png"), picture("face_F.png")), split.inputs[0])
    is_open, ink, copper = split.outputs[0], split.outputs[1], split.outputs[2]
    face = calc("GREATER_THAN", calc("MULTIPLY", up, up), 0.5)
    bare = calc("MULTIPLY", calc("MULTIPLY", is_open, copper), face)
    c = mix(copper, (0.0035, 0.040, 0.014), (0.007, 0.100, 0.030))
    c = mix(ink, c, (0.80, 0.81, 0.79))
    c = mix(is_open, c, (0.36, 0.30, 0.16))
    c = mix(bare, c, (0.93, 0.68, 0.30))
    c = mix(face, (0.32, 0.30, 0.17), c)
    link(c, b.inputs["Base Color"])
    link(bare, b.inputs["Metallic"])
    rough = node("Mix")
    link(ink, rough.inputs[0])
    rough.inputs[2].default_value, rough.inputs[3].default_value = 0.27, 0.6
    link(rough.outputs[0], b.inputs["Roughness"])
    bump = node("Bump")
    bump.inputs["Distance"].default_value, bump.inputs["Strength"].default_value = 0.00004, 0.55
    link(calc("ADD", calc("MULTIPLY", copper, 0.7), calc("MULTIPLY", ink, 0.3)), bump.inputs["Height"])
    link(bump.outputs[0], b.inputs["Normal"])
    if glow:
        link(mix(top, (0, 0, 0), picture("routes.png", "sRGB")), b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = glow
    cu.materials.append(m)


if __name__ == "__main__":
    main()
