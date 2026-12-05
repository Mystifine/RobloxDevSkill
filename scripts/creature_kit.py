"""Creatures, pets, monsters and custom humanoids built from code in Blender (references/rigs/creature-build.md). Blender 4.5+
(tested on 5.1), headless or through Blender MCP: `import sys; sys.path.insert(0, SCRIPTS); import creature_kit as ck`.

Space as roblox_rig and skin_kit: the floor at z = 0, the creature facing -Y, its left at +X, 1 unit = 1 stud.

    c = ck.Creature('Fox', hero_px=420)        # hero_px: the creature's height on screen at its closest usual view
    c.bone('Root', (0, 0, 0))                  # the skeleton first: each bone's head is its joint
    c.bone('Hips', (0, .9, 1.5), parent='Root'); c.bone('Chest', (0, -.6, 1.55), parent='Hips') ...
    c.cone('Torso', (0, .8, 1.5), (0, -.6, 1.6), .6, .55, bone=('Hips', 'Chest'), k=.2)   # soft masses: blended volumes
    c.ball('Head', (0, -1.4, 2.7), (.6, .65, .55), bone='Head', k=.15, look='Fur')
    c.tube('LegF_L', [hip, knee, ankle], [.3, .22, .18], bone=['LegF1_L', 'LegF2_L'], into='Torso', mirror=True)
    c.ball('Socket_L', ..., op='cut', mirror=True)           # carve what exists so far
    c.piece('Horn_L', ck.horn(...), bone='Head', look='Horn', mirror=True)   # thin or sharp parts: their own closed mesh
    c.piece('Eye_L', ck.ball(c.hit((.3, -4, 2.8), (0, 1, 0)), .12), bone='Head', look='Eye', mirror=True)   # seated on the skin
    draft = c.build(draft=True)                # a few seconds, while shaping; read draft['notes'] every time
    built = c.build(poses=clip_poses)          # the final mesh at its detail floor: {'mesh', 'armature', 'tris', 'floor', 'notes'}
    ck.sheet([built['mesh']], 'review.png')    # front, side, quarter and rear in one picture
    ck.check(built['mesh'], built['armature']) # the gate: {'ok', 'errors', 'warnings', ...}
    ck.export(built['mesh'], built['armature'], 'Fox.fbx')                    # the upload route (after creature_paint.paint)
    ck.bundle(built['mesh'], built['armature'], 'Fox.creature.json', maps)    # the no-upload Studio preview (creature_studio.py)

Blended volumes (the body): ball (an ellipsoid), cone (a round cone: a capsule whose ends differ; `section` squashes it), box
(rounded), tube (a chain of cones through points). Each melts into what was added before it within its blend radius `k` (studs), or
with op='cut' carves it, or with op='paint' only colours what lies inside it (creature_paint). `into=` names the volumes it may
melt into: two parts closer than k/3 web together otherwise, and build notes parts that are fused. The body is meshed dense
(surface nets on a grid of `voxel` studs, each vertex then moved onto the true surface), so a volume thinner than about 3 voxels
comes out ragged: build ears, fins, horns, claws and teeth as pieces (tube, horn, ball, leaf, lathe, dome, web, block,
joined); a blocky creature is pieces alone. A rigid part with a material of its own (glass, a glow) is a shell.

Weights come from the volumes: a vertex belongs to the volumes it lies on, and the weights spread along the surface across about
`skin` x the owning volume's thickness, so a joint blends as wide as the limb is thick. A volume given several bones (a spine, a
tail) is shared along them, changing over at each joint. Pieces are bound whole to their one bone, or along a chain of bones.

Triangles follow what a player can see: build() reduces the dense body to its detail floor, the fewest triangles within tol_px
(1 pixel) of the true surface at hero size at rest and pose_px (3) in every pose given (default: every joint bent 35 degrees
each way; pass the clips' poses, creature_clips.Clip.bends), never past `cap` (19,000) with the pieces. More triangles than the
floor add nothing visible: detail comes from more forms, never from a higher count.
"""
import base64
import json
import math
import os
import re
import shutil
import subprocess
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

BIG = 1e9
SIDE = re.compile(r'_([A-Za-z]?)([LR])(\d*)$')  # Ear_L, Leg_FL, Wing_L2: the forms a mirror swaps


def hero_px(height, distance, screen=1080, fov=70.0):
    """How tall a creature `height` studs high stands on screen, in pixels, seen from `distance` studs: the hero_px to build
    it for. Take the closest view the game usually gives (a pet beside its owner at 10 studs, a boss a player fights from
    30); a creature that fills the view is `screen` tall, and nothing is taller. screen: the view's height in pixels;
    fov: the camera's vertical field of view in degrees (Roblox's default is 70)."""
    return int(round(min(float(screen), height * screen / (2.0 * math.tan(math.radians(fov) / 2.0) * distance))))


def _file(path):
    """A file to write, as an absolute path whose folder exists: Blender resolves a relative one against its own folder."""
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def flip(name):
    """The mirrored twin's name: Ear_L -> Ear_R, Leg_FL -> Leg_FR, Wing_L2 -> Wing_R2; a centre name stays."""
    return SIDE.sub(lambda m: f"_{m.group(1)}{'R' if m.group(2) == 'L' else 'L'}{m.group(3)}", name) if name else name


def sided(name):
    """Whether a name carries a side a mirror can swap (Ear_L, Leg_FR, Wing_L2)."""
    return bool(name and SIDE.search(name))


def _len(v):
    return np.sqrt((v * v).sum(-1))


def _rot(euler_deg):
    rx, ry, rz = (math.radians(a) for a in euler_deg)
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Z @ Y @ X


def smin(a, b, k):
    """Smooth union: the two surfaces meet in a fillet about k wide (cubic, so shading stays smooth across it)."""
    if k <= 0:
        return np.minimum(a, b)
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * h * k * (1.0 / 6.0)


def smax(a, b, k):
    """Smooth intersection, as smin is a smooth union: what a cut leaves, its rim rounded about k wide."""
    return -smin(-a, -b, k)


def fillet(f, d, g, k):
    """A volume (distance d) joined to the body so far (f), its fillet shaped by `g` alone: the distance to the volumes it
    melts into. Everything else it meets with a hard edge, so two limbs that pass close do not web together."""
    if k <= 0:
        return np.minimum(f, d)
    h = np.maximum(k - np.abs(g - d), 0.0) / k
    # the fillet itself lies within k/6 of the two it joins; past that it fades out by k/2, or every surface that happens
    # to be as far from the one as from the other would swell
    w = np.clip((0.5 * k - np.minimum(g, d)) / (k / 3.0), 0.0, 1.0)
    return np.minimum(f, d) - h * h * h * (w * w * (3.0 - 2.0 * w)) * k * (1.0 / 6.0)


class Volume:
    """One blended volume of the body."""

    def __init__(self, name, kind, op='add', k=0.1, bone=None, look=None, soft=1.0, feather=0.0, on=None, texels=1.0, into=None,
                 facing=None, **p):
        """op: 'add' (melts into the body within k studs; k=0 joins with a hard edge), 'cut' (carves what was built before it,
        its rim rounded by k: the weights, the looks and a later volume's into= see what the cut left, so a limb may stand in
        the space cut away) or 'paint' (colours what lies inside it and leaves the shape alone). bone: one name, or several
        (root first) that share the volume along them. look: an added volume's colour (default 'Body'), a cut's (default:
        what it cut into) or a paint's.
        soft: a factor on the skin's blend width over this volume (0: rigid). feather: a paint's soft edge in studs.
        on: the look, or the list of looks, a paint may cover (default all). facing: a direction (x, y, z); the paint then covers only the surface
        that looks that way, within about 80 degrees: the front of a thin piece and not its back (an ear's inside, one side
        of a wing or a fin), the underside of a body (0, 0, -1). texels: this volume's share of the map against the rest (a face 1.5).
        into: the earlier volume, or the tuple of them, an added one melts into (default: everything built so far). Name
        them when another part passes within k of this one and must stay apart: two thighs into the hips, an arm into the
        chest, an ear into the head. A mirrored volume's twin melts into the twins of those named (Leg_L into Hip_L, Leg_R
        into Hip_R); a centre volume that joins both sides names both."""
        self.name, self.kind, self.op, self.k, self.soft, self.p = name, kind, op, float(k), float(soft), p
        self.texels = float(texels)
        self.look = look or ('Body' if op == 'add' else None)
        self.feather, self.on = float(feather), (on,) if isinstance(on, str) else on
        if facing is not None and (op != 'paint' or not any(facing)):
            raise ValueError(f'volume {name}: facing is a direction (x, y, z) for a paint (op=\'paint\')')
        self.facing = None if facing is None else tuple(float(x) / math.sqrt(sum(y * y for y in facing)) for x in facing)
        self.into = (into,) if isinstance(into, str) else (tuple(into) if into else None)
        self.bones = (bone,) if isinstance(bone, str) else tuple(bone or ())

    def mirrored(self):
        """This volume's twin across the middle plane, with every name's side swapped."""
        p = dict(self.p)
        for key in ('c', 'a', 'b', 'up'):
            if key in p:
                v = list(p[key])
                v[0] = -v[0]
                p[key] = tuple(v)
        if 'rot' in p:
            rx, ry, rz = p['rot']
            p['rot'] = (rx, -ry, -rz)
        return Volume(flip(self.name), self.kind, self.op, self.k, tuple(flip(b) for b in self.bones), self.look, self.soft, self.feather, self.on,
                      self.texels, tuple(flip(n) for n in self.into) if self.into else None,
                      (-self.facing[0], self.facing[1], self.facing[2]) if self.facing else None, **p)

    def radius(self):
        """Its thinnest half thickness, in studs (what must span 1.5 voxels to mesh cleanly)."""
        p = self.p
        if self.kind == 'ball':
            return float(np.min(np.array(p['r'], float) * np.ones(3)))
        if self.kind == 'cone':
            return min(p['ra'], p['rb']) * min(p.get('section', (1, 1)))
        return float(np.min(p['half']))

    def size(self):
        """The radius its weights spread by: its typical thickness, not its thinnest tip."""
        p = self.p
        if self.kind == 'ball':
            r = np.sort(np.array(p['r'], float) * np.ones(3))
            return float(r[1])
        if self.kind == 'cone':
            return 0.5 * (p['ra'] + p['rb']) * min(p.get('section', (1, 1)))
        return float(np.sort(np.array(p['half'], float))[1])

    def aabb(self):
        """Its box in studs: (lo, hi)."""
        p = self.p
        if self.kind == 'ball':
            c, r = np.array(p['c'], float), np.array(p['r'], float) * np.ones(3)
            r = _len(_rot(p['rot']) * r) if 'rot' in p else r  # a turned ellipsoid's own extent, not its widest radius each way
            return c - r, c + r
        if self.kind == 'cone':
            a, b = np.array(p['a'], float), np.array(p['b'], float)
            r = max(p['ra'], p['rb']) * max(p.get('section', (1, 1)))
            return np.minimum(a, b) - r, np.maximum(a, b) + r
        c, h = np.array(p['c'], float), np.array(p['half'], float)
        r = np.abs(_rot(p['rot'])) @ h if 'rot' in p else h
        return c - r, c + r

    def sdf(self, P):
        """Its signed distance at each point of P (n x 3), in studs: under 0 inside."""
        p = self.p
        if self.kind == 'ball':
            c, r = np.array(p['c'], float), np.array(p['r'], float) * np.ones(3)
            q = P - c
            if 'rot' in p:
                q = q @ _rot(p['rot'])
            k0 = _len(q / r)
            k1 = _len(q / (r * r))
            return np.where(k1 > 1e-12, k0 * (k0 - 1.0) / np.maximum(k1, 1e-12), -r.min())
        if self.kind == 'cone':
            a, b, r1, r2 = np.array(p['a'], float), np.array(p['b'], float), float(p['ra']), float(p['rb'])
            q, s = P, 1.0
            if 'section' in p:  # squash the round section: (across, along `up`)
                ax = (b - a) / max(np.linalg.norm(b - a), 1e-9)
                up = np.array(p.get('up', (0, 0, 1)), float)
                up = up - ax * (up @ ax)
                if np.linalg.norm(up) < 1e-6:
                    up = np.array((0, 1, 0), float) - ax * ax[1]
                up /= np.linalg.norm(up)
                side = np.cross(ax, up)
                fs, fu = p['section']
                rel = P - a
                q = a + np.outer(rel @ ax, ax) + np.outer((rel @ side) / fs, side) + np.outer((rel @ up) / fu, up)
                s = min(fs, fu)
            ba = b - a
            l2 = float(ba @ ba)
            rr = r1 - r2
            if l2 < 1e-12 or abs(rr) >= math.sqrt(l2):
                c, r = (a, r1) if r1 >= r2 else (b, r2)
                return (_len(q - c) - r) * s
            a2 = l2 - rr * rr
            il2 = 1.0 / l2
            pa = q - a
            y = pa @ ba
            z = y - l2
            w = pa * l2 - np.outer(y, ba)
            x2 = (w * w).sum(-1)
            y2 = y * y * l2
            z2 = z * z * l2
            kk = np.sign(rr) * rr * rr * x2
            d = np.where(np.sign(z) * a2 * z2 > kk, np.sqrt(x2 + z2) * il2 - r2,
                         np.where(np.sign(y) * a2 * y2 < kk, np.sqrt(x2 + y2) * il2 - r1,
                                  (np.sqrt(x2 * a2 * il2) + y * rr) * il2 - r1))
            return d * s
        c, h, rd = np.array(p['c'], float), np.array(p['half'], float), float(p.get('round', 0.05))
        q = P - c
        if 'rot' in p:
            q = q @ _rot(p['rot'])
        q = np.abs(q) - (h - rd)
        return _len(np.maximum(q, 0)) + np.minimum(q.max(-1), 0) - rd


_CORNERS = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
_EDGES = [(a, b) for a in range(8) for b in range(a + 1, 8) if sum(abs(_CORNERS[a][i] - _CORNERS[b][i]) for i in range(3)) == 1]


def _sheets():
    """For each of a cell's 256 patterns of corners inside the body: which sheet of surface each of its 12 edges belongs to
    (-1: the surface does not cross it), and how many sheets there are. Two crossed edges of one face of the cell belong to
    one sheet; on a face with all four edges crossed (two inside corners on its diagonal) each inside corner keeps its own
    two, so two bodies that nearly touch stay two."""
    where = {e: i for i, e in enumerate(_EDGES)}
    faces = []
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        for side in (0, 1):
            ring = []
            for du, dv in ((0, 0), (1, 0), (1, 1), (0, 1)):
                c = [0, 0, 0]
                c[axis], c[u], c[v] = side, du, dv
                ring.append(_CORNERS.index(tuple(c)))
            faces.append(ring)
    table, count = -np.ones((256, 12), dtype=np.int8), np.zeros(256, dtype=np.int8)
    for code in range(1, 255):
        inside = [(code >> i) & 1 for i in range(8)]
        link = {i: set() for i, (x, y) in enumerate(_EDGES) if inside[x] != inside[y]}
        for ring in faces:
            sides = [where[tuple(sorted((ring[i], ring[(i + 1) % 4])))] for i in range(4)]  # side i joins corners i and i + 1
            crossed = [e for e in sides if e in link]
            if len(crossed) == 2:
                pairs = [crossed]
            elif len(crossed) == 4:
                pairs = [(sides[i - 1], sides[i]) for i in range(4) if inside[ring[i]]]
            else:
                pairs = []
            for x, y in pairs:
                link[x].add(y)
                link[y].add(x)
        for start in sorted(link):
            if table[code, start] >= 0:
                continue
            todo = [start]
            while todo:
                e = todo.pop()
                if table[code, e] < 0:
                    table[code, e] = count[code]
                    todo += list(link[e])
            count[code] += 1
    return table, count


_SHEET, _SHEETS = _sheets()


def surface_nets(F, lo, voxel):
    """Surface nets: a vertex in every cell the surface crosses, a quad across every grid edge it crosses. A cell two sheets
    of surface pass through (two bodies within a voxel of each other) gets a vertex for each, so the mesh closes around
    each body and no edge carries four faces."""
    nx, ny, nz = F.shape
    inside = F < 0

    def cell(o):
        return F[o[0]:nx - 1 + o[0], o[1]:ny - 1 + o[1], o[2]:nz - 1 + o[2]]

    count = sum(inside[o[0]:nx - 1 + o[0], o[1]:ny - 1 + o[1], o[2]:nz - 1 + o[2]].astype(np.int8) for o in _CORNERS)
    active = (count > 0) & (count < 8)
    acc = np.zeros(active.shape + (3,), dtype=np.float64)
    cnt = np.zeros(active.shape, dtype=np.int32)
    for a, b in _EDGES:
        oa, ob = _CORNERS[a], _CORNERS[b]
        fa, fb = cell(oa), cell(ob)
        cross = (fa < 0) != (fb < 0)
        t = np.where(cross, fa / np.where(cross, fa - fb, 1.0), 0.0)
        for i in range(3):
            acc[..., i] += np.where(cross, oa[i] + (ob[i] - oa[i]) * t, 0.0)
        cnt += cross
    idx = -np.ones(active.shape, dtype=np.int64)
    ci = np.argwhere(active)
    idx[active] = np.arange(len(ci))
    verts = lo + voxel * (ci + acc[active] / np.maximum(cnt[active], 1)[:, None])
    # the cells more than one sheet passes through: a vertex for each sheet, in the middle of its own crossings
    code = np.zeros(len(ci), dtype=np.int64)
    for i, o in enumerate(_CORNERS):
        code |= inside[ci[:, 0] + o[0], ci[:, 1] + o[1], ci[:, 2] + o[2]].astype(np.int64) << i
    split, more = {}, []  # (axis, the crossed edge's grid point) -> (the cell's place in the quad, its vertex)
    for r in np.nonzero(_SHEETS[code] > 1)[0].tolist():
        c = ci[r]
        f = [float(F[c[0] + o[0], c[1] + o[1], c[2] + o[2]]) for o in _CORNERS]
        mine = {}
        for e, (x, y) in enumerate(_EDGES):
            sheet = int(_SHEET[code[r], e])
            if sheet >= 0:
                ox, oy = np.array(_CORNERS[x], float), np.array(_CORNERS[y], float)
                mine.setdefault(sheet, []).append((e, ox + (oy - ox) * f[x] / (f[x] - f[y])))
        for sheet, crossings in mine.items():
            at = lo + voxel * (c + np.mean([q for _, q in crossings], axis=0))
            if sheet == 0:
                verts[r] = at
                continue
            more.append(at)
            for e, _ in crossings:
                x, y = _EDGES[e]
                axis = next(i for i in range(3) if _CORNERS[x][i] != _CORNERS[y][i])
                u, v = (axis + 1) % 3, (axis + 2) % 3
                g = [int(c[0]), int(c[1]), int(c[2])]
                g[u] += _CORNERS[x][u]
                g[v] += _CORNERS[x][v]
                split.setdefault(axis, []).append((tuple(g), {(1, 1): 0, (0, 1): 1, (0, 0): 2, (1, 0): 3}[(_CORNERS[x][u], _CORNERS[x][v])],
                                                   len(verts) + len(more) - 1))
    if more:
        verts = np.vstack([verts, np.array(more)])
    quads = []
    for axis in range(3):
        o = [0, 0, 0]
        o[axis] = 1
        f0 = F[:nx - o[0], :ny - o[1], :nz - o[2]]
        f1 = F[o[0]:, o[1]:, o[2]:]
        cross = (f0 < 0) != (f1 < 0)
        e = np.argwhere(cross)
        u, v = (axis + 1) % 3, (axis + 2) % 3
        ok = (e[:, u] > 0) & (e[:, v] > 0) & (e[:, u] < F.shape[u] - 1) & (e[:, v] < F.shape[v] - 1)
        e = e[ok]
        inner = f0[cross][ok] < 0

        def at(du, dv):
            c = e.copy()
            c[:, u] -= du
            c[:, v] -= dv
            return idx[c[:, 0], c[:, 1], c[:, 2]]

        q = np.stack([at(1, 1), at(0, 1), at(0, 0), at(1, 0)], -1)
        if axis in split:
            keys = np.ravel_multi_index(e.T, f0.shape)  # in rising order, as argwhere lists them
            for g, place, vertex in split[axis]:
                key = np.ravel_multi_index(g, f0.shape)
                row = int(np.searchsorted(keys, key))
                if row < len(keys) and keys[row] == key:
                    q[row, place] = vertex
        q[inner] = q[inner][:, ::-1]
        quads.append(q)
    quads = np.concatenate(quads)
    quads = quads[(quads >= 0).all(-1)]
    if len(quads) and volume(verts, quads) < 0:  # wound inward: Blender draws both sides and hides it, Roblox draws only the front
        quads = quads[:, ::-1]
    return verts, quads


def volume(V, F):
    """The volume a mesh encloses, signed: positive when its faces are wound outward (counterclockwise seen from outside).
    F: triangles (n, 3) or quads (n, 4)."""
    V = np.asarray(V, float)
    F = np.asarray(F)
    T = F if F.shape[1] == 3 else np.concatenate([F[:, (0, 1, 2)], F[:, (0, 2, 3)]])
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    return float(np.einsum('ij,ij->i', a, np.cross(b, c)).sum() / 6.0)


def islands(T, count):
    """Which connected part each of `count` vertices belongs to (a label a part), from the triangles."""
    label = np.arange(count)
    while True:
        low = label[T].min(1)
        new = label.copy()
        for k in range(3):
            np.minimum.at(new, T[:, k], low)
        new = new[new]  # jump to the label's own label: long chains settle in a few rounds
        if (new == label).all():
            return label
        label = new


def inside_out(ob):
    """The mesh's connected parts that are wound inward: [(triangles, volume)]. A closed part encloses a positive volume."""
    me = ob.data
    me.calc_loop_triangles()
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', V)
    V = V.reshape(-1, 3)
    T = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get('vertices', T)
    T = T.reshape(-1, 3)
    if not len(T):
        return []
    label = islands(T, len(V))[T[:, 0]]
    out = []
    for part in np.unique(label):
        tri = T[label == part]
        v = volume(V, tri)
        if v < -1e-9:
            out.append((int(len(tri)), round(v, 5)))
    return out


class Creature:
    """One creature: its bones, the blended volumes of its body, its pieces and shells, and the build that turns them
    into a skinned mesh (the module's docstring walks through one)."""

    def __init__(self, name, hero_px=400, tol_px=1.0, pose_px=3.0, skin=0.6):
        """hero_px: the creature's height on screen at its closest usual view. tol_px: how far the mesh may stray from the true
        shape there (1 px showed no difference from the dense body at 3x zoom; 1.5 px showed facets in the shading), pose_px
        with the joints bent. skin: a joint's blend width over the limb's thickness."""
        self.name, self.hero_px, self.tol_px, self.pose_px, self.skin = name, hero_px, tol_px, pose_px, skin
        self.bones = {}    # name -> {'head', 'tail', 'parent', 'deform'}
        self.volumes = []  # in build order
        self.tubes = {}    # a tube's name -> its segments' names
        self.pieces = []   # {'name', 'mesh', 'bones', 'look', 'smooth', 'blend', 'floating'}
        self.shells = []   # {'name', 'mesh', 'bone', 'color', 'alpha', 'material', 'smooth'}
        self.notes = []

    # ------------------------------------------------------------------------------------------------------------ skeleton
    def bone(self, name, head, tail=None, parent=None, deform=True, mirror=False):
        """A bone whose head is its joint. tail: where it points (default its first child's joint, or on from its parent)."""
        if name in self.bones:
            raise ValueError(f'bone {name} is defined twice')
        if parent is not None and parent not in self.bones:
            raise ValueError(f'bone {name}: parent {parent} is not defined yet')
        self.bones[name] = {'head': Vector(head), 'tail': Vector(tail) if tail is not None else None, 'parent': parent, 'deform': deform}
        if mirror:
            if not sided(name):
                raise ValueError(f'bone {name}: mirror needs a side in the name (Ear_L, Leg_FL, Wing_L2)')
            m = lambda v: Vector((-v[0], v[1], v[2]))
            self.bone(flip(name), m(head), m(tail) if tail is not None else None, flip(parent), deform)
        return name

    def _tails(self):
        kids = {}
        for n, b in self.bones.items():
            kids.setdefault(b['parent'], []).append(n)
        out = {}
        for n, b in self.bones.items():
            t = b['tail']
            if t is None and kids.get(n):
                t = self.bones[kids[n][0]]['head']
            if t is None or (t - b['head']).length < 0.04:
                par = self.bones.get(b['parent'])
                d = (b['head'] - par['head']) if par and (b['head'] - par['head']).length > 1e-4 else Vector((0, 0, 1))
                t = b['head'] + d.normalized() * max(0.12, 0.35 * d.length)
            out[n] = t
        return out

    def _hops(self):
        """Bone-graph distance for every pair within 2 joints of each other."""
        near = {n: {n: 0} for n in self.bones}
        for n, b in self.bones.items():
            if b['parent']:
                near[n][b['parent']] = 1
                near[b['parent']][n] = 1
        return near

    # -------------------------------------------------------------------------------------------------------------- volumes
    def _add(self, v, mirror):
        for b in v.bones:
            if b not in self.bones:
                raise ValueError(f'volume {v.name}: bone {b} is not defined')
        if v.op not in ('add', 'cut', 'paint'):
            raise ValueError(f"volume {v.name}: op is 'add', 'cut' or 'paint'")
        if v.op == 'add' and not v.bones:
            raise ValueError(f'volume {v.name}: an added volume needs a bone')
        if v.op == 'paint' and not v.look:
            raise ValueError(f'volume {v.name}: a paint needs a look')
        if v.into:
            if v.op != 'add':
                raise ValueError(f'volume {v.name}: only an added volume takes into=')
            v.into = tuple(part for n in v.into for part in self.tubes.get(n, (n,)))  # a tube's name stands for its segments
            known = {u.name for u in self.volumes if u.op == 'add'}
            for n in v.into:
                if n not in known:
                    raise ValueError(f'volume {v.name}: into={n!r} is not an added volume built before it '
                                     f'(built so far: {", ".join(sorted(known | set(self.tubes))) or "none"})')
        self.volumes.append(v)
        if mirror:
            if not sided(v.name):
                raise ValueError(f'volume {v.name}: mirror needs a side in the name (Ear_L, Leg_FL)')
            self._add(v.mirrored(), False)
        return v

    def ball(self, name, c, r, rot=None, mirror=False, **kw):
        """An ellipsoid: centre c, radius r (a number or (x, y, z)). rot: (x, y, z) degrees, turned about the X axis, then
        Y, then Z, each counterclockwise seen from that axis's positive end: rot=(0, 0, 30) swings the +X end toward +Y (the
        creature's back), (0, 20, 0) dips the +X end. A mirrored ball mirrors its turn. Takes op=, k=, bone=, look=, into=
        and the rest as any volume (see Volume)."""
        p = {'c': tuple(c), 'r': r}
        if rot:
            p['rot'] = tuple(rot)
        return self._add(Volume(name, 'ball', **kw, **p), mirror)

    def cone(self, name, a, b, ra, rb, section=None, up=None, mirror=False, **kw):
        """A round cone from a (radius ra) to b (radius rb), its ends rounded: a capsule when the radii are equal.
        section=(across, along up): factors on its round section's two widths, the second along `up` (default (0, 0, 1); for
        an upright cone give up=(0, 1, 0), and the second factor is then its depth front to back)."""
        p = {'a': tuple(a), 'b': tuple(b), 'ra': ra, 'rb': rb}
        if section:
            p['section'] = tuple(section)
            p['up'] = tuple(up or (0, 0, 1))
        return self._add(Volume(name, 'cone', **kw, **p), mirror)

    def box(self, name, c, half, round=0.05, rot=None, mirror=False, **kw):
        """A box volume: centre c, half sizes (x, y, z) measured to its faces, its edges rounded by `round` studs inside
        that size (0: sharp), rot as ball's (a mirrored box mirrors its turn). As any volume it takes op= ('add', 'cut',
        'paint'), k=, bone=, look=. A cut box whose top lies on the floor gives a body a flat underside and level soles."""
        p = {'c': tuple(c), 'half': tuple(half), 'round': round}
        if rot:
            p['rot'] = tuple(rot)
        return self._add(Volume(name, 'box', **kw, **p), mirror)

    def tube(self, name, points, radii, bone=None, k=0.1, inner=None, into=None, mirror=False, **kw):
        """Round cones through `points` with `radii`: a neck, a tail, a limb. bone: one name, or one for each segment.
        k blends the first segment into the body; `inner` blends the segments into each other (default a third of the thinnest).
        into: the volumes the first segment melts into; each later segment then melts into the one before it only.
        The segments are named Tail1, Tail2 (Arm1_L, Arm2_L); a later volume's into= takes the tube's own name for all of them.
        Takes op=, look=, soft= as any volume: with op='cut' it carves a groove or the line of an open mouth."""
        n = len(points) - 1
        bones = [bone] * n if isinstance(bone, str) or bone is None else list(bone)
        if len(bones) != n:
            raise ValueError(f'tube {name}: {n} segments need {n} bones (or one name)')
        inner = min(radii) / 3 if inner is None else inner
        out = []
        for i in range(n):
            part = f'{name}{i + 1}' if not sided(name) else SIDE.sub(lambda m: f'{i + 1}{m.group(0)}', name)
            out.append(self._add(Volume(part, 'cone', k=k if i == 0 else inner, bone=bones[i], a=tuple(points[i]), b=tuple(points[i + 1]),
                                        ra=radii[i], rb=radii[i + 1], into=(into if i == 0 else out[-1].name) if into else None, **kw), mirror))
        self.tubes[name] = tuple(o.name for o in out)
        if mirror:
            self.tubes[flip(name)] = tuple(flip(o.name) for o in out)
        return out

    def piece(self, name, t, bone, look='Body', smooth=True, mirror=False, blend=None, floating=False, texels=1.0):
        """A closed mesh of its own (a bmesh in world space, freed by build): a horn, claw, tooth, ear, eye, fin, plate, or the
        box of a blocky body. bone: one name binds it whole; several (a chain, root first) share it along them, changing over
        at each joint across `blend` studs (default half a bone's length): a thin tail, a tentacle, a wing's membrane.
        bone='skin': each connected part of the mesh follows the body's skin where it is rooted, taking the body's weights
        at the middle of what it sinks under the skin: tufts, warts, scales, spikes and spots on a body that bends under them (bound to one bone or
        along a chain they slide against it: tufts on a 2-bone body were up to 0.48 of a weight off the skin under them).
        smooth: True, False (faceted) or an angle in degrees past which edges are sharp. floating: it is meant to hang clear
        (build notes a piece that reaches neither the body nor another piece: one that sits on another piece, a shin on a
        thigh, is attached). texels: its share of the map against the rest (an eye 2.5; under 1 for many small plain parts,
        which otherwise crowd the map)."""
        bones = (bone,) if isinstance(bone, str) else tuple(bone)
        for b in bones:
            if b not in self.bones and bones != ('skin',):
                raise ValueError(f'piece {name}: bone {b} is not defined')
        self.pieces.append({'name': name, 'mesh': t, 'bones': bones, 'look': look, 'smooth': smooth, 'blend': blend, 'floating': floating,
                            'texels': texels})
        if mirror:
            if not sided(name):
                raise ValueError(f'piece {name}: mirror needs a side in the name')
            m = t.copy()
            bmesh.ops.scale(m, vec=(-1, 1, 1), verts=m.verts[:])
            bmesh.ops.reverse_faces(m, faces=m.faces[:])
            self.pieces.append({'name': flip(name), 'mesh': m, 'bones': tuple(flip(b) for b in bones), 'look': look, 'smooth': smooth,
                                'blend': blend, 'floating': floating, 'texels': texels})

    def shell(self, name, t, bone, color='#C6E2CD', alpha=0.35, material='Glass', smooth=True, mirror=False):
        """A rigid part of its own, for what cannot share the skin's mesh or its one opaque material: a glass dome, a visor,
        a lantern's pane, a bubble, a glowing orb. t: a mesh (a bmesh in world space, freed by build), closed or open like a
        dome cut off at its collar (Studio draws both sides of it), that rides whole on one bone. color and alpha: how it
        is drawn here and in Studio (alpha 1 is opaque; Studio's Transparency is
        1 - alpha). material: its Roblox material's name ('Glass', 'Neon', 'ForceField', 'SmoothPlastic').
        build returns each as its own object in 'shells'. Pass [mesh] + shells to sheet, render, match, beside and the
        clips' strips: clay draws a shell see-through, the outline counts it, and the colours seen through it are the mix
        a see-through thing shows. It is no part of the skinned mesh: check and the triangle cap do not count it, export
        writes it to its own FBX, and bundle carries it for the Studio preview, which holds it on its bone."""
        if bone not in self.bones:
            raise ValueError(f'shell {name}: bone {bone} is not defined')
        if not 0.0 < alpha <= 1.0:
            raise ValueError(f'shell {name}: alpha runs from just over 0 (nearly unseen) to 1 (opaque)')
        self.shells.append({'name': name, 'mesh': t, 'bone': bone, 'color': color, 'alpha': float(alpha), 'material': material,
                            'smooth': smooth})
        if mirror:
            if not sided(name):
                raise ValueError(f'shell {name}: mirror needs a side in the name')
            m = t.copy()
            bmesh.ops.scale(m, vec=(-1, 1, 1), verts=m.verts[:])
            bmesh.ops.reverse_faces(m, faces=m.faces[:])
            self.shells.append({'name': flip(name), 'mesh': m, 'bone': flip(bone), 'color': color, 'alpha': float(alpha),
                                'material': material, 'smooth': smooth})

    def _shells(self, arm):
        """Each shell as its own object, following its bone."""
        out = []
        for q in self.shells:
            t = q['mesh']
            bmesh.ops.triangulate(t, faces=t.faces[:], quad_method='BEAUTY', ngon_method='BEAUTY')
            if any(e.is_boundary for e in t.edges):  # open: the volume it encloses says nothing of its winding
                bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
            elif t.calc_volume(signed=True) < 0:
                bmesh.ops.reverse_faces(t, faces=t.faces[:])
            me = bpy.data.meshes.new(f"{self.name}_{q['name']}")
            t.to_mesh(me)
            t.free()
            for f in me.polygons:
                f.use_smooth = bool(q['smooth'])
            mat = bpy.data.materials.new('M_' + me.name)
            r, g, b = (int(q['color'][i:i + 2], 16) / 255 for i in (1, 3, 5))
            mat.diffuse_color = (r ** 2.2, g ** 2.2, b ** 2.2, q['alpha'])
            me.materials.append(mat)
            ob = bpy.data.objects.new(me.name, me)
            bpy.context.scene.collection.objects.link(ob)
            ob.vertex_groups.new(name=q['bone']).add(list(range(len(me.vertices))), 1.0, 'REPLACE')
            ob.modifiers.new('Armature', 'ARMATURE').object = arm
            ob.parent = arm
            ob['shell'] = json.dumps({'name': q['name'], 'bone': q['bone'], 'color': q['color'], 'alpha': q['alpha'], 'material': q['material']})
            out.append(ob)
        self.shells = []
        return out

    def tol(self):
        """The tolerance in studs: tol_px pixels at hero size (stud_px(), from the creature's height so far)."""
        return self.tol_px * self.stud_px()

    def sides(self, r, least=5, most=48):
        """How many sides a round section of radius r needs to stay within the tolerance."""
        t = min(self.tol() / max(r, 1e-9), 1.0)
        return int(min(most, max(least, math.ceil(math.pi / math.acos(1.0 - t)))))

    # ---------------------------------------------------------------------------------------------------------------- field
    def field(self, P):
        """The body's signed distance at each point of P (n x 3), in studs: under 0 inside, about 0 on the skin."""
        f = np.full(len(P), BIG)
        wanted = {n for v in self.volumes if v.into for n in v.into}
        raw = {}
        for v in self.volumes:
            if v.op == 'paint':
                continue
            d = v.sdf(P)
            if v.op == 'cut':
                f = smax(f, -d, v.k)
                for n in raw:  # a later fillet follows what the cut left of the volume, not the volume as it was
                    raw[n] = np.maximum(raw[n], -d)
            elif v.into:
                f = fillet(f, d, np.minimum.reduce([raw[n] for n in v.into]), v.k)
            else:
                f = smin(f, d, v.k)
            if v.name in wanted:
                raw[v.name] = d
        return f

    def normal(self, P, e=1e-3):
        """The body's outward normal at each point of P (n x 3), as (n x 3): `c.normal([at])[0]` for one point."""
        P = np.asarray(P, float)
        g = np.empty_like(P)
        for i in range(3):
            d = np.zeros(3)
            d[i] = e
            g[:, i] = self.field(P + d) - self.field(P - d)
        return g / np.maximum(_len(g), 1e-12)[:, None]

    def hit(self, origin, direction, reach=100.0, normal=False):
        """Where a ray from `origin` along `direction` first meets the creature, its volumes or the pieces added so far: the
        point, or None. normal=True: (point, the outward normal there), for a piece that stands on the skin (dome).
        Seats a feature on the surface as built: an eye, a nose or a horn placed from a sketch's numbers ends up under the
        skin or in the air."""
        o = np.array(origin, float)
        d = np.array(direction, float)
        d = d / np.linalg.norm(d)
        best = None  # (distance, point, normal)
        t = 0.0
        if any(v.op == 'add' for v in self.volumes):
            for _ in range(200):
                f = float(self.field((o + d * t)[None])[0])
                if f < 1e-4:
                    at = self.onto((o + d * t)[None])
                    best = (t, at[0], self.normal(at)[0])
                    break
                t += max(f * 0.8, 1e-3)
                if t > reach:
                    break
        for q in self.pieces:
            at, n, _, dist = BVHTree.FromBMesh(q['mesh']).ray_cast(Vector(o), Vector(d), reach)
            if at is not None and (best is None or dist < best[0]):
                best = (dist, np.array(at), np.array(n))
        if best is None:
            return None
        point = tuple(float(x) for x in best[1])
        return (point, tuple(float(x) for x in best[2])) if normal else point

    def onto(self, P, steps=3):
        """Points moved onto the body's surface along its gradient."""
        P = np.array(P, dtype=np.float64)
        for _ in range(steps):
            P = P - self.normal(P) * self.field(P)[:, None]
        return P

    def _grid(self, voxel):
        adds = [v for v in self.volumes if v.op == 'add']
        lo = np.min([v.aabb()[0] - v.k for v in adds], axis=0) - 2 * voxel
        hi = np.max([v.aabb()[1] + v.k for v in adds], axis=0) + 2 * voxel
        half = math.ceil(max(abs(lo[0]), abs(hi[0])) / voxel) + 0.5  # cells straddle x = 0, so a mirrored body meshes mirrored
        lo[0], hi[0] = -half * voxel, half * voxel
        n = np.ceil((hi - lo) / voxel - 1e-6).astype(int) + 1
        F = np.full(tuple(n), BIG, dtype=np.float32)
        ax = [lo[i] + voxel * np.arange(n[i]) for i in range(3)]
        named = {v.name: v for v in self.volumes if v.op == 'add'}
        for v in self.volumes:
            if v.op == 'paint':
                continue
            a, b = v.aabb()
            m = (1.5 if v.into else 1.0) * v.k + 2 * voxel  # as far as the volume changes the field
            i0 = np.clip(np.floor((a - m - lo) / voxel).astype(int), 0, n - 1)
            i1 = np.clip(np.ceil((b + m - lo) / voxel).astype(int) + 1, 1, n)
            sl = tuple(slice(i0[i], i1[i]) for i in range(3))
            X, Y, Z = np.meshgrid(ax[0][sl[0]], ax[1][sl[1]], ax[2][sl[2]], indexing='ij')
            P = np.stack([X.ravel(), Y.ravel(), Z.ravel()], -1)
            d = v.sdf(P).reshape(X.shape).astype(np.float32)
            if v.op == 'cut':
                F[sl] = smax(F[sl], -d, v.k)
            elif v.into:
                g = np.minimum.reduce([self._left(named[q], P, v) for q in v.into]).reshape(X.shape).astype(np.float32)
                F[sl] = fillet(F[sl], d, g, v.k)
            else:
                F[sl] = smin(F[sl], d, v.k)
        return F, lo

    def _left(self, v, P, before):
        """An added volume's distance at P with the cuts built after it, and before the volume `before`, taken out of it."""
        d = v.sdf(P)
        for c in self.volumes[self.volumes.index(v) + 1:self.volumes.index(before)]:
            if c.op == 'cut':
                d = np.maximum(d, -c.sdf(P))
        return d

    def owners(self, P):
        """For points on the body: (distances to every added volume (N, V), the volumes). A cut is taken out of the volumes
        built before it: what stands in the space cut from a body (legs under a body cut level) is not the body's, or it
        would take the body's bones and look."""
        cols, carve = {}, None
        for v in reversed(self.volumes):
            if v.op == 'cut':
                d = -v.sdf(P)
                carve = d if carve is None else np.maximum(carve, d)
            elif v.op == 'add':
                d = v.sdf(P)
                cols[id(v)] = d if carve is None else np.maximum(d, carve)
        adds = [v for v in self.volumes if v.op == 'add']
        return np.stack([cols[id(v)] for v in adds], -1), adds

    def part(self, at):
        """The added volume a point of the body lies on: its name (what a note's place belongs to)."""
        D, adds = self.owners(np.asarray(at, float).reshape(1, 3))
        return adds[int(D[0].argmin())].name

    skin_stop = 1e-3  # the weight solve stops when its residual is this small

    def skinfield(self):
        """Bone weights at every vertex of the dense body: (N x bones, bone names). Each vertex starts on the bones of the volume
        it lies on, and the weights then spread along the surface (never through the air between two limbs) by about `skin` x
        that volume's thickness, so a joint's blend is as wide as the limb is thick."""
        if getattr(self, '_skin', None) is not None:
            return self._skin
        V, Q, voxel = self._dense
        names = list(self.bones)
        col = {n: i for i, n in enumerate(names)}
        tails = self._tails()
        D, adds = self.owners(V)
        # A vertex starts on the volume it lies on; where two coincide (the ball two limb cones share at a joint) it is
        # shared between them, or which of the two wins is rounding noise and differs from one side to the other.
        M = np.exp(-(D - D.min(1, keepdims=True)) / (0.25 * voxel))
        M[M < 1e-3] = 0
        M /= M.sum(1, keepdims=True)
        W0 = np.zeros((len(V), len(names)), dtype=np.float32)
        sig = np.zeros(len(V), dtype=np.float32)
        for j, v in enumerate(adds):
            rows = np.nonzero(M[:, j])[0]
            if not len(rows):
                continue
            share = self._along(v, V[rows], tails)
            for bi, b in enumerate(v.bones):
                W0[rows, col[b]] += M[rows, j] * share[:, bi]
            sig[rows] += M[rows, j] * self.skin * v.size() * v.soft
        n = len(V)
        E = np.concatenate([Q[:, [0, 1]], Q[:, [1, 2]], Q[:, [2, 3]], Q[:, [3, 0]]]).astype(np.int64)
        E = np.unique(np.minimum(E[:, 0], E[:, 1]) * n + np.maximum(E[:, 0], E[:, 1]))
        E = np.stack([E // n, E % n], 1)
        self._fused(V, E, D, adds)
        h = float(_len(V[E[:, 0]] - V[E[:, 1]]).mean())
        src = np.concatenate([E[:, 0], E[:, 1]])
        dst = np.concatenate([E[:, 1], E[:, 0]])
        order = np.argsort(src, kind='stable')
        src, dst = src[order], dst[order]
        deg = np.bincount(src, minlength=n).astype(np.float32)
        starts = np.concatenate([[0], np.cumsum(deg[:-1])]).astype(np.int64)
        lone = deg == 0

        def around(X):  # the sum over each vertex's neighbours
            out = np.add.reduceat(X[dst], starts, axis=0)
            out[lone] = 0
            return out

        for _ in range(4):  # the blend width itself changes gradually from a thick volume to a thin one
            sig = 0.5 * sig + 0.5 * around(sig) / np.maximum(deg, 1)
        used = np.nonzero(W0.any(0))[0]
        B = W0[:, used]
        # (1/d + L) X = B / d: one implicit diffusion step of width sig, d = (sig / h)^2, L the mesh's graph Laplacian
        dinv = (1.0 / np.maximum((sig / h) ** 2, 1e-6)).astype(np.float32)
        diag = (dinv + deg)[:, None]
        rhs = dinv[:, None] * B
        X = B.copy()
        R = rhs - (diag * X - around(X))
        Z = R / diag
        Pd = Z.copy()
        rz = (R * Z).sum(0)
        scale = np.maximum(np.abs(rhs).max(0), 1e-12)
        for it in range(400):
            AP = diag * Pd - around(Pd)
            alpha = rz / np.maximum((Pd * AP).sum(0), 1e-30)
            X += alpha * Pd
            R -= alpha * AP
            if (np.abs(R).max(0) / scale).max() < self.skin_stop:
                break
            Z = R / diag
            rz2 = (R * Z).sum(0)
            Pd = Z + (rz2 / np.maximum(rz, 1e-30)) * Pd
            rz = rz2
        W = np.zeros(W0.shape, dtype=np.float32)
        W[:, used] = np.clip(X, 0, 1)
        self._raw, self._skin, self._skin_its = W, (self._clean(W), names), it + 1
        return self._skin

    def _fused(self, V, E, D, adds):
        """Note two volumes whose surfaces run into each other though their bones are not joined (two legs, an ear and the
        neck, a tail against a hind leg): the weights spread along that bridge, so the skin between them stretches when they
        move apart. Where both melt into a volume joined to each (two thighs under the hips) they are meant to meet."""
        own = D.argmin(1)
        a, b = own[E[:, 0]], own[E[:, 1]]
        cross = a != b
        if not cross.any():
            return
        near = self._hops()

        def joined(X, Y):
            return any(q in near[p] for p in X.bones for q in Y.bones)

        pairs = {}
        for i, j, e in zip(a[cross].tolist(), b[cross].tolist(), np.nonzero(cross)[0].tolist()):
            pairs.setdefault((min(i, j), max(i, j)), []).append(e)
        for (i, j), edges in pairs.items():
            A, B = adds[i], adds[j]
            if joined(A, B):
                continue  # one bone, or a parent and its child
            edges = np.array(edges)
            mid = (V[E[edges, 0]] + V[E[edges, 1]]) / 2
            far = np.ones(len(mid), dtype=bool)
            reach = 1.5 * max(A.k, B.k)
            for c, C in enumerate(adds):
                if C is not A and C is not B and joined(C, A) and joined(C, B):
                    far &= np.minimum(D[E[edges, 0], c], D[E[edges, 1], c]) > reach
            if far.sum() >= 4:
                at = mid[far].mean(0)
                self.notes.append(f'{A.name} and {B.name} are fused along {int(far.sum())} edges near ({at[0]:.2f}, {at[1]:.2f}, {at[2]:.2f}) '
                                  f'and their bones are not joined: the skin there stretches when they move apart. '
                                  f'Move them clear in the rest pose, and pass into= when the gap is under their blend k')

    @staticmethod
    def _clean(W):
        """At most 4 bones a vertex, summing to 1. Continuous in the weights: a bone fades out as it nears 4% of the strongest
        or falls to fifth place, where cutting it off would move the vertex by a jump when its bones turn."""
        W = np.asarray(W, dtype=np.float64)
        cut = 0.04 * W.max(1, keepdims=True)
        if W.shape[1] > 4:
            cut = np.maximum(cut, -np.partition(-W, 4, 1)[:, 4:5])
        W = np.maximum(W - cut, 0.0)
        return W / np.maximum(W.sum(1, keepdims=True), 1e-12)

    def _tree(self):
        if getattr(self, '_bvh', None) is None:
            V, Q, _ = self._dense
            T = np.concatenate([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]]])
            self._bvh = (BVHTree.FromPolygons(V.tolist(), T.tolist()), T)
        return self._bvh

    def weigh(self, P):
        """Bone weights for points on the body: (N x bones, bone names). Read from the dense body's weights at the nearest point
        of its surface, so any reduction of the body is weighted from the same field."""
        names = self.skinfield()[1]
        W, V = self._raw, self._dense[0]
        tree, T = self._tree()
        P = np.asarray(P, float)
        near = [tree.find_nearest(q) for q in P.tolist()]
        tri = T[np.array([f[2] for f in near], dtype=np.int64)]
        C = np.array([f[0][:] for f in near])
        a, b, c = V[tri[:, 0]], V[tri[:, 1]], V[tri[:, 2]]
        v0, v1, v2 = b - a, c - a, C - a
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
        den = d00 * d11 - d01 * d01
        ok = den > 1e-18
        den = np.where(ok, den, 1.0)
        v = np.where(ok, (d11 * d20 - d01 * d21) / den, 0.0)
        w = np.where(ok, (d00 * d21 - d01 * d20) / den, 0.0)
        u = 1.0 - v - w
        return self._clean(u[:, None] * W[tri[:, 0]] + v[:, None] * W[tri[:, 1]] + w[:, None] * W[tri[:, 2]]), names

    def _along(self, v, P, tails):
        """How a volume's bones share its points: one bone takes all; a chain changes over at each joint."""
        return self._chain(v.bones, P, tails, max(self.skin * v.size(), 1e-4))

    def _chain(self, bones, P, tails, blend):
        n = len(bones)
        if n == 1:
            return np.ones((len(P), 1))
        pts = [np.array(self.bones[b]['head'], float) for b in bones] + [np.array(tails[bones[-1]], float)]
        seg = [np.linalg.norm(pts[i + 1] - pts[i]) for i in range(n)]
        cum = np.concatenate([[0.0], np.cumsum(seg)])
        best = np.full(len(P), BIG)
        s = np.zeros(len(P))
        for i in range(n):  # arclength of the nearest point on the chain
            ab = pts[i + 1] - pts[i]
            t = np.clip(((P - pts[i]) @ ab) / max(ab @ ab, 1e-12), 0, 1)
            d = _len(P - (pts[i] + np.outer(t, ab)))
            near = d < best
            best = np.where(near, d, best)
            s = np.where(near, cum[i] + t * seg[i], s)
        out = np.zeros((len(P), n))
        for i in range(n):
            up = np.ones(len(P)) if i == 0 else np.clip((s - cum[i]) / blend + 0.5, 0, 1)
            down = np.ones(len(P)) if i == n - 1 else np.clip((cum[i + 1] - s) / blend + 0.5, 0, 1)
            out[:, i] = np.minimum(up, down)
        out = out * out * (3 - 2 * out)
        return out / np.maximum(out.sum(1, keepdims=True), 1e-9)

    # ---------------------------------------------------------------------------------------------------------------- build
    def dense(self, voxel=None):
        """The body's dense source mesh: (verts (N, 3), quads (Q, 4), voxel). Every vertex lies on the true surface."""
        adds = [v for v in self.volumes if v.op == 'add']
        if not adds:
            self._dense = (np.zeros((0, 3)), np.zeros((0, 4), dtype=np.int64), voxel or 0.05)
            self._skin = self._bvh = self._src = self._ref = None
            return self._dense
        lo = np.min([v.aabb()[0] for v in adds], axis=0)
        hi = np.max([v.aabb()[1] for v in adds], axis=0)
        voxel = voxel or float(max(hi - lo)) / 200
        fine = min(voxel, float(max(hi - lo)) / 200)  # the final build's grid: a draft's coarser one is not what ships
        for v in adds:
            if v.radius() < 1.5 * fine:
                self.notes.append(f'{v.name} is {v.radius() * 2:.3f} studs thick, under 3 voxels of {fine:.3f} (the grid of the final build): build it '
                                  'as a piece (ck.tube, ck.leaf) or it comes out ragged')
        F, lo = self._grid(voxel)
        V, Q = surface_nets(F, lo, voxel)
        self._dense = (self.onto(V), Q, voxel)
        self._skin = self._bvh = self._src = self._ref = None
        return self._dense

    def armature(self):
        """The skeleton as an armature object, every bone at rest (build makes it and returns it as 'armature')."""
        tails = self._tails()
        data = bpy.data.armatures.new(self.name + 'Rig')
        arm = bpy.data.objects.new(self.name + 'Rig', data)
        bpy.context.scene.collection.objects.link(arm)
        bpy.context.view_layer.objects.active = arm
        for o in bpy.context.selected_objects:
            o.select_set(False)
        arm.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        made = {}
        for n, b in self.bones.items():
            eb = data.edit_bones.new(n)
            eb.head, eb.tail = b['head'], tails[n]
            d = (eb.tail - eb.head).normalized()
            eb.align_roll(Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((0, -1, 0)))
            eb.use_deform = b['deform']
            made[n] = eb
        for n, b in self.bones.items():
            if b['parent']:
                made[n].parent = made[b['parent']]
                made[n].use_connect = False
        bpy.ops.object.mode_set(mode='OBJECT')
        return arm

    def build(self, draft=False, voxel=None, tris=None, poses=None, cap=19000, flat=False):
        """One skinned mesh object and its armature.

        draft=True, while shaping: a coarse body in a few seconds, at draft=N triangles when a number is given (default 8000).
        draft='final': the final build's own grid at 8000 triangles with no search, so its notes are the final build's (two
        surfaces within a voxel, a volume under 3 voxels, a fold: a coarse draft's grid shows other faults or none) in a
        third of the time; run it once the shape is settled, before the clips are made.
        Otherwise the body is reduced to its detail floor (see floor()): the fewest triangles that stay within tol_px of the
        true surface at hero size at rest and pose_px with the joints bent (`poses`), never more than `cap` with the pieces.
        tris=N: a body of N triangles before the poses add theirs (a faceted look is a choice, not an error bound).
        flat: the body's faces shade flat. Returns {'mesh', 'armature', 'shells' (each shell()'s own object), 'tris', 'body',
        'pieces', 'spend' (triangles by piece), 'floor': the search's report, 'notes', 'seconds'}."""
        t0 = time.time()
        has_body = any(v.op == 'add' for v in self.volumes)
        V, Q, voxel = self.dense(voxel or (self._span() / 110 if draft and draft != 'final' and has_body else None))
        report = None
        for q in self.pieces:
            bmesh.ops.triangulate(q['mesh'], faces=q['mesh'].faces[:], quad_method='BEAUTY', ngon_method='BEAUTY')
        reach = [v.co.z for q in self.pieces for v in q['mesh'].verts]
        self._piece_z = (min(reach), max(reach)) if reach else None
        spend = {q['name']: len(q['mesh'].faces) for q in self.pieces}
        piece_tris = sum(spend.values())
        if not has_body:
            Vr, Tr = np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int32)
        elif draft:
            self._source()
            Vr, Tr = self._reduced(8000 if draft in (True, 'final') else int(draft))
        else:
            report = self.floor(self.tol_px, self.pose_px, poses, cap=cap - piece_tris if cap else None, tris=tris)
            Vr, Tr = report.pop('verts'), report.pop('tris')
        self._drop_source()
        back = self.flips(Vr, Tr) if has_body else []
        self._floating()
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(Vr.tolist(), [], Tr.tolist())
        me.update()
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(ob)
        bm = bmesh.new()
        bm.from_mesh(me)
        bad = [e for e in bm.edges if not e.is_manifold]
        if bad:  # by place: edges that share a vertex are one place
            root = {}

            def find(i):
                while root.setdefault(i, i) != i:
                    root[i] = root[root[i]]
                    i = root[i]
                return i

            for e in bad:
                root[find(e.verts[0].index)] = find(e.verts[1].index)
            places = {}
            for e in bad:
                places.setdefault(find(e.verts[0].index), []).append((e.verts[0].co + e.verts[1].co) / 2)
            said = []
            for mids in sorted(places.values(), key=len, reverse=True)[:4]:
                at = sum(mids, Vector()) / len(mids)
                said.append(f'{len(mids)} on {self.part(at)} near ({at.x:.2f}, {at.y:.2f}, {at.z:.2f})')
            self.notes.append(f"{len(bad)} non-manifold edges in the body at {len(places)} place{'s' if len(places) > 1 else ''} ({'; '.join(said)}"
                              f"{'; ...' if len(places) > 4 else ''}): two surfaces pass within a voxel there (a thin sheet or a narrow gap)")
        bm.free()
        arm = self.armature()
        if has_body:
            self.skin_body(ob)
        body = len(ob.data.polygons)
        self._join_pieces(ob)
        for p in ob.data.polygons[:body]:
            p.use_smooth = not flat
        ob['looks'] = json.dumps([m.name[2:] for m in ob.data.materials])
        ob['body_faces'] = body
        mod = ob.modifiers.new('Armature', 'ARMATURE')
        mod.object = arm
        ob.parent = arm
        total = count(ob)
        flipped = inside_out(ob)
        if flipped:
            self.notes.append(f'{len(flipped)} parts are wound inside out (triangles, volume: {flipped[:3]}): Roblox draws only the '
                              'front of a face')
        if cap and total > cap:
            self.notes.append(f'{total} triangles is over the cap of {cap}: the pieces alone take {piece_tris}')
        if len(back):
            at = Vr[Tr[back[0]]].mean(0)
            self.notes.append(f"{len(back)} face{'s' if len(back) > 1 else ''} of the body {'are' if len(back) > 1 else 'is'} folded back "
                              f'against the faces round it, the largest on {self.part(at)} near ({at[0]:.2f}, {at[1]:.2f}, {at[2]:.2f}): it '
                              'draws as a dark slit. Two surfaces lie within a voxel there, or the count is too low for the form: '
                              'part them, soften the crease, or change tris= by a few percent')
        if has_body and (not draft or draft == 'final'):  # what check() refuses, said here with its place
            try:
                import roblox_rig
                fold = roblox_rig.folds([ob]).get(ob.name)
                if fold:
                    at = fold[1]
                    self.notes.append(f'the mesh folds over itself on {self.part(at)} near ({at[0]:.2f}, {at[1]:.2f}, {at[2]:.2f}), '
                                      f'{fold[0]:.2f} square studs: check() refuses it. Two surfaces lie in one plane there: move one '
                                      'clear, or give a level cut a faint dome')
            except ImportError:
                pass
        return {'mesh': ob, 'armature': arm, 'shells': self._shells(arm), 'voxel': voxel, 'tris': total, 'body': body, 'pieces': total - body,
                'spend': dict(sorted(spend.items(), key=lambda kv: -kv[1])), 'floor': report, 'notes': self.notes,
                'seconds': round(time.time() - t0, 2)}

    def _floating(self):
        """Note every piece that does not reach into the body (or, with no body, into another piece's box)."""
        has_body = any(v.op == 'add' for v in self.volumes)
        boxes = []
        for q in self.pieces:
            P = np.array([v.co[:] for v in q['mesh'].verts])
            boxes.append((P.min(0), P.max(0)))
        for i, q in enumerate(self.pieces):
            if q['floating']:
                continue
            P = np.array([v.co[:] for v in q['mesh'].verts])
            gap = float(self.field(P).min()) if has_body else BIG
            if gap > 0:
                for j, (lo, hi) in enumerate(boxes):
                    if j != i and (boxes[i][0] <= hi + 1e-4).all() and (boxes[i][1] >= lo - 1e-4).all():
                        gap = 0.0
                        break
            if gap > 0:
                where = f'it is {gap:.3f} studs clear of the body at its nearest' if has_body else 'it is clear of every other piece'
                self.notes.append(f'{q["name"]} touches nothing ({where}): sink it in, or pass floating=True when it is meant to '
                                  'stand clear (a ring round a neck, a halo, a gem that orbits)')

    def _span(self):
        adds = [v for v in self.volumes if v.op == 'add']
        return float(max(np.max([v.aabb()[1] for v in adds], axis=0) - np.min([v.aabb()[0] for v in adds], axis=0)))

    # ---------------------------------------------------------------------------------------------------------- detail floor
    samples = 6000   # points of the dense body each measurement uses

    def height(self):
        """The creature's own height in studs, from its lowest point to its top with its pieces: the height hero_px is counted
        over. Not its length (a snake 7 studs long and 0.9 high is 0.9), and not the air under one built off the floor (a
        flyer hovering 1 stud up). From the built body when there is one, else from the volumes' boxes (a little over)."""
        V = getattr(self, '_dense', (np.zeros((0, 3)),))[0]
        adds = [v for v in self.volumes if v.op == 'add']
        z = [(V[:, 2].min(), V[:, 2].max())] if len(V) else [(v.aabb()[0][2], v.aabb()[1][2]) for v in adds]
        z += [(min(v.co.z for v in q['mesh'].verts), max(v.co.z for v in q['mesh'].verts)) for q in self.pieces if len(q['mesh'].verts)]
        if not self.pieces and getattr(self, '_piece_z', None):  # a build has used the pieces up: what they reached stays
            z.append(self._piece_z)
        if not z:
            raise ValueError('the creature has no volume or piece yet: its height, and the tolerance counted from it, come from them')
        return float(max(hi for _, hi in z) - max(0.0, min(lo for lo, _ in z)))

    def stud_px(self):
        """Studs covered by one pixel at hero size: the creature's height() over hero_px. It is the same for every creature
        seen from one distance, so hero_px must be worked out from this same height: ck.hero_px(c.height(), distance)."""
        return self.height() / self.hero_px

    def mirrored(self):
        """Whether the body is built mirrored: every volume that shapes it is its twin's mirror image, or lies on the middle
        plane and is its own (paints do not count)."""
        shaping = [v for v in self.volumes if v.op != 'paint']
        named = {v.name: v for v in shaping}

        def same(a, b):
            if (a.kind, a.op, a.k, a.soft, set(a.into or ()), set(a.p)) != (b.kind, b.op, b.k, b.soft, set(b.into or ()), set(b.p)):
                return False
            return all(np.allclose(np.asarray(a.p[key], float), np.asarray(b.p[key], float), atol=1e-9) for key in a.p)

        return bool(shaping) and all(v.mirrored().name in named and same(v.mirrored(), named[v.mirrored().name]) for v in shaping)

    def symmetric(self):
        """Whether the built body is its own mirror image: built mirrored (mirrored()), and blended alike on both sides to a
        quarter of the tolerance. Volumes blend one after the other, which can leave a pair that blends across the middle
        a hair different from side to side (0.03 px on a cyclops's belly, nothing on a fox). Its mesh is then mirrored
        exactly (the reduction)."""
        V = self._dense[0][::7]
        if not len(V) or not self.mirrored():
            return False
        return bool(np.abs(self.field(V) - self.field(V * np.array([-1.0, 1, 1]))).max() < 0.25 * self.tol())

    def _source(self):
        """The dense body as an object carrying a Decimate modifier (removed again by build). A mirrored body is carried as
        its left half, cut along the middle plane: _reduced mirrors the reduction back, so both sides come out the same."""
        ob = getattr(self, '_src', None)
        if ob is not None and ob.name in bpy.data.objects:
            return ob
        V, Q, voxel = self._dense
        # Where the surface is level both ways (a level cut, a box's side): every face round the vertex within half a degree
        n = np.cross(V[Q[:, 2]] - V[Q[:, 0]], V[Q[:, 3]] - V[Q[:, 1]])
        n /= np.maximum(_len(n), 1e-12)[:, None]
        mean = np.zeros_like(V)
        for k in range(4):
            np.add.at(mean, Q[:, k], n)
        mean /= np.maximum(_len(mean), 1e-12)[:, None]
        turn = np.zeros(len(V))
        for k in range(4):
            np.maximum.at(turn, Q[:, k], 1.0 - (n * mean[Q[:, k]]).sum(1))
        level = turn < 1.0 - math.cos(math.radians(0.5))
        self._half = False
        if len(Q) and self.symmetric():
            side = V[Q][:, :, 0].mean(1)
            if not (np.abs(side) < 1e-6 * voxel).any():  # no face lies across the middle plane (a sheet thinner than a voxel does)
                Qh = Q[side > 0]
                used = np.unique(Qh)
                index = np.full(len(V), -1, dtype=np.int64)
                index[used] = np.arange(len(used))
                Vh, Qh = V[used].copy(), index[Qh]
                rim = self._rim(Qh, len(Vh))
                if len(rim) and np.abs(Vh[rim, 0]).max() < 0.25 * voxel:
                    Vh[rim, 0] = 0.0
                    V, Q, level, self._half = Vh, Qh, level[used], True
        me = bpy.data.meshes.new(self.name + 'Dense')
        me.from_pydata(V.tolist(), [], Q.tolist())
        me.update()
        ob = bpy.data.objects.new(self.name + 'Dense', me)
        bpy.context.scene.collection.objects.link(ob)
        ob.hide_render = True  # not hide_viewport: a hidden object's modifiers are not evaluated
        # Level regions first, as a few large faces: a collapse costs nothing inside a plane, so it folded triangles over
        # each other there and spent the budget on them (a dome cut level at the floor: 80 folded edges at any count, and at
        # 300 triangles the body strayed 21.5 px where it strays 4.8 with the level faces dissolved first). Only where the
        # surface is level both ways: every edge with an end on curved surface is a seam the pass stops at, or each straight
        # strip of a cone becomes one face a voxel wide.
        if level.any():
            ends = np.empty(len(me.edges) * 2, dtype=np.int32)
            me.edges.foreach_get('vertices', ends)
            ends = ends.reshape(-1, 2)
            me.edges.foreach_set('use_seam', ~(level[ends[:, 0]] & level[ends[:, 1]]))
            flat = ob.modifiers.new('Flat', 'DECIMATE')
            flat.decimate_type = 'DISSOLVE'
            flat.angle_limit = math.radians(0.1)
            flat.delimit = {'SEAM'}
        m = ob.modifiers.new('Reduce', 'DECIMATE')
        m.decimate_type = 'COLLAPSE'
        m.use_collapse_triangulate = True
        if not self._half and len(Q) and self.symmetric():  # a mirrored body that could not be halved: the modifier's own, looser
            m.use_symmetry = True
            m.symmetry_axis = 'X'
        self._src, self._ref, self._rest = ob, None, None
        m.ratio = 1.0
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me = ev.to_mesh()
        me.calc_loop_triangles()
        self._src_tris = len(me.loop_triangles) * (2 if self._half else 1)
        ev.to_mesh_clear()
        return ob

    @staticmethod
    def _rim(F, count):
        """The vertices on a mesh's open edges (edges one face uses): where a half body was cut from its twin."""
        k = F.shape[1]
        e = np.sort(np.concatenate([F[:, [i, (i + 1) % k]] for i in range(k)]), 1)
        key, uses = np.unique(e[:, 0] * count + e[:, 1], return_counts=True)
        key = key[uses == 1]
        return np.unique(np.concatenate([key // count, key % count]))

    def _drop_source(self):
        ob = getattr(self, '_src', None)
        if ob is not None and ob.name in bpy.data.objects:
            me = ob.data
            bpy.data.objects.remove(ob)
            bpy.data.meshes.remove(me)
        self._src = None

    def _reduced(self, tris):
        """The body at about `tris` triangles: (verts on the true surface, triangles). A mirrored body is mirrored exactly."""
        ob = self._source()
        m = ob.modifiers['Reduce']
        m.ratio = min(1.0, tris / self._src_tris)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        V = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', V)
        me.calc_loop_triangles()
        T = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
        me.loop_triangles.foreach_get('vertices', T)
        ev.to_mesh_clear()
        V, T = self.onto(V.reshape(-1, 3)), T.reshape(-1, 3)
        if not self._half:
            return V, T
        on = np.zeros(len(V), dtype=bool)
        while True:  # a face with all three corners on the cut lies in the middle plane: it is its own twin, so it goes
            on[:] = False
            on[self._rim(T, len(V))] = True
            flap = on[T].all(1)
            if not flap.any():
                break
            T = T[~flap]
        used = np.unique(T)  # and the vertices only such faces used
        index = np.full(len(V), -1, dtype=np.int64)
        index[used] = np.arange(len(used))
        V, T, on = V[used], index[T], on[used]
        V[:, 0] = np.maximum(V[:, 0], 0.0)
        V[on, 0] = 0.0  # the cut's own vertices, which both halves share
        twin = np.arange(len(V))
        twin[~on] = len(V) + np.arange(int((~on).sum()))
        return np.vstack([V, V[~on] * (-1.0, 1.0, 1.0)]), np.vstack([T, twin[T][:, ::-1]]).astype(np.int32)

    def flips(self, Vr, Tr):
        """Triangles of a reduced body that are folded back against their neighbours and larger than a pixel at hero size:
        their indices, the largest first. One draws as a dark slit, and Roblox shows its far side."""
        if not len(Tr):
            return np.zeros(0, dtype=np.int64)
        tri = Vr[Tr]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])  # twice the area long
        e = np.sort(np.concatenate([Tr[:, [0, 1]], Tr[:, [1, 2]], Tr[:, [2, 0]]]), 1)
        f = np.tile(np.arange(len(Tr)), 3)
        order = np.lexsort((e[:, 1], e[:, 0]))
        e, f = e[order], f[order]
        same = (e[1:] == e[:-1]).all(1)
        i, j = f[:-1][same], f[1:][same]
        around = np.zeros_like(n)
        np.add.at(around, i, n[j])
        np.add.at(around, j, n[i])
        size = _len(n)
        back = (n * around).sum(1) < -0.5 * size * _len(around)  # over 120 degrees from what lies round it
        px = self.stud_px()
        bad = np.nonzero(back & (0.5 * size > px * px))[0]
        return bad[np.argsort(-size[bad])]

    def bends(self, angle=35.0):
        """Six stress poses: every bone turned `angle` degrees from its parent about +-X, +-Y, +-Z through its joint.
        Each pose is {bone: (3x3 rotation, translation)} taking rest positions to posed ones."""
        poses = []
        for axis in range(3):
            for sign in (1, -1):
                e = [0.0, 0.0, 0.0]
                e[axis] = sign * angle
                R = _rot(e)
                world = {}
                for n, b in self.bones.items():
                    h = np.array(b['head'], float)
                    if b['parent'] is None:
                        world[n] = (np.eye(3), np.zeros(3))
                        continue
                    Rp, tp = world[b['parent']]
                    world[n] = (Rp @ R, Rp @ (h - R @ h) + tp)  # x -> Rp (R (x - h) + h) + tp
                poses.append(world)
        return poses

    def _posed(self, V, W, names, pose):
        out = np.zeros_like(V)
        for j, n in enumerate(names):
            w = W[:, j:j + 1]
            if not w.any():
                continue
            R, t = pose[n]
            out += w * (V @ R.T + t)
        return out

    def _reference(self, poses):
        """The dense body in each pose, as sample points and a tree to measure against (kept between measurements)."""
        ref = getattr(self, '_ref', None)
        if ref is not None and ref['poses'] is poses:
            return ref
        Vd, Qd, _ = self._dense
        W, names = self.skinfield()
        T = np.concatenate([Qd[:, [0, 1, 2]], Qd[:, [0, 2, 3]]]).tolist()
        step = max(1, len(Vd) // self.samples)
        ref = {'poses': poses, 'step': step, 'points': [], 'trees': []}
        for pose in poses:
            Pd = self._posed(Vd, W, names, pose)
            ref['points'].append(Pd[::step].tolist())
            ref['trees'].append(BVHTree.FromPolygons(Pd.tolist(), T))
        self._ref = ref
        return ref

    def _rest_reference(self):
        """The dense body as it stands, measured as _reference measures a pose."""
        ref = getattr(self, '_rest', None)
        if ref is None:
            Vd, Qd, _ = self._dense
            T = np.concatenate([Qd[:, [0, 1, 2]], Qd[:, [0, 2, 3]]]).tolist()
            step = max(1, len(Vd) // self.samples)
            ref = self._rest = {'points': [Vd[::step].tolist()], 'trees': [BVHTree.FromPolygons(Vd.tolist(), T)]}
        return ref

    def rest_error(self, Vr, Tr, where=False):
        """How far a reduced body strays from the true surface at rest, in studs, both ways. where=True: (that, the place)."""
        Vd = self._dense[0]
        tri = Vr[Tr]
        mid = np.concatenate([tri.mean(1), (tri[:, 0] + tri[:, 1]) / 2, (tri[:, 1] + tri[:, 2]) / 2, (tri[:, 2] + tri[:, 0]) / 2])
        f = np.abs(self.field(mid))
        out, at = float(f.max()), mid[int(f.argmax())]
        tree = BVHTree.FromPolygons(Vr.tolist(), Tr.tolist())
        pts = Vd[::max(1, len(Vd) // self.samples)]
        far = np.array([tree.find_nearest(q)[3] for q in pts.tolist()])
        if far.max() > out:
            out, at = float(far.max()), pts[int(far.argmax())]
        return (out, at) if where else out

    def pose_errors(self, P, Tr, ref, only=None):
        """How far a reduced body strays from the true one in each pose, in studs. P: its vertices in each pose.
        Returns (errors (triangles x 4: at the centroid and at the middle of the edges 01, 12, 20; the worst pose; for the
        triangles of `only` when given), {triangle: error} where the true body strays from it)."""
        T = Tr if only is None else Tr[only]
        Tl = Tr.tolist()
        err = np.zeros((len(T), 4))
        back = {}
        for Pr, pts, t_d in zip(P, ref['points'], ref['trees']):
            if len(T):
                tri = Pr[T]
                mid = np.concatenate([tri.mean(1), (tri[:, 0] + tri[:, 1]) / 2, (tri[:, 1] + tri[:, 2]) / 2, (tri[:, 2] + tri[:, 0]) / 2])
                err = np.maximum(err, np.array([t_d.find_nearest(q)[3] for q in mid.tolist()]).reshape(4, -1).T)
            t_r = BVHTree.FromPolygons(Pr.tolist(), Tl)
            for q in pts:
                _, _, f, dist = t_r.find_nearest(q)
                if dist > back.get(f, 0.0):
                    back[f] = dist
        return err, back

    @staticmethod
    def _split(V, T, marks):
        """Split the marked edges ({(i, j)}, i < j) at their middles: (verts, triangles, the first new vertex, the triangle
        each new one came from, which are new)."""
        first = len(V)
        mid, new = {}, []
        for e in sorted(marks):
            mid[e] = first + len(new)
            new.append((V[e[0]] + V[e[1]]) / 2)
        V2 = np.vstack([V, np.array(new).reshape(-1, 3)])
        out, src, changed = [], [], []
        for ti, (a, b, c) in enumerate(T.tolist()):
            m = [mid.get((min(a, b), max(a, b))), mid.get((min(b, c), max(b, c))), mid.get((min(c, a), max(c, a)))]
            n = sum(x is not None for x in m)
            if n == 0:
                made = [(a, b, c)]
            elif n == 3:
                made = [(a, m[0], m[2]), (m[0], b, m[1]), (m[2], m[1], c), (m[0], m[1], m[2])]
            elif n == 1:
                while m[0] is None:
                    a, b, c, m = b, c, a, m[1:] + m[:1]
                made = [(a, m[0], c), (m[0], b, c)]
            else:
                while m[0] is None or m[1] is None:
                    a, b, c, m = b, c, a, m[1:] + m[:1]
                if np.linalg.norm(V2[a] - V2[m[1]]) <= np.linalg.norm(V2[m[0]] - V2[c]):  # the quad's shorter diagonal
                    made = [(m[0], b, m[1]), (a, m[0], m[1]), (a, m[1], c)]
                else:
                    made = [(m[0], b, m[1]), (a, m[0], c), (m[0], m[1], c)]
            out += made
            src += [ti] * len(made)
            changed += [n > 0] * len(made)
        return V2, np.array(out, dtype=np.int32), first, np.array(src), np.array(changed)

    def refine(self, Vr, Tr, poses, tol, rounds=8, beyond_rest=False):
        """Split edges until the body stays within `tol` studs of the true one in every pose: (verts, triangles, what is
        left). A reduction keeps what the rest shape needs, so a straight limb or a flat flank ends up as a few long triangles
        that cannot bend with the joint under them. beyond_rest: `tol` bounds what a pose adds to how far each triangle
        strays as it stands, for a body reduced to a chosen count: its facets stray further than `tol` everywhere by design,
        and measured against the true surface every one of them was split (a 298-triangle dome came back with 962)."""
        ref = self._reference(poses)
        still = self._rest_reference() if beyond_rest else None
        mirror = self.symmetric()
        shortest = 1.5 * self._dense[2]  # under this an error is not the triangles' doing
        Wr, names = self.weigh(Vr)
        err, todo = np.zeros((len(Tr), 4)), np.ones(len(Tr), dtype=bool)
        base = np.zeros((len(Tr), 4))
        for rnd in range(rounds + 1):
            P = [self._posed(Vr, Wr, names, pose) for pose in poses]
            err[todo], back = self.pose_errors(P, Tr, ref, todo)
            if still:
                base[todo], back0 = self.pose_errors([Vr], Tr, still, todo)
                back = {t: d - back0.get(t, 0.0) for t, d in back.items()}
            over = err - base
            worst = max(float(over.max()), max(back.values(), default=0.0))
            if rnd == rounds:
                break
            L = np.stack([_len(Vr[Tr[:, 0]] - Vr[Tr[:, 1]]), _len(Vr[Tr[:, 1]] - Vr[Tr[:, 2]]), _len(Vr[Tr[:, 2]] - Vr[Tr[:, 0]])], 1)
            marks = set()

            def mark(t, k):
                if L[t, k] >= shortest:
                    i, j = int(Tr[t, k]), int(Tr[t, (k + 1) % 3])
                    marks.add((min(i, j), max(i, j)))

            for t in np.nonzero((over > tol).any(1))[0]:
                for k in [k for k in range(3) if over[t, k + 1] > tol] or [int(L[t].argmax())]:
                    mark(t, k)
            for t, d in back.items():
                if d > tol:
                    mark(t, int(L[t].argmax()))
            if not marks:
                break
            if mirror:
                key = {(round(-x, 4), round(y, 4), round(z, 4)): i for i, (x, y, z) in enumerate(Vr.tolist())}
                twin = [key.get((round(x, 4), round(y, 4), round(z, 4))) for x, y, z in Vr.tolist()]
                for i, j in list(marks):
                    if twin[i] is not None and twin[j] is not None:
                        marks.add((min(twin[i], twin[j]), max(twin[i], twin[j])))
            Vr, Tr, first, src, todo = self._split(Vr, Tr, marks)
            Vr[first:] = self.onto(Vr[first:])
            Wr = np.vstack([Wr, self.weigh(Vr[first:])[0]])
            err, base = err[src], base[src]
        return Vr, Tr, worst

    @staticmethod
    def facets(V, T):
        """The 95th percentile of the angle between neighbouring faces, in degrees: how hard the surface turns at its edges."""
        tri = V[T]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        n /= np.maximum(_len(n), 1e-12)[:, None]
        e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1)
        f = np.tile(np.arange(len(T)), 3)
        order = np.lexsort((e[:, 1], e[:, 0]))
        e, f = e[order], f[order]
        same = (e[1:] == e[:-1]).all(1)
        if not same.any():
            return 0.0
        return float(np.percentile(np.degrees(np.arccos(np.clip((n[f[:-1][same]] * n[f[1:][same]]).sum(1), -1, 1))), 95))

    def floor(self, tol_px=None, pose_px=..., poses=None, cap=None, low=300, tris=None):
        """The body's detail floor: the fewest triangles that keep it within tol_px of the true surface at hero size at rest,
        and within pose_px in every pose of `poses` (default bends(): every joint turned 35 degrees each way; pose_px=None
        skips the poses). Triangles past it change nothing a player can see. cap: never more than this many.

        Returns 'floor' (the body's triangles: 'rest_tris' for the rest shape plus 'pose_tris' the poses added), 'rest_px' and
        'posed_px' (how far it strays, in pixels at hero size), 'facet_deg' (how hard the surface turns at its edges: the
        95th percentile of the angle between neighbouring faces), 'dense' (the source's triangles), 'tried' (each count the
        search measured and how far it strayed: the error does not fall steadily, one place often holds it), 'held' (what
        holds the floor up: {'tris', 'rest_px', 'part', 'at'}, the largest count that failed and the part and place where
        it strayed furthest; None when nothing failed), 'stud_px', 'tol_px', 'pose_px'."""
        self._source()
        tol_px = self.tol_px if tol_px is None else tol_px
        pose_px = self.pose_px if pose_px is ... else pose_px
        px = self.stud_px()
        hi, lo = self._src_tris, low
        tried, places = [], {}

        def test(n):
            Vr, Tr = self._reduced(n)
            e, at = self.rest_error(Vr, Tr, where=True)
            tried.append({'tris': len(Tr), 'rest_px': round(e / px, 2)})
            places[len(Tr)] = at
            return e <= tol_px * px, Vr, Tr, e

        ok, Vr, Tr, e = test(tris or hi)
        best = (Vr, Tr, e)
        if not ok and not tris:
            self.notes.append(f'the dense body itself strays {e / px:.2f} px from the true surface: lower `voxel`')
        while ok and not tris and hi / lo > 1.06:
            mid = int(math.sqrt(hi * lo))
            good, Vr, Tr, e = test(mid)
            if good:
                hi, best = len(Tr), (Vr, Tr, e)
            else:
                lo = mid
        Vr, Tr, e = best
        folded = len(self.flips(Vr, Tr))
        for step in range(1, 6):  # a face folded back at this count is usually gone a few triangles on
            if not folded or tris:
                break
            V2, T2 = self._reduced(int(len(best[1]) * (1 + 0.02 * step)))
            e2 = self.rest_error(V2, T2)
            if e2 <= tol_px * px and not len(self.flips(V2, T2)):
                Vr, Tr, e, folded = V2, T2, e2, 0
        # what holds the floor up: where the largest count that failed strayed furthest
        held = None
        under = [t for t in tried if t['tris'] < len(Tr) and t['rest_px'] > tol_px]
        if under and not tris:
            t = max(under, key=lambda t: t['tris'])
            at = places[t['tris']]
            held = {'tris': t['tris'], 'rest_px': t['rest_px'], 'part': self.part(at), 'at': tuple(round(float(x), 2) for x in at)}
            if t['rest_px'] > 2 * tol_px and t['tris'] > 0.8 * len(Tr):
                self.notes.append(f"the floor of {len(Tr)} triangles is held up by one place: at {t['tris']} the body still strays "
                                  f"{t['rest_px']} px on {held['part']} near {held['at']}, and {round(e / px, 2)} px at the floor. A sharp "
                                  'crease, a thin edge or a level cut there costs the count: soften it (a larger k, a rounder cut) to '
                                  'lower the floor, or keep it')
        if cap and len(Tr) > cap:
            Vr, Tr = self._reduced(cap)
            e = self.rest_error(Vr, Tr)
            self.notes.append(f'the body needs {best[1].shape[0]} triangles for {tol_px} px and has {len(Tr)}: it strays {e / px:.2f} px')
        rest_tris, posed = len(Tr), None
        if pose_px is not None:
            poses = self.bends() if poses is None else poses
            Vr, Tr, posed = self.refine(Vr, Tr, poses, pose_px * px, beyond_rest=bool(tris))
            if posed > pose_px * px * 1.01:
                self.notes.append(f'bending still adds {posed / px:.2f} px to the facets after refining' if tris else
                                  f'the body still strays {posed / px:.2f} px in a pose after refining')
        return {'verts': Vr, 'tris': Tr, 'floor': len(Tr), 'rest_tris': rest_tris, 'pose_tris': len(Tr) - rest_tris, 'dense': self._src_tris,
                'stud_px': round(px, 5), 'tol_px': tol_px, 'pose_px': pose_px, 'rest_px': round(e / px, 2),
                'posed_px': None if posed is None else round(posed / px, 2), 'facet_deg': round(self.facets(Vr, Tr), 1),
                'held': held, 'tried': sorted(tried, key=lambda t: t['tris'])}

    def settle(self, ob):
        """Every body vertex back onto the true surface (after a reduction moved them off it)."""
        me = ob.data
        V = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', V)
        me.vertices.foreach_set('co', self.onto(V.reshape(-1, 3)).ravel())
        me.update()

    def skin_body(self, ob):
        """Vertex groups from the volumes, and each face's look (a material slot for each look)."""
        me = ob.data
        V = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', V)
        V = V.reshape(-1, 3)
        W, names = self.weigh(V)
        for g in list(ob.vertex_groups):
            ob.vertex_groups.remove(g)
        groups = {n: ob.vertex_groups.new(name=n) for n in names if self.bones[n]['deform']}
        for j, n in enumerate(names):
            if n not in groups:
                continue
            rows = np.nonzero(W[:, j] > 0)[0]
            for i in rows:
                groups[n].add([int(i)], float(W[i, j]), 'REPLACE')
        C = np.array([p.center[:] for p in me.polygons])
        D, adds = self.owners(C)
        own = D.argmin(1)
        looks = []
        for v in adds:
            if v.look not in looks:
                looks.append(v.look)
        me.materials.clear()
        for look in looks:
            me.materials.append(_material(look))
        idx = np.array([looks.index(adds[o].look) for o in own], dtype=np.int32)
        me.polygons.foreach_set('material_index', idx)
        share = me.attributes.new('texels', 'FLOAT', 'FACE')
        share.data.foreach_set('value', np.array([adds[o].texels for o in own], dtype=np.float32))
        me.update()

    def _join_pieces(self, ob):
        if not self.pieces:
            return
        me = ob.data
        bm = bmesh.new()
        bm.from_mesh(me)
        deform = bm.verts.layers.deform.verify()
        density = bm.faces.layers.float.get('texels') or bm.faces.layers.float.new('texels')
        if not len(self._dense[0]):
            for f in bm.faces:
                f[density] = 1.0
        looks = [m.name[2:] for m in me.materials]
        tails = self._tails()
        for q in self.pieces:
            t, look, smooth = q['mesh'], q['look'], q['smooth']
            if look not in looks:
                looks.append(look)
                me.materials.append(_material(look))
            if t.calc_volume(signed=True) < 0:
                bmesh.ops.reverse_faces(t, faces=t.faces[:])
            t.normal_update()
            P = np.array([v.co[:] for v in t.verts])
            if q['bones'] == ('skin',):
                if not len(self._dense[0]):
                    raise ValueError(f"piece {q['name']}: bone='skin' needs a body to follow (the creature has no added volume)")
                t.verts.index_update()
                part = islands(np.array([[v.index for v in f.verts][:3] for f in t.faces]), len(P))
                depth = self.field(P)
                root = {}
                for k in np.unique(part).tolist():  # the middle of what lies under the skin, or its nearest point to it
                    own = part == k
                    under = own & (depth < 0)
                    root[k] = P[under].mean(0) if under.any() else P[np.nonzero(own)[0][depth[own].argmin()]]
                order = sorted(root)
                Wp, names = self.weigh(np.array([root[k] for k in order]))
                row = {k: i for i, k in enumerate(order)}
                keep = [j for j, n in enumerate(names) if self.bones[n]['deform'] and Wp[:, j].any()]
                groups = [ob.vertex_groups[names[j]].index if names[j] in ob.vertex_groups else ob.vertex_groups.new(name=names[j]).index
                          for j in keep]
                share = Wp[[row[k] for k in part.tolist()]][:, keep]
                share[share < 2e-3] = 0.0  # under what a vertex group keeps below
                share = share / np.maximum(share.sum(1, keepdims=True), 1e-12)
            else:
                groups = [ob.vertex_groups[b].index if b in ob.vertex_groups else ob.vertex_groups.new(name=b).index for b in q['bones']]
            if q['bones'] == ('skin',):
                pass
            elif len(groups) > 1:
                heads = [np.array(self.bones[b]['head'], float) for b in q['bones']]
                blend = q['blend'] or 0.5 * float(np.mean([np.linalg.norm(heads[i + 1] - heads[i]) for i in range(len(heads) - 1)]))
                share = self._chain(q['bones'], P, tails, max(blend, 1e-4))
            else:
                share = np.ones((len(P), 1))
            made = {}
            for i, v in enumerate(t.verts):
                nv = bm.verts.new(v.co)
                for k, gi in enumerate(groups):
                    if share[i, k] > 1e-3:
                        nv[deform][gi] = float(share[i, k])
                made[v] = nv
            faces = []
            for f in t.faces:
                nf = bm.faces.new([made[v] for v in f.verts])
                nf.material_index = looks.index(look)
                nf.smooth = smooth is not False
                nf[density] = q['texels']
                nf.normal_update()
                faces.append(nf)
            if not isinstance(smooth, bool):  # an angle: edges turning more than it stay sharp
                limit = math.radians(smooth)
                for e in {e for f in faces for e in f.edges}:
                    if len(e.link_faces) == 2 and e.link_faces[0].normal.angle(e.link_faces[1].normal, 0) > limit:
                        e.smooth = False
            t.free()
        bm.to_mesh(me)
        bm.free()
        me.update()
        self.pieces = []


# ----------------------------------------------------------------------------------------------------------------- piece shapes
def _spline(points, steps):
    """A smooth curve through the points (Catmull-Rom), `steps` samples a span; two points give a straight line."""
    pts = [np.array(q, float) for q in points]
    if len(pts) == 2:
        return [pts[0] + (pts[1] - pts[0]) * i / steps for i in range(steps + 1)]
    ext = [2 * pts[0] - pts[1]] + pts + [2 * pts[-1] - pts[-2]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(steps):
            t = k / steps
            out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1])
    return out


def _frames(path, up):
    """A side and an up vector across the path at each sample, carried along it so the section does not spin."""
    out = []
    u = np.array(up, float)
    for i in range(len(path)):
        d = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        d = d / max(np.linalg.norm(d), 1e-12)
        u = u - d * (u @ d)
        if np.linalg.norm(u) < 1e-6:
            u = np.cross(d, (1.0, 0, 0)) if abs(d[0]) < 0.9 else np.cross(d, (0, 1.0, 0))
        u = u / np.linalg.norm(u)
        out.append((np.cross(d, u), u.copy()))
    return out


def tube(points, radii, sides=8, steps=4, squash=1.0, up=(0, 0, 1), ends=('flat', 'round')):
    """A round tube through `points` with `radii` (one for each point, or (first, last)), closed at both ends: a thin tail,
    a tentacle, a whisker, an antenna, an insect's leg. sides: the corners of its section (Creature.sides(r) for one that
    reads round at hero size; 4 to 6 for a faceted limb). steps: samples along each span of the curve through the points
    (1: straight from point to point, a rigid limb's segments). squash: the section's size along `up` over its width.
    An `up` that lies along the tube (a tube that stands upright) is replaced by another direction across it.
    ends: 'flat' (a cap, for the end sunk into the body), 'round' or 'point' for each end. Bind it to a chain of bones.
    Triangles: about 2 x sides x steps for each span. Two points, steps=1 and both ends 'flat' make a disc or a drum; a
    collar, a belt or a ring round a body is ck.lathe([(0, r), (height, r)]) with the body passing through it."""
    path = _spline(points, steps)
    n = len(path)
    radii = list(radii)
    if len(radii) == 2 and len(points) != 2:
        radii = [radii[0] + (radii[1] - radii[0]) * i / (len(points) - 1) for i in range(len(points))]
    span = (n - 1) / (len(points) - 1)
    rad = [radii[min(int(i / span), len(points) - 2)] + (radii[min(int(i / span) + 1, len(points) - 1)] - radii[min(int(i / span), len(points) - 2)])
           * (i / span - min(int(i / span), len(points) - 2)) for i in range(n)]
    frames = _frames(path, up)
    d0 = (path[0] - path[1]) / max(np.linalg.norm(path[0] - path[1]), 1e-12)
    d1 = (path[-1] - path[-2]) / max(np.linalg.norm(path[-1] - path[-2]), 1e-12)
    body = [(path[i], rad[i], frames[i]) for i in range(n)]
    lead, trail, tip0, tip1 = [], [], None, None
    if ends[0] == 'round':  # a quarter circle of rings, then the pole
        lead = [(path[0] + d0 * rad[0] * math.sin(a), rad[0] * math.cos(a), frames[0]) for a in (math.radians(60), math.radians(30))]
        tip0 = path[0] + d0 * rad[0]
    elif ends[0] == 'point':
        tip0, body = path[0], body[1:]
    if ends[1] == 'round':
        trail = [(path[-1] + d1 * rad[-1] * math.sin(a), rad[-1] * math.cos(a), frames[-1]) for a in (math.radians(30), math.radians(60))]
        tip1 = path[-1] + d1 * rad[-1]
    elif ends[1] == 'point':
        tip1, body = path[-1], body[:-1]
    t = bmesh.new()
    loops = []
    for c, r, (side, upv) in lead + body + trail:
        loops.append([t.verts.new(c + side * (r * math.cos(2 * math.pi * k / sides)) + upv * (r * squash * math.sin(2 * math.pi * k / sides)))
                      for k in range(sides)])
    for a, b in zip(loops, loops[1:]):
        for k in range(sides):
            t.faces.new((a[k], a[(k + 1) % sides], b[(k + 1) % sides], b[k]))
    for tip, ring, flipped in ((tip0, loops[0], True), (tip1, loops[-1], False)):
        if tip is None:
            t.faces.new(ring[::-1] if flipped else ring)
        else:
            v = t.verts.new(tip)
            for k in range(sides):
                a, b = ring[k], ring[(k + 1) % sides]
                t.faces.new((b, a, v) if flipped else (a, b, v))
    bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
    return t


def horn(points, r, sides=8, steps=4, squash=1.0, up=(0, 0, 1), tip=0.0, sink=0.0):
    """A horn, claw, tooth, spike or tusk: a tube through `points` tapering in a straight line from radius r at the first
    point to `tip` (0: a point), its base flat. sink: studs the base carries on into the body past the first point at the
    full radius. With sink=0 the first point itself must lie under the skin, and what shows is thinner than r (horns given
    their drawn radius came out as needles): start the points at the skin (Creature.hit) and pass sink= instead. sides,
    steps, squash, up: as tube."""
    points = [np.array(q, float) for q in points]
    n = len(points)
    radii = [r + (max(tip, 1e-4) - r) * i / (n - 1) for i in range(n)]
    if sink > 0:
        back = points[0] - points[1]
        points = [points[0] + back / max(np.linalg.norm(back), 1e-12) * sink] + points
        radii = [r] + radii
    return tube(points, radii, sides, steps, squash, up, ends=('flat', 'point' if tip <= 0 else 'round'))


def web(lead, trail, thick=0.03, across=2, scallop=0.0, steps=3):
    """A thin skin stretched between two edges: a bat's or a dragon's wing membrane, the web of a foot or a frill, a sail.
    lead, trail: the same number of points along its leading edge (the arm and finger it hangs from) and its trailing edge;
    a rib runs from each lead point to its trail point, so put a pair wherever a strut or a corner is. thick: studs at the
    leading edge, which is sunk in the limb; it thins to a line at the trailing edge, and where lead and trail meet (the
    wing's tip) it closes in a point. across: faces across each rib.
    scallop: between two ribs the trailing edge is drawn in toward the leading edge by this share of the rib's length
    (0.15: a bat's scallops), in `steps` rows a span. Closed, two skins: Roblox draws one side of a face. Bind it along
    the wing's bones (root first); paint one side with facing=. Triangles: about 2 x (2 x across + 1) a row."""
    lead, trail = [np.array(q, float) for q in lead], [np.array(q, float) for q in trail]
    if len(lead) != len(trail) or len(lead) < 2:
        raise ValueError('web: lead and trail are two lines of the same number of points, 2 or more')
    rows = []
    for i in range(len(lead) - 1):
        sub = steps if scallop > 0 else 1
        for k in range(sub):
            u = k / sub
            a, b = lead[i] + (lead[i + 1] - lead[i]) * u, trail[i] + (trail[i + 1] - trail[i]) * u
            rows.append((a, b + (a - b) * scallop * math.sin(math.pi * u)))
    rows.append((lead[-1], trail[-1]))
    t = bmesh.new()
    front, back, last = [], [], None
    for i, (a, b) in enumerate(rows):
        run = rows[min(i + 1, len(rows) - 1)][0] - rows[max(i - 1, 0)][0]
        n = np.cross(run, b - a)
        if np.linalg.norm(n) < 1e-9:  # a rib of no length, or one along the edge: keep the last rib's facing
            n = last if last is not None else np.array((0.0, 1.0, 0.0))
        n = n / np.linalg.norm(n)
        if last is not None and n @ last < 0:
            n = -n
        last = n
        rf, rb = [], []
        for j in range(across + 1):
            q = a + (b - a) * j / across
            if j == across:  # the trailing edge: one line of vertices for both skins
                v = t.verts.new(q)
                rf.append(v)
                rb.append(v)
            else:
                half = 0.5 * min(thick, float(np.linalg.norm(b - a))) * (1 - 0.5 * j / across)
                rf.append(t.verts.new(q + n * half))
                rb.append(t.verts.new(q - n * half))
        front.append(rf)
        back.append(rb)
    for i in range(len(rows) - 1):
        for j in range(across):
            t.faces.new((front[i][j], front[i][j + 1], front[i + 1][j + 1], front[i + 1][j]))
            t.faces.new((back[i][j], back[i + 1][j], back[i + 1][j + 1], back[i][j + 1]))
        t.faces.new((front[i][0], front[i + 1][0], back[i + 1][0], back[i][0]))  # the leading rim
    for i in (0, len(rows) - 1):  # the two ends
        ring = front[i] + back[i][-2::-1]
        t.faces.new(ring if i else ring[::-1])
    bmesh.ops.remove_doubles(t, verts=t.verts[:], dist=1e-6)  # where lead and trail meet (a wing's tip) it closes in a point
    bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
    return t


def lathe(profile, sides=12, at=(0, 0, 0), axis=(0, 0, 1), phase=0.0, squash=1.0):
    """A body of revolution with regular facets, `sides` round and a ring at each point of `profile`: a slime's dome, an
    egg, a bell, a mushroom cap, a pot, a snowman's ball. profile: (distance along the axis, radius) from one end to the
    other; a radius of 0 at an end closes it in a point, any other radius in a flat cap. at: where distance 0 lies; axis:
    the way the distances run (default up). phase: degrees the first corner is turned from the creature's left (half a side
    puts a flat facet on the middle plane where 0 puts an edge). squash: the section's depth over its width. Triangles:
    2 x sides a band, sides a point, sides - 2 a cap. Bind it to one bone, or along a chain with blend=."""
    d = np.array(axis, float)
    d = d / max(np.linalg.norm(d), 1e-12)
    side = np.cross((0.0, 1.0, 0.0), d) if abs(d[1]) < 0.9 else np.cross(d, (0.0, 0.0, 1.0))
    side = side / np.linalg.norm(side)
    other = np.cross(d, side)
    o = np.array(at, float)
    t = bmesh.new()
    rows = []
    for h, r in profile:
        c = o + d * float(h)
        if r <= 1e-9:
            rows.append(t.verts.new(c))
        else:
            rows.append([t.verts.new(c + side * (r * math.cos(math.radians(phase) + 2 * math.pi * k / sides))
                                     + other * (r * squash * math.sin(math.radians(phase) + 2 * math.pi * k / sides))) for k in range(sides)])
    if len(rows) < 2 or not any(isinstance(r, list) for r in rows):
        raise ValueError('lathe: a profile is two or more (distance, radius) points, one of them with a radius')
    for a, b in zip(rows, rows[1:]):
        if not isinstance(a, list) and not isinstance(b, list):
            raise ValueError('lathe: two points of radius 0 in a row leave nothing between them')
        for k in range(sides):
            n = (k + 1) % sides
            if not isinstance(a, list):
                t.faces.new((a, b[k], b[n]))
            elif not isinstance(b, list):
                t.faces.new((a[k], a[n], b))
            else:
                t.faces.new((a[k], a[n], b[n], b[k]))
    if isinstance(rows[0], list):
        t.faces.new(rows[0][::-1])
    if isinstance(rows[-1], list):
        t.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
    return t


def dome(at, normal, r, height=None, sides=10, rings=3, sink=0.05):
    """A round cap standing on the skin at `at`, facing along `normal` (Creature.hit gives the point, Creature.normal its
    normal): an eye, a nose, a stud, a wart, a button. r: the radius across; height: how far it stands proud (default r, a
    half ball); sink: how far its flat base sits under the skin, so no gap shows. A whole ball sunk to its middle spends half
    its triangles inside the body: a dome of 10 sides and 3 rings is 58 triangles where that ball is 320."""
    height = r if height is None else height
    profile = [(-sink, r)] + [(height * math.sin(0.5 * math.pi * i / rings), r * math.cos(0.5 * math.pi * i / rings)) for i in range(1, rings)]
    return lathe(profile + [(height, 0.0)], sides, at=at, axis=normal)


def ball(c, r, rot=None, detail=2, sides=None, rings=None):
    """An ellipsoid: an eye, a nose, a toe bean, a gem, a knob. r: a number or (x, y, z); rot: XYZ degrees.
    detail: 1 (20 triangles), 2 (80), 3 (320), 4 (1,280). sides=: rings and meridians about its own Z axis in place of the
    even triangles (`rings` bands, default half the sides), for a reference whose facets run that way: 2 x sides x (rings - 1)
    triangles."""
    t = bmesh.new()
    if sides:
        bmesh.ops.create_uvsphere(t, u_segments=int(sides), v_segments=int(rings or max(3, sides // 2)), radius=1.0)
    else:
        bmesh.ops.create_icosphere(t, subdivisions=detail, radius=1.0)
    r3 = np.array(r, float) * np.ones(3)
    R = _rot(rot) if rot else np.eye(3)
    for v in t.verts:
        v.co = Vector(R @ (np.array(v.co[:]) * r3) + np.array(c, float))
    return t


def block(c, half, rot=None, taper=1.0, bevel=0.0):
    """A box: the body, head, limb or ear of a blocky creature, a hoof, a tooth, a pack on its back. c: its centre; half:
    its half sizes (x, y, z) measured to its faces; rot: (x, y, z) degrees, as a volume's. taper: the size of its +Z face
    over its -Z face, one number or (x, y): under 1 narrows the top (an ear, a snout once turned with rot), over 1 widens
    it. bevel: studs cut off every edge, which lets an edge catch the light (0: sharp, as a classic part's). 12
    triangles, 44 with a bevel. Give it to Creature.piece with smooth=False so its faces shade flat; boxes that overlap
    by a few hundredths of a stud at a joint hide the gap a bend would open."""
    t = bmesh.new()
    bmesh.ops.create_cube(t, size=2.0)
    h = np.array(half, float) * np.ones(3)
    tx, ty = (taper, taper) if isinstance(taper, (int, float)) else taper
    R = _rot(rot) if rot else np.eye(3)
    for v in t.verts:
        q = np.array(v.co[:]) * h
        if q[2] > 0:
            q[0], q[1] = q[0] * tx, q[1] * ty
        v.co = Vector(R @ q + np.array(c, float))
    if bevel > 0:
        bmesh.ops.bevel(t, geom=t.edges[:], offset=float(bevel), offset_type='OFFSET', segments=1, profile=0.5, affect='EDGES')
    bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
    return t


def leaf(base, tip, width, thick=0.04, bend=0.0, cup=0.0, up=(0, -1, 0), widest=0.4, point=1.0, root=0.6, steps=6, across=4):
    """A flat tapering blade with a rounded section: an ear, a fin, a feather, a petal, a flipper, a plate.
    From `base` (sunk in the body, `root` x width wide) to `tip`; widest (`width`) at `widest` of its length; point: under 1 a
    round tip, over 1 a sharp one. `up` is the side its front faces. bend: the tip curls toward the front by this share of
    its length; cup: the front hollows by this share of its width (an ear's bowl)."""
    a, b = np.array(base, float), np.array(tip, float)
    axis = b - a
    length = np.linalg.norm(axis)
    axis = axis / max(length, 1e-12)
    n = np.array(up, float)
    n = n - axis * (n @ axis)
    n = n / max(np.linalg.norm(n), 1e-12)
    side = np.cross(axis, n)
    t = bmesh.new()
    front, back = [], []
    for i in range(steps):  # the last row is the tip, a single vertex
        s = i / steps
        if s <= widest:
            half = 0.5 * width * (root + (1 - root) * math.sin(0.5 * math.pi * s / max(widest, 1e-6)))
        else:
            half = 0.5 * width * math.cos(0.5 * math.pi * (s - widest) / (1 - widest)) ** point
        mid = a + axis * (length * s) + n * (bend * length * s * s)
        rf, rb = [], []
        for j in range(across + 1):
            x = -1 + 2 * j / across
            bowl = -cup * 2 * half * (1 - x * x)
            lens = 0.5 * thick * math.sqrt(max(1 - x * x, 0.0)) * (1 - 0.5 * s)
            q = mid + side * (half * x) + n * bowl
            if j in (0, across):
                v = t.verts.new(q)
                rf.append(v)
                rb.append(v)
            else:
                rf.append(t.verts.new(q + n * lens))
                rb.append(t.verts.new(q - n * lens))
        front.append(rf)
        back.append(rb)
    apex = t.verts.new(a + axis * length + n * (bend * length))
    for rows, flipped in ((front, False), (back, True)):
        for r0, r1 in zip(rows, rows[1:]):
            for j in range(across):
                f = (r0[j], r0[j + 1], r1[j + 1], r1[j])
                t.faces.new(f[::-1] if flipped else f)
        for j in range(across):
            f = (rows[-1][j], rows[-1][j + 1], apex)
            t.faces.new(f[::-1] if flipped else f)
    t.faces.new(front[0][::-1] + back[0][1:-1])  # the root, closed
    bmesh.ops.recalc_face_normals(t, faces=t.faces[:])
    return t


def joined(*meshes):
    """Several piece meshes as one (freed): a paw's toes, a row of teeth, a mane's tufts, bound together as one piece."""
    out = bmesh.new()
    for t in meshes:
        made = {v: out.verts.new(v.co) for v in t.verts}
        for f in t.faces:
            out.faces.new([made[v] for v in f.verts])
        t.free()
    return out


_MATS = {}
PALETTE = ['#C9A27A', '#F3E9D8', '#5B4636', '#E07A5F', '#3D405B', '#81B29A', '#F2CC8F', '#9A8C98', '#22223B', '#FFFFFF']


def _material(look, color=None):
    name = 'M_' + look
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
        c = color or PALETTE[len(_MATS) % len(PALETTE)]
        _MATS[look] = c
        r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
        m.diffuse_color = (r ** 2.2, g ** 2.2, b ** 2.2, 1)
    return m


def _eye(azimuth, elevation):
    """The direction from the creature to the camera: azimuth 0 looks at its front (it faces -Y), 90 at its left side (+X),
    180 at its back; elevation raises the camera."""
    az, el = math.radians(azimuth), math.radians(elevation)
    return Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))


def _camera(lo, hi, azimuth, elevation, lens=None):
    """Where render's camera stands for a box: its place 'at', its 'right' and 'up', 'eye' (from the creature to it), and
    the frame it sees: 'ortho' its width in studs with no perspective, or 'tan' half of it as a tangent."""
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    reach = float(np.linalg.norm(hi - lo))
    if lens is not None and lens < 0.6:
        raise ValueError("render: lens is the camera's distance from the middle of the creature's box in lengths of that box "
                         '(its diagonal), 0.6 or more: nearer, the camera stands in the creature (None: no perspective)')
    d = _eye(azimuth, elevation)
    right = Vector((math.cos(math.radians(azimuth)), math.sin(math.radians(azimuth)), 0.0))
    up = d.cross(right)  # written out, so a view from straight above still turns with the azimuth
    at = Vector((lo + hi) / 2) + d * (reach * lens if lens else reach * 3 + 5)
    wide = 0.0  # the widest any corner of the box stands off the view axis
    for corner in ((x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])):
        v = Vector(corner) - at
        wide = max(wide, abs(v.dot(right)) / -v.dot(d), abs(v.dot(up)) / -v.dot(d))
    return {'at': list(at), 'right': list(right), 'up': list(up), 'eye': list(d),
            'ortho': None if lens else reach * 1.04, 'tan': wide * 1.04 if lens else None}


def bounds(objs):
    """The world box of the objects as they stand (posed, modifiers applied): (lo, hi)."""
    lo, hi = np.full(3, BIG), np.full(3, -BIG)
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        P = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get('co', P)
        P = P.reshape(-1, 3) @ np.array(o.matrix_world.to_3x3()).T + np.array(o.matrix_world.translation)
        ev.to_mesh_clear()
        if len(P):
            lo, hi = np.minimum(lo, P.min(0)), np.maximum(hi, P.max(0))
    return lo, hi


def render(objs, path, azimuth=35.0, elevation=12.0, size=512, mode='clay', hero_px=None, frame=None, lens=None):
    """One review render of the objects on a transparent background (PNG), from an orthographic camera, or with lens=N from a
    perspective one that looks at the middle of their box from N lengths of it (its diagonal) away: 4 is a distant picture,
    2.5 to 1.6 a model viewer's usual one, about 1 a close one with strong perspective (a wide creature's screenshot measured
    0.91); under 0.6 is refused.
    mode: 'clay' (one colour with cavity shading: judge the forms), 'looks' (each look its preview colour), 'paint' (the
    painted map under a light from above and in front, level from side to side: how it reads beside a lit reference),
    'flat' (the painted map with no light: the colours themselves, for ref_match.py
    compare), 'mask' (flat white: the outline, for ref_match.py). A shell among the objects (Creature.shell) is drawn
    see-through in every mode but 'mask'. hero_px: draw the creature that many pixels tall, as a
    player sees it at its closest; default fits it in the frame (the same scale from every angle). frame: (lo, hi) to fit
    instead of the objects' own box (keep one for all the frames of a clip)."""
    path = _file(path)
    objs = [objs] if isinstance(objs, bpy.types.Object) else list(objs)
    sc = bpy.context.scene
    lo, hi = (np.asarray(v, float) for v in (frame if frame is not None else bounds(objs)))
    cam = bpy.data.objects.get('CreatureCam')
    if cam is None:
        cam = bpy.data.objects.new('CreatureCam', bpy.data.cameras.new('CreatureCam'))
        cam.data.type = 'ORTHO'
    if cam.name not in sc.collection.objects and cam.name not in [o.name for o in sc.objects]:
        sc.collection.objects.link(cam)
    reach = float(np.linalg.norm(hi - lo))
    v = _camera(lo, hi, azimuth, elevation, lens)
    right, up, d, at = (Vector(v[k]) for k in ('right', 'up', 'eye', 'at'))
    cam.matrix_world = Matrix(((right.x, up.x, d.x, at.x), (right.y, up.y, d.y, at.y), (right.z, up.z, d.z, at.z), (0, 0, 0, 1)))
    cam.data.clip_end = reach * 8 + 100
    if lens:
        cam.data.type = 'PERSP'
        cam.data.sensor_fit = 'AUTO'
        cam.data.angle = 2 * math.atan(v['tan'])
    else:
        cam.data.type = 'ORTHO'
        cam.data.ortho_scale = (float(hi[2] - lo[2]) * size / hero_px) if hero_px else v['ortho']
    keep = {o.name: o.hide_render for o in sc.objects}
    saved = (sc.render.engine, sc.camera, sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage,
             sc.render.film_transparent, sc.render.filepath)
    view = sc.view_settings.view_transform, sc.view_settings.exposure
    tint = {}
    try:
        for o in sc.objects:
            o.hide_render = o not in objs
        sc.render.engine = 'BLENDER_WORKBENCH'
        sc.view_settings.view_transform = 'Standard'  # the default (AgX or Filmic) greys the colours a reference is compared with
        sc.view_settings.exposure = LIT if mode in ('paint', 'looks') else 0.0
        sh = sc.display.shading
        sh.light = 'FLAT' if mode in ('mask', 'flat') else 'STUDIO'
        if sh.light == 'STUDIO':
            # the default light stands to one side: the far side of a painted creature drew at 0.7 of the near side, where
            # this one is level left to right and brightest on top, as a reference is usually lit
            try:
                sh.studio_light = 'basic.sl' if mode in ('paint', 'looks') else 'Default'
            except TypeError:  # the light files are missing from this Blender
                pass
        sh.color_type = {'clay': 'SINGLE', 'mask': 'SINGLE', 'looks': 'MATERIAL', 'paint': 'TEXTURE', 'flat': 'TEXTURE'}[mode]
        sh.single_color = (1, 1, 1) if mode == 'mask' else (0.78, 0.74, 0.70)
        glass = [o for o in objs if 'shell' in o.keys()]
        if glass and mode == 'clay':  # a shell see-through, so the forms under it can be judged
            sh.color_type = 'OBJECT'
            for o in objs:
                tint[o.name] = tuple(o.color)
                o.color = (0.70, 0.84, 0.92, 0.3) if o in glass else (0.78, 0.74, 0.70, 1.0)
        sh.show_cavity = mode == 'clay'
        sh.show_specular_highlight = mode == 'clay'  # on a painted creature it draws a dark colour pale (dark ear backs read light grey)
        if mode == 'clay':
            sh.cavity_type = 'BOTH'
        sh.show_shadows = False
        sh.show_object_outline = False
        sc.display.render_aa = '8'
        sc.camera = cam
        sc.render.resolution_x = sc.render.resolution_y = size
        sc.render.resolution_percentage = 100
        sc.render.film_transparent = True
        sc.render.image_settings.file_format = 'PNG'
        sc.render.image_settings.color_mode = 'RGBA'
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
    finally:
        for o in sc.objects:
            if o.name in keep:
                o.hide_render = keep[o.name]
        (sc.render.engine, sc.camera, sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage,
         sc.render.film_transparent, sc.render.filepath) = saved
        sc.view_settings.view_transform, sc.view_settings.exposure = view
        for o in objs:
            if o.name in tint:
                o.color = tint[o.name]
    return path


LIT = 1.4  # stops: Workbench's studio light draws a colour at about half its value, and this brings a lit face back to it
VIEWS = {'front': (0, 8), 'left': (90, 8), 'back': (180, 8), 'quarter': (35, 18), 'rear': (215, 22), 'top': (0, 89)}


# capitals, digits and a few signs, 5 x 7 dots each: Blender's Python has no font to draw a label with
_GLYPHS = {ch: bytes.fromhex(rows) for ch, rows in {
    '0': '0E11131519110E', '1': '040C040404040E', '2': '0E11010204081F', '3': '1F02040201110E', '4': '02060A121F0202',
    '5': '1F101E0101110E', '6': '0608101E11110E', '7': '1F010204080808', '8': '0E11110E11110E', '9': '0E11110F01020C',
    'A': '0E1111111F1111', 'B': '1E11111E11111E', 'C': '0E11101010110E', 'D': '1C12111111121C', 'E': '1F10101E10101F',
    'F': '1F10101E101010', 'G': '0E11101711110F', 'H': '1111111F111111', 'I': '0E04040404040E', 'J': '0702020202120C',
    'K': '11121418141211', 'L': '1010101010101F', 'M': '111B1515111111', 'N': '11111915131111', 'O': '0E11111111110E',
    'P': '1E11111E101010', 'Q': '0E11111115120D', 'R': '1E11111E141211', 'S': '0F10100E01011E', 'T': '1F040404040404',
    'U': '1111111111110E', 'V': '11111111110A04', 'W': '1111111515150A', 'X': '11110A040A1111', 'Y': '1111110A040404',
    'Z': '1F01020408101F', ' ': '00000000000000', '-': '0000001F000000', '.': '00000000000C0C', ':': '000C0C000C0C00',
    '/': '01010204081010', '%': '18190204081303', '+': '0004041F040400', '=': '00001F001F0000', ',': '000000000C0408',
    '(': '02040808080402', ')': '08040202020408', '_': '0000000000001F'}.items()}


def _write(img, x, y, text, scale=2, colour=(1.0, 1.0, 1.0)):
    """Write `text` into a float picture (rows from the top) with its top left corner at (x, y): capitals, digits and
    - . : / % + = , ( ) _ (anything else is left blank), each dot `scale` pixels."""
    for i, ch in enumerate(str(text).upper()):
        for r, bits in enumerate(_GLYPHS.get(ch, _GLYPHS[' '])):
            for c in range(5):
                if bits >> (4 - c) & 1:
                    x0, y0 = x + (i * 6 + c) * scale, y + r * scale
                    img[max(y0, 0):y0 + scale, max(x0, 0):x0 + scale, :3] = colour


def sheet(objs, path, views=('front', 'left', 'quarter', 'rear'), modes=('clay',), size=384, cols=None, hero_px=None, background='auto',
          frame=None, labels=True):
    """A contact sheet: one row for each mode, one cell for each view (a name from VIEWS or (azimuth, elevation)), each
    labelled with its view and mode. Every cell fits its own view, the creature's longer side `size` pixels, so a wide or a
    long creature is not a sliver of a square cell (the views are then not at one scale). frame=(lo, hi), two corners in
    studs: a close-up of that box in every cell (a face, a paw), `size` pixels for its diagonal. hero_px: every cell at the
    creature's size on screen instead (render's hero_px), all at one scale. background: 'auto' (each cell dark, or light
    under a dark creature) or an (r, g, b)."""
    path = _file(path)
    objs = [objs] if isinstance(objs, bpy.types.Object) else list(objs)
    folder = os.path.dirname(path)
    lo, hi = bounds(objs)
    reach = float(np.linalg.norm(hi - lo))
    points = _solid(objs)[0] - (lo + hi) / 2
    cells, names = [], []
    for mode in modes:
        for i, view in enumerate(views):
            az, el = VIEWS[view] if isinstance(view, str) else view
            side = size
            if frame is None and not hero_px:  # as many pixels as put this view's longer side at `size`
                cam = _camera(lo, hi, az, el)
                seen = max(np.ptp(points @ np.array(cam['right'])), np.ptp(points @ np.array(cam['up'])), 1e-6)
                side = int(min(2048, max(size, round(size * reach * 1.04 / seen))))
            cells.append(render(objs, os.path.join(folder, f'_cell_{mode}_{i}.png'), az, el, side, mode, hero_px, frame))
            names.append(f"{view if isinstance(view, str) else f'az {az:g} el {el:g}'} {mode}")
    compose(cells, path, cols or len(views), background, labels=names if labels else None, fit=frame is None and not hero_px)
    for q in cells:
        os.remove(q)
    return path


def compose(cells, path, cols, background='auto', labels=None, fit=False):
    """Lay PNG files out in a grid on a plain ground and save it. labels: a text for each cell, written over its top left
    corner (capitals and digits). fit: each cell is cut to what it shows plus a margin, each column as wide as its widest
    cell and each row as tall as its tallest. background: an (r, g, b), or 'auto': each cell dark, or light when what it
    shows is dark (a black creature on the dark ground could not be read)."""
    path = _file(path)
    tiles = []
    for q in cells:
        img = bpy.data.images.load(q)
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        t = px.reshape(h, w, 4)[::-1]  # Blender's rows run bottom-up
        if fit:
            ys, xs = np.nonzero(t[..., 3] > 0.02)
            if len(xs):
                m = max(8, round(0.05 * max(np.ptp(xs), np.ptp(ys))))
                t = t[max(ys.min() - m, 0):ys.max() + m + 1, max(xs.min() - m, 0):xs.max() + m + 1]
        tiles.append(t)
    DARK, LIGHT = (0.16, 0.17, 0.2), (0.74, 0.75, 0.77)
    grounds = []
    for t in tiles:  # each cell on the ground it reads against: a dark creature on the dark one was a hole in the picture
        shown = t[..., :3][t[..., 3] > 0.5]
        dim = len(shown) and float((shown @ np.array((0.2126, 0.7152, 0.0722), np.float32)).mean()) < 0.32
        grounds.append((LIGHT if dim else DARK) if isinstance(background, str) else tuple(background))
    scale = 2 if max(max(t.shape[:2]) for t in tiles) >= 200 else 1
    band = 7 * scale + 8 if labels else 0
    rows = -(-len(tiles) // cols)
    wide = [max((t.shape[1] for t in tiles[c::cols]), default=0) for c in range(cols)]
    if labels:
        wide = [max(w, max((len(str(n)) * 6 * scale + 8 for n in labels[c::cols]), default=0)) for c, w in enumerate(wide)]
    high = [max(t.shape[0] for t in tiles[r * cols:(r + 1) * cols]) + band for r in range(rows)]
    out = np.ones((sum(high), sum(wide), 4), dtype=np.float32)
    out[..., :3] = DARK if isinstance(background, str) else tuple(background)
    for i, t in enumerate(tiles):
        r, c = i // cols, i % cols
        y, x = sum(high[:r]), sum(wide[:c])
        out[y:y + high[r], x:x + wide[c], :3] = grounds[i]
        ink = (0.08, 0.08, 0.1) if sum(grounds[i]) > 1.5 else (0.92, 0.92, 0.9)
        ty, tx = y + band + (high[r] - band - t.shape[0]) // 2, x + (wide[c] - t.shape[1]) // 2
        dst = out[ty:ty + t.shape[0], tx:tx + t.shape[1]]
        a = t[..., 3:4]
        dst[..., :3] = t[..., :3] * a + dst[..., :3] * (1 - a)
        if labels and i < len(labels) and labels[i]:
            _write(out, x + 4, y + 4, labels[i], scale, ink)
    img = bpy.data.images.new('_sheet', out.shape[1], out.shape[0], alpha=False)
    img.pixels.foreach_set(out[::-1].ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)
    return path


def turntable(objs, folder, azimuths=range(0, 360, 15), elevations=(0, 10, 20, 30, 45, 60, 90), size=160, lenses=(None,)):
    """Outline renders from every angle (and camera distance: render's lens) and an index.json, for `ref_match.py fit` to find
    the view a reference was drawn from. Returns the index: [{'file', 'azimuth', 'elevation', 'lens'}]."""
    folder = os.path.abspath(folder)
    os.makedirs(folder, exist_ok=True)
    index = []
    frame = bounds([objs] if isinstance(objs, bpy.types.Object) else objs)
    for lens in lenses:
        for el in elevations:
            for az in azimuths:
                name = f'az{round(az) % 360:03d}_el{round(el):02d}' + (f'_d{round(lens * 100):03d}' if lens else '') + '.png'
                render(objs, os.path.join(folder, name), az, el, size, 'mask', frame=frame, lens=lens)
                index.append({'file': name, 'azimuth': az % 360, 'elevation': el, 'lens': lens})
    with open(os.path.join(folder, 'index.json'), 'w') as f:
        json.dump(index, f)
    return index


def _ref_match(python, *args):
    """What ref_match.py prints, run by the system Python: it needs numpy and Pillow, and Blender's Python has no Pillow."""
    exe = python or shutil.which('python') or shutil.which('python3') or shutil.which('py')
    if not exe:
        raise RuntimeError('match: no Python on the PATH to run ref_match.py with (numpy and Pillow): pass python=PATH')
    r = subprocess.run([exe, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ref_match.py'), *map(str, args)],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError('match: ' + (r.stderr.strip() or r.stdout.strip() or f'ref_match.py failed under {exe}'))
    return json.loads(r.stdout)


def _solid(objs):
    """The objects as they stand (posed, modifiers applied) in world space: their points, and a tree to cast lines on."""
    dg = bpy.context.evaluated_depsgraph_get()
    V, T, n = [], [], 0
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        P, t = np.empty(len(me.vertices) * 3), np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
        me.vertices.foreach_get('co', P)
        me.loop_triangles.foreach_get('vertices', t)
        ev.to_mesh_clear()
        V.append(P.reshape(-1, 3) @ np.array(o.matrix_world.to_3x3()).T + np.array(o.matrix_world.translation))
        T.append(t.reshape(-1, 3) + n)
        n += len(V[-1])
    V, T = np.vstack(V), np.vstack(T)
    return V, BVHTree.FromPolygons(V.tolist(), T.tolist())


def _aim(view, objs):
    """A view's azimuth, elevation and lens for these objects. A view that carries the camera's place ('at', in studs:
    solve_view's) is turned into the angles and the distance that put render's camera there, whatever the objects' box."""
    at = view.get('at')
    if at is None:
        return view['azimuth'], view['elevation'], view.get('lens')
    lo, hi = bounds(objs)
    d = np.asarray(at, float) - (lo + hi) / 2
    far = float(np.linalg.norm(d))
    return (round(math.degrees(math.atan2(d[0], -d[1])) % 360, 2), round(math.degrees(math.asin(d[2] / far)), 2),
            max(0.6, far / float(np.linalg.norm(hi - lo))))


def _pin(tree, one, two):
    """Where a feature seen on both sides of the creature lies, from the lines of its two points ((origin, unit direction)
    each), read two ways: 'lines', where the two pass nearest once one is mirrored (the gap between them plus how far that
    place lies from the skin: right for a feature that stands proud, a ball eye above the head; wrong seen near the front,
    where the lines run side by side), and 'skin', where each first meets the skin (the gap between one place and the
    other's mirror image: right for a feature on the skin, from any side). The better reading: (studs apart, the left one's
    place, which), or None when neither can be made."""
    (o, d), (o2, d2) = one, two
    m, dm = o2 * (-1, 1, 1), d2 * (-1, 1, 1)
    along, e, f = d @ dm, d @ (o - m), dm @ (o - m)
    best = None
    if 1 - along * along >= 0.117:  # 20 degrees and more between them
        P1, P2 = o + d * (along * f - e) / (1 - along * along), m + dm * (f - along * e) / (1 - along * along)
        off = tree.find_nearest(Vector((P1 + P2) / 2))[3]
        best = (float(np.linalg.norm(P1 - P2)) + float(off or 0.0), (P1 + P2) / 2, 'lines')
    h1, h2 = tree.ray_cast(Vector(o), Vector(d))[0], tree.ray_cast(Vector(o2), Vector(d2))[0]
    if h1 is not None and h2 is not None:
        h1, h2 = np.array(h1), np.array(h2) * (-1, 1, 1)
        if best is None or float(np.linalg.norm(h1 - h2)) < best[0]:
            best = (float(np.linalg.norm(h1 - h2)), (h1 + h2) / 2, 'skin')
    if best is None:
        return None
    return best[0], (abs(float(best[1][0])), float(best[1][1]), float(best[1][2])), best[2]


def _pin_cost(solid, lo, hi, azimuth, elevation, lens, pins, align):
    """How badly a view explains the pins (_pin): the mean of how far apart each lands, in heights of the creature; None
    when none can be read. align: how the reference's bbox lies on the box of the objects as that camera sees them
    (ref_match fit's)."""
    V, tree = solid
    cam = _camera(lo, hi, azimuth, elevation, lens)
    at, right, up, eye = (np.array(cam[k], float) for k in ('at', 'right', 'up', 'eye'))
    w = V - at
    deep = -(w @ eye) if lens else 1.0
    U, W = (w @ right) / deep, (w @ up) / deep
    u0, du, w1, dw = U.min(), U.max() - U.min(), W.max(), W.max() - W.min()
    ax, bx, ay, by = align

    def line(x, y):
        u, v = u0 + (ax * x + bx) * du, w1 - (ay * y + by) * dw
        o, d = (at, -eye + right * u + up * v) if lens else (at + right * u + up * v, -eye)
        return o, d / np.linalg.norm(d)

    tall = max(float(hi[2] - lo[2]), 1e-6)
    read = [_pin(tree, line(*one), line(*two)) for one, two in pins.values()]
    read = [min(1.0, r[0] / tall) for r in read if r is not None]
    return sum(read) / len(read) if read else None


def _sight(found):
    """The line a point of the reference picture is seen along through a match's or a solve_view's camera: line(x, y) in
    fractions of the reference's bbox gives (a point on it, its unit direction); and about the creature's height."""
    cam, frame = found['camera'], found['shape']['frame']
    x0, y0, x1, y1 = frame['bbox']
    at, right, up, eye = (np.array(cam[k], float) for k in ('at', 'right', 'up', 'eye'))
    tall = (y1 - y0) * frame['scale'] / cam['size'] * (cam['ortho'] or 2 * cam['tan'] * float(np.linalg.norm(at)))

    def line(x, y):
        u = (frame['scale'] * (x0 + x * (x1 - x0)) + frame['shift'][0]) / cam['size'] - 0.5
        v = 0.5 - (frame['scale'] * (y0 + y * (y1 - y0)) + frame['shift'][1]) / cam['size']
        if cam['ortho']:
            return at + (right * u + up * v) * cam['ortho'], -eye
        d = -eye + (right * u + up * v) * 2 * cam['tan']
        return at, d / np.linalg.norm(d)

    return line, tall


def match(objs, ref, folder, near=None, view=None, lenses=(None, 4.0, 2.5, 1.6, 1.1), paint=False, size=768, mask=None, python=None,
          pins=None, rows=None, light=(), marks=()):
    """The view a reference picture was drawn from, and the objects scored against it from that view (ref_match.py).

    The camera is searched in tables of outline renders: every 15 degrees round the creature, then every 3 near the best
    with each of `lenses` (render's lens: None is a drawing's flat view), moving on while the best lies on the table's edge,
    then every degree, then the lens again (as near as 0.6). Found within 8 degrees of straight in front, behind, a side or
    above, that straight view with no perspective is taken when it scores within 0.01 of the best: a drawing's view, which
    the search otherwise misses by 1 to 4 degrees, differently each time. For 2D art drawn front or side on, giving
    view={'azimuth': 0, 'elevation': 0, 'lens': None} (90 for the left side) skips the search.
    near=(azimuth, elevation), or a 'view', skips the first table; view= searches nothing and scores from that camera, so two
    rounds differ by the model alone. A view is an earlier result's 'view', solve_view's (it carries 'at', the camera's place
    in studs, and stays there as the model changes), or any {'azimuth', 'elevation', 'lens'}.
    pins={name: ((x, y), (x2, y2))}: a feature seen on both sides of the creature and lying on its skin or close above it
    (the eyes), both points in fractions of the reference's bbox. An outline that hardly changes with the view (a ball, a
    tube seen side on) leaves the elevation and the distance open; among the views it scores within 0.01 of the best, the
    one is taken through which each pin's two points land as twins: where their two lines meet, at the skin, or where each
    first meets the skin. Seen from the front a pair holds the azimuth and says nothing of the elevation. A pinned
    feature already built in the wrong place pulls toward the view it was placed through: leave it out of objs until the
    view is settled.
    mask: the reference's own mask file when its cut needed a hand (ref_match.py mask). paint=True compares the painted
    colours too, unlit (after creature_paint): rows= is the palette.json that `ref_match.py palette REF --out DIR` wrote
    when the reference was read, so every round is scored against the same rows with the same ids (without it they are
    measured again the same way); light= the ids of rows that are light and not paint (a highlight, glass over the page),
    left out of the result; marks= the ids of rows that are paint whatever they look like (a dark marking the palette takes
    for its neighbour's shade), which then pass by their own colour only. Pose the armature like the reference first when
    it is not drawn standing at rest.

    Writes folder/overlay.png (the reference, the render, and both: grey agrees, orange is in the reference only, blue in the
    render only) and folder/view.png (clay from that view). Returns
    'view': {'azimuth', 'elevation', 'lens'} (and 'at' when it was given one);
    'fit': None for view=, else {'best' (the view taken, as its table scored it: azimuth, elevation, lens, iou, mirrored, and
      pins: how far the pins miss, in heights), 'margin' (to the best view 10 degrees or more away, in the table of 3
      degree steps), 'confidence' ('low': best under 0.6 or margin under
      0.02; 'high': margin 0.05 or more), 'within' ({'azimuth': [lo, hi], 'elevation': [lo, hi], 'lens': [nearest, farthest]}:
      the views that score within 0.01 of the best, None for no perspective), 'notes'};
    'shape': ref_match compare's report: 'iou', 'missing' and 'extra' ({'total', 'grid', 'blobs'}: fractions of the
      reference's area, and its patches from the largest, none listed when all are specks), 'outline' ('mean', 'p95', 'max'
      in percent of the bbox height, 'step': one pixel in that measure), 'edges', 'thin' (limbs thinner or thicker than
      drawn), profiles, 'frame', and 'palette' (None without paint=True): 'result' ('pass' when no row fails) and
      'colours', each row with its id, 'verdict' and 'why' (ref_match.py's docstring lists the fields);
    'pins': with pins=, {name: {'at': the feature's place (the left one), 'apart': how far its two points are from landing
      there as twins, in studs, 'by': 'lines' (where the two lines meet) or 'skin' (where they meet the skin)}} through the
      final camera;
    'notes': what to know before trusting the result: the search's (the same list as fit['notes']) and a pin that does not
      land (empty for view= with no pins);
    'overlay', 'clay' (paths), 'ref' (the reference's path), 'camera' (what locate() needs). beside() draws the reference
    and the model side by side from it."""
    objs = [objs] if isinstance(objs, bpy.types.Object) else list(objs)
    ref, folder = os.path.abspath(ref), os.path.abspath(folder)
    cut = ['--mask', os.path.abspath(mask)] if mask else []
    scored = os.path.abspath(rows) if rows else None  # the search below has rows of its own
    box = bounds(objs)
    solid = _solid(objs)
    sides = sorted(box[1] - box[0])
    long = float(sides[2] / max(sides[1], 1e-6))  # how many times longer than its middle side the creature is
    TIE = 0.01
    tables, turned = {}, []

    def search(name, azimuths, elevations, lenses, score):
        table = os.path.join(folder, name)
        # ref_match fit scores a short side of 24 + score / 8 px: the renders must hold that many (a body 7 times longer than
        # tall was 22 px tall in a 160 px render)
        side = min(1024, max(score * 5 // 4, round((24 + score // 8) * long / 0.85)))
        index = {e['file']: e for e in turntable(objs, table, azimuths, elevations, side, lenses)}
        found = _ref_match(python, 'fit', ref, table, '--size', score, '--top', len(index), *cut)
        shutil.rmtree(table, ignore_errors=True)
        rows = []
        for r in found['top']:
            e, (ax, bx, ay, by) = index[r['file']], r['align']
            # a symmetric creature seen mirrored is the same creature seen from across it
            rows.append({'azimuth': -e['azimuth'] % 360 if r['mirrored'] else e['azimuth'], 'elevation': e['elevation'], 'lens': e['lens'],
                         'iou': r['iou'], 'mirrored': r['mirrored'], 'align': [ax, 1 - ax - bx, ay, by] if r['mirrored'] else [ax, bx, ay, by]})
        best = rows[0]
        level = [r for r in rows if r['iou'] >= best['iou'] - (TIE if score >= 128 else 2 * TIE)]
        # a picture is seldom taken from behind or from below: among views the outline cannot tell apart, one that shows the
        # front from above leads (an outline is the same from behind, and a tube's from any height)
        def odd(r):
            return 90 < r['azimuth'] < 270, r['elevation'] < 0

        lead = min(level, key=lambda r: (*odd(r), -r['iou']))
        if odd(lead) != odd(best):
            turned.append(f"azimuth {best['azimuth']} elevation {best['elevation']} fits the outline as well ({best['iou']} against {lead['iou']}): "
                          'the view that shows the front from above is taken; pass near= when the picture shows the back or the underside')
            best = lead
        level = [r for r in level if odd(r) == odd(best)]
        if pins:  # and among those, the one through which the pins' lines meet at the skin (they meet as well seen from behind)
            for r in level:
                r['pins'] = _pin_cost(solid, *box, r['azimuth'], r['elevation'], r['lens'], pins, r['align'])
            seen = [r for r in level if r['pins'] is not None]
            if 2 * len(seen) > len(level):
                best = min(seen, key=lambda r: (round(r['pins'], 3), -r['iou']))
            else:
                tables['blind'] = True
        for r in rows:
            r.pop('align')
        tables.setdefault(name, []).extend(rows)
        tables['best'] = best
        return best['azimuth'], best['elevation'], best['lens'], found

    def span(centre, reach, step, lo=None, hi=None):
        values = [centre + i * step for i in range(-reach, reach + 1)]
        return sorted({min(max(v, lo), hi) if lo is not None else v for v in values})

    fit = None
    if view is not None:
        az, el, lens = _aim(view, objs)
    else:
        notes = []
        if near is None:
            az, el, lens, first = search('_table1', range(0, 360, 15), (0, 10, 20, 30, 45, 60, 90), (None,), 64)
            # the finer table says 'more than one angle fits' better, and which of front and back was taken is said below
            notes += [n for n in first['notes'] if 'more than one angle fits' not in n and not ('front from back' in n and turned)]
        else:
            az, el = _aim(near, objs)[:2] if isinstance(near, dict) else near
            az, el = round(az), round(el)
        for _ in range(4):  # while the best lies on the table's edge, the answer is further on
            azimuths, elevations = span(az, 4, 3), span(el, 3, 3, -30, 90)
            az, el, lens, wide = search('_table2', azimuths, elevations, lenses, 128)
            if (az - azimuths[0]) % 360 and (az - azimuths[-1]) % 360 and (el not in (elevations[0], elevations[-1]) or el in (-30, 90)):
                break
        az, el, lens, _ = search('_table3', span(az, 2, 1), span(el, 2, 1, -30, 90), (lens,), 256)
        for _ in range(4):
            closer = [None] + ([lens * v for v in (0.8, 0.9, 1.0, 1.12, 1.25) if lens * v >= 0.6] if lens else [8.0, 6.0])  # no perspective is tried again
            was, lens = lens, search('_table4', (az,), (el,), closer, 256)[2]
            if not was or not lens or 0.85 < lens / was < 1.2:
                break
        # a drawing is made from straight in front, from the side or from above: when that view with no perspective fits
        # the outline as well as the one found a few degrees off it, it is the view
        straight_note = None
        square = round(az / 90) * 90 % 360
        level_el = 0 if abs(el) <= 8 else 90 if el >= 82 else None
        if (level_el is not None and abs((az - square + 180) % 360 - 180) <= 8 and (az, el, lens) != (square, level_el, None)
                and not (pins and not tables.get('blind'))):
            before = tables['best']
            search('_table5', sorted({az, square}), sorted({el, level_el}), [None] + ([lens] if lens else []), 256)
            rows = tables['_table5']
            top = max(r['iou'] for r in rows)
            straight = [r for r in rows if r['azimuth'] == square and r['elevation'] == level_el and r['iou'] >= top - TIE]
            if straight:
                best = min(straight, key=lambda r: r['lens'] is not None)  # with no perspective first
                name = 'top' if level_el else {0: 'front', 90: 'left side', 180: 'back', 270: 'right side'}[square]
                straight_note = (f"the straight {name} view{'' if best['lens'] else ' with no perspective'} fits the outline as well "
                                 f"({best['iou']} against {top} at azimuth {az} elevation {el}): taken, as a drawing is made; pass "
                                 'near= or view= to keep another')
                az, el, lens, tables['best'] = square, level_el, best['lens'], best
            else:
                tables['best'] = before
        # which of the three the outline holds: the views of the 3 degree table that score within TIE of its best
        rows = tables['_table2']
        top = max(r['iou'] for r in rows)
        level = [r for r in rows if r['iou'] >= top - TIE]
        turn = sorted((r['azimuth'] - az + 180) % 360 - 180 for r in level)
        far = [r['lens'] for r in level]
        within = {'azimuth': [round((az + turn[0]) % 360), round((az + turn[-1]) % 360)],
                  'elevation': [min(r['elevation'] for r in level), max(r['elevation'] for r in level)],
                  'lens': [min((v for v in far if v), default=None), None if None in far else max(far)]}
        loose = [what for what, wide_ in (('azimuth', turn[-1] - turn[0]), ('elevation', within['elevation'][1] - within['elevation'][0])) if wide_ >= 12]
        if len({v for v in far}) == len(set(lenses)) and len(set(lenses)) > 1:
            loose.append("camera's distance")
        # a straight view taken on a drawing's habit answers 'which of these angles': the outline's own doubt is in `within`
        notes += [n for n in wide['notes'] if n not in notes and not (straight_note and 'more than one angle fits' in n)] + turned[:1]
        if straight_note:
            notes.append(straight_note)
            loose = []
        if pins and tables.get('blind'):
            notes.append('the pins are seen along one line from these views (the front or the back), so they could not choose among them')
        if loose and pins and not tables.get('blind'):
            notes.append(f"the outline does not hold the {', the '.join(loose)}: the pins chose among the views it scores within {TIE}")
        elif loose:
            notes.append(f"the outline does not hold the {', the '.join(loose)} (views that far apart score within {TIE}: a round body, "
                         'or a tube seen side on). Any of them serves the outline; to place inner features, pass pins= (a pair '
                         'on the skin, seen off the front: the eyes) or mark pairs for solve_view')
        fit = {'best': tables['best'], 'margin': wide['margin'], 'confidence': wide['confidence'], 'within': within, 'notes': notes}
    lens = round(lens, 2) if lens else None
    cam = _camera(*box, az, el, lens)
    w = solid[0] - np.array(cam['at'])
    deep = -(w @ np.array(cam['eye'])) if lens else 1.0
    wide, high = np.ptp((w @ np.array(cam['right'])) / deep), np.ptp((w @ np.array(cam['up'])) / deep)
    # a long creature fills only a strip of a square render: 768 px left a 7:1 body 101 px tall, and its outline numbers
    # moved in steps of half a percent
    size = int(min(2048, max(size, round(256 * max(wide, high) / max(min(wide, high), 1e-6)))))
    shot = render(objs, os.path.join(folder, 'match.png'), az, el, size, 'flat' if paint else 'mask', lens=lens)
    clay = render(objs, os.path.join(folder, 'view.png'), az, el, size, 'clay', lens=lens)
    extra = (['--ref-mask', os.path.abspath(mask)] if mask else []) + (['--rows', scored] if scored else [])
    for flag, ids in (('--light', light), ('--paint', marks)):
        if ids:
            extra += [flag, ','.join(str(i) for i in ids)]
    shape = _ref_match(python, 'compare', ref, shot, '--out', folder, *extra)
    kept = {'at': list(view['at'])} if view is not None and view.get('at') is not None else {}
    found = {'ref': ref, 'view': {'azimuth': az, 'elevation': el, 'lens': lens, **kept}, 'fit': fit,
             'shape': shape, 'overlay': shape.get('overlay_png'), 'clay': clay,
             'camera': {**cam, 'size': size}, 'notes': fit['notes'] if fit else []}
    if pins:
        line = _sight(found)[0]
        found['pins'] = {}
        # a point is marked to about a hundredth of the picture: further apart than this the two are not twins here
        slack = max(0.04 * float(box[1][2] - box[0][2]), 0.02 * float(sides[2]))
        for name, (one, two) in pins.items():
            read = _pin(solid[1], line(*one), line(*two))
            found['pins'][name] = ({'at': None, 'apart': None, 'by': None} if read is None else
                                   {'at': tuple(round(v, 3) for v in read[1]), 'apart': round(read[0], 3), 'by': read[2]})
            if read is not None and read[0] > slack:
                found['notes'].append(f'pin {name}: its two points land {read[0]:.2f} studs apart through this view (over {slack:.2f}), so '
                                      'they are not one feature and its twin as this camera sees them: check both points on the '
                                      'picture; if they are right, the view is not, or the feature is built in the wrong place')
    return found


def _picture(path):
    """A picture file's pixels, rows from the top: float RGBA (h, w, 4)."""
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)[::-1]


def _sized(px, high):
    """A picture drawn `high` pixels tall (each new pixel the mean of the old ones it covers, or the two nearest)."""
    h, w = px.shape[:2]
    wide = max(1, round(w * high / h))
    if high < h:  # smaller: average blocks, then the remainder below
        k = h // high
        if k > 1:
            px = px[:h // k * k, :w // k * k].reshape(h // k, k, w // k, k, 4).mean((1, 3))
            h, w = px.shape[:2]
    y = np.clip((np.arange(high) + 0.5) * h / high - 0.5, 0, h - 1)
    x = np.clip((np.arange(wide) + 0.5) * w / wide - 0.5, 0, w - 1)
    y0, x0 = np.floor(y).astype(int), np.floor(x).astype(int)
    y1, x1 = np.minimum(y0 + 1, h - 1), np.minimum(x0 + 1, w - 1)
    fy, fx = (y - y0)[:, None, None], (x - x0)[None, :, None]
    top = px[y0][:, x0] * (1 - fx) + px[y0][:, x1] * fx
    low = px[y1][:, x0] * (1 - fx) + px[y1][:, x1] * fx
    return top * (1 - fy) + low * fy


def _png(px, path):
    """Save float RGBA pixels (rows from the top) as a PNG."""
    img = bpy.data.images.new('_picture', px.shape[1], px.shape[0], alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(px[::-1], dtype=np.float32).ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)
    return path


def beside(objs, found, path, mode='paint', size=768):
    """The reference and the model side by side, each cut to its own box and drawn `size` pixels tall: the picture to judge
    a likeness in. The overlay's panels are a third of its width and its render is unlit; here the model is drawn in `mode`
    (render's: 'paint' lit as a reference usually is, 'flat', 'looks', 'clay') through the camera of found, match()'s
    result. Pose the armature as for the match. Returns the path."""
    path = _file(path)
    objs = [objs] if isinstance(objs, bpy.types.Object) else list(objs)
    view = found['view']
    lens = view.get('lens')
    lo, hi = bounds(objs)
    cam = _camera(lo, hi, view['azimuth'], view['elevation'], lens)
    w = _solid(objs)[0] - np.array(cam['at'])
    deep = -(w @ np.array(cam['eye'])) if lens else 1.0
    high = max(float(np.ptp((w @ np.array(cam['up'])) / deep)), 1e-6)
    frame = 2 * cam['tan'] if lens else cam['ortho']
    side = int(min(3072, max(256, round(size * frame / high))))  # the render in which the model stands `size` pixels tall
    folder = os.path.dirname(path)
    shot = _picture(render(objs, os.path.join(folder, '_beside_model.png'), view['azimuth'], view['elevation'], side, mode, lens=lens))
    os.remove(os.path.join(folder, '_beside_model.png'))
    ys, xs = np.nonzero(shot[..., 3] > 0.02)
    shot = shot[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    ref = _picture(found['ref'])
    x0, y0, x1, y1 = found['shape']['frame']['bbox']
    m = round(0.03 * (y1 - y0))
    ref = ref[max(y0 - m, 0):y1 + m, max(x0 - m, 0):x1 + m]
    cells = [_png(_sized(ref, round(size * ref.shape[0] / max(y1 - y0, 1))), os.path.join(folder, '_beside_0.png')),
             _png(_sized(shot, size), os.path.join(folder, '_beside_1.png'))]
    compose(cells, path, 2, labels=['reference', f"model {mode} az {view['azimuth']:g} el {view['elevation']:g}"])
    for q in cells:
        os.remove(q)
    return path


def solve_view(ref, points, height=None, top=None, front=None, origin=None, flat=False, near=None, mask=None, python=None):
    """The camera a reference picture was taken from and where its marked points lie, before any model exists (ref_match.py
    view). For a creature whose outline is mostly thin limbs the outline search finds no view until the limbs are right;
    marked joints find it at once, and give the skeleton its first places.

    points: {name: spec}, every (x, y) in fractions of the reference's bbox as grid.png shows them:
      ((x, y), (x2, y2))            the same feature on both sides of the creature (eyes, ear tips, knees, shoulders)
      ((x, y), (x2, y2), 'floor')   such a pair that stands on the floor (paws, hooves, leg tips)
      ((x, y), 'mid') or (x, y)     a point of the middle plane (nose tip, tail tip, the top of the head): located, but it does
      ((x, y), 'floor')             not help find the camera, and neither does a single point on the floor
    A pair counts 1 toward the camera and a pair on the floor 2: 6 are needed with a pair on the floor (5 for a drawing
    with flat=True), more make it sure, spread along the body and at different heights. Which of a pair's two points
    comes first does not matter.
    height, top: the creature's height in studs and the marked point that is its highest; without them lengths are in
    picture heights. front: a marked point of its front end (a nose, a front paw): the same points fit a creature seen from
    behind and facing away, and with no front named it is taken to face the camera. origin: where the creature stands
    along its length, which one picture does not say: the marked point that lies at y = 0, or (name, y) for one whose y
    is known (a model already built has its own: name a point of it, or the camera is placed that far off along the
    body); default: the point of the middle plane seen at the centre of the picture's box is y = 0. flat=True: a drawing
    with no perspective. near=(azimuth, elevation): look around that view only. mask: as match.

    Returns 'view' (pass it to match(view=): it carries 'at', the camera's place in studs, so the camera stays there as the
    model changes; None for a flat view, which is its angles alone), 'points': {name: (x, y, z)} (of a pair, the left one;
    its twin is at -x), 'side' (which side a pair's first point was), 'rms' and 'miss' (how far the points fall from where
    they were marked, in percent of the bbox height: 0.5 to 1 is careful marking), 'dropped' (pairs that do not sit as twins:
    a raised paw, a turned head, or a slip; left out), 'trust' (how far the azimuth and elevation move, and the range of the
    lens, for a marking error of 1 percent), 'confidence' and 'notes'. locate() takes the result as it takes match's."""
    args = ['view', os.path.abspath(ref), '--points', json.dumps(points)]
    origin, at_y = (origin, 0.0) if origin is None or isinstance(origin, str) else origin
    for flag, value in (('--height', height), ('--top', top), ('--front', front), ('--origin', origin)):
        if value is not None:
            args += [flag, value]
    if near is not None:
        near = (near['azimuth'], near['elevation']) if isinstance(near, dict) else near
        args += ['--near', f'{near[0]},{near[1]}']
    found = _ref_match(python, *args, *(['--flat'] if flat else []), *(['--mask', os.path.abspath(mask)] if mask else []))
    if at_y:  # the whole answer moved along the body: the floor and the middle plane stay where they are
        for place in list(found['points'].values()) + [found['camera']['at']] + ([found['view']['at']] if found['view'].get('at') else []):
            place[1] = round(place[1] + at_y, 4)
    return {**found, 'ref': os.path.abspath(ref)}


def locate(found, points, on=None, detail=False):
    """Where points of the reference picture lie on the creature, in studs, seen through the camera match() found.

    found: match()'s result, or solve_view's. points: {name: (x, y)} or {name: ((x, y), where)}, x and y in fractions of the
    reference's bbox as ref_match.py writes them on grid.png and in measure's points (x from the left, y from the top). A
    picture point is a line through the creature, and `where` says what stops it: 'mid' (the default: the creature's middle
    plane, for a nose tip, a chin, the line of the back and belly, a tail), 'floor' (a sole), ('x', 0.4), ('y', v) or
    ('z', v) (a coordinate you know), 'surface' (the skin of on=, the built mesh or meshes: a marking on a flank, an eye
    whose twin is hidden), or a second point (x2, y2): the same feature on the creature's other side, which needs no other
    knowledge (ear tips, eyes, a pair of paws). Returns {name: (x, y, z)}; of a pair, the left one's place (its twin is at
    -x).

    A point seen edge on (the middle plane from the front or the back, the floor from under 15 degrees up) has no answer and
    raises, as does a pair seen within 20 degrees of one line (from the front or the back: name a coordinate instead), and a
    pair whose two lines pass more than a tenth of the creature's height apart: those are not one feature and its twin as
    this camera sees them. detail=True returns {name: {'at', 'miss', 'off'}} instead and raises for no miss: 'miss' is how
    far apart a pair's two lines pass (studs: near 0 through the right camera, so it ranks cameras), 'off' how far the place
    lies from the skin of on= (an eye located off the head is a wrong camera or a wrong head). The numbers are as good as
    the camera: locate after the first match to set the proportions, match again, and locate again once the outline
    agrees."""
    line, tall = _sight(found)
    tree = None
    if on is not None:
        tree = on[1] if isinstance(on, tuple) else _solid([on] if isinstance(on, bpy.types.Object) else list(on))[1]
    out = {}
    for name, spec in points.items():
        xy, where = (spec, 'mid') if isinstance(spec[0], (int, float)) else spec[:2]
        o, d = line(*xy)
        miss = None
        if where == 'surface':
            if tree is None:
                raise ValueError(f"locate: {name}: 'surface' needs on=, the built mesh")
            P = tree.ray_cast(Vector(o), Vector(d))[0]
            if P is None:
                raise ValueError(f'locate: {name} misses the mesh from this view: the point lies outside its outline (check the point, or match again)')
            P = np.array(P)
        elif isinstance(where, str) or isinstance(where[0], str):
            if isinstance(where, str) and where not in ('mid', 'floor'):
                raise ValueError(f"locate: {name}: where is 'mid', 'floor', 'surface', ('x', v), ('y', v), ('z', v) or the twin's (x, y)")
            axis, value = {'mid': (0, 0.0), 'floor': (2, 0.0)}[where] if isinstance(where, str) else ('xyz'.index(where[0]), float(where[1]))
            if abs(d[axis]) < 0.26:
                raise ValueError(f'locate: {name} is seen edge on from this view (within 15 degrees), so the picture does not say '
                                 'how far along it lies: name another coordinate you know, or its twin')
            P = o + d * (value - o[axis]) / d[axis]
        else:
            o2, d2 = line(*where)
            o2, d2 = o2 * (-1, 1, 1), d2 * (-1, 1, 1)  # the twin's line, mirrored onto this side: the two meet at the feature
            a, b, c, e, f = d @ d, d @ d2, d2 @ d2, d @ (o - o2), d2 @ (o - o2)
            if a * c - b * b < 0.117:  # within 20 degrees of one line
                raise ValueError(f'locate: {name} and its twin are seen along one line from this view (the front or the back), '
                                 "so the picture does not say how far along the body they lie: name one with ('y', v), or "
                                 "'surface' when it lies on the skin")
            P1, P2 = o + d * (b * f - c * e) / (a * c - b * b), o2 + d2 * (a * f - b * e) / (a * c - b * b)
            miss = float(np.linalg.norm(P1 - P2))
            if miss > 0.1 * tall and not detail:
                raise ValueError(f'locate: {name}: the two points pass {miss:.2f} studs apart, so they are not '
                                 'one feature and its twin as this camera sees them: check both points, or match again')
            P = (P1 + P2) / 2
            P[0] = abs(P[0])
        place = tuple(round(float(v), 3) for v in P)
        if detail:
            off = None if tree is None else round(float(tree.find_nearest(Vector(P))[3]), 3)
            out[name] = {'at': place, 'miss': None if miss is None else round(miss, 3), 'off': off}
        else:
            out[name] = place
    return out


def count(ob):
    """Triangles of the object as it will export (modifiers applied)."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    ev.to_mesh_clear()
    return n


def check(ob, arm, cap=19000, painted=True):
    """The gate before a creature leaves Blender: {'ok', 'errors', 'warnings', 'tris', 'verts', 'bones'}. painted=False
    is the same gate for a mesh not painted yet, without the material and UV errors: run it on a build(draft='final')
    once the shape is settled, so a fold or an unbound vertex is not first found after the clips are made. Errors are what
    Roblox refuses, drops or draws wrong: over `cap` triangles (Roblox simplifies a mesh past 20,000), a vertex with no bone
    or more than 4, weights that do not sum to 1, a bone named like the mesh (it comes back as that MeshPart and the rig
    loses the bone), a part wound inside out, a face folded over itself, more than one material, no UVs or UVs outside the
    map. Warnings: open or non-manifold edges, deform bones no vertex follows (the Importer drops them unless Keep Zero
    Influence Bones is on), side names a mirror cannot pair (.L, Left)."""
    errors, warnings = [], []
    me = ob.data
    tris = count(ob)
    if tris > cap:
        errors.append(f'{tris} triangles, over the cap of {cap}')
    deform = [b.name for b in arm.data.bones if b.use_deform]
    names = [b.name for b in arm.data.bones]
    if ob.name in names or me.name in names:
        errors.append(f'a bone is named {ob.name}, like the mesh: rename one of them')
    odd = [n for n in names if re.search(r'(\.[LR]$|Left|Right)', n)]
    if odd:
        warnings.append(f'{len(odd)} bones use .L/.R or Left/Right ({odd[0]}): use _L and _R, which every mirror here pairs')
    groups = {g.index: g.name for g in ob.vertex_groups if g.name in deform}
    none = many = off = 0
    followed = set()
    for v in me.vertices:
        ws = [(g.weight, groups[g.group]) for g in v.groups if g.group in groups and g.weight > 1e-6]
        if not ws:
            none += 1
            continue
        if len(ws) > 4:
            many += 1
        if abs(sum(w for w, _ in ws) - 1.0) > 1e-3:
            off += 1
        followed.update(n for _, n in ws)
    if none:
        errors.append(f'{none} vertices follow no bone')
    if many:
        errors.append(f'{many} vertices follow more than 4 bones (Roblox keeps 4)')
    if off:
        errors.append(f'{off} vertices have weights that do not sum to 1')
    idle = [n for n in deform if n not in followed]
    if idle:
        warnings.append(f'{len(idle)} deform bones have no vertex ({", ".join(idle[:4])}): the Importer drops them unless Keep Zero Influence '
                        'Bones is on; a clip still plays without them')
    flipped = inside_out(ob)
    if flipped:
        errors.append(f'{len(flipped)} parts are wound inside out (triangles, volume: {flipped[:3]})')
    bm = bmesh.new()
    bm.from_mesh(me)
    open_edges = sum(1 for e in bm.edges if not e.is_manifold)
    bm.free()
    if open_edges:
        warnings.append(f'{open_edges} open or non-manifold edges')
    try:
        import roblox_rig
        found = roblox_rig.folds([ob])
        if found:
            errors.append(f'the mesh folds over itself (area in square studs, where): {found[ob.name]}')
    except ImportError:
        warnings.append('roblox_rig is not importable: folds were not checked')
    if painted and len(me.materials) > 1:
        errors.append(f'{len(me.materials)} materials: a skinned mesh takes one (creature_paint.paint leaves one)')
    if painted and not me.uv_layers:
        errors.append('no UVs: paint it first (creature_paint.paint)')
    elif me.uv_layers:
        uv = np.empty(len(me.loops) * 2, dtype=np.float32)
        me.uv_layers.active.data.foreach_get('uv', uv)
        if len(uv) and (uv.min() < -1e-4 or uv.max() > 1 + 1e-4):
            errors.append('UVs lie outside the map (0..1)')
    return {'ok': not errors, 'errors': errors, 'warnings': warnings, 'tris': tris, 'verts': len(me.vertices), 'bones': len(deform)}


def export(ob, arm, path, cap=19000, shells=None):
    """The creature as one FBX for Roblox (roblox_rig.export_skinned: 1 unit = 1 stud, deform bones only, no leaf bones, no
    animation, no textures), after check() passes. Returns check()'s report with 'path'. shells: build()'s 'shells'; each
    is written at rest to its own FBX beside the creature's, <file>_<Name>.fbx, and listed in 'shells' ({'name', 'path',
    'bone', 'tris', 'color', 'alpha', 'material'}): import it with its scene position kept, colour it, and hold it on its
    bone (creature_studio.py hold)."""
    report = check(ob, arm, cap)
    if not report['ok']:
        raise ValueError('export: ' + '; '.join(report['errors']))
    path = _file(path)
    import roblox_rig
    roblox_rig.export_skinned(ob, arm, path)
    out = {**report, 'path': path}
    if shells:
        out['shells'] = []
        for o in shells:
            about = json.loads(o['shell'])
            still = bpy.data.objects.new(about['name'], o.data.copy())  # no armature on it: a rigid mesh where it stands, named as the part
            bpy.context.scene.collection.objects.link(still)
            file = f"{os.path.splitext(path)[0]}_{about['name']}.fbx"
            try:
                roblox_rig.export_pieces([still], file)
            finally:
                me = still.data
                bpy.data.objects.remove(still)
                bpy.data.meshes.remove(me)
            out['shells'].append({**about, 'path': file, 'tris': len(o.data.polygons)})
    return out


# ------------------------------------------------------------------------------------------------------------ into Studio
def _pixels(path, grey=False):
    """A PNG's pixels as RGBA bytes, top row first (EditableImage's order)."""
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[::-1]
    if grey:
        px = np.concatenate([np.repeat(px[..., :1], 3, axis=2), np.ones((h, w, 1), np.float32)], axis=2)
    return w, h, (np.clip(px, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8).tobytes()


def _shell_data(o, centre):
    """A shell for the bundle: its render vertices at rest about its own middle, in Roblox's axes, and where that middle
    stands from the creature's."""
    me = o.data
    me.calc_loop_triangles()
    lv = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get('vertex_index', lv)
    ln = np.empty(len(me.loops) * 3, dtype=np.float32)
    me.corner_normals.foreach_get('vector', ln)
    ln = ln.reshape(-1, 3)
    key = np.concatenate([lv[:, None].astype(np.int64), np.round(ln * 500).astype(np.int64)], axis=1)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    tl = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
    me.loop_triangles.foreach_get('loops', tl)
    V = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get('co', V)
    m = np.array(o.matrix_world)
    V = V.reshape(-1, 3) @ m[:3, :3].T.astype(np.float32) + m[:3, 3].astype(np.float32)
    swap = lambda a: np.stack([-a[:, 0], a[:, 2], a[:, 1]], axis=1)
    P, N = swap(V[lv[first]]), swap(ln[first])
    mid = (P.min(0) + P.max(0)) / 2.0
    pack = lambda a: base64.b64encode(np.ascontiguousarray(a).tobytes()).decode('ascii')
    about = json.loads(o['shell'])
    return {'Name': about['name'], 'Bone': about['bone'], 'Color': [int(about['color'][i:i + 2], 16) for i in (1, 3, 5)],
            'Transparency': round(1.0 - about['alpha'], 3), 'Material': about['material'],
            'Vertices': int(len(P)), 'Faces': int(len(tl) // 3), 'At': [round(float(v), 5) for v in mid - centre],
            'P': pack((P - mid).astype('<f4')), 'N': pack(np.clip(np.round(N * 127), -127, 127).astype(np.int8)),
            'F': pack(inverse.reshape(-1)[tl].astype('<u2'))}


def bundle(ob, arm, path, maps=None, name=None, shells=None):
    """The built creature as a JSON file for `creature_studio.py preview`, which rebuilds it in Studio with no upload:
    render vertices (split where the UVs or normals of a vertex differ), triangles, four weights a vertex, every bone's rest
    head and parent. Each map's pixels are written beside it as raw bytes, <file name>_<Slot>.rgba (4 bytes a pixel: a
    1024 map is 4 MB), named in the JSON: the side files travel with it. maps: {'Color': png, 'Rough': png, 'Metal': png,
    'Normal': png} (creature_paint's files). Blender (x, y, z) becomes Roblox (-x, z, y): the creature faces -Z, stands on
    y = 0. shells: build()'s 'shells', carried as rigid meshes with their bone, colour, transparency and material; the
    preview holds each on its bone. Returns {'path', 'files' (the side files' paths), 'vertices', 'faces', 'size',
    'maps', 'shells' (their names)}."""
    flipped = inside_out(ob)
    if flipped:
        raise ValueError(f'{len(flipped)} parts are wound inside out ({flipped[:3]}): Roblox draws only the front of a face, so '
                         'they show their far inside; flip them (Mesh > Normals > Recalculate Outside)')
    me = ob.data
    me.calc_loop_triangles()
    nl = len(me.loops)
    lv = np.empty(nl, dtype=np.int32)
    me.loops.foreach_get('vertex_index', lv)
    ln = np.empty(nl * 3, dtype=np.float32)
    me.corner_normals.foreach_get('vector', ln)
    ln = ln.reshape(-1, 3)
    uv = np.zeros((nl, 2), dtype=np.float32)
    if me.uv_layers.active:
        flat = np.empty(nl * 2, dtype=np.float32)
        me.uv_layers.active.data.foreach_get('uv', flat)
        uv = flat.reshape(-1, 2)
    key = np.concatenate([lv[:, None].astype(np.int64), np.round(ln * 500).astype(np.int64), np.round(uv * 16384).astype(np.int64)], axis=1)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inverse = inverse.reshape(-1)
    if len(first) > 60000:
        raise ValueError(f'{len(first)} render vertices: Roblox meshes hold 60,000 (fewer hard edges and UV islands)')
    tl = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
    me.loop_triangles.foreach_get('loops', tl)
    faces = inverse[tl].reshape(-1, 3)
    V = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get('co', V)
    m = np.array(ob.matrix_world)
    V = V.reshape(-1, 3) @ m[:3, :3].T.astype(np.float32) + m[:3, 3].astype(np.float32)
    swap = lambda a: np.stack([-a[:, 0], a[:, 2], a[:, 1]], axis=1)
    P, N, UV = swap(V[lv[first]]), swap(ln[first]), uv[first]
    lo, hi = P.min(0), P.max(0)
    centre = (lo + hi) / 2.0
    bones = []

    def walk(b):
        bones.append(b)
        for child in b.children:
            walk(child)
    for b in arm.data.bones:
        if b.parent is None:
            walk(b)
    order = {b.name: i for i, b in enumerate(bones)}
    deform = {b.name for b in bones if b.use_deform}
    groups = {g.index: g.name for g in ob.vertex_groups if g.name in deform}
    BI = np.zeros((len(me.vertices), 4), dtype=np.uint8)
    BW = np.zeros((len(me.vertices), 4), dtype=np.uint8)
    loose = 0
    for v in me.vertices:
        ws = sorted(((g.weight, order[groups[g.group]]) for g in v.groups if g.group in groups and g.weight > 0), reverse=True)[:4]
        total = sum(w for w, _ in ws)
        if total <= 0:
            loose += 1
            continue
        q = [int(round(255 * w / total)) for w, _ in ws]
        q[0] += 255 - sum(q)  # the four bytes sum to 255 exactly
        for k, (_, b) in enumerate(ws):
            BI[v.index, k], BW[v.index, k] = b, q[k]
    if loose:
        raise ValueError(f'{loose} vertices have no bone weight: skin the mesh first')
    used = set(int(i) for i in np.unique(BI[BW > 0]))  # a bone no vertex follows is dropped by Studio's importer by default
    aw = np.array(arm.matrix_world)

    def head(b):
        h = aw[:3, :3] @ np.array(b.head_local) + aw[:3, 3]
        return [round(float(-h[0] - centre[0]), 5), round(float(h[2] - centre[1]), 5), round(float(h[1] - centre[2]), 5)]

    def pack(a):
        return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode('ascii')
    data = {
        'Name': name or ob.name, 'Vertices': int(len(P)), 'Faces': int(len(faces)),
        'Size': [round(float(v), 4) for v in hi - lo], 'Centre': [round(float(v), 4) for v in centre], 'Floor': round(float(lo[1]), 4),
        'P': pack((P - centre).astype('<f4')), 'N': pack(np.clip(np.round(N * 127), -127, 127).astype(np.int8)),
        'UV': pack(np.clip(np.round(np.stack([UV[:, 0], 1.0 - UV[:, 1]], axis=1) * 65535), 0, 65535).astype('<u2')),
        'F': pack(faces.astype('<u2')), 'BI': pack(BI[lv[first]]), 'BW': pack(BW[lv[first]]),
        'Bones': [{'Name': b.name, 'Parent': (order[b.parent.name] + 1) if b.parent else 0, 'Head': head(b),
                   'Weighted': bool(order[b.name] in used)} for b in bones],
        'Maps': {},
        'Shells': [_shell_data(o, centre) for o in (shells or [])],
    }
    path = _file(path)
    folder = os.path.dirname(path)
    side = []
    for slot, png in (maps or {}).items():
        if not png:
            continue
        w, h, raw = _pixels(png, grey=slot in ('Rough', 'Metal'))
        raw_name = f'{os.path.splitext(os.path.basename(path))[0]}_{slot}.rgba'
        with open(os.path.join(folder, raw_name), 'wb') as f:
            f.write(raw)
        data['Maps'][slot] = {'W': w, 'H': h, 'File': raw_name}
        side.append(os.path.join(folder, raw_name))
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, separators=(',', ':'))
    return {'path': path, 'files': side, 'vertices': data['Vertices'], 'faces': data['Faces'], 'size': data['Size'], 'maps': sorted(data['Maps']),
            'shells': [q['Name'] for q in data['Shells']]}
