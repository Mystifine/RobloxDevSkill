"""Upload one file through Open Cloud (references/safety/uploading.md) and wait for moderation.

  python upload_asset.py FILE [FILE ...] (--group ID | --user ID) [--manifest assets.json [--new-manifest]] [--type Decal|Model|Audio|Animation] [--name NAME]
                         [--description TEXT] [--env-file .env] [--key-var ROBLOX_CLOUD_API_KEY] [--timeout 300] [--dry-run]

Prints one JSON line a file: assetId, assetType, displayName, moderation (Approved, Rejected, ...) and the operation id.
Exit codes: 0 approved, 1 a failed request, 2 not approved, 3 still pending after --timeout, 4 the key's account is moderated.
A refused request (HTTP 403) is retried once a minute later before it fails the batch, except "User is moderated": a hold on
the account behind the key, which fails every call with it, reads included, until the owner resolves it. That stops the batch
at once, with no retry: stop all uploads, tell the user, and never switch key or account.

- An asset whose operation finishes as Reviewing is polled (GET assets/v1/assets/{id}, every 20 s) until it settles or --timeout runs out; it
  took about two minutes for one audio file. Still under review, it goes in the manifest as that, and a rerun asks again instead of resending.

- Several files go in order and stop at the first that is not approved, so nothing more is sent after a rejection.
- --manifest keeps each file's result by its stem with its hash: a file already approved at the same hash is reused, not resent, so a
  batch can be rerun after any change. It holds ids only, never the key. A manifest that is not found stops the run before anything is
  sent (a mistyped name or another working folder would otherwise upload the whole batch again), unless --new-manifest says nothing
  was published yet. Each id is written to it before a word is printed (a print can fail: BrokenPipeError, UnicodeEncodeError), and
  each write reads the file again, so two runs on one manifest keep each other's entries.

- The creator is the experience's owner (references/safety/uploading.md says how to find it).
- The key comes from the environment (--key-var) or the --env-file (KEY=VALUE lines) and is never printed.
- The type follows the extension: .png .jpg .jpeg .bmp .tga a Decal (its image id: InsertService:LoadAsset in Studio),
  .fbx .obj .gltf .glb .rbxm a Model, .mp3 .ogg .wav .flac Audio. Tested with .png Decals and .fbx Models. An animation is a .rbxm saved
  by Studio (SerializationService, as `studio_mcp.py save` and clip_import.py write it) with --type Animation (publish_r6_clips.py
  for the default set): eight KeyframeSequences uploaded to a group this way were approved and played in that group's game.
- --dry-run prints the request without the key and sends nothing."""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

API = 'https://apis.roblox.com/assets/v1'
REVIEWING = ('Reviewing', 'MODERATION_STATE_REVIEWING')
SETTLE_POLL = 20  # seconds between reads of an asset still under review
FORBIDDEN_WAIT = 60  # seconds before the one retry of a refused (403) request
MODERATED = 4  # exit code for "User is moderated": the account is on hold, so nothing is retried
TYPES = {'.png': ('Decal', 'image/png'), '.jpg': ('Decal', 'image/jpeg'), '.jpeg': ('Decal', 'image/jpeg'),
         '.bmp': ('Decal', 'image/bmp'), '.tga': ('Decal', 'image/tga'), '.fbx': ('Model', 'model/fbx'),
         '.obj': ('Model', 'model/obj'), '.gltf': ('Model', 'model/gltf+json'), '.glb': ('Model', 'model/gltf-binary'),
         '.rbxm': ('Model', 'model/x-rbxm'), '.mp3': ('Audio', 'audio/mpeg'), '.ogg': ('Audio', 'audio/ogg'),
         '.wav': ('Audio', 'audio/wav'), '.flac': ('Audio', 'audio/flac')}


def read_key(var, env_file):
    if os.environ.get(var):
        return os.environ[var].strip()
    if env_file:
        for line in open(env_file, encoding='utf-8'):
            name, _, value = line.strip().partition('=')
            if name.strip() == var:
                return value.strip().strip('"\'')
    sys.exit(f'no API key: set {var} or pass --env-file with a {var}= line')


def call(key, method, url, body=None, headers=None, forbidden_wait=None):
    # Polling is safe to repeat, so a dropped connection is retried there: one reset ended a long batch. A POST
    # is not, since it may have gone through: it fails, and a rerun of the batch decides. A 403 is a refusal, so
    # nothing went through: it is retried once after FORBIDDEN_WAIT (a group's uploads were refused mid-batch and
    # the same key took them a minute later); a second 403 fails. "User is moderated" is never retried: every call with
    # the key failed with it, reads included (once minutes after an image was rejected), and a retry is one more refused
    # request against an account on hold.
    tries, attempt, refused = (5 if method == 'GET' else 1), 0, False
    while attempt < tries:
        req = urllib.request.Request(url, data=body, method=method, headers={'x-api-key': key, **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read() or b'{}')
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")[:800]
            if e.code == 403 and 'user is moderated' in text.lower():
                print(f'HTTP 403 {method} {url}: User is moderated. The API key\'s account has a moderation action, and '
                      'every call with this key fails, reads included, until its owner resolves it. Stop all uploads and '
                      'tell the user; do not retry, resend, or switch key or account.', file=sys.stderr)
                sys.exit(MODERATED)
            if e.code == 403 and not refused:
                refused = True
                wait = FORBIDDEN_WAIT if forbidden_wait is None else forbidden_wait
                print(f'HTTP 403 {method} {url}: refused, retrying once in {wait} s: {text}', file=sys.stderr)
                time.sleep(wait)
                continue
            print(f'HTTP {e.code} {method} {url}: {text}', file=sys.stderr)
            sys.exit(1)
        except urllib.error.URLError as e:
            print(f'{method} {url}: {e.reason}', file=sys.stderr)
            attempt += 1
            if attempt < tries:
                time.sleep(3 * attempt)
    sys.exit(1)


def status(state):
    """The exit code for a moderation state."""
    return 0 if approved(state) else 3 if state in REVIEWING else 2


def approved(state):
    return state in ('Approved', 'MODERATION_STATE_APPROVED')


def settle(key, asset_id, state, end):
    """The asset's moderation state once it leaves review, or the last one read when `end` comes first. A failed read is not a
    verdict, but a moderated account stops everything."""
    while state in REVIEWING and asset_id and time.time() < end:
        time.sleep(SETTLE_POLL)
        try:
            state = call(key, 'GET', f'{API}/assets/{asset_id}').get('moderationResult', {}).get('moderationState', state)
        except SystemExit as e:
            if e.code == MODERATED:
                raise
            return state
    return state


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    ap.add_argument('file', nargs='+')
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument('--group', help='group id (the experience is group-owned)')
    who.add_argument('--user', help='user id (the experience is user-owned)')
    ap.add_argument('--type', choices=['Decal', 'Model', 'Audio', 'Animation'])
    ap.add_argument('--name')
    ap.add_argument('--description', default='')
    ap.add_argument('--env-file')
    ap.add_argument('--key-var', default='ROBLOX_CLOUD_API_KEY')
    ap.add_argument('--timeout', type=float, default=300)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--manifest', help='JSON of results by file stem: what is approved at the same hash is reused')
    ap.add_argument('--new-manifest', action='store_true', help='start --manifest: nothing in this batch was published before')
    a = ap.parse_args()
    if len(a.file) > 1 and a.name:
        ap.error('--name goes with one file')
    if a.new_manifest and not a.manifest:
        ap.error('--new-manifest goes with --manifest')
    if a.manifest and not os.path.exists(a.manifest) and not a.new_manifest and not a.dry_run:
        sys.exit(f'manifest {a.manifest} not found: give the existing one, or --new-manifest if nothing here was published')
    done = read_manifest(a.manifest)
    for path in a.file:
        stem = os.path.splitext(os.path.basename(path))[0]
        with open(path, 'rb') as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        entry = done.get(stem, {})
        if entry.get('sha256') == sha and approved(entry.get('moderation')):
            print(json.dumps({**entry, 'reused': True}))
            continue
        if entry.get('sha256') == sha and entry.get('moderation') in REVIEWING and not a.dry_run:
            # (sent already: ask again, never send it twice)
            state = settle(read_key(a.key_var, a.env_file), entry.get('assetId'), entry['moderation'], time.time() + a.timeout)
            record = {k: v for k, v in entry.items() if k != 'sha256'} | {'moderation': state}
            code = status(state)
        else:
            code, record = upload(a, path)
        if record and record.get('assetId') and code in (0, 3) and a.manifest and not a.dry_run:
            # (the id first: once printed and lost, it would exist only at Roblox)
            done = read_manifest(a.manifest) | {stem: {**record, 'sha256': sha}}
            with open(a.manifest, 'w', encoding='utf-8') as f:
                json.dump(done, f, indent=2)
        if record:
            print(json.dumps(record))
        if code:
            return code
    return 0


def read_manifest(path):
    """The manifest as it is on disk now ({} when there is none yet)."""
    if not path or not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def upload(a, path):
    ext = os.path.splitext(path)[1].lower()
    if ext not in TYPES:
        sys.exit(f'unsupported file type {ext}: ' + ' '.join(sorted(TYPES)))
    kind, content_type = TYPES[ext]
    creator = {'groupId': str(a.group)} if a.group else {'userId': str(a.user)}
    request = {'assetType': a.type or kind, 'displayName': a.name or os.path.splitext(os.path.basename(path))[0],
               'description': a.description, 'creationContext': {'creator': creator}}
    if a.dry_run:
        print(json.dumps({'request': request, 'contentType': content_type, 'bytes': os.path.getsize(path)}))
        return 0, None
    key = read_key(a.key_var, a.env_file)
    b = uuid.uuid4().hex
    head = (f'--{b}\r\nContent-Disposition: form-data; name="request"\r\nContent-Type: application/json\r\n\r\n'
            f'{json.dumps(request)}\r\n--{b}\r\nContent-Disposition: form-data; name="fileContent"; '
            f'filename="{os.path.basename(path)}"\r\nContent-Type: {content_type}\r\n\r\n')
    with open(path, 'rb') as f:
        body = head.encode() + f.read() + f'\r\n--{b}--\r\n'.encode()
    op = call(key, 'POST', API + '/assets', body, {'Content-Type': f'multipart/form-data; boundary={b}'})
    op_id = op.get('operationId') or op.get('path', '').split('/')[-1]
    end = time.time() + a.timeout
    while time.time() < end:
        res = call(key, 'GET', f'{API}/operations/{op_id}')
        if res.get('done'):
            r = res.get('response', {})
            state = settle(key, r.get('assetId'), r.get('moderationResult', {}).get('moderationState'), end)
            record = {'assetId': r.get('assetId'), 'assetType': r.get('assetType'), 'displayName': r.get('displayName'),
                      'moderation': state, 'operation': op_id, 'error': res.get('error')}
            return status(state), record
        time.sleep(3)
    print(json.dumps({'operation': op_id, 'moderation': 'pending', 'poll': f'{API}/operations/{op_id}'}))
    return 3, None


if __name__ == '__main__':
    sys.exit(main())
