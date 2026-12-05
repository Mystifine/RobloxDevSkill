"""studio_publish.py without Studio: the receipt never loses an id, the owner flag, the review read and the wait for it."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import studio_publish as sp  # noqa: E402


class Receipt(unittest.TestCase):
    def test_it_only_grows_and_finds_an_owners_data_under_any_name(self):
        with tempfile.TemporaryDirectory() as folder:
            book = sp.Ledger(Path(folder) / 'deep' / 'er' / 'assets.json')
            book.check()
            self.assertEqual(json.loads(book.path.read_text(encoding='utf-8')), {'uploads': []}, 'check makes the folder and the file')
            book.add(owner='group:1', kind='mesh', name='Pet', hash='aa', id=11)
            book.add(owner='user:1', kind='mesh', name='Pet', hash='aa', id=12)
            book.add(owner='group:1', kind='map', name='Pet_color', hash='aa', id=13)
            book.add(owner='group:1', kind='mesh', name='Twin', hash='aa', id=14)
            again = sp.Ledger(book.path)
            self.assertEqual([u['id'] for u in again.items], [11, 12, 13, 14])
            self.assertEqual(again.find('group:1', 'mesh', 'aa')['id'], 14, 'the latest upload of that data by that owner')
            self.assertEqual(again.find('user:1', 'mesh', 'aa')['id'], 12)
            self.assertEqual(again.find('group:1', 'map', 'aa')['id'], 13, 'a mesh and a map of one hash are two things')
            self.assertIsNone(again.find('group:2', 'mesh', 'aa'))
            self.assertIsNone(again.find('group:1', 'mesh', 'bb'))
            self.assertEqual(sorted(p.name for p in book.path.parent.iterdir()), ['assets.json'], 'no temporary file is left')

    def test_a_write_that_fails_leaves_the_old_receipt_whole(self):
        with tempfile.TemporaryDirectory() as folder:
            book = sp.Ledger(Path(folder) / 'assets.json')
            book.add(owner='group:1', kind='mesh', name='Pet', hash='aa', id=11)
            before = book.path.read_bytes()
            with mock.patch.object(sp.os, 'replace', side_effect=OSError(28, 'No space left on device')):
                with self.assertRaises(OSError):
                    book.add(owner='group:1', kind='map', name='Pet_color', hash='bb', id=12)
            self.assertEqual(book.path.read_bytes(), before)
            self.assertEqual([u['id'] for u in book.items], [11, 12], 'the caller still holds the id')

    def test_what_another_tool_added_to_the_file_is_written_back(self):
        # upload_asset.py keeps its records by file stem in the object it is given: beside "uploads" they must survive
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'assets.json'
            book = sp.Ledger(path)
            book.check()
            book.add(owner='group:1', kind='mesh', name='Pet', hash='aa', id=11)
            held = json.loads(path.read_text(encoding='utf-8'))
            held['Fox_color_2048'] = {'assetId': '999', 'moderation': 'Approved', 'sha256': 'ff'}
            path.write_text(json.dumps(held, indent=2), encoding='utf-8')
            book = sp.Ledger(path)
            book.check()
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['Fox_color_2048']['assetId'], '999', 'kept by the check alone')
            book.add(owner='group:1', kind='map', name='Pet_color', hash='bb', id=12)
            book.keep(book.items[0], state='Approved')
            after = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(after['Fox_color_2048'], {'assetId': '999', 'moderation': 'Approved', 'sha256': 'ff'})
            self.assertEqual([(u['id'], u.get('state')) for u in after['uploads']], [(11, 'Approved'), (12, None)])
            path.write_text('{}', encoding='utf-8')
            sp.Ledger(path).add(owner='group:1', kind='mesh', name='Pet', hash='aa', id=13)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'uploads': [{'owner': 'group:1', 'kind': 'mesh', 'name': 'Pet',
                                                                                         'hash': 'aa', 'id': 13}]}, 'an empty object is a receipt')

    def test_a_file_that_is_no_receipt_stops_the_run_before_anything(self):
        with tempfile.TemporaryDirectory() as folder:
            for text in ('{"uploads": [', '{"Pet": {"owner": "group:1", "meshes": {}}}', '[1, 2]', '{"uploads": 5}', '',
                         '{"Fox_color": {"assetId": "999", "sha256": "ff"}}', '{"uploads": [11, 12]}', '"uploads"'):
                path = Path(folder) / 'assets.json'
                path.write_text(text, encoding='utf-8')
                with self.assertRaises(SystemExit) as stop:
                    sp.Ledger(path)
                self.assertIn(f'{path.resolve()} is not a receipt of uploads', str(stop.exception))
                self.assertIn('Nothing was uploaded', str(stop.exception))
                self.assertNotIn('name another', str(stop.exception), 'another receipt knows none of the ids')
                self.assertEqual(path.read_text(encoding='utf-8'), text, 'and it is left as it was')
            for text in ('{"uploads": [{"owner": "group:1", "kind": "mesh", "hash": "aa"}]}', '{"uploads": [{"id": 5}]}',
                         '{"uploads": [{"owner": "group:1", "kind": "mesh", "hash": "aa", "id": [1]}]}',
                         '{"uploads": [{"owner": "group:1", "kind": "mesh", "hash": "aa", "id": "11"}]}',
                         '{"uploads": [{"owner": "group:1", "kind": "mesh", "hash": "aa", "id": true}]}',
                         '{"uploads": [{"owner": ["group:1"], "kind": "mesh", "hash": "aa", "id": 11}]}'):
                path.write_text(text, encoding='utf-8')
                with self.assertRaises(SystemExit) as stop:
                    sp.Ledger(path)
                self.assertIn('lacks its owner, kind, hash or id', str(stop.exception))
            with self.assertRaises(SystemExit) as stop:
                sp.Ledger(folder)   # a folder was named
            self.assertIn('is not a receipt of uploads', str(stop.exception))

    def test_a_receipt_an_editor_saved_with_a_byte_order_mark_is_still_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'assets.json'
            sp.Ledger(path).add(owner='group:1', kind='mesh', name='Pet', hash='aa', id=11)
            path.write_bytes(b'\xef\xbb\xbf' + path.read_bytes())
            book = sp.Ledger(path)
            self.assertEqual(book.find('group:1', 'mesh', 'aa')['id'], 11)
            book.add(owner='group:1', kind='map', name='Pet_color', hash='bb', id=12)
            self.assertEqual([u['id'] for u in json.loads(path.read_text(encoding='utf-8'))['uploads']], [11, 12])

    def test_two_runs_on_one_receipt_keep_each_others_uploads(self):
        # a run holds its receipt across the minutes a review takes: what the file gained meanwhile is kept
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'assets.json'
            first = sp.Ledger(path)
            first.check()
            mesh = first.add(owner='group:1', kind='mesh', name='Pet', hash='aa', id=11)
            second = sp.Ledger(path)
            second.add(owner='group:1', kind='animation', name='Pet_Walk', hash='cc', id=12)
            held = json.loads(path.read_text(encoding='utf-8'))
            held['Icon'] = {'assetId': '999', 'sha256': 'ff'}      # upload_asset.py, a third writer
            path.write_text(json.dumps(held), encoding='utf-8')
            first.add(owner='group:1', kind='map', name='Pet_color', hash='bb', id=13)
            first.keep(mesh, state='Approved')
            after = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual([(u['id'], u.get('state')) for u in after['uploads']], [(11, 'Approved'), (12, None), (13, None)])
            self.assertEqual(after['Icon'], {'assetId': '999', 'sha256': 'ff'})
            self.assertIs(first.find('group:1', 'mesh', 'aa'), mesh, 'the run still holds its own entry, whose state it keeps')
            self.assertEqual(first.find('group:1', 'animation', 'cc')['id'], 12, 'and now knows the other run\'s')
            # an entry someone cut out of the file by hand comes back: an id is never dropped
            path.write_text(json.dumps({'uploads': [after['uploads'][1]]}), encoding='utf-8')
            first.write()
            self.assertEqual([u['id'] for u in json.loads(path.read_text(encoding='utf-8'))['uploads']], [12, 11, 13])
            # a file that turned into no receipt under the run cannot be written over, and the reason is said alone
            path.write_text('[]', encoding='utf-8')
            with self.assertRaises(OSError) as stop:
                first.add(owner='group:1', kind='map', name='Pet_rough', hash='dd', id=14)
            self.assertEqual(path.read_text(encoding='utf-8'), '[]')
            self.assertIn('it is no longer a receipt of uploads', str(stop.exception))
            self.assertNotIn('Nothing was uploaded', str(stop.exception), 'something was: the caller says what')

    def test_a_review_another_run_kept_is_not_written_over_by_a_stale_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'assets.json'
            a = sp.Ledger(path)
            a.check()
            mesh = a.add(owner='group:1', kind='mesh', name='Pet', hash='aa', id=11)
            b = sp.Ledger(path)                      # another run opens the receipt while the mesh is under review
            a.keep(mesh, state='Rejected')           # the first run reads the review
            b.add(owner='group:1', kind='animation', name='Pet_Walk', hash='cc', id=12)
            kept = sp.Ledger(path)
            self.assertEqual(kept.find('group:1', 'mesh', 'aa')['state'], 'Rejected', 'a rejection is never forgotten')
            self.assertEqual(b.find('group:1', 'mesh', 'aa')['state'], 'Rejected', 'and the other run knows it from its next write on')
            # what a run changed itself goes in as it holds it, once; after that the file's copy is the newer one again
            a.write()                                 # the first run now holds a copy of the clip's entry
            stale = a.find('group:1', 'animation', 'cc')
            walk = b.find('group:1', 'animation', 'cc')
            b.keep(walk, GroundSpeed=8.0)             # the other run brings its own entry up to date
            self.assertNotIn('GroundSpeed', stale)
            a.keep(mesh, note='seen')                 # the first run writes again, holding the older copy
            self.assertEqual(sp.Ledger(path).find('group:1', 'animation', 'cc')['GroundSpeed'], 8.0, 'the older copy did not go back in')
            self.assertEqual((stale['GroundSpeed'], a.find('group:1', 'animation', 'cc') is stale), (8.0, True), 'it was brought up to date in place')
            self.assertIs(b.find('group:1', 'animation', 'cc'), walk, 'callers keep the object they were given')
            self.assertEqual(sp.Ledger(path).find('group:1', 'mesh', 'aa')['note'], 'seen')

    def test_runs_writing_in_turn_never_lose_duplicate_or_reorder_an_entry_or_a_kept_state(self):
        import random
        for seed in range(12):
            rng = random.Random(seed)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'assets.json'
                books = [sp.Ledger(path) for _ in range(3)]
                books[0].check()
                added, states, number = [], {}, 100
                for step in range(30):
                    book = rng.choice(books)
                    if rng.random() < 0.5 or not added:
                        number += 1
                        book.add(owner='group:1', kind='mesh', name=f'M{number}', hash=f'h{number}', id=number)
                        added.append(number)
                    else:
                        target = rng.choice(added)
                        item = next((i for i in book.items if i['id'] == target), None)
                        if item is None:
                            book.write()            # this run has not seen it yet: any write of its own brings it in
                            item = next(i for i in book.items if i['id'] == target)
                        states[target] = f's{step}'
                        book.keep(item, state=states[target])
                    held = json.loads(path.read_text(encoding='utf-8'))['uploads']
                    self.assertEqual([u['id'] for u in held], added, f'seed {seed} step {step}: every entry once, in the order they were added')
                    self.assertEqual({u['id']: u['state'] for u in held if 'state' in u}, states, f'seed {seed} step {step}: every kept state')

    def test_a_receipt_is_opened_before_anything_is_built(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'kept' / 'assets.json'
            with self.assertRaises(SystemExit) as stop:
                sp.receipt(None, False)
            self.assertIn('name the receipt, --manifest FILE', str(stop.exception))
            with self.assertRaises(SystemExit) as stop:
                sp.receipt(path, False)
            self.assertIn(f'the receipt {path.resolve()} does not exist', str(stop.exception))
            self.assertIn('without it everything is uploaded again', str(stop.exception))
            self.assertFalse(path.parent.exists(), 'nothing is made by looking')
            book = sp.receipt(path, True)
            self.assertTrue(book.new)
            book.check()
            self.assertEqual(sp.receipt(path, True).items, [], 'a first run that stopped early left it empty: the flag still holds')
            book.add(owner='group:1', kind='mesh', name='Pet', hash='aa', id=11)
            with self.assertRaises(SystemExit) as stop:
                sp.receipt(path, True)
            self.assertIn('holds 1 uploads already: drop --new-receipt', str(stop.exception))
            self.assertEqual([u['id'] for u in sp.receipt(path, False).items], [11])

    def test_a_receipt_under_a_file_cannot_be_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'afile').write_text('x', encoding='utf-8')
            with self.assertRaises(OSError):
                sp.Ledger(Path(folder) / 'afile' / 'assets.json').check()


class Owner(unittest.TestCase):
    def test_one_owner_by_a_positive_whole_number(self):
        self.assertEqual(sp.owner('77', None), ({'Id': 77, 'Group': True, 'Other': False}, 'group:77'))
        self.assertEqual(sp.owner(None, '9', True), ({'Id': 9, 'Group': False, 'Other': True}, 'user:9'))
        for group, user in ((None, None), ('1', '2'), ('Mine', None), (None, '0'), ('-4', None), ('1.5', None), ('', ''), ('\u00b2', None),
                            (None, '\u0663')):  # a superscript two and an Arabic-Indic three are digits to str.isdigit
            with self.assertRaises(SystemExit) as stop:
                sp.owner(group, user)
            self.assertIn('--group ID or --user ID', str(stop.exception))

    def test_studio_keeps_an_upload_under_its_owner_and_its_data(self):
        self.assertEqual(sp.mark('group:77', 'abc123'), 'group_77_abc123')
        self.assertNotEqual(sp.mark('group:77', 'abc123'), sp.mark('user:77', 'abc123'))
        self.assertRegex(sp.mark('user:9', 'f' * 16), r'^[A-Za-z0-9_]+$')

    def test_the_same_data_hashes_the_same_whatever_order_its_keys_came_in(self):
        self.assertEqual(sp.digest(b'px', {'a': 1, 'b': [2, 3]}), sp.digest(b'px', {'b': [2, 3], 'a': 1}))
        self.assertNotEqual(sp.digest(b'px', [8, 6]), sp.digest(b'px', [6, 8]))
        self.assertEqual(len(sp.digest('x')), 16)


class Guard(unittest.TestCase):
    def test_the_luau_names_what_the_upload_scripts_call(self):
        for name in ('local function owned(owner)', 'local function sent(key)', 'local function remember(key, id)', 'local function forget(keys)',
                     'local function upload(key, send)'):
            self.assertIn(name, sp.GUARD)
        # an upload still running holds a mark, set before `send` and dropped whether it worked or not
        began, call, dropped = (sp.GUARD.index(text) for text in ('SetAttribute("Busy_" .. key, os.time())', 'pcall(send)',
                                                                  'SetAttribute("Busy_" .. key, nil)'))
        self.assertLess(began, call)
        self.assertLess(call, dropped)
        self.assertLess(dropped, sp.GUARD.index('error(id, 0)'), 'a failed upload drops its mark before it says why')
        self.assertIn('has not answered', sp.GUARD)
        self.assertIn('this place has no owner yet', sp.GUARD, 'an unpublished place cannot vouch for the owner named')

    def test_an_error_says_whether_the_script_ran(self):
        own = RuntimeError('sabuiltin.Tools.ExecuteLuauTool:101: sabuiltin.Util.CommandExecution:54: publish: Pet was not created: nil')
        self.assertTrue(sp.ended(own))
        self.assertEqual(sp.said(own), 'publish: Pet was not created: nil')
        for text in ('Target is not reachable\nNo OnInvoke handler responded', 'publish: said by nobody Studio knows', ''):
            self.assertFalse(sp.ended(RuntimeError(text)), text)
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
            sp.unanswered('the Color map', SystemExit('tools/call: no reply in 600 s (the code may still be running in Studio)'))
        self.assertEqual(stop.exception.code, 1)
        self.assertIn('no answer from the call that uploads the Color map (tools/call: no reply in 600 s', err.getvalue())
        self.assertIn('folder.Archivable = false', sp.GUARD, 'no saved place keeps the ids of a session')
        self.assertIn('--other-owner', sp.GUARD)
        self.assertTrue(sp.FORGET.strip().endswith('return "ok"'))

    def test_forgetting_never_stops_a_run(self):
        asked = []

        def luau(server, studio, code, timeout):
            asked.append(code)
            raise RuntimeError('Studio went away')

        with mock.patch.object(sp.studio_mcp, 'luau', luau):
            sp.forget(None, 'studio', ['group_1_aa'])
            sp.forget(None, 'studio', [])
        self.assertEqual(len(asked), 1, 'nothing is asked when nothing is kept')
        self.assertIn('group_1_aa', asked[0])


class Review(unittest.TestCase):
    class Server:
        def __init__(self, reply):
            self.reply, self.asked = reply, []

        def call(self, tool, args, timeout):
            self.asked.append((tool, args))
            if isinstance(self.reply, BaseException):
                raise self.reply
            return {'content': [{'type': 'text', 'text': self.reply}]}

    def test_the_review_is_read_from_studios_open_cloud_tool(self):
        ok = 'GET https://apis.roblox.com/assets/v1/assets/5 -> 200 OK\n\n{"assetId":"5","moderationResult":{"moderationState":"Approved"}}'
        server = self.Server(ok)
        self.assertEqual(sp.moderation(server, 'studio', 5), 'Approved')
        self.assertEqual(server.asked[0], ('open_cloud_invoke', {'studio_id': 'studio', 'method': 'GET', 'scopes': ['asset:read'],
                                                                 'endpoint': '/assets/v1/assets/5?readMask=moderationResult'}))
        self.assertIsNone(sp.moderation(self.Server('GET https://apis.roblox.com/assets/v1/assets/5 -> 403 Forbidden\n\n{"errors":[]}'), 'studio', 5))
        self.assertIsNone(sp.moderation(self.Server('GET https://apis.roblox.com/assets/v1/assets/5 -> 200 OK\n\n{"assetId":"5"}'), 'studio', 5))
        self.assertIsNone(sp.moderation(self.Server(SystemExit('tools/call: no such tool')), 'studio', 5), 'a client without the tool')
        self.assertIsNone(sp.moderation(self.Server('no json here'), 'studio', 5))

    def settle(self, states, wait=0, item=None):
        states = list(states)
        asked = []

        def moderation(server, studio, asset):
            asked.append(asset)
            return states.pop(0) if len(states) > 1 else states[0]

        with tempfile.TemporaryDirectory() as folder:
            book = sp.Ledger(Path(folder) / 'assets.json')
            item = book.add(**(item or {'owner': 'group:1', 'kind': 'mesh', 'name': 'Pet', 'hash': 'aa', 'id': 11}))
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(sp, 'moderation', moderation), mock.patch.object(sp.time, 'sleep', lambda seconds: None), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = sp.settle(None, 'studio', book, item, 'the mesh Pet', wait)
            kept = json.loads(book.path.read_text(encoding='utf-8'))['uploads'][0].get('state')
        return code, kept, len(asked), out.getvalue() + err.getvalue()

    def test_an_approval_goes_on_and_is_kept(self):
        self.assertEqual(self.settle(['Approved'])[:3], (0, 'Approved', 1))
        self.assertEqual(self.settle(['Reviewing', 'Reviewing', 'Approved'], wait=600)[:3], (0, 'Approved', 3), 'it waits for a review that ends')
        code, kept, asked, _ = self.settle(['Rejected'], item={'owner': 'group:1', 'kind': 'mesh', 'name': 'Pet', 'hash': 'aa', 'id': 11, 'state': 'Approved'})
        self.assertEqual((code, asked), (0, 0), 'an approval already kept is not asked for again')

    def test_a_rejection_stops_with_2_and_is_kept_so_it_is_never_sent_again(self):
        code, kept, asked, text = self.settle(['Rejected'])
        self.assertEqual((code, kept, asked), (2, 'Rejected', 1))
        self.assertIn('the mesh Pet 11 was rejected by moderation', text)
        code, kept, asked, _ = self.settle(['Approved'], item={'owner': 'group:1', 'kind': 'mesh', 'name': 'Pet', 'hash': 'aa', 'id': 11, 'state': 'Rejected'})
        self.assertEqual((code, asked), (2, 0), 'a rejection kept is final: the asset is not asked about or sent again')

    def test_a_long_review_stops_with_3_and_keeps_no_state(self):
        code, kept, asked, text = self.settle(['Reviewing'])
        self.assertEqual((code, kept), (3, None))
        self.assertIn('is still Reviewing after 0 s', text)

    def test_a_review_that_cannot_be_read_is_asked_for_four_times_and_does_not_stop(self):
        code, kept, asked, text = self.settle([None])
        self.assertEqual((code, kept, asked), (0, None, 4))
        self.assertIn('its review cannot be read from here', text)
        self.assertEqual(self.settle([None, None, 'Approved'])[:3], (0, 'Approved', 3), 'an asset a few seconds old is listed a little later')


if __name__ == '__main__':
    unittest.main()
