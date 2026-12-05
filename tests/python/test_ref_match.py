"""ref_match.py on pictures it draws itself: cut-outs against a known truth, shape numbers of known shapes, colours it painted, a
render scored against its reference (shape, thin parts, and each colour row's verdict against flat and lit pictures), the camera
angle found on a turntable of a lumpy model, and the camera solved from twin points projected through a known one. No network, no
Blender; skipped where numpy or Pillow is missing. REF_MATCH_NUMBERS=1 prints the measured accuracy at the end."""
import argparse
import contextlib
import io
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter, features
    import ref_match as rm
except ImportError:
    rm = None

S = 4  # shapes are drawn this many times larger and averaged down, so their edges are anti-aliased like real art
ORANGE, CREAM, BLUE, GREEN, SHADE, INK = (230, 130, 50), (250, 225, 170), (60, 120, 200), (70, 160, 90), (172, 88, 30), (16, 16, 16)
NUMBERS = {}


def tearDownModule():
    if os.environ.get('REF_MATCH_NUMBERS'):
        print('\n' + json.dumps(NUMBERS, indent=1))


def big(size, colour=(255, 255, 255), mode='RGB'):
    im = Image.new(mode, (size[0] * S, size[1] * S), colour)
    return im, ImageDraw.Draw(im)


def small(im):
    return im.resize((im.width // S, im.height // S), Image.Resampling.BOX)


def pet(d, fill, inset=0):
    """A body, a head, an ear and two legs, in a 360x300 frame; `inset` draws them that much smaller all round, without the ear."""
    for i, box in enumerate(((60, 70, 260, 230), (200, 30, 300, 130), (90, 200, 115, 270), (200, 200, 225, 270))):
        (d.ellipse if i < 2 else d.rectangle)([(v + (inset if j < 2 else -inset)) * S for j, v in enumerate(box)], fill=fill)
    if not inset:
        d.polygon([(215 * S, 50 * S), (225 * S, 5 * S), (250 * S, 40 * S)], fill=fill)


def truth(draw, size=(360, 300)):
    im, d = big(size, 0, 'L')
    draw(d, 255)
    return np.asarray(small(im)) >= 128


def iou(a, b):
    return float((a & b).sum() / (a | b).sum())


def delta_e(hexa, rgb):
    return 100 * float(np.linalg.norm(rm._oklab(np.array([int(hexa[i:i + 2], 16) for i in (1, 3, 5)])) - rm._oklab(np.array(rgb))))


def painted(size=(380, 380), outline=4, band=True, gradient=False):
    """Four flat colours, a darker band low on the body, a glint, and an ink outline; or the body as one smooth gradient."""
    sil, d = big(size, 0, 'L')
    im, line = big(size)
    for i, box in enumerate(((60, 90, 300, 300), (190, 30, 310, 150), (95, 280, 135, 350), (215, 280, 255, 350))):
        (d.ellipse if i < 2 else d.rectangle)([v * S for v in box], fill=255)
        if outline:  # the same shape, that much larger all round, in ink behind it
            (line.ellipse if i < 2 else line.rectangle)([(v + (-outline if j < 2 else outline)) * S for j, v in enumerate(box)], fill=INK)
    col, d = big(size, ORANGE)
    if gradient:
        t = np.linspace(0, 1, sil.height)[:, None, None]
        col = Image.fromarray(((np.array([250, 170, 90]) * (1 - t) + np.array([120, 50, 20]) * t) * np.ones((1, sil.width, 1))).astype(np.uint8))
        d = ImageDraw.Draw(col)
    elif band:
        low, bd = big(size, 0, 'L')
        bd.ellipse((60 * S, 90 * S, 300 * S, 300 * S), fill=255)
        bd.ellipse((40 * S, 50 * S, 330 * S, 262 * S), fill=0)
        col.paste(SHADE, mask=low)
    d.ellipse((120 * S, 170 * S, 230 * S, 262 * S), fill=CREAM)
    d.ellipse((190 * S, 30 * S, 310 * S, 150 * S), fill=BLUE)
    for box in ((95, 300, 135, 350), (215, 300, 255, 350)):
        d.rectangle([v * S for v in box], fill=GREEN)
    d.ellipse((262 * S, 62 * S, 272 * S, 72 * S), fill=(255, 255, 255))
    im.paste(col, mask=sil)
    return small(im)


def model(ear=False, belly=CREAM, size=(380, 380), scale=1.0, shift=(0, 0), legs=0, slim=0, ring=None):
    """A render of the pet as the builder would give it: transparent background. legs: that many pixels longer; slim: its legs
    that much narrower on each side; ring: a band of that colour round the belly, inside the body."""
    im, d = big(size, (0, 0, 0, 0), 'RGBA')

    def at(*v):
        return [(x * scale + shift[i % 2]) * S for i, x in enumerate(v)]

    d.ellipse(at(60, 110, 300, 300), fill=ORANGE)
    d.ellipse(at(190, 60, 310, 180), fill=BLUE)
    d.rectangle(at(95 + slim, 280, 135 - slim, 350 + legs), fill=GREEN)
    d.rectangle(at(215 + slim, 280, 255 - slim, 350 + legs), fill=GREEN)
    if ring:
        d.ellipse(at(108, 168, 242, 282), fill=ring)
    d.ellipse(at(120, 180, 230, 270), fill=belly)
    if ear:
        d.polygon([tuple(at(215, 75)), tuple(at(232, 12)), tuple(at(262, 62))], fill=BLUE)
    return small(im)


def on_white(im):
    return Image.alpha_composite(Image.new('RGBA', im.size, (255, 255, 255, 255)), im).convert('RGB')


def dimmed(a, k):
    """sRGB 0-255 values in k times their light."""
    lin = np.where(a <= 10.31475, a / 3294.6, ((a / 255 + 0.055) / 1.055) ** 2.4) * k
    return np.rint(np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055) * 255)


def half_lit(im, k=0.5, line=400):
    """The picture as a light from the top left shows it: below the line x + y = `line` the body, the head and the belly keep k
    of their light, with a hard edge as on a faceted model; the legs stand in the light. The alpha stays."""
    a = np.asarray(im).astype(np.float64)
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    dark = (xx + yy > line) & (np.abs(a[..., :3] - GREEN).max(2) > 40)
    a[..., :3] = np.where(dark[..., None], dimmed(a[..., :3], k), a[..., :3])
    return Image.fromarray(a.astype(np.uint8))


def lumpy():
    """Spheres (x, y, z, radius) of a four-legged thing facing -Y, z up; its tail swings to +X and it has one horn, so no two views match."""
    s = [(0, -0.6 + 1.4 * t, 1.0 + 0.05 * math.sin(t * 3), 0.55 - 0.1 * t) for t in np.linspace(0, 1, 9)]
    s += [(0, -1.1, 1.55, 0.42), (0, -1.45, 1.45, 0.24), (-0.25, -1.1, 2.0, 0.14), (0.25, -1.1, 2.0, 0.14), (0.3, -1.15, 2.2, 0.09)]
    s += [(x, y, 0.75 - 0.65 * t, 0.16) for x, y in ((-0.35, -0.5), (0.35, -0.5), (-0.35, 0.6), (0.35, 0.6)) for t in np.linspace(0, 1, 6)]
    s += [(0.9 * t * t, 0.9 + 0.7 * t, 1.1 + 0.5 * t, 0.14 - 0.06 * t) for t in np.linspace(0, 1, 10)]
    return np.array(s)


def view(spheres, azimuth, elevation, size=160, cut_out=True, margin=0.12):
    """The model's silhouette from a camera at that angle, orthographic: azimuth 0 looks at its front, elevation raises the camera."""
    a, e = math.radians(azimuth), math.radians(elevation)
    right, up = np.array([math.cos(a), math.sin(a), 0.0]), np.array([-math.sin(a) * math.sin(e), math.cos(a) * math.sin(e), math.cos(e)])
    x, y, r = spheres[:, :3] @ right, spheres[:, :3] @ up, spheres[:, 3]
    lo, hi = np.array([(x - r).min(), (y - r).min()]), np.array([(x + r).max(), (y + r).max()])
    k, c = size * S * (1 - 2 * margin) / (hi - lo).max(), (lo + hi) / 2
    im, d = big((size, size), 0, 'L')
    for xi, yi, ri in zip(x, y, r):
        px, py = size * S / 2 + (xi - c[0]) * k, size * S / 2 - (yi - c[1]) * k
        d.ellipse((px - ri * k, py - ri * k, px + ri * k, py + ri * k), fill=255)
    m = small(im)
    if cut_out:
        out = Image.new('RGBA', m.size, (235, 235, 240, 0))
        out.putalpha(m)
        return out
    return Image.composite(Image.new('RGB', m.size, (120, 80, 60)), Image.new('RGB', m.size, (255, 255, 255)), m)


# features of a creature that faces -Y with z up, in studs: the left one of each pair (its twin is at -x), and points of its middle
PAIRS = {'eye': (0.25, -0.9, 1.6), 'ear': (0.3, -0.7, 2.0), 'shoulder': (0.45, -0.4, 1.2), 'hip': (0.4, 0.8, 1.1), 'cheek': (0.35, -1.0, 1.35),
         'knee': (0.42, -0.45, 0.6), 'hock': (0.42, 0.85, 0.55), 'rump': (0.3, 1.2, 1.25), 'paw_f': (0.4, -0.5, 0.0), 'paw_b': (0.4, 0.9, 0.0)}
MIDDLE = {'nose': (0.0, -1.3, 1.5), 'tail': (0.0, 1.6, 1.3)}


def sighted(azimuth, elevation, lens=None, moved=None, size=(640, 480)):
    """A picture of those features seen by a camera at that azimuth and elevation, `lens` lengths of their box away (None: no
    perspective), and the points as view() takes them: fractions of the subject's bbox. Azimuth 0 looks at the front, 90 at
    the left side; elevation raises the camera. moved: (name, (dx, dy)) shifts the left one of that pair in the picture, in studs."""
    a, e = math.radians(azimuth), math.radians(elevation)
    eye = np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    right, up = np.array([math.cos(a), math.sin(a), 0.0]), np.array([-math.sin(a) * math.sin(e), math.cos(a) * math.sin(e), math.cos(e)])
    P = np.array(list(PAIRS.values()) + [(-x, y, z) for x, y, z in PAIRS.values()] + list(MIDDLE.values()))
    w = P - (P.min(0) + P.max(0)) / 2
    deep = 1.0 if lens is None else 1 - (w @ eye) / (lens * float(np.linalg.norm(P.max(0) - P.min(0))))  # nearer the camera, larger
    q = np.stack([(w @ right) / deep, (w @ up) / deep], 1)
    if moved:
        q[list(PAIRS).index(moved[0])] += moved[1]
    lo, hi = q.min(0), q.max(0)
    k = 0.8 * min(size[0] / (hi[0] - lo[0]), size[1] / (hi[1] - lo[1]))
    px = np.stack([size[0] / 2 + (q[:, 0] - (lo[0] + hi[0]) / 2) * k, size[1] / 2 - (q[:, 1] - (lo[1] + hi[1]) / 2) * k], 1)
    im = Image.new('RGB', size, (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.polygon([tuple(v) for v in px[np.argsort(np.arctan2(px[:, 1] - px[:, 1].mean(), px[:, 0] - px[:, 0].mean()))]], fill=ORANGE)
    for x, y in px:  # a dot on every point, so that the subject's bbox is theirs
        d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=ORANGE)
    x0, y0 = px.min(0) - 3
    x1, y1 = px.max(0) + 3
    at, n = [[(x - x0) / (x1 - x0), (y - y0) / (y1 - y0)] for x, y in px], len(PAIRS)
    points = {name: [at[i], at[n + i]] + (['floor'] if name.startswith('paw') else []) for i, name in enumerate(PAIRS)}
    points.update({name: [at[2 * n + i], 'mid'] for i, name in enumerate(MIDDLE)})
    return im, points


class Case(unittest.TestCase):
    def setUp(self):
        if rm is None:
            self.skipTest('numpy or Pillow is missing')
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def save(self, im, name, **options):
        im.save(self.dir / name, **options)
        return self.dir / name

    def cut(self, im, name='ref.png', **options):
        result = rm.mask(self.save(im, name), self.dir / 'mask.png', **options)
        with Image.open(result['mask']) as m:
            return result, np.asarray(m) > 0


class Cut(Case):
    def test_a_white_eye_on_a_white_page_stays_subject(self):
        im, d = big((360, 300))
        pet(d, ORANGE)
        d.ellipse((240 * S, 60 * S, 262 * S, 82 * S), fill=(255, 255, 255))
        result, m = self.cut(small(im))
        NUMBERS['mask iou, white page with a white eye'] = round(iou(m, truth(pet)), 4)
        self.assertGreater(iou(m, truth(pet)), 0.99)
        self.assertTrue(m[71, 251], 'the eye')
        self.assertEqual((result['method'], result['bg'], result['holes'], result['filled']), ('border', '#ffffff', 0, 1))
        self.assertEqual(result['bbox'], [60, 6, 300, 270])
        self.assertEqual(result['area_px'], int(m.sum()))

    def test_a_graded_page_is_fitted_from_the_border(self):
        yy, xx = np.mgrid[0:300 * S, 0:360 * S] / (300.0 * S)
        page = np.stack([150 + 80 * yy + 20 * xx, 190 + 50 * yy, 235 - 40 * xx], -1).astype(np.uint8)
        im = Image.fromarray(page)
        pet(ImageDraw.Draw(im), ORANGE)
        result, m = self.cut(small(im))
        NUMBERS['mask iou, graded page'] = round(iou(m, truth(pet)), 4)
        self.assertEqual(result['method'], 'border-gradient')
        self.assertGreater(iou(m, truth(pet)), 0.99)

    def test_a_ground_shadow_is_left_out_and_reported(self):
        for name, grey, blur in (('soft', 150, 10), ('hard-edged', 205, 0)):
            im, d = big((360, 300))
            d.ellipse((40 * S, 252 * S, 290 * S, 288 * S), fill=(grey,) * 3)
            im = im.filter(ImageFilter.GaussianBlur(blur * S)) if blur else im
            pet(ImageDraw.Draw(im), ORANGE)
            result, m = self.cut(small(im))
            NUMBERS[f'mask iou, {name} grey ground shadow'] = round(iou(m, truth(pet)), 4)
            self.assertTrue(result['shadow_suspected'], name)
            self.assertGreater(iou(m, truth(pet)), 0.98, name)
            self.assertIn('shadow', ' '.join(result['warnings']))
            self.assertLess(result['faint_edge'], 0.05, name)
            kept, whole = self.cut(small(im), shadow='keep')
            self.assertTrue(kept['shadow_suspected'], name)
            self.assertGreater(whole.sum(), 1.1 * m.sum(), name)

    def test_a_shadow_under_a_grey_subject_is_flagged_where_it_cannot_be_removed(self):
        im, d = big((360, 300))
        d.ellipse((40 * S, 252 * S, 290 * S, 288 * S), fill=(150, 150, 150))
        im = im.filter(ImageFilter.GaussianBlur(10 * S))
        pet(ImageDraw.Draw(im), (128, 128, 128))  # the shadow's own tint: colour cannot tell the two apart
        result, m = self.cut(small(im))
        NUMBERS['mask iou, soft grey shadow under a grey subject (flagged, not removed)'] = [round(iou(m, truth(pet)), 4), result['faint_edge']]
        self.assertGreater(result['faint_edge'], 0.1)
        self.assertTrue(result['shadow_suspected'])
        self.assertIn('fades into the page', ' '.join(result['warnings']))

    def test_a_backdrop_that_glows_in_the_middle_is_followed_inward(self):
        yy, xx = np.mgrid[0:300 * S, 0:360 * S]
        glow = np.exp(-(((xx - 180 * S) / (150.0 * S)) ** 2 + ((yy - 150 * S) / (150.0 * S)) ** 2))[..., None]  # the backdrop of a model viewer
        im = Image.fromarray((np.array([20, 90, 140]) * (1 - glow) + np.array([140, 215, 250]) * glow).astype(np.uint8))
        pet(ImageDraw.Draw(im), ORANGE)
        result, m = self.cut(small(im))
        NUMBERS['mask iou, backdrop bright in the middle'] = round(iou(m, truth(pet)), 4)
        self.assertEqual(result['method'], 'border-smooth')
        self.assertGreater(iou(m, truth(pet)), 0.99)
        self.assertIn('smooth backdrop', ' '.join(result['warnings']))

    def test_a_glow_with_no_edge_keeps_the_tolerance_cut(self):
        im = Image.new('RGB', (200, 200), (255, 255, 255))
        ImageDraw.Draw(im).ellipse((60, 60, 140, 140), fill=(90, 90, 200))
        result, m = self.cut(im.filter(ImageFilter.GaussianBlur(40)))  # followed inward, the whole glow would go as page
        self.assertEqual(result['method'], 'border')
        self.assertTrue(m[100, 100])
        self.assertGreater(result['faint_edge'], 0.5)
        self.assertIn('fades into the page', ' '.join(result['warnings']))

    def test_a_saved_transparency_grid_is_page(self):
        yy, xx = np.mgrid[0:300 * S, 0:360 * S] // (13 * S)
        im = Image.fromarray(np.stack([np.where((yy + xx) % 2 == 0, 255, 204).astype(np.uint8)] * 3, -1))
        pet(ImageDraw.Draw(im), ORANGE)
        result, m = self.cut(small(im))
        NUMBERS['mask iou, grey and white grid page'] = round(iou(m, truth(pet)), 4)
        self.assertEqual(result['method'], 'border-two-tone')
        self.assertGreater(iou(m, truth(pet)), 0.99)

    def test_a_png_that_was_once_a_jpeg_gets_the_lossy_tolerance(self):
        im, d = big((360, 300))
        pet(d, ORANGE)
        packed = io.BytesIO()
        small(im).save(packed, 'JPEG', quality=60)
        result, m = self.cut(Image.open(packed).convert('RGB'))  # saved again as a PNG: the file no longer says it is lossy
        NUMBERS['mask iou, PNG that was a JPEG of quality 60'] = round(iou(m, truth(pet)), 4)
        self.assertEqual(result['tol'], 26.0)
        self.assertGreater(iou(m, truth(pet)), 0.99)
        self.assertEqual(self.cut(small(im))[0]['tol'], 18.0, 'a clean page keeps the tighter one')

    def test_transparency_is_the_cut(self):
        im, d = big((360, 300), (0, 0, 0, 0), 'RGBA')
        pet(d, ORANGE + (255,))
        result, m = self.cut(small(im))
        NUMBERS['mask iou, alpha'] = round(iou(m, truth(pet)), 4)
        self.assertEqual(result['method'], 'alpha')
        self.assertGreater(iou(m, truth(pet)), 0.995)

    def test_a_ring_keeps_its_hole_unless_told_to_fill_it(self):
        def ring(d, fill):
            d.ellipse((70 * S, 40 * S, 290 * S, 260 * S), fill=fill)
            d.ellipse((105 * S, 75 * S, 255 * S, 225 * S), fill=0 if fill == 255 else (255, 255, 255))

        im, d = big((360, 300))
        ring(d, (60, 140, 90))
        result, m = self.cut(small(im))
        NUMBERS['mask iou, ring'] = round(iou(m, truth(ring)), 4)
        self.assertEqual(result['holes'], 1)
        self.assertFalse(m[150, 180], 'the middle of the ring')
        self.assertGreater(iou(m, truth(ring)), 0.99)
        filled, m = self.cut(small(im), holes='fill')
        self.assertTrue(m[150, 180])
        self.assertEqual(filled['holes'], 0)

    def test_a_white_body_inside_a_broken_outline_is_not_flooded(self):
        im, d = big((360, 300))
        pet(d, INK)
        pet(d, (255, 255, 255), inset=4)  # a 4 px line is left
        d.rectangle((150 * S, 60 * S, 152 * S, 80 * S), fill=(255, 255, 255))  # with a 2 px break
        m = self.cut(small(im))[1]
        NUMBERS['mask iou, white body in a 4 px outline with a 2 px gap'] = round(iou(m, truth(pet)), 4)
        self.assertGreater(iou(m, truth(pet)), 0.99)
        self.assertEqual(self.cut(small(im), holes='keep')[0]['holes'], 1)

    def test_every_file_kind_loads_upright(self):
        im, d = big((120, 90))
        d.ellipse((20 * S, 15 * S, 100 * S, 75 * S), fill=ORANGE)
        im = small(im)
        want = truth(lambda d, fill: d.ellipse((20 * S, 15 * S, 100 * S, 75 * S), fill=fill), (120, 90))
        kinds = {'grey.png': im.convert('L'), 'indexed.png': im.convert('P'), 'photo.jpg': im, 'deep.png': Image.fromarray(np.asarray(im.convert('L')).astype(np.uint16) * 257)}
        if features.check('webp'):
            kinds['lossy.webp'] = im
        for name, kind in kinds.items():
            self.assertGreater(iou(self.cut(kind, name)[1], want), 0.97, name)
        exif = Image.Exif()
        exif[0x0112] = 6  # stored on its side, to be shown turned a quarter clockwise
        result = rm.mask(self.save(im.transpose(Image.Transpose.ROTATE_90), 'turned.jpg', exif=exif), self.dir / 'mask.png')
        with Image.open(result['mask']) as turned:
            self.assertGreater(iou(np.asarray(turned) > 0, want), 0.97)
        self.assertEqual(result['size'], [120, 90])

    def test_a_large_image_is_measured_small_and_answered_at_its_own_size(self):
        im, d = big((1024, 853))
        pet(d, ORANGE)
        result, m = self.cut(im)  # 4096 x 3412
        self.assertEqual(result['size'], [4096, 3412])
        self.assertEqual(m.shape, (3412, 4096))
        self.assertGreater(iou(m, np.asarray(im.convert('L')) < 200), 0.99)

    def test_what_cannot_be_read_is_one_line_and_exit_1(self):
        with self.assertRaises(ValueError):
            rm.mask(self.dir / 'absent.png')
        blank = self.save(Image.new('RGB', (40, 40), (255, 255, 255)), 'blank.png')
        for argv in (['mask', str(self.dir / 'absent.png'), '--out', 'x.png'], ['mask', str(blank), '--out', str(self.dir / 'x.png')],
                     ['mask', str(blank)], ['mask', str(blank), '--out', 'x.png', '--bg', 'red'], ['fit', str(blank), str(self.dir)], ['sharpen']):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(rm.main(argv), 1, argv)
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(err.getvalue().count('\n'), 1, err.getvalue())
        with mock.patch.object(rm, 'mask', side_effect=KeyError('bbox')), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(rm.main(['mask', str(blank), '--out', 'x.png']), 1)  # a failure nobody foresaw is one line too, with its type
        self.assertRegex(err.getvalue(), r"^ref_match: KeyError: 'bbox'\n$")

    def collared(self, lit=(248, 248, 240)):
        """A head, a body and a collar between them on a white page: the collar's left half is lit to the page's own white
        and its left end touches the page."""
        def draw(d, fill, collar=None):
            d.rectangle((100 * S, 30 * S, 260 * S, 140 * S), fill=fill)
            d.rectangle((90 * S, 170 * S, 270 * S, 290 * S), fill=fill)
            d.rectangle((100 * S, 140 * S, 260 * S, 170 * S), fill=collar[1] if collar else fill)
            if collar:
                d.rectangle((100 * S, 140 * S, 180 * S, 170 * S), fill=collar[0])

        im, d = big((360, 320))
        draw(d, BLUE, (lit, (150, 150, 150)))
        return small(im), truth(draw, (360, 320))

    def test_a_page_coloured_part_the_subject_bounds_is_kept_and_told_of(self):
        im, whole = self.collared()
        result, m = self.cut(im)
        NUMBERS['mask iou, lit white collar on a white page: kept by default, cut away at --tol 18'] = [round(iou(m, whole), 4)]
        self.assertTrue(m[155, 140], 'the lit half of the collar')
        self.assertGreater(iou(m, whole), 0.99)
        self.assertEqual(result['kept'], 1)
        self.assertRegex(' '.join(result['warnings']), r'page-coloured part that touches the page is kept as subject \(\d\.\d% of the subject, round \(0\.\d\d, 0\.\d\d\)')
        with Image.open(result['cut_png']) as shown:  # kept tinted green, removed tinted red
            self.assertEqual(shown.size, (360, 320))
            kept, page = shown.getpixel((140, 155)), shown.getpixel((20, 300))
            self.assertGreater(kept[1], kept[0], 'the kept collar')
            self.assertGreater(page[0], page[1], 'the removed page')
        told, cut = self.cut(im, tol=18)  # the caller's own tolerance cuts by it alone, and says what it took
        NUMBERS['mask iou, lit white collar on a white page: kept by default, cut away at --tol 18'].append(round(iou(cut, whole), 4))
        self.assertFalse(cut[155, 140])
        self.assertEqual(told['kept'], 0)
        self.assertRegex(' '.join(told['warnings']), r'page-coloured area the subject bounds on its other sides is cut away as page \(.*--tol 3 keeps it')
        self.assertTrue(self.cut(im, tol=3)[1][155, 140], 'the tolerance the warning names keeps it')

    def test_a_shadow_of_no_size_earns_no_note_and_a_given_mask_is_scored(self):
        im, d = big((360, 300))
        d.ellipse((150 * S, 268 * S, 180 * S, 274 * S), fill=(205, 205, 205))  # a speck of shadow between the feet: 0.4% of the subject
        pet(ImageDraw.Draw(im), ORANGE)
        result, m = self.cut(small(im))
        self.assertGreater(iou(m, truth(pet)), 0.99)
        self.assertNotIn('a shadow (0%', ' '.join(result['warnings']))
        ref = self.dir / 'ref.png'
        own = rm.measure(ref, mask=result['mask'])['cut']
        self.assertEqual((own['method'], own['faint_edge'], own['warnings']), ('mask', 0.0, []))
        loose = Image.fromarray(rm._grow(m, True, 12))  # a mask drawn a dozen pixels wide of the subject: its edge runs through the page
        wide = rm.measure(ref, mask=self.save(loose, 'loose.png'))['cut']
        self.assertGreater(wide['faint_edge'], 0.9)
        self.assertIn('no clear step against the page', ' '.join(wide['warnings']))


class Shape(Case):
    def shape(self, draw, size=(420, 420)):
        im, d = big(size)
        draw(d)
        return rm.measure(self.save(small(im), 'shape.png'), self.dir)

    def polygon(self, points):
        return self.shape(lambda d: d.polygon([(210 * S + x * S, 210 * S + y * S) for x, y in points], fill=ORANGE))

    def test_a_circle_has_no_corners_and_mirrors_onto_itself(self):
        r = self.shape(lambda d: d.ellipse((50 * S, 50 * S, 370 * S, 370 * S), fill=ORANGE))
        NUMBERS['measure circle'] = {'corners': r['outline']['corners'], 'straight': r['outline']['straight'], 'symmetry': r['symmetry']}
        self.assertEqual((r['outline']['corners'], r['parts'], r['holes']), (0, 1, 0))
        self.assertLess(r['outline']['straight'], 0.05)
        self.assertGreater(r['symmetry'], 0.99)
        self.assertAlmostEqual(r['aspect'], 1.0, delta=0.01)
        self.assertAlmostEqual(r['fill'], math.pi / 4, delta=0.01)
        self.assertAlmostEqual(r['centroid'][0], 0.5, delta=0.01)
        self.assertEqual(len(r['width_profile']), 20)
        self.assertAlmostEqual(r['width_profile'][9], 1.0, delta=0.02)
        self.assertAlmostEqual(r['width_profile'][0], 0.29, delta=0.04)  # the top twentieth of a circle
        self.assertAlmostEqual(r['thin'], 1 - 0.96 ** 2, delta=0.02)
        self.assertLess(r['thin_parts'], 0.01)
        with Image.open(r['outline_png']) as im:
            self.assertLessEqual(im.width, 1024)

    def test_a_square_and_a_star_count_their_corners(self):
        for turn in (0.0, 0.3):  # radians: a turned shape has no edge along the pixel grid
            c, s = math.cos(turn), math.sin(turn)
            square = self.polygon([(x * c - y * s, x * s + y * c) for x, y in ((-140, -140), (140, -140), (140, 140), (-140, 140))])
            star = self.polygon([(r * math.sin(i * math.pi / 5 + turn), -r * math.cos(i * math.pi / 5 + turn)) for i in range(10) for r in (170 if i % 2 == 0 else 65,)])
            NUMBERS[f'measure square turned {turn}'] = square['outline']
            NUMBERS[f'measure star turned {turn}'] = star['outline']
            self.assertEqual(square['outline']['corners'], 4)
            self.assertEqual(star['outline']['corners'], 10)
            self.assertGreater(square['outline']['straight'], 0.8)
            self.assertGreater(star['outline']['straight'], 0.6)

    def test_corners_are_listed_as_points_and_a_grid_is_drawn(self):
        r = self.polygon([(-140, -140), (140, -140), (140, 140), (-140, 140)])
        self.assertEqual(len(r['points']), 4)
        self.assertEqual({(round(x), round(y)) for x, y in r['points']}, {(0, 0), (1, 0), (1, 1), (0, 1)})
        for x, y in r['points']:  # a square's corners are its bbox's corners, in fractions of that bbox
            self.assertLess(max(min(x, 1 - x), min(y, 1 - y)), 0.05, r['points'])
        with Image.open(r['grid_png']) as im:  # the 280 px bbox drawn 3 times larger, so a tenth of it is 84 px, in a labelled edge
            self.assertAlmostEqual(max(im.size), 918, delta=6)
        self.assertTrue(Path(r['cut_png']).is_file())
        self.assertNotIn('grid_png', rm.measure(self.dir / 'shape.png'), 'nothing is written without --out')
        self.assertNotIn('cut_png', rm.measure(self.dir / 'shape.png'))

    def test_a_long_subject_gets_a_grid_it_can_be_read_in(self):
        worm = self.shape(lambda d: d.rounded_rectangle((20 * S, 100 * S, 720 * S, 200 * S), radius=50 * S, fill=ORANGE), (740, 300))
        self.assertAlmostEqual(worm['aspect'], 7.0, delta=0.05)
        with Image.open(worm['grid_png']) as im:  # a tenth of its short side is 28 px, where 900 px on the long side left 13
            NUMBERS['grid.png of a 700 x 100 subject'] = list(im.size)
            self.assertGreaterEqual(min(im.size), 280)
            self.assertLessEqual(max(im.size), 2400)

    def test_the_lean_of_a_drawing_is_told_in_percent_of_its_width(self):
        def monster(d, lean=0):  # a body 200 px wide, and two legs that stand `lean` px right of its middle
            d.ellipse((110 * S, 60 * S, 310 * S, 260 * S), fill=ORANGE)
            for x in (160, 260):
                d.rectangle(((x - 15 + lean) * S, 240 * S, (x + 15 + lean) * S, 380 * S), fill=ORANGE)

        even, off = self.shape(monster)['mirror'], self.shape(lambda d: monster(d, -6))['mirror']
        NUMBERS['measure mirror: legs under the middle, legs 6 px (3% of the width) left of it'] = [even, off]
        self.assertEqual((even['straight'], even['axis'], even['upper'], even['lower']), (True, 0.5, 0.5, 0.5))
        self.assertGreater(even['iou'], 0.99)
        self.assertAlmostEqual(even['shift'], 0.0, delta=0.3)
        self.assertAlmostEqual(off['shift'], -3.0, delta=0.6)
        self.assertAlmostEqual(off['upper'], 0.5, delta=0.003)
        lopsided = self.shape(lambda d: (d.ellipse((40 * S, 150 * S, 260 * S, 300 * S), fill=ORANGE), d.ellipse((200 * S, 60 * S, 330 * S, 190 * S), fill=ORANGE)))
        self.assertFalse(lopsided['mirror']['straight'])

    def test_a_tall_ellipse_and_a_lopsided_shape(self):
        tall = self.shape(lambda d: d.ellipse((130 * S, 50 * S, 290 * S, 370 * S), fill=ORANGE))
        NUMBERS['measure tall ellipse'] = {'aspect': tall['aspect'], 'corners': tall['outline']['corners'], 'straight': tall['outline']['straight']}
        self.assertAlmostEqual(tall['aspect'], 0.5, delta=0.01)
        self.assertEqual(tall['outline']['corners'], 0)
        self.assertLess(tall['outline']['straight'], 0.1)

        def lopsided(d):
            d.ellipse((40 * S, 150 * S, 260 * S, 300 * S), fill=ORANGE)
            d.ellipse((200 * S, 60 * S, 330 * S, 190 * S), fill=ORANGE)
            d.rectangle((70 * S, 280 * S, 100 * S, 380 * S), fill=ORANGE)

        r = self.shape(lopsided)
        NUMBERS['measure lopsided symmetry'] = r['symmetry']
        self.assertLess(r['symmetry'], 0.6)

    def test_parts_holes_and_thin_parts_are_counted(self):
        def two(d):
            d.ellipse((40 * S, 40 * S, 240 * S, 240 * S), fill=ORANGE)
            d.ellipse((65 * S, 65 * S, 215 * S, 215 * S), fill=(255, 255, 255))
            d.ellipse((290 * S, 300 * S, 380 * S, 390 * S), fill=ORANGE)
            d.line((140 * S, 240 * S, 140 * S, 400 * S), fill=ORANGE, width=5 * S)  # a whisker 5 px wide

        r = self.shape(two)
        self.assertEqual((r['parts'], r['holes']), (2, 1))
        self.assertGreater(r['thin_parts'], 0.015)
        self.assertEqual(r['cut']['holes'], 1)

    def test_runs_per_row_count_ears_and_legs(self):
        def eared(d):
            d.ellipse((100 * S, 120 * S, 320 * S, 300 * S), fill=ORANGE)
            for x in (130, 250):
                d.ellipse((x * S, 30 * S, (x + 40) * S, 160 * S), fill=ORANGE)
                d.rectangle(((x - 5) * S, 280 * S, (x + 45) * S, 390 * S), fill=ORANGE)

        runs = self.shape(eared)['row_runs']
        self.assertEqual((runs[:5], set(runs[6:14]), runs[-5:]), ([2] * 5, {1}, [2] * 5))

    def test_a_mask_file_stands_in_for_the_cut(self):
        im, d = big((360, 300))
        pet(d, ORANGE)
        ref = self.save(small(im), 'ref.png')
        made = rm.mask(ref, self.dir / 'm.png')
        own, given = rm.measure(ref), rm.measure(ref, mask=made['mask'])
        self.assertEqual(given['cut']['method'], 'mask')
        self.assertEqual(own['bbox'], given['bbox'])
        self.assertAlmostEqual(own['fill'], given['fill'], delta=0.005)
        with self.assertRaises(ValueError):
            rm.measure(ref, mask=self.save(Image.new('L', (50, 90), 255), 'narrow.png'))


class Colours(Case):
    def test_flat_colours_a_shade_band_and_an_outline_are_told_apart(self):
        r = rm.palette(self.save(painted(), 'cel.png'), self.dir)
        found = {name: min(r['colours'], key=lambda c: delta_e(c['hex'], rgb)) for name, rgb in
                 (('orange', ORANGE), ('cream', CREAM), ('blue', BLUE), ('green', GREEN), ('shade', SHADE), ('ink', INK))}
        errors = {name: round(delta_e(found[name]['hex'], rgb), 2) for name, rgb in (('orange', ORANGE), ('cream', CREAM), ('blue', BLUE), ('green', GREEN))}
        NUMBERS['palette delta E of the four flat colours'] = errors
        NUMBERS['palette style, cel'] = r['style']
        self.assertEqual(len(r['colours']), 6)
        self.assertLess(max(errors.values()), 2.0)
        self.assertEqual(found['shade']['shade_of'], r['colours'].index(found['orange']))
        self.assertTrue(found['ink']['outline'])
        self.assertEqual([c['outline'] for c in r['colours']].count(True), 1)
        self.assertEqual([c['shade_of'] is not None for c in r['colours']].count(True), 1)
        self.assertEqual((r['style']['shading'], r['style']['outlined'], r['style']['gloss_spots']), ('cel', True, 1))
        self.assertAlmostEqual(sum(c['share'] for c in r['colours']), 1.0, delta=0.01)
        self.assertLess(found['shade']['where'][1] - found['blue']['where'][1], 0.9)
        self.assertGreater(found['shade']['where'][1], 0.6, 'the band is low on the body')
        self.assertLess(found['blue']['where'][1], 0.3, 'the head is high')
        NUMBERS['palette outline width, px, of a 4 px line'] = round(r['style']['outline_width'] * 328 / 100, 2)
        self.assertAlmostEqual(r['style']['outline_width'] * 328 / 100, 4, delta=1)  # the outlined figure is 328 px tall
        with Image.open(r['palette_png']) as im:
            self.assertLessEqual(im.width, 1024)

    def test_the_dark_side_of_a_lit_model_is_not_an_outline(self):
        im, d = big((380, 380))
        d.ellipse((60 * S, 90 * S, 300 * S, 300 * S), fill=(70, 34, 12))
        d.ellipse((56 * S, 86 * S, 296 * S, 296 * S), fill=ORANGE)  # the lit body 4 px up and left: a thin dark crescent stays along the lower right
        r = rm.palette(self.save(small(im), 'lit.png'))
        self.assertEqual((r['style']['outlined'], r['style']['outline_width'], [c['outline'] for c in r['colours']]), (False, 0.0, [False, False]))

    def test_small_spots_the_list_misses_are_accents(self):
        im = painted()
        d = ImageDraw.Draw(im)
        d.ellipse((232, 80, 244, 92), fill=(20, 20, 60))  # an eye 12 px wide, 0.2% of the figure
        d.ellipse((150, 140, 166, 150), fill=(240, 120, 150))  # a cheek
        r = rm.palette(self.save(im, 'eyed.png'))
        eye, cheek = (min(r['accents'], key=lambda c: delta_e(c['hex'], rgb)) for rgb in ((20, 20, 60), (240, 120, 150)))
        NUMBERS['palette accents'] = r['accents']
        self.assertLess(max(delta_e(eye['hex'], (20, 20, 60)), delta_e(cheek['hex'], (240, 120, 150))), 2.0)
        self.assertAlmostEqual(eye['where'][0], (238 - 56) / 258, delta=0.03)
        self.assertAlmostEqual(eye['where'][1], (86 - 26) / 328, delta=0.03)
        self.assertEqual(len(r['colours']), 6, 'the six large colours stay as they were')

    def test_shading_reads_flat_cel_or_soft(self):
        flat = rm.palette(self.save(painted(band=False, outline=0), 'flat.png'))['style']
        soft = rm.palette(self.save(painted(gradient=True), 'soft.png'))['style']
        photo = rm.palette(self.save(painted(), 'cel.jpg', quality=75))['style']
        NUMBERS['palette soft_share: flat, cel as JPEG, gradient'] = [flat['soft_share'], photo['soft_share'], soft['soft_share']]
        self.assertEqual((flat['shading'], flat['outlined'], flat['shade_colours']), ('flat', False, 0))
        self.assertEqual(soft['shading'], 'soft')
        self.assertEqual(photo['shading'], 'cel')
        self.assertGreater(photo['texture_noise'], flat['texture_noise'])

    def test_the_same_image_gives_the_same_answer(self):
        ref = self.save(painted(), 'cel.png')
        self.assertEqual(json.dumps(rm.palette(ref)), json.dumps(rm.palette(ref)))
        self.assertEqual(json.dumps(rm.measure(ref)), json.dumps(rm.measure(ref)))

    def test_the_darkest_colours_are_not_stretched_and_the_rest_keep_their_distances(self):
        def plain(rgb):  # OKLab as published
            c = np.asarray(rgb, np.float64) / 255
            return np.cbrt(np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) @ rm.M1.T) @ rm.M2.T

        def apart(a, b, lab=rm._oklab):
            return 100 * float(np.linalg.norm(lab(np.array(a)) - lab(np.array(b))))

        table = {f'{a} {b}': [round(apart(a, b, plain), 2), round(apart(a, b), 2)] for a, b in (
            ((0, 0, 0), (1, 1, 1)), ((0, 0, 0), (17, 17, 17)), ((0, 0, 0), (32, 32, 32)), ((10, 11, 11), (29, 24, 49)), ((26, 27, 28), (44, 46, 48)),
            ((64, 64, 64), (80, 80, 80)), ((128, 128, 128), (144, 144, 144)), (ORANGE, SHADE), (BLUE, GREEN), ((0, 0, 0), (128, 128, 128)))}
        NUMBERS['delta E of pairs: OKLab as published, and with the dark knee'] = table
        self.assertGreater(table['(0, 0, 0) (1, 1, 1)'][0], 6)
        self.assertLess(table['(0, 0, 0) (1, 1, 1)'][1], 0.5)
        self.assertLess(table['(0, 0, 0) (17, 17, 17)'][1], 5)
        for pair, (before, now) in table.items():
            if '(0, 0, 0)' not in pair and '(10, 11, 11)' not in pair:  # both colours at sRGB 25 or over
                self.assertAlmostEqual(now, before, delta=0.02 * before, msg=pair)
        greys = np.arange(256)[:, None] * np.ones((1, 3))
        self.assertTrue((rm._rgb(rm._oklab(greys)) == greys).all(), 'every grey comes back from OKLab as itself')
        dark = np.random.default_rng(3).integers(0, 40, (5000, 3))
        self.assertTrue((rm._rgb(rm._oklab(dark)) == dark).all())

    def test_rows_carry_ids_and_are_written_for_compare(self):
        r = rm.palette(self.save(painted(), 'cel.png'), self.dir)
        self.assertEqual([c['id'] for c in r['colours']] + [a['id'] for a in r['accents']], list(range(6 + len(r['accents']))))
        shade = next(c for c in r['colours'] if c['shade_of'] is not None)
        self.assertLess(delta_e(r['colours'][shade['shade_of']]['hex'], ORANGE), 2, 'shade_of is the id of the lighter colour')
        self.assertEqual(json.loads(Path(r['palette_json']).read_text(encoding='utf-8')), r)
        self.assertEqual((r['k'], r['near']), (6, 4.0))
        self.assertNotIn('palette_json', rm.palette(self.dir / 'cel.png'), 'nothing is written without --out')

    def test_near_tones_are_one_row_that_names_them_and_can_be_listed_apart(self):
        arm = (220, 122, 44)  # a little darker than the body: a tone of its own, 2.8 from it
        im = painted(band=False, outline=0)
        ImageDraw.Draw(im).rectangle((80, 180, 120, 240), fill=arm)
        r = rm.palette(self.save(im, 'tones.png'))
        body = min(r['colours'], key=lambda c: delta_e(c['hex'], ORANGE))
        NUMBERS['palette tones of a body with a slightly darker arm'] = body['tones']
        self.assertGreater(delta_e(body['tones'][1][0], ORANGE), 2)
        self.assertLess(max(delta_e(body['tones'][0][0], ORANGE), delta_e(body['tones'][1][0], arm)), 1.0)
        self.assertAlmostEqual(body['tones'][1][1], 41 * 61 / rm.mask(self.dir / 'tones.png')['area_px'], delta=0.01)
        self.assertNotIn('tones', min(r['colours'], key=lambda c: delta_e(c['hex'], BLUE)))
        apart = rm.palette(self.dir / 'tones.png', k=8, near=1.5)
        self.assertEqual([delta_e(c['hex'], arm) < 1 for c in apart['colours']].count(True), 1, 'a row of its own')
        with self.assertRaisesRegex(ValueError, '--near'):
            rm.palette(self.dir / 'tones.png', near=0.1)

    def test_a_darker_marking_inside_its_lighter_tone_is_no_shade(self):
        r = rm.palette(self.save(on_white(model(ring=SHADE)), 'ring.png'))  # the band of the cel picture, but round the belly: it meets no outline
        ring = min(r['colours'], key=lambda c: delta_e(c['hex'], SHADE))
        self.assertLess(delta_e(ring['hex'], SHADE), 2)
        self.assertIsNone(ring['shade_of'])
        self.assertEqual((r['style']['shading'], r['style']['shade_colours']), ('flat', 0))
        lit = rm.palette(self.save(on_white(half_lit(model())), 'lit.png'), k=8)  # three of its paints in half the light below a line
        shades = {c['id']: c['shade_of'] for c in lit['colours'] if c['shade_of'] is not None}
        NUMBERS['palette of three paints half in shadow: shade_of'] = shades
        self.assertEqual((lit['style']['shading'], len(lit['colours']), len(shades)), ('cel', 7, 3))
        for j, i in shades.items():  # each shade is its own paint in half the light: the belly's too, which no silhouette bounds
            self.assertLess(delta_e(lit['colours'][j]['hex'], dimmed(np.array(rm._unhex(lit['colours'][i]['hex']), float), 0.5)), 2.5)
        self.assertEqual([delta_e(lit['colours'][i]['hex'], CREAM) < 2 for i in shades.values()].count(True), 1)

    def test_on_lit_art_an_eye_is_an_accent_and_a_darker_facet_is_not(self):
        a = np.asarray(painted(gradient=True)).copy()
        yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
        ball = (xx - 150) ** 2 + (yy - 150) ** 2 <= 8 ** 2  # a cyan ball lit from above: all its light at the top, a quarter at the bottom
        a[ball] = dimmed(np.array([[0.0, 200.0, 215.0]]), (1 - 0.75 * (yy[ball] - 142) / 16)[:, None])
        a[200:214, 90:104] = dimmed(a[200:214, 90:104].astype(float), 0.6)  # a facet of the body turned from the light
        r = rm.palette(self.save(Image.fromarray(a), 'eye.png'))
        NUMBERS['palette accents on lit art'] = r['accents']
        self.assertEqual(r['style']['shading'], 'soft')
        eye = min(r['accents'], key=lambda c: abs(c['where'][0] - (150 - 56) / 258) + abs(c['where'][1] - (150 - 26) / 328))
        self.assertAlmostEqual(eye['where'][0], (150 - 56) / 258, delta=0.02)
        self.assertAlmostEqual(eye['where'][1], (150 - 26) / 328, delta=0.02)
        self.assertGreaterEqual(eye['id'], len(r['colours']))
        for c in r['accents']:
            self.assertGreater(abs(c['where'][0] - (97 - 56) / 258) + abs(c['where'][1] - (207 - 26) / 328), 0.05, 'the facet')

    def test_a_part_of_the_picture_can_be_read_alone(self):
        ref = self.save(painted(), 'cel.png')
        head = rm.palette(ref, box=(0.55, 0.0, 1.0, 0.35))
        self.assertEqual(head['box'], [0.55, 0.0, 1.0, 0.35])
        self.assertLess(delta_e(head['colours'][0]['hex'], BLUE), 2)
        self.assertGreater(head['colours'][0]['share'], 0.6)
        self.assertLess(head['colours'][0]['where'][1], 0.3, 'places stay in fractions of the whole bbox')
        for box in ((0.0, 0.0, 0.01, 0.01), 'left'):
            with self.assertRaisesRegex(ValueError, '--box'):
                rm.palette(ref, box=box)


class Score(Case):
    def setUp(self):
        super().setUp()
        self.ref = self.save(Image.alpha_composite(Image.new('RGBA', (380, 380), (255, 255, 255, 255)), model()).convert('RGB'), 'ref.png')

    def score(self, render, **options):
        return rm.compare(self.ref, self.save(render, 'render.png'), self.dir, **options)

    def test_a_shape_matches_itself_at_any_size(self):
        same, smaller = self.score(model()), self.score(model(size=(260, 300), scale=0.6, shift=(20, 30)))
        NUMBERS['compare iou: itself, itself at 0.6 scale'] = [same['iou'], smaller['iou']]
        NUMBERS['compare outline of itself at 0.6 scale (the floor)'] = smaller['outline']
        self.assertGreater(same['iou'], 0.995)
        self.assertGreater(smaller['iou'], 0.99)
        self.assertAlmostEqual(smaller['scale'], 1 / 0.6, delta=0.02)
        self.assertEqual((same['missing']['blobs'], same['extra']['blobs']), ([], []))
        self.assertLess(same['outline']['p95'], 0.5)
        self.assertLess(smaller['outline']['max'], 1.5)
        self.assertLess(same['palette']['mean_delta_e'], 1.0)

    def test_the_frame_carries_a_reference_pixel_into_the_render(self):
        render = self.save(model(size=(260, 300), scale=0.6, shift=(20, 30)), 'small.png')
        frame = rm.compare(self.ref, render, self.dir)['frame']
        a, b = rm.measure(self.ref)['bbox'], rm.measure(render)['bbox']
        NUMBERS['compare frame: scale and shift for a render at 0.6 scale, shifted (20, 30)'] = [frame['scale'], frame['shift']]
        for i in range(4):
            self.assertAlmostEqual(frame['bbox'][i], a[i], delta=1)
            self.assertAlmostEqual(frame['scale'] * a[i] + frame['shift'][i % 2], b[i], delta=1.5)
        self.assertAlmostEqual(frame['scale'], 0.6, delta=0.01)

    def test_an_added_ear_is_an_extra_blob_at_the_top(self):
        real = float((np.asarray(model(ear=True))[..., 3] > 127).sum() / (np.asarray(model())[..., 3] > 127).sum() - 1)
        r, by_bbox = self.score(model(ear=True)), self.score(model(ear=True), align='bbox')
        blob = r['extra']['blobs'][0]
        NUMBERS['compare added ear'] = {'true area': round(real, 4), 'reported': blob, 'iou': r['iou'], 'outline': r['outline'], 'iou with --align bbox': by_bbox['iou']}
        self.assertEqual(len(r['extra']['blobs']), 1)
        self.assertGreater(r['outline']['max'], 8, 'the farthest outline point says a part is extra where the IoU hardly moves')
        self.assertTrue(blob['where'].startswith('top'), blob)
        self.assertAlmostEqual(blob['area'], real, delta=0.25 * real)
        self.assertLess(blob['y'], 0.05, 'above the reference')
        self.assertEqual(r['missing']['blobs'], [])
        self.assertGreater(r['iou'], 0.95)
        self.assertGreater(r['align']['bbox_scale'], 1.1, 'the ear made the bbox taller than the body it belongs to')
        self.assertLess(by_bbox['iou'], 0.8, 'the bbox alone shrinks the whole model to fit the ear in')
        self.assertLess(r['aspect']['ratio'], 0.9)
        missing = rm.compare(self.save(model(ear=True), 'eared.png'), self.save(model(), 'plain.png'))['missing']['blobs']
        self.assertTrue(missing and missing[0]['where'].startswith('top'))

    def test_a_recoloured_part_is_named(self):
        r = self.score(model(belly=(70, 60, 190)))
        rows = {name: min(r['palette']['colours'], key=lambda c: delta_e(c['ref'], rgb)) for name, rgb in (('belly', CREAM), ('body', ORANGE), ('head', BLUE), ('feet', GREEN))}
        NUMBERS['compare recoloured belly'] = rows['belly']
        self.assertGreater(r['iou'], 0.995)
        self.assertGreater(rows['belly']['delta_e'], 10)
        self.assertGreater(rows['belly']['there_delta_e'], 30)
        self.assertGreater(rows['belly']['tint_delta_e'], 30)
        self.assertEqual(rows['belly']['where'], 'centre')
        for name in ('body', 'head', 'feet'):
            self.assertLess(rows[name]['there_delta_e'], 2, name)

    def test_a_render_in_half_the_light_keeps_its_tint(self):
        a = np.asarray(model()).astype(np.float64)
        lin = np.where(a[..., :3] <= 10.31475, a[..., :3] / 3294.6, ((a[..., :3] / 255 + 0.055) / 1.055) ** 2.4) * 0.5
        a[..., :3] = np.rint(np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055) * 255)
        rows = self.score(Image.fromarray(a.astype(np.uint8)))['palette']['colours']
        NUMBERS['compare, render in half the light: there_delta_e, tint_delta_e'] = [[c['there_delta_e'], c['tint_delta_e']] for c in rows]
        self.assertGreater(min(c['there_delta_e'] for c in rows), 10)
        self.assertLess(max(c['tint_delta_e'] for c in rows), 1.0)

    def test_the_answer_is_short_and_the_overlay_small(self):
        r = self.score(model(ear=True))

        def longest(v):
            return max([len(v) if isinstance(v, list) else 0] + [longest(x) for x in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else [])])

        self.assertLessEqual(longest(r), 20)
        NUMBERS['compare: characters of the answer for four colours'] = len(json.dumps(r))
        self.assertLess(len(json.dumps(r)), 3600)
        with Image.open(r['overlay_png']) as im:  # three panels of 480 px at most, side by side
            self.assertLessEqual(im.width, 1480)
        grey = self.save(model().convert('LA'), 'clay.png')
        self.assertIsNone(rm.compare(self.ref, grey)['palette'], 'a grey render has no colours to compare')
        with self.assertRaises(ValueError):
            rm.compare(self.ref, self.save(model(size=(300, 380)), 'other.png'), align='none')
        hair = Image.new('RGB', (1000, 1000), (255, 255, 255))
        ImageDraw.Draw(hair).line((100, 100, 900, 900), fill=(0, 0, 0))
        with self.assertRaisesRegex(ValueError, 'too thin'):  # a 1 px line is gone at the reference's size
            rm.compare(self.ref, self.save(hair, 'hair.png'))

    def test_each_side_of_the_outline_says_where_it_is_off(self):
        r = self.score(model(legs=12), align='none')  # one frame for both: nothing is slid, and the legs reach 12 px further down
        edges = r['edges']
        NUMBERS['compare edges, legs 12 px longer: bottom'] = edges['bottom']
        self.assertEqual(r['outline']['step'], round(100 / 290, 2), 'a pixel of the comparison, in percent of the 290 px bbox height')
        self.assertEqual([len(v) for v in edges.values()], [20] * 4)
        for station in (3, 4, 13, 14):  # the legs stand at 0.14 to 0.30 and 0.62 to 0.78 of the bbox width
            self.assertAlmostEqual(edges['bottom'][station], 100 * 12 / 290, delta=0.5)
        for side in ('top', 'left', 'right'):
            self.assertLessEqual(max(abs(v) for v in edges[side] if v is not None), 0.5, side)
        self.assertLessEqual(abs(edges['bottom'][9]), 0.5, 'the belly between the legs')
        with Image.open(r['diff_png']) as im:  # the difference alone, 4 times enlarged, under the bbox's grid
            self.assertEqual(im.size, ((250 + 16) * 4 + 68, (290 + 12 + 16) * 4 + 68))
            self.assertEqual(im.getpixel((34 + (8 + 55) * 4, 34 + (8 + 295) * 4)), (0, 114, 178), 'a longer leg is extra: blue')
        short = self.score(model(legs=-20), align='none')['edges']['bottom']
        self.assertAlmostEqual(short[4], -100 * 20 / 290, delta=0.5)

    def test_a_long_subject_is_compared_and_shown_at_a_size_that_tells(self):
        def worm(lump=0):  # 7 times longer than tall, with a lump on its back
            im, d = big((1500, 340), (0, 0, 0, 0), 'RGBA')
            d.rounded_rectangle((50 * S, 100 * S, 1450 * S, 300 * S), radius=100 * S, fill=GREEN)
            d.ellipse((700 * S, (80 - lump) * S, 800 * S, 160 * S), fill=GREEN)
            return small(im)

        ref = self.save(on_white(worm()), 'worm.png')
        r = rm.compare(ref, self.save(worm(6), 'worm_render.png'), self.dir, align='none')
        NUMBERS['compare, a 7:1 subject: outline step, overlay size'] = [r['outline']['step']]
        self.assertLess(r['outline']['step'], 0.8, 'by its long side at 512 px a pixel was 1.3 percent of the height')
        self.assertAlmostEqual(r['outline']['max'], 100 * 6 / 220, delta=2 * r['outline']['step'])
        with Image.open(r['overlay_png']) as im:  # the three panels one above the other
            NUMBERS['compare, a 7:1 subject: outline step, overlay size'].append(list(im.size))
            self.assertGreater(im.height, 3 * 130)
            self.assertLessEqual(im.width, 1420)

    def test_every_row_is_judged_and_a_recoloured_part_fails_at_its_place(self):
        same = self.score(model())['palette']
        self.assertEqual((same['result'], same['failed'], same['shade'], same['shading'], same['rows']), ('pass', [], [], 'flat', 'measured'))
        self.assertEqual([(c['verdict'], c['why'], c['own'], c['shadow']) for c in same['colours']], [('pass', 'colour', 1.0, 0.0)] * 4)
        self.assertEqual((same['own'], same['shadow'], same['unexplained']), (1.0, 0.0, 0.0))
        r = self.score(model(belly=(70, 60, 190)))['palette']
        belly = min(r['colours'], key=lambda c: delta_e(c['ref'], CREAM))
        NUMBERS['compare recoloured belly: its row'] = belly
        self.assertEqual((r['result'], r['failed'], belly['verdict'], belly['why'], belly['own']), ('fail', [belly['id']], 'fail', 'absent', 0.0))
        for got, want in zip(belly['at']['box'], ((120 - 60) / 250, (180 - 60) / 290, (230 - 60) / 250, (270 - 60) / 290)):
            self.assertAlmostEqual(got, want, delta=0.02)  # the belly, in fractions of the bbox
        self.assertLess(delta_e(belly['at']['shows'], (70, 60, 190)), 2)
        self.assertAlmostEqual(belly['at']['area'], belly['share'], delta=0.01)
        self.assertEqual([c['verdict'] for c in r['colours'] if c is not belly], ['pass'] * 3)
        with Image.open(r['rows_png']) as im:  # the failing pixels in their row's mark
            marks = np.asarray(im.convert('RGB')).reshape(-1, 3)
            self.assertGreater((marks == rm.MARKS[belly['id']]).all(1).sum(), 3000)
        self.assertNotIn('rows_png', rm.compare(self.ref, self.dir / 'render.png')['palette'], 'nothing is written without --out')

    def test_a_marking_too_small_is_told_from_one_that_is_not_there(self):
        im = model()
        d = ImageDraw.Draw(im)
        d.ellipse((120, 180, 230, 270), fill=ORANGE)
        d.ellipse((140, 197, 210, 253), fill=CREAM)  # the belly at 0.4 of its area
        r = self.score(im)['palette']
        belly = min(r['colours'], key=lambda c: delta_e(c['ref'], CREAM))
        NUMBERS['compare, belly at 0.4 of its area: its row'] = belly
        self.assertEqual((r['result'], belly['verdict'], belly['why']), ('fail', 'fail', 'place'))
        self.assertGreater(belly['own'], 0.4)
        self.assertLess(delta_e(belly['at']['shows'], ORANGE), 2)

    def test_a_wrong_patch_fails_a_large_row_that_is_otherwise_right(self):
        im = model()
        ImageDraw.Draw(im).rectangle((70, 190, 119, 239), fill=BLUE)  # 50 px square on the body: 4% of the picture, a twelfth of its row
        r = self.score(im)['palette']
        body = min(r['colours'], key=lambda c: delta_e(c['ref'], ORANGE))
        NUMBERS['compare, a blue patch of 4% of the picture on the body: its row'] = body
        self.assertEqual((r['result'], r['failed'], body['verdict'], body['why']), ('fail', [body['id']], 'fail', 'patch'))
        self.assertGreater(body['own'], 0.9)
        self.assertGreater(body['at']['area'], 0.015)
        self.assertLess(delta_e(body['at']['shows'], BLUE), 2)
        for got, want in zip(body['at']['box'], ((70 - 60) / 250, (190 - 60) / 290, (120 - 60) / 250, (240 - 60) / 290)):
            self.assertAlmostEqual(got, want, delta=0.03)  # less the 2% a marking may sit off
        im = model()
        ImageDraw.Draw(im).rectangle((80, 200, 103, 223), fill=BLUE)  # 24 px: a speck inside what a marking may sit off
        self.assertEqual(self.score(im)['palette']['result'], 'pass')

    def test_the_rows_of_the_palette_are_the_rows_scored(self):
        lit = self.save(on_white(half_lit(model())), 'lit.png')
        made = rm.palette(lit, self.dir)
        render = self.save(model(), 'flat.png')
        measured, given = rm.compare(lit, render)['palette'], rm.compare(lit, render, rows=made['palette_json'])['palette']
        want = [(c['id'], c['hex'], c['share']) for c in made['colours'] + made['accents']]
        self.assertEqual([(c['id'], c['ref'], c['share']) for c in measured['colours']], want, 'compare measures the rows palette lists')
        self.assertEqual((measured['rows'], given['rows']), ('measured', 'given'))
        self.assertEqual(json.dumps({**measured, 'rows': 0}), json.dumps({**given, 'rows': 0}), 'and scores the same from the file')
        self.assertEqual(json.dumps(rm.compare(lit, render, rows=made)['palette']), json.dumps(given), 'or from the result itself')
        other = rm.compare(lit, self.save(model(belly=(70, 60, 190)), 'other.png'), rows=made)['palette']
        self.assertEqual([(c['id'], c['ref'], c['share']) for c in other['colours']], want, 'whatever the model shows')
        for rows, said in ((rm.palette(lit, box=(0, 0, 1, 0.5)), 'part of the picture'), ({'colours': []}, 'palette result is needed'),
                           (self.dir / 'absent.json', 'cannot read'), (lit, 'cannot read')):
            with self.assertRaisesRegex(ValueError, said):
                rm.compare(lit, render, rows=rows)
        with Image.open(lit) as im:
            smaller = self.save(im.resize((190, 190)), 'smaller.png')
        with self.assertRaisesRegex(ValueError, 'measured on a picture of 380x380, and this reference is 190x190'):
            rm.compare(smaller, render, rows=made)

    def test_a_lit_reference_passes_its_shades_as_shadow_and_still_fails_a_wrong_paint(self):
        lit = self.save(on_white(half_lit(model())), 'lit.png')
        rows = rm.palette(lit, self.dir, k=8)
        by = {name: min(rows['colours'], key=lambda c: delta_e(c['hex'], rgb))['id'] for name, rgb in
              (('body', ORANGE), ('body shade', dimmed(np.array(ORANGE, float), 0.5)), ('belly', CREAM), ('belly shade', dimmed(np.array(CREAM, float), 0.5)),
               ('head', BLUE), ('head shade', dimmed(np.array(BLUE, float), 0.5)), ('feet', GREEN))}
        self.assertEqual(len(set(by.values())), 7)

        def verdicts(render, **options):
            p = rm.compare(lit, self.save(render, 'flat.png'), self.dir, rows=rows['palette_json'], **options)['palette']
            return p, {name: next(c for c in p['colours'] if c['id'] == i) for name, i in by.items()}

        p, row = verdicts(model())  # painted flat, in the lit colours
        NUMBERS['compare, flat paints against the same paints half in shadow'] = {k: p[k] for k in ('result', 'shade', 'own', 'shadow', 'unexplained', 'shading')}
        self.assertEqual((p['result'], p['failed'], sorted(p['shade']), p['shading']), ('pass', [], sorted(by[k] for k in by if 'shade' in k), 'cel'))
        self.assertAlmostEqual(p['shadow'], sum(row[k]['share'] for k in by if 'shade' in k), delta=0.03)
        for name, lit_name in (('body shade', ORANGE), ('belly shade', CREAM), ('head shade', BLUE)):
            self.assertEqual((row[name]['verdict'], row[name]['why']), ('shade', 'shadow'), name)
            self.assertLess(delta_e(row[name]['of'], lit_name), 2, 'the colour it is the shadow of')
        p, row = verdicts(model(belly=(250, 170, 190)))  # a pink belly: the cream is gone, lit and in shadow
        self.assertEqual((p['result'], sorted(p['failed'])), ('fail', sorted((by['belly'], by['belly shade']))))
        p, row = verdicts(half_lit(model(), 0.2))  # the shadows painted on, and far too dark: no shadow of that paint
        self.assertEqual({row[k]['verdict'] for k in by if 'shade' in k}, {'fail'})
        self.assertEqual(row['body shade']['why'], 'lighter', 'the picture is lighter there than the paint')
        p, row = verdicts(model(), paint=[by['body shade']])  # the caller says the dark tone is a marking
        self.assertEqual((p['result'], p['failed'], row['body shade']['why']), ('fail', [by['body shade']], 'absent'))
        p, row = verdicts(model(belly=(250, 170, 190)), light=[by['belly'], by['belly shade']])  # or that a row is light: left out
        self.assertEqual((p['result'], row['belly']['verdict'], row['belly']['why']), ('pass', 'light', 'excluded'))
        self.assertNotIn(by['belly shade'], p['failed'] + p['shade'])
        for options in ({'light': [9]}, {'paint': [-1]}):
            with self.assertRaisesRegex(ValueError, 'none of'):
                verdicts(model(), **options)

    def test_on_flat_art_a_darker_marking_is_no_shadow(self):
        ringed = self.save(on_white(model(ring=SHADE)), 'ringed.png')  # a darker band round the belly

        def ring(p):
            return min(p['colours'], key=lambda c: delta_e(c['ref'], SHADE))

        there = rm.compare(ringed, self.save(model(ring=SHADE), 'with.png'))['palette']
        gone = rm.compare(ringed, self.save(model(), 'without.png'))['palette']
        NUMBERS['compare, flat art, a darker band the model lacks: its row'] = ring(gone)
        self.assertEqual((there['result'], there['shading'], ring(there)['verdict']), ('pass', 'flat', 'pass'))
        self.assertEqual((gone['result'], ring(gone)['verdict'], ring(gone)['why'], ring(gone)['shadow']), ('fail', 'fail', 'absent', 0.0))
        self.assertLess(delta_e(ring(gone)['at']['shows'], ORANGE), 2)

    def test_a_drawn_outline_is_line_work_and_no_colour_to_match(self):
        outlined = self.save(painted(band=False), 'outlined.png')
        p = rm.compare(outlined, self.save(painted(band=False, outline=0), 'plain.png'))['palette']
        ink = min(p['colours'], key=lambda c: delta_e(c['ref'], INK))
        self.assertEqual((p['result'], p['failed'], ink['verdict'], ink['why'], ink['own']), ('pass', [], 'unseen', 'outline', None))
        rows = rm.palette(outlined)
        self.assertTrue(next(c for c in rows['colours'] if c['id'] == ink['id'])['outline'])
        rows['accents'] = []  # the file may be cut by hand: an accent taken out is not scored
        self.assertEqual(len(rm.compare(outlined, self.dir / 'plain.png', rows=rows)['palette']['colours']), len(rows['colours']))

    def test_black_painted_black_passes(self):
        im, d = big((200, 200), (0, 0, 0, 0), 'RGBA')
        d.ellipse((30 * S, 30 * S, 170 * S, 170 * S), fill=ORANGE)
        d.ellipse((70 * S, 70 * S, 130 * S, 130 * S), fill=(0, 0, 0))
        ref = self.save(on_white(small(im)), 'mouth.png')
        a = np.asarray(small(im)).copy()
        a[(a[..., :3] < 40).all(2) & (a[..., 3] > 200)] = (1, 1, 2, 255)  # a render one 8-bit step off black, as a renderer gives it
        black = min(rm.compare(ref, self.save(Image.fromarray(a), 'mouth_render.png'))['palette']['colours'], key=lambda c: delta_e(c['ref'], (0, 0, 0)))
        NUMBERS['compare, #000000 shown as #010102: there_delta_e'] = black['there_delta_e']
        self.assertEqual(black['verdict'], 'pass')
        self.assertLess(black['there_delta_e'], 1.0)

    def test_thin_parts_built_too_thin_are_told_of_where_the_gate_hardly_moves(self):
        good, slim = self.score(model()), self.score(model(slim=7))  # legs 40 px wide, and built 26 wide
        NUMBERS['compare, legs at 0.65 of their width'] = {'iou': slim['iou'], 'outline': slim['outline'], 'blobs': [b['area'] for b in slim['missing']['blobs']],
                                                         'thin': slim['thin']}
        self.assertEqual((good['thin']['parts'], good['thin']['note'], good['thin']['width']), ([], None, 1.0))
        self.assertAlmostEqual(good['thin']['under'], 100 * 0.7 * 95 / 290, delta=1.5)  # 0.7 of the radius of the body, 95 px
        self.assertGreater(slim['iou'], 0.96)
        self.assertLess(slim['outline']['max'], 4)
        self.assertLess(max([b['area'] for b in slim['missing']['blobs']], default=0), 0.015, 'inside the shape gate')
        self.assertEqual(len(slim['thin']['parts']), 2)
        for part in slim['thin']['parts']:
            self.assertEqual(part['what'], 'thinner')
            self.assertAlmostEqual(part['ratio'], 26 / 40, delta=0.06)
            self.assertAlmostEqual(part['ref'], 100 * 40 / 290, delta=1.5)
            self.assertGreater(part['y'], 0.85)
        self.assertRegex(slim['thin']['note'], r'^a thin part is built too thin: at \(0\.\d+, 0\.9\d*\) of the bbox')
        thick = self.score(model(slim=-12))['thin']
        self.assertEqual((thick['parts'][0]['what'], 'too thick' in thick['note']), ('thicker', True))
        near = self.score(model(slim=2))['thin']  # 36 px for 40: a tenth off is no fault
        self.assertEqual((near['parts'], near['note']), ([], None))


class Angle(Case):
    table = None  # the turntable: 120 views, drawn once for the class

    def setUp(self):
        super().setUp()
        self.spheres = lumpy()
        if Angle.table is None:
            tmp = tempfile.TemporaryDirectory()
            self.addClassCleanup(tmp.cleanup)
            Angle.table, index = Path(tmp.name), []
            for elevation in (0, 10, 20, 30, 40):
                for azimuth in range(0, 360, 15):
                    name = f'az{azimuth:03d}_el{elevation:02d}.png'
                    view(self.spheres, azimuth, elevation).save(Angle.table / name)
                    index.append({'file': name, 'azimuth': azimuth, 'elevation': elevation})
            (Angle.table / 'index.json').write_text(json.dumps(index))

    def test_views_off_the_grid_and_mirrored_land_within_one_step(self):
        rng, exact, hits, sure = np.random.default_rng(11), 0, 0, []
        for i in range(30):
            azimuth, elevation, mirrored = float(rng.uniform(0, 360)), float(rng.uniform(0, 38)), bool(i % 2)
            im = view(self.spheres, azimuth, elevation, int(rng.integers(220, 420)), bool(i % 3), float(rng.uniform(0.05, 0.25)))
            r = rm.fit(self.save(im.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if mirrored else im, 'ref.png'), self.table)
            best = r['best']

            def close(a, e, m):
                return abs((best['azimuth'] - a + 180) % 360 - 180) <= 15 and abs(best['elevation'] - e) <= 10 and best['mirrored'] == m

            exact += close(azimuth, elevation, mirrored)
            hit = close(azimuth, elevation, mirrored) or close(azimuth + 180, -elevation, not mirrored)  # the far side shows the same outline, mirrored
            hits += hit
            sure.append((r['confidence'], hit))
        NUMBERS['fit: 30 references on 120 views'] = {'within one step': hits, 'of those the near side': exact,
                                                      'by confidence': {c: [sum(h for k, h in sure if k == c), sum(1 for k, _ in sure if k == c)] for c in ('high', 'medium', 'low')}}
        self.assertGreaterEqual(hits, 27)

    def test_the_answer_says_how_far_to_trust_it(self):
        r = rm.fit(self.save(view(self.spheres, 52, 17, 300), 'ref.png'), self.table, top=3)
        self.assertEqual((r['best']['mirrored'], r['views'], len(r['top'])), (False, 120, 3))
        self.assertIn(r['best']['azimuth'], (45, 60))
        self.assertIn(r['best']['elevation'], (10, 20))
        self.assertEqual(r['top'][0], r['best'])
        self.assertTrue(r['neighbours'])
        self.assertIn(r['confidence'], ('high', 'medium'))
        # level with the model, the view from straight behind is the same outline mirrored: the unmirrored answer leads, with a note
        front = rm.fit(self.save(view(self.spheres, 30, 0, 300), 'front.png'), self.table)
        self.assertEqual((front['best']['azimuth'], front['best']['elevation'], front['best']['mirrored']), (30, 0, False))
        self.assertTrue(any('front from back' in note for note in front['notes']), front['notes'])
        side = rm.fit(self.save(view(self.spheres, 90, 0, 300), 'side.png'), self.table)  # behind a side view is the other side: nothing to warn of
        self.assertEqual((side['best']['azimuth'], side['best']['mirrored'], side['notes']), (90, False, []))
        flipped = rm.fit(self.save(view(self.spheres, 52, 30, 300).transpose(Image.Transpose.FLIP_LEFT_RIGHT), 'flipped.png'), self.table)
        self.assertTrue(flipped['best']['mirrored'] and any('mirrored' in note for note in flipped['notes']), flipped)
        coarse = rm.fit(self.dir / 'ref.png', self.table, size=64)  # a first table is scored small
        self.assertEqual((coarse['best']['azimuth'], coarse['best']['elevation']), (r['best']['azimuth'], r['best']['elevation']))
        with self.assertRaisesRegex(ValueError, '16 to 1024'):
            rm.fit(self.dir / 'ref.png', self.table, size=8)
        for index in ('[{"file": "az000_el00.png"}]', '[{"file": "az000_el00.png", "azimuth": "0", "elevation": 0}]', '7'):
            (self.dir / 'index.json').write_text(index)
            with self.assertRaises(ValueError, msg=index):
                rm.fit(self.dir / 'ref.png', self.dir)

    def test_a_neighbour_is_no_rival_and_each_view_says_how_the_reference_lies_on_it(self):
        r = rm.fit(self.save(view(self.spheres, 45, 20, 300, margin=0.2), 'ref.png'), self.table, top=120)
        best, second = r['best'], r['top'][1]
        self.assertEqual((best['azimuth'], best['elevation'], best['mirrored']), (45, 20, False))
        self.assertEqual(r['apart'], 22.5, 'a step and a half of a table 15 degrees apart')
        for got, want in zip(best['align'], (1, 0, 1, 0)):  # the same view at another size and margin: its bbox lies on the view's own
            self.assertAlmostEqual(got, want, delta=0.03)

        def off(v):  # degrees between that view's camera and the best one's
            a, e, b, f = (math.radians(x) for x in (best['azimuth'], best['elevation'], v['azimuth'], v['elevation']))
            return math.degrees(math.acos(min(1.0, math.sin(e) * math.sin(f) + math.cos(e) * math.cos(f) * math.cos(a - b))))

        beside = max(v['iou'] for v in r['top'][1:] if off(v) <= r['apart'] and not v['mirrored'])  # the next views of the table
        NUMBERS['fit: the lead over the view beside the best one, and the margin, to the best view over 22.5 degrees away'] = [round(best['iou'] - beside, 3), r['margin']]
        self.assertTrue(second['mirrored'] and r['neighbours'], 'the runner-up is the view across the model, mirrored: the same view to an outline')
        self.assertGreater(r['margin'], best['iou'] - beside + 0.02, 'a neighbour is not what the margin is measured to')
        self.assertTrue(any(off(v) > r['apart'] and abs(best['iou'] - v['iou'] - r['margin']) < 0.0015 for v in r['top']))
        self.assertEqual(r['confidence'], 'high')

    def test_a_fine_table_round_one_view_holds_no_rival(self):
        index = []
        for elevation in (18, 19, 20, 21, 22):
            for azimuth in (43, 44, 45, 46, 47):
                index.append({'file': f'fine_{azimuth}_{elevation}.png', 'azimuth': azimuth, 'elevation': elevation})
                view(self.spheres, azimuth, elevation, 256).save(self.dir / index[-1]['file'])
        (self.dir / 'index.json').write_text(json.dumps(index))
        r = rm.fit(self.save(view(self.spheres, 45, 20, 300), 'ref.png'), self.dir, size=256)
        self.assertEqual((r['apart'], r['margin'], r['confidence'], r['neighbours'], r['views']), (10.0, None, None, True, 25))
        self.assertLessEqual(max(abs(r['best']['azimuth'] - 45), abs(r['best']['elevation'] - 20)), 1)

    def test_a_long_body_is_scored_tall_enough_to_tell_its_views(self):
        # 7 times longer than tall, with a leg that sticks out toward a camera at its side: it shows more the higher the camera
        worm = np.array([(0, -3 + 6 * t, 0.5, 0.45) for t in np.linspace(0, 1, 25)] + [(1.2, 1.5, 0.45, 0.15), (0, -2.6, 1.0, 0.2)])
        index = []
        for elevation in (0, 10, 20, 30, 40):
            index.append({'file': f'worm_{elevation}.png', 'azimuth': 90, 'elevation': elevation})
            view(worm, 90, elevation, 320).save(self.dir / index[-1]['file'])
        (self.dir / 'index.json').write_text(json.dumps(index))
        for elevation in (20, 40):  # at 64 px on the long side the body would be 9 px tall: it is scored 32 px tall
            r = rm.fit(self.save(view(worm, 90, elevation, 400, margin=0.2), 'ref.png'), self.dir, size=64)
            self.assertEqual((r['best']['elevation'], r['best']['mirrored']), (elevation, False))
        self.assertEqual(r['top'][1]['elevation'], 30, 'and the view beside it comes second: scored 9 px tall, the one 20 degrees off did')


class Camera(Case):
    def sight(self, *args, **options):
        im, points = sighted(*args, **options)
        return self.save(im, 'seen.png'), points

    def test_twins_seen_through_a_known_camera_give_it_back(self):
        for azimuth, elevation, lens in ((40, 20, 3.0), (310, 35, 1.8), (150, 15, 3.0)):
            ref, points = self.sight(azimuth, elevation, lens)
            r = rm.view(ref, points, height=2.0, top='ear', front='nose', origin='nose')
            NUMBERS[f'view of 10 pairs from azimuth {azimuth}, elevation {elevation}, lens {lens}'] = {**r['view'], 'rms': r['rms'], 'trust': r['trust']}
            self.assertAlmostEqual((r['view']['azimuth'] - azimuth + 180) % 360 - 180, 0, delta=1.5)
            self.assertAlmostEqual(r['view']['elevation'], elevation, delta=1.5)
            self.assertAlmostEqual(r['view']['lens'], lens, delta=0.08 * lens)
            self.assertEqual((r['dropped'], r['confidence'], r['side']['eye']), ([], 'high', 'left'))
            self.assertLess(r['rms'], 0.3, 'percent of the bbox height')
            for name, (x, y, z) in list(PAIRS.items()) + list(MIDDLE.items()):  # where each lies, in studs from the floor and the nose
                for got, want in zip(r['points'][name], (x, y - MIDDLE['nose'][1], z)):
                    self.assertAlmostEqual(got, want, delta=0.05, msg=name)
            eye = np.array(r['camera']['eye'])  # the camera stands where it was put: `lens` lengths of the points' box from its middle
            self.assertAlmostEqual(float(eye @ (math.sin(math.radians(azimuth)) * math.cos(math.radians(elevation)),
                                                -math.cos(math.radians(azimuth)) * math.cos(math.radians(elevation)), math.sin(math.radians(elevation)))), 1.0, delta=0.002)

    def test_seen_from_behind_the_front_must_be_named(self):
        ref, points = self.sight(150, 15, 3.0)
        guessed, named = rm.view(ref, points), rm.view(ref, points, front='nose')
        self.assertAlmostEqual(named['view']['azimuth'], 150, delta=1.5)
        self.assertAlmostEqual(guessed['view']['azimuth'], 330, delta=1.5, msg='with no front named it is taken to face the camera')
        self.assertTrue(any('front=' in note for note in guessed['notes']))
        self.assertFalse(any('front=' in note for note in named['notes']))
        self.assertTrue(any(note.startswith('no height given') for note in guessed['notes']))
        self.assertEqual(guessed['side']['eye'], 'right')

    def test_a_drawing_has_no_perspective_told_or_found(self):
        ref, points = self.sight(40, 20)
        for options in ({'flat': True}, {}):
            r = rm.view(ref, points, height=2.0, top='ear', front='nose', **options)
            self.assertEqual((r['view']['lens'], r['view']['at'], r['trust']['lens']), (None, None, None))
            self.assertAlmostEqual(r['view']['azimuth'], 40, delta=1.0)
            self.assertAlmostEqual(r['view']['elevation'], 20, delta=1.0)
            self.assertEqual(any('no perspective' in note for note in r['notes']), not options)

    def test_a_misplaced_pair_is_left_out_and_named_and_too_few_are_refused(self):
        ref, points = self.sight(40, 20, 3.0, moved=('eye', (0.4, 0.3)))
        r = rm.view(ref, points, height=2.0, top='ear', front='nose')
        self.assertEqual(r['dropped'], ['eye'])
        self.assertNotIn('eye', r['points'])
        self.assertTrue(any(note.startswith('eye: its two points do not sit as twins') for note in r['notes']), r['notes'])
        self.assertAlmostEqual(r['view']['azimuth'], 40, delta=1.5)
        self.assertAlmostEqual(r['view']['elevation'], 20, delta=1.5)
        with self.assertRaisesRegex(ValueError, '5 are needed and 3 given'):
            rm.view(ref, {name: points[name] for name in ('eye', 'ear', 'hip')})
        with self.assertRaisesRegex(ValueError, '5 are needed and 4 given'):
            rm.view(ref, {name: points[name] for name in ('paw_f', 'paw_b')}, flat=True)
        with self.assertRaisesRegex(ValueError, "top='horn' is not one of the marked points"):
            rm.view(ref, points, top='horn')
        with self.assertRaisesRegex(ValueError, 'view: a point is'):
            rm.view(ref, {**points, 'odd': [[0.1, 0.2, 0.3], 'mid']})


class Cli(Case):
    def test_each_subcommand_prints_one_json_object(self):
        ref, render = self.save(painted(), 'ref.png'), self.save(model(), 'render.png')
        view(lumpy(), 0, 0).save(self.dir / 'front.png')
        (self.dir / 'index.json').write_text('[{"file": "front.png", "azimuth": 0, "elevation": 0}]')
        seen, points = sighted(40, 20, 3.0)
        seen.save(self.dir / 'seen.png')
        (self.dir / 'points.json').write_text(json.dumps(points))
        for argv, keys in ((['mask', str(ref), '--out', str(self.dir / 'm.png')],
                            {'mask', 'bbox', 'area_px', 'coverage', 'bg', 'method', 'warnings', 'shadow_suspected', 'kept', 'cut_png'}),
                           (['measure', str(ref), '--out', str(self.dir), '--mask', str(self.dir / 'm.png')],
                            {'aspect', 'symmetry', 'mirror', 'width_profile', 'outline', 'thin', 'points', 'outline_png', 'grid_png', 'cut_png'}),
                           (['palette', str(ref), '--out', str(self.dir), '-k', '4', '--near', '3'], {'colours', 'accents', 'style', 'palette_png', 'palette_json'}),
                           (['palette', str(ref), '--out', str(self.dir / 'head'), '--box', '0.55,0,1,0.35'], {'colours', 'box'}),
                           (['compare', str(ref), str(render), '--out', str(self.dir), '--align', 'bbox', '--rows', str(self.dir / 'palette.json'),
                             '--light', '1', '--paint', '0,2'], {'iou', 'missing', 'extra', 'outline', 'thin', 'edges', 'palette', 'frame', 'overlay_png', 'diff_png'}),
                           (['fit', str(ref), str(self.dir), '--top', '1', '--size', '96'], {'best', 'top', 'margin', 'apart', 'confidence', 'notes'}),
                           (['view', str(self.dir / 'seen.png'), '--points', json.dumps(points), '--height', '2', '--top', 'ear', '--front', 'nose',
                             '--origin', 'nose', '--near', '40,20'], {'view', 'points', 'dropped', 'trust', 'confidence', 'camera', 'shape'}),
                           (['view', str(self.dir / 'seen.png'), '--points', str(self.dir / 'points.json'), '--flat'], {'view', 'points'})):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(rm.main(argv), 0, argv)
            self.assertEqual(out.getvalue().count('\n'), 1)
            result = json.loads(out.getvalue())
            self.assertLessEqual(keys, set(result), argv[0])
            if argv[0] == 'palette' and '-k' in argv:
                self.assertLessEqual(len(result['colours']), 4)
            if argv[0] == 'compare':
                self.assertEqual((result['palette']['rows'], result['palette']['colours'][1]['verdict']), ('given', 'light'))
        for name in ('m.png', 'm_cut.png', 'outline.png', 'grid.png', 'cut.png', 'palette.png', 'palette.json', 'head/palette.json', 'overlay.png', 'diff.png',
                     'rows.png'):
            self.assertTrue((self.dir / name).is_file(), name)

    def test_the_help_lists_every_flag_and_a_bad_one_is_one_line(self):
        ap = rm.parser()
        commands = next(a for a in ap._actions if isinstance(a, argparse._SubParsersAction)).choices
        self.assertEqual(sorted(commands), ['compare', 'fit', 'mask', 'measure', 'palette', 'view'])
        for name, p in commands.items():
            for flag in (s for a in p._actions for s in a.option_strings if s.startswith('--') and s != '--help'):
                self.assertIn(flag, p.format_help(), name)
                self.assertIn(flag, rm.__doc__, f'{name} {flag}: the module docstring is the manual that --help prints')
        self.assertIn(rm.__doc__.splitlines()[0], ap.format_help())
        ref, render = self.save(painted(), 'ref.png'), self.save(model(), 'render.png')
        for argv in (['compare', str(ref), str(render), '--out', str(self.dir), '--light', 'two'], ['compare', str(ref), str(render), '--out', str(self.dir), '--paint', '9'],
                     ['compare', str(ref), str(render), '--out', str(self.dir), '--rows', str(self.dir / 'absent.json')],
                     ['palette', str(ref), '--out', str(self.dir), '--box', '0.1,0.2'], ['palette', str(ref), '--out', str(self.dir), '--near', '40'],
                     ['view', str(ref), '--points', '{"eye": [[0.1, 0.2], [0.3, 0.2]]}']):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                self.assertEqual(rm.main(argv), 1, argv)
            self.assertEqual((out.getvalue(), err.getvalue().count('\n')), ('', 1), err.getvalue())
            self.assertTrue(err.getvalue().startswith('ref_match: '), err.getvalue())


if __name__ == '__main__':
    unittest.main()
