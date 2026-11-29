# What players see: within the label, stylized by default

The experience's label is the ceiling. Minimal allows occasional mild violence and light unrealistic blood; Mild, repeated mild violence and heavy unrealistic blood; Moderate, non-graphic realistic violence and light realistic blood; Restricted, heavy realistic blood, dismemberment, severed parts and organs. Extreme gore is never allowed. Only Minimal and Mild are open to Roblox Kids (ages 5-8), and Restricted only to age-verified adults, so design to the label the project declares (Minimal when unknown) and answer the maturity questionnaire for what players actually see, existing assets included.

Stylized effects are the default: they keep the label low, read on phones, and come from neutral textures that are safe to upload.

| Moment | Show |
|---|---|
| A hit lands | a white or gold flash on the impact frame, sharp sparks or stars, a shockwave ring, a dust puff for heavy hits; the target flashes white for about 0.1 s, squashes or is knocked back; damage numbers; a thud or whoosh |
| Elemental hits | the element on the target: embers and flame, ice shards and frost, lightning sparks, green poison bubbles and smoke, purple wisps, light motes |
| Slashes | a crescent of light or wind along the weapon's arc, sparks where it connects |
| Projectiles | impact sparks, dust or a puff, a ricochet glint |
| Low health, damage over time | a soft pulsing screen-edge glow, a heartbeat, a flashing health bar; each effect as an icon and a tinted aura (orange embers for burn, green bubbles for poison, purple wisps for drain) |
| Defeat, knockout, death | dizzy stars or a "KO" pop; the body falls, ragdolls or breaks into blocky pieces, then fades, dissolves into light or sparkles, or vanishes in a smoke puff; loot bursts out; respawn with a glow |
| Enemies and creatures | whole and stylized: zombies with green or grey skin and torn clothes; slime and jelly burst into blobs of their own color, robots into sparks, smoke and bolts |
| Vampires, life drain | fangs and capes; feeding or draining is a stream of glowing energy motes |
| Horror | darkness, sound, silhouettes, chases and timing; claw marks, scratches and glowing runes |
| Hurt characters in art | dust, soot, torn clothes, a plaster or a clean bandage, a sweat drop, swirl eyes |
| Sounds | thuds, whooshes, pops, cracks of stone or armor, cartoon boings |

The white flash: a `Highlight` (white fill fading out) or a quick tint of the target's parts. Only 255 draw at once, and parked or disabled ones count ([character-fx.md](../art/character-fx.md)), so in crowded fights reuse one per target or tint instead.

Always fine, so never strip it to play safe:
- action and death as game states: weapons, knockouts, eliminations, respawn, and the words kill, die, dead and defeat;
- Roblox's blocky break-apart on death (`Humanoid.BreakJointsOnDeath`), and robots, toys, statues or golems coming apart;
- slapstick: bumps with circling stars, soot, X or swirl eyes, plasters, tears, sweat drops;
- liquids that plainly are something else: water, mud, slime, paint, ink, potions, lava, poison dripping from a blade (uploaded neutral, tinted in game);
- red as a color or as energy: red weapons, teams, glows, flames, crystals, night skies;
- spooky staples, whole and clean: skeletons, skulls and crossbones, ghosts, mummies, cartoon zombies, vampires with fangs, werewolves;
- "blood" as an established term (Blood Moon, bloodline, blood magic), and healed scars or cartoon stitches as closed lines.

Removing more than the rules need is not safer; it only makes the game blander.

## Existing content

What a project already ships, and assets already on Roblox, are likely safe: leave them. Raise only what breaks Roblox's rules for the experience's label, with a proposed fix, and change it once the user agrees.
