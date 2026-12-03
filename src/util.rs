//! Small helpers: typed compound reads and writes (Java's `getInteger`, `getString`... with their 0 defaults), item
//! keys by id (looked up once), directions and positions.

use mod_api::*;
use std::collections::HashMap;
use std::sync::OnceLock;

pub type Pos = [i32; 3];

pub fn java(s: &str) -> JavaString {
    JavaString::from(s)
}

/// NBTTagCompound.getInteger: 0 when absent or not a number.
pub fn get_i(c: &Compound, key: &str) -> i32 {
    match c.get(&java(key)) {
        Some(Tag::Int(v)) => *v,
        Some(Tag::Byte(v)) => i32::from(*v),
        Some(Tag::Short(v)) => i32::from(*v),
        Some(Tag::Long(v)) => *v as i32,
        _ => 0,
    }
}

pub fn set_i(c: &mut Compound, key: &str, value: i32) {
    c.insert(java(key), Tag::Int(value));
}

/// NBTTagCompound.getLong: 0 when absent or not a number.
pub fn get_l(c: &Compound, key: &str) -> i64 {
    match c.get(&java(key)) {
        Some(Tag::Long(v)) => *v,
        Some(Tag::Int(v)) => i64::from(*v),
        Some(Tag::Short(v)) => i64::from(*v),
        Some(Tag::Byte(v)) => i64::from(*v),
        _ => 0,
    }
}

pub fn has(c: &Compound, key: &str) -> bool {
    c.contains_key(&java(key))
}

pub fn get_s(c: &Compound, key: &str) -> String {
    match c.get(&java(key)) {
        Some(Tag::String(s)) => s.to_string().unwrap_or_default(),
        _ => String::new(),
    }
}

pub fn set_s(c: &mut Compound, key: &str, value: &str) {
    c.insert(java(key), Tag::String(java(value)));
}

pub fn get_c(c: &Compound, key: &str) -> Option<Compound> {
    match c.get(&java(key)) {
        Some(Tag::Compound(v)) => Some(v.clone()),
        _ => None,
    }
}

/// Item keys by id, read once (keys stay for the process).
fn item_ids(host: &dyn Host) -> &'static HashMap<String, ItemKey> {
    static IDS: OnceLock<HashMap<String, ItemKey>> = OnceLock::new();
    IDS.get_or_init(|| host.item_keys().into_iter().filter_map(|k| Some((k.id(host)?.to_owned(), k))).collect())
}

pub fn item_key(host: &dyn Host, id: &str) -> Option<ItemKey> {
    item_ids(host).get(id).copied()
}

/// A face's unit step.
pub fn step(face: &str) -> Pos {
    match face {
        "down" => [0, -1, 0],
        "up" => [0, 1, 0],
        "north" => [0, 0, -1],
        "south" => [0, 0, 1],
        "west" => [-1, 0, 0],
        _ => [1, 0, 0],
    }
}

pub fn direction(face: &str) -> Direction {
    match face {
        "down" => Direction::Down,
        "up" => Direction::Up,
        "north" => Direction::North,
        "south" => Direction::South,
        "west" => Direction::West,
        _ => Direction::East,
    }
}

pub fn opposite(face: &str) -> &'static str {
    match face {
        "down" => "up",
        "up" => "down",
        "north" => "south",
        "south" => "north",
        "west" => "east",
        _ => "west",
    }
}

pub fn add(a: Pos, b: Pos) -> Pos {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}

pub fn scale(a: Pos, k: i32) -> Pos {
    [a[0] * k, a[1] * k, a[2] * k]
}

pub fn bp(p: BlockPos) -> Pos {
    [p.x, p.y, p.z]
}

/// The horizontal face a placer looks away from (`getHorizontalDirection().getOpposite()`): a GT machine's front faces
/// the player who placed it.
pub fn facing_from_yaw(yaw: f32) -> &'static str {
    // Direction.fromYRot: floor(yaw / 90 + 0.5) & 3 -> south, west, north, east; the front is its opposite.
    let i = ((f64::from(yaw) / 90.0 + 0.5).floor() as i64).rem_euclid(4) as usize;
    ["north", "east", "south", "west"][i]
}

/// The face a placer looks away from in 3D (GT hatches face any side: `isFacingValid` is true).
pub fn facing_from_look(yaw: f32, pitch: f32) -> &'static str {
    if pitch > 45.0 {
        "up"
    } else if pitch < -45.0 {
        "down"
    } else {
        facing_from_yaw(yaw)
    }
}

/// The merged stack count `a` + `b` can make, or none when they don't stack (GTUtility.areStacksEqual).
pub fn same_kind(a: &ItemStack, b: &ItemStack) -> bool {
    a.item() == b.item() && a.components() == b.components()
}

/// `Dimension` -> the level key's id, the key the structure and machine tables use.
pub fn dim_id(d: LevelDimension) -> &'static str {
    d.key().id()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn placer_facing() {
        // Looking south (yaw 0) puts the front north, towards the player.
        assert_eq!(facing_from_yaw(0.0), "north");
        assert_eq!(facing_from_yaw(90.0), "east");
        assert_eq!(facing_from_yaw(180.0), "south");
        assert_eq!(facing_from_yaw(-90.0), "west");
        assert_eq!(facing_from_look(0.0, 80.0), "up");
    }
}
