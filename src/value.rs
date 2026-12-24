//! Runtime values: immutable-by-sharing, mutated in place when unshared.
use crate::hir::{Prog, Ty};
use std::collections::HashMap;
use std::hash::{BuildHasherDefault, Hash, Hasher};
use std::rc::Rc;

#[derive(Clone, Debug, Default)]
pub enum Val {
    #[default]
    Unit,
    Int(i64),
    Float(f64),
    Bool(bool),
    Str(Rc<Vec<u8>>),
    Arr(Rc<Vec<Val>>),
    Map(Rc<OMap>),
    Struct(Rc<Vec<Val>>),
    Enum(u32, Option<Rc<Vec<Val>>>),
    None,
    Some(Rc<Val>),
}

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub enum Key {
    I(i64),
    B(bool),
    S(Rc<Vec<u8>>),
}

#[derive(Default, Clone, Copy)]
pub struct FastHash(u64);
impl Hasher for FastHash {
    fn finish(&self) -> u64 {
        self.0 ^ (self.0 >> 29)
    }
    fn write(&mut self, b: &[u8]) {
        for c in b.chunks(8) {
            let mut w = [0u8; 8];
            w[..c.len()].copy_from_slice(c);
            self.write_u64(u64::from_le_bytes(w));
        }
    }
    fn write_u64(&mut self, x: u64) {
        self.0 = (self.0.rotate_left(5) ^ x).wrapping_mul(0x9e3779b97f4a7c15);
    }
    fn write_i64(&mut self, x: i64) {
        self.write_u64(x as u64)
    }
    fn write_usize(&mut self, x: usize) {
        self.write_u64(x as u64)
    }
}

/// Insertion-ordered hash map; removal leaves a gap that is compacted later.
#[derive(Clone, Debug, Default)]
pub struct OMap {
    idx: HashMap<Key, usize, BuildHasherDefault<FastHash>>,
    ents: Vec<Option<(Key, Val)>>,
}

impl OMap {
    pub fn len(&self) -> usize {
        self.idx.len()
    }
    pub fn get(&self, k: &Key) -> Option<&Val> {
        self.idx.get(k).map(|&i| &self.ents[i].as_ref().unwrap().1)
    }
    pub fn get_mut(&mut self, k: &Key) -> Option<&mut Val> {
        self.idx.get(k).map(|&i| &mut self.ents[i].as_mut().unwrap().1)
    }
    pub fn insert(&mut self, k: Key, v: Val) {
        if let Some(s) = self.get_mut(&k) {
            *s = v;
            return;
        }
        self.idx.insert(k.clone(), self.ents.len());
        self.ents.push(Some((k, v)));
    }
    pub fn remove(&mut self, k: &Key) {
        if let Some(i) = self.idx.remove(k) {
            self.ents[i] = None;
            if self.ents.len() > 16 && self.idx.len() * 2 < self.ents.len() {
                self.ents.retain(|e| e.is_some());
                for (i, e) in self.ents.iter().enumerate() {
                    *self.idx.get_mut(&e.as_ref().unwrap().0).unwrap() = i;
                }
            }
        }
    }
    pub fn iter(&self) -> impl Iterator<Item = (&Key, &Val)> {
        self.ents.iter().flatten().map(|e| (&e.0, &e.1))
    }
}

impl Key {
    pub fn of(v: &Val) -> Key {
        match v {
            Val::Int(i) => Key::I(*i),
            Val::Bool(b) => Key::B(*b),
            Val::Str(s) => Key::S(s.clone()),
            _ => unreachable!("map key"),
        }
    }
    pub fn val(&self) -> Val {
        match self {
            Key::I(i) => Val::Int(*i),
            Key::B(b) => Val::Bool(*b),
            Key::S(s) => Val::Str(s.clone()),
        }
    }
}

impl Val {
    pub fn str(s: impl Into<Vec<u8>>) -> Val {
        Val::Str(Rc::new(s.into()))
    }
    pub fn arr(v: Vec<Val>) -> Val {
        Val::Arr(Rc::new(v))
    }
    pub fn some(v: Val) -> Val {
        Val::Some(Rc::new(v))
    }
    pub fn opt(v: Option<Val>) -> Val {
        v.map_or(Val::None, Val::some)
    }
    pub fn int(&self) -> i64 {
        match self {
            Val::Int(i) => *i,
            _ => unreachable!("expected int, got {:?}", self),
        }
    }
    pub fn float(&self) -> f64 {
        match self {
            Val::Float(i) => *i,
            _ => unreachable!("expected float, got {:?}", self),
        }
    }
    pub fn bool(&self) -> bool {
        match self {
            Val::Bool(i) => *i,
            _ => unreachable!("expected bool, got {:?}", self),
        }
    }
    pub fn bytes(&self) -> &Rc<Vec<u8>> {
        match self {
            Val::Str(i) => i,
            _ => unreachable!("expected str, got {:?}", self),
        }
    }
    pub fn items(&self) -> &Rc<Vec<Val>> {
        match self {
            Val::Arr(i) | Val::Struct(i) => i,
            _ => unreachable!("expected array, got {:?}", self),
        }
    }
    /// Equality with a float comparison supplied by the caller.
    pub fn eq_by(&self, o: &Val, f: &dyn Fn(f64, f64) -> bool) -> bool {
        match (self, o) {
            (Val::Unit, Val::Unit) | (Val::None, Val::None) => true,
            (Val::Int(a), Val::Int(b)) => a == b,
            (Val::Float(a), Val::Float(b)) => f(*a, *b),
            (Val::Bool(a), Val::Bool(b)) => a == b,
            (Val::Str(a), Val::Str(b)) => a == b,
            (Val::Arr(a), Val::Arr(b)) | (Val::Struct(a), Val::Struct(b)) => {
                a.len() == b.len() && a.iter().zip(b.iter()).all(|(a, b)| a.eq_by(b, f))
            }
            (Val::Map(a), Val::Map(b)) => a.len() == b.len() && a.iter().all(|(k, v)| b.get(k).is_some_and(|w| v.eq_by(w, f))),
            (Val::Enum(a, x), Val::Enum(b, y)) => {
                a == b
                    && match (x, y) {
                        (Some(x), Some(y)) => x.iter().zip(y.iter()).all(|(a, b)| a.eq_by(b, f)),
                        _ => true,
                    }
            }
            (Val::Some(a), Val::Some(b)) => a.eq_by(b, f),
            _ => false,
        }
    }
    pub fn same(&self, o: &Val) -> bool {
        self.eq_by(o, &|a, b| a == b)
    }
}

/// Shortest decimal that reads back as the same float. `runtime.h` has the same algorithm.
pub fn fmt_float(x: f64) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf".into() } else { "-inf".into() };
    }
    let mut s = String::new();
    for p in 14..=16 {
        s = format!("{:.*e}", p, x);
        if s.parse::<f64>() == Ok(x) {
            break;
        }
    }
    let (m, e) = s.split_once('e').unwrap();
    let e: i32 = e.parse().unwrap();
    let neg = m.starts_with('-');
    let mut d: String = m.chars().filter(|c| c.is_ascii_digit()).collect();
    while d.len() > 1 && d.ends_with('0') {
        d.pop();
    }
    let mut o = String::new();
    if neg {
        o.push('-');
    }
    if (-5..16).contains(&e) {
        if e < 0 {
            o.push_str("0.");
            for _ in 0..(-e - 1) {
                o.push('0');
            }
            o.push_str(&d);
        } else {
            let k = e as usize + 1;
            while d.len() < k {
                d.push('0');
            }
            o.push_str(&d[..k]);
            o.push('.');
            o.push_str(if d.len() > k { &d[k..] } else { "0" });
        }
    } else {
        o.push_str(&d[..1]);
        if d.len() > 1 {
            o.push('.');
            o.push_str(&d[1..]);
        }
        o.push_str(&format!("e{}", e));
    }
    o
}

pub fn quote(s: &[u8], o: &mut Vec<u8>) {
    o.push(b'"');
    for &c in s {
        match c {
            b'"' => o.extend(b"\\\""),
            b'\\' => o.extend(b"\\\\"),
            b'\n' => o.extend(b"\\n"),
            b'\t' => o.extend(b"\\t"),
            b'\r' => o.extend(b"\\r"),
            0x20..=0x7e => o.push(c),
            c => o.extend(format!("\\x{:02x}", c).bytes()),
        }
    }
    o.push(b'"');
}

/// Source text for a value: what this prints can be pasted back into a program.
pub fn literal(p: &Prog, t: &Ty, v: &Val, o: &mut Vec<u8>) {
    match (t, v) {
        (_, Val::Unit) => o.extend(b"nothing"),
        (_, Val::Int(i)) => o.extend(i.to_string().bytes()),
        (_, Val::Float(i)) => o.extend(fmt_float(*i).bytes()),
        (_, Val::Bool(i)) => o.extend(i.to_string().bytes()),
        (_, Val::Str(s)) => quote(s, o),
        (Ty::Arr(t), Val::Arr(a)) => {
            o.push(b'[');
            for (i, x) in a.iter().enumerate() {
                if i > 0 {
                    o.extend(b", ");
                }
                literal(p, t, x, o);
            }
            o.push(b']');
        }
        (Ty::Map(kt, vt), Val::Map(m)) => {
            o.push(b'{');
            for (i, (k, x)) in m.iter().enumerate() {
                if i > 0 {
                    o.extend(b", ");
                }
                literal(p, kt, &k.val(), o);
                o.extend(b": ");
                literal(p, vt, x, o);
            }
            o.push(b'}');
        }
        (Ty::Struct(s), Val::Struct(f)) => {
            let s = &p.structs[*s];
            o.extend(s.name.bytes());
            o.extend(b" { ");
            for (i, (x, (n, t))) in f.iter().zip(&s.fields).enumerate() {
                if i > 0 {
                    o.extend(b", ");
                }
                o.extend(n.bytes());
                o.extend(b": ");
                literal(p, t, x, o);
            }
            o.extend(b" }");
        }
        (Ty::Enum(e), Val::Enum(tag, f)) => {
            let (n, tys) = &p.enums[*e].variants[*tag as usize];
            o.extend(n.bytes());
            if let Some(f) = f {
                o.push(b'(');
                for (i, (x, t)) in f.iter().zip(tys).enumerate() {
                    if i > 0 {
                        o.extend(b", ");
                    }
                    literal(p, t, x, o);
                }
                o.push(b')');
            }
        }
        (_, Val::None) => o.extend(b"none"),
        (Ty::Opt(t), Val::Some(x)) => {
            o.extend(b"some(");
            literal(p, t, x, o);
            o.push(b')');
        }
        _ => o.extend(b"?"),
    }
}

pub fn lit(p: &Prog, t: &Ty, v: &Val) -> String {
    let mut o = vec![];
    literal(p, t, v, &mut o);
    String::from_utf8_lossy(&o).into_owned()
}

/// What `to_str` and `print` produce: strings raw, everything else as a literal.
pub fn display(p: &Prog, t: &Ty, v: &Val, o: &mut Vec<u8>) {
    match v {
        Val::Str(s) => o.extend(s.iter()),
        _ => literal(p, t, v, o),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn floats() {
        for (x, s) in [
            (0.0, "0.0"),
            (1.0, "1.0"),
            (-2.5, "-2.5"),
            (0.1, "0.1"),
            (0.1 + 0.2, "0.30000000000000004"),
            (1e15, "1000000000000000.0"),
            (1e16, "1e16"),
            (1.5e300, "1.5e300"),
            (1e-5, "0.00001"),
            (1.25e-7, "1.25e-7"),
            (123456.789, "123456.789"),
        ] {
            assert_eq!(fmt_float(x), s);
            assert_eq!(s.parse::<f64>().unwrap(), x);
        }
    }
}
