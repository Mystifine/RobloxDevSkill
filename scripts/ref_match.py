"""A creature's reference image as numbers, and a render scored against it (the image side of creature_kit.py). Python 3 with numpy and Pillow.

    python ref_match.py mask REF --out MASK.png                    the cut; writes MASK.png and MASK_cut.png beside it
    python ref_match.py measure REF --out DIR [--mask MASK.png]    proportions, lean, outline; writes DIR/outline.png, grid.png, cut.png
    python ref_match.py palette REF --out DIR [--mask MASK.png] [-k 6] [--near 4] [--box X0,Y0,X1,Y1]
                                                                   colours, shading, outline style; writes DIR/palette.png, palette.json
    python ref_match.py compare REF RENDER --out DIR [--ref-mask MASK.png] [--align fit|bbox|none] [--rows DIR/palette.json]
                                [--light IDS] [--paint IDS]        shape and colours; writes DIR/overlay.png, diff.png, rows.png
    python ref_match.py fit REF TURNTABLE_DIR [--mask MASK.png] [--top 5] [--size 128]      the camera the reference was drawn from
    python ref_match.py view REF --points JSON [--height STUDS] [--top NAME] [--front NAME] [--origin NAME] [--flat]
                                [--near AZIMUTH,ELEVATION] [--mask MASK.png]                the camera from marked points, with no model
    each also takes the cut's own flags: [--bg auto|alpha|#RRGGBB] [--tol N] [--holes auto|keep|fill] [--shadow auto|keep]

Each prints one JSON object (paths and numbers, never image data) and exits 0; on failure one line on stderr and exit 1.
measure, palette, compare, fit and view cut the subject out themselves unless given --mask (compare: --ref-mask).
Any PNG, JPEG or WebP (alpha, palette, grey, 16-bit, EXIF-rotated); work runs at 1024 px on the long side at most and every
result is a fraction, so a reference and a render of different sizes compare directly. The same input gives the same output:
nothing here is random (the one clustering is seeded from a fixed number).
From Python: `import ref_match as rm; rm.mask(path, out)`, `rm.measure`, `rm.palette`, `rm.compare`, `rm.fit`, `rm.view` return
the same dicts.
Colours are compared in OKLab, as distance x 100 (delta E: 2 is just visible, 5 the limit for one paint, over 10 another
colour). Below sRGB 25 of 255 (linear light 0.008856, CIELAB's own knee) the cube root is continued along its tangent: plain
OKLab reads #000000 against #010101 as 6.7, here 0.2, and black against a grey 17 levels up as 17.8, here 4.4. Two colours of
sRGB 25 and up keep their plain distance exactly; black lies at lightness 0.138.

mask: white subject on black, the input's size. With real transparency the alpha is the cut (at half). Otherwise the page is read
  from the border: its dominant colour (method border), a smooth gradient fitted to it when that explains more (border-gradient),
  or two tones and their blends (border-two-tone: a transparency grid saved into the picture). Everything within --tol (largest
  channel difference, 0-255; default 18, 26 for JPEG and WebP and for a PNG with their ripples, more on a noisy page) that
  connects to the border is page. When that cut has a faint edge (below), the page is followed inward from the border instead,
  for as long as it changes smoothly (border-smooth: the backdrop of a model viewer, brighter in the middle), and that cut is
  kept when its edge is crisp; --bg or --tol turns this off.
  The fill does not squeeze through gaps of a few pixels in an outline, and edge pixels less than half covered go to the page.
  Page-coloured areas the fill cannot reach stay subject (white eyes, a white body inside its outline) unless a band of subject
  thicker than a line (2.5% of the bbox diagonal) but thinner than the area itself rings them: that is a see-through hole (a
  curled tail). --holes keep or fill overrides; holes and filled say how many went each way. A page-tinted darker patch that
  fades into the page, or lies wide and low under the subject, is a shadow: left out, and reported as shadow_suspected
  (--shadow keep leaves it in: a grey part of the subject on a grey or gridded page can look like one); a shadow under half a
  percent of what stood out earns no warning.
  A part of the subject in the page's own colour that touches the page would go with the page (the lit side of a white collar
  on a white page). On a clean page (what differs from it by over 3 levels, or 3 times its noise + 2, is no page) such an area,
  when 0.2% of the subject or more of it lies clear of the ripples a lossy file leaves within 8 px of an edge, is kept when
  the subject bounds it on its other sides (at most a quarter of its rim lies open to the page) and it does not lie in the
  lowest 35% of the bbox, where shadows lie: kept counts them, and a warning gives its share and place. Lying low, or cut
  with --tol given, it is cut away and the warning tells of it by place ('a page-coloured area the subject bounds on its
  other sides is cut away as page'); an area that lies open to the page ('a faint area beside the subject is cut away as
  page': a shadow's edge, a glow) is told of the same way. Each warning names the --tol that changes it.
  faint_edge is the share of the outline with no clear step within 2 px of it; over 0.1 warns, because the cut there rests on the
  tolerance alone (a shadow under a grey subject, which colour cannot separate and which stays in; a glow; a part near the page's
  colour). A mask given with --mask is scored the same way against the page read from the picture (faint_edge null on a cut-out
  with transparency). Read warnings before trusting any number: every other subcommand repeats them under cut. What is drawn
  is subject: a ground the creature stands on, a hatched shadow, a breath of fire.
  cut.png (measure) and MASK_cut.png (mask) show the cut over the picture: kept tinted green, removed tinted red, the areas
  told of by place orange. A part of the creature in red was cut away with the page; page in green was taken for the creature.
  To repair a cut, in this order: 1. lower --tol (the warning names a value; 8, then 3) when a part near the page's colour is
  red; 2. give --bg '#RRGGBB', the page's exact colour, with --tol 2 when it still is (this also stops the page being fitted as
  a gradient or followed inward); 3. --holes keep when page between limbs is green, --holes fill when a page-coloured marking
  is red; 4. --shadow keep when a grey part was taken for a shadow; 5. when one holds, save it with mask and pass it as --mask
  (compare: --ref-mask) to every later command; 6. when none does, paint the mask by hand (white on black, the picture's size).
measure: aspect (bbox w/h), fill (area / bbox), centroid (fractions of the bbox, y down), symmetry (IoU with its mirror about the
  bbox centre: near 1 is a front or back view), mirror (below), width_profile (filled width / bbox width in 20 bands, top to
  bottom), height_profile (20 bands, left to right), row_runs (filled stretches per row in the same 20 bands: 2 at the top is
  two ears, 2 at the bottom two legs; a count made by code), parts and holes, thin (area lost to an erosion of 2% of the bbox
  height) and thin_parts (area that does not come back when that erosion is undone: whiskers, claws, thin tails). The outline
  of the largest part is traced, placed within each pixel by how much of it the subject covers, resampled evenly and smoothed;
  its turning is measured across an arc of 3% of the bbox diagonal either side (6 px at least, so a subject under about 200 px
  reads rougher).
  mirror: the picture's own left-right lean, which a model built symmetric cannot follow. axis (the upright line the outline
  mirrors best about, as a fraction of the bbox width: 0.5 is the middle) and iou (the IoU with its mirror image there); upper
  and lower (the same line for the upper and the lower half of the bbox); shift (lower - upper, in percent of the bbox width:
  -1.3 says the lower half stands 1.3% of the width left of the upper half's middle, so against a symmetric model about that
  much shows as a band of missing on one side of each lower part and of extra on the other, which no change of the model
  removes); straight (iou 0.9 or more: the picture reads as a straight front or back view, or one from above).
  outline: length (in bbox diagonals), corners (peaks over 35 degrees), straight (the share of the length in runs that turn less
  than a circle 1.15 diagonals in radius would), turning (mean, degrees). A square reads straight 0.87 to 0.90 with 4 corners, a
  five-point star 0.74 with 10, a circle 0 with none. On a creature corners count the points and creases of the silhouette (ear
  tips, claws, joints: 18 to 32 on four references, low-poly and smooth alike) and straight stays under 0.06 unless edges are
  long and flat, so neither tells a faceted model from a smooth one. points: those corners in order round the outline, each
  [x, y] in bbox fractions (x from the left, y from the top), numbered on outline.png: name them (3 is the nose tip) instead
  of guessing where a part ends. grid.png: the subject enlarged under a grid over its bbox, a line each tenth with the same
  fractions written on it, for reading the place of a point the outline does not mark (an eye, a knee, where the neck starts);
  it is drawn so that a tenth of the short side is 28 px or more (912 to 918 px on the long side for a squarish subject, up
  to about 2,400 for a long one).
palette: the rows every later colour check is scored against. k-means (k-means++, fixed seed) in OKLab over the flat pixels,
  near-duplicates merged (under --near, default 4), a dark line colour added when the flat areas miss it, at most -k colours;
  measured from the reference alone, so they are the same in every run and under compare. Each: id (its place in the list,
  the name compare scores it under), hex, share, where (centre in bbox fractions), shade_of (id of the lighter colour of the
  same hue it borders: build with the lighter one, the shade is light), outline (dark, thin, and 60% or more of a line-wide
  band along the silhouette: the dark side of a lit render reaches 0.4 of one and is no outline), and tones: the tones merged
  into it as [hex, share], largest first, listed when more than one holds 1% of the subject and they lie 2 or more apart (a
  body tone and the slightly darker tone of its arms; two paints of one dark row). --near 1.5 with a larger -k lists such
  tones as rows of their own; --box X0,Y0,X1,Y1 (fractions of the bbox) reads the colours of one part alone (an eye, a wing).
  shade_of needs light: where no tone is soft (soft_share under 0.15) a darker tone is a shade only when 15% or more of its
  own border runs along the silhouette or the drawn outline, as a form's shadow does; a darker tone inside its lighter one (a
  ring round a mouth, an iris, a spot) is a marking with shade_of null, and art with no shade reads shading flat.
  accents: up to 4 colours the list has no entry for, in spots of 0.02% of the subject or more, each with id (numbered on
  after the colours), hex, share, where (its largest spot) and places (when it has more than one: both eyes). On flat art: flat
  spots further than 8 from every listed colour (an eye, a nose, a cheek, a glint), their thin lines and edges counted with
  them. On art with soft tones: spots that are no shade or highlight of a listed colour (over 4 from each of them brought to
  the spot's brightness, by a factor of 0.08 to 4, with its saturation free), shaded or not, so an eye that is a shaded ball
  is found by its hue and the facets of a lit body are not listed.
  style: outlined, outline_cover (that share of the band), outline_width (percent of the bbox height; a 1 px line reads 2 px),
  shading flat / cel (a shade colour, tones flat) / soft (soft_share, the share of calm pixels that drift from their colour,
  is 0.15 or more), shade_colours, texture_noise (RMS of lightness against its 3x3 mean, x100), saturation and value (HSV
  means), gloss_spots (small white spots inside a colour: glints, but an eye's white or a small white marking counts too). A
  lit render of flat materials reads soft with several shades: measure style on the reference, colours on an unlit render.
  Among greys shade_of cannot tell a darker material from a shadow. Hatched or grainy art (texture_noise over about 2; flat
  art and renders stay under 0.5) gives shares, shading and gloss_spots of the hatching, not of the design.
  palette.json (with --out) is this result as a file: hand it to compare as --rows, so that every round of a build is scored
  against the rows its first stage measured. It may be corrected by hand: a shade_of set to an id or to null, an accent
  deleted (a deleted colour's pixels would go to the colours left: take such a row out with compare's --light instead).
compare: --align fit (default) slides the render over the reference and rescales it in 1% steps for the best overlap, so a part
  that sticks out does not shrink the rest; bbox matches the bbox heights and centres them; none keeps both frames as they are
  (one camera, one frame shape). Never stretched: scale, aspect and align (mode, bbox_scale, bbox_shift: the fitted scale and
  shift against the bbox ones) say what did not fit. The two are laid at the reference's working size, at the area of a 512
  px square at most (a body 7 times longer than tall is compared 129 px tall, where 512 px on its long side left 71).
  iou; missing and extra as fractions of the reference area, by thirds of its bbox, with the largest blobs (where, area, centre
  x y and size w h in bbox fractions); outline distance mean, p95 and max in percent of the bbox height, with step, one pixel
  of the comparison in the same percent (a number within two steps of a limit is noise); profile differences (render minus
  reference); edges: for top, bottom, left and right, at 20 stations along that side of the bbox (left to right, top to
  bottom), how far the render's outline lies outside (+) or inside (-) the reference's, in percent of the bbox height, null
  where either has nothing there or the two are over 25 apart (another part altogether).
  thin: thin parts by themselves, because a limb at two thirds of its drawn width hardly moves iou, blobs or the outline
  distances. under (parts narrower than this, in percent of the bbox height, are thin: 0.7 of the radius of the widest disc
  that fits in the reference), share (of the reference's area that is thin), width (the median, over the thin parts, of the
  render's width / the reference's), parts (up to 3 areas of 0.4% of the reference or more where that ratio is under 0.75 or
  over 1.35 and the two widths are 4 px of the comparison or more apart: what 'thinner' or 'thicker', x y in bbox fractions,
  area, ref and render widths in percent of the bbox height, ratio; the heaviest first, by area x the natural log of the
  ratio), and note: a sentence naming the heaviest part when that weight is 0.004 or more (1% of the reference at two
  thirds of its width, 0.5% at under half); null on a good match. A width is the widest disc that fits in the shape and
  covers the pixel, read in steps of 2 px, and each side's is the widest found within 2% of the picture's size, so a limb
  that sits a little off still meets its own width.
  palette (colour renders only): the reference's rows, each judged against the unlit render. The rows are palette's: read from
  --rows (palette.json), or measured here in the same way with -k 6 and --near 4, so both give the same ids, colours and shares.
  The rule: a reference pixel is explained when the model shows its row's colour (within 5 of it at that place, or as a patch
  within 2% of the picture's size of it, or the pixel's very colour), or, where the pixel may be light, a colour it can be the
  shadow of (the model's colour there or within the same 2%, with 0.08 to all of its light, its saturation free from half
  to double, within 4 of the pixel). A pixel may be light when its row is a shade (shade_of), or, on art with soft tones,
  when it strays over 5 from its row's colour (a cast shadow lying over a paint); never on flat art, and on cel art in shade
  rows only. A row passes when 80% of its pixels are explained and no unexplained patch of it is over 1.5% of the reference.
  Each row: id, ref, share, where, own and shadow (the shares of its pixels explained by its own colour and only as shadow),
  verdict and why: pass (colour); shade (shadow: it took the shadows to reach 80%: right for light, and all a flat paint can
  show of it; `of` is the colour it is mostly the shadow of); fail, with why absent (the model shows the colour nowhere),
  place (it has the colour, elsewhere: a marking too small or out of place), lighter (the picture is lighter there than the
  model's paint: a highlight or a lit face, or too dark a paint) or patch (80% explained but one patch over 1.5%); light
  (excluded by the caller); unseen (hidden: under 12 of its pixels lie in the overlap; outline: it is the drawn outline, line
  work that no model shows, and under a tenth of it lies beyond the line's own band). `at` (every failing row, and any row
  with an unexplained patch of 0.5% or more) is the largest patch where the reference shows the row and the model another
  colour: box [x0, y0, x1, y1] in bbox fractions, area (share of the reference), shows (the model's colour there). The older
  numbers stay: nearest and delta_e (the render's nearest colour), share_diff, there and there_delta_e (the mean the render
  shows where the reference has the row), tint_delta_e (that mean brought to the row's brightness).
  The block: result (pass when no row of the colours list fails, else fail, null when none could be judged; accents carry
  their verdict and `accent`: true, and never decide it, so read each accent that fails), failed and shade (ids), own, shadow
  and unexplained (shares of the judged pixels: shadow says how much of the picture passed only as shadow, which is how much
  the check could not test), shading (the reference's, which decides where a shadow may be), slack (the 2% in percent of the
  bbox height), rows (given or measured), mean_delta_e, colours. --light IDS takes rows that are light and not paint out of
  the result (a highlight, glass over the page, a lit face where the paint is the unlit tone). --paint IDS names rows that
  are paint whatever they look like: they then pass by their own colour only. It is for a dark marking that the palette
  takes for a shade of its neighbour, which passes as shade where the model lacks it; setting its shade_of to null in
  palette.json does the same.
  overlay.png: reference, render, and both (grey agrees, orange missing, blue extra), side by side, or one above the other
  when the pair is over 1.6 times wider than tall. diff.png: the difference alone, enlarged, under the reference bbox's grid
  in tenths. rows.png: reference, render, and the reference dimmed with every unexplained pixel in its row's mark and what
  passed as shadow in pale blue, each row listed under it with its mark and verdict. frame: the reference's bbox in its own
  pixels, and the scale and shift that carry a reference pixel p to scale x p + shift in the render (creature_kit.locate
  turns picture points into studs).
  Gate parts on the blobs and outline max, not on iou: one ear too many read iou 0.967 but max 17.0, where the same shape
  redrawn at another size reads iou 0.98 to 1.0, p95 under 0.6 and max under 1.2.
  The camera comes first: on a four-legged test model 2 degrees of azimuth cost iou 0.945 to 0.969 and 5 degrees 0.888 to
  0.924, as much as a head 10% to 20% too large (0.975, 0.956).
fit: TURNTABLE_DIR/index.json lists [{"file": "az030_el10.png", "azimuth": 30, "elevation": 10}, ...]. Each silhouette and its
  mirror image are scored by IoU at --size px on the long side (128; 256 for a table a degree apart), with a short side of
  24 + size / 8 px at least (a body 7 times longer than tall would be scored 18 px tall at 128), slid and rescaled for the
  best overlap as compare does. Aligned by bbox alone, three versions of one unfinished model (its ears and tail still wrong)
  gave cameras of (46, 36), (54, 34) and (54, 36) degrees; slid, (58, 30 to 32), (53 to 54, 31 to 32) and (53 to 54, 32). At
  128 px a leg is 2 or 3 px wide: matching a model to its own render, the search chose a view 2 degrees off (compare then read
  iou 0.921); at 192 px 2 of 6 cameras were still a degree off (0.956, 0.964); at 256 px all six were found (0.977 to 0.992).
  best and top: each view with file, azimuth, elevation, iou, mirrored and align [a, b, c, d]: a point at fractions (x, y) of
  the reference's bbox lies at (a x + b, c y + d) of that view's bbox. apart: the angle, in degrees, within which a view is
  the best one's neighbour and no rival: a step and a half of the table, and 10 at least. margin: the lead over the best
  view further off than that which is not its twin either; null when the table holds none (a fine table round one view), and
  confidence is then null too. confidence: low (best under 0.6 or margin under 0.02), high (margin 0.05 or more), else
  medium. neighbours: whether the runner-up is such a neighbour. views, notes. A silhouette cannot tell a view from the one
  straight behind it, which is its mirror image (on a symmetric model: azimuth a, elevation e from 180 - a, -e), nor a
  mirrored drawing of a symmetric model from the view across it; an answer as good unmirrored leads, and the notes say when
  a twin is in the table. The table's step bounds the answer: render a finer table round the best view and fit again before
  comparing (creature_kit.match does all of it).
view: the camera a picture was taken from, and where its marked points lie, from features marked on both sides of the
  creature: no model is needed. --points is JSON (or the path of a JSON file) of {name: spec}, every [x, y] in fractions of
  the bbox as grid.png shows them: [[x, y], [x2, y2]] the same feature on both sides (eyes, ear tips, knees), with 'floor' as
  a third item when the pair stands on the floor (paws); [[x, y], 'mid'] or [x, y] a point of the middle plane (a nose tip),
  and [[x, y], 'floor'] a single point on the floor: both are located, neither helps find the camera. A pair counts 1 and a
  pair on the floor 2: 6 are needed with perspective (5 when no pair stands on the floor), 5 for --flat (3 with none on the
  floor), and fewer is refused. A pair whose two points do not sit as twins (a raised paw, a turned head, a slip) is left
  out and named in dropped when 2 or more would be to spare without it and it misses by over 3% of the bbox height and 4
  times the rest (at most 2 pairs). When the points show no perspective they can vouch for, the view is taken as flat.
  --height and --top: the creature's height in studs, floor to that marked point (default the highest marked); without them
  lengths are in picture heights. --front: a marked point of its front end; the same points fit a creature seen from behind
  and facing away, and with none named it is taken to face the camera. --origin: the marked point that lies at y = 0.
  --near AZIMUTH,ELEVATION: look around that view only. Azimuth 0 looks at the creature's front (which faces -Y), 90 at its
  left side (+X); elevation raises the camera.
  view: azimuth, elevation, lens (the camera's distance in lengths of the marked points' box; null for a flat view) and at
  (its place in studs; null when flat); points: {name: [x, y, z]} in studs (of a pair the left one; its twin is at -x); side
  (which side a pair's first point is); rms and miss (how far the points fall from where they were marked, in percent of the
  bbox height: 0.5 to 1 is careful marking); dropped; trust (how far azimuth and elevation move, in degrees, and the range of
  lens, for the marking error found, 1 percent at least); confidence (low: the points do not hold an angle, which then
  moves by over 8 degrees, or rms over 3; high: both angles within 3 and rms 1.5 or under); scale, notes, and camera and
  shape.frame, which creature_kit.locate and match(view=) take.

Limits: one subject on a plain, graded or two-tone page. A busy or photographed background (warned of), a part the page's colour
with no outline that the subject does not bound (lost; told of by place only where it differs from a clean page at all), a
hard-edged shadow that is not low and wide, and a sheet of several views (warned of) need --bg, --tol, a crop, or a mask made
by hand. --tol 18 suits a PNG that was once a JPEG; on a clean image a subject near the page's colour cuts better at --tol 8
(a grey model on a grey page: IoU 0.74 to 0.96). A small page-coloured area in a thick ring is taken for a marking, and a
narrow gap between two legs can close (filled counts both: --holes keep). An outline drawn in several colours is not found; a
thin line on a JPEG takes a tint from its neighbours; an eye of the outline's own colour is counted with the line, not as an
accent. A flat paint is held against a lit picture pixel by pixel, so a dark marking of its neighbour's hue and a shadow
cannot be told apart by colour (--paint, --light), and a row that mixes two paints is judged as one. compare searches no
rotation: a tilted drawing needs a tilted camera. Distances are a 3-4 chamfer (within about 6% of Euclidean)."""
import argparse
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

try:
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except ImportError as exc:  # a Blender Python has numpy but often no Pillow: say what to install
    raise ImportError('ref_match needs numpy and Pillow: python -m pip install numpy Pillow') from exc

WORK = 1024  # longest side the measurements run at
SEARCH = 128  # fit compares at this size unless told another
LOSSY = {'JPEG', 'MPO', 'WEBP'}
GRID = ('top-left', 'top-centre', 'top-right', 'middle-left', 'centre', 'middle-right', 'bottom-left', 'bottom-centre', 'bottom-right')
M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]])
M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]])
KNEE = 0.008856  # linear light (sRGB 25 of 255) under which OKLab's cube root is continued as a line: CIELAB's own knee
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)  # how much each channel of linear light adds to brightness
LIMIT = 0.05  # OKLab distance within which two colours are one paint: 5 as a delta E
SHADE = 0.04  # OKLab distance a shadow may lie from its paint brought down to its brightness: 4 as a delta E
DIM = 0.08  # the least of its light a paint keeps in a shadow: darker than a twelfth of it is another paint
SLACK = 0.02  # how far off a marking may sit and still be found, in sides of a square as large as the reference's bbox
PASS = 0.8  # the share of a row's pixels that the model must explain
PATCH = 0.015  # the largest unexplained patch a row may hold, as a share of the reference's area: the shape gate's blob
MISSING, EXTRA, BOTH = (213, 94, 0), (0, 114, 178), (150, 150, 150)  # overlay hues that stay apart for colour-blind readers
MARKS = ((213, 94, 0), (0, 114, 178), (0, 158, 115), (204, 121, 167), (230, 159, 0), (86, 180, 233), (240, 228, 66), (0, 0, 0),
         (150, 75, 0), (120, 120, 120))  # one for each row in rows.png


def _r(v, n=3):
    return [_r(x, n) for x in v] if isinstance(v, (list, tuple, np.ndarray)) else round(float(v), n)


def _open(src):
    """An upright RGBA image, whether it carries colour, and whether its format is lossy."""
    try:
        with Image.open(src) as im:
            fmt = im.format
            im = ImageOps.exif_transpose(im) or im
            im.load()
        if im.mode in ('I', 'F') or im.mode.startswith('I;'):  # 16-bit and float greys clip to white in Pillow's own conversion
            a = np.asarray(im, dtype=np.float64)
            im = Image.fromarray((a * (255.0 / max(float(a.max()), 255.0))).astype(np.uint8))
        colour = im.mode not in ('1', 'L', 'LA')
        return im.convert('RGBA'), colour, fmt in LOSSY
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(f'cannot read {src} as an image: {exc}') from None


def _load(src, work=WORK):
    """Pixels as float RGBA 0-255 at the working size, with the original (width, height)."""
    im, colour, lossy = _open(src)
    size = im.size
    if min(size) < 4:
        raise ValueError(f'{src} is too small to measure: {size[0]}x{size[1]}')
    if max(size) > work:  # BOX averages without the light and dark halos LANCZOS rings around an outline
        im = im.resize((max(4, round(size[0] * work / max(size))), max(4, round(size[1] * work / max(size)))), Image.Resampling.BOX)
    return np.asarray(im, dtype=np.float32), size, colour, lossy


def _linear(rgb):
    """sRGB 0-255 to linear light 0-1."""
    c = np.asarray(rgb, np.float32) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _srgb(lin):
    """Linear light 0-1 to sRGB 0-255 (not rounded)."""
    c = np.clip(lin, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055) * 255


def _lab(lin):
    """Linear light to OKLab (L 0-1): equal distances look equally different. Below KNEE the cube root is continued along
    its tangent, as CIELAB does: plain OKLab puts #000000 and #010101 6.7 apart (x100), more than two mid greys ten levels
    apart, where no eye sees a step. Black sits at L 0.138; two colours of sRGB 25 and up keep their distance exactly."""
    x = np.asarray(lin, np.float32) @ M1.T.astype(np.float32)
    root = KNEE ** (1 / 3)
    x = np.where(x >= KNEE, np.cbrt(np.maximum(x, KNEE)), root + (x - KNEE) / (3 * root * root))
    return (x @ M2.T.astype(np.float32)).astype(np.float32)


def _oklab(rgb):
    """sRGB 0-255 to OKLab with the dark knee of _lab."""
    return _lab(_linear(rgb))


def _rgb(lab):
    x = np.asarray(lab, np.float64) @ np.linalg.inv(M2).T
    root = KNEE ** (1 / 3)
    lin = np.where(x >= root, x ** 3, KNEE + (x - root) * 3 * root * root) @ np.linalg.inv(M1).T
    return np.rint(_srgb(lin)).astype(np.uint8)


def _hex(lab):
    return '#%02x%02x%02x' % tuple(int(v) for v in _rgb(lab))


def _unhex(text):
    """'#RRGGBB' as sRGB 0-255."""
    t = str(text).lstrip('#')
    if len(t) != 6 or any(ch not in '0123456789abcdefABCDEF' for ch in t):
        raise ValueError(f'a colour is #RRGGBB, not {text}')
    return np.array([int(t[i:i + 2], 16) for i in (0, 2, 4)], np.float32)


def _shadow(lab, lin, lit, lift=False):
    """How far colours lie from being `lit` seen in less light: (distance, factor). lab and lin are the colours as OKLab and
    as linear light, lit the lit colours as linear light (one for each, or one for all). Each lit colour is brought to its
    colour's brightness (factor: the share of its light that takes, held to DIM .. 1) and its saturation is let free from
    half to double, since bounced light deepens a shadow's colour and the sky's light greys it; the distance is what
    lightness and hue then differ by. A factor over 1 says the colour is lighter than `lit`: no shadow of it. lift=True
    reads highlights too: the factor is held to DIM .. 4, and a colour lit up may lose all its saturation (a glint)."""
    s = (lin @ LUMA) / np.maximum(lit @ LUMA, 1e-6)
    dim = _lab(lit * np.clip(s, DIM, 4.0 if lift else 1.0)[..., None])
    least = np.where(s > 1, 0.0, 0.5) if lift else 0.5
    k = np.clip((lab[..., 1:] * dim[..., 1:]).sum(-1) / np.maximum((dim[..., 1:] ** 2).sum(-1), 1e-9), least, 2.0)
    return np.sqrt((lab[..., 0] - dim[..., 0]) ** 2 + ((lab[..., 1:] - k[..., None] * dim[..., 1:]) ** 2).sum(-1)), s


def _grow(m, eight=True, n=1):
    """Dilate a bool image n times by its 4 or 8 neighbours; outside the image is empty."""
    for _ in range(n):
        p = np.pad(m, 1)
        m = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
        if eight:
            m = m | p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:]
    return m


def _shrink(m, eight=True, n=1):
    """Erode: what lies n pixels inside. The image edge does not erode."""
    return ~_grow(~m, eight, n)


def _maxf(a, n=1):
    """3x3 maximum, n times."""
    for _ in range(n):
        p = np.pad(a, 1, mode='edge')
        p = np.maximum(np.maximum(p[:-2], p[1:-1]), p[2:])
        a = np.maximum(np.maximum(p[:, :-2], p[:, 1:-1]), p[:, 2:])
    return a


def _box(a):
    """3x3 sum of an image (or of each channel); outside counts as 0."""
    p = np.pad(a, ((1, 1), (1, 1)) + ((0, 0),) * (a.ndim - 2))
    p = p[:-2] + p[1:-1] + p[2:]
    return p[:, :-2] + p[:, 1:-1] + p[:, 2:]


def _label(m, eight=True):
    """Connected components of a bool image: (labels, count). 0 is empty; ids run 1..count in reading order of their first pixel.
    Runs of pixels are joined across rows by union-find, so the cost follows the number of runs, not of pixels."""
    h, w = m.shape
    d = np.diff(np.pad(m, ((0, 0), (1, 1))).astype(np.int8), axis=1)
    ys, xs = np.nonzero(d == 1)
    xe = np.nonzero(d == -1)[1]
    n = len(ys)
    if not n:
        return np.zeros((h, w), np.int32), 0
    c, span = (1 if eight else 0), w + 2
    lo = np.searchsorted(ys * span + xe, (ys + 1) * span + xs - c, 'right')  # the next row's first run ending past this one's start
    hi = np.searchsorted(ys * span + xs, (ys + 1) * span + xe + c, 'left')  # and its first run starting past this one's end
    cnt = np.maximum(hi - lo, 0)
    a = np.repeat(np.arange(n), cnt)
    b = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt) + np.repeat(lo, cnt)
    root = np.arange(n)
    while len(a):
        ra, rb = root[a], root[b]
        if (ra == rb).all():
            break
        np.minimum.at(root, np.maximum(ra, rb), np.minimum(ra, rb))  # hang the later root under the earlier one
        while True:
            nxt = root[root]
            if (nxt == root).all():
                break
            root = nxt
    ids = np.unique(root, return_inverse=True)[1].astype(np.int32) + 1
    flat = np.zeros(h * (w + 1) + 1, np.int32)
    flat[ys * (w + 1) + xs] = ids
    flat[ys * (w + 1) + xe] -= ids
    return np.cumsum(flat, dtype=np.int32)[:-1].reshape(h, w + 1)[:, :w], int(ids.max())


def _dist(feat):
    """Pixels from each pixel to the nearest True one: a two-pass 3-4 chamfer, within about 6% of Euclidean."""
    h, w = feat.shape
    far = 4 * (h + w)
    d = np.where(feat, 0, far).astype(np.int32)
    ramp, edge = 3 * np.arange(w, dtype=np.int32), np.array([far], np.int32)

    def sweep(row):  # along the row both ways, 3 a step
        row = ramp + np.minimum.accumulate(row - ramp)
        return np.minimum.accumulate((row + ramp)[::-1])[::-1] - ramp

    d[0] = sweep(d[0])
    for rows, back in ((range(1, h), 1), (range(h - 2, -1, -1), -1)):
        for y in rows:
            prev = d[y - back]
            side = np.minimum(np.concatenate((edge, prev[:-1])), np.concatenate((prev[1:], edge))) + 4
            d[y] = sweep(np.minimum(d[y], np.minimum(prev + 3, side)))
    return d / 3.0


def _bbox(m):
    ys, xs = np.nonzero(m.any(1))[0], np.nonzero(m.any(0))[0]
    if not len(ys):
        raise ValueError('no subject found: the image is all background at this tolerance (try --tol, --bg or a mask)')
    return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1


def _page(rgb, tol, key=None):
    """The page as a colour per pixel, read from the image border: (model, method, share of the border it explains, its noise).
    A flat colour, unless a smooth gradient explains clearly more of the border."""
    h, w = rgb.shape[:2]
    ring = max(2, round(min(h, w) * 0.01))
    edge = np.ones((h, w), bool)
    edge[ring:-ring, ring:-ring] = False
    ys, xs = np.nonzero(edge)
    step = max(1, len(ys) // 8000)
    ys, xs = ys[::step], xs[::step]
    c = rgb[ys, xs].astype(np.float64)

    def tone(c):  # the fullest 16-level colour bin, then the median of what lies within tolerance of it
        q = (c // 16).astype(np.int64)
        bins = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
        t = np.median(c[bins == np.bincount(bins).argmax()], axis=0)
        near = np.abs(c - t).max(1) <= tol
        return np.median(c[near], axis=0) if near.any() else t

    flat = tone(c) if key is None else np.array(key, np.float64)
    res = np.abs(c - flat).max(1)
    share, method = float((res <= tol).mean()), 'key' if key is not None else 'border'
    model = np.broadcast_to(flat.astype(np.float32), rgb.shape)
    if key is None and share < 0.9 and (res > tol).any():  # two tight tones: a transparency grid saved into the picture, or a split backdrop
        two = tone(c[res > tol])
        span = two - flat

        def between(v):  # each colour's nearest point on the line from one tone to the other, where squares blend
            return flat + np.clip((v - flat) @ span / max(float(span @ span), 1e-9), 0, 1)[..., None] * span

        off = np.abs(c - between(c)).max(1)
        if min(share, float((np.abs(c - two).max(1) <= tol).mean())) >= 0.25 and (off <= tol).mean() >= 0.9:
            model, res, share, method = between(rgb.astype(np.float64)).astype(np.float32), off, float((off <= tol).mean()), 'border-two-tone'
    if key is None and share < 0.9:
        x, y = np.linspace(-1, 1, w), np.linspace(-1, 1, h)
        A = np.stack([np.ones(len(xs)), x[xs], y[ys], x[xs] ** 2, x[xs] * y[ys], y[ys] ** 2], 1)
        keep = np.ones(len(c), bool)
        for limit in (4 * tol, 2 * tol, tol, tol):  # fit, drop what the fit does not explain (the subject at the border), fit again
            if keep.sum() < 0.3 * len(c):
                break
            coef = np.linalg.lstsq(A[keep], c[keep], rcond=None)[0]
            gres = np.abs(A @ coef - c).max(1)
            keep = gres <= limit
        if keep.mean() >= max(0.5, share + 0.15):
            X, Y = x[None, :, None], y[:, None, None]
            model = (coef[0] + coef[1] * X + coef[2] * Y + coef[3] * X * X + coef[4] * X * Y + coef[5] * Y * Y).astype(np.float32)
            share, res, method = float(keep.mean()), gres, 'border-gradient'
    inl = res[res <= tol]
    return model, method, share, float(np.percentile(inl, 95)) if len(inl) else 0.0


def _flood(cand, gap):
    """The part of `cand` joined to the image border (4-connected), without squeezing through openings up to 2 * gap px wide."""
    lab, n = _label(_shrink(cand, True, gap), False)
    on = np.zeros(n + 1, bool)
    for side in (lab[0], lab[-1], lab[:, 0], lab[:, -1]):
        on[side] = True
    on[0] = False
    out = on[lab]
    for _ in range(3 * gap):  # back out to the true edge, and no further than that into a gap
        out = _grow(out, False) & cand
    return out


def _creep(rgb, page, step=6.0):
    """The page colour per pixel when the page changes smoothly (a vignette, a studio backdrop, a soft shadow lying on it):
    followed inward from what is known to be page, at 128 px, for as long as each pixel stays within `step` of the page beside it."""
    h, w = rgb.shape[:2]
    size = (max(2, round(w * 128 / max(h, w))), max(2, round(h * 128 / max(h, w))))
    small = np.asarray(Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize(size, Image.Resampling.BOX), np.float32)
    known = np.asarray(Image.fromarray(page.astype(np.uint8) * 255).resize(size, Image.Resampling.BOX)) >= 250
    for _ in range(4 * max(size)):
        count = _box(_box(known.astype(np.float32)))  # the known page within 2 px, nearer pixels weighing more
        mean = _box(_box(np.where(known[..., None], small, 0))) / np.maximum(count, 1e-6)[..., None]
        new = ~known & (count > 0) & (np.abs(small - mean).max(2) <= step)
        if not new.any():
            break
        known |= new
    fill, got = np.where(known[..., None], small, 0), known.copy()
    while not got.all() and got.any():  # under the subject: carried in from the page round it
        count = _box(got.astype(np.float32))
        new = ~got & (count > 0)
        fill[new] = (_box(fill) / np.maximum(count, 1)[..., None])[new]
        got |= new
    return np.asarray(Image.fromarray(np.clip(fill, 0, 255).astype(np.uint8)).resize((w, h), Image.Resampling.BILINEAR), np.float32)


def _key(text):
    t = str(text).lstrip('#')
    if len(t) != 6 or any(ch not in '0123456789abcdefABCDEF' for ch in t):
        raise ValueError(f'--bg is auto, alpha or #RRGGBB, not {text}')
    return tuple(int(t[i:i + 2], 16) for i in (0, 2, 4))


def _subject(rgba, bg='auto', tol=None, holes='auto', shadow='auto', lossy=False, smooth=None, free=None, block=8):
    """The subject of a float RGBA image as a bool image, how it was decided, how much of each pixel it covers, and the
    areas the warnings tell of by place (page-coloured or faint areas beside the subject that were cut away as page).
    free: the tolerance is this function's own choice, not the caller's (default: when tol is None). block: how far from
    an edge, in pixels of this image, a lossy file's ripples reach (8 px of the file as it was saved)."""
    h, w = rgba.shape[:2]
    alpha, rgb = rgba[..., 3], rgba[..., :3]
    info = {'method': 'alpha', 'bg': None, 'tol': None, 'shadow_suspected': False, 'holes': 0, 'filled': 0, 'kept': 0, 'faint_edge': 0.0,
            'warnings': []}
    warn, flag, free = info['warnings'].append, np.zeros((h, w), bool), tol is None if free is None else free
    clear = float((alpha < 128).mean())
    if bg == 'alpha' or (bg == 'auto' and clear >= 0.005):
        if not clear:
            raise ValueError('--bg alpha, but the image has no transparent pixels')
        m, cover = alpha >= 128, alpha / 255.0
        faint = (alpha >= 8) & (alpha < 128) & (rgb.max(2) < 110)  # a soft shadow in a cut-out: dark and under half opaque
        if m.any() and faint.sum() > 0.03 * m.sum() and np.nonzero(faint)[0].mean() > np.nonzero(m)[0].mean():
            info['shadow_suspected'] = True
            warn('a faint dark area under the subject (a shadow) is left out of the mask')
    else:
        key = None if bg == 'auto' else _key(bg)
        if alpha.min() < 255:  # what transparency there is goes onto the page colour
            a = alpha[..., None] / 255.0
            rgb = rgb * a + np.array(key or (255, 255, 255), np.float32) * (1 - a)
        base = float(tol) if tol is not None else (26.0 if lossy else 18.0)
        model, method, share, noise = _page(rgb, base, key) if smooth is None else (smooth, 'border-smooth', 1.0, 0.0)
        t = base if tol is not None else min(64.0, max(base, 1.6 * noise + 2))
        diff = np.abs(rgb - model).max(2)
        cand = diff <= t
        gap = max(1, round(max(h, w) / 512))
        first = outer = _flood(cand, gap)
        ring = outer & _grow(~outer, True, 6)
        ripple = float((diff[ring] > 6).mean()) if ring.any() else 0.0  # how much of the page within 6 px of the subject is not quite page
        m = ~outer
        info.update(method=method, bg='#%02x%02x%02x' % tuple(int(v) for v in np.clip(np.rint(model[h // 2, w // 2]), 0, 255)), tol=_r(t, 1))
        if share < 0.6:
            warn(f'only {share:.0%} of the border is one background: a busy page reads badly (--bg #RRGGBB, --tol, or a cut-out with alpha)')
        dropped = np.zeros((h, w), bool)  # the shadows left out
        if m.any():  # shadows: darker than the page in the page's own tint, open to the page, and soft-edged or low and wide
            ratio = rgb / np.maximum(model, 1.0)
            shade = m & ~cand & ((model - rgb).min(2) > -t) & (np.ptp(ratio, axis=2) <= 0.12) & (ratio.mean(2) >= 0.35)
            lab, n = _label(shade, False)
            x0, y0, x1, y1 = _bbox(m)
            total, gone = m.sum(), np.zeros(n + 1, bool)
            if n:
                area = np.bincount(lab.ravel(), minlength=n + 1)
                touch = np.bincount(lab[_grow(outer, False) & shade], minlength=n + 1)
                rim = np.bincount(lab[shade & ~_shrink(shade, False)], minlength=n + 1)
                deep = _grow(outer, False, 3) & ~_grow(outer, False, 2)  # the third pixel in from the page: past a hard edge's blend
                for c in np.argsort(-area[1:], kind='stable')[:8] + 1:
                    if area[c] < 0.003 * total or touch[c] < 0.35 * rim[c]:
                        continue
                    comp = lab == c
                    ys, xs = np.nonzero(comp)
                    soft = (comp & deep).any() and np.median(diff[comp & deep]) <= 0.6 * np.percentile(diff[comp], 90)
                    low = np.ptp(xs) >= 1.6 * np.ptp(ys) and ys.mean() >= y0 + 0.65 * (y1 - y0)
                    if soft or low:
                        info['shadow_suspected'] = True
                        gone[c] = area[c] <= 0.5 * total and shadow == 'auto'
            if gone.any():
                dropped = gone[lab]
                outer = _flood(cand | dropped, gap)  # again: the page a shadow closed off (between the legs) is open now
                if dropped.sum() >= 0.005 * total:  # a shadow of no size is not worth a line
                    warn(f'a shadow ({dropped.sum() / total:.0%} of what stood out from the page) is left out of the mask: --shadow keep if it is '
                         'a grey part of the subject')
            elif info['shadow_suspected']:
                warn('a soft or low page-tinted area is kept in the mask: a shadow, unless it is a grey part of the subject')
        m = ~outer
        lab, n = _label(cand & m, False)  # page-coloured areas the fill could not reach
        if n and m.any():
            area = np.bincount(lab.ravel(), minlength=n + 1)
            x0, y0, x1, y1 = _bbox(m)
            total, diag, biggest = m.sum(), math.hypot(x1 - x0, y1 - y0), 0
            order = [c for c in np.argsort(-area[1:], kind='stable')[:12] + 1 if area[c] >= max(9, 0.004 * total)]
            wall = _dist(outer) if order and holes == 'auto' else None
            for c in order:
                comp, see = lab == c, holes == 'keep'
                if holes == 'auto':  # a hole when a band of subject, not a mere line, rings an area wider than the band
                    thick = float(np.median(wall[comp & ~_shrink(comp, False)]))
                    see = thick >= 0.025 * diag and math.sqrt(area[c] / math.pi) >= 1.5 * thick
                if see:
                    m &= ~comp
                    info['holes'] += 1
                else:
                    info['filled'] += 1
                    biggest = max(biggest, area[c])
            if info['holes'] and holes == 'auto':
                warn(f"{info['holes']} page-coloured area(s) ringed by the subject left as holes: --holes fill if they are markings")
            if biggest >= 0.02 * total and holes == 'auto':
                warn(f"{info['filled']} page-coloured area(s) inside the subject kept as subject (largest {biggest / total:.0%} of it): --holes keep if see-through")
        # a part of the subject in the page's own colour that touches the page goes with the page: the lit side of a white
        # collar on a white page. On a clean page whatever differs from it at all, clear of the ripples a lossy file leaves
        # within a block of an edge, is no page. Where the subject bounds such an area on its other sides and it does not lie
        # low, as a shadow does, it is kept; any other such area beside the subject is told of by place
        strict = max(3.0, 3 * noise + 2)
        if smooth is None and strict <= 0.6 * t and m.any():
            off = outer & (diff > strict) & ~dropped
            lab, n = _label(off & (_dist(m) > block), False)
            x0, y0, x1, y1 = _bbox(m)
            total, area = m.sum(), np.bincount(lab.ravel(), minlength=n + 1)
            for c in np.argsort(-area[1:], kind='stable')[:4] + 1 if n else ():
                if area[c] < max(12, 0.002 * total):
                    break
                comp = off & (_dist(lab == c) <= block + 1)  # out to the subject's edge, without the ripples round the rest of it
                rim = comp & ~_shrink(comp, False)
                shut, bare = int((rim & _grow(m, False)).sum()), int((rim & _grow(outer & ~off, False)).sum())
                if not shut:
                    continue  # it lies apart from the subject: a mark on the page
                ys, xs = np.nonzero(comp)
                where = (f'{comp.sum() / total:.1%} of the subject, round ({(xs.mean() - x0) / (x1 - x0):.2f}, '
                         f'{(ys.mean() - y0) / (y1 - y0):.2f}) of its bbox')
                if bare > 0.25 * (bare + shut):  # open to the page
                    flag |= comp
                    warn(f"a faint area beside the subject is cut away as page ({where}): a shadow's edge or a glow, unless it is a "
                         f"part of the subject near the page's colour, which --tol {strict:g} keeps")
                elif free and ys.mean() < y0 + 0.65 * (y1 - y0):
                    m, outer = m | comp, outer & ~comp
                    info['kept'] += 1
                    warn(f'a page-coloured part that touches the page is kept as subject ({where}): the subject bounds it on its other '
                         f'sides. --tol {t:g} cuts it away')
                else:
                    flag |= comp
                    warn(f'a page-coloured area the subject bounds on its other sides is cut away as page ({where}): --tol {strict:g} '
                         'keeps it, if it is a part of the subject')
        for peel in (True, True, False):  # an edge pixel under half the contrast found 2 px further in is mostly page
            top = _maxf(np.where(m, diff, 0), 2)
            cover = np.clip(diff / np.maximum(top, 1e-6), 0, 1)
            if peel:
                m &= ~(_grow(~m, False) & (cover < 0.5))
        rim = m & _grow(~m, False)
        faint = rim & (top <= 2 * t)  # no clear step within 2 px of the edge: the cut there rests on the tolerance alone
        info['faint_edge'] = _r(faint.sum() / max(1, rim.sum()), 2)
        if smooth is None and tol is None and t < 26 and ripple > 0.085 and info['faint_edge'] <= 0.05:
            # ripples in the page round a crisp subject: a PNG that was once a JPEG, cut as one
            return _subject(rgba, bg, 26.0, holes, shadow, lossy, free=True, block=block)
        if smooth is None and tol is None and bg == 'auto' and info['faint_edge'] > 0.1:  # the page may be a smooth backdrop the border does not describe
            again = _subject(rgba, bg, tol, holes, shadow, lossy, _creep(rgb, first), block=block)
            if again[0].any() and again[1]['faint_edge'] <= 0.5 * info['faint_edge']:  # not when the subject itself was followed away
                return again
        if smooth is not None:
            warn('the page was followed inward as a smooth backdrop (a vignette, or a soft shadow lying on it): check the mask')
        if method == 'border-two-tone':
            warn('the border has two colours (a transparency grid saved into the picture, or a split backdrop): both are taken as page')
        if info['faint_edge'] > 0.1:
            x0, y0, x1, y1 = _bbox(m)
            if np.nonzero(faint)[0].mean() >= y0 + 0.6 * (y1 - y0):  # low on the subject: a shadow that could not be told from a grey body
                info['shadow_suspected'] = True
            warn(f"{info['faint_edge']:.0%} of the outline fades into the page (a shadow, a glow, or a part near the page's colour): check the mask")
    lab, n = _label(m, True)
    if n > 1:  # dust and compression flecks are not parts
        area = np.bincount(lab.ravel(), minlength=n + 1)
        area[0] = 0
        m = (area >= max(4, 0.002 * area.max()))[lab]
        if (area >= 0.2 * area.max()).sum() > 1:
            warn(f'{(area >= 0.2 * area.max()).sum()} separate large parts: a sheet of several views? crop to one')
    if m.any() and (m[0].any() or m[-1].any() or m[:, 0].any() or m[:, -1].any()):
        warn('the subject touches the image edge: cropped, or background taken for subject')
    return m, info, cover, flag


def _cut(src, mask=None, bg='auto', tol=None, holes='auto', shadow='auto', work=WORK):
    """An image at the working size with its subject: the given mask file, or the cut made here."""
    rgba, size, colour, lossy = _load(src, work)
    if mask is None:
        m, info, cover, flag = _subject(rgba, bg, tol, holes, shadow, lossy, block=max(3, round(8 * rgba.shape[1] / size[0])))
    else:
        im = _open(mask)[0]
        if abs(im.width * size[1] - im.height * size[0]) > 0.02 * im.height * size[0]:
            raise ValueError(f'the mask is {im.width}x{im.height}, a different shape from the {size[0]}x{size[1]} image')
        im = im.resize((rgba.shape[1], rgba.shape[0]), Image.Resampling.BILINEAR)
        cover = np.asarray(im.convert('L'), np.float32) * np.asarray(im, np.float32)[..., 3] / 65025.0
        m, info, flag = cover >= 0.5, {'method': 'mask', 'faint_edge': None, 'warnings': []}, np.zeros(cover.shape, bool)
        if m.any() and (rgba[..., 3] < 128).mean() < 0.005:  # a picture with a page: the given outline is scored as the tool's own is
            rgb, t = _over_white(rgba), 26.0 if lossy else 18.0
            model, _, _, noise = _page(rgb, t)
            diff, t = np.abs(rgb - model).max(2), min(64.0, max(t, 1.6 * noise + 2))
            rim = m & _grow(~m, False)
            info['faint_edge'] = _r((rim & (_maxf(np.where(m, diff, 0), 2) <= 2 * t)).sum() / max(1, rim.sum()), 2)
            if info['faint_edge'] > 0.1:
                info['warnings'].append(f"{info['faint_edge']:.0%} of the given mask's outline has no clear step against the page within 2 px of it "
                                        "(a part near the page's colour, or a line drawn through the page): check it in cut.png")
    box = _bbox(m)
    colour = colour and bool(np.ptp(rgba[..., :3], axis=2)[m].max() > 8)  # an RGB file of greys has no colours to compare
    return SimpleNamespace(rgba=rgba, m=m, cover=cover, size=size, colour=colour, info=info, box=box, flag=flag)


def _save(im, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return str(path)


def _cut_png(c, path):
    """The picture with its cut laid over it: what was kept tinted green, what was removed tinted red, and in orange the
    page-coloured areas the warnings tell of by place. A part of the creature in red was cut away with the page; page in
    green was taken for the creature."""
    f = max(1, round(480 / max(c.m.shape)))  # a small picture is drawn larger
    pic = _over_white(c.rgba)
    tint = np.where(c.m[..., None], (0.0, 170.0, 80.0), (235.0, 40.0, 90.0))
    seen = np.where(c.m[..., None], pic * 0.72 + tint * 0.28, pic * 0.6 + tint * 0.4)
    seen[c.flag] = pic[c.flag] * 0.3 + np.array((255.0, 160.0, 0.0)) * 0.7
    seen[c.m & _grow(~c.m, False)] = (0, 90, 40)  # the cut itself, a dark line
    im = Image.fromarray(seen.astype(np.uint8))
    im = im.resize((im.width * f, im.height * f), Image.Resampling.NEAREST)
    d = ImageDraw.Draw(im)
    label = 'kept green, removed red' + (', told of by place orange' if c.flag.any() else '')
    d.rectangle((0, 0, 12 + round(d.textlength(label, font=_font())), 22), fill=(255, 255, 255))
    d.text((6, 3), label, fill=(0, 0, 0), font=_font())
    return _save(im, path)


def mask(ref, out=None, bg='auto', tol=None, holes='auto', shadow='auto'):
    """Cut the subject from its background; `out` gets a white-on-black PNG the size of the input, and beside it
    <name>_cut.png shows what was kept and what was removed over the picture."""
    c = _cut(ref, None, bg, tol, holes, shadow)
    im = Image.fromarray(c.m.astype(np.uint8) * 255)
    if im.size != c.size:
        im = im.resize(c.size, Image.Resampling.BILINEAR).point(lambda v: 255 if v >= 128 else 0)
    full = np.asarray(im) > 0
    res = {'mask': _save(im, out) if out else None, 'size': list(c.size), 'bbox': list(_bbox(full)), 'area_px': int(full.sum()),
           'coverage': _r(full.mean(), 4), **c.info}
    if out:
        res['cut_png'] = _cut_png(c, Path(out).with_name(Path(out).stem + '_cut.png'))
    return res


def _font(size=14):
    try:
        return ImageFont.load_default(size)
    except TypeError:  # Pillow before 10.1 has only its fixed bitmap font
        return ImageFont.load_default()


def _over_white(rgba):
    a = rgba[..., 3:] / 255.0
    return rgba[..., :3] * a + 255.0 * (1 - a)


def _smooth(p, r):
    """Moving average around a closed loop of points, r either side."""
    return sum(np.roll(p, i, 0) for i in range(-r, r + 1)) / (2 * r + 1)


def _runs(flag, least):
    """The flags that sit in runs of at least `least` around a closed loop."""
    if flag.all() or not flag.any():
        return flag
    shift = int(np.argmin(flag))  # start on a gap, so no run wraps
    d = np.diff(np.concatenate(([0], np.roll(flag, -shift).astype(np.int8), [0])))
    out = np.zeros(len(flag), bool)
    for s, e in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
        out[s:e] = e - s >= least
    return np.roll(out, shift)


def _trace(comp):
    """The outer boundary of a one-part bool image as a closed loop of pixel corners, walked with the subject on the right."""
    w = comp.shape[1]
    span, buf = w + 2, np.pad(comp, 1).tobytes()
    start = int(np.argmax(comp))
    v0 = (start // w + 1) * span + start % w + 1  # the top-left corner of the first pixel in reading order: nothing lies above it
    go = (1, span, -1, -span)  # east, south, west, north
    ahead_left, ahead_right = (-span, 0, -1, -span - 1), (0, -1, -span - 1, -span)
    v, d, loop = v0, 0, []
    while True:
        loop.append(v)
        v += go[d]
        if buf[v + ahead_left[d]]:  # 8-connected: a diagonal neighbour is the same part
            d = (d + 3) % 4
        elif not buf[v + ahead_right[d]]:
            d = (d + 1) % 4
        if v == v0 and d == 0:
            break
    loop = np.array(loop)
    return np.stack([loop % span - 1, loop // span - 1], 1).astype(np.float64)


def _outline(m, cover):
    """The largest part's outer contour, resampled evenly and lightly smoothed: (points, corner indices, straight flags, numbers).
    `cover` (how much of each pixel the subject fills, 0-1) places the edge within its pixel, so a slanted line is not a staircase."""
    lab, _ = _label(m, True)
    x0, y0, x1, y1 = _bbox(m)
    diag = math.hypot(x1 - x0, y1 - y0)
    arm, k = max(0.03 * diag, 6.0), 4  # turning is measured across this arc either side of a point, k samples long
    loop = _trace(lab == np.bincount(lab.ravel())[1:].argmax() + 1)
    step = np.roll(loop, -1, 0) - loop
    dx, dy = step[:, 0].astype(int), step[:, 1].astype(int)
    ix, iy = loop[:, 0].astype(int) + (dx - dy - 1) // 2 + 1, loop[:, 1].astype(int) + (dy + dx - 1) // 2 + 1  # the pixel inside each edge step
    pc = np.pad(cover, 1)
    out = np.clip(pc[iy, ix] + pc[iy - dx, ix + dy] - 1, -0.5, 0.5)  # the two pixels' cover says how far out the true edge lies
    pts = _smooth(loop + step / 2 + out[:, None] * np.stack([dy, -dx], 1), max(2, round(0.6 * arm / k)))  # what staircase is left goes here
    cum = np.concatenate(([0.0], np.cumsum(np.hypot(*(np.roll(pts, -1, 0) - pts).T))))
    n = max(4 * k, int(round(cum[-1] * k / arm)))
    at, shut = np.arange(n) * (cum[-1] / n), np.vstack([pts, pts[:1]])
    p = _smooth(np.stack([np.interp(at, cum, shut[:, 0]), np.interp(at, cum, shut[:, 1])], 1), 1)
    a, b = p - np.roll(p, k, 0), np.roll(p, -k, 0) - p
    mag = np.abs(np.degrees(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))))
    peak = (mag >= 35) & (mag >= np.max([np.roll(mag, i) for i in range(-k, k + 1)], axis=0))
    corners = []
    for i in np.nonzero(peak)[0]:  # a plateau of equal peaks is one corner
        if not corners or i - corners[-1] > k:
            corners.append(int(i))
    if len(corners) > 1 and corners[0] + n - corners[-1] <= k:
        corners.pop()
    straight = _runs(mag < math.degrees(arm / (1.15 * diag)), k)  # flatter than a circle 1.15 bbox diagonals in radius, for an arm or more
    return p, corners, straight, {'length': _r(cum[-1] / diag), 'straight': _r(straight.mean()), 'corners': len(corners), 'turning': _r(mag.mean(), 1)}


def _bands(line, n=20):
    """A row of numbers averaged in n even bands (a band may hold a fraction of a pixel)."""
    cum = np.concatenate(([0.0], np.cumsum(line)))
    return np.diff(np.interp(np.linspace(0, len(line), n + 1), np.arange(len(cum)), cum)) * (n / len(line))


def _mirror(m):
    """The upright line a shape mirrors best about: (its place as a fraction of the shape's width, the IoU of the shape with
    its mirror image there). Every line through a pixel's middle or its edge is tried at once: the overlap of a row with
    itself turned round is that row convolved with itself."""
    w = m.shape[1]
    both = np.fft.irfft(np.fft.rfft(m.astype(np.float64), 2 * w, axis=1) ** 2, 2 * w, axis=1).sum(0)[:2 * w - 1]
    iou = both / np.maximum(2.0 * m.sum() - both, 1.0)
    s = int(iou.argmax())  # the line lies at pixel s / 2
    return (s / 2 + 0.5) / w, float(iou[s])


def measure(ref, out=None, mask=None, bg='auto', tol=None, holes='auto', shadow='auto'):
    """Proportions and outline character of the subject, as fractions a render can be held against; `out`/outline.png shows
    the contour, grid.png the subject under its bbox's grid, cut.png what the cut kept and removed."""
    c = _cut(ref, mask, bg, tol, holes, shadow)
    x0, y0, x1, y1 = c.box
    crop = c.m[y0:y1, x0:x1]
    bw, bh, area = x1 - x0, y1 - y0, int(crop.sum())
    ys, xs = np.nonzero(crop)
    lab, _ = _label(crop, True)
    sizes = np.bincount(lab.ravel())[1:]
    gaps = np.bincount(_label(~np.pad(crop, 1), False)[0].ravel())[2:]  # part 1 is the outside
    r = max(1.0, 0.02 * bh)
    core = _dist(~np.pad(crop, 1))[1:-1, 1:-1] > r
    back = (_dist(core) <= r + 1) & crop if core.any() else core
    p, corners, straight, numbers = _outline(c.m, c.cover)
    runs = (np.diff(np.pad(crop, ((0, 0), (1, 0))).astype(np.int8), axis=1) == 1).sum(1)  # filled stretches in each row
    sx, sy = c.size[0] / c.m.shape[1], c.size[1] / c.m.shape[0]
    res = {'size': list(c.size), 'bbox': [round(x0 * sx), round(y0 * sy), round(x1 * sx), round(y1 * sy)], 'aspect': _r(bw * sx / (bh * sy)),
           'fill': _r(area / (bw * bh)), 'centroid': _r([(xs.mean() + 0.5) / bw, (ys.mean() + 0.5) / bh]),
           'symmetry': _r((crop & crop[:, ::-1]).sum() / (crop | crop[:, ::-1]).sum()), 'mirror': None,
           'width_profile': _r(_bands(crop.mean(1)), 2), 'height_profile': _r(_bands(crop.mean(0)), 2),
           'row_runs': [int(np.median(runs[i * bh // 20:max(i * bh // 20 + 1, (i + 1) * bh // 20)])) for i in range(20)],
           'parts': int((sizes >= 0.002 * sizes.max()).sum()), 'holes': int((gaps >= max(4, 0.001 * area)).sum()),
           'thin': _r(1 - core.sum() / area), 'thin_parts': _r(1 - back.sum() / area), 'outline': numbers,
           'points': [_r([(float(p[i][0]) - x0) / bw, (float(p[i][1]) - y0) / bh]) for i in corners], 'cut': c.info}
    # the drawing's own lean: a model built symmetric cannot follow a lower half that stands off the middle of the upper one
    axis, best = _mirror(crop)
    upper, lower = (_mirror(part)[0] if part.any() else axis for part in (crop[:bh // 2], crop[bh // 2:]))
    res['mirror'] = {'axis': _r(axis), 'iou': _r(best), 'upper': _r(upper), 'lower': _r(lower), 'shift': _r(100 * (lower - upper), 1),
                     'straight': bool(best >= 0.9)}
    if out:
        f = max(1, round(480 / max(c.m.shape)))  # a small reference is drawn larger, so the marks do not hide it
        im = Image.fromarray((_over_white(c.rgba) * 0.45 + 140).astype(np.uint8))
        im = im.resize((im.width * f, im.height * f), Image.Resampling.NEAREST)
        d, q = ImageDraw.Draw(im), [(float(x) * f, float(y) * f) for x, y in p]
        for i in range(len(q)):
            j = (i + 1) % len(q)
            d.line([q[i], q[j]], fill=(0, 140, 60) if straight[i] and straight[j] else (40, 70, 230), width=4 if straight[i] and straight[j] else 2)
        mid = (x0 + bw / 2) * f, (y0 + bh / 2) * f
        for n, i in enumerate(corners):
            d.ellipse((q[i][0] - 6, q[i][1] - 6, q[i][0] + 6, q[i][1] + 6), outline=(225, 30, 30), width=2)
            away = math.hypot(q[i][0] - mid[0], q[i][1] - mid[1]) or 1.0  # the number stands outside its corner
            d.text((q[i][0] + 15 * (q[i][0] - mid[0]) / away - 5, q[i][1] + 15 * (q[i][1] - mid[1]) / away - 8), str(n), fill=(170, 0, 0), font=_font())
        d.text((4, 2), f"outline blue, straight runs green ({numbers['straight']:.0%}), corners red, numbered as points ({len(corners)})",
               fill=(0, 0, 0), font=_font())
        res['outline_png'] = _save(im, Path(out) / 'outline.png')
        res['grid_png'] = _grid(ref, res['bbox'], Path(out) / 'grid.png')
        res['cut_png'] = _cut_png(c, Path(out) / 'cut.png')
    return res


def _grid(ref, box, path):
    """The subject enlarged under a grid over its bbox, a line each tenth, labelled as the fractions every result here uses
    (x from the left, y from the top): for reading where a point lies."""
    im = Image.fromarray(_over_white(np.asarray(_open(ref)[0], dtype=np.float64)).astype(np.uint8))
    x0, y0, x1, y1 = box
    long, short = max(x1 - x0, y1 - y0), max(1, min(x1 - x0, y1 - y0))
    k = min(2300 / long, max(840 / long, 280 / short))  # a tenth of the short side is 28 px or more: its labels are 16 px tall
    edge = round(34 / k) + 2
    canvas = Image.new('RGB', (x1 - x0 + 2 * edge, y1 - y0 + 2 * edge), (255, 255, 255))
    canvas.paste(im, (edge - x0, edge - y0))
    canvas = canvas.resize((round(canvas.width * k), round(canvas.height * k)), Image.Resampling.BICUBIC if k > 1 else Image.Resampling.BOX)
    d = ImageDraw.Draw(canvas, 'RGBA')
    left, top, w, h = edge * k, edge * k, (x1 - x0) * k, (y1 - y0) * k
    for i in range(11):
        strong = i in (0, 5, 10)
        for a, b in (((left + w * i / 10, top), (left + w * i / 10, top + h)), ((left, top + h * i / 10), (left + w, top + h * i / 10))):
            d.line([a, b], fill=(0, 0, 0, 130 if strong else 70), width=3)   # dark under light: seen on any colour
            d.line([a, b], fill=(255, 255, 255, 230 if strong else 150), width=1)
        label = f'{i / 10:.1f}'
        for at in ((left + w * i / 10 - 9, top - 20), (left + w * i / 10 - 9, top + h + 4), (left - 27, top + h * i / 10 - 8), (left + w + 5, top + h * i / 10 - 8)):
            d.rectangle((at[0] - 2, at[1] - 1, at[0] + 22, at[1] + 16), fill=(255, 255, 255, 215))
            d.text(at, label, fill=(0, 0, 0, 255), font=_font())
    return _save(canvas, path)


def _step(lab):
    """The largest colour step from each pixel to one of its 4 neighbours (OKLab distance)."""
    out = np.zeros(lab.shape[:2], np.float32)
    dv, dh = np.sqrt(((lab[1:] - lab[:-1]) ** 2).sum(2)), np.sqrt(((lab[:, 1:] - lab[:, :-1]) ** 2).sum(2))
    out[1:] = dv
    out[:-1] = np.maximum(out[:-1], dv)
    out[:, 1:] = np.maximum(out[:, 1:], dh)
    out[:, :-1] = np.maximum(out[:, :-1], dh)
    return out


def _nearest(x, c):
    d = np.stack([((x - cj.astype(np.float32)) ** 2).sum(-1) for cj in c])
    return d.argmin(0), np.sqrt(d.min(0))


def _kmeans(x, k, rounds=25):
    """Cluster centres by k-means, seeded by k-means++ from a fixed seed: the same pixels give the same colours."""
    rng = np.random.default_rng(0)
    c = [x[int(rng.random() * len(x))]]
    d = ((x - c[0]) ** 2).sum(1).astype(np.float64)
    while len(c) < k and d.sum() > 0:
        c.append(x[min(len(x) - 1, int(np.searchsorted(np.cumsum(d), rng.random() * d.sum())))])
        d = np.minimum(d, ((x - c[-1]) ** 2).sum(1))
    c = np.array(c, np.float64)
    for _ in range(rounds):
        idx = _nearest(x, c)[0]
        new = np.array([x[idx == j].mean(0) if (idx == j).any() else c[j] for j in range(len(c))])
        if np.abs(new - c).max() < 1e-4:
            break
        c = new
    return c


def _merge(c, w, near, most):
    """Join the closest pair of colours until none lie within `near` and at most `most` are left: (centres, weights, and
    for each centre the indices of the colours it was made from)."""
    c, w, made = [np.array(v, np.float64) for v in c], [float(v) for v in w], [[i] for i in range(len(c))]

    def apart(a, b):  # the darker two tones are, the less a step of lightness between them shows
        return math.hypot((a[0] - b[0]) * min(1.0, a[0] + b[0]), a[1] - b[1], a[2] - b[2])

    while len(c) > 1:
        d = np.array([[apart(a, b) if i < j else np.inf for j, b in enumerate(c)] for i, a in enumerate(c)])
        i, j = np.unravel_index(d.argmin(), d.shape)
        if d[i, j] >= near and len(c) <= most:
            break
        if d[i, j] < near:  # one colour seen twice: its mean. Two real colours over the limit: the larger stands for both
            c[i] = (c[i] * w[i] + c[j] * w[j]) / max(w[i] + w[j], 1e-9)
        elif w[j] > w[i]:
            c[i] = c[j]
        w[i] += w[j]
        made[i] += made[j]
        del c[j], w[j], made[j]
    return np.array(c), np.array(w), made


def _assign(lab, m, c):
    """Each subject pixel given to the nearest of the colours c: (an image of their indices with -1 outside, their shares)."""
    idx = _nearest(lab[m], c)[0]
    img = np.full(m.shape, -1, np.int16)
    img[m] = idx
    return img, np.bincount(idx, minlength=len(c)) / max(1, len(idx))


def _colours(lab, m, k, near=0.04):
    """The subject's main colours, largest share first: OKLab centres, each exactly the colour its hex names (so rows read
    back from a file are the same rows), and for each the tones merged into it as [(hex, share of the subject)], largest
    first. The same pixels give the same colours: the clustering is seeded from a fixed number."""
    inner = _shrink(m, True)
    flat = inner & (_step(lab) <= 0.02)  # blended edge pixels would add in-between colours
    x = lab[flat if flat.sum() >= 0.2 * m.sum() else inner if inner.any() else m]
    x = x[::max(1, len(x) // 30000)]
    tone = _kmeans(x, min(len(x), max(2 * k, 10)))
    c, _, first = _merge(tone, np.bincount(_nearest(x, tone)[0], minlength=len(tone)), near, len(tone))
    px = lab[m]
    dark = px[:, 0] < c[:, 0].min() - 0.08
    if dark.mean() >= 0.008:  # a line darker than every flat area: outlines are too thin to hold flat pixels
        tone, c, first = np.vstack([tone, np.median(px[dark], axis=0)]), np.vstack([c, np.median(px[dark], axis=0)]), first + [[len(tone)]]
    part = np.bincount(_nearest(px, c)[0], minlength=len(c)) / len(px)
    keep = np.nonzero(part >= min(0.005, part.max()))[0]
    c, _, made = _merge(c[keep], part[keep], near, k)
    c = _oklab(_rgb(c))
    order = np.argsort(-np.bincount(_nearest(px, c)[0], minlength=len(c)), kind='stable')
    size = np.bincount(_nearest(px, tone)[0], minlength=len(tone)) / len(px)
    tones = [sorted(((_hex(tone[t]), float(size[t])) for j in made[i] for t in first[keep[j]]), key=lambda v: -v[1]) for i in order]
    return c[order], tones


def _fit(im, box):
    """Scale an image to fit inside box = (w, h), keeping its shape; a small one is enlarged in whole pixels."""
    s = min(box[0] / im.width, box[1] / im.height)
    size = (max(1, round(im.width * s)), max(1, round(im.height * s)))
    return im.resize(size, Image.Resampling.NEAREST if s > 1 else Image.Resampling.BOX)


def _read(c, k=6, near=0.04, rows=None):
    """The colours of a cut image as palette lists them, unrounded: a namespace of cols (OKLab: the n main colours, largest
    first, then the accents), ids, share, idx (an image of their indices, -1 outside), where, shade (the index of the colour
    each is a shade of), line, tones, spots (each accent's places), soft and what style is built from. The same picture, cut,
    k and near give the same rows in every run and under every command: nothing here is random and nothing reads a render.
    rows: a palette result whose main colours, shades, outline and shading stand, instead of the ones found here; of the
    accents found, those it lists are kept."""
    x0, y0, x1, y1 = c.box
    bw, bh, m = x1 - x0, y1 - y0, c.m
    lin = _linear(c.rgba[..., :3])
    lab = _lab(lin)
    if rows is None:
        main, tones = _colours(lab, m, max(1, int(k)), near)
    else:
        main = _oklab(np.array([_unhex(v['hex']) for v in rows['colours']]))
        tones, near = [[] for _ in main], float(rows.get('near', 100 * near)) / 100
    n = len(main)
    idx = _assign(lab, m, main)[0]
    said = None if rows is None else rows.get('style', {}).get('shading')  # the file's word on how the picture is shaded
    soft = mean = calm = None
    if said is None:
        mean = _box(np.where(m[..., None], lab, 0)) / np.maximum(_box(m.astype(np.float32)), 1)[..., None]
        calm = _shrink(m, True, 2) & ~_grow(_step(lab) > 0.06, True)  # away from the silhouette and from hard steps
        calm = calm if calm.sum() >= 0.05 * m.sum() else m
        soft = float((np.sqrt(((mean[calm] - main[idx[calm]]) ** 2).sum(1)) > 0.012).mean())
    lit = soft >= 0.15 if said is None else said == 'soft'
    # accents: spots of a colour the list has no entry for. On lit art a shade or a highlight of a listed colour is none,
    # and a spot of another hue is one though it is shaded itself (an eye is a shaded ball); a blend between two colours is a
    # line a pixel or two wide and no spot
    odd = np.zeros(m.shape, bool)
    if rows is not None and not rows.get('accents'):
        pass  # the file lists none: there is none to find again
    elif lit:
        odd[m] = np.min([_shadow(lab[m], lin[m], _linear(_rgb(v)), True)[0] for v in main], axis=0) > 0.04
        odd = _grow(_shrink(odd, True), True) & odd
    else:
        odd[m] = _nearest(lab[m], main)[1] > 0.08
        odd &= _step(lab) <= 0.02
    al, an = _label(odd, True)
    size, spots, floor = np.bincount(al.ravel(), minlength=an + 1), [], max(6, 0.0002 * m.sum())
    for i in np.argsort(-size[1:], kind='stable')[:12] + 1 if an else ():
        if size[i] < floor:
            break
        sy, sx = np.nonzero(al == i)
        seen = _oklab(_rgb(np.median(lab[sy, sx], axis=0)))
        at = [(sx.mean() + 0.5 - x0) / bw, (sy.mean() + 0.5 - y0) / bh]
        old = next((s for s in spots if np.linalg.norm(s['lab'] - seen) < near), None)
        if old is not None:  # the same colour again: the other eye
            old['places'].append(at)
            old['parts'].append(i)
        elif len(spots) < 4:
            spots.append({'lab': seen, 'places': [at], 'parts': [i]})
    ids = list(range(n + len(spots)))
    if rows is not None:
        ids = [v.get('id', i) for i, v in enumerate(rows['colours'])]
        listed = {str(v['hex']).lower(): v.get('id', n + j) for j, v in enumerate(rows.get('accents', []))}
        spots = [s for s in spots if _hex(s['lab']) in listed]
        ids += [listed[_hex(s['lab'])] for s in spots]
    cols = np.vstack([main] + [s['lab'][None] for s in spots]).astype(np.float32)
    if lit:  # an accent is its spots: among graded tones its colour as one more centre would draw in pixels from every row
        for j, s in enumerate(spots):
            idx[np.isin(al, s['parts'])] = n + j
    elif spots:  # among flat tones it is a colour like the others: its thin lines and its edges go with it
        idx = _assign(lab, m, cols)[0]
    N = len(cols)
    share = np.bincount(idx[m], minlength=N) / max(1, int(m.sum()))
    L, chroma, hue = cols[:, 0], np.hypot(cols[:, 1], cols[:, 2]), np.degrees(np.arctan2(cols[:, 2], cols[:, 1]))
    ys, xs = np.nonzero(m)
    own = idx[ys, xs]
    count = np.maximum(np.bincount(own, minlength=N), 1)
    where = np.stack([(np.bincount(own, xs, N) / count - x0 + 0.5) / bw, (np.bincount(own, ys, N) / count - y0 + 0.5) / bh], 1)
    out = SimpleNamespace(n=n, cols=cols, ids=ids, share=share, idx=idx, where=where, tones=tones, spots=spots, soft=soft, lab=lab,
                          mean=mean, calm=calm)
    if rows is not None:  # the file says which rows are shades and lines: it may have been corrected by hand
        at = {v: i for i, v in enumerate(ids[:n])}
        out.shade = [at.get(v.get('shade_of')) for v in rows['colours']] + [None] * len(spots)
        out.line = np.array([bool(v.get('outline')) for v in rows['colours']] + [False] * len(spots))
        out.cover, out.width = 0.0, rows.get('style', {}).get('outline_width', 0.0) * bh / 100
        out.shades = sum(1 for j in range(n) if out.shade[j] is not None and share[j] >= 0.015)
        out.shading = said or ('soft' if soft >= 0.15 else 'cel' if out.shades else 'flat')
        return out
    a = np.where(idx < 0, N, idx).astype(np.int64)  # N stands for outside
    pair = sum(np.bincount((u * (N + 1) + v).ravel(), minlength=(N + 1) ** 2) for u, v in ((a[1:], a[:-1]), (a[:, 1:], a[:, :-1]))).reshape(N + 1, N + 1)
    pair = pair + pair.T
    np.fill_diagonal(pair, 0)
    border = pair[:N].sum(1)  # each colour's boundary length, the silhouette included
    inside = _dist(~m)  # how deep each pixel lies in the subject
    line, width, cover = np.zeros(N, bool), 0.0, 0.0
    for i in range(n):  # an outline: dark against the rest, thin, and most of the silhouette's edge
        rest = np.delete(np.arange(n), i)
        if n > 1 and L[i] <= 0.45 and L[i] <= (L[rest] * share[rest]).sum() / max(share[rest].sum(), 1e-9) - 0.15:
            mine = idx == i
            depth = _dist(~mine)[mine]
            w = max(1.0, 4 * float(depth.mean()) - 2)  # a line w px wide is (w + 2) / 4 deep on average
            band = m & (inside >= w / 4) & (inside <= max(1.5, 0.75 * w))  # the middle half of such a line, clear of its blended edge
            along = float(mine[band].mean()) if band.any() else 0.0
            line[i] = np.median(depth) <= max(1.5, 0.008 * bh) and along >= 0.6  # the dark side of a lit render reaches 0.4 of it
            width, cover = (max(width, w), max(cover, along)) if line[i] else (width, cover)
    shade = [None] * N
    for j in range(n):  # a shade: darker than a colour of its hue that it borders, and not much larger than it
        for i in range(n):
            if i == j or line[i] or line[j] or not 0.04 <= L[i] - L[j] <= 0.35:
                continue
            ray = math.hypot(*(cols[i][1:] / max(L[i], 0.05) - cols[j][1:] / max(L[j], 0.05)))  # less light scales L, a and b alike
            alike = abs((hue[i] - hue[j] + 180) % 360 - 180) <= 30 if min(chroma[i], chroma[j]) >= 0.03 else ray <= 0.07
            if alike and pair[i, j] >= 0.15 * min(border[i], border[j]) and share[i] >= 0.4 * share[j] and (shade[j] is None or share[i] > share[shade[j]]):
                shade[j] = i
    if soft < 0.15:
        # where no tone is soft, light shows as a form's shadow: along the silhouette or the drawn outline, and on from there
        # across the paints it falls over. A darker tone that touches none of these (a ring round a mouth, an iris, a spot)
        # is a marking, and built as a shade it would be lost
        runs, more = np.append(line, True), True  # what a shadow may run along: the outline rows and the outside, then the shades
        while more:
            more = False
            for j in range(n):
                if shade[j] is not None and not runs[j] and pair[j][runs].sum() >= 0.15 * border[j]:
                    runs[j] = more = True
        shade = [i if runs[j] else None for j, i in enumerate(shade)]
    out.shade, out.line, out.cover, out.width = shade, line, cover, width
    out.shades = sum(1 for j in range(n) if shade[j] is not None and share[j] >= 0.015)
    out.shading = 'soft' if soft >= 0.15 else 'cel' if out.shades else 'flat'
    return out


def _listing(c, r):
    """What palette prints of _read's colours: {'colours', 'accents', 'style'}. compare scores against these rows, read back
    from palette's file or made here the same way."""
    x0, y0, x1, y1 = c.box
    m, lab, n = c.m, r.lab, r.n

    def tones(t):  # the tones a row was merged from, when more than one is worth a name: 1% of the subject and 2 apart
        kept = []
        for h, s in t:
            if s >= 0.01 and len(kept) < 3 and all(np.linalg.norm(_oklab(_unhex(h)) - _oklab(_unhex(v[0]))) >= 0.02 for v in kept):
                kept.append([h, _r(s)])
        return {'tones': kept} if len(kept) > 1 else {}

    colours = [{'id': r.ids[i], 'hex': _hex(r.cols[i]), 'share': _r(r.share[i]), 'where': _r(r.where[i], 2),
                'shade_of': None if r.shade[i] is None else r.ids[r.shade[i]], 'outline': bool(r.line[i]), **tones(r.tones[i])} for i in range(n)]
    accents = [{'id': r.ids[n + j], 'hex': _hex(s['lab']), 'share': _r(r.share[n + j], 4), 'where': _r(s['places'][0], 2),
                **({'places': _r(s['places'][:4], 2)} if len(s['places']) > 1 else {})} for j, s in enumerate(r.spots)]
    px = c.rgba[..., :3][m]
    white = m & (lab[..., 0] >= 0.92) & (np.hypot(lab[..., 1], lab[..., 2]) <= 0.05)
    wl, wn = _label(white, True)
    sizes, edge = np.bincount(wl.ravel(), minlength=wn + 1), np.zeros(wn + 1, bool)
    edge[wl[_grow(~m, True) & white]] = True  # white that reaches the silhouette is a marking, not a spot inside a colour
    style = {'outlined': r.cover >= 0.6, 'outline_cover': _r(r.cover, 2),
             'outline_width': _r(100 * max(r.width, 1.0) / (y1 - y0) if r.line.any() else 0.0, 2),
             'shading': r.shading, 'soft_share': _r(r.soft, 2), 'shade_colours': r.shades,
             'texture_noise': _r(100 * math.sqrt(float(((lab[..., 0] - r.mean[..., 0])[r.calm] ** 2).mean())), 2),
             'saturation': _r(((px.max(1) - px.min(1)) / np.maximum(px.max(1), 1e-6)).mean()), 'value': _r(px.max(1).mean() / 255),
             'gloss_spots': int(((sizes[1:] >= 3) & (sizes[1:] <= 0.01 * m.sum()) & ~edge[1:]).sum())}
    return {'colours': colours, 'accents': accents, 'style': style}


def _boxed(c, box):
    """The cut held to a part of its bbox: box = (x0, y0, x1, y1) in fractions of it. Places are still told in fractions of
    the whole bbox."""
    try:
        fx0, fy0, fx1, fy1 = (float(v) for v in box)
    except (TypeError, ValueError):
        raise ValueError('--box is x0,y0,x1,y1 in fractions of the bbox (x from the left, y from the top)') from None
    x0, y0, x1, y1 = c.box
    keep = np.zeros(c.m.shape, bool)
    keep[max(0, round(y0 + fy0 * (y1 - y0))):round(y0 + fy1 * (y1 - y0)), max(0, round(x0 + fx0 * (x1 - x0))):round(x0 + fx1 * (x1 - x0))] = True
    part = c.m & keep
    if part.sum() < 16:
        raise ValueError(f'--box {fx0},{fy0},{fx1},{fy1} holds almost nothing of the subject')
    return SimpleNamespace(**{**vars(c), 'm': part})


def palette(ref, out=None, mask=None, k=6, bg='auto', tol=None, holes='auto', shadow='auto', near=4.0, box=None):
    """The subject's colours and style hints, each colour under the id compare scores it by. `out`/palette.png shows the
    swatches beside the subject and its posterised copy; `out`/palette.json holds this result, for compare's rows=.
    k: the most main colours listed. near: tones closer than this (delta E, OKLab x 100) are listed as one colour.
    box: (x0, y0, x1, y1) in fractions of the bbox reads the colours of that part alone (an eye, a marking, a wing)."""
    if not 0.5 <= float(near) <= 20:
        raise ValueError('--near is the delta E under which two tones are one colour, 0.5 to 20')
    c = _cut(ref, mask, bg, tol, holes, shadow)
    x0, y0, x1, y1 = c.box
    if box is not None:
        c = _boxed(c, box)
    r = _read(c, k, float(near) / 100)
    res = {'size': list(c.size), 'k': max(1, int(k)), 'near': float(near), **({'box': _r([float(v) for v in box], 3)} if box is not None else {}),
           **_listing(c, r), 'cut': c.info}
    if out:
        poster = np.full(c.m.shape + (3,), 236, np.uint8)
        poster[c.m] = _rgb(r.cols)[r.idx[c.m]]
        shown = np.where(c.m[..., None], c.rgba[..., :3], 236).astype(np.uint8)
        a, b = (_fit(Image.fromarray(v[y0:y1, x0:x1]), (330, 520)) for v in (shown, poster))
        row, rows = 36, res['colours'] + res['accents']
        sheet = Image.new('RGB', (330 + a.width + b.width + 30, max(a.height, len(rows) * row) + 20), (250, 250, 250))
        d = ImageDraw.Draw(sheet)
        for i, col in enumerate(rows):
            d.rectangle((10, 10 + i * row, 58, 10 + i * row + row - 6), fill=col['hex'], outline=(0, 0, 0))
            note = ' outline' if col.get('outline') else f" shade of {col['shade_of']}" if col.get('shade_of') is not None else ''
            name = f"{col['id']}  {col['hex']}  {col['share']:.1%}{note}" if i < r.n else f"{col['id']}  {col['hex']}  {col['share']:.2%} accent"
            d.text((66, 16 + i * row), name, fill=(0, 0, 0), font=_font(15))
        sheet.paste(a, (330, 10))
        sheet.paste(b, (340 + a.width, 10))
        res['palette_png'] = _save(sheet, Path(out) / 'palette.png')
        res['palette_json'] = str(Path(out) / 'palette.json')
        Path(res['palette_json']).write_text(json.dumps(res), encoding='utf-8')
    return res


def _cell(cx, cy):
    """The third of the bbox a point (in bbox fractions) lies in; a point outside counts with the nearest."""
    return GRID[min(2, max(0, int(cy * 3))) * 3 + min(2, max(0, int(cx * 3)))]


def _scale(m, size):
    """A bool image resized to (w, h)."""
    return np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((max(1, size[0]), max(1, size[1])), Image.Resampling.BILINEAR)) >= 128


def _slide(a, b):
    """The shift of b over a with the best IoU, every shift tried at once by FFT correlation: (iou, dx, dy) of b's corner from a's."""
    s = [a.shape[i] + b.shape[i] - 1 for i in (0, 1)]
    for i in (0, 1):  # a transform is many times faster at a length whose only factors are 2, 3 and 5
        while math.gcd(s[i], 2 ** 20 * 3 ** 12 * 5 ** 8) != s[i]:
            s[i] += 1
    both = np.rint(np.fft.irfft2(np.fft.rfft2(a, s) * np.conj(np.fft.rfft2(b, s)), s))
    iou = both / np.maximum(a.sum() + b.sum() - both, 1)
    dy, dx = divmod(int(iou.argmax()), s[1])
    return float(iou[dy, dx]), dx if dx < a.shape[1] else dx - s[1], dy if dy < a.shape[0] else dy - s[0]


def _given(rows, c):
    """The palette result handed to compare as its rows: a dict as palette returns it, or the path of the palette.json that
    palette --out wrote. Checked for what scoring needs, and for having been measured on this picture."""
    if rows is None:
        return None
    if not isinstance(rows, dict):
        try:
            rows = json.loads(Path(rows).read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc:
            raise ValueError(f'--rows: cannot read {rows} as a palette result: {exc}') from None
    cols = rows.get('colours') if isinstance(rows, dict) else None
    if not isinstance(cols, list) or not cols or not all(isinstance(v, dict) and 'hex' in v for v in cols):
        raise ValueError("--rows: a palette result is needed, {'colours': [{'hex': '#RRGGBB', ...}, ...], ...}, as palette --out DIR "
                         'writes to DIR/palette.json')
    if 'box' in rows:
        raise ValueError('--rows: these rows were measured on a part of the picture (palette --box): they cannot score the whole of it')
    if rows.get('size') and list(rows['size']) != list(c.size):
        raise ValueError(f"--rows: these rows were measured on a picture of {rows['size'][0]}x{rows['size'][1]}, and this reference is "
                         f'{c.size[0]}x{c.size[1]}')
    return rows


def _ring(r):
    """The places looked at round a pixel for a marking that sits up to r px off: itself, then 8 at r and 8 at r / 2."""
    out = [(0, 0)]
    for k in (r, max(1, r // 2)):
        d = max(1, round(k * 0.7071))
        out += [(k, 0), (-k, 0), (0, k), (0, -k), (d, d), (d, -d), (-d, d), (-d, -d)]
    return list(dict.fromkeys(out))


def _thick(m, most):
    """How wide the shape m is at each of its pixels: the diameter, in pixels, of the widest disc that fits in m and covers
    the pixel (its radius in whole pixels, tried in steps an eighth apart); `most` where it is that wide or wider, 0 outside.
    A limb reads its own width all the way across it, wherever it lies."""
    d = _dist(~np.pad(m, 1))[1:-1, 1:-1]
    radii, t = [], 1.0
    while t <= most / 2:
        if not radii or round(t) > radii[-1]:
            radii.append(round(t))
        t *= 1.12
    out, left = np.zeros(m.shape, np.float32), m.copy()
    for t in radii[::-1]:
        cov = d >= t
        if t > 24:  # a wide disc is cheaper as one distance pass than as that many steps of growth
            cov = _dist(cov) <= t - 1 if cov.any() else cov
        else:
            for i in range(t - 1):
                cov = _grow(cov, i % 2 == 0)  # by 8 neighbours and by 4 in turn: an octagon, near enough a disc
        cov &= left
        out[cov] = most if t == radii[-1] else 2 * t - 1
        left &= ~cov
    return out


def _thin(ra, rb, at, slack):
    """compare's 'thin': whether the render's thin parts are as wide as the reference's. A limb at two thirds of its drawn
    width moves the IoU, the blobs and the outline distances very little (its missing rind is a pixel or two wide), so its
    width is read by itself. Thin is what an opening of the reference by 0.35 of its body's half-width removes (limbs, tails,
    ears, fingers); at each of those pixels the reference's width (_thick) is held against the render's, each taken as the
    widest found within `slack` px, so a limb that sits a little off still meets its own width."""
    xa, ya, rw, rh = at
    area = int(ra.sum())
    da = _dist(~np.pad(ra, 1))[1:-1, 1:-1]
    r = max(2.0, 0.35 * float(da.max()))
    thin = ra & ~(_dist(da > r) <= r + 1)
    out = {'under': _r(200 * r / rh, 1), 'share': _r(thin.sum() / area), 'width': None, 'parts': [], 'note': None}
    if thin.sum() < 0.01 * area:
        return out
    wa, wb = _maxf(_thick(ra, 2 * r), slack), _maxf(_thick(rb, 2 * r), slack)
    seen = thin & (wb > 0)  # where the render has nothing near, the part is missing, which the blobs say
    if not seen.any():
        return out
    ratio = np.where(seen, wb / np.maximum(wa, 1e-6), 1.0)
    out['width'] = _r(np.median(ratio[seen]), 2)
    # widths come in steps of 2 px: on a limb a few pixels wide one step is a third of it, so it takes two to tell
    for what, sel in (('thinner', seen & (ratio < 0.75) & (wa - wb >= 4)), ('thicker', seen & (ratio > 1.35) & (wb - wa >= 4))):
        lab, n = _label(sel, True)
        sizes = np.bincount(lab.ravel(), minlength=n + 1)
        for i in np.argsort(-sizes[1:], kind='stable')[:3] + 1 if n else ():
            if sizes[i] < 0.004 * area:
                break
            ys, xs = np.nonzero(lab == i)
            out['parts'].append({'what': what, 'x': _r((xs.mean() + 0.5 - xa) / rw, 2), 'y': _r((ys.mean() + 0.5 - ya) / rh, 2),
                                 'area': _r(sizes[i] / area), 'ref': _r(100 * np.median(wa[ys, xs]) / rh, 1),
                                 'render': _r(100 * np.median(wb[ys, xs]) / rh, 1), 'ratio': _r(np.median(ratio[ys, xs]), 2)})
    def weight(p):  # how much it matters: its area by how far off its width is
        return p['area'] * abs(math.log(max(p['ratio'], 0.05)))

    out['parts'] = sorted(out['parts'], key=lambda p: -weight(p))[:3]
    worst = out['parts'][0] if out['parts'] and weight(out['parts'][0]) >= 0.004 else None  # 1% of the reference at two thirds
    if worst:
        out['note'] = (f"a thin part is built too {'thin' if worst['what'] == 'thinner' else 'thick'}: at ({worst['x']}, {worst['y']}) "
                       f"of the bbox the render is {worst['render']} percent of the bbox height wide where the reference is "
                       f"{worst['ref']} ({worst['ratio']} of its width, over {worst['area']:.1%} of its area)")
    return out


def _score(A, rows, light, paint, ra, rb, ca, cb, inside, at):
    """compare's colours: each row of the reference (palette's, read from `rows` or measured here the same way) judged
    against the unlit render laid over it: (the 'palette' block, what rows.png draws).
    A reference pixel is explained when the model shows its row's colour (within LIMIT of it there, or as a patch within
    SLACK of there, or the pixel's very colour), or, where the pixel may be light, a colour it can be the shadow of: the
    model's colour there or within SLACK, with DIM to all of its light, within SHADE of the pixel (_shadow). A pixel may be
    light when its row is a shade (palette's shade_of), or, on art with soft tones, when it strays from its row's colour by
    more than LIMIT (a cast shadow lying over a paint); never on flat art, nor in a row named in `paint`. A row passes when
    PASS of its pixels are explained: 'pass' by its own colour alone, 'shade' when it takes the shadows; it fails below
    that, or when one patch of it over PATCH of the reference's area stays unexplained."""
    xa, ya, rw, rh = at
    read = _read(A, rows=rows)
    n, N, ids, shading = read.n, len(read.cols), read.ids, read.shading
    for flag, named in (('--light', light), ('--paint', paint)):
        for v in named:
            if v not in ids:
                raise ValueError(f'{flag} names rows by id, and {v!r} is none of {ids}')
    x0, y0, x1, y1 = A.box
    ia = np.full(ra.shape, -1, np.int16)  # the reference's rows carried onto the comparison's canvas
    part = Image.fromarray((read.idx[y0:y1, x0:x1] + 1).astype(np.uint8)).resize((rw, rh), Image.Resampling.NEAREST)
    ia[ya:ya + rh, xa:xa + rw] = np.asarray(part).astype(np.int16) - 1
    na, nb = _linear(ca), _linear(cb)
    la, lb = _lab(na), _lab(nb)
    r = max(1, round(SLACK * math.sqrt(rw * rh)))
    kind = np.zeros(ra.shape, np.uint8)  # 1: the model shows the row's own colour; 2: a colour the pixel can be the shadow of
    may = np.zeros(ra.shape, bool)  # the pixels that may be light
    shown = []  # where the render shows each row's colour
    for i in range(N):
        mine = ia == i
        there = (np.linalg.norm(lb - read.cols[i], axis=2) <= LIMIT) & rb
        shown.append(there)
        # a blended edge between two paints holds every colour between them, a pixel wide: only a patch counts from afar
        kind[mine & (there | _grow(_shrink(there, True), True, r + 1))] = 1
        if shading == 'flat' or ids[i] in paint:
            continue
        if read.shade[i] is not None:
            may |= mine
        elif shading == 'soft':
            may |= mine & (np.linalg.norm(la - read.cols[i], axis=2) > LIMIT)
    kind[(kind == 0) & (np.linalg.norm(la - lb, axis=2) <= LIMIT)] = 1
    lit = np.zeros(ra.shape + (3,), np.float32)  # the colour each shadow pixel is the shadow of
    ys, xs = np.nonzero(may & inside & (kind == 0))
    if len(ys):
        pa, pn, done = la[ys, xs], na[ys, xs], np.zeros(len(ys), bool)
        for oy, ox in _ring(r):
            y2, x2 = np.clip(ys + oy, 0, ra.shape[0] - 1), np.clip(xs + ox, 0, ra.shape[1] - 1)
            d, s = _shadow(pa, pn, nb[y2, x2])
            hit = ~done & rb[y2, x2] & (y2 == ys + oy) & (x2 == xs + ox) & (s >= DIM) & (s < 1) & (d <= SHADE)
            kind[ys[hit], xs[hit]] = 2
            lit[ys[hit], xs[hit]] = lb[y2[hit], x2[hit]]
            done |= hit
    p = np.pad(ia, 1, constant_values=-2)
    core = (p[:-2, 1:-1] == ia) & (p[2:, 1:-1] == ia) & (p[1:-1, :-2] == ia) & (p[1:-1, 2:] == ia)  # clear of the row's own edge
    deep = _dist(~ra) if read.line.any() else None
    pb = _colours(lb, inside, 6)[0]  # the render's own colours, for nearest and share_diff
    sb = _assign(lb, inside, pb)[1]
    area, out, counted = int(ra.sum()), [], np.zeros(ra.shape, bool)
    for i in range(N):
        col, mine = read.cols[i], inside & (ia == i)
        # an outline's own band is line work, which no model shows: what the row holds beyond it (an eye of the line's colour)
        # is judged, when that is a tenth of it or more. And where the picture blends two colours a pixel belongs to neither
        sel = mine & (deep > 1.5 * read.width * rw / max(1, x1 - x0) + 2) if read.line[i] else mine
        if read.line[i] and sel.sum() < 0.1 * mine.sum():
            sel = np.zeros(ra.shape, bool)
        if (sel & core).sum() >= 0.3 * sel.sum():
            sel = sel & core
        count = int(sel.sum())
        d = np.linalg.norm(pb - col, axis=1)
        j = int(d.argmin())
        row = {'id': ids[i], 'ref': _hex(col), 'share': _r(read.share[i], 3 if i < n else 4), 'where': _cell(*read.where[i]),
               'nearest': _hex(pb[j]), 'delta_e': _r(100 * d[j], 1), 'share_diff': _r(sb[j] - mine.sum() / max(1, int(inside.sum()))),
               'there': None, 'there_delta_e': None, 'tint_delta_e': None, 'own': None, 'shadow': None, 'verdict': 'unseen', 'why': 'hidden'}
        if i >= n:
            row['accent'] = True
        out.append(row)
        if mine.any():
            ys, xs = np.nonzero(mine)
            there = lb[ys, xs].mean(0)  # what the render shows where the reference has this colour
            # and that brought to the row's brightness: near the row's colour when only the light differs
            back = _linear(_rgb(there))
            same = _lab(back * min(27.0, max(1 / 27, float(_linear(_rgb(col)) @ LUMA) / max(float(back @ LUMA), 1e-6))))
            row.update(where=_cell((xs.mean() + 0.5 - xa) / rw, (ys.mean() + 0.5 - ya) / rh), there=_hex(there),
                       there_delta_e=_r(100 * np.linalg.norm(there - col), 1), tint_delta_e=_r(100 * np.linalg.norm(same - col), 1))
        if ids[i] in light:
            row.update(verdict='light', why='excluded')
            continue
        if count < 12:
            row['why'] = 'outline' if read.line[i] and mine.sum() >= 12 else 'hidden'
            continue
        own, shadow = float((kind[sel] == 1).mean()), float((kind[sel] == 2).mean())
        row.update(own=_r(own, 2), shadow=_r(shadow, 2))
        if shadow >= 0.05:
            row['of'] = _hex(np.median(lit[sel & (kind == 2)], axis=0))
        bad = mine & (kind == 0)
        lab, k = _label(bad, True)
        patch = 0.0
        if k:
            sizes = np.bincount(lab.ravel(), minlength=k + 1)
            sizes[0] = 0
            ys, xs = np.nonzero(lab == sizes.argmax())
            patch = float(sizes.max() / area)
            spot = {'box': _r([(xs.min() - xa) / rw, (ys.min() - ya) / rh, (xs.max() + 1 - xa) / rw, (ys.max() + 1 - ya) / rh], 2),
                    'area': _r(patch), 'shows': _hex(np.median(lb[ys, xs], axis=0))}
        if own + shadow < PASS:
            ys, xs = np.nonzero(sel & (kind == 0))
            d, s = _shadow(lb[ys, xs], nb[ys, xs], na[ys, xs])  # is the model's colour there a shadow of the picture's?
            if ((d <= LIMIT) & (s < 1)).mean() > 0.5:
                why = 'lighter'  # the picture is lighter there than the model's paint: a highlight, a lit face, or too dark a paint
            elif shown[i].sum() < 0.25 * read.share[i] * rb.sum():
                why = 'absent'  # the model shows this colour nowhere, or hardly
            else:
                why = 'place'  # it has the colour, elsewhere: a marking too small or out of place
            row.update(verdict='fail', why=why)
        elif patch > PATCH:
            row.update(verdict='fail', why='patch')
        elif own >= PASS:
            row.update(verdict='pass', why='colour')
        else:
            row.update(verdict='shade', why='shadow')
        if k and (row['verdict'] == 'fail' or patch >= 0.005):
            row['at'] = spot
        if i < n:
            counted |= sel
    judged = [v for v in out[:n] if v['verdict'] in ('pass', 'shade', 'fail')]
    total = max(1, int(counted.sum()))
    block = {'mean_delta_e': _r(100 * np.sqrt(((la - lb)[inside] ** 2).sum(1)).mean(), 1),
             'result': None if not judged else 'fail' if any(v['verdict'] == 'fail' for v in judged) else 'pass',
             'failed': [v['id'] for v in judged if v['verdict'] == 'fail'], 'shade': [v['id'] for v in judged if v['verdict'] == 'shade'],
             'own': _r((kind[counted] == 1).sum() / total), 'shadow': _r((kind[counted] == 2).sum() / total),
             'unexplained': _r((kind[counted] == 0).sum() / total), 'shading': shading, 'slack': _r(100 * r / rh, 1),
             'rows': 'measured' if rows is None else 'given', 'colours': out}
    return block, SimpleNamespace(ia=ia, kind=kind, rows=out)


def _rows_png(path, marks, ra, rb, ca, cb, inside, stack):
    """rows.png: the reference, the render laid over it, and the reference again, dimmed, with every pixel the model does not
    explain painted in its row's mark and every pixel that passed only as a shadow in pale blue; under them each row with
    its mark, its colour and its verdict."""
    rows = marks.rows
    seen = np.where(ra[..., None], ca * 0.3 + 175, 255).astype(np.uint8)
    seen[inside & (marks.kind == 2)] = (170, 200, 240)
    for i in range(len(rows)):
        if rows[i]['verdict'] not in ('light', 'unseen'):
            seen[inside & (marks.ia == i) & (marks.kind == 0)] = MARKS[i % len(MARKS)]
    ims = [_fit(Image.fromarray(v), (1400, 480) if stack else (480, 640))
           for v in (np.where(ra[..., None], ca, 255), np.where(rb[..., None], cb, 255), seen)]
    line = 24
    wide, tall = (ims[0].width + 20, sum(im.height + 26 for im in ims) + 10) if stack else (sum(im.width for im in ims) + 40, ims[0].height + 36)
    sheet = Image.new('RGB', (max(wide, 760), tall + line * (len(rows) + 1)), (250, 250, 250))
    d, x, y = ImageDraw.Draw(sheet), 10, 26
    for im, title in zip(ims, ('reference', 'render, aligned', "not explained, in its row's mark; pale blue passed as shadow")):
        sheet.paste(im, (x, y))
        d.text((x, y - 21), title, fill=(0, 0, 0), font=_font(15))
        x, y = (x, y + im.height + 26) if stack else (x + im.width + 10, y)
    y = sheet.height - line * (len(rows) + 1) + 2
    d.text((10, y), 'mark  colour  id  share   own  shadow   verdict', fill=(0, 0, 0), font=_font(14))
    for i, v in enumerate(rows):
        y += line
        d.rectangle((14, y + 2, 34, y + line - 6), fill=MARKS[i % len(MARKS)])
        d.rectangle((58, y + 2, 98, y + line - 6), fill=v['ref'], outline=(0, 0, 0))
        numbers = '' if v['own'] is None else f"{v['own']:.2f}  {v['shadow']:.2f}"
        where = f"  at {v['at']['box']} the model shows {v['at']['shows']}" if 'at' in v else ''
        text = f"{v['id']}  {v['ref']}  {v['share']:.1%}   {numbers}   {v['verdict']} ({v['why']}){'  accent' if v.get('accent') else ''}{where}"
        d.text((112, y), text, fill=(0, 0, 0), font=_font(14))
    return _save(sheet, path)


def compare(ref, render, out=None, ref_mask=None, align='fit', bg='auto', tol=None, holes='auto', shadow='auto', rows=None, light=(),
            paint=()):
    """Score a render of the model against the reference; `out`/overlay.png shows both and where they differ, diff.png the
    difference under the bbox's grid, and rows.png (colour renders) what the colours did not explain.
    rows: the reference's rows as palette measured them (its result, or the path of the palette.json it wrote), so every
    round is scored against the same rows; without it they are measured here, the same way. light: ids of rows that are
    light and not paint (a highlight, glass over the page): listed, left out of the result. paint: ids of rows that are
    paint whatever they look like (a dark marking of its neighbour's hue): never passed as a shadow."""
    A, B = _cut(ref, ref_mask, bg, tol, holes, shadow), _cut(render)
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = A.box, B.box
    # the reference's bbox is compared at the area of a 512 px square at most: by its long side, a body 7 times longer than
    # tall was compared 71 px tall, and every outline number moved in steps of 0.47
    f = min(1.0, 512 / math.sqrt((ax1 - ax0) * (ay1 - ay0)))
    rw, rh, pad = max(2, round((ax1 - ax0) * f)), max(2, round((ay1 - ay0) * f)), 8
    part_a, part_b = A.m[ay0:ay1, ax0:ax1], B.m[by0:by1, bx0:bx1]
    g = g0 = rh / (by1 - by0)  # one scale for both axes: the bbox heights match
    shift = None  # of the render's bbox corner from the reference's; None centres the two bboxes
    if align == 'none':  # the two frames are the same view: only the frame sizes are matched
        if abs(A.size[0] * B.size[1] - A.size[1] * B.size[0]) > 0.02 * A.size[1] * B.size[0]:
            raise ValueError(f'--align none needs frames of one shape, not {A.size[0]}x{A.size[1]} and {B.size[0]}x{B.size[1]}')
        g = f * A.m.shape[1] / B.m.shape[1]
        shift = round(bx0 * g - ax0 * f), round(by0 * g - ay0 * f)
    elif align == 'fit':  # a part that sticks out (an ear the reference lacks) moves a bbox: slide and rescale to the best overlap
        def spot(a, k, q):  # the render at q times its bbox-matched size, slid over the reference `a`, both k times the comparison size
            return _slide(a, _scale(part_b, (round((bx1 - bx0) * g0 * q * k), round(rh * q * k))))

        k = min(1.0, 128 / max(rw, rh))
        low, full, best = _scale(part_a, (round(rw * k), round(rh * k))), _scale(part_a, (rw, rh)), (-1.0, 1.0)
        for step, tries in ((1.03, range(-12, 13)), (1.01, (-2, -1, 1, 2))):  # 0.70 to 1.43 of the bbox scale, then 1% steps round the best
            for q in sorted((best[1] * step ** i for i in tries), key=lambda q: abs(math.log(q))):
                best = max(best, (spot(low, k, q)[0], q), key=lambda v: v[0])
        plain, tuned = spot(full, 1, 1.0), spot(full, 1, best[1])
        q, (_, *shift) = (best[1], tuned) if tuned[0] > plain[0] + 0.005 else (1.0, plain)  # the bbox scale stands unless another clearly gains
        g = g0 * q
    tw, th = max(2, round((bx1 - bx0) * g)), max(2, round((by1 - by0) * g))
    dx, dy = shift or ((rw - tw) // 2, 0)
    xa, ya = pad + max(0, -dx), pad + max(0, -dy)
    xb, yb = xa + dx, ya + dy
    cw, ch = max(xa + rw, xb + tw) + pad, max(ya + rh, yb + th) + pad

    def lay(c, box, size, at):
        x0, y0, x1, y1 = box
        m, rgb = np.zeros((ch, cw), bool), np.full((ch, cw, 3), 255, np.uint8)
        part = (slice(at[1], at[1] + size[1]), slice(at[0], at[0] + size[0]))
        m[part] = _scale(c.m[y0:y1, x0:x1], size)
        rgb[part] = np.asarray(Image.fromarray(c.rgba[y0:y1, x0:x1].astype(np.uint8)).resize(size, Image.Resampling.BILINEAR))[..., :3]
        return m, rgb

    (ra, ca), (rb, cb) = lay(A, A.box, (rw, rh), (xa, ya)), lay(B, B.box, (tw, th), (xb, yb))
    if not (ra.any() and rb.any()):  # a line under a pixel wide at the comparison size is gone
        raise ValueError(f"the {'render' if ra.any() else 'reference'} is too thin to compare: nothing is left of it at {rw}x{rh}")
    area, both = int(ra.sum()), ra & rb
    yy, xx = np.indices(ra.shape)
    cell = np.clip((yy - ya) * 3 // rh, 0, 2) * 3 + np.clip((xx - xa) * 3 // rw, 0, 2)

    def differ(d):
        share = np.bincount(cell[d], minlength=9) / area
        r = max(1, round(0.01 * rh))
        blob = _grow(_shrink(d, True, r), True, r) & d  # an opening drops the thin rind a slight misfit leaves all round
        for _ in range(2 * r):
            blob = _grow(blob, True) & d
        lab, n = _label(blob, True)
        sizes, blobs = np.bincount(lab.ravel(), minlength=n + 1), []
        for i in np.argsort(-sizes[1:], kind='stable')[:3] + 1 if n else ():
            if sizes[i] >= 0.003 * area:
                ys, xs = np.nonzero(lab == i)
                cx, cy = (xs.mean() + 0.5 - xa) / rw, (ys.mean() + 0.5 - ya) / rh
                blobs.append({'where': _cell(cx, cy), 'area': _r(sizes[i] / area), 'x': _r(cx, 2), 'y': _r(cy, 2),
                              'w': _r((np.ptp(xs) + 1) / rw, 2), 'h': _r((np.ptp(ys) + 1) / rh, 2)})
        return {'total': _r(d.sum() / area), 'grid': {GRID[i]: _r(share[i]) for i in range(9) if share[i] >= 0.002}, 'blobs': blobs}

    def edge(side):
        """How far the render's outline lies outside (+) or inside (-) the reference's on one side of the bbox, at 20
        stations along it, in percent of the bbox height; None where either has nothing at that station, or where the two
        are over 25 apart (another part altogether: a far eye, a raised tail)."""
        across = side in ('top', 'bottom')
        # the stations lie along the bbox's side; across it the whole canvas is read, or a render that sticks out past the
        # reference's bbox would end at it and read 0
        a, b = (m[:, xa:xa + rw] if across else m[ya:ya + rh].T for m in (ra, rb))
        if side in ('bottom', 'right'):
            a, b = a[::-1], b[::-1]
        n, out = a.shape[1], []
        for i in range(20):
            cols = slice(i * n // 20, max(i * n // 20 + 1, (i + 1) * n // 20))
            ha, hb = a[:, cols].any(1), b[:, cols].any(1)
            gap = 100 * (int(ha.argmax()) - int(hb.argmax())) / rh if ha.any() and hb.any() else None
            out.append(None if gap is None or abs(gap) > 25 else _r(gap, 1))
        return out

    def profile(axis):
        lines = [m[ya:ya + rh].sum(1) / rw if axis else m[:, xa:xa + rw].sum(0) / rh for m in (rb, ra)]
        d = _bands(lines[0]) - _bands(lines[1])
        worst = int(np.abs(d).argmax())
        return {'rms': _r(math.sqrt(float((d ** 2).mean()))), 'max': _r(d[worst]), 'at': _r((worst + 0.5) / len(d), 2), 'diff': _r(d, 2)}

    wa, wb = A.m.shape[0] / A.size[1], B.m.shape[0] / B.size[1]  # working pixels to an input pixel
    ea, eb = ra & ~_shrink(ra, False), rb & ~_shrink(rb, False)
    ab, ba = _dist(eb)[ea], _dist(ea)[eb]
    iou = both.sum() / (ra | rb).sum()
    aspect = [(ax1 - ax0) / (ay1 - ay0), (bx1 - bx0) / (by1 - by0)]
    res = {'iou': _r(iou), 'scale': _r(g / f * (B.m.shape[0] / B.size[1]) / (A.m.shape[0] / A.size[1]), 4),
           'align': {'mode': align, 'bbox_scale': _r(g / g0), 'bbox_shift': _r([(dx - (rw - tw) / 2) / rw, dy / rh])},
           'aspect': {'ref': _r(aspect[0]), 'render': _r(aspect[1]), 'ratio': _r(aspect[1] / aspect[0])},
           'missing': differ(ra & ~rb), 'extra': differ(rb & ~ra),
           'outline': {'mean': _r(50 * (ab.mean() + ba.mean()) / rh, 2), 'p95': _r(100 * max(np.percentile(ab, 95), np.percentile(ba, 95)) / rh, 2),
                       'max': _r(100 * max(ab.max(), ba.max()) / rh, 2), 'step': _r(100 / rh, 2)},
           'thin': _thin(ra, rb, (xa, ya, rw, rh), max(1, round(SLACK * math.sqrt(rw * rh)))),
           'width_profile': profile(1), 'height_profile': profile(0), 'edges': {side: edge(side) for side in ('top', 'bottom', 'left', 'right')},
           'palette': None,
           'frame': {'bbox': [round(v / wa) for v in A.box], 'scale': _r(wa * f / (g * wb), 5),
                     'shift': _r([((xa - xb - ax0 * f) / g + bx0) / wb, ((ya - yb - ay0 * f) / g + by0) / wb], 2)},
           'cut': {'ref': {k: A.info[k] for k in ('method', 'warnings')}, 'render': {k: B.info[k] for k in ('method', 'warnings')}}}
    inside, marks = _shrink(both, True), None  # colours are read where both have the subject, clear of either edge
    rows = _given(rows, A)
    if A.colour and B.colour and inside.sum() >= 50:
        res['palette'], marks = _score(A, rows, tuple(light), tuple(paint), ra, rb, ca, cb, inside, (xa, ya, rw, rh))
    if out:
        over = np.full(ra.shape + (3,), 255, np.uint8)
        over[both], over[ra & ~rb], over[rb & ~ra] = BOTH, MISSING, EXTRA
        stack = cw > 1.6 * ch  # a wide subject: three panels side by side left a 7:1 body 45 px tall in each
        if marks is not None:
            res['palette']['rows_png'] = _rows_png(Path(out) / 'rows.png', marks, ra, rb, ca, cb, inside, stack)
        if rb.any() and (cb[rb] > 235).all(-1).mean() > 0.95:  # an outline render is white: shown in grey, or it is white on white
            cb = np.full_like(cb, BOTH)
        ims = [_fit(Image.fromarray(v), (1400, 480) if stack else (480, 640))
               for v in (np.where(ra[..., None], ca, 255), np.where(rb[..., None], cb, 255), over)]
        if stack:
            sheet = Image.new('RGB', (ims[0].width + 20, sum(im.height + 26 for im in ims) + 36), (250, 250, 250))
        else:
            sheet = Image.new('RGB', (sum(im.width for im in ims) + 40, ims[0].height + 62), (250, 250, 250))
        d, x, y = ImageDraw.Draw(sheet), 10, 26
        for im, title in zip(ims, ('reference', 'render, aligned', f'IoU {iou:.2f}')):
            sheet.paste(im, (x, y))
            d.text((x, y - 21), title, fill=(0, 0, 0), font=_font(15))
            x, y = (x, y + im.height + 26) if stack else (x + im.width + 10, y)
        x = 10
        for hue, label in ((BOTH, 'both'), (MISSING, f"missing {res['missing']['total']:.1%}: in the reference only"), (EXTRA, f"extra {res['extra']['total']:.1%}: in the render only")):
            d.rectangle((x, sheet.height - 26, x + 18, sheet.height - 8), fill=hue)
            d.text((x + 24, sheet.height - 26), label, fill=(0, 0, 0), font=_font(15))
            x += 40 + round(d.textlength(label, font=_font(15)))
        res['overlay_png'] = _save(sheet, Path(out) / 'overlay.png')
        # the difference alone, enlarged, under the reference bbox's grid: where an edge is off, read in the fractions
        # every other number here uses
        k = max(1, min(4, round(1400 / max(cw, ch))))
        im = Image.fromarray(over).resize((cw * k, ch * k), Image.Resampling.NEAREST)
        edge_px = 34
        canvas = Image.new('RGB', (im.width + 2 * edge_px, im.height + 2 * edge_px), (255, 255, 255))
        canvas.paste(im, (edge_px, edge_px))
        d = ImageDraw.Draw(canvas, 'RGBA')
        left, top, w, h = edge_px + xa * k, edge_px + ya * k, rw * k, rh * k
        for i in range(11):
            for a, b in (((left + w * i / 10, top), (left + w * i / 10, top + h)), ((left, top + h * i / 10), (left + w, top + h * i / 10))):
                d.line([a, b], fill=(0, 0, 0, 110 if i in (0, 5, 10) else 45), width=1)
            label = f'{i / 10:.1f}'
            if h / 10 >= 18 or i % 5 == 0:
                d.text((2, top + h * i / 10 - 8), label, fill=(0, 0, 0, 255), font=_font())
            if w / 10 >= 28 or i % 5 == 0:
                d.text((left + w * i / 10 - 9, 8), label, fill=(0, 0, 0, 255), font=_font())
        res['diff_png'] = _save(canvas, Path(out) / 'diff.png')
    return res


def _squash(m, h):
    """A cropped silhouette scaled to height h, its shape kept: the share of each pixel it covers."""
    w = min(16 * h, max(1, round(m.shape[1] * h / m.shape[0])))
    return np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255


def _iou(a, b):
    """IoU of two silhouettes of one height, centred on each other, by coverage: a thin leg half a pixel off is half lost."""
    if a.shape[1] < b.shape[1]:
        a, b = b, a
    x = (a.shape[1] - b.shape[1]) // 2
    both = np.minimum(a[:, x:x + b.shape[1]], b).sum()
    return float(both / max(1e-9, a.sum() + b.sum() - both))


def _overlap(target, view, how=False):
    """The best IoU of a silhouette slid over another and rescaled about their matched bbox heights (0.8 to 1.25, then 2.5%
    steps): a part that sticks out, or one the model still lacks, moves a bbox and everything else with it."""
    def at(q, k=1.0):  # the view at q times its size over the target, both at k times theirs
        a = target if k == 1 else _scale(target, (round(target.shape[1] * k), round(target.shape[0] * k)))
        return _slide(a, _scale(view, (round(view.shape[1] * q * k), round(view.shape[0] * q * k))))

    wide = max((0.8, 0.9, 1.0, 1.1, 1.25), key=lambda q: at(q, 0.5)[0])  # at half size: a quarter of the work, and near enough
    (iou, dx, dy), q = max(((at(wide * v), wide * v) for v in (0.95, 0.975, 1.0, 1.025, 1.05)), key=lambda r: r[0][0])
    if not how:
        return iou
    # how the target's bbox lies on the view's: a point at fractions (x, y) of the target's is at (a x + b, c y + d) of the view's
    w, h = view.shape[1] * q, view.shape[0] * q
    return iou, [target.shape[1] / w, -dx / w, target.shape[0] / h, -dy / h]


def fit(ref, turntable, top=5, mask=None, bg='auto', tol=None, holes='auto', shadow='auto', size=SEARCH):
    """The turntable views whose silhouette matches the reference best, with how far to trust the first: its lead over the
    best view that is neither its neighbour (within `apart` degrees) nor its twin. size: the long side the silhouettes are
    scored at, in pixels."""
    if not 16 <= size <= 1024:
        raise ValueError('--size is the side the silhouettes are scored at, 16 to 1024')
    c = _cut(ref, mask, bg, tol, holes, shadow)
    x0, y0, x1, y1 = c.box
    # the long side at `size`, but a short side of 24 + size / 8 px at least: at size 128 a body 7 times longer than tall
    # was scored 18 px tall, and no height of the camera could change such an outline by a whole pixel
    h = max(8, round((y1 - y0) * max(size / max(x1 - x0, y1 - y0), (24 + size // 8) / max(1, min(x1 - x0, y1 - y0)))))
    mine = _squash(c.m[y0:y1, x0:x1], h)
    solid = mine >= 0.5
    folder = Path(turntable)
    index = json.loads((folder / 'index.json').read_text(encoding='utf-8'))
    index = index.get('views', []) if isinstance(index, dict) else index
    rows = []
    for e in index if isinstance(index, list) else [None]:
        if not isinstance(e, dict) or not isinstance(e.get('file'), str) or not all(isinstance(e.get(k), (int, float)) for k in ('azimuth', 'elevation')):
            raise ValueError('index.json: a list of {"file": name, "azimuth": degrees, "elevation": degrees} is needed')
        rgba = _load(folder / e['file'], 2 * size)[0]
        m = rgba[..., 3] >= 128 if (rgba[..., 3] < 128).any() else _subject(rgba)[0]
        bx0, by0, bx1, by1 = _bbox(m)
        view = _squash(m[by0:by1, bx0:bx1], h)
        plain, flipped = _iou(view, mine), _iou(view, mine[:, ::-1])  # by bbox: enough to tell which way round it lies
        none = (0.0, None)
        if abs(plain - flipped) < 0.05:
            plain, flipped = _overlap(solid, view >= 0.5, True), _overlap(solid[:, ::-1], view >= 0.5, True)
        elif plain > flipped:
            plain, flipped = _overlap(solid, view >= 0.5, True), none
        else:
            plain, flipped = none, _overlap(solid[:, ::-1], view >= 0.5, True)
        iou, align = flipped if flipped[0] > plain[0] + 1e-9 else plain
        rows.append({'file': e['file'], 'azimuth': e['azimuth'], 'elevation': e['elevation'], 'iou': iou, 'mirrored': flipped[0] > plain[0] + 1e-9,
                     'align': _r(align, 4)})
    if not rows:
        raise ValueError(f'{folder / "index.json"} lists no views')
    rows.sort(key=lambda r: (-r['iou'], r['mirrored']))
    lead = next((r for r in rows if not r['mirrored']), rows[0])
    if lead is not rows[0] and lead['iou'] >= rows[0]['iou'] - 0.01:  # as good unmirrored: the simpler answer goes first
        rows.remove(lead)
        rows.insert(0, lead)
    best = rows[0]
    az, el = best['azimuth'], best['elevation']

    def gap(values):
        v = sorted(set(values))
        return min((b - a for a, b in zip(v, v[1:])), default=0)

    # the same view: within a step and a half of the table, and never under 10 degrees, so the next step of a fine table
    # is no rival (a table a degree apart called every correct view 'low': its runner-up was the view a degree away)
    apart = max(10.0, 1.5 * max(gap(r['azimuth'] % 360 for r in rows), gap(r['elevation'] for r in rows)))

    def near(r, azimuth, elevation, flipped):  # that view or one beside it, mirrored the same way or the other
        between = float(np.clip(_basis(r['azimuth'], r['elevation'])[0] @ _basis(azimuth, elevation)[0], -1.0, 1.0))
        return math.degrees(math.acos(between)) <= apart + 1e-6 and (r['mirrored'] != best['mirrored']) == flipped

    def same(r):  # the best view, a neighbour, or their mirror twin: the view across a symmetric model, mirrored
        return near(r, az, el, False) or near(r, -az, el, True)

    def opposite(r):  # from straight behind every outline is the mirror image; on a symmetric model that is the view at 180 - azimuth
        return near(r, az + 180, -el, True) or near(r, 180 - az, -el, False)

    rival = next((r for r in rows[1:] if not same(r) and not opposite(r)), None)
    behind = next((r for r in rows[1:] if opposite(r) and not same(r)), None)
    margin = best['iou'] - rival['iou'] if rival else best['iou'] if len(rows) == 1 else None  # None: no view here is far enough to be a rival
    notes = []
    if best['iou'] < 0.6:
        notes.append("poor match: the model does not have the reference's proportions yet, so the angle is a rough guess")
    if rival and margin < 0.02:
        notes.append(f"azimuth {rival['azimuth']} elevation {rival['elevation']} scores within {margin:.3f}: more than one angle fits "
                     '(an outline that hardly changes with the view: a round body, a tube seen side on)')
    if behind and best['iou'] - behind['iou'] < 0.03:
        notes.append(f"azimuth {behind['azimuth']} (the far side) scores within {best['iou'] - behind['iou']:.3f}: a silhouette cannot tell front from back, "
                     'so check which side the reference shows')
    if best['mirrored']:
        notes.append('the reference matches mirrored: it faces the other way from the turntable, so flip it (or use the view across the model)')
    grade = None if margin is None else 'low' if best['iou'] < 0.6 or margin < 0.02 else 'high' if margin >= 0.05 else 'medium'
    return {'best': {**best, 'iou': _r(best['iou'])}, 'top': [{**r, 'iou': _r(r['iou'])} for r in rows[:max(1, top)]], 'views': len(rows),
            'margin': None if margin is None else _r(margin), 'apart': _r(apart, 1), 'neighbours': len(rows) > 1 and same(rows[1]),
            'confidence': grade, 'notes': notes, 'cut': c.info}


def _basis(azimuth, elevation):
    """creature_kit's camera: 'eye' from the creature to the camera (azimuth 0 looks at its front, which faces -Y; 90 at its
    left side, +X; elevation raises the camera), then 'right' and 'up' across the picture."""
    a, e = math.radians(azimuth), math.radians(elevation)
    return (np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)]), np.array([math.cos(a), math.sin(a), 0.0]),
            np.array([-math.sin(a) * math.sin(e), math.cos(a) * math.sin(e), math.cos(e)]))


def _lines(cam, p):
    """The line each picture point is seen along: a point on it and its direction. cam: azimuth, elevation, x0 and h (the
    camera aims at (x0, 0, h)), q (1 / its distance; 0 is no perspective), and where in the picture its aim falls. p: n x 2, in
    bbox heights from the picture's centre, y up; a world length of 1 at the aim's depth is one bbox height."""
    eye, right, up = _basis(cam[0], cam[1])
    p = p - cam[5:7]
    across = p[:, :1] * right + p[:, 1:] * up
    return np.array([cam[2], 0.0, cam[3]]) + across, -eye + cam[4] * across


def _meet(cam, a, b):
    """Where each pair of twins lies (the first point's side) and how far apart their two lines pass: the second line is
    mirrored onto the first's side, and the two meet at the feature."""
    (oa, da), (ob, db) = _lines(cam, a), _lines(cam, b)
    ob, db = ob * (-1, 1, 1), db * (-1, 1, 1)
    aa, bb, cc, w = (da * da).sum(1), (da * db).sum(1), (db * db).sum(1), oa - ob
    e, f, den = (da * w).sum(1), (db * w).sum(1), np.maximum(aa * cc - bb * bb, 1e-9)
    one, two = oa + da * ((bb * f - cc * e) / den)[:, None], ob + db * ((aa * f - bb * e) / den)[:, None]
    return (one + two) / 2, np.linalg.norm(one - two, axis=1)


def _seen(cam, P):
    """Where points P (n x 3) fall in the picture, in the units of _lines."""
    eye, right, up = _basis(cam[0], cam[1])
    w = P - (cam[2], 0.0, cam[3])
    depth = np.maximum(1.0 - cam[4] * (w @ eye), 0.05)
    return np.stack([(w @ right) / depth, (w @ up) / depth], 1) + cam[5:7]


class _Twins:
    """The least-squares problem of view(): a camera and one place for each pair of twins, from where both are seen."""

    def __init__(self, a, b, floor, flat):
        self.a, self.b, self.floor, self.n = a, b, floor, len(a)
        grounded = bool(floor.any())
        # azimuth, elevation, x0, h, q, and the aim's place in the picture. Without a floor the heights are measured from the
        # aim; without perspective the aim's place is only a shift of the picture, and with no floor either so is x0
        self.free = np.array([True, True, grounded or not flat, grounded, not flat, not flat, not flat])
        self.high = np.nonzero(~floor)[0]

    def pack(self, cam, P):
        return np.concatenate([cam[self.free], P[:, 0], P[:, 1], P[self.high, 2]])

    def unpack(self, v):
        k, n = int(self.free.sum()), self.n
        cam = np.zeros(7)
        cam[self.free] = v[:k]
        P = np.zeros((n, 3))
        P[:, 0], P[:, 1] = v[k:k + n], v[k + n:k + 2 * n]
        P[self.high, 2] = v[k + 2 * n:]
        return cam, P

    def misses(self, v):
        """(n x 4): how far each pair's two points fall from where they were marked."""
        cam, P = self.unpack(v)
        return np.concatenate([_seen(cam, P) - self.a, _seen(cam, P * (-1, 1, 1)) - self.b], 1)

    def residual(self, v):
        cam = self.unpack(v)[0]
        # weak pulls: the camera's line passes near the middle plane, and its aim falls near the middle of the picture
        return np.concatenate([self.misses(v).ravel(), (0.02 * cam[2], 0.2 * cam[5], 0.2 * cam[6])])

    def jacobian(self, v, r):
        k, n, m = int(self.free.sum()), self.n, len(self.high)
        J = np.zeros((len(r), len(v)))
        for j in range(k):
            h = 1e-5 * max(1.0, abs(v[j]))
            w = v.copy()
            w[j] += h
            J[:, j] = (self.residual(w) - r) / h
        rows = np.arange(n)[:, None] * 4 + np.arange(4)  # a pair's place moves only its own four numbers: one pass a coordinate
        for start, count, which in ((k, n, np.arange(n)), (k + n, n, np.arange(n)), (k + 2 * n, m, self.high)):
            if count:
                w = v.copy()
                w[start:start + count] += 1e-5
                d = ((self.residual(w) - r)[:4 * n] / 1e-5).reshape(n, 4)
                J[rows[which], (start + np.arange(count))[:, None]] = d[which]
        return J

    def clamp(self, v):
        cam, P = self.unpack(v)
        cam[1] = min(max(cam[1], -89.0), 89.0)
        cam[4] = min(max(cam[4], 0.0), 2.0)
        return self.pack(cam, P)

    def start(self, azimuth, elevation, q):
        """A first guess for that camera: each pair where its two lines pass nearest, and the floor under the pairs that
        stand on it."""
        cam = np.array([azimuth, elevation, 0.0, 0.0, q if self.free[4] else 0.0, 0.0, 0.0])
        P = _meet(cam, self.a, self.b)[0]
        if self.free[3]:
            cam[3] = -float(P[self.floor, 2].mean())
            P[:, 2] += cam[3]
            P[self.floor, 2] = 0.0
        return self.clamp(self.pack(cam, P))

    def solve(self, v, rounds=80):
        """Levenberg-Marquardt from v: (v, the points' root mean square miss)."""
        r = self.residual(v)
        cost, lam = float(r @ r), 1e-3
        for _ in range(rounds):
            J = self.jacobian(v, r)
            A, g = J.T @ J, J.T @ r
            D = np.diag(np.diag(A)) + 1e-9 * np.eye(len(v))
            for _ in range(10):
                try:
                    w = self.clamp(v + np.linalg.solve(A + lam * D, -g))
                except np.linalg.LinAlgError:
                    lam *= 10
                    continue
                rw = self.residual(w)
                if rw @ rw < cost:
                    gain, v, r, cost, lam = cost - float(rw @ rw), w, rw, float(rw @ rw), max(lam / 3, 1e-9)
                    break
                lam *= 4
            else:
                break
            if gain < 1e-12 * max(cost, 1e-12):
                break
        return v, float(np.sqrt((self.misses(v) ** 2).sum() / (2 * self.n)))

    def spread(self, v, noise):
        """How far each camera number can move for a marking error of `noise`: standard deviations (huge when the points
        do not hold it at all)."""
        J = self.jacobian(v, self.residual(v))
        values, vectors = np.linalg.eigh(J.T @ J)
        var = (vectors ** 2 / np.maximum(values, 1e-12)).sum(1) * noise ** 2
        sd = np.zeros(7)
        sd[self.free] = np.sqrt(var[:int(self.free.sum())])
        return sd


def _cameras(points, floor, flat, near):
    """The cameras that explain pairs of twins, best first: [{'cam', 'P', 'rms', 'sd', 'miss'}]. Many starts, and with each
    answer the views that show the same picture or nearly: from behind (the creature turned round), and seen from below."""
    a, b = np.array([p[0] for p in points], float), np.array([p[1] for p in points], float)
    job = _Twins(a, b, np.array(floor, bool), flat)
    lenses = (0.0,) if flat else (0.05, 0.5)
    if near is None:
        seeds = [(az, el, q) for az in range(-165, 181, 30) for el in (-20, 5, 25, 50) for q in lenses]
    else:
        seeds = [(near[0] + da, near[1] + de, q) for da in (-15, 0, 15) for de in (-12, 0, 12) for q in lenses]
    starts = [job.start(*seed) for seed in seeds]
    first = [float((job.misses(v) ** 2).sum()) for v in starts]
    found = []

    def add(v):
        v, rms = job.solve(v)
        cam, P = job.unpack(v)
        cam[0] = (cam[0] + 180.0) % 360.0 - 180.0
        for f in found:
            if abs((cam[0] - f['cam'][0] + 180) % 360 - 180) < 6 and abs(cam[1] - f['cam'][1]) < 6 and abs(cam[4] - f['cam'][4]) < 0.15:
                if rms < f['rms']:
                    f.update(cam=cam, P=P, rms=rms, v=job.pack(cam, P))
                return
        found.append({'cam': cam, 'P': P, 'rms': rms, 'v': job.pack(cam, P)})

    for i in np.argsort(first)[:12]:
        add(starts[i])
    for f in sorted(found, key=lambda f: f['rms'])[:3]:
        az, el, q = f['cam'][0], f['cam'][1], f['cam'][4]
        for other in ((az + 180, el), (180 - az, -el), (-az, -el)):
            add(job.start(*other, q or lenses[0]))
    for f in found:
        f['sd'] = job.spread(f['v'], max(f['rms'], 0.01))
        m = job.misses(f['v']).reshape(len(a), 2, 2)
        f['miss'] = np.hypot(m[..., 0], m[..., 1]).max(1)
    return sorted(found, key=lambda f: f['rms'])


def view(ref, points, height=None, top=None, front=None, origin=None, flat=False, near=None, mask=None, bg='auto', tol=None,
         holes='auto', shadow='auto'):
    """The camera a picture was taken from, and where its marked points lie, from features marked on both sides of the
    creature (the module docstring's `view` gives the points, how many are needed and the result). points: {name: spec} in
    fractions of the bbox; height: studs from the floor to `top`; top, front, origin: names of marked points; flat: no
    perspective; near: (azimuth, elevation) in degrees to look around."""
    c = _cut(ref, mask, bg, tol, holes, shadow)
    sx, sy = c.size[0] / c.m.shape[1], c.size[1] / c.m.shape[0]
    x0, y0, x1, y1 = (c.box[0] * sx, c.box[1] * sy, c.box[2] * sx, c.box[3] * sy)
    bw, bh = x1 - x0, y1 - y0

    def spot(xy):  # bbox fractions to bbox heights from the picture's centre, y up
        if not (isinstance(xy, (list, tuple)) and len(xy) == 2 and all(isinstance(v, (int, float)) for v in xy)):
            raise ValueError('view: a point is [x, y] in fractions of the bbox (x from the left, y from the top)')
        return [(xy[0] - 0.5) * bw / bh, 0.5 - xy[1]]

    pairs, singles = {}, {}
    for name, spec in points.items():
        spec = list(spec)
        if len(spec) == 2 and isinstance(spec[0], (int, float)):
            singles[name] = (spot(spec), 'mid')
        elif len(spec) == 2 and isinstance(spec[1], str):
            if spec[1] not in ('mid', 'floor'):
                raise ValueError(f"view: {name}: a single point lies on 'mid' (the middle plane) or 'floor'")
            singles[name] = (spot(spec[0]), spec[1])
        elif len(spec) in (2, 3) and (len(spec) == 2 or spec[2] == 'floor'):
            pairs[name] = (spot(spec[0]), spot(spec[1]), len(spec) == 3)
        else:
            raise ValueError(f"view: {name}: [x, y], [[x, y], 'mid' or 'floor'], or twins [[x, y], [x2, y2]] with 'floor' after "
                             'them when they stand on it')
    for what, name in (('top', top), ('front', front), ('origin', origin)):
        if name is not None and name not in points:
            raise ValueError(f'view: {what}={name!r} is not one of the marked points')
    grounded = any(p[2] for p in pairs.values())
    need = 2 + (0 if flat else 1) + (2 if grounded else 0 if flat else 1)
    have = sum(2 if p[2] else 1 for p in pairs.values())
    if have < need + 1:
        raise ValueError(f'view: these points cannot fix a camera: {need + 1} are needed and {have} given, counting a pair of twins as '
                         '1 and a pair that stands on the floor as 2 (single points add none). Mark more pairs, or build first and '
                         'let the outline find the view (creature_kit.match)')
    dropped, notes = [], []

    def cameras(flat, near):
        use = [n for n in pairs if n not in dropped]
        return use, _cameras([pairs[n][:2] for n in use], [pairs[n][2] for n in use], flat, near)

    while True:
        use, found = cameras(flat, near)
        miss = found[0]['miss']
        worst = int(miss.argmax())
        rest = np.delete(miss, worst)
        spare = sum(2 if pairs[n][2] else 1 for n in use) - (2 if pairs[use[worst]][2] else 1) - need
        if len(dropped) < 2 and spare >= 2 and miss[worst] > max(0.03, 4 * float(np.sqrt((rest ** 2).mean()))):
            dropped.append(use[worst])  # one side raised, a head turned, or a slip of the hand: it would pull the camera with it
            continue
        break
    best = found[0]
    if not flat and not (best['cam'][4] > 0.03 and best['cam'][4] > 2 * best['sd'][4]):  # no perspective the points can vouch for
        far = None if best['cam'][4] < 0.03 else 1 / best['cam'][4]
        level = cameras(True, near)[1]
        if level[0]['rms'] < max(1.5 * best['rms'], best['rms'] + 0.004):
            notes.append('the points show no perspective they can vouch for' + (f' (they suggest a camera about {far:.1f} picture '
                         'heights away, loosely)' if far else '') + ': taken as a flat view, and creature_kit.match(near=view) lets '
                         'the outline settle the distance')
            found, flat = level, True

    def places(f):
        """Every marked point through that camera: {name: place}, the floor's height, and the notes of what could not be placed."""
        cam, said = f['cam'], []
        place = {n: f['P'][i] * (np.sign(f['P'][i, 0]) or 1.0, 1, 1) for i, n in enumerate(use)}
        ground = 0.0 if grounded else min(float(q[2]) for q in place.values())
        for n, (xy, where) in singles.items():
            o, d = _lines(cam, np.array([xy], float))
            axis, value = (0, 0.0) if where == 'mid' else (2, ground)
            if abs(d[0][axis]) < 0.26 * np.linalg.norm(d[0]):
                said.append(f'{n} is seen edge on from this view (within 15 degrees), so the picture does not say where along it lies: not located')
            else:
                place[n] = o[0] + d[0] * (value - o[0][axis]) / d[0][axis]
        if not grounded:
            ground = min(float(q[2]) for q in place.values())
        return place, ground, said

    def upright(f):  # the creature stands on its floor, and its top is its top
        place, ground, _ = places(f)
        above = [float(q[2]) - ground for n, q in place.items() if not (n in pairs and pairs[n][2])]
        return (not above or float(np.median(above)) > 0) and (top is None or top not in place or place[top][2] >= max(q[2] for q in place.values()) - 1e-6)

    def facing(f):  # the named point lies in the front half of what was marked; with none named, the creature faces the camera
        place = places(f)[0]
        if front is not None and front in place:
            along = [q[1] for q in place.values()]
            return place[front][1] < (min(along) + max(along)) / 2
        return abs(f['cam'][0]) <= 90

    good = [f for f in found if f['rms'] < max(1.25 * found[0]['rms'], found[0]['rms'] + 0.003)]
    order = sorted(good, key=lambda f: (not upright(f), f['cam'][1] < -2, not facing(f),
                                        0 if near is None else abs((f['cam'][0] - near[0] + 180) % 360 - 180) + abs(f['cam'][1] - near[1]), f['rms']))
    best = order[0]
    cam, sd, rms = best['cam'], best['sd'], best['rms']
    place, ground, said = places(best)
    notes += said
    side = {n: 'left' if best['P'][i, 0] >= 0 else 'right' for i, n in enumerate(use)}
    for n in dropped:
        notes.append(f'{n}: its two points do not sit as twins (the creature is posed there, or a point is misplaced): left out of the camera and not located')
    if not grounded:
        notes.append('no pair stands on the floor, so the lowest point is taken as the floor')
    crown = top if top in place else max(place, key=lambda n: place[n][2])
    k = 1.0
    if height is not None:
        if place[crown][2] - ground < 1e-6:
            raise ValueError(f'view: {crown} lies on the floor, so it cannot be the top that height= measures to')
        k = float(height) / (place[crown][2] - ground)
        if top is None:
            notes.append(f'{crown} is the highest point marked and is taken as the top that height= measures to: name the top with top=')
    else:
        notes.append('no height given: lengths are in picture heights (the bbox height, at the depth the camera aims at), not studs')
    if origin is not None and origin not in place:
        raise ValueError(f'view: origin={origin!r} could not be located')
    shift = np.array([0.0, place[origin][1] if origin else 0.0, ground])
    place = {n: (q - shift) * k for n, q in place.items()}
    eye, right, up = _basis(cam[0], cam[1])
    aim = (np.array([cam[2], 0.0, cam[3]]) - shift) * k
    lo, hi = np.min(list(place.values()), 0), np.max(list(place.values()), 0)
    lo[0] = -hi[0]  # the twins too
    reach = float(np.linalg.norm(hi - lo))
    size = round(1.25 * max(bw, bh))
    if flat:
        at, lens, angles = aim + eye * (3 * reach + 5), None, (cam[0], cam[1])
        camera = {'ortho': k * size / bh, 'tan': None}
    else:
        at = aim + eye * (k / cam[4])
        d = at - (lo + hi) / 2
        lens = float(np.linalg.norm(d)) / reach
        angles = (math.degrees(math.atan2(d[0], -d[1])), math.degrees(math.asin(d[2] / np.linalg.norm(d))))
        camera = {'ortho': None, 'tan': cam[4] * size / (2 * bh)}
    loose = [what for what, v in (('azimuth', sd[0]), ('elevation', sd[1])) if v > 8]
    if loose:
        notes.append(f"the points do not hold the {' or the '.join(loose)}: mark more pairs, spread along the body and at different "
                     'heights (a pair on the floor counts twice), or build first and let the outline find the view')
    else:
        behind = next((f for f in order[1:] if upright(f) and f['cam'][1] >= -2 and facing(f) != facing(best)), None)
        if behind is not None and front is None:
            notes.append(f"seen from azimuth {behind['cam'][0] % 360:.0f} with the creature facing the other way the points fit as well: "
                         'it is taken to face the camera. Name a point of its front end with front= (a nose, an eye) to be sure')
        for f in order[1:]:
            if upright(f) and f['cam'][1] >= -2 and facing(f) == facing(best):
                notes.append(f"azimuth {f['cam'][0] % 360:.0f} elevation {f['cam'][1]:.0f} explains the points as well ({100 * f['rms']:.2f}): "
                             'pass near= to choose')
                break
    return {'view': {'azimuth': _r(angles[0] % 360, 1), 'elevation': _r(angles[1], 1), 'lens': None if lens is None else _r(lens, 2),
                     'at': None if flat else _r(at)},
            'points': {n: _r(q) for n, q in place.items()}, 'side': side,
            'rms': _r(100 * rms, 2), 'miss': {n: _r(100 * float(best['miss'][i]), 2) for i, n in enumerate(use)}, 'dropped': dropped,
            'trust': {'azimuth': None if sd[0] > 90 else _r(sd[0], 1), 'elevation': None if sd[1] > 90 else _r(sd[1], 1),
                      'lens': None if flat else _r([(k / (cam[4] + sd[4])) / reach, (k / max(cam[4] - sd[4], 1e-3)) / reach], 2)},
            'confidence': 'low' if loose or rms > 0.03 else 'high' if max(sd[0], sd[1]) <= 3 and rms <= 0.015 else 'medium',
            'scale': _r(k, 4), 'notes': notes,
            'camera': {'at': _r(at, 4), 'right': _r(right, 6), 'up': _r(up, 6), 'eye': _r(eye, 6), **camera, 'size': size},
            'shape': {'frame': {'bbox': [round(x0), round(y0), round(x1), round(y1)], 'scale': 1.0,
                                'shift': _r([size / 2 - (x0 + x1) / 2 - cam[5] * bh, size / 2 - (y0 + y1) / 2 + cam[6] * bh], 2)}},
            'cut': c.info}


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # one line and exit 1, like every other failure here
        raise ValueError(message)


def parser():
    """The command line's parser: one subcommand for each of mask, measure, palette, compare, fit and view."""
    ap = _Parser(prog='ref_match.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='command', required=True)
    names = {'ref': 'the reference picture', 'render': "the model's render, as creature_kit.match writes it",
             'turntable': 'a folder of outline renders with their index.json'}

    def add(name, *positional, out=None, mask='--mask'):
        p = sub.add_parser(name)
        for arg in positional:
            p.add_argument(arg, help=names[arg])
        if out:
            p.add_argument('--out', '-o', required=True, metavar=out, help='the folder its pictures and files are written to' if out == 'DIR'
                           else 'the mask to write, white on black; NAME_cut.png beside it shows what was kept and removed')
        if mask:
            p.add_argument(mask, metavar='MASK.png', help='a white-on-black cut of the reference, instead of the one made here')
        p.add_argument('--bg', default='auto', help="the page: auto (read from the border), alpha, or its colour as '#RRGGBB'")
        p.add_argument('--tol', type=float, help='largest channel difference still page, 0-255 (default 18; 26 for a lossy file)')
        p.add_argument('--holes', choices=('auto', 'keep', 'fill'), default='auto', help='page-coloured areas inside the subject')
        p.add_argument('--shadow', choices=('auto', 'keep'), default='auto', help='keep: leave what looks like a ground shadow in the subject')
        return p

    add('mask', 'ref', out='MASK.png', mask=None)
    add('measure', 'ref', out='DIR')
    p = add('palette', 'ref', out='DIR')
    p.add_argument('-k', type=int, default=6, help='most colours to report (default 6)')
    p.add_argument('--near', type=float, default=4.0, help='tones closer than this (delta E, default 4) are one colour: 1.5 lists near tones apart')
    p.add_argument('--box', metavar='X0,Y0,X1,Y1', help='read the colours of this part of the bbox alone, in fractions of it')
    p = add('compare', 'ref', 'render', out='DIR', mask='--ref-mask')
    p.add_argument('--align', choices=('fit', 'bbox', 'none'), default='fit',
                   help='fit (default) slides and rescales the render for the best overlap; bbox matches the bboxes; none keeps both frames')
    p.add_argument('--rows', metavar='palette.json', help="the reference's rows as palette --out wrote them: every round is scored against these")
    p.add_argument('--light', metavar='IDS', help='rows that are light and not paint (a highlight, glass), by id: 3,5. Left out of the result')
    p.add_argument('--paint', metavar='IDS', help='rows that are paint whatever they look like (a dark marking), by id: never passed as shadow')
    p = add('view', 'ref')
    p.add_argument('--points', required=True, metavar='JSON', help='the marked points, as JSON or the path of a JSON file')
    p.add_argument('--height', type=float, help='the creature\'s height in studs, floor to --top')
    p.add_argument('--top', help='the marked point that is its highest')
    p.add_argument('--front', help='a marked point of its front end (a nose, an eye)')
    p.add_argument('--origin', help='the marked point that lies at y = 0')
    p.add_argument('--flat', action='store_true', help='no perspective: a drawing')
    p.add_argument('--near', help='AZIMUTH,ELEVATION to look around')
    p = add('fit', 'ref', 'turntable')
    p.add_argument('--top', type=int, default=5, help='how many of the best views to list (default 5)')
    p.add_argument('--size', type=int, default=SEARCH, help='the long side the silhouettes are scored at, in pixels (default 128)')
    return ap


def main(argv=None):
    """The command line (the module's docstring lists its forms): prints the result as JSON and returns the exit code."""
    def ids(flag, text):  # '3,5' as [3, 5]
        try:
            return [int(v) for v in text.split(',')] if text else []
        except ValueError:
            raise ValueError(f'{flag} takes row ids with commas between them, as in 3,5: not {text}') from None

    try:
        a = parser().parse_args(argv)
        cut = {'bg': a.bg, 'tol': a.tol, 'holes': a.holes, 'shadow': a.shadow}
        if a.command == 'mask':
            res = mask(a.ref, a.out, **cut)
        elif a.command == 'measure':
            res = measure(a.ref, a.out, a.mask, **cut)
        elif a.command == 'palette':
            res = palette(a.ref, a.out, a.mask, a.k, near=a.near, box=a.box.split(',') if a.box else None, **cut)
        elif a.command == 'compare':
            res = compare(a.ref, a.render, a.out, a.ref_mask, a.align, rows=a.rows, light=ids('--light', a.light),
                          paint=ids('--paint', a.paint), **cut)
        elif a.command == 'view':
            text = a.points if a.points.lstrip().startswith('{') else Path(a.points).read_text(encoding='utf-8')
            near = [float(v) for v in a.near.split(',')] if a.near else None
            res = view(a.ref, json.loads(text), a.height, a.top, a.front, a.origin, a.flat, near, a.mask, **cut)
        else:
            res = fit(a.ref, a.turntable, a.top, a.mask, size=a.size, **cut)
    except Exception as exc:  # one line whatever failed, like the checks; a failure that was not foreseen names its type
        kind = '' if isinstance(exc, (ValueError, OSError)) else type(exc).__name__ + ': '
        print(f'ref_match: {kind}{exc}', file=sys.stderr)
        return 1
    print(json.dumps(res))
    return 0


if __name__ == '__main__':
    sys.exit(main())
