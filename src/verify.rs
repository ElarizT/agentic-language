//! Evidence: running examples, searching for inputs that break a contract, and
//! comparing two versions of a function on the same inputs. Fully deterministic.
use crate::check::{visit, visit_e, V};
use crate::hir::*;
use crate::interp::{order, Rival, Stop, Trap, Vm};
use crate::json::{obj, J};
use crate::prove::Dead;
use crate::project::{analyze, Loaded};
use crate::value::{chars, encode, lit, Key, OMap, Val};
use crate::world::{Req, Virtual};
use std::collections::HashMap;
use std::rc::Rc;

pub struct Rng(u64);

impl Rng {
    pub fn new(s: u64) -> Rng {
        Rng(s)
    }
    pub fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9e3779b97f4a7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z ^ (z >> 31)
    }
    pub fn below(&mut self, n: usize) -> usize {
        (self.next() % n.max(1) as u64) as usize
    }
    fn range(&mut self, lo: i64, hi: i64) -> i64 {
        lo.wrapping_add((self.next() % (hi.wrapping_sub(lo) as u64 + 1)) as i64)
    }
    fn chance(&mut self, one_in: usize) -> bool {
        self.below(one_in) == 0
    }
}

/// Constants that appear in the code: inputs near them reach special cases.
#[derive(Clone, Default)]
pub struct Pool {
    ints: Vec<i64>,
    floats: Vec<f64>,
    strs: Vec<Vec<u8>>,
    /// Characters the code compares with, and their neighbours.
    chars: Vec<Vec<u8>>,
}

impl Pool {
    pub fn mine(&mut self, p: &Prog, f: usize) {
        for g in p.reach(f) {
            let h = &p.fns[g];
            let mut see = |v: V| match v {
                V::Int(i) if !self.ints.contains(&i) => self.ints.push(i),
                V::Float(i) if !self.floats.contains(&i) => self.floats.push(i),
                V::Str(s) if s.len() < 200 && !self.strs.contains(s) => self.strs.push(s.to_vec()),
                _ => {}
            };
            visit(&h.body, &mut see);
            h.pre.iter().chain(&h.post).for_each(|e| visit_e(&e.0, &mut see));
            if g == f {
                for x in &h.ex {
                    visit(&x.setup, &mut see);
                    visit_e(&x.cond, &mut see);
                }
            }
        }
        let near = self.ints.iter().flat_map(|&i| [i.wrapping_sub(1), i, i.wrapping_add(1)]).filter(|i| *i < 0x3000).filter_map(encode);
        self.chars = near.chain(self.strs.iter().flat_map(|s| chars(s)).map(|c| c.to_vec())).collect();
        self.chars.sort();
        self.chars.dedup();
    }
    fn texts(&self) -> Rc<Vec<Vec<u8>>> {
        let mut t: Vec<Vec<u8>> = ["", "1\n2\n3\n", "a,b\n1,2\n", "hello world\nfoo bar foo\n", "zoé 1\nümit 22\n", "{\"a\": [1, 2.5, null]}", "k=v\nx = 10\n", "no newline"]
            .iter()
            .map(|s| s.as_bytes().to_vec())
            .collect();
        t.extend(self.strs.iter().cloned());
        Rc::new(t)
    }
}

struct Gen<'a> {
    p: &'a Prog,
    r: Rng,
    pool: &'a Pool,
    /// Values made for this case, reused so that arguments relate to each other.
    recent: Vec<(Ty, Val)>,
}

impl Gen<'_> {
    fn int(&mut self, size: i64) -> i64 {
        match self.r.below(40) {
            0..=7 if !self.pool.ints.is_empty() => {
                let i = self.r.below(self.pool.ints.len());
                self.pool.ints[i].wrapping_add(self.r.range(-1, 1))
            }
            0..=17 => self.r.range(0, 4),
            18..=28 => self.r.range(-size, size),
            29..=37 => self.r.range(0, size),
            38 => self.r.range(-1000, 1000),
            _ => [i64::MAX, i64::MIN, 1 << 31, -(1 << 31), 255, 256, 1 << 53][self.r.below(7)],
        }
    }
    fn char(&mut self) -> Vec<u8> {
        if self.pool.chars.is_empty() {
            return vec![self.r.range(32, 126) as u8];
        }
        self.pool.chars[self.r.below(self.pool.chars.len())].clone()
    }
    /// A count that a number in the code may be the limit of.
    fn count(&mut self, most: i64) -> Option<usize> {
        let near: Vec<i64> = self.pool.ints.iter().copied().filter(|&i| 1 < i && i < most).collect();
        if near.is_empty() {
            return None;
        }
        Some((near[self.r.below(near.len())] + self.r.range(-1, 2)) as usize)
    }
    fn str(&mut self, size: i64) -> Vec<u8> {
        let n = self.r.range(0, size) as usize;
        match self.r.below(17) {
            // Runs of one character, as long as a limit in the code.
            15..=16 => {
                let mut o = vec![];
                for _ in 0..1 + self.r.below(3) {
                    let n = if self.r.chance(3) { None } else { self.count(300) }.unwrap_or(n);
                    let c = if self.r.chance(2) { b"a".to_vec() } else { self.char() };
                    o.extend(c.repeat(n));
                }
                o
            }
            12..=14 if !self.pool.chars.is_empty() => (0..n).flat_map(|_| self.char()).collect(),
            0..=2 if !self.pool.strs.is_empty() => {
                let i = self.r.below(self.pool.strs.len());
                self.pool.strs[i].clone()
            }
            3 if !self.pool.strs.is_empty() => {
                let mut o = vec![];
                for _ in 0..1 + self.r.below(4) {
                    if self.r.chance(2) {
                        let i = self.r.below(self.pool.strs.len());
                        o.extend(&self.pool.strs[i]);
                    } else {
                        o.extend(self.r.range(0, 99).to_string().bytes());
                    }
                }
                o
            }
            4 => self.int(size).to_string().into_bytes(),
            5 => (0..n).map(|_| b" ,.-_=:;/\n\t()[]{}\"'#"[self.r.below(20)]).collect(),
            6 => (0..n).map(|_| self.r.range(32, 126) as u8).collect(),
            // Characters of one to four bytes, at times cut in the middle.
            7 => {
                let mut o: Vec<u8> = (0..n).flat_map(|_| ["a", "z", "0", "é", "ü", "ñ", "→", "😀"][self.r.below(8)].bytes()).collect();
                if self.r.chance(4) {
                    o.pop();
                }
                o
            }
            8..=9 => (0..n).map(|_| b"ab "[self.r.below(3)]).collect(),
            _ => (0..n).map(|_| b"abcXYZ019"[self.r.below(9)]).collect(),
        }
    }
    fn val(&mut self, t: &Ty, size: i64, depth: u32) -> Val {
        if self.r.chance(6) {
            let same: Vec<usize> = (0..self.recent.len()).filter(|&i| self.recent[i].0 == *t).collect();
            if !same.is_empty() {
                return self.recent[same[self.r.below(same.len())]].1.clone();
            }
        }
        let v = match t {
            Ty::Int => Val::Int(self.int(size)),
            Ty::Bool => Val::Bool(self.r.chance(2)),
            Ty::Float => Val::Float(match self.r.below(8) {
                0 if !self.pool.floats.is_empty() => self.pool.floats[self.r.below(self.pool.floats.len())],
                1..=3 => self.r.range(-size, size) as f64,
                4 => 0.0,
                5 => self.r.range(-1_000_000, 1_000_000) as f64 / 1000.0,
                _ => self.r.range(0, 1000) as f64 / 100.0,
            }),
            Ty::Str => Val::str(self.str(size)),
            Ty::Arr(e) => {
                let n = if depth > 3 { 0 } else { self.r.range(0, if depth == 0 { size } else { size.min(6) }) };
                let mut a: Vec<Val> = (0..n).map(|_| self.val(e, size, depth + 1)).collect();
                if depth == 0 && !a.is_empty() && self.r.chance(12) {
                    // As many as a limit in the code, with many equal ones.
                    let want = self.count(100).unwrap_or(0);
                    while a.len() < want {
                        a.push(a[self.r.below(a.len().min(3))].clone());
                    }
                }
                if **e == Ty::Int && self.r.chance(4) {
                    // Totals that go to the edge and back: the order of adding decides which overflow.
                    a.truncate(8);
                    a.iter_mut().for_each(|x| *x = Val::Int(self.r.range(-1, 1)));
                    if !a.is_empty() {
                        let i = self.r.below(a.len());
                        a[i] = Val::Int([i64::MAX, i64::MIN][self.r.below(2)]);
                    }
                }
                if matches!(**e, Ty::Int | Ty::Float | Ty::Str) && self.r.chance(4) {
                    a.sort_by(order);
                }
                Val::arr(a)
            }
            Ty::Map(k, v) => {
                let n = if depth > 3 { 0 } else { self.r.range(0, size.min(8)) };
                let mut m = OMap::default();
                for _ in 0..n {
                    let k = Key::of(&self.val(k, size, depth + 1));
                    m.insert(k, self.val(v, size, depth + 1));
                }
                Val::Map(Rc::new(m))
            }
            Ty::Opt(e) => {
                if depth > 5 || self.r.chance(3) {
                    Val::None
                } else {
                    Val::some(self.val(e, size, depth + 1))
                }
            }
            Ty::Struct(s) => {
                let p = self.p;
                Val::Struct(Rc::new(p.structs[*s].fields.iter().map(|f| self.val(&f.1, size, depth + 1)).collect()))
            }
            Ty::Enum(e) => {
                let p = self.p;
                let vs = &p.enums[*e].variants;
                let mut t = self.r.below(vs.len());
                // Deep values settle on the variant that recurses least.
                if depth > 3 {
                    t = (0..vs.len()).min_by_key(|&i| vs[i].1.iter().filter(|t| !matches!(t, Ty::Int | Ty::Float | Ty::Bool | Ty::Str)).count()).unwrap();
                }
                let xs: Vec<Val> = vs[t].1.iter().map(|t| self.val(t, size, depth + 1)).collect();
                Val::Enum(t as u32, if xs.is_empty() { None } else { Some(Rc::new(xs)) })
            }
            Ty::Unit | Ty::Err => Val::Unit,
        };
        if self.recent.len() < 40 {
            self.recent.push((t.clone(), v.clone()));
        }
        v
    }
    /// A value whose size is about `n`, for measuring growth.
    fn big(&mut self, t: &Ty, n: i64) -> Val {
        match t {
            Ty::Int => Val::Int(n),
            Ty::Str => Val::str((0..n).map(|_| b"abcde fgh 0123,"[self.r.below(15)]).collect::<Vec<u8>>()),
            Ty::Arr(e) => Val::arr(
                (0..n)
                    .map(|_| match **e {
                        Ty::Int => Val::Int(self.r.range(0, n * 2)),
                        _ => self.val(e, 8, 1),
                    })
                    .collect(),
            ),
            Ty::Map(k, v) => {
                let mut m = OMap::default();
                for i in 0..n {
                    let k = match **k {
                        Ty::Int => Key::I(i),
                        Ty::Str => Key::S(Rc::new(format!("k{}", i).into_bytes().into())),
                        _ => Key::B(i % 2 == 0),
                    };
                    m.insert(k, self.val(v, 8, 1));
                }
                Val::Map(Rc::new(m))
            }
            t => self.val(t, 8, 1),
        }
    }
    fn mutate(&mut self, t: &Ty, v: &Val, size: i64) -> Val {
        if self.r.chance(8) {
            return self.val(t, size, 1);
        }
        match (t, v) {
            (Ty::Int, Val::Int(i)) => Val::Int(match self.r.below(5) {
                0 => i.wrapping_add(1),
                1 => i.wrapping_sub(1),
                2 => i / 2,
                3 => i.wrapping_neg(),
                _ => self.int(size),
            }),
            (Ty::Str, Val::Str(s)) => {
                let mut s: Vec<Vec<u8>> = chars(s).map(|c| c.to_vec()).collect();
                let i = self.r.below(s.len().max(1));
                match self.r.below(5) {
                    0 if !s.is_empty() => {
                        s.remove(i);
                    }
                    1 if !s.is_empty() => s[i] = self.char(),
                    2 => s.insert(i, self.str(4)),
                    3 if !s.is_empty() => s.truncate(i),
                    _ => {
                        s.extend(s.clone());
                        s.truncate(400);
                    }
                }
                Val::str(s.concat())
            }
            (Ty::Arr(e), Val::Arr(a)) => {
                let mut a = a.to_vec();
                let i = self.r.below(a.len().max(1));
                match self.r.below(5) {
                    0 if !a.is_empty() => {
                        a.remove(i);
                    }
                    1 | 2 if !a.is_empty() => a[i] = self.mutate(e, &a[i].clone(), size),
                    3 if !a.is_empty() => {
                        let x = a[i].clone();
                        a.push(x);
                    }
                    _ => {
                        let x = self.val(e, size, 1);
                        a.insert(i.min(a.len()), x);
                    }
                }
                Val::arr(a)
            }
            (Ty::Struct(s), Val::Struct(f)) => {
                let mut f = f.to_vec();
                if !f.is_empty() {
                    let i = self.r.below(f.len());
                    let p = self.p;
                    f[i] = self.mutate(&p.structs[*s].fields[i].1, &f[i].clone(), size);
                }
                Val::Struct(Rc::new(f))
            }
            (Ty::Enum(e), Val::Enum(t, Some(xs))) => {
                let mut f = xs.to_vec();
                let i = self.r.below(f.len());
                let p = self.p;
                f[i] = self.mutate(&p.enums[*e].variants[*t as usize].1[i], &f[i].clone(), size);
                Val::Enum(*t, Some(Rc::new(f)))
            }
            (Ty::Opt(e), Val::Some(x)) => Val::some(self.mutate(e, x, size)),
            _ => self.val(t, size, 1),
        }
    }
}

/// Smaller values to try in place of `v`, most aggressive first.
fn smaller(p: &Prog, t: &Ty, v: &Val, out: &mut Vec<Val>) {
    match (t, v) {
        (Ty::Int, Val::Int(i)) if *i != 0 => {
            out.push(Val::Int(0));
            if i.unsigned_abs() > 1 {
                out.push(Val::Int(i / 2));
                if *i == i64::MIN {
                    return;
                }
                if *i < 0 {
                    out.push(Val::Int(-i));
                }
                out.push(Val::Int(i - i.signum()));
            } else if *i < 0 {
                out.push(Val::Int(1));
            }
        }
        (Ty::Float, Val::Float(x)) if *x != 0.0 => {
            out.push(Val::Float(0.0));
            out.push(Val::Float(1.0));
            if x.trunc() != *x {
                out.push(Val::Float(x.trunc()));
            } else if x.abs() > 1.0 {
                out.push(Val::Float((x / 2.0).trunc()));
            }
            out.retain(|v| !matches!(v, Val::Float(y) if y.abs() >= x.abs() && y != &1.0 || y == x));
        }
        (Ty::Bool, Val::Bool(true)) => out.push(Val::Bool(false)),
        (Ty::Str, Val::Str(s)) if !s.is_empty() => {
            let s: Vec<&[u8]> = chars(s).collect();
            let n = s.len();
            out.push(Val::str(s[..n / 2].concat()));
            if n > 1 {
                out.push(Val::str(s[n / 2..].concat()));
            }
            for i in 0..n.min(40) {
                out.push(Val::str([&s[..i], &s[i + 1..]].concat().concat()));
            }
            for i in 0..n.min(40) {
                // One of several bytes may be what matters: `é` before `a`.
                let to: &[&[u8]] = match s[i] {
                    b"a" | b"0" | b" " | b"\n" => &[],
                    [c] => if c.is_ascii_digit() { &[b"0"] } else { &[b"a"] },
                    _ => &[b"a", "é".as_bytes()],
                };
                for to in to.iter().filter(|t| **t != s[i]) {
                    let mut c = s.clone();
                    c[i] = to;
                    out.push(Val::str(c.concat()));
                }
            }
        }
        (Ty::Arr(e), Val::Arr(a)) if !a.is_empty() => {
            let n = a.len();
            out.push(Val::arr(a[..n / 2].to_vec()));
            if n > 1 {
                out.push(Val::arr(a[n / 2..].to_vec()));
            }
            for i in 0..n.min(40) {
                out.push(Val::arr([&a[..i], &a[i + 1..]].concat()));
            }
            for i in 0..n.min(40) {
                let mut xs = vec![];
                smaller(p, e, &a[i], &mut xs);
                for x in xs {
                    let mut c = a.to_vec();
                    c[i] = x;
                    out.push(Val::arr(c));
                }
            }
        }
        (Ty::Map(_, vt), Val::Map(m)) if m.len() > 0 => {
            for (k, x) in m.iter() {
                let mut c = (**m).clone();
                c.remove(k);
                out.push(Val::Map(Rc::new(c)));
                let mut xs = vec![];
                smaller(p, vt, x, &mut xs);
                for x in xs {
                    let mut c = (**m).clone();
                    c.insert(k.clone(), x);
                    out.push(Val::Map(Rc::new(c)));
                }
            }
        }
        (Ty::Opt(e), Val::Some(x)) => {
            out.push(Val::None);
            let mut xs = vec![];
            smaller(p, e, x, &mut xs);
            out.extend(xs.into_iter().map(Val::some));
        }
        (Ty::Struct(s), Val::Struct(f)) => {
            for i in 0..f.len() {
                let mut xs = vec![];
                smaller(p, &p.structs[*s].fields[i].1, &f[i], &mut xs);
                for x in xs {
                    let mut c = f.to_vec();
                    c[i] = x;
                    out.push(Val::Struct(Rc::new(c)));
                }
            }
        }
        (Ty::Enum(e), Val::Enum(tag, f)) => {
            for (i, (n, tys)) in p.enums[*e].variants.iter().enumerate() {
                let _ = n;
                if tys.is_empty() && (f.is_some() || (i as u32) < *tag) {
                    out.push(Val::Enum(i as u32, None));
                }
            }
            if let Some(f) = f {
                let tys = &p.enums[*e].variants[*tag as usize].1;
                for i in 0..f.len() {
                    if tys[i] == *t {
                        out.push(f[i].clone());
                    }
                    let mut xs = vec![];
                    smaller(p, &tys[i], &f[i], &mut xs);
                    for x in xs {
                        let mut c = f.to_vec();
                        c[i] = x;
                        out.push(Val::Enum(*tag, Some(Rc::new(c))));
                    }
                }
            }
        }
        _ => {}
    }
}

#[derive(Clone, Debug)]
pub struct Case {
    pub args: Vec<Val>,
    pub seed: u64,
}

pub fn shrink(p: &Prog, f: usize, c: Case, mut bad: impl FnMut(&Case) -> bool) -> Case {
    let mut c = c;
    let mut budget = 1500;
    'again: loop {
        for i in 0..c.args.len() {
            let mut xs = vec![];
            smaller(p, &p.fns[f].params[i].ty, &c.args[i], &mut xs);
            for x in xs {
                if budget == 0 {
                    return c;
                }
                budget -= 1;
                let mut d = c.clone();
                d.args[i] = x;
                if bad(&d) {
                    c = d;
                    continue 'again;
                }
            }
        }
        return c;
    }
}

#[derive(Debug)]
pub enum End {
    Done(Val),
    Fail(Vec<u8>),
    Trap(Trap),
    Hole,
    Limit,
}

#[derive(Debug)]
pub struct Out {
    pub end: End,
    pub muts: Vec<Val>,
    pub log: Vec<Req>,
    pub steps: u64,
}

/// Runs one function of one program, over and over, in virtual worlds.
pub struct Runner<'p> {
    pub vm: Vm<'p>,
    pub f: usize,
    texts: Rc<Vec<Vec<u8>>>,
}

impl<'p> Runner<'p> {
    pub fn new(p: &'p Prog, f: usize, pool: &Pool) -> Runner<'p> {
        let texts = pool.texts();
        let mut vm = Vm::new(p, Box::new(Virtual::new(0, texts.clone())));
        vm.cov = vec![false; p.branches.len()];
        vm.covering = true;
        vm.max_depth = 20_000;
        Runner { vm, f, texts }
    }
    pub fn admits(&mut self, c: &Case) -> bool {
        self.vm.reset();
        self.vm.limit = 200_000;
        self.vm.admits(self.f, &c.args) == Some(true)
    }
    pub fn run(&mut self, c: &Case, limit: u64) -> Out {
        self.vm.reset();
        self.vm.limit = limit;
        let eff = self.vm.p.fns[self.f].eff != 0;
        if eff {
            self.vm.world = Box::new(Virtual::new(c.seed, self.texts.clone()));
        }
        let (r, muts) = self.vm.enter(self.f, c.args.clone());
        let log = if eff { self.vm.world.log() } else { vec![] };
        let end = match r {
            Ok(v) => End::Done(v),
            Err(e) => match *e {
                Stop::Fail(m) => End::Fail(m.to_vec()),
                Stop::Trap(t) if t.kind == "depth" => End::Limit,
                Stop::Trap(t) => End::Trap(t),
                Stop::Hole(..) => End::Hole,
                Stop::Limit | Stop::Halt(_) => End::Limit,
            },
        };
        Out { end, muts, log, steps: self.vm.steps }
    }
    /// Branches of the function itself: (covered, total, uncovered as text).
    /// What can be proven unreachable does not count.
    pub fn coverage(&self) -> (usize, usize, Vec<String>) {
        let p = self.vm.p;
        let (a, b) = p.fns[self.f].br;
        let dead = crate::prove::dead(p, self.f).ways;
        debug_assert!(!dead.iter().any(|&i| self.vm.cov[i as usize]), "{}: ran what was proven dead", p.fns[self.f].name);
        let all: Vec<u32> = (a..b).filter(|i| !dead.contains(i)).collect();
        let miss = all.iter().filter(|&&i| !self.vm.cov[i as usize]).map(|&i| {
            let w = &p.branches[i as usize];
            match &w.said {
                Some((_, t)) => format!("{} `{}` {}", p.at(w.line), t, w.name),
                None => format!("{} {}", p.at(w.line), w.name),
            }
        });
        let miss: Vec<String> = miss.collect();
        (all.len() - miss.len(), all.len(), miss)
    }
    /// Note which of these lines run, from now on.
    pub fn follow(&mut self, lines: &[u32]) {
        let last = lines.iter().map(|l| l & ((1 << LINE_BITS) - 1)).max().unwrap_or(0) as usize;
        self.vm.ran = (lines.first().map_or(0, |l| l >> LINE_BITS), vec![false; if lines.is_empty() { 0 } else { last + 1 }]);
    }
    /// Edited lines with a statement that never started, or with a loop or arm never entered.
    fn untested(&self, e: &Edited) -> Vec<u32> {
        let p = self.vm.p;
        let mut starts = vec![];
        visit(&p.fns[self.f].body, &mut |v| {
            if let V::Line(l) = v {
                starts.push(l);
            }
        });
        let (a, b) = p.fns[self.f].br;
        let out = e.lines.iter().copied().filter(|&l| {
            let ran = |l: u32| self.vm.ran.1.get((l & ((1 << LINE_BITS) - 1)) as usize) == Some(&true);
            // A line inside a longer statement counts as that statement.
            let missed = starts.iter().filter(|&&s| s <= l).max().is_some_and(|&s| !ran(s) && !e.dead.lines.contains(&s));
            let arm = |i: u32| p.branches[i as usize].said.is_none() && p.branches[i as usize].name != "default used";
            missed || (a..b).any(|i| p.branches[i as usize].line == l && arm(i) && !self.vm.cov[i as usize] && !e.dead.ways.contains(&i))
        });
        out.collect()
    }
    /// Has all of the edit run?
    fn all_ran(&self, e: &Edited) -> bool {
        e.ways.iter().all(|&w| self.vm.cov[w as usize]) && self.untested(e).is_empty()
    }
    pub fn show(&self, o: &Out) -> String {
        let p = self.vm.p;
        let h = &p.fns[self.f];
        let mut s = match &o.end {
            End::Done(v) if h.ret == Ty::Unit => {
                let _ = v;
                String::new()
            }
            End::Done(v) => lit(p, &h.ret, v),
            End::Fail(m) => format!("fails {}", J::S(m.clone()).text()),
            End::Trap(t) => format!("traps ({}): {}", t.kind, t.msg),
            End::Hole => "reaches a hole".into(),
            End::Limit => format!("does not finish in {} steps", o.steps),
        };
        if matches!(o.end, End::Done(_)) {
            let names = h.params.iter().enumerate().filter(|x| x.1.mutable);
            for ((i, q), v) in names.zip(&o.muts) {
                if !s.is_empty() {
                    s += "; ";
                }
                s += &format!("{} = {}", h.slots[i].name, lit(p, &q.ty, v));
            }
        }
        for r in &o.log {
            s += &format!("{}{}", if s.is_empty() { "" } else { "; " }, r.json().text());
            if s.len() > 400 {
                break;
            }
        }
        if s.is_empty() {
            s = "nothing".into();
        }
        if s.len() > 600 {
            let mut c = 600;
            while !s.is_char_boundary(c) {
                c -= 1;
            }
            s.truncate(c);
            s += " ...";
        }
        s
    }
}

/// Inputs to try, in order: arguments seen in examples, then random ones that grow,
/// then mutations of inputs that reached new code.
pub struct Search<'a> {
    g: Gen<'a>,
    f: usize,
    seeds: Vec<Vec<Val>>,
    corpus: Vec<Vec<Val>>,
    i: usize,
    max: usize,
}

/// Arguments that examples anywhere in the program pass to `f`.
fn seeds(p: &Prog, f: usize, pool: &Pool) -> Vec<Vec<Val>> {
    let mut out: Vec<Vec<Val>> = vec![];
    for (i, h) in p.fns.iter().enumerate() {
        if h.ex.is_empty() || !p.reach(i).contains(&f) {
            continue;
        }
        let mut r = Runner::new(p, i, pool);
        r.vm.watch = Some(f);
        for x in &h.ex {
            r.vm.reset();
            r.vm.limit = 2_000_000;
            r.vm.world = Box::new(Virtual::new(1, pool.texts()));
            let _ = r.vm.example(i, x);
        }
        out.append(&mut r.vm.watched);
        if out.len() > 200 {
            break;
        }
    }
    out.truncate(200);
    out
}

impl<'a> Search<'a> {
    pub fn new(p: &'a Prog, f: usize, pool: &'a Pool, max: usize) -> Search<'a> {
        let g = Gen { p, r: Rng::new(0x5eed), pool, recent: vec![] };
        Search { seeds: seeds(p, f, pool), g, f, corpus: vec![], i: 0, max }
    }
    pub fn next(&mut self) -> Case {
        let i = self.i;
        self.i += 1;
        let seed = self.g.r.next();
        if i < self.seeds.len() {
            return Case { args: self.seeds[i].clone(), seed };
        }
        let size = 1 + (i * 24 / self.max.max(1)).min(24) as i64;
        let p = self.g.p;
        let ps = &p.fns[self.f].params;
        self.g.recent.clear();
        if !self.corpus.is_empty() && self.g.r.chance(2) {
            let k = self.g.r.below(self.corpus.len());
            let mut args = self.corpus[k].clone();
            if !args.is_empty() {
                for _ in 0..1 + self.g.r.below(2) {
                    let j = self.g.r.below(args.len());
                    args[j] = self.g.mutate(&ps[j].ty, &args[j].clone(), size);
                }
            }
            return Case { args, seed };
        }
        Case { args: ps.iter().map(|q| self.g.val(&q.ty, size, 0)).collect(), seed }
    }
    pub fn keep(&mut self, c: &Case) {
        self.corpus.push(c.args.clone());
    }
    pub fn big(&mut self, n: i64) -> Case {
        let p = self.g.p;
        self.g.recent.clear();
        Case { args: p.fns[self.f].params.iter().map(|q| self.g.big(&q.ty, n)).collect(), seed: self.g.r.next() }
    }
}

const CASE_LIMIT: u64 = 400_000;

pub struct Checked {
    pub failures: Vec<J>,
    pub gaps: Vec<J>,
    pub warnings: Vec<J>,
    pub cases: usize,
    pub examples: usize,
}

fn trap_json(p: &Prog, f: usize, call: String, t: &Trap) -> J {
    let hint = match t.kind {
        "index" | "div_zero" | "unwrap" | "key" | "range" => Some("guard the case, or exclude the input with `pre`"),
        "pre" => Some("the caller must establish the precondition, or state it in its own `pre`"),
        "cost" => Some("the function does more work than declared: use a better algorithm, or raise the bound"),
        "post" => Some("the body does not keep its promise for this input"),
        _ => None,
    };
    let mut j = obj(vec![
        ("fn", p.fns[f].name.clone().into()),
        ("kind", t.kind.into()),
        ("call", call.into()),
        ("msg", t.msg.clone().into()),
        ("at", p.at(t.line).into()),
    ]);
    if let Some(h) = hint {
        j.push("hint", h.into());
    }
    j
}

pub fn run_examples(p: &Prog, f: usize, out: &mut Checked) {
    let mut pool = Pool::default();
    pool.mine(p, f);
    let h = &p.fns[f];
    let mut r = Runner::new(p, f, &pool);
    r.vm.capture = true;
    for x in &h.ex {
        out.examples += 1;
        r.vm.reset();
        r.vm.limit = 200_000_000;
        r.vm.world = Box::new(Virtual::new(1, pool.texts()));
        let msg = match r.vm.example(f, x) {
            Ok(true) => continue,
            Ok(false) if x.fails => "succeeds, but the example says it fails".to_string(),
            Ok(false) => match &x.cond.k {
                HK::Bin(op, a, b) if op.is_cmp() && x.setup.is_empty() => {
                    let side = |e| {
                        let mut vm = Vm::new(p, Box::new(Virtual::new(1, pool.texts())));
                        vm.example_value(f, e).map_or("?".into(), |v| lit(p, &a.ty, &v))
                    };
                    format!("left is {}, right is {}", side(a), side(b))
                }
                _ => "is false".into(),
            },
            Err(e) => match *e {
                Stop::Trap(t) => format!("traps at {}: {}", p.at(t.line), t.msg),
                Stop::Fail(m) => format!("fails: {}", String::from_utf8_lossy(&m)),
                Stop::Hole(i, _) => format!("reaches hole ?{}", p.holes[i].name),
                Stop::Limit => "does not finish in 200000000 steps".into(),
                Stop::Halt(j) => j.text(),
            },
        };
        out.failures.push(obj(vec![
            ("fn", h.name.clone().into()),
            ("kind", "example".into()),
            ("ex", x.text.to_string().into()),
            ("msg", msg.into()),
            ("at", p.at(x.line).into()),
        ]));
    }
}

pub fn fuzz(p: &Prog, f: usize, effort: usize, out: &mut Checked) {
    let h = &p.fns[f];
    if h.name == "main" || (h.params.is_empty() && h.eff == 0) {
        return;
    }
    let mut pool = Pool::default();
    pool.mine(p, f);
    let max = 600 * effort;
    let mut s = Search::new(p, f, &pool, max);
    let mut r = Runner::new(p, f, &pool);
    let (mut ran, mut tried, mut limited, mut steps) = (0, 0, 0, 0u64);
    let mut overflow: Option<J> = None;
    let mut seen = 0;
    while ran < max && tried < max * 12 && steps < 4_000_000 * effort as u64 {
        tried += 1;
        let c = s.next();
        if !r.admits(&c) {
            continue;
        }
        let o = r.run(&c, CASE_LIMIT);
        ran += 1;
        steps += o.steps;
        match &o.end {
            End::Trap(t) if t.kind == "overflow" => {
                if overflow.is_none() {
                    let c = shrink(p, f, c, |c| r.admits(c) && matches!(r.run(c, CASE_LIMIT).end, End::Trap(t) if t.kind == "overflow"));
                    if let End::Trap(t) = r.run(&c, CASE_LIMIT).end {
                        overflow = Some(trap_json(p, f, r.vm.literal_call(f, &c.args), &t));
                    }
                }
                continue;
            }
            End::Trap(t) => {
                let k = t.kind;
                let c = shrink(p, f, c, |c| r.admits(c) && matches!(r.run(c, CASE_LIMIT).end, End::Trap(t) if t.kind == k));
                if let End::Trap(t) = r.run(&c, CASE_LIMIT).end {
                    out.failures.push(trap_json(p, f, r.vm.literal_call(f, &c.args), &t));
                }
                out.cases += ran;
                return;
            }
            End::Limit => limited += 1,
            _ => {}
        }
        let now = r.vm.cov.iter().filter(|b| **b).count();
        if now > seen {
            seen = now;
            s.keep(&c);
        }
    }
    out.cases += ran;
    out.warnings.extend(overflow);
    let (hit, total, miss) = r.coverage();
    if hit < total || ran < 50 || limited * 2 > ran {
        let mut j = obj(vec![("fn", h.name.clone().into())]);
        if hit < total {
            j.push("branches", format!("{}/{}", hit, total).into());
            j.push("never_reached", J::A(miss.into_iter().take(4).map(|m| m.into()).collect()));
        }
        if ran < 50 {
            j.push("note", format!("only {} generated inputs satisfied `pre`; an `ex` that calls `{}` seeds the search", ran, h.name).into());
        }
        if limited * 2 > ran {
            j.push("note", format!("{} of {} inputs did not finish in {} steps", limited, ran, CASE_LIMIT).into());
        }
        out.gaps.push(j);
    }
}

/// Check the given functions on all cores. Each worker analyses the sources itself,
/// because programs share values that cannot cross threads.
pub fn check_all(l: &Loaded, fns: &[usize], effort: usize) -> Checked {
    let workers = std::thread::available_parallelism().map_or(1, |n| n.get()).min(fns.len().max(1)).min(16);
    let next = std::sync::atomic::AtomicUsize::new(0);
    let work = |l: &Loaded| {
        let mut done: Vec<(usize, Checked)> = vec![];
        loop {
            let i = next.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            let Some(&f) = fns.get(i) else { return done };
            let mut c = Checked { failures: vec![], gaps: vec![], warnings: vec![], cases: 0, examples: 0 };
            run_examples(&l.prog, f, &mut c);
            fuzz(&l.prog, f, effort, &mut c);
            done.push((i, c));
        }
    };
    let mut parts = if workers <= 1 {
        work(l)
    } else {
        std::thread::scope(|s| {
            let hs: Vec<_> = (0..workers)
                .map(|_| {
                    let src = l.src.clone();
                    let work = &work;
                    std::thread::Builder::new().stack_size(1 << 29).spawn_scoped(s, move || work(&analyze(src))).unwrap()
                })
                .collect();
            hs.into_iter().flat_map(|h| h.join().unwrap()).collect()
        })
    };
    parts.sort_by_key(|p| p.0);
    let mut all = Checked { failures: vec![], gaps: vec![], warnings: vec![], cases: 0, examples: 0 };
    for (_, c) in parts {
        all.failures.extend(c.failures);
        all.gaps.extend(c.gaps);
        all.warnings.extend(c.warnings);
        all.cases += c.cases;
        all.examples += c.examples;
    }
    all
}

/// Do two types mean the same thing in two programs?
pub fn same_type(p: &Prog, a: &Ty, q: &Prog, b: &Ty, seen: &mut HashMap<String, ()>) -> bool {
    match (a, b) {
        (Ty::Arr(a), Ty::Arr(b)) | (Ty::Opt(a), Ty::Opt(b)) => same_type(p, a, q, b, seen),
        (Ty::Map(a, x), Ty::Map(b, y)) => same_type(p, a, q, b, seen) && same_type(p, x, q, y, seen),
        (Ty::Struct(a), Ty::Struct(b)) => {
            let (a, b) = (&p.structs[*a], &q.structs[*b]);
            a.name == b.name
                && (seen.insert(a.name.clone(), ()).is_some()
                    || (a.fields.len() == b.fields.len()
                        && a.fields.iter().zip(&b.fields).all(|(x, y)| x.0 == y.0 && same_type(p, &x.1, q, &y.1, seen))))
        }
        (Ty::Enum(a), Ty::Enum(b)) => {
            let (a, b) = (&p.enums[*a], &q.enums[*b]);
            a.name == b.name
                && (seen.insert(a.name.clone(), ()).is_some()
                    || (a.variants.len() == b.variants.len()
                        && a.variants.iter().zip(&b.variants).all(|(x, y)| {
                            x.0 == y.0 && x.1.len() == y.1.len() && x.1.iter().zip(&y.1).all(|(x, y)| same_type(p, x, q, y, seen))
                        })))
        }
        (a, b) => a == b,
    }
}

pub fn comparable(p: &Prog, f: usize, q: &Prog, g: usize) -> bool {
    let (a, b) = (&p.fns[f], &q.fns[g]);
    a.params.len() == b.params.len()
        && a.params.iter().zip(&b.params).all(|(x, y)| x.mutable == y.mutable && same_type(p, &x.ty, q, &y.ty, &mut HashMap::new()))
        && same_type(p, &a.ret, q, &b.ret, &mut HashMap::new())
}

/// Where the old version gave no answer (trapped, failed, hit a hole), may the new one differ?
#[derive(Clone, Copy, PartialEq)]
pub enum Mode {
    Strict,
    Extend,
}

pub fn agree(a: &Out, b: &Out, mode: Mode, tol: f64) -> bool {
    let feq = |x: f64, y: f64| {
        x == y || x.is_nan() && y.is_nan() || (tol > 0.0 && (x - y).abs() <= tol * x.abs().max(y.abs()).max(1.0))
    };
    let r = match (&a.end, &b.end) {
        // The old version did not finish: nothing to compare.
        (End::Limit, _) => return true,
        (End::Hole, _) => return true,
        (End::Trap(_) | End::Fail(_), _) if mode == Mode::Extend => return true,
        (End::Done(x), End::Done(y)) => {
            x.eq_by(y, &feq) && a.muts.len() == b.muts.len() && a.muts.iter().zip(&b.muts).all(|(x, y)| x.eq_by(y, &feq))
        }
        (End::Fail(x), End::Fail(y)) => x == y,
        (End::Trap(_), End::Trap(_)) => return true,
        _ => false,
    };
    r && a.log == b.log
}

pub struct Comparison {
    /// Smallest input found on which the versions disagree: call, old, new.
    pub differs: Option<(String, String, String)>,
    pub differing: usize,
    pub cases: usize,
    pub branches: (usize, usize),
    pub missed: Vec<String>,
    /// Edited lines that no input reached, in the old and the new version.
    pub untested: (Vec<u32>, Vec<u32>),
    /// Which branches ran, by id.
    pub ran: (Vec<bool>, Vec<bool>),
    /// For each rewritten comparison: did some input tell the two forms apart?
    pub told: Vec<bool>,
    pub steps: (u64, u64),
    /// Input size, old steps, new steps.
    pub growth: Vec<(i64, u64, u64)>,
}

impl Comparison {
    pub fn evidence(&self) -> Vec<(&'static str, J)> {
        let mut v = vec![("cases", self.cases.into())];
        if self.branches.1 > 0 {
            v.push(("branches", format!("{}/{}", self.branches.0, self.branches.1).into()));
        }
        if !self.missed.is_empty() {
            v.push(("never_reached", J::A(self.missed.iter().take(4).map(|m| m.clone().into()).collect())));
        }
        v
    }
}

#[derive(Clone)]
pub struct How {
    pub mode: Mode,
    pub tol: f64,
    pub effort: usize,
    /// Also measure how steps grow with input size.
    pub growth: bool,
    /// Stop at the first difference, or count them all.
    pub stop: bool,
    /// What the edit touches in the old version and in the new one.
    pub edited: (Edited, Edited),
}

#[derive(Clone, Default)]
pub struct Edited {
    pub lines: Vec<u32>,
    /// Branch ids: outcomes of edited clauses.
    pub ways: Vec<u32>,
    /// Rewritten comparisons, in the same order for both versions.
    pub rivals: Vec<Rival>,
    pub dead: Dead,
}

pub fn compare(p: &Prog, f: usize, q: &Prog, g: usize, how: How) -> Comparison {
    let How { mode, tol, effort, growth, stop, edited } = how;
    let mut pool = Pool::default();
    pool.mine(p, f);
    pool.mine(q, g);
    let max = 2000 * effort;
    let mut s = Search::new(p, f, &pool, max);
    // Examples of the new version are inputs worth trying too.
    let extra = seeds(q, g, &pool);
    s.seeds.extend(extra);
    let mut a = Runner::new(p, f, &pool);
    let mut b = Runner::new(q, g, &pool);
    let mut c = Comparison { differs: None, differing: 0, cases: 0, branches: (0, 0), missed: vec![], untested: (vec![], vec![]), ran: (vec![], vec![]), told: vec![], steps: (0, 0), growth: vec![] };
    a.follow(&edited.0.lines);
    b.follow(&edited.1.lines);
    a.vm.rivals = edited.0.rivals.clone();
    b.vm.rivals = edited.1.rivals.clone();
    let told = |a: &Runner, b: &Runner| -> Vec<bool> { a.vm.rivals.iter().zip(&b.vm.rivals).map(|(x, y)| x.told || y.told).collect() };
    // Search longer while part of the edit has not run.
    let more = |a: &Runner, b: &Runner, n: usize| n < max || (n < max * 8 && !(a.all_ran(&edited.0) && b.all_ran(&edited.1) && told(a, b).iter().all(|t| *t)));
    let mut goal = max;
    let (mut tried, mut seen, mut total) = (0, 0, 0u64);
    let run2 = |a: &mut Runner, b: &mut Runner, k: &Case, lim: u64| {
        let x = a.run(k, lim);
        let y = b.run(k, x.steps.saturating_mul(20).saturating_add(1_000_000));
        (x, y)
    };
    while tried < goal * 12 && total < 24_000_000 * effort as u64 {
        if c.cases == goal {
            if !more(&a, &b, goal) {
                break;
            }
            goal += max;
        }
        tried += 1;
        let k = s.next();
        if !a.admits(&k) {
            continue;
        }
        let (x, y) = run2(&mut a, &mut b, &k, CASE_LIMIT);
        c.cases += 1;
        total += x.steps + y.steps;
        if !agree(&x, &y, mode, tol) {
            c.differing += 1;
            if c.differs.is_none() {
                let k = shrink(p, f, k, |k| {
                    a.admits(k) && {
                        let (x, y) = run2(&mut a, &mut b, k, CASE_LIMIT);
                        !agree(&x, &y, mode, tol)
                    }
                });
                let (x, y) = run2(&mut a, &mut b, &k, CASE_LIMIT);
                c.differs = Some((a.vm.literal_call(f, &k.args), a.show(&x), b.show(&y)));
            }
            if stop {
                break;
            }
            continue;
        }
        if matches!((&x.end, &y.end), (End::Done(_), End::Done(_))) {
            c.steps.0 += x.steps;
            c.steps.1 += y.steps;
        }
        let now = a.vm.cov.iter().chain(&b.vm.cov).filter(|b| **b).count();
        if now > seen {
            seen = now;
            s.keep(&k);
        }
    }
    if growth && c.differs.is_none() {
        for n in [16, 128, 1024] {
            let (mut so, mut sn, mut got) = (0, 0, 0);
            for _ in 0..12 {
                let k = s.big(n);
                if got == 3 || !a.admits(&k) {
                    continue;
                }
                let (x, y) = run2(&mut a, &mut b, &k, 30_000_000);
                if !agree(&x, &y, mode, tol) {
                    c.differs = Some((a.vm.literal_call(f, &k.args), a.show(&x), b.show(&y)));
                    return c;
                }
                if matches!((&x.end, &y.end), (End::Done(_), End::Done(_))) {
                    so += x.steps;
                    sn += y.steps;
                    got += 1;
                }
            }
            if got > 0 {
                c.growth.push((n, so / got, sn / got));
            }
        }
    }
    let (h1, t1, _) = a.coverage();
    let (h2, t2, miss) = b.coverage();
    c.branches = (h1 + h2, t1 + t2);
    c.missed = miss;
    c.untested = (a.untested(&edited.0), b.untested(&edited.1));
    c.told = told(&a, &b);
    c.ran = (a.vm.cov, b.vm.cov);
    c
}
