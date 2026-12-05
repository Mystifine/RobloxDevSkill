"""Run in an isolated headless Blender:
blender -b --factory-startup --python-exit-code 1 -P tests/blender/creature_paint_test.py [-- PAINTER.py [BEFORE.py]]

creature_paint.py on small creatures built in code: the atlas (the gap between islands, a long body's wide map, a compact
body that is not worse off), the map's size against what is painted (plain parts, a texels raise on one, a hovering
creature), the notes (a mark's width on the surface, a paint that reaches nothing, what crowds a map), a studded look
on a creature of boxes (a straight grid at the spacing asked, a rim under every stud, a normal map that leans outward
round it, paints over it, studs too small for the map), the seams of a look built of bricks, and what paint() did before
and still does (a facing paint on one side of a thin piece, a lit face that reads as the paint, the gate).
PAINTER.py: another copy of the painter to run them against ('-' or nothing: the one in scripts/).
BEFORE.py: a copy of the painter from before a change, to hold a plain creature's maps against byte for byte (that one
test is skipped when none is given, or for '-'). A third word names the test classes to run, with commas between them
(default all)."""
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest

import bmesh
import bpy
from mathutils import Matrix, Vector
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import creature_kit as ck

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def painter(name, path):
    """A copy of the painter loaded from a file under a module name of its own."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


if ARGS and ARGS[0] != '-':
    cp = painter('creature_paint', ARGS[0])
else:
    import creature_paint as cp
BEFORE = ARGS[1] if len(ARGS) > 1 and ARGS[1] != '-' else ''

LOOKS = {'Fur': '#C08040', 'Ear': '#C08040', 'Pink': '#F080A0', 'Cream': '#F0E8D0'}
EARS = ((-0.8, -1.1, 1.9), (0.8, -0.3, 2.9))


def pet():
    """A stub-legged pet facing -Y: a trunk, a head with a muzzle, a tail, four legs and two thin ears pink inside."""
    c = ck.Creature('Pet', hero_px=200)
    c.bone('Root', (0, 0, 0), tail=(0, 0, 0.3))
    c.bone('Body', (0, 0.4, 1.0), tail=(0, -0.5, 1.05), parent='Root')
    c.bone('Head', (0, -0.6, 1.5), tail=(0, -1.1, 1.8), parent='Body')
    c.bone('Tail', (0, 0.9, 1.2), tail=(0, 1.5, 1.8), parent='Body')
    c.bone('Ear_L', (0.3, -0.7, 2.1), tail=(0.5, -0.7, 2.75), parent='Head', mirror=True)
    c.bone('LegF_L', (0.4, -0.35, 0.55), tail=(0.4, -0.38, 0.0), parent='Body', mirror=True)
    c.bone('LegB_L', (0.4, 0.55, 0.55), tail=(0.4, 0.58, 0.0), parent='Body', mirror=True)
    c.ball('Trunk', (0, 0.1, 1.0), (0.6, 0.85, 0.55), bone='Body', look='Fur')
    c.ball('Skull', (0, -0.8, 1.7), (0.55, 0.55, 0.5), bone='Head', k=0.15, look='Fur')
    c.cone('Muzzle', (0, -1.2, 1.6), (0, -1.5, 1.55), 0.24, 0.16, bone='Head', k=0.1, look='Fur')
    c.tube('Tail', [(0, 0.8, 1.2), (0, 1.2, 1.5), (0, 1.5, 1.8)], [0.2, 0.16, 0.1], bone='Tail', into='Trunk', look='Fur')
    c.cone('LegF_L', (0.4, -0.35, 0.6), (0.4, -0.38, 0.14), 0.22, 0.18, bone='LegF_L', into='Trunk', k=0.1, look='Fur', mirror=True)
    c.cone('LegB_L', (0.4, 0.55, 0.6), (0.4, 0.58, 0.14), 0.22, 0.18, bone='LegB_L', into='Trunk', k=0.1, look='Fur', mirror=True)
    c.piece('Ear_L', ck.leaf((0.3, -0.72, 2.0), (0.5, -0.7, 2.75), 0.5, thick=0.08, up=(0, -1, 0)), 'Ear_L', look='Ear', mirror=True)
    c.ball('EarIn_L', (0.4, -0.72, 2.4), (0.3, 0.3, 0.4), op='paint', look='Pink', on='Ear', facing=(0.2, -1, 0), mirror=True)
    c.ball('Belly', (0, 0.1, 0.6), (0.5, 0.7, 0.3), op='paint', look='Cream', on='Fur')
    return c


def worm():
    """A long body lying along Y: 6.9 studs long and 0.9 high, with one band round it."""
    c = ck.Creature('Worm', hero_px=ck.hero_px(height=0.9, distance=12))
    c.bone('Root', (0, 0, 0), tail=(0, 0, 0.3))
    ys = (-3.05, -1.5, 0.0, 1.5, 3.05)
    for i in range(4):
        c.bone(f'B{i + 1}', (0, ys[i], 0.45), tail=(0, ys[i + 1], 0.45), parent=f'B{i}' if i else 'Root')
    c.tube('Body', [(0, y, 0.45) for y in ys], [0.4, 0.45, 0.45, 0.4, 0.3], bone=['B1', 'B2', 'B3', 'B4'], look='Skin')
    c.box('Band', (0, 0.5, 0.45), (1.0, 0.3, 1.0), op='paint', look='Blue', on='Skin')
    return c


WORM_LOOKS = {'Skin': '#4CDB88', 'Blue': '#49A0B6'}


def bug(eyes=2.5, plain_legs=True):
    """A body, six legs and two eyes in two flat colours, with nothing painted on them: every island is plain."""
    c = ck.Creature('Bug', hero_px=150)
    c.bone('Root', (0, 0, 0), tail=(0, 0, 0.3))
    c.bone('Body', (0, 0, 1.0), tail=(0, -0.8, 1.0), parent='Root')
    c.ball('Shell', (0, 0, 1.0), (0.9, 1.3, 0.7), bone='Body', look='Shell')
    for i, y in enumerate((-0.7, 0.0, 0.7)):
        leg = ck.tube([(0.7, y, 0.9), (1.5, y, 1.2), (1.9, y, 0.0)], [0.12, 0.1, 0.05], sides=6)
        c.piece(f'Leg{i + 1}_L', leg, 'Body', look='Shell', smooth=False, mirror=True)
    c.piece('Eye_L', ck.ball((0.35, -1.2, 1.2), 0.18), 'Body', look='Eye', mirror=True, texels=eyes)
    return c


BUG_LOOKS = {'Shell': '#484B4E', 'Eye': {'base': '#C43D3F', 'rough': 0.35}}


def burr(texels=1.0, hero_px=400):
    """A ball 2 studs high under 140 small spikes of a grained look, all one piece: many small islands, none of them plain."""
    c = ck.Creature('Burr', hero_px=hero_px)
    c.bone('Root', (0, 0, 0), tail=(0, 0, 0.3))
    c.bone('Body', (0, 0, 0.9), tail=(0, -0.6, 0.9), parent='Root')
    c.ball('Core', (0, 0, 0.9), 0.9, bone='Body', look='Hide')
    spikes = []
    for i in range(140):
        z = 1.0 - 2.0 * (i + 0.5) / 140.0          # a spiral over the ball
        r, a = math.sqrt(1.0 - z * z), i * 2.39996
        at = lambda reach: (reach * r * math.cos(a), reach * r * math.sin(a), 0.9 + reach * z)
        spikes.append(ck.horn([at(0.78), at(1.08)], 0.1, sides=5, steps=1))     # each from under the skin to 0.18 studs proud
    c.piece('Spikes', ck.joined(*spikes), 'Body', look='Spike', texels=texels)
    return c


BURR_LOOKS = {'Hide': {'base': '#7A5C3A', 'grain': 0.3}, 'Spike': {'base': '#D8C8A0', 'grain': 0.3}}


def dome(slabs):
    """A low wide body whose top is nearly level, 1.1 studs high, with the given paints: {name: (centre, half)} boxes."""
    c = ck.Creature('Dome', hero_px=200)
    c.bone('Root', (0, 0, 0), tail=(0, 0, 0.3))
    c.bone('Body', (0, 0, 0.6), tail=(0, -0.6, 0.6), parent='Root')
    c.ball('Mass', (0, 0, 0.6), (1.2, 1.6, 0.5), bone='Body', look='Skin')
    for name, (centre, half) in slabs.items():
        c.box(name, centre, half, round=0.0, op='paint', look='Mark', on='Skin')
    return c


DOME_LOOKS = {'Skin': '#C4E4A7', 'Mark': '#204F53'}


def block(lo, hi, turn=0.0):
    """A box between two corners as a closed mesh, in studs, then turned `turn` degrees about the upright through its
    middle: the kit has makers for round pieces and none for a box."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    mid, spin = Vector([0.5 * (lo[i] + hi[i]) for i in range(3)]), Matrix.Rotation(math.radians(turn), 3, 'Z')
    for v in bm.verts:
        v.co = mid + spin @ Vector([v.co[i] * (hi[i] - lo[i]) for i in range(3)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return bm


def brick(band=None, legs=1.0, torso=1.0):
    """A blocky creature of four boxes, 4 studs high: a torso 2 wide, 1 deep and 2 high that looks 'Brick', a head of 1
    stud on it that looks 'Skin', and two legs half a stud wide under its outer halves. band: the look of a paint round
    the torso's lower row of studs, from 1.5 to 2 studs up. legs, torso: their texels shares."""
    c = ck.Creature('Brick', hero_px=300)
    c.bone('Root', (0, 0, 0), tail=(0, 0, 0.3))
    c.bone('Body', (0, 0, 1.0), tail=(0, 0, 2.0), parent='Root')
    c.bone('Head', (0, 0, 3.0), tail=(0, 0, 4.0), parent='Body')
    c.piece('Torso', block((-1, -0.5, 1), (1, 0.5, 3)), 'Body', look='Brick', smooth=False, texels=torso)
    c.piece('Head', block((-0.5, -0.5, 3), (0.5, 0.5, 4)), 'Head', look='Skin', smooth=False)
    c.piece('Leg_L', block((0.5, -0.5, 0), (1, 0.5, 1)), 'Body', look='Brick', smooth=False, mirror=True, texels=legs)
    if band:
        c.box('Band', (0, 0, 1.75), (2, 2, 0.25), round=0.0, op='paint', look=band, on='Brick')
    return c


def crate(lo, hi, turn=0.0, smooth=False):
    """One box that looks 'Brick' on one bone: a creature of a single piece."""
    c = ck.Creature('Crate', hero_px=300)
    c.bone('Root', (0, 0, 0), tail=(0, 0, 0.3))
    c.bone('Body', (0, 0, 0.5), tail=(0, 0, 1.0), parent='Root')
    c.piece('Box', block(lo, hi, turn), 'Body', look='Brick', smooth=smooth, floating=True)
    return c


def wedge():
    """A wedge 2 studs wide, 1 deep and 2 high whose front is a right triangle: the right angle at the bottom left of a
    viewer in front, the slope running from the top left down to the bottom right."""
    bm = bmesh.new()
    v = [bm.verts.new(p) for p in ((-1, -0.5, 0), (1, -0.5, 0), (-1, -0.5, 2), (-1, 0.5, 0), (1, 0.5, 0), (-1, 0.5, 2))]
    for corners in ((0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (0, 2, 5, 3), (1, 4, 5, 2)):
        bm.faces.new([v[i] for i in corners])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    c = ck.Creature('Wedge', hero_px=300)
    c.bone('Root', (0, 0, 0), tail=(0, 0, 0.3))
    c.bone('Body', (0, 0, 0.5), tail=(0, 0, 1.0), parent='Root')
    c.piece('Wedge', bm, 'Body', look='Brick', smooth=False, floating=True)
    return c


GREY, SKIN, RED = '#8A8F99', '#E8C070', '#C03030'
STUDDED = {'Brick': {'base': GREY, 'studs': 0.5}, 'Skin': SKIN}
UNSTUDDED = {'Brick': GREY, 'Skin': SKIN}


def runs(on):
    """Every run of True along a row of booleans: [(its first place, its last)]."""
    edge = np.flatnonzero(np.diff(np.concatenate([[0], np.asarray(on, dtype=np.int8), [0]])))
    return list(zip(edge[::2].tolist(), (edge[1::2] - 1).tolist()))


def squares(line, base):
    """The square studs a line of pixels crosses through their middles, from left to right or from the top down: [(the
    place each begins, the place it ends)]. A stud begins with its lit edge, lighter than its look, and ends with its
    shaded one, darker."""
    dark = runs(line < base - 9)
    return [(a, next(d for c, d in dark if c > a)) for a, _ in runs(line > base + 12) if any(c > a for c, _ in dark)]


class View:
    """A creature drawn level from an azimuth with no light, `scale` pixels a stud: at(x, z) is the pixel of a place x
    studs to the right of the middle of what is drawn and z studs over its lowest point; light(x, z) the mean of red,
    green and blue there; row(z, x0, x1) and column(x, z1, z0) the same along a level line and down an upright one, with
    the pixel each begins at."""

    def __init__(self, ob, path, high, azimuth=0.0, scale=200):
        self.px = pixels(ck.render([ob], path, azimuth, 0, int(high * scale) + 200, 'flat', hero_px=int(high * scale)))
        drawn = self.px[..., 3] > 250
        rows, cols = np.flatnonzero(drawn.any(1)), np.flatnonzero(drawn.any(0))
        self.scale = (rows[-1] - rows[0] + 1) / high
        self.floor, self.middle, self.wide = rows[-1] + 1, 0.5 * (cols[0] + cols[-1] + 1), (cols[-1] - cols[0] + 1) / self.scale
        self.grey = self.px[..., :3].mean(-1)

    def at(self, x, z):
        return int(round(self.floor - z * self.scale - 0.5)), int(round(self.middle + x * self.scale - 0.5))

    def light(self, x, z):
        r, c = self.at(x, z)
        return float(self.grey[r, c])

    def row(self, z, x0, x1):
        r, c0 = self.at(x0, z)
        return self.grey[r, c0:self.at(x1, z)[1] + 1], c0

    def column(self, x, z1, z0):
        r1, c = self.at(x, z1)
        return self.grey[r1:self.at(x, z0)[0] + 1, c], r1

    def across(self, z, x0, x1, base):
        """The square studs along a level line: [(each one's middle in studs from the view's middle, its width in studs)]."""
        line, c0 = self.row(z, x0, x1)
        return [(((a + b + 1) / 2 + c0 - self.middle) / self.scale, (b - a + 1) / self.scale) for a, b in squares(line, base)]

    def down(self, x, z1, z0, base):
        """The square studs down an upright line: [(each one's middle in studs over the floor, its height in studs)]."""
        line, r1 = self.column(x, z1, z0)
        return [((self.floor - (a + b + 1) / 2 - r1) / self.scale, (b - a + 1) / self.scale) for a, b in squares(line, base)]


def pixels(path):
    """A PNG's pixels as (h, w, 4) in 0..255, top row first."""
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1] * 255
    bpy.data.images.remove(img)
    return px


def near(px, rgb, tol=40):
    """How many drawn pixels lie within `tol` of a colour on every channel."""
    return int(((np.abs(px[..., :3] - np.array(rgb)) < tol).all(-1) & (px[..., 3] > 250)).sum())


def uvs(ob):
    uv = np.empty(len(ob.data.loops) * 2, dtype=np.float32)
    ob.data.uv_layers.active.data.foreach_get('uv', uv)
    return uv.reshape(-1, 2).copy()


def triangles(ob):
    """The mesh's triangles: (each one's three face corners, its three vertices, its face), and each face corner's UV."""
    me = ob.data
    me.calc_loop_triangles()
    loops = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
    verts = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
    face = np.empty(len(me.loop_triangles), dtype=np.int32)
    me.loop_triangles.foreach_get('loops', loops)
    me.loop_triangles.foreach_get('vertices', verts)
    me.loop_triangles.foreach_get('polygon_index', face)
    return loops.reshape(-1, 3), verts.reshape(-1, 3), face, uvs(ob).astype(np.float64)


def texels(ob, width, height):
    """Which triangle holds each texel's centre on a width x height map, and where in it: (triangle (height, width) or -1,
    its three weights (height, width, 3)), the top row first as pixels() gives a map."""
    loops, _, _, uv = triangles(ob)
    tri = -np.ones((height, width), dtype=np.int32)
    part = np.zeros((height, width, 3))
    p = uv[loops] * np.array([width, height])
    for k in range(len(p)):
        (ax, ay), (bx, by), (cx, cy) = p[k]
        x0, x1 = int(max(math.floor(min(ax, bx, cx)), 0)), int(min(math.ceil(max(ax, bx, cx)), width - 1))
        y0, y1 = int(max(math.floor(min(ay, by, cy)), 0)), int(min(math.ceil(max(ay, by, cy)), height - 1))
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12 or x1 < x0 or y1 < y0:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5 - cx, np.arange(y0, y1 + 1) + 0.5 - cy)
        l0, l1 = ((by - cy) * X + (cx - bx) * Y) / den, ((cy - ay) * X + (ax - cx) * Y) / den
        inside = (l0 >= 0) & (l1 >= 0) & (l0 + l1 <= 1)
        tri[y0:y1 + 1, x0:x1 + 1][inside] = k
        part[y0:y1 + 1, x0:x1 + 1][inside] = np.stack([l0, l1, 1 - l0 - l1], -1)[inside]
    return tri[::-1], part[::-1]


def gap(ob, width, height, zoom=4, most=6):
    """The narrowest gap between two islands of the atlas, in texels of a width x height map (`most` when it is that or
    more): islands are the triangles that share a corner of the map, grown on a raster `zoom` times finer until two meet."""
    loops, verts, _, uv = triangles(ob)
    _, corner = np.unique(np.concatenate([verts.reshape(-1, 1), np.round(uv[loops].reshape(-1, 2) * (1 << 20))], 1).astype(np.int64), axis=0,
                          return_inverse=True)
    T = corner.reshape(-1, 3)
    island = ck.islands(T, int(corner.max()) + 1)[T[:, 0]]
    tri, _ = texels(ob, width * zoom, height * zoom)
    lab = np.where(tri >= 0, island[np.maximum(tri, 0)], -1).astype(np.int32)
    for step in range(1, most * zoom // 2 + 1):
        grown = lab.copy()
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            nb = np.roll(np.roll(lab, dy, 0), dx, 1)
            nb[0 if dy == 1 else -1 if dy == -1 else slice(0, 0), :] = -1
            nb[:, 0 if dx == 1 else -1 if dx == -1 else slice(0, 0)] = -1
            if ((lab >= 0) & (nb >= 0) & (lab != nb)).any():
                return 2 * (step - 1) / zoom
            take = (grown < 0) & (nb >= 0)
            grown[take] = nb[take]
        lab = grown
    return float(most)


def size_of(path):
    img = bpy.data.images.load(path)
    w, h = img.size
    bpy.data.images.remove(img)
    return w, h


def say(what, numbers):
    """One line of measured numbers in the log, for whoever reads the run."""
    print(f'MEASURED {what}: {numbers}')
    sys.stdout.flush()


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def file(self, name):
        return os.path.join(self.dir, name)


class Before(Case):
    """What paint() did before and must still do (the kit's own suite asserts the same on its pet)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.c = pet()
        cls.ob = cls.c.build(draft=3000)['mesh']
        cls.maps = cp.paint(cls.c, cls.ob, LOOKS, cls.dir, 'Pet')

    def shot(self, name, azimuth, mode='flat', frame=EARS):
        return pixels(ck.render([self.ob], self.file(name), azimuth, 10, 240, mode, frame=frame))

    def test_a_facing_paint_colours_one_side_of_a_thin_piece(self):
        pink = (240, 128, 160)
        front, back = near(self.shot('ears_front.png', 0), pink), near(self.shot('ears_back.png', 180), pink)
        self.assertGreater(front, 1500, 'the inside of both ears')
        self.assertEqual(back, 0, 'none of it on their backs')
        self.assertGreater(near(self.shot('ears_back.png', 180), (192, 128, 64)), 1500, 'which keep the ear\'s own colour')
        self.assertEqual(near(self.shot('head_front.png', 0), pink) - front, 0, 'on= kept it off the head behind the ears')

    def test_a_painted_render_shows_the_map_s_colour_on_its_lit_faces(self):
        fur = np.array((192, 128, 64))
        lit = self.shot('lit.png', 35, 'paint', None)
        body = lit[(lit[..., 3] > 250) & (lit[..., 0] > lit[..., 1] + 20) & (lit[..., 1] > lit[..., 2] + 20)][:, :3]
        self.assertGreater(len(body), 3000)
        self.assertLess(float(np.abs(np.percentile(body, 90, 0) - fur).max()), 30, 'a lit face reads as the paint, not half of it')
        flat = self.shot('unlit.png', 35, 'flat', None)
        body = flat[(flat[..., 3] > 250) & (flat[..., 0] > flat[..., 1] + 20) & (flat[..., 1] > flat[..., 2] + 20)][:, :3]
        self.assertLess(float(np.abs(np.median(body, 0) - fur).max()), 6, 'and the unlit render is the paint itself')

    def test_the_final_build_passes_the_gate(self):
        c = pet()
        built = c.build(poses=c.bends())
        cp.paint(c, built['mesh'], LOOKS, self.dir, 'Final')
        report = ck.check(built['mesh'], built['armature'])
        self.assertEqual((report['ok'], report['errors']), (True, []))

    def test_the_report_keeps_its_keys_and_the_files_are_the_size_it_names(self):
        for key in ('color', 'rough', 'metal', 'glow', 'size', 'texel', 'screen', 'fill', 'notes'):
            self.assertIn(key, self.maps)
        self.assertEqual(self.maps['notes'], [], 'a pet with marks wide enough has nothing to be told')
        w, h = size_of(self.maps['color'])
        self.assertEqual(self.maps['size'], max(w, h), 'size is the longer side')
        self.assertEqual(size_of(self.maps['rough']), (w, h))
        self.assertIsNone(self.maps['metal'])
        uv = uvs(self.ob)
        self.assertTrue(uv.min() >= -1e-4 and uv.max() <= 1 + 1e-4, 'every island on the map')


class Atlas(Case):
    """Faults 1 and 3: the gap between islands, a long body's map, a compact body's."""

    def test_the_gap_between_islands_is_two_screen_pixels_however_many_there_are(self):
        seen = {}
        for name, c, looks in (('Pet', pet(), LOOKS), ('Burr', burr(hero_px=200), BURR_LOOKS)):
            ob = c.build(draft=3000)['mesh']
            maps = cp.paint(c, ob, looks, self.dir, name)
            w, h = size_of(maps['color'])
            seen[name] = (round(gap(ob, w, h) / maps['screen'], 2), maps['fill'])
        say('narrowest gap in screen pixels at hero size, fill', seen)
        for name, (px, fill) in seen.items():
            self.assertGreaterEqual(px, 1.5, f'{name}: {seen}: no island filters into its neighbour')
            self.assertLessEqual(px, 3.0, f'{name}: {seen}: and no wider gap than that is paid for')
        self.assertGreater(seen['Burr'][1], 0.45, f'{seen}: 700 small islands still fill their map')

    def test_a_long_body_takes_a_wide_map_and_fills_it(self):
        c = worm()
        built = c.build(draft=True)
        maps = cp.paint(c, built['mesh'], WORM_LOOKS, self.dir, 'Worm')
        w, h = size_of(maps['color'])
        say('a body 6.9 studs long and 0.9 high', f'{w} x {h} fill {maps["fill"]} screen {maps["screen"]}')
        self.assertGreaterEqual(w, 2 * h, f'{w} x {h}: wider than it is high')
        self.assertIn(w, (256, 512, 1024))
        self.assertIn(h, (64, 128, 256, 512))
        self.assertGreater(maps['fill'], 0.45, maps)
        self.assertGreaterEqual(maps['screen'], 0.95, 'a texel a screen pixel at hero size')
        self.assertLessEqual(w * h, 512 * 512, 'on no more texels than the square it replaces')
        self.assertEqual(maps['notes'], [])
        report = ck.check(built['mesh'], built['armature'])
        self.assertEqual((report['ok'], report['errors']), (True, []))
        made = ck.bundle(built['mesh'], built['armature'], self.file('Worm.creature.json'), {'Color': maps['color']})
        with open(made['path'], encoding='utf-8') as f:
            carried = json.load(f)['Maps']['Color']
        self.assertEqual((carried['W'], carried['H']), (w, h), 'the bundle carries the map as it is')
        self.assertEqual(os.path.getsize(os.path.join(os.path.dirname(made['path']), carried['File'])), w * h * 4)
        side = pixels(ck.render([built['mesh']], self.file('worm.png'), 90, 20, 400, 'flat'))
        self.assertGreater(near(side, (73, 160, 182), 30), 300, 'the band is drawn where it was painted')
        self.assertGreater(near(side, (76, 219, 136), 30), 5 * near(side, (73, 160, 182), 30), 'and nowhere else')

    def test_a_square_map_is_kept_when_it_is_asked_for(self):
        c = worm()
        ob = c.build(draft=True)['mesh']
        maps = cp.paint(c, ob, WORM_LOOKS, self.dir, 'Square', square=True)
        self.assertEqual(size_of(maps['color'])[0], size_of(maps['color'])[1])

    def test_a_compact_body_is_no_worse_off(self):
        c = pet()
        ob = c.build(draft=3000)['mesh']
        maps = cp.paint(c, ob, LOOKS, self.dir, 'Compact', plain=1.0, square=True)   # every island at one density, as before
        say('a compact pet, every island at one density on a square map', f'{size_of(maps["color"])} fill {maps["fill"]} screen {maps["screen"]}')
        self.assertEqual(size_of(maps['color']), (512, 512))
        self.assertGreaterEqual(maps['fill'], 0.6, 'the square layout fills as it did (0.607)')
        self.assertGreaterEqual(maps['screen'], 1.45, 'at the density it had (1.47 texels a screen pixel)')
        c2 = pet()
        less = cp.paint(c2, c2.build(draft=3000)['mesh'], LOOKS, self.dir, 'CompactNow')
        w, h = size_of(less['color'])
        say('the same pet as paint() lays it out by default', f'{w} x {h} fill {less["fill"]} screen {less["screen"]} plain {less["plain"]}')
        self.assertLessEqual(w * h, 512 * 512)
        self.assertGreaterEqual(less['screen'], 0.95)


class Size(Case):
    """Fault 4: the map follows what is painted."""

    def test_plain_looks_take_a_small_map_and_a_raise_on_them_is_ignored(self):
        c = bug()
        ob = c.build(draft=3000)['mesh']
        maps = cp.paint(c, ob, BUG_LOOKS, self.dir, 'Bug')
        w, h = size_of(maps['color'])
        self.assertLessEqual(w * h, 512 * 256, f'{w} x {h}: two flat colours on a creature 150 px tall need no more')
        self.assertTrue(any("texels=2.5 on 'Eye' is ignored" in n for n in maps['notes']), maps['notes'])
        self.assertEqual(maps['plain'], 1.0, 'nothing on it has an edge')
        self.assertLess(maps['spend']['Eye'], 0.1, f"{maps['spend']}: two small flat eyes are no fifth of the map")
        c2 = bug()
        ob2 = c2.build(draft=3000)['mesh']
        full = cp.paint(c2, ob2, BUG_LOOKS, self.dir, 'BugFull', plain=1.0)
        w2, h2 = size_of(full['color'])
        say('plain looks', f'{w} x {h} fill {maps["fill"]} screen {maps["screen"]}; every island at full density: {w2} x {h2} fill '
            f'{full["fill"]} screen {full["screen"]}, eyes {full["spend"]["Eye"]} of it against {maps["spend"]["Eye"]}')
        self.assertLessEqual(4 * w * h, w2 * h2 * 2, f'{w} x {h} against {w2} x {h2} with every island at full density')
        a = pixels(ck.render([ob], self.file('bug.png'), 35, 12, 512, 'flat', hero_px=c.hero_px))
        b = pixels(ck.render([ob2], self.file('bug_full.png'), 35, 12, 512, 'flat', hero_px=c2.hero_px))
        both = (a[..., 3] > 250) & (b[..., 3] > 250)
        d = np.abs(a[..., :3] - b[..., :3]).max(-1)[both]
        self.assertGreater(int(both.sum()), 5000)
        say('plain looks at hero size', f'{int(both.sum())} pixels differ by {d.mean():.2f} of 255 on average, {d.max():.0f} at most')
        self.assertLess(float(d.mean()), 1.0, 'at hero size the small map draws what the large one does')
        self.assertLess(float((d > 16).mean()), 0.005)

    def test_a_marking_keeps_a_texel_a_screen_pixel_and_its_edge(self):
        c = pet()
        ob = c.build(draft=3000)['mesh']
        maps = cp.paint(c, ob, LOOKS, self.dir, 'Marked')
        self.assertGreaterEqual(maps['screen'], 0.95, maps)
        self.assertGreater(maps['plain'], 0.2, 'the unmarked islands are drawn as plain')
        self.assertLess(maps['plain'], 0.9, 'the marked ones are not')
        c2 = pet()
        ob2 = c2.build(draft=3000)['mesh']
        cp.paint(c2, ob2, LOOKS, self.dir, 'MarkedFull', size=1024, plain=1.0, square=True)
        frame = ((-0.9, -0.9, 0.2), (0.9, 1.1, 1.1))   # the belly's edge, from below and behind
        a = pixels(ck.render([ob], self.file('belly.png'), 200, -35, 300, 'flat', frame=frame))
        b = pixels(ck.render([ob2], self.file('belly_full.png'), 200, -35, 300, 'flat', frame=frame))
        cream = (240, 232, 208)
        self.assertGreater(near(b, cream, 30), 2000)
        self.assertLess(abs(near(a, cream, 30) - near(b, cream, 30)) / near(b, cream, 30), 0.06, 'the belly covers what it did')
        between = lambda px: int((~(np.abs(px[..., :3] - np.array(cream)) < 30).all(-1) & ~(np.abs(px[..., :3] - np.array((192, 128, 64))) < 40)
                                  .all(-1) & (px[..., 3] > 250)).sum())
        self.assertLess(between(a), 1.6 * between(b) + 200, 'and its edge is no wider a blur than on a map twice the size')

    def test_a_tiny_part_keeps_its_own_colour(self):
        c = bug(eyes=1.0)
        c.piece('Bead', ck.ball((0.0, -1.32, 1.0), 0.012, detail=1), 'Body', look='Bead')
        ob = c.build(draft=3000)['mesh']
        maps = cp.paint(c, ob, dict(BUG_LOOKS, Bead='#20E040'), self.dir, 'Bead')
        px = pixels(maps['color'])
        me = ob.data
        look = np.empty(len(me.polygons), dtype=np.int32)
        me.attributes['look'].data.foreach_get('value', look)
        bead = json.loads(ob['looks']).index('Bead')
        uv = uvs(ob)
        seen = []
        for p in me.polygons:
            if look[p.index] == bead:
                u, v = uv[list(p.loop_indices)].mean(0)
                seen.append(px[min(int((1 - v) * px.shape[0]), px.shape[0] - 1), min(int(u * px.shape[1]), px.shape[1] - 1), :3])
        self.assertGreater(len(seen), 0)
        seen = np.array(seen)
        self.assertTrue(((seen[:, 1] > seen[:, 0] + 60) & (seen[:, 1] > seen[:, 2] + 60)).all(), 'green under every face of the bead')

    def test_a_creature_off_the_floor_is_measured_by_its_own_height(self):
        got = {}
        grained = {'Skin': {'base': '#C4E4A7', 'grain': 0.2}}   # grain: every island at one density, whichever a mark would fall on
        for name, lift in (('Low', 0.0), ('High', 2.5)):
            c = ck.Creature(name, hero_px=200)
            c.bone('Root', (0, 0, 0), tail=(0, 0, 0.3))
            c.bone('Body', (0, 0, 0.5 + lift), tail=(0, -0.4, 0.5 + lift), parent='Root')
            c.ball('Orb', (0, 0, 0.5 + lift), 0.5, bone='Body', look='Skin')
            maps = cp.paint(c, c.build(draft=2000)['mesh'], grained, self.dir, name)
            got[name] = (size_of(maps['color']), maps['texel'])
        self.assertEqual(got['Low'][0], got['High'][0], f'{got}: a ball 1 stud high needs one map, on the floor or 2.5 studs over it')
        self.assertLess(abs(got['Low'][1] - got['High'][1]) / got['Low'][1], 0.1, got)


class Notes(Case):
    """Faults 1 and 2: what paint() says."""

    def note(self, maps, name):
        return [n for n in maps['notes'] if n.startswith(name + ' ')]

    def test_a_thin_slab_across_a_level_top_paints_a_wide_mark(self):
        # the slab is 0.01 studs thick, about 2 texels: it cuts the dome 0.015 to 0.025 studs under its top, where the
        # skin is nearly level, so the strips it paints there are about 0.08 studs wide
        c = dome({'Slab': ((0.0, 0.0, 1.08), (2.0, 0.3, 0.005))})
        ob = c.build(draft=6000)['mesh']
        maps = cp.paint(c, ob, DOME_LOOKS, self.dir, 'Slab')
        say('a level slab across a nearly level top', f"{0.01 / maps['texel']:.2f} texels thick; notes {maps['notes']}")
        self.assertLess(0.01 / maps['texel'], 4.0, 'the volume is under 4 texels thick')
        self.assertEqual(self.note(maps, 'Slab'), [], 'yet nothing is said of it: the mark is wide')
        top = pixels(ck.render([ob], self.file('slab.png'), 0, 89, 400, 'flat'))
        self.assertGreater(near(top, (32, 79, 83), 40), 150, 'and it shows from above')

    def test_a_mark_s_width_is_what_it_covers_on_the_skin(self):
        # an upright slab through the middle: the skin crosses it at right angles on top, so the mark is as wide as the slab
        thin, clear = 0.007, ((0.0, 0.0, 3.0), (0.3, 0.3, 0.3))
        c = dome({'Line': ((0.0, 0.0, 0.6), (thin, 2.0, 2.0)), 'Wide': ((0.6, 0.0, 0.6), (0.05, 2.0, 2.0)), 'Lost': clear})
        ob = c.build(draft=6000)['mesh']
        maps = cp.paint(c, ob, DOME_LOOKS, self.dir, 'Line')
        said = self.note(maps, 'Line')
        self.assertEqual(len(said), 1, maps['notes'])
        self.assertIn('blurs away under 4', said[0])
        self.assertRegex(said[0], r'a mark [0-9.]+ texels wide', 'it is the mark that is measured')
        width = float(re.search(r'a mark ([0-9.]+) texels wide', said[0]).group(1))
        say('an upright slab through a level top', f"{2 * thin / maps['texel']:.2f} texels thick, its mark measured {width} texels wide")
        self.assertLess(abs(width - 2 * thin / maps['texel']), 1.0, f"{said[0]} | the slab is {2 * thin / maps['texel']:.1f} texels thick")
        self.assertEqual(self.note(maps, 'Wide'), [], 'a mark 0.1 studs wide is left alone')
        lost = self.note(maps, 'Lost')
        self.assertEqual(len(lost), 1, maps['notes'])
        self.assertIn('paints nothing', lost[0])

    def test_a_twin_painted_over_its_twin_is_not_called_thin(self):
        # two paints of one look that share ground: the second covers little that the first has not
        c = dome({'Patch_A': ((0.0, 0.0, 0.6), (0.3, 0.3, 2.0)), 'Patch_B': ((0.02, 0.0, 0.6), (0.3, 0.3, 2.0))})
        maps = cp.paint(c, c.build(draft=6000)['mesh'], DOME_LOOKS, self.dir, 'Twin')
        self.assertEqual(maps['notes'], [])

    def test_a_map_that_hero_size_outgrows_says_what_takes_it(self):
        c = burr()
        ob = c.build(draft=3000)['mesh']
        maps = cp.paint(c, ob, BURR_LOOKS, self.dir, 'Burr', max_size=512)
        self.assertLess(maps['screen'], 0.9, maps)
        said = [n for n in maps['notes'] if n.startswith('a texel is')]
        say('140 grained spikes on a 512 map', f"fill {maps['fill']} screen {maps['screen']}; {said}")
        self.assertEqual(len(said), 1, maps['notes'])
        self.assertIn("pieces that look 'Spike'", said[0])
        self.assertIn('texels under 1', said[0])
        self.assertIn('max_size (now 512)', said[0])
        self.assertIn('screen pixels at hero size', said[0])
        c2 = burr(texels=0.3)
        less = cp.paint(c2, c2.build(draft=3000)['mesh'], BURR_LOOKS, self.dir, 'BurrLess', max_size=512)
        self.assertGreater(less['screen'], 1.15 * maps['screen'], 'and what it says to pass gives the rest more texels')
        self.assertLess(less['spend']['Spike'], 0.5 * maps['spend']['Spike'])

    def test_a_map_large_enough_says_nothing(self):
        c = burr()
        maps = cp.paint(c, c.build(draft=3000)['mesh'], BURR_LOOKS, self.dir, 'BurrBig', max_size=2048)
        self.assertGreaterEqual(maps['screen'], 0.95)
        self.assertEqual([n for n in maps['notes'] if n.startswith('a texel is') or n.startswith('the ')], [])


class Studs(Case):
    """A look that asks for studs, on creatures of boxes."""

    BASE = sum(int(GREY[i:i + 2], 16) for i in (1, 3, 5)) / 3.0     # the look's own grey, as the mean of its channels
    SIDE = 0.5 * 0.5                                                 # a stud's side in studs: half the spacing of half a stud
    LINE = 0.1 * SIDE                                                # the line along each of its edges

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.c = brick(legs=2.0)
        built = cls.c.build()
        cls.ob, cls.arm = built['mesh'], built['armature']
        cls.maps = cp.paint(cls.c, cls.ob, STUDDED, cls.dir, 'Brick')
        cls.front = View(cls.ob, os.path.join(cls.dir, 'brick_front.png'), 4.0)

    def whole(self, marks, want, what):
        """Square studs where they are wanted, each its full side wide."""
        self.assertEqual(len(marks), len(want), f'{what}: {marks}')
        for (x, wide), at in zip(marks, want):
            self.assertLess(abs(x - at), 0.012, f'{what}: {marks}')
            self.assertLess(abs(wide - self.SIDE), 0.02, f'{what}: a stud {wide:.3f} studs wide where {self.SIDE} was asked')

    def test_the_marks_stand_in_a_straight_grid_at_the_spacing_asked(self):
        f = self.front
        self.assertLess(abs(f.scale - 200), 2, 'the view is 200 pixels a stud')
        self.assertEqual(self.maps['notes'], [])
        seen = {}
        for z, want in ((1.25, (-0.75, -0.25, 0.25, 0.75)), (1.75, (-0.75, -0.25, 0.25, 0.75)), (2.25, (-0.75, -0.25, 0.25, 0.75)),
                        (2.75, (-0.75, -0.25, 0.25, 0.75)), (0.25, (-0.75, 0.75)), (0.75, (-0.75, 0.75))):
            marks = f.across(z, -1.0, 1.0, self.BASE)
            seen[z] = [round(float(x), 3) for x, _ in marks]
            self.whole(marks, want, f'the row {z} studs up')
            for (x0, _), (x1, _) in zip(marks, marks[1:]):
                if x1 - x0 < 0.75:
                    self.assertLess(abs(x1 - x0 - 0.5), 0.012, f'{z}: {seen[z]}: half a stud from one to the next')
        say('square studs along the rows of a front face, in studs from the middle', seen)
        self.whole(f.down(0.25, 3.0, 1.0, self.BASE), (2.75, 2.25, 1.75, 1.25), 'a column of the torso')
        head = f.grey[f.at(0, 3.95)[0]:f.at(0, 3.05)[0], f.at(-0.45, 3.5)[1]:f.at(0.45, 3.5)[1]]
        self.assertLess(float(np.ptp(head)), 3.0, 'the look that asked for none has none')

    def test_a_square_stud_is_lit_from_the_upper_left_in_its_look_s_own_colours(self):
        f, half, mid = self.front, 0.5 * self.SIDE, 0.5 * self.LINE
        x, z = 0.25, 2.25
        top, left = f.light(x, z + half - mid), f.light(x - half + mid, z)
        bottom, right = f.light(x, z - half + mid), f.light(x + half - mid, z)
        face, beside, between = f.light(x, z), f.light(x, z + half + 2 * mid), f.light(0.5, 2.5)
        say('a square stud, as the mean of red, green and blue', f'its top edge {top:.0f}, left {left:.0f}, bottom {bottom:.0f}, right '
            f'{right:.0f}, its face {face:.0f}, beside it {beside:.0f}, between studs {between:.0f}, the look {self.BASE:.0f}')
        self.assertLess(abs(between - self.BASE), 2.0, 'between the studs the look is its own colour')
        self.assertLess(abs(beside - self.BASE), 3.0, 'and right beside one: no outline round it')
        for lit in (top, left):
            self.assertGreater(lit, self.BASE + 12, 'its top and left edges catch the light')
            self.assertLess(lit, self.BASE + 50)
        for shaded in (bottom, right):
            self.assertLess(shaded, self.BASE - 9, 'its bottom and right edges are in shade')
        self.assertGreaterEqual(face, self.BASE - 1.0, 'its face is the look\'s colour')
        self.assertLess(face, self.BASE + 10, 'or a touch lighter')
        torso = f.px[f.at(0, 2.95)[0]:f.at(0, 1.05)[0], f.at(-0.95, 2)[1]:f.at(0.95, 2)[1], :3]
        self.assertGreater(float(torso.mean(-1).min()), self.BASE - 45, 'no black outline')
        self.assertTrue(((torso[..., 2] >= torso[..., 1]) & (torso[..., 1] >= torso[..., 0])).all(), 'every tone a blue grey like its look')
        lines = [(b - a + 1) / f.scale for a, b in runs(f.row(z, x - 0.2, x + 0.2)[0] > self.BASE + 12)]
        self.assertEqual(len(lines), 1)
        self.assertLess(abs(lines[0] - self.LINE), 0.012, f'the lit line is {lines[0]:.3f} studs wide: a tenth of the stud')
        self.assertGreaterEqual(self.LINE / self.maps['texel'], 2.0, 'which is 2 texels of the map or more')
        for side in (0.75, -0.75):   # the legs were given twice the texels: their studs are no other size
            self.whole(f.across(0.25, side - 0.25, side + 0.25, self.BASE), (side,), 'a leg')
        rough = np.round(pixels(self.maps['rough'])[..., 0])
        self.assertEqual(np.unique(rough[rough > 0]).tolist(), [217.0], 'the roughness is the look\'s 0.85 wherever anything is painted')

    def test_the_grid_runs_on_from_face_to_face(self):
        above = pixels(ck.render([self.ob], self.file('brick_top.png'), 0, 89, 900, 'flat', hero_px=800))   # the kit's top view
        rgb, drawn = above[..., :3], above[..., 3] > 250
        head = drawn & (rgb[..., 0] > rgb[..., 2] + 60)     # the head's top, 1 stud square about the creature's middle
        cols, rows = np.flatnonzero(head.any(0)), np.flatnonzero(head.any(1))
        scale, middle, back = float(cols[-1] - cols[0] + 1), 0.5 * (cols[0] + cols[-1] + 1), int(rows[0])
        self.assertLess(abs(scale - 200), 2)
        level = slice(back, back + int(scale) - 3)          # what lies level, clear of the fronts seen on edge below it
        stud = drawn[level] & (np.abs(rgb[level].mean(-1) - self.BASE) > 8) & (rgb[level][..., 2] > rgb[level][..., 0])  # an edge of a stud
        across = [round(((a + b + 1) / 2 - middle) / scale, 3) for a, b in runs(stud.any(0))]
        along = [round(0.5 - (a + b + 1) / 2 / scale, 3) for a, b in runs(stud.any(1))]
        say('studs on the top of the shoulders, seen from above', f'across at {across}, toward the back at {along}')
        self.assertEqual(len(across), 2, across)
        for x, at in zip(across, (-0.75, 0.75)):
            self.assertLess(abs(x - at), 0.012, 'the columns of the front face run on over the top')
        self.assertEqual(len(along), 2, along)
        lower = math.cos(math.radians(89))   # the shoulders lie a stud under the head's top: 1 degree off the upright draws them this far down
        for y, at in zip(along, (0.25, -0.25)):
            self.assertLess(abs(y - (at - lower)), 0.012, 'and the rows of the sides')

    def test_a_face_carries_whole_studs_about_its_own_middle(self):
        # a box that lies on no grid of the world: 1.5 wide from 0.1 studs right of the middle, 1.3 deep, 1.2 high
        c = crate((0.1, -0.65, 0.0), (1.6, 0.65, 1.2))
        ob = c.build()['mesh']
        maps = cp.paint(c, ob, STUDDED, self.dir, 'Crate')
        self.assertEqual(maps['notes'], [])
        f = View(ob, self.file('crate_front.png'), 1.2)
        self.assertLess(abs(f.wide - 1.5), 0.01)
        for z in (0.35, 0.85):       # two rows, as far from the top as from the floor
            marks = f.across(z, -0.75, 0.75, self.BASE)
            self.whole(marks, (-0.5, 0.0, 0.5), f'three across a side of 1.5 studs, {z} up')
            left, right = marks[0][0] - 0.5 * marks[0][1] + 0.75, 0.75 - marks[-1][0] - 0.5 * marks[-1][1]
            self.assertLess(abs(left - right), 0.012, f'the margin is {left:.3f} at one end and {right:.3f} at the other')
            self.assertLess(abs(left - 0.125), 0.012)
        self.whole(f.down(0.0, 1.2, 0.0, self.BASE), (0.85, 0.35), 'two up a side of 1.2 studs')
        side = View(ob, self.file('crate_side.png'), 1.2, azimuth=90)
        self.assertLess(abs(side.wide - 1.3), 0.01)
        marks = side.across(0.35, -0.65, 0.65, self.BASE)
        self.whole(marks, (-0.25, 0.25), 'two across a side of 1.3 studs')
        say('a box 1.5 by 1.3 by 1.2 studs off every grid', f'front {[round(float(x), 3) for x, _ in f.across(0.35, -0.75, 0.75, self.BASE)]}, '
            f'side {[round(float(x), 3) for x, _ in marks]}, each {marks[0][1]:.3f} studs wide')
        # the same box shaded smooth, as a piece is unless it is told not to be: its sides are faces all the same
        c = crate((0.1, -0.65, 0.0), (1.6, 0.65, 1.2), smooth=True)
        ob = c.build()['mesh']
        cp.paint(c, ob, STUDDED, self.dir, 'Soft')
        self.whole(View(ob, self.file('soft_front.png'), 1.2).across(0.35, -0.75, 0.75, self.BASE), (-0.5, 0.0, 0.5), 'a smooth-shaded box')
        # a side shorter than the spacing holds one stud while a stud and half a gap fit (0.375 studs), and none under that
        c = crate((0.0, 0.0, 0.0), (0.4, 0.3, 1.0))
        ob = c.build()['mesh']
        cp.paint(c, ob, STUDDED, self.dir, 'Slim')
        f = View(ob, self.file('slim_front.png'), 1.0)
        self.whole(f.across(0.25, -0.2, 0.2, self.BASE), (0.0,), 'one on a side of 0.4 studs')
        side = View(ob, self.file('slim_side.png'), 1.0, azimuth=90)
        self.assertLess(float(np.ptp(side.grey[side.at(0, 0.95)[0]:side.at(0, 0.05)[0], side.at(-0.13, 0.5)[1]:side.at(0.13, 0.5)[1]])), 3.0,
                        'none on a side of 0.3 studs')

    def test_a_face_that_is_no_rectangle_keeps_only_whole_studs(self):
        c = wedge()
        ob = c.build()['mesh']
        maps = cp.paint(c, ob, STUDDED, self.dir, 'Wedge')
        self.assertEqual(maps['notes'], [])
        f = View(ob, self.file('wedge.png'), 2.0)
        seen = {}
        for z, want in ((0.25, (-0.75, -0.25, 0.25)), (0.75, (-0.75, -0.25)), (1.25, (-0.75,)), (1.75, ())):
            marks = f.across(z, -1.0, 1.0, self.BASE)
            seen[z] = [round(float(x), 3) for x, _ in marks]
            self.whole(marks, want, f'the row {z} studs up the triangle')
            lit, _ = f.row(z, -1.0, 1.0)
            self.assertEqual(len(runs(lit > self.BASE + 12)), len(want), f'{z}: no part of a stud that the slope would cut')
        say('studs on a right triangle 2 studs a side', seen)

    def test_a_turned_box_is_studded_along_its_own_edges(self):
        c = crate((-0.75, -0.4, 0.0), (0.75, 0.4, 1.0), turn=30.0)
        ob = c.build()['mesh']
        maps = cp.paint(c, ob, STUDDED, self.dir, 'Turned')
        self.assertEqual(maps['notes'], [])
        views = [View(ob, self.file(f'turned_{az}.png'), 1.0, azimuth=az) for az in (30, 330)]
        f = min(views, key=lambda v: abs(v.wide - 1.5))      # the view that looks straight at its long side
        self.assertLess(abs(f.wide - 1.5), 0.01, [v.wide for v in views])
        marks = f.across(0.25, -0.75, 0.75, self.BASE)
        self.whole(marks, (-0.5, 0.0, 0.5), 'three across the turned side, about its middle')
        self.whole(f.down(0.0, 1.0, 0.0, self.BASE), (0.75, 0.25), 'two up it')
        say('a box turned 30 degrees, seen straight on', f'studs at {[round(float(x), 3) for x, _ in marks]}, {marks[0][1]:.3f} studs wide and '
            f'{f.down(0.0, 1.0, 0.0, self.BASE)[0][1]:.3f} high')

    def test_the_normal_map_leans_outward_over_a_stud_s_edges(self):
        self.assertTrue(os.path.isfile(self.maps['normal']))
        px = pixels(self.maps['normal'])
        self.assertEqual(px.shape[:2], pixels(self.maps['color']).shape[:2])
        me = self.ob.data
        me.calc_tangents()
        loops, verts, face, _ = triangles(self.ob)
        tangent = np.array([l.tangent[:] for l in me.loops])
        sign = np.array([l.bitangent_sign for l in me.loops])
        V = np.array([v.co[:] for v in me.vertices])
        normal = np.array([p.normal[:] for p in me.polygons])
        tri, part = texels(self.ob, px.shape[1], px.shape[0])
        front = (tri >= 0) & (normal[face[np.maximum(tri, 0)]] @ np.array([0.0, -1.0, 0.0]) > 0.99)
        t, w = tri[front], part[front]
        P = (V[verts[t]] * w[..., None]).sum(1)
        keep = (P[:, 2] > 1.02) & (P[:, 2] < 2.98) & (np.abs(P[:, 0]) < 0.98)        # the torso's front, clear of its edges
        t, w, P = t[keep], w[keep], P[keep]
        N = normal[face[t]]
        T = (tangent[loops[t]] * w[..., None]).sum(1)
        T /= np.linalg.norm(T, axis=1)[:, None]
        B = np.cross(N, T) * sign[loops[t][:, 0]][:, None]
        n = px[front][keep][:, :3] / 255.0 * 2.0 - 1.0
        world = T * n[:, 0:1] + B * n[:, 1:2] + N * n[:, 2:3]      # the map read through Blender's own tangents
        du, dv = P[:, 0] - (np.floor(P[:, 0] / 0.5) + 0.5) * 0.5, P[:, 2] - (np.floor(P[:, 2] / 0.5) + 0.5) * 0.5
        half, line = 0.5 * self.SIDE, self.LINE
        on = lambda a, b: (a > half - 0.75 * line) & (a < half - 0.25 * line) & (np.abs(b) < half - 1.5 * line)   # the middle of one edge's line
        found = {}
        for name, where, way in (('top', on(dv, du), (0, 0, 1)), ('bottom', on(-dv, du), (0, 0, -1)), ('right', on(du, dv), (1, 0, 0)),
                                 ('left', on(-du, dv), (-1, 0, 0))):
            lean = world[where] @ np.array(way, dtype=float)
            found[name] = (int(where.sum()), round(float(lean.mean()), 2), round(float(lean.min()), 2))
            self.assertGreater(int(where.sum()), 100, name)
            self.assertGreater(float(lean.mean()), 0.25, f'over its {name} edge the normal leans {name}: a stud that stands proud')
            self.assertGreater(float((lean > 0.1).mean()), 0.95, name)
        level = (np.maximum(np.abs(du), np.abs(dv)) < half - 2 * line) | (np.maximum(np.abs(du), np.abs(dv)) > half + line)
        say('the normal map over a square stud\'s edges (texels, mean lean outward, least)', f'{found}; {int(level.sum())} texels off them '
            f'stand {(world[level] * N[level]).sum(1).min():.3f} upright')
        self.assertGreater(float((world[level] * N[level]).sum(1).min()), 0.99, 'and the rest is as the mesh has it')
        report = ck.check(self.ob, self.arm)
        self.assertEqual((report['ok'], report['errors']), (True, []))
        made = ck.bundle(self.ob, self.arm, self.file('Brick.creature.json'), {'Color': self.maps['color'], 'Normal': self.maps['normal']})
        with open(made['path'], encoding='utf-8') as f:
            carried = json.load(f)['Maps']
        self.assertEqual((carried['Normal']['W'], carried['Normal']['H']), (px.shape[1], px.shape[0]), 'the bundle carries it beside the colour')

    def test_a_paint_over_studs_keeps_its_colour_and_its_own_look_decides_its_studs(self):
        red = sum(int(RED[i:i + 2], 16) for i in (1, 3, 5)) / 3.0
        for name, look, want in (('Flat', RED, ()), ('Banded', {'base': RED, 'studs': 0.5}, (-0.75, -0.25, 0.25, 0.75))):
            c = brick(band='Red')
            ob = c.build()['mesh']
            maps = cp.paint(c, ob, dict(STUDDED, Red=look), self.dir, name)
            self.assertEqual(maps['notes'], [])
            f = View(ob, self.file(name + '.png'), 4.0)
            r, c0 = f.at(-0.95, 1.75)
            band = f.px[r, c0:f.at(0.95, 1.75)[1], :3]
            self.assertTrue((band[:, 0] > band[:, 1] + 60).all(), f'{name}: the paint keeps its own colour all along')
            line = band.mean(-1)
            lit = [(((a + b + 1) / 2 + c0 - f.middle) / f.scale) for a, b in runs(line > red + 8)]
            self.assertEqual(len(lit), len(want), f'{name}: {lit}')
            for x, at in zip(lit, want):
                self.assertLess(abs(x - (at - 0.5 * self.SIDE + 0.5 * self.LINE)), 0.012, f'{name}: its studs stand in the grid of the look under it')
            self.assertEqual(len(runs(line < red - 9)), len(want), f'{name}: each with its shaded edge')
            if not want:
                self.assertLess(float(np.ptp(line)), 3.0, 'a look that asks for none is flat over the studs under it')
            self.whole(f.across(2.25, -1.0, 1.0, self.BASE), (-0.75, -0.25, 0.25, 0.75), 'the row over the paint')

    def test_a_round_stud_is_a_lighter_disc_with_a_rim_under_it(self):
        c = brick()
        ob = c.build()['mesh']
        maps = cp.paint(c, ob, {'Brick': {'base': GREY, 'studs': {'spacing': 0.5, 'size': 0.55, 'shape': 'round'}}, 'Skin': SKIN}, self.dir,
                        'Round')
        self.assertEqual(maps['notes'], [])
        f, r = View(ob, self.file('round.png'), 4.0), 0.5 * 0.55 * 0.5
        line, c0 = f.row(2.25, -1.0, 1.0)
        discs = [(((a + b + 1) / 2 + c0 - f.middle) / f.scale, (b - a + 1) / f.scale) for a, b in runs(line > self.BASE + 8)]
        self.assertEqual(len(discs), 4, discs)
        for (x, wide), at in zip(discs, (-0.75, -0.25, 0.25, 0.75)):
            self.assertLess(abs(x - at), 0.012, discs)
            self.assertLess(abs(wide - 2 * r), 0.02, 'a disc 0.55 of the spacing across')
        rim = 0.1 * 2 * r
        top, under, over = f.light(0.25, 2.25), f.light(0.25, 2.25 - r - 0.5 * rim), f.light(0.25, 2.25 + r + 0.5 * rim)
        say('a round stud, as the mean of red, green and blue', f'its top {top:.0f}, the rim under it {under:.0f}, over it {over:.0f}, the look '
            f'{self.BASE:.0f}')
        self.assertGreater(top, self.BASE + 10, 'a lighter top')
        self.assertLess(under, self.BASE - 10, 'a darker rim under it')
        self.assertLess(abs(over - self.BASE), 3.0, 'and none over it')

    def test_a_smooth_part_is_studded_from_its_own_middle(self):
        c = ck.Creature('Pebble', hero_px=300)
        c.bone('Root', (0, 0, 0), tail=(0, 0, 0.3))
        c.bone('Body', (0.3, 0, 0.8), tail=(0.3, -0.5, 0.8), parent='Root')
        c.ball('Stone', (0.3, 0.0, 0.8), 0.8, bone='Body', look='Brick')          # 1.6 studs across, 0.3 studs off the middle line
        ob = c.build(draft=3000)['mesh']
        maps = cp.paint(c, ob, STUDDED, self.dir, 'Pebble', ao=0.0)
        self.assertEqual(maps['notes'], [])
        f = View(ob, self.file('pebble.png'), 1.6)
        marks = f.across(0.8, -0.3, 0.3, self.BASE)
        self.assertEqual(len(marks), 1, marks)
        self.assertLess(abs(marks[0][0]), 0.02, 'three spacings fit across it: one stud stands on its middle, wherever the world\'s is')
        self.assertLess(abs(marks[0][1] - self.SIDE), 0.03)
        up = f.down(0.0, 1.15, 0.45, self.BASE)
        self.assertEqual(len(up), 1, up)
        self.assertLess(abs(up[0][0] - 0.8), 0.02)

    def test_studs_too_small_for_the_map_are_said_with_what_to_pass(self):
        small = lambda spacing: {'Brick': {'base': GREY, 'studs': {'spacing': spacing, 'depth': 0.8}}, 'Skin': SKIN}
        c = brick()
        maps = cp.paint(c, c.build()['mesh'], small(0.1), self.dir, 'Small')
        said = [n for n in maps['notes'] if n.startswith("the studs of 'Brick'")]
        self.assertEqual(len(said), 1, maps['notes'])
        told = re.search(r"are ([0-9.]+) texels across \(([0-9.]+) screen pixels at hero size\): under 6 texels their edge lines fall under 2 "
                         r"texels and blur\. Space them ([0-9.]+) studs or wider, or give the parts that show them texels=([0-9.]+) or more",
                         said[0])
        self.assertIsNotNone(told, said[0])
        across, on_screen, wider, share = (float(told.group(k)) for k in (1, 2, 3, 4))
        say('studs 0.05 studs across', said[0])
        self.assertLess(abs(across - 0.05 / maps['texel']), 0.5, 'a stud is half the spacing of 0.1 studs across')
        self.assertLess(abs(on_screen - 0.05 * 300 / 4.0), 0.1, 'on a creature 300 pixels for its 4 studs')
        for name, c, looks in (('Wider', brick(), small(wider)), ('Finer', brick(legs=share, torso=share), small(0.1))):
            again = cp.paint(c, c.build()['mesh'], looks, self.dir, name)
            self.assertEqual([n for n in again['notes'] if 'studs of' in n], [], f'{name}: what it said to pass carries them')
        c = brick()
        none = cp.paint(c, c.build()['mesh'], small(3.0), self.dir, 'Sparse')
        self.assertTrue(any(n.startswith("no stud of 'Brick' is drawn") for n in none['notes']), none['notes'])
        for wrong, why in (({'every': 0.5}, "studs of the look 'Brick'"), ({'spacing': 0.5, 'shape': 'star'}, "'square' or 'round'")):
            with self.assertRaisesRegex(ValueError, why):
                c = brick()
                cp.paint(c, c.build()['mesh'], {'Brick': {'base': GREY, 'studs': wrong}, 'Skin': SKIN}, self.dir, 'Wrong')

    def test_a_look_without_studs_is_untouched_by_the_studs_of_another(self):
        made = {}
        for name, looks in (('Bare', UNSTUDDED), ('Dotted', STUDDED)):
            c = brick()
            ob = c.build()['mesh']
            cp.unwrap(ob, shape=1)        # one atlas for both paints: paint() keeps an atlas unwrap() made
            made[name] = (cp.paint(c, ob, looks, self.dir, name), ob)
        (bare, ob), (dotted, _) = made['Bare'], made['Dotted']
        self.assertIsNone(bare['normal'], 'no normal map when no look asks for studs')
        self.assertIsNotNone(dotted['normal'])
        a, b = np.round(pixels(bare['color'])).astype(np.uint8), np.round(pixels(dotted['color'])).astype(np.uint8)
        self.assertEqual(a.shape, b.shape)
        _, _, face, _ = triangles(ob)
        look = np.empty(len(ob.data.polygons), dtype=np.int32)
        ob.data.attributes['look'].data.foreach_get('value', look)
        tri, _ = texels(ob, a.shape[1], a.shape[0])
        skin = (tri >= 0) & (look[face[np.maximum(tri, 0)]] == json.loads(ob['looks']).index('Skin'))
        grey = (tri >= 0) & ~skin
        self.assertGreater(int(skin.sum()), 1000)
        self.assertTrue(np.array_equal(a[skin], b[skin]), 'every texel of the plain look is the byte it was')
        self.assertGreater(float((a[grey] != b[grey]).any(-1).mean()), 0.15, 'while the studded look has changed')
        with open(bare['rough'], 'rb') as one, open(dotted['rough'], 'rb') as two:
            self.assertEqual(one.read(), two.read(), 'and the roughness map is the same file')

    @unittest.skipUnless(os.path.isfile(BEFORE), 'no copy of an earlier painter was given to hold the maps against')
    def test_plain_looks_paint_the_maps_they_did_before_studs(self):
        then = painter('creature_paint_before', BEFORE)
        for name, make, how, looks in (('Brick', brick, {}, UNSTUDDED), ('Pet', pet, {'draft': 3000}, LOOKS)):
            got = []
            for tag, mod in (('now', cp), ('then', then)):   # under a name of its own: paint() keeps one material a name
                c = make()
                got.append(mod.paint(c, c.build(**how)['mesh'], looks, os.path.join(self.dir, tag), 'Plain' + name))
            now, was = got
            for key in ('color', 'rough'):
                self.assertTrue(np.array_equal(pixels(now[key]), pixels(was[key])), f'{name}: {key}: every pixel as it was')
                with open(now[key], 'rb') as one, open(was[key], 'rb') as two:
                    self.assertEqual(one.read(), two.read(), f'{name}: {key}: the file byte for byte')
            for key in ('size', 'width', 'height', 'texel', 'screen', 'fill', 'plain', 'spend', 'notes', 'metal', 'glow'):
                self.assertEqual(now[key], was[key], f'{name}: {key}')
            self.assertIsNone(now['normal'])
            say(f'{name} with no studs', f"{os.path.getsize(now['color'])} bytes of colour map, the same as before studs")


BRICKED = {'Brick': {'base': GREY, 'studs': {'spacing': 0.5, 'bricks': 2}}, 'Skin': SKIN}


def seams(line, base):
    """The seams a line of pixels crosses, from left to right or from the top down: [(the first pixel of each, its last,
    'shade' or 'light': which of its two lines the line of pixels met first)]. A seam is a shaded line beside a lit one."""
    marks = sorted([(a, b, 'shade') for a, b in runs(line < base - 9)] + [(a, b, 'light') for a, b in runs(line > base + 12)])
    out, i = [], 0
    while i + 1 < len(marks):
        (a, b, first), (c, d, second) = marks[i], marks[i + 1]
        if first != second and c - b <= 4:     # the two lines fade into each other over a few pixels
            out.append((a, d, first))
            i += 2
        else:
            i += 1
    return out


class Seams(Case):
    """A studded look that says how many studs long its bricks are."""

    BASE = Studs.BASE

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.c = brick(legs=2.0)
        cls.ob = cls.c.build()['mesh']
        cls.maps = cp.paint(cls.c, cls.ob, BRICKED, cls.dir, 'Bricks')
        cls.front = View(cls.ob, os.path.join(cls.dir, 'bricks_front.png'), 4.0)
        cls.wide = max(0.06 * 0.5, 3.0 * cls.maps['texel'])      # a seam: SEAM of the spacing, never under 3 texels

    def test_a_seam_lies_between_every_two_rows_of_studs_its_shade_over_its_light(self):
        f = self.front
        self.assertEqual(self.maps['notes'], [])
        # down the torso's front between two columns of studs, clear of the upright seams: rows of studs at 2.75, 2.25, 1.75, 1.25
        line, r1 = f.column(-0.44, 2.9, 1.1)
        found = seams(line, self.BASE)
        at = [(f.floor - (a + b + 1) / 2 - r1) / f.scale for a, b, _ in found]
        self.assertEqual([first for _, _, first in found], ['shade'] * 3, f'three seams, each a shaded line over a lit one: {found}')
        for z, want in zip(at, (2.5, 2.0, 1.5)):
            self.assertLess(abs(z - want), 0.012, f'seams {at} studs up: midway between two rows')
        for a, b, _ in found:
            self.assertLess(abs((b - a + 1) / f.scale - self.wide), 0.02, f'a seam {(b - a + 1) / f.scale:.3f} studs wide where {self.wide:.3f} was meant')
        # a leg is one stud wide and two high: one seam between its two studs, none upright
        line, r1 = f.column(0.56, 0.95, 0.05)
        leg = [round((f.floor - (a + b + 1) / 2 - r1) / f.scale, 3) for a, b, _ in seams(line, self.BASE)]
        self.assertEqual(len(leg), 1, leg)
        self.assertLess(abs(leg[0] - 0.5), 0.012)
        say('seams between the rows of a front face 2 studs high at a spacing of 0.5, in studs up', f'{[round(z, 3) for z in at]}, each '
            f'{self.wide:.3f} studs wide; on a leg {leg}')

    def test_a_brick_is_as_many_studs_long_as_asked_and_a_row_is_out_of_step_with_the_next(self):
        f = self.front
        seen = {}
        # level lines just under each seam between rows (and under the torso's top), over the studs of the row below
        for z, want in ((1.44, (0.0,)), (1.94, (-0.5, 0.5)), (2.44, (0.0,)), (2.94, (-0.5, 0.5))):
            line, c0 = f.row(z, -0.97, 0.97)
            found = seams(line, self.BASE)
            at = [((a + b + 1) / 2 + c0 - f.middle) / f.scale for a, b, _ in found]
            seen[z] = [round(x, 3) for x in at]
            self.assertEqual(len(at), len(want), f'{z} studs up: {seen[z]}')
            for x, where in zip(at, want):
                self.assertLess(abs(x - where), 0.012, f'{z} studs up: {seen[z]}')
            self.assertEqual({first for _, _, first in found}, {'shade'}, 'an upright seam: its shaded line on the left, its lit one on the right')
        say('upright seams of bricks 2 studs long, row by row from the lowest, in studs from the middle', seen)

    def test_a_seam_is_never_wider_than_the_gap_between_two_studs(self):
        texel = np.array([0.0104, 0.002])
        wide = 2.0 * cp._seam(0.5, 0.25, 'square', texel)
        self.assertLess(abs(wide[0] - 0.0312), 1e-9, 'three texels where they are more than SEAM of the spacing')
        self.assertLess(abs(wide[1] - 0.03), 1e-9, 'SEAM of the spacing on a fine map')
        close = 2.0 * cp._seam(0.5, 0.475, 'square', texel)
        self.assertTrue(np.allclose(close, 0.025), 'studs 0.95 of the spacing leave 0.025 studs: the seam takes no more')
        self.assertTrue(np.all(cp._seam(0.5, 0.5, 'square', texel) == 0.0), 'studs that touch leave no seam')
        self.assertTrue(np.all(cp._seam(0.5, 0.45, 'round', texel) < cp._seam(0.5, 0.45, 'square', texel)), 'a round stud has a rim under it')
        say('a seam at a spacing of 0.5 studs, in studs wide', f'{wide.round(4).tolist()} beside studs of half the spacing, '
            f'{close.round(4).tolist()} beside studs 0.95 of it, 0 where they touch')

    def test_a_brick_is_a_whole_number_of_studs_long(self):
        for bad in (2.5, True, -1, '2', None):
            with self.assertRaises(ValueError) as stop:
                cp.paint(self.c, self.ob, {'Brick': {'base': GREY, 'studs': {'spacing': 0.5, 'bricks': bad}}, 'Skin': SKIN}, self.dir, 'Bad')
            self.assertIn('bricks is how many studs long a brick is', str(stop.exception))

    def test_seams_lie_between_the_studs_and_bricks_0_draws_none(self):
        made = {}
        for name, looks in (('Dotted', STUDDED), ('NoBricks', {'Brick': {'base': GREY, 'studs': {'spacing': 0.5, 'bricks': 0}}, 'Skin': SKIN}),
                            ('Laid', BRICKED)):
            c = brick()
            ob = c.build()['mesh']
            cp.unwrap(ob, shape=1)        # one atlas for the three paints
            made[name] = cp.paint(c, ob, looks, self.dir, name)
        for key in ('color', 'normal', 'rough'):
            with open(made['Dotted'][key], 'rb') as one, open(made['NoBricks'][key], 'rb') as two:
                self.assertEqual(one.read(), two.read(), f'{key}: bricks 0 is the map studs alone give, byte for byte')
        plain, laid = (np.round(pixels(made[n]['color'])).astype(np.int16) for n in ('Dotted', 'Laid'))
        seam = np.abs(plain - laid)[..., :3].max(-1) > 2
        bump = np.round(pixels(made['Dotted']['normal'])).astype(np.int16)
        stud = np.abs(bump[..., :2] - 128).max(-1) > 6                      # where a stud's edge leans
        lean = np.round(pixels(made['Laid']['normal'])).astype(np.int16)
        self.assertGreater(int(seam.sum()), 500, 'the seams are drawn')
        self.assertGreater(int(stud.sum()), 500)
        self.assertEqual(int((seam & stud).sum()), 0, 'no seam touches a stud')
        self.assertGreater(float((np.abs(lean[..., :2] - bump[..., :2]).max(-1)[seam] > 6).mean()), 0.5, 'and the normal map leans where they are')
        with open(made['Dotted']['rough'], 'rb') as one, open(made['Laid']['rough'], 'rb') as two:
            self.assertEqual(one.read(), two.read(), 'the roughness map is the same file')
        say('texels of colour map changed by the seams of bricks 2 studs long', f'{int(seam.sum())}, none of them on a stud\'s edge '
            f'({int(stud.sum())} texels)')

    def test_the_normal_map_leans_into_a_seam_from_both_sides(self):
        px = pixels(self.maps['normal'])
        me = self.ob.data
        me.calc_tangents()
        loops, verts, face, _ = triangles(self.ob)
        tangent = np.array([l.tangent[:] for l in me.loops])
        sign = np.array([l.bitangent_sign for l in me.loops])
        V = np.array([v.co[:] for v in me.vertices])
        normal = np.array([p.normal[:] for p in me.polygons])
        tri, part = texels(self.ob, px.shape[1], px.shape[0])
        front = (tri >= 0) & (normal[face[np.maximum(tri, 0)]] @ np.array([0.0, -1.0, 0.0]) > 0.99)
        t, w = tri[front], part[front]
        P = (V[verts[t]] * w[..., None]).sum(1)
        keep = (P[:, 2] > 1.02) & (P[:, 2] < 2.98) & (np.abs(P[:, 0]) < 0.98)        # the torso's front, clear of its edges
        t, w, P = t[keep], w[keep], P[keep]
        N = normal[face[t]]
        T = (tangent[loops[t]] * w[..., None]).sum(1)
        T /= np.linalg.norm(T, axis=1)[:, None]
        B = np.cross(N, T) * sign[loops[t][:, 0]][:, None]
        n = px[front][keep][:, :3] / 255.0 * 2.0 - 1.0
        world = T * n[:, 0:1] + B * n[:, 1:2] + N * n[:, 2:3]      # the map read through Blender's own tangents
        over = P[:, 2] - np.round(P[:, 2] / 0.5) * 0.5                # how far over the nearest line between two rows
        between = (np.round(P[:, 2] / 0.5) >= 3) & (np.round(P[:, 2] / 0.5) <= 5) & (np.abs(P[:, 0] + 0.43) < 0.04)   # clear of upright seams and of studs
        half = 0.5 * self.wide
        found = {}
        for name, where, way in (('its upper wall', between & (over > 0.15 * half) & (over < 0.95 * half), (0, 0, -1)),
                                 ('its lower wall', between & (over < -0.15 * half) & (over > -0.95 * half), (0, 0, 1))):
            lean = world[where] @ np.array(way, dtype=float)
            found[name] = (int(where.sum()), round(float(lean.mean()), 2))
            self.assertGreater(int(where.sum()), 5, name)
            self.assertGreater(float(lean.mean()), 0.15, f'{name} faces the other: a groove')
        say('the normal map across a seam between two rows (texels, mean lean toward the seam)', found)


class Again(Case):
    """The atlas is paint()'s own: laid out again when what it holds changes, and another's UVs are kept."""

    def test_the_atlas_is_kept_until_what_it_holds_changes(self):
        c = pet()
        ob = c.build(draft=3000)['mesh']
        first = cp.paint(c, ob, LOOKS, self.dir, 'Again')
        uv = uvs(ob)
        second = cp.paint(c, ob, dict(LOOKS, Cream='#FFFFFF'), self.dir, 'Again')
        self.assertTrue(np.array_equal(uv, uvs(ob)), 'a colour alone moves nothing')
        self.assertEqual((first['width'], first['height'], first['plain']), (second['width'], second['height'], second['plain']))
        c.ball('Saddle', (0, 0.3, 1.5), (0.5, 0.4, 0.3), op='paint', look='Cream', on='Fur')
        third = cp.paint(c, ob, LOOKS, self.dir, 'Again')
        self.assertFalse(np.array_equal(uv, uvs(ob)), 'a new mark on islands that were plain lays them out again')
        self.assertLess(third['plain'], first['plain'])
        self.assertGreater(third['fill'], 0.45, 'and the map it left on the mesh, which is not square, does not stretch the new layout')
        self.assertGreaterEqual(third['screen'], 0.95)
        self.assertEqual(third['notes'], [])
        top = pixels(ck.render([ob], self.file('saddle.png'), 0, 89, 300, 'flat'))
        self.assertGreater(near(top, (240, 232, 208), 30), 500, 'the saddle is drawn on the back')

    def test_an_atlas_made_by_unwrap_or_by_hand_is_kept(self):
        c = worm()
        ob = c.build(draft=True)['mesh']
        made = cp.unwrap(ob)
        self.assertIn(made['shape'], (2, 4), f'{made}: a long body alone asks for a wide map')
        self.assertGreater(made['fill'], 0.45)
        uv = uvs(ob)
        maps = cp.paint(c, ob, WORM_LOOKS, self.dir, 'Kept')
        self.assertTrue(np.array_equal(uv, uvs(ob)))
        w, h = size_of(maps['color'])
        self.assertEqual(w, made['shape'] * h, 'the map has the shape the atlas was packed for')
        c2 = pet()
        ob2 = c2.build(draft=3000)['mesh']
        ob2.data.uv_layers.new(name='Mine')
        for o in bpy.context.scene.objects:
            o.select_set(False)
        ob2.select_set(True)
        bpy.context.view_layer.objects.active = ob2
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.smart_project()
        bpy.ops.object.mode_set(mode='OBJECT')
        uv2 = uvs(ob2)
        maps2 = cp.paint(c2, ob2, LOOKS, self.dir, 'Mine')
        self.assertTrue(np.array_equal(uv2, uvs(ob2)), 'UVs that are not the painter\'s are left as they are')
        self.assertEqual(size_of(maps2['color'])[0], size_of(maps2['color'])[1], 'on a square map')


if __name__ == '__main__':
    cases = [case for case in (Before, Atlas, Size, Notes, Studs, Seams, Again) if len(ARGS) < 3 or case.__name__ in ARGS[2].split(',')]
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(case) for case in cases)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise RuntimeError('Creature paint tests failed')
