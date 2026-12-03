//! GT5u's tools (MetaGeneratedTool01 + common/tools/*, steam age: the non-electric ones), one item per
//! (tool, primary material): `gregtech:bronze_hammer`... Their stats are data components written by
//! `tools/make_gt5u_tools.py` (the `minecraft:tool` rules from `isMinableBlock` and the harvest level, attack damage,
//! the wear per hit as `minecraft:weapon`, enchantments); this file adds what data can't say:
//! - GT's damage (`GT.ToolStats` `Damage`/`MaxDamage`, longs in 1/100 points: Magmatter's tools hold 16.8 billion)
//!   lives in our long components `gregtech:tool_damage` / `gregtech:tool_max_damage`; vanilla's `max_damage` is only
//!   the bar's scale ([`BAR_SCALE`]) and its `damage` follows GT's (round(damage / max * scale)) on every change.
//!   Every wear goes through [`wear`] (doDamage: add, break at `>= MaxDamage`); the vanilla wear a hit asks for
//!   (`minecraft:weapon`) is taken over in `damage_item` and applied in GT units the same tick;
//! - crafting (MetaGeneratedTool.getContainerItem): a tool used in a crafting recipe stays in the grid, damaged by its
//!   `getToolDamagePerContainerCraft()`, and is gone when that reaches its maximum (`ItemPart::crafting_remainder`);
//! - breaking a block (onBlockDestroyed): `max(1, hardness * getToolDamagePerBlockBreak())`, for every block a
//!   survival player breaks with it in the main hand (`player_destroyed_block`; the component's own wear is 0);
//! - the tooltip (addAdditionalToolTips): durability, material and level, attack damage, mining speed;
//! - no combining two tools in the grid (GT's tools aren't repairable that way).
//! Nothing runs per tick: every hook answers one event from the generated table (`tools_gen.rs`).

use crate::tools_gen::{KINDS, TOOLS};
use mod_api::*;
use std::collections::HashMap;
use std::sync::OnceLock;

/// A tool class's stats (GTTool and its overrides).
pub struct Kind {
    #[allow(dead_code)]
    pub id: &'static str,
    /// getToolDamagePerBlockBreak.
    pub block: u32,
    /// getToolDamagePerContainerCraft.
    pub craft: u32,
    /// getToolDamagePerEntityAttack (also the item's `minecraft:weapon`).
    #[allow(dead_code)]
    pub attack: u32,
    /// The tool's own tooltip line (`gt.metatool.01.<id>.tooltip`).
    pub tip: Option<&'static str>,
}

/// One tool item.
pub struct Tool {
    pub id: &'static str,
    pub kind: u8,
    /// The primary material's lang key.
    pub material: &'static str,
    /// getHarvestLevel: getBaseQuality() + mToolQuality.
    pub level: i32,
    /// max(MIN_NORMAL, getSpeedMultiplier() * mToolSpeed).
    pub speed: f32,
    /// getToolCombatDamage: getBaseDamage() + mToolQuality.
    pub damage: f32,
    /// GT's MaxDamage (getToolMaxDamage, 1/100 points).
    pub max: u64,
}

impl Tool {
    pub fn kind(&self) -> &'static Kind {
        &KINDS[self.kind as usize]
    }
}

/// Vanilla `max_damage` of every tool (the generator's BAR_SCALE): only the durability bar's scale.
pub const BAR_SCALE: u32 = 10_000;
/// GT's damage (`GT.ToolStats` `Damage`), a long in 1/100 points.
pub const TOOL_DAMAGE: LongComponent = LongComponent("gregtech:tool_damage");
/// GT's MaxDamage (`GT.ToolStats` `MaxDamage`), written beside the damage; the table's value when absent.
pub const TOOL_MAX_DAMAGE: LongComponent = LongComponent("gregtech:tool_max_damage");

/// A long data component of ours (NBT `Long`; numbers of other widths read too).
pub struct LongComponent(&'static str);

impl Component for LongComponent {
    type Value = i64;
    fn id(&self) -> &str {
        self.0
    }
    fn decode(&self, value: &Tag) -> Option<i64> {
        match value {
            Tag::Long(v) => Some(*v),
            Tag::Int(v) => Some(i64::from(*v)),
            Tag::Short(v) => Some(i64::from(*v)),
            Tag::Byte(v) => Some(i64::from(*v)),
            _ => None,
        }
    }
    fn encode(&self, value: i64) -> Tag {
        Tag::Long(value)
    }
}

/// Our component types (`Hooks::component_types`).
pub fn component_types(event: &mut ComponentTypesEvent<'_>) {
    event.register(TOOL_DAMAGE.0.to_owned());
    event.register(TOOL_MAX_DAMAGE.0.to_owned());
}

/// getToolDamage. A stack from before the long component kept GT's damage as its vanilla damage.
pub fn damage_of(stack: &ItemStackView<'_>) -> u64 {
    match stack.get(&TOOL_DAMAGE) {
        Some(d) => d.max(0) as u64,
        None => u64::from(stack.damage()),
    }
}

/// getToolMaxDamage: the stack's own value, else the table's.
pub fn max_of(tool: &Tool, stack: &ItemStackView<'_>) -> u64 {
    stack.get(&TOOL_MAX_DAMAGE).filter(|&m| m > 0).map_or(tool.max, |m| m as u64)
}

/// The vanilla damage that draws GT's `damage` of `max` on the bar: round(damage / max * BAR_SCALE), at least 1 when
/// worn at all and at most BAR_SCALE - 1 while whole (the break is only ever GT's).
pub fn bar(damage: u64, max: u64) -> u32 {
    if damage == 0 || max == 0 {
        return 0;
    }
    let scaled = (u128::from(damage) * u128::from(BAR_SCALE) + u128::from(max) / 2) / u128::from(max);
    scaled.clamp(1, u128::from(BAR_SCALE - 1)) as u32
}

fn long(v: u64) -> i64 {
    v.min(i64::MAX as u64) as i64
}

/// Write GT's `damage` (and its max) on an owned stack, with the bar.
fn put(stack: &mut ItemStack, damage: u64, max: u64) {
    let _ = stack.set(&TOOL_DAMAGE, long(damage));
    let _ = stack.set(&TOOL_MAX_DAMAGE, long(max));
    stack.set_damage(bar(damage, max));
}

std::thread_local! {
    /// Set while [`wear`] breaks a tool through the vanilla break: `damage_item` then answers `break_now`.
    static BREAKING: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// doDamage on the stack `living` holds in `slot`: add `amount` (GT units); at `>= MaxDamage` the tool breaks (the
/// vanilla break: sound, particles, the slot emptied). The caller checks creative (damageOrDechargeItem).
pub fn wear(host: &mut dyn ServerHost, living: LivingRef, slot: EquipmentSlot, amount: u64) {
    let Some(Some((damage, max))) =
        living.with_equipment(&*host, slot, |s| of(s.item()).map(|t| (damage_of(&s), max_of(t, &s))))
    else {
        return;
    };
    let next = damage.saturating_add(amount);
    if next >= max {
        BREAKING.with(|b| b.set(true));
        let _ = living.hurt_and_break(host, slot, 1);
        BREAKING.with(|b| b.set(false));
        // Whatever kept the vanilla break from running (nothing should), GT's tool is gone.
        if living.with_equipment(&*host, slot, |s| of(s.item()).is_some()) == Some(true) {
            let _ = living.set_equipment(host, slot, None);
        }
        return;
    }
    let place = ItemPlace::Equipment { entity: living.id(), slot };
    let _ = host.transaction(|host, tx| {
        place
            .edit(host, tx, |e| {
                let _ = e.set(&TOOL_DAMAGE, long(next));
                let _ = e.set(&TOOL_MAX_DAMAGE, long(max));
                e.set_damage(bar(next, max));
            })
            .map_err(|_| ())
    });
}

/// `ItemPart::damage_item` of a tool: the vanilla wear (a hit's `minecraft:weapon` wear, in GT units) becomes GT's.
/// Vanilla's own wear is cancelled (its damage is only the bar); the GT wear lands on the wearer's hand holding the
/// tool once the game has written the stack back, in the same tick (a 0-tick server task).
fn damage_item(host: &mut dyn ServerHost, event: &mut DamageItemEvent<'_>) -> Flow {
    if BREAKING.with(|b| b.get()) {
        event.break_now = true;
        return Flow::Continue;
    }
    let amount = event.amount;
    if let (Some(living), true) = (event.entity, amount > 0) {
        let item = event.stack.item();
        let _ = host.schedule_task(
            0,
            Box::new(move |host: &mut dyn ServerHost| {
                let holds = |host: &dyn ServerHost, slot| living.with_equipment(host, slot, |s| s.item() == item) == Some(true);
                let slot = if holds(&*host, EquipmentSlot::MainHand) {
                    EquipmentSlot::MainHand
                } else if holds(&*host, EquipmentSlot::OffHand) {
                    EquipmentSlot::OffHand
                } else {
                    return;
                };
                wear(host, living, slot, amount as u64);
            }),
        );
    }
    Flow::Cancel
}

static BY_KEY: OnceLock<HashMap<ItemKey, u16>> = OnceLock::new();

/// The tool an item is, if it is one.
pub fn of(item: ItemKey) -> Option<&'static Tool> {
    BY_KEY.get()?.get(&item).map(|&i| &TOOLS[i as usize])
}

/// Register every tool's part and the item table.
pub fn register(r: &mut dyn Registrar) {
    let mut map = HashMap::with_capacity(TOOLS.len());
    for (i, t) in TOOLS.iter().enumerate() {
        let key = r.item_key(t.id);
        map.insert(key, i as u16);
        r.item_part(key, ToolPart(i as u16));
    }
    let _ = BY_KEY.set(map);
}

/// The new damage after `amount` more, or None when the tool breaks (doDamage: `>= MaxDamage`).
pub fn damaged(max: u64, damage: u64, amount: u64) -> Option<u64> {
    let next = damage.saturating_add(amount);
    (next < max).then_some(next)
}

/// onBlockDestroyed's wear: `(int) max(1, hardness * getToolDamagePerBlockBreak())`.
pub fn block_wear(tool: &Tool, hardness: f32) -> i32 {
    let w = (hardness * tool.kind().block as f32).max(1.0);
    if w >= i32::MAX as f32 { i32::MAX } else { w as i32 }
}

/// A block broken by a player (server): wear the GT tool in their main hand, unless they are in creative.
pub fn on_block_broken(host: &mut dyn ServerHost, state: BlockState) {
    let Some(p) = host.players().acting_player() else { return };
    if p.is_creative(&*host) != Some(false) {
        return;
    }
    let living = LivingRef::new(p.entity());
    let Some(Some(tool)) = living.with_hand_item(&*host, Hand::Main, |s| of(s.item())) else { return };
    let hardness = host.block_states().destroy_speed(state).unwrap_or(0.0).max(0.0);
    wear(host, living, EquipmentSlot::MainHand, block_wear(tool, hardness).max(0) as u64);
}

/// Use up `amount` of the tool in `hand` (GTModHandler.damageOrDechargeItem: nothing in creative). True when the hand
/// holds a GT tool of kind `kind`.
pub fn use_in_hand(host: &mut dyn ServerHost, player: PlayerRef, hand: Hand, kind: u8, amount: i32) -> bool {
    let living = LivingRef::new(player.entity());
    let Some(Some(tool)) = living.with_hand_item(&*host, hand, |s| of(s.item())) else { return false };
    if tool.kind != kind {
        return false;
    }
    if player.is_creative(&*host) == Some(false) {
        let slot = if matches!(hand, Hand::Main) { EquipmentSlot::MainHand } else { EquipmentSlot::OffHand };
        wear(host, living, slot, amount.max(0) as u64);
    }
    true
}

/// GTUtility.formatNumber: grouped thousands, at most two decimals, no trailing zeros.
pub fn format(v: f64) -> String {
    let neg = v < 0.0;
    let r = (v.abs() * 100.0).round() / 100.0;
    let whole = r.trunc() as u64;
    let frac = ((r - r.trunc()) * 100.0).round() as u64;
    let digits = whole.to_string();
    let mut s = String::new();
    for (i, c) in digits.chars().enumerate() {
        if i > 0 && (digits.len() - i) % 3 == 0 {
            s.push(',');
        }
        s.push(c);
    }
    if frac > 0 {
        let f = format!("{frac:02}");
        s.push('.');
        s.push_str(f.trim_end_matches('0'));
    }
    if neg { format!("-{s}") } else { s }
}

struct ToolPart(u16);

impl ToolPart {
    fn tool(&self) -> &'static Tool {
        &TOOLS[self.0 as usize]
    }
}

#[mod_api::sunrise_part]
impl ItemPart for ToolPart {
    /// getContainerItem: one copy, damaged by getToolDamagePerContainerCraft; nothing when that breaks it
    /// (doesContainerItemLeaveCraftingGrid is false: the game puts it back in its cell).
    fn crafting_remainder(&self, _host: &dyn Host, event: &mut CraftingRemainderEvent<'_>) {
        let tool = self.tool();
        let max = max_of(tool, &event.stack);
        match damaged(max, damage_of(&event.stack), u64::from(tool.kind().craft)) {
            None => *event.remainder = None,
            Some(d) => {
                if let Some(mut s) = event.stack.project() {
                    let _ = s.set_count(1);
                    put(&mut s, d, max);
                    *event.remainder = Some(s);
                }
            }
        }
    }

    /// addAdditionalToolTips (the non-electric branch), after the tool's own line.
    fn tooltip(&self, _host: &dyn ClientHost, event: &mut TooltipEvent<'_, '_>) {
        let tool = self.tool();
        let white = 0xFFFF_FFFF;
        if let Some(tip) = tool.kind().tip {
            let _ = event.lines.push((Text::translate(tip, Vec::new()), 0xFFAA_AAAA));
        }
        let view = ItemStackView::from_stack(event.stack);
        let max = max_of(tool, &view);
        let left = max.saturating_sub(damage_of(&view));
        let lit = |s: String| Text::literal(s);
        let _ = event.lines.push((
            Text::translate("gregtech.tool.durability", vec![lit(format(left as f64)), lit(format(max as f64))]),
            white,
        ));
        let _ = event.lines.push((
            Text::translate("gregtech.tool.level", vec![Text::translate(tool.material, Vec::new()), lit(tool.level.to_string())]),
            white,
        ));
        let _ = event.lines.push((Text::translate("gregtech.tool.damage", vec![lit(format(f64::from(tool.damage)))]), white));
        let _ = event.lines.push((Text::translate("gregtech.tool.mine_speed", vec![lit(format(f64::from(tool.speed)))]), white));
    }

    /// The vanilla wear a hit asks for, in GT units: GT's own ([`damage_item`]).
    fn damage_item(&self, host: &mut dyn ServerHost, event: &mut DamageItemEvent<'_>) -> Flow {
        damage_item(host, event)
    }

    /// MetaGeneratedTool has subtypes, so 1.7.10's RecipeRepairItem never combines two of them.
    fn is_combine_repairable(&self, _context: &dyn LoopContext, event: &mut IsCombineRepairableEvent<'_>) {
        event.repairable = false;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn crafting_wears_and_breaks() {
        let hammer = TOOLS.iter().find(|t| t.id == "gregtech:bronze_hammer").expect("bronze hammer");
        // Bronze: durability 192 -> 19,200; a hammer costs 400 a craft: 48 crafts.
        assert_eq!(hammer.max, 19_200);
        assert_eq!(hammer.kind().craft, 400);
        assert_eq!(damaged(hammer.max, 0, 400), Some(400));
        assert_eq!(damaged(hammer.max, 18_400, 400), Some(18_800));
        assert_eq!(damaged(hammer.max, 18_800, 400), None);
        // Mining: stone (1.5) costs 75, dirt-like 0.5 costs 25, grass (0) costs 1.
        assert_eq!(block_wear(hammer, 1.5), 75);
        assert_eq!(block_wear(hammer, 0.0), 1);
    }

    #[test]
    fn long_durability_and_the_bar() {
        // Magmatter: durability 167,772,160 -> 16,777,216,000 GT units, over an int.
        let mm = TOOLS.iter().find(|t| t.id == "gregtech:magmatter_hammer").expect("magmatter hammer");
        assert_eq!(mm.max, 16_777_216_000);
        assert_eq!(damaged(mm.max, 16_777_215_800, 200), None);
        assert_eq!(damaged(mm.max, 0, 200), Some(200));
        // The bar: worn at all shows, whole never reads broken, half is half.
        assert_eq!(bar(0, mm.max), 0);
        assert_eq!(bar(200, mm.max), 1);
        assert_eq!(bar(mm.max - 1, mm.max), BAR_SCALE - 1);
        assert_eq!(bar(9_600, 19_200), 5_000);
        assert_eq!(format(16_777_216_000.0), "16,777,216,000");
    }

    #[test]
    fn numbers_read_like_gt() {
        assert_eq!(format(19_200.0), "19,200");
        assert_eq!(format(4.5), "4.5");
        assert_eq!(format(5.0), "5");
        assert_eq!(format(0.25), "0.25");
    }
}
