# Parity audit: GregTech 5 Unofficial for Sunrise

Audited 2026-12-05 (rows 83, 84 and 86 updated the same day) against GT5-Unofficial (GTNewHorizons/GT5-Unofficial at b1aee6fa1af8a483d02e84e1598cc5fe74faa0ba).

GT5u has thousands of items and hundreds of machines, so rows are grouped: one row per system, per machine kind or
tier, and one row per sub-mod merged into GT5u (GT++, BartWorks and the rest). The status is based on the code and on
the in-game tests (offscreen test worlds, 2026-11-28 to 2026-11-29). **Untested** means the code exists but no in-game
evidence does. Two rows cover the pack's IC2 and Railcraft pieces, which this port rebuilt as clean-room code from a
written spec.

**Parity: 15% (13 of 89 rows Same).** The port covers the start of the steam age. Everything from LV on is missing.

| # | Feature | Status | Notes |
|---|---|---|---|
| **Materials and items** ||||
| 1 | Material table (934 materials: colour, tier, components, tool stats) | Same | Extracted from `MaterialsInit`; every steam-age material checked |
| 2 | Material items, meta items 01/02/03 (10,098: dusts, ingots, plates, rods, gears, crushed ores...) | Differs | Ids follow Sunrise's names (`bronze_ingot`, not `gt.metaitem.01:11300`); 51 icons use a stand-in from another GT icon set and 110 are new art (licence: UU-Tex) |
| 3 | Fluid containers and cells (meta items 98/99, molten and gas cells) | Missing | |
| 4 | Material blocks (storage blocks, frame boxes) | Missing | |
| 5 | Ore dictionary unification (`GTOreDictUnificator`) | Differs | Done as `c:` and `gregtech:` item tags; other mods' outputs are not rewritten to GT's item |
| 6 | Material fluids (molten metals, gases, plasma) | Missing | Only steam and creosote exist |
| 7 | Item names and tooltips (prefix + material) | Same | `Tiny Pile of Bronze Dust`, `Raw Chalcopyrite Ore`... seen in game |
| **Tools** ||||
| 8 | GT tools from tool heads (16 kinds × materials, 2,088 tools) | Differs | GT5u at this commit has no GT sword, pickaxe, axe or hoe; durability is kept in GT's own long units |
| 9 | Crafting damage (a tool stays in the grid, worn by its crafting cost) | Same | Bronze hammer: plate crafted, hammer kept at 400 / 19,200 |
| 10 | Screwdriver on machines and hatches | Same | Cycles the coke oven hatch mode with GT's chat line |
| 11 | Mining with GT tools (harvest level, speed, wear per block) | Untested | |
| 12 | Wrench, crowbar, wire cutter, soft mallet and the other tool uses on machines, pipes and covers | Missing | Rotating machines, covers and machine control need systems that aren't ported |
| 13 | Tool head and tool crafting recipes | Untested | 3,351 recipes generated |
| 14 | Hand-tool crafting recipes (plates, rods, bolts, screws, dusts with hammer, file, saw, mortar) | Same | Plate with hammer tested; 4,241 recipes |
| **Machine framework** ||||
| 15 | MetaTileEntity framework (facing, active, inventory, tanks, save data) | Differs | One block entity type per machine kind; idle and working machines don't tick (scheduled ticks), with GT5u's timing kept |
| 16 | Machine looks (casing + front overlay + active overlay + glow) | Differs | 5 pipe-end textures are stand-ins awaiting redraw |
| 17 | Multiblock structure checks | Same | Our own checker; GT5u's re-check timing (coke oven every 20 ticks, BBF event delay) matched in tests |
| 18 | Progress, pause and resume (structure broken, chunk unloaded, save and reload) | Same | Parity test: progress equals ticks formed and loaded |
| **Steam age machines** ||||
| 19 | Coke oven, its GUI and recipes | Differs | Works as GT5u in game; coal coke and the coke block are clean-room items (pack piece) |
| 20 | Coke oven hatch (input, item output, fluid output) | Same | Hopper → hatch → oven tested; a double-drain bug found and fixed |
| 21 | Bricked blast furnace, its GUI and recipes | Same | Steel and dark ash, recipe chaining, lava core, save and reload tested |
| 22 | Small coal boiler (bronze) | Same | Heats, makes steam, feeds an adjacent machine |
| 23 | High-pressure coal boiler (steel) | Untested | |
| 24 | Simple and advanced solar boilers | Untested | Advanced solar has no crafting recipe (needs reinforced glass) |
| 25 | Lava boiler | Differs | No crafting recipe (its parts come from mods not ported); otherwise untested |
| 26 | Steam macerator (bronze) | Same | Iron ore → 2 crushed iron |
| 27 | Other bronze steam machines (extractor, compressor, forge hammer, alloy smelter, furnace) | Untested | |
| 28 | High-pressure steam machines (6) | Untested | |
| 29 | Steam venting and stall rules | Same | Blocked vent stalls with "needs venting"; clearing resumes |
| 30 | Steam machine and boiler GUIs | Untested | Screens open; layout not compared to GT5u |
| 31 | Bronze, steel and cast iron fluid pipes (5 sizes each) | Untested | |
| 32 | Machine hulls (ULV-LV) | Untested | |
| 33 | Steam-age recipe maps (macerator 7,681, forge hammer 1,551, compressor 318, alloy smelter 107, extractor 10) | Differs | GT5u's own recipes; GTNH's overrides from NewHorizonsCoreMod are not applied yet |
| 34 | Primitive water pump, steam multiblocks (GT++) | Missing | |
| 35 | Pollution (per-chunk amounts, effects) | Differs | Amounts are counted per chunk; no effects yet |
| **Energy and electric tiers** ||||
| 36 | EU energy net: voltage tiers, amperage, cable loss, explosions | Missing | |
| 37 | Cables and wires | Missing | |
| 38 | Batteries, battery buffers, transformers | Missing | |
| 39 | LV basic machines (about 30 kinds: lathe, assembler, wiremill, bender, chemical bath...) | Missing | |
| 40 | MV-UV tiers of the basic machines | Missing | |
| 41 | Electric generators (steam turbine, combustion, gas turbine) | Missing | |
| 42 | Item pipes | Missing | |
| 43 | Covers (conveyor, pump, filters, redstone, machine controller...) | Missing | |
| 44 | Input/output hatches and buses, maintenance hatch | Missing | |
| 45 | Electric blast furnace and heating coils | Missing | |
| 46 | Oil processing (distillation tower, cracking, oil fields) | Missing | |
| 47 | Chemistry multiblocks (large chemical reactor, cleanroom, vacuum freezer, implosion compressor) | Missing | |
| 48 | Other GT5u multiblocks (large boilers, turbines, processing arrays, fusion...) | Missing | |
| 49 | Circuits and circuit assembly | Missing | |
| 50 | Assembly line and research data | Missing | |
| 51 | Wireless EU and the endgame machines | Missing | |
| 52 | Armour (hazmat suit, nano and quantum suits) | Missing | |
| 53 | Electric tools (drills, chainsaws, wrenches with batteries) | Missing | |
| **World generation** ||||
| 54 | Ore veins (122 OreMixes, 3×3-chunk grid, layered veins, weights, density, size) | Differs | Same vein table and GT's RNG ported, but terrain differs from 1.7.10 so positions differ; nothing below y 0 except deepslate at y 0-7 |
| 55 | Small ores (55 kinds) | Differs | Positions use 26.3's decoration random |
| 56 | Ore blocks and drops (85 materials × stone types, fortune, silk touch) | Differs | Stone, netherrack, end stone, deepslate and tuff only |
| 57 | GT stones (black/red granite, marble, basalt) | Missing | |
| 58 | Vanilla ore removal | Untested | No vanilla ores in the sampled area, but the sample held no GT ores either |
| 59 | Ore veins in other dimensions (Galactic Greg, space) | Missing | |
| 60 | Underground fluids (oil, gas fields) | Missing | |
| **Integration, commands, config** ||||
| 61 | NEI/JEI recipe categories for GT recipe maps | Missing | |
| 62 | Waila/Jade machine info (progress, steam, errors) | Missing | Progress is stored where Jade could read it; no provider yet |
| 63 | GT5u commands (`/gt ...`) | Missing | Only our test command `/gregtech veins` exists |
| 64 | Configuration files (GregTech.cfg and the rest) | Differs | GT5u defaults are built in (GTNH changes 5 of ~640 keys, none for the steam age); only the rubber config is a file |
| 65 | Sounds (machine loops, GT sounds) | Missing | |
| 66 | Multiplayer: server-decided machines and tools | Untested | Code is server-side only; tested in single player only |
| 67 | Unit tests and test harness | Untested | Unit tests are written; the mod tool has no `test` command yet ([sunrise#7284](https://github.com/sunrise-org/sunrise/issues/7284)) |
| **Sub-mods merged into GT5u** ||||
| 68 | GT++ (gtPlusPlus) | Missing | |
| 69 | BartWorks (+ bwcrossmod) | Missing | |
| 70 | TecTech | Missing | |
| 71 | GoodGenerator | Missing | |
| 72 | KubaTech | Missing | |
| 73 | KekzTech | Missing | |
| 74 | GGFab | Missing | |
| 75 | gtnhlanth (lanthanides) | Missing | |
| 76 | GTNH Intergalactic (space elevator, mining drones) | Missing | |
| 77 | Galactic Greg | Missing | |
| 78 | NEI ore plugin | Missing | |
| 79 | Detrav's ore scanner | Missing | |
| 80 | Toxic Everglades | Missing | |
| **Pack pieces (clean room, not GT5u code)** ||||
| 81 | Rubber tree, leaves and sapling, and their world generation | Untested | Placement fix (26.3 `substrate_overworld` tag) built but not retested |
| 82 | Treetap and sticky resin | Same | Wet spot → 3 resin, spot dries, treetap worn |
| **Engine limits met** ||||
| 83 | Mod fluids in world-generation fluid tags | Differs | [sunrise#7373](https://github.com/sunrise-org/sunrise/issues/7373) is fixed in Sunrise Dev 814d486; the rebase onto it (not yet published) makes the `c:creosote` entries required again. The published source still pins 54595dff31 |
| 84 | World seed and dimension inside a feature | Differs | [sunrise#7442](https://github.com/sunrise-org/sunrise/issues/7442) is fixed in Sunrise Dev 814d486; the rebase reads the live seed and dimension instead of the level-load cache. The published source still pins 54595dff31 |
| 85 | Content file count per package (GT-sized content) | Differs | 65,536 files per package; this mod is at about 49,600 and will split into several packages |
| 86 | First start after installing (content cache) | Differs | [sunrise#7144](https://github.com/sunrise-org/sunrise/issues/7144) is fixed in Sunrise Dev 814d486 (under 1 s instead of 20-78 s on Windows); the published source still pins 54595dff31 |
| 87 | Memory with many data-pack recipes | Engine-blocked | [sunrise#7204](https://github.com/sunrise-org/sunrise/issues/7204): GT machine recipes avoid it by using their own recipe maps |
| 88 | Registration errors caught before the game starts | Engine-blocked | [sunrise#7284](https://github.com/sunrise-org/sunrise/issues/7284) |
| 89 | Item IDs and save compatibility with 1.7.10 worlds | Differs | New Sunrise ids; 1.7.10 worlds can't be loaded |

## Summary

| Status | Rows |
|---|---|
| Same | 13 |
| Differs | 18 |
| Missing | 43 |
| Untested | 13 |
| Engine-blocked | 2 |
