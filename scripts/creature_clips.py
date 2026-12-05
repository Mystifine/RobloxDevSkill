"""Clips for a creature's own skeleton, generated and checked in numbers before Blender or Studio see them
(references/rigs/creature-clips.md). numpy alone; the last section runs inside Blender.

Space: the creature faces -Y, its left is +X, the floor is z = 0, 1 unit = 1 stud.

A turn is (pitch, yaw, roll) in degrees: three turns of the body part as a whole about the creature's own axes, whichever way
its bone points, measured from the rest pose (from the stance, once rig.stand gives one) and relative to the bone's parent.
    pitch +  the turn that lifts a nose, about the left-right axis: what points forward rises (a head, a muzzle), what points
             up leans back (an upright spine, chest or neck: its face turns up; minus bows it to the floor), what hangs down
             swings forward (a leg, a lowered arm), what points back drops (a tail), and what points sideways only twists
             about its own length (an arm held out like a T)
    yaw +    the turn to its left, about the up axis: what points forward swings to the creature's left, what points to its
             left swings back, what points to its right swings forward, what points up or down only twists
    roll +   the turn that drops its left side, about the front-back axis: what points to its left drops (minus raises a left
             arm), what points to its right rises, what points up leans to its left, what hangs down swings to its right,
             what points forward or back only twists
A pose mirrors by its sided names changing sides with yaw, roll and x turned over and pitch kept (cc.mirror). In one turn
the roll is made first, then the pitch, then the yaw.

    rig = cc.Rig.of(creature)                    a creature_kit.Creature's bones; cc.Rig.read(armature) in Blender;
                                                 cc.Rig({name: {'head': xyz, 'tail': xyz, 'parent': name or None}})
    rig.leg('F_L', ('LegF1_L', 'LegF2_L', 'FootF_L'), mirror=True)
                                                 a limb that plants, hip to end: 1 bone aims and slides, 2 bend and plant the
                                                 lower one's end, 3 add a foot that stays flat, 4 add a hock before the foot;
                                                 first=1 leaves a leading bone (a shoulder blade, an insect's coxa) to your keys
    rig.chain('Tail', ('Tail1', 'Tail2', 'Tail3'))      a chain that follows through (tail, ear, antenna, fin)
    rig.look('Neck', 'Head')                     the bones that keep the head steady while the body moves
    rig.bind(*cc.skin_of(mesh))                  the skinned mesh (vertices, weights, bone names): soles, the floor guard and the
                                                 audit measure it; without it the soles are the last bones' tails and the audit
                                                 measures the bones' own lines
    rig.stand({'UpperArm_L': (0, 0, 52)}, mirror=True)      the stance, where the creature does not stand as it rests: every
                                                 clip starts from it (arms modelled spread, soles brought in from a wide stance)
    rig.keep_out('Helmet', 'Chest', sphere=((0, 0, 3.8), 1.2))     a rigid piece riding on a bone that the skin must stay out of
    clip = cc.gait(rig, 'Run', speed=16)         an in-place cycle for the speed the creature really moves at (studs/s): the
                                                 pattern comes from its size and that speed (pick()), or name one of GAITS;
                                                 every number can be passed (period, stride, duty, lift, bob, twist, roll,
                                                 shift, lean, crouch, strike, push, back, toe, fold, hock, steady, nod, soles,
                                                 chains={'Tail': {...}}, phases={leg: 0..1}, extra=fn(u, pose, rig) for arms,
                                                 wings, a jaw)
    clip = cc.idle(rig, 'Idle')                  breathing on planted feet; with no legs, a body settling where it rests
    clip = cc.fly(rig, 'Fly', speed=16)          wings beating, the body riding them, legs tucked: flight made for a speed
    clip = cc.hover(rig, 'Idle')                 a flyer's Idle: several beats in one clip, a slow drift and a look around
    clip = cc.slither(rig, 'Slither', 'Body', speed=5)      a wave travelling down a chain listed from the head end, solved
                                                 for a speed: a snake, a fish, an eel
    clip = cc.shot(rig, 'Pounce', frames=48, keys=[(frame, {bone: (pitch, yaw, roll), '@F_L': (dx, dy, dz)}, 'smooth'), ...])
                                                 a one-shot or a keyed loop: each channel eases between its own keys; legs stay
                                                 planted on their soles unless '@leg' moves or frees them, and a sole keyed
                                                 to another place on the floor steps there
    cc.squash(rig, 0.25)                         a shot's key for a blob a quarter shorter, its underside kept on the floor
    cc.mirror({'ArmA1_L': (10, -12, 14)})        a key's left side given once: the right side's twin added
    clip.audit()                                 floor, reach, slide, keep-out, fold, joint speed, travel, loop seam:
                                                 {'ok', 'errors', 'warnings', ...}
    clip.bends(8)                                poses for creature_kit's c.build(poses=...): the mesh is refined for these clips
    clip.save(path)                              world deltas a sample, the JSON clip_import.py deltas reads;
    clip = cc.load(rig, path)                    and a saved file as a clip again
    cc.sticks(clip, path)                        the clip as stick figures on a sheet: no mesh, no Blender (the bare skeleton)
    cc.use(armature, clip)                       the clip as the armature's Blender action (made on first use; 60 fps, a key
                                                 a sample): for cc.strip, blender_anim.audit and export_fbx
    cc.strip(clip, armature, mesh, path)         the clip's frames on a sheet with the floor drawn in: look before Studio
    cc.hold(armature, {'Tail1': (0, -90, 0)})    one pose held on the armature, for a comparison with a posed reference;
    cc.rest(armature)                            and the armature back at rest

Every generator solves each planted limb at every sample (IK), then lifts any limb whose skin dips under the floor (the guard),
so a planted foot neither slides nor sinks whatever the body does above it. The body bone is the one bone under the root that
carries every limb; the root itself never moves."""
import json
import math
from pathlib import Path
import re
import struct
import uuid
import zlib

import numpy as np

try:
    import bpy
except ImportError:  # plain Python: everything but skin_of, hull_of, Rig.read, Clip.action, use, strip, hold and rest
    bpy = None

FPS = 60
I3 = np.eye(3)
TUCK = 0.6               # how far a one-bone leg may draw up into the body, as a share of its length
LAND, LEAVE = 0.18, 0.5  # shares of a stance: a rolling foot is flat by the first, and its heel starts to lift at the second
CONTACT = 0.15           # studs: a sole this near the floor counts as on it, the height Studio's audit plants a foot at
SHUFFLE = 0.05           # studs: a sole keyed to move less than this along the floor slides there; further, it steps
SIDE = re.compile(r'_([A-Za-z]?)([LR])(\d*)$')  # as creature_kit: Ear_L, Leg_FL, Wing_L2


def flip(name):
    """The mirrored twin's name: Ear_L -> Ear_R, Leg_FL -> Leg_FR, Wing_L2 -> Wing_R2; a centre name stays."""
    return SIDE.sub(lambda m: f"_{m.group(1)}{'R' if m.group(2) == 'L' else 'L'}{m.group(3)}", name) if name else name


def _twin(kind, name, bones):
    """The other side's name and bones for mirror=True; a name with no side in it would overwrite the limb it mirrors."""
    lone = [n for n in (name,) + tuple(bones) if flip(n) == n]
    if lone:
        raise ValueError(f'{kind} {name}: mirror=True needs a side in its name and in every bone (F_L, Leg_FL, Wing_L2); '
                         f'{lone[0]} has none')
    return flip(name), tuple(flip(b) for b in bones)


def mirror(values, swap=False):
    """A key's other side. values: a shot's {channel: value}, or the pose given to Rig.stand, with the left side given
    once. Each sided channel's twin is added with its yaw, its roll and its x turned over and its pitch kept: a bone's
    (pitch, yaw, roll) becomes (pitch, -yaw, -roll), and a move's or a sole's (x, y, z) becomes (-x, y, z), in a tuple or in
    a dict's 'turn' and 'move'. A twin that `values` already holds is kept as given, and a channel with no side in its name
    is left alone.
        rear = cc.mirror({'Head': (12, 0, 0), 'ArmA1_L': (-25, 10, -75), '@Leg1_L': (0.15, -0.2, 1.3)})
    swap=True gives the whole pose as a mirror shows it instead: the sides change places, and the middle bones' yaw, roll
    and x turn over too (a wave of the right hand from the keys of a left one). Returns a new dict."""
    def over(ch, v):
        if isinstance(v, dict):
            v = dict(v)
            if 'turn' in v:
                v['turn'] = (v['turn'][0], -v['turn'][1], -v['turn'][2])
            if 'move' in v:
                v['move'] = (-v['move'][0], v['move'][1], v['move'][2])
            return v
        return (-v[0], v[1], v[2]) if ch.startswith('@') else (v[0], -v[1], -v[2])
    out = {}
    for ch, v in values.items():
        other = '@' + flip(ch[1:]) if ch.startswith('@') else flip(ch)
        if swap:
            out[other] = over(ch, v)
        else:
            out[ch] = v
            if other != ch and other not in values:
                out[other] = over(ch, v)
    return out


_twins = mirror  # for the methods whose own `mirror` argument hides it


def _norm(v):  # numpy's norm and cross cost ten times these on three numbers, and a clip solves thousands of limbs
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _cross(a, b):
    return np.array((a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]))


def _unit(v):
    v = np.asarray(v, float)
    n = _norm(v)
    return v / n if n > 1e-12 else v


def rot(axis, degrees):
    """A turn of `degrees` about `axis` (right-handed)."""
    x, y, z = _unit(axis)
    t = math.radians(degrees)
    K = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    return I3 + math.sin(t) * K + (1.0 - math.cos(t)) * (K @ K)


def turn(pitch=0.0, yaw=0.0, roll=0.0):
    """The creature's turn as a matrix: yaw, then pitch, then roll (module docstring). Written out: rot((0, 0, 1), yaw) @
    rot((1, 0, 0), -pitch) @ rot((0, 1, 0), roll) costs ten times this, and a clip makes thousands."""
    if not (pitch or yaw or roll):
        return I3.copy()
    y, a, b = math.radians(yaw), math.radians(-pitch), math.radians(roll)
    cy, sy, ca, sa, cb, sb = math.cos(y), math.sin(y), math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    return np.array(((cy * cb - sy * sa * sb, -sy * ca, cy * sb + sy * sa * cb),
                     (sy * cb + cy * sa * sb, cy * ca, sy * sb - cy * sa * cb),
                     (-ca * sb, sa, ca * cb)))


def _basis(along, normal):
    """A frame whose first axis runs `along` and whose second leans toward `normal`, as columns."""
    x = _unit(along)
    y = _unit(normal - (normal @ x) * x)
    return np.array((x, y, _cross(x, y))).T


def arc(a, b):
    """The shortest turn taking direction `a` to direction `b`."""
    a, b = _unit(a), _unit(b)
    c = float(a @ b)
    if c > 1.0 - 1e-12:
        return I3.copy()
    if c < -1.0 + 1e-9:
        side = _cross(a, (1.0, 0.0, 0.0)) if abs(a[0]) < 0.9 else _cross(a, (0.0, 1.0, 0.0))
        return rot(side, 180.0)
    v = _cross(a, b)
    K = np.array([[0.0, -v[2], v[1]], [v[2], 0.0, -v[0]], [-v[1], v[0], 0.0]])
    return I3 + K + K @ K / (1.0 + c)


def quat(R):
    """(w, x, y, z) of a rotation matrix."""
    t = R[0, 0] + R[1, 1] + R[2, 2]
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        q = (0.25 * s, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s)
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        q = ((R[2, 1] - R[1, 2]) / s, 0.25 * s, (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s)
    elif R[1, 1] > R[2, 2]:
        s = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        q = ((R[0, 2] - R[2, 0]) / s, (R[0, 1] + R[1, 0]) / s, 0.25 * s, (R[1, 2] + R[2, 1]) / s)
    else:
        s = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        q = ((R[1, 0] - R[0, 1]) / s, (R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s, 0.25 * s)
    q = np.array(q)
    return q / np.linalg.norm(q)


def unquat(q):
    """A unit quaternion (w, x, y, z) as its 3x3 rotation matrix: quat's inverse."""
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def slerp(A, B, t):
    """Part of the way (t in 0..1, or past 1 for an overshoot) from rotation A to rotation B, the short way round."""
    a, b = quat(A), quat(B)
    d = float(a @ b)
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        q = a + t * (b - a)
    else:
        w = math.acos(d)
        q = (math.sin((1 - t) * w) * a + math.sin(t * w) * b) / math.sin(w)
    return unquat(q / np.linalg.norm(q))


def degrees(R):
    """How far a rotation turns."""
    return math.degrees(math.acos(max(-1.0, min(1.0, (R[0, 0] + R[1, 1] + R[2, 2] - 1.0) / 2.0))))


def wave(u, times=1, late=0.0):
    """A cosine through a cycle: 1 at u = late, `times` peaks a cycle. For `extra` callbacks."""
    return math.cos(2.0 * math.pi * (times * u - late))


EASE = {
    'linear': lambda t: t,
    'smooth': lambda t: t * t * (3.0 - 2.0 * t),
    'in': lambda t: t * t,                       # gathers speed into the key: a strike
    'out': lambda t: 1.0 - (1.0 - t) ** 2,       # arrives slowing: a settle
    'snap': lambda t: 1.0 - (1.0 - t) ** 4,      # most of the way at once, then a long settle
    'over': lambda t: 1.0 + 2.70158 * (t - 1.0) ** 3 + 1.70158 * (t - 1.0) ** 2,  # passes the key by a tenth and comes back
}


def _blend(skin, V, W, names):
    """Points in a pose by linear blend skinning: skin is {bone: (R, t)}, W the points' weights on `names`."""
    out = np.zeros_like(V)
    for j in np.nonzero(W.any(0))[0]:
        R, t = skin[names[j]]
        out += W[:, j:j + 1] * (V @ R.T + t)
    return out


def _spread(count):
    """`count` directions spread evenly over the sphere (a spiral of equal steps in height and in the golden angle)."""
    k = np.arange(count) + 0.5
    z = 1.0 - 2.0 * k / count
    r, a = np.sqrt(1.0 - z * z), k * math.pi * (3.0 - math.sqrt(5.0))
    return np.stack((r * np.cos(a), r * np.sin(a), z), 1)


_DIRS = _spread(642)


def _inside(K, X, entry=False):
    """How deep points stand inside a keep-out volume, in studs (0 or less: outside). X: (n, 3), in the frame the volume
    rests in. Only points within its reach of its middle are measured. entry: count a point only where the side of the
    hull nearest it is one the piece's own faces look along; one that came in through an opening has touched nothing."""
    depth = np.full(len(X), -1.0)
    near = np.nonzero(np.linalg.norm(X - K['centre'], axis=1) < K['reach'])[0]
    if len(near):
        Y = X[near]
        if K['kind'] == 'sphere':
            depth[near] = K['radius'] - np.linalg.norm(Y - K['centre'], axis=1)
        elif K['kind'] == 'box':
            depth[near] = np.minimum(Y - K['lo'], K['hi'] - Y).min(1)
        else:
            gap = K['far'] - Y @ K['dirs'].T
            side = gap.argmin(1)
            depth[near] = gap[np.arange(len(Y)), side]
            if entry and K['wall'] is not None:
                depth[near] = np.where(K['wall'][side], depth[near], np.minimum(depth[near], 0.0))
    return depth


class Pose:
    """One sample of a clip. A bone that is not named stands as it rests.
    rot     {bone: 3x3 matrix}: its turn from rest, relative to its parent (module docstring)
    move    {bone: (x, y, z)}: how far its joint is moved, in studs, along the creature's axes as its parent stands in
            the pose (x to its left, y backward, z up)
    targets, miss, taut, near    what the limb solver left for the audit, by leg: the sole's target, how far it stopped
            short (studs), how straight the limb is pulled (1 = dead straight), and whether its hip is too near its sole
    Inside a generator's `extra` the pose is measured from the stance when the rig has one (Rig.stand); a clip's own
    `poses` are always measured from rest."""
    __slots__ = ('rot', 'move', 'targets', 'miss', 'taut', 'near')

    def __init__(self):
        self.rot, self.move, self.targets, self.miss, self.taut, self.near = {}, {}, {}, {}, {}, {}

    def turn(self, bone, pitch=0.0, yaw=0.0, roll=0.0):
        """Add a turn of (pitch, yaw, roll) degrees to what the bone already has in this pose; it does not replace it. Two
        calls of yaw=5 give 10, and in an `extra` it adds to what the generator set on that bone. The new turn is made
        before the one already there, so turns about one axis add up exactly; about different axes, put them in one call
        (roll, then pitch, then yaw) for the convention of the module docstring. Returns the pose, so calls chain."""
        self.rot[bone] = self.rot.get(bone, I3) @ turn(pitch, yaw, roll)
        return self

    def shift(self, bone, x=0.0, y=0.0, z=0.0):
        """Add (x, y, z) studs to the bone's move; it does not replace it (two shifts of 0.1 give 0.2). The axes are the
        creature's as the bone's parent stands in the pose: x to its left, y backward (it faces -Y), z up. Roblox bones
        carry no scale, so a move is how a body stretches or shortens. Returns the pose."""
        self.move[bone] = self.move.get(bone, np.zeros(3)) + np.array((x, y, z), float)
        return self

    def copy(self):
        """A pose of its own that changes nothing in this one."""
        p = Pose()
        p.rot = {k: v.copy() for k, v in self.rot.items()}
        p.move = {k: v.copy() for k, v in self.move.items()}
        p.targets = dict(self.targets)
        p.miss = dict(self.miss)
        p.taut = dict(self.taut)
        p.near = dict(self.near)
        return p


class Rig:
    """A skeleton as the clips see it: the bones at rest, which of them are limbs that plant (leg), chains that follow
    through (chain) and the bones that keep the head steady (look), the bound skin (bind), the stance (stand) and the rigid
    pieces the skin must stay out of (keep_out). Attributes: head, tail ({bone: xyz at rest, studs}), parent ({bone: name
    or None}), order (the bones, parents first), legs, chains ({name: bones}), steady, floor (its z), V, W, names (the
    bound skin, or None), hero_px (the creature's height on screen at its closest usual view, when the kit gave one)."""

    def __init__(self, bones, floor=0.0):
        """bones: {name: {'head': xyz, 'tail': xyz or None, 'parent': name or None}}, rest pose, in studs. A bone's head is
        its joint and its tail the end of what it carries; a tail left out is its first child's joint, or 0.2 studs up.
        floor: the height the creature stands on."""
        self.floor = float(floor)
        self.head = {n: np.array(tuple(b['head']), float) for n, b in bones.items()}
        self.parent = {n: b.get('parent') for n, b in bones.items()}
        self.tail = {}
        for n, b in bones.items():
            t = b.get('tail')
            if t is None:
                kids = [k for k, p in self.parent.items() if p == n]
                t = self.head[kids[0]] if kids else self.head[n] + np.array((0.0, 0.0, 0.2))
            self.tail[n] = np.array(tuple(t), float)
        self.order = []
        left = dict(self.parent)
        while left:
            ready = [n for n, p in left.items() if p is None or p in self.order]
            if not ready:
                raise ValueError(f'bones whose parents are missing or form a loop: {sorted(left)[:5]}')
            for n in ready:
                self.order.append(n)
                del left[n]
        self.legs, self.chains, self.steady = {}, {}, ()
        self.V = self.W = self.E = None
        self.names = []
        self._low, self._parts = {}, None
        self.keeps, self.hero_px = {}, None
        self._stance = None            # what stand() was given: (the pose from rest, the soles)
        self._base = None              # on the rig a stance makes: (the rig it stands for, the stance's skin there)
        self._bands, self._probe = {}, None

    # ------------------------------------------------------------------------------------------------------------ describe
    @classmethod
    def of(cls, creature, floor=0.0):
        """The rig of a creature_kit.Creature: its bones as the kit builds them (the tails the armature gets), before or
        after build. floor: the height it stands on. The skin is bound apart: rig.bind(*cc.skin_of(built['mesh']))."""
        tails = creature._tails()
        rig = cls({n: {'head': tuple(b['head']), 'tail': tuple(tails[n]), 'parent': b['parent']}
                   for n, b in creature.bones.items()}, floor)
        rig.hero_px = getattr(creature, 'hero_px', None)
        return rig

    @classmethod
    def read(cls, arm, floor=0.0):
        """The rig of any Blender armature object, its bones read at rest in world space (studs). Blender only."""
        m = arm.matrix_world
        return cls({b.name: {'head': tuple(m @ b.head_local), 'tail': tuple(m @ b.tail_local), 'parent': b.parent.name if b.parent else None}
                    for b in arm.data.bones}, floor)

    def _up(self, bone):
        out = []
        while bone is not None:
            out.append(bone)
            bone = self.parent[bone]
        return out

    def leg(self, name, bones, sole=None, bend=None, first=0, stretch=0.25, mirror=False):
        """A limb that plants: at every sample the solver sets its bones so that its sole stays on its target. bones: from
        the hip to the end, each the child of the one before. What the solver does goes by how many there are after `first`:
          1  the bone aims at its sole and slides along itself for what an aim cannot cover (a stub leg): it stretches
             `stretch` of its length and draws up into the body 0.6 of it
          2  an upper and a lower bone bend at the joint between them and the lower one's end is the sole (a spider's femur
             to the knee, then one tibia for everything below the knee, its tail at the tip that stands on the floor)
          3  as 2, with a foot that keeps its attitude to the floor (thigh, shin, foot: the foot's joint is the ankle)
          4  as 3, with a hock between the shin and the foot (thigh, shin, hock, foot)
        first=1 leaves the first bone to your own keys (a shoulder blade, an insect's coxa: the short stub at the hip). The
        solver never writes that bone and solves the rest of the leg from wherever it stands, so key it in a shot, or turn
        it in a generator's `extra`, which runs before the legs are solved (gait's docstring swings a coxa with the stride).
        The bones the solver owns take no keys while the leg is planted: move the sole with '@leg', or free the leg
        ('@leg': {'free': True}) and key them.
        sole: the floor contact at rest, xyz in studs (default: measured from the bound mesh; unbound, the floor under the
        last bone's tail, or under a foot bone's middle). bend: the way the middle joint goes when the limb is modelled
        dead straight, such as (0, -1, 0) for a knee that points forward. A planted leg wants a bend at rest: one standing
        over 0.975 of its length leaves a gait no reach (0.985 an idle), and the clips' notes say so. mirror: also the other
        side's limb (the name and every bone need a side: F_L, Leg_FL). Returns the name. An arm is a leg only while its
        hand is planted."""
        bones = tuple(bones)
        for b in bones:
            if b not in self.head:
                raise ValueError(f'leg {name}: no bone {b}')
        for a, b in zip(bones, bones[1:]):
            if self.parent[b] != a:
                raise ValueError(f'leg {name}: {b} is not the child of {a}')
        n = len(bones) - first
        if n not in (1, 2, 3, 4):
            raise ValueError(f'leg {name}: 1 to 4 bones after `first` (aim; bend; bend + foot; bend + hock + foot), got {n}')
        self.legs[name] = {'bones': bones, 'first': first, 'sole': None if sole is None else np.array(sole, float),
                           'bend': None if bend is None else _unit(bend), 'stretch': float(stretch), 'given': sole is not None}
        self._sole(name)
        if mirror:
            m = lambda v: None if v is None else (-v[0], v[1], v[2])
            other, twins = _twin('leg', name, bones)
            self.leg(other, twins, m(sole), m(bend), first, stretch)
        return name

    def chain(self, name, bones, mirror=False):
        """A chain that follows through: a tail, an ear, an antenna, a fin, a wing, an arm that hangs. bones: one name or
        several, from the chain's root to its tip. gait, idle and fly sway its bones after the body: their chains={name:
        {...}} takes, over the defaults, sway (degrees side to side), bounce (degrees up and down), lag (the share of a
        cycle each bone follows the one before it), late (the share of a cycle the chain follows the body), beats (bounces
        a cycle), grow (how much more each bone swings than the one before it) and curl (degrees of pitch held);
        {'sway': 0, 'bounce': 0} holds a chain still for your own keys. fly beats the chains named Wing..., and slither
        sends its wave down one that is listed from the head end. A shot keys a chain's bones by name. mirror: also the
        other side's chain (the name and every bone need a side). Returns the name."""
        bones = (bones,) if isinstance(bones, str) else tuple(bones)
        for b in bones:
            if b not in self.head:
                raise ValueError(f'chain {name}: no bone {b}')
        self.chains[name] = bones
        if mirror:
            self.chain(*_twin('chain', name, bones))
        return name

    def look(self, *bones):
        """The bones that keep the head steady, from the neck to the head: gait, idle and fly turn them back toward level
        by a share of what the body under them turned (gait's steady=0.7; 0.8 in idle and fly), split evenly among them.
        Call it once: a second call replaces the first. A shot leaves them to your keys."""
        for b in bones:
            if b not in self.head:
                raise ValueError(f'look: no bone {b}')
        self.steady = tuple(bones)

    def bind(self, V, W, names, edges=None):
        """The skinned mesh at rest: vertices (n, 3) in studs, weights (n, bones) that sum to 1 a vertex, the weights' bone
        names: rig.bind(*cc.skin_of(mesh)) in Blender. A draft mesh will do while the clips are first made: its floor and
        keep-out faults show before the final build. edges: (m, 2) pairs of vertex numbers, the mesh's own (skin_of's
        vertices carry them, so the call above passes them unseen): the audit's fold follows the skin through them and
        leaves out the pieces that only sit on it; without them it counts a fold from where a joint passes its parent's."""
        if edges is None:
            edges = getattr(V, 'edges', None)
        self.V, self.W, self.names = np.array(V, float), np.asarray(W, float), list(names)
        self.E = None if edges is None else np.asarray(edges, int).reshape(-1, 2)
        missing = [n for n in self.names if n not in self.head]
        if missing:
            raise ValueError(f'the mesh is weighted to bones the rig lacks: {missing[:5]}')
        self._low, self._bands, self._probe, self._parts = {}, {}, None, None
        for K in self.keeps.values():
            K.pop('free', None)
        for name in self.legs:
            self._sole(name)

    def stand(self, pose=None, soles=None, mirror=False):
        """The stance: the pose the creature stands in when it does nothing, where that is not its rest pose (a creature
        modelled with its arms spread like a T, or in a display stance with its legs splayed wide). Give it once, after
        the legs are described and before the clips: every generator and every shot then starts from it. Their turns,
        moves and '@leg' offsets are measured from the stance in place of the rest pose, about the creature's axes as each
        bone's parent stands in the stance, so a key of (0, 0, 0) is the stance itself and an `extra` adds to it. A saved
        clip and clip.poses hold the whole pose from rest. Without a stance every clip comes out as it always did.
            rig.stand({'UpperArm_L': (0, 0, 52), 'LowerArm_L': (0, -20, 0)}, mirror=True)   # arms modelled level, hung
            rig.stand(soles=0.3)                           # every sole 0.3 of the way in toward the floor under its hip
        pose: {bone: (pitch, yaw, roll) or {'turn': ..., 'move': (x, y, z)}} from rest, as a shot's key. A turn given to a
        bone that a planted leg solves is overwritten by the solver: soles= is what moves a leg.
        soles: where the planted soles stand: a share 0..1 that brings every sole that far toward the point on the floor
        under its hip, or {leg: such a share, or (dx, dy, dz) studs from its rest spot}. mirror: each sided entry of pose
        and of soles also sets its other side (cc.mirror). Returns the stance as a Pose from rest; stand() with nothing
        clears it and returns None. A sole its leg cannot reach raises an error.
        What it costs: the creature no longer stands as its reference draws it (the shape was matched at rest, so the
        match is not touched), the mesh bends at those joints in every frame (give the clips' poses to the build:
        Clip.bends), and every clip of the set must be made after the call, or a foot shifts as one clip follows another."""
        if not pose and soles is None:
            self._stance = None
            return None
        spec = _twins(dict(pose or {})) if mirror else dict(pose or {})
        if isinstance(soles, dict):
            soles = dict(soles)
            for leg, v in list(soles.items()):
                if leg not in self.legs:
                    raise ValueError(f'stand: no leg {leg} ({sorted(self.legs)}): describe the legs first')
                if mirror and flip(leg) != leg:
                    soles.setdefault(flip(leg), v if isinstance(v, (int, float)) else (-v[0], v[1], v[2]))
        base = Pose()
        for b, v in spec.items():
            if b not in self.head:
                raise ValueError(f'stand: no bone {b}')
            v = v if isinstance(v, dict) else {'turn': v}
            R, mv = turn(*v.get('turn', (0, 0, 0))), np.array(v.get('move', (0, 0, 0)), float)
            if degrees(R) > 1e-9:
                base.rot[b] = R
            if np.abs(mv).max() > 1e-12:
                base.move[b] = mv
        self._stance = (base, soles)
        return self._stand()

    def _stand(self, soles=None):
        """The stance as a Pose from rest, every leg solved onto its stance sole. soles: a gait's own, for its cycle."""
        base, own = self._stance or (Pose(), None)
        soles = own if soles is None else soles
        pose = base.copy()
        for leg, L in self.legs.items():
            v = soles.get(leg) if isinstance(soles, dict) else soles
            if v is None:
                off = np.zeros(3)
            elif isinstance(v, (int, float)):  # that share of the way to the floor under the hip, as the stance puts the hip
                _, hip = self.frame(pose, L['bones'][L['first']])
                off = np.array(((hip[0] - L['sole'][0]) * v, (hip[1] - L['sole'][1]) * v, 0.0))
            else:
                off = np.array(v, float)
            miss = self.plant(pose, leg, L['sole'] + off)
            if miss > 1e-4 and pose.near.get(leg):
                raise ValueError(f'stance: {leg} is folded {miss:.4f} studs past its least reach, its sole too near its hip: '
                                 "raise the body (the body bone's 'move') or bring that sole less far in")
            if miss > 1e-4:
                raise ValueError(f'stance: {leg} stops {miss:.4f} studs short of its sole: lower the body (the body bone\'s '
                                 "'move') or bring that sole nearer its hip")
        if self.V is not None:
            self.guard(pose)
        return pose

    def _standing(self, soles=None):
        """The rig a generator works on: this one, or, with a stance (or a gait's own soles), the same skeleton rested in
        that pose, so that all a generator does is measured from the stance. _back returns its poses to this rig."""
        if self._stance is None and soles is None:
            return self
        pose = self._stand(soles)
        W, P = self.world(pose)
        made = Rig({b: {'head': P[b], 'tail': P[b] + W[b] @ (self.tail[b] - self.head[b]), 'parent': self.parent[b]}
                    for b in self.order}, self.floor)
        skin = {b: (W[b], P[b] - W[b] @ self.head[b]) for b in self.order}
        for name, L in self.legs.items():
            R, t = skin[L['bones'][-1]]
            made.legs[name] = {'bones': L['bones'], 'first': L['first'], 'stretch': L['stretch'], 'bend': L['bend'], 'given': True,
                               'sole': R @ L['sole'] + t, 'toe': R @ L['toe'] + t, 'heel': R @ L['heel'] + t}
        made.chains, made.steady, made.hero_px = dict(self.chains), self.steady, self.hero_px
        if self.V is not None:
            made.V, made.W, made.names, made.E, made._parts = self._lbs(skin), self.W, self.names, self.E, self._parts
            made._low = {name: self._contact(name) for name in self.legs}
        made._base = (self, skin, pose, W)
        return made

    def _back(self, work, poses):
        """The poses a stance's rig made, as this rig's own: each bone's turn from rest D = Ws' D' Ws S and its move
        T = Ts + Ws' T', where D', T' are measured from the stance, S, Ts are the stance's own and Ws is the turn of the
        bone's parent in the stance."""
        if work is self:
            return poses
        _, _, stance, Ws = work._base
        out = []
        for q in poses:
            p = Pose()
            for b in self.order:
                par = self.parent[b]
                D, S = q.rot.get(b), stance.rot.get(b)
                if D is not None:
                    if par is not None:
                        D = Ws[par].T @ D @ Ws[par]
                    p.rot[b] = D @ S if S is not None else D
                elif S is not None:
                    p.rot[b] = S.copy()
                T, Ts = q.move.get(b), stance.move.get(b)
                if T is not None:
                    if par is not None:
                        T = Ws[par].T @ T
                    p.move[b] = T + Ts if Ts is not None else T
                elif Ts is not None:
                    p.move[b] = Ts.copy()
            p.targets, p.miss, p.taut, p.near = dict(q.targets), dict(q.miss), dict(q.taut), dict(q.near)
            out.append(p)
        return out

    def keep_out(self, name, bone, sphere=None, box=None, points=None, normals=None, tol=0.02):
        """A rigid piece that rides on `bone` and that the skin must stay out of: a helmet, a collar, a shell, a saddle,
        armour. Give its volume in studs, in world space at rest, as one of
            sphere=(centre, radius)
            box=(lo, hi)           two opposite corners; its sides lie along the axes at rest
            points=(n, 3) array    a mesh's vertices: the volume is their convex hull (cc.hull_of(object) gives points and
                                   normals in Blender: rig.keep_out('Helmet', 'Chest', **cc.hull_of(dome)))
        Clip.audit then measures at every sample how deep the skin enters it ('keep': the deepest entry in studs, its
        frame, the bone whose skin entered, and the piece) and calls an entry past `tol` studs an error, as it does for
        the floor. Skin that is inside the volume at rest belongs there (the head in its helmet, the neck through its
        collar) and is not followed. Raise tol for an opaque piece the skin rests against, which hides a shallow entry (a
        collar on the shoulders took 0.06).
        The hull is taken from the six axis directions, 642 more spread evenly, and `normals` ((m, 3): the faces' own)
        when given: with a convex mesh's normals it is exact; without them a round form is within half a percent of its
        size, and a flat face that lies along no axis stands up to a tenth of its half width proud. With the normals,
        a side of the hull that no face looks along is an opening (a dome's cut, a collar's hole): skin that comes in
        through it has touched nothing and is not counted. Without them the hull is closed all round, and so are a
        sphere and a box.
        With no mesh bound the audit measures the bones' own lines in place of the skin, and says so: a hand's bone in a
        helmet is found there, a finger's skin is not. Returns the name."""
        if bone not in self.head:
            raise ValueError(f'keep_out {name}: no bone {bone}')
        given = [k for k, v in (('sphere', sphere), ('box', box), ('points', points)) if v is not None]
        if len(given) != 1:
            raise ValueError(f'keep_out {name}: give one of sphere=(centre, radius), box=(lo, hi), points=(n, 3) array')
        K = {'bone': bone, 'tol': float(tol), 'kind': given[0]}
        if sphere is not None:
            K['centre'], K['radius'] = np.array(sphere[0], float), float(sphere[1])
            K['reach'] = K['radius']
        elif box is not None:
            a, b = np.array(box[0], float), np.array(box[1], float)
            K['lo'], K['hi'] = np.minimum(a, b), np.maximum(a, b)
            K['centre'], K['reach'] = (K['lo'] + K['hi']) / 2, float(np.linalg.norm(K['hi'] - K['lo'])) / 2
        else:
            P = np.asarray(points, float).reshape(-1, 3)
            if len(P) < 4:
                raise ValueError(f'keep_out {name}: points needs 4 or more, got {len(P)}')
            D, N = [_DIRS, np.eye(3), -np.eye(3)], None
            if normals is not None:
                N = np.asarray(normals, float).reshape(-1, 3)
                N = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
                D.append(N)
            K['dirs'] = np.unique(np.round(np.concatenate(D), 6), axis=0)
            K['far'] = (P @ K['dirs'].T).max(0)  # how far the hull reaches along each direction
            # the sides a face of the piece looks along (within 12 degrees); the others only close an opening
            K['wall'] = None if N is None else (K['dirs'] @ N.T).max(1) > math.cos(math.radians(12.0))
            K['points'] = P
            K['centre'] = (P.min(0) + P.max(0)) / 2
            K['reach'] = float(np.linalg.norm(P - K['centre'], axis=1).max())
        self.keeps[name] = K
        return name

    def _points(self):
        """What the audit measures in a pose: the bound skin, or with none the bones' own lines (five points from each
        bone's joint to its end, the root left out). (points, weights, their bone names, 'skin' or 'bones')."""
        if self.V is not None:
            return self.V, self.W, self.names, 'skin'
        if self._probe is None:
            names = [b for b in self.order if self.parent[b] is not None] or list(self.order)
            P = np.concatenate([self.head[b] + np.outer(np.linspace(0.0, 1.0, 5), self.tail[b] - self.head[b]) for b in names])
            self._probe = (P, np.repeat(np.eye(len(names)), 5, axis=0), names)
        return (*self._probe, 'bones')

    def _joined(self):
        """Which connected part of the mesh each vertex belongs to (its lowest vertex number), from the edges."""
        if self._parts is None:
            part = np.arange(len(self.V))
            a, b = self.E[:, 0], self.E[:, 1]
            while True:
                low = np.minimum(part[a], part[b])
                was = part.copy()
                np.minimum.at(part, a, low)
                np.minimum.at(part, b, low)
                part = part[part]
                if (part == was).all():
                    break
            self._parts = part
        return self._parts

    def _band(self, bone):
        """How the skin changes over from a bone's parent to the bone, along the line between their joints: (studs from
        the parent's joint, the share of the weight on the bone and all it carries), sorted, for the audit's fold. Taken a
        ring at a time from the connected parts of the mesh that change over there (a piece that only sits on the skin,
        an eye or a horn, slides over it and folds nothing), no further from the line than that changing skin reaches.
        With no edges bound, or no skin that changes over, the whole bone: a fold is then counted from where the joint
        passes its parent's."""
        if bone not in self._bands:
            par = self.parent[bone]
            off = self.head[bone] - self.head[par]
            reach = _norm(off)
            s, w = np.array((0.0, reach)), np.array((0.0, 1.0))
            if self.V is not None and self.E is not None and par in self.names and reach > 1e-9:
                cols = [j for j, n in enumerate(self.names) if bone in self._up(n)]
                own = self.W[:, cols].sum(1)
                a, b = self.E[:, 0], self.E[:, 1]
                mixed = np.unique(np.concatenate([e[np.abs(own[a] - own[b]) > 0.02] for e in (a, b)]))
                if len(mixed):  # the ends of the edges along which the skin changes over
                    part = self._joined()
                    rel = self.V - self.head[par]
                    at = rel @ (off / reach)
                    out = np.linalg.norm(rel - np.outer(at, off / reach), axis=1)  # how far each vertex stands off the line
                    keep = np.isin(part, np.unique(part[mixed])) & (out <= 1.25 * out[mixed].max())
                    at, own = at[keep], own[keep]
                    k = np.minimum((24 * (at - at.min()) / max(1e-9, np.ptp(at))).astype(int), 23)
                    rings = [(at[k == i].mean(), own[k == i].mean()) for i in range(24) if (k == i).sum() >= 2]
                    if len(rings) >= 2:
                        s, w = (np.array(v) for v in zip(*rings))
            self._bands[bone] = (s, w)
        return self._bands[bone]

    def _contact(self, name):
        """The vertices a limb touches the floor with: those its last bone carries (a tip leg: its lower bone)."""
        if self.V is None:
            return None
        if name not in self._low:
            L = self.legs[name]
            n = len(L['bones']) - L['first']
            cols = [self.names.index(b) for b in L['bones'][-1:] if b in self.names]
            idx = np.nonzero(self.W[:, cols].sum(1) >= 0.5)[0] if cols else np.zeros(0, int)
            if n == 2 and len(idx):  # a tip leg: only the low end of the lower bone meets the floor
                z = self.V[idx, 2]
                idx = idx[z <= z.min() + 0.35 * (z.max() - z.min())]
            self._low[name] = idx
        return self._low[name]

    def _sole(self, name):
        L = self.legs[name]
        idx = self._contact(name)
        last = L['bones'][-1]
        if idx is not None and len(idx):
            P = self.V[idx]
            low = P[P[:, 2] <= P[:, 2].min() + 0.25 * max(1e-6, P[:, 2].max() - P[:, 2].min())]
            sole = np.array((low[:, 0].mean(), low[:, 1].mean(), P[:, 2].min()))
            front, back = float(low[:, 1].min()), float(low[:, 1].max())
        else:
            t = self.tail[last] if len(L['bones']) - L['first'] <= 2 else (self.tail[last] + self.head[last]) / 2.0
            sole = np.array((t[0], t[1], self.floor))  # no mesh bound: the rest pose is taken to stand on the floor
            front, back = sorted((float(self.head[last][1]), float(self.tail[last][1])))
        if not L['given']:
            L['sole'] = sole
        L.pop('geo', None)
        # where a foot turns as it lands and as it leaves: the back and the front of what touches the floor (it faces -Y)
        at = L['sole']
        L['toe'] = np.array((at[0], min(front, at[1]), at[2]))
        L['heel'] = np.array((at[0], max(back, at[1]), at[2]))

    def length(self, name):
        """A limb's reach from its first solved joint to its sole, along the bones."""
        L = self.legs[name]
        b = L['bones'][L['first']:]
        pts = [self.head[x] for x in b] + [L['sole']]
        return float(sum(np.linalg.norm(q - p) for p, q in zip(pts, pts[1:])))

    def height(self, own=False):
        """The creature's height above the floor in studs: the bound mesh's top, else its highest bone. own=True: its own
        height, from its lowest point, where the bound mesh hangs clear of the floor by over a tenth of it (a flyer built
        in the air). A creature that stands on the floor measures the same either way, and so does a bare skeleton, whose
        bones do not say where the skin ends."""
        if self.V is None:
            return float(max(max(self.head[b][2], self.tail[b][2]) for b in self.order) - self.floor)
        top, low = float(self.V[:, 2].max()), float(self.V[:, 2].min())
        return top - low if own and low - self.floor > 0.1 * (top - low) else top - self.floor

    def body(self):
        """The one bone under the root that carries every limb."""
        girdles = [self.parent[L['bones'][0]] for L in self.legs.values()]
        girdles = [g for g in girdles if g is not None]
        if not girdles:
            roots = [n for n in self.order if self.parent[n] is None]
            kids = [n for n in self.order if self.parent[n] in roots]
            return kids[0] if kids else roots[0]
        common = None
        for g in girdles:
            up = self._up(g)
            common = up if common is None else [b for b in common if b in up]
        if not common:
            raise ValueError('the limbs hang from different roots: give the rig one root')
        b = common[0]
        if self.parent[b] is None:  # the root must stay still: use its one child that carries the limbs
            kids = {self._up(g)[-2] for g in girdles if len(self._up(g)) > 1}
            if len(kids) != 1:
                raise ValueError(f'limbs hang from the root {b} by {sorted(kids) or "no bone"}: give the trunk one bone under '
                                 'the root that carries every limb (Root > Body > the rest)')
            b = kids.pop()
        return b

    def rows(self):
        """The limbs in rows from the back to the front: [{'L': leg, 'R': leg, 'C': leg, 'girdle': bone, 'y': hip y}]."""
        rows = []
        for name, L in self.legs.items():
            hip = self.head[L['bones'][0]]
            side = 'L' if hip[0] > 0.02 else 'R' if hip[0] < -0.02 else 'C'
            row = next((r for r in rows if abs(r['y'] - hip[1]) < 0.15 and side not in r and r['girdle'] == self.parent[L['bones'][0]]), None)
            if row is None:
                row = {'y': float(hip[1]), 'girdle': self.parent[L['bones'][0]]}
                rows.append(row)
            row[side] = name
        return sorted(rows, key=lambda r: -r['y'])

    # --------------------------------------------------------------------------------------------------------------- solve
    def world(self, pose):
        """A pose in the world: two dicts by bone name, (W, P). W[bone] is the 3x3 turn the bone has made in the world from
        how it rests; P[bone] is where its joint (its head) stands, xyz in studs. Its end stands at
        P[bone] + W[bone] @ (rig.tail[bone] - rig.head[bone])."""
        W, P = {}, {}
        for b in self.order:
            p = self.parent[b]
            D = pose.rot.get(b)
            T = pose.move.get(b)
            if p is None:
                W[b] = I3 if D is None else D
                P[b] = self.head[b] if T is None else self.head[b] + T
            else:
                off = self.head[b] - self.head[p]
                P[b] = P[p] + W[p] @ (off if T is None else off + T)
                W[b] = W[p] if D is None else W[p] @ D
        return W, P

    def frame(self, pose, bone):
        """One bone's posed world turn and head position (None: the world)."""
        if bone is None:
            return I3, np.zeros(3)
        W, P = I3, None
        for b in reversed(self._up(bone)):
            p = self.parent[b]
            T = pose.move.get(b)
            if p is None:
                P = self.head[b] if T is None else self.head[b] + T
            else:
                off = self.head[b] - self.head[p]
                P = P + W @ (off if T is None else off + T)
            D = pose.rot.get(b)
            if D is not None:
                W = W @ D
        return W, P

    def skin(self, pose):
        """{bone: (R, t)}: rest positions to posed ones, x -> R x + t (creature_kit's pose form; a clip's world deltas)."""
        W, P = self.world(pose)
        return {b: (W[b], P[b] - W[b] @ self.head[b]) for b in self.order}

    def posed(self, pose, idx=None):
        """The bound mesh in a pose (linear blend skinning); idx picks vertices."""
        return self._lbs(self.skin(pose), idx)

    def plant(self, pose, leg, target, pitch=0.0, yaw=0.0, hock=0.0, carry=0.0):
        """Solve a limb so its sole sits on `target` (world), its foot at `pitch` and `yaw` from its rest attitude and its hock
        at `hock`. carry (0..1): how far the foot gives up that attitude and hangs from the leg as modelled, for a lifted
        foot. Writes the limb's turns into the pose and returns how far the sole stops short (0 when it reaches)."""
        L = self.legs[leg]
        bones = L['bones'][L['first']:]
        target = np.asarray(target, float)
        if carry > 1e-6 and len(bones) > 2:
            self.plant(pose, leg, target, pitch, yaw, hock)
            for _ in range(2):  # the foot's attitude moves the ankle, which moves the leg it hangs from: settle the pair
                Wl, _ = self.frame(pose, bones[1])
                self._plant(pose, leg, bones, target, [slerp(R, Wl, carry) for R in self._flat(bones, pitch, yaw, hock)])
            pose.targets[leg] = (target, pitch, yaw, hock, carry)
            return pose.miss[leg]
        pose.targets[leg] = (target, pitch, yaw, hock, carry)
        return self._plant(pose, leg, bones, target, self._flat(bones, pitch, yaw, hock))

    @staticmethod
    def _flat(bones, pitch, yaw, hock):
        rigid = bones[2:]
        return [turn(pitch=(hock if (len(rigid) == 2 and i == 0) else pitch), yaw=yaw) for i in range(len(rigid))]

    def _plant(self, pose, leg, bones, target, Wr):
        L = self.legs[leg]
        for b in bones:
            pose.rot.pop(b, None)
            pose.move.pop(b, None)
        Wp, Pp = self.frame(pose, self.parent[bones[0]])
        par = self.parent[bones[0]]
        hip = Pp + Wp @ (self.head[bones[0]] - self.head[par]) if par is not None else self.head[bones[0]].copy()
        n = len(bones)
        sole = L['sole']
        if n == 1:  # aim, then slide along the limb for what an aim cannot cover
            b = bones[0]
            r0 = sole - self.head[b]
            want = target - hip
            d, l = _norm(want), _norm(r0)
            pose.rot[b] = arc(r0, Wp.T @ want)
            slide = max(-TUCK * l, min(L['stretch'] * l, d - l))  # it draws up into the body further than it stretches
            if abs(slide) > 1e-9:
                pose.move[b] = Wp.T @ (_unit(want) * slide)
            miss = abs(d - l - slide)
            pose.miss[leg], pose.near[leg] = miss, d < l
            return miss
        up, lo = bones[0], bones[1]
        rigid = bones[2:]
        # walk back from the sole to where the lower bone must end
        end = target.copy()
        if rigid:
            end = end - Wr[-1] @ (sole - self.head[rigid[-1]])
            if len(rigid) == 2:
                end = end - Wr[0] @ (self.head[rigid[1]] - self.head[rigid[0]])
        if 'geo' not in L:  # the limb at rest, worked out once
            h0, k0 = self.head[up], self.head[lo]
            a0 = self.head[rigid[0]] if rigid else sole
            u0, v0 = k0 - h0, a0 - k0
            l1, l2 = _norm(u0), _norm(v0)
            n0 = _unit(a0 - h0)
            p0 = u0 - (u0 @ n0) * n0  # the middle joint's offset from the hip-to-end line at rest: the way it bends
            if _norm(p0) < 0.02 * l1:
                if L['bend'] is None:
                    raise ValueError(f'leg {leg} is straight at rest: build it a little bent, or pass bend=(x, y, z) for the '
                                     'way its middle joint goes')
                p0 = L['bend'] - (L['bend'] @ n0) * n0
            p0 = _unit(p0)
            N0 = _unit(_cross(p0, n0))
            L['geo'] = (l1, l2, n0, p0, _basis(u0, N0).T, _basis(v0, N0).T)
            L['rest'] = _norm(a0 - h0) / (l1 + l2)  # how straight it stands at rest: a clip is judged against that
        l1, l2, n0, p0, upper, lower = L['geo']
        want = end - hip
        d = _norm(want)
        reach = min(max(d, abs(l1 - l2) * 1.02 + 1e-4), (l1 + l2) * 0.998)
        miss = abs(d - reach)
        pose.near[leg] = d < reach
        nd = _unit(want) if d > 1e-9 else Wp @ n0
        m = Wp @ (arc(n0, Wp.T @ nd) @ p0)
        m = _unit(m - (m @ nd) * nd)
        ca = max(-1.0, min(1.0, (l1 * l1 + reach * reach - l2 * l2) / (2.0 * l1 * reach)))
        knee = hip + l1 * (ca * nd + math.sqrt(max(0.0, 1.0 - ca * ca)) * m)
        tip = hip + nd * reach
        N = _unit(_cross(m, nd))
        Wu = _basis(knee - hip, N) @ upper
        Wl = _basis(tip - knee, N) @ lower
        pose.rot[up] = Wp.T @ Wu
        pose.rot[lo] = Wu.T @ Wl
        last = Wl
        for b, R in zip(rigid, Wr):
            pose.rot[b] = last.T @ R
            last = R
        pose.miss[leg] = miss
        pose.taut[leg] = d / (l1 + l2)  # 1 = dead straight: the joint snaps as a limb nears it
        return miss

    def guard(self, pose, tol=0.01, rounds=3):
        """Lift every planted limb whose skin dips under the floor, and solve it again. Returns the deepest dip found."""
        worst = 0.0
        if self.V is None:
            return worst
        for _ in range(rounds):
            skin = self.skin(pose)
            again = False
            for leg, (target, pitch, yaw, hock, carry) in list(pose.targets.items()):
                idx = self._contact(leg)
                if idx is None or not len(idx):
                    continue
                dip = self.floor - float(self._lbs(skin, idx)[:, 2].min())
                worst = max(worst, dip)
                if dip > tol:
                    self.plant(pose, leg, target + np.array((0.0, 0.0, dip - 0.5 * tol)), pitch, yaw, hock, carry)
                    again = True
            if not again:
                break
        return worst

    def _lbs(self, skin, idx=None):
        if self._base is not None:  # a stance's rig: the skin as bound at rest, through the stance and then this pose
            true, stance = self._base[0], self._base[1]
            return true._lbs({b: (R @ stance[b][0], R @ stance[b][1] + t) for b, (R, t) in skin.items()}, idx)
        return _blend(skin, self.V if idx is None else self.V[idx], self.W if idx is None else self.W[idx], self.names)

    def sole(self, pose, leg):
        """Where a limb's sole is in a pose."""
        L = self.legs[leg]
        last = L['bones'][-1]
        W, P = self.frame(pose, last)
        return P + W @ (L['sole'] - self.head[last])


# ------------------------------------------------------------------------------------------------------------------- clips
class Clip:
    """One clip, as the generators return it. What it offers:
    name        the clip's name
    poses       the samples: Pose objects `step` frames apart at 60 fps, each from rest; a loop's last equals its first
    step, loop  frames between samples; whether it loops
    frames, seconds     its length
    markers     {name: frame, or the frames of a marker that repeats}
    notes       what the generator changed to keep the clip sound, and what to pass first to have it otherwise: read them
    speed       studs a second the loop was made for, saved as GroundSpeed (None: a clip in place); play the loop at the
                character's real speed over this
    priority    Roblox's AnimationPriority name the clip is saved with: Idle, Movement or Action
    stance      a gait's footfalls: {leg: [when it lands, the share of the cycle it stays planted]}, shares of a cycle
    air         the creature is off the floor for the whole clip
    drag        the legs whose soles are meant to slide (a shot's drag=); ignore: Studio audit rules the file asks to skip
    rig         the Rig it was made on
    audit()     the clip in numbers and findings; bends(n): poses for the kit's build; save(path): the file for Studio;
    moving()    the bones it turns or moves; action(armature): its Blender action (cc.use)"""

    def __init__(self, rig, name, poses, step=1, loop=False, markers=None, notes=None, speed=None, stance=None, priority=None,
                 air=False, drag=(), ignore=()):
        """markers: {name: frame, or the frames of a marker that repeats (Footstep)}. priority: Roblox's AnimationPriority
        name (default Idle for a loop, Action for a one-shot; a gait is Movement). air: the creature is off the ground for
        the whole clip (flight, a hover), so nothing is measured against the floor. drag: legs whose soles slide on
        purpose. ignore: the names of Studio audit rules to skip, saved in the file as Ignore ('slide' is added for a drag)."""
        self.air = bool(air)
        self.rig, self.name, self.poses, self.step, self.loop = rig, name, poses, int(step), bool(loop)
        self.markers, self.notes, self.speed, self.stance = dict(markers or {}), list(notes or []), speed, stance or {}
        self.priority = priority or ('Idle' if loop else 'Action')
        self.drag = tuple(drag)
        self.ignore = sorted(set(ignore) | ({'slide'} if self.drag else set()))
        self._action = None  # the mark of the Blender action cc.use made from this clip

    @property
    def frames(self):
        """The clip's length in frames at 60 a second (its last pose is frame `frames`)."""
        return (len(self.poses) - 1) * self.step

    @property
    def seconds(self):
        """The clip's length in seconds."""
        return self.frames / FPS

    def moving(self):
        """The bones the clip turns or moves."""
        out = []
        for b in self.rig.order:
            if any((b in p.rot and degrees(p.rot[b]) > 1e-4) or (b in p.move and np.abs(p.move[b]).max() > 1e-6) for p in self.poses):
                out.append(b)
        return out

    def bends(self, count=8):
        """`count` of the clip's poses, spread evenly through it, in the form creature_kit takes ({bone: (R, t)}, rest to
        posed): give them to the final build so the mesh is refined for the motion it will play, beside the kit's own:
        c.build(poses=c.bends() + walk.bends(4) + idle.bends(4)). Make the clips again when a key changes, so the poses
        the mesh was built for stay the clips' own."""
        n = len(self.poses) - (1 if self.loop else 0)
        picks = sorted({int(round(i * (n - 1) / max(1, count - 1))) for i in range(min(count, n))})
        return [self.rig.skin(self.poses[i]) for i in picks]

    def audit(self, tol=0.02, turn=43.0, reach=0.01, contact=CONTACT, slide=0.05, still=0.01):
        """The clip in numbers: {'ok', 'errors', 'warnings', 'notes', 'priority', and a measure each}.
        floor   the deepest dip under the floor, its frame and the bone there: an error past `tol` studs. Measured on the
                bound skin; with none, on the bones' own lines ('of': 'bones'), which finds a joint or a bone's end under
                the floor and no more. None in the air.
        reach   a planted sole short of its target: an error past `reach` studs.
        slide   the furthest a sole travels along the floor while it stays within `contact` studs of it (0.15, the height
                Studio's audit plants a foot at) for 3 frames or more, from where that run begins: a warning past `slide`
                studs (0.05), an error past three times that, which are Studio's limits. None in the air and in a clip
                made for a speed, whose planted feet travel back by design. A leg the clip declares dragged (a shot's
                drag=) is measured and listed under 'meant', and not reported.
        keep    the deepest the skin enters a keep-out volume (Rig.keep_out), its frame, the bone whose skin entered and
                the piece: an error past the piece's own tol. 'pieces' gives the deepest entry into each.
        fold    the furthest the skin along one bone passes through itself where a move pushes that bone toward its parent,
                in studs (0 while its order holds), its frame and bone: an error past `tol`. Taken from how the bound skin
                changes over from the parent to the bone; with none bound, from where the joint passes its parent's.
        taut    a limb pulled past 0.99 of its length and straighter than it stands at rest: a warning.
        turn    the fastest joint in degrees a 1/60 s frame: an error past `turn`, as blender_anim and AnimationInspector.
        travel  how far the skin moves: the longest any one point of it ranges through the clip (the diagonal of the box
                its path fills) in studs, as a share of the creature's height, with the bone there, and in pixels at its
                closest view when the kit gave hero_px: a warning under `still` (0.01) of the height, where a clip reads
                as a frozen pose.
        seam    a loop's last pose against its first, and the speed across it."""
        rig, errors, warnings = self.rig, [], []
        out = {'name': self.name, 'frames': self.frames, 'seconds': round(self.seconds, 3), 'loop': self.loop, 'bones': len(self.moving())}
        V, Wt, names, what = rig._points()
        skin = what == 'skin'
        heavy = lambda j: names[int(Wt[j].argmax())]
        under = np.zeros(len(V)) if skin else np.maximum(0.0, rig.floor - V[:, 2])  # a bone's end that rests under the floor
        for K in rig.keeps.values():
            if K.get('free', (None, None))[1] != what:
                K['free'] = (np.nonzero(_inside(K, V) <= 0.0)[0], what)
        deep, at, where = 0.0, 0, None
        entry = {name: (0.0, 0, None) for name in rig.keeps}
        low = high = None
        for i, p in enumerate(self.poses):
            placed = rig.skin(p)
            X = _blend(placed, V, Wt, names)
            if not self.air:
                d = rig.floor - X[:, 2] - under
                j = int(d.argmax())
                if d[j] > deep:
                    deep, at, where = float(d[j]), i * self.step, heavy(j)
            for name, K in rig.keeps.items():
                free = K['free'][0]
                if len(free):
                    R, t = placed[K['bone']]
                    d = _inside(K, (X[free] - t) @ R, entry=True)  # the skin in the frame the piece rests in
                    j = int(d.argmax())
                    if d[j] > entry[name][0]:
                        entry[name] = (float(d[j]), i * self.step, heavy(free[j]))
            low, high = (X, X) if low is None else (np.minimum(low, X), np.maximum(high, X))
        if self.air:
            out['floor'] = None
        else:
            out['floor'] = {'depth': round(deep, 4), 'frame': at, 'bone': where}
            if skin and deep > tol:
                errors.append(f'the skin sinks {deep:.3f} studs under the floor at frame {at} (around {where}): plant that limb, '
                              'lift the body, or shot(settle=True)')
            elif deep > tol:
                errors.append(f"{where}'s own line sinks {deep:.3f} studs under the floor at frame {at} (a joint or a bone's "
                              'end; no skin is bound): lift the body there or raise that limb')
        if not skin:
            if out['floor'] is not None:
                out['floor']['of'] = 'bones'
            if not self.air or rig.keeps:
                warnings.append("no mesh bound: the floor and the keep-out volumes are measured on the bones' own lines only (a "
                                'joint or a bone\'s end under the floor, a bone in a piece). Bind the mesh for the skin, a draft '
                                'will do: rig.bind(*skin_of(mesh))')
        if rig.keeps:
            worst = max(entry, key=lambda n: entry[n][0])
            out['keep'] = {'depth': round(entry[worst][0], 4), 'frame': entry[worst][1], 'bone': entry[worst][2],
                           'piece': worst if entry[worst][2] else None, 'pieces': {n: round(v[0], 4) for n, v in entry.items()}}
            if not skin:
                out['keep']['of'] = 'bones'
            for name, (d, f, b) in entry.items():
                if d > rig.keeps[name]['tol']:
                    errors.append(f"{'the skin' if skin else 'a bone'} around {b} enters {name} {d:.3f} studs at frame {f} (the "
                                  f"piece rides on {rig.keeps[name]['bone']}; limit {rig.keeps[name]['tol']:g}): take that limb "
                                  'round the piece or key it further out. Skin that rests against the piece slides a little '
                                  "into it: where that is hidden, raise the piece's tol")
        miss = max(((v, i * self.step, k, p.near.get(k, False)) for i, p in enumerate(self.poses) for k, v in p.miss.items()),
                   default=(0.0, 0, None, False))
        out['reach'] = {'short': round(miss[0], 4), 'frame': miss[1], 'leg': miss[2], 'folded': miss[3]}
        if miss[0] > reach and miss[3]:
            errors.append(f'{miss[2]} is folded {miss[0]:.3f} studs past its least reach at frame {miss[1]}: its hip is too near '
                          f"its sole. Raise the body there, or free the limb ('@{miss[2]}': {{'free': True}}) and key its bones")
        elif miss[0] > reach:
            errors.append(f'{miss[2]} stops {miss[0]:.3f} studs short of its target at frame {miss[1]}: lower the body, shorten '
                          'the step or bring the target nearer')
        taut = max(((v, i * self.step, k) for i, p in enumerate(self.poses) for k, v in p.taut.items()), default=(0.0, 0, None))
        out['taut'] = {'share': round(taut[0], 3), 'frame': taut[1], 'leg': taut[2]}
        # a limb that stands nearly straight at rest (a column leg) is not pulled straight by holding that pose
        pulled = max(((v, i * self.step, k) for i, p in enumerate(self.poses) for k, v in p.taut.items()
                      if v > max(0.99, rig.legs[k].get('rest', 0.0) + 0.002)), default=None)
        if pulled and miss[0] <= reach:
            warnings.append(f'{pulled[2]} is pulled straight at frame {pulled[1]} ({pulled[0]:.3f} of its length): its middle joint '
                            'snaps there; lower the body a little')
        if rig.legs and not self.air and not self.speed:
            every = shown = (0.0, 0, None)
            least = max(1, math.ceil(3 / self.step))  # a run counts from 3 frames, as Studio's does
            for leg in rig.legs:
                at = np.array([rig.sole(p, leg) for p in self.poses])
                down = at[:, 2] - rig.floor <= contact
                i = 0
                while i < len(at):
                    j = i
                    while down[i] and j + 1 < len(at) and down[j + 1]:
                        j += 1
                    if down[i] and j - i >= least:
                        far = float(np.hypot(at[i:j + 1, 0] - at[i, 0], at[i:j + 1, 1] - at[i, 1]).max())
                        every = max(every, (far, i * self.step, leg), key=lambda v: v[0])
                        if leg not in self.drag:
                            shown = max(shown, (far, i * self.step, leg), key=lambda v: v[0])
                    i = j + 1
            out['slide'] = {'studs': round(every[0], 4), 'frame': every[1], 'leg': every[2]}
            if self.drag:
                out['slide']['meant'] = sorted(self.drag)
            if shown[0] > slide:
                (errors if shown[0] > 3 * slide else warnings).append(
                    f"{shown[2]}'s sole slides {shown[0]:.2f} studs along the floor from frame {shown[1]}, within {contact:g} "
                    'studs of it all the way: lift it past that height while it travels (a shot does, for a sole keyed from one '
                    'place on the floor to another), or declare a drag that is meant (shot(drag=...))')
        else:
            out['slide'] = None
        stubs = {L['bones'][-1] for L in rig.legs.values() if len(L['bones']) - L['first'] == 1}  # these slide by design
        fold = (0.0, 0, None, 0.0)
        for i, p in enumerate(self.poses):
            for b, T in p.move.items():
                par = rig.parent[b]
                if par is None or b in stubs or (par not in names if skin else rig.parent[par] is None):
                    continue  # no skin lies between a bone and a parent that carries none
                off = rig.head[b] - rig.head[par]
                along = -float(T @ off) / max(_norm(off), 1e-9)  # studs toward the parent's joint
                if along > 1e-9:
                    s, w = rig._band(b)
                    over = float(np.triu(along * (w[None, :] - w[:, None]) - (s[None, :] - s[:, None]), 1).max())
                    if over > fold[0]:
                        fold = (over, i * self.step, b, along)
        out['fold'] = {'studs': round(fold[0], 4), 'frame': fold[1], 'bone': fold[2]}
        if fold[0] > tol:
            par = rig.parent[fold[2]]
            errors.append(f'the skin between {par} and {fold[2]} passes through itself by {fold[0]:.3f} studs at frame {fold[1]}: '
                          f'{fold[2]} is moved {fold[3]:.2f} studs toward {par}, '
                          + ('further than the skin there changes over. Move it less (cc.squash keeps inside this), or widen the '
                             "change-over (a chain piece's blend=, a body's skin=)" if skin and rig.E is not None else
                             "past that bone's own joint. Move it less"))
        fast = (0.0, None, 0)
        for i in range(1, len(self.poses)):
            a, b = self.poses[i - 1], self.poses[i]
            for bone in set(a.rot) | set(b.rot):
                d = degrees(a.rot.get(bone, I3).T @ b.rot.get(bone, I3)) / self.step
                if d > fast[0]:
                    fast = (d, bone, i * self.step)
        out['turn'] = {'degrees': round(fast[0], 1), 'bone': fast[1], 'frame': fast[2]}
        if fast[0] > turn:
            errors.append(f'{fast[1]} turns {fast[0]:.1f} degrees in a frame at {fast[2]} (limit {turn:g}): spread the motion over '
                          'more frames or pull the pose back')
        if self.loop:
            a, b = self.poses[0], self.poses[-1]
            gap = max([degrees(a.rot.get(k, I3).T @ b.rot.get(k, I3)) for k in set(a.rot) | set(b.rot)] or [0.0])
            shift = max([float(np.abs(a.move.get(k, np.zeros(3)) - b.move.get(k, np.zeros(3))).max()) for k in set(a.move) | set(b.move)] or [0.0])
            kink = usual = 0.0
            n = len(self.poses) - 1
            if n > 3:
                def jolt(i):  # how much a joint's turn a sample changes at sample i, the cycle wrapping
                    x, y, z = self.poses[(i - 1) % n], self.poses[i % n], self.poses[(i + 1) % n]
                    return max([degrees((x.rot.get(k, I3).T @ y.rot.get(k, I3)).T @ (y.rot.get(k, I3).T @ z.rot.get(k, I3)))
                                for k in set(x.rot) | set(y.rot) | set(z.rot)] or [0.0]) / self.step
                kink = jolt(0)
                usual = max(jolt(i) for i in range(2, n - 1))
            out['seam'] = {'degrees': round(gap, 3), 'studs': round(shift, 4), 'kink': round(kink, 2), 'usual': round(usual, 2)}
            if gap > 0.1 or shift > 1e-4:
                errors.append(f'loop seam: the last pose misses the first by {gap:.2f} degrees, {shift:.4f} studs')
            if kink > 3.0 and kink > 1.5 * usual:
                warnings.append(f'loop seam: a joint changes speed by {kink:.1f} degrees a frame across the seam, {usual:.1f} at '
                                'most elsewhere (a hitch)')
        span = np.linalg.norm(high - low, axis=1)
        j = int(span.argmax())
        tall = float(np.ptp(V[:, 2])) or 1.0  # the creature's own height, wherever its rest pose hangs
        out['travel'] = {'studs': round(float(span[j]), 4), 'share': round(float(span[j]) / tall, 4), 'bone': heavy(j)}
        if rig.hero_px:
            out['travel']['px'] = round(float(span[j]) / tall * rig.hero_px, 1)
        if not skin:
            out['travel']['of'] = 'bones'
        if span[j] < still * tall:
            warnings.append(f"nothing moves further than {span[j]:.3f} studs ({100 * span[j] / tall:.1f}% of the creature's "
                            f'height, around {heavy(j)}): under {100 * still:g}% a clip reads as a frozen pose. Give it more: a '
                            'deeper breath, a look around or a sway through extra=')
        if self.speed:
            out['ground_speed'] = round(self.speed, 2)
        out['priority'] = self.priority
        out['notes'] = list(self.notes)
        out['errors'], out['warnings'], out['ok'] = errors, warnings, not errors
        return out

    def save(self, path, priority=None):
        """The clip as the JSON file clip_import.py deltas reads: world deltas a sample (posed x rest^-1), the form
        blender_anim.deltas writes. Keys: Name, Loop, Priority (the clip's own, or `priority` to save it under another:
        'Idle', 'Movement', 'Action'), Fps, Rest, Samples, Markers (seconds); GroundSpeed when the clip was made for a
        speed (studs a second); Feet: the last bone of each limb that plants and where its sole stands at rest, which
        Studio's audit measures the floor and the slide at (left out of a clip in the air); Ignore: the Studio audit
        rules the clip asks to skip (['slide'] when a shot declares a drag). Returns the path."""
        rig = self.rig
        rest = {b: {'head': [round(float(v), 6) for v in rig.head[b]], 'parent': rig.parent[b]} for b in rig.order}
        samples = []
        for i, p in enumerate(self.poses):
            row = {}
            for b, (R, t) in rig.skin(p).items():
                q = quat(R)
                row[b] = [round(float(v), 6) for v in (t[0], t[1], t[2], q[0], q[1], q[2], q[3])]
            samples.append({'t': round(i * self.step / FPS, 6), 'bones': row})
        marks = {k: [round(f / FPS, 4) for f in v] if isinstance(v, (list, tuple)) else round(v / FPS, 4) for k, v in self.markers.items()}
        data = {'Name': self.name, 'Loop': self.loop, 'Priority': priority or self.priority, 'Fps': FPS,
                'Rest': rest, 'Samples': samples, 'Markers': marks}
        if self.speed:
            data['GroundSpeed'] = round(self.speed, 3)
        if rig.legs and not self.air:
            data['Feet'] = {L['bones'][-1]: [round(float(v), 6) for v in L['sole']] for L in rig.legs.values()}
        if self.ignore:
            data['Ignore'] = list(self.ignore)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
        return str(path)

    def action(self, arm, name=None):
        """The clip as a Blender action on `arm` (a key a sample, Linear between them), made active at 60 fps. For review
        renders, blender_anim.audit and export_fbx; the game's clip is save()'s. Every bone gets its turn keyed, and every
        bone any clip may move its place, moving or not: a bone an action leaves out keeps the pose of the action before it
        (a still spine after a walk stood 0.012 studs off, and the audit read it as a foot under the floor)."""
        act = bpy.data.actions.new(name or self.name)
        if arm.animation_data is None:
            arm.animation_data_create()
        sc = bpy.context.scene
        sc.render.fps, sc.render.fps_base = FPS, 1.0
        for pb in arm.pose.bones:
            pb.location, pb.rotation_quaternion, pb.rotation_euler, pb.scale = (0, 0, 0), (1, 0, 0, 0), (0, 0, 0), (1, 1, 1)
        arm.animation_data.action = act
        rest = {b.name: np.array(arm.matrix_world.to_3x3() @ b.matrix_local.to_3x3()) for b in arm.data.bones}
        bones = [b for b in self.rig.order if b in arm.pose.bones and self.rig.parent[b] is not None]
        placed = ({self.rig.body()} | {b for q in self.poses for b in q.move}
                  | {L['bones'][-1] for L in self.rig.legs.values() if len(L['bones']) - L['first'] == 1})
        last = {}
        for i, q in enumerate(self.poses):
            f = i * self.step
            for b in bones:
                pb = arm.pose.bones[b]
                R0 = rest[b]
                quaternion = quat(R0.T @ q.rot.get(b, I3) @ R0)
                if b in last and float(last[b] @ quaternion) < 0:
                    quaternion = -quaternion
                last[b] = quaternion
                pb.rotation_mode = 'QUATERNION'
                pb.rotation_quaternion = quaternion
                pb.keyframe_insert('rotation_quaternion', frame=f, group=b)
                if b in placed:
                    pb.location = R0.T @ q.move.get(b, np.zeros(3))
                    pb.keyframe_insert('location', frame=f, group=b)
        import blender_anim as ba
        for c in ba.curves(act):
            for k in c.keyframe_points:
                k.interpolation = 'LINEAR'
        sc.frame_start, sc.frame_end = 0, self.frames
        return act


def load(rig, path, air=None):
    """A saved clip file (Clip.save) as a Clip on `rig` again: for the audit, the stick sheet or a strip of a clip that only
    its file holds, or on a mesh rebuilt since. The rig must be the one it was saved from: the same bones at the same rest
    places. The file holds no footfalls, notes or solver marks, so `stance` and `notes` come back empty and the audit's
    reach and taut read 0. air: whether the creature is off the floor throughout (default: a file with no Feet on a rig
    with legs is taken for one)."""
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    times = [s['t'] for s in data['Samples']]
    step = max(1, int(round((times[1] - times[0]) * FPS))) if len(times) > 1 else 1
    poses = []
    for sample in data['Samples']:
        W, P, pose = {}, {}, Pose()
        for b in rig.order:
            v = sample['bones'][b]
            q = np.array(v[3:7], float)
            W[b] = unquat(q / np.linalg.norm(q))
            P[b] = W[b] @ rig.head[b] + np.array(v[:3], float)
            par = rig.parent[b]
            R = W[b] if par is None else W[par].T @ W[b]
            T = P[b] - rig.head[b] if par is None else W[par].T @ (P[b] - P[par]) - (rig.head[b] - rig.head[par])
            if degrees(R) > 1e-4:
                pose.rot[b] = R
            if np.abs(T).max() > 1e-5:
                pose.move[b] = T
        poses.append(pose)
    marks = {k: [int(round(t * FPS)) for t in v] if isinstance(v, list) else int(round(v * FPS))
             for k, v in data.get('Markers', {}).items()}
    return Clip(rig, data['Name'], poses, step, data.get('Loop', False), markers=marks, speed=data.get('GroundSpeed'),
                priority=data.get('Priority'), air=(bool(rig.legs) and 'Feet' not in data) if air is None else air,
                ignore=data.get('Ignore', ()))


def use(arm, clip):
    """Make a clip's action the armature's (making it on first use), from a clean pose: the way to switch between clips.
    The action is the clip's own: a clip made again under the same name gets a new action in place of the old one, so a
    strip never shows the keys of an earlier version. The clip stays on the armature until another is used; cc.rest(arm)
    returns the armature to rest. Blender only."""
    act = bpy.data.actions.get(clip.name)
    if act is None or clip._action is None or act.get('clip') != clip._action:
        if act is not None:
            bpy.data.actions.remove(act)
        act = clip.action(arm)
        clip._action = act['clip'] = uuid.uuid4().hex  # the action's mark: a name alone would pass for an older clip's
        return act
    for pb in arm.pose.bones:
        pb.location, pb.rotation_quaternion, pb.rotation_euler, pb.scale = (0, 0, 0), (1, 0, 0, 0), (0, 0, 0), (1, 1, 1)
    arm.animation_data.action = act
    sc = bpy.context.scene
    sc.render.fps, sc.render.fps_base = FPS, 1.0
    sc.frame_start, sc.frame_end = 0, clip.frames
    return act


# -------------------------------------------------------------------------------------------------------------- generators
# Shares of leg length unless a unit is named. duty: the share of a cycle a foot is planted (under 0.5: a flight phase).
# stride: ground covered a cycle. bob: the body's rise at mid-stance (negative: a run's dip). twist, roll: degrees.
GAITS = {
    'walk':   dict(duty=0.64, stride=1.25, lift=0.16, bob=0.02, twist=5.0, roll=2.0, shift=0.03, lean=0.0, crouch=0.03, period=44),
    'trot':   dict(duty=0.46, stride=1.9, lift=0.22, bob=-0.045, twist=4.0, roll=1.5, shift=0.0, lean=3.0, crouch=0.06, period=30),
    'run':    dict(duty=0.36, stride=2.6, lift=0.30, bob=-0.06, twist=7.0, roll=2.0, shift=0.0, lean=8.0, crouch=0.08, period=26),
    'pace':   dict(duty=0.52, stride=1.6, lift=0.18, bob=0.02, twist=2.0, roll=4.0, shift=0.06, lean=1.0, crouch=0.04, period=34),
    'bound':  dict(duty=0.36, stride=2.4, lift=0.30, bob=-0.09, twist=0.0, roll=0.0, shift=0.0, lean=4.0, crouch=0.08, period=28),
    'gallop': dict(duty=0.30, stride=3.2, lift=0.32, bob=-0.07, twist=0.0, roll=0.0, shift=0.0, lean=6.0, crouch=0.09, period=24),
    'hop':    dict(duty=0.42, stride=1.4, lift=0.34, bob=-0.12, twist=0.0, roll=0.0, shift=0.0, lean=3.0, crouch=0.08, period=30),
    'wave':   dict(duty=0.74, stride=0.8, lift=0.12, bob=0.0, twist=2.0, roll=1.0, shift=0.01, lean=0.0, crouch=0.03, period=48),
}


REAL_GRAVITY = 35.0  # studs/s2: 9.8 m/s2 at 0.28 m a stud. What looks natural follows real gravity, not Workspace.Gravity
LEG = 1.5            # the leg length in studs the periods of GAITS suit; a period grows with the square root of the leg


def pick(rig, speed):
    """The pattern a creature of this size uses at `speed` studs a second, from its Froude number speed^2 / (35 x leg length):
    under 0.5 a walk, up to 2 a trot (two legs: a run; six or more: the running tripod), past it a gallop. A pet on 1 stud
    legs that keeps up with a player at 16 studs/s is at 7: its follow clip is a gallop, bound or hop, never a fast walk.
    So a walk at `speed` wants legs of speed x speed / 17.5 studs or longer (4 studs/s: 0.91; 6: 2.06; 8: 3.66), and legs
    that rest nearly straight cover less than that (a gait's notes say what it covers). The time to settle it is when the
    skeleton is laid out: longer legs, a slower speed, a hop, or the run this names."""
    size = float(np.mean([rig.length(n) for n in rig.legs]))
    froude = speed * speed / (REAL_GRAVITY * size)
    rows = len(rig.rows())
    if froude < 0.5:
        return 'walk'
    if rows != 2:
        return 'run'
    return 'trot' if froude < 2.0 else 'gallop'


def footfalls(rig, pattern):
    """When each limb lands in a cycle for a pattern, as {leg: the share 0..1 of the cycle at which it touches down}: walk
    (two legs alternate; four in lateral sequence; six or more in alternating threes), trot / run (diagonals together; an
    insect's tripod), pace (each side together), bound (each row together, rows half a cycle apart), gallop (as bound, each
    pair split), hop (all together), wave (a ripple from the back). It is what gait's phases= takes, and what an `extra`
    times arms or hips by: cc.wave(u, 1, falls[leg]) is 1 as that leg lands."""
    rows = rig.rows()
    out = {}
    for r, row in enumerate(rows):
        if pattern == 'walk' and len(rows) == 2:
            left, right = 0.25 * r, 0.25 * r + 0.5
        elif pattern in ('walk', 'trot', 'run'):
            left, right = 0.5 * (r % 2), 0.5 * (r % 2) + 0.5
        elif pattern == 'pace':
            left, right = 0.0, 0.5
        elif pattern == 'bound':
            left = right = 0.5 * (r % 2)
        elif pattern == 'gallop':
            left, right = 0.5 * (r % 2), 0.5 * (r % 2) + 0.12
        elif pattern == 'hop':
            left = right = 0.0
        elif pattern == 'wave':
            left, right = r / len(rows), r / len(rows) + 0.5
        else:
            raise ValueError(f'pattern {pattern}: one of {sorted(GAITS)}')
        for side, ph in (('L', left), ('R', right), ('C', left)):
            if side in row:
                out[row[side]] = ph % 1.0
    return out


def _step(phi, duty, length, lift):
    """One foot through a cycle: how far behind its rest spot, how high, and its swing progress (None while planted)."""
    if phi < duty:
        return length * (phi / duty - 0.5), 0.0, None
    s = (phi - duty) / (1.0 - duty)
    m = length / duty * (1.0 - duty)  # the stance speed carried into and out of the swing: no jerk at lift-off or landing
    y = ((2 * s ** 3 - 3 * s ** 2 + 1) * (length / 2) + (s ** 3 - 2 * s ** 2 + s) * m + (-2 * s ** 3 + 3 * s ** 2) * (-length / 2)
         + (s ** 3 - s ** 2) * m)
    return y, lift * (0.5 - 0.5 * math.cos(2.0 * math.pi * s)), s


def _ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _pivot(L, end, pitch):
    """How far a sole's centre moves as the foot turns `pitch` degrees about its toe or its heel, that end staying put."""
    return (I3 - turn(pitch=pitch)) @ (L[end] - L['sole'])


def _path(rig, top, bone):
    """The bones from below `top` down to `bone`."""
    up = rig._up(bone)
    return list(reversed(up[:up.index(top)])) if top in up else []


def _steady(rig, pose, keep, nod=0.0):
    """Turn the look bones back toward level by `keep` (0..1) of what the body turned, then nod."""
    if not rig.steady:
        return
    Wn, _ = rig.frame(pose, rig.parent[rig.steady[0]])
    back = slerp(I3, Wn.T, keep)
    part = slerp(I3, back, 1.0 / len(rig.steady))
    for b in rig.steady:
        pose.rot[b] = pose.rot.get(b, I3) @ part
    if nod:
        pose.turn(rig.steady[-1], pitch=nod)


def _stroke(u, down=0.5):
    """A wing's place in its beat: 1 raised, -1 lowered. The downstroke takes `down` of the cycle (a bird's about 0.56)."""
    u = u % 1.0
    return math.cos(math.pi * u / down) if u < down else -math.cos(math.pi * (u - down) / (1.0 - down))


def _ripple(rig, pose, bones, u, sway, waves=1.0, grow=1.0, lift=0.0):
    """Aim a chain's bones (listed from its head end) along a wave travelling down it: each bone's direction in the world
    swings `sway` degrees, so every point follows the one in front of it whichever way the skeleton parents them. Returns the
    chain's length along its line in this pose."""
    n = len(bones)
    lens = [_norm(rig.tail[b] - rig.head[b]) for b in bones]
    total = sum(lens)
    aim, lying, run = {}, 0.0, 0.0
    for j, b in enumerate(bones):
        ph = 2.0 * math.pi * (u - waves * (run + lens[j] / 2.0) / total)
        run += lens[j]
        a = grow ** (j - n + 1)
        aim[b] = turn(pitch=lift * a * math.sin(ph), yaw=sway * a * math.cos(ph))
        lying += lens[j] * math.cos(math.radians(sway * a * math.cos(ph)))
    for b in bones:
        pose.rot[b] = aim[rig.parent[b]].T @ aim[b] if rig.parent[b] in aim else aim[b]
    return lying


def _centre(rig, pose, bones, body):
    """Slide the body bone sideways so a chain that swings stays on the creature's line."""
    _, P = rig.world(pose)
    pose.shift(body, x=-float(np.mean([P[b][0] - rig.head[b][0] for b in bones])))


def _chains(rig, pose, u, chains, base, skip=()):
    for name, bones in rig.chains.items():
        if name in skip:
            continue
        c = dict(base)
        c.update((chains or {}).get(name, {}))
        x = rig.head[bones[0]][0]
        side = 1.0 if x > 0.02 else -1.0 if x < -0.02 else 0.0
        few = min(1.0, 3.0 / len(bones))  # a long chain shares among its joints the swing a three-bone tail has
        for j, b in enumerate(bones):
            late = c['late'] + c['lag'] * (j + 1)
            grow = c['grow'] ** j
            flap = c.get('flap', 0.0)
            follow = few * min(grow, 2.5)
            pose.turn(b, pitch=c['curl'] + follow * c['bounce'] * math.cos(2.0 * math.pi * (c['beats'] * u - late)),
                      yaw=follow * c['sway'] * math.cos(2.0 * math.pi * (u - late)),
                      roll=-side * grow * flap * _stroke(c['beats'] * u - c['lag'] * j, c.get('down', 0.5)) if flap else 0.0)


def gait(rig, name='Walk', pattern=None, speed=None, period=None, stride=None, duty=None, lift=None, bob=None, twist=None,
         roll=None, shift=None, lean=None, crouch=None, toe=0.0, fold=0.0, hock=0.0, steady=0.7, nod=0.0, chains=None, phases=None,
         extra=None, step=1, guard=0.01, straight=0.975, deep=0.16, carry=0.8, footsteps='Footstep', strike=None, push=None,
         back=None, fastest=40.0, soles=None, priority=None):
    """An in-place locomotion cycle (module docstring; GAITS). speed: the studs a second the creature really moves at in the
    game while this clip plays: it sets the stride, quickens or slows the cycle when the stride would leave what the pattern
    takes, and with no pattern named picks one (pick()). period: frames a cycle at 60 fps (default: the pattern's, scaled by
    the square root of the leg length over 1.5 studs, so long legs step slower). stride, lift, shift, crouch and bob are
    shares of the leg length; toe (a heel-to-toe roll), fold (the foot tucked through the swing) and hock are degrees; carry
    is how far a lifted foot hangs from its leg instead of staying level (0..1). chains: {name: {sway, bounce, lag, late,
    beats, grow, curl}} over the defaults (Rig.chain). footsteps: the marker put on every touchdown frame (None: no
    markers). priority: the AnimationPriority name it is saved with (default Movement).
    A leg with a foot bone can roll: it lands toes up `strike` degrees and comes down about its heel, its heel lifts `push`
    degrees about its toe before it leaves, and its stance sits `back` of its length behind the hip, so the leg behind folds
    its foot where it would otherwise be pulled straight. Default for two legs with feet (a walk 12, 30, 0.1; a run 0, 30,
    0.1), 0 for every other creature.
    The clip's `speed` is the ground speed it was made for: play it at the character's speed over this. No limb is pulled
    past `straight` of its length (a straighter limb snaps at the joint): the body is lowered for it, up to `deep` of the leg
    length, then the stride is cut; and no joint turns more than `fastest` degrees in a frame: the stride is cut for that
    too (short legs at a high speed). The clip's notes say what was changed, what speed the feet then cover and which
    number to pass first to have it otherwise: deep= to keep a heavy creature from crouching (the cycle quickens for it),
    period= to hold a slow step (the clip then covers less), soles= for legs splayed too wide to stride.
    soles: step around soles brought in toward the body for this cycle, where the rest pose is a wide display stance: a
    share 0..1 of the way from each sole to the floor under its hip, or {leg: share or (dx, dy, dz) studs} (Rig.stand, which
    sets the same for every clip). 0.15 to 0.25 is a usual share: further in, a leg whose lower bone is much longer than
    its upper folds under its hip, and the body wants raising with it (a negative crouch=; the notes say when). What it
    costs when only the gait has it: each foot shifts by that much as the walk takes over from the idle and gives way to
    it, across the game's fade between the two.
    extra(u, pose, rig): called at every sample with u from 0 to 1 through the cycle, after the body, the look bones and
    the chains are set and before the legs are solved, so what it turns adds to what is there (Pose.turn) and a bone the
    leg solver leaves (first=1: a coxa, a shoulder blade) moves its leg with it. It must end where it starts. Arms swung
    against the legs, each forward as the other side's foot lands, on chains held still for the keys:
        falls = cc.footfalls(rig, 'walk')                  # {leg: when it lands, 0..1}
        def arms(u, pose, rig):
            pose.turn('UpperArm_L', pitch=20 * cc.wave(u, 1, falls['Leg_R']))     # wave: 1 at u = its last argument
            pose.turn('UpperArm_R', pitch=20 * cc.wave(u, 1, falls['Leg_L']))
        still = {'sway': 0, 'bounce': 0}
        walk = cc.gait(rig, 'Walk', speed=6, extra=arms, chains={'Arm_L': still, 'Arm_R': still})
    A spider's hips swung with the stride (legs described with first=1): each coxa points forward as its foot lands,
        def hips(u, pose, rig):
            for leg, limb in rig.legs.items():
                side = -1 if limb['bones'][0].endswith('_L') else 1           # yaw + takes a left bone back, a right one forward
                pose.turn(limb['bones'][0], yaw=side * 10 * cc.wave(u, 1, walk.stance[leg][0]))
    where walk.stance is a first gait's {leg: [when it lands, its duty]}, or cc.footfalls(rig, 'walk')[leg]."""
    if not rig.legs:
        raise ValueError('gait: the rig has no legs (rig.leg); a limbless creature is keyed with shot() or a chain wave')
    true, rig = rig, rig._standing(soles)
    size = float(np.mean([rig.length(n) for n in rig.legs]))
    notes = []
    if pattern is None:
        pattern = pick(rig, speed) if speed else 'walk'
    if pattern not in GAITS:
        raise ValueError(f'pattern {pattern}: one of {sorted(GAITS)}')
    g = dict(GAITS[pattern])
    natural = max(8, 2 * int(round(g['period'] * math.sqrt(size / LEG) / 2.0)))
    g['period'] = natural
    for k, v in (('period', period), ('stride', stride), ('duty', duty), ('lift', lift), ('bob', bob), ('twist', twist), ('roll', roll),
                 ('shift', shift), ('lean', lean), ('crouch', crouch)):
        if v is not None:
            g[k] = v
    quick, slow = 2 * math.ceil(0.3 * natural), 2 * math.floor(0.75 * natural)  # a cycle 0.6 to 1.5 of its usual length
    if speed and stride is None:
        usual = GAITS[pattern]['stride']
        want = speed * g['period'] / FPS / size
        if period is None and want < 0.6 * usual:  # a slow pace: the cycle slows before the steps shrink to a shuffle
            g['period'] = int(min(slow, max(g['period'], 2 * round(0.6 * usual * size * FPS / speed / 2.0))))
            want = speed * g['period'] / FPS / size
        g['stride'] = want
    falls = footfalls(rig, pattern)
    falls.update(phases or {})
    body = rig.body()
    rows = rig.rows()
    feet = len(rows) == 1 and all(len(L['bones']) - L['first'] >= 3 for L in rig.legs.values()) and pattern in ('walk', 'run')
    strike = float((12.0 if feet and pattern == 'walk' else 0.0) if strike is None else strike)
    push = float((30.0 if feet else 0.0) if push is None else push)
    back = float((0.1 if feet else 0.0) if back is None else back)
    base = min(rows, key=lambda r: len(_path(rig, body, r['girdle'])))
    far = max(rows, key=lambda r: abs(r['y'] - base['y']))
    T = int(g['period'])
    duty, given_duty = float(g['duty']), duty
    sway = {'sway': 8.0, 'bounce': 4.0, 'lag': 0.12, 'late': 0.1, 'beats': 2, 'grow': 1.15, 'curl': 0.0}

    def row_motion(row, u):
        ref = falls[row.get('L') or row.get('C') or row.get('R')]
        both = 'L' in row and 'R' in row
        apart = abs(((falls[row['R']] - falls[row['L']] + 0.5) % 1.0) - 0.5) if both else 0.0
        mid = u - ref - duty / 2.0
        if both and apart > 0.3:  # the pair alternates
            c1 = math.cos(2 * math.pi * mid)
            return {'z': g['bob'] * size * math.cos(4 * math.pi * mid), 'x': g['shift'] * size * c1, 'roll': g['roll'] * c1,
                    'yaw': -g['twist'] * math.cos(2 * math.pi * (u - ref))}
        return {'z': -abs(g['bob']) * size * math.cos(2 * math.pi * mid), 'x': 0.0, 'roll': 0.0, 'yaw': 0.0}

    def build(stride_len, crouch, final=True):
        poses, worst, taut, tucked = [], 0.0, 0.0, 0.0
        for i in range(0, T // step + 1):
            u = (i * step % T) / T
            pose = Pose()
            mo = {id(r): row_motion(r, u) for r in rows}
            b = mo[id(base)]
            tip = 0.0
            if far is not base:
                gap = abs(far['y'] - base['y'])
                rise = mo[id(far)]['z'] - b['z']
                tip = math.degrees(math.atan2(rise, gap)) * (1.0 if far['y'] < base['y'] else -1.0)
            pose.shift(body, b['x'], 0.0, b['z'] - crouch)
            pose.turn(body, pitch=tip - g['lean'], yaw=b['yaw'], roll=b['roll'])
            for r in rows:
                if r is base:
                    continue
                path = _path(rig, body, r['girdle'])
                for pb in path:
                    pose.turn(pb, yaw=(mo[id(r)]['yaw'] - b['yaw']) / len(path), roll=(mo[id(r)]['roll'] - b['roll']) / len(path))
            _steady(rig, pose, steady, nod * math.cos(4 * math.pi * u) if nod else 0.0)
            _chains(rig, pose, u, chains, sway)
            if extra:
                extra(u, pose, rig)
            for leg, L in rig.legs.items():
                phi = (u - falls[leg]) % 1.0
                dy, dz, s = _step(phi, duty, stride_len * duty, g['lift'] * size)
                at = L['sole'] + np.array((0.0, dy + back * stride_len * duty, dz))
                pitch = h = hang = 0.0
                rolls = (strike or push) and len(L['bones']) - L['first'] >= 3
                if s is not None:
                    pitch = -toe * math.sin(2 * math.pi * s) - fold * math.sin(math.pi * s)
                    h = hock * math.sin(math.pi * s)
                    hang = carry * math.sin(math.pi * s) ** 2
                    if rolls:  # it leaves from its toe and levels out, then arrives toes up, onto its heel
                        out, into = 1.0 - _ease(s / 0.4), _ease((s - 0.65) / 0.35)
                        pitch += strike * into - push * out
                        at = at + out * _pivot(L, 'toe', -push) + into * _pivot(L, 'heel', strike)
                elif rolls:
                    t = phi / duty
                    if strike and t < LAND:  # down on its heel, and the foot comes flat
                        pitch = strike * (1.0 - _ease(t / LAND))
                        at = at + _pivot(L, 'heel', pitch)
                    elif push and t > LEAVE:  # the heel lifts: the foot turns about its toe
                        pitch = -push * _ease((t - LEAVE) / (1.0 - LEAVE))
                        at = at + _pivot(L, 'toe', pitch)
                worst = max(worst, rig.plant(pose, leg, at, pitch=pitch, hock=h, carry=hang))
                if pose.near.get(leg):
                    tucked = max(tucked, pose.miss[leg])
            if guard is not None and final:
                rig.guard(pose, guard)
            taut = max([taut] + list(pose.taut.values()))
            poses.append(pose)
        if T % step == 0:
            poses[-1] = poses[0].copy()
        return poses, worst, taut, tucked

    def first(holds, top):
        """The least step in 1..top that holds, taking it that every step after one that holds does too; top if none."""
        lo, hi = 0, top
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (lo, mid) if holds(mid) else (mid, hi)
        return hi

    def fit(asked):
        """The least crouch, in hundredths of the leg up to `deep`, at which no limb is pulled straight; then, at the deepest,
        the longest stride that holds, in cuts of 5%. A limb folded past its least reach (its hip too near its sole: soles
        brought far in, a lower bone much longer than the upper) gains nothing from a lower body, so the stride is then
        cut at the depth where the legs stop being pulled straight and begin to fold. Returns the stride, the crouch and
        what cut the stride ('straight', 'fold' or None)."""
        low, top = g['crouch'] * size, deep * size
        lower = lambda k: min(top, low + 0.01 * size * k) if top > low else low

        def fault(length, crouch):
            _, worst, taut, tucked = build(length, crouch, False)
            return 'fold' if tucked > 1e-4 else 'straight' if (worst > 1e-4 or taut > straight) else None

        def cut(crouch):
            return asked * 0.95 ** first(lambda m: not fault(asked * 0.95 ** m, crouch), 80 - steps)
        here = fault(asked, low)
        if not here:
            return asked, low, None
        steps = int(math.ceil((top - low) / (0.01 * size) - 1e-9)) if top > low else 0
        there = fault(asked, lower(steps)) if steps and here == 'straight' else here
        if steps and not there:
            return asked, lower(first(lambda k: not fault(asked, lower(k)), steps)), None
        if here == 'fold' or there == 'straight':  # folded as it stands: no depth helps; or pulled straight at every depth
            crouch = low if here == 'fold' else lower(steps)
            return cut(crouch), crouch, here if here == 'fold' else 'straight'
        k = first(lambda k: fault(asked, lower(k)) != 'straight', steps)  # pulled straight above this depth, folded from it on
        if not fault(asked, lower(k)):
            return asked, lower(k), None
        best = max((cut(lower(j)), -j) for j in {k, max(k - 1, 0)})
        return best[0], lower(-best[1]), 'fold'

    asked = g['stride'] * size
    length, crouch, why = fit(asked)
    if speed and stride is None:
        # Legs that cannot cover the speed do what animals do: a longer flight (a lower duty, to 0.7 of the pattern's), then a
        # quicker cycle, then a longer flight still.
        for low in ([max(0.2, 0.7 * duty), None, 0.2] if given_duty is None and duty < 0.5 else [None]):
            for _ in range(3):
                if length / (T / FPS) >= 0.97 * speed:
                    break
                reach = length * duty  # the ground a planted foot covers: what these legs manage
                if low is not None:
                    lower = max(low, 0.98 * reach / (speed * T / FPS))
                    if lower >= duty - 1e-6:
                        break
                    duty = lower
                elif period is None and T > quick:
                    T = int(max(quick, 2 * math.floor(0.98 * reach / duty / speed * FPS / 2.0)))
                else:
                    break
                asked = speed * T / FPS
                length, crouch, why = fit(asked)
        if duty < g['duty'] - 1e-6:
            notes.append(f'duty lowered from {g["duty"]:.2f} to {duty:.2f}: a longer flight carries the speed these legs cannot stride')
        if T != int(g['period']):
            notes.append(f'cycle quickened from {int(g["period"])} to {T} frames to carry the speed: to keep a slower step give '
                         'the legs more reach first (a deeper deep=, or soles nearer the hips: soles= here, rig.stand(soles=) for '
                         'every clip); period= holds the cycle, and the clip then covers less than the speed asked')
    poses, worst, taut, _ = build(length, crouch)

    def quickest(poses):
        return max((degrees(a.rot.get(b, I3).T @ c.rot.get(b, I3)) for a, c in zip(poses, poses[1:]) for b in set(a.rot) | set(c.rot)),
                   default=0.0) / step
    whole = length
    if quickest(poses) > fastest:
        length = whole * 0.93 ** first(lambda m: quickest(build(whole * 0.93 ** m, crouch)[0]) <= fastest, 30)
        poses, worst, taut, _ = build(length, crouch)
    if length < whole - 1e-9:
        notes.append(f'stride cut from {whole:.2f} to {length:.2f} studs: these legs would turn over {fastest:g} degrees a frame')
        asked = max(asked, whole)
    elif length < asked - 1e-9 and why == 'fold':
        notes.append(f'stride cut from {asked:.2f} to {length:.2f} studs: a leg folds past its least reach as its foot comes '
                     'under its hip (a lower bone much longer than the upper cannot bring its sole near). Bring the soles '
                     "less far in, or raise the body (a negative crouch=, or the body bone's move in rig.stand)")
    elif length < asked - 1e-9:
        notes.append(f'stride cut from {asked:.2f} to {length:.2f} studs: the legs reach no further (a lower stance: legs more '
                     'bent at rest, or rig.stand with the body bone moved down; soles nearer the hips: soles= here, '
                     'rig.stand(soles=) for every clip; a deeper deep=; or longer legs)')
    if crouch > g['crouch'] * size + 1e-9:
        asked_low = g['crouch'] * size
        notes.append((f'body lowered {crouch:.2f} studs (asked {asked_low:.2f})' if asked_low >= 0 else
                      f'body raised {-crouch:.2f} studs (asked {-asked_low:.2f})' if crouch < -0.005 else
                      f'body lowered {abs(crouch):.2f} studs (a raise of {-asked_low:.2f} was asked)')
                     + ' so no leg is pulled straight: to stand taller pass deep= first (the most the body may sink, as a share of '
                     f'the leg length: {deep:g} now, {crouch / size:.2f} used); the cycle then quickens, or the stride is cut and '
                     'the clip says what it covers. A shorter period= does the same by hand, and legs that rest more bent need '
                     'neither')
    if rig.V is not None:  # the guard lifts feet, not the body: say how far an underside goes through the floor, and the cure
        limbs = [j for j, n in enumerate(rig.names) if any(n in L['bones'] for L in rig.legs.values())]
        trunk = np.nonzero(rig.W[:, limbs].sum(1) < 0.5)[0]
        dip = rig.floor - min(float(rig._lbs(rig.skin(p), trunk)[:, 2].min()) for p in poses) if len(trunk) else 0.0
        if dip > 0.02:
            need = (crouch - dip - 0.03) / size  # the most the body may sink and still clear the floor
            notes.append(f'the underside goes {dip:.2f} studs under the floor: keep the body {dip + 0.03:.2f} studs higher with '
                         + (f'deep={need:.2f} or less' if need >= g['crouch'] else f'crouch={need:.2f} and deep={need:.2f}')
                         + f' (shares of the {size:.2f} stud legs; {crouch / size:.2f} was used'
                         + ('' if g['lean'] < 4 else ', and a smaller lean= where it is the nose that dips') + ')')
    if T % step:
        notes.append(f'period {T} is not a multiple of step {step}: the loop does not close')
    stance = {leg: [falls[leg], duty] for leg in rig.legs}
    made = length / (T / FPS)
    if speed and made < 0.97 * speed:
        notes.append(f'the clip covers {made:.2f} studs/s of the {speed:g} asked: a faster pattern (pick() gives {pick(rig, speed)}) or '
                     f'longer legs carries it. As it is, played at the real speed over {made:.2f} the legs blur, and played as made '
                     'the feet slide' + (' (little seen on stub legs); a creature this small can hop with a long flight, or fly'
                                         if size < 1.0 else '. Legs splayed wide cover more from soles a little nearer the hips '
                                         '(soles=0.15 here, rig.stand(soles=) for every clip), and any legs on a quicker cycle '
                                         '(period=)'))
    marks = {footsteps: sorted({int(round(falls[leg] * T)) % T for leg in rig.legs})} if footsteps else None
    return Clip(true, name, true._back(rig, poses), step, True, markers=marks, notes=notes, speed=made, stance=stance,
                priority=priority or 'Movement')


def idle(rig, name='Idle', period=150, breath=0.018, rock=1.0, nod=1.5, chains=None, extra=None, step=1, guard=0.01, straight=0.985,
         deep=0.1, priority=None):
    """Breathing on planted feet: the body sinks and rises `breath` (a share of leg length) once a cycle, rocks `rock` degrees
    and the head follows `nod` degrees late. A creature with no legs rests on its body bone: that bone stays where it is, each
    bone it carries settles toward it by `breath` of its height above it (a blob's pulse: 0.06 to 0.1), a chain that holds the
    body bone (a snake's length) ripples `rock` x 2 degrees, and the other chains sway without pitching. chains as gait
    (slower by default). priority: the AnimationPriority name it is saved with (default Idle).
    extra(u, pose, rig): called at every sample with u from 0 to 1 through the cycle, after the body, the look bones and the
    chains are set and before the legs are solved: a blink, an ear flick, a look around. What it turns adds to what the idle
    set on that bone (Pose.turn), and it must end where it starts. An idle is never a frozen pose, and a legless chain's
    own is nearly still (the audit's `travel` says how far the skin moves), so give a snake a look to each side:
        def look(u, pose, rig):
            side, up = math.sin(2 * math.pi * u), 0.5 - 0.5 * math.cos(2 * math.pi * u)
            pose.turn('Neck1', pitch=3 * up, yaw=5 * side).turn('Head', pitch=-5 * up, yaw=9 * side)
        idle = cc.idle(rig, 'Idle', period=240, rock=3, extra=look)"""
    true, rig = rig, rig._standing()
    size = float(np.mean([rig.length(n) for n in rig.legs])) if rig.legs else 1.0
    body = rig.body()
    sway = {'sway': 4.0, 'bounce': 1.5 if rig.legs else 0.0, 'lag': 0.08, 'late': 0.15, 'beats': 1, 'grow': 1.2, 'curl': 0.0}
    above = [] if rig.legs else [b for b in rig.order if b != body and body in rig._up(b)]
    trunk = [] if rig.legs else [n for n, bones in rig.chains.items() if body in bones]
    notes = []

    def build(crouch, final=True):
        poses, taut = [], 0.0
        for i in range(0, period // step + 1):
            u = (i * step % period) / period
            pose = Pose()
            sink = breath * (0.5 - 0.5 * math.cos(2 * math.pi * u))
            if rig.legs:
                pose.shift(body, 0.0, 0.0, -crouch - sink * size)
                pose.turn(body, pitch=0.4 * rock * math.sin(2 * math.pi * u), roll=rock * math.sin(2 * math.pi * u))
            for b in above:
                pose.shift(b, 0.0, 0.0, -sink * (rig.head[b][2] - rig.head[rig.parent[b]][2]))
            for n in trunk:
                _ripple(rig, pose, rig.chains[n], u, 2.0 * rock)
            _steady(rig, pose, 0.8, nod * math.sin(2 * math.pi * (u - 0.12)))
            _chains(rig, pose, u, chains, sway, skip=trunk)
            if extra:
                extra(u, pose, rig)
            for n in trunk:
                _centre(rig, pose, rig.chains[n], body)
            for leg, L in rig.legs.items():
                rig.plant(pose, leg, L['sole'])
            if guard is not None and final:
                rig.guard(pose, guard)
            taut = max([taut] + list(pose.taut.values()) + [1.0 + m for m in pose.miss.values() if m > 1e-4])
            poses.append(pose)
        poses[-1] = poses[0].copy()
        return poses, taut

    crouch = 0.0
    while build(crouch, False)[1] > straight and crouch < deep * size - 1e-9:
        crouch = min(deep * size, crouch + 0.005 * size)
    poses, taut = build(crouch)
    if crouch:
        notes.append(f'body lowered {crouch:.3f} studs so no leg is pulled straight: the legs rest over {straight:g} of their '
                     'length. A deeper bend in the legs at rest removes it; rig.stand with the body bone moved down gives '
                     'every clip the same height')
    return Clip(true, name, true._back(rig, poses), step, True, notes=notes, priority=priority)


def _beat(rig):
    """Frames a wing beat takes: 24 for a creature 3 studs tall, growing with the square root of its height."""
    return int(max(8, 2 * round(24 * math.sqrt(rig.height(own=True) / 3.0) / 2.0)))


def fly(rig, name='Fly', period=None, flap=40.0, down=0.56, fold=0.7, lag=0.1, bob=0.03, height=0.0, lean=None, tuck=25.0,
        wings=None, chains=None, extra=None, step=1, marker='Flap', speed=None, priority=None, beats=1):
    """A flight or hover loop, the creature off the ground: every wing chain (rig.chain; default those named Wing...) beats
    `flap` degrees each way about the body's length, the downstroke taking `down` of the cycle; each outer bone follows `lag`
    of a cycle late at `fold` of the swing, which folds the wing on the way up. The body rides `bob` (a share of its height)
    against the wings, `height` studs above its rest, pitched `lean` degrees nose down; legs hang tucked `tuck` degrees.
    period: frames a beat (default 24 for a creature 3 studs tall, growing with the square root of its height: its own,
    from its lowest point, where the bound mesh is built in the air: Rig.height). A wing may not turn past the 43 degrees
    a frame the audit allows: small fast wings are a blur card, not bones.
    speed: studs a second the loop is made for (a pet's follow loop at its owner's 16): it is saved as GroundSpeed, and
    with no lean given the body leans 1.25 degrees for each stud a second, 30 at most (20 at 16 studs/s); the beat stays
    the creature's own. priority: the AnimationPriority name it is saved with (default Movement; a hover that is the
    creature's Idle takes 'Idle': cc.hover). beats: wing beats in the one clip (frames = beats x period), so slower motion
    can ride over them. marker: put where each downstroke starts (None: none). chains as gait.
    extra(u, pose, rig): called at every sample, after the body, the look bones, the wings and the hanging legs are set,
    with u from 0 to 1 through the whole clip, however many beats; it adds to what is there and must end where it starts."""
    true, rig = rig, rig._standing()
    tall = rig.height(own=True)
    T = int(period or _beat(rig))
    if lean is None:
        lean = min(30.0, 1.25 * speed) if speed else 0.0
    body = rig.body()
    names = [n for n in rig.chains if n.startswith('Wing')] if wings is None else list(wings)
    if not names:
        raise ValueError('fly: no wing chains (rig.chain("Wing_L", (...), mirror=True)); a floater with no wings passes wings=()')
    sway = {'sway': 5.0, 'bounce': 3.0, 'lag': 0.1, 'late': 0.2, 'beats': 1, 'grow': 1.2, 'curl': 0.0}
    beat = {name: {'sway': 0.0, 'bounce': 0.0, 'curl': 0.0, 'late': 0.0, 'beats': 1, 'flap': flap, 'down': down, 'lag': lag, 'grow': fold}
            for name in names}
    for name, over in (chains or {}).items():
        beat.setdefault(name, {}).update(over)
    poses = []
    whole = int(beats) * T
    for i in range(0, whole // step + 1):
        u = (i * step % T) / T
        pose = Pose()
        lift = -_stroke(u - 0.08, down)  # highest as the wings finish their push, just behind them
        pose.shift(body, 0.0, 0.0, height + bob * tall * lift)
        pose.turn(body, pitch=-lean + 1.5 * lift)
        _steady(rig, pose, 0.8)
        _chains(rig, pose, u, beat, sway)
        for L in rig.legs.values():  # hanging, drawn up a little, trailing the body's rise
            hang = tuck + 4.0 * lift
            for b, share in zip(L['bones'][L['first']:], (1.0, -1.6, 0.9, 0.5)):
                pose.turn(b, pitch=hang * share)
        if extra:
            extra((i * step % whole) / whole, pose, rig)
        poses.append(pose)
    poses[-1] = poses[0].copy()
    notes = [] if whole % step == 0 else [f'period {T} is not a multiple of step {step}: the loop does not close']
    marks = None if not marker else {marker: 0} if beats == 1 else {marker: [k * T for k in range(int(beats))]}
    return Clip(true, name, true._back(rig, poses), step, True, markers=marks, notes=notes, speed=speed,
                priority=priority or 'Movement', air=True)


def hover(rig, name='Idle', frames=180, drift=0.03, look=8.0, extra=None, priority='Idle', **flight):
    """A flyer's Idle: fly held in place for several wing beats in one clip, saved at the Idle priority, with the slower
    motion a single beat cannot hold: the body drifts up and down `drift` of its height once through the clip, and the look
    bones (Rig.look) turn `look` degrees to one side and then to the other. frames: the length wanted (a pet's Idle is 120
    to 240); the clip takes the whole number of beats nearest it, 2 or more. extra(u, pose, rig) runs after these with u
    through the whole clip: a blink, a jaw's breath. Every other argument is fly's (period, flap, bob, height, tuck, wings,
    chains, ...)."""
    work = rig._standing()
    tall, T = work.height(own=True), int(flight.get('period') or _beat(work))
    body, steady = work.body(), work.steady

    def slow(u, pose, at):
        pose.shift(body, 0.0, 0.0, drift * tall * math.sin(2.0 * math.pi * u))
        for b in steady:
            pose.turn(b, yaw=look / len(steady) * math.sin(2.0 * math.pi * u))
        if extra:
            extra(u, pose, at)
    beats = flight.pop('beats', None) or max(2, int(round(frames / T)))
    return fly(rig, name, beats=beats, priority=priority, extra=slow, **flight)


def slither(rig, name='Slither', chain=None, period=None, sway=35.0, waves=1.0, grow=1.0, lift=0.0, chains=None, extra=None, step=1,
            speed=None, priority=None):
    """A travelling wave down a chain of bones (rig.chain, listed from the head end to the tail end, whichever way the
    skeleton parents them): a snake, an eel, a fish, a worm. The body's direction swings `sway` degrees each way from its line,
    `waves` waves fitting along the chain; grow over 1 makes each bone swing that much more than the one before it, up to
    `sway` at the tail: 1.1 to 1.2 keeps a snake's head steady where 1 swings it as far as the body, as a fish swims. The
    body bone slides sideways to keep the creature on its line. lift: degrees the same wave pitches (a swimmer's rise and
    fall; it takes the belly off the floor, so not for a crawler). period: frames a cycle (default 40).
    On land the clip's `speed` is the wave's own, one wavelength as it lies on the ground a cycle: played at the creature's
    speed over it, every point of the body follows the one in front and nothing slips sideways.
    speed: the studs a second to make it for. The cycle is solved for it (the wavelength as it lies, over the speed; a
    period you pass is kept) and the sway is then trimmed, by a quarter of what was asked at most, until the wave covers
    the speed exactly; the notes say what the sway became, and what the clip covers where a period you passed leaves the
    speed out of reach. More waves along the body make a shorter wave and a quicker cycle for the same speed.
    priority: the AnimationPriority name it is saved with (default Movement). chains as gait; extra(u, pose, rig) as idle."""
    true, rig = rig, rig._standing()
    if chain is None:
        chain = max(rig.chains, key=lambda n: len(rig.chains[n])) if rig.chains else None
    if chain not in rig.chains:
        raise ValueError(f'slither: no chain {chain!r} (rig.chain("Body", (...)), the head end first)')
    bones = rig.chains[chain]
    n = len(bones)
    if n < 3:
        raise ValueError(f'slither: {chain} has {n} bones; a wave needs 3 or more')
    T = int(period or 40)
    body = rig.body()
    base = {'sway': 4.0, 'bounce': 1.5, 'lag': 0.08, 'late': 0.15, 'beats': 1, 'grow': 1.2, 'curl': 0.0}
    notes = []

    def lying(swing, frames):
        """The body's length along its line with that sway, the mean over a cycle of `frames`: what the wave takes up is lost."""
        count = frames // step + 1
        return sum(_ripple(rig, Pose(), bones, (i * step % frames) / frames, swing, waves, grow, lift)
                   for i in range(count)) / count
    if speed:
        if period is None:
            T = max(2 * step, step * int(round(lying(sway, 40) / max(waves, 1e-6) / speed * FPS / step)))
        need = speed * max(waves, 1e-6) * T / FPS  # how long the body must lie along its line to cover the speed in T frames
        lo, hi = 0.75 * sway, 1.25 * sway  # a longer body from the smaller sway
        if lying(hi, T) <= need <= lying(lo, T):  # within reach: out of it the sway stays as asked and the note says so
            for _ in range(40):
                mid = (lo + hi) / 2.0
                lo, hi = (mid, hi) if lying(mid, T) > need else (lo, mid)
            if abs(hi - sway) > 0.05:
                notes.append(f'sway set to {hi:.1f} degrees ({sway:g} asked) so that the wave covers {speed:g} studs/s in {T} '
                             'frames')
            sway = hi
    poses, long = [], 0.0
    for i in range(0, T // step + 1):
        u = (i * step % T) / T
        pose = Pose()
        long += _ripple(rig, pose, bones, u, sway, waves, grow, lift)
        _chains(rig, pose, u, chains, base, skip=(chain,))
        if extra:
            extra(u, pose, rig)
        _centre(rig, pose, bones, body)
        poses.append(pose)
    poses[-1] = poses[0].copy()
    if T % step:
        notes.append(f'period {T} is not a multiple of step {step}: the loop does not close')
    long /= len(poses)  # the body's length along its line, shorter than the body by what the wave takes up
    made = long / max(waves, 1e-6) / (T / FPS)
    if speed and abs(made - speed) > 0.01 * speed:
        notes.append(f'the wave covers {made:.2f} studs/s of the {speed:g} asked on a cycle of {T} frames: leave period= to the '
                     'script, or change waves= (fewer waves make a longer wave, which covers more ground a cycle)')
    return Clip(true, name, true._back(rig, poses), step, True, notes=notes, speed=made, priority=priority or 'Movement')


def _aloft(za, zb, lift, ease, count):
    """When a sole keyed from height za to zb (studs over the floor, with a step's arc of `lift` between) is clear of the
    floor: the first and the last share of the way, 0..1, at which it stands more than CONTACT studs up. None: never."""
    s = np.linspace(0.0, 1.0, count)
    z = za + (zb - za) * np.array([EASE[ease](v) for v in s]) + lift * (0.5 - 0.5 * np.cos(2.0 * math.pi * s))
    up = np.nonzero(z > CONTACT)[0]
    return (float(s[up[0]]), float(s[up[-1]])) if len(up) else None


def shot(rig, name, frames, keys, loop=False, plant=True, settle=False, markers=None, extra=None, step=1, guard=0.01, speed=None,
         priority=None, air=False, height=0.0, lift=None, drag=()):
    """A keyed clip: a one-shot, or with loop=True a keyed loop (its last key must equal its first).
    keys: [(frame, {channel: value}, ease)], ease one of EASE (default 'smooth') and describing how the motion arrives at
    that key. A channel is a bone, valued (pitch, yaw, roll) or {'turn': (p, y, r), 'move': (x, y, z)}, or '@leg', valued
    the sole's (dx, dy, dz) in studs from where it stands (its rest spot, or its stance's) or {'move': ..., 'pitch':
    degrees, 'hock': degrees, 'free': True} (free: the limb takes its bones' own keys). Turns and moves are measured from
    rest, or from the stance when the rig has one (Rig.stand), and a key sets its channel: it does not add to the key
    before. Each channel eases between the keys that name it and holds before its first and after its last. cc.mirror
    gives a key's right side from its left; cc.squash gives a blob's squash.
    plant: the limbs solved onto their soles (True: all; a list; False). The solver owns a planted limb's bones (after
    `first`): keys on them are overwritten, so move the sole with '@leg', or free the limb.
    A sole that is keyed from one place to another travels only while it is clear of the floor (more than 0.15 studs up, the
    height Studio's audit plants a foot at): keyed between two places on the floor it steps, lifted `lift` studs on the
    way (default 0.16 of its leg's length, and at least 0.25); keyed down from the air it is over its landing place before
    it comes that near the floor, and keyed up it rises before it leaves. A move under 0.05 studs stays on the floor (a
    shuffle). drag: the legs whose soles are meant to slide along the floor as keyed (True: all): a death's legs drawn in,
    a paw that scrapes. Their slide is not reported and the clip is saved with Ignore: ['slide'] for Studio's audit.
    settle: lift the body whenever the skin would pass under the floor (a crouch, a roll, lying down).
    speed: studs a second a keyed loop is made for (a blob's hop that the game moves): saved as GroundSpeed. priority: the
    AnimationPriority name it is saved with (default Action for a one-shot; for a loop Movement when it has a speed, else
    Idle: a looping gesture that plays over the idle, a talk or a wave, needs priority='Action', and the notes say so).
    air: the creature is off the floor for the whole clip (a flyer's roar): no limb is planted unless plant lists it,
    nothing is measured against the floor and no Feet are saved. height: studs the body bone rides above where it rests,
    as fly's, for a flyer built standing on the floor.
    extra(u, pose, rig): called at every sample with u from 0 at the first frame to 1 at the last, after the keys and
    before the legs are solved; what it adds to a loop must end where it starts.
    A blob's hop, its underside kept on the floor by squash, the game moving it at 8 studs a second: landed and 0.15 of
    its height shorter, pushing off a little taller, 1.1 studs up at the top of the arc, touching down, landed again:
        hop = cc.shot(rig, 'Hop', 32, [(0, cc.squash(rig, 0.15)), (4, cc.squash(rig, -0.05), 'in'),
                                       (16, cc.squash(rig, 0.0, lift=1.1), 'out'), (27, cc.squash(rig, -0.04), 'in'),
                                       (32, cc.squash(rig, 0.15), 'out')], loop=True, speed=8)"""
    true, rig = rig, rig._standing()
    chans = {}
    for k in sorted(keys, key=lambda k: k[0]):
        f, values = k[0], k[1]
        ease = k[2] if len(k) > 2 else 'smooth'
        if ease not in EASE:
            raise ValueError(f'ease {ease}: one of {sorted(EASE)}')
        for ch, v in values.items():
            if ch.startswith('@'):
                if ch[1:] not in rig.legs:
                    raise ValueError(f'{ch}: no leg of that name ({sorted(rig.legs)})')
                v = v if isinstance(v, dict) else {'move': v}
                val = {'move': np.array(v.get('move', (0, 0, 0)), float), 'pitch': float(v.get('pitch', 0.0)),
                       'hock': float(v.get('hock', 0.0)), 'free': bool(v.get('free', False))}
            else:
                if ch not in rig.head:
                    raise ValueError(f'{ch}: no bone of that name')
                v = v if isinstance(v, dict) else {'turn': v}
                val = {'turn': turn(*v.get('turn', (0, 0, 0))), 'move': np.array(v.get('move', (0, 0, 0)), float)}
            chans.setdefault(ch, []).append((float(f), val, ease))
    legs = [] if (air and plant is True) else list(rig.legs) if plant is True else list(plant or ())
    dragged = set(rig.legs) if drag is True else {drag} if isinstance(drag, str) else set(drag or ())
    for leg in list(dragged) + legs:
        if leg not in rig.legs:
            raise ValueError(f'{leg}: no leg of that name ({sorted(rig.legs)})')
    body = rig.body() if (settle or legs or height) else None
    rise = {leg: max(0.16 * rig.length(leg), CONTACT + 0.1) if lift is None else float(lift) for leg in rig.legs}
    clear = {}

    def at(ch, f):
        """The two keys a channel lies between at frame f, how far it has eased from the first to the second, the plain
        share of the way, and that stretch's start and ease."""
        ks = chans[ch]
        if f <= ks[0][0]:
            return ks[0][1], ks[0][1], 0.0, 0.0, None
        for (fa, a, _), (fb, b, ease) in zip(ks, ks[1:]):
            if f <= fb:
                s = (f - fa) / (fb - fa) if fb > fa else 1.0
                return a, b, EASE[ease](s) if fb > fa else 1.0, s, (fa, fb, ease)
        return ks[-1][1], ks[-1][1], 0.0, 0.0, None

    def sole(leg, a, b, t, s, span):
        """Where a keyed sole stands, from its own spot: it travels over the floor only while it is clear of it."""
        mv = a['move'] + (b['move'] - a['move']) * t
        far = b['move'][:2] - a['move'][:2]
        if span is None or leg in dragged or a['free'] or b['free'] or math.hypot(far[0], far[1]) <= SHUFFLE:
            return mv
        fa, fb, ease = span
        za, zb = a['move'][2], b['move'][2]
        arc = rise[leg] if max(za, zb) <= CONTACT else 0.0  # from one place on the floor to another: a step
        if (leg, fa) not in clear:
            clear[(leg, fa)] = _aloft(za, zb, arc, ease, 2 * int(fb - fa) + 33)
        mv[2] += arc * (0.5 - 0.5 * math.cos(2.0 * math.pi * s))
        if clear[(leg, fa)] is not None:  # no height at all: it skims as keyed, and the audit says so
            s0, s1 = clear[(leg, fa)]
            mv[:2] = a['move'][:2] + far * (EASE[ease](min(1.0, max(0.0, (s - s0) / (s1 - s0)))) if s1 > s0 else float(s >= s0))
        return mv

    poses = []
    for i in range(0, frames // step + 1):
        f = i * step
        pose = Pose()
        free = set()
        aims = {}
        for ch in chans:
            a, b, t, s, span = at(ch, f)
            if ch.startswith('@'):
                if (b if t >= 0.5 else a)['free']:
                    free.add(ch[1:])
                aims[ch[1:]] = (sole(ch[1:], a, b, t, s, span), a['pitch'] + (b['pitch'] - a['pitch']) * t,
                                a['hock'] + (b['hock'] - a['hock']) * t)
            else:
                R = slerp(a['turn'], b['turn'], t)
                if degrees(R) > 1e-6:
                    pose.rot[ch] = R
                mv = a['move'] + (b['move'] - a['move']) * t
                if np.abs(mv).max() > 1e-9:
                    pose.move[ch] = mv
        if height:
            pose.shift(body, 0.0, 0.0, height)
        if extra:
            extra(f / max(1, frames), pose, rig)

        def solve():
            for leg in legs:
                if leg in free:
                    continue
                mv, pitch, hock = aims.get(leg, (np.zeros(3), 0.0, 0.0))
                rig.plant(pose, leg, rig.legs[leg]['sole'] + mv, pitch=pitch, hock=hock)
            if guard is not None:
                rig.guard(pose, guard)
        solve()
        if settle and rig.V is not None:
            for _ in range(3):
                dip = rig.floor - float(rig.posed(pose)[:, 2].min())
                if dip <= (guard or 0.0):
                    break
                pose.shift(body, 0.0, 0.0, dip)
                solve()
        poses.append(pose)
    notes = []
    if loop and priority is None and not speed:
        notes.append("a keyed loop is saved at the Idle priority, level with the Idle clip: a gesture that plays over the idle "
                     "(a talk, a wave that repeats) needs priority='Action'")
    if frames % step:
        notes.append(f'{frames} frames is not a multiple of step {step}: the clip ends early')
    return Clip(true, name, true._back(rig, poses), step, loop, markers=markers, notes=notes, speed=speed,
                priority=priority or ('Action' if not loop else 'Movement' if speed else 'Idle'), air=air, drag=sorted(dragged))


def squash(rig, amount, lift=0.0, turns=None):
    """A shot's key for a body that rests on its own underside, squashed or stretched in height: a blob's hop, hit and
    death. Roblox bones carry no scale, so a body shortens by moves alone and cannot bulge wider (a bulge needs side bones,
    or the game scales the model). Every bone the body bone carries is moved toward the bone it hangs from, each by the
    same share of its height above it, so that the top bone comes down by `amount` of the creature's height (0.25: a
    quarter shorter; under 0 taller), and the body bone is then moved so that the lowest point of the bound skin stands
    exactly `lift` studs over the floor (0: on it; a flight's height at the top of a hop), which gives a little of the
    squash back where the skin near the floor follows the bones above it. So at every such key the underside is on the
    floor, and between two of them it is never under it: moves blend in a straight line and the skin follows them in a
    straight line, so each point stays between its two key heights (true of every ease but 'over', which passes its key;
    turns in the keys bend it a little, and the audit's floor still measures every frame). With no mesh bound the body
    bone is moved by `lift` alone.
    amount: a share of the creature's height: 0.1 for a hit, 0.15 to 0.25 for a landing, 0.3 to 0.4 for a death. One that
    would push the skin along a bone through itself (the audit's fold) is refused, and the error names the most this skin
    takes: it depends on how wide the skin changes over between two bones (a chain piece's blend=, a body's skin=).
    turns: {bone: (pitch, yaw, roll)} to key with it (a lean, arms flung up); the floor is found with them in place.
    Returns {bone: {'turn': ..., 'move': (0, 0, dz)}}; the rig must have no legs.
        death = cc.shot(rig, 'Death', 72, [(0, cc.squash(rig, 0.0)), (4, cc.squash(rig, -0.05), 'out'),
                                           (50, cc.squash(rig, 0.35), 'in'), (72, cc.squash(rig, 0.35))])"""
    if rig.legs:
        raise ValueError('squash: for a body with no legs, which rests on its underside; a legged body crouches by its body '
                         "bone's move and its legs solve")
    work = rig._standing()
    body = work.body()
    above = [b for b in work.order if b != body and body in work._up(b)]
    span = max((float(work.head[b][2] - work.head[body][2]) for b in above), default=0.0)
    if span <= 1e-6:
        raise ValueError(f'squash: no bone stands above the body bone {body} to bring down (Root > Base > Mid > Top)')
    rise = {b: float(work.head[b][2] - work.head[work.parent[b]][2]) * work.height() / span for b in above}  # studs a whole height

    def fold(share):
        worst = (0.0, None)
        for b in above:
            if share * rise[b] > 1e-9 and (work.parent[b] in work.names or work.V is None):
                s, w = work._band(b)
                over = float(np.triu(share * rise[b] * (w[None, :] - w[:, None]) - (s[None, :] - s[:, None]), 1).max())
                if over > worst[0]:
                    worst = (over, b)
        return worst
    over, bone = fold(amount)
    if over > 0.02:
        lo, hi = 0.0, float(amount)
        for _ in range(30):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if fold(mid)[0] <= 0.02 else (lo, mid)
        raise ValueError(f'squash {amount:g} pushes the skin between {work.parent[bone]} and {bone} through itself by {over:.3f} '
                         f"studs: {lo:.2f} is the most this skin takes (a wider change-over takes more: a chain piece's blend=, a "
                         "body's skin=)")
    out = {b: {'turn': (0, 0, 0), 'move': (0.0, 0.0, -amount * rise[b])} for b in above}
    out[body] = {'turn': (0, 0, 0), 'move': (0.0, 0.0, float(lift))}
    for b, v in (turns or {}).items():
        if b not in work.head:
            raise ValueError(f'squash: no bone {b}')
        out.setdefault(b, {'move': (0.0, 0.0, 0.0)})['turn'] = tuple(v)
    if work.V is not None:  # every vertex hangs from the body bone, so its move carries the whole skin: one measure is exact
        pose = Pose()
        for b, v in out.items():
            pose.turn(b, *v['turn'])
            if b != body:
                pose.shift(b, *v['move'])
        out[body]['move'] = (0.0, 0.0, work.floor + float(lift) - float(work.posed(pose)[:, 2].min()))
    return out


# ---------------------------------------------------------------------------------------------------------------- pictures
DARK, PALE = (0.16, 0.17, 0.2), (0.74, 0.75, 0.77)  # the ground a sheet is laid on: dark, or pale under a dark creature
_DIGITS = {'0': '111101101101111', '1': '010110010010111', '2': '111001111100111', '3': '111001111001111', '4': '101101111001001',
           '5': '111100111001111', '6': '111100111101111', '7': '111001010010010', '8': '111101111101111', '9': '111101111001111'}


def _eye(azimuth, elevation):
    """A camera as creature_kit's: the direction from the creature to it, and its right and up. Azimuth 0 looks at the
    creature's front (it faces -Y), 90 at its left side (+X), 180 at its back; elevation raises the camera."""
    az, el = math.radians(azimuth), math.radians(elevation)
    d = np.array((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    right = np.array((math.cos(az), math.sin(az), 0.0))
    return d, right, _cross(d, right)


def _view(rig, azimuth, elevation):
    """The camera a sheet takes when none is given: the side (90, 4), or three-quarter from a little above (55, 15) for a
    creature over twice as wide as it is tall, whose legs hide behind each other from the side."""
    P = rig._points()[0]
    wide = np.ptp(P[:, 0]) > 2.0 * max(1e-9, np.ptp(P[:, 2]))
    return (55.0 if wide else 90.0) if azimuth is None else azimuth, (15.0 if wide else 4.0) if elevation is None else elevation


def _picks(clip, count, frames):
    """The samples a sheet shows: `count` spread evenly through the clip (a loop's last, its first again, left out), or
    those nearest the frames named."""
    n = len(clip.poses) - (1 if clip.loop else 0)
    if frames is not None:
        return sorted({min(len(clip.poses) - 1, max(0, int(round(f / clip.step)))) for f in frames})
    return sorted({int(round(i * (n - 1) / max(1, count - 1))) for i in range(min(count, n))})


def _line(img, a, b, colour, width):
    """Draw a line with round ends on an (h, w, 3) picture, its edge softened over one pixel. a, b: (x, y) in pixels, x to
    the right and y down; the same point twice draws a dot."""
    h, w = img.shape[:2]
    r = width / 2.0
    x0, x1 = max(0, int(min(a[0], b[0]) - r - 1)), min(w, int(max(a[0], b[0]) + r + 2))
    y0, y1 = max(0, int(min(a[1], b[1]) - r - 1)), min(h, int(max(a[1], b[1]) + r + 2))
    if x0 >= x1 or y0 >= y1:
        return
    X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    dx, dy = b[0] - a[0], b[1] - a[1]
    along = dx * dx + dy * dy
    t = np.clip(((X - a[0]) * dx + (Y - a[1]) * dy) / along, 0.0, 1.0) if along > 1e-12 else 0.0
    cover = np.clip(r + 0.5 - np.hypot(X - a[0] - t * dx, Y - a[1] - t * dy), 0.0, 1.0)[..., None]
    img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1.0 - cover) + np.asarray(colour, float) * cover


def _loop(img, points, colour, width):
    for a, b in zip(points, list(points[1:]) + [points[0]]):
        _line(img, a, b, colour, width)


def _ring(c, r, count):
    """`count` points round a circle of radius r pixels about c, for _loop."""
    return [(c[0] + r * math.cos(a), c[1] + r * math.sin(a)) for a in np.linspace(0.0, 2.0 * math.pi, count, endpoint=False)]


def _corners(lo, hi):
    return np.array([(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])


def _number(img, x, y, value, colour, scale=2):
    """Write a whole number on a picture in a 3 x 5 dot face, its top left corner at (x, y)."""
    for ch in str(int(value)):
        for k, bit in enumerate(_DIGITS[ch]):
            if bit == '1':
                img[y + (k // 3) * scale:y + (k // 3 + 1) * scale, x + (k % 3) * scale:x + (k % 3 + 1) * scale] = colour
        x += 4 * scale


def _hull2(P):
    """The outline of points in a plane: their convex hull, in order."""
    P = sorted(set(map(tuple, np.round(P, 6))))
    if len(P) < 3:
        return P
    turn2 = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    low, up = [], []
    for p in P:
        while len(low) >= 2 and turn2(low[-2], low[-1], p) <= 0:
            low.pop()
        low.append(p)
    for p in reversed(P):
        while len(up) >= 2 and turn2(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return low[:-1] + up[:-1]


def _png(path, img):
    """Save an (h, w, 3) picture of values 0..1 as an 8-bit PNG file (no library needed)."""
    a = (np.clip(img, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    h, w = a.shape[:2]
    rows = np.concatenate((np.zeros((h, 1), np.uint8), a.reshape(h, w * 3)), 1).tobytes()
    part = lambda tag, data: struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                           + part(b'IDAT', zlib.compress(rows, 6)) + part(b'IEND', b''))
    return str(path)


def _sheet(tiles, path, cols, ground):
    """Lay pictures of one size out in rows of `cols` (default: as many as keep the sheet under about 1,600 pixels wide, in
    rows of equal length) on a ground of one colour, 4 pixels apart, and save the sheet."""
    h, w = tiles[0].shape[:2]
    if cols is None:
        rows = -(-len(tiles) // max(1, min(len(tiles), 1600 // (w + 4))))
        cols = -(-len(tiles) // rows)
    rows = -(-len(tiles) // cols)
    out = np.empty((rows * (h + 4) + 4, cols * (w + 4) + 4, 3))
    out[:] = np.asarray(ground, float) * 0.6
    for i, t in enumerate(tiles):
        y, x = 4 + (i // cols) * (h + 4), 4 + (i % cols) * (w + 4)
        out[y:y + h, x:x + w] = t
    return _png(path, out)


def sticks(clip, path, count=8, azimuth=None, elevation=None, size=384, cols=None, frames=None):
    """The clip as stick figures on a sheet, from the rig alone: no mesh, no Blender, no other library. It is the picture of
    the clips made on the bare skeleton, where nothing else can be looked at, and it goes with the audit anywhere: a head
    bowed to the floor, a hand in a helmet and a foot that skims all show here.
    One cell a frame, its number in the corner, from one fixed camera that frames all the clip moves through: `count` frames
    spread evenly through the clip, or the `frames` named. Drawn in each: every bone as a line from its joint to its end,
    the creature's left side warm (orange), its right side cool (blue), its middle pale, the far bones first; a dot at each
    joint; the ground under the creature as an outline (one line, seen from the side); each sole as a ring, filled while it
    is within 0.15 studs of the floor and open while lifted, with a line dropped to the floor; and each keep-out volume
    (Rig.keep_out) as a green outline riding on its bone. A clip in the air is framed on the creature alone, with no floor.
    azimuth, elevation: the camera, as creature_kit's: azimuth 0 looks at the creature's front, 90 at its left side, 180 at
    its back; elevation raises it. Default the side (90, 4), or three-quarter (55, 15) for a creature over twice as wide as
    it is tall. size: the longer side of a cell in pixels. cols: cells a row (default: as many as keep the sheet under
    about 1,600 pixels wide, which is as wide as a picture is looked at without being shrunk). Returns the path."""
    rig = clip.rig
    azimuth, elevation = _view(rig, azimuth, elevation)
    d, right, up = _eye(azimuth, elevation)
    bones = [b for b in rig.order if rig.parent[b] is not None] or list(rig.order)
    picks = _picks(clip, count, frames)

    def placed(pose):
        W, P = rig.world(pose)
        return W, P, {b: (P[b], P[b] + W[b] @ (rig.tail[b] - rig.head[b])) for b in bones}
    lo, hi = np.full(3, 1e9), np.full(3, -1e9)
    for pose in clip.poses:  # the frame holds every sample, shown or not, and the pieces the skin must stay out of
        W, P, ends = placed(pose)
        for a, b in ends.values():
            lo, hi = np.minimum(lo, np.minimum(a, b)), np.maximum(hi, np.maximum(a, b))
        for K in rig.keeps.values():
            c = P[K['bone']] + W[K['bone']] @ (K['centre'] - rig.head[K['bone']])
            lo, hi = np.minimum(lo, c - K['reach']), np.maximum(hi, c + K['reach'])
    if not clip.air:
        lo[2] = min(lo[2], rig.floor)
    cx, cy = _corners(lo, hi) @ right, _corners(lo, hi) @ up
    wide, tall = max(1e-6, np.ptp(cx)) * 1.12, max(1e-6, np.ptp(cy)) * 1.12
    scale = size / max(wide, tall)
    w, h = max(48, int(round(wide * scale))), max(48, int(round(tall * scale)))
    mid = np.array(((cx.min() + cx.max()) / 2, (cy.min() + cy.max()) / 2))
    at = lambda p: (w / 2 + (p @ right - mid[0]) * scale, h / 2 - (p @ up - mid[1]) * scale)
    side = {}
    for b in bones:
        m = SIDE.search(b)
        x = rig.head[b][0]
        side[b] = (m.group(2) if m else 'L' if x > 0.02 else 'R' if x < -0.02 else 'C')
    ink = {'L': (0.98, 0.60, 0.22), 'R': (0.33, 0.66, 0.98), 'C': (0.88, 0.88, 0.84)}
    thick = max(2.0, size / 128.0)
    ground = [np.array((x, y, rig.floor)) for x, y in ((lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1]))]
    tiles = []
    for i in picks:
        pose = clip.poses[i]
        W, P, ends = placed(pose)
        img = np.empty((h, w, 3))
        img[:] = DARK
        if not clip.air:
            _loop(img, [at(p) for p in ground], (0.5, 0.52, 0.56), 1.5)
        skin = None
        for K in rig.keeps.values():
            skin = skin or rig.skin(pose)
            R, t = skin[K['bone']]
            if K['kind'] == 'sphere':
                ring = _ring(at(R @ K['centre'] + t), K['radius'] * scale, 48)
            else:
                pts = K['points'] if K['kind'] == 'points' else _corners(K['lo'], K['hi'])
                ring = _hull2(np.array([at(p) for p in pts @ R.T + t]))
            _loop(img, ring, (0.42, 0.86, 0.58), 1.5)
        for b in sorted(bones, key=lambda b: (ends[b][0] + ends[b][1]) @ d):
            _line(img, at(ends[b][0]), at(ends[b][1]), ink[side[b]], thick)
            _line(img, at(ends[b][0]), at(ends[b][0]), (1.0, 1.0, 1.0), thick * 0.9)
        for leg in () if clip.air else rig.legs:
            s = rig.sole(pose, leg)
            down = s[2] - rig.floor <= CONTACT
            c, r = at(s), thick * 1.6
            if not down:
                _line(img, c, at(np.array((s[0], s[1], rig.floor))), (0.5, 0.52, 0.56), 1.0)
            _loop(img, _ring(c, r, 16), (1.0, 1.0, 1.0), 1.2)
            if down:
                _line(img, c, c, (1.0, 1.0, 1.0), 2 * r)
        _number(img, 5, 5, i * clip.step, (0.9, 0.9, 0.9))
        tiles.append(img)
    return _sheet(tiles, str(Path(path).absolute()), cols, DARK)


# ----------------------------------------------------------------------------------------------------------------- Blender
class _Verts(np.ndarray):
    """A mesh's vertices that also carry its edges (`edges`: pairs of vertex numbers), so rig.bind(*skin_of(mesh)) passes both."""

    def __new__(cls, V, edges):
        made = np.asarray(V, float).view(cls)
        made.edges = edges
        return made

    def __array_finalize__(self, made):
        self.edges = getattr(made, 'edges', None)


def _world(ob):
    me = ob.data
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', V)
    m = np.array(ob.matrix_world)
    return V.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def skin_of(ob):
    """A skinned mesh object's rest vertices (world), weights and the weights' bone names, for Rig.bind: (V, W, names).
    The vertices also carry the mesh's edges (V.edges), which bind reads. Blender only."""
    me = ob.data
    names = [g.name for g in ob.vertex_groups]
    V = _world(ob)
    W = np.zeros((len(V), len(names)))
    for v in me.vertices:
        for g in v.groups:
            W[v.index, g.group] = g.weight
    total = W.sum(1, keepdims=True)
    W = W / np.where(total > 1e-9, total, 1.0)
    keep = [j for j in range(len(names)) if W[:, j].any()]
    E = np.empty(len(me.edges) * 2, dtype=np.int32)
    me.edges.foreach_get('vertices', E)
    return _Verts(V, E.reshape(-1, 2)), W[:, keep], [names[j] for j in keep]


def hull_of(ob):
    """A mesh object's vertices and face normals in world space, as it stands at rest, for a rigid piece built as its own
    object (a helmet's dome, a collar): rig.keep_out('Helmet', 'Chest', **cc.hull_of(dome)). With the normals the volume
    is the mesh's exact convex hull. {'points': (n, 3), 'normals': (m, 3)}. Blender only."""
    me = ob.data
    N = np.empty(len(me.polygons) * 3)
    me.polygons.foreach_get('normal', N)
    return {'points': _world(ob), 'normals': N.reshape(-1, 3) @ np.linalg.inv(np.array(ob.matrix_world)[:3, :3])}


def _clear(arm):
    for pb in arm.pose.bones:
        pb.location, pb.rotation_quaternion, pb.rotation_euler, pb.scale = (0, 0, 0), (1, 0, 0, 0), (0, 0, 0), (1, 1, 1)


def rest(arm):
    """Return a Blender armature to its rest pose: its action is taken off and every pose bone cleared. For after cc.hold
    or cc.use, before a sheet, a match or the bounds of the creature as built. cc.strip puts the armature back by itself,
    and the kit's export is not touched by a pose left on the armature (the FBX written under a clip matched the one
    written at rest to 0.0 studs). Blender only."""
    if arm.animation_data is not None:
        arm.animation_data.action = None
    _clear(arm)
    bpy.context.view_layer.update()


def hold(arm, pose, rig=None):
    """Hold one pose on a Blender armature, given in the clips' own turn convention, for a comparison with a reference
    that is drawn posed (a tail hooked to one side, one arm raised, a head turned: creature_kit.match and its sheets then
    see the pose) and for any render of one pose. The model stays symmetric and at rest in the file; the pose is how the
    picture is matched, not how the creature is built.
        cc.hold(arm, {'Tail1': (0, -90, 0), 'Arm_L': (0, 0, -30)})      # then ck.match(...), then cc.rest(arm)
    pose: {bone: (pitch, yaw, roll) or {'turn': ..., 'move': (x, y, z)}} measured from rest, as a shot's key (cc.mirror
    gives a second side), or a Pose (rig.stand's, or one of a clip's poses). A turn swings a bone about its own joint: to
    swing it about another, give it a move as well or give its child the turn back. rig: the armature's Rig when there
    is one (default: read from the armature). The armature's action is taken off, so the pose stays through renders;
    cc.rest(arm) returns it to rest and cc.use(arm, clip) puts a clip on it. Returns the Pose. Blender only."""
    rig = rig or Rig.read(arm)
    if not isinstance(pose, Pose):
        made = Pose()
        for b, v in pose.items():
            if b not in rig.head:
                raise ValueError(f'hold: no bone {b}')
            v = v if isinstance(v, dict) else {'turn': v}
            made.turn(b, *v.get('turn', (0, 0, 0))).shift(b, *v.get('move', (0, 0, 0)))
        pose = made
    rest(arm)
    world = np.array(arm.matrix_world.to_3x3())
    for b in arm.data.bones:
        R0 = world @ np.array(b.matrix_local.to_3x3())
        pb = arm.pose.bones[b.name]
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = quat(R0.T @ pose.rot.get(b.name, I3) @ R0)
        pb.location = R0.T @ pose.move.get(b.name, np.zeros(3))
    bpy.context.view_layer.update()
    return pose


def strip(clip, arm, objs, path, count=8, azimuth=None, elevation=None, size=384, mode='clay', cols=None, background=None,
          frames=None):
    """The clip on a sheet: `count` frames spread through it (or the `frames` named), one fixed camera, the floor drawn in,
    each cell's frame number in its corner. Judge contact, silhouette and arcs here before Studio. The camera frames what
    the creature moves through in the frames shown and each cell is cut to that, so the creature fills its cell (a clip
    in the air is framed on the creature alone, with no floor).
    size: the longer side of a cell in pixels. cols: cells a row (default: as many as keep the sheet under about 1,600
    pixels wide: a wider picture is shrunk when it is looked at, and its cells with it).
    azimuth, elevation: the camera, as creature_kit's (azimuth 0 looks at the creature's front, 90 at its left side);
    default the side (90, 4), or three-quarter (55, 15) for a creature over twice as wide as it is tall, whose legs hide
    behind each other from the side. Take a second strip from another side for a motion that runs toward the camera.
    mode: creature_kit.render's: 'clay' for form and contact, 'paint' for the painted creature. background: (r, g, b) from
    0 to 1 behind the creature; default dark, or pale where the creature as drawn is dark, so a black creature still reads.
    The armature is left as it was found: its action, its pose and the scene's frame and range are put back (cc.use is what
    sets a clip on it to stay, cc.rest what clears one). Returns the path. Blender only."""
    import creature_kit as ck
    path = str(Path(path).absolute())
    sc = bpy.context.scene
    objs = [objs] if isinstance(objs, bpy.types.Object) else list(objs)
    data = arm.animation_data
    was = (data.action if data else None, sc.frame_current, sc.frame_start, sc.frame_end, sc.render.fps, sc.render.fps_base,
           [(pb.location.copy(), pb.rotation_mode, pb.rotation_quaternion.copy(), pb.rotation_euler.copy(), pb.scale.copy())
            for pb in arm.pose.bones])
    azimuth, elevation = _view(clip.rig, azimuth, elevation)
    _, right, up = _eye(azimuth, elevation)
    picks = [i * clip.step for i in _picks(clip, count, frames)]
    folder = Path(path).parent
    folder.mkdir(parents=True, exist_ok=True)
    floor = me = None
    files = []

    def read(file):
        img = bpy.data.images.load(str(file))
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        return px.reshape(h, w, 4)[::-1]  # Blender's rows run bottom-up
    try:
        use(arm, clip)
        lo, hi = np.full(3, 1e9), np.full(3, -1e9)
        for f in picks:
            sc.frame_set(f)
            a, b = ck.bounds(objs)
            lo, hi = np.minimum(lo, a), np.maximum(hi, b)
        shown = list(objs)
        if not clip.air:  # a clip in the air is framed on the creature alone
            lo[2] = min(lo[2], clip.rig.floor)
            reach = float(max(hi - lo))
            c = (lo + hi) / 2
            z = clip.rig.floor - 0.004
            me = bpy.data.meshes.new('ClipFloor')
            me.from_pydata([(c[0] - reach, c[1] - reach, z), (c[0] + reach, c[1] - reach, z), (c[0] + reach, c[1] + reach, z),
                            (c[0] - reach, c[1] + reach, z)], [], [(0, 1, 2, 3)])
            floor = bpy.data.objects.new('ClipFloor', me)
            sc.collection.objects.link(floor)
            shown.append(floor)
        wide, tall = (max(1e-6, np.ptp(_corners(lo, hi) @ axis)) * 1.06 for axis in (right, up))
        span = max(wide, tall)  # studs across the square picture the camera takes: the box seen from it, and a margin
        hero = max(1e-6, float(hi[2] - lo[2])) * size / span  # render's own measure of scale: the box's height in pixels
        ground = background
        if ground is None:
            ground = DARK
            if mode not in ('clay', 'mask'):  # what the creature shows without its floor: dark things go on the pale ground
                sc.frame_set(picks[0])
                files.append(folder / '_strip_probe.png')
                px = read(ck.render(objs, str(files[-1]), azimuth, elevation, 128, mode, hero_px=hero * 128 / size, frame=(lo, hi)))
                seen = px[..., :3][px[..., 3] > 0.5]
                if len(seen) and float((seen @ np.array((0.2126, 0.7152, 0.0722), np.float32)).mean()) < 0.32:
                    ground = PALE
        w, h = max(48, int(round(size * wide / span))), max(48, int(round(size * tall / span)))
        x0, y0 = (size - w) // 2, (size - h) // 2
        tiles = []
        for i, f in enumerate(picks):
            sc.frame_set(f)
            files.append(folder / f'_strip_{i}.png')
            px = read(ck.render(shown, str(files[-1]), azimuth, elevation, size, mode, hero_px=hero, frame=(lo, hi)))
            img = px[..., :3] * px[..., 3:] + np.asarray(ground, np.float32) * (1.0 - px[..., 3:])
            img = np.array(img[y0:y0 + h, x0:x0 + w], float)
            _number(img, 5, 5, f, (0.1, 0.1, 0.1) if sum(ground) > 1.5 else (0.9, 0.9, 0.9))
            tiles.append(img)
        _sheet(tiles, path, cols, ground)
    finally:
        for q in files:
            Path(q).unlink(missing_ok=True)
        if floor is not None:
            bpy.data.objects.remove(floor)
            bpy.data.meshes.remove(me)
        if arm.animation_data is not None:
            arm.animation_data.action = was[0]
        for pb, (loc, order, q, e, s) in zip(arm.pose.bones, was[6]):
            pb.rotation_mode = order
            pb.location, pb.rotation_quaternion, pb.rotation_euler, pb.scale = loc, q, e, s
        sc.frame_start, sc.frame_end, sc.render.fps, sc.render.fps_base = was[2], was[3], was[4], was[5]
        sc.frame_set(was[1])
    return path
