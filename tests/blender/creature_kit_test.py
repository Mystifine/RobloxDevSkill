"""Run in an isolated headless Blender: blender -b --factory-startup --python-exit-code 1 -P tests/blender/creature_kit_test.py

creature_kit.py and creature_paint.py on one small pet: the build and its gate, the piece makers, what the reduction keeps
(a mirror, level faces, pieces on the skin), the review camera and sheets, a paint kept to one side of a thin piece, and a
reference matched, solved from marked pairs and located. The matching tests need a system Python with numpy and Pillow
for ref_match.py and are skipped without one."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import creature_kit as ck
import creature_paint as cp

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


def pixels(path):
    """A PNG's pixels as (h, w, 4) in 0..255, top row first."""
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1] * 255
    bpy.data.images.remove(img)
    return px


def body(ob):
    """The body's vertices and triangles of a built mesh (the pieces come after them)."""
    me = ob.data
    V = np.array([v.co[:] for v in me.vertices])
    T = np.array([p.vertices[:] for p in list(me.polygons)[:int(ob['body_faces'])]])
    return V, T


def closed(t):
    """A piece mesh with every edge shared by two faces, wound outward."""
    return all(e.is_manifold for e in t.edges) and t.calc_volume(signed=True) > 0


def near(px, rgb, tol=40):
    """How many drawn pixels lie within `tol` of a colour on every channel."""
    return int(((np.abs(px[..., :3] - np.array(rgb)) < tol).all(-1) & (px[..., 3] > 250)).sum())


class Kit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        cls.c = pet()
        cls.draft = cls.c.build(draft=3000)
        cls.ob = cls.draft['mesh']

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def file(self, name):
        return os.path.join(self.dir, name)


class Build(Kit):
    def test_the_draft_is_one_mesh_with_no_notes(self):
        self.assertEqual(self.draft['notes'], [])
        self.assertLess(abs(self.draft['body'] - 3000), 60)
        self.assertEqual(self.draft['tris'], self.draft['body'] + self.draft['pieces'])
        lo, hi = ck.bounds([self.ob])
        self.assertAlmostEqual(float(lo[2]), 0.0, delta=0.05, msg='the soles stand on the floor')
        self.assertAlmostEqual(float(lo[0]), -float(hi[0]), delta=0.02, msg='built symmetric')

    def test_a_mirrored_body_is_mirrored_exactly_and_none_of_it_is_folded_back(self):
        V, T = body(self.ob)
        used = V[np.unique(T)]
        have = {tuple(row) for row in np.round(used, 5).tolist()}
        lone = [row for row in np.round(used * (-1, 1, 1), 5).tolist() if tuple(row) not in have]
        self.assertEqual(lone, [], 'every vertex of the body has its twin across the middle plane')
        self.assertEqual(len(self.c.flips(V, T)), 0)
        self.assertTrue(self.c.mirrored() and self.c.symmetric(), 'built mirrored: a paint on one side does not count')

    def test_a_body_is_mirrored_when_it_is_built_so(self):
        c = pet()
        self.assertTrue(c.mirrored())
        c.ball('Spot', (0.3, 0.1, 1.4), 0.2, op='paint', look='Pink')
        self.assertTrue(c.mirrored(), 'a paint shapes nothing')
        c.ball('Lump', (0.3, 0.1, 1.5), 0.2, bone='Body', look='Fur')
        self.assertFalse(c.mirrored(), 'a lump on one side')
        c = pet()
        c.tube('Curl', [(0, 1.5, 1.8), (0.3, 1.7, 1.9)], [0.1, 0.06], bone='Tail', into='Tail', look='Fur')
        self.assertFalse(c.mirrored(), 'a tail hooked to one side')
        c = pet()
        next(v for v in c.volumes if v.name == 'LegF_R').p['ra'] = 0.3
        self.assertFalse(c.mirrored(), 'a twin of another size')
        ob = pet().build(draft=1500)['mesh']
        V, T = body(ob)
        self.assertEqual(int((np.abs(V[np.unique(T)][:, 0]) < 1e-9).sum()) > 10, True, 'the two halves share the vertices of the middle plane')

    def test_the_height_is_known_before_a_build_and_is_the_creature_s_own(self):
        c = pet()
        lo, hi = ck.bounds([self.ob])
        self.assertAlmostEqual(c.height(), float(hi[2] - lo[2]), delta=0.25, msg='from the volumes\' boxes, a little over')
        self.assertAlmostEqual(self.c.height(), float(hi[2]), delta=0.02, msg='the same after the build has used the pieces up')
        self.assertAlmostEqual(c.tol(), c.tol_px * c.height() / c.hero_px)
        with self.assertRaisesRegex(ValueError, 'no volume or piece yet'):
            ck.Creature('Empty').height()
        up = ck.Creature('Flyer', hero_px=200)
        up.bone('Root', (0, 0, 0))
        up.ball('Body', (0, 0, 3.0), 0.5, bone='Root')
        self.assertAlmostEqual(up.height(), 1.0, delta=0.01, msg='not the air under one built off the floor')

    def test_a_turned_volume_s_box_is_its_own(self):
        c = ck.Creature('Box')
        c.bone('Root', (0, 0, 0))
        plain = c.ball('A', (0, 0, 1), (0.2, 0.9, 0.3), bone='Root').aabb()
        turned = c.ball('B', (0, 0, 1), (0.2, 0.9, 0.3), rot=(0, 0, 1.5), bone='Root').aabb()
        self.assertLess(float(np.abs(turned[1] - plain[1]).max()), 0.03, 'a turn of 1.5 degrees is not the widest radius each way')
        quarter = c.box('C', (0, 0, 1), (0.2, 0.9, 0.3), rot=(0, 0, 90), bone='Root').aabb()
        self.assertLess(float(np.abs(quarter[1] - (0.9, 0.2, 1.3)).max()), 1e-6)

    def test_what_stands_in_a_cut_s_space_is_its_own(self):
        c = ck.Creature('Pot', hero_px=200)
        c.bone('Root', (0, 0, 0))
        c.bone('Body', (0, 0, 2.0), tail=(0, 0, 3.0), parent='Root')
        c.bone('Leg_L', (0.6, 0, 1.2), tail=(0.6, 0, 0.0), parent='Body', mirror=True)
        c.ball('Belly', (0, 0, 2.0), (1.5, 1.5, 2.0), bone='Body')          # reaches the floor
        c.box('Under', (0, 0, 0.6), (3, 3, 0.6), round=0.0, op='cut', k=0.1)  # cut level at z = 1.2
        c.cone('Leg_L', (0.6, 0, 1.3), (0.6, 0, 0.25), 0.25, 0.25, bone='Leg_L', into='Belly', k=0.15, mirror=True)
        ob = c.build(draft=2000)['mesh']
        self.assertEqual(c.notes, [], 'no fused note for legs that stand where the belly was cut away')
        V, _ = body(ob)
        sole = int(np.argmin(((V - (0.6, 0, 0.0)) ** 2).sum(1)))
        mine = {ob.vertex_groups[g.group].name: g.weight for g in ob.data.vertices[sole].groups}
        self.assertGreater(mine.get('Leg_L', 0.0), 0.9, mine)
        self.assertEqual(c.part((0.6, 0, 0.1)), 'Leg_L')
        self.assertEqual(c.part((0.0, 0, 4.0)), 'Belly')

    def test_a_draft_on_the_final_grid_passes_the_gate_unpainted(self):
        c = pet()
        built = c.build(draft='final')
        self.assertEqual(built['notes'], [])
        self.assertLess(abs(built['body'] - 8000), 100)
        self.assertAlmostEqual(built['voxel'], c._span() / 200, delta=1e-6, msg="the final build's own grid")
        bare = ck.check(built['mesh'], built['armature'], painted=False)
        self.assertEqual((bare['ok'], bare['errors']), (True, []))
        full = ck.check(built['mesh'], built['armature'])
        self.assertFalse(full['ok'])
        self.assertTrue(any('UV' in e for e in full['errors']), full['errors'])

    def test_side_names_pair_in_all_three_forms(self):
        self.assertEqual([ck.flip(n) for n in ('Ear_L', 'Leg_FL', 'Wing_L2', 'Body')], ['Ear_R', 'Leg_FR', 'Wing_R2', 'Body'])
        self.assertEqual([ck.sided(n) for n in ('Ear_L', 'Leg_FL', 'Wing_L2', 'Body', 'Left')], [True, True, True, False, False])
        with self.assertRaisesRegex(ValueError, 'mirror needs a side'):
            pet().ball('Spot', (0, 0, 1), 0.1, op='paint', look='Pink', mirror=True)

    def test_into_takes_a_tube_by_its_own_name(self):
        c = pet()
        c.ball('Tuft', (0, 1.5, 1.85), 0.14, bone='Tail', into='Tail', look='Fur')
        with self.assertRaisesRegex(ValueError, 'not an added volume built before it'):
            c.ball('Lump', (0, 0, 1.6), 0.2, bone='Body', into='Nothing', look='Fur')

    def test_facing_belongs_to_a_paint_and_mirrors(self):
        with self.assertRaisesRegex(ValueError, 'facing is a direction'):
            pet().ball('Hump', (0, 0.1, 1.5), 0.3, bone='Body', look='Fur', facing=(0, 0, 1))
        with self.assertRaisesRegex(ValueError, 'facing is a direction'):
            pet().ball('Mark', (0, 0.1, 1.5), 0.3, op='paint', look='Pink', facing=(0, 0, 0))
        left, right = (next(v for v in self.c.volumes if v.name == n) for n in ('EarIn_L', 'EarIn_R'))
        self.assertAlmostEqual(sum(x * x for x in left.facing), 1.0, places=6)
        for mine, twin, sign in zip(left.facing, right.facing, (-1, 1, 1)):
            self.assertAlmostEqual(twin, sign * mine, places=9)


class Forms(unittest.TestCase):
    """The piece makers, each a closed mesh wound outward."""

    @staticmethod
    def tris(t):
        return sum(len(f.verts) - 2 for f in t.faces)

    def test_a_lathe_turns_a_profile_into_regular_facets(self):
        drum = ck.lathe([(0, 1.0), (1.0, 1.0)], sides=8)
        self.assertTrue(closed(drum))
        self.assertEqual(self.tris(drum), 2 * 8 + 2 * 6, 'a band of 8 quads and two caps')
        self.assertAlmostEqual(drum.calc_volume(signed=True), 4 * np.sin(np.pi / 4), places=4)
        egg = ck.lathe([(0, 0), (0.3, 0.5), (0.9, 0.4), (1.2, 0)], sides=12, at=(0, 0, 1), axis=(0, -1, 0))
        self.assertTrue(closed(egg))
        self.assertEqual(self.tris(egg), 12 + 2 * 12 + 12, 'a point, a band and a point')
        ys = [v.co.y for v in egg.verts]
        self.assertAlmostEqual(min(ys), -1.2, places=6, msg='the distances run along the axis')
        with self.assertRaisesRegex(ValueError, 'two points of radius 0'):
            ck.lathe([(0, 0), (0.5, 0), (1, 1)])

    def test_a_dome_stands_on_the_skin_and_a_ball_takes_rings(self):
        d = ck.dome((1, 0, 2), (1, 0, 0), 0.3, height=0.2, sink=0.05)
        self.assertTrue(closed(d))
        self.assertEqual(self.tris(d), 58, '10 sides and 3 rings')
        xs = [v.co.x for v in d.verts]
        self.assertAlmostEqual(max(xs), 1.2, places=6, msg='height proud of the skin')
        self.assertAlmostEqual(min(xs), 0.95, places=6, msg='its base sunk under it')
        b = ck.ball((0, 0, 1), (0.5, 0.4, 0.3), sides=12, rings=6)
        self.assertTrue(closed(b))
        self.assertEqual(self.tris(b), 2 * 12 * 5)
        self.assertEqual(self.tris(ck.ball((0, 0, 1), 0.5, detail=2)), 80)

    def test_a_web_is_a_closed_skin_between_two_edges(self):
        lead = [(0.2, 0.6, 1.7), (0.8, 0.66, 2.0), (1.3, 0.72, 2.1), (1.8, 0.78, 2.07), (2.2, 0.82, 1.78)]
        trail = [(0.2, 0.66, 1.3), (0.7, 0.72, 1.35), (1.05, 0.78, 1.43), (1.6, 0.8, 1.6), (2.2, 0.82, 1.78)]  # they meet at the tip
        plain, bat = ck.web(lead, trail, thick=0.04), ck.web(lead, trail, thick=0.04, across=3, scallop=0.15)
        self.assertTrue(closed(plain) and closed(bat))
        self.assertGreater(len(bat.verts), len(plain.verts), 'a scalloped edge takes rows between the ribs')
        self.assertGreaterEqual(min(v.co.z for v in bat.verts), 1.3 - 1e-6, 'drawn in toward the leading edge, never past the trail')
        with self.assertRaisesRegex(ValueError, 'same number'):
            ck.web(lead, trail[:-1])

    def test_a_horn_s_sunk_base_keeps_its_radius(self):
        h = ck.horn([(0, 0, 2), (0, 0, 3)], 0.2, sink=0.3)
        self.assertTrue(closed(h))
        self.assertAlmostEqual(min(v.co.z for v in h.verts), 1.7, places=6)
        at_skin = max(np.hypot(v.co.x, v.co.y) for v in h.verts if abs(v.co.z - 2.0) < 1e-6)
        self.assertAlmostEqual(at_skin, 0.2, places=6, msg='what shows is as thick as asked')

    def test_a_block_is_a_box_that_tapers_turns_and_bevels(self):
        b = ck.block((1, 2, 3), (0.5, 0.25, 1.0))
        self.assertTrue(closed(b))
        self.assertEqual(self.tris(b), 12)
        lo = [min(v.co[i] for v in b.verts) for i in range(3)]
        hi = [max(v.co[i] for v in b.verts) for i in range(3)]
        self.assertEqual([round(x, 6) for x in lo + hi], [0.5, 1.75, 2.0, 1.5, 2.25, 4.0], 'half sizes are measured to the faces')
        ear = ck.block((0, 0, 1), (0.2, 0.1, 0.5), taper=(0.5, 1.0))
        top = [v.co for v in ear.verts if v.co.z > 1.4]
        self.assertAlmostEqual(max(v.x for v in top), 0.1, places=6, msg='the +Z face narrowed across, not through')
        self.assertAlmostEqual(max(v.y for v in top), 0.1, places=6)
        turned = ck.block((0, 0, 0), (1.0, 0.2, 0.2), rot=(0, 0, 90))
        self.assertAlmostEqual(max(v.co.y for v in turned.verts), 1.0, places=6, msg='rot as a volume takes it')
        soft = ck.block((0, 0, 0), (0.5, 0.5, 0.5), bevel=0.05)
        self.assertTrue(closed(soft))
        self.assertEqual(self.tris(soft), 44)
        self.assertAlmostEqual(max(v.co.x for v in soft.verts), 0.5, places=6, msg='a bevel cuts the edges and keeps the size')

    def test_a_creature_of_blocks_alone_builds_and_passes_the_unpainted_gate(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        c = ck.Creature('Boxy', hero_px=200)
        c.bone('Root', (0, 0, 0))
        c.bone('Body', (0, 0.3, 0.9), tail=(0, -0.4, 0.9), parent='Root')
        c.bone('Head', (0, -0.45, 1.2), tail=(0, -0.9, 1.3), parent='Body')
        c.bone('Leg_L', (0.25, 0, 0.6), tail=(0.25, 0, 0.0), parent='Body', mirror=True)
        c.piece('Trunk', ck.block((0, 0, 0.9), (0.4, 0.6, 0.32)), 'Body', smooth=False)
        c.piece('Skull', ck.block((0, -0.75, 1.25), (0.3, 0.3, 0.28)), 'Head', smooth=False)
        c.piece('Leg_L', ck.block((0.25, 0, 0.31), (0.12, 0.12, 0.31)), 'Leg_L', smooth=False, mirror=True)
        built = c.build()
        self.assertEqual(built['notes'], [])
        self.assertEqual((built['tris'], built['body']), (48, 0), 'four boxes of 12 triangles and no body')
        report = ck.check(built['mesh'], built['armature'], painted=False)
        self.assertEqual((report['ok'], report['errors']), (True, []))
        self.assertAlmostEqual(c.height(), 1.53, delta=0.001)

    def test_a_ray_meets_a_piece_and_gives_its_normal(self):
        c = ck.Creature('Rock')
        c.bone('Root', (0, 0, 0))
        c.piece('Stone', ck.ball((0, 0, 1), 0.5, detail=4), 'Root')
        at, n = c.hit((0, -5, 1), (0, 1, 0), normal=True)
        self.assertLess(float(np.abs(np.array(at) - (0, -0.5, 1)).max()), 0.01)
        self.assertGreater(float(np.array(n) @ (0, -1, 0)), 0.98)
        self.assertIsNone(c.hit((0, -5, 3), (0, 1, 0)))


class Reduce(unittest.TestCase):
    """What the reduction does with level faces, straight strips and pieces that follow the skin."""

    def setUp(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)

    def test_level_faces_are_dissolved_and_a_tube_s_strips_are_not(self):
        dome = ck.Creature('Dome', hero_px=200)
        dome.bone('Root', (0, 0, 0))
        dome.ball('Body', (0, 0, 0.6), (1.2, 1.2, 1.4), bone='Root')
        dome.box('Floor', (0, 0, -1.0), (3, 3, 1.0), round=0.0, op='cut', k=0.02)
        dome.dense()
        self.assertIn('Flat', dome._source().modifiers, 'a level underside')
        built = dome.build(tris=300, poses=[], flat=True)
        self.assertEqual(built['notes'], [])
        V, T = body(built['mesh'])
        self.assertEqual(len(dome.flips(V, T)), 0)
        self.assertEqual(ck.check(built['mesh'], built['armature'], painted=False)['errors'], [])
        self.assertLess(built['floor']['rest_px'], 8.0, 'the triangles went to the dome, not into its level underside')
        tube = ck.Creature('Tube', hero_px=200)
        tube.bone('Root', (0, 0, 0))
        tube.cone('Body', (0, -3.5, 0.4), (0, 3.5, 0.4), 0.4, 0.3, bone='Root')
        tube.dense()
        self.assertNotIn('Flat', tube._source().modifiers, 'a strip along a cone is level one way only')
        draft = tube.build(draft=True)
        V, T = body(draft['mesh'])
        tri = V[T]
        area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
        longest = np.max([np.linalg.norm(tri[:, i] - tri[:, (i + 1) % 3], axis=1) for i in range(3)], axis=0)
        self.assertEqual(int((2 * area / longest ** 2 < 0.02).sum()), 0, 'no slivers along the tube')

    def test_a_skin_bound_piece_follows_the_body_under_it(self):
        c = ck.Creature('Blob', hero_px=300)
        c.bone('Root', (0, 0, 0))
        c.bone('Low', (0, 0, 0.2), parent='Root')
        c.bone('High', (0, 0, 1.6), tail=(0, 0, 2.8), parent='Low')
        c.cone('Body', (0, 0, 0.9), (0, 0, 2.2), 0.9, 0.7, bone=('Low', 'High'))
        tufts, roots = [], []
        for z in (0.6, 1.2, 1.6, 2.0, 2.5):
            at, n = c.hit((3, 0, z), (-1, 0, 0), normal=True)
            roots.append(at)
            tufts.append(ck.horn([at, tuple(np.array(at) + np.array(n) * 0.25)], 0.06, sides=5, steps=1, sink=0.05))
        c.piece('Tufts', ck.joined(*tufts), 'skin')
        c.piece('Ring', ck.lathe([(0, 1.4), (0.15, 1.4)], sides=16, at=(0, 0, 3.6)), 'High')
        built = c.build(draft=2000)
        ob = built['mesh']
        self.assertEqual(len(built['notes']), 1)
        self.assertRegex(built['notes'][0], 'Ring touches nothing .*floating=True')
        want, names = c.weigh(np.array(roots))
        want = want[:, list(names).index('High')]
        self.assertGreater(float(np.ptp(want)), 0.8, 'the body changes bone along the tufts')
        co = np.array([v.co[:] for v in ob.data.vertices])
        high = ob.vertex_groups['High'].index
        for at, share in zip(roots, want):
            tip = int(np.argmin(((co - (np.array(at) + (0.25, 0, 0))) ** 2).sum(1)))
            got = sum(g.weight for g in ob.data.vertices[tip].groups if g.group == high)
            self.assertAlmostEqual(got, float(share), delta=0.02)
        self.assertLess(max(abs(sum(g.weight for g in v.groups) - 1) for v in ob.data.vertices), 1e-3)
        bare = ck.Creature('Bare')
        bare.bone('Root', (0, 0, 0))
        bare.piece('P', ck.ball((0, 0, 1), 0.5), 'skin')
        with self.assertRaisesRegex(ValueError, 'needs a body'):
            bare.build(draft=True)


class Camera(Kit):
    def test_the_camera_is_square_and_a_top_view_turns_with_the_azimuth(self):
        lo, hi = ck.bounds([self.ob])
        for az, el, lens in ((0, 0, None), (35, 18, None), (200, 60, 2.5), (90, 90, None)):
            v = ck._camera(lo, hi, az, el, lens)
            right, up, eye = (np.array(v[k]) for k in ('right', 'up', 'eye'))
            for a, b in ((right, up), (right, eye), (up, eye)):
                self.assertAlmostEqual(float(a @ b), 0.0, places=6)
            self.assertEqual((v['ortho'] is None, v['tan'] is None), (lens is not None, lens is None))
        front, side = (np.array(ck._camera(lo, hi, az, 90)['up']) for az in (0, 90))
        self.assertLess(float(front @ side), 0.01, 'from straight above, the picture turns as the azimuth does')
        self.assertAlmostEqual(float(np.array(ck._camera(lo, hi, 0, 0)['eye']) @ (0, -1, 0)), 1.0, places=6, msg='azimuth 0 stands in front')
        self.assertAlmostEqual(float(np.array(ck._camera(lo, hi, 90, 0)['eye']) @ (1, 0, 0)), 1.0, places=6, msg='azimuth 90 at its left side')
        with self.assertRaisesRegex(ValueError, 'lens'):
            ck._camera(lo, hi, 0, 0, 0.5)

    def test_a_close_camera_draws_the_near_end_larger(self):
        frame = ((-1.0, -1.6, 0.0), (1.0, 1.6, 2.8))  # plain tuples frame a picture too
        flat, close = (pixels(ck.render([self.ob], self.file(f'front_{i}.png'), 0, 5, 200, 'mask', frame=frame, lens=lens))[..., 3] > 127
                       for i, lens in enumerate((None, 1.2)))

        def widths(m):  # the head's width over the feet's spread, both seen from the front
            rows = np.nonzero(m.any(1))[0]
            top, low = rows[0] + (rows[-1] - rows[0]) // 4, rows[-1] - 3
            return (np.ptp(np.nonzero(m[top])[0]) + 1) / (np.ptp(np.nonzero(m[low])[0]) + 1)

        self.assertGreater(widths(close), widths(flat) * 1.08, 'the head stands nearer the camera than the hind legs')

    def test_a_turntable_lists_what_it_drew(self):
        index = ck.turntable([self.ob], self.file('table'), azimuths=(0, 90), elevations=(0, 30), size=48, lenses=(None, 2.5))
        self.assertEqual(len(index), 8)
        self.assertEqual({e['file'] for e in index} >= {'az000_el00.png', 'az090_el30_d250.png'}, True)
        self.assertEqual(json.load(open(self.file('table/index.json'))), index)
        for e in index:
            self.assertTrue(os.path.isfile(self.file('table/' + e['file'])), e)


class Shell(unittest.TestCase):
    """A rigid part with its own material: a glass dome on a head."""

    @classmethod
    def setUpClass(cls):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        c = ck.Creature('Visitor', hero_px=300)
        c.bone('Root', (0, 0, 0))
        c.bone('Body', (0, 0, 0.9), tail=(0, 0, 1.6), parent='Root')
        c.bone('Head', (0, 0, 1.7), tail=(0, 0, 2.4), parent='Body')
        c.cone('Trunk', (0, 0, 0.5), (0, 0, 1.4), 0.5, 0.35, bone='Body', look='Skin')
        c.ball('Skull', (0, 0, 2.0), (0.4, 0.4, 0.45), bone='Head', k=0.1, look='Skin')
        c.ball('Stripe', (0, -0.4, 2.0), (0.12, 0.3, 0.5), op='paint', look='Stripe')
        c.shell('Dome', ck.ball((0, 0, 2.05), 0.75, detail=3), 'Head', color='#C6E2CD', alpha=0.35)
        with cls.assertRaisesRegex(cls, ValueError, 'not defined'):
            c.shell('Bad', ck.ball((0, 0, 1), 0.1), 'Nowhere')
        cls.c, cls.built = c, c.build(draft=3000)
        cls.mesh, cls.arm, cls.shells = cls.built['mesh'], cls.built['armature'], cls.built['shells']
        cls.maps = cp.paint(c, cls.mesh, {'Skin': '#90B1AD', 'Stripe': '#73655D'}, cls.dir, 'Visitor')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def file(self, name):
        return os.path.join(self.dir, name)

    def test_it_is_its_own_object_and_rides_its_bone(self):
        self.assertEqual([o.name for o in self.shells], ['Visitor_Dome'])
        self.assertEqual(self.built['tris'], len(self.mesh.data.polygons), 'no part of the skinned mesh')
        self.assertAlmostEqual(float(ck.bounds([self.mesh] + self.shells)[1][2]), 2.8, delta=0.01)
        rest = ck.bounds(self.shells)[1]
        bone = self.arm.pose.bones['Head']
        bone.rotation_mode = 'XYZ'
        bone.rotation_euler = (0.6, 0, 0)
        bpy.context.view_layer.update()
        moved = ck.bounds(self.shells)[1]
        bone.rotation_euler = (0, 0, 0)
        bpy.context.view_layer.update()
        self.assertGreater(float(np.abs(moved - rest).max()), 0.1)
        report = ck.check(self.mesh, self.arm)
        self.assertEqual((report['ok'], report['tris']), (True, self.built['tris']))

    def test_clay_and_paint_show_through_it_and_the_outline_counts_it(self):
        both = [self.mesh] + self.shells
        frame = ck.bounds(both)
        bare = pixels(ck.render([self.mesh], self.file('bare.png'), 0, 5, 300, 'clay', frame=frame))[..., 3] > 250
        row = int(np.nonzero(bare.any(1))[0][0] + 20)           # a row through the head
        head = np.nonzero(bare[row])[0]
        mid, glass = int(head.mean()), int(head[0] - 12)         # on the head, and beside it inside the dome
        clay = pixels(ck.render(both, self.file('clay.png'), 0, 5, 300, 'clay'))
        self.assertGreater(float(np.abs(clay[row, mid, :3] - clay[row, glass, :3]).max()), 10, 'the head shows under the glass')
        self.assertGreater(clay[row, glass, 3], 60, 'and the glass itself is drawn')
        self.assertEqual(tuple(round(v, 3) for v in self.shells[0].color), (1.0, 1.0, 1.0, 1.0), 'its own colour is put back')
        mask = pixels(ck.render(both, self.file('mask.png'), 0, 5, 300, 'mask'))
        self.assertGreater(float(mask[row, glass].min()), 250)
        flat = pixels(ck.render(both, self.file('flat.png'), 0, 5, 300, 'flat'))
        self.assertGreater(float(np.abs(flat[row, mid, :3] - flat[row, glass, :3]).max()), 10, 'the stripe shows through it')

    def test_it_is_exported_apart_and_carried_in_the_bundle(self):
        out = ck.export(self.mesh, self.arm, self.file('Visitor.fbx'), shells=self.shells)
        one = out['shells'][0]
        self.assertTrue(os.path.isfile(out['path']) and os.path.isfile(one['path']))
        self.assertTrue(one['path'].endswith('Visitor_Dome.fbx'))
        self.assertEqual({k: one[k] for k in ('name', 'bone', 'tris', 'alpha', 'material')},
                         {'name': 'Dome', 'bone': 'Head', 'tris': 320, 'alpha': 0.35, 'material': 'Glass'})
        self.assertEqual([o.name for o in bpy.data.objects if o.type == 'MESH'], ['Visitor', 'Visitor_Dome'], 'nothing left behind')
        made = ck.bundle(self.mesh, self.arm, self.file('Visitor.creature.json'), {'Color': self.maps['color']}, shells=self.shells)
        self.assertEqual(made['shells'], ['Dome'])
        self.assertEqual([os.path.basename(f) for f in made['files']], ['Visitor.creature_Color.rgba'])
        data = json.load(open(made['path']))
        shell = data['Shells'][0]
        P = np.frombuffer(base64.b64decode(shell['P']), '<f4').reshape(-1, 3)
        F = np.frombuffer(base64.b64decode(shell['F']), '<u2').reshape(-1, 3)
        self.assertEqual((shell['Bone'], shell['Color'], shell['Material'], shell['Faces']), ('Head', [198, 226, 205], 'Glass', 320))
        self.assertAlmostEqual(shell['Transparency'], 0.65, places=6)
        self.assertEqual((len(P), len(F), int(F.max())), (shell['Vertices'], 320, shell['Vertices'] - 1))
        self.assertLess(float(np.abs(P.min(0) + P.max(0)).max()), 1e-4, 'about its own middle')
        self.assertAlmostEqual(data['Centre'][1] + shell['At'][1] + float(P[:, 1].max()), 2.8, delta=0.01, msg="placed from the creature's middle, y up")
        self.assertEqual(ck.bundle(self.mesh, self.arm, self.file('Bare.creature.json'))['shells'], [])

    def test_beside_draws_the_reference_and_the_model_at_one_height(self):
        both = [self.mesh] + self.shells
        ref = ck.render(both, self.file('ref.png'), 25, 15, 500, 'paint', lens=3.0)
        try:
            found = ck.match(both, ref, self.file('match'), view={'azimuth': 25, 'elevation': 15, 'lens': 3.0}, paint=True)
        except RuntimeError as exc:
            self.skipTest(f'no system Python with numpy and Pillow for ref_match.py: {exc}')
        self.assertEqual(found['ref'], os.path.abspath(ref))
        px = pixels(ck.beside(both, found, self.file('beside.png'), size=400))
        self.assertLess(abs(px.shape[0] - 422), 40, px.shape)
        self.assertGreater(px.shape[1], 500)
        half = px.shape[1] // 2
        left, right = (np.nonzero((np.abs(px[:, a:b, :3] - px[2, 2, :3]).max(-1) > 12).any(1))[0] for a, b in ((0, half), (half, px.shape[1])))
        self.assertLess(abs(np.ptp(left) - np.ptp(right)), 24, 'both creatures the same height')


class Sheet(Kit):
    def test_cells_are_labelled_fitted_and_stand_on_a_ground_they_read_against(self):
        px = pixels(ck.sheet([self.ob], self.file('sheet.png'), modes=('clay', 'looks'), size=200))
        self.assertGreater(px.shape[1], 3 * 200, 'four cells across')
        label = px[4:18, 4:100, :3]
        self.assertGreater(float(label.max()), 215, 'a label in the first cell')
        self.assertLess(float(px[30, 2, :3].max()), 60, 'on the dark ground')
        for m in self.ob.data.materials:
            m.diffuse_color = (0.01, 0.01, 0.012, 1)
        dark = pixels(ck.sheet([self.ob], self.file('dark.png'), views=('left',), modes=('looks',), size=200))
        self.assertGreater(float(dark[-3, 3, :3].min()), 170, 'a dark creature on the light ground')
        self.assertLess(dark.shape[0], 200 + 40, 'the cell is as tall as the creature, not a square')
        close = pixels(ck.sheet([self.ob], self.file('close.png'), views=('front', 'left'), frame=EARS, size=160, labels=False))
        self.assertEqual(close.shape[:2], (160, 320), 'a close-up keeps the frame it was given')

    def test_the_painted_light_is_level_from_side_to_side(self):
        c = ck.Creature('Ball')
        c.bone('Root', (0, 0, 0))
        c.piece('B', ck.ball((0, 0, 1), 1.0, detail=4), 'Root', look='Grey')
        ob = c.build(draft=True)['mesh']
        for m in ob.data.materials:
            m.diffuse_color = (0.5, 0.5, 0.5, 1)
        px = pixels(ck.render([ob], self.file('ball.png'), 0, 8, 200, 'looks'))
        lum = px[..., :3].mean(-1)
        ys, xs = np.nonzero(px[..., 3] > 250)
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()

        def spot(fx, fy):
            x, y = int(x0 + fx * (x1 - x0)), int(y0 + fy * (y1 - y0))
            return float(lum[y - 3:y + 4, x - 3:x + 4].mean())

        self.assertAlmostEqual(spot(0.15, 0.5), spot(0.85, 0.5), delta=8)
        self.assertGreater(spot(0.5, 0.15), spot(0.5, 0.85) + 25, 'and comes from above')
        bpy.data.objects.remove(ob)


class Locate(Kit):
    """locate() through a camera that is known exactly: the picture is the render's own frame."""

    def found(self, az, el, lens, size=400):
        cam = ck._camera(*ck.bounds([self.ob]), az, el, lens)
        return {'camera': {**cam, 'size': size}, 'shape': {'frame': {'bbox': [0, 0, size, size], 'scale': 1.0, 'shift': [0.0, 0.0]}}}, cam

    @staticmethod
    def seen(cam, P):
        """Where a point of the creature falls in the picture, in fractions of it (x from the left, y from the top)."""
        at, right, up, eye = (np.array(cam[k]) for k in ('at', 'right', 'up', 'eye'))
        v = np.array(P, float) - at
        wide = cam['ortho'] or 2 * cam['tan'] * float(-v @ eye)
        return float(v @ right / wide + 0.5), float(0.5 - v @ up / wide)

    def test_points_come_back_as_studs(self):
        true = {'nose': (0.0, -1.6, 1.55), 'sole': (0.4, -0.38, 0.0), 'ear': (0.5, -0.7, 2.75), 'knee': (0.4, 0.56, 0.4)}
        for az, el, lens in ((40, 25, None), (310, 30, 2.5), (60, 45, 1.6)):
            found, cam = self.found(az, el, lens)
            got = ck.locate(found, {'nose': self.seen(cam, true['nose']), 'sole': (self.seen(cam, true['sole']), 'floor'),
                                    'ear': (self.seen(cam, true['ear']), self.seen(cam, (-0.5, -0.7, 2.75))),
                                    'knee': (self.seen(cam, true['knee']), ('x', 0.4))})
            for name, P in true.items():
                self.assertLess(float(np.abs(np.array(got[name]) - np.array(P)).max()), 0.002, (name, az, el, lens, got[name]))

    def test_a_point_seen_edge_on_is_refused(self):
        side, cam = self.found(90, 5, None)
        with self.assertRaisesRegex(ValueError, 'edge on'):
            ck.locate(side, {'sole': (self.seen(cam, (0.4, -0.38, 0.0)), 'floor')})  # the floor from 5 degrees above it
        front, cam = self.found(0, 10, None)
        with self.assertRaisesRegex(ValueError, 'edge on'):
            ck.locate(front, {'nose': self.seen(cam, (0.0, -1.6, 1.55))})  # the middle plane from the front
        with self.assertRaisesRegex(ValueError, 'along one line'):
            ck.locate(front, {'ear': (self.seen(cam, (0.5, -0.7, 2.75)), self.seen(cam, (-0.5, -0.7, 2.75)))})
        quarter, cam = self.found(40, 25, None)
        with self.assertRaisesRegex(ValueError, 'not\\s+one feature and its twin'):
            ck.locate(quarter, {'ear': (self.seen(cam, (0.5, -0.7, 2.75)), self.seen(cam, (-0.4, 0.58, 0.0)))})
        with self.assertRaisesRegex(ValueError, 'where is'):
            ck.locate(quarter, {'nose': ((0.5, 0.5), 'middle')})


class Paint(Kit):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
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
        self.assertLessEqual(built['floor']['rest_px'], c.tol_px * 1.05)
        self.assertLessEqual(built['floor']['posed_px'], c.pose_px * 1.05)
        self.assertLess(built['tris'], 6000, 'a pet 200 px tall needs a few thousand triangles, never the cap')
        self.assertEqual(report['bones'], 10)


class Match(Kit):
    """A render of the pet from a known camera is the reference: the search finds that camera."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ref = ck.render([cls.ob], os.path.join(cls.dir, 'ref.png'), 40, 25, 400, 'clay', lens=3.0)
        try:
            cls.found = ck.match([cls.ob], cls.ref, os.path.join(cls.dir, 'match'))
        except RuntimeError as exc:
            raise unittest.SkipTest(f'no system Python with numpy and Pillow for ref_match.py: {exc}')

    def test_its_own_render_is_found(self):
        view, shape = self.found['view'], self.found['shape']
        self.assertLessEqual(abs(view['azimuth'] - 40), 1)
        self.assertLessEqual(abs(view['elevation'] - 25), 1)
        self.assertTrue(view['lens'] and 2.25 <= view['lens'] <= 4.0, view)
        self.assertGreater(shape['iou'], 0.96)
        self.assertLess(shape['outline']['max'], 2.0)
        self.assertEqual((shape['missing']['blobs'], shape['extra']['blobs']), ([], []))
        for key in ('overlay', 'clay'):
            self.assertTrue(os.path.isfile(self.found[key]), key)

    def test_a_locked_view_searches_nothing(self):
        again = ck.match([self.ob], self.ref, self.file('again'), view=self.found['view'])
        self.assertIsNone(again['fit'])
        self.assertEqual(again['view'], self.found['view'])
        self.assertAlmostEqual(again['shape']['iou'], self.found['shape']['iou'], delta=0.005)

    def test_a_view_that_carries_its_place_keeps_the_camera_there(self):
        cam = ck._camera(*ck.bounds([self.ob]), 40, 25, 3.0)
        again = ck.match([self.ob], self.ref, self.file('placed'), view={'azimuth': 0, 'elevation': 0, 'lens': None, 'at': cam['at']})
        view = again['view']
        self.assertAlmostEqual(view['azimuth'], 40, delta=0.05)
        self.assertAlmostEqual(view['elevation'], 25, delta=0.05)
        self.assertAlmostEqual(view['lens'], 3.0, delta=0.01)
        self.assertEqual(view['at'], cam['at'])
        self.assertGreater(again['shape']['iou'], 0.97)
        self.assertEqual(again['notes'], [])

    def box(self):
        if not hasattr(Match, '_box'):
            Match._box = ck._ref_match(None, 'measure', self.ref, '--out', self.file('measure'))['bbox']
        return Match._box

    def seen(self, P):
        """Where a point of the pet falls in the reference, in fractions of its bbox (as grid.png labels them)."""
        cam, box = ck._camera(*ck.bounds([self.ob]), 40, 25, 3.0), self.box()
        x, y = Locate.seen(cam, P)
        return (x * 400 - box[0]) / (box[2] - box[0]), (y * 400 - box[1]) / (box[3] - box[1])

    def test_marked_pairs_find_the_camera_before_any_model(self):
        pairs = {'ear': (0.5, -0.7, 2.75), 'ear_root': (0.3, -0.72, 2.0), 'front': (0.4, -0.38, 0.0), 'back': (0.4, 0.58, 0.0)}
        points = {n: (self.seen(P), self.seen((-P[0], P[1], P[2]))) + (('floor',) if P[2] == 0 else ()) for n, P in pairs.items()}
        points['nose'] = (self.seen((0.0, -1.6, 1.55)), 'mid')
        got = ck.solve_view(self.ref, points, height=2.75, top='ear', front='nose', origin=('front', -0.38))
        self.assertAlmostEqual(got['view']['azimuth'], 40, delta=2.0)
        self.assertAlmostEqual(got['view']['elevation'], 25, delta=2.0)
        self.assertLess(got['rms'], 0.6, 'percent of the bbox height')
        for name, P in pairs.items():
            self.assertLess(float(np.abs(np.array(got['points'][name]) - np.array(P)).max()), 0.12, (name, got['points'][name]))
        self.assertLess(float(np.abs(np.array(got['points']['nose']) - (0.0, -1.6, 1.55)).max()), 0.15, got['points']['nose'])
        placed = ck.match([self.ob], self.ref, self.file('solved'), view=got['view'])
        self.assertGreater(placed['shape']['iou'], 0.9, 'the solved camera, with no search')
        self.assertEqual(got['ref'], self.ref)
        loose = ck.solve_view(self.ref, points, height=2.75, top='ear', front='nose')
        shift = loose['points']['front'][1] + 0.38
        self.assertAlmostEqual(loose['points']['ear'][1] - shift, -0.7, delta=0.12, msg='with no origin, off along the body by one length')
        self.assertAlmostEqual(loose['view']['at'][1] - shift, got['view']['at'][1], delta=0.01)
        with self.assertRaisesRegex(RuntimeError, 'pair'):
            ck.solve_view(self.ref, {'ear': points['ear']})

    def test_a_marking_is_carried_onto_the_skin(self):
        flank = self.c.hit((3, 0.1, 1.0), (-1, 0, 0))
        got = ck.locate(self.found, {'spot': (self.seen(flank), 'surface')}, on=[self.ob])
        self.assertLess(float(np.abs(np.array(got['spot']) - np.array(flank)).max()), 0.1, got)
        with self.assertRaisesRegex(ValueError, 'needs on='):
            ck.locate(self.found, {'spot': (self.seen(flank), 'surface')})
        detail = ck.locate(self.found, {'ear': (self.seen((0.5, -0.7, 2.75)), self.seen((-0.5, -0.7, 2.75)))}, on=[self.ob], detail=True)
        self.assertLess(detail['ear']['miss'], 0.08)
        self.assertLess(detail['ear']['off'], 0.1)

    def test_picture_points_land_on_the_creature(self):
        cam = ck._camera(*ck.bounds([self.ob]), 40, 25, 3.0)  # the camera the reference was really drawn from
        box = ck._ref_match(None, 'measure', self.ref, '--out', self.file('measure'))['bbox']

        def seen(P):  # in fractions of the reference's bbox, as grid.png labels them
            x, y = Locate.seen(cam, P)
            return (x * 400 - box[0]) / (box[2] - box[0]), (y * 400 - box[1]) / (box[3] - box[1])

        got = ck.locate(self.found, {'nose': seen((0.0, -1.6, 1.55)), 'sole': (seen((0.4, -0.38, 0.0)), 'floor'),
                                     'ear': (seen((0.5, -0.7, 2.75)), seen((-0.5, -0.7, 2.75)))})
        for name, P in (('nose', (0.0, -1.6, 1.55)), ('sole', (0.4, -0.38, 0.0)), ('ear', (0.5, -0.7, 2.75))):
            self.assertLess(float(np.abs(np.array(got[name]) - np.array(P)).max()), 0.08, (name, got[name]))


class Colours(unittest.TestCase):
    """The colour check through match: the reference's rows are measured once and every round is scored against them."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        cls.view = {'azimuth': 40, 'elevation': 25, 'lens': 3.0}
        right = cls.painted(LOOKS, 'right')
        cls.ref = ck.render([right], os.path.join(cls.dir, 'ref.png'), 40, 25, 500, 'flat', lens=3.0)
        try:
            cls.rows = ck._ref_match(None, 'palette', cls.ref, '--out', os.path.join(cls.dir, 'palette'))
        except RuntimeError as exc:
            raise unittest.SkipTest(f'no system Python with numpy and Pillow for ref_match.py: {exc}')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def painted(cls, looks, tag):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        c = pet()
        ob = c.build(draft=3000)['mesh']
        cp.paint(c, ob, looks, cls.dir, tag)
        return ob

    def check(self, ob, tag, **kw):
        found = ck.match([ob], self.ref, os.path.join(self.dir, tag), view=self.view, paint=True, rows=self.rows['palette_json'], **kw)
        return found['shape']['palette']

    def test_the_right_paint_passes_against_the_rows_measured_once(self):
        got = self.check(self.painted(LOOKS, 'again'), 'right')
        self.assertEqual(got['result'], 'pass')
        self.assertEqual([(r['id'], r['ref']) for r in got['colours']], [(r['id'], r['hex']) for r in self.rows['colours'] + self.rows['accents']],
                         'the same rows, with the same ids, as the palette read from the reference')
        self.assertEqual({r['verdict'] for r in got['colours']}, {'pass'})

    def test_a_wrong_paint_fails_with_its_place_and_what_shows_there(self):
        blue = self.painted(dict(LOOKS, Pink='#3050F0'), 'blue')
        got = self.check(blue, 'wrong')
        self.assertEqual(got['result'], 'fail')
        pink = next(r for r in got['colours'] if r['ref'].lower() == '#ef7f9f')
        self.assertEqual((pink['verdict'], pink['why']), ('fail', 'absent'))
        self.assertEqual(pink['at']['shows'].lower(), '#3050f0')
        x0, y0, x1, y1 = pink['at']['box']
        self.assertTrue(0.3 < x0 < x1 < 0.7 and y1 < 0.5, 'the ears, in the upper middle of the picture')
        failing = [r['id'] for r in got['colours'] if r['verdict'] == 'fail']
        left_out = self.check(blue, 'light', light=failing)
        self.assertEqual(left_out['result'], 'pass')
        self.assertEqual({r['verdict'] for r in left_out['colours'] if r['id'] in failing}, {'light'})


class Given(unittest.TestCase):
    """A model that arrives already rigged: an FBX on its own skeleton, read into an empty scene like any foreign model."""

    def test_a_rigged_file_is_read_bound_and_gated_without_a_build(self):
        import creature_clips as cc
        bpy.ops.wm.read_factory_settings(use_empty=True)
        with tempfile.TemporaryDirectory() as folder:
            c = pet()
            built = c.build(draft=2500)
            cp.paint(c, built['mesh'], LOOKS, folder, 'Pet')
            path = ck.export(built['mesh'], built['armature'], os.path.join(folder, 'Pet.fbx'))['path']
            size = ck.bounds([built['mesh']])
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.import_scene.fbx(filepath=path)
            arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
            mesh = next(o for o in bpy.data.objects if o.type == 'MESH')
            again = ck.bounds([mesh])
            self.assertLess(float(np.abs(np.array(again) - np.array(size)).max()), 0.01, 'it comes back at its built size')
            rig = cc.Rig.read(arm)
            rig.leg('F_L', ('LegF_L',), mirror=True)
            rig.leg('B_L', ('LegB_L',), mirror=True)
            rig.chain('Tail', ('Tail',))
            rig.look('Head')
            rig.bind(*cc.skin_of(mesh))
            idle = cc.idle(rig)
            audit = idle.audit()
            self.assertTrue(audit['ok'], audit['errors'])
            self.assertEqual(ck.check(mesh, arm)['errors'], [], 'its one material and its UVs came with the file')
            made = ck.bundle(mesh, arm, os.path.join(folder, 'Given.creature.json'))
            self.assertEqual(made['faces'], built['tris'])


class Views(unittest.TestCase):
    """Views the outline alone does not hold: a drawing made from straight in front, and a round body."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)

    def match(self, *args, **kw):
        try:
            return ck.match(*args, **kw)
        except RuntimeError as exc:
            if 'no Python' in str(exc):
                self.skipTest(str(exc))
            raise

    def test_a_drawing_from_straight_in_front_is_found_as_that_view(self):
        ref = ck.render([pet().build(draft=3000)['mesh']], os.path.join(self.dir, 'front.png'), 0, 0, 400, 'clay')
        bpy.ops.wm.read_factory_settings(use_empty=True)
        c = pet()  # the model is a little off, as a build in progress is: thicker legs, a longer tail
        for v in c.volumes:
            if v.name.startswith('Leg'):
                v.p['ra'], v.p['rb'] = 0.26, 0.2
            if v.name == 'Tail2':
                v.p['b'] = (0, 1.7, 2.0)
        ob = c.build(draft=3000)['mesh']
        found = self.match([ob], ref, os.path.join(self.dir, 'front'))
        self.assertEqual(found['view'], {'azimuth': 0, 'elevation': 0, 'lens': None}, found['notes'])
        self.assertGreater(found['shape']['iou'], 0.9)
        self.assertEqual(found['notes'], found['fit']['notes'])

    def test_pins_hold_the_view_of_a_round_body(self):
        c = ck.Creature('Ball', hero_px=200)
        c.bone('Root', (0, 0, 0))
        c.ball('Body', (0, 0, 1.0), 1.0, bone='Root')
        eyes = [np.array(c.hit((s * 0.45, -3, 1.35), (0, 1, 0))) for s in (1, -1)]
        bare = c.build(draft=3000)['mesh']
        c2 = ck.Creature('Seen', hero_px=200)
        c2.bone('Root', (0, 0, 0))
        c2.ball('Body', (0, 0, 1.0), 1.0, bone='Root')
        for i, at in enumerate(eyes):
            c2.piece(f'Eye{i}', ck.ball(at, 0.12), 'Root')
        seen = c2.build(draft=3000)['mesh']
        az, el, lens = 30, 20, 3.0
        ref = ck.render([seen], os.path.join(self.dir, 'ball.png'), az, el, 400, 'clay', lens=lens)
        cam = ck._camera(*ck.bounds([seen]), az, el, lens)
        try:
            box = ck._ref_match(None, 'measure', ref, '--out', os.path.join(self.dir, 'ball_measure'))['bbox']
        except RuntimeError as exc:
            self.skipTest(str(exc))

        def at(P):
            x, y = Locate.seen(cam, P)
            return (x * 400 - box[0]) / (box[2] - box[0]), (y * 400 - box[1]) / (box[3] - box[1])

        found = self.match([bare], ref, os.path.join(self.dir, 'ball'), pins={'eye': (at(eyes[0]), at(eyes[1]))})
        view = found['view']
        turn = (view['azimuth'] - az + 180) % 360 - 180
        self.assertLess(abs(turn), 8, view)
        self.assertLess(abs(view['elevation'] - el), 8, view)
        self.assertLess(found['pins']['eye']['apart'], 0.08, found['pins'])
        self.assertLess(float(np.abs(np.array(found['pins']['eye']['at']) - eyes[0]).max()), 0.15, found['pins'])
        self.assertTrue(any('pins chose' in n for n in found['notes']), found['notes'])
        wrong = self.match([bare], ref, os.path.join(self.dir, 'ball_wrong'), view=found['view'], pins={'eye': (at(eyes[0]), at((0.0, -1.0, 0.3)))})
        self.assertTrue(any('pin eye' in n and 'not one feature and its twin' in n for n in wrong['notes']), wrong['notes'])


if __name__ == '__main__':
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(case)
                               for case in (Build, Forms, Reduce, Shell, Camera, Sheet, Locate, Paint, Match, Colours, Given, Views))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise RuntimeError('Creature kit regression tests failed')
