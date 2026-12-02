# VFX

Goal: an effect that is unique to the ability and reads clearly, not a remix of two presets. Hits, injuries and defeats default to the stylized effects in [no-gore.md](../safety/no-gore.md) (flashes, sparks, stars, puffs, element effects), within the experience's maturity label. Upload new textures neutral (white or grey) and tint them with `Color`; a pack's existing textures are fine by id (the project's own exclusions win).

Resolve visual direction through [visual-style.md](visual-style.md): match the selected shape language, palette, texture treatment and timing, without assuming a simulator/cartoon look. Existing packs supply compatible components, not the art direction. Keep the content/upload rules above when adapting another style.

Attacks (auto attacks, weapon swings, abilities and specials): also [hit-vfx.md](hit-vfx.md), their weight, whiffs, cut lines and slashes.

## 1. Research before building

1. Find the project's VFX player/utility, existing templates, and VFX packs (search Workspace, ServerStorage, ReplicatedStorage, the repo's `assets/`). Also check installed plugins' asset libraries ([assets.md, Plugin asset libraries](../safety/assets.md#plugin-asset-libraries)) before creating effects, and generate a texture or model a mesh only when none of these has one that fits: generation is the costly path. Read how existing effects are authored so yours plays through the same path.
2. Inspect the available textures and emitters: list their texture ids, flipbook layouts and original settings. Render flipbooks as contact sheets (Roblox thumbnails API) or preview them in Studio; do not pick a texture by name alone. Effects from a supplied pack (surveying it, its emitters' facing, its brightness in the game's light, capping it to a cast) add [vfx-packs.md](vfx-packs.md).
3. Decide the beats (anticipation, release, impact, residue) and the layers per beat (core flash, body, edge, sparks, smoke/dust, light, ground mark). Give each layer its own texture, size curve and timing. A sequence of strikes gets its own burst, bright frame, shake and sound per impact *(default)*: a continuous spray at the contact point cannot mark separate blows once they are spaced out.

## 2. Tune the properties, do not accept defaults

For every emitter set deliberately: `Texture`, `Color` (ColorSequence), `Transparency`/`Size` (NumberSequences), `Rate` or burst count, `Lifetime`, `Speed`, `SpreadAngle`, `Acceleration`, `Drag`, `Rotation`/`RotSpeed`, `Squash`, `LightEmission`, `LightInfluence`, `Orientation`, `EmissionDirection`, `ZOffset`, `LockedToPart`, `TimeScale`, `FlipbookLayout`/`FlipbookMode`/`FlipbookFramerate`, `Shape*`. Contrast layers in size, speed and lifetime (fast thin sparks over slow soft body). A particle's `Color` runs over its life: an aurora ribbon emitter with a green-teal-violet `ColorSequence` showed only green and teal, the violet arriving as it faded; two emitters, one green and one violet, showed both side by side. Show several colours at once with one emitter per colour.

**Break every ZOffset tie on a host:** emitters with one parent at the same `ZOffset` swap draw order as the camera moves, unless all of them are additive (`LightEmission` 1); 592 of 887 multi-emitter hosts in one game had such a tie. Order them back to front: smoke and dust, glow and fire, cores and flashes, rings and slashes, sparks and debris, alpha before additive. `Inspector.lint` reports `zoffset-tie` and `Inspector.layer(root)` fixes it (section 8).

## 3. Attribute contract (burst timing)

*(default: a project with its own contract keeps it)* Each `ParticleEmitter` carries attributes; templates store `Enabled = false`.

| Attribute | Meaning |
|---|---|
| `EmitDelay` | seconds after play before this layer starts (default 0) |
| `EmitCount` | particles in the initial burst (default: the emitter's `Rate`) |
| `EmitDuration` | seconds the emitter stays `Enabled` after the burst (0 = burst only) |

Use the **project's existing player** for this (it already honours these and graphics settings). If none exists, use [scripts/ParticlePlayer.luau](../../scripts/ParticlePlayer.luau), which implements the same semantics.

Count scaling: scale `EmitCount` on the client, with a **minimum of 1** for any layer whose count is above 0, so weak devices thin an effect but never delete a layer. A manual quality level gives `Value/10` (`UserSettings().GameSettings.SavedQualityLevel`). `Automatic` is the default and what most phones run, so it says nothing about the device: use the measured frame rate instead (the fallback player: 1 at 55 fps and up, down to 0.3 at 25 fps), and take the lower of the two. If the project's player treats `Automatic` as full quality, or scales without that minimum (for example passing `count * factor` straight to `Emit`), tell the user. Optional per-layer attributes the project may use: `Detail` (dropped at distance / on low settings), `FullRate`, `Tint`, `Lifetime` (template).

## 4. Smooth in, smooth out

- Every particle exits by `Transparency` -> 1, `Size` -> 0 or `Squash` at the end of its life, and enters the same way; a layer that only ends because its lifetime ran out pops out midair (checked by `Inspector.lint`, section 8).
- Fade lights (`Brightness` tween), decals, beams (`Transparency`/`Width`), trails and meshes (scale + transparency) rather than destroying them while visible.
- **Fade a light behind a see-through object before the object:** a Neon rim behind a fading panel showed through it and tinted the whole face on the way out; taking the rim out at three times the panel's fade rate fixed it.
- Teardown order: stop emitting (`Enabled = false`) -> let existing particles and tweens finish -> destroy. Do not destroy before `EmitDelay + EmitDuration + Lifetime.Max` (plus a small buffer) has passed for every emitter, and the longest fade for everything else. Compute this from the emitters rather than guessing; sustained effects expose a `Stop()` that does the same.
- Clean up on interrupt (death, unequip, cancel, player leave) with the same fade path.
- **Never start a delayed tween on a property another tween is still animating:** played at once with a `TweenInfo` delay, a fade-out cancelled the running grow-in on `Size`, so beams and columns stayed 0.2 studs long. Start the second with `task.delay` after the first, or on its `Completed`.

## 5. Placement (where an effect spawns)

An effect that appears in the air, on a head or inside a body is a placement bug, not a style choice.

- **Never use a character's root position as a ground point.** `HumanoidRootPart` is about 3 studs above the floor and the head about 2.6 above that. A locked target position is a hip, not a floor.
- **Ground effects** (rings, cracks, pools, telegraphs): ray straight down from just above the point (4 studs, not 8 or more, so a ceiling is not hit), 40 studs long, **ignoring every character, monster, shadow, other effect and non-collidable prop** (`RaycastParams.RespectCanCollide = true`, plus an exclude list built from all of them; reuse the project's helper, for example `SkillMath.params` + `ground`). The ray must not start inside what it ignores and must not stop on a head, a drop of VFX or a decal. On a **miss, drop to the feet (point minus the hip offset), never leave it at hip height**. Lift 0.1-0.5 studs over the floor's flat dressing, and use `hit.Normal` for slopes.
- **Body effects** attach to the right part by an Attachment (a crown on the Head, a foot ring on the foot or root's floor point, a hand glow on the hand), never by a world offset from the root that drifts. An aura or other effect on a character the game moves sets `LockedToPart = true`, so it rides with the body instead of trailing behind *(default)*. Auras, tints on a textured mesh, transformations, payoffs that fly to a character, and camera kicks (field of view, shake): [character-fx.md](character-fx.md).
- **Keep contrast between an effect and the subject inside it:** a white creature inside a white mist burst, plus an emitter filling its whole body volume, read as a ghost. Start the mist where the subject appears rather than around all of it, thin the wisps, or change one of the two colors. A rising bank meant to wrap a figure starts below its feet: a steam bank emitted at a third of the height of 110-stud figures, its 26 to 60 stud particles rising, hid them to the shoulders; 12 studs lower and at half strength, they stood out of it.
- **An effect sized from a small host gets a floor in studs and emits round it:** stars sized 0.42 x (the pet's span / 3), clamped at 0.6, came to 0.25 studs on a 1.9-stud pet and did not show at all in a Play capture from 8 studs; with the scale floored at 1 (span / 2), peaks of 0.7 studs (glints 1.3) and emission from a cube round the pet rather than inside its mesh, they read clearly.
- **Air effects** (meteors, auras at chest height) declare their height from a named constant and are marked `Airborne` for the inspector.
- **Derive spawn points on the server from authoritative facts** (the target's floor point, the boss's feet) and send those; clients should not guess heights from hip positions.
- Check with `Inspector.placement(container)` (section 8): it flags `floating` parts and parts `in-body`, run with a real character standing on the stage.

## 6. Meshes

Secondary. Add a mesh only when it fits well (slash arcs, shockwave rings, cones) or as a flipbook carrier. Take one from the project's packs or installed plugins' libraries before modeling one: VFX plugins sometimes ship these meshes ([assets.md, Plugin asset libraries](../safety/assets.md#plugin-asset-libraries)). Keep it low-poly, one material, `CanCollide/CanTouch/CanQuery = false`, `Massless`, and fade it like any other layer. Neon and bright Metal take deep, saturated colours under the game's bloom: light warm tones turn yellow and pale Neon loses its outline ([environment.md](environment.md), Lighting).

- **A stretched sphere is a Block with a `SpecialMesh` of `MeshType` `Sphere`:** a Ball part stays round, so tail and serpent segments sized as long Ball parts rendered as strings of round beads; a Block part with a sphere SpecialMesh scaled to the size gave true ellipsoids, and the tails read as continuous.

## 7. Budget and gotchas

- Set and respect a budget per cast (particles, parts, beams, lights) and per-viewer limits (distance cull, concurrent effects). Preload textures. Avoid big stacked transparent quads (overdraw). Never create instances per frame.
- `Orientation = VelocityParallel` lays the texture's width along motion, so tip-up textures go sideways; pick or rotate textures accordingly. A streak along the motion needs a negative `Squash`: -2.4 drew along it, +2.4 as dashes across it. Squash scales the length about 2^|Squash|: -0.8, -1.4 and -2.0 on a 4-stud flare drew about 6.4, 9.4 and 12 studs, and at 2.4 to 2.6 a 6-stud flare became a hair-thin line tens of studs long that vanished at gameplay distance. A camera-facing particle's positive `Rotation` turns it counter-clockwise on screen.
- Legacy `Fire`/`Smoke` objects follow the part's Y axis (sideways on rotated or cylinder parts); prefer `ParticleEmitter`. **A `ParticleEmitter` on a prop goes on an upright Attachment, never straight on a rotated part:** fires parented to cylinder parts sprayed sideways, since a Roblox cylinder runs along X, an upright one is turned 90 degrees and its `Top` face points sideways, so `EmissionDirection` `Top` fired horizontally. Rebuilt on an Attachment set to `WorldCFrame = CFrame.new(top)`, with a flame-tongue flipbook (`Grid4x4`, `FacingCameraWorldUp`, an upward `Acceleration`), the flames stood straight. A sweep for emitters whose host's `Top` face was not world-up (its Y under 0.9) found 116 in saved worlds: run one after building props.
- Additive emission (`LightEmission = 1`) can show rectangular texture backgrounds; check the texture's alpha before trusting it.
- **Roblox's `forcefield_glow` textures are blue themselves** (`rbxasset://textures/particles/forcefield_glow_main.dds`): tinted white at `LightEmission` 1 they still showed dark blue. For a white streak or line, use thin white Neon geometry (with a pale sheath) or a white texture.
- Low `LightEmission` does not make fire solid: a pale-tinted fire texture turned dark olive smoke. Keep fire emissive and get contrast against a bright sky another way (a darker layer behind it).
- **Beams:** the width runs along the attachments' Y axis (with Y toward the camera the band lies edge-on) and the curve along their X: the control points are `Attachment0` plus its X times `CurveSize0` and `Attachment1` minus its X times `CurveSize1`. With X along the chord the curve does nothing: point an end's X away from the chord for the ribbon to bend. Ribbons laid side by side show gaps, so cloth (a cape) reads better as a few broad overlapping beams. A texture's height runs along the beam, its top toward `Attachment0`, and a positive `TextureSpeed` moves it toward `Attachment1`: draw an arrow pointing down its image, since one pointing along the image's width rendered as a zigzag across the beam.
- **Scaling an effect prop:** `Model:ScaleTo(n)` scales part sizes, attachment offsets, emitters' `Size`, `Speed` and `Acceleration` and beam widths, but not `PointLight.Range`; `ScaleTo(1)` restores them all. Put a lone part in a Model first, and scale lights yourself.
- Only the local client draws its own predicted effects; do not also replay them for that player.
- **A colour grade tints additive particles too:** a `ColorCorrectionEffect` tinted 168,178,255 at Brightness -0.2 turned a gold (255,226,92) aura at `LightEmission` 0.75 into a pale lavender wash over the whole frame, and with bloom such a wash goes white. Find the cause by switching emitter groups off in place on a held frame (the aura's glow off changed nothing, every emitter off cleared it); a light tint (214,220,255, Brightness -0.1, Saturation +0.06) and `LightEmission` 0.45 on the flames brought the gold back.
- **Effect templates curated in Studio go into an `.rbxm` that Rojo maps:** a template folder that lived only in the saved place would have left a fresh `rojo build` with no effects. Save it to `.rbxm`, add its `$path`, and read it back for a script count (14 templates, 53 emitters, 0 scripts).
- **A burst ring expands as thin segments, never as a filled disc** *(default)*: shockwaves built from a neon ring helper with a filled inner disc, a `ForceField` cylinder shock, and pack templates with large flat `VelocityPerpendicular` emitters (63-64 studs) all drew as solid coloured or white floods over the floor: every cast's frames showed a pale disc covering the caster. Neon also pushes pale palette colours to white, and strong PointLights washed the floor the same way. A ring of 24 thin rod segments that grows and fades, slam templates at half scale, and lights dimmed to a range of about 4x the radius at brightness 3 removed the floods in all 30 captures.

## 8. Inspect (an effect is not done until it passes)

[scripts/VFXInspector.luau](../../scripts/VFXInspector.luau) checks section 4: every particle leaves by fading, shrinking or squashing (never by lifetime alone), and nothing is destroyed while visible. Studio Edit captures omit particles, so **lint in Edit, look in Play** (Client DataModel; load the module as SKILL.md Scripts describes).

1. **Lint, Edit, instant:** `local findings, text = Inspector.lint(templateOrFolder)`. Fix every `ERROR` (`no-exit`, `trail-tail`, `zoffset-tie`; `Inspector.layer(root)` repairs the last, keeping every order already set between different ZOffsets): the end of life must be transparent (>= 0.95), tiny, or squashed (`|Squash|` >= 1 and 0.5 above its start; calibrate against a held frame). `Inspector.fixExit(root)` repairs them (holds the curve, fades the last 22% to 1) before you write the template back. `flipbook-exit` is a warning: a one-shot flipbook ends on its own last frame, so confirm it in step 4 or fade it anyway. A deliberately hard-edged layer opts out with the boolean attribute `InspectIgnore` and a comment saying why.
2. **Stage, Play client:** `Inspector.hideUI(true)`; `Inspector.preload(template)` (a cold effect can freeze before its textures arrive and photograph empty); `local stage = Inspector.stage()` (a **sphere caster** and a **cube target** on a dark plate high above the map). Play the effect from `stage.Caster` toward `stage.Target` through the project's player (`stage.Frame` sits at the caster, facing the target).
   - **With the real animation** (skill and attack effects): `Inspector.stage({ Rig = character, Victim = dummy, Animation = id })` stands copies in place of the sphere and cube, on the floor as the engine stands them (HipHeight). `local track = stage:Play()`, then `track:GetMarkerReachedSignal("Hit"):Wait()` and play the effect, so each layer's `EmitDelay` is judged against the real pose (the slash follows the weapon's arc, the flash lands on the impact frame). Use only a clip that passed AnimationInspector ([animation.md](../animation/animation.md) section 4), and its published id: a temporary id from `RegisterKeyframeSequence` may not load on the client. Keep the camera close, since tracks more than about 150 studs from the camera do not play.
3. **Watch:** `local watch = Inspector.watch(container)` before playing; after the container is gone, `watch.Stop()` (it yields a frame) lists `popped` (part, decal or light removed while visible) and `cut-off` (emitter, beam or trail removed with particles alive, including a container destroyed or a `Debris` lifetime that ignores `TimeScale`). Fix by fading first and destroying after `EmitDelay + EmitDuration + Lifetime.Max / TimeScale`. Run every cast of a system through it (stage the real payload) rather than one sample.
4. **Look:** take `times = Inspector.keyTimes(container)` right after playing. For each time: play a fresh copy and `Inspector.hold(container, t)`; the frame is then snapshotted out of reach of the project's `Debris`, tweens and `Destroy` (a staged rig freezes in the same frame), so capture latency does not matter and **you can move the camera and capture it as many times as you like**:
   - Camera `stage:Camera(kind, { Zoom, Focus, Fov })` (Zoom 0.5 is twice as close, 2 twice as far; Focus aims at an impact spot):

     | kind | use |
     |---|---|
     | `side` (default) | whole path, height, travel |
     | `iso` | the shape |
     | `top` | ground coverage, radius, cones and rings |
     | `front` / `behind` | from beyond the target back at the caster / down the path |
     | `close` | particle detail |

     `Inspector.views` is the ready sweep (`side`, `iso`, `top`, `close` at 0.6). `stage:Show({ Target = false, Caster = false, Floor = false })` hides the props for an unobstructed view; show them again to judge scale and aim.
   - Placement: `Inspector.placement(container)` after the effect has landed (with a real character on the stage): `floating` and `in-body` mean it spawned in the air or inside a body.
   - For one emitter's last frame: `Inspector.endFrame(stage, emitter)` then capture; particles still clearly visible there vanish midair.
   - **An effect the game itself plays** (no staged copy): slow it at its source in the frame it emits, `TimeScale` 0.03 on its emitters inside the event that emitted them and the same factor on its scripted pieces' clock: tween times, projectile speeds and recipe delays (freezing only the particles left Neon projectile heads, beams and columns out of the shot, their tweens and Debris running on; one Studio-only attribute dividing all of them by 20 caught whole casts mid-flight); freezing 40 to 75 ms later still missed its 0.12-0.18 s particles. Drive that from a temporary LocalScript in PlayerGui that reads a player attribute (an `execute_luau` call changes only its own VM's copy of the effect module), holding a Scriptable camera by `BindToRenderStep` (the harness resets a camera type `execute_luau` changes); flipping the attribute from `execute_luau` then freezes the effect mid-flight, say a crescent flying 26 studs at 110 studs/s, for capture.
5. **Clean up:** `Inspector.release()`, `stage:Clear()`, `Inspector.hideUI(false)`, delete the ModuleScript; confirm no instances, tweens or connections remain.

Capture caveat: a Studio capture can return a stale or blank frame right after you change the camera or start an effect. Wait about 6 s, and treat two identical successive captures as a stale frame, not as an empty effect; judge time-varying effects by looping them every few seconds, or from held frames. An unpublished place (PlaceId 0) may load none of the game's own textures ([ui.md](../ui/ui.md)), so inspect in a published copy. `Inspector.hold` keeps emitters and beams that sit on parts as well as on attachments.

A whole sequence (a cutscene, several effects on one clock) is held and checked by its own clock: [cutscenes.md](cutscenes.md).

Notes: layers whose `EmitDelay` is later than the held time fire into the frozen frame as fresh births; compute `keyTimes` before `hold` (it empties the container). The Studio MCP runs calls one at a time: start long-running work from a fixture Script and poll, rather than expecting two calls to overlap.
