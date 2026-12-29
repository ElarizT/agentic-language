//! Runtime values: immutable-by-sharing, mutated in place when unshared.
use crate::hir::{Prog, Ty};
use std::cell::{Cell, RefCell};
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
    Str(Rc<Text>),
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
    S(Rc<Text>),
}

/// Text: bytes, normally UTF-8. Positions count characters, that is Unicode code points. A
/// byte that is not part of UTF-8 is a character of its own, with the code 0xdc00 + byte.
#[derive(Default)]
pub struct Text {
    b: Vec<u8>,
    /// So many of the first bytes are known to be ASCII: there, positions are offsets.
    plain: Cell<usize>,
    /// Where characters begin in a long text that is not all ASCII.
    marks: Cell<Option<Box<Marks>>>,
}

#[derive(Default)]
struct Marks {
    /// The offset of every 64th character.
    at: Vec<usize>,
    /// Position and offset where the part that was looked at ends.
    end: (usize, usize),
    /// The last place that was asked for.
    last: (usize, usize),
}

const STEP: usize = 64;

/// The code of the character that begins here, and how many bytes it takes.
pub fn decode(b: &[u8]) -> (u32, usize) {
    let c = b[0] as u32;
    let next = |i: usize| b.get(i).filter(|x| **x & 0xc0 == 0x80).map(|x| (x & 0x3f) as u32);
    let r = match c {
        0..=0x7f => return (c, 1),
        0xc2..=0xdf => next(1).map(|x| ((c & 0x1f) << 6 | x, 2)),
        0xe0..=0xef => next(1).zip(next(2)).map(|(x, y)| ((c & 0xf) << 12 | x << 6 | y, 3)),
        0xf0..=0xf4 => next(1).zip(next(2)).zip(next(3)).map(|((x, y), z)| ((c & 7) << 18 | x << 12 | y << 6 | z, 4)),
        _ => None,
    };
    // Not longer than needed, and no half of a surrogate pair.
    r.filter(|r| r.0 >= [0x80, 0x800, 0x10000][r.1 - 2] && char::from_u32(r.0).is_some()).unwrap_or((0xdc00 + c, 1))
}

/// The character with this code.
pub fn encode(c: i64) -> Option<Vec<u8>> {
    match u32::try_from(c).ok()? {
        c @ 0xdc80..=0xdcff => Some(vec![(c - 0xdc00) as u8]),
        c => char::from_u32(c).map(|c| c.to_string().into_bytes()),
    }
}

/// The characters, each as its bytes.
pub fn chars(b: &[u8]) -> impl Iterator<Item = &[u8]> {
    let mut at = 0;
    std::iter::from_fn(move || {
        let rest = b.get(at..).filter(|r| !r.is_empty())?;
        let n = decode(rest).1;
        at += n;
        Some(&rest[..n])
    })
}

/// The code of the one character that this text consists of.
pub fn single(b: &[u8]) -> Option<u32> {
    if b.is_empty() {
        return None;
    }
    Some(decode(b)).filter(|c| c.1 == b.len()).map(|c| c.0)
}

/// Goes on from character `k` at offset `at` while `go(k, offset of the next one)`.
fn walk(b: &[u8], (mut k, mut at): (usize, usize), go: impl Fn(usize, usize) -> bool) -> (usize, usize) {
    while at < b.len() {
        let next = at + decode(&b[at..]).1;
        if !go(k, next) {
            break;
        }
        at = next;
        k += 1;
    }
    (k, at)
}

impl From<Vec<u8>> for Text {
    fn from(b: Vec<u8>) -> Text {
        Text { b, ..Text::default() }
    }
}
impl Clone for Text {
    fn clone(&self) -> Text {
        Text { b: self.b.clone(), plain: self.plain.clone(), marks: Cell::default() }
    }
}
impl std::fmt::Debug for Text {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        write!(f, "{:?}", String::from_utf8_lossy(&self.b))
    }
}
impl std::ops::Deref for Text {
    type Target = Vec<u8>;
    fn deref(&self) -> &Vec<u8> {
        &self.b
    }
}
impl PartialEq for Text {
    fn eq(&self, o: &Text) -> bool {
        self.b == o.b
    }
}
impl Eq for Text {}
impl PartialOrd for Text {
    fn partial_cmp(&self, o: &Text) -> Option<std::cmp::Ordering> {
        Some(self.cmp(o))
    }
}
impl Ord for Text {
    fn cmp(&self, o: &Text) -> std::cmp::Ordering {
        self.b.cmp(&o.b)
    }
}
impl Hash for Text {
    fn hash<H: Hasher>(&self, h: &mut H) {
        self.b.hash(h)
    }
}

impl Text {
    fn ascii(&self) -> bool {
        let rest = &self.b[self.plain.get()..];
        let n = if rest.is_ascii() { rest.len() } else { rest.iter().position(|c| *c >= 0x80).unwrap() };
        self.plain.set(self.plain.get() + n);
        n == rest.len()
    }
    fn marks<R>(&self, f: impl FnOnce(&mut Marks) -> R) -> R {
        let mut m = self.marks.take().unwrap_or_default();
        while m.end.1 < self.b.len() {
            if m.end.0 / STEP == m.at.len() {
                m.at.push(m.end.1);
            }
            let to = (m.end.0 / STEP + 1) * STEP;
            m.end = walk(&self.b, m.end, |k, _| k < to);
        }
        let r = f(&mut m);
        self.marks.set(Some(m));
        r
    }
    /// How many characters.
    pub fn count(&self) -> usize {
        match self.b.len() {
            n if self.ascii() => n,
            0..=STEP => walk(&self.b, (0, 0), |_, _| true).0,
            _ => self.marks(|m| m.end.0),
        }
    }
    /// The last known place that is not past the one we look for.
    fn seek(&self, mark: impl Fn(&Marks) -> usize, past: impl Fn((usize, usize)) -> bool, go: impl Fn(usize, usize) -> bool) -> (usize, usize) {
        if self.b.len() <= STEP {
            return walk(&self.b, (0, 0), go);
        }
        self.marks(|m| {
            let i = mark(m).min(m.at.len() - 1);
            let from = (i * STEP, m.at[i]);
            m.last = walk(&self.b, if m.last > from && !past(m.last) { m.last } else { from }, go);
            m.last
        })
    }
    /// Where the character at position `i <= count()` begins.
    pub fn offset(&self, i: usize) -> usize {
        if self.ascii() {
            return i;
        }
        self.seek(|_| i / STEP, |l| l.0 > i, |k, _| k < i).1
    }
    /// The position of the character that the byte at `to` belongs to.
    pub fn position(&self, to: usize) -> usize {
        if self.ascii() {
            return to;
        }
        self.seek(|m| m.at.partition_point(|a| *a <= to) - 1, |l| l.1 > to, |_, next| next <= to).0
    }
    /// The code of the character at position `i < count()`.
    pub fn code(&self, i: usize) -> u32 {
        decode(&self.b[self.offset(i)..]).0
    }
    /// The characters from `lo` to `hi <= count()`.
    pub fn part(&self, lo: usize, hi: usize) -> Text {
        self.b[self.offset(lo)..self.offset(hi)].to_vec().into()
    }
    /// Back to the first `n` bytes.
    pub fn truncate(&mut self, n: usize) {
        self.b.truncate(n);
        self.plain.set(self.plain.get().min(n));
        self.marks.set(None);
    }
    pub fn append(&mut self, o: &[u8]) {
        if o.first().is_some_and(|c| c & 0xc0 == 0x80) {
            if let Some(m) = self.marks.get_mut() {
                // It may complete the last bytes, three at most, that were not a character yet.
                let i = m.end.0.saturating_sub(4) / STEP;
                m.at.truncate(i + 1);
                m.end = (i * STEP, m.at[i]);
                m.last = (0, 0);
            }
        }
        self.b.extend_from_slice(o);
    }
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
#[derive(Debug, Default)]
pub struct OMap {
    idx: HashMap<Key, usize, BuildHasherDefault<FastHash>>,
    ents: Vec<Option<(Key, Val)>>,
    /// How many attempts may have to put it back. Then changes are made in place, and `log` holds
    /// what was there before them.
    kept: Cell<u32>,
    log: Vec<(usize, Option<(Key, Val)>)>,
}

impl Clone for OMap {
    fn clone(&self) -> OMap {
        OMap { idx: self.idx.clone(), ents: self.ents.clone(), ..OMap::default() }
    }
}

thread_local! {
    /// Maps that an attempt keeps although its variable has gone on with a copy or another map.
    static LEFT: RefCell<Vec<Rc<OMap>>> = const { RefCell::new(vec![]) };
}

/// A map as it was when an attempt began.
pub enum Kept {
    /// Others have it too, so a change copies it anyway. It gets no mark, as a trap would leave
    /// that behind.
    Shared(Rc<OMap>),
    /// Which one it was, and how long its log was.
    Log(*const OMap, usize),
}

impl Kept {
    pub fn new(m: &Rc<OMap>, shared: bool) -> Kept {
        if shared || Rc::strong_count(m) > 1 {
            return Kept::Shared(m.clone());
        }
        m.kept.set(m.kept.get() + 1);
        Kept::Log(Rc::as_ptr(m), m.log.len())
    }
    /// The attempt is over. If it has failed, `m` becomes the map as it was.
    pub fn end(self, m: &mut Rc<OMap>, failed: bool) {
        let (at, mark) = match self {
            Kept::Shared(old) => return if failed { *m = old },
            Kept::Log(at, mark) => (at, mark),
        };
        let here = |x: &Rc<OMap>| Rc::as_ptr(x) == at;
        let mut was = if here(m) { m.clone() } else { LEFT.with(|l| l.borrow().iter().find(|x| here(x)).cloned()).expect("it was left") };
        was.kept.set(was.kept.get() - 1);
        let last = was.kept.get() == 0;
        if last || failed {
            LEFT.with(|l| l.borrow_mut().retain(|x| !here(x)));
        }
        if !failed {
            if here(m) && last {
                drop(was);
                if let Some(m) = Rc::get_mut(m) {
                    m.log.clear();
                    m.tidy();
                }
            }
            return;
        }
        *m = Rc::default();
        if Rc::strong_count(&was) > 1 {
            // Somebody else has it too, as it is now.
            let new = OMap { log: was.log.clone(), ..OMap::clone(&was) };
            let old = std::mem::replace(&mut was, Rc::new(new));
            if !last {
                LEFT.with(|l| l.borrow_mut().push(old));
            }
        }
        let now = Rc::get_mut(&mut was).unwrap();
        now.undo(mark);
        if last {
            now.log.clear();
        }
        *m = was;
    }
}

impl OMap {
    /// The map to change it: a copy if others have it too, or if its log gets longer than one.
    pub fn own(m: &mut Rc<OMap>) -> &mut OMap {
        if Rc::strong_count(m) > 1 || m.log.len() > m.ents.len() / 2 + 8 {
            let new = Rc::new(OMap::clone(m));
            let old = std::mem::replace(m, new);
            if old.kept.get() > 0 {
                LEFT.with(|l| l.borrow_mut().push(old));
            }
        }
        Rc::get_mut(m).unwrap()
    }
    /// Another value takes the place of this one. An attempt may have to put it back.
    pub fn leave(old: &Val) {
        if let Val::Map(m) = old {
            if m.kept.get() > 0 {
                LEFT.with(|l| l.borrow_mut().push(m.clone()));
            }
        }
    }
    /// The last run may have trapped inside an attempt; nothing will be put back.
    pub fn forget() {
        LEFT.with(|l| l.borrow_mut().clear());
    }
    /// Is every entry found where it is?
    #[cfg(debug_assertions)]
    pub fn sound(&self) -> bool {
        self.ents.iter().flatten().count() == self.idx.len() && self.ents.iter().enumerate().all(|(i, e)| e.as_ref().is_none_or(|e| self.idx.get(&e.0) == Some(&i)))
    }
    fn note(&mut self, i: usize) {
        if self.kept.get() > 0 {
            self.log.push((i, self.ents.get(i).cloned().flatten()));
        }
    }
    fn undo(&mut self, mark: usize) {
        while self.log.len() > mark {
            let (i, was) = self.log.pop().unwrap();
            if let Some((k, _)) = &was {
                self.idx.insert(k.clone(), i);
                self.ents[i] = was;
            } else {
                let (k, _) = self.ents.pop().unwrap().unwrap();
                self.idx.remove(&k);
            }
        }
    }
    pub fn len(&self) -> usize {
        self.idx.len()
    }
    pub fn get(&self, k: &Key) -> Option<&Val> {
        self.idx.get(k).map(|&i| &self.ents[i].as_ref().unwrap().1)
    }
    pub fn get_mut(&mut self, k: &Key) -> Option<&mut Val> {
        let i = *self.idx.get(k)?;
        self.note(i);
        Some(&mut self.ents[i].as_mut().unwrap().1)
    }
    pub fn insert(&mut self, k: Key, v: Val) {
        if let Some(s) = self.get_mut(&k) {
            *s = v;
            return;
        }
        self.note(self.ents.len());
        self.idx.insert(k.clone(), self.ents.len());
        self.ents.push(Some((k, v)));
    }
    pub fn remove(&mut self, k: &Key) {
        if let Some(i) = self.idx.remove(k) {
            self.note(i);
            self.ents[i] = None;
            self.tidy();
        }
    }
    /// Close the gaps, if there are many. The log knows entries by their place, so not while there is one.
    fn tidy(&mut self) {
        if self.ents.len() > 16 && self.idx.len() * 2 < self.ents.len() && self.kept.get() == 0 {
            self.ents.retain(|e| e.is_some());
            for (i, e) in self.ents.iter().enumerate() {
                *self.idx.get_mut(&e.as_ref().unwrap().0).unwrap() = i;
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
        Val::Str(Rc::new(Text::from(s.into())))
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
    pub fn text(&self) -> &Rc<Text> {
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
    /// Tells values apart, also those that `same` can't compare.
    pub fn print(&self, h: &mut FastHash) {
        let mut all = |tag: u64, x: &[Val]| {
            h.write_u64(tag << 32 | x.len() as u64);
            x.iter().for_each(|v| v.print(h));
        };
        match self {
            Val::Unit | Val::None => h.write_u64(1),
            Val::Int(i) => h.write_i64(*i),
            Val::Float(x) => h.write_u64(x.to_bits()),
            Val::Bool(b) => h.write_u64(2 + *b as u64),
            Val::Str(s) => s.hash(h),
            Val::Arr(x) | Val::Struct(x) | Val::Enum(0, Some(x)) => all(1, x),
            Val::Enum(t, x) => all(2 + *t as u64, x.as_ref().map_or(&[], |x| x)),
            Val::Some(x) => all(0, std::slice::from_ref(x)),
            Val::Map(m) => m.iter().for_each(|(k, v)| {
                k.hash(h);
                v.print(h);
            }),
        }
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

/// Can it be told from other characters by looking at it? `oopsie.h` has the same list.
fn visible(c: u32) -> bool {
    match c {
        0x20..=0x7e => true,
        0..=0xa0 | 0xad | 0x300..=0x36f | 0x2000..=0x200f | 0x2028..=0x202f | 0x205f..=0x206f | 0x20d0..=0x20ff | 0x3000 => false,
        0xd800..=0xf8ff | 0xfe00..=0xfe0f | 0xfeff | 0xfff0..=0xffff => false,
        c => c < 0xe0000,
    }
}

pub fn quote(s: &[u8], o: &mut Vec<u8>) {
    o.push(b'"');
    for b in chars(s) {
        let c = decode(b).0;
        match b {
            b"\"" => o.extend(b"\\\""),
            b"\\" => o.extend(b"\\\\"),
            b"\n" => o.extend(b"\\n"),
            b"\t" => o.extend(b"\\t"),
            b"\r" => o.extend(b"\\r"),
            _ if visible(c) => o.extend(b),
            [b] => o.extend(format!("\\x{:02x}", b).bytes()),
            _ => o.extend(format!("\\u{{{:x}}}", c).bytes()),
        }
    }
    o.push(b'"');
}

pub fn literal(p: &Prog, t: &Ty, v: &Val, o: &mut Vec<u8>) {
    match (t, v) {
        (Ty::Unit | Ty::Err, Val::Unit) => o.extend(b"nothing"),
        // Something that is gone, see `adapt`.
        (_, Val::Unit) => o.push(b'?'),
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

    /// Positions found by way of marks, also after appending, agree with a plain walk.
    #[test]
    fn positions() {
        let bits: [&[u8]; 12] = [b"a", b"zo", "é".as_bytes(), "→".as_bytes(), "😀".as_bytes(), b"\xc3", b"\xa9", b"\xe2\x82", b"\xac", b"\xf0\x9f", b"\xff", b"\xed\xa0\x80"];
        let mut r = crate::verify::Rng::new(1);
        for round in 0..6000 {
            let mut t = Text::default();
            let (some, long) = (1 + r.below(bits.len()), [2, 6, 90][round % 3]);
            for _ in 0..1 + r.below(4) {
                for _ in 0..r.below(long) {
                    t.append(bits[r.below(some)]);
                    if r.below(4) == 0 {
                        t.count();
                    }
                }
                let mut starts = vec![0];
                chars(&t).for_each(|c| starts.push(starts.last().unwrap() + c.len()));
                let n = starts.len() - 1;
                for _ in 0..r.below(8) {
                    let i = r.below(n + 1);
                    assert_eq!(t.offset(i), starts[i], "{:?} at {}", t, i);
                    if i < n {
                        let b = starts[i] + r.below(starts[i + 1] - starts[i]);
                        assert_eq!(t.position(b), i, "{:?} at {}", t, b);
                        assert_eq!(encode(t.code(i) as i64).unwrap(), &t[starts[i]..starts[i + 1]]);
                    }
                }
                assert_eq!(t.count(), n, "{:?}", t);
                if let Ok(s) = std::str::from_utf8(&t) {
                    assert_eq!(n, s.chars().count());
                }
                let (lo, hi) = (r.below(n + 1), r.below(n + 1));
                if lo <= hi {
                    assert_eq!(t.part(lo, hi)[..], t[starts[lo]..starts[hi]]);
                }
            }
        }
        for c in [-1, 0xd800, 0xdc00, 0xdc7f, 0xdd00, 0x110000] {
            assert_eq!(encode(c), None);
        }
    }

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
