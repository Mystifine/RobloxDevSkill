"""The creature tools' Studio side, without Studio: creature_studio.py's flags, bundle expectations and colour-map bands, and
clip_import.py's reading of a world-delta clip (its priority, its ground speed, the fit to the rig). Studio calls are faked."""
import argparse
import base64
import builtins
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cs = load('creature_studio')
ci = load('clip_import')


def sent(code, name):
    """The JSON a script template was given as its `name` value."""
    head = f'local {name} = HttpService:JSONDecode('
    start = code.index(head) + len(head)
    eq = code[start + 1:code.index('[', start + 1)]
    return json.loads(code[start + len(eq) + 2:code.index(f']{eq}])', start)])


def unsqueeze(data):
    try:
        from compression import zstd
        return zstd.decompress(data)
    except ImportError:
        import zstandard
        return zstandard.ZstdDecompressor().decompress(data)


class Flags(unittest.TestCase):
    def test_map_ids_take_decal_numbers_and_content_ids(self):
        self.assertEqual(cs.map_ids('Color=123,Rough=rbxassetid://456'), {'Color': 123, 'Rough': 'rbxassetid://456'})
        self.assertEqual(cs.map_ids(' color = 7 , GLOW=rbxassetid://9 ,'), {'Color': 7, 'Glow': 'rbxassetid://9'})
        self.assertIsNone(cs.map_ids(''))
        self.assertIsNone(cs.map_ids(None))

    def test_a_slot_roblox_does_not_have_or_an_empty_id_stops(self):
        for text in ('Colour=1', 'Color=', 'Color', 'Albedo=5', '=5'):
            with self.assertRaises(SystemExit, msg=text):
                cs.map_ids(text)

    def test_a_vector_flag_is_three_numbers(self):
        self.assertEqual(cs.triple('0,0,-1'), [0.0, 0.0, -1.0])
        self.assertEqual(cs.triple(' 1.5, 2 ,3e0'), [1.5, 2.0, 3.0])
        self.assertIsNone(cs.triple(None))
        self.assertIsNone(cs.triple(''))
        for text in ('0,0', '1,2,3,4', 'x,y,z', '1;2;3'):
            with self.assertRaises(SystemExit, msg=text):
                cs.triple(text)

    def test_a_long_string_never_closes_early(self):
        for text in ('plain', 'has ]] inside', 'has ]=] and ]==] too'):
            s = cs.long_string(text)
            eq = s[1:s.index('[', 1)]
            self.assertTrue(s.startswith(f'[{eq}[') and s.endswith(f']{eq}]'))
            self.assertNotIn(f']{eq}]', text)

    def test_squeezed_pixels_come_back_whole(self):
        raw = bytes(range(256)) * 64
        data, compressed = cs.squeeze(raw)
        self.assertEqual(unsqueeze(data) if compressed else data, raw)
        if compressed:
            self.assertLess(len(data), len(raw))


class Expect(unittest.TestCase):
    def test_the_audit_expects_the_weighted_bones_the_height_and_the_triangles(self):
        bundle = {'Size': [1.2, 3.4, 5.6], 'Faces': 1242,
                  'Bones': [{'Name': 'Root', 'Weighted': False}, {'Name': 'Hips', 'Weighted': True}, {'Name': 'Head'}]}
        self.assertEqual(cs.expect(bundle), {'Bones': ['Hips', 'Head'], 'Height': 3.4, 'Triangles': 1242})


# what Studio puts before the message of a script that stopped on its own error
STACK = 'sabuiltin_Assistant.rbxm.Assistant.Tools.ExecuteLuauTool:101: sabuiltin.Util.CommandExecution:54: '


class FakeServer:
    def studio(self, name):
        return name or 'studio'

    def close(self):
        pass


class Preview(unittest.TestCase):
    """main('preview') against a faked Studio: what each call was sent."""

    def bundle(self, folder, width, height):
        pixels = bytes((x * 7 + y * 13) % 256 for y in range(height) for x in range(width * 4))
        (folder / 'Pet_Color.rgba').write_bytes(pixels)
        bundle = {'Name': 'Pet', 'Vertices': 3, 'Faces': 1, 'Size': [1, 2, 3], 'Centre': [0, 1, 0], 'Floor': 0.0,
                  'P': 'cA==', 'N': 'bg==', 'UV': 'dQ==', 'F': 'Zg==', 'BI': 'aQ==', 'BW': 'dw==',
                  'Bones': [{'Name': 'Root', 'Parent': 0, 'Head': [0, 0, 0], 'Weighted': False},
                            {'Name': 'Body', 'Parent': 1, 'Head': [0, 1, 0], 'Weighted': True}],
                  'Maps': {'Color': {'File': 'Pet_Color.rgba', 'W': width, 'H': height},
                           'Rough': {'File': 'Pet_Rough.rgba', 'W': width, 'H': height}}}
        path = folder / 'Pet.creature.json'
        path.write_text(json.dumps(bundle), encoding='utf-8')
        return path, pixels

    def run_preview(self, path, *flags, errors=0):
        calls = []

        def luau(server, studio, code, timeout):
            job = sent(code, 'job')
            data = sent(code, 'bundle') if 'local bundle = ' in code else None
            if 'CreatureRig.paint(' in code:
                head = 'CreatureRig.paint(model, HttpService:JSONDecode('
                start = code.index(head) + len(head)
                eq = code[start + 1:code.index('[', start + 1)]
                data = json.loads(code[start + len(eq) + 2:code.index(f']{eq}])', start)])
                calls.append(('paint', job, data))
                return 'ok'
            if data is not None:
                calls.append(('preview', job, data))
                return f'{job["parent"]}.{job["name"]}'
            calls.append(('setup', job, None))
            return json.dumps({'Did': 'RootPart made', 'Audit': 'CreatureRig audit: ok', 'Errors': errors})

        out = io.StringIO()
        with mock.patch.object(cs.studio_mcp, 'Server', FakeServer), mock.patch.object(cs.studio_mcp, 'luau', luau), \
                contextlib.redirect_stdout(out):
            code = cs.main(['preview', str(path), *flags])
        return code, calls, out.getvalue()

    def test_the_mesh_goes_once_then_the_colour_map_then_the_setup(self):
        with tempfile.TemporaryDirectory() as folder:
            path, pixels = self.bundle(Path(folder), 8, 6)
            code, calls, text = self.run_preview(path, '--at', '1,2,3', '--front', '0,0,-1')
        self.assertEqual(code, 0)
        self.assertEqual([c[0] for c in calls], ['preview', 'paint', 'setup'])
        kind, job, data = calls[0]
        self.assertEqual(job, {'parent': 'Workspace', 'name': 'Pet', 'at': [1.0, 2.0, 3.0]})
        self.assertEqual(data['P'], {'B': 'cA=='}, 'buffers travel as {B = base64}, which JSONDecode turns into buffers')
        self.assertNotIn('Maps', data)
        kind, job, band = calls[1]
        self.assertEqual((job['path'], band['W'], band['H'], band['Y'], band['Rows']), ('Workspace.Pet', 8, 6, 0, 6))
        got = base64.b64decode(band['B'])
        self.assertEqual(unsqueeze(got) if band['Z'] else got, pixels)
        kind, job, _ = calls[2]
        self.assertEqual(job['expect'], {'Bones': ['Body'], 'Height': 2, 'Triangles': 1})
        self.assertEqual(job['options'], {'front': [0.0, 0.0, -1.0], 'anchored': True, 'collide': True, 'collider': None, 'double': True})
        self.assertTrue(job['setup'])
        self.assertIn('not shown in a preview: Rough', text)
        self.assertIn('Workspace.Pet: 3 vertices, 1 triangles, 2 bones, colour map sent', text)

    def test_a_colour_map_that_is_missing_or_short_is_one_line_before_studio_is_asked(self):
        with tempfile.TemporaryDirectory() as folder:
            path, _ = self.bundle(Path(folder), 8, 6)   # its Rough map has no file, and a preview never reads it
            for change, said in ((lambda f: f.write_bytes(b'short'), "the Color map's file holds 5 bytes where 8 x 6 pixels are 192"),
                                 (lambda f: f.unlink(), "the Color map's file Pet_Color.rgba is missing")):
                change(Path(folder) / 'Pet_Color.rgba')
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    code, calls, _ = self.run_preview(path)
                self.assertEqual((code, calls, err.getvalue().strip()), (1, [], f'preview: {said}. Nothing was built'))

    def test_a_file_that_is_no_bundle_is_one_line_before_studio_is_asked(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, text in (('gone.json', None), ('list.json', '[1, 2]'), ('short.json', '{"Name": "Pet"}'), ('bad.json', 'not json')):
                path = Path(folder) / name
                if text is not None:
                    path.write_text(text, encoding='utf-8')
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    code, calls, _ = self.run_preview(path)
                self.assertEqual((code, calls), (1, []), name)
                self.assertTrue(err.getvalue().startswith(f'preview: {path} is no bundle of creature_kit ('), err.getvalue())
                self.assertEqual(err.getvalue().count('\n'), 1)

    def test_shells_travel_with_the_mesh_as_buffers_and_are_named(self):
        with tempfile.TemporaryDirectory() as folder:
            path, _ = self.bundle(Path(folder), 8, 6)
            bundle = json.loads(path.read_text(encoding='utf-8'))
            bundle['Shells'] = [{'Name': 'Dome', 'Bone': 'Body', 'Color': [198, 226, 205], 'Transparency': 0.65, 'Material': 'Glass',
                                 'Vertices': 3, 'Faces': 1, 'At': [0, 1, 0], 'P': 'cA==', 'N': 'bg==', 'F': 'Zg=='}]
            path.write_text(json.dumps(bundle), encoding='utf-8')
            code, calls, text = self.run_preview(path)
        self.assertEqual(code, 0)
        shell = calls[0][2]['Shells'][0]
        self.assertEqual((shell['P'], shell['N'], shell['F']), ({'B': 'cA=='}, {'B': 'bg=='}, {'B': 'Zg=='}))
        self.assertEqual((shell['Name'], shell['Bone'], shell['At']), ('Dome', 'Body', [0, 1, 0]))
        self.assertIn('shells held: Dome on Body', text)
        self.assertEqual(calls[2][1]['expect']['Triangles'], 1, "the audit expects the creature's own triangles, not the shell's")

    def test_a_large_map_goes_in_bands_that_cover_every_row_once(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(cs, 'BAND', 100):
            path, pixels = self.bundle(Path(folder), 8, 10)  # 32 bytes a row: 3 rows a band of 100 bytes
            code, calls, _ = self.run_preview(path)
        bands = [c[2] for c in calls if c[0] == 'paint']
        self.assertEqual([(b['Y'], b['Rows']) for b in bands], [(0, 3), (3, 3), (6, 3), (9, 1)])
        whole = b''.join(unsqueeze(base64.b64decode(b['B'])) if b['Z'] else base64.b64decode(b['B']) for b in bands)
        self.assertEqual(whole, pixels)

    def test_a_row_wider_than_a_band_still_goes_a_row_a_call(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(cs, 'BAND', 10):
            path, _ = self.bundle(Path(folder), 8, 3)
            _, calls, _ = self.run_preview(path)
        self.assertEqual([(c[2]['Y'], c[2]['Rows']) for c in calls if c[0] == 'paint'], [(0, 1), (1, 1), (2, 1)])

    def test_flags_reach_the_setup_and_an_audit_error_is_the_exit_code(self):
        with tempfile.TemporaryDirectory() as folder:
            path, _ = self.bundle(Path(folder), 4, 4)
            code, calls, _ = self.run_preview(path, '--name', 'Cub', '--parent', 'ServerStorage', '--unanchored', '--no-collide',
                                              '--single-sided', '--collider', '2,3,4', '--no-setup', errors=2)
        self.assertEqual(code, 1)
        self.assertEqual(calls[0][1]['name'], 'Cub')
        self.assertEqual(calls[0][1]['parent'], 'ServerStorage')
        job = calls[-1][1]
        self.assertEqual(job['path'], 'ServerStorage.Cub')
        self.assertFalse(job['setup'])
        self.assertEqual(job['options'], {'front': None, 'anchored': False, 'collide': False, 'collider': [2.0, 3.0, 4.0], 'double': False})


class SetupAndAudit(unittest.TestCase):
    def run_main(self, argv):
        calls = []

        def luau(server, studio, code, timeout):
            calls.append(sent(code, 'job'))
            if 'CreatureRig.hold(' in code:
                return 'held'
            return json.dumps({'Did': '', 'Audit': 'ok', 'Errors': 0}) if 'CreatureRig.audit(' in code else 'removed x'

        with mock.patch.object(cs.studio_mcp, 'Server', FakeServer), mock.patch.object(cs.studio_mcp, 'luau', luau), \
                contextlib.redirect_stdout(io.StringIO()):
            return cs.main(argv), calls

    def test_setup_carries_the_maps_and_audit_never_does(self):
        code, calls = self.run_main(['setup', 'Workspace.Pet', '--maps', 'Color=11,Normal=rbxassetid://12'])
        self.assertEqual(code, 0)
        self.assertEqual(calls[0]['maps'], {'Color': 11, 'Normal': 'rbxassetid://12'})
        self.assertTrue(calls[0]['setup'])
        self.assertIsNone(calls[0]['expect'])
        code, calls = self.run_main(['audit', 'Workspace.Pet', '--maps', 'Color=11'])
        self.assertIsNone(calls[0]['maps'])
        self.assertFalse(calls[0]['setup'])

    def test_audit_with_a_bundle_checks_against_it(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'Pet.creature.json'
            path.write_text(json.dumps({'Size': [1, 2.5, 3], 'Faces': 900, 'Bones': [{'Name': 'Body', 'Weighted': True}]}), encoding='utf-8')
            _, calls = self.run_main(['audit', 'Workspace.Pet', '--bundle', str(path)])
        self.assertEqual(calls[0]['expect'], {'Bones': ['Body'], 'Height': 2.5, 'Triangles': 900})

    def test_hold_sends_the_part_and_its_bone_and_needs_both(self):
        code, calls = self.run_main(['hold', 'Workspace.Pet', '--part', 'Workspace.Dome', '--bone', 'Head'])
        self.assertEqual((code, calls), (0, [{'path': 'Workspace.Pet', 'part': 'Workspace.Dome', 'bone': 'Head'}]))
        for argv in (['hold', 'Workspace.Pet', '--part', 'Workspace.Dome'], ['hold', 'Workspace.Pet', '--bone', 'Head']):
            with self.assertRaises(SystemExit):
                self.run_main(argv)

    def test_a_refusal_in_studio_is_one_line_and_exit_1(self):
        def luau(server, studio, code, timeout):
            raise RuntimeError('sabuiltin_Assistant.rbxm.Assistant.Tools.ExecuteLuauTool:101: sabuiltin.Util.CommandExecution:54: '
                               'hold: Workspace.Pet has no bone named Nose')

        err = io.StringIO()
        with mock.patch.object(cs.studio_mcp, 'Server', FakeServer), mock.patch.object(cs.studio_mcp, 'luau', luau), \
                contextlib.redirect_stderr(err):
            code = cs.main(['hold', 'Workspace.Pet', '--part', 'Workspace.Dome', '--bone', 'Nose'])
        self.assertEqual(code, 1)
        self.assertEqual(err.getvalue().strip(), 'hold: Workspace.Pet has no bone named Nose')

    def test_remove_sends_only_the_path(self):
        code, calls = self.run_main(['remove', 'Workspace.Pet'])
        self.assertEqual((code, calls), (0, [{'path': 'Workspace.Pet'}]))


class FakeStudio:
    """A Studio that keeps what a real one would between calls: whether the model is a preview or a published rig, the ids
    it gave out (they never repeat), the uploads it remembers for this session, and each asset's review."""

    def __init__(self):
        self.calls, self.number, self.sent, self.model = [], 1000, {}, None
        self.audits = []       # the errors of each audit in turn (0 when it runs out)
        self.lost = None       # 'mesh' or 'map': that upload goes through once and its answer never arrives
        self.hung = None       # 'mesh' or 'map': that upload's caller gives up while it is still running in Studio
        self.running = {}      # the uploads still running: each key with the id it gets when finish() lets it end
        self.refuse = None     # 'mesh' or 'map': Studio refuses that upload once
        self.unreachable = None  # 'mesh' or 'map': that upload goes through, and what comes back is a bare tool error
        self.states = {}       # asset id -> its review ('Approved' when it is not named)

    def finish(self):
        """Every upload that was still running ends, and Studio remembers its id for the session."""
        self.sent.update(self.running)
        self.running = {}

    def luau(self, server, studio, code, timeout):
        job = sent(code, 'job')
        kinds = (('mesh', 'CreatureRig.publishMesh('), ('map', 'CreatureRig.publishMap('), ('stage', 'CreatureRig.stage('),
                 ('adopt', 'CreatureRig.adopt('), ('paint', 'CreatureRig.paint('), ('preview', 'CreatureRig.preview('),
                 ('forget', 'forget(job.keys)'))
        kind = next((k for k, mark in kinds if mark in code), 'audit')
        self.calls.append((kind, job))
        if kind in ('mesh', 'map'):
            if 'owned(job.owner)' not in code or 'upload(job.key, function()' not in code:
                raise AssertionError('an upload script without its guard')
            if self.refuse == kind:
                self.refuse = None
                raise RuntimeError(STACK + 'publish: Pet was not created: Enum.CreateAssetResult.PermissionDenied nil')
            if job['key'] in self.sent:
                return json.dumps({'Id': str(self.sent[job['key']]), 'Again': True})
            if job['key'] in self.running:
                raise RuntimeError(STACK + 'publish: an upload of this same data began 12 s ago in this Studio session and has not '
                                   'answered. Let it finish, then run this again: its id is picked up, not sent twice')
            self.number += 1
            if self.hung == kind:
                self.hung = None
                self.running[job['key']] = self.number
                raise SystemExit('tools/call: no reply in 600 s (the code may still be running in Studio)')
            self.sent[job['key']] = self.number
            if self.lost == kind:
                self.lost = None
                raise SystemExit('tools/call: no reply in 600 s (the code may still be running in Studio)')
            if self.unreachable == kind:
                self.unreachable = None
                raise RuntimeError('Target is not reachable\nNo OnInvoke handler responded')
            return json.dumps({'Id': str(self.number), 'Again': False})
        if kind == 'forget':
            for key in job['keys']:
                self.sent.pop(key, None)
            return 'ok'
        if kind == 'preview':
            if self.model == 'published':
                raise RuntimeError(STACK + f'{job["parent"]}.{job["name"]} is not a preview: remove it yourself or pass --name')
            self.model = 'preview'
            return f'{job["parent"]}.{job["name"]}'
        if kind == 'adopt':
            if not job['more']:
                self.model = 'published'
            return 'the published assets'
        if kind == 'audit':
            return json.dumps({'Did': 'RootPart made' if job['setup'] else '', 'Audit': 'CreatureRig audit',
                               'Errors': self.audits.pop(0) if self.audits else 0})
        return 'ok'

    def moderation(self, server, studio, asset):
        self.calls.append(('review', asset))
        return self.states.get(asset, 'Approved')

    def kinds(self, *only):
        return [c[0] for c in self.calls if not only or c[0] in only]

    def uploads(self):
        return [(c[0], c[1].get('part') or c[1].get('slot')) for c in self.calls if c[0] in ('mesh', 'map')]


class Publish(unittest.TestCase):
    """main('publish') against a Studio that remembers: what is uploaded, in what order, and what is never sent twice."""

    def bundle(self, folder, size=(8, 6), rough=b'', name='Pet', mesh='cA==', shells=(), slots=('Color', 'Rough')):
        w, h = size
        colour = bytes((x * 7 + y * 13) % 256 for y in range(h) for x in range(w * 4))
        (folder / f'{name}_Color.rgba').write_bytes(colour)
        (folder / f'{name}_Rough.rgba').write_bytes(rough or bytes(w * h * 4))
        bundle = {'Name': name, 'Vertices': 3, 'Faces': 1, 'Size': [1, 2, 3], 'Centre': [0, 1, 0], 'Floor': 0.0,
                  'P': mesh, 'N': 'bg==', 'UV': 'dQ==', 'F': 'AAABAAIA', 'BI': 'aQ==', 'BW': 'dw==',   # F: one triangle, 0 1 2
                  'Bones': [{'Name': 'Root', 'Parent': 0, 'Head': [0, 0, 0], 'Weighted': False},
                            {'Name': 'Body', 'Parent': 1, 'Head': [0, 1, 0], 'Weighted': True}],
                  'Shells': [{'Name': q, 'Bone': 'Body', 'Color': [1, 2, 3], 'Transparency': 0.5, 'Material': 'Glass', 'Vertices': 3,
                              'Faces': 1, 'At': [0, 0, 0], 'P': 'cQ==', 'N': 'bg==', 'F': 'AAABAAIA'} for q in shells],
                  'Maps': {slot: {'File': f'{name}_{file}.rgba', 'W': w, 'H': h} for slot, file in zip(slots, ('Color', 'Rough'))}}
        path = folder / f'{name}.creature.json'
        path.write_text(json.dumps(bundle), encoding='utf-8')
        return path

    def run_publish(self, studio, path, *flags, first=None):
        """(exit code, what was printed, what went to stderr); the calls are in studio.calls, which starts empty. The
        receipt, which has no default, is kept beside the bundle under the creature's name unless a flag names it, and a
        receipt that is not there yet is started (--new-receipt), as a first publish says."""
        studio.calls = []
        if '--manifest' not in flags:
            name = json.loads(Path(path).read_text(encoding='utf-8'))['Name']
            flags = (*flags, '--manifest', str(Path(path).with_name(f'{name}.assets.json')))
        if not Path(flags[flags.index('--manifest') + 1]).exists() and '--new-receipt' not in flags and first is not False:
            flags = (*flags, '--new-receipt')
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cs.studio_mcp, 'Server', FakeServer), mock.patch.object(cs.studio_mcp, 'luau', studio.luau), \
                mock.patch.object(cs.studio_publish, 'moderation', studio.moderation), \
                mock.patch.object(cs.studio_publish.time, 'sleep', lambda seconds: None), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cs.main(['publish', str(path), *flags])
        return code, out.getvalue(), err.getvalue()

    def receipt(self, folder, name='Pet.assets.json'):
        return json.loads((Path(folder) / name).read_text(encoding='utf-8'))['uploads']

    def test_a_mesh_hashes_alike_however_its_triangles_are_ordered(self):
        def part(faces):
            raw = b''.join(i.to_bytes(2, 'little') for face in faces for i in face)
            return {'P': {'B': 'cA=='}, 'N': {'B': 'bg=='}, 'F': {'B': base64.b64encode(raw).decode('ascii')}}

        first = cs.mesh_hash(part([(0, 1, 2), (2, 1, 3), (4, 5, 6)]), ('P', 'N', 'F'), ['bones'])
        self.assertEqual(first, cs.mesh_hash(part([(4, 5, 6), (0, 1, 2), (2, 1, 3)]), ('P', 'N', 'F'), ['bones']), 'another order')
        self.assertEqual(first, cs.mesh_hash(part([(1, 2, 0), (3, 2, 1), (6, 4, 5)]), ('P', 'N', 'F'), ['bones']), 'another first corner')
        self.assertNotEqual(first, cs.mesh_hash(part([(0, 2, 1), (2, 1, 3), (4, 5, 6)]), ('P', 'N', 'F'), ['bones']), 'a triangle wound the other way')
        self.assertNotEqual(first, cs.mesh_hash(part([(0, 1, 2), (2, 1, 3)]), ('P', 'N', 'F'), ['bones']), 'a triangle less')
        self.assertNotEqual(first, cs.mesh_hash(part([(0, 1, 2), (2, 1, 3), (4, 5, 6)]), ('P', 'N', 'F'), ['other bones']))

    def test_the_owner_is_named_once_by_a_positive_number_before_studio_is_asked(self):
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            for flags in ((), ('--group', '5', '--user', '6'), ('--group', 'Studio'), ('--user', '0')):
                studio = FakeStudio()
                with self.assertRaises(SystemExit) as stop:
                    self.run_publish(studio, path, *flags)
                self.assertIn('--group ID or --user ID', str(stop.exception))
                self.assertEqual(studio.calls, [])
            for flags in (('--no-setup',), ('--maps', 'Color=5')):
                with self.assertRaises(SystemExit) as stop:
                    self.run_publish(FakeStudio(), path, '--group', '5', *flags)
                self.assertIn('drop --no-setup and --maps', str(stop.exception))

    def test_the_receipt_is_named_and_has_no_default(self):
        # a receipt beside the bundle would go when its review folder is cleared, and the next run would upload it all again
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            studio = FakeStudio()
            with mock.patch.object(cs.studio_mcp, 'Server', FakeServer), mock.patch.object(cs.studio_mcp, 'luau', studio.luau),                     self.assertRaises(SystemExit) as stop:
                cs.main(['publish', str(path), '--group', '77'])
            self.assertIn('publish: name the receipt, --manifest FILE', str(stop.exception))
            self.assertEqual((studio.calls, sorted(p.name for p in Path(folder).glob('*.json'))), ([], ['Pet.creature.json']))
            # a receipt that is not found (a mistyped name, another working folder) knows no id: the run stops before Studio
            book = Path(folder) / 'kept' / 'uploads.json'
            with self.assertRaises(SystemExit) as stop:
                self.run_publish(studio, path, '--group', '77', '--manifest', str(book), first=False)
            self.assertIn(f'publish: the receipt {book.resolve()} does not exist', str(stop.exception))
            self.assertIn('pass --new-receipt to start one there', str(stop.exception))
            self.assertEqual((studio.calls, book.parent.exists()), ([], False))
            code, text, _ = self.run_publish(studio, path, '--group', '77', '--manifest', str(book), '--new-receipt')
            self.assertEqual((code, [u['id'] for u in json.loads(book.read_text(encoding='utf-8'))['uploads']]), (0, [1001, 1002, 1003]))
            self.assertIn(f'ids kept in {book.resolve()}', text)
            # said of a receipt that holds uploads, the flag is a mistake: nothing is asked of Studio
            with self.assertRaises(SystemExit) as stop:
                self.run_publish(studio, path, '--group', '77', '--manifest', str(book), '--new-receipt')
            self.assertIn('holds 3 uploads already: drop --new-receipt', str(stop.exception))
            self.assertEqual(studio.calls, [])
            # a first run that stopped before its first upload left an empty receipt: the same command may be run again
            empty = Path(folder) / 'empty.json'
            empty.write_text('{"uploads": []}', encoding='utf-8')
            code, _, _ = self.run_publish(FakeStudio(), path, '--group', '77', '--manifest', str(empty), '--new-receipt')
            self.assertEqual(code, 0)

    def test_an_upload_answered_by_a_bare_tool_error_may_have_gone_through(self):
        # "Target is not reachable" can come back while the script still runs: it is no refusal, and nothing more is sent
        studio = FakeStudio()
        studio.unreachable = 'mesh'
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            with self.assertRaises(SystemExit) as stop:
                self.run_publish(studio, path, '--group', '77')
            self.assertEqual((stop.exception.code, studio.uploads(), self.receipt(folder)), (1, [('mesh', 'Pet')], []))
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit):
                cs.studio_publish.unanswered('the mesh Pet', RuntimeError('Target is not reachable\nNo OnInvoke handler responded'))
            self.assertIn('publish: no answer from the call that uploads the mesh Pet (No OnInvoke handler responded)', err.getvalue())
            self.assertIn('run this again here once Studio is idle', err.getvalue())
            code, text, _ = self.run_publish(studio, path, '--group', '77')
            self.assertEqual((code, [u['id'] for u in self.receipt(folder)], studio.number), (0, [1001, 1002, 1003], 1003))
            self.assertIn('the mesh Pet: asset 1001, uploaded earlier in this Studio session', text)
        # an answer that names no id is no answer either
        studio = FakeStudio()
        real = studio.luau
        studio.luau = lambda server, name, code, timeout: 'ok' if 'CreatureRig.publishMesh(' in code else real(server, name, code, timeout)
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(SystemExit) as stop:
            self.run_publish(studio, self.bundle(Path(folder)), '--group', '77')
        self.assertEqual(stop.exception.code, 1)

    def test_the_mesh_goes_first_and_is_audited_before_each_map_goes_in_turn(self):
        studio = FakeStudio()
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            code, text, _ = self.run_publish(studio, path, '--group', '77', '--at', '1,2,3')
            kept = self.receipt(folder)
        self.assertEqual(code, 0)
        self.assertEqual(studio.kinds(), ['preview', 'paint', 'audit', 'mesh', 'review', 'adopt', 'audit', 'stage', 'map', 'review',
                                          'stage', 'map', 'review', 'adopt', 'forget', 'audit'])
        mesh = studio.calls[3][1]
        self.assertEqual((mesh['path'], mesh['part'], mesh['name'], mesh['owner']),
                         ('Workspace.Pet', 'Pet', 'Pet', {'Id': 77, 'Group': True, 'Other': False}))
        first, last = (c[1] for c in studio.calls if c[0] == 'adopt')
        self.assertEqual((first['meshes'], first['maps'], first['more']), ({'Pet': '1001'}, None, True), 'ids travel as text')
        self.assertEqual((last['meshes'], last['more']), ({}, False))
        self.assertEqual(last['maps'], {'Color': 'rbxassetid://1002', 'Rough': 'rbxassetid://1003'})
        self.assertEqual([(c[1]['slot'], c[1]['name']) for c in studio.calls if c[0] == 'map'], [('Color', 'Pet_color'), ('Rough', 'Pet_rough')])
        self.assertEqual([(u['kind'], u['id'], u['owner'], u['state'], u['name']) for u in kept],
                         [('mesh', 1001, 'group:77', 'Approved', 'Pet'), ('map', 1002, 'group:77', 'Approved', 'Pet_color'),
                          ('map', 1003, 'group:77', 'Approved', 'Pet_rough')])
        self.assertEqual((kept[0]['creature'], kept[0]['part'], kept[1]['slot']), ('Pet', 'Pet', 'Color'))
        self.assertEqual(studio.sent, {}, 'Studio forgets the ids once the receipt holds them')
        self.assertEqual(sorted(studio.calls[-2][1]['keys']), sorted('group_77_' + u['hash'] for u in kept), 'under the owner and the data')
        self.assertFalse(studio.calls[-1][1]['setup'], 'the last call is the audit of the published rig')
        self.assertIn('uploaded the mesh Pet: asset 1001', text)
        self.assertNotIn('not shown in a preview', text)

    def test_a_shell_goes_after_the_body_is_audited_and_under_the_creatures_name(self):
        studio = FakeStudio()
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder), shells=('Dome',))
            code, text, _ = self.run_publish(studio, path, '--group', '77')
            self.assertEqual(code, 0)
            self.assertEqual(studio.kinds('mesh', 'adopt', 'audit', 'map'),
                             ['audit', 'mesh', 'adopt', 'audit', 'mesh', 'adopt', 'map', 'map', 'adopt', 'audit'])
            shell = [c[1] for c in studio.calls if c[0] == 'mesh'][1]
            self.assertEqual((shell['part'], shell['name']), ('Dome', 'Pet_Dome'))
            adopts = [c[1] for c in studio.calls if c[0] == 'adopt']
            self.assertEqual([(sorted(j['meshes']), j['more']) for j in adopts], [(['Pet'], True), (['Dome'], True), ([], False)])
            # a body that fails its audit on the asset leaves the shell and the maps unsent
            studio, path = FakeStudio(), self.bundle(Path(folder), shells=('Dome',), mesh='cg==')
            studio.audits = [0, 1]
            code, _, err = self.run_publish(studio, path, '--group', '77', '--manifest', str(Path(folder) / 'other.json'))
        self.assertEqual(code, 1)
        self.assertEqual(studio.uploads(), [('mesh', 'Pet')])
        self.assertIn('Nothing else was uploaded', err)

    def test_a_second_run_uploads_nothing_and_a_changed_map_goes_alone_with_a_new_id(self):
        studio = FakeStudio()
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            self.run_publish(studio, path, '--user', '9')
            # the published rig still stands: the run stops at the preview, before any upload
            code, _, err = self.run_publish(studio, path, '--user', '9')
            self.assertEqual((code, studio.uploads()), (1, []))
            self.assertIn('is not a preview', err)
            studio.model = None         # the place was not saved, or the model was removed
            code, text, _ = self.run_publish(studio, path, '--user', '9')
            self.assertEqual((code, studio.uploads(), studio.kinds('review')), (0, [], []), 'no upload and no review: all approved')
            self.assertIn('the mesh Pet is asset 1001 already: not uploaded again', text)
            self.assertEqual(studio.calls[-3][1]['maps'], {'Color': 'rbxassetid://1002', 'Rough': 'rbxassetid://1003'})
            self.bundle(Path(folder), rough=bytes([9]) * (8 * 6 * 4))
            studio.model = None
            code, text, _ = self.run_publish(studio, path, '--user', '9')
            self.assertEqual(studio.uploads(), [('map', 'Rough')])
            self.assertEqual(studio.calls[-3][1]['maps'], {'Color': 'rbxassetid://1002', 'Rough': 'rbxassetid://1004'})
            kept = self.receipt(folder)
        self.assertEqual([u['id'] for u in kept], [1001, 1002, 1003, 1004], 'the receipt only grows: the old map keeps its line')

    def test_owners_in_turn_and_creatures_of_one_name_never_erase_each_others_ids(self):
        studio = FakeStudio()
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            book = str(Path(folder) / 'all.json')
            counts = []
            for flags in (('--group', '77'), ('--user', '9'), ('--group', '77'), ('--user', '9')):
                studio.model = None
                self.run_publish(studio, path, '--manifest', book, *flags)
                counts.append(len(studio.uploads()))
            self.assertEqual(counts, [3, 3, 0, 0], 'each owner uploads once')
            # another creature that is also named Pet, with another mesh and the same maps
            other = Path(folder) / 'other'
            other.mkdir()
            twin = self.bundle(other, mesh='cg==')
            counts = []
            for bundle in (twin, path, twin, path):
                studio.model = None
                self.run_publish(studio, bundle, '--manifest', book, '--group', '77')
                counts.append(studio.uploads())
            self.assertEqual(counts, [[('mesh', 'Pet')], [], [], []], 'its mesh once; the maps are the same data, found under any name')

    def test_a_rejection_stops_everything_after_it_and_is_never_sent_again(self):
        studio = FakeStudio()
        studio.states = {1002: 'Rejected'}
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            code, _, err = self.run_publish(studio, path, '--group', '77')
            self.assertEqual(code, 2)
            self.assertEqual(studio.kinds()[3:], ['mesh', 'review', 'adopt', 'audit', 'stage', 'map', 'review'])
            self.assertIn('the Color map 1002 was rejected by moderation', err)
            studio.states = {}
            code, _, err = self.run_publish(studio, path, '--group', '77')
            self.assertEqual((code, studio.uploads()), (2, []), 'the same file is not sent again')
            self.assertEqual(studio.kinds('adopt'), ['adopt'], 'the mesh is taken again, the maps never')

    def test_an_asset_still_under_review_stops_the_run_and_the_next_run_asks_again(self):
        studio = FakeStudio()
        studio.states = {1001: 'Reviewing'}
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            code, _, err = self.run_publish(studio, path, '--group', '77', '--wait', '0')
            self.assertEqual((code, studio.kinds()[3:]), (3, ['mesh', 'review']))
            self.assertIn('is still Reviewing after 0 s. Run this again later', err)
            studio.states = {}
            code, _, _ = self.run_publish(studio, path, '--group', '77')
            self.assertEqual((code, studio.uploads()[:1]), (0, [('map', 'Color')]), 'the mesh is not uploaded twice')
            self.assertEqual(studio.calls[3], ('review', 1001))

    def test_a_review_that_cannot_be_read_is_asked_for_four_times_then_said(self):
        studio = FakeStudio()
        studio.states = {1001: None, 1002: None, 1003: None}
        with tempfile.TemporaryDirectory() as folder:
            code, text, _ = self.run_publish(studio, self.bundle(Path(folder)), '--group', '77')
        self.assertEqual(code, 0)
        self.assertEqual(text.count('its review cannot be read from here'), 3)
        self.assertEqual(studio.calls.count(('review', 1001)), 4)

    def test_an_upload_whose_answer_was_lost_is_picked_up_and_not_sent_twice(self):
        studio = FakeStudio()
        studio.lost = 'mesh'
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            with self.assertRaises(SystemExit):
                self.run_publish(studio, path, '--group', '77')
            self.assertEqual(self.receipt(folder), [], 'the receipt exists and holds nothing yet')
            code, text, _ = self.run_publish(studio, path, '--group', '77')
            kept = self.receipt(folder)
        self.assertEqual(code, 0)
        self.assertIn('the mesh Pet: asset 1001, uploaded earlier in this Studio session', text)
        self.assertEqual([u['id'] for u in kept], [1001, 1002, 1003], 'one mesh asset, not two')
        self.assertEqual(studio.number, 1003)

    def test_an_upload_still_running_is_never_sent_again_beside_it(self):
        # a call goes on in Studio after its caller gave up, and a second call runs beside it (both measured)
        studio = FakeStudio()
        studio.hung = 'mesh'
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            with self.assertRaises(SystemExit):
                self.run_publish(studio, path, '--group', '77')
            code, _, err = self.run_publish(studio, path, '--group', '77')
            self.assertEqual((code, studio.number), (1, 1001), 'the same mesh is not sent beside the upload still running')
            self.assertEqual(err.strip(), 'publish: an upload of this same data began 12 s ago in this Studio session and has not answered. '
                                          'Let it finish, then run this again: its id is picked up, not sent twice')
            self.assertEqual(self.receipt(folder), [])
            studio.finish()
            code, text, _ = self.run_publish(studio, path, '--group', '77')
            kept = self.receipt(folder)
        self.assertEqual(code, 0)
        self.assertIn('the mesh Pet: asset 1001, uploaded earlier in this Studio session', text)
        self.assertEqual(([u['id'] for u in kept], studio.number), ([1001, 1002, 1003], 1003), 'one mesh asset, not two')

    def test_a_refused_upload_is_one_line_and_an_unwritten_receipt_names_the_id(self):
        studio = FakeStudio()
        studio.refuse = 'mesh'
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            code, _, err = self.run_publish(studio, path, '--group', '77')
            self.assertEqual((code, err.strip()), (1, 'publish: Pet was not created: Enum.CreateAssetResult.PermissionDenied nil'))
            # the upload goes through and the receipt cannot take it: the id is said, with the line to add by hand
            real = cs.studio_publish.Ledger.add

            def full(ledger, **item):
                ledger.items.append(item)
                raise OSError(28, 'No space left on device')

            with mock.patch.object(cs.studio_publish.Ledger, 'add', full):
                code, text, err = self.run_publish(studio, path, '--group', '77')
            self.assertIs(cs.studio_publish.Ledger.add, real)
        self.assertEqual(code, 1)
        self.assertIn('the mesh Pet is uploaded as asset 1001, but the receipt', err)
        self.assertIn('"id": 1001', err)
        self.assertEqual(studio.uploads(), [('mesh', 'Pet')], 'nothing more goes up without a receipt')

    def test_an_id_is_kept_before_a_word_about_it_is_printed(self):
        # output piped into a reader that has left raises at the next print: the receipt must hold the id by then
        studio = FakeStudio()
        with tempfile.TemporaryDirectory() as folder:
            path = self.bundle(Path(folder))
            said = builtins.print

            def closed(*words, **how):
                if words and str(words[0]).startswith('uploaded the mesh'):
                    raise BrokenPipeError(32, 'Broken pipe')
                said(*words, **how)

            with mock.patch.object(builtins, 'print', closed), self.assertRaises(BrokenPipeError):
                self.run_publish(studio, path, '--group', '77')
            self.assertEqual([(u['kind'], u['id']) for u in self.receipt(folder)], [('mesh', 1001)])
            code, text, _ = self.run_publish(studio, path, '--group', '77')
            self.assertEqual((code, [u['id'] for u in self.receipt(folder)], studio.number), (0, [1001, 1002, 1003], 1003))
            self.assertIn('the mesh Pet is asset 1001 already: not uploaded again', text)

    def test_what_can_be_refused_is_refused_before_the_first_upload(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'afile').write_text('not a folder', encoding='utf-8')
            # what the bundle itself shows is refused before Studio is asked for anything: not even a preview is built
            cases = (({'size': (2048, 1)}, 'Color map is 2048 x 1, and a map over 1,024 pixels a side'),
                     ({'slots': ('Colour', 'Rough')}, 'the map Colour is none of Color, Rough, Metal, Normal, Glow'),
                     ({'shells': ('Pet',)}, 'two parts are named Pet'),
                     ({'shells': ('Lens', 'Lens')}, 'two parts are named Lens'))
            for how, said in cases:
                studio = FakeStudio()
                code, _, err = self.run_publish(studio, self.bundle(folder, **how), '--group', '77')
                self.assertEqual((code, studio.kinds()), (1, []), said)
                self.assertIn(said, err)
                self.assertIn('Nothing was uploaded', err)
            path = self.bundle(folder)
            for file, short, missing in (('Pet_Rough.rgba', "the Rough map's file holds 5 bytes where 8 x 6 pixels are 192",
                                          "the Rough map's file Pet_Rough.rgba is missing"),
                                         ('Pet_Color.rgba', "the Color map's file holds 5 bytes where 8 x 6 pixels are 192",
                                          "the Color map's file Pet_Color.rgba is missing")):
                whole = (folder / file).read_bytes()
                (folder / file).write_bytes(b'short')
                studio = FakeStudio()
                code, _, err = self.run_publish(studio, path, '--group', '77')
                self.assertEqual((code, studio.kinds(), err.strip()), (1, [], f'publish: {short}. Nothing was uploaded'))
                (folder / file).unlink()
                studio = FakeStudio()
                code, _, err = self.run_publish(studio, path, '--group', '77')
                self.assertEqual((code, studio.kinds(), err.strip()), (1, [], f'publish: {missing}. Nothing was uploaded'))
                (folder / file).write_bytes(whole)
            # the receipt is checked once the preview stands, before the first upload
            studio = FakeStudio()
            code, _, err = self.run_publish(studio, self.bundle(folder), '--group', '77', '--manifest', str(folder / 'afile' / 'assets.json'))
            self.assertEqual((code, studio.uploads(), studio.kinds('stage')), (1, [], []))
            self.assertIn('cannot be written', err)
            self.assertIn('Nothing was uploaded', err)
            studio = FakeStudio()
            studio.audits = [1]
            code, _, err = self.run_publish(studio, self.bundle(folder), '--group', '77')
            self.assertEqual((code, studio.kinds()), (1, ['preview', 'paint', 'audit']))
            self.assertIn('the preview has audit errors. Nothing was uploaded', err)
            (folder / 'Pet.assets.json').write_text('{"Pet": {"owner": "group:77"}', encoding='utf-8')
            with self.assertRaises(SystemExit) as stop:
                self.run_publish(FakeStudio(), self.bundle(folder), '--group', '77')
            self.assertIn('is not a receipt of uploads', str(stop.exception))


class DeltaClips(unittest.TestCase):
    """clip_import's reading of a creature clip (creature_clips.py writes it; blender_anim.deltas' shape)."""

    CLIP = {'Name': 'Run', 'Loop': True, 'Priority': 'Movement', 'Fps': 60, 'Rest': {}, 'Samples': [],
            'Markers': {'Footstep': [0.0, 0.0333, 0.1333, 0.1667]}, 'GroundSpeed': 16.0}

    def flags(self, **over):
        base = dict(strip=None, rig='Workspace.Pet', r15=None, priority=None, feet=None, soles=False, held=None, tip=None,
                    ignore=None, locomotion=None, out=None, sheet=None, timeout=5, publish=False, group=None, user=None, manifest=None,
                    owner=None, ledger=None, kept=[], stop=0, wait=0, other_owner=False, unanswered=False)
        base.update(over)
        return argparse.Namespace(**base)

    def build(self, clip, name='PetRun.json', report=None, server=None, sheet=False, state=None, **over):
        """state: what Studio keeps between calls when it publishes: {'number': the last id given, 'sent': the uploads it
        remembers, 'refuse': refuse the next upload, 'lost': lose the next upload's answer, 'review': every asset's review}."""
        seen = {'codes': []}
        state = state if state is not None else {'number': 554, 'sent': {}}

        def luau(server, studio, code, timeout):
            seen['codes'].append(code)
            if 'JSONDecode' not in code:  # the call that clears a sheet carries no job
                return 'clear'
            if 'Enum.AssetType.Animation' in code:
                job = sent(code, 'job')
                seen.setdefault('published', []).append(job)
                if 'owned(job.owner)' not in code or 'upload(job.key, function()' not in code:
                    raise AssertionError('an upload script without its guard')
                if state.get('refuse'):
                    state['refuse'] = False
                    raise RuntimeError('Studio said\n' + STACK + 'publish: PetRun was not created: Enum.CreateAssetResult.PermissionDenied nil')
                if job['key'] in state['sent']:
                    return json.dumps({'Id': str(state['sent'][job['key']]), 'Again': True})
                state['number'] += 1
                state['sent'][job['key']] = state['number']
                if state.get('lost'):
                    state['lost'] = False
                    raise SystemExit('tools/call: no reply in 5 s (the code may still be running in Studio)')
                if state.get('unreachable'):
                    state['unreachable'] = False
                    raise RuntimeError('Target is not reachable\nNo OnInvoke handler responded')
                return json.dumps({'Id': str(state['number']), 'Again': False})
            seen['job'], seen['info'], seen['data'] = sent(code, 'job'), sent(code, 'info'), sent(code, 'data')
            return json.dumps(report or {'Audit': 'Feet: planted\nok', 'Keys': 17, 'Fit': 0.0, 'Missing': [], 'Policy': 0})

        def save(server, studio, path, target, timeout):
            seen['saved'] = (path, Path(target).name)
            return 11 * 1024

        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / name
            path.write_text(json.dumps(clip), encoding='utf-8')
            if sheet:
                over['sheet'] = str(Path(folder) / 'sheets')
            if over.get('publish') and not over.get('manifest'):  # the receipt has no default: here it lies with the built clips
                over['manifest'] = str(Path(folder) / 'clips' / 'animations.json')
            if over.get('publish'):  # main opens the receipt once for the run
                over['ledger'] = ci.studio_publish.Ledger(over['manifest'])
            flags = self.flags(**dict(over, kept=[]))
            with mock.patch.object(ci.studio_mcp, 'luau', luau), mock.patch.object(ci.studio_mcp, 'save', save), \
                    mock.patch.object(ci.studio_publish, 'moderation', lambda s, studio, asset: state.get('review', 'Approved')), \
                    mock.patch.object(ci.studio_publish.time, 'sleep', lambda seconds: None), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                ok = ci.build(server, 'studio', 'deltas', path, flags)
            seen['stop'], seen['err'], seen['unanswered'] = flags.stop, err.getvalue(), flags.unanswered
            seen['files'] = sorted(p.name for p in (Path(folder) / 'clips').iterdir())
            book = Path(over.get('manifest') or Path(folder) / 'clips' / 'animations.json')
            seen['book'] = json.loads(book.read_text(encoding='utf-8')) if book.is_file() else None
            shots = Path(folder) / 'sheets'
            seen['sheets'] = {p.name: p.read_bytes() for p in shots.iterdir()} if shots.is_dir() else {}
        return ok, seen, out.getvalue()

    GROUP = ({'Id': 77, 'Group': True, 'Other': False}, 'group:77')
    USER = ({'Id': 77, 'Group': False, 'Other': False}, 'user:77')

    def test_publish_uploads_a_clean_clip_once_and_keeps_what_a_game_needs(self):
        state = {'number': 554, 'sent': {}}
        with tempfile.TemporaryDirectory() as keep:
            book = str(Path(keep) / 'animations.json')
            ok, seen, text = self.build(self.CLIP, publish=True, owner=self.GROUP, manifest=book, state=state)
            self.assertTrue(ok)
            job = seen['published'][0]
            self.assertEqual((job['name'], job['asset'], job['owner']), ('PetRun', 'Pet_PetRun', self.GROUP[0]))
            kept = seen['book']['uploads'][0]
            self.assertEqual((kept['id'], kept['owner'], kept['kind'], kept['rig'], kept['clip'], kept['name'], kept['state']),
                             (555, 'group:77', 'animation', 'Pet', 'PetRun', 'Pet_PetRun', 'Approved'))
            self.assertEqual((kept['Loop'], kept['Priority'], kept['GroundSpeed'], kept['Markers']), (True, 'Movement', 16.0, ['Footstep']))
            self.assertIn('uploaded: animation 555', text)
            ok, seen, text = self.build(self.CLIP, publish=True, owner=self.GROUP, manifest=book, state=state)
            self.assertNotIn('published', seen, 'the same clip is not uploaded twice')
            self.assertIn('animation 555 holds this clip already', text)
            # its ground speed alone changed: the motion is the same, so the entry is brought up to date and nothing goes up
            ok, seen, text = self.build(dict(self.CLIP, GroundSpeed=12.0), publish=True, owner=self.GROUP, manifest=book, state=state)
            self.assertNotIn('published', seen)
            self.assertEqual([(u['id'], u['GroundSpeed']) for u in seen['book']['uploads']], [(555, 12.0)])
            # the motion changed: it goes up, and the first upload keeps its line
            ok, seen, text = self.build(dict(self.CLIP, Samples=[{'T': 0}]), publish=True, owner=self.GROUP, manifest=book, state=state)
            self.assertEqual([u['id'] for u in seen['book']['uploads']], [555, 556])
            # another owner cannot play it: it goes up for that one, and neither erases the other
            ok, seen, text = self.build(self.CLIP, publish=True, owner=self.USER, manifest=book, state=state)
            self.assertEqual(seen['published'][0]['owner'], self.USER[0])
            ok, seen, text = self.build(self.CLIP, publish=True, owner=self.GROUP, manifest=book, state=state)
            self.assertNotIn('published', seen)
        self.assertEqual(state['number'], 557, 'three uploads in six runs')

    def test_two_rigs_with_a_clip_of_one_name_share_a_receipt(self):
        state = {'number': 700, 'sent': {}}
        with tempfile.TemporaryDirectory() as keep:
            book = str(Path(keep) / 'animations.json')
            for rig in ('Workspace.Pet', 'Workspace.Fox', 'Workspace.Pet', 'Workspace.Fox'):
                ok, seen, _ = self.build(self.CLIP, name='Walk.clip.json', rig=rig, publish=True, owner=self.GROUP, manifest=book, state=state)
            kept = seen['book']['uploads']
        self.assertEqual([(u['id'], u['rig'], u['clip'], u['name']) for u in kept],
                         [(701, 'Pet', 'Walk', 'Pet_Walk'), (702, 'Fox', 'Walk', 'Fox_Walk')])
        self.assertEqual(state['number'], 702, 'four runs, two uploads')

    def test_a_rig_moved_to_another_folder_is_the_same_rig_and_its_clip_is_not_sent_again(self):
        state = {'number': 700, 'sent': {}}
        with tempfile.TemporaryDirectory() as keep:
            book = str(Path(keep) / 'animations.json')
            for rig in ('Workspace.Pet', 'ServerStorage.Rigs.Pet', 'ReplicatedStorage.Mobs.Pet'):
                ok, seen, text = self.build(self.CLIP, name='Walk.clip.json', rig=rig, publish=True, owner=self.GROUP, manifest=book, state=state)
            kept = seen['book']['uploads']
        self.assertEqual(([(u['id'], u['rig']) for u in kept], state['number']), ([(701, 'Pet')], 701), 'three runs, one upload')
        self.assertIn('animation 701 holds this clip already', text)

    def test_the_body_a_clip_is_built_on_is_in_its_hash_as_the_build_reads_it(self):
        def made(mode='rbxanim', info=None, **job):
            return ci.clip_hash(mode, 'Slash', {}, info or {}, dict({'priority': None, 'rig': None, 'r15': None, 'held': None}, **job))

        # an R6 clip carried onto an R15 is shaped by that body: the flag alone is the default R15, a path another body
        self.assertNotEqual(made(), made(r15=''), 'the R6 build and its retarget are two sequences')
        self.assertNotEqual(made(r15=''), made(r15='ServerStorage.Rig'))
        self.assertNotEqual(made(r15='ServerStorage.Rig'), made(r15='ServerStorage.Other.Rig'), 'two bodies of one name')
        self.assertEqual(made(r15='ServerStorage.Rig', rig='Workspace.A'), made(r15='ServerStorage.Rig', rig='Workspace.B'),
                         'the retarget reads the R6 clip on a default R6: --rig has no part in it')
        # a rig that holds the poses itself is the same rig wherever it stands
        self.assertEqual(made(rig='Workspace.Hero'), made(rig='ServerStorage.Rigs.Hero'))
        self.assertNotEqual(made(rig='Workspace.Hero'), made(rig='Workspace.Villain'))
        self.assertEqual(made('deltas', rig='Workspace.Pet'), made('deltas', rig='ReplicatedStorage.Mobs.Pet'))
        # a stray dot is read as Studio reads it, never as no rig at all
        self.assertEqual(made('deltas', rig='Workspace.Pet'), made('deltas', rig='Workspace.Pet.'))
        self.assertNotEqual(made('deltas', rig='Workspace.Pet.'), made('deltas'))
        self.assertEqual(made(r15='ServerStorage.Rig'), made(r15='ServerStorage.Rig.'))
        self.assertEqual((ci.last('Workspace.Pet.'), ci.last('Pet'), ci.last(''), ci.last(None)), ('Pet', 'Pet', None, None))

    def test_each_thing_the_build_keys_is_in_the_hash(self):
        # one more upload for each change that makes another sequence, none for a change that makes the same one
        state = {'number': 0, 'sent': {}}
        clip = dict(self.CLIP, Rest={'Body': [0, 1, 0]}, Samples=[{'T': 0.0, 'Body': [0, 1, 0]}])
        changes = (('as it is', {}, {}), ('a marker moved', {'Markers': {'Footstep': [0.0, 0.05, 0.1333, 0.1667]}}, {}),
                   ('a marker renamed', {'Markers': {'Step': [0.0, 0.0333, 0.1333, 0.1667]}}, {}), ('no loop', {'Loop': False}, {}),
                   ('another rest', {'Rest': {'Body': [0, 2, 0]}}, {}), ('another sample', {'Samples': [{'T': 0.0, 'Body': [0, 1.5, 0]}]}, {}),
                   ('another priority', {}, {'priority': 'Action'}), ('another rig', {}, {'rig': 'Workspace.Fox'}))
        with tempfile.TemporaryDirectory() as keep:
            book = str(Path(keep) / 'animations.json')
            for count, (what, change, flags) in enumerate(changes, 1):
                self.build(dict(clip, **change), publish=True, owner=self.GROUP, manifest=book, state=state, **flags)
                self.assertEqual(state['number'], count, what)
            for what, change in (('its ground speed', {'GroundSpeed': 4.0}), ('its feet', {'Feet': {'Foot_L': [0, 0, 0]}}), ('what its audit skips', {'Ignore': ['slide']})):
                self.build(dict(clip, **change), publish=True, owner=self.GROUP, manifest=book, state=state)
                self.assertEqual(state['number'], len(changes), what + ' is no key: the same sequence')

    def test_a_clips_id_is_kept_before_a_word_about_it_is_printed(self):
        state = {'number': 900, 'sent': {}}
        said = builtins.print

        def closed(*words, **how):
            if words and 'uploaded: animation' in str(words[0]):
                raise BrokenPipeError(32, 'Broken pipe')
            said(*words, **how)

        with tempfile.TemporaryDirectory() as keep:
            book = Path(keep) / 'animations.json'
            with mock.patch.object(builtins, 'print', closed), self.assertRaises(BrokenPipeError):
                self.build(self.CLIP, publish=True, owner=self.GROUP, manifest=str(book), state=state)
            self.assertEqual([u['id'] for u in json.loads(book.read_text(encoding='utf-8'))['uploads']], [901])
            ok, seen, text = self.build(self.CLIP, publish=True, owner=self.GROUP, manifest=str(book), state=state)
        self.assertEqual((ok, state['number']), (True, 901))
        self.assertIn('animation 901 holds this clip already', text)

    def test_a_clip_carried_onto_an_r15_is_named_for_that_r15(self):
        # the receipt's rig and the asset's name follow the build, as the hash does: --rig has no part on that route
        flags = self.flags(publish=True, owner=self.GROUP, rig='Workspace.A', r15='ServerStorage.Rig', wait=0)
        calls = []

        def luau(server, studio, code, timeout):
            calls.append(sent(code, 'job'))
            return json.dumps({'Id': '77', 'Again': False})

        for r15, rig, name in (('ServerStorage.Rig', 'Rig', 'Rig_Slash'), ('', 'R15', 'R15_Slash')):
            with tempfile.TemporaryDirectory() as keep:
                flags.r15, flags.ledger, flags.kept = r15, ci.studio_publish.Ledger(Path(keep) / 'uploads.json'), []
                job = {'priority': None, 'rig': flags.rig, 'r15': r15, 'held': None}
                with mock.patch.object(ci.studio_mcp, 'luau', luau), mock.patch.object(ci.studio_publish, 'moderation', lambda *a: 'Approved'), \
                        contextlib.redirect_stdout(io.StringIO()):
                    code = ci.publish(None, 'studio', 'rbxanim', 'Slash', {}, {}, job, flags, Path(keep))
                kept = flags.ledger.items[0]
            self.assertEqual((code, kept['rig'], kept['name'], calls[-1]['asset']), (0, rig, name, name))

    def test_a_held_part_counts_only_where_the_build_keys_it(self):
        def made(mode, info, **job):
            return ci.clip_hash(mode, 'Slash', {}, info, dict({'priority': None, 'rig': None, 'r15': None, 'held': None}, **job))

        swing = {'Channels': {'Flick': [0.0, 0.4, 0.0]}}
        # the build keys the held part's joint on the R15 route alone, and only from a Flick or a Twist channel
        self.assertNotEqual(made('rbxanim', swing, r15='ServerStorage.Rig'), made('rbxanim', swing, r15='ServerStorage.Rig', held='WeaponGrip'))
        self.assertNotEqual(made('rbxanim', swing, r15='ServerStorage.Rig', held='WeaponGrip'), made('rbxanim', swing, r15='ServerStorage.Rig', held='Shield'))
        self.assertNotEqual(made('rbxanim', {'Channels': {'Twist': [0.1]}}, r15=''), made('rbxanim', {'Channels': {'Twist': [0.1]}}, r15='', held='WeaponGrip'))
        for info in ({}, {'Channels': {}}, {'Channels': {'Flick': None, 'Twist': False}}, {'Channels': None}, {'Channels': [1, 2]}):
            self.assertEqual(made('rbxanim', info, r15='ServerStorage.Rig'), made('rbxanim', info, r15='ServerStorage.Rig', held='WeaponGrip'), info)
        # Luau's truth, not Python's: a channel of 0 and a part named "" are read by the build (which then stops on them)
        zero = {'Channels': {'Flick': 0}}
        self.assertNotEqual(made('rbxanim', zero, r15=''), made('rbxanim', zero, r15='', held='WeaponGrip'))
        self.assertNotEqual(made('rbxanim', swing, r15=''), made('rbxanim', swing, r15='', held=''))
        self.assertEqual(made('rbxanim', swing, rig='ServerStorage.Hero'), made('rbxanim', swing, rig='ServerStorage.Hero', held='WeaponGrip'))
        self.assertEqual(made('deltas', swing, rig='Workspace.Pet'), made('deltas', swing, rig='Workspace.Pet', held='Sword'))

    def test_the_receipt_keeps_the_priority_the_sequence_was_built_with(self):
        # a clip that names none is built Core when it loops and Action when it does not: the receipt says so, and naming
        # that same priority later is no other clip
        state = {'number': 0, 'sent': {}}
        with tempfile.TemporaryDirectory() as keep:
            book = str(Path(keep) / 'animations.json')
            loop = {k: v for k, v in self.CLIP.items() if k != 'Priority'}
            self.build(loop, publish=True, owner=self.GROUP, manifest=book, state=state)
            self.build(loop, priority='Core', publish=True, owner=self.GROUP, manifest=book, state=state)
            ok, seen, _ = self.build(dict(loop, Loop=False), name='Bite.json', publish=True, owner=self.GROUP, manifest=book, state=state)
            kept = seen['book']['uploads']
            self.build(loop, priority='Idle', publish=True, owner=self.GROUP, manifest=book, state=state)
        self.assertEqual([(u['clip'], u['Loop'], u['Priority']) for u in kept], [('PetRun', True, 'Core'), ('Bite', False, 'Action')])
        self.assertEqual(state['number'], 3, 'the default named aloud is the same clip; another priority is another')

    def test_what_the_build_keys_into_the_sequence_is_in_its_hash(self):
        state = {'number': 0, 'sent': {}}
        with tempfile.TemporaryDirectory() as keep:
            book = str(Path(keep) / 'animations.json')
            for held in (None, 'Sword', 'Sword', 'Axe'):
                self.build(self.CLIP, held=held, publish=True, owner=self.GROUP, manifest=book, state=state)
        self.assertEqual(state['number'], 1, 'a deltas clip keys no held part: the flag makes no other sequence, and one upload')

    def test_publish_never_uploads_a_clip_with_an_error_or_from_a_rig_that_lacks_a_part(self):
        state = {'number': 0, 'sent': {}}
        report = {'Audit': 'ERROR slide: a planted foot slides', 'Keys': 17, 'Fit': 0.0, 'Missing': [], 'Policy': 0}
        ok, seen, text = self.build(self.CLIP, report=report, publish=True, owner=self.GROUP, state=state)
        self.assertFalse(ok)
        self.assertNotIn('published', seen)
        self.assertIn('not uploaded: a clip with an error is fixed first', text)
        report = {'Audit': 'Feet: planted\nok', 'Keys': 17, 'Fit': 0.0, 'Missing': ['Left Arm'], 'Policy': 0}
        ok, seen, text = self.build(self.CLIP, report=report, publish=True, owner=self.GROUP, state=state)
        self.assertFalse(ok)
        self.assertNotIn('published', seen)
        self.assertIn("not uploaded: the rig lacks ['Left Arm']", text)

        class NoStudio:  # each of these stops before Studio is asked: a regression must fail here, not reach a real one
            def __init__(self):
                raise AssertionError('Studio was asked')

        with mock.patch.object(ci.studio_mcp, 'Server', NoStudio):
            for flags in (['--publish'], ['--publish', '--group', '1', '--user', '2'], ['--publish', '--group', 'Mine'], ['--publish', '--user', '0']):
                with self.assertRaises(SystemExit) as stop:
                    ci.main(['deltas', 'Run.clip.json', '--rig', 'Workspace.Pet', *flags])
                self.assertIn('--group ID or --user ID', str(stop.exception))
            with self.assertRaises(SystemExit) as stop:
                ci.main(['deltas', 'Run.clip.json', '--rig', 'Workspace.Pet', '--publish', '--group', '77'])
            self.assertIn('--publish: name the receipt, --manifest FILE', str(stop.exception))
            with tempfile.TemporaryDirectory() as folder, self.assertRaises(SystemExit) as stop:
                ci.main(['deltas', 'Run.clip.json', '--rig', 'Workspace.Pet', '--publish', '--group', '77', '--manifest', str(Path(folder) / 'gone.json')])
            self.assertIn('--publish: the receipt', str(stop.exception))
            self.assertIn('does not exist', str(stop.exception))

    def test_a_refusal_a_rejection_and_a_long_review_each_say_what_stops(self):
        state = {'number': 800, 'sent': {}, 'refuse': True}
        ok, seen, _ = self.build(self.CLIP, publish=True, owner=self.GROUP, state=state)
        self.assertEqual((ok, seen['stop']), (False, 0), 'this clip failed; the rest of the batch may go on')
        self.assertIn('not uploaded: publish: PetRun was not created', seen['err'])
        state = {'number': 800, 'sent': {}, 'review': 'Rejected'}
        ok, seen, _ = self.build(self.CLIP, publish=True, owner=self.GROUP, state=state)
        self.assertEqual((ok, seen['stop']), (False, 2))
        self.assertIn('the animation Pet_PetRun 801 was rejected by moderation', seen['err'])
        state = {'number': 800, 'sent': {}, 'review': 'Reviewing'}
        ok, seen, _ = self.build(self.CLIP, publish=True, owner=self.GROUP, state=state)
        self.assertEqual((ok, seen['stop']), (False, 3))

    def test_an_upload_whose_answer_was_lost_is_picked_up_and_not_sent_twice(self):
        state = {'number': 900, 'sent': {}, 'lost': True}
        with tempfile.TemporaryDirectory() as keep:
            book = str(Path(keep) / 'animations.json')
            with self.assertRaises(SystemExit):
                self.build(self.CLIP, publish=True, owner=self.GROUP, manifest=book, state=state)
            ok, seen, text = self.build(self.CLIP, publish=True, owner=self.GROUP, manifest=book, state=state)
        self.assertTrue(ok)
        self.assertIn('animation 901: uploaded earlier in this Studio session', text)
        self.assertEqual(([u['id'] for u in seen['book']['uploads']], state['number']), ([901], 901))

    def test_a_bare_tool_error_from_an_upload_stops_the_batch_and_leaves_the_sequences(self):
        # "Target is not reachable" can come back while the upload still runs: it is not "not uploaded"
        calls, state = [], {'number': 0, 'sent': {}}

        def luau(server, studio, code, timeout):
            if 'Enum.AssetType.Animation' in code:
                calls.append('publish')
                job = sent(code, 'job')
                if job['key'] in state['sent']:
                    return json.dumps({'Id': str(state['sent'][job['key']]), 'Again': True})
                state['number'] += 1
                state['sent'][job['key']] = state['number']
                if state['number'] == 1:
                    raise RuntimeError('Target is not reachable\nNo OnInvoke handler responded')
                return json.dumps({'Id': str(state['number']), 'Again': False})
            calls.append('forget' if 'forget(job.keys)' in code else 'clean' if 'return "clean"' in code else 'build')
            return 'ok' if calls[-1] != 'build' else json.dumps({'Audit': 'Feet: planted\nok', 'Keys': 17, 'Fit': 0.0, 'Missing': [], 'Policy': 0})

        def run(folder, *more):
            err = io.StringIO()
            argv = ['deltas', str(Path(folder) / 'Run.clip.json'), str(Path(folder) / 'Walk.clip.json'), '--rig', 'Workspace.Pet', '--publish',
                    '--group', '77', '--wait', '0', '--manifest', str(Path(folder) / 'uploads.json'), *more]
            with mock.patch.object(ci.studio_mcp, 'Server', FakeServer), mock.patch.object(ci.studio_mcp, 'luau', luau), \
                    mock.patch.object(ci.studio_mcp, 'save', lambda *a: 1024), \
                    mock.patch.object(ci.studio_publish, 'moderation', lambda s, studio, asset: 'Approved'), \
                    contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding='utf-8')), contextlib.redirect_stderr(err):
                try:
                    return ci.main(argv), err.getvalue()
                except SystemExit as stop:
                    return stop.code, err.getvalue()

        with tempfile.TemporaryDirectory() as folder:
            for name in ('Run', 'Walk'):
                (Path(folder) / f'{name}.clip.json').write_text(json.dumps(self.CLIP), encoding='utf-8')
            code, err = run(folder, '--new-receipt')
            self.assertEqual((code, calls), (1, ['build', 'publish']), 'the batch stops, and nothing built is destroyed under the upload')
            self.assertIn('no answer from the call that uploads the animation Pet_Run (No OnInvoke handler responded)', err)
            self.assertIn('the sequences stay in ServerStorage.__ClipImport', err)
            self.assertNotIn('not uploaded', err)
            del calls[:]
            code, err = run(folder)
            kept = json.loads((Path(folder) / 'uploads.json').read_text(encoding='utf-8'))['uploads']
        self.assertEqual((code, calls), (0, ['build', 'publish', 'build', 'publish', 'forget', 'clean']))
        self.assertEqual(([(u['clip'], u['id']) for u in kept], state['number']), ([('Run', 1), ('Walk', 2)], 2), 'two clips, two uploads')

    def test_a_build_studio_refuses_is_one_line(self):
        def luau(server, studio, code, timeout):
            if 'return "clean"' in code:
                return 'clean'
            raise RuntimeError(STACK + 'no Pett under Workspace')

        err = io.StringIO()
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'Run.clip.json').write_text(json.dumps(self.CLIP), encoding='utf-8')
            with mock.patch.object(ci.studio_mcp, 'Server', FakeServer), mock.patch.object(ci.studio_mcp, 'luau', luau), \
                    contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding='utf-8')), contextlib.redirect_stderr(err):
                code = ci.main(['deltas', str(Path(folder) / 'Run.clip.json'), '--rig', 'Workspace.Pett'])
        self.assertEqual((code, err.getvalue().strip()), (1, 'deltas: no Pett under Workspace'))

    def test_the_run_cleans_up_whatever_stopped_it(self):
        def run(review, refuse):
            state = {'number': 0, 'sent': {}, 'review': review, 'refuse': refuse}
            calls = []

            def luau(server, studio, code, timeout):
                if 'Enum.AssetType.Animation' in code:
                    calls.append('publish')
                    if state['refuse']:
                        state['refuse'] = False
                        raise RuntimeError(STACK + 'publish: Run was not created: Enum.CreateAssetResult.PermissionDenied nil')
                    state['number'] += 1
                    return json.dumps({'Id': str(state['number']), 'Again': False})
                if 'forget(job.keys)' in code:
                    calls.append('forget')
                    return 'ok'
                if 'return "clean"' in code:
                    calls.append('clean')
                    return 'clean'
                calls.append('build')
                return json.dumps({'Audit': 'Feet: planted\nok', 'Keys': 17, 'Fit': 0.0, 'Missing': [], 'Policy': 0})

            with tempfile.TemporaryDirectory() as folder:
                for name in ('Run', 'Walk'):
                    (Path(folder) / f'{name}.clip.json').write_text(json.dumps(self.CLIP), encoding='utf-8')
                with mock.patch.object(ci.studio_mcp, 'Server', FakeServer), mock.patch.object(ci.studio_mcp, 'luau', luau), \
                        mock.patch.object(ci.studio_mcp, 'save', lambda *a: 1024), \
                        mock.patch.object(ci.studio_publish, 'moderation', lambda s, studio, asset: state['review']), \
                        mock.patch.object(ci.studio_publish.time, 'sleep', lambda seconds: None), \
                        contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding='utf-8')), contextlib.redirect_stderr(io.StringIO()):
                    code = ci.main(['deltas', str(Path(folder) / 'Run.clip.json'), str(Path(folder) / 'Walk.clip.json'), '--rig', 'Workspace.Pet',
                                    '--publish', '--group', '77', '--wait', '0', '--manifest', str(Path(folder) / 'uploads.json'),
                                    '--new-receipt'])
            return code, calls

        self.assertEqual(run('Approved', False), (0, ['build', 'publish', 'build', 'publish', 'forget', 'clean']))
        self.assertEqual(run('Approved', True), (1, ['build', 'publish', 'build', 'publish', 'forget', 'clean']), 'a refusal fails its clip alone')
        self.assertEqual(run('Rejected', False), (2, ['build', 'publish', 'forget', 'clean']), 'a rejection stops the batch, and the clean-up still runs')
        self.assertEqual(run('Reviewing', False), (3, ['build', 'publish', 'forget', 'clean']))

    def test_a_json_file_that_is_no_clip_is_refused_before_studio(self):
        sent_to_studio, err = [], io.StringIO()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'found.json'
            path.write_text(json.dumps({'view': {'azimuth': 0}, 'shape': {}}), encoding='utf-8')
            with mock.patch.object(ci.studio_mcp, 'luau', lambda *a: sent_to_studio.append(a)), contextlib.redirect_stderr(err):
                ok = ci.build(FakeServer(), 'studio', 'deltas', str(path), self.flags())
            self.assertFalse((Path(folder) / 'clips').exists())
        self.assertFalse(ok)
        self.assertEqual(sent_to_studio, [], 'nothing was sent')
        self.assertIn('found.json: not a clip', err.getvalue())

    def test_a_json_clip_is_its_own_sidecar(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'Run.json'
            path.write_text(json.dumps(self.CLIP), encoding='utf-8')
            self.assertEqual(ci.sidecar(path), {'Loop': True, 'Markers': self.CLIP['Markers'], 'Priority': 'Movement', 'GroundSpeed': 16.0, 'Ignore': None})
            path.write_text(json.dumps({'Samples': []}), encoding='utf-8')
            self.assertEqual(ci.sidecar(path), {'Loop': False, 'Markers': {}, 'Priority': None, 'GroundSpeed': None, 'Ignore': None})

    def test_the_clips_own_priority_and_ground_speed_reach_the_audit(self):
        ok, seen, text = self.build(self.CLIP, feet='FootF_L,FootF_R', soles=True, strip='Pet')
        self.assertTrue(ok)
        job = seen['job']
        self.assertEqual((job['name'], job['mode'], job['rig']), ('Run', 'deltas', 'Workspace.Pet'))
        self.assertEqual(job['priority'], 'Movement')
        self.assertTrue(job['locomotion'], 'a clip made for a ground speed is audited as in-place locomotion')
        self.assertEqual((job['feet'], job['soles']), (['FootF_L', 'FootF_R'], True))
        self.assertEqual(seen['info']['Markers'], self.CLIP['Markers'])
        self.assertEqual(seen['data']['Name'], 'Run')
        self.assertEqual(seen['saved'], ('ServerStorage.__ClipImport.Run', 'Run.rbxm'))
        self.assertEqual(seen['files'], ['Run.audit.txt'])
        self.assertIn('Run: 17 keys, 11 KB, policy 0, 0 errors, 0 warnings; markers [\'Footstep\']; made for 16 studs/s; fit 0.0000 studs', text)

    def test_rules_the_clip_asks_to_skip_reach_the_audit_with_the_flags(self):
        ok, seen, text = self.build({**self.CLIP, 'Ignore': ['slide']}, ignore='end-offset')
        self.assertTrue(ok)
        self.assertEqual(seen['job']['ignore'], ['end-offset', 'slide'])
        self.assertIn('; the clip skips slide', text)
        ok, seen, text = self.build(self.CLIP)
        self.assertIsNone(seen['job']['ignore'])
        self.assertNotIn('the clip skips', text)

    def test_a_clip_is_named_by_its_file_up_to_the_first_dot(self):
        _, seen, text = self.build(self.CLIP, name='Pet_Run.clip.json', strip='Pet_')
        self.assertEqual(seen['job']['name'], 'Run')
        self.assertEqual(seen['saved'], ('ServerStorage.__ClipImport.Run', 'Run.rbxm'), 'a dot in the name would break the path')
        self.assertEqual(seen['files'], ['Run.audit.txt'])
        self.assertTrue(text.startswith('Run: 17 keys'))

    def test_the_clips_own_feet_go_to_studio_and_the_flags_replace_them(self):
        clip = {**self.CLIP, 'Feet': {'Tibia1_L': [2.19, -4.41, 0.0], 'Tibia1_R': [-2.19, -4.41, 0.0]}}
        report = {'Audit': 'ok', 'Keys': 17, 'Fit': 0.0, 'Feet': ['Tibia1_L', 'Tibia1_R']}
        _, seen, text = self.build(clip, report=report)
        self.assertEqual(seen['data']['Feet'], clip['Feet'])
        self.assertIsNone(seen['job']['feet'], 'with no flag Studio takes the clip\'s own (ClipImport.soles)')
        self.assertIn('; 2 feet from the clip; fit 0.0000 studs', text)
        self.assertIn('elseif job.mode == "deltas" and data.Feet then', ci.BUILD)
        _, seen, text = self.build(clip, feet='Toe_L,Toe_R', soles=True)
        self.assertEqual((seen['job']['feet'], seen['job']['soles']), (['Toe_L', 'Toe_R'], True))
        self.assertNotIn('from the clip', text)

    def test_a_sheet_is_captured_from_the_camera_the_inspector_names_then_cleared(self):
        class Server:
            def __init__(self, data):
                self.data, self.calls = data, []

            def call(self, tool, args, timeout):
                self.calls.append((tool, args))
                return {'content': [{'type': 'text', 'text': 'captured'}] + (
                    [{'type': 'image', 'data': base64.b64encode(self.data).decode()}] if self.data else [])}

        report = {'Audit': 'ok', 'Keys': 17, 'Fit': 0.0, 'Sheet': {'Camera': [1, 2, 3], 'LookAt': [4, 5, 6]}}
        jpeg, png = b'\xff\xd8\xff' + b'pixels', b'\x89PNG' + b'pixels'
        server = Server(jpeg)
        ok, seen, text = self.build(self.CLIP, report=report, server=server, sheet=True, strip='Pet')
        self.assertTrue(ok)
        self.assertTrue(seen['job']['sheet'])
        self.assertEqual(server.calls, [('screen_capture', {'studio_id': 'studio', 'capture_id': 'ScreenCapture_1',
                                                            'camera_position': [1, 2, 3], 'look_at_position': [4, 5, 6]})])
        self.assertEqual(seen['sheets'], {'Run.jpg': jpeg})
        self.assertIn('sheet:', text)
        self.assertIn('Run.jpg', text)
        self.assertEqual(len(seen['codes']), 2, 'the build, then the call that clears the sheet')
        self.assertIn('AnimationInspector.clear', seen['codes'][1])
        _, seen, _ = self.build(self.CLIP, report=report, server=Server(png), sheet=True, strip='Pet')
        self.assertEqual(seen['sheets'], {'Run.png': png}, 'the file is named by what came back')
        # no picture (a hidden viewport), or a sheet Studio could not pose: said, cleared, and the clip still stands
        ok, seen, text = self.build(self.CLIP, report=report, server=Server(b''), sheet=True)
        self.assertTrue(ok)
        self.assertEqual(seen['sheets'], {})
        self.assertIn('sheet: Studio returned no picture', text)
        self.assertEqual(len(seen['codes']), 2)
        failed = {'Audit': 'ok', 'Keys': 17, 'Fit': 0.0, 'SheetError': 'no joints to pose'}
        server = Server(jpeg)
        ok, seen, text = self.build(self.CLIP, report=failed, server=server, sheet=True)
        self.assertTrue(ok)
        self.assertEqual(server.calls, [])
        self.assertIn('sheet: no joints to pose', text)
        # without the flag nothing is posed or captured
        server = Server(jpeg)
        _, seen, text = self.build(self.CLIP, server=server)
        self.assertFalse(seen['job']['sheet'])
        self.assertEqual((server.calls, len(seen['codes'])), ([], 1))
        self.assertNotIn('sheet:', text)

    def test_the_flag_overrides_the_clips_priority(self):
        _, seen, _ = self.build(self.CLIP, priority='Action')
        self.assertEqual(seen['job']['priority'], 'Action')

    def test_a_clip_without_a_ground_speed_is_locomotion_only_when_named(self):
        still = {**self.CLIP, 'GroundSpeed': None, 'Priority': None}
        _, seen, text = self.build(still, name='Idle.json')
        self.assertFalse(seen['job']['locomotion'])
        self.assertIsNone(seen['job']['priority'], 'Studio then picks Core for a loop, Action for a one-shot')
        self.assertNotIn('made for', text)
        _, seen, _ = self.build(still, name='Idle.json', locomotion='Walk,Idle')
        self.assertTrue(seen['job']['locomotion'])

    def test_bones_that_sit_off_the_clips_rig_are_an_error(self):
        ok, _, text = self.build(self.CLIP, report={'Audit': 'ok', 'Keys': 17, 'Fit': 0.0501})
        self.assertFalse(ok)
        self.assertIn('not the rig it was made on', text)
        ok, _, _ = self.build(self.CLIP, report={'Audit': 'ok', 'Keys': 17, 'Fit': 0.05})
        self.assertTrue(ok)

    def test_audit_errors_fail_the_clip_and_warnings_do_not(self):
        ok, _, text = self.build(self.CLIP, report={'Audit': 'WARN [float] FootF_L\nok', 'Keys': 17, 'Fit': 0.0})
        self.assertTrue(ok)
        self.assertIn('0 errors, 1 warnings', text)
        ok, _, text = self.build(self.CLIP, report={'Audit': 'ERROR [seam] loop\nWARN [float] x', 'Keys': 17, 'Fit': 0.0})
        self.assertFalse(ok)
        self.assertIn('1 errors, 1 warnings', text)


if __name__ == '__main__':
    unittest.main()
