"""Blender clips into Studio as KeyframeSequences on the real rig: built, checked, audited and saved as upload-ready .rbxm files
(references/animation/blender.md, Into Studio). Python 3, standard library; Studio open, in Edit.

    python clip_import.py rbxanim CLIP.rbxanim ... --rig PATH     an R6 game's clip, or any Motor6D rig's (ClipImport.rbxanim)
    python clip_import.py rbxanim CLIP.rbxanim ... --r15 PATH     fake R6: read onto an R6, carried onto the R15 at every frame
                                                                   (R6OnR15.retarget, Thin = false), each leg planted on its
                                                                   IK target (R6OnR15.plantFeet), the joint policy checked
    python clip_import.py deltas CLIP.json ... --rig PATH [--feet A,B [--soles]] [--ignore R]   a bone rig's world deltas
                                                                   (blender_anim.deltas, creature_clips' save;
                                                                   ClipImport.deltas)

    PATH: the rig, dotted from game (ServerStorage.Rigs.Hero). Without one, a rig from a default HumanoidDescription is used:
          not the game's own body (a classic R15 stands at HipHeight 2, a default one at 2.19), so pass the game's rig.
    --out DIR        where <clip>.rbxm and <clip>.audit.txt go (default: a `clips` folder beside each source, or the
                     source's own folder when that is already named clips). A clip is
                     named by its file's name up to the first dot (Walk.clip.json is Walk)
    --strip TEXT     a prefix to drop from the file names (EmberfangWalk -> Walk with --strip Emberfang)
    --priority P     Action, Core, Idle or Movement (default: the clip file's own Priority, else Core for a loop, Action
                     for a one-shot)
    --locomotion A,B clips the audit treats as in-place locomotion (default: a deltas clip that carries a GroundSpeed, the
                     speed it was made for, which the line printed for it repeats; otherwise the audit infers it)
    --held PART      fake R6: key the held item's joint (PART on a Motor6D from the hand) with the clip's Flick and Twist
                     channels (R6OnR15.keyHeld); the rig must hold the item
    --tip NAME       the attachment, part or bone whose fastest moment the first marker is checked against (a blade's tip)
    --feet A,B       the parts or bones that plant; --soles measures each one's sole as the floor point straight below it at
                     rest (the lowest visible part's bottom), for joints above the soles such as a creature's ankles. A
                     deltas clip that names its own Feet (creature_clips' save: the last bone of each limb that plants and
                     its contact point, ClipImport.soles) needs neither; given, they replace the clip's
    --ignore A,B     audit rules to skip (AnimationInspector's names: slide, end-offset, float). A deltas clip's own Ignore
                     (creature_clips writes ['slide'] for a shot whose legs are meant to drag) is skipped as well, and the
                     line printed for it says so
    --sheet DIR      also pose each clip along its length on the rig (AnimationInspector.sheet, the same feet), capture it
                     as DIR/<clip>.jpg and clear the sheet; Studio's viewport must be showing
    --keep           leave the sequences in ServerStorage.__ClipImport for AnimationInspector.sheet; run `clean` later
    --publish        UPLOADS each clip that built with no error, on a rig that lacks none of its parts, as an Animation
                     asset, from Studio itself (AssetService:CreateAssetAsync on the sequence: no file sent, no key), to
                     --group ID or --user ID: the experience's owner (game.CreatorType and game.CreatorId), since an
                     animation plays only in its creator's experiences. Studio refuses an owner that is not the open
                     place's own, and any owner in a place never published, unless --other-owner is passed. One clip
                     goes up at a time and its review is read (Studio's Open Cloud tool, asset:read) before the next:
                     a rejected one stops the batch (exit 2), one still under review after --wait (180) seconds too
                     (exit 3), and so does an upload that did not answer (exit 1: it may have gone through, so run
                     again in the same Studio session; the built sequences are left for it until `clean`). An asset
                     can be archived, never deleted: only on the owner's go-ahead
    --manifest FILE  the receipt (studio_publish.Ledger), needed with --publish: each id with the clip's rig, Loop,
                     Priority, GroundSpeed and marker names, and a hash of what shapes the sequence (clip_hash: the
                     motion, the clip's name, its markers, Loop, the priority and the body it was built on). It only
                     grows; this owner's same sequence is found in it and not uploaded again, wherever the rig or the
                     clip's file was moved to; a clip whose GroundSpeed alone changed has its entry updated with no
                     upload. It has no default and must exist (a receipt that is not found knows no id, and every
                     clip would go up again): --new-receipt starts one where nothing was published before. Keep it
                     with the masters; it can be the file creature_studio.py publish keeps
    --studio NAME    which Studio, when several are open

A clip's sidecar .json (r6_rig.export) gives its Markers (seconds; the list of times of one that repeats, a Footstep), Loop and
the feet's IK targets; the first marker is checked
against the swing's fastest moment. Prints a line a clip (keys, policy findings, audit errors and warnings, KB) and the
findings; exit 1 when any clip has an error. One clip a Studio call: a long clip's keys are a few hundred KB of JSON."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studio_mcp  # noqa: E402
import studio_publish  # noqa: E402

FOLDER = '__ClipImport'

BUILD = r'''--@use ClipImport, R6OnR15, AnimationInspector
local HttpService = game:GetService("HttpService")
local Players = game:GetService("Players")
local data = HttpService:JSONDecode(__DATA__)
local info = HttpService:JSONDecode(__INFO__)
local job = HttpService:JSONDecode(__JOB__)
local folder = game.ServerStorage:FindFirstChild("__FOLDER__")
if not folder then
	folder = Instance.new("Folder")
	folder.Name = "__FOLDER__"
	folder.Archivable = false -- a run that stops midway leaves it: no saved place keeps it
	folder.Parent = game.ServerStorage
end
local function find(path: string?, kind: Enum.HumanoidRigType): Model
	if path and path ~= "" then
		local item: Instance = game
		for name in string.gmatch(path, "[^%.]+") do
			item = assert(item:FindFirstChild(name), "no " .. name .. " under " .. item:GetFullName())
		end
		assert(item:IsA("Model"), path .. " is not a Model")
		return item
	end
	local name = "__" .. kind.Name
	local made = folder:FindFirstChild(name)
	if not made then
		made = Players:CreateHumanoidModelFromDescription(Instance.new("HumanoidDescription"), kind)
		made.Name = name
		made.Parent = folder
	end
	return made :: Model
end
local old = folder:FindFirstChild(job.name)
if old then
	old:Destroy()
end
local loop = info.Loop == true
local priority = (Enum.AnimationPriority :: any)[job.priority or (if loop then "Core" else "Action")]
local report: { [string]: any } = { Policy = 0, Missing = {} }
local sequence: KeyframeSequence, rig: Model
if job.mode == "rbxanim" then
	if job.r15 then
		local seq, missing = ClipImport.rbxanim(find(nil, Enum.HumanoidRigType.R6), data, { Name = job.name, Loop = loop, Priority = priority, Parts = info.Parts })
		rig = find(job.r15, Enum.HumanoidRigType.R15)
		local map = R6OnR15.map(rig)
		sequence = R6OnR15.retarget(map, seq, { Name = job.name, Thin = false })
		seq:Destroy()
		sequence.Loop, sequence.Priority = loop, priority
		if info.Feet then
			report.FeetShort = R6OnR15.plantFeet(map, sequence, info)
		end
		if job.held and info.Channels and (info.Channels.Flick or info.Channels.Twist) then
			report.Held = R6OnR15.keyHeld(map, sequence, { Part = job.held, Flick = info.Channels.Flick or {}, Twist = info.Channels.Twist,
				Fps = info.Fps })
		end
		local findings, text = R6OnR15.check(map, sequence)
		report.Policy, report.PolicyText, report.Missing = #findings, text, missing
	else
		rig = find(job.rig, Enum.HumanoidRigType.R6)
		sequence, report.Missing = ClipImport.rbxanim(rig, data, { Name = job.name, Loop = loop, Priority = priority, Parts = info.Parts })
	end
else
	rig = find(job.rig, Enum.HumanoidRigType.R15)
	sequence, report.Fit = ClipImport.deltas(rig, data, { Name = job.name, Loop = loop, Priority = priority })
end
local markers = {}
for name, at in info.Markers or {} do
	if typeof(at) == "table" then -- a marker that repeats (Footstep): its times
		for index, t in at do
			AnimationInspector.setMarker(sequence, name, t, index > 1)
		end
	else
		AnimationInspector.setMarker(sequence, name, at)
	end
	table.insert(markers, name)
end
table.sort(markers, function(a, b) return a == "Hit" and b ~= "Hit" or (a ~= "Hit" and b ~= "Hit" and a < b) end)
sequence.Parent = folder
local options: { [string]: any } = { Looped = loop, Markers = if #markers > 0 then markers else nil }
if job.feet then
	options.Feet = job.feet
	if job.soles then
		options.Soles = AnimationInspector.soles(rig, job.feet)
	end
elseif job.mode == "deltas" and data.Feet then -- the clip's own: the last bone of each limb that plants, and its contact
	local soles = ClipImport.soles(rig, data)
	local feet = {}
	for name in soles do
		table.insert(feet, name)
	end
	table.sort(feet)
	if #feet > 0 then
		options.Feet, options.Soles, report.Feet = feet, soles, feet
	end
end
if job.ignore then
	options.Ignore = job.ignore
end
if job.tip then
	options.Tip = job.tip
end
if job.locomotion then
	options.Locomotion = true
end
report.Audit = AnimationInspector.audit(rig, sequence, options).Text
report.Keys = #sequence:GetKeyframes()
if job.sheet then
	local ok, sheet = pcall(AnimationInspector.sheet, rig, sequence, options)
	if ok then
		report.Sheet = { Camera = sheet.Camera, LookAt = sheet.LookAt }
	else
		report.SheetError = tostring(sheet)
	end
end
return HttpService:JSONEncode(report)
'''

CLEAR = '''--@use AnimationInspector
pcall(AnimationInspector.clear)
return "clear"'''


PUBLISH = r'''local HttpService = game:GetService("HttpService")
local job = HttpService:JSONDecode(__JOB__)
''' + studio_publish.GUARD + r'''
owned(job.owner)
local id, again = upload(job.key, function()
	local folder = game:GetService("ServerStorage"):FindFirstChild("__FOLDER__")
	local sequence = if folder then folder:FindFirstChild(job.name) else nil
	if not sequence then
		error("publish: no sequence named " .. job.name .. " was built", 0)
	end
	local result, made = game:GetService("AssetService"):CreateAssetAsync(sequence, Enum.AssetType.Animation, {
		Name = job.asset,
		Description = job.description,
		CreatorId = job.owner.Id,
		CreatorType = if job.owner.Group then Enum.AssetCreatorType.Group else Enum.AssetCreatorType.User,
	})
	if result ~= Enum.CreateAssetResult.Success or typeof(made) ~= "number" then
		error(string.format("publish: %s was not created: %s %s", job.name, tostring(result), tostring(made)), 0)
	end
	return made
end)
return HttpService:JSONEncode({ Id = id, Again = again })
'''


def last(path):
    """The last name of a dotted path as Studio reads it (Workspace.Pet, and Workspace.Pet. with its stray dot), or None."""
    names = [name for name in (path or '').split('.') if name]
    return names[-1] if names else None


def keyed(info, job):
    """What Studio keys into a sequence besides its motion, as the build script reads it: (Loop, the priority's name)."""
    loop = info.get('Loop') is True
    return loop, job['priority'] or ('Core' if loop else 'Action')


def clip_hash(mode, name, data, info, job):
    """A hash of what shapes the sequence Studio builds, so a clip is uploaded again only when that changed: a deltas
    clip's Rest, Samples and Fps (its GroundSpeed, Feet and Ignore are read by the audit and the game, never keyed), an
    .rbxanim's keys and its whole sidecar; with the clip's name (the sequence's own), the markers, Loop and the priority
    as built, and the body it was built on. A rig is known by its name, the last of its path: its own joints hold the
    clip's poses, so moved to another folder it is the same rig and its clips are not sent again. An R15 that an R6 clip
    is carried onto (--r15) is known by its whole path, since its proportions shape every key and a path is all that
    is known of them here; the flag alone is the default R15, another body again. --held counts only where the build
    keys it: on that R15 route, for a clip whose sidecar has a Flick or a Twist channel."""
    core = [data.get('Rest'), data.get('Samples'), data.get('Fps')] if mode == 'deltas' else [data, info]
    loop, priority = keyed(info, job)
    if mode == 'rbxanim' and job['r15'] is not None:  # the build's `if job.r15`: the flag alone ("") is a default R15
        body = ['r15', '.'.join(name for name in job['r15'].split('.') if name)]
        channels = info.get('Channels')  # as Luau reads them: all but nil and false is true
        swung = isinstance(channels, dict) and any(channels.get(k) is not None and channels.get(k) is not False for k in ('Flick', 'Twist'))
        held = job['held'] if job['held'] is not None and swung else None
    else:
        body, held = ['rig', last(job['rig'])], None
    return studio_publish.digest(mode, name, core, info.get('Markers') or {}, loop, priority, body, held)


def publish(s, studio, mode, name, data, info, job, a, out):
    """Uploads the sequence just built as an Animation asset of the owner, unless the receipt or this Studio session holds
    this same sequence for that owner already, then reads its review. Returns 0, or the exit code that stops the batch: 1
    the receipt could not be written, 2 rejected, 3 still under review."""
    owner, key = a.owner
    ledger = a.ledger
    # named for the body the sequence was built on, by the same branch as its hash: an R6 clip carried onto an R15 is that R15's
    rig = (last(a.r15) or 'R15') if mode == 'rbxanim' and a.r15 is not None else (last(a.rig) or '')
    asset = f'{rig}_{name}' if rig else name
    made = clip_hash(mode, name, data, info, job)
    loop, priority = keyed(info, job)
    fields = {'rig': rig, 'clip': name, 'Loop': loop, 'Priority': priority, 'GroundSpeed': info.get('GroundSpeed'),
              'Markers': sorted(info.get('Markers') or {})}
    item = ledger.find(key, 'animation', made)
    if item:
        if any(item.get(k) != v for k, v in fields.items()):  # what a game reads beside the id changed, the motion did not
            try:
                ledger.keep(item, **fields)
            except OSError as exc:
                print(f'    the receipt {ledger.path} could not be brought up to date ({exc}): its entry keeps the old values',
                      file=sys.stderr)
        print(f"    animation {item['id']} holds this clip already: not uploaded again")
    else:
        try:
            ledger.check()
        except OSError as exc:
            print(f'    not uploaded: the receipt {ledger.path} cannot be written ({exc})', file=sys.stderr)
            return 1
        sent = {'name': name, 'asset': asset, 'description': f'{name}, built by clip_import.py', 'owner': owner,
                'key': studio_publish.mark(key, made)}
        code = PUBLISH.replace('__FOLDER__', FOLDER).replace('__JOB__', long_string(json.dumps(sent)))
        try:
            reply = json.loads(studio_mcp.luau(s, studio, code, a.timeout))
            number = int(reply['Id'])
        except RuntimeError as exc:
            if studio_publish.ended(exc):
                raise  # the script's own refusal: nothing was sent, and build() prints its line
            a.unanswered = True
            studio_publish.unanswered(f'the animation {asset}', exc)
        except (SystemExit, ValueError, KeyError, TypeError) as exc:  # no answer, or one that names no id
            a.unanswered = True
            studio_publish.unanswered(f'the animation {asset}', exc)
        entry = dict(owner=key, kind='animation', name=asset, hash=made, id=number, **fields)
        try:
            item = ledger.add(**entry)  # kept before a word is printed: output that fails (a closed pipe) must not lose it
        except OSError as exc:
            print(f'    animation {number} is uploaded, but the receipt {ledger.path} could not be written ({exc}). Add this to its '
                  f'"uploads" by hand before running again: {json.dumps(entry)}', file=sys.stderr)
            return 1
        print(f'    animation {number}: uploaded earlier in this Studio session (its answer was lost then)' if reply.get('Again')
              else f'    uploaded: animation {number} (kept in {ledger.path})')
    a.kept.append(studio_publish.mark(key, made))
    return studio_publish.settle(s, studio, ledger, item, f'the animation {asset}', a.wait)


def out_dir(path, asked=None):
    """Where a clip's .rbxm and audit go: `asked`, else a `clips` folder beside the source, or the source's own folder when
    that is already named clips (clips/Hop.clip.json was saved into clips/clips)."""
    here = Path(path).parent
    named = Path(path).resolve().parent.name  # a bare file name run from inside clips has '.' for a parent
    return Path(asked) if asked else here if named.lower() == 'clips' else here / 'clips'


def long_string(text):
    eq = '='
    while f']{eq}]' in text:
        eq += '='
    return f'[{eq}[{text}]{eq}]'


def rbxanim_data(path):
    """The .rbxanim's frames as compact JSON: { t, kfs = { { t, kf = { [part] = 12 numbers, or {12, style, direction} } } } }."""
    raw = json.loads(zlib.decompress(Path(path).read_bytes()))
    frames = []
    for frame in raw['kfs']:
        kf = {}
        for part, value in frame['kf'].items():
            numbers, *easing = value if isinstance(value[0], list) else (value,)
            numbers = [round(x, 6) for x in numbers]
            kf[part] = [numbers, *easing] if easing and easing != ['Linear', 'Out'] else numbers
        frames.append({'t': round(frame['t'], 6), 'kf': kf})
    return {'t': raw['t'], 'kfs': frames}


def sidecar(path):
    side = Path(path).with_suffix('.json')
    if Path(path).suffix == '.json':
        data = json.loads(side.read_text(encoding='utf-8'))
        return {'Loop': data.get('Loop', False), 'Markers': data.get('Markers', {}), 'Priority': data.get('Priority'),
                'GroundSpeed': data.get('GroundSpeed'), 'Ignore': data.get('Ignore')}
    return json.loads(side.read_text(encoding='utf-8')) if side.is_file() else {}


def capture(s, studio, sheet, path, timeout):
    """One capture from the camera a sheet names, written beside `path` as .jpg or .png by what came back. None: no picture."""
    result = s.call('screen_capture', {'studio_id': studio, 'capture_id': 'ScreenCapture_1', 'camera_position': sheet['Camera'],
                                       'look_at_position': sheet['LookAt']}, timeout)
    for c in result.get('content', []):
        if c.get('type') == 'image':
            data = base64.b64decode(c['data'])
            shot = Path(str(path) + ('.png' if data[:4] == b'\x89PNG' else '.jpg'))
            shot.parent.mkdir(parents=True, exist_ok=True)
            shot.write_bytes(data)
            return shot
    return None


def build(s, studio, mode, path, a):
    name = Path(path).name.split('.')[0]
    if a.strip and name.startswith(a.strip):
        name = name[len(a.strip):]
    data = rbxanim_data(path) if mode == 'rbxanim' else json.loads(Path(path).read_text(encoding='utf-8'))
    if mode == 'deltas' and not (isinstance(data, dict) and isinstance(data.get('Rest'), dict) and isinstance(data.get('Samples'), list)):
        print(f"{Path(path).name}: not a clip: a deltas clip holds Rest and Samples (creature_clips' save or blender_anim.deltas writes one)",
              file=sys.stderr)
        return False
    info = sidecar(path)
    job = {'mode': mode, 'name': name, 'rig': a.rig, 'r15': a.r15, 'priority': a.priority or info.get('Priority'),
           'feet': a.feet.split(',') if a.feet else None, 'soles': a.soles, 'held': a.held, 'tip': a.tip,
           # the flag's rules and the clip's own (a drag that is meant: creature_clips' shot(drag=) saves Ignore: ['slide'])
           'ignore': sorted(set((a.ignore.split(',') if a.ignore else []) + list(info.get('Ignore') or []))) or None,
           'sheet': bool(a.sheet),
           'locomotion': name in (a.locomotion or '').split(',') or bool(info.get('GroundSpeed'))}
    code = (BUILD.replace('__FOLDER__', FOLDER).replace('__DATA__', long_string(json.dumps(data, separators=(',', ':'))))
            .replace('__INFO__', long_string(json.dumps(info))).replace('__JOB__', long_string(json.dumps(job))))
    report = json.loads(studio_mcp.luau(s, studio, code, a.timeout))
    out = out_dir(path, a.out)
    out.mkdir(parents=True, exist_ok=True)
    size = studio_mcp.save(s, studio, f'ServerStorage.{FOLDER}.{name}', out / f'{name}.rbxm', a.timeout)
    (out / f'{name}.audit.txt').write_text((report.get('PolicyText') or '') + '\n\n' + report['Audit'], encoding='utf-8')
    lines = report['Audit'].splitlines()
    errors = [x.strip() for x in lines if 'ERROR' in x]
    warns = [x.strip() for x in lines if 'WARN' in x]
    extra = ''
    if report.get('Missing'):
        extra += f'; the rig lacks {report["Missing"]}'
    if info.get('GroundSpeed'):
        extra += f'; made for {info["GroundSpeed"]:g} studs/s'
    if report.get('Feet'):
        extra += f'; {len(report["Feet"])} feet from the clip'
    if info.get('Ignore'):
        extra += f"; the clip skips {', '.join(info['Ignore'])}"
    if report.get('Fit') is not None:
        extra += f'; fit {report["Fit"]:.4f} studs'
        if report['Fit'] > 0.05:
            errors.append(f'the bones sit {report["Fit"]:.3f} studs from the clip\'s rig: not the rig it was made on')
    if report.get('Held'):
        extra += f'; {job["held"]} keyed on {report["Held"]} keys'
    if report.get('FeetShort'):
        extra += f'; feet short of their targets by up to {report["FeetShort"]:.3f} studs'
    if report.get('Policy'):
        errors.append(f'{report["Policy"]} joint-policy findings (R6OnR15.check): see the audit file')
    print(f'{name}: {report["Keys"]} keys, {size // 1024} KB, policy {report.get("Policy", 0)}, {len(errors)} errors, '
          f'{len(warns)} warnings; markers {sorted(info.get("Markers", {}))}{extra}')
    for x in errors + warns:
        print('   ', x[:220])
    if a.sheet:
        shot = capture(s, studio, report['Sheet'], Path(a.sheet) / name, a.timeout) if report.get('Sheet') else None
        print('    sheet:', shot or report.get('SheetError') or 'Studio returned no picture: is its viewport showing?')
        studio_mcp.luau(s, studio, CLEAR, a.timeout)
    if a.publish:
        if errors:
            print('    not uploaded: a clip with an error is fixed first')
        elif report.get('Missing'):
            print(f'    not uploaded: the rig lacks {report["Missing"]}, whose motion would be dropped: publish from the rig the clip '
                  f'was made on')
            return False
        else:
            try:
                a.stop = publish(s, studio, mode, name, data, info, job, a, out)
            except RuntimeError as exc:  # Studio refused the upload: its own line, and the rest of the run goes on
                print('    not uploaded: ' + studio_publish.said(exc).splitlines()[-1][-300:], file=sys.stderr)
                return False
            if a.stop:
                return False
    return not errors


def main(argv=None):
    sys.stdout.reconfigure(encoding='utf-8')
    if hasattr(sys.stderr, 'reconfigure'):  # a name this console cannot write is printed with a ?, never an error mid-run
        sys.stderr.reconfigure(errors='replace')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('mode', choices=['rbxanim', 'deltas', 'clean'])
    ap.add_argument('files', nargs='*')
    ap.add_argument('--rig')
    ap.add_argument('--r15', nargs='?', const='')
    ap.add_argument('--out')
    ap.add_argument('--strip')
    ap.add_argument('--priority', choices=['Action', 'Core', 'Idle', 'Movement'])
    ap.add_argument('--locomotion')
    ap.add_argument('--feet')
    ap.add_argument('--soles', action='store_true')
    ap.add_argument('--sheet')
    ap.add_argument('--held')
    ap.add_argument('--tip')
    ap.add_argument('--ignore')
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--publish', action='store_true')
    ap.add_argument('--group')
    ap.add_argument('--user')
    ap.add_argument('--manifest')
    ap.add_argument('--new-receipt', action='store_true')
    ap.add_argument('--wait', type=float, default=180)
    ap.add_argument('--other-owner', action='store_true')
    ap.add_argument('--studio', default=os.environ.get('STUDIO_ID'))
    ap.add_argument('--timeout', type=float, default=600)
    a = ap.parse_args(argv)
    a.owner, a.ledger, a.kept, a.stop, a.unanswered = None, None, [], 0, False
    if a.publish:
        try:
            a.owner = studio_publish.owner(a.group, a.user, a.other_owner)
            a.ledger = studio_publish.receipt(a.manifest, a.new_receipt)
        except SystemExit as exc:
            raise SystemExit(f'--publish: {exc}')
    s = studio_mcp.Server()
    studio = None
    try:
        studio = s.studio(a.studio)
        ok = True
        if a.mode != 'clean':
            for path in a.files:
                ok = build(s, studio, a.mode, path, a) and ok
                if a.stop:  # an upload was rejected, is still under review, or left the receipt unwritten: nothing more goes up
                    break
        studio_publish.forget(s, studio, a.kept, a.timeout)
        return a.stop or (0 if ok else 1)
    except RuntimeError as exc:  # Studio refused a build: its own line, without the call stack before it
        print(f'{a.mode}: {studio_publish.said(exc)}', file=sys.stderr)
        return 1
    finally:
        try:  # whatever stopped the run, the sequences it built do not stay in the place
            if studio and a.unanswered:  # but an upload that did not answer may still be reading the one it sends
                print(f'the sequences stay in ServerStorage.{FOLDER} for the upload that did not answer: run `clip_import.py clean` once '
                      f'Studio is idle', file=sys.stderr)
            elif studio and (a.mode == 'clean' or not a.keep):
                studio_mcp.luau(s, studio, f'''--@use AnimationInspector
pcall(AnimationInspector.clear)
local f = game.ServerStorage:FindFirstChild("{FOLDER}")
if f then f:Destroy() end
return "clean"''', a.timeout)
        except (RuntimeError, SystemExit):
            pass
        s.close()


if __name__ == '__main__':
    sys.exit(main())
