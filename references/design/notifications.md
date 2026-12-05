# Experience notifications

Roblox notifications a game sends to its players outside the game (a daily reward ready, an egg hatched, a friend beat a record), with a **Join** button that brings them back. What you need, where to click, the default string, sending from game servers, the opt-in prompt, reminders for offline players and testing. Sources: [Experience notifications](https://create.roblox.com/docs/production/promotion/experience-notifications), [User notifications (Open Cloud)](https://create.roblox.com/docs/cloud/guides/experience-notifications), [Secrets stores](https://create.roblox.com/docs/cloud-services/secrets).

## The rules

- **Who gets them:** only players aged 13+ who turned notifications on for this game. Each player receives at most **one a day from a game**, and delivery is never guaranteed: spam prevention gives more reach to notifications players engage with. A notification is not delivered when the game is not eligible, the player is not opted in, the player's daily limit for the game or across all games is reached, a parameter is missing or invalid, or the string was moderated.
- **Eligibility:** at least **100 visits** since launch, the game not under moderation, and the sender allowed to manage the game.
- **Content:** personal and something the player can act on now ("Your Day 4 reward is ready"), never generic advertising. Strings follow the platform-wide Community Standards and text filtering whatever the game's content rating. No dark patterns: no disguised ads, false time pressure, "free" items that need something more, or links into a pre-loaded purchase.
- **Never gate gameplay** on turning notifications on. A task or reward that asks for the opt-in must tick for a player Roblox will not ask (under 13, already on, asked in the last 30 days).

## What you need

1. **A notification string** (its asset id), made in the Creator Dashboard: there is no Open Cloud API for creating one, a group key's **notifications** system offers no string operation, and there is no default string. One string a game, made once by hand.
2. **An Open Cloud API key** with `user.user-notification:write` whose account may manage the game: a key made under the owning group, or the user key of the owner or of a member whose group role manages the experience (a role that only edits developer products is not enough). Check it with one call first (**Which key**, below).
3. **The key in the game's secrets store**, read by the server with `HttpService:GetSecret`.
4. **Allow HTTP Requests** on for the game.
5. **One place in the game that asks players to opt in** (`ExperienceNotificationService:PromptOptIn`).
6. **Server code that sends**, and a schedule when the moment comes while the player is offline (a daily reward opening at midnight).

## Set it up, click by click

**1. The notification string** (the game's owner, or a group member allowed to manage the game):
1. [Creator Dashboard](https://create.roblox.com/dashboard/creations) → the game's thumbnail (a group's game is under the group's creations).
2. Left column, under **Engagement** → **Notifications** → **Create a Notification String**.
3. **Name**: an identifier only you see, which names the string's row in Analytics. **Notification string**: at most **99 characters**, with any number of `{parameter}` placeholders. The game's title is the notification's title by itself; `{experienceName}` puts it in the body too.
4. **Create Notification String**. Then in the table, the **⋯** in the **Actions** column → **Copy Asset ID**. That id is the request's `messageId`; it goes in the game's config, not in a secret.

**The default daily reward string** *(default)*: name `Daily reward ready`, text `Your Day {day} reward is ready: {reward}. Come back and claim it!` (63 characters), both parameters sent as `stringValue`: `day` the reward day's number ("4"), `reward` the reward in words ("250 Gems", "20 Summon Scrolls", "a Legendary hero"). For A/B tests, make a second string with a similar name (`DailyRewardA`, `DailyRewardB`): changing a string's name or the id a request names starts a new Analytics row.

**2. The API key** (a group game: a group owner or a member whose role may manage API keys):
1. Creator Dashboard → switch the creator selector at the top to **the group that owns the game** (a game you own yourself: your own account) → **Open Cloud** → **API Keys** ([the page](https://create.roblox.com/dashboard/credentials?activeTab=ApiKeysTab)) → **Create API Key**. Roblox recommends a group's automation keys come from a dedicated account invited to the group with a role holding only the permissions the task needs; a group key is Revoked when the account that made it loses the right to manage the group's keys (**Regenerate Key** fixes it).
2. Name it for its job ("notifications"). **Access Permissions** → **Select API System** → **notifications** → choose **the game** → **Select Operations** → **`user.user-notification:write`** (sending; the only operation that system offered a group key, so a group key cannot create strings). To let a script write the secret too, add **secret-store** → the game → `universe.secret:read` and `universe.secret:write`.
3. **Security**: leave **Restrict IP addresses** off, since Roblox game servers have no fixed address (Roblox's guidance for keys used in places). No expiration date unless someone will rotate it. A key neither used nor updated for 60 days expires on its own (Auto-Expired: toggle **Enable Key** off and on, or edit a property).
4. **Save & Generate key** and copy it once; it is not shown again. Never paste it into source, logs, a chat or Studio's scripts.

**3. The secret** (only the game's owner or the group's owner can view, create or edit secrets; up to 500 a game):
1. Creator Dashboard → the game → **Secrets** → **Create Secret**.
2. **Name**: what the code passes to `GetSecret` (for example `notification`). **Secret**: the key (at most 1,024 characters). **Domain**: `apis.roblox.com`, never `*`.
3. Live servers and Team Test sessions read it. Local Play does not: `GetSecret` there errors `Can't find secret with given key`, as it does from any client script. To test in Play, add the same name under Studio **File** → **Experience Settings** → **Security** → **Local Secrets**.

**4. HTTP:** Studio **File** → **Experience Settings** → **Security** → **Allow HTTP Requests** on, then save or publish so live servers have it.

**Which key:** a key acts with its account's permissions. Roblox's API keys guide says a user key reaches "any group-owned games where they have the appropriate role", and what decides a send is whether the key's account may manage the experience. Measured on a group game with a made-up message id: the user key of an account that could create and edit the group's developer products (8 made that day) answered 403 `PERMISSION_DENIED` "User id ... is not permitted to manage universe ...", while the group key answered 404 `NOT_FOUND` "Message id ... does not exist", past authorisation. **Check a key that way first:** one send with a fake `messageId` answers 403 (this key cannot send for this game) or 404 (it can), and delivers nothing. Two other 403s say nothing about sending: listing secrets (`GET /cloud/v2/universes/{id}/secrets`: "User <id> does not have permission to view secrets for universe <id>"), since only the game's owner or the group's owner may view, create or edit secrets, and the dashboard's notification-string list (`/notifications/v1/developer-configuration/experience-notifications-list`, a bare 403 with an empty body). A user-owned key whose introspection (`POST /api-keys/v1/introspect`) listed `universe.secret` read and write, `universe.notification-string` read and write and `user.user-notification:write` for every universe got both on a group game, though it had uploaded assets for that group earlier: neither scopes nor past success prove access. **Studio MCP's own OAuth token is no substitute:** `open_cloud_invoke` refused `universe.notification-string:read` and `universe.secret:write` as "has not been granted" (only `universe.secret:read` was granted, which can fetch the secrets public key), and the notification-string endpoints document cookie or API-key auth only. Plan on dashboard clicks, or a script run with a group key the owner made. **Measured with a group key:** made under the owning group with `universe.secret` read and write and `user.user-notification:write` for that game only, it listed the secrets with 200 where the user key had 403. Without the string scopes, which its API systems do not offer, the string list answered 403 `{"errors":[{"code":0,"message":"Scope not authorized."}]}`. So a new game's string is made in the dashboard, and one key with secret write and notification write does the rest once its experience restriction includes that game.

**Scripting the setup** (optional, with that group key in an ignored `.env`): the strings sit behind the dashboard's experimental endpoints, `GET https://apis.roblox.com/notifications/v1/developer-configuration/experience-notifications-list?UniverseId={id}&Count=100`, `POST .../create-notification` with `{name, content, universeId}` and `POST .../update-notification` with `{id, name, content}`. Secrets go through Open Cloud: `GET /cloud/v2/universes/{id}/secrets?maxPageSize=500` (does one with this `id` exist?), then `GET .../secrets/public-key` (its `secret` is the public key in base64, with its `key_id`), the value sealed with libsodium's sealed box to that key (Python: `pynacl`'s `SealedBox`, base64 out), and `POST .../secrets` with `{id, secret, key_id, domain}` to create or `PATCH .../secrets/{name}` with `{secret, key_id, domain}` to update. Introspect each key first (`POST /api-keys/v1/introspect` with `{apiKey}`) for its scopes, remembering they are not proof of access. An idempotent script that reads the list first, creates what is missing and updates what differs can be re-run safely.

## Sending from a game server

`POST https://apis.roblox.com/cloud/v2/users/{userId}/notifications` with the key in the `x-api-key` header as the `Secret` that `GetSecret` returns, never in the body. A game server's request to a Roblox domain allows only `x-api-key` and `Content-Type`, refused before sending (measured in Play): a plain-string key "Header "x-api-key" must have its value be a secret for Roblox resources!", any other header "Header "X-..." is not allowed for Roblox resources!", no key "Header "x-api-key" must be provided for Roblox resources!". Allow **2,500 Open Cloud requests a minute per server**.

```lua
local HttpService = game:GetService("HttpService")
local key = HttpService:GetSecret("notification") -- in pcall: errors when missing (local Play, a typo)

local function send(userId: number, body): (boolean, number?)
	local ok, res = pcall(HttpService.RequestAsync, HttpService, {
		Url = "https://apis.roblox.com/cloud/v2/users/" .. userId .. "/notifications",
		Method = "POST",
		Headers = { ["Content-Type"] = "application/json", ["x-api-key"] = key },
		Body = HttpService:JSONEncode(body),
	})
	if not ok then return false, nil end -- the HTTP call failed: retry later
	return res.Success, res.StatusCode -- 429 or 5xx: retry later; other 4xx: log once (Body), drop
end
```

The body. The Open Cloud guide spells its fields in snake_case (`message_id`, `join_experience`, `launch_data`, `analytics_data`, `string_value`); the package's Luau tables use camelCase (`messageId`, `stringValue`). A send with the camelCase body (`payload.messageId`, `type` MOMENT, `parameters` of `stringValue`s, `joinExperience.launchData`, `analyticsData.category`) was answered 200 with `{"path":"users/<id>/notifications/<uuid>","id":"<uuid>"}`; snake_case was not sent, and Open Cloud's JSON normally reads both. Either way, check the first live response:

```lua
{
	source = { universe = "universes/" .. game.GameId },
	payload = {
		type = "MOMENT", -- the only type
		message_id = "<the string's asset id>",
		parameters = { day = { string_value = "4" }, reward = { string_value = "250 Gems" } }, -- or int64_value
		join_experience = { launch_data = "DailyReminder" }, -- at most 200 bytes; read by Player:GetJoinData() on the join
		analytics_data = { category = "Daily Reward" }, -- overrides the string's name in Analytics
	},
}
```

A success returns `{ path = "users/{id}/notifications/{uuid}", id = "{uuid}" }`. A player past their daily limit is answered as such ("transparent feedback"): log it, never retry it.

**The Creator Store "Open Cloud" package** (Toolbox → Creator Store → Models → Categories → Packages → **Open Cloud**, moved into ServerScriptService, then `require(ServerScriptService.OpenCloud.V2.UserNotification).createUserNotification(userId, { payload = ... })`) needs no key: it calls `OpenCloudService:InvokeAsync("v2", "userNotification", { user = ..., userNotification = ... })` with the game's own authority. The notifications guide still documents it, but the engine reference marks `OpenCloudService` deprecated in favour of HttpService, and the package is Toolbox code, which the skill never uses (SKILL.md, Always 4). In a new setup, read an inserted copy, then delete it, and use the HttpService route above. **A game that already sends with no key or secret** is using this package: flag it as deprecated Toolbox code and offer the move to HttpService, rather than deleting a working sender unasked. Its results mirror the API: `statusCode`, `error` (`code`, `message`), `response` (`id`, `path`).

## Asking players to opt in

Ask where a future notification is clearly worth it: after a daily claim, or on a "turn on notifications" task. The prompt's text is Roblox's and cannot be changed. It does not appear for a player under 13, one already opted in, or one shown it for this game in the last 30 days.

```lua
-- client
local asked, can = pcall(ExperienceNotificationService.CanPromptOptInAsync, ExperienceNotificationService)
if asked and can then
	local closed = false
	local conn = ExperienceNotificationService.OptInPromptClosed:Connect(function() closed = true end)
	pcall(ExperienceNotificationService.PromptOptIn, ExperienceNotificationService)
	local waited = 0
	while not closed and waited < 30 do waited += task.wait(0.25) end -- never wait unbounded
	conn:Disconnect()
end
-- then tick the task whatever was answered: the game cannot read the choice, and gating on it is forbidden
```

- **Cap the wait.** In Studio Play `OptInPromptClosed` never fired until the modal was answered, and a button waiting on it sat on "..." for minutes. A 30 s cap kept the flow moving. Social prompts in general: [coding.md](../code/coding.md#known-pitfalls) (favorites, group joins).
- **The prompt is invisible to captures and swallows clicks:** after `PromptOptIn`, a Cancel/Yes ConfirmationPrompt under `CoreGui.NotificationModals` stayed open, absent from every capture, while every click on the game's buttons did nothing ([play-input.md](../code/play-input.md)).

## Reminders for offline players

A moment that arrives while the player is away (the next daily reward opening) needs a schedule every server can read.
- **Take the due time from the game's own daily rule:** a calendar daily (opens at UTC midnight, missed days reset) is due at midnight and expires at the end of that UTC day, when the day it names is gone, its sends spread as below. A rolling daily (opens 24 h after the last claim and never resets) is due at the next claim time, never sooner than a minimum away (2 h in one game), kept for a 24 h window, and needs no spread, since claim times already differ.
- **Read the leaving player's data from the data layer's own leave hook,** not a separate `PlayerRemoving` handler: a profile layer that marks the session releasing in its own `PlayerRemoving` handler and then returns nil from its getter left a reminder service's later handler with no data (handler order decides). A hook the data layer runs synchronously just before the release (`OnPlayerLeaving(player, data)`) gave the final data, and a kick in Studio Play wrote the expected MemoryStore entry. A cache kept while the player is online works too.

One design for a calendar daily, **run in Studio but not across live servers**:
- **Write on leave:** a MemoryStore SortedMap sharded by `userId % shards` (8 shards), key the user id, value `{ At, Day }`, sort key `At` (`map:SetAsync(key, value, expiration, At)`). Expiration (at most 45 days, 3,888,000 s) ends when the moment does: a daily reminder expires at the end of its UTC day, when the day it names is gone. Remove the entry when the player rejoins.
- **Spread the sends:** `At` = the moment plus `userId % 1800` seconds, so every server's midnight sends spread over 30 minutes instead of one second.
- **Dispatch:** every 60 s each server reads due entries per shard, starting from a random shard: `map:GetRangeAsync(Enum.SortDirection.Ascending, 50, nil, { sortKey = now + 1 })`, an exclusive upper bound that in Studio returned the entry due now. It **claims** each entry in `UpdateAsync` by writing a `Claimed` time (returning nil when another server's claim is under 300 s old cancels the write), sends, then removes it. A 429 or 5xx keeps the claim, so another server can retry after it lapses. A missing secret is looked up again every 600 s rather than on every send.
- Studio's memory stores are separate from live ones. The multi-server claim and a real send are untested: watch the first day's sends in the live server logs and the dashboard before trusting it.

## Testing

- **Local Play** reaches the send only with a Local Secret, and Roblox may still refuse delivery to the tester. A real delivery needs a live server (or Team Test), an account aged 13+ that opted in, and a game with 100 visits. The notification lands in the Roblox app's notification stream.
- **Results:** Creator Dashboard → the game → Engagement → Notifications → **Analytics**: opted-in users (including under-13s, who receive only update announcements), impressions, clicks, CTR, turn-off and dismiss rates; the summary shows after 100 impressions in total, and a string's row after 100 of its own.
- Log a refused send once per status (the code and the first 300 characters of the body), never the key: `print` of a `Secret` shows only `Secret(<name>)`.
