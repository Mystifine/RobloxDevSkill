"""The upload scripts as they are sent to Studio, run for real: under Lune, against a mocked DataModel, since no test may
upload. What studio_publish.GUARD promises is checked by executing it: an upload is made once however often it is asked
for, a second call beside one still running is stopped, a refusal leaves nothing behind, and the owner is checked against
the place. Skipped where Lune is not installed."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import clip_import as ci  # noqa: E402
import creature_studio as cs  # noqa: E402
import studio_publish as sp  # noqa: E402

# A DataModel with what the scripts touch: instances with children and attributes (names checked as Roblox checks them),
# the services, and uploads that can be made to wait or to fail. CreatureRig is a stand-in: its own spec runs in Studio.
MOCK = r'''
local serde = require("@lune/serde")
local uploads = { count = 1000, wait = false, fail = false, log = {} }
local function newInstance(class)
	local data = { ClassName = class, Name = class, Archivable = true }
	local children, attrs = {}, {}
	local parent = nil
	local inst
	local methods = {}
	function methods.FindFirstChild(_, name)
		for _, c in children do
			if c.Name == name then
				return c
			end
		end
		return nil
	end
	function methods.IsA(_, kind)
		return kind == data.ClassName
	end
	function methods.GetFullName()
		return (if parent and parent.Name ~= "game" then parent:GetFullName() .. "." else "") .. data.Name
	end
	function methods.SetAttribute(_, name, value)
		assert(type(name) == "string" and #name <= 100 and string.match(name, "^[%w_]+$") ~= nil, "MOCK: no attribute is named " .. tostring(name))
		local t = type(value)
		assert(t == "string" or t == "number" or t == "boolean" or t == "nil", "MOCK: no attribute holds a " .. t)
		attrs[name] = value
	end
	function methods.GetAttribute(_, name)
		return attrs[name]
	end
	function methods.GetAttributes()
		return table.clone(attrs)
	end
	function methods.Destroy()
		inst.Parent = nil
	end
	function methods._children()
		return children
	end
	inst = setmetatable({}, {
		__index = function(_, k)
			if k == "Parent" then
				return parent
			end
			if data[k] ~= nil then
				return data[k]
			end
			return methods[k]
		end,
		__newindex = function(self, k, v)
			if k ~= "Parent" then
				data[k] = v
				return
			end
			if parent then
				local list = parent:_children()
				table.remove(list, table.find(list, self))
			end
			parent = v
			if v then
				table.insert(v:_children(), self)
			end
		end,
	})
	return inst
end
local Instance = { new = newInstance }
local Enum = {
	CreatorType = { User = "CreatorType.User", Group = "CreatorType.Group" },
	AssetCreatorType = { User = "AssetCreatorType.User", Group = "AssetCreatorType.Group" },
	AssetType = { Animation = "AssetType.Animation" },
	CreateAssetResult = { Success = "CreateAssetResult.Success" },
}
local function made(what)
	if uploads.fail then
		uploads.fail = false
		error("publish: " .. what .. " was not created: Enum.CreateAssetResult.PermissionDenied nil", 0)
	end
	if uploads.wait then
		uploads.wait = false
		coroutine.yield("uploading " .. what)
	end
	uploads.count += 1
	table.insert(uploads.log, what .. " = " .. uploads.count)
	return uploads.count
end
local services = {
	HttpService = {
		JSONDecode = function(_, text)
			return serde.decode("json", text)
		end,
		JSONEncode = function(_, value)
			return serde.encode("json", value)
		end,
	},
	AssetService = {
		CreateAssetAsync = function(_, object, kind, params)
			assert(object ~= nil and kind == Enum.AssetType.Animation, "MOCK: CreateAssetAsync takes the sequence and its type")
			assert(type(params.Name) == "string" and type(params.Description) == "string" and type(params.CreatorId) == "number", "MOCK: its names")
			assert(params.CreatorType == Enum.AssetCreatorType.Group or params.CreatorType == Enum.AssetCreatorType.User, "MOCK: its creator")
			return Enum.CreateAssetResult.Success, made("animation " .. params.Name)
		end,
	},
}
local game = newInstance("DataModel")
game.Name = "game"
game.CreatorId = 77
game.CreatorType = Enum.CreatorType.Group
game.GetService = function(_, name)
	return assert(services[name], "MOCK: no service " .. name)
end
for _, name in { "ServerStorage", "Workspace" } do
	local service = newInstance(name)
	service.Name = name
	service.Parent = game
	services[name] = service
end
local pet = newInstance("Model")
pet.Name = "Pet"
pet.Parent = services.Workspace
local CreatureRig = {
	publishMesh = function(model, part, name, owner)
		assert(model == pet and type(part) == "string" and type(name) == "string" and type(owner.Id) == "number", "MOCK: publishMesh's arguments")
		return made("mesh " .. name)
	end,
	publishMap = function(slot, name, owner)
		assert(type(slot) == "string" and type(name) == "string" and type(owner.Id) == "number", "MOCK: publishMap's arguments")
		return made("map " .. name)
	end,
}
local scripts = {}
'''

DRIVER = r'''
local out = {}
local function marks()
	local folder = services.ServerStorage:FindFirstChild("__UploadsSent")
	if not folder then
		return "no folder"
	end
	local names = {}
	for name, value in folder:GetAttributes() do
		table.insert(names, if string.sub(name, 1, 5) == "Busy_" then name else name .. "=" .. tostring(value))
	end
	table.sort(names)
	return (if folder.Archivable then "ARCHIVABLE " else "") .. table.concat(names, " ")
end
local function call(name)
	local ok, result = pcall(scripts[name])
	return { ok = ok, said = tostring(result), marks = marks(), uploads = uploads.count - 1000 }
end

-- a refused upload: its own line, and nothing left in the place
uploads.fail = true
out.refused = call("map")
out.afterRefusal = call("map")

-- once, however often it is asked
out.first = call("meshA")
out.again = call("meshA")

-- an upload still running: the first call waits inside its upload, and a second call for the same data runs beside it
uploads.wait = true
local running = coroutine.create(scripts.meshB)
local _, state = coroutine.resume(running)
out.running = { said = tostring(state), marks = marks() }
out.beside = call("meshB")
out.otherData = call("meshC")
local okEnd, ended = coroutine.resume(running)
out.ended = { ok = okEnd, said = tostring(ended), marks = marks() }
out.afterEnd = call("meshB")

-- a mark 15 minutes old is a call that died: the upload may be made
services.ServerStorage:FindFirstChild("__UploadsSent"):SetAttribute("Busy___STALE__", os.time() - 1000)
out.stale = call("meshStale")
services.ServerStorage:FindFirstChild("__UploadsSent"):SetAttribute("Busy___YOUNG__", os.time() - 5)
out.young = call("meshYoung")
services.ServerStorage:FindFirstChild("__UploadsSent"):SetAttribute("Busy___YOUNG__", nil)

-- the owner, checked against the place's own
out.otherGroup = call("meshOtherGroup")
out.userNotGroup = call("meshUser")
out.onPurpose = call("meshOnPurpose")
out.noOwner = call("meshNoOwner")
game.CreatorId = 0
out.unpublished = call("meshD")
out.unpublishedOnPurpose = call("meshOnPurpose")
game.CreatorId = 77
out.noModel = call("meshNoModel")

-- clips
out.nothingBuilt = call("clip")
local folder = Instance.new("Folder")
folder.Name = "__FOLDER__"
folder.Parent = services.ServerStorage
local sequence = Instance.new("KeyframeSequence")
sequence.Name = "Walk"
sequence.Parent = folder
out.clip = call("clip")
out.clipAgain = call("clip")

-- forgetting
out.forgetSome = call("forgetSome")
out.forgetRest = call("forgetRest")
out.log = uploads.log
print(serde.encode("json", out))
'''


def script(template, job):
    code = template.replace('__JOB__', cs.long_string(json.dumps(job))).replace('__FOLDER__', ci.FOLDER)
    lines = code.split('\n')
    if lines[0].startswith('--@use'):
        lines[0] = '-- (CreatureRig is the stand-in above)'
    return '\n'.join(lines)


class Guard(unittest.TestCase):
    """One run of the scripts in Lune: `got` is what each call answered, with the marks Studio held after it."""

    @classmethod
    def setUpClass(cls):
        lune = shutil.which('lune')
        if not lune:
            raise unittest.SkipTest('Lune is unavailable')
        group = {'Id': 77, 'Group': True, 'Other': False}
        cls.keys = {name: sp.mark('group:77', letter * 16) for name, letter in zip('ABCD', 'abcd')}
        cls.keys.update(Stale=sp.mark('group:77', '1' * 16), Young=sp.mark('group:77', '2' * 16), Map=sp.mark('group:77', 'e' * 16),
                        Clip=sp.mark('group:77', 'f' * 16), Other=sp.mark('group:5', 'a' * 16), User=sp.mark('user:' + '9' * 19, 'a' * 16))
        mesh = {'path': 'Workspace.Pet', 'part': 'Pet', 'name': 'Pet'}
        parts = {f'mesh{n}': script(cs.MESH, dict(mesh, owner=group, key=cls.keys[n])) for n in ('A', 'B', 'C', 'D', 'Stale', 'Young')}
        parts.update(
            meshOtherGroup=script(cs.MESH, dict(mesh, owner={'Id': 5, 'Group': True, 'Other': False}, key=cls.keys['Other'])),
            meshUser=script(cs.MESH, dict(mesh, owner={'Id': 77, 'Group': False, 'Other': False}, key=cls.keys['User'])),
            meshOnPurpose=script(cs.MESH, dict(mesh, owner={'Id': 5, 'Group': True, 'Other': True}, key=cls.keys['Other'])),
            meshNoOwner=script(cs.MESH, dict(mesh, owner={'Id': 0, 'Group': True, 'Other': False}, key=cls.keys['Other'])),
            meshNoModel=script(cs.MESH, dict(mesh, path='Workspace.Nothing', owner=group, key=cls.keys['D'])),
            map=script(cs.MAP, {'slot': 'Color', 'name': 'Pet_color', 'owner': group, 'key': cls.keys['Map']}),
            clip=script(ci.PUBLISH, {'name': 'Walk', 'asset': 'Pet_Walk', 'description': 'Walk', 'owner': group, 'key': cls.keys['Clip']}),
            forgetSome=script(sp.FORGET, {'keys': [cls.keys['A'], cls.keys['B'], 'never_kept']}),
            forgetRest=script(sp.FORGET, {'keys': [cls.keys[n] for n in ('C', 'Stale', 'Map', 'Clip', 'Other')]}))
        text = MOCK + ''.join(f'\nscripts.{name} = function()\n{code}\nend\n' for name, code in parts.items())
        text += (DRIVER.replace('__STALE__', cls.keys['Stale']).replace('__YOUNG__', cls.keys['Young']).replace('__FOLDER__', ci.FOLDER))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'guard.luau'
            path.write_text(text, encoding='utf-8')
            run = subprocess.run([lune, 'run', str(path)], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=120)
        if run.returncode:
            raise AssertionError(f'the scripts did not run under Lune:\n{run.stdout[-1500:]}\n{run.stderr[-3000:]}')
        cls.got = json.loads(run.stdout.strip().splitlines()[-1])

    def reply(self, name):
        got = self.got[name]
        self.assertTrue(got['ok'], got['said'])
        return json.loads(got['said'])

    def test_an_upload_is_made_once_however_often_it_is_asked_for(self):
        first = self.reply('first')
        self.assertIs(first['Again'], False)
        self.assertEqual(self.reply('again'), {'Id': first['Id'], 'Again': True})
        self.assertEqual(self.got['again']['uploads'], self.got['first']['uploads'], 'asked again, nothing more is sent')
        self.assertIn(f"Sent_{self.keys['A']}={first['Id']}", self.got['first']['marks'].split(), 'kept as text, under its owner and its data')
        self.assertNotIn('ARCHIVABLE', self.got['first']['marks'], 'in a folder no place file saves')

    def test_a_second_call_beside_one_still_uploading_sends_nothing(self):
        self.assertEqual(self.got['running']['said'], 'uploading mesh Pet')
        self.assertIn(f"Busy_{self.keys['B']}", self.got['running']['marks'])
        beside = self.got['beside']
        self.assertFalse(beside['ok'])
        self.assertRegex(beside['said'], r'^publish: an upload of this same data began \d+ s ago in this Studio session and has not answered\. '
                                         r'Let it finish, then run this again: its id is picked up, not sent twice$')
        self.assertEqual(beside['uploads'], self.got['again']['uploads'], 'nothing was sent beside it')
        self.assertIs(self.reply('otherData')['Again'], False, 'other data is not held up')
        self.assertTrue(self.got['ended']['ok'], self.got['ended']['said'])
        ended = json.loads(self.got['ended']['said'])
        self.assertIs(ended['Again'], False)
        self.assertNotIn('Busy_', self.got['ended']['marks'])
        self.assertEqual(self.reply('afterEnd'), {'Id': ended['Id'], 'Again': True}, 'asked again once it ended: the same id')

    def test_a_mark_a_dead_call_left_stops_no_one_after_15_minutes(self):
        self.assertIs(self.reply('stale')['Again'], False)
        self.assertNotIn(f"Busy_{self.keys['Stale']}", self.got['stale']['marks'])
        self.assertFalse(self.got['young']['ok'])
        self.assertRegex(self.got['young']['said'], r'began [5-9] s ago')
        self.assertEqual(self.got['young']['uploads'], self.got['stale']['uploads'])

    def test_a_refused_upload_says_its_own_line_and_leaves_nothing(self):
        refused = self.got['refused']
        self.assertEqual((refused['ok'], refused['said']), (False, 'publish: map Pet_color was not created: Enum.CreateAssetResult.PermissionDenied nil'))
        self.assertEqual((refused['marks'], refused['uploads']), ('no folder', 0))
        self.assertIs(self.reply('afterRefusal')['Again'], False, 'the next call may send it')

    def test_the_owner_is_checked_against_the_places_own(self):
        for name in ('otherGroup', 'userNotGroup'):
            got = self.got[name]
            self.assertFalse(got['ok'])
            self.assertEqual(got['said'], 'publish: this place belongs to group 77, and an asset of another owner does not load in it. '
                                          'Pass --group 77, or --other-owner to upload to another on purpose')
        made = self.reply('onPurpose')
        self.assertIs(made['Again'], False)
        self.assertIn('publish: name the owner', self.got['noOwner']['said'])
        unpublished = self.got['unpublished']
        self.assertFalse(unpublished['ok'])
        self.assertEqual(unpublished['said'], 'publish: this place has no owner yet (it was never published), so the owner you named cannot be '
                                              'checked against it. Publish the place first, or pass --other-owner to upload for that owner on purpose')
        self.assertEqual(self.reply('unpublishedOnPurpose'), {'Id': made['Id'], 'Again': True}, '--other-owner goes on where no owner is known')
        self.assertEqual((self.got['noModel']['ok'], self.got['noModel']['said']), (False, 'no model at Workspace.Nothing'))
        before = self.got['otherGroup']['uploads']
        self.assertEqual(self.got['userNotGroup']['uploads'], before, 'a refused owner sends nothing')

    def test_a_clip_goes_up_once_from_the_sequence_that_was_built(self):
        self.assertEqual((self.got['nothingBuilt']['ok'], self.got['nothingBuilt']['said']), (False, 'publish: no sequence named Walk was built'))
        self.assertNotIn('Busy_', self.got['nothingBuilt']['marks'])
        first, again = self.reply('clip'), self.reply('clipAgain')
        self.assertEqual((first['Again'], again), (False, {'Id': first['Id'], 'Again': True}))
        self.assertIn(f"animation Pet_Walk = {first['Id']}", self.got['log'])

    def test_forgetting_drops_what_the_receipt_holds_and_then_the_folder(self):
        some = self.got['forgetSome']
        self.assertEqual((some['ok'], some['said']), (True, 'ok'))
        self.assertNotIn(self.keys['A'], some['marks'])
        self.assertNotIn(self.keys['B'], some['marks'])
        self.assertIn(f"Sent_{self.keys['C']}", some['marks'])
        self.assertNotIn('ARCHIVABLE', some['marks'])
        self.assertEqual(self.got['forgetRest']['marks'], 'no folder')
        self.assertEqual(len(self.got['log']), len(set(self.got['log'])), 'no upload was made twice')


if __name__ == '__main__':
    unittest.main()
