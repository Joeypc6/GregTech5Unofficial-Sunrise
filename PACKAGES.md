# Package plan: staying well under 65,536 content files per package (2026-11-29)

Limit: `sunrise-mod-package` MAX_FILES = 65,536 files and MAX_TOTAL = 512 MiB per package (content.rs:25-27).
Today `gregtech` holds 46,658 files (49,574 after F7's 508 ore blocks, 2026-11-29: 426 under the 50,000 guard):

| Class | Files | Per | Can move to load time? |
|---|---|---|---|
| `data/gregtech/sunrise/item` (+block) declarations | 12,194 | item | No: the engine reads declarations from files; there's no code registration of items |
| `assets/gregtech/items` model definitions | 12,189 | item | No: the client needs one per item id |
| `data/gregtech/tags` (GT shape tags) + `data/c/tags` | 8,127 + 2,063 | item | Yes |
| `data/gregtech/recipe` (tools, hand-tool crafting) | 7,596 | recipe | Yes |
| models + textures + rest | ~4,500 | shared | No (already shared per icon set and prefix) |

## Plan
1. **Recipes and tags are generated at load, not shipped as files.** One compact table per recipe family
   (`data/gregtech/gt_tables/*.json`: tool recipes, hand-tool crafting, ore-dict tags), expanded by the
   `data_pack_files` hook into the game's recipes and tags on every load (as Unify Lib pushes its filter file). GT
   machine recipes already live in recipe maps (one file per map). This takes about 17,800 files (recipes and tags)
   down to a few dozen. JEI still sees them, because the server syncs recipes and tags.
   Check first: the cost per load (17k generated files through the data pack path) against the startup budget, and
   that the c: tags reach other mods (Unify Lib reads the merged tags).
2. **One package per upstream mod inside GT5u**, as GTNH ships them: `gregtech` (GT5u core), and later its own
   `gtplusplus`, `bartworks`, `tectech`, `goodgenerator`, `kubatech`... Each keeps its declarations and item models.
   GT5u core with everything generated is about 25k declarations and models, plus machines (hundreds) and later
   tiers' meta items (MetaGeneratedItem98/99, cells, pipes, cables: a few thousand). Each stays under 40k.
3. **Recipe licences as packages:** `gregtech` (LGPL-3.0: GT5u's own recipes as tables), `gregtech-gtnh-recipes`
   (GPL-3.0: NHCore's overrides, also tables; loaded after gregtech, replacing by recipe id).
4. **Guard:** `tools/make_gt5u_content.py` prints the file count and fails above 50,000 per package.

Coordinator's check (2026-11-29): recipes expanded at load still land in vanilla's recipe manager, where sunrise#7204
measured +1.5 GiB per 45k recipes. So machine recipes stay in GT's own maps, and only real crafting-grid recipes are
expanded. Measure resident memory and join time with and without them at the table move. If #7204 bites, report it:
GT may need its own crafting handler for the tool recipes.

## Before the next content block (coordinator, 2026-11-29): the table move
At 49,574 / 50,000 files after F7. Order: (1) move the 8,127 `gregtech:` shape tags and the 2,063 `c:` child tags to a
compact table expanded at load (`data_pack_files`), keeping only tags other mods must see as files if load-time tags
don't reach them; (2) move the 7,596 tool and hand-tool crafting recipes the same way, measuring resident memory and
join time with and without (sunrise#7204); (3) machine recipes stay in GT recipe maps. Target: under 35k files, then
GT++ / BartWorks content goes in their own packages.

## Magmatter tools (11 skipped)
Not a Sunrise limit: vanilla 26.3's `max_damage` is an int, and our generator stores GT damage in 1/100 points
(`100 × durability`), so Magmatter's 16.8 billion units don't fit. GT5u keeps durability as a `long` in its own NBT.
Fix: keep GT's damage in our own `gregtech:tool_damage` long component (as GT does), and drive the vanilla bar from
it; then all tools exist. This is a parity fix on our side; nothing to file.
