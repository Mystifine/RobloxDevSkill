# Stud relief and toy forms

Use only when the [visual-style dispatcher](../visual-style.md) selects these characteristics. Studs, example palettes and outlines are not universal requirements.

- Chunky silhouettes, faceted or beveled volumes, layered plates and exaggerated features where the reference shows them. Shape the anatomy instead of leaving a stack of blockout primitives.
- Small square/beveled studs follow the local surface orientation in regular rows. Use geometry where it changes the silhouette and mapped relief where visually equivalent; compare scale and spacing at game distance. A root Part's `TopSurface = Studs` does not create studs on a visible MeshPart.
- **Studs go on tops, plates, roofs and tiles; plaster, timber and trims stay smooth** *(default)*, as in brick-built references, whose sides are smooth with seams: a stud variant on every opaque part made walls, trunks and houses noisy and toy-like and fell short of brick-built references; smooth plaster and timber, tile roofs, timber frames, lit windows and tiled paths answered them. Mark the smooth ones with an attribute the stud pass skips.
- **A skinned creature's studs are painted,** since its one mesh has no surface types: a look's `studs` and `bricks` draw them into the colour and normal maps ([creature-build.md](../../rigs/creature-build.md#colour)). A pack of stud-built animals carried them on every face, sides included: raised squares 0.37 studs wide at a spacing of 0.77, with thin seams between bricks and edges cut about a fifth of a head's width.
- Broad, readable color blocks and restrained material variation. Match the supplied palette; simple plastic/stone shading is useful where appropriate. Add Neon or emissive accents and outlines only when selected by the design.

If Monster Pack is the actual reference, inspect `Workspace["Monstrer Pack"]` (also check the correctly spelled name) when available: Ossarok_Violet's broad plates, Gargouille's angular anatomy and Cerbere_Lave's accent channels illustrate this treatment. That pack uses black-outline Highlights with transparent fill; cyan selection borders are editor feedback. Other references need not share its navy/charcoal, gray/ivory and saturated-accent palette.

Materials and map selection: [modeling.md](../modeling.md#materials-and-textures).
