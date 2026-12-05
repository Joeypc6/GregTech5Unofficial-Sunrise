# GTNH vs GT5u config differences
The GTNH values below come from the GT New Horizons modpack's config (CC BY-NC-SA 4.0); they are listed only for the user's decision whether to adopt them under that licence or re-derive them.
The port runs on GT5u defaults until then. Nothing from the pack's files is copied here; each row is a fact (key, two values) plus our own description.

## How this was compared

- GT5u defaults: read from the Java source in `deps/GT5-Unofficial` (`common/config/{Client,Gregtech,MachineStats,OPStuff,Other,Worldgen}.java`, `common/pollution/PollutionConfig.java`, `api/util/scanner/ScannerConfig.java`, `api/objects/GTUODimensionList.java`, `api/enums/UndergroundFluidNames.java`, `common/powergoggles/handlers/PowerGogglesConfigHandler.java`, enchantment ID defaults in `api/enchants/*`).
- GTNH values: `config/GregTech/*.cfg` of the installed pack (13 files: Cleanroom, Client, DynamicConfig, Goggles, GregTech, IDs, MachineStats, Other, OverpoweredStuff, Pollution, Scanner, UndergroundFluids, WorldGeneration).
- Method: every key in every file was parsed and compared with the source default (scripts in `tools/scratch/`: `parse_cfg.py`, `parse_java.py`, `cmp.py`, `ugf.py`). The default each pack file states in its own comments also matched the source for every key, except where listed below.
- Total keys compared: about 640 (Client 86, GregTech 99, MachineStats 29, Other 4, OverpoweredStuff 7, Pollution 95, Scanner 13, WorldGeneration 11, UndergroundFluids 263 incl. the dimension black list, IDs 3, Goggles 30).

## Result: 5 keys differ

None of the five matters for the steam age.

| # | File and key path | GT5u default | GTNH value | What it changes in play | Category | Steam age? |
|---|---|---|---|---|---|---|
| 1 | `GregTech.cfg` `gregtech/features/speedupMachineUpdateThread` | false | true | The thread that propagates machine and cable updates skips cables to be faster; the source warns it can cause odd side effects. A server performance trade-off. | machine behaviour (performance) | No |
| 2 | `GregTech.cfg` `gregtech/machines/blacklistedTileEntiyClassNamesForWA` | list of 88 class names | the same 88 plus 4 more: the Railcraft boiler firebox (fluid and solid) and boiler tank (high and low pressure) tile entities | The World Accelerator will not speed up those four Railcraft block entities. Only matters when Railcraft is installed. | machine behaviour | No |
| 3 | `MachineStats.cfg` `machine_stats/massfabricator/durationMultiplier` | 3200 | 3215 | Mass Fabricator cycles take about 0.5% longer. Tiny tuning of the UU-Matter chain. | recipes/progression (very late) | No |
| 4 | `Client.cfg` `client/preference/maxNumSounds` | 512 | 128 | Caps how many sounds can play at once; lowers audio cost in a big base. | UI/audio only | No |
| 5 | `Client.cfg` `client/blockoverlay/lineWidth` | 2.5 | 5.0 | The selection outline drawn around a looked-at block is twice as thick. | UI only | No |

Caveat on rows 4 and 5: `Client.cfg` was last written later than the other files (12:06 against 11:30 on 2026-11-22), so these two may be a local player choice rather than a pack setting.

## Keys present only in the GTNH files (not in our source)

None. Every key in the pack's files exists in the source.

## Keys present only in our source (the pack's GT5u build is older)

| File | Key | Source default | Note |
|---|---|---|---|
| `Client.cfg` | `iface/autoOpenCovers` | true | Newer than the pack's GT5u; UI only. |
| `GregTech.cfg` | `general/ClimbableFrameBox` | true | Newer than the pack's GT5u; entities can climb frame boxes (machine behaviour, relevant to early scaffolding). |

The port should just keep the GT5u defaults for these.

## Categories that came out identical to the defaults

These are the areas the request asked about; in every one the pack's config equals the GT5u default.

- Recipes and progression: no recipe key differs except row 3. The pack's progression changes are in its scripts and mod code, not in these config files.
- Worldgen (`WorldGeneration.cfg`): vanilla ores disabled, stone-type ores on, underground dirt and gravel on, end asteroids 5 to 15 with weight 4. All defaults.
- Underground fluids (`UndergroundFluids.cfg`): all 48 dimension and fluid entries (chance, min, max, decrease per operation, registry name) and the dimension black list match the source.
- Pollution (`Pollution.cfg`): all 95 keys equal, including the smog, poison, vegetation and sour-rain thresholds, the per-machine rates, the tier factor lists and the recolour block lists.
- Machine behaviour: explosion and fire related keys (`GregTech.cfg` general, machines and features sections), the solar boiler and cleanroom allowed-block list in `MachineStats.cfg`, and `OverpoweredStuff.cfg` (RF conversion rates, output on, input off, RF explosions off) are all defaults.
- Tool damage and harvest levels (`GregTech.cfg` harvestLevel and features sections): defaults.
- Misc: `Other.cfg` (spray can limits, toolbox ban list), `Scanner.cfg`, `IDs.cfg` (enchantment ids 15, 13, 14) and the rest of `Client.cfg` match.
- Not compared: `Goggles.cfg` colour values (HUD state saved by the client, UI only; the plain numeric values match), `Cleanroom.cfg` and `DynamicConfig.cfg` are empty.

## Steam-age summary

0 of the 5 differing keys affect the steam age. For the steam age the port can ignore this file entirely and run on GT5u defaults.

## Not covered

GT++ (`config/GTPlusPlus`), GalacticGreg, and the modpack's other folders are separate mods and were not part of this comparison.
