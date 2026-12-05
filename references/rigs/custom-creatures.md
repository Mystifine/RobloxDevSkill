# Custom creatures, pets and custom humanoids

Anything that moves on its own skeleton: pets, mobs, bosses, mounts, NPCs with their own anatomy, articulated assets. A character on Roblox's R15 or R6 skeleton is [rigs.md](rigs.md)'s, dressed or skinned.

## Where to start

A creature is built from code in Blender and checked in numbers at every stage, so "does it look like the reference" and "do its feet stay on the floor" are measured, not judged from one render. What is handed over and the end state asked for pick the stages. Say the stage list in one line before starting, and load each stage's file when you reach it, not before:

| Handed over | Run | Load |
|---|---|---|
| A picture of the creature, or a description | 1 to 7 | each stage's file as it comes |
| A picture of the style only (other creatures of the game), with a description | 1 to 7, the two reference gates judged by eye | the same |
| A mesh with no skeleton (generated, sculpted, bought) | A rig from elsewhere, below; then 4 to 7 | build (skeleton, weights, gate), clips, Studio |
| A mesh on its skeleton (an FBX, a .blend) | 4, the gate of 5, 6, 7 | clips, Studio; build for the gate |
| A rigged creature with its clips, or one already in Studio | 7 | Studio |

- **The end state stops the run:** "build it" after stage 6; "import it", "preview it", "in Studio" after 7, which uploads nothing; "publish", "upload" or "ship" adds 8, which needs the owner's go-ahead.
- **What else a request names is a setting of the stage that owns it,** never another path: a frame rate (clips are sampled at 60 a second) and a speed belong to the clips; a triangle ceiling and the closest view to the build; a style and a palette to the spec.

## The pipeline

| Stage | Do | Passes when | Load |
|---|---|---|---|
| 1. Read | Cut the reference out and measure it; find its camera; write the design spec: proportions, the list of forms, style, palette, speeds, skeleton, clips | every entry is measured, judged or assumed, and has a check | [creature-spec.md](creature-spec.md) |
| 2. Build | The skeleton, then masses, secondary forms, junctions, pieces and face, a draft after each pass | no build note is left unexplained | [creature-build.md](creature-build.md) |
| 3. Compare | The draft's outline against the reference from that camera; fix what failed, keep the best, at most 5 rounds; then one draft on the final grid | the shape gate; that draft has no note and passes the unpainted gate | [creature-spec.md](creature-spec.md) |
| 4. Clip poses | The clip set generated on the skeleton with the draft bound, looked at as stick figures | each `clip.audit()` is ok | [creature-clips.md](creature-clips.md) |
| 5. Final mesh | Reduced to its detail floor at rest and in those poses, painted, colours compared, `ck.check` | `ok`, and the colour gate | [creature-build.md](creature-build.md) |
| 6. Clips | Made again on the final mesh, audited, looked at as strips, saved | 0 errors a clip | [creature-clips.md](creature-clips.md) |
| 7. Studio | A preview with no upload: set up, audited, the clips built and audited on it, looked at | 0 findings, each clip's fit 0.00 | [creature-studio.md](creature-studio.md) |
| 8. Publish | With the owner's go-ahead: the mesh, maps and clips published from Studio itself (or the FBX with a key), the rig audited on its assets, seen in Play | as 7, on the asset | [creature-studio.md](creature-studio.md) |

Each stage file opens with what it needs, what it gives and when it passes, so a stage can be entered on its own. The scripts' docstrings hold the calls' detail: `python scripts/api.py creature_kit match Creature.build` prints them without Blender, `--find WORD` searches, and the same works for `creature_clips`, `creature_paint` and `ref_match`. Read every note a script prints: they name the part, the place and what to pass.

**Settle first,** from the request, the project's docs or one question to the user:
- **Its job in the game** (pet, mob, boss, NPC, mount), which decides the clips, and **how fast it really moves**, which decides the gait and how long its legs must be.
- **Its height in studs and the closest view the game gives it,** which decide how much detail a player can see. Where the game's own creatures or the style's models stand in the place, the size is measured on them, never guessed ([creature-spec.md](creature-spec.md)).
- **The style.** The reference and the project's art direction lead ([visual-style.md](../art/visual-style.md)); characters stay all-ages ([characters.md](../safety/characters.md)), monsters within [stylized-violence.md](../safety/stylized-violence.md).
- **What the image does not show** (the far side, the back, under the belly; from a front view, every depth): assume symmetry and say so; ask only when a hidden part is large.

**Why this order:**
- **The skeleton is frozen first.** Clips are matched to bones by name, so the mesh can change, be reduced and be repainted without touching a clip, and clips can be made before the mesh is final. What the clips need of a skeleton is therefore decided in stage 1: three builds froze theirs at stage 2 and learned at stage 4 that a leg resting straight has no stride.
- **Shape is compared before anything costly.** A proportion fixed in the draft is one number; fixed after painting and clips it is every later stage again. The draft on the final grid closes this stage because some faults (a fold, two surfaces within a voxel) exist only at that grid: found at stage 5, they sent three builds back past their clips.
- **The mesh is reduced after its weights exist and with the clips' poses,** because a reduction judged at rest strays when it bends. So "animate first or optimise first" is both: poses first, then the reduction, then the clips that ship.
- **Paint follows the final mesh,** and the final clips follow it too, since they measure its skin against the floor.

**The budget is a ceiling of 19,000 triangles** for the whole creature, in one mesh with one material on one armature *(default)*; Roblox's limit is 20,000 a mesh. A part that cannot share them (glass, a glowing orb) is a shell: a rigid mesh of its own on one bone ([creature-build.md](creature-build.md)). The count comes from the detail floor: the fewest triangles a player can tell from the true shape at the size they see it. A pet beside its owner lands near 4,000; only a creature that fills the screen needs the ceiling. Triangles past the floor show nothing, so when a model looks plain beside its reference, add forms, pieces and paint, never a higher count. Published budgets for comparable game creatures run from 3,000 triangles for a pet-sized follower to 10,000 for a hero-sized one, and Roblox budgets a whole avatar body at 10,742.

**Report** the spec's checks with their values, the triangle count and its floor, each clip's audit, the Studio audit, every assumption about what the reference did not show, and what was not verified. Do not call the creature animation-ready until the rig in Studio has passed its audit and its clips have been seen on it; if Studio is unavailable, keep the rigged source and export, and say that the imported result is unverified. Never deliver a static model as complete.

## A rig from elsewhere, and articulated assets

An existing model, a generated mesh or a mechanical asset enters the same pipeline where it stands: `cc.Rig.read(armature)` and `cc.skin_of(mesh)` take any armature and skinned mesh for the clips, and `ck.check`, `ck.export` and `ck.bundle` any skinned mesh for the gate and Studio.

**A mesh that arrives on its skeleton** needs no build. A creature's FBX (8,884 triangles, 21 bones) read into an empty Blender with `bpy.ops.import_scene.fbx` came in at scale 1 with its built bounds; `cc.Rig.read` read its bones, its legs, arm chains and head were described to the rig, `rig.bind(*cc.skin_of(mesh))` bound its skin, and an Idle and a Walk made for 5 studs a second audited ok; `ck.check` passed (its one material and its UVs came with the file) and `ck.bundle(mesh, armature, path, {'Color': its colour map})` wrote the preview, which set up in Studio with 0 findings, both clips at 0 errors with the feet planted. Check its scale and facing first (1 unit a stud, facing -Y, the floor at z = 0), and that every planted leg rests bent.

**A mesh with no skeleton, or one whose rig will not do:**

1. **Model it to its references first,** through [modeling.md](../art/modeling.md)'s Workflow: list each reference's silhouette, mass and armour, then judge clay renders beside them, all before rigging ([creature-spec.md](creature-spec.md) measures the comparison).
2. **Plan for the intended action.** Fit joints to anatomy and motion: spine/neck/jaw, limb chains, tail, wings or mechanical axes as applicable. Do not add unused controls or force R6/R15 naming onto a custom skeleton. Decide root placement, scale, ground contact and any animation compatibility requirements before modeling joints.
3. **Build a functional rig.** For organic bending, bind the mesh to a deform skeleton with normalized weights, at most four influences per vertex, no unweighted vertices or stray distant influences. Place enough topology at bending joints. For rigid plates, horns, eyes, claws and mechanical pieces, use appropriate rigid weights or joints/attachments so they follow their intended parent without stretching or detaching ([creature-build.md](creature-build.md), pieces). Parts spanning moving joints need intentional splitting or deformation.
4. **Stress-test before final baking.** Pose the major moving chains through representative ranges, including shoulder/hip bends, torso turns, jaw opening and appendage motion where present. Inspect pinching, collapsing volume, detached details, gaps exposed by motion and armor intersections. Restore the intended rest pose before export.
5. **Export and re-import the actual rig.** When available, use `blender-character-rigging` -> `blender-animation` for diagnostic motion -> `blender-export-pipelines`. Bake authoring controls to the export skeleton where necessary; verify bones/joints, names, hierarchy, weights and rigid attachments survived. Name bones apart from mesh objects: a bone named like one (Body, Door) came back from the Open Cloud importer as that MeshPart on a Motor6D, which clips must pose as a joint ([blender.md](../animation/blender.md#into-studio)). In Studio, use the Animation Editor or a short diagnostic clip to verify that the major chains actually drive the imported geometry. Looking correct in Blender, counting bones, or inspecting a rest pose is insufficient. Diagnostic verification does not require publishing a production animation asset.
6. **Verify collision and delivery** ([creature-studio.md](creature-studio.md)). Bone deformation changes appearance, not collision geometry; configure suitable root/collision proxies separately and verify contact where needed. Set root anchoring and collision for the intended controller; do not anchor every independently moving part. Check the actor's orientation, pivot and ground contact, plus visible deformation at gameplay distance. Standard R6/R15 RigAudit/RigSkin rules do not validate arbitrary creature skeletons, and the standard-rig `RigAudit.controller` helper is not for custom anatomy: use `CreatureRig.audit`, the mesh and weight checks and explicit pose inspection instead. AnimationInspector can help with supported clips, with custom feet/hinges configured and its coverage checked; a skipped or unmatched channel is not a pass.

Report which chains and poses were checked and any remaining limitations. Rig-only tasks do not need the publishing/full-clip workflow in [animation.md](../animation/animation.md).

Roblox references: [rigging and skinning](https://create.roblox.com/docs/art/modeling/rigging), [Animator](https://create.roblox.com/docs/reference/engine/classes/Animator).
