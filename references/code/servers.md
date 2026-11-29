# Teleports and work across servers

Places, reserved servers, data shared between servers and restarts. Validation: [coding.md](coding.md); saves: [data.md](data.md). `MessagingService` limits: [monetization.md](../design/monetization.md#purchases).

## Teleporting

- **Teleport from the server with `TeleportService:TeleportAsync(placeId, players, options)`.** The client-side `Teleport` and `ReserveServer` / `ReserveServerAsync` are deprecated, and code written from memory often uses them.
- **Reserved server:** set `TeleportOptions.ReservedServerId` to `HttpService:GenerateGUID(false)`. The first teleport with a new id creates the server; the same id sends later players to it, so keep that id rather than reading the destination's `PrivateServerId` (they match live, and can differ in Team Test).
- **Other targets:** `ServerInstanceId` for a public server; `VipServerId` for a private server (`game.PrivateServerId` keeps players in the one they are in).
- **Teleport data is visible to the client and unencrypted** (`TeleportOptions:SetTeleportData`, read with `Player:GetJoinData().TeleportData`): never put currency, items or permissions in it. Carry those through a data store or a memory store.
- **A call that succeeds can still fail to move the player,** with no error: handle `TeleportService.TeleportInitFailed(player, result, message, placeId, options)`, which fires per player, so a group can split. Wrap the call in `pcall` and retry a few times; Roblox's sample waits 15 s on `Enum.TeleportResult.Flooded` and 1 s on `Failure`.
- **Who may enter a place** is a Creator Hub setting (Access Control for Places): "Secure within universe only" admits players to non-start places only through this game's server teleports.

## Testing teleports

`TeleportAsync` runs in Studio's Test and Team Test without publishing (the destination opens as a new test server, and Studio MCP's playtest can drive it): do not report teleports as untestable. Only places of the same experience; deprecated teleport methods do not run. `PrivateServerId` and `JobId` are empty in Test, `PrivateServerId` is never empty in Team Test, and `VipServerId` teleports fail. [Roblox's page](https://create.roblox.com/docs/projects/teleport).

## Memory stores

[Limits](https://create.roblox.com/docs/cloud-services/memory-stores) are for the whole experience, not per server:

- 1000 + 120 x concurrent users request units a minute; a list or range read costs a unit per item returned.
- Memory of 64 KB + 1.2 KB per user; when users leave, the quota falls only after eight days. At the limit, requests that grow memory fail.
- An item holds 32 KB; a sorted map or queue 100 MB, 1 million items and 100,000 request units a minute.
- Expiry defaults to 45 days: set the shortest that works.
- Studio's data is separate from production's.

## Restarts

`game.ServerRestartScheduled(restartTime, source, attributes)` fires when the server is due to restart (Restart Servers, Open Cloud, or maintenance), and the restart is never earlier than `restartTime`: stop starting rounds and tell players.
