# The steam-age W guide pages, run by tools/make_gt5u_steam.py with `page(file, title, icon, item_ids, body, position)`
# and `G(id)` in scope. Keep pages short; numbers are GT5u's.

page("steam.md", "Steam Age", G("small_coal_boiler"), [], """
# Steam Age

Boilers turn water into steam; steam machines and pipes use it. 2 L of steam is one unit of work (GT's EU).

- [Coal Boilers](coal_boiler.md) and [Solar Boilers](solar_boiler.md), the [Lava Boiler](lava_boiler.md).
- Steam machines: [Macerator](steam_macerator.md), [Extractor](steam_extractor.md),
  [Compressor](steam_compressor.md), [Forge Hammer](steam_forge_hammer.md), [Alloy Smelter](steam_alloy_smelter.md),
  [Furnace](steam_furnace.md). Each comes in bronze and in high pressure (steel).
- [Machine Hulls](machine_hulls.md): what the machines are built around.
- Pipes: [Bronze](bronze_fluid_pipe.md), [Steel](steel_fluid_pipe.md), [Cast Iron](cast_iron_fluid_pipe.md).

## Boilers explode

Never let a hot boiler run dry. If a boiler above 100°C has no water and you add water, it explodes.
""", 20)

page("coal_boiler.md", "Coal Boilers", G("small_coal_boiler"), [G("small_coal_boiler"), G("large_coal_boiler")], """
# Coal Boilers

Burn coal-type fuel to boil water. Put fuel in the bottom right slot and water in the top left (a water bucket
works; right-clicking the boiler with one pours it in). Ash comes out at the top right.

| | Small Coal Boiler | Large Coal Boiler |
|---|---|---|
| Steam | 120 L/s | 300 L/s |
| Max heat | 500°C | 1000°C |
| Tanks | 16,000 L | 32,000 L |
| Pollution | 20/s | 30/s |

Heats 1°C every 12 ticks while it burns and cools 1°C every 45 (large: 40) ticks. Above 100°C it makes steam,
using 1 L of water per 160 L of steam. Fuel: only coal-like items burn (coal, charcoal, coke, lignite, their dusts
and blocks, and anything that burns 2,000 ticks or longer); wood does not. Coal gives dark ash, the others ash; blocks
always give a dust, small items sometimes a tiny or small pile.

Steam goes out of every side but the front and the bottom, half of the tank each tick. A full tank vents a quarter of
its steam.
""", 1)

page("solar_boiler.md", "Solar Boilers", G("simple_solar_boiler"), [G("simple_solar_boiler"), G("advanced_solar_boiler")], """
# Solar Boilers

Need sky above them. Every 12 seconds the sun adds heat (much less at night or in rain, none in a thunderstorm).

| | Simple | Advanced |
|---|---|---|
| Steam, clean | 120 L/s | 360 L/s |
| Steam, calcified | 40 L/s | 120 L/s |
| Tanks | 16,000 L | 32,000 L |

After 15 hours of boiling the boiler calcifies (its top changes) and its output falls to the minimum over the next
15 hours. Breaking and placing it again resets that. Steam leaves through the front only.
""", 2)

page("lava_boiler.md", "Lava Boiler", G("lava_boiler"), [G("lava_boiler")], """
# Reinforced Lava Boiler

Burns lava: 600 L of steam per second, up to 1000°C. Pour lava in with a bucket (right-click), put a lava bucket in
the input slot, or keep a lava tank on top: it drains up to 1,000 L from the block above each second. Every 1,000 L
of lava burnt cools into a block of obsidian in the output slot; when that slot is full, the boiler stops taking lava.
Steam leaves through the back. 20 pollution per second.

No crafting recipe yet: GT5u builds it with a BuildCraft tank.
""", 3)

MACH = [
    ("steam_macerator.md", "Steam Macerator", "macerator", "Grinds ores, ingots and other items into dust. Only the first output of a recipe comes out (no byproducts)."),
    ("steam_extractor.md", "Steam Extractor", "extractor", "Extracts rubber from resin, rubber wood, saplings and leaves, and a few more."),
    ("steam_compressor.md", "Steam Compressor", "compressor", "Presses nine of a material into its block, dusts into plates and more."),
    ("steam_forge_hammer.md", "Steam Forge Hammer", "forge_hammer", "Hammers ingots into plates, ores into crushed ores, stone into cobblestone and gravel."),
    ("steam_alloy_smelter.md", "Steam Alloy Smelter", "alloy_smelter", "Smelts two inputs into an alloy: copper and tin into bronze, and others."),
    ("steam_furnace.md", "Steam Furnace", "furnace", "A furnace that runs on steam: anything a furnace smelts, 256 ticks (high pressure: 128) at 8 L (16 L) of steam per tick."),
]
for i, (f, title, stem, what) in enumerate(MACH):
    page(f, title, G("steam_" + stem), [G("steam_" + stem), G("hp_steam_" + stem)], """
# %s

%s

The high pressure version uses twice the steam per tick and takes half the time. Steam comes in through any side but
the front (the side with the machine's face).

## Venting

After each item the machine vents its steam out of the back (the side with the pipe opening). If a block stands
there, it stops with "Vent blocked" until you clear it. Standing in front of the vent hurts.

## Steam

Each machine holds 32,000 L. It needs 1,000 L to start an item; if it runs out while working, it stalls, loses the
item's progress and waits 5 seconds before starting again. It checks for new work when its slots change, and every
30 seconds otherwise.
""" % (title, what), 10 + i)

page("machine_hulls.md", "Machine Hulls", G("bronze_hull"),
     [G("bronze_hull"), G("bricked_bronze_hull"), G("steel_hull"), G("bricked_cast_iron_hull")], """
# Machine Hulls

The casings steam machines are built around: Bronze Hull (macerator, extractor, compressor, forge hammer), Bricked
Bronze Hull (furnace, alloy smelter, solar boiler), Steel Hull and Bricked Cast Iron Hull. Eight plates and a hammer;
the bricked ones take three bricks for the bottom row.
""", 30)

for j, (mid, name, cap) in enumerate((("bronze", "Bronze", 120), ("steel", "Steel", 240), ("cast_iron", "Cast Iron", 180))):
    sizes = ["tiny", "small", "medium", "large", "huge"]
    caps = [cap // 6, cap // 3, cap, cap * 2, cap * 4]
    rows = "".join("| %s | %s L/s |\n" % (s.capitalize(), format(c * 20, ",")) for s, c in zip(sizes, caps))
    page("%s_fluid_pipe.md" % mid, "%s Fluid Pipes" % name, G("%s_pipe_medium" % mid),
         [G("%s_pipe_%s" % (mid, s)) for s in sizes], """
# %s Fluid Pipes

Carry any fluid, steam included. They join pipes, boilers and steam machines next to them. Each pipe passes its
contents on four times a second, never back the way it came, sharing it by the room each neighbour has.

| Size | Throughput |
|---|---|
%s
Gas proof. Each pipe holds what it can move in a second.
""" % (name, rows), 40 + j)
