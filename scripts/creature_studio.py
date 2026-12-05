"""A creature's own rig into Studio and checked there (references/rigs/creature-studio.md). Python 3, standard library; Studio
open, in Edit.

    python creature_studio.py preview BUNDLE.json [--parent PATH] [--name NAME] [--at X,Y,Z] [--no-setup]
        the creature as Blender built it (creature_kit.bundle), rebuilt in Studio with NO upload: a skinned MeshPart from an
        EditableMesh, its bones, its colour map from an EditableImage, then set up and audited. It renders, bends and plays clips
        like the imported rig, so the look, the scale and every clip are judged before anything is published. A preview
        lives in this Studio session only: it is neither saved with the place nor published. Re-running replaces it. The
        bundle's shells (creature_kit's shell: glass, a visor, a glowing orb) come with it, each a rigid part held on its bone.
    python creature_studio.py setup PATH [--front X,Y,Z] [--unanchored] [--no-collide] [--collider X,Y,Z] [--single-sided]
                                         [--maps Color=ID,Rough=ID,Metal=ID,Normal=ID,Glow=ID]
        the clean rig around an imported (or previewed) skinned mesh: RootPart, Motor6D, floor pivot, AnimationController
        (CreatureRig.setup), then the audit. --maps puts the uploaded maps on it (CreatureRig.maps): each ID a Decal asset's
        id as upload_asset.py returns it (a number), or an image's content id (rbxassetid://...)
    python creature_studio.py audit PATH [--bundle BUNDLE.json]
        CreatureRig.audit; with the bundle it also checks the bones, the height (the file's unit scale) and the triangles
    python creature_studio.py hold PATH --part PART --bone NAME
        a rigid part of its own (glass, a lantern, a saddle, a held item) kept on a bone where it stands (CreatureRig.hold):
        PART is the part's path, moved into the model
    python creature_studio.py remove PATH
        deletes a preview (only a model this script made)
    python creature_studio.py publish BUNDLE.json --group ID | --user ID --manifest FILE [--new-receipt] [--wait SECONDS]
                                      [--other-owner] [--parent PATH] [--name NAME] [--at X,Y,Z] [setup's flags but --maps]
        UPLOADS: the preview made permanent, with no file sent and no key. It previews the bundle, then has Studio upload
        the preview's own mesh (bones and weights with it), each shell and each map (AssetService:CreateAssetAsync), to
        the experience's owner: --group or --user with game.CreatorId (game.CreatorType says which). Studio refuses an
        owner that is not the open place's own, whose assets would not load there, and any owner in a place that was
        never published (it has none to check against), unless --other-owner is passed.
        One asset goes up at a time and its review is awaited (through Studio's Open Cloud tool, when it grants
        asset:read) before the next. The body's mesh goes first: the rig takes it in place of the session's own and is
        audited (still skinned, the bones, the height, the triangles) before a shell or a map is sent; then the shells,
        then the maps, and the rig stops being a preview.
        Assets can be archived, never deleted: run it only on the owner's go-ahead, on a creature that passed its preview.
        Everything that can be refused is refused first: before Studio is asked for anything, a receipt that is not
        found, two parts of one name, a map Roblox has no slot for, a map file that is missing or short and a map over
        1,024 pixels a side; before the first upload, a receipt that cannot be written.
        FILE is the receipt (studio_publish.Ledger): every id with a hash of what was sent. It only grows, and this
        owner's same data is found in it under any name, so a run after a failure or a change uploads only what is
        new; a call whose answer was lost is not sent twice in that Studio session. It has no default, and it must
        exist: a receipt that is not found (beside a bundle whose review folder was cleared, under a mistyped name,
        from another working folder) knows no id, and the run would upload everything again. --new-receipt starts
        one, for a creature of which nothing was published. Keep it with the creature's masters; clip_import.py
        --publish can share it; upload_asset.py's manifest, another layout, is refused. Exit 2: an asset was
        rejected (never send it again unchanged); 3: one is still under review after --wait (180) seconds, run again
        later; 1 with "no answer": an upload may have gone through, so run again in the same Studio session.

    PATH: dotted from game (Workspace.Pup). --studio NAME when several Studios are open.

Prints the model's path and the audit; exit 1 on an audit error, or with one line on stderr when Studio refuses a step. The colour map travels compressed when this Python has zstd
(3.14, or the zstandard package) and raw otherwise; a map over 3 MB goes in bands of rows, one Studio call each."""
import argparse
import array
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studio_mcp  # noqa: E402
import studio_publish  # noqa: E402

BAND = 3_000_000  # bytes of pixels a call: Studio took 6 MB of Luau source in one call in under a second

HEAD = r'''--@use CreatureRig
local HttpService = game:GetService("HttpService")
local function find(path: string): Instance?
	local at: Instance? = game
	for _, name in string.split(path, ".") do
		if name ~= "game" and at then
			at = at:FindFirstChild(name)
		end
	end
	return at
end
local job = HttpService:JSONDecode(__JOB__)
'''

PREVIEW = HEAD + r'''
local bundle = HttpService:JSONDecode(__DATA__)
local parent = find(job.parent)
if not parent then error("no " .. job.parent, 0) end
local old = parent:FindFirstChild(job.name)
if old then
	if not old:GetAttribute("CreaturePreview") then error(old:GetFullName() .. " is not a preview: remove it yourself or pass --name", 0) end
	old:Destroy()
end
local model = CreatureRig.preview(bundle, { Parent = parent, Name = job.name, At = Vector3.new(job.at[1], job.at[2], job.at[3]) })
return model:GetFullName()
'''

PAINT = HEAD + r'''
local model = find(job.path)
if not model or not model:IsA("Model") then error("no model at " .. job.path, 0) end
CreatureRig.paint(model, HttpService:JSONDecode(__DATA__))
return "ok"
'''

SETUP = HEAD + r'''
local model = find(job.path)
if not model or not model:IsA("Model") then error("no model at " .. job.path, 0) end
local did = ""
if job.maps then
	did = CreatureRig.maps(model, job.maps) .. "; "
end
if job.setup then
	local o = job.options
	did ..= CreatureRig.setup(model, {
		Front = if o.front then Vector3.new(o.front[1], o.front[2], o.front[3]) else nil,
		Anchored = o.anchored, Collide = o.collide, DoubleSided = o.double,
		Collider = if o.collider then Vector3.new(o.collider[1], o.collider[2], o.collider[3]) else nil,
	})
end
local findings, text = CreatureRig.audit(model, job.expect)
local errors = 0
for _, f in findings do
	if f.Severity == "error" then errors += 1 end
end
return HttpService:JSONEncode({ Did = did, Audit = text, Errors = errors })
'''

HOLD = HEAD + r'''
local model = find(job.path)
if not model or not model:IsA("Model") then error("no model at " .. job.path, 0) end
local part = find(job.part)
if not part or not part:IsA("BasePart") then error("no part at " .. job.part, 0) end
CreatureRig.hold(model, part, job.bone)
return part:GetFullName() .. " held to " .. job.bone
'''

SLOTS = ('Color', 'Rough', 'Metal', 'Normal', 'Glow')  # the maps CreatureRig.maps knows

# An upload answers with its id; asked again in the same Studio session (its answer was lost), it answers with the same id.
MESH = HEAD + studio_publish.GUARD + r'''
local model = find(job.path)
if not model or not model:IsA("Model") then error("no model at " .. job.path, 0) end
owned(job.owner)
local id, again = upload(job.key, function()
	return CreatureRig.publishMesh(model, job.part, job.name, job.owner)
end)
return HttpService:JSONEncode({ Id = id, Again = again })
'''

STAGE = HEAD + r'''
CreatureRig.stage(job.slot, HttpService:JSONDecode(__DATA__))
return "ok"
'''

MAP = HEAD + studio_publish.GUARD + r'''
owned(job.owner)
local id, again = upload(job.key, function()
	return CreatureRig.publishMap(job.slot, job.name, job.owner)
end)
return HttpService:JSONEncode({ Id = id, Again = again })
'''

ADOPT = HEAD + r'''
local model = find(job.path)
if not model or not model:IsA("Model") then error("no model at " .. job.path, 0) end
local meshes = {}
for part, id in job.meshes do
	meshes[part] = tonumber(id)
end
return CreatureRig.adopt(model, meshes, job.maps, job.wait, job.more)
'''

REMOVE = HEAD + r'''
local model = find(job.path)
if not model then return "nothing at " .. job.path end
if not model:GetAttribute("CreaturePreview") then error(model:GetFullName() .. " is not a preview", 0) end
model:Destroy()
return "removed " .. job.path
'''


def long_string(text):
    eq = '='
    while f']{eq}]' in text:
        eq += '='
    return f'[{eq}[{text}]{eq}]'


def squeeze(raw):
    """(bytes, compressed?)"""
    try:
        from compression import zstd
        return zstd.compress(raw), True
    except ImportError:
        pass
    try:
        import zstandard
        return zstandard.ZstdCompressor(level=6).compress(raw), True
    except ImportError:
        return raw, False


def run(s, studio, template, job, data=None, timeout=600):
    code = template.replace('__JOB__', long_string(json.dumps(job)))
    if data is not None:
        code = code.replace('__DATA__', long_string(json.dumps(data, separators=(',', ':'))))
    return studio_mcp.luau(s, studio, code, timeout)


def expect(bundle):
    return {'Bones': [b['Name'] for b in bundle['Bones'] if b.get('Weighted', True)], 'Height': bundle['Size'][1], 'Triangles': bundle['Faces']}


def check(s, studio, path, job_expect, setup, options, timeout, maps=None):
    report = json.loads(run(s, studio, SETUP, {'path': path, 'setup': setup, 'options': options, 'expect': job_expect, 'maps': maps},
                            timeout=timeout))
    if report['Did']:
        print('setup: ' + report['Did'])
    print(report['Audit'])
    return report['Errors'] == 0


def triple(text):
    """'0,0,-1' -> [0.0, 0.0, -1.0]"""
    if not text:
        return None
    try:
        values = [float(v) for v in text.split(',')]
    except ValueError:
        values = []
    if len(values) != 3:
        raise SystemExit(f'{text!r} is not three numbers X,Y,Z')
    return values


def map_ids(text):
    """'Color=123,Rough=rbxassetid://456' -> {'Color': 123, 'Rough': 'rbxassetid://456'}"""
    out = {}
    for item in (text or '').split(','):
        if not item.strip():
            continue
        slot, _, value = item.partition('=')
        slot, value = slot.strip().capitalize(), value.strip()
        if slot not in ('Color', 'Rough', 'Metal', 'Normal', 'Glow') or not value:
            raise SystemExit(f'--maps: {item!r} is not Color, Rough, Metal, Normal or Glow = an id')
        out[slot] = int(value) if value.isdigit() else value
    return out or None


def bands(m, raw):
    """A map's pixels as the calls that carry them: [{W, H, Y, Rows, B, Z}], each at most BAND bytes of pixels."""
    row = m['W'] * 4
    rows = max(1, BAND // row)
    out = []
    for y in range(0, m['H'], rows):
        n = min(rows, m['H'] - y)
        data, z = squeeze(raw[y * row:(y + n) * row])
        out.append({'W': m['W'], 'H': m['H'], 'Y': y, 'Rows': n, 'B': base64.b64encode(data).decode('ascii'), 'Z': z})
    return out


class Refused(Exception):
    """A bundle that cannot be built or published as it stands: one line, said before Studio is asked for anything."""


def load(a):
    """The bundle a.target names as (the bundle without its maps, its maps, its file). Raises Refused for what would only
    fail later: a map file that is missing or short (a preview reads the colour map alone), and for a publish also two
    parts of one name, a map Roblox has no slot for and a map over 1,024 pixels a side."""
    src = Path(a.target)
    try:
        bundle = json.loads(src.read_text(encoding='utf-8'))
        maps = bundle.pop('Maps', {})
        bundle['Name'], bundle['Bones']
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        raise Refused(f'{src} is no bundle of creature_kit ({type(exc).__name__}: {exc})')
    publishing = a.mode == 'publish'
    wrong = []
    names = [bundle['Name']] + [q['Name'] for q in bundle.get('Shells') or []]
    twice = sorted({n for n in names if names.count(n) > 1})
    if twice and publishing:
        wrong.append(f"two parts are named {', '.join(twice)}, and a part is found by its name")
    for slot, m in maps.items():
        file = src.parent / m['File']
        if not publishing and slot != 'Color':
            continue
        if publishing and slot not in SLOTS:
            wrong.append(f"the map {slot} is none of {', '.join(SLOTS)}")
        elif publishing and max(m['W'], m['H']) > 1024:
            wrong.append(f"the {slot} map is {m['W']} x {m['H']}, and a map over 1,024 pixels a side cannot be published from Studio "
                         f'(paint with max_size=1024, or upload its file with upload_asset.py)')
        elif not file.is_file():
            wrong.append(f"the {slot} map's file {file.name} is missing")
        elif file.stat().st_size != m['W'] * m['H'] * 4:
            wrong.append(f"the {slot} map's file holds {file.stat().st_size} bytes where {m['W']} x {m['H']} pixels are {m['W'] * m['H'] * 4}")
    if wrong:
        raise Refused('; '.join(wrong) + ('. Nothing was uploaded' if publishing else '. Nothing was built'))
    return bundle, maps, src


def preview(s, studio, a, options, loaded):
    """Builds the preview of a bundle as load() read it: (audit ok, the model's path, the bundle, its maps, the bundle's file)."""
    bundle, maps, src = loaded
    for key in ('P', 'N', 'UV', 'F', 'BI', 'BW'):
        bundle[key] = {'B': bundle[key]}
    shells = bundle.get('Shells') or []
    for shell in shells:
        for key in ('P', 'N', 'F'):
            shell[key] = {'B': shell[key]}
    name = a.name or bundle['Name']
    path = run(s, studio, PREVIEW, {'parent': a.parent, 'name': name, 'at': triple(a.at)}, bundle, a.timeout)
    sent = 0
    for slot, m in maps.items():
        if slot != 'Color':
            continue
        for band in bands(m, (src.parent / m['File']).read_bytes()):
            run(s, studio, PAINT, {'path': path}, band, a.timeout)
            sent += len(base64.b64decode(band['B']))
    print(f'{path}: {bundle["Vertices"]} vertices, {bundle["Faces"]} triangles, {len(bundle["Bones"])} bones, '
          f'colour map {"sent" if "Color" in maps else "none"} ({sent // 1024} KB)')
    if shells:
        print('shells held: ' + ', '.join(f"{q['Name']} on {q['Bone']}" for q in shells))
    rest = sorted(k for k in maps if k != 'Color')
    if rest and a.mode == 'preview':
        print(f'not shown in a preview: {", ".join(rest)} (the imported asset carries them)')
    return check(s, studio, path, expect(bundle), not a.no_setup, options, a.timeout), path, bundle, maps, src


def mesh_hash(part, keys, *more):
    """A hash of a mesh as the bundle holds it (`keys` of base64 buffers, F its triangles as three u16 a face) that does not
    change with the order the triangles were written in: two builds of one creature gave the same vertices and the same
    1,024 triangles with 90 of them in other places, and they are one mesh. Each triangle is read from its lowest corner
    on, which keeps its winding, and the triangles are sorted."""
    corners = array.array('H')
    corners.frombytes(base64.b64decode(part['F']['B']))
    if sys.byteorder == 'big':
        corners.byteswap()
    triangles = sorted(min((a, b, c), (b, c, a), (c, a, b)) for a, b, c in zip(corners[0::3], corners[1::3], corners[2::3]))
    return studio_publish.digest(*(part[k]['B'] for k in keys if k != 'F'), triangles, *more)


def publish(s, studio, a, path, bundle, maps, src, options):
    """Uploads what the preview at `path` holds, one asset at a time, and has the rig take the assets; the exit code."""
    owner, key = a.owner
    name = bundle['Name']
    shells = bundle.get('Shells') or []
    ledger = a.ledger
    try:
        ledger.check()
    except OSError as exc:
        print(f'publish: the receipt {ledger.path} cannot be written ({exc}). Nothing was uploaded', file=sys.stderr)
        return 1
    kept = []

    def send(kind, what, made, template, job, **fields):
        """One upload, unless this owner's receipt or this Studio session holds this data already: (its entry, 0), or
        (None, the exit code that stops the run)."""
        item = ledger.find(key, kind, made)
        if item:
            print(f"{what} is asset {item['id']} already: not uploaded again")
        else:
            try:
                reply = json.loads(run(s, studio, template, dict(job, owner=owner, key=studio_publish.mark(key, made)), timeout=a.timeout))
                asset = int(reply['Id'])
            except RuntimeError as exc:
                if studio_publish.ended(exc):
                    raise  # the script's own refusal: nothing was sent, and main prints its line
                studio_publish.unanswered(what, exc)
            except (SystemExit, ValueError, KeyError, TypeError) as exc:  # no answer, or one that names no id
                studio_publish.unanswered(what, exc)
            entry = dict(owner=key, kind=kind, name=job['name'], hash=made, id=asset, **fields)
            try:
                item = ledger.add(**entry)  # kept before a word is printed: output that fails (a closed pipe) must not lose it
            except OSError as exc:
                print(f'publish: {what} is uploaded as asset {asset}, but the receipt {ledger.path} could not be written ({exc}). '
                      f'Add this to its "uploads" by hand before running again: {json.dumps(entry)}', file=sys.stderr)
                return None, 1
            print(f'{what}: asset {asset}, uploaded earlier in this Studio session (its answer was lost then)' if reply.get('Again')
                  else f'uploaded {what}: asset {asset}')
        kept.append(studio_publish.mark(key, made))
        code = studio_publish.settle(s, studio, ledger, item, what, a.wait)
        return (None, code) if code else (item, 0)

    def adopt(meshes, images, more):
        job = {'path': path, 'meshes': meshes, 'maps': images, 'wait': a.wait, 'more': more}
        print('published: ' + run(s, studio, ADOPT, job, timeout=a.timeout + a.wait))

    # the body first: nothing else goes up until the rig stands audited on its published mesh
    made = mesh_hash(bundle, ('P', 'N', 'UV', 'F', 'BI', 'BW'), bundle['Bones'])
    item, code = send('mesh', f'the mesh {name}', made, MESH, {'path': path, 'part': name, 'name': name}, creature=name, part=name)
    if code:
        return code
    adopt({name: str(item['id'])}, None, bool(shells or maps))
    if not check(s, studio, path, expect(bundle), False, options, a.timeout):
        print('publish: the rig on its published mesh has audit errors. Nothing else was uploaded: that mesh asset is the wrong '
              'one to build on', file=sys.stderr)
        return 1
    if shells:
        taken = {}
        for q in shells:
            made = mesh_hash(q, ('P', 'N', 'F'))
            job = {'path': path, 'part': q['Name'], 'name': f"{name}_{q['Name']}"}
            item, code = send('mesh', f"the shell {q['Name']}", made, MESH, job, creature=name, part=q['Name'])
            if code:
                return code
            taken[q['Name']] = str(item['id'])
        adopt(taken, None, bool(maps))
    if maps:
        images = {}
        for slot, m in maps.items():
            raw = (src.parent / m['File']).read_bytes()
            made = studio_publish.digest(raw, [m['W'], m['H']])
            if not ledger.find(key, 'map', made):
                for band in bands(m, raw):
                    run(s, studio, STAGE, {'slot': slot}, band, a.timeout)
            item, code = send('map', f'the {slot} map', made, MAP, {'slot': slot, 'name': f'{name}_{slot.lower()}'}, creature=name, slot=slot)
            if code:
                return code
            images[slot] = f"rbxassetid://{item['id']}"
        adopt({}, images, False)
    studio_publish.forget(s, studio, kept, a.timeout)
    print(f'ids kept in {ledger.path.resolve()}')
    return 0 if check(s, studio, path, expect(bundle), False, options, a.timeout) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('mode', choices=['preview', 'setup', 'audit', 'hold', 'remove', 'publish'])
    ap.add_argument('target')
    ap.add_argument('--parent', default='Workspace')
    ap.add_argument('--name')
    ap.add_argument('--at', default='0,0,0')
    ap.add_argument('--no-setup', action='store_true')
    ap.add_argument('--front')
    ap.add_argument('--unanchored', action='store_true')
    ap.add_argument('--no-collide', action='store_true')
    ap.add_argument('--collider')
    ap.add_argument('--single-sided', action='store_true')
    ap.add_argument('--bundle')
    ap.add_argument('--maps')
    ap.add_argument('--part')
    ap.add_argument('--bone')
    ap.add_argument('--group')
    ap.add_argument('--user')
    ap.add_argument('--manifest')
    ap.add_argument('--new-receipt', action='store_true')
    ap.add_argument('--wait', type=float, default=180)
    ap.add_argument('--other-owner', action='store_true')
    ap.add_argument('--studio', default=os.environ.get('STUDIO_ID'))
    ap.add_argument('--timeout', type=float, default=600)
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # a name this console cannot write is printed with a ?, never an error mid-run
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    if a.mode == 'publish':  # refused before Studio is asked for anything
        try:
            a.owner = studio_publish.owner(a.group, a.user, a.other_owner)
        except SystemExit as exc:
            raise SystemExit(f'publish: {exc}')
        if a.no_setup or a.maps:
            raise SystemExit('publish: a published creature is set up and wears the maps it uploads: drop --no-setup and --maps')
        try:
            a.ledger = studio_publish.receipt(a.manifest, a.new_receipt)
        except SystemExit as exc:
            raise SystemExit(f'publish: {exc}')
    options = {'front': triple(a.front), 'anchored': not a.unanchored, 'collide': not a.no_collide, 'collider': triple(a.collider),
               'double': not a.single_sided}
    loaded = None
    if a.mode in ('preview', 'publish'):
        try:
            loaded = load(a)
        except Refused as exc:
            print(f'{a.mode}: {exc}', file=sys.stderr)
            return 1
    s = studio_mcp.Server()
    try:
        studio = s.studio(a.studio)
        if a.mode == 'preview':
            return 0 if preview(s, studio, a, options, loaded)[0] else 1
        if a.mode == 'publish':
            ok, path, bundle, maps, src = preview(s, studio, a, options, loaded)
            if not ok:
                print('publish: the preview has audit errors. Nothing was uploaded', file=sys.stderr)
                return 1
            return publish(s, studio, a, path, bundle, maps, src, options)
        if a.mode == 'hold':
            if not a.part or not a.bone:
                raise SystemExit('hold: give --part PATH and --bone NAME')
            print(run(s, studio, HOLD, {'path': a.target, 'part': a.part, 'bone': a.bone}, timeout=a.timeout))
            return 0
        if a.mode == 'remove':
            print(run(s, studio, REMOVE, {'path': a.target}, timeout=a.timeout))
            return 0
        wanted = expect(json.loads(Path(a.bundle).read_text(encoding='utf-8'))) if a.bundle else None
        maps = map_ids(a.maps) if a.mode == 'setup' else None
        return 0 if check(s, studio, a.target, wanted, a.mode == 'setup', options, a.timeout, maps) else 1
    except RuntimeError as exc:  # a Luau error: its own message, without the call stack Studio puts before it
        text = re.sub(r'^.*(?:CommandExecution|AssistantCommand):\d+: ', '', str(exc), flags=re.S)
        print(text if text.startswith(a.mode + ':') else f'{a.mode}: {text}', file=sys.stderr)
        return 1
    finally:
        s.close()


if __name__ == '__main__':
    sys.exit(main())
