# GT5u texture licence audit (UU-Tex derivation)

GT5u master `b1aee6fa1af8a483d02e84e1598cc5fe74faa0ba`, 12307 PNGs under `src/main/resources/assets/`. Machine-readable result: `texture-audit.json`. Scripts: `tools/` (prep.py, cmp.py, classify.py, report.py).

## Method

1. Blobless full-history clone of GT5u, plus a full clone of UU-Tex (https://github.com/Jimbno/UU-Tex, 419 commits, authors Jimbno 130 and revurii 289; pack targets "GTNH 2.9.X"; layout `assets/<namespace>/textures/...`, the same relative paths as GT5u's `src/main/resources/assets/...`; 16260 PNGs, 13400 under `gregtech`). The UU-Tex repo contains no LICENSE file and its README states no licence; the CC BY-NC-SA 3.0 claim comes from the task brief, not from the repo.
2. Per-file history: one `git log --name-status -M -- '*.png'` pass (renames followed, including the old subtree-merge paths such as `gtneioreplugin/src/...`), replayed oldest to newest into a per-path commit list.
3. Commit evidence: all commit messages (subject and body) touching any PNG were grepped for UU-Tex, UUTex, Jimbno, revurii, Hexa, MVUU, Dark.UI, "texture pack", "new textures from/by"; all commit authors were checked against UU-Tex contributors (Jimbno, revurii from its git log; Hexakosioihexekontahexa, Aerospacee, lilpaladin1, Ranzuu from its README).
4. Content evidence, each GT5u PNG against UU-Tex (current files and every historical blob of every UU-Tex path): (a) identical git blob hash at any path; (b) identical decoded RGBA pixels (transparent pixels normalised, at least 16 opaque pixels) at any current UU-Tex path; (c) for same-path pairs the share of equal pixels among pixels non-transparent in either image (integer-ratio resolution differences are downsampled, animation strips compare the first frame); 99.9% or more counts as "exact", 90% or more as "near".
5. Status: `redraw` if a credited commit touched the file or it matches UU-Tex by (a), (b) or (c); `exclude_ic2` for the `ic2` namespace; otherwise `ship`. Extra JSON fields: `direction` (`gt5u_content_older` when the GT5u file's content-producing commit predates the first UU-Tex commit holding that content, else `uutex_content_older_or_same`), `uutex_ref`, `flags`.

## Totals

| status | files |
|---|---|
| redraw | 502 |
| ship | 11781 |
| exclude_ic2 | 24 |
| all | 12307 |

## Per top-level folder

The `materialicons` icon sets are on their own lines (items = the 10k meta-item icons).

| folder | redraw | ship | exclude_ic2 | total |
|---|---|---|---|---|
| gregtech/textures/items/materialicons | 200 | 4153 | 0 | 4353 |
| gregtech/textures/blocks/iconsets | 27 | 1901 | 0 | 1928 |
| gregtech/textures/items | 2 | 1627 | 0 | 1629 |
| miscutils/textures | 19 | 763 | 0 | 782 |
| gregtech/textures/blocks/materialicons | 52 | 526 | 0 | 578 |
| gregtech/textures/blocks | 2 | 553 | 0 | 555 |
| gregtech/mcpatcher/ctm | 78 | 447 | 0 | 525 |
| gregtech/textures/gui | 0 | 508 | 0 | 508 |
| gtneioreplugin/textures | 105 | 166 | 0 | 271 |
| tectech/textures | 1 | 226 | 0 | 227 |
| goodgenerator/textures | 5 | 165 | 0 | 170 |
| gtnhintergalactic/textures | 3 | 157 | 0 | 160 |
| bartworks/textures | 3 | 119 | 0 | 122 |
| bartworks/mcpatcher | 0 | 85 | 0 | 85 |
| gtnhlanth/textures | 1 | 75 | 0 | 76 |
| kubatech/textures | 0 | 68 | 0 | 68 |
| gregtech/textures/items/iconsets | 0 | 60 | 0 | 60 |
| kekztech/textures | 0 | 59 | 0 | 59 |
| gregtech/textures/solarsystem | 0 | 37 | 0 | 37 |
| ic2/textures | 0 | 0 | 24 | 24 |
| ggfab/textures | 0 | 22 | 0 | 22 |
| gregtech/textures/model | 0 | 14 | 0 | 14 |
| gregtech/textures (top-level files) | 4 | 7 | 0 | 11 |
| minecraft/textures | 0 | 11 | 0 | 11 |
| gregtech/textures/aspects | 0 | 10 | 0 | 10 |
| bartworkscrossmod/galacticraft | 0 | 4 | 0 | 4 |
| forestry/textures | 0 | 4 | 0 | 4 |
| tectech/models | 0 | 4 | 0 | 4 |
| spiceoflife/textures | 0 | 3 | 0 | 3 |
| forestry/ | 0 | 2 | 0 | 2 |
| gregtech/textures/entity | 0 | 2 | 0 | 2 |
| galacticgreg/ | 0 | 1 | 0 | 1 |
| gregtech/misc/materials | 0 | 1 | 0 | 1 |
| stevescarts/textures | 0 | 1 | 0 | 1 |

## UU-Tex-linked commits found

- `9c2b103c12` miozune, 2022-11-06, "Update textures by Jimbno (#23)" (history of the merged-in NEI ore plugin repo): rewrites the `gtneioreplugin/textures/blocks/*` ore preview cubes. Files still carrying it at HEAD: 105.
- `58c7446c85` boubou19, 2022-11-17, "added new capes, credit to @Jimbno (#1519)": adds the cape textures `gregtech/textures/Steam.png`, `Neutronium.png`, `Stargate.png`, `Titanium.png` (4 files).
- No commit in GT5u was authored by Jimbno or revurii. Ranzu (Shadow.UI author) is the only UU-Tex-ecosystem author who touched PNGs; those files are flagged in the JSON but stay `ship` unless they also match UU-Tex. Aerospacee's only commit touches sounds.
- Other credit lines seen but unrelated to UU-Tex (shipped): GDCloud circuits and coils (#2757, #1170 with BlueRaven), Spluff MAX circuits (#1030), EmeraldsEmerald items, LogicFalls coils (2018), Embri (#7925), EtVitki Spacetime (README).
- The README attribution ("Some textures/ideas have been taken from future versions of GT and texture pack authors for GTNH. Credit goes to Jimbno for the UU-Tex texture pack and its contributions to the base pack here") names no files, so per-file linkage beyond the two commits rests on content matching.

## Content matches (including the credited commits)

- byte-identical blob to UU-Tex: 149
- pixel-identical to a UU-Tex file at another path: 113
- credited commit: 9c2b103c12 Update textures by Jimbno (#23): 105
- matches an older UU-Tex version of the same path: 82
- pixel-identical to UU-Tex same-path file: 47
- credited commit: 58c7446c85 added new capes, credit to @Jimbno (#1519): 4
- near match (>=90% equal pixels) to UU-Tex: 2

Direction of the content matches: {'uutex_content_older_or_same': 235, 'gt5u_content_older': 158}. `gt5u_content_older` means the GT5u file reached its current content before UU-Tex first held it, so UU-Tex probably copied from GT5u (or both from a common GT source). Those are still listed as `redraw` to be safe; filter the JSON on `direction` to relax.

## Uncertainties

- UU-Tex is a retexture that mostly replaces GT5u art, so few paths match (7447 same-path pairs, only 25 byte-identical). A hand redraw of UU-Tex art (different pixels, same idea) cannot be detected by hashes; only the two credited commits and the README line speak to that.
- UU-Tex's git history starts 2022-04-09 although the pack existed earlier; GT5u files older than that cannot be dated against it.
- Many same-path identical files are generic placeholders shared by many GT5u files; their `direction` is mostly `gt5u_content_older`.
- 62 files have 50-90% similarity to a UU-Tex same-path file (flagged `partial similarity`, status `ship`); review if a stricter line is wanted.
- Ranzu-touched files (flag in JSON): 130, status `ship`.
- Non-PNG assets (mcmeta, lang, models, sounds) were not audited; `.mcmeta` files beside a redrawn PNG should be treated with it.
- The LGPL status of `ship` files rests on the GT5u repo licence; files with other credits (above) need their credit lines.

## Redraw list

### bartworks/textures (3)

Reasons: pixel-identical to a UU-Tex file at another path x2; pixel-identical to UU-Tex same-path file x1

- `bartworks/textures/blocks/TransformerCoil.png` [exact, uutex content older or same]
- `bartworks/textures/blocks/heatedWaterPumpDown.png` [exact, uutex content older or same]
- `bartworks/textures/blocks/heatedWaterPumpTop.png` [exact, uutex content older or same]

### goodgenerator/textures (5)

Reasons: byte-identical blob to UU-Tex x5

- `goodgenerator/textures/blocks/antimatterContainmentCasing.png` [exact, gt5u content older]
- `goodgenerator/textures/blocks/fieldRestrictingGlass.png` [exact, gt5u content older]
- `goodgenerator/textures/items/plasticCase.png` [exact, gt5u content older]
- `goodgenerator/textures/items/quartzCrystalResonator.png` [exact, gt5u content older]
- `goodgenerator/textures/items/radioactiveWaste.png` [exact, gt5u content older]

### gregtech/mcpatcher/ctm (78)

Reasons: byte-identical blob to UU-Tex x77; pixel-identical to a UU-Tex file at another path x1

- `gregtech/mcpatcher/ctm/blockglass1/chemicalgrade/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/chemicalgrade/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/chemicalgrade/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/chemicalgrade/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/chemicalgrade/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/electronneutronium/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/electronneutronium/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/electronneutronium/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/electronneutronium/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/electronneutronium/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/hawkingradiation/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/hawkingradiation/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/hawkingradiation/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/hawkingradiation/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/hawkingradiation/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/nanochipglass/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/omniinfinity/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/omniinfinity/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/omniinfinity/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/omniinfinity/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/omniinfinity/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/quarkglass/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/quarkglass/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/quarkglass/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/quarkglass/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/quarkglass/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/reinforcedglass/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/reinforcedglass/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/reinforcedglass/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/reinforcedglass/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglass1/reinforcedglass/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/antimatterglass/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/antimatterglass/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/antimatterglass/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/antimatterglass/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/antimatterglass/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/containmentglass/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/containmentglass/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/containmentglass/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/containmentglass/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/containmentglass/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/gorgelens/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/gorgelens/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/gorgelens/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/gorgelens/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/gorgelens/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/naqfuelrefineryglass/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/naqfuelrefineryglass/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/naqfuelrefineryglass/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/naqfuelrefineryglass/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/naqfuelrefineryglass/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/particlecontainmentglass/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/particlecontainmentglass/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/particlecontainmentglass/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/particlecontainmentglass/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/particlecontainmentglass/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/qftglass/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/qftglass/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/qftglass/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/qftglass/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/qftglass/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/qftglasstop/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/qftglasstop/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/qftglasstop/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/qftglasstop/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/qftglasstop/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/quantumglass/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/quantumglass/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/quantumglass/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/quantumglass/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/quantumglass/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/shieldedaccel/0.png` [exact, uutex content older or same]
- `gregtech/mcpatcher/ctm/blockglassnotgt/shieldedaccel/1.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/shieldedaccel/2.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/shieldedaccel/3.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/blockglassnotgt/shieldedaccel/4.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/coilsother/transformerwindings/0.png` [exact, gt5u content older]
- `gregtech/mcpatcher/ctm/coilsother/transformerwindings/1.png` [exact, gt5u content older]

### gregtech/textures (top-level files) (4)

Reasons: credited commit: 58c7446c85 added new capes, credit to @Jimbno (#1519) x4

- `gregtech/textures/Neutronium.png`
- `gregtech/textures/Stargate.png`
- `gregtech/textures/Steam.png`
- `gregtech/textures/Titanium.png`

### gregtech/textures/blocks (2)

Reasons: byte-identical blob to UU-Tex x2

- `gregtech/textures/blocks/icons/NeutronSensorFont.png` [exact, gt5u content older]
- `gregtech/textures/blocks/icons/NeutronSensorFont_GLOW.png` [exact, gt5u content older]

### gregtech/textures/blocks/iconsets (27)

Reasons: byte-identical blob to UU-Tex x18; pixel-identical to a UU-Tex file at another path x7; near match (>=90% equal pixels) to UU-Tex x1; pixel-identical to UU-Tex same-path file x1

- `gregtech/textures/blocks/iconsets/CONTAINMENT_CASING.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/ForceField.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/GLASS_PH_RESISTANT.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/GODFORGE_CONTROLLER_GLOW.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/HAWKING_GLASS.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/NEUTRONIUM_COATED_UV_RESISTANT_GLASS.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OMNI_PURPOSE_INFINITY_FUSED_GLASS.png` [near, uutex content older or same]
- `gregtech/textures/blocks/iconsets/OVERLAY_EMS_HOUSING_GLOW.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_CONDENSATE_DETECTOR.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_CONDENSATE_DETECTOR_GLOW.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_HEAT_SENSOR.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_HEAT_SENSOR_GLOW.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_IO_NODE_CONTROLLER.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_IO_NODE_CONTROLLER_GLOW.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_NANITE_DETECTOR.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_NANITE_DETECTOR_GLOW.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_PH_SENSOR.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_PH_SENSOR_GLOW.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_SPLITTER_REDSTONE.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_SPLITTER_REDSTONE_GLOW.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_TOXIC_RESIDUE_SENSOR.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_HATCH_TOXIC_RESIDUE_SENSOR_GLOW.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_TOP_INDUSTRIAL_APIARY_ACTIVE_GLOW.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/OVERLAY_TOP_INDUSTRIAL_APIARY_GLOW.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/PARTICLE_CONTAINMENT_CASING.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/REINFORCED_GLASS.png` [exact, gt5u content older]
- `gregtech/textures/blocks/iconsets/SPINMATRON_GRATE.png` [exact, gt5u content older]

### gregtech/textures/blocks/materialicons (52)

Reasons: matches an older UU-Tex version of the same path x32; pixel-identical to a UU-Tex file at another path x15; pixel-identical to UU-Tex same-path file x5

- `gregtech/textures/blocks/materialicons/CUSTOM/Manasteel/oreSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/CUSTOM/eternity/foil.png` [exact, gt5u content older]
- `gregtech/textures/blocks/materialicons/DIAMOND/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/EMERALD/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/FIERY/oreSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/FINE/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/FLINT/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/FLUID/oreSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/GEM_A/block6.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/GEM_HORIZONTAL/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/GEM_VERTICAL/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/GLASS/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/GLASS/oreSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/LAPIS/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/LEAF/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/LEAF/oreSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/LEAF/pipeHuge.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/LEAF/pipeLarge.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/LEAF/pipeMedium.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/LEAF/pipeSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/LEAF/pipeTiny.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/LIGNITE/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/MAGNETIC/oreSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NETHERSTAR/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/block2.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/block3.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/block4.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/block5.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/block6.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/foil.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/pipeHuge.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/pipeLarge.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/pipeMedium.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/pipeSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NONE/pipeTiny.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NUCLEAR/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NUCLEAR/block6.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/NUCLEAR/oreSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/OPAL/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/PAPER/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/PAPER/oreSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/POWDER/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/REFINED/block1.png` [exact, gt5u content older]
- `gregtech/textures/blocks/materialicons/REFINED/block6.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/REFINED/oreSmall.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/ROUGH/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/RUBY/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/SAND/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/SHARDS/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/WOOD/block1.png` [exact, uutex content older or same]
- `gregtech/textures/blocks/materialicons/WOOD/oreSmall.png` [exact, uutex content older or same]

### gregtech/textures/items (2)

Reasons: byte-identical blob to UU-Tex x2

- `gregtech/textures/items/gt.metaitem.03/245.png` [exact, gt5u content older]
- `gregtech/textures/items/gt.metaitem.03/246.png` [exact, gt5u content older]

### gregtech/textures/items/materialicons (200)

Reasons: pixel-identical to a UU-Tex file at another path x88; matches an older UU-Tex version of the same path x47; pixel-identical to UU-Tex same-path file x34; byte-identical blob to UU-Tex x30; near match (>=90% equal pixels) to UU-Tex x1

- `gregtech/textures/items/materialicons/CUSTOM/Dragonstone/lens_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/CUSTOM/GaiaSpirit/toolScoop_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/Livingwood/lens_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/CUSTOM/ManaDiamond/lens_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/CUSTOM/WhiteDwarfMatter/TURBINE_BLADE.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/CUSTOM/WhiteDwarfMatter/nanites.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/WhiteDwarfMatter/toolScoop_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/WhiteDwarfMatter/turbineBlade.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/CUSTOM/awakeneddraconium/oreRaw_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/cosmicneutronium/oreRaw_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/darksteel/toolScoop_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/draconium/oreRaw_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/eternity/toolScoop_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/ichorium/oreRaw_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/infinity/toolScoop_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/magmatter/toolScoop_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/rhugnor/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/CUSTOM/spacetime/toolScoop_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/universium/nanites.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/CUSTOM/universium/toolScoop_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/DIAMOND/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/DIAMOND/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/DIAMOND/toolScoop_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/EMERALD/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/EMERALD/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/TURBINE_BLADE.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/gem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/gemFlawless.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/gem_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/lens.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/ring.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/FIERY/round.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/round_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/spring.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/springSmall.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadAxe.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadBuzzSaw.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadChainsaw.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadDrill.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadHammer.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadHoe.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadPickaxe.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadPlow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadSaw_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadSense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadShovel.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadSword_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadUniversalSpade.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/FIERY/toolHeadWrench.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/dust.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/dustImpure.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/dustImpure_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/dustPure.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/dustPure_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/dustSmall.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/dustSmall_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/dustTiny.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/dustTiny_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/gearGt.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/gearGtSmall.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/gearGtSmall_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/gem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/ingot.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/lens.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/nugget.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/stick.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_A/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_HORIZONTAL/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_HORIZONTAL/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_VERTICAL/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GEM_VERTICAL/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GLASS/oreRaw.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/GLASS/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/GLASS/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/LAPIS/gem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/LAPIS/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/LAPIS/plateSuperdense_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/LIGNITE/gem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/TURBINE_BLADE.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/crateGtDust.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/crateGtGem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/crateGtIngot.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/crateGtPlate.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/gem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/gemFlawless.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/ingotHot.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/lens.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/ring.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/MAGNETIC/round.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/spring.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/springSmall.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadAxe.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadBuzzSaw.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadChainsaw.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadDrill.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadHammer.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadHoe.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadPickaxe.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadPlow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadSense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadShovel.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadUniversalSpade.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/MAGNETIC/toolHeadWrench.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/METALLIC/TURBINE_BLADE.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/METALLIC/crateGtGem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/METALLIC/crateGtGem_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/METALLIC/gem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/METALLIC/toolHeadSense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NETHERSTAR/gem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NETHERSTAR/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NETHERSTAR/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/TURBINE_BLADE.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/arrowGtPlastic_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/arrowGtWood_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/blockCasing.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/blockCasingAdvanced.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/bottle.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/bottle_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/crateGtDust.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/crateGtDust_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/crateGtGem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/crateGtGem_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/crateGtIngot.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/crateGtIngot_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/crateGtPlate.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/crateGtPlate_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/gem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/gemFlawless.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/ingotHot.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/lens.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/lens_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/oreRaw.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/NONE/plateSuperdense.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/NONE/ring.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/NONE/round.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/spring.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/springSmall.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadAxe.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadBuzzSaw.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadChainsaw.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadDrill.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadHammer.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadHoe.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadPickaxe.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadPlow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadSense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadShovel.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadUniversalSpade.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolHeadWrench.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NONE/toolScoop_OVERLAY.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/NUCLEAR/crushed.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/crushedCentrifuged.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/crushedPurified.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/crushedPurified_OVERLAY.png` [near, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/dust.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/dustImpure.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/dustImpure_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/dustPure.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/dustPure_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/dustSmall.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/dustSmall_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/dustTiny.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/dustTiny_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/foil.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/gearGt.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/gearGtSmall.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/gemExquisite.png` [near, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/gemFlawless.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/ingot.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/lens.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/oreRaw.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/oreRaw_OVERLAY.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/plate.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/plateDense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/ring.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/NUCLEAR/round.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/screw.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/spring.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/springSmall.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/stick.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/stickLong.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/NUCLEAR/wireFine.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/OPAL/gem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/OPAL/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/OPAL/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/QUARTZ/oreRaw.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/REFINED/lens.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/REFINED/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/REFINED/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/RUBY/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/RUBY/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/SHARDS/gem.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/SHARDS/toolHeadArrow.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/SHINY/oreRaw.png` [exact, gt5u content older]
- `gregtech/textures/items/materialicons/SHINY/plateSuperdense.png` [exact, uutex content older or same]
- `gregtech/textures/items/materialicons/SHINY/toolHeadArrow.png` [exact, uutex content older or same]

### gtneioreplugin/textures (105)

Reasons: credited commit: 9c2b103c12 Update textures by Jimbno (#23) x105

- `gtneioreplugin/textures/blocks/As_left.png`
- `gtneioreplugin/textures/blocks/As_right.png`
- `gtneioreplugin/textures/blocks/As_top.png`
- `gtneioreplugin/textures/blocks/BC_left.png`
- `gtneioreplugin/textures/blocks/BC_right.png`
- `gtneioreplugin/textures/blocks/BC_top.png`
- `gtneioreplugin/textures/blocks/BE_left.png`
- `gtneioreplugin/textures/blocks/BE_right.png`
- `gtneioreplugin/textures/blocks/BE_top.png`
- `gtneioreplugin/textures/blocks/CB_left.png`
- `gtneioreplugin/textures/blocks/CB_right.png`
- `gtneioreplugin/textures/blocks/CB_top.png`
- `gtneioreplugin/textures/blocks/Ca_left.png`
- `gtneioreplugin/textures/blocks/Ca_right.png`
- `gtneioreplugin/textures/blocks/Ca_top.png`
- `gtneioreplugin/textures/blocks/Ce_left.png`
- `gtneioreplugin/textures/blocks/Ce_right.png`
- `gtneioreplugin/textures/blocks/Ce_top.png`
- `gtneioreplugin/textures/blocks/DD_left.png`
- `gtneioreplugin/textures/blocks/DD_right.png`
- `gtneioreplugin/textures/blocks/DD_top.png`
- `gtneioreplugin/textures/blocks/De_left.png`
- `gtneioreplugin/textures/blocks/De_right.png`
- `gtneioreplugin/textures/blocks/De_top.png`
- `gtneioreplugin/textures/blocks/EA_left.png`
- `gtneioreplugin/textures/blocks/EA_right.png`
- `gtneioreplugin/textures/blocks/EA_top.png`
- `gtneioreplugin/textures/blocks/ED_left.png`
- `gtneioreplugin/textures/blocks/ED_right.png`
- `gtneioreplugin/textures/blocks/ED_top.png`
- `gtneioreplugin/textures/blocks/En_left.png`
- `gtneioreplugin/textures/blocks/En_right.png`
- `gtneioreplugin/textures/blocks/En_top.png`
- `gtneioreplugin/textures/blocks/Eu_left.png`
- `gtneioreplugin/textures/blocks/Eu_right.png`
- `gtneioreplugin/textures/blocks/Eu_top.png`
- `gtneioreplugin/textures/blocks/Ga_left.png`
- `gtneioreplugin/textures/blocks/Ga_right.png`
- `gtneioreplugin/textures/blocks/Ga_top.png`
- `gtneioreplugin/textures/blocks/Ha_left.png`
- `gtneioreplugin/textures/blocks/Ha_right.png`
- `gtneioreplugin/textures/blocks/Ha_top.png`
- `gtneioreplugin/textures/blocks/Io_left.png`
- `gtneioreplugin/textures/blocks/Io_right.png`
- `gtneioreplugin/textures/blocks/Io_top.png`
- `gtneioreplugin/textures/blocks/KB_left.png`
- `gtneioreplugin/textures/blocks/KB_right.png`
- `gtneioreplugin/textures/blocks/KB_top.png`
- `gtneioreplugin/textures/blocks/MM_left.png`
- `gtneioreplugin/textures/blocks/MM_right.png`
- `gtneioreplugin/textures/blocks/MM_top.png`
- `gtneioreplugin/textures/blocks/Ma_left.png`
- `gtneioreplugin/textures/blocks/Ma_right.png`
- `gtneioreplugin/textures/blocks/Ma_top.png`
- `gtneioreplugin/textures/blocks/Me_left.png`
- `gtneioreplugin/textures/blocks/Me_right.png`
- `gtneioreplugin/textures/blocks/Me_top.png`
- `gtneioreplugin/textures/blocks/Mi_left.png`
- `gtneioreplugin/textures/blocks/Mi_right.png`
- `gtneioreplugin/textures/blocks/Mi_top.png`
- `gtneioreplugin/textures/blocks/Mo_left.png`
- `gtneioreplugin/textures/blocks/Mo_right.png`
- `gtneioreplugin/textures/blocks/Mo_top.png`
- `gtneioreplugin/textures/blocks/Ne_left.png`
- `gtneioreplugin/textures/blocks/Ne_right.png`
- `gtneioreplugin/textures/blocks/Ne_top.png`
- `gtneioreplugin/textures/blocks/Ob_left.png`
- `gtneioreplugin/textures/blocks/Ob_right.png`
- `gtneioreplugin/textures/blocks/Ob_top.png`
- `gtneioreplugin/textures/blocks/Ow_left.png`
- `gtneioreplugin/textures/blocks/Ow_right.png`
- `gtneioreplugin/textures/blocks/Ow_top.png`
- `gtneioreplugin/textures/blocks/Ph_left.png`
- `gtneioreplugin/textures/blocks/Ph_right.png`
- `gtneioreplugin/textures/blocks/Ph_top.png`
- `gtneioreplugin/textures/blocks/Pl_left.png`
- `gtneioreplugin/textures/blocks/Pl_right.png`
- `gtneioreplugin/textures/blocks/Pl_top.png`
- `gtneioreplugin/textures/blocks/Pr_left.png`
- `gtneioreplugin/textures/blocks/Pr_right.png`
- `gtneioreplugin/textures/blocks/Pr_top.png`
- `gtneioreplugin/textures/blocks/Ra_left.png`
- `gtneioreplugin/textures/blocks/Ra_right.png`
- `gtneioreplugin/textures/blocks/Ra_top.png`
- `gtneioreplugin/textures/blocks/Rb_left.png`
- `gtneioreplugin/textures/blocks/Rb_right.png`
- `gtneioreplugin/textures/blocks/Rb_top.png`
- `gtneioreplugin/textures/blocks/TF_left.png`
- `gtneioreplugin/textures/blocks/TF_right.png`
- `gtneioreplugin/textures/blocks/TF_top.png`
- `gtneioreplugin/textures/blocks/Ti_left.png`
- `gtneioreplugin/textures/blocks/Ti_right.png`
- `gtneioreplugin/textures/blocks/Ti_top.png`
- `gtneioreplugin/textures/blocks/Tr_left.png`
- `gtneioreplugin/textures/blocks/Tr_right.png`
- `gtneioreplugin/textures/blocks/Tr_top.png`
- `gtneioreplugin/textures/blocks/VA_left.png`
- `gtneioreplugin/textures/blocks/VA_right.png`
- `gtneioreplugin/textures/blocks/VA_top.png`
- `gtneioreplugin/textures/blocks/VB_left.png`
- `gtneioreplugin/textures/blocks/VB_right.png`
- `gtneioreplugin/textures/blocks/VB_top.png`
- `gtneioreplugin/textures/blocks/Ve_left.png`
- `gtneioreplugin/textures/blocks/Ve_right.png`
- `gtneioreplugin/textures/blocks/Ve_top.png`

### gtnhintergalactic/textures (3)

Reasons: matches an older UU-Tex version of the same path x3

- `gtnhintergalactic/textures/blocks/spaceElevator/MotorT1_Side.png` [near, uutex content older or same]
- `gtnhintergalactic/textures/blocks/spaceElevator/MotorT2_Side.png` [near, uutex content older or same]
- `gtnhintergalactic/textures/blocks/spaceElevator/MotorT3_Side.png` [near, uutex content older or same]

### gtnhlanth/textures (1)

Reasons: byte-identical blob to UU-Tex x1

- `gtnhlanth/textures/blocks/casing.shielded_accelerator_glass.png` [exact, gt5u content older]

### miscutils/textures (19)

Reasons: byte-identical blob to UU-Tex x13; pixel-identical to UU-Tex same-path file x6

- `miscutils/textures/blocks/compressed/netherrack1.png` [exact, gt5u content older]
- `miscutils/textures/blocks/compressed/netherrack2.png` [exact, gt5u content older]
- `miscutils/textures/blocks/compressed/netherrack3.png` [exact, gt5u content older]
- `miscutils/textures/blocks/fuel/blockCactusCharcoal0.png` [exact, gt5u content older]
- `miscutils/textures/blocks/fuel/blockCactusCoke0.png` [exact, gt5u content older]
- `miscutils/textures/blocks/fuel/blockSugarCharcoal0.png` [exact, gt5u content older]
- `miscutils/textures/blocks/fuel/blockSugarCoke0.png` [exact, gt5u content older]
- `miscutils/textures/items/itemBufferCore.png` [exact, gt5u content older]
- `miscutils/textures/items/itemEnergeticShaft.png` [exact, gt5u content older]
- `miscutils/textures/items/itemIridiumShaft.png` [exact, gt5u content older]
- `miscutils/textures/items/itemTungstenSteelShaft.png` [exact, gt5u content older]
- `miscutils/textures/items/itemVibrantShaft.png` [exact, gt5u content older]
- `miscutils/textures/items/science/general/MetaItem1/10.png` [exact, gt5u content older]
- `miscutils/textures/items/science/general/MetaItem1/11.png` [exact, gt5u content older]
- `miscutils/textures/items/science/general/MetaItem1/12.png` [exact, gt5u content older]
- `miscutils/textures/items/science/general/MetaItem1/9.png` [exact, gt5u content older]
- `miscutils/textures/items/science/nuclear/MetaItem1/4.png` [exact, gt5u content older]
- `miscutils/textures/items/science/nuclear/MetaItem1/5.png` [exact, gt5u content older]
- `miscutils/textures/items/science/nuclear/MetaItem1/6.png` [exact, gt5u content older]

### tectech/textures (1)

Reasons: byte-identical blob to UU-Tex x1

- `tectech/textures/blocks/blockQuantumGlass.png` [exact, gt5u content older]

## Batch 1 redraws (our art)

Generated by `tools/draw_icons.py` (preview: `tools/contact_sheet.py` -> `redrawn/contact-batch1.png`, `contact-batch1-extra.png`). Full file list: `redrawn/batch1-files.txt` (110 PNGs under `redrawn/assets/gregtech/textures/items/materialicons/<SET>/`).

- Stems: toolHeadHammer, toolHeadWrench, toolHeadDrill, toolHeadChainsaw, toolHeadBuzzSaw, round, plateSuperdense, spring, springSmall, lens, ingotHot, gemFlawless.
- Sets drawn for every stem: NONE, DULL, METALLIC, SHINY, ROUGH, plus each set the audit marks redraw for that stem (FIERY, MAGNETIC, NUCLEAR; lens also GEM_A, REFINED; plateSuperdense also DIAMOND, EMERALD, GEM_A, GEM_HORIZONTAL, GEM_VERTICAL, GLASS, LAPIS, NETHERSTAR, OPAL, REFINED, RUBY; MAGNETIC for ingotHot).
- Overlays: ingotHot_OVERLAY (NONE, DULL, METALLIC, SHINY, ROUGH, MAGNETIC; heat glow matched to our ingot shape), plus the three overlays whose audit status is redraw: NONE/lens_OVERLAY, FIERY/round_OVERLAY, LAPIS/plateSuperdense_OVERLAY. All other shipped GT5u overlays (badges, rings) are untouched.

These are original drawings (hand-made grids, polygons and procedural shading), not derived from the held-back files or from UU-Tex; no redraw-status or UU-Tex file was opened.

## Clean-room art (rubber, coke)

Generated by `tools/draw_cleanroom.py` (preview: `redrawn/contact-cleanroom.png`), written straight into
`assets/gregtech/textures/`. Drawn only from the words of `gt5u-cleanroom/SPEC-ic2-rubber.md` and
`SPEC-railcraft-coke.md` (shapes, palettes and seeded noise in code); no IndustrialCraft 2, Railcraft, Mojang, GT5u or
UU-Tex image was opened or sampled.

- `assets/gregtech/textures/block/rubber_log.png`: pale grey-brown bark (side)
- `assets/gregtech/textures/block/rubber_log_top.png`: log end, pale rings in a bark rim
- `assets/gregtech/textures/block/rubber_log_spot_wet.png`: bark with an orange resin spot and a drip
- `assets/gregtech/textures/block/rubber_log_spot_dry.png`: bark with an empty, crusted hole
- `assets/gregtech/textures/block/rubber_leaves.png`: green leaves (own colour, no biome tint)
- `assets/gregtech/textures/block/rubber_sapling.png`: pale stem with long pointed leaves
- `assets/gregtech/textures/block/coke_block.png`: grey porous block
- `assets/gregtech/textures/item/coal_coke.png`: grey porous lump, lighter than coal
- `assets/gregtech/textures/item/treetap.png`: wooden spout
- `assets/gregtech/textures/item/sticky_resin.png`: amber blob
- `assets/gregtech/textures/item/plantball.png`: green ball of plant matter
- `assets/gregtech/textures/item/creosote_bucket.png`: iron pail of dark brown oil
