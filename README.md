# RobloxDevSkill

A generic agent skill meant to become the ultimate Roblox dev skill (Claude Code, Codex and any agent that reads `SKILL.md` skills). It carries professional developers' experience of shipping Roblox games on the topics most games share, such as animation, UI, effects, data and economy: what works in production, and the mistakes that cost real time, each with the sign that shows it, what to do instead and the numbers behind it. It saves tokens by routing each task to what it needs, never by dropping detail.

`SKILL.md` is a short dispatcher: eleven always-on rules, shared visual-style routing, asset-readiness decisions and a routing table. Agents load only the references for the task at hand, so a UI tweak never pays for the modeling guide. [docs/developing.md](docs/developing.md) holds the limits that keep it that way. Visual direction follows instructions/references, then comparable project assets, then a suitable inferred treatment; there is no fixed house style. Gameplay actors include a tested rig by default unless explicitly static or a modeling-only stage; rigging alone does not add a full animation set or AI. Materials, maps and resolution adapt to the intended result rather than requiring full PBR. Everything in it is a default: a project's own `AGENTS.md`, `CLAUDE.md` and docs, and the user's instructions, take precedence over every rule, the safety and content rules included. Rules marked *(default)* are house conventions; the unmarked ones guard against Roblox limits, moderation or bugs, so the agent names the risk once and then follows the instruction. The project blueprint (`assets/templates/PROJECT_STRUCTURE.md`: packages, Graphify) is the author's own setup.

```
SKILL.md                 dispatcher: always-on rules and the route table, read on every task
references/              read only when the route names them; each file serves one kind of task
  workflows.md           the order of the routes for a request that crosses them: where to enter, what closes each step
  code/                  coding, gameplay (physics, NPCs, playing animations), ambient (auto-collect fields, client-drawn creatures that flee and return), rojo-project, cleanup (retired systems, old-save code, status docs), studio-testing, play-input (clicks, prompts, camera, touch in Play), input (keys and bindings, freezing input), input-actions (the newer Input Action System), captures (what Studio captures show and miss), performance, data (saving and loading, resets, failed or lost saves, versions, quotas, erasure), servers (teleports, memory stores, restarts)
  ui/                    ui (the workflow), topbar, icons, lists, windows (modals and sheets), surface (fades and shine), runtime (state, world-space GUIs), hud (gains, stats, notifications), controls (fight controls per device)
  art/                   visual-style, modeling, editable-mesh (meshes built and published in Studio), maps (maps, bases and buildings), environment, vfx, character-fx (auras, transformations, camera kicks), vfx-packs (effects from a supplied pack), hit-vfx, cutscenes (cinematic cameras, timelines), audio (sound, music, mixing), video (watching references and recordings),
                         styles/ (stud, anime-ink, hand-painted, realistic, low-poly, simulator-cartoon)
  rigs/                  rigs (R15, R6, with a Humanoid or without, audits), catalog (a look from Marketplace items), skins (a modeled look), custom-creatures (the pipeline for anything on its own skeleton) with creature-spec, creature-build, creature-clips and creature-studio, hair, gear
  animation/             animation (clips, export, inspection), r6-on-r15, r6-ik, r6-default-set
  safety/                characters (all-ages), no-gore (uploads), stylized-violence (what players see), assets (Toolbox intake), uploading
  design/                game-design, game-economy, incremental (rebirth and "+1" pacing), monetization (products, shop, offers, gifts), product-setup (passes and products created through Open Cloud), rewarded-ads (AdService rewards, ad buttons, Creator Hub ad settings), onboarding (tutorials), analytics (funnels, custom events, the 10 funnel slots, releases and reviews), journeys
  codex/                 handoff (Claude only)
  learning/              learning (notes kept on the maintainer's machine), quality-update (the learning cycle: analyse, learn, re-shape, optimise, budgets)
scripts/                 run, not read: Studio audits and helpers, Blender kits, upload tools, the Codex wrapper, learning notes
assets/
  templates/             PROJECT_STRUCTURE (project blueprint), GAME_DESIGN_PLAN (written to a project's docs/game-design.md)
  r6-on-r15/clips/       Roblox's 23 default R6 animations as R15 KeyframeSequences, ready to upload
docs/
  scripts.md             what each script does, where it runs, how to load it, what it was tested on
  checks.md              the record of what was tested and found
  developing.md          how to change the skill without growing it: budgets, rules, measuring
tests/                   Lune, Python, Node, Blender and Studio regressions (docs/checks.md has the commands)
install/, INSTALL.md     install, update, status and removal: the installers, and steps an agent follows
rokit.toml, selene.toml  pinned Lune and Selene, lint settings
.github/workflows/       CI: the specs and Selene on every push and pull request
.mcp.json                repository-only Studio and Blender MCP access (excluded by installers)
```

## Install, update or remove

Give your agent this repository's link and ask it to install, update or remove the skill: [INSTALL.md](INSTALL.md) has its steps. Or run the installer yourself:

```powershell
$i = Join-Path $env:TEMP 'roblox-dev-install.ps1'; irm https://raw.githubusercontent.com/Mystifine/RobloxDevSkill/main/install/install.ps1 -OutFile $i
powershell -NoProfile -ExecutionPolicy Bypass -File $i        # install or update; or add -Update, -Status or -Uninstall
```

```sh
i="${TMPDIR:-/tmp}/roblox-dev-install.sh"; curl -fsSL https://raw.githubusercontent.com/Mystifine/RobloxDevSkill/main/install/install.sh -o "$i"
sh "$i"                                                       # install or update; or add --update, --status or --uninstall
```

The skill installs to `~/.agents/skills/roblox-dev`, and Claude gets a link to that one copy; `-Local` / `--local` acts on the current project instead. Uninstalling removes only this skill (a link on its own, never the folder it points to) and keeps your learning notes unless asked to purge them.

## Codex handoff (Claude Code, optional)

When it is cheaper than doing the task in Claude (the brief, review and fix rounds counted) and the account has room, Claude decides and reviews while the local [Codex CLI](https://github.com/openai/codex) does the execution on its own quota: decided code, bulk edits, Studio and Blender work, and image generation. The wrapper reads the account's live usage before every launch (no model turn), refuses or queues runs that would not fit, takes failed code back to Claude (images stay with Codex), lists open handoffs for the user to settle, and cleans up after each task. Rules: `references/codex/handoff.md`. It merges the earlier CodexHandoffSkill.

One-time setup (Git Bash on Windows):

```sh
npm install -g @openai/codex && codex login
node ~/.claude/skills/roblox-dev/scripts/codex/install.mjs      # Claude permission rules for the wrapper (merged, idempotent)
bash ~/.claude/skills/roblox-dev/scripts/codex/handoff.sh --check
```

Configure the MCP servers Codex needs (Roblox Studio, Blender) once in Codex (`codex mcp list`); Claude's are not shared. Runs default to `--sandbox danger-full-access` (`CODEX_HANDOFF_SANDBOX` to change it). State lives in `~/.claude/codex-handoffs` (`CODEX_HANDOFF_HOME`).

## Learning notes

The skill can keep notes for its maintainer on what using it teaches: what was asked and attached, what came out, the reaction, and what the skill should change. Nothing is sent anywhere. Notes are off until you turn them on, so anyone else who installs the skill writes nothing:

```sh
python scripts/learn.py on     # off stops new notes and keeps the ones there
```

- **Taking notes:** when a task teaches the skill something, the agent writes a note in the [format](references/learning/learning.md) and [scripts/learn.py](scripts/learn.py) files it under `~/.roblox-dev/learning/notes` (`ROBLOX_DEV_LEARNING_HOME`). That is outside the skill's folder, which installs replace, and outside the system's temp folder, which gets cleaned.
- **Using them:** now and then, ask the agent for a quality update. It analyses the skill, learns the notes' lessons and researches the thin topics they reveal, proposes changes, applies what you approve (new references and sub-routes where tasks need them), compresses wording without losing a fact, raises the budgets the new knowledge needs, verifies, records and archives, all under the [developing rules](docs/developing.md). The process is in [quality-update.md](references/learning/quality-update.md).

## Related skills

The [R6-like references](references/animation/r6-on-r15.md) cover R6-like animation on real R15 rigs, also called "R6 like", "fake R6", "fake R15" or "R15 R6 animation": six moving joints, nine locked joints, FK and IK that behave like R6's in Studio and Blender, Roblox's default R6 clips rebuilt for R15, smooth locomotion, compact jump/fall arcs, and validation. The dispatcher routes matching requests to them.

The skill hands off to Blender skills when they are installed, loading only those a task needs (`blender-director`, `blender-asset-qa`, `blender-game-optimization`, `blender-export-pipelines`, `blender-character-rigging`, `find-skills`, and others named in the references). Without them it falls back to the rules in each reference.

Keying Roblox clips in Blender needs no other skill: [blender.md](references/animation/blender.md) carries the workflow that `animate-roblox-characters` provided (the pinned R6 IK + FK rig, Cautioned's `.rbxanim` exporter, staged posing with front and side review, the Blender-side audit, GIF previews), adapted to this skill's 60 fps clips and Studio checks, and adds the way into Studio (`clip_import.py`).

## Repository MCP access

The tracked `.mcp.json` enables Roblox Studio and Blender MCP while developing this repository in a client that reads project MCP files. It copies the existing Windows setup: Studio's `%LOCALAPPDATA%\Roblox\mcp.bat` through `cmd`, and Blender through `uvx --python 3.11 mcp-for-blender`. Studio needs its MCP server enabled; Blender needs its MCP add-on running. Adapt the Studio command for other operating systems. The config contains no credentials.

The installers exclude `.mcp.json` from skill copies and global updates. Developer junctions/symlinks to the full repository still expose it; see [INSTALL.md](INSTALL.md).

## License

MIT. Code adapted from `animate-roblox-characters` keeps its MIT notice, and the R6 rig and Cautioned's add-on are downloaded, never bundled: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
