# GT5-Unofficial data extraction

Source: `deps/GT5-Unofficial` @ b1aee6fa1af8a483d02e84e1598cc5fe74faa0ba (LGPL-3.0), package `gregtech`.

Run (stdlib Python 3, ~2 s): `python tools/extract_gt5u.py [--src <.../java/gregtech>] [--out gen]`
Outputs: `materials.json`, `prefixes.json`, `generated_items.json`, `stats.json` (all numbers below).

## Counts

| What | Count |
|---|---|
| Materials (`MaterialBuilder` chains in `MaterialsInit.java`, one per `private static Materials loadX()`) | 934 (includes `_NULL`) |
| Materials with a meta item sub id (`MaterialsIDMap.java`) | 782 (781 generate items: `HSLA` is dropped, see gaps) |
| OrePrefixes (`new OrePrefixBuilder`) | 309 (177 material based; 50 used by the three meta items) |
| Generated items, MetaGeneratedItem01/02/03 | **10098** |
| metaitem.01 (dusts, crushed, gem, nugget, ingot, plates, rods, bolts, screws, rings, foil, cells) | 6372 |
| metaitem.02 (tool heads, turbine blade, casing, fine wire, gears, rotors, springs, gem grades, gearGt) | 3222 |
| metaitem.03 (nanite, rawOre, plateSuperdense) | 504 |
| Distinct `(icon set dir, prefix icon)` pairs for those items | 1745 base icons (+ an optional `_OVERLAY` of each, so up to 1745 more); 80 distinct set directories, 50 prefix icons |

Per prefix: dustTiny 512, dustSmall 512, dust 505, plate 306, bolt/screw/stickLong 297, stick 296,
itemCasing 292, cell 268, ring 252, round/foil 251, dustImpure 249, rawOre 247, plateDouble 246,
plateDense 245, plateSuperdense 243, ingot 241, dustPure/crushed/crushedPurified/crushedCentrifuged 240,
spring/springSmall 239, nugget 238, toolHeadHammer 213, wireFine 201, gearGt/gearGtSmall 175,
toolHead File/Saw/Drill/Chainsaw/Wrench/BuzzSaw 166 each, turbineBlade 161, rotor 154, ingotHot 109,
cellPlasma 91, plateTriple/Quadruple/Quintuple 58, gem 39, lens 33, gemChipped/Flawed/Flawless/Exquisite 20, nanite 14.

Items per steam-age material: Bronze 34, Copper 34, Tin 33, Iron 41, Steel 34, Lead 41, Zinc 27, Brass 31,
Coal 15, Charcoal 9, Lignite 16, Clay 3, Stone 7, Wood 16, Gold 40, Silver 42, Nickel 41, Redstone 10, Glass 15,
Flint 5, Obsidian 13, Diamond 23, Emerald 21, Lapis 15, Saltpeter 9, Sulfur 10, Salt 9, RockSalt 9, Gypsum 9,
Calcite 9, Magnetite 9, BrownLimonite 9, YellowLimonite 9, BandedIron 9, Pyrite 9, Cassiterite 9, Chalcopyrite 9,
Malachite 9, Tetrahedrite 9, Sphalerite 9, Galena 9, Bauxite 9, Graphite 11, Cobalt 41.
`WroughtIron` and `Coke` do not exist as materials. Ores give 9 items (5 dust grades, 3 crushed, rawOre).

## Output format notes

* `materials.json`: list in source order (the order the `Materials.X = loadX();` calls run, following `load()`
  group order). Fields: `java_field`, `java_aliases` (Water also sets Steam, MaterialsInit.java:5589), `name`,
  `meta_item_sub_id` (-1 = none), `icon_set` (directory name, `CUSTOM/<x>` for custom sets) + `icon_set_expr`,
  `argb`/`molten_argb` (8 hex digits `AARRGGBB`), `dye` + `dye_rgb`, `generation_bits` (names), `sub_tags` (as written)
  and `sub_tags_effective` (adds the constructor's HAS_COLOR / SMELTING_TO_FLUID, Materials.java:1406, and applies
  `Materials.Netherite.remove(...)`, MaterialsInit.java:14195), `melting_point` (raw, -1 default) and
  `melting_point_effective` (constructor averaging of components, Materials.java:1425), `density` = M*mult/div,
  `tool` {durability, quality, speed}, `mining_level` (same field as `tool.quality`: `setTool` and `setMiningLevel`
  both write `toolQuality`, last call wins), enchantments, turbine, fuel, components, aspects, ore byproducts,
  smelting/macerating/arc/direct targets, black/whitelisted prefixes, `other` (unknown builder calls; empty for all 934).
  Post-`constructMaterial()` calls (`setProcessingMaterialTierEU`, `setLiquidTemperature`, `setGasTemperature`) are kept.
  Non-literal chemical formulas (CustomGlyphs concatenations) are in `chemical_formula_expr`; auto formulas from components
  (Materials.java:1318) are NOT computed.
* `prefixes.json`: every prefix in `OrePrefixes.java` order: flags, `generation_bits`, `material_amount` (raw) and
  `material_amount_m` ("M", "M/9", "17M/4"), `max_stack_size` (config defaults, all 64), `texture_index` +
  `texture_icon_type` + `texture_icon` (file stem inside the set dir, from `MaterialIconRegistry.IconType`),
  `condition` (parsed `mCondition` tree) and `condition_text`, `secondary_material`, `heat_damage`,
  `ignored_materials`, `disabled_materials`, `notes` (static-block rules with OrePrefixes.java line numbers).
* `generated_items.json`: `items[]` = `{prefix, material, item_id, meta_item, damage, prefix_slot, material_sub_id, icon}`.
  `item_id = snake(prefix)_snake(material name)` (camelCase split, lowercase); no collisions. `damage` = slot*1000 + sub id
  (the real 1.7.10 meta). Icon path = `materialicons/<set dir>/<icon stem>` (+`_OVERLAY` variant); the game falls back to the
  `NONE` set (`Textures.TextureSetFallback`) when a file is missing, so real file counts are lower than the pair counts.

## Rules reproduced

`OrePrefixes.doGenerateItem` (OrePrefixes.java:3012): material has sub id and parent mod; passes if material is in the
prefix whitelist (`addOrePrefix`) or shares a generation bit; not in `removeOrePrefix` blacklist; not in `mDisabledItems`;
`mCondition` true. Slots come from the `super(...)` prefix lists of the three classes (MetaGeneratedItem01.java:563,
02.java:341, 03.java:350; slot = damage/1000, `null` and `___placeholder___` slots skipped), as in
MetaGeneratedItemX32.java:51-62. Disabled lists: `cell`/GravitonShard (OrePrefixes.java:2659), the hard-coded ingotHot
list and the 122 auto-disabled ingotHot materials (blast furnace temp < 1750 and auto BF recipes, Materials.java:1602).

## Gaps / assumptions

1. Only three of the meta item classes are covered. MetaGeneratedItem98 (OrePrefixes in `common/items/MetaGeneratedItem98.java`),
   MetaGeneratedItem99 (molten and cracked cells, MetaGeneratedItem99.java:54-112), ore blocks, metal blocks, frames,
   pipes, wires/cables and small-ore blocks are not in `generated_items.json`.
2. `HSLA.mHasParentMod = false` when RotaryCraft is absent (ProcessingModSupport.java:19; created because
   `enableAllMaterials` defaults to false, GTProxy.java:235). Assumed standalone, so HSLA yields no items.
3. Config-driven re-enabling of disabled items (`GTPreLoad.java:255-282`, from ore tag config) is not reproduced.
4. `doesShowInCreative` filters (MetaGeneratedItem01.java:3958) hide items in creative but do not change generation; ignored.
5. The static merge `dust.mGeneratedItems.addAll(dustPure...)` (OrePrefixes.java:2661) depends on class init order; both
   orders give 10098 items, so it does not matter for these classes.
6. Runtime mutations of materials elsewhere (e.g. other loaders calling `Materials.X.mFoo = ...`, `setHasCorrespondingFluid`)
   were not searched beyond `add/remove(SubTag)`; none found for sub tags besides Netherite.
7. Texture files are not in the repo (`src/main/resources` is absent), so icon counts are pair counts and existence of
   each PNG is unchecked. `withStoneOreTextures` only affects ore blocks and is ignored. Overlays are assumed to exist optionally.
8. Item ids for materials whose names contain digits or acronyms use a simple camelCase splitter (`MTBEMixture` -> `mtbe_mixture`).
9. `OrePrefixes` stack sizes use the config defaults (64). `sheetmetal`'s lambda condition is evaluated as `hasMetalItems()`;
   prefix conditions `ignoreMaterials` (block, ingot) only affect unification, not generation.
10. Elements (`Element` enum), TC aspects and enchantments are kept as names only.
