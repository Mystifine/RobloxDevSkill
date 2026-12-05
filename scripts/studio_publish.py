"""Publishing from Studio itself, shared by creature_studio.py publish and clip_import.py --publish: the receipt that keeps
every upload's id, the Luau that makes an upload call safe to repeat, and the read of an asset's review through Studio's own
Open Cloud tool. Python 3, standard library.

An upload is permanent (an asset can be archived, never deleted), so nothing here forgets one:

    Ledger(path)          a JSON receipt, {"uploads": [{"owner", "kind", "hash", "id", ...}]}, that only grows.
                          find(owner, kind, hash) says whether this owner already has this data, under any name, so two
                          creatures with a clip of one name, or two owners in turn, never erase each other's ids. check()
                          proves the file can be written before the first upload; every write goes through a temporary
                          file, so a crash leaves the old receipt whole, and first takes in what the file gained since
                          it was read (another run's uploads and review states, another tool's records). A file
                          that holds something else (upload_asset.py's own manifest) is refused.
    receipt(path, first)  the Ledger a publish run keeps, opened before Studio is asked for anything: it must be named,
                          and it must exist unless `first` (--new-receipt) says nothing was published before.
    owner(group, user)    the --group or --user flag as (the owner Studio is sent, its key in the receipt).
    ended(exc), said(exc), unanswered(what, exc)   a Studio error that is the script's own refusal, its line, and what
                          is said and done (exit 1) about an upload call whose error does not tell whether it ran.
    GUARD                 Luau for the top of a script that uploads: owned(owner) refuses an owner that is not the open
                          place's own (an asset of another owner does not load there), and any owner where the place
                          has none (never published), unless owner.Other is set;
                          upload(key, send) runs `send` once for the data `key` names and keeps its id in
                          ServerStorage.__UploadsSent, which no place file saves, so a call whose reply was lost
                          answers with the same id when it is run again in that Studio session instead of uploading
                          twice (a call goes on in Studio after its caller gave up, and a second call runs beside it:
                          one that is still uploading holds a mark that stops the second). forget(keys) drops the ids
                          once the receipt holds them. mark(owner key, hash) is the key: one owner's upload is never
                          another's.
    moderation(s, studio, asset)   'Approved', 'Reviewing' or 'Rejected', as Open Cloud names an asset's review; None when
                          it cannot be read here (no such tool, no asset:read, the asset not listed yet).
    settle(s, studio, ledger, item, what, wait)   waits for one asset's review and keeps its state: 0 to go on, 2 when it
                          was rejected (never send it again unchanged), 3 when it is still under review after `wait` s.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studio_mcp  # noqa: E402

RECEIPT = ('name the receipt, --manifest FILE: it keeps every id that is uploaded, so that no run sends the same thing twice. '
           'Keep it with the masters, not in a review folder that is cleared')

GUARD = r'''
local function owned(owner)
	if typeof(owner.Id) ~= "number" or owner.Id <= 0 then
		error("publish: name the owner, the experience's creator (game.CreatorId) and whether it is a group", 0)
	end
	if owner.Other then
		return
	end
	if game.CreatorId == 0 then
		error("publish: this place has no owner yet (it was never published), so the owner you named cannot be checked against it. Publish the place first, or pass --other-owner to upload for that owner on purpose", 0)
	end
	local group = game.CreatorType == Enum.CreatorType.Group
	if owner.Id ~= game.CreatorId or (owner.Group == true) ~= group then
		error(string.format("publish: this place belongs to %s %d, and an asset of another owner does not load in it. Pass --%s %d, or --other-owner to upload to another on purpose", if group then "group" else "user", game.CreatorId, if group then "group" else "user", game.CreatorId), 0)
	end
end
local function sentFolder(make)
	local store = game:GetService("ServerStorage")
	local folder = store:FindFirstChild("__UploadsSent")
	if not folder and make then
		folder = Instance.new("Folder")
		folder.Name = "__UploadsSent"
		folder.Archivable = false
		folder.Parent = store
	end
	return folder
end
local function sent(key)
	local folder = sentFolder(false)
	local id = if folder then folder:GetAttribute("Sent_" .. key) else nil
	return if typeof(id) == "string" then id else nil
end
local function remember(key, id)
	sentFolder(true):SetAttribute("Sent_" .. key, string.format("%d", id))
end
local function forget(keys)
	local folder = sentFolder(false)
	if not folder then
		return
	end
	for _, key in keys do
		folder:SetAttribute("Sent_" .. key, nil)
	end
	if next(folder:GetAttributes()) == nil then
		folder:Destroy()
	end
end
-- One upload of the data `key` names, however often it is asked for in a Studio session: (its id as text, whether an
-- earlier call made it). Two calls run side by side while one waits, so the call that is uploading holds a mark and a
-- second one for the same data stops instead of sending it again. A mark 15 minutes old is a call that died.
local function upload(key, send)
	local prior = sent(key)
	if prior then
		return prior, true
	end
	local folder = sentFolder(false)
	local began = if folder then folder:GetAttribute("Busy_" .. key) else nil
	if typeof(began) == "number" and os.time() - began < 900 then
		error(string.format("publish: an upload of this same data began %d s ago in this Studio session and has not answered. Let it finish, then run this again: its id is picked up, not sent twice", os.time() - began), 0)
	end
	sentFolder(true):SetAttribute("Busy_" .. key, os.time())
	local ok, id = pcall(send)
	sentFolder(true):SetAttribute("Busy_" .. key, nil)
	if not ok then
		forget({}) -- an upload that failed leaves no empty folder in the place
		error(id, 0)
	end
	remember(key, id)
	return string.format("%d", id), false
end
'''

FORGET = r'''local HttpService = game:GetService("HttpService")
local job = HttpService:JSONDecode(__JOB__)
''' + GUARD + r'''
forget(job.keys)
return "ok"
'''


def digest(*parts):
    """A short hash of what an upload holds, so the same data is never sent twice."""
    h = hashlib.sha256()
    for part in parts:
        h.update(part if isinstance(part, bytes) else json.dumps(part, sort_keys=True).encode('utf-8'))
    return h.hexdigest()[:16]


def owner(group, user, other=False):
    """--group ID or --user ID as (the owner a Studio script is sent, its key in the receipt). Exits when neither or both
    are given or the id is no positive whole number."""
    given = str(group or user or '')
    if bool(group) == bool(user) or not (given.isascii() and given.isdigit()) or int(given) <= 0:
        raise SystemExit("name the experience's owner, --group ID or --user ID (game.CreatorType and game.CreatorId in Studio)")
    return {'Id': int(given), 'Group': bool(group), 'Other': bool(other)}, ('group:' if group else 'user:') + str(int(given))


def mark(owner_key, made):
    """The name Studio keeps an upload's id under for the session: this owner's, for this data. An attribute's name holds
    letters, digits and underscores."""
    return owner_key.replace(':', '_') + '_' + made


def ended(exc):
    """Whether a Studio error is the script's own: it ran and stopped on its own `error`, whose line follows Studio's call
    stack. Any other error (a reply such as "Target is not reachable" can come back while the code still runs) does not
    say whether the script ran."""
    return bool(re.search(r'(?:CommandExecution|AssistantCommand):\d+: ', str(exc)))


def said(exc):
    """A Studio error's own text, without the call stack Studio puts before a script's message."""
    return re.sub(r'^.*(?:CommandExecution|AssistantCommand):\d+: ', '', str(exc).strip(), flags=re.S)


def unanswered(what, exc):
    """Says what to do about an upload call that did not answer, or whose error does not say whether it ran, and stops
    the run (SystemExit 1): the upload may have gone through, or may still be running."""
    why = (str(exc).strip().splitlines() or [''])[-1][-200:]
    print(f'publish: no answer from the call that uploads {what} ({why}). If it went through, Studio holds its id for this session: '
          f'run this again here once Studio is idle, and it is picked up, not sent twice', file=sys.stderr)
    raise SystemExit(1)


def receipt(path, first):
    """The receipt a publish run keeps (--manifest FILE), opened before Studio is asked for anything. SystemExit with one
    line when none is named, when the file is no receipt, when it does not exist and `first` (--new-receipt) does not say
    this is a first publish, or when `first` is said of a receipt that holds uploads: a receipt that is not found (a
    mistyped name, another working folder) knows none of the ids, and the run would upload everything again."""
    if not path:
        raise SystemExit(RECEIPT)
    ledger = Ledger(path)
    where = ledger.path.resolve()
    if ledger.new and not first:
        raise SystemExit(f'the receipt {where} does not exist. If any of this was published before, name the receipt that holds its '
                         f'ids: without it everything is uploaded again. If none was, pass --new-receipt to start one there')
    if first and ledger.items:
        raise SystemExit(f'the receipt {where} holds {len(ledger.items)} uploads already: drop --new-receipt')
    return ledger


class NotAReceipt(Exception):
    """Why a file is no receipt of uploads."""


class Ledger:
    """The receipt of uploads at `path`: a JSON object whose "uploads" lists them. It only grows: an id is never dropped
    or overwritten, and whatever else the object holds (upload_asset.py's records, added to the same file) is written
    back as it was read. A file that holds something else is refused, never rewritten. Each write reads the file again
    first and keeps what it gained meanwhile (another run's uploads and the reviews it read, another tool's records),
    since a run holds its receipt across the minutes a review takes; two runs are still best made one after the other.
    Change an entry through keep(), never in place: at a write, an entry this run did not add or change is taken from
    the file."""

    def __init__(self, path):
        self.path = Path(path)
        self.new = not self.path.exists()  # no file yet: a first publish, or a receipt that was not found
        self.own = set()  # the entries (by id()) this run added or changed since its last write: they go in as it holds them
        try:
            self.rest, self.items = ({}, []) if self.new else self.read()
        except NotAReceipt as exc:
            raise SystemExit(f'{self.path.resolve()} is not a receipt of uploads ({exc}). Mend it: another receipt knows none of '
                             f'its ids, and everything would be uploaded again. Nothing was uploaded')

    def read(self):
        """(the file's whole object, its uploads). NotAReceipt, with the reason, when the file is none."""
        try:
            held = json.loads(self.path.read_text(encoding='utf-8-sig'))  # an editor's byte-order mark is no fault
        except (OSError, ValueError) as exc:
            raise NotAReceipt(f'{type(exc).__name__}: {exc}')
        if not isinstance(held, dict) or (held and not isinstance(held.get('uploads'), list)):
            raise NotAReceipt('it holds no list of "uploads": another tool\'s file?')
        items = held.get('uploads', [])
        for item in items:
            if (not isinstance(item, dict) or any(not isinstance(item.get(k), str) for k in ('owner', 'kind', 'hash'))
                    or not isinstance(item.get('id'), int) or isinstance(item.get('id'), bool)):
                raise NotAReceipt('an entry of its "uploads" lacks its owner, kind, hash or id (three texts and a whole number)')
        return held, list(items)

    def check(self):
        """Makes the receipt's folder and writes the receipt back, so a path that cannot be written stops a run before its
        first upload (OSError)."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.write()

    @staticmethod
    def same(item):
        """What makes two entries one upload."""
        return item.get('owner'), item.get('kind'), item.get('hash'), item.get('id')

    def find(self, owner_key, kind, made):
        """The latest upload of this data by this owner, whatever it was named, or None."""
        for item in reversed(self.items):
            if (item.get('owner'), item.get('kind'), item.get('hash')) == (owner_key, kind, made):
                return item
        return None

    def add(self, **item):
        """Keeps one upload and writes the receipt (OSError when it cannot: the caller still holds the id)."""
        self.items.append(item)
        self.own.add(id(item))
        self.write()
        return item

    def keep(self, item, **fields):
        """Changes one entry (a review's state, what a game reads beside the id) and writes the receipt (OSError when it
        cannot: the entry holds the change for this run)."""
        item.update(fields)
        self.own.add(id(item))
        self.write()

    def write(self):
        """Writes the receipt through a temporary file (OSError when it cannot be written, or can no longer be read),
        after taking in what the file gained since this run read it: the file's entries in the file's order, then this
        run's entries the file lacks. Where both hold an entry, this run's object stays the one in `items` (callers
        hold it): it goes in as it is when this run added or changed it, and is brought up to the file's otherwise
        (another run may have kept its review since)."""
        if self.path.exists():
            try:
                self.rest, theirs = self.read()
            except NotAReceipt as exc:
                raise OSError(f'it is no longer a receipt of uploads: {exc}')
            ours = {self.same(item): item for item in self.items}
            merged = []
            for item in theirs:
                mine = ours.get(self.same(item))
                if mine is None:
                    mine = item
                elif id(mine) not in self.own:
                    mine.clear()
                    mine.update(item)
                merged.append(mine)
            held = {self.same(item) for item in theirs}
            self.items = merged + [item for item in self.items if self.same(item) not in held]
        temp = self.path.with_name(self.path.name + '.tmp')
        temp.write_text(json.dumps({**self.rest, 'uploads': self.items}, indent=2) + '\n', encoding='utf-8')
        os.replace(temp, self.path)
        self.own.clear()  # the file holds them now: from here on its copy is the newer one unless this run changes it again


def long_string(text):
    eq = '='
    while f']{eq}]' in text:
        eq += '='
    return f'[{eq}[{text}]{eq}]'


def forget(s, studio, keys, timeout=120):
    """Drops the ids Studio kept for uploads the receipt now holds. Never raises: a note left behind is harmless."""
    if not keys:
        return
    try:
        studio_mcp.luau(s, studio, FORGET.replace('__JOB__', long_string(json.dumps({'keys': list(keys)}))), timeout)
    except (RuntimeError, SystemExit):
        pass


def moderation(s, studio, asset):
    """An asset's review as Open Cloud names it ('Approved', 'Reviewing', 'Rejected'), read through Studio's own Open Cloud
    tool; None when it cannot be read here (no such tool, no asset:read, the asset not listed yet)."""
    try:
        text = studio_mcp.text_of(s.call('open_cloud_invoke', {'studio_id': studio, 'method': 'GET', 'scopes': ['asset:read'],
                                                                'endpoint': f'/assets/v1/assets/{asset}?readMask=moderationResult'}, 60))
    except (RuntimeError, SystemExit, KeyError, TypeError):
        return None
    brace = text.find('{')
    if brace < 0 or ' -> 200' not in text[:brace]:
        return None
    try:
        return (json.loads(text[brace:]).get('moderationResult') or {}).get('moderationState')
    except ValueError:
        return None


def settle(s, studio, ledger, item, what, wait):
    """Waits for one asset's review, keeping what it reads in the receipt: 0 to go on, 2 rejected, 3 still under review
    after `wait` seconds. A review that cannot be read is asked for four times, said, and does not stop the run."""
    if item.get('state') == 'Approved':
        return 0
    end, unread = time.time() + wait, 0
    while True:
        state = 'Rejected' if item.get('state') == 'Rejected' else moderation(s, studio, item['id'])
        if state is None:
            unread += 1
            if unread < 4:  # an asset a few seconds old is not always listed yet
                time.sleep(5)
                continue
            print(f"{what} {item['id']}: its review cannot be read from here (Studio's Open Cloud tool with asset:read): "
                  f'check it on the Creator Hub')
            return 0
        if state in ('Approved', 'Rejected'):
            try:
                ledger.keep(item, state=state)
            except OSError:
                pass  # the id is kept already; the state is read again next time
        if state == 'Approved':
            return 0
        if state == 'Rejected':
            print(f"publish: {what} {item['id']} was rejected by moderation. Stop: change what it shows before sending it "
                  f'again, and tell the owner', file=sys.stderr)
            return 2
        if time.time() >= end:
            print(f"publish: {what} {item['id']} is still {state} after {wait:g} s. Run this again later: what is uploaded is "
                  f'kept in {ledger.path} and is not sent twice', file=sys.stderr)
            return 3
        time.sleep(5)
