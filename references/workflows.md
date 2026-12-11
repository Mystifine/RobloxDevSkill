# Workflows: a request as a path through the references

A request names what is handed over, the end state wanted, and a few settings. `SKILL.md`'s route table gives each part of the work its file; this file gives the order, where to enter and what closes each step. Load it when a request spans several of those rows or says where the work must end ("build this and bring it into Studio", "animate it, then publish", "here is a model").

## Run a path

1. **Pick the row by what is asked, and enter where the handed-over work stands.** A finished model skips modelling; clips that exist skip animation; a creature already in Studio starts at its setup.
2. **Say the step list in one line before starting,** with the end state: "spec, build, compare, clips, final mesh, clips, Studio preview; no upload".
3. **Load a step's file when you reach it, not before.** A step is done when its gate passes, and a gate is a script's result or a named check, never one look at a render.
4. **Stop at the end state asked for:** source files only (Blender, code on disk); in Studio with nothing uploaded (a preview, a play test); or published (assets uploaded, ids recorded), which always needs the owner's go-ahead ([uploading.md](safety/uploading.md)). Report which was reached and what was not verified.
5. **Install art before anything that copies it, and rebuild the copies when art lands later:** a map generator copied template models (eggs, arm displays, a stall) from `ReplicatedStorage.Assets` into the saved map and fell back to part stand-ins without a warning. The worlds were built (z-fight 0) before the eggs and arms were installed, so 6 pedestals and 39 arm pads kept their stand-ins while z-fight 0, 191 of 191 specs and an egg check that looked at `Assets`, not the map, all passed. The sign: the map's stand held `Egg` as a Part while `Assets.Eggs` held the Model. Check that a built map uses every template `Assets` has, with no fallback where a template exists.
6. **What else the request names is a setting of the step that owns it,** never another path: a frame rate or a speed belongs to the clips, a triangle ceiling to the model, a palette to the style.

## Paths

| Asked for | Steps, in order | What closes each |
|---|---|---|
| A creature, pet, mob or custom humanoid, from a picture, a description or a model handed over | [custom-creatures.md](rigs/custom-creatures.md), whose own table picks the stages by what was handed over | each stage's "Passes when" |
| A character on R15 or R6 with its look | [rigs.md](rigs/rigs.md) (how it moves, which build), then [catalog.md](rigs/catalog.md) when it keeps its Humanoid or [skins.md](rigs/skins.md) with [modeling.md](art/modeling.md) when its look is modelled; [characters.md](safety/characters.md) before any art | `RigAudit`; for a skin `RigSkin.audit` and `skin_kit.gaps` |
| Clips for an R15 or R6 character | [animation.md](animation/animation.md), then [blender.md](animation/blender.md) to key them and its Into Studio to build them on the rig | `ba.audit`, then `AnimationInspector`'s audit and sheet on the real rig |
| A weapon, shield or held item | [visual-style.md](art/visual-style.md), [modeling.md](art/modeling.md), [gear.md](rigs/gear.md), then its clips as above | `skin_kit.weapon_budget`; `ZFight.audit` at 0 |
| A prop, a building or a map | visual-style.md, modeling.md (with [maps.md](art/maps.md) for a map), then [environment.md](art/environment.md) when lighting or terrain change | `ZFight.audit` at 0 |
| An ability or attack, end to end | [coding.md](code/coding.md) (the server decides the hit), [vfx.md](art/vfx.md), the clip (animation.md), [audio.md](art/audio.md) | specs in Studio; `VFXInspector`; `AnimationInspector` |
| A screen, HUD or menu | visual-style.md, [ui.md](ui/ui.md) and the sub-file it names, [icons.md](ui/icons.md) for artwork that is missing | `UIBounds.audit` at 0 on phone and desktop |
| A new game system | [game-design.md](design/game-design.md), [game-economy.md](design/game-economy.md), coding.md (with [data.md](code/data.md) when it saves), [studio-testing.md](code/studio-testing.md), [analytics.md](design/analytics.md) | the design plan agreed; specs and a play test |
| Anything generated or uploaded along the way | [no-gore.md](safety/no-gore.md), then uploading.md | the owner's go-ahead; the upload gate |

## Stage contracts

The creature pipeline's stage files each open with three lines: **Needs** (what the stage starts from), **Gives** (what the next one takes) and **Passes when** (its gate). To enter a path midway, check the stage's Needs against what was handed over, run it, and hand on its Gives. Measured on that pipeline: a creature from one picture loads the hub and four stage files, about 29,400 tokens, while "here is a model, animate it and import it" enters at the clips and loads the hub and two, about 14,800.
