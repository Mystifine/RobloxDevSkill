# Player data and saves

Code that saves, loads or resets player data, read with [coding.md](coding.md): the everyday rules first, then saves that failed, rolled back or vanished, recovery and quotas. Teleports and memory stores: [servers.md](servers.md). Roblox's pages: [limits](https://create.roblox.com/docs/cloud-services/data-stores/error-codes-and-limits), [versioning and caching](https://create.roblox.com/docs/cloud-services/data-stores/versioning-listing-and-caching).

## Everyday rules

- Budget DataStore calls, save on `PlayerRemoving` + `BindToClose` + interval, use `UpdateAsync` for read-modify-write, retry with backoff, session-lock, never yield inside critical sections without a guard.
- **Limits** ([Creator Hub](https://create.roblox.com/docs/cloud-services/data-stores/error-codes-and-limits)): store names, keys and scopes up to 50 characters; a value up to 4,194,304 characters of serialized JSON (measure with `HttpService:JSONEncode`); per server about 60 + 40 per player reads and writes a minute (ordered writes 30 + 5); 4 MB of writes per key a minute; queues of 30 per request type whose overflow is dropped (errors 301-306). Check `DataStoreService:GetRequestBudgetForRequestType` before bulk work.
- **Saves that do not survive a rejoin in Studio: read the output for `StudioAccessToApisNotAllowed` before touching code.** With it, the save library fell back to a memory-only session and wrote nothing. The fix is Game Settings > Security > Enable Studio Access to API Services; a developer panel that shows the save mode (stored or memory-only) makes it visible.
- An `UpdateAsync` transform can run more than once and must not yield; return nil to cancel the write. `BindToClose` gets about 30 seconds for the final saves.

## Releases, resets and old saves

- **Before launch, write no migration** *(default)*: an unreleased game's load only validates, a changed rule needs no conversion code (one owner had removed clamps to an earlier ladder's level caps and specs of old saves), and starting everyone over is a new store version. **Reconciliation that keeps old states is migration too:** an unreleased game's load path still held a renamed-id map per catalog, unknown top-level keys parked under `extra`, orphan buckets for unknown items, a retired feature carried over as its replacement, an old-shaped value moved to its new place, a schema-version loop with no steps, product grants versioned (`grants[n]` plus `grantVersion`) only so receipts of an old version keep their meaning, and a cleanup on spawn for an object older builds attached to characters; the owner had all of it removed. Keep filling missing keys from the defaults (a new field reaches every profile), type repair and value clamps. Delete the specs that only exercised the removed code (5 there) and keep those for the kept validation. Product grants: [monetization.md](../design/monetization.md#purchases).
- **After a publish, old servers load saves the new build wrote:** Roblox keeps old servers running beside new ones after a publish, and a player can join either. The live build's load-time repair (read in its committed code, not seen happen) clamps the top level to its own maximum (660 to 420), closes the new worlds and drops unknown items, then saves that. A release that raises a cap or adds item ids restarts every server as it is published.
- **A profile reset also clears what the load derived from the old profile:** the load stored the profile's last-seen time in runtime state and scheduled the AFK reward 5 s later with the time away worked out at load; a QA setting that gives a tester fresh data on join reset the profile in between, so a brand-new player was paid a day of AFK training and the welcome-back window opened right after the tutorial (the owner's report). Reading the stamp when paying and clearing it in the reset fixed it, and an integration spec sets a day away, resets, and expects 0. A reset (QA, a dev console) clears the time away and session stamps, and delayed load-time grants re-read them when they run.

## Leaderboards and erasure

- **A leaderboard that leaves staff out** decides by account (listed user ids and group roles, which also covers players who are offline), never by a testing permission: a console every Studio tester may open would hide them all. Keep saving their stats and filter only what is shown, reading on through the sorted pages (`AdvanceToNextPageAsync`) until the board has its count of eligible rows.
- **Right to erasure:** when a player has their account deleted, Roblox lists the request in a daily inbox message and calls a Right to Erasure Request webhook if one is set. The creator must delete that player's personal data: configure the game's data store deletion templates for keys that carry the user id, and a webhook for anything else (ordered stores, outside services). Key saves by user id so deletion is mechanical ([RTBF and creators](https://create.roblox.com/docs/production/publishing/RTBF-and-creators)).

## Writes that lose things

- **A write that errored may still have happened.** Read the key back before retrying, refunding or granting again, and read past the cache: `GetAsync` answers from a 4 s local cache by default, so a plain check can return the old value. Pass a `DataStoreGetOptions` with `UseCache = false` (it defaults to true); an uncached read always counts against the limits. The cache belongs to one `DataStore` object: two objects reaching one key (a scoped store and an `AllScopes` one) can disagree.
- **Every write states the key's user ids and metadata again, or they are lost.** `SetAsync`, `IncrementAsync` and `UpdateAsync` keep neither by themselves: an `UpdateAsync` transform takes them from its `keyInfo` argument and returns `value, keyInfo:GetUserIds(), keyInfo:GetMetadata()`. Metadata keys are up to 50 characters, values 250, 300 in total. Ordered stores have no versions or metadata.
- **Check a client's string before it reaches a save.** Bytes that are not valid UTF-8 pass a `typeof` check and then cannot be serialized (`HttpService:JSONEncode` on `"ab\255"` failed "Can't convert to JSON"; `utf8.len` returned `nil, 3`, the second value the bad byte's position). Require `utf8.len(text)` to be non-nil, and reject non-finite numbers ([coding.md](coding.md#security-the-client-is-hostile)). JSON nested deeper than 400 levels is refused too.

## Versions and recovery

- **A version is not a backup of the last hour.** The first write to a key in each UTC hour makes a version; later writes in that hour overwrite it for good. A superseded version expires 30 days after the write that replaced it; the latest never does. A removed key reads nil while its older versions stay readable (which matters for erasure).
- **Snapshot before publishing a change to how data is saved:** the Open Cloud snapshot of all data stores (once a day) keeps the latest data written before it from being overwritten for good by a bad build in the same hour.
- **Restoring:** `ListVersionsAsync` (it filters by time), `GetVersionAsync`, then write that value back with the version's metadata and user ids.

## Experience-wide quotas

Beyond each server's own limits, the whole experience shares a budget per minute, with `CCU` the concurrent users, and Open Cloud calls draw on the same one:

| Requests | Standard and ordered stores, per minute |
|---|---|
| Read | 300 + CCU x 40 |
| Write | 300 + CCU x 20 |
| List | 300 + CCU x 2 |
| Remove | 300 + CCU x 40 |

- `UpdateAsync` spends one read and one write.
- One key takes 25 MB of reads and 4 MB of writes a minute, each request rounded up to a whole KB.
- Storage is 500 MB + 1 MB per lifetime user, counted on the latest versions as Roblox compresses them: do not compress them yourself.
