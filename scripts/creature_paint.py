"""Colour for a creature built with creature_kit (references/rigs/creature-build.md): one UV atlas and one set of maps, painted
texel by texel from the volumes, so a colour's edge is as crisp as the map and never follows the triangles. Blender 4.5+.

    import creature_kit as ck, creature_paint as cp
    c.ball('Belly', ..., look='Cream')                         # an added volume colours the body it makes
    c.ball('Iris_L', (.3, -1.9, 2.8), .09, op='paint', look='Iris', mirror=True)   # a paint colours what lies inside it
    c.cone('Sock_FL', ..., op='paint', look='Cream', on='Fur', feather=.03, mirror=True)   # only over Fur, a soft edge
    built = c.build()
    maps = cp.paint(c, built['mesh'], LOOKS, out_dir, 'Fox')    # {'color', 'rough', 'metal', 'glow', 'size', 'texel', 'notes', ...}

LOOKS: {look: '#rrggbb' or {'base': '#rrggbb', 'shade': '#rrggbb' (its tone in creases; default a deeper, more saturated
base), 'rough': 0..1 (0.85; an eye or a wet nose about 0.25), 'metal': 0 or 1, 'glow': 0..1 (the emissive mask),
'grain': 0..1 (soft mottling, for fur or hide; 0 keeps a flat cartoon colour), 'grain_size': studs (0.15), 'studs': the
spacing in studs of a grid of small raised squares, as on a building brick, or {'spacing': studs, 'size': a stud's side
as a share of the spacing (0.5), 'depth': how strong its lit and shaded edges are, 0..1 (0.5), 'shape': 'square' or
'round', 'bricks': how many studs long a brick is (0: no seams)}}}. A blocky creature's look: {'base': '#8A8F99',
'studs': 0.5}; one built of bricks: {'base': '#8A8F99', 'studs': {'spacing': 0.77, 'size': 0.48, 'bricks': 2}}.

Seams part the bricks of a look that names 'bricks': a thin groove between the rows of studs of a face, and in each row
one every that many studs, a row out of step with the next by half a brick, rounded down to whole studs (a face two studs
wide shows one brick in a row and two in the next; bricks 1 is a plain grid). A seam is a line in the shade over a line in
the light, SEAM of the spacing wide and never under 3 texels, with the normal map leaning into it. It runs between studs
and only on a face that holds studs, and it is never wider than the gap between two of them: studs that stand close
narrow it, and studs that touch leave none.

The looks come, in this order, from: the added volume a body texel lies on (and a piece's own look); a cut that names a look
(a mouth's inside); the paints, each over what came before. A paint is any volume with op='paint': a ball for a spot, an iris
or a cheek, a cone for a stripe, a sock or a mouth line, a box for a saddle. It is a region of space, so it mirrors, never
stretches and has no resolution of its own. A region of space holds both faces of a thin piece: facing=(x, y, z) keeps a
paint to the surface that looks that way (an ear's inside: the direction the ear's front faces; a belly: (0, 0, -1)).

The map follows what is painted, at hero_px. Its size is the smallest that gives a marking one texel a screen pixel at the
creature's closest usual view: a longer side of 256, 512 or 1024 pixels (max_size raises the ceiling) and a shorter side the
same, a half or a quarter of it, whichever shape the islands fill on the fewest texels (a long body takes a wide map; Roblox
takes a map that is not square). An island that is one flat colour all over (one look without grain, no paint's edge and
no other look on it) is drawn at half the texels a side, since only its soft creases vary, and ignores a texels= raise:
texels= is for a part that carries a marking. paint() notes a mark under 4 texels wide on the surface (it blurs away), a
paint that covers nothing, a raise that only plain parts were given, and a map that hero size outgrows or that is mostly
empty, with what takes its room.

Studs are drawn into the maps, a skinned mesh having one texture and no surface types. A stud is a small flat square
standing a little proud of the face: a thin line along its top and its left edge in the light, one along its bottom and
its right edge in the shade, its face a touch lighter than the look and every tone the look's own, with no outline;
'round' draws a lighter disc with a rim under it. The grid is laid on the surface in studs, not on the map, so a stud is
as large on one piece as on the next whatever their texels. On a flat face (triangles in one plane: a box's side) it is
the face's own: rows along the face's edges however the box is turned, as many studs as a side is spacings long (one
where a stud and half a gap still fit), centred on the face, so the margin is even, no stud is cut by an edge and the
rows of a box's sides meet at its edges. A curved surface has no face to centre on: where it is smooth-shaded its grid is
laid from the middle of its connected part, on the plane it faces most, and a flat-shaded facet too small for a stud
carries none. The roughness stays the look's, and <name>_normal.png carries the studs' edges (tangent space, green up:
the OpenGL form Roblox and Blender read). A paint over a studded look keeps its own colour and is studded only when its
own look asks for studs. The edge lines are a tenth of the stud wide and never under 2 texels of the map; under 6 texels
across a stud they cannot be, and paint() notes it with what to pass.
"""
import contextlib
import json
import math
import os
import zlib

import bpy
import numpy as np
from mathutils import kdtree

import creature_kit as ck

GAP = 2.0     # screen pixels at hero size between two islands of the atlas: 2 texels or more on a map that reaches hero size
SIDES = (256, 512, 1024, 2048, 4096)   # a map's longer side, in pixels
SHAPES = (1, 2, 4)                     # a map's width over its height
THIN = 4.0    # texels across a mark, under which it blurs away
NEAR = 1.05   # a texel this many screen pixels wide still counts as one: a twentieth is not worth a map of twice the texels
HAND = 1.0    # UV units across the layout handed to Blender's packer: at 0.3 it was twice as fast and kept 1.75 texels of a gap of 2
STUD = {'size': 0.5, 'depth': 0.5, 'shape': 'square', 'bricks': 0}  # a stud's side as a share of the spacing, its edges' strength 0..1, its form, the studs a brick is long
SEAM = 0.06         # a seam between two bricks, as a share of the spacing: half of it in the shade, half in the light
STUD_RIM = 0.1      # the lines along a square stud's edges and the rim under a round one, as a share of its side or diameter
STUD_LEAN = 0.9     # radians the normal map leans over a stud's edge at depth 1
STUD_MIN = 6.0      # texels across a stud, under which its lines cannot stay 2 texels wide and blur


def _hex(c):
    c = c.lstrip('#')
    return np.array([int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])


def _linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def unwrap(ob, margin=0.006, angle=66.0, shape=None):
    """One atlas for the whole creature: islands by facing (Blender's smart projection, which splits the surface where
    faces turn more than `angle` degrees apart), every island at its faces' `texels` share of one texel density, packed.

    shape: the map's width over its height, 1, 2 or 4 (Roblox takes a map that is not square). Default: a square, unless
    the islands fill a wider map a fifth better: a long body's strips lie along a square's diagonal and leave most of it
    empty. margin: the gap between two islands as a share of the map's height (exact on a map 0.6 full; along the width a
    wide map gets `shape` times it). paint() lays the atlas out itself when the mesh has no UVs, with what it knows of the
    looks and of hero size: call this only for an atlas without paint, or to choose `angle`; paint() then keeps it.
    Returns {'fill': the share of the map used, 'area': the surface in square studs, 'shape', 'islands': how many}."""
    with _bare(ob.data):
        lay = _spread(ob, angle)
        tried = [_pack(ob, lay, s, margin * math.sqrt(lay['weighted'] / (0.6 * s))) for s in ((shape,) if shape else SHAPES)]
        best = tried[0]
        for t in tried[1:]:
            if t['fill'] > 1.2 * tried[0]['fill'] and t['fill'] > best['fill']:
                best = t
        _keep(ob, best)
    area = float(lay['a']['area'].sum())
    return {'fill': round(best['fill'], 3), 'area': round(area, 2), 'shape': best['shape'], 'islands': lay['count']}


@contextlib.contextmanager
def _bare(me):
    """The mesh without its materials while its atlas is laid out: Blender's packer fits the islands to the shape of a
    material's image, so a second layout made after a map four times as wide as high came out stretched and 0.19 full
    where the first was 0.59."""
    held = list(me.materials)
    slot = np.empty(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get('material_index', slot)
    me.materials.clear()
    try:
        yield
    finally:
        for m in held:
            me.materials.append(m)
        me.polygons.foreach_set('material_index', slot)
        me.update()


def _edit(ob):
    """Edit mode on `ob` alone with every face and every UV selected: what the UV operators act on."""
    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='SELECT')


def _uv(me, to=None):
    """Every face corner's place on the map, (corners, 2); with `to`, written instead."""
    data = me.uv_layers.active.data
    if to is not None:
        data.foreach_set('uv', np.ascontiguousarray(to, dtype=np.float32).ravel())
        me.update()
        return to
    uv = np.empty(len(me.loops) * 2, dtype=np.float32)
    data.foreach_get('uv', uv)
    return uv.reshape(-1, 2).astype(np.float64)


def _face(me, name, default):
    """A face attribute as an array, or `default` for every face when the mesh has none of that name."""
    out = np.full(len(me.polygons), default, dtype=np.float32)
    if name in me.attributes:
        me.attributes[name].data.foreach_get('value', out)
    return out


def _spread(ob, angle, flat=None, level=1.0):
    """Islands by facing, each scaled about its own middle to its share of the texel density in UV units a stud: they
    overlap until _pack places them. flat, level: see _shares. Returns what _pack needs: {'a': the mesh's arrays,
    'island': each triangle's, 'count', 'corner': each face corner's island, 'share' and 'plain': an island each, 'uv',
    'weighted': the surface in square studs, each island's counted share x share times}."""
    me = ob.data
    if not me.uv_layers:
        me.uv_layers.new(name='UVMap')
    _edit(ob)
    # correct_aspect would stretch the projection to a material's image: the map's shape is chosen after it, by _pack.
    # The margin only keeps two islands from being laid corner on corner here, where they would read as one
    bpy.ops.uv.smart_project(angle_limit=math.radians(angle), island_margin=0.001, correct_aspect=False, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    a = _arrays(ob)
    island, count = _islands(a)
    share, plain = _shares(_face(me, 'texels', 1.0), flat, a, island, count, level)
    corner = np.zeros(len(me.loops), dtype=np.int64)
    corner[a['loops'].reshape(-1)] = np.repeat(island, 3)
    drawn, area = np.bincount(island, a['uv_area'], count), np.bincount(island, a['area'], count)
    k = np.where(drawn > 1e-20, share * np.sqrt(area / np.maximum(drawn, 1e-20)), 0.0)
    uv = _uv(me)
    mid = _middles(uv, corner, count)
    uv = mid[corner] + (uv - mid[corner]) * k[corner][:, None]
    return {'a': a, 'island': island, 'count': count, 'corner': corner, 'share': share, 'plain': plain, 'uv': uv,
            'weighted': float((a['area'] * share[island] ** 2).sum())}


def _middles(uv, corner, count):
    """The mean of each island's corners on the map: (islands, 2)."""
    n = np.maximum(np.bincount(corner, minlength=count), 1)
    return np.stack([np.bincount(corner, uv[:, i], count) / n for i in (0, 1)], 1)


def _islands(a):
    """Each triangle's island on the map, and how many there are: triangles that share a corner of the map (the same vertex
    at the same place) are one island."""
    place = np.round(a['tri_uv'].reshape(-1, 2) * (1 << 20)).astype(np.int64)
    _, corner = np.unique(np.concatenate([a['verts'].reshape(-1, 1).astype(np.int64), place], 1), axis=0, return_inverse=True)
    T = corner.reshape(-1, 3)
    label = ck.islands(T, int(corner.max()) + 1 if len(corner) else 0)
    _, island = np.unique(label[T[:, 0]], return_inverse=True)
    return island.reshape(-1), (int(island.max()) + 1 if len(island) else 0)


def _shares(texels, flat, a, island, count, level):
    """Each island's share of the texel density (at share 2 its texels are half as wide as at share 1): the mean of its
    faces' `texels` (an eye or a face asks for more of the map than a flank). An island that is one flat colour all over
    (`flat` names one look, 0 or more, on every one of its faces: see _plain) takes `level` at most, raise or no raise:
    nothing on it has an edge a texel could sharpen. Returns (share, which islands are plain), an island each."""
    share = np.bincount(island, texels[a['poly']].astype(np.float64), count) / np.maximum(np.bincount(island, minlength=count), 1)
    plain = np.zeros(count, dtype=bool)
    if flat is not None and level < 1.0:
        look = flat[a['poly']].astype(np.int64)
        lo, hi = np.full(count, 1 << 30), np.full(count, -1)
        np.minimum.at(lo, island, look)
        np.maximum.at(hi, island, look)
        plain = (lo == hi) & (lo >= 0)
        share = np.where(plain, np.minimum(share, level), share)
    return share, plain


def _along(uv, corner, count):
    """Every island turned about its middle to the angle (of 36, 5 degrees apart) at which the box round it is smallest,
    the box's longer side along u."""
    order = np.argsort(corner, kind='stable')
    first = np.searchsorted(corner[order], np.arange(count))
    mid = _middles(uv, corner, count)
    d = (uv - mid[corner])[order]
    least, angle = np.full(count, np.inf), np.zeros(count)
    for deg in range(0, 180, 5):
        t = math.radians(deg)
        x, y = d[:, 0] * math.cos(t) + d[:, 1] * math.sin(t), d[:, 1] * math.cos(t) - d[:, 0] * math.sin(t)
        w = np.maximum.reduceat(x, first) - np.minimum.reduceat(x, first)
        h = np.maximum.reduceat(y, first) - np.minimum.reduceat(y, first)
        better = w * h < least * (1 - 1e-9)
        angle = np.where(better, t + np.where(h > w, math.pi / 2, 0.0), angle)
        least = np.where(better, w * h, least)
    c, s = np.cos(angle)[corner], np.sin(angle)[corner]
    d = uv - mid[corner]
    return mid[corner] + np.stack([d[:, 0] * c + d[:, 1] * s, d[:, 1] * c - d[:, 0] * s], 1)


def _pack(ob, lay, shape, gap, turn=None):
    """Blender's packer on the islands of `lay` for a map `shape` times as wide as it is high: {'shape', 'uv', 'fill': the
    share of the map covered, 'density': the map's heights a stud at share 1}. The packer fills a square, so for a wide map
    every island is first turned to lie along u and u is divided by `shape`: packed without turning, the square it fills
    is that map. gap: studs between two islands (the packer adds half of it round each; along u a wide map gets `shape`
    times it). turn: let the packer turn the islands as it likes (default: for a square map only)."""
    me = ob.data
    turn = shape == 1 if turn is None else turn
    uv = lay['uv'] if turn else _along(lay['uv'], lay['corner'], lay['count'])
    unit = HAND * math.sqrt(0.6 / max(lay['weighted'], 1e-12))
    _uv(me, uv * unit / np.array([shape, 1.0]))
    _edit(ob)
    # 'ADD' takes the margin in the units the islands are in: the default, 'SCALED', multiplies it by the layout's own
    # scale, so the more islands there were the wider the gaps grew (9 texels of a 1024 map round 71 islands, 17 round 1,161)
    bpy.ops.uv.pack_islands(rotate=turn, scale=True, margin_method='ADD', margin=gap / 2 * unit, shape_method='CONCAVE')
    bpy.ops.object.mode_set(mode='OBJECT')
    uv = _uv(me)
    uv -= np.floor(uv.min(0) + 1e-6)  # the packer fills the tile nearest the islands it was handed
    t = uv[lay['a']['loops']]
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    fill = float(0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum())
    return {'shape': shape, 'uv': uv, 'fill': fill, 'density': math.sqrt(shape * fill / max(lay['weighted'], 1e-12))}


def _keep(ob, pack, key=None):
    """Write a pack's UVs and note on the object what they are (ob['atlas']): the map's shape, a checksum of the UVs (the
    note is believed only while they are unchanged) and, for an atlas paint() laid out, the key of what it was laid out for."""
    _uv(ob.data, pack['uv'])
    ob['atlas'] = json.dumps({'shape': pack['shape'], 'uv': _stamp(ob.data), 'key': key})


def _stamp(me):
    """A checksum of the UVs as they are stored."""
    return zlib.crc32(_uv(me).astype(np.float32).tobytes())


def _tag(ob):
    """The note unwrap() or paint() left about the atlas ({'shape', 'key'}), or None when the UVs are not theirs or have
    been changed since."""
    try:
        tag = json.loads(ob.get('atlas') or 'null')
    except (TypeError, ValueError):
        return None
    if not isinstance(tag, dict) or not ob.data.uv_layers or tag.get('uv') != _stamp(ob.data):
        return None
    return tag


def _fit(density, shape, px, sides):
    """(width, height, reached) of the smallest map of this shape on which a texel at share 1 is no wider than a screen
    pixel at hero size (`px` studs), give or take NEAR; the largest of `sides` and False when none is. density: the map's
    heights a stud."""
    for w in sides:
        if 1.0 / (density * max(w // shape, 1)) <= NEAR * px:
            return w, max(w // shape, 1), True
    return sides[-1], max(sides[-1] // shape, 1), False


def _lay_out(ob, flat, px, sides, level, square, key):
    """paint()'s own atlas: the islands at their shares (a plain one at `level`), GAP screen pixels apart, on the map that
    reaches hero size with the fewest texels. A square is packed twice, turned by the packer and turned beforehand, and
    the better one kept: the packer's fill scatters by about 0.02 from one handing over to the next. A map 2 or 4 times
    as wide is packed only when it could reach hero size on fewer texels than the square does."""
    with _bare(ob.data):
        lay = _spread(ob, 66.0, flat, level)
        gap = GAP * px

        def rank(pack):
            w, h, reached = _fit(pack['density'], pack['shape'], px, sides)
            return (0, w * h, -pack['density'] * h) if reached else (1, -pack['density'] * h, w * h)
        best = min((_pack(ob, lay, 1, gap, turn) for turn in (True, False)), key=rank)
        need = lay['weighted'] / (NEAR * px) ** 2  # the texels a map would hold were it full
        for shape in () if square else SHAPES[1:]:
            w, h, reached = _fit(best['density'], best['shape'], px, sides)
            # worth a pack when it could do with fewer texels, or fill the same number better than a map under half full
            fewer = lambda s: s * (s // shape) < w * h or (s * (s // shape) == w * h and best['fill'] < 0.5)
            if reached and any(fewer(s) and need / (s * (s // shape)) < 0.8 for s in sides):
                best = min(best, _pack(ob, lay, shape, gap), key=rank)
        _keep(ob, best, key)


def _arrays(ob):
    """The mesh as arrays, a row a triangle unless said: 'V' and 'N' (a vertex each: place and normal), 'verts' and 'loops'
    (its three vertices and face corners), 'poly' (its face), 'look' (a face each), 'area' (square studs) and, when the
    mesh has UVs, 'tri_uv' (its corners on the map) and 'uv_area' (its share of the map)."""
    me = ob.data
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    loops = np.empty(n * 3, dtype=np.int32)
    verts = np.empty(n * 3, dtype=np.int32)
    poly = np.empty(n, dtype=np.int32)
    me.loop_triangles.foreach_get('loops', loops)
    me.loop_triangles.foreach_get('vertices', verts)
    me.loop_triangles.foreach_get('polygon_index', poly)
    V = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', V)
    N = np.empty(len(me.vertices) * 3)
    me.vertex_normals.foreach_get('vector', N)
    V, N, verts, loops = V.reshape(-1, 3), N.reshape(-1, 3), verts.reshape(-1, 3), loops.reshape(-1, 3)
    look = np.empty(len(me.polygons), dtype=np.int32)
    if 'look' in me.attributes:
        me.attributes['look'].data.foreach_get('value', look)
    else:
        me.polygons.foreach_get('material_index', look)
    P = V[verts]
    area = 0.5 * ck._len(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]))
    out = {'V': V, 'N': N, 'verts': verts, 'loops': loops, 'poly': poly, 'look': look, 'area': area}
    if me.uv_layers.active:
        tri_uv = _uv(me)[loops]
        e1, e2 = tri_uv[:, 1] - tri_uv[:, 0], tri_uv[:, 2] - tri_uv[:, 0]
        out['tri_uv'], out['uv_area'] = tri_uv, 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])
    return out


def _raster(tri_uv, width, height=None):
    """Which triangle covers each texel's centre on a map `width` by `height` texels (height: default the width): (triangle
    (height, width) or -1, barycentric (height, width, 3)); row 0 is v = 0. A triangle too small to hold any centre takes
    the texel its own middle lies in when no other has it, so an island smaller than a texel is still painted its own
    colour and not what spreads in from its neighbour."""
    height = width if height is None else height
    p = tri_uv * np.array([width, height], dtype=np.float64)
    ax, ay, bx, by, cx, cy = p[:, 0, 0], p[:, 0, 1], p[:, 1, 0], p[:, 1, 1], p[:, 2, 0], p[:, 2, 1]
    den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    x0 = np.floor(p[:, :, 0].min(1)).astype(np.int64)
    y0 = np.floor(p[:, :, 1].min(1)).astype(np.int64)
    span = np.maximum(np.ceil(p[:, :, 0].max(1)).astype(np.int64) - x0, np.ceil(p[:, :, 1].max(1)).astype(np.int64) - y0) + 1
    fid = -np.ones((height, width), dtype=np.int32)
    bary = np.zeros((height, width, 3), dtype=np.float32)
    ok = np.abs(den) > 1e-12
    lo, m, top = 0, 4, int(span.max()) if len(span) else 0
    while lo < top:
        sel = np.nonzero(ok & (span > lo) & (span <= m))[0]
        offs = np.arange(m)
        for chunk in np.array_split(sel, len(sel) * m * m // 1_500_000 + 1):
            if not len(chunk):
                continue
            px = x0[chunk][:, None, None] + offs[None, None, :]
            py = y0[chunk][:, None, None] + offs[None, :, None]
            g = lambda a: a[chunk][:, None, None]
            X, Y = px + 0.5 - g(cx), py + 0.5 - g(cy)
            l0 = (g(by - cy) * X + g(cx - bx) * Y) / g(den)
            l1 = (g(cy - ay) * X + g(ax - cx) * Y) / g(den)
            l2 = 1.0 - l0 - l1
            inside = (l0 >= -1e-4) & (l1 >= -1e-4) & (l2 >= -1e-4) & (px >= 0) & (px < width) & (py >= 0) & (py < height)
            ti, yi, xi = np.nonzero(inside)
            rows, cols = py[ti, yi, 0], px[ti, 0, xi]
            fid[rows, cols] = chunk[ti]
            bary[rows, cols] = np.stack([l0[inside], l1[inside], l2[inside]], -1)
        lo, m = m, m * 2
    lone = ok.copy()
    lone[fid[fid >= 0]] = False
    mx, my = np.floor(p[:, :, 0].mean(1)).astype(np.int64), np.floor(p[:, :, 1].mean(1)).astype(np.int64)
    lone = np.nonzero(lone & (mx >= 0) & (mx < width) & (my >= 0) & (my < height))[0]
    lone = lone[fid[my[lone], mx[lone]] < 0]
    fid[my[lone], mx[lone]] = lone
    bary[my[lone], mx[lone]] = 1.0 / 3.0
    return fid, bary


def _dilate(img, mask, steps):
    """Covered texels spread `steps` texels into the empty ones around them, so a blurred or mip-mapped island does not pick
    up the background at its seams."""
    img, mask = img.copy(), mask.copy()
    for _ in range(steps):
        acc = np.zeros_like(img)
        cnt = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            m = np.roll(np.roll(mask, dy, 0), dx, 1)
            acc += np.roll(np.roll(img, dy, 0), dx, 1) * m[..., None]
            cnt += m
        grow = (~mask) & (cnt > 0)
        img[grow] = acc[grow] / cnt[grow][:, None]
        mask = mask | grow
    return img, mask


def _noise(P, size, seed=0.0):
    """Soft value noise in space (two octaves), -1..1."""
    out = np.zeros(len(P))
    amp, total = 1.0, 0.0
    for octave in range(2):
        q = P / size * (2 ** octave) + 17.3 * octave + seed
        i = np.floor(q)
        f = q - i
        f = f * f * (3 - 2 * f)
        acc = np.zeros(len(P))
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    h = np.sin((i[:, 0] + dx) * 127.1 + (i[:, 1] + dy) * 311.7 + (i[:, 2] + dz) * 74.7) * 43758.5453
                    h = h - np.floor(h)
                    w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                    acc += h * w
        out += amp * (2 * acc - 1)
        total += amp
        amp *= 0.5
    return out / total


def _studs(name, look):
    """A look's stud grid as (spacing in studs, a stud's side or diameter in studs, depth 0..1, 'square' or 'round'), or
    None when it asks for none: 'studs' is the spacing, or {'spacing', 'size', 'depth', 'shape', 'bricks'} (bricks, how
    many studs long a brick is, is checked here and read by paint())."""
    asked = look.get('studs')
    if not asked:
        return None
    asked = dict(asked) if isinstance(asked, dict) else {'spacing': asked}
    unknown = sorted(set(asked) - {'spacing', *STUD})
    if unknown or 'spacing' not in asked:
        raise ValueError(f"paint: the studs of the look {name!r} take 'spacing' (studs from one to the next) and may take 'size', "
                         f"'depth', 'shape' and 'bricks'{': not ' + ', '.join(unknown) if unknown else ''}")
    if not isinstance(asked.get('bricks', 0), int) or isinstance(asked.get('bricks', 0), bool) or asked.get('bricks', 0) < 0:
        raise ValueError(f"paint: the studs of the look {name!r}: bricks is how many studs long a brick is, a whole number "
                         f"(0: no seams); got {asked['bricks']!r}")
    spacing, size, depth, shape = float(asked['spacing']), *(asked.get(k, STUD[k]) for k in ('size', 'depth', 'shape'))
    if spacing <= 0 or not 0 < size <= 1 or not 0 <= depth <= 1 or shape not in ('square', 'round'):
        raise ValueError(f"paint: the studs of the look {name!r}: spacing is over 0 studs, size over 0 and up to 1 (a share of the "
                         f"spacing), depth 0 to 1, shape 'square' or 'round'; got {spacing:g}, {size:g}, {depth:g}, {shape!r}")
    return spacing, float(size) * spacing, float(depth), shape


def _grid(a, corner, least):
    """Where studs can be laid, from the mesh alone. A face is a stretch of triangles in one plane, joined edge to edge: a
    box's side however it is shaded, a level cut, a large facet. Returns {'face': each triangle's face or -1, 'smooth':
    which triangles are smooth-shaded (a corner normal turned from the triangle's own), 'part': each triangle's connected
    part of the mesh, and for each face 'origin' (the middle of the box round it, drawn along its own edges), 'eu' and 'ev'
    (unit vectors along that box: ev the one nearest to up the face, toward the back on a level face; eu to its right
    seen from outside), 'wu' and 'wv' (the box's sides in studs), 'shape' (None for a face that fills its box, else its
    triangles in (u, v) about the origin), and for each part 'middle' and 'extent' (its own box in the world)}. least:
    the smallest stud's side in studs; a stretch of less area than that stud is no face here."""
    V, verts = a['V'], a['verts']
    P = V[verts]
    normal = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    normal /= np.maximum(ck._len(normal), 1e-30)[:, None]
    # one plane, and flat-shaded, to a quarter of a degree: a curved surface turns more than that from one triangle to the next
    flat = ((corner[a['loops']] * normal[:, None, :]).sum(-1) > 0.99999).all(1)
    edge = np.sort(verts[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1).astype(np.int64)
    key = edge[:, 0] * len(V) + edge[:, 1]
    order = np.argsort(key, kind='stable')
    key, owner = key[order], order // 3
    twin = np.nonzero(key[1:] == key[:-1])[0]
    one, two = owner[twin], owner[twin + 1]
    joined = (normal[one] * normal[two]).sum(1) > 0.99999
    label = ck.islands(np.stack([one[joined], two[joined], two[joined]], 1), len(P)) if joined.any() else np.arange(len(P))
    part_of = ck.islands(verts, len(V))
    _, part = np.unique(part_of[verts[:, 0]], return_inverse=True)
    part = part.reshape(-1)
    parts = int(part.max()) + 1 if len(part) else 0
    lo, hi = np.full((parts, 3), np.inf), np.full((parts, 3), -np.inf)
    for k in range(3):
        np.minimum.at(lo, part, P[:, k])
        np.maximum.at(hi, part, P[:, k])
    out = {'face': np.full(len(P), -1), 'smooth': ~flat, 'part': part, 'middle': 0.5 * (lo + hi), 'extent': hi - lo,
           'origin': [], 'eu': [], 'ev': [], 'wu': [], 'wv': [], 'shape': []}
    names, which = np.unique(label, return_inverse=True)
    which = which.reshape(-1)
    large = np.nonzero(np.bincount(which, a['area'], len(names)) >= least * least)[0]
    order = np.argsort(which, kind='stable')
    first = np.searchsorted(which[order], np.arange(len(names) + 1))
    for k in large.tolist():
        tris = order[first[k]:first[k + 1]]
        if len(tris) == 1 and not flat[tris[0]]:  # one triangle of a smooth surface is a part of its curve, however large
            continue
        n = (normal[tris] * a['area'][tris, None]).sum(0)
        n /= max(float(np.linalg.norm(n)), 1e-30)
        pts = P[tris].reshape(-1, 3)
        b1 = max((pts[1] - pts[0], pts[2] - pts[1], pts[0] - pts[2]), key=lambda d: float(d @ d))
        b1 = b1 - (b1 @ n) * n
        b1 /= max(float(np.linalg.norm(b1)), 1e-30)
        b2 = np.cross(n, b1)
        q = np.stack([(pts - pts[0]) @ b1, (pts - pts[0]) @ b2], 1)
        side = (q.reshape(-1, 3, 2)[:, [1, 2, 0]] - q.reshape(-1, 3, 2)).reshape(-1, 2)
        # the smallest box round a flat shape lies along one of its edges: a box's side is studded along its own edges,
        # however the box is turned
        turn = np.unique(np.round(np.arctan2(side[:, 1], side[:, 0]) % (0.5 * math.pi), 6))
        x = q[:, 0] * np.cos(turn)[:, None] + q[:, 1] * np.sin(turn)[:, None]
        y = q[:, 1] * np.cos(turn)[:, None] - q[:, 0] * np.sin(turn)[:, None]
        box = np.ptp(x, axis=1) * np.ptp(y, axis=1)
        up = np.array([0.0, 0.0, 1.0]) if abs(n[2]) < 0.9 else np.array([0.0, 1.0, 0.0])
        up = up - (up @ n) * n
        # of two boxes as small (a right triangle's, along its legs or along its slope), the one that stands more upright
        upright = np.maximum(np.abs((up @ b1) * np.cos(turn) + (up @ b2) * np.sin(turn)),
                             np.abs((up @ b2) * np.cos(turn) - (up @ b1) * np.sin(turn)))
        t = float(turn[np.where(box <= box.min() * (1 + 1e-6), upright, -1.0).argmax()])
        a1 = math.cos(t) * b1 + math.sin(t) * b2
        a2 = np.cross(n, a1)
        ev = max((a1, -a1, a2, -a2), key=lambda d: float(d @ up))
        eu = np.cross(ev, n)
        u, v = pts @ eu, pts @ ev
        mid = 0.5 * np.array([u.min() + u.max(), v.min() + v.max()])
        wu, wv = float(np.ptp(u)), float(np.ptp(v))
        out['face'][tris] = len(out['wu'])
        out['origin'].append(eu * mid[0] + ev * mid[1] + n * float((pts @ n).mean()))
        out['eu'].append(eu)
        out['ev'].append(ev)
        out['wu'].append(wu)
        out['wv'].append(wv)
        out['shape'].append(None if a['area'][tris].sum() > 0.98 * wu * wv else (np.stack([u, v], 1) - mid).reshape(-1, 3, 2))
    for k in ('origin', 'eu', 'ev'):
        out[k] = np.array(out[k]).reshape(-1, 3)
    out['wu'], out['wv'] = np.array(out['wu']), np.array(out['wv'])
    return out


def _cells(grid, spacing, side):
    """One look's studs on the faces and parts of `grid`: {'nu', 'nv': how many stand along each face's sides, 'first': where
    each face's studs begin in 'whole', 'whole': which of them are drawn, row by row, 'holds': which faces carry any, 'odd':
    for each part and axis, 0.5 where a stud stands on its middle and 0 where a gap does}.

    A side holds as many studs as it is spacings long, or one where it is shorter than a spacing and still longer than
    a stud and half the gap between two; they are spaced as asked and centred as a row, so the margin is the same at both
    ends and no stud is cut by the face's edge. On a face that does not fill its box (a triangle, a slanted cut) a stud is
    drawn only where all four of its corners lie on the face."""
    def count(w):
        return np.where(w + 1e-6 >= spacing, np.floor(w / spacing + 1e-6), w >= side + 0.5 * (spacing - side)).astype(np.int64)
    nu, nv = count(grid['wu']), count(grid['wv'])
    first = np.concatenate([[0], np.cumsum(nu * nv)]).astype(np.int64)
    whole = np.ones(int(first[-1]), dtype=bool)
    for k, shape in enumerate(grid['shape']):
        if shape is not None and nu[k] * nv[k]:
            i, j = np.meshgrid(np.arange(nu[k]), np.arange(nv[k]))
            mid = np.stack([(i.ravel() + 0.5 - 0.5 * nu[k]) * spacing, (j.ravel() + 0.5 - 0.5 * nv[k]) * spacing], 1)
            inside = np.ones(len(mid), dtype=bool)
            for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                p = mid + 0.5 * side * np.array([sx, sy])
                d = shape[None] - p[:, None, None, :]                                # (studs, triangles, 3, 2)
                turn = d[..., 0] * np.roll(d[..., 1], -1, 2) - d[..., 1] * np.roll(d[..., 0], -1, 2)
                inside &= ((turn >= -1e-9).all(2) | (turn <= 1e-9).all(2)).any(1)
            whole[first[k]:first[k + 1]] = inside
    holds = np.array([whole[first[k]:first[k + 1]].any() for k in range(len(nu))], dtype=bool)
    return {'nu': nu, 'nv': nv, 'first': first, 'whole': whole, 'holds': holds,
            'odd': 0.5 * (np.floor(grid['extent'] / spacing + 1e-6) % 2)}


def _seam(spacing, side, shape, texel):
    """Half the width of a seam between two bricks, in studs, at each point (`texel`: studs a texel there): SEAM of the
    spacing and never under 3 texels, but never more than the gap between two studs leaves, which a round stud's rim under
    it narrows. 0 where studs touch: no seam is drawn there."""
    rim = np.minimum(np.maximum(STUD_RIM * side, 2.0 * texel), side / 3.0) if shape == 'round' else 0.0
    return 0.5 * np.minimum(np.maximum(SEAM * spacing, 3.0 * texel), np.maximum(spacing - side - 2.0 * rim, 0.0))


def _stud(P, N, tri, grid, cells, spacing, side, shape, soft, texel, bricks=0):
    """One look's studs at points P of the surface (unit shading normals N, on the triangles `tri`): (how much of each
    point lies on a stud's flat top 0..1, on an edge of it that catches the light, on an edge or a rim in its shade, and
    the way the surface leans there as a vector along it of length 0..1: outward over the stud's edge).

    The grid lies on the surface in studs, not on the map, so a stud is as large on one piece as on the next whatever
    their texels. On a face that holds a stud of this look it is the face's own (_grid, _cells): rows along the face's
    edges, centred on it. What is left has no face to centre on. Where it is smooth-shaded its grid is laid from the
    middle of its connected part, on the plane the normal's largest part picks (a surface that looks along X is studded
    in y and z, along Y in x and z, a level one in x and y), a stud on that middle where an odd number of spacings fit
    across the part. Where it is flat-shaded (a bevel, a facet of a round piece) it is too small for a stud and carries
    none.

    A square stud is lit from the upper left: a line along its top and its left edge in the light, one along its bottom
    and its right edge in the shade, mitred where they meet, and a flat top between them. A round one has a rim under
    it: its own outline moved down the face, less the top. Up the face is up the world, or toward the creature's back on
    a level face. The lines and the rim are STUD_RIM of the stud wide, and never under 2 texels of the map there
    (`texel`: studs a texel at each point) nor over a third of the stud. soft: the studs one sample is from the next,
    across which every edge fades.

    bricks: with N over 0 the faces that hold studs also show their bricks' seams (the lit and the shaded lines and the
    lean then include them): one between every two rows of studs, right across the face's box, and in each row one every N
    studs, the rows out of step by N // 2 studs. A seam is a groove as wide as _seam says: its upper and its left wall in
    the shade, its lower and its right wall in the light."""
    rows = np.arange(len(P))
    eu, ev, du, dv = np.zeros_like(P), np.zeros_like(P), np.zeros(len(P)), np.zeros(len(P))
    seam_lit, seam_dark, seam_lean = np.zeros(len(P)), np.zeros(len(P)), np.zeros_like(P)
    drawn = np.zeros(len(P), dtype=bool)
    face = grid['face'][tri]
    faced = face >= 0
    faced[faced] = cells['holds'][face[faced]]
    k = np.nonzero(faced)[0]
    if len(k):
        f = face[k]
        eu[k], ev[k] = grid['eu'][f], grid['ev'][f]
        rel = P[k] - grid['origin'][f]
        lu, lv = (rel * eu[k]).sum(1) / spacing + 0.5 * cells['nu'][f], (rel * ev[k]).sum(1) / spacing + 0.5 * cells['nv'][f]
        i, j = np.floor(lu).astype(np.int64), np.floor(lv).astype(np.int64)
        ok = (i >= 0) & (i < cells['nu'][f]) & (j >= 0) & (j < cells['nv'][f])
        ok[ok] = cells['whole'][(cells['first'][f] + j * cells['nu'][f] + i)[ok]]
        du[k], dv[k], drawn[k] = (lu - i - 0.5) * spacing, (lv - j - 0.5) * spacing, ok
        if bricks:
            nu, nv = cells['nu'][f], cells['nv'][f]
            wide = _seam(spacing, side, shape, texel[k])
            open_ = wide > 0
            row, col = np.rint(lv), np.rint(lu)
            across = (lv - row) * spacing                              # over 0 above the seam between two rows
            level = np.clip(0.5 + (wide - np.abs(across)) / soft[k], 0.0, 1.0) * ((row >= 1) & (row <= nv - 1) & open_)
            within = np.clip(np.floor(lv), 0, np.maximum(nv - 1, 0))      # the row a point lies in, the margins with the end rows
            along = (lu - col) * spacing                               # over 0 right of the seam between two bricks
            step = (col + (within % 2) * (bricks // 2)) % bricks == 0
            upright = np.clip(0.5 + (wide - np.abs(along)) / soft[k], 0.0, 1.0) * ((col >= 1) & (col <= nu - 1) & step & open_)
            seam_lit[k] = np.maximum(level * (across < 0), upright * (along > 0))
            seam_dark[k] = np.maximum(level * (across >= 0), upright * (along <= 0))
            seam_lean[k] = (ev[k] * (level * -np.sign(across))[:, None] + eu[k] * (upright * -np.sign(along))[:, None])
    k = np.nonzero(~faced & grid['smooth'][tri])[0]
    if len(k):
        axis = np.abs(N[k]).argmax(1)
        r, across, up = np.arange(len(k)), np.array([1, 0, 0])[axis], np.array([2, 2, 1])[axis]
        part = grid['part'][tri[k]]
        rel, odd = P[k] - grid['middle'][part], cells['odd'][part]
        lu, lv = rel[r, across] / spacing + odd[r, across], rel[r, up] / spacing + odd[r, up]
        du[k], dv[k], drawn[k] = (lu - np.floor(lu) - 0.5) * spacing, (lv - np.floor(lv) - 0.5) * spacing, True
        out, high = np.zeros((len(k), 3)), np.zeros((len(k), 3))
        out[r, axis], high[r, up] = np.sign(N[k][r, axis]), 1.0
        ev[k], eu[k] = high, np.cross(high, out)
    rim = np.minimum(np.maximum(STUD_RIM * side, 2.0 * texel), side / 3.0)
    if shape == 'round':
        r = np.hypot(du, dv)
        top = np.clip(0.5 + (0.5 * side - r) / soft, 0.0, 1.0) * drawn
        under = np.clip(0.5 + (0.5 * side - np.hypot(du, dv + rim)) / soft, 0.0, 1.0) * drawn * (1.0 - top)
        lean = (np.clip(1.0 - ((r - 0.5 * side) / (0.5 * rim)) ** 2, 0.0, 1.0) / np.maximum(r, 1e-9) * drawn)[:, None]
        return top, seam_lit, np.maximum(under, seam_dark), (du[:, None] * eu + dv[:, None] * ev) * lean + seam_lean
    half = 0.5 * side
    to = np.stack([half - dv, half + du, half + dv, half - du], 1)  # from each point to the stud's top, left, bottom and right edge
    inside = np.clip(0.5 + (half - np.abs(du)) / soft, 0.0, 1.0) * np.clip(0.5 + (half - np.abs(dv)) / soft, 0.0, 1.0) * drawn
    nearest = to.argmin(1)
    line = np.clip(0.5 + (rim - to.min(1)) / soft, 0.0, 1.0) * inside
    lean = np.stack([ev, -eu, -ev, eu], 1)[rows, nearest] * line[:, None]
    return inside - line, np.maximum(line * (nearest < 2), seam_lit), np.maximum(line * (nearest >= 2), seam_dark), lean + seam_lean


def _frames(a):
    """Each triangle's tangent on the map, as a normal map counts it: (the direction u grows in on the surface, +1 or -1:
    whether v then grows to the left of it seen from outside, as on a map that is not mirrored)."""
    P, uv = a['V'][a['verts']], a['tri_uv']
    p1, p2, d1, d2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0], uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    det = np.where(np.abs(det) < 1e-30, 1e-30, det)[:, None]
    T, B = (p1 * d2[:, 1:2] - p2 * d1[:, 1:2]) / det, (p2 * d1[:, 0:1] - p1 * d2[:, 0:1]) / det
    return T, np.where((np.cross(np.cross(p1, p2), T) * B).sum(1) < 0, -1.0, 1.0)


def _near(v, P, reach):
    """Which points lie within `reach` of a volume's box (the rest cannot be on it)."""
    lo, hi = v.aabb()
    return ((P >= lo - reach) & (P <= hi + reach)).all(1)


def _looks_at(c, P, body, face_look, names, texel, edge, N=None, marks=None):
    """Each point's share of every look: (N, looks). N: the surface's unit normal at each point, for the paints with a facing.
    marks: a dict that is given, for each paint that reaches a point here (by its place in c.volumes), (which points lie
    within reach of it, how much of each it covers 0..1, each one's signed distance to it in studs: under 0 inside)."""
    W = np.zeros((len(P), len(names)), dtype=np.float32)
    col = {n: i for i, n in enumerate(names)}
    rows = np.nonzero(~body)[0]
    W[rows, face_look[rows]] = 1.0
    rows = np.nonzero(body)[0]
    if len(rows):
        Pb = P[rows]
        adds = [v for v in c.volumes if v.op == 'add']
        D = np.full((len(rows), len(names)), ck.BIG)
        for v in adds:
            near = _near(v, Pb, 0.3 + v.k)
            if near.any():
                k = col[v.look]
                D[near, k] = np.minimum(D[near, k], v.sdf(Pb[near]))
        soft = max(edge, 1e-6)
        w = np.exp(-np.minimum((D - D.min(1, keepdims=True)) / soft, 60.0))
        W[rows] = w / w.sum(1, keepdims=True)
    for v in c.volumes:
        if v.op == 'cut' and v.look:  # the wall a cut leaves: within the mesh's tolerance of the cut's own surface
            near = _near(v, P, 0.1) & body
            if near.any():
                band = max(c.tol(), texel) + 0.25 * v.k
                a = np.clip(2.0 - np.abs(v.sdf(P[near])) / band, 0.0, 1.0)
                W[near] *= (1 - a)[:, None]
                W[near, col[v.look]] += a
    for i, v in enumerate(c.volumes):
        if v.op != 'paint':
            continue
        near = _near(v, P, v.feather + texel)
        if not near.any():
            continue
        f = max(v.feather, 1e-6)
        d = v.sdf(P[near])
        a = mark = np.clip(0.5 - d / (2 * f), 0.0, 1.0)
        if v.on:  # its mark counts what already shows its look: a twin painted first has taken the ground the two share
            under = W[near][:, [col[n] for n in v.on if n in col]].sum(1)
            a, mark = a * under, a * np.minimum(under + W[near, col[v.look]], 1.0)
        if v.facing and N is not None:  # full within 75 degrees of it, none from 87: half at side on left a pale streak round a rim's back
            turned = np.clip((N[near] @ np.array(v.facing) - 0.05) / 0.2, 0.0, 1.0)
            a, mark = a * turned, mark * turned
        if marks is not None:
            marks[i] = (np.nonzero(near)[0], mark, d)
        W[near] *= (1 - a)[:, None]
        W[near, col[v.look]] += a
    return W


def _plain(c, a, faces, body_faces, names, fine, px, edge, texels):
    """The look each face shows all over, or -1 for a face on which looks meet (a paint's edge, a cut's wall, two of the
    body's own looks) or whose look is not one flat colour (`fine`, a look each: it has grain or studs): (faces,) int32.
    A face that a paint, a cut with a look or a second body look can reach is sampled a screen pixel apart at hero size
    (`px` studs; closer where it asks for more texels), so the only mark missed is one too small to draw; the others keep
    their own look unsampled, and a creature of plain parts costs nothing."""
    tri_body = a['poly'] < body_faces
    tri_look = a['look'][a['poly']]
    T = a['V'][a['verts']]
    lo, hi = T.min(1), T.max(1)
    reach = np.zeros(len(T), dtype=bool)
    if len({v.look for v in c.volumes if v.op == 'add'}) > 1:
        reach |= tri_body
    for v in c.volumes:
        if v.op == 'paint' or (v.op == 'cut' and v.look):
            vlo, vhi = v.aabb()
            pad = (v.feather if v.op == 'paint' else 0.1) + px
            box = ((hi >= vlo - pad) & (lo <= vhi + pad)).all(1)
            reach |= box if v.op == 'paint' else box & tri_body
    out = tri_look.astype(np.int32)
    idx = np.nonzero(reach)[0]
    if len(idx):
        E = T[idx]
        longest = np.sqrt(np.max([((E[:, i] - E[:, j]) ** 2).sum(1) for i, j in ((0, 1), (1, 2), (2, 0))], axis=0))
        steps = np.clip(np.ceil(longest * np.maximum(texels[a['poly'][idx]], 1.0) / px), 1, 96).astype(np.int64)
        turned = any(v.facing for v in c.volumes)
        for k in np.unique(steps).tolist():
            i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1), indexing='ij')
            inside = i + j <= k
            bary = np.stack([i[inside], j[inside], k - i[inside] - j[inside]], 1) / k
            if k == 1:
                bary = np.vstack([bary, np.full((1, 3), 1.0 / 3.0)])
            m, sel = len(bary), idx[steps == k]
            for part in np.array_split(sel, len(sel) * m // 200_000 + 1):
                if not len(part):
                    continue
                Q = np.einsum('mk,nkd->nmd', bary, T[part]).reshape(-1, 3)
                Nq = None
                if turned:
                    Nq = np.einsum('mk,nkd->nmd', bary, a['N'][a['verts'][part]]).reshape(-1, 3)
                    Nq /= np.maximum(ck._len(Nq), 1e-9)[:, None]
                W = _looks_at(c, Q, np.repeat(tri_body[part], m), np.repeat(tri_look[part], m), names, px, max(edge, 0.35 * px), Nq)
                top = W.argmax(1).reshape(-1, m)
                same = (top == top[:, :1]).all(1) & (W.max(1).reshape(-1, m).min(1) >= 0.98)
                out[part] = np.where(same, top[:, 0], -1)
    out[(out >= 0) & fine[np.maximum(out, 0)]] = -1
    lo, hi = np.full(faces, 1 << 30), np.full(faces, -2)
    np.minimum.at(lo, a['poly'], out)
    np.maximum.at(hi, a['poly'], out)
    return np.where(lo == hi, lo, -1).astype(np.int32)


def _width(parts, facing, smooth, limit=1.5 * THIN):
    """How wide one paint's mark is where it is widest, in texels: None when the paint covers nothing, math.inf when it is
    wider than `limit` (it is measured no further) or has no edge on the surface. parts: for each batch of samples within
    the paint's reach, (their places, how much of each it covers 0..1, each one's signed distance to the volume in studs,
    the studs a texel spans there, their normals or None).

    The mark is what the paint covers on the surface, not the volume: a level slab 0.04 studs thick that cuts the nearly
    level top of a body paints a strip 0.12 studs wide. Its width is twice the farthest any covered sample lies from the
    nearest sample the paint left alone, counted in the texels of the island the sample lies on, less the one sample step
    that distance runs over by: the widest place of its narrow direction, so a long stripe is as wide as it is across."""
    if not parts:
        return None
    P, cover, deep, tex = (np.concatenate([p[i] for p in parts]) for i in range(4))
    if cover.max() < 0.05:
        return None
    can = np.ones(len(P), dtype=bool)
    if facing and parts[0][4] is not None:  # the far side of a thin piece is not where the mark ends: the paint may not go there
        can = np.concatenate([p[4] for p in parts]) @ np.array(facing) > 0.05
    on = cover >= 0.5
    if not on.any() or not (~on & can).any():
        return math.inf
    order = np.argsort(deep[on])  # from the deepest in the volume, the likeliest middle of the mark
    M, tex, U = P[on][order], tex[on][order], P[~on & can]
    if math.isfinite(limit):
        # wider than the limit for sure when one covered sample has nothing unpainted in the 27 cells round it, a cell
        # half the limit a side: most paints stop here, and only a narrow one pays for the measure below
        h = 0.5 * limit * float(tex.max())
        cell = lambda Q: np.floor(Q / h).astype(np.int64) + (1 << 20)
        code = lambda q: (q[:, 0] << 42) | (q[:, 1] << 21) | q[:, 2]
        taken = np.unique(code(cell(U)))
        head = cell(M[:4000])
        beside = np.zeros(len(head), dtype=bool)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    beside |= np.isin(code(head + np.array([dx, dy, dz])), taken)
        if not beside.all():
            return math.inf
        U = U[((U >= M.min(0) - 2 * h) & (U <= M.max(0) + 2 * h)).all(1)]
    tree = kdtree.KDTree(len(U))
    for k, p in enumerate(U):
        tree.insert(p, k)
    tree.balance()
    width = 0.0
    for p, t in zip(M[:20000], tex[:20000]):
        width = max(width, 2.0 * tree.find(p)[2] / t - 1.0 / smooth)
        if width > limit:
            return math.inf
    return width


def _crowd(a, island, count, names, body_faces, texels, gap):
    """What takes the map, for a note: (a sentence naming it, the advice that goes with it). The islands are grouped by the
    look most of each shows, the body's apart from the pieces', and a group's room is its islands' texels with the gap round
    each counted in (an island as a square). Named: the group with the most room, and the pieces with the most room that
    are many small parts (40 islands or more, half of them under 48 screen pixels across at hero size) when they take a
    tenth of the map: parts that small show no detail a lower share would lose. texels: the map's width x height; gap:
    texels between two islands, GAP screen pixels."""
    across = np.sqrt(np.bincount(island, a['uv_area'], count) * texels)
    looks = len(names)
    main = np.bincount(island * looks + a['look'][a['poly']], a['uv_area'], count * looks).reshape(count, looks).argmax(1)
    pieces = np.zeros(count, dtype=bool)
    pieces[island[a['poly'] >= body_faces]] = True
    group = main * 2 + pieces
    room = np.bincount(group, (across + gap) ** 2, looks * 2) / texels
    most = int(room.argmax())
    many = [g for g in np.unique(group[pieces]).tolist()
            if (group == g).sum() >= 40 and np.median(across[group == g]) * GAP / gap < 48 and room[g] >= 0.1]
    many = max(many, key=lambda g: room[g]) if many else None
    said, advice = [], []
    if most != many:
        n, s = int((group == most).sum()), '' if most % 2 else 's'
        said.append(f"the {'pieces' if most % 2 else 'body'} that look{s} {names[most // 2]!r} take{s} {room[most]:.2f} of the map in {n} "
                    f"island{'s' if n > 1 else ''}")
        advice.append('lower texels= where less will do')
    if many is not None:
        said.append(f"{int((group == many).sum())} of its {count} islands lie on pieces that look {names[many // 2]!r}, "
                    f"{np.median(across[group == many]):.0f} texels across ({room[many]:.2f} of the map with the gaps round them)")
        advice.insert(0, 'give many small parts texels under 1 (c.piece(..., texels=0.3)) or join them into fewer forms')
    return ', and '.join(said), ', '.join(advice)


def _occlusion(c, P, N, radius):
    """How enclosed each point is by the body, 0 (open) to 1: creases, armpits, under a chin."""
    if not any(v.op == 'add' for v in c.volumes):
        return np.zeros(len(P))
    occ, total = np.zeros(len(P)), 0.0
    for i, w in ((1, 1.0), (2, 0.7), (3, 0.45), (4, 0.3)):
        h = radius * i / 4
        occ += w * np.clip(1.0 - c.field(P + N * h) / h, 0.0, 2.0)
        total += w
    return np.clip(occ / total, 0.0, 1.0)


def _save(path, arr, colour=True):
    h, w = arr.shape[:2]
    px = np.ones((h, w, 4), dtype=np.float32)
    px[..., :3] = arr if arr.ndim == 3 else arr[..., None]
    old = bpy.data.images.get(os.path.basename(path))
    if old:
        bpy.data.images.remove(old)
    img = bpy.data.images.new(os.path.basename(path), w, h, alpha=False)
    img.colorspace_settings.name = 'sRGB' if colour else 'Non-Color'
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    return img


def paint(c, ob, looks, out_dir, name, size=None, max_size=1024, smooth=2, ao=0.4, ao_radius=None, edge=0.0, light=0.0, margin=8,
          plain=0.5, square=False):
    """Unwrap `ob` (when it has no UVs) and paint its maps: <out_dir>/<name>_color.png, _rough.png, and _metal.png,
    _glow.png and _normal.png when a look asks for them (metal, glow, studs). The mesh ends with one material that shows
    them.

    size: the map's longer side in pixels (default: the smallest of 256, 512, 1024 ... up to max_size on which a texel at
    share 1 is one screen pixel at hero size, to within a twentieth). The shorter side is the same, a half or a quarter of
    it, whichever reaches hero size on the fewest texels: a long body takes a wide map (square=True keeps it square).
    plain: the share of the texel density an island of one flat colour is drawn at (the module text says which those are;
    1 draws every island alike). smooth: sub-texel samples a side for the edges between colours (1 for a quick look).
    ao: how far creases darken toward a look's shade, 0..1. ao_radius: how wide a crease it feels, in studs (default 6% of
    the height). edge: a soft border between the body's own looks, in studs (0 = crisp). light: a painted top light, 0..1
    (0: leave the lighting to the engine). margin: texels each island bleeds outward.

    The atlas is paint()'s own: islands by facing, GAP screen pixels apart at hero size however many there are. It is
    laid out again when what it must hold has changed since (a paint added across an island that was plain, a look's grain,
    hero_px, these arguments); UVs made by unwrap() or by hand are kept as they are, the latter on a square map.

    Returns {'color', 'rough', 'metal', 'glow', 'normal' (the files, None for a map no look asked for), 'size' (the longer
    side), 'width', 'height', 'texel' (studs a texel at share 1), 'screen' (texels a screen pixel at hero size at share 1;
    a plain island has `plain` times as many), 'fill' (the share of the map covered), 'plain' (the share of the surface
    that lies on plain islands), 'spend' ({look: its faces' share of what is covered}), 'notes'}. A note is something to
    act on: a mark under 4 texels wide at its widest (measured on the surface, in the texels of the island it lies on, not
    across the volume); a paint that covers nothing; a texels= raise that only plain parts were given; studs under 6
    texels across, whose edge lines blur, with the spacing and the texels= that would carry them, and studs too large for
    every face that shows them; a texel over 1.1 screen pixels on the largest map allowed, or a map of 512 or more under
    0.3 full, each with the look whose islands take the most room and what to pass."""
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    notes = []
    me = ob.data
    names = json.loads(ob['looks'])
    for v in c.volumes:
        if v.look and v.look not in names:
            names.append(v.look)
    missing = [n for n in names if n not in looks]
    if missing:
        raise ValueError(f'paint: no colour for the looks {missing}')
    spec = {n: ({'base': looks[n]} if isinstance(looks[n], str) else dict(looks[n])) for n in names}
    bare = [n for n in names if 'base' not in spec[n]]
    if bare:
        raise ValueError(f"paint: the looks {bare} have no 'base' (a look is '#rrggbb' or a dict with 'base': '#rrggbb')")
    studs = {i: s for i, s in ((i, _studs(n, spec[n])) for i, n in enumerate(names)) if s and s[2] > 0}
    bricks = {i: int(spec[names[i]]['studs'].get('bricks', 0)) if isinstance(spec[names[i]]['studs'], dict) else 0 for i in studs}
    if 'look' not in me.attributes:  # the looks outlive the material slots, which the painted material replaces
        idx = np.empty(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get('material_index', idx)
        me.attributes.new('look', 'INT', 'FACE').data.foreach_set('value', idx)
    a = _arrays(ob)
    body_faces = int(ob.get('body_faces', 0))
    height = float(a['V'][:, 2].max() - max(0.0, a['V'][:, 2].min()))  # as ck.Creature.height: not the air under a flyer
    stud_px = height / c.hero_px
    sides = [size] if size else ([s for s in SIDES if s <= max_size] or [max_size])
    grain = np.array([spec[n].get('grain', 0.0) for n in names])
    texels = _face(me, 'texels', 1.0)
    tag, flat = _tag(ob), None
    if not me.uv_layers or (tag and tag.get('key') is not None):
        fine = np.array([grain[i] > 0 or i in studs for i in range(len(names))], dtype=bool)
        flat = _plain(c, a, len(me.polygons), body_faces, names, fine, stud_px, edge, texels)
        key = zlib.crc32(flat.tobytes() + texels.tobytes() + repr((round(stud_px, 7), sides, plain, square)).encode())
        if not (tag and tag['key'] == key):
            _lay_out(ob, flat, stud_px, sides, plain, square, key)
            tag = _tag(ob)
        a = _arrays(ob)
    shape = tag['shape'] if tag else 1
    island, count = _islands(a)
    if tag:
        share, flat_island = _shares(texels, flat, a, island, count, plain if flat is not None else 1.0)
    else:
        share, flat_island = np.ones(count), np.zeros(count, dtype=bool)
    tri_share = share[island]
    fill = float(a['uv_area'].sum())
    density = math.sqrt(shape * fill / max(float((a['area'] * tri_share ** 2).sum()), 1e-12))  # the map's heights a stud at share 1
    width, tall, reached = _fit(density, shape, stud_px, sides)
    texel = 1.0 / (density * tall)

    # 1. which triangle each sample lies on, at `smooth` samples a texel side
    big_w, big_h = width * smooth, tall * smooth
    fid, bary = _raster(a['tri_uv'], big_w, big_h)
    ys, xs = np.nonzero(fid >= 0)
    f = fid[ys, xs]
    b = bary[ys, xs].astype(np.float64)
    tv = a['verts'][f]
    P = (a['V'][tv] * b[..., None]).sum(1)
    face = a['poly'][f]
    body = face < body_faces
    face_look = a['look'][face]

    # 2. creases, at half the map's size (they are soft), or finer when the coarsest island would get under two samples
    # across a crease's radius
    radius = ao_radius or 0.06 * height
    step = min(1.0, max(0.5, 2.0 * texel / (min(1.0, float(share.min())) * radius))) if count else 0.5
    low_w, low_h = max(int(round(width * step)), 64), max(int(round(tall * step)), 16)
    fid2, bary2 = _raster(a['tri_uv'], low_w, low_h)
    y2, x2 = np.nonzero(fid2 >= 0)
    occ_map = np.zeros((low_h, low_w, 1), dtype=np.float32)
    if ao > 0 and len(y2):
        b2 = bary2[y2, x2].astype(np.float64)
        tv2 = a['verts'][fid2[y2, x2]]
        P2 = (a['V'][tv2] * b2[..., None]).sum(1)
        N2 = (a['N'][tv2] * b2[..., None]).sum(1)
        N2 /= np.maximum(ck._len(N2), 1e-9)[:, None]
        occ_map[y2, x2, 0] = _occlusion(c, P2, N2, radius)
        occ_map, _ = _dilate(occ_map, fid2 >= 0, 3)
    occ = occ_map[np.minimum(ys * low_h // big_h, low_h - 1), np.minimum(xs * low_w // big_w, low_w - 1), 0]

    # 3. looks, then colour
    base = np.array([_linear(_hex(spec[n]['base'])) for n in names])
    shade = np.array([_linear(_hex(spec[n]['shade'])) if 'shade' in spec[n] else _deeper(base[i]) for i, n in enumerate(names)])
    rough = np.array([spec[n].get('rough', 0.85) for n in names])
    metal = np.array([spec[n].get('metal', 0.0) for n in names])
    glow = np.array([spec[n].get('glow', 0.0) for n in names])
    grain_size = np.array([spec[n].get('grain_size', 0.15) for n in names])
    tri_texel = np.sqrt(a['area'] / np.maximum(a['uv_area'] * width * tall, 1e-30))  # studs a texel on each triangle
    seen = {i: [] for i, v in enumerate(c.volumes) if v.op == 'paint'}
    if studs:
        # every tone of a stud is its look's own: lighter by a power that cannot pass white, darker toward the look's shade.
        # A square's top is a touch lighter than the look and a round one's clearly so: it has no lit edge to set it off
        lighter = lambda i, by: 1.0 - (1.0 - base[i]) ** (1.0 + by) - base[i]
        tone = {i: (lighter(i, (0.15 if form == 'square' else 0.75) * depth), lighter(i, depth), (shade[i] - base[i]) * 0.9 * depth)
                for i, (_, _, depth, form) in studs.items()}
        corner = np.empty(len(me.loops) * 3, dtype=np.float32)
        me.corner_normals.foreach_get('vector', corner)
        corner = corner.reshape(-1, 3).astype(np.float64)
        grid = _grid(a, corner, min(side for _, side, _, _ in studs.values()))
        cells = {i: _cells(grid, spacing, side) for i, (spacing, side, _, _) in studs.items()}
        tangent, hand = _frames(a)
        coarse, drawn = dict.fromkeys(studs, 0.0), dict.fromkeys(studs, False)
    out = np.zeros((len(P), 9 if studs else 6), dtype=np.float32)  # r, g, b (linear), rough, metal, glow, the normal on the map
    for lo in range(0, len(P), 200_000):
        sl = slice(lo, lo + 200_000)
        Ns = None
        if light > 0 or any(v.facing for v in c.volumes):
            Ns = (a['N'][tv[sl]] * b[sl][..., None]).sum(1)
            Ns /= np.maximum(ck._len(Ns), 1e-9)[:, None]
        marks = {}
        W = _looks_at(c, P[sl], body[sl], face_look[sl], names, texel, max(edge, 0.35 * texel / smooth), Ns, marks).astype(np.float64)
        for i, (rows, cover, deep) in marks.items():
            seen[i].append((P[sl][rows], cover, deep, tri_texel[f[sl][rows]], None if Ns is None else Ns[rows]))
        col = W @ base
        if studs:  # on the normal the surface is shaded by: a flat face's own all over, a smooth surface's as it turns
            Nc = (corner[a['loops'][f[sl]]] * b[sl][..., None]).sum(1)
            Nc /= np.maximum(ck._len(Nc), 1e-9)[:, None]
            tex, lean = tri_texel[f[sl]], np.zeros_like(Nc)
            for i, (spacing, side, depth, form) in studs.items():
                on = np.nonzero(W[:, i] > 0)[0]
                if len(on):
                    top, lit, shaded, over = _stud(P[sl][on], Nc[on], f[sl][on], grid, cells[i], spacing, side, form,
                                                   np.maximum(tex[on] / smooth, 1e-9), tex[on], bricks[i])
                    col[on] += W[on, i][:, None] * (top[:, None] * tone[i][0] + lit[:, None] * tone[i][1] + shaded[:, None] * tone[i][2])
                    lean[on] += (W[on, i] * math.sin(STUD_LEAN * depth))[:, None] * over
                    solid = W[on, i] > 0.5
                    if solid.any():
                        coarse[i] = max(coarse[i], float(np.percentile(tex[on][solid], 90)))
                        drawn[i] = drawn[i] or bool((top[solid] > 0.5).any())
            lean -= (lean * Nc).sum(1)[:, None] * Nc
            bent = Nc * np.sqrt(np.maximum(1.0 - (lean * lean).sum(1), 0.0))[:, None] + lean
            T = tangent[f[sl]]
            T = T - (T * Nc).sum(1)[:, None] * Nc
            T /= np.maximum(ck._len(T), 1e-12)[:, None]
            out[sl, 6], out[sl, 7] = (bent * T).sum(1), (bent * np.cross(Nc, T)).sum(1) * hand[f[sl]]
            out[sl, 8] = (bent * Nc).sum(1)
        dark = W @ shade
        k = np.clip(ao * occ[sl], 0.0, 1.0)[:, None]
        col = col * (1 - k) + dark * k
        g = W @ grain
        if g.max() > 0:
            col = col * (1.0 + 0.5 * g * _noise(P[sl], float((W @ grain_size).mean())))[:, None]
        if light > 0:
            col = col * (1.0 + light * 0.5 * Ns[:, 2:3])
        out[sl, :3] = np.clip(col, 0, 1)
        out[sl, 3], out[sl, 4], out[sl, 5] = W @ rough, W @ metal, W @ glow

    # 4. down to the map's size, then out into the margins
    acc = np.zeros((tall, width, out.shape[1]), dtype=np.float32)
    cnt = np.zeros((tall, width), dtype=np.float32)
    np.add.at(acc, (ys // smooth, xs // smooth), out)
    np.add.at(cnt, (ys // smooth, xs // smooth), 1.0)
    covered = cnt > 0
    acc[covered] /= cnt[covered][:, None]
    acc, _ = _dilate(acc, covered, margin)
    paths = {'color': os.path.join(out_dir, f'{name}_color.png'), 'rough': os.path.join(out_dir, f'{name}_rough.png'), 'metal': None,
             'glow': None, 'normal': None}
    colour = _save(paths['color'], _srgb(acc[..., :3]))
    rough_img = _save(paths['rough'], acc[..., 3], colour=False)
    metal_img = glow_img = normal_img = None
    if metal.max() > 0:
        paths['metal'] = os.path.join(out_dir, f'{name}_metal.png')
        metal_img = _save(paths['metal'], acc[..., 4], colour=False)
    if glow.max() > 0:
        paths['glow'] = os.path.join(out_dir, f'{name}_glow.png')
        glow_img = _save(paths['glow'], acc[..., 5], colour=False)
    if studs:  # red and green the lean along u and v, blue outward: 0.5, 0.5, 1 where the surface is as the mesh has it
        bump = acc[..., 6:9].astype(np.float64)
        length = ck._len(bump)
        bump = np.where((length > 1e-6)[..., None], bump / np.maximum(length, 1e-6)[..., None], np.array([0.0, 0.0, 1.0]))
        paths['normal'] = os.path.join(out_dir, f'{name}_normal.png')
        normal_img = _save(paths['normal'], 0.5 + 0.5 * bump, colour=False)

    # 5. one material showing the maps
    mat = bpy.data.materials.get('M_' + name) or bpy.data.materials.new('M_' + name)
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type != 'OUTPUT_MATERIAL':
            nt.nodes.remove(n)
    outn = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
    bs = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bs.outputs['BSDF'], outn.inputs['Surface'])
    for img, socket in ((normal_img, 'Normal'), (colour, 'Base Color'), (rough_img, 'Roughness'), (metal_img, 'Metallic')):
        if img is not None:
            t = nt.nodes.new('ShaderNodeTexImage')
            t.image = img
            if socket == 'Normal':
                bend = nt.nodes.new('ShaderNodeNormalMap')
                nt.links.new(t.outputs['Color'], bend.inputs['Color'])
                nt.links.new(bend.outputs['Normal'], bs.inputs['Normal'])
            else:
                nt.links.new(t.outputs['Color'], bs.inputs[socket])
            if socket == 'Base Color':
                nt.nodes.active = t
    me.materials.clear()
    me.materials.append(mat)
    me.polygons.foreach_set('material_index', np.zeros(len(me.polygons), dtype=np.int32))
    me.update()

    # 6. what to say
    for i, v in enumerate(c.volumes):
        if v.op == 'paint':
            wide = _width(seen[i], v.facing, smooth)
            if wide is None:
                notes.append(f'{v.name} paints nothing: no surface it may cover lies inside it (it stands clear of the skin, or on= or '
                             'facing= leaves it nothing there)')
            elif wide < THIN:
                notes.append(f'{v.name} paints a mark {max(wide, 0.0):.1f} texels wide at its widest: it blurs away under {THIN:g} '
                             '(widen the mark or raise the size)')
    tri_look = a['look'][a['poly']]
    raised = texels[a['poly']] > 1.05
    for k in np.unique(tri_look[raised]).tolist():
        given = raised & (tri_look == k)
        if flat_island[island[given]].all():
            most = float(texels[a['poly']][given].max())
            notes.append(f'texels={most:g} on {names[k]!r} is ignored: every part it is given to is one flat colour, which more texels '
                         'cannot sharpen (texels= is for a part that carries a marking)')
    for i, (spacing, side, _, _) in studs.items():
        if coarse[i] <= 0:  # nothing shows this look
            continue
        if not drawn[i]:
            notes.append(f'no stud of {names[i]!r} is drawn: no flat face that shows it holds a stud {side:g} studs wide at a spacing '
                         f'of {spacing:g} (a face holds one stud a spacing of its side, or one where a stud and half a gap fit): space '
                         'them closer or make them smaller')
            continue
        wide = side / coarse[i]  # texels across one stud where the texels are coarsest
        if wide < STUD_MIN:  # a wider grid on this atlas, or a share that carries them on any map that reaches hero size
            apart = math.ceil(spacing * STUD_MIN / wide * 102) / 100
            share = math.ceil(STUD_MIN * NEAR * stud_px / side * 10) / 10
            notes.append(f'the studs of {names[i]!r} are {wide:.1f} texels across ({side / stud_px:.1f} screen pixels at hero size): '
                         f'under {STUD_MIN:g} texels their edge lines fall under 2 texels and blur. Space them {apart:.2f} studs or '
                         f'wider, or give the parts that show them texels={share:g} or more')
    short, sparse = texel > 1.1 * stud_px, fill < 0.3 and max(width, tall) > SIDES[0]
    if count and (short or sparse):
        what, advice = _crowd(a, island, count, names, body_faces, width * tall, GAP * stud_px / texel)
        advice = advice[0].upper() + advice[1:]
        if short:
            asked = 'the size asked for' if size else 'the largest map allowed'
            limit = f'size (now {size})' if size else f'max_size (now {max_size})'
            notes.append(f'a texel is {texel:.4f} studs, {texel / stud_px:.2f} screen pixels at hero size, on {asked} ({width} x '
                         f'{tall}, {fill:.2f} full): {what}. {advice}, or raise {limit} for a sharp close view')
        else:
            notes.append(f'the {width} x {tall} map is only {fill:.2f} full: {what}. {advice}')
    part = np.bincount(tri_look, a['uv_area'], len(names)) / max(fill, 1e-12)
    spend = {names[i]: round(float(part[i]), 3) for i in np.argsort(-part) if part[i] > 0}
    plain_share = float(a['area'][flat_island[island]].sum() / max(a['area'].sum(), 1e-12))
    return {**paths, 'size': max(width, tall), 'width': width, 'height': tall, 'texel': round(texel, 5),
            'screen': round(stud_px / texel, 2), 'fill': round(fill, 3), 'plain': round(plain_share, 3), 'spend': spend, 'notes': notes}


def _deeper(rgb):
    """A look's default shade: darker and a little more saturated, never grey."""
    rgb = np.asarray(rgb, float)
    mean = rgb.mean()
    return np.clip((mean + (rgb - mean) * 1.25) * 0.45, 0, 1)
