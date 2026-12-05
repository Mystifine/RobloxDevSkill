"""creature_clips.py on invented skeletons of seven body plans, each with a rough skin of points: the generators' clips pass
their own audit, planted feet stay put, and the numbers the reference quotes hold. numpy alone; no Blender."""
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import creature_clips as cc


class Bones:
    """A skeleton by hand, and a skin of points around its bones: a ring every quarter of a bone, clamped to the floor."""

    def __init__(self):
        self.bones, self.radius = {'Root': {'head': (0, 0, 0), 'tail': (0, 0, 0.3), 'parent': None}}, {}

    def add(self, name, head, parent, tail=None, r=0.15, mirror=False):
        self.bones[name] = {'head': head, 'tail': tail, 'parent': parent}
        self.radius[name] = r
        if mirror:
            m = lambda v: None if v is None else (-v[0], v[1], v[2])
            self.add(cc.flip(name), m(head), cc.flip(parent), m(tail), r)

    def rig(self, pads=()):
        """pads: the foot bones that get a few points on the floor under their middle, as a sole."""
        rig = cc.Rig(self.bones)
        names = list(self.radius)
        V, W = [], []

        def point(p, j):
            V.append((p[0], p[1], max(p[2], 0.0)))
            W.append(np.eye(len(names))[j])
        for j, n in enumerate(names):
            a, b, r = rig.head[n], rig.tail[n], self.radius[n]
            axis = cc._unit(b - a)
            side = np.cross(axis, (0, 0, 1.0))
            side = cc._unit(side) if np.linalg.norm(side) > 1e-6 else np.array((1.0, 0, 0))
            up = np.cross(side, axis)
            for t in np.linspace(0, 1, 5):
                for k in range(8):
                    ang = 2 * math.pi * k / 8
                    point(a + (b - a) * t + r * (math.cos(ang) * side + math.sin(ang) * up), j)
            if n in pads:
                c = (a + b) / 2
                for dx, dy in ((0, 0), (0.08, 0), (-0.08, 0), (0, 0.2), (0, -0.2)):
                    point((c[0] + dx, c[1] + dy, 0.0), j)
        rig.bind(np.array(V), np.array(W), names)
        return rig


def quadruped(scale=1.0, jaw=False):
    b = Bones()
    s = lambda *v: tuple(scale * x for x in v)
    b.add('Hips', s(0, 0.95, 1.55), 'Root', r=0.4 * scale)
    b.add('Spine', s(0, 0.1, 1.6), 'Hips', r=0.42 * scale)
    b.add('Chest', s(0, -0.6, 1.58), 'Spine', r=0.42 * scale)
    b.add('Neck', s(0, -0.95, 1.85), 'Chest', r=0.25 * scale)
    b.add('Head', s(0, -1.3, 2.45), 'Neck', tail=s(0, -1.5, 3.1), r=0.4 * scale)
    if jaw:
        b.add('Jaw', s(0, -1.45, 2.4), 'Head', tail=s(0, -2.0, 2.3), r=0.12 * scale)
    b.add('Tail1', s(0, 1.4, 1.75), 'Hips', r=0.12 * scale)
    b.add('Tail2', s(0, 1.9, 2.1), 'Tail1', r=0.1 * scale)
    b.add('Tail3', s(0, 2.25, 2.6), 'Tail2', tail=s(0, 2.3, 3.1), r=0.08 * scale)
    b.add('LegF1_L', s(0.44, -0.7, 1.3), 'Chest', r=0.17 * scale, mirror=True)
    b.add('LegF2_L', s(0.46, -0.66, 0.72), 'LegF1_L', r=0.13 * scale, mirror=True)
    b.add('FootF_L', s(0.46, -0.72, 0.2), 'LegF2_L', tail=s(0.46, -1.02, 0.1), r=0.1 * scale, mirror=True)
    b.add('LegB1_L', s(0.44, 0.86, 1.2), 'Hips', r=0.2 * scale, mirror=True)
    b.add('LegB2_L', s(0.46, 1.16, 0.7), 'LegB1_L', r=0.13 * scale, mirror=True)
    b.add('FootB_L', s(0.46, 0.98, 0.2), 'LegB2_L', tail=s(0.46, 0.7, 0.1), r=0.1 * scale, mirror=True)
    rig = b.rig(pads=('FootF_L', 'FootF_R', 'FootB_L', 'FootB_R'))
    rig.leg('F_L', ('LegF1_L', 'LegF2_L', 'FootF_L'), mirror=True)
    rig.leg('B_L', ('LegB1_L', 'LegB2_L', 'FootB_L'), mirror=True)
    rig.chain('Tail', ('Tail1', 'Tail2', 'Tail3'))
    rig.look('Neck', 'Head')
    return rig


def biped():
    b = Bones()
    b.add('Hips', (0, 0, 2.3), 'Root', r=0.45)
    b.add('Chest', (0, -0.02, 3.2), 'Hips', r=0.5)
    b.add('Head', (0, -0.06, 4.3), 'Chest', tail=(0, -0.06, 5.3), r=0.45)
    b.add('UpperArm_L', (0.7, 0, 3.9), 'Chest', r=0.18, mirror=True)
    b.add('LowerArm_L', (1.0, 0.03, 3.15), 'UpperArm_L', tail=(1.2, -0.05, 2.45), r=0.16, mirror=True)
    b.add('Thigh_L', (0.32, 0, 2.2), 'Hips', r=0.24, mirror=True)
    b.add('Shin_L', (0.34, -0.12, 1.2), 'Thigh_L', r=0.2, mirror=True)
    b.add('Foot_L', (0.34, 0.05, 0.25), 'Shin_L', tail=(0.34, -0.45, 0.1), r=0.1, mirror=True)
    rig = b.rig(pads=('Foot_L', 'Foot_R'))
    rig.leg('Leg_L', ('Thigh_L', 'Shin_L', 'Foot_L'), mirror=True)
    rig.chain('Arm_L', ('UpperArm_L', 'LowerArm_L'), mirror=True)
    rig.look('Head')
    return rig


def stub():
    b = Bones()
    b.add('Body', (0, 0.3, 1.0), 'Root', tail=(0, -0.5, 1.05), r=0.7)
    b.add('Head', (0, -0.6, 1.5), 'Body', tail=(0, -1.1, 1.9), r=0.75)
    b.add('LegF_L', (0.4, -0.35, 0.55), 'Body', tail=(0.4, -0.38, 0.0), r=0.2, mirror=True)
    b.add('LegB_L', (0.4, 0.55, 0.55), 'Body', tail=(0.4, 0.58, 0.0), r=0.2, mirror=True)
    rig = b.rig()
    rig.leg('F_L', ('LegF_L',), mirror=True)
    rig.leg('B_L', ('LegB_L',), mirror=True)
    rig.look('Head')
    return rig


def arthropod(rows):
    b = Bones()
    b.add('Thorax', (0, 0, 0.9), 'Root', tail=(0, -0.5, 0.9), r=0.45)
    b.add('Abdomen', (0, 0.4, 1.0), 'Thorax', tail=(0, 1.5, 1.15), r=0.6)
    span = 0.9 / (rows - 1)
    for i in range(rows):
        y = -0.45 + span * i
        b.add(f'Leg{i + 1}Coxa_L', (0.3, y, 0.9), 'Thorax', r=0.07, mirror=True)
        b.add(f'Leg{i + 1}Femur_L', (0.55, y, 0.95), f'Leg{i + 1}Coxa_L', r=0.07, mirror=True)
        b.add(f'Leg{i + 1}Tibia_L', (1.1, y * 1.25, 1.45), f'Leg{i + 1}Femur_L', tail=(1.6, y * 1.6, 0.0), r=0.07, mirror=True)
    rig = b.rig()
    for i in range(rows):
        rig.leg(f'{i + 1}_L', (f'Leg{i + 1}Coxa_L', f'Leg{i + 1}Femur_L', f'Leg{i + 1}Tibia_L'), first=1, mirror=True)
    return rig


def bird(up=0.0):
    """up: studs the whole bird is built above the floor (a flyer modelled in the air)."""
    b = Bones()
    z = lambda x, y, h: (x, y, h + up)
    b.add('Body', z(0, 0.2, 1.5), 'Root', tail=z(0, -0.5, 1.7), r=0.55)
    b.add('Head', z(0, -0.75, 2.4), 'Body', tail=z(0, -1.1, 2.6), r=0.35)
    b.add('Wing1_L', z(0.5, -0.1, 1.85), 'Body', r=0.1, mirror=True)
    b.add('Wing2_L', z(1.3, -0.05, 1.9), 'Wing1_L', tail=z(2.2, 0.1, 1.85), r=0.08, mirror=True)
    b.add('Thigh_L', z(0.28, 0.15, 1.2), 'Body', r=0.16, mirror=True)
    b.add('Shank_L', z(0.3, 0.0, 0.7), 'Thigh_L', r=0.08, mirror=True)
    b.add('Foot_L', z(0.3, 0.12, 0.12), 'Shank_L', tail=z(0.3, -0.3, 0.06), r=0.06, mirror=True)
    rig = b.rig(pads=('Foot_L', 'Foot_R') if not up else ())
    rig.leg('Leg_L', ('Thigh_L', 'Shank_L', 'Foot_L'), mirror=True)
    rig.chain('Wing_L', ('Wing1_L', 'Wing2_L'), mirror=True)
    rig.look('Head')
    return rig


def snake(root, count=10):
    """Bones S1 (the head end) to S10, 0.6 studs each, lying on the floor; `root` is the index of the one under Root."""
    y = [-3.0 + 0.6 * k for k in range(count + 1)]
    b = Bones()
    for j in range(count):
        front = j < root
        b.add(f'S{j + 1}', (0, y[j + 1] if front else y[j], 0.3), 'Root' if j == root else f'S{j + 2}' if front else f'S{j}',
              tail=(0, y[j] if front else y[j + 1], 0.3), r=0.3 - 0.012 * j)
    rig = b.rig()
    rig.chain('Body', tuple(f'S{j + 1}' for j in range(count)))
    return rig


def slime(edges=False, band=0.75):
    """A blob of 12 rings of 16 points. edges: bind the rings' own edges with it (round each ring, and up from ring to
    ring), as a mesh brings them. band: studs over which the skin changes from one bone to the next."""
    b = Bones()
    b.add('Base', (0, 0, 0.35), 'Root')
    b.add('Mid', (0, 0, 0.9), 'Base')
    b.add('Top', (0, 0, 1.4), 'Mid', tail=(0, 0, 1.9))
    rig = cc.Rig(b.bones)
    V, W = [], []
    for zi in np.linspace(0, 1, 12):
        z, rad = 1.9 * zi, math.sqrt(max(0.0, 1 - zi ** 2.2)) + 0.02
        for k in range(16):
            V.append((rad * math.cos(math.pi * k / 8), rad * math.sin(math.pi * k / 8), z))
            w = np.array([max(0.0, 1 - abs(z - c) / band) for c in (0.2, 0.9, 1.6)])
            W.append(w / w.sum())
    E = [(16 * r + k, 16 * r + (k + 1) % 16) for r in range(12) for k in range(16)] + [(16 * r + k, 16 * r + 16 + k) for r in range(11) for k in range(16)]
    rig.bind(np.array(V), np.array(W), ['Base', 'Mid', 'Top'], edges=E if edges else None)
    return rig


def spread(wide=1.4, rows=4):
    """An eight-legged creature in a display stance: `wide` over 1 sets its soles further out, its legs nearer straight."""
    b = Bones()
    b.add('Thorax', (0, 0, 0.9), 'Root', tail=(0, -0.5, 0.9), r=0.45)
    for i in range(rows):
        y = -0.45 + 0.3 * i
        b.add(f'Leg{i + 1}Coxa_L', (0.3, y, 0.9), 'Thorax', r=0.07, mirror=True)
        b.add(f'Leg{i + 1}Femur_L', (0.55, y, 0.95), f'Leg{i + 1}Coxa_L', r=0.07, mirror=True)
        b.add(f'Leg{i + 1}Tibia_L', (0.55 + 0.55 * wide, y * 1.25, 0.95 + 0.5 / wide), f'Leg{i + 1}Femur_L',
              tail=(0.55 + 1.05 * wide * wide, y * 1.6, 0.0), r=0.07, mirror=True)
    rig = b.rig()
    for i in range(rows):
        rig.leg(f'{i + 1}_L', (f'Leg{i + 1}Coxa_L', f'Leg{i + 1}Femur_L', f'Leg{i + 1}Tibia_L'), first=1, mirror=True)
    return rig


def unbound(rig):
    """The same skeleton and limbs with no skin: the bare skeleton of the clips' first pass."""
    bare = cc.Rig({b: {'head': rig.head[b], 'tail': rig.tail[b], 'parent': rig.parent[b]} for b in rig.order})
    for name, limb in rig.legs.items():
        bare.leg(name, limb['bones'], bend=limb['bend'], first=limb['first'], stretch=limb['stretch'])
    for name, bones in rig.chains.items():
        bare.chain(name, bones)
    bare.look(*rig.steady)
    return bare


def read_png(path):
    """An 8-bit RGB PNG as an (h, w, 3) array, for the pictures sticks writes (rows with no filter)."""
    import struct
    import zlib
    data = Path(path).read_bytes()
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    at, parts, size = 8, [], None
    while at < len(data):
        n, tag = struct.unpack('>I', data[at:at + 4])[0], data[at + 4:at + 8]
        if tag == b'IHDR':
            size = struct.unpack('>II', data[at + 8:at + 16])
        if tag == b'IDAT':
            parts.append(data[at + 8:at + 8 + n])
        at += 12 + n
    w, h = size
    rows = np.frombuffer(zlib.decompress(b''.join(parts)), np.uint8).reshape(h, 1 + 3 * w)
    assert not rows[:, 0].any()
    return rows[:, 1:].reshape(h, w, 3)


def lowest(clip):
    return min(float(clip.rig.posed(p)[:, 2].min()) for p in clip.poses)


def sideways(clip, bones):
    """How fast the body slips sideways over the ground, as a share of the clip's speed: the mean over bones and frames."""
    rig, total, count = clip.rig, 0.0, 0
    dt = clip.step / cc.FPS
    seen = []
    for p in clip.poses:
        W, P = rig.world(p)
        seen.append({n: (P[n] + W[n] @ ((rig.tail[n] - rig.head[n]) / 2.0), W[n] @ cc._unit(rig.tail[n] - rig.head[n])) for n in bones})
    for a, b in zip(seen, seen[1:]):
        for n in bones:
            v = (b[n][0] - a[n][0]) / dt - np.array((0.0, clip.speed, 0.0))  # it heads -Y, so the ground runs +Y under it
            side = v - (v @ a[n][1]) * a[n][1]
            total, count = total + float(np.hypot(side[0], side[1])) / clip.speed, count + 1
    return total / count


class Quadruped(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rig = quadruped()

    def test_the_rest_pose_planted_on_its_own_soles_turns_nothing(self):
        p = cc.Pose()
        for leg, L in self.rig.legs.items():
            self.assertLess(self.rig.plant(p, leg, L['sole']), 1e-9)
        self.assertLess(max(cc.degrees(R) for R in p.rot.values()), 1e-6)

    def test_a_planted_sole_lands_on_its_target(self):
        rng = np.random.default_rng(1)
        for _ in range(300):
            p = cc.Pose()
            p.shift('Hips', *rng.normal(0, 0.05, 3))
            p.turn('Hips', *rng.normal(0, 6, 3))
            for leg, L in self.rig.legs.items():
                t = L['sole'] + rng.normal(0, 0.1, 3) * (1, 1, 0.5) + (0, 0, 0.1)
                if self.rig.plant(p, leg, t, pitch=rng.normal(0, 10)) < 1e-9:
                    self.assertLess(np.linalg.norm(self.rig.sole(p, leg) - t), 1e-9)

    def test_every_pattern_passes_its_audit_with_its_feet_on_the_floor(self):
        for pattern in ('walk', 'trot', 'gallop', 'hop', 'wave'):
            clip = cc.gait(self.rig, pattern.title(), pattern=pattern, step=2)
            a = clip.audit()
            self.assertTrue(a['ok'], (pattern, a['errors']))
            self.assertGreater(lowest(clip), -0.02, pattern)
            self.assertEqual(clip.priority, 'Movement')
            self.assertEqual(len(clip.markers['Footstep']), len({round(v, 3) for v in cc.footfalls(self.rig, pattern).values()}), pattern)

    def test_a_planted_foot_moves_back_at_the_clips_speed(self):
        clip = cc.gait(self.rig, 'Walk')
        start, duty = clip.stance['B_L']
        T = clip.frames
        on = [i for i in range(T) if ((i / T - start) % 1.0) < duty - 1.5 / T]
        ys = [self.rig.sole(clip.poses[i], 'B_L')[1] for i in on]
        runs = [(b - a) * cc.FPS for a, b, i, j in zip(ys, ys[1:], on, on[1:]) if j == i + 1]
        self.assertTrue(runs)
        for v in runs:
            self.assertAlmostEqual(v, clip.speed, delta=0.02 * clip.speed)

    def test_the_follow_loop_for_a_players_speed_is_a_gallop_that_covers_it(self):
        self.assertEqual(cc.pick(self.rig, 16), 'gallop')
        self.assertEqual(cc.pick(self.rig, 2), 'walk')
        clip = cc.gait(self.rig, 'Run', speed=16)
        a = clip.audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertEqual(clip.frames, 16)
        self.assertAlmostEqual(clip.speed, 16.0, delta=0.05)
        self.assertLess(a['turn']['degrees'], 40.0)
        self.assertTrue(any('duty lowered' in n for n in clip.notes))

    def test_an_idle_breathes_on_planted_feet_and_closes(self):
        clip = cc.idle(self.rig, 'Idle', step=2)
        a = clip.audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertEqual((a['seam']['degrees'], a['seam']['studs']), (0.0, 0.0))
        self.assertEqual(clip.priority, 'Idle')
        self.assertGreater(len(clip.moving()), 4)

    def test_the_references_bite_strikes_on_its_marker(self):
        rig = quadruped(jaw=True)
        bite = cc.shot(rig, 'Bite', 64, [
            (0, {'Neck': (0, 0, 0), 'Head': (0, 0, 0), 'Jaw': (0, 0, 0)}),
            (20, {'Neck': (16, 0, 0), 'Head': (8, 0, 0), 'Jaw': (-28, 0, 0)}, 'out'),
            (25, {'Neck': (-20, 0, 0), 'Head': (-10, 0, 0), 'Jaw': (0, 0, 0)}, 'in'),
            (36, {'Neck': (-20, 0, 0), 'Head': (-10, 0, 0)}),
            (64, {'Neck': (0, 0, 0), 'Head': (0, 0, 0)}, 'smooth'),
        ], markers={'Hit': 25})
        a = bite.audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertEqual((bite.frames, bite.priority, bite.markers), (64, 'Action', {'Hit': 25}))
        self.assertGreater(cc.degrees(bite.poses[20].rot['Jaw']), 27.0)
        self.assertLess(cc.degrees(bite.poses[25].rot.get('Jaw', cc.I3)), 1e-6)
        self.assertLess(max(cc.degrees(R) for R in bite.poses[64].rot.values()), 1e-6)

    def test_save_writes_what_clip_import_reads(self):
        clip = cc.gait(self.rig, 'Walk', step=2)
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads(Path(clip.save(Path(tmp) / 'Walk.json')).read_text(encoding='utf-8'))
        self.assertEqual((data['Name'], data['Loop'], data['Priority'], data['Fps']), ('Walk', True, 'Movement', 60))
        self.assertAlmostEqual(data['GroundSpeed'], clip.speed, places=2)
        self.assertEqual(len(data['Samples']), len(clip.poses))
        self.assertEqual(set(data['Samples'][0]['bones']), set(self.rig.order))
        self.assertEqual(len(data['Markers']['Footstep']), 4)
        self.assertLess(max(data['Markers']['Footstep']), clip.seconds)
        self.assertEqual(len(clip.bends(4)), 4)
        # what plants, for Studio's audit: each limb's last bone and its sole at rest, on the floor under the pad
        self.assertEqual(set(data['Feet']), {'FootF_L', 'FootF_R', 'FootB_L', 'FootB_R'})
        for limb in self.rig.legs.values():
            sole = data['Feet'][limb['bones'][-1]]
            np.testing.assert_allclose(sole, limb['sole'], atol=1e-6)
            self.assertAlmostEqual(sole[2], 0.0, places=6)
        self.assertLess(data['Feet']['FootF_L'][1], data['Rest']['FootF_L']['head'][1], 'a front paw reaches forward of its ankle')

    def test_a_mirrored_limb_needs_a_side_in_its_name(self):
        rig = quadruped()
        with self.assertRaisesRegex(ValueError, 'needs a side'):
            rig.leg('Front', ('LegF1_L', 'LegF2_L', 'FootF_L'), mirror=True)
        with self.assertRaisesRegex(ValueError, 'needs a side'):
            rig.chain('Tail', ('Tail1', 'Tail2'), mirror=True)


class OtherBodies(unittest.TestCase):
    def ok(self, clip):
        a = clip.audit()
        self.assertTrue(a['ok'], (clip.name, a['errors']))
        return a

    def test_two_legs_roll_from_heel_to_toe(self):
        rig = biped()
        walk = cc.gait(rig, 'Walk')
        self.ok(walk)
        self.assertGreater(lowest(walk), -0.02)
        start, duty = walk.stance['Leg_L']
        T = walk.frames
        leaving = walk.poses[int(round(((start + duty) % 1.0) * T)) % T]
        W, P = rig.world(leaving)
        foot = W['Foot_L'] @ cc._unit(rig.tail['Foot_L'] - rig.head['Foot_L'])
        rest = cc._unit(rig.tail['Foot_L'] - rig.head['Foot_L'])
        self.assertGreater(math.degrees(math.asin(rest[2] - foot[2])), 20.0)  # the heel is up as the foot leaves
        flat = cc.gait(rig, 'Flat', strike=0, push=0, back=0)
        lowered = lambda c: float(next(n for n in c.notes if 'lowered' in n).split()[2])
        self.assertLess(lowered(walk), lowered(flat) - 0.05)  # a rolling foot spares the knees a crouch
        self.ok(cc.idle(rig, 'Idle', step=3))

    def test_stub_legs_draw_up_and_stretch(self):
        rig = stub()
        self.ok(cc.gait(rig, 'Walk'))
        run = cc.gait(rig, 'Run', speed=16)
        a = self.ok(run)
        self.assertLessEqual(a['turn']['degrees'], 40.0 + 1e-6)
        self.assertTrue(any('covers' in n and 'of the 16 asked' in n for n in run.notes), run.notes)
        self.assertLess(run.speed, 14)
        sit = cc.shot(rig, 'Sit', 60, [(0, {'Body': {'turn': (0, 0, 0), 'move': (0, 0, 0)}}),
                                       (30, {'Body': {'turn': (18, 0, 0), 'move': (0, 0.1, -0.2)}}),
                                       (60, {'Body': {'turn': (18, 0, 0), 'move': (0, 0.1, -0.2)}})], settle=True)
        self.ok(sit)
        flat = cc.shot(rig, 'Flat', 20, [(0, {'Body': {'move': (0, 0, 0)}}), (20, {'Body': {'move': (0, 0, -0.5)}})], guard=None)
        errors = flat.audit()['errors']
        self.assertTrue(any('folded' in e and "'free': True" in e for e in errors), errors)

    def test_six_and_eight_legs_walk_and_run(self):
        for rows in (3, 4):
            rig = arthropod(rows)
            self.assertEqual(len(rig.rows()), rows)
            self.assertEqual(cc.pick(rig, 12), 'run')
            for clip in (cc.gait(rig, 'Walk', step=2), cc.gait(rig, 'Run', speed=12, step=2), cc.idle(rig, 'Idle', step=3)):
                self.ok(clip)
                self.assertGreater(lowest(clip), -0.02, (rows, clip.name))
            falls = cc.footfalls(rig, 'walk')
            self.assertEqual(falls['1_L'], falls['2_R'])  # alternating threes: each leg lands with the far side's next one
            self.assertAlmostEqual(abs(falls['1_L'] - falls['1_R']), 0.5)

    def test_a_bird_walks_and_flies(self):
        rig = bird()
        self.ok(cc.gait(rig, 'Walk', chains={'Wing_L': {'sway': 0, 'bounce': 0}, 'Wing_R': {'sway': 0, 'bounce': 0}}))
        fly = cc.fly(rig, 'Fly')
        a = self.ok(fly)
        self.assertIsNone(a['floor'])
        self.assertEqual((fly.markers, fly.priority, fly.frames), ({'Flap': 0}, 'Movement', 24))
        with tempfile.TemporaryDirectory() as tmp:
            saved = {c.name: json.loads(Path(c.save(Path(tmp) / f'{c.name}.json')).read_text(encoding='utf-8'))
                     for c in (fly, cc.gait(rig, 'Walk'))}
        self.assertNotIn('Feet', saved['Fly'], 'nothing plants in the air')
        self.assertEqual(set(saved['Walk']['Feet']), {'Foot_L', 'Foot_R'})
        up = [cc.degrees(p.rot['Wing1_L']) for p in fly.poses]
        self.assertGreater(max(up), 35.0)
        with self.assertRaisesRegex(ValueError, 'no wing chains'):
            cc.fly(quadruped())

    def test_a_snake_slithers_the_same_wherever_it_is_rooted(self):
        bones = [f'S{j + 1}' for j in range(10)]
        speeds = []
        for root in (0, 3, 9):
            rig = snake(root)
            clip = cc.slither(rig, 'Slither', 'Body')
            self.ok(clip)
            self.assertGreater(lowest(clip), -1e-9)
            self.assertLess(sideways(clip, bones), 0.08, root)
            speeds.append(clip.speed)
            idle = cc.idle(rig, 'Idle', step=3)
            self.ok(idle)
            self.assertLess(max(abs(float(rig.posed(p)[:, 0].max())) for p in idle.poses), 0.4, root)
        self.assertAlmostEqual(speeds[0], 8.18, delta=0.02)  # under the 9.0 of its full length: the wave takes some up
        self.assertAlmostEqual(max(speeds), min(speeds), places=6)

    def test_a_raised_head_needs_a_snake_rooted_behind_it(self):
        keys = [(0, {'S2': (0, 0, 0), 'S3': (0, 0, 0)}), (20, {'S3': (28, 0, 0), 'S2': (22, 0, 0)}, 'out'),
                (40, {'S2': (0, 0, 0), 'S3': (0, 0, 0)})]
        risen = cc.shot(snake(3), 'Rise', 40, keys)
        self.ok(risen)
        self.assertGreater(risen.rig.world(risen.poses[20])[1]['S1'][2], 0.6)
        errors = cc.shot(snake(0), 'Rise', 40, keys).audit()['errors']
        self.assertTrue(any('under the floor' in e for e in errors), errors)

    def test_a_blob_settles_on_its_base(self):
        rig = slime()
        for clip in (cc.idle(rig, 'Idle', step=3), cc.idle(rig, 'Pulse', period=60, breath=0.08)):
            self.ok(clip)
            self.assertGreater(lowest(clip), -1e-9)
        pulse = cc.idle(rig, 'Pulse', period=60, breath=0.08)
        top = [float(rig.posed(p)[:, 2].max()) for p in pulse.poses]
        self.assertAlmostEqual(max(top) - min(top), 0.08 * (1.4 - 0.35) + 0.0, delta=0.03)
        with self.assertRaisesRegex(ValueError, 'no legs'):
            cc.gait(rig, 'Walk')
        with tempfile.TemporaryDirectory() as tmp:
            saved = json.loads(Path(pulse.save(Path(tmp) / 'Pulse.json')).read_text(encoding='utf-8'))
        self.assertNotIn('Feet', saved, 'a body with no legs names no feet')


def saved(clip):
    with tempfile.TemporaryDirectory() as tmp:
        return json.loads(Path(clip.save(Path(tmp) / f'{clip.name}.json')).read_text(encoding='utf-8'))


def differ(a, b):
    """The largest difference between two clips' poses, sample by sample: in a turn's matrix, and in a move (studs)."""
    rig = a.rig
    assert len(a.poses) == len(b.poses)
    turn = max(float(np.abs(p.rot.get(k, cc.I3) - q.rot.get(k, cc.I3)).max()) for p, q in zip(a.poses, b.poses) for k in rig.order)
    move = max(float(np.abs(p.move.get(k, np.zeros(3)) - q.move.get(k, np.zeros(3))).max()) for p, q in zip(a.poses, b.poses) for k in rig.order)
    return turn, move


class Convention(unittest.TestCase):
    def test_what_each_turn_does_to_a_bone_that_points_each_way(self):
        front, back, up, down, left, right = (0, -1, 0), (0, 1, 0), (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0)
        at = lambda v, **kw: cc.turn(**kw) @ np.array(v, float)
        # pitch +: what points forward rises, up leans back, down swings forward, back drops, sideways only twists
        self.assertGreater(at(front, pitch=10)[2], 0.17)
        self.assertGreater(at(up, pitch=10)[1], 0.17)
        self.assertLess(at(down, pitch=10)[1], -0.17)
        self.assertLess(at(back, pitch=10)[2], -0.17)
        np.testing.assert_allclose(at(left, pitch=10), left, atol=1e-12)
        # yaw +: forward swings to its left, left swings back, right swings forward, up only twists
        self.assertGreater(at(front, yaw=10)[0], 0.17)
        self.assertGreater(at(left, yaw=10)[1], 0.17)
        self.assertLess(at(right, yaw=10)[1], -0.17)
        np.testing.assert_allclose(at(up, yaw=10), up, atol=1e-12)
        # roll +: left drops, right rises, up leans to its left, down swings to its right, forward only twists
        self.assertLess(at(left, roll=10)[2], -0.17)
        self.assertGreater(at(right, roll=10)[2], 0.17)
        self.assertGreater(at(up, roll=10)[0], 0.17)
        self.assertLess(at(down, roll=10)[0], -0.17)
        np.testing.assert_allclose(at(front, roll=10), front, atol=1e-12)
        # in one turn the roll is made first, then the pitch, then the yaw
        np.testing.assert_allclose(cc.turn(10, 20, 30), cc.rot((0, 0, 1), 20) @ cc.rot((1, 0, 0), -10) @ cc.rot((0, 1, 0), 30), atol=1e-12)

    def test_turns_and_shifts_add_to_what_a_bone_has(self):
        p = cc.Pose().turn('A', yaw=5).turn('A', yaw=5).shift('A', z=0.1).shift('A', z=0.1)
        self.assertAlmostEqual(cc.degrees(p.rot['A']), 10.0, places=9)
        np.testing.assert_allclose(p.move['A'], (0, 0, 0.2))
        q = cc.Pose().turn('A', yaw=30).turn('A', pitch=20)  # the later call is made first: as one call of both
        np.testing.assert_allclose(q.rot['A'], cc.turn(pitch=20, yaw=30), atol=1e-12)

    def test_mirror_gives_a_keys_other_side(self):
        keys = cc.mirror({'Head': (12, 5, 0), 'UpperArm_L': (10, -12, 14), 'LowerArm_L': {'turn': (0, 20, 5), 'move': (0.1, 0.2, 0.3)},
                          '@Leg_L': (0.15, -0.2, 0.3)})
        self.assertEqual(keys['UpperArm_R'], (10, 12, -14))
        self.assertEqual(keys['LowerArm_R'], {'turn': (0, -20, -5), 'move': (-0.1, 0.2, 0.3)})
        self.assertEqual(keys['@Leg_R'], (-0.15, -0.2, 0.3))
        self.assertEqual((keys['Head'], len(keys)), ((12, 5, 0), 7))
        self.assertEqual(cc.mirror({'UpperArm_L': (1, 2, 3), 'UpperArm_R': (9, 9, 9)})['UpperArm_R'], (9, 9, 9), 'a twin given is kept')
        self.assertEqual(cc.mirror({'Head': (0, 20, 0), 'UpperArm_L': (10, -12, 14)}, swap=True), {'Head': (0, -20, 0), 'UpperArm_R': (10, 12, -14)})
        rig = biped()
        pose = cc.mirror({'Head': (12, 0, 0), 'UpperArm_L': (10, -12, 14), 'LowerArm_L': (0, 20, 5), '@Leg_L': (0.05, -0.1, 0.2)})
        clip = cc.shot(rig, 'Both', 10, [(0, pose), (10, pose)], guard=None)
        _, P = rig.world(clip.poses[5])
        for bone in rig.order:  # the pose is its own mirror image
            np.testing.assert_allclose(P[cc.flip(bone)], P[bone] * (-1, 1, 1), atol=1e-9, err_msg=bone)

    def test_extra_runs_before_the_legs_are_solved_so_a_coxa_swings_its_leg(self):
        rig = arthropod(4)
        plain = cc.gait(rig, 'Walk', step=2)

        def hips(u, pose, r):
            for leg, limb in r.legs.items():
                side = -1 if limb['bones'][0].endswith('_L') else 1  # yaw + takes a left bone back, a right one forward
                pose.turn(limb['bones'][0], yaw=side * 10 * cc.wave(u, 1, plain.stance[leg][0]))
        walk = cc.gait(rig, 'Walk', step=2, extra=hips)
        a = walk.audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertIn('Leg1Coxa_L', walk.moving())
        self.assertNotIn('Leg1Coxa_L', plain.moving(), 'the solver leaves the bone before `first` alone')
        start, duty = walk.stance['1_L']
        landing = walk.poses[int(round(start * walk.frames / 2)) % (len(walk.poses) - 1)]
        reach = landing.rot['Leg1Coxa_L'] @ (rig.tail['Leg1Coxa_L'] - rig.head['Leg1Coxa_L'])  # as the thorax carries it
        self.assertAlmostEqual(reach[1], -math.sin(math.radians(10)) * 0.25, delta=0.002, msg='it points forward as its foot lands')
        T = walk.frames
        on = [i for i in range(0, T, 2) if ((i / T - start) % 1.0) < duty - 3.0 / T]
        ys = [rig.sole(walk.poses[i // 2], '1_L')[1] for i in on]
        for (i, y0), (j, y1) in zip(zip(on, ys), zip(on[1:], ys[1:])):
            if j == i + 2:  # the leg is solved again from the hip the coxa moved: its sole keeps the ground's pace
                self.assertAlmostEqual((y1 - y0) * cc.FPS / 2, walk.speed, delta=0.02 * walk.speed)

    def test_every_public_name_says_what_it_does(self):
        for f in (cc.Pose, cc.Pose.turn, cc.Pose.shift, cc.Rig, cc.Rig.of, cc.Rig.read, cc.Rig.leg, cc.Rig.chain, cc.Rig.look, cc.Rig.bind,
                  cc.Rig.stand, cc.Rig.keep_out, cc.Rig.world, cc.Clip, cc.Clip.bends, cc.Clip.audit, cc.Clip.save, cc.footfalls, cc.pick,
                  cc.gait, cc.idle, cc.fly, cc.hover, cc.slither, cc.shot, cc.squash, cc.mirror, cc.sticks, cc.strip, cc.hold, cc.rest,
                  cc.use, cc.load, cc.skin_of, cc.hull_of):
            self.assertGreater(len((f.__doc__ or '').strip()), 80, f)
        self.assertIn('c.build(poses=', cc.Clip.bends.__doc__)
        self.assertNotIn('floor(poses', cc.Clip.bends.__doc__)
        self.assertIn('{leg:', cc.footfalls.__doc__)
        for word in ('poses', 'notes', 'speed', 'priority', 'markers', 'stance'):
            self.assertIn(word, cc.Clip.__doc__)
        self.assertIn('def arms(u, pose, rig)', cc.gait.__doc__, 'one worked extra')

    def test_the_worked_examples_of_the_docstrings_run(self):
        rig = biped()  # gait: arms swung against the legs, on chains held still for the keys
        falls = cc.footfalls(rig, 'walk')

        def arms(u, pose, rig):
            pose.turn('UpperArm_L', pitch=20 * cc.wave(u, 1, falls['Leg_R']))
            pose.turn('UpperArm_R', pitch=20 * cc.wave(u, 1, falls['Leg_L']))
        still = {'sway': 0, 'bounce': 0}
        walk = cc.gait(rig, 'Walk', speed=6, extra=arms, chains={'Arm_L': still, 'Arm_R': still})
        self.assertTrue(walk.audit()['ok'], walk.audit()['errors'])
        landing = walk.poses[int(round(falls['Leg_R'] * walk.frames)) % walk.frames]
        self.assertAlmostEqual(cc.degrees(landing.rot['UpperArm_L']), 20.0, places=6)  # the left arm forward as the right foot lands
        self.assertLess((landing.rot['UpperArm_L'] @ (rig.tail['UpperArm_L'] - rig.head['UpperArm_L']))[1],
                        (rig.tail['UpperArm_L'] - rig.head['UpperArm_L'])[1] - 0.2)
        crawler = snake(3)  # idle: a look to each side for a body with no legs

        def look(u, pose, rig):
            side, up = math.sin(2 * math.pi * u), 0.5 - 0.5 * math.cos(2 * math.pi * u)
            pose.turn('S2', pitch=3 * up, yaw=5 * side).turn('S1', pitch=-5 * up, yaw=9 * side)
        plain, looking = cc.idle(crawler, 'Idle', period=240, rock=3), cc.idle(crawler, 'Idle', period=240, rock=3, extra=look)
        self.assertTrue(looking.audit()['ok'])
        self.assertGreater(looking.audit()['travel']['studs'], plain.audit()['travel']['studs'] + 0.05)
        blob = slime(edges=True, band=1.0)  # squash: a death that melts, held
        death = cc.shot(blob, 'Death', 72, [(0, cc.squash(blob, 0.0)), (4, cc.squash(blob, -0.05), 'out'),
                                            (50, cc.squash(blob, 0.35), 'in'), (72, cc.squash(blob, 0.35))])
        a = death.audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertEqual(a['floor']['depth'], 0.0)
        self.assertAlmostEqual(float(blob.posed(death.poses[-1])[:, 2].max()), 0.65 * 1.9, delta=0.05)  # 0.35 of its height shorter


class SpeedAndPriority(unittest.TestCase):
    def test_a_keyed_loop_takes_its_speed_and_its_priority(self):
        rig = slime()
        keys = [(0, {'Top': {'move': (0, 0, 0)}}), (10, {'Top': {'move': (0, 0, -0.1)}}), (20, {'Top': {'move': (0, 0, 0)}})]
        hop = cc.shot(rig, 'Hop', 20, keys, loop=True, speed=8)
        self.assertEqual((hop.speed, hop.priority, hop.notes), (8, 'Movement', []))
        self.assertEqual((saved(hop)['GroundSpeed'], saved(hop)['Priority'], hop.audit()['ground_speed']), (8, 'Movement', 8))
        talk = cc.shot(rig, 'Talk', 20, keys, loop=True)
        self.assertEqual(talk.priority, 'Idle')
        self.assertTrue(any("priority='Action'" in n for n in talk.notes), talk.notes)
        over = cc.shot(rig, 'Talk', 20, keys, loop=True, priority='Action')
        self.assertEqual((over.priority, over.notes, saved(over)['Priority'], over.audit()['priority']), ('Action', [], 'Action', 'Action'))
        once = cc.shot(rig, 'Hit', 20, keys)
        self.assertEqual((once.priority, once.notes, 'GroundSpeed' in saved(once)), ('Action', [], False))
        self.assertEqual(cc.idle(rig, 'Ready', period=60, priority='Core').priority, 'Core')

    def test_slither_solves_its_cycle_for_a_speed(self):
        rig = snake(3)
        plain = cc.slither(rig, 'Slither', 'Body')
        self.assertAlmostEqual(plain.speed, 8.18, delta=0.02)
        for want in (3, 5, 12):
            clip = cc.slither(rig, 'Slither', 'Body', speed=want)
            self.assertAlmostEqual(clip.speed, want, places=6)
            self.assertTrue(clip.audit()['ok'])
            self.assertEqual((clip.priority, saved(clip)['GroundSpeed']), ('Movement', want))
            self.assertAlmostEqual(clip.frames, plain.speed * 40 / want, delta=1.0)  # the cycle carries the speed
            self.assertTrue(all('sway set to' in n for n in clip.notes), clip.notes)
        held = cc.slither(rig, 'Slither', 'Body', speed=5, period=40)  # a period that leaves the speed out of reach
        self.assertEqual(differ(held, plain), (0.0, 0.0), 'the sway is not bent for a speed it cannot reach')
        self.assertTrue(any('covers 8.18 studs/s of the 5 asked' in n for n in held.notes), held.notes)
        kept = cc.slither(rig, 'Slither', 'Body', speed=7.6, period=44)  # a period within reach is kept, and the sway carries it
        self.assertEqual((kept.frames, round(kept.speed, 6)), (44, 7.6))

        def head_swing(clip):
            yaws = []
            for p in clip.poses:
                W, _ = rig.world(p)
                d = W['S1'] @ cc._unit(rig.tail['S1'] - rig.head['S1'])
                yaws.append(math.degrees(math.atan2(d[0], -d[1])))
            return (max(yaws) - min(yaws)) / 2
        fish, steady = cc.slither(rig, 'Slither', 'Body', speed=5), cc.slither(rig, 'Slither', 'Body', speed=5, grow=1.15)
        self.assertGreater(head_swing(fish), 30.0)
        self.assertLess(head_swing(steady), 0.4 * head_swing(fish), 'grow a little over 1 steadies the head')

    def test_a_flyer_gets_a_loop_for_a_speed_and_a_hover_idle(self):
        rig = bird()
        plain, fly = cc.fly(rig, 'Fly'), cc.fly(rig, 'Fly', speed=16)
        self.assertEqual((plain.frames, plain.speed, plain.markers), (24, None, {'Flap': 0}))
        self.assertEqual((fly.speed, fly.priority, fly.frames), (16, 'Movement', 24))
        self.assertEqual((saved(fly)['GroundSpeed'], 'Feet' in saved(fly)), (16, False))
        lean = lambda clip: cc.degrees(plain.poses[0].rot['Body'].T @ clip.poses[0].rot['Body'])
        self.assertAlmostEqual(lean(fly), 20.0, places=6)  # 1.25 degrees a stud a second
        self.assertAlmostEqual(lean(cc.fly(rig, 'Fly', speed=40)), 30.0, places=6)  # and 30 at most
        self.assertAlmostEqual(lean(cc.fly(rig, 'Fly', speed=16, lean=5)), 5.0, places=6)  # a lean given is kept
        idle = cc.hover(rig, 'Idle', frames=180)
        a = idle.audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertEqual((idle.priority, idle.frames, idle.air, idle.markers), ('Idle', 192, True, {'Flap': [24 * k for k in range(8)]}))
        self.assertEqual(saved(idle)['Priority'], 'Idle')
        self.assertEqual(len(saved(idle)['Markers']['Flap']), 8)
        self.assertGreater(cc.degrees(idle.poses[48].rot['Head'].T @ idle.poses[48 + 96].rot['Head']), 5.0, 'the look turns over the whole clip')
        heights = [p.move['Body'][2] for p in idle.poses[::24]]  # a beat apart: only the slow drift is left
        self.assertGreater(max(heights) - min(heights), 0.03 * rig.height())
        seen = []
        cc.hover(rig, 'Idle', frames=96, extra=lambda u, pose, r: seen.append(u))
        self.assertEqual((seen[0], seen[-1], seen[:-1] == sorted(seen[:-1])), (0.0, 0.0, True))
        self.assertAlmostEqual(max(seen), 95 / 96)

    def test_a_flyer_built_in_the_air_beats_as_one_built_on_the_floor(self):
        low, high = bird(), bird(up=1.5)
        self.assertGreater(high.height(), low.height() + 1.4)
        self.assertAlmostEqual(high.height(own=True), low.height(own=True), delta=0.2)
        self.assertEqual(low.height(own=True), low.height())
        self.assertEqual(cc.fly(high, 'Fly').frames, cc.fly(low, 'Fly').frames)
        self.assertGreater(cc.fly(high, 'Fly').audit()['travel']['share'], 0.3)


class Audit(unittest.TestCase):
    def test_travel_says_how_far_the_skin_moves_and_warns_of_a_frozen_pose(self):
        rig = slime()
        still = cc.shot(rig, 'Still', 30, [(0, {'Top': (0, 0, 0)}), (30, {'Top': (0, 0, 0)})], loop=True, priority='Idle')
        a = still.audit()
        self.assertEqual(a['travel']['studs'], 0.0)
        self.assertTrue(any('frozen pose' in w for w in a['warnings']), a['warnings'])
        pulse = cc.idle(rig, 'Pulse', period=60, breath=0.08)
        a = pulse.audit()
        top = [float(rig.posed(p)[:, 2].max()) for p in pulse.poses]
        self.assertAlmostEqual(a['travel']['studs'], max(top) - min(top), places=3)
        self.assertEqual(a['travel']['bone'], 'Top')
        self.assertAlmostEqual(a['travel']['share'], a['travel']['studs'] / 1.9, places=3)
        self.assertFalse(any('frozen pose' in w for w in a['warnings']))
        self.assertNotIn('px', a['travel'])
        rig.hero_px = 400
        self.assertAlmostEqual(pulse.audit()['travel']['px'], 400 * a['travel']['studs'] / 1.9, delta=0.1)
        barely = cc.idle(rig, 'Barely', period=60, breath=0.01)
        self.assertTrue(any('frozen pose' in w for w in barely.audit()['warnings']))
        self.assertFalse(any('frozen pose' in w for w in barely.audit(still=0.001)['warnings']))

    def test_the_bare_skeleton_is_measured_on_its_own_lines(self):
        rig = unbound(stub())
        idle = cc.idle(rig, 'Idle', step=5)
        a = idle.audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertEqual((a['floor']['of'], a['floor']['depth'], a['travel']['of']), ('bones', 0.0, 'bones'))
        self.assertTrue(any('no mesh bound' in w and 'rig.bind(*skin_of(mesh))' in w for w in a['warnings']), a['warnings'])
        drop = cc.shot(rig, 'Drop', 20, [(0, {'Body': {'move': (0, 0, 0)}}), (20, {'Body': {'move': (0, 0, -1.2)}})], plant=False)
        a = drop.audit()
        self.assertFalse(a['ok'])
        self.assertTrue(any("own line sinks" in e and 'no skin is bound' in e for e in a['errors']), a['errors'])
        self.assertGreater(a['floor']['depth'], 0.15)
        self.assertNotIn('of', cc.idle(stub(), 'Idle', step=5).audit()['floor'], 'the bound skin is measured as before')

    def test_a_body_pushed_through_itself_is_reported(self):
        push = lambda rig, z: cc.shot(rig, 'Squash', 10, [(0, {'Top': {'move': (0, 0, 0)}}), (10, {'Top': {'move': (0, 0, z)}})]).audit()
        sharp = slime(edges=True, band=0.4)  # the skin changes from Mid to Top between two rings 0.17 studs apart
        a = push(sharp, -0.1)
        self.assertEqual((a['fold']['studs'], [e for e in a['errors'] if 'through itself' in e]), (0.0, []))
        a = push(sharp, -0.3)
        self.assertAlmostEqual(a['fold']['studs'], 0.3 * 0.91 - 1.9 / 11, delta=0.01)  # the rings 0.91 of a weight and 0.173 studs apart
        self.assertEqual((a['fold']['bone'], a['fold']['frame'], a['ok']), ('Top', 10, False))
        self.assertTrue(any('between Mid and Top passes through itself' in e and 'blend=' in e for e in a['errors']), a['errors'])
        soft = slime(edges=True)  # the same move on a skin that changes over across the whole bone
        self.assertEqual(push(soft, -0.3)['fold']['studs'], 0.0)
        for rig in (slime(band=0.4), unbound(slime())):  # no edges, or no skin: from where the joint passes its parent's
            self.assertEqual(push(rig, -0.45)['fold']['studs'], 0.0)
            a = push(rig, -0.6)
            self.assertAlmostEqual(a['fold']['studs'], 0.1, places=6)
            self.assertTrue(any('through itself' in e for e in a['errors']), a['errors'])
        self.assertEqual(push(sharp, 0.5)['fold']['studs'], 0.0, 'a stretch folds nothing')
        self.assertEqual(cc.gait(stub(), 'Run', speed=16).audit()['fold']['studs'], 0.0, 'a stub leg slides along itself by design')

    def test_squash_keeps_the_underside_on_the_floor(self):
        rig = slime(edges=True, band=1.0)  # the middle bone's weight reaches down to the floor
        low = {'Mid': {'move': (0, 0, -0.3)}, 'Top': {'move': (0, 0, -0.15)}}
        by_hand = cc.shot(rig, 'Hop', 24, [(0, low), (12, {'Mid': {'move': (0, 0, 0.05)}, 'Top': {'move': (0, 0, 0.05)}}), (24, low)], loop=True)
        self.assertTrue(any('under the floor' in e for e in by_hand.audit()['errors']), 'keyed by hand, the squash sinks')
        lowest = lambda clip: [float(rig.posed(p)[:, 2].min()) for p in clip.poses]
        for ease in ('smooth', 'linear', 'in', 'out', 'snap'):
            hop = cc.shot(rig, 'Hop', 24, [(0, cc.squash(rig, 0.25)), (6, cc.squash(rig, -0.1), ease), (12, cc.squash(rig, 0.0, lift=0.8), ease),
                                           (18, cc.squash(rig, -0.05), ease), (24, cc.squash(rig, 0.25), ease)], loop=True, speed=8)
            lows = lowest(hop)
            self.assertGreater(min(lows), -1e-9, ease)  # never under the floor, with no settle
            for f, height in ((0, 0.0), (6, 0.0), (12, 0.8), (18, 0.0), (24, 0.0)):
                self.assertAlmostEqual(lows[f], height, places=9, msg=(ease, f))  # and on it at every key
            a = hop.audit()
            self.assertTrue(a['ok'], a['errors'])
            self.assertEqual((a['floor']['depth'], a['fold']['studs'], hop.speed, hop.priority), (0.0, 0.0, 8, 'Movement'))
        key = cc.squash(rig, 0.25)
        self.assertEqual(set(key), {'Base', 'Mid', 'Top'})
        self.assertAlmostEqual(key['Mid']['move'][2] + key['Top']['move'][2], -0.25 * 1.9)  # the top bone comes down a quarter of the height
        self.assertAlmostEqual(key['Top']['move'][2] / key['Mid']['move'][2], (1.4 - 0.9) / (0.9 - 0.35))  # each bone by its own height above its parent
        pose = cc.Pose()
        for bone, v in key.items():
            pose.shift(bone, *v['move'])
        self.assertAlmostEqual(float(rig.posed(pose)[:, 2].max()), 0.75 * 1.9, delta=0.04)  # and the creature stands a quarter shorter
        self.assertGreater(key['Base']['move'][2], 0.01, 'the body bone is lifted by what the skin would sink')
        tall = cc.squash(rig, 0.0, turns={'Top': (10, 0, 0)})
        self.assertEqual(tall['Top']['turn'], (10, 0, 0))
        with self.assertRaisesRegex(ValueError, 'is the most this skin takes'):
            cc.squash(slime(edges=True, band=0.4), 0.6)
        with self.assertRaisesRegex(ValueError, 'no legs'):
            cc.squash(stub(), 0.2)
        self.assertEqual(cc.squash(unbound(slime()), 0.2, lift=0.5)['Base']['move'], (0.0, 0.0, 0.5))

    def test_a_sole_keyed_to_another_place_steps_there(self):
        rig = quadruped()
        low = {'Hips': {'move': (0, 0, -0.15)}}  # room for the leg to reach
        to = (0.05, 0.3, 0.0)
        keys = [(0, dict(low, **{'@F_L': (0, 0, 0)})), (30, dict(low, **{'@F_L': to})), (40, dict(low, **{'@F_L': to}))]
        rest = rig.legs['F_L']['sole']
        track = lambda clip: np.array([rig.sole(p, 'F_L') - rest for p in clip.poses])
        step = cc.shot(rig, 'Step', 40, keys)
        a = step.audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertLess(a['slide']['studs'], 1e-6)
        path = track(step)
        down = path[:, 2] <= cc.CONTACT
        self.assertLess(np.abs(np.diff(path[:, :2], axis=0))[down[1:] & down[:-1]].max(), 1e-9, 'it travels only while lifted')
        self.assertAlmostEqual(path[:, 2].max(), 0.25, delta=0.005)  # 0.16 of the leg, and at least 0.25 studs
        np.testing.assert_allclose(path[-1], to, atol=1e-6)
        self.assertNotIn('Ignore', saved(step))
        drag = cc.shot(rig, 'Death', 40, keys, drag='F_L')  # the drag is meant: as keyed, measured, and not reported
        a = drag.audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertAlmostEqual(a['slide']['studs'], math.hypot(0.05, 0.3), places=3)
        self.assertEqual((a['slide']['meant'], a['warnings'], drag.ignore, saved(drag)['Ignore']), (['F_L'], [], ['slide'], ['slide']))
        self.assertLess(track(drag)[:, 2].max(), 0.02)
        skim = cc.shot(rig, 'Skim', 40, keys, lift=0.08)  # a lift under the contact height skims, and the audit says so
        a = skim.audit()
        self.assertTrue(any("F_L's sole slides 0.30 studs" in e and 'drag=' in e for e in a['errors']), a['errors'] + a['warnings'])
        down_keys = [(0, dict(low, **{'@F_L': (0, 0, 0.5)})), (20, dict(low, **{'@F_L': (0, 0.3, 0)}), 'in')]
        path = track(cc.shot(rig, 'Down', 30, down_keys))  # from the air: over its landing place before it comes near the floor
        first = int(np.argmax(path[:, 2] <= cc.CONTACT))
        self.assertAlmostEqual(path[first, 1], 0.3, places=9)
        self.assertLess(path[first - 3, 1], 0.29)
        shuffle = track(cc.shot(rig, 'Shuffle', 20, [(0, dict(low, **{'@F_L': (0, 0, 0)})), (20, dict(low, **{'@F_L': (0, 0.04, 0)}))]))
        self.assertLess(shuffle[:, 2].max(), 1e-6, 'a move under 0.05 studs stays on the floor')
        paw = track(cc.shot(rig, 'Paw', 20, [(0, {'@F_L': (0, 0, 0)}), (10, {'@F_L': (0, 0, 0.3)}), (20, {'@F_L': (0, 0, 0)})]))
        self.assertLess(np.abs(paw[:, :2]).max(), 1e-9)  # a sole lifted where it stands is keyed as before
        self.assertAlmostEqual(paw[10, 2], 0.3, places=6)
        self.assertIsNone(cc.gait(rig, 'Walk', step=2).audit()['slide'], 'a gait\'s feet travel back by design')

    def test_skin_through_a_rigid_piece_is_reported(self):
        helmet = ((0, -0.06, 4.8), 0.75)  # round the head, riding on the chest
        wave = lambda rig: cc.shot(rig, 'Wave', 20, [(0, {'UpperArm_L': (0, 0, 0)}), (10, {'UpperArm_L': (0, 0, -150), 'LowerArm_L': (0, 0, -20)}),
                                                     (20, {'UpperArm_L': (0, 0, 0)})])
        rig = biped()
        self.assertNotIn('keep', wave(rig).audit(), 'nothing declared, nothing measured')
        rig.keep_out('Helmet', 'Chest', sphere=helmet)
        self.assertGreater(int((cc._inside(rig.keeps['Helmet'], rig.V) > 0).sum()), 20, 'the head is inside it at rest')
        a = cc.idle(rig, 'Idle', step=5).audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertLess(a['keep']['depth'], 0.02)
        a = wave(rig).audit()
        self.assertFalse(a['ok'])
        self.assertGreater(a['keep']['depth'], 0.05)
        self.assertEqual((a['keep']['piece'], a['keep']['bone'] in ('LowerArm_L', 'UpperArm_L'), 5 <= a['keep']['frame'] <= 15), ('Helmet', True, True))
        self.assertTrue(any('enters Helmet' in e and 'rides on Chest' in e for e in a['errors']), a['errors'])
        deep = a['keep']['depth']
        lean = cc.shot(rig, 'Lean', 20, [(0, {'Chest': (0, 0, 0)}), (10, {'Chest': (25, 20, 10)}), (20, {'Chest': (0, 0, 0)})]).audit()
        self.assertLess(lean['keep']['depth'], 1e-9, 'the piece rides on its bone with all that bone carries')
        loose = biped()
        loose.keep_out('Helmet', 'Chest', sphere=helmet, tol=deep + 0.01)
        self.assertTrue(wave(loose).audit()['ok'], 'a piece takes its own tolerance')
        hull = biped()
        hull.keep_out('Helmet', 'Chest', points=np.array(helmet[0]) + helmet[1] * cc._spread(600))
        self.assertAlmostEqual(wave(hull).audit()['keep']['depth'], deep, delta=0.012)  # a round hull: within half a percent of its size
        block = biped()
        block.keep_out('Block', 'Chest', box=((-0.75, -0.81, 4.05), (0.75, 0.69, 5.55)))
        self.assertGreater(wave(block).audit()['keep']['depth'], deep)
        bare = unbound(biped())  # with no skin, the bones' own lines: thinner than the arm, so they enter later and less
        bare.keep_out('Helmet', 'Chest', sphere=helmet)
        a = wave(bare).audit()
        self.assertEqual((a['keep']['of'], a['keep']['depth'], a['keep']['piece']), ('bones', 0.0, None))
        self.assertTrue(any('no mesh bound' in w and 'keep-out' in w for w in a['warnings']), a['warnings'])
        bare.keep_out('Helmet', 'Chest', sphere=(helmet[0], 0.95))
        a = wave(bare).audit()
        self.assertEqual((a['keep']['of'], a['keep']['piece']), ('bones', 'Helmet'))
        self.assertTrue(any(e.startswith('a bone around') and 'enters Helmet' in e for e in a['errors']), a['errors'])
        with self.assertRaisesRegex(ValueError, 'give one of'):
            rig.keep_out('Both', 'Chest', sphere=helmet, box=((0, 0, 0), (1, 1, 1)))

    def test_a_hull_is_exact_with_its_faces_normals_and_open_where_no_face_looks(self):
        tilt = cc.turn(20, 30, 10)
        corners = np.array([(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], float) @ tilt.T + (0, 0, 3)
        faces = np.concatenate((tilt.T, -tilt.T))  # the six ways the tilted box's faces look
        rig = cc.Rig({'Root': {'head': (0, 0, 0), 'tail': (0, 0, 1), 'parent': None}})
        rig.keep_out('Loose', 'Root', points=corners)
        rig.keep_out('Exact', 'Root', points=corners, normals=faces)
        rig.keep_out('Cup', 'Root', points=corners, normals=np.concatenate((tilt.T, -tilt.T[:2])))  # no face on its -z side
        probe = np.array([(0, 0, 3), tilt @ (0, 0, -0.95) + (0, 0, 3), tilt @ (0, 0, 0.95) + (0, 0, 3), tilt @ (0, 0, 1.2) + (0, 0, 3)], float)
        exact = cc._inside(rig.keeps['Exact'], probe, entry=True)
        np.testing.assert_allclose(exact[:3], (1.0, 0.05, 0.05), atol=1e-6)
        self.assertLess(exact[3], 0.0)
        loose = cc._inside(rig.keeps['Loose'], probe, entry=True)
        self.assertTrue(1.0 <= loose[0] <= 1.1, loose)  # without them a flat face off the axes stands a little proud
        cup = cc._inside(rig.keeps['Cup'], probe, entry=True)
        self.assertLessEqual(cup[1], 0.0, 'what comes in through the opening has touched nothing')
        self.assertAlmostEqual(cup[2], 0.05, places=5)
        resting = cc._inside(rig.keeps['Cup'], probe)[1]  # though it is inside, for what rests there: the side with no face
        self.assertTrue(0.05 <= resting <= 0.15, resting)  # is closed by the nearest directions, up to a tenth of its half width proud


class Stance(unittest.TestCase):
    def test_every_clip_starts_from_the_stance(self):
        plain, stood = biped(), biped()
        stance = stood.stand({'UpperArm_L': (0, 0, 40), 'LowerArm_L': (0, -15, 0)}, mirror=True)
        self.assertEqual({k: round(cc.degrees(v), 6) for k, v in stance.rot.items() if cc.degrees(v) > 1e-6},
                         {'UpperArm_L': 40.0, 'UpperArm_R': 40.0, 'LowerArm_L': 15.0, 'LowerArm_R': 15.0})
        still = {'Arm_L': {'sway': 0, 'bounce': 0}, 'Arm_R': {'sway': 0, 'bounce': 0}}

        def carried(u, pose, r):  # the offset carried through every sample, as it had to be
            pose.turn('UpperArm_L', pitch=20 * cc.wave(u), roll=40).turn('UpperArm_R', pitch=-20 * cc.wave(u), roll=-40)
            pose.turn('LowerArm_L', yaw=-15).turn('LowerArm_R', yaw=15)

        def swing(u, pose, r):  # with the stance: only what moves
            pose.turn('UpperArm_L', pitch=20 * cc.wave(u)).turn('UpperArm_R', pitch=-20 * cc.wave(u))
        a = cc.idle(plain, 'Idle', step=5, chains=still, extra=carried)
        b = cc.idle(stood, 'Idle', step=5, chains=still, extra=swing)
        turn, move = differ(a, b)
        self.assertLess(turn, 1e-4)
        self.assertLess(move, 1e-9)
        self.assertTrue(b.audit()['ok'])
        hold = cc.shot(stood, 'Hold', 10, [(0, {'UpperArm_L': (0, 0, 0)}), (10, {'UpperArm_L': (0, 0, 0)})])
        self.assertAlmostEqual(cc.degrees(hold.poses[0].rot['UpperArm_L'].T @ cc.turn(roll=40)), 0.0, places=6)  # a key of zero is the stance
        self.assertAlmostEqual(cc.degrees(hold.poses[0].rot['LowerArm_R'].T @ cc.turn(yaw=15)), 0.0, places=6)
        for clip in (cc.gait(stood, 'Walk', step=2, chains=still), cc.shot(stood, 'Wave', 20, [(0, {'UpperArm_R': (0, 0, 0)}), (10, {'UpperArm_R': (0, 0, 60)}),
                                                                                               (20, {'UpperArm_R': (0, 0, 0)})])):
            self.assertTrue(clip.audit()['ok'], clip.name)
            self.assertAlmostEqual(cc.degrees(clip.poses[0].rot['UpperArm_L'].T @ cc.turn(roll=40)), 0.0, places=5)
            self.assertEqual(len(saved(clip)['Samples']), len(clip.poses))
        self.assertIsNone(stood.stand())  # cleared: the clips come out as they always did
        self.assertEqual(differ(cc.idle(stood, 'Idle', step=5), cc.idle(plain, 'Idle', step=5)), (0.0, 0.0))

    def test_a_stance_brings_the_soles_in(self):
        rig = quadruped()
        rest = {k: limb['sole'].copy() for k, limb in rig.legs.items()}
        hips = {k: rig.head[limb['bones'][0]] for k, limb in rig.legs.items()}
        with self.assertRaisesRegex(ValueError, 'stance: .* short of its sole'):
            rig.stand(soles=0.5)  # these legs stand too straight to bring a sole under the hip without sinking
        rig.stand({'Hips': {'move': (0, 0, -0.12)}}, soles=0.5)
        idle = cc.idle(rig, 'Idle', step=5)
        a = idle.audit()
        self.assertTrue(a['ok'], a['errors'])
        self.assertLess(a['slide']['studs'], 1e-6)
        for leg in rig.legs:
            at = rig.sole(idle.poses[0], leg)
            np.testing.assert_allclose(at[:2], (rest[leg][:2] + hips[leg][:2]) / 2, atol=1e-6)  # half of the way to under its hip
            self.assertAlmostEqual(at[2], 0.0, places=6)
        step = cc.shot(rig, 'Step', 20, [(0, {'@F_L': (0, 0, 0)}), (20, {'@F_L': (0, 0, 0.2)})])
        np.testing.assert_allclose(rig.sole(step.poses[0], 'F_L')[:2], (rest['F_L'][:2] + hips['F_L'][:2]) / 2, atol=1e-6)  # '@leg' from the stance's spot
        self.assertEqual(set(saved(idle)['Feet']), {'FootF_L', 'FootF_R', 'FootB_L', 'FootB_R'})
        np.testing.assert_allclose(saved(idle)['Feet']['FootF_L'], rest['F_L'], atol=1e-6)  # the file's Feet stay the rest contacts
        with self.assertRaisesRegex(ValueError, 'no leg'):
            rig.stand(soles={'Nose': 0.3})
        mirrored = quadruped()
        mirrored.stand({'Hips': {'move': (0, 0, -0.12)}}, soles={'F_L': (-0.05, 0.1, 0)}, mirror=True)
        pose = mirrored._stand()
        np.testing.assert_allclose(mirrored.sole(pose, 'F_R') - rest['F_R'], (0.05, 0.1, 0), atol=1e-6)

    def test_a_gait_steps_round_soles_brought_in_from_a_wide_stance(self):
        rig = spread(1.4)
        lowered = lambda clip: float(next((n.split()[2] for n in clip.notes if n.startswith('body lowered')), 0))
        wide = cc.gait(rig, 'Walk', speed=6)
        near = cc.gait(rig, 'Walk', speed=6, soles=0.35)
        for clip in (wide, near):
            self.assertTrue(clip.audit()['ok'], clip.notes)
            self.assertAlmostEqual(clip.speed, 6.0, delta=0.05)
        self.assertGreater(near.frames, wide.frames + 10, 'the cycle keeps its own pace')
        self.assertLess(lowered(near), lowered(wide) - 0.1, 'and the body its height')
        self.assertTrue(any('deep=' in n for n in wide.notes if n.startswith('body lowered')), wide.notes)
        self.assertTrue(any('period=' in n and 'soles=' in n for n in wide.notes if n.startswith('cycle quickened')), wide.notes)
        rest = rig.legs['1_L']['sole'].copy()
        planted = lambda clip: clip.poses[int(round((clip.stance['1_L'][0] + clip.stance['1_L'][1] / 2) * clip.frames))]
        hip = rig.head['Leg1Femur_L']
        self.assertAlmostEqual(rig.sole(planted(near), '1_L')[0], rest[0] + 0.35 * (hip[0] - rest[0]), delta=0.05)  # mid-stance, 0.35 of the way in
        self.assertEqual(differ(cc.idle(rig, 'Idle', step=5), cc.idle(spread(1.4), 'Idle', step=5)), (0.0, 0.0), 'for that cycle only')
        rig.stand(soles=0.35)  # the same for every clip
        self.assertEqual(differ(cc.gait(rig, 'Walk', speed=6), near), (0.0, 0.0))
        self.assertAlmostEqual(rig.sole(cc.idle(rig, 'Idle', step=5).poses[0], '1_L')[0], rest[0] + 0.35 * (hip[0] - rest[0]), places=6)
        far = cc.gait(spread(1.4), 'Walk', speed=6, soles=0.6)  # too far in: the lower bone is twice the upper and cannot fold under the hip
        self.assertTrue(any('folds past its least reach' in n and 'crouch=' in n for n in far.notes), far.notes)
        self.assertLess(far.speed, 1.0)
        raised = cc.gait(spread(1.4), 'Walk', speed=6, soles=0.6, crouch=-0.1)  # as the note says: the body raised
        self.assertTrue(raised.audit()['ok'])
        self.assertAlmostEqual(raised.speed, 6.0, delta=0.05)
        with self.assertRaisesRegex(ValueError, 'is folded .* past its least reach.*raise the body'):
            cc.gait(spread(1.4), 'Walk', speed=6, soles=0.9)

    def test_a_gaits_notes_say_which_number_to_pass_first(self):
        rig = biped()
        flat = cc.gait(rig, 'Walk', strike=0, push=0, back=0)  # flat feet: the body sinks to spare the knees
        note = next(n for n in flat.notes if n.startswith('body lowered'))
        self.assertIn('pass deep= first', note)
        self.assertIn('period=', note)
        low = float(note.split()[2])
        capped = cc.gait(rig, 'Walk', strike=0, push=0, back=0, deep=0.5 * low / rig.length('Leg_L'))
        self.assertTrue(capped.audit()['ok'])
        self.assertLessEqual(float(next((n.split()[2] for n in capped.notes if n.startswith('body lowered')), 0)), 0.5 * low + 0.011)
        self.assertEqual(cc.gait(rig, 'Walk', step=2, priority='Action').priority, 'Action')

    def test_a_body_lowered_through_the_floor_is_noted_with_what_cures_it(self):
        rig = spread(1.6)
        for name, speed, named in (('Walk', 6, {'deep'}), ('Run', 12, {'crouch', 'deep'})):
            clip = cc.gait(rig, name, speed=speed)
            self.assertTrue(any('under the floor' in e for e in clip.audit()['errors']), name)
            note = next(n for n in clip.notes if n.startswith('the underside goes'))
            said = {k: float(v) for k, v in re.findall(r'(deep|crouch)=(-?[0-9.]+)', note)}
            self.assertEqual(set(said), named, note)
            cured = cc.gait(rig, name, speed=speed, **said)  # passing what the note names
            self.assertTrue(cured.audit()['ok'], cured.audit()['errors'])
            self.assertFalse(any(n.startswith('the underside') for n in cured.notes))


class Pictures(unittest.TestCase):
    def test_sticks_draws_the_bare_skeleton_with_no_other_library(self):
        rig = unbound(biped())
        clip = cc.shot(rig, 'Wave', 30, [(0, {'UpperArm_L': (0, 0, 0)}), (15, {'UpperArm_L': (0, 0, -120), '@Leg_R': (0, 0, 0.4)}), (30, {'UpperArm_L': (0, 0, 0)})])
        warm = lambda img: (img[..., 0] > 200) & (img[..., 1] > 120) & (img[..., 2] < 110)
        cool = lambda img: (img[..., 2] > 200) & (img[..., 0] < 130)
        with tempfile.TemporaryDirectory() as tmp:
            front = read_png(cc.sticks(clip, Path(tmp) / 'front.png', count=4, azimuth=0, elevation=0, size=240))
            back = read_png(cc.sticks(clip, Path(tmp) / 'back.png', count=4, azimuth=180, elevation=0, size=240))
            side = read_png(cc.sticks(clip, Path(tmp) / 'side.png', count=4, size=240))
            two = read_png(cc.sticks(clip, Path(tmp) / 'two.png', frames=(0, 15), azimuth=0, elevation=0, size=240, cols=1))
        h, w = front.shape[:2]
        self.assertEqual(side.shape[0], 240 + 8, 'a tall creature: the cell is as tall as `size`')
        cell = (w - 4) // 4
        first = front[:, 4:4 + cell]
        xs = lambda mask: np.nonzero(mask)[1].mean()
        self.assertGreater(warm(first).sum(), 100)
        self.assertGreater(cool(first).sum(), 100)
        self.assertGreater(xs(warm(first)), xs(cool(first)) + 10, 'seen from the front its left side stands on the right')
        firstback = back[:, 4:4 + cell]
        self.assertLess(xs(warm(firstback)), xs(cool(firstback)) - 10, 'and from behind on the left')
        self.assertEqual(two.shape[0], 2 * (h - 4) + 4, 'two frames named, one a row')
        raised = two[4 + (h - 4):]
        rows = lambda mask: np.nonzero(mask)[0].min()
        self.assertLess(rows(warm(raised)), rows(warm(two[:h - 4])) - 20, 'the raised arm shows')
        self.assertEqual(cc._view(biped(), None, None), (90.0, 4.0))
        self.assertEqual(cc._view(spread(1.4), None, None), (55.0, 15.0), 'a wide flat creature is seen three-quarter')
        self.assertEqual(cc._view(spread(1.4), 10, None), (10, 15.0))

    def test_a_saved_clip_reads_back(self):
        rig = quadruped()
        for clip in (cc.gait(rig, 'Walk', step=2), cc.shot(rig, 'Paw', 20, [(0, {'@F_L': (0, 0, 0)}), (10, {'@F_L': (0, 0, 0.3)}), (20, {'@F_L': (0, 0, 0)})],
                                                           markers={'Hit': 10}, drag='B_L')):
            with tempfile.TemporaryDirectory() as tmp:
                back = cc.load(rig, clip.save(Path(tmp) / 'clip.json'))
            self.assertEqual((back.name, back.frames, back.step, back.loop, back.priority, back.markers, back.ignore, back.air),
                             (clip.name, clip.frames, clip.step, clip.loop, clip.priority, clip.markers, clip.ignore, False))
            self.assertAlmostEqual(back.speed or 0.0, clip.speed or 0.0, places=3)
            for p, q in zip(clip.poses, back.poses):
                np.testing.assert_allclose(rig.posed(q), rig.posed(p), atol=2e-5)
            a, b = clip.audit(), back.audit()
            self.assertEqual((b['ok'], b['turn']['bone']), (a['ok'], a['turn']['bone']))
            self.assertAlmostEqual(b['floor']['depth'], a['floor']['depth'], places=4)
        self.assertTrue(cc.load(rig, _fly_file()).air, 'no Feet in the file of a creature with legs: a clip in the air')
        self.assertFalse(cc.load(rig, _fly_file(), air=False).air)


def _fly_file():
    path = Path(tempfile.mkdtemp()) / 'Fly.json'
    rig = quadruped()
    rig.chain('Wing', ('Tail1', 'Tail2'))
    cc.fly(rig, 'Fly', step=2, wings=('Wing',)).save(path)
    return path


if __name__ == '__main__':
    unittest.main()
