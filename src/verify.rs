//! Evidence: running examples, searching for inputs that break a contract, and
//! comparing two versions of a function on the same inputs. Fully deterministic.
use crate::adapt::{Bridge, Fit};
use crate::ast::BinOp;
use crate::check::{visit, visit_e, V};
use crate::hir::*;
use crate::interp::{order, Note, Notes, Rival, Stop, Trap, Vm};
use crate::json::{obj, J};
use crate::prove::Dead;
use crate::project::{analyze, Loaded};
use crate::value::{chars, encode, lit, FastHash, Key, OMap, Val};
use crate::world::{Named, Req, Story, Virtual};
use std::collections::{HashMap, HashSet};
use std::hash::Hasher;
use std::path::{Path, PathBuf};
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
    /// For lines on stdin: words in the code, lines in its examples, and what it splits at.
    words: Vec<Vec<u8>>,
    lines: Vec<Vec<u8>>,
    seps: Vec<Vec<u8>>,
    fresh: Fresh,
}

/// Numbers, texts and words that only one of two versions has: what an edit is about.
#[derive(Clone, Debug, Default)]
pub struct Fresh {
    ints: Vec<i64>,
    strs: Vec<Vec<u8>>,
    words: Vec<Vec<u8>>,
    lines: Vec<Vec<u8>>,
    /// Ways through functions that are new or do something else.
    ways: Vec<usize>,
}

impl Fresh {
    fn new(a: &Pool, b: &Pool) -> Fresh {
        fn apart<T: PartialEq + Clone>(a: &[T], b: &[T]) -> Vec<T> {
            a.iter().filter(|x| !b.contains(x)).chain(b.iter().filter(|x| !a.contains(x))).cloned().collect()
        }
        Fresh { ints: apart(&a.ints, &b.ints), strs: apart(&a.strs, &b.strs), words: apart(&a.words, &b.words), lines: apart(&a.lines, &b.lines), ways: vec![] }
    }
}

/// Tell two versions of a program what sets them apart, before either of them is tried out.
pub fn acquaint(p: &Prog, q: &Prog) {
    let all = |p: &Prog| {
        let mut a = Pool::default();
        a.mine_in(p, &(0..p.fns.len()).collect::<Vec<_>>(), None);
        a
    };
    let new = Fresh::new(&all(p), &all(q));
    let ways = |p: &Prog, q: &Prog| -> Vec<usize> {
        let new = p.fns.iter().filter(|f| q.find(&f.name).is_none_or(|g| q.fns[g].deep != f.deep));
        new.flat_map(|f| f.br.0 as usize..f.br.1 as usize).collect()
    };
    let _ = p.fresh.set(Fresh { ways: ways(p, q), ..new.clone() });
    let _ = q.fresh.set(Fresh { ways: ways(q, p), ..new });
}

/// For a program that has only one more function than another: what was found out about that one.
pub fn hand_on(from: &Prog, to: &Prog) {
    let known = met(from);
    let calls: Vec<Calls> = to.fns.iter().map(|h| from.find(&h.name).map_or_else(Calls::default, |i| known.calls[i].clone())).collect();
    let _ = to.met.set(Met { typical: typical(&calls), calls, inputs: known.inputs.clone() });
}

fn wordy(c: &u8) -> bool {
    c.is_ascii_alphanumeric() || *c >= 128 || *c == b'_'
}

/// The files `in` and `*.in` in the folder `tests` beside the program, and in folders in it.
fn samples(p: &Prog) -> &Vec<Vec<Vec<u8>>> {
    fn find(dir: &Path, deep: u32, out: &mut Vec<PathBuf>) {
        let mut all: Vec<PathBuf> = std::fs::read_dir(dir).into_iter().flatten().flatten().map(|e| e.path()).collect();
        all.sort();
        for f in all {
            if deep > 0 && f.is_dir() {
                find(&f, deep - 1, out);
            } else if out.len() < 200 && f.is_file() && (f.ends_with("in") || f.extension().is_some_and(|x| x == "in")) {
                out.push(f);
            }
        }
    }
    p.samples.get_or_init(|| {
        let mut files = vec![];
        if let Some(d) = p.files.first().and_then(|f| Path::new(f).parent()) {
            find(&d.join("tests"), 2, &mut files);
        }
        let lines = |t: Vec<u8>| t.split(|c| *c == b'\n').take(200).map(|l| l[..l.len().min(400)].to_vec()).collect::<Vec<_>>();
        let mut all: Vec<Vec<Vec<u8>>> = files.iter().filter_map(|f| std::fs::read(f).ok()).map(lines).collect();
        all.iter_mut().filter(|l| l.last().is_some_and(|l| l.is_empty())).for_each(|l| l.truncate(l.len() - 1));
        all.retain(|l| !l.is_empty());
        all
    })
}

impl Pool {
    pub fn mine(&mut self, p: &Prog, f: usize) {
        self.mine_in(p, &p.reach(f), Some(f));
    }
    /// The constants in these functions, and in the examples of `f`.
    fn mine_in(&mut self, p: &Prog, all: &[usize], f: Option<usize>) {
        self.lines.extend(samples(p).iter().flatten().take(1000).filter(|l| l.len() < 200).cloned());
        for &g in all {
            let h = &p.fns[g];
            let mut see = |v: V| match v {
                V::Int(i) if !self.ints.contains(&i) => self.ints.push(i),
                V::Float(i) if !self.floats.contains(&i) => self.floats.push(i),
                V::Str(s) if s.len() < 200 && !self.strs.contains(s) => {
                    self.strs.push(s.to_vec());
                    self.words.extend(s.split(|c| !wordy(c)).filter(|w| (1..13).contains(&w.len())).map(|w| w.to_vec()));
                    if s.len() == 1 && !wordy(&s[0]) {
                        self.seps.push(s.to_vec());
                    }
                }
                _ => {}
            };
            // `LIMIT * 2` is a limit as well.
            let mut both = |v: V| {
                if let V::Expr(e) = v {
                    if let (HK::Bin(..), Some(i)) = (&e.k, folded(e)) {
                        see(V::Int(i));
                    }
                }
                see(v);
            };
            visit(&h.body, &mut both);
            h.pre.iter().chain(&h.post).for_each(|e| visit_e(&e.0, &mut both));
            if Some(g) == f {
                for x in &h.ex {
                    visit(&x.setup, &mut see);
                    visit_e(&x.cond, &mut see);
                }
            }
            for x in &h.ex {
                let mut line = |v: V| match v {
                    V::Str(s) if s.len() < 80 && s.iter().any(|c| !wordy(c)) && !s.contains(&b'\n') => self.lines.push(s.to_vec()),
                    _ => {}
                };
                visit(&x.setup, &mut line);
                visit_e(&x.cond, &mut line);
            }
        }
        for v in [&mut self.words, &mut self.lines, &mut self.seps] {
            v.sort();
            v.dedup();
        }
        let near = self.ints.iter().flat_map(|&i| [i.wrapping_sub(1), i, i.wrapping_add(1)]).filter(|i| *i < 0x3000).filter_map(encode);
        self.chars = near.chain(self.strs.iter().flat_map(|s| chars(s)).map(|c| c.to_vec())).collect();
        self.chars.sort();
        self.chars.dedup();
    }
    /// The constants of two versions of a function.
    fn both(p: &Prog, f: usize, q: &Prog, g: usize) -> Pool {
        let (mut a, mut b) = (Pool::default(), Pool::default());
        a.mine(p, f);
        b.mine(q, g);
        let fresh = Fresh::new(&a, &b);
        a.mine(q, g);
        a.fresh = fresh;
        a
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

/// The value of a calculation with constants only.
fn folded(e: &HExpr) -> Option<i64> {
    match &e.k {
        HK::Int(i) => Some(*i),
        HK::Neg(a) => folded(a)?.checked_neg(),
        HK::Bin(op, a, b) => {
            let (a, b) = (folded(a)?, folded(b)?);
            match op {
                BinOp::Add => a.checked_add(b),
                BinOp::Sub => a.checked_sub(b),
                BinOp::Mul => a.checked_mul(b),
                BinOp::Div => a.checked_div(b),
                _ => None,
            }
        }
        _ => None,
    }
}

fn one<T: Clone>(r: &mut Rng, of: &[T]) -> Option<T> {
    of.get(r.below(of.len())).cloned()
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
        if let (Some(i), true) = (one(&mut self.r, &self.pool.fresh.ints), self.r.chance(8)) {
            return i.wrapping_add(self.r.range(-1, 1));
        }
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
        if let (Some(s), true) = (one(&mut self.r, &self.pool.fresh.strs), self.r.chance(12)) {
            return s;
        }
        if !self.pool.words.is_empty() && self.r.chance(16) {
            return self.word();
        }
        let n = self.r.range(0, size) as usize;
        match self.r.below(21) {
            // Texts of the form that examples have.
            17..=20 if !self.pool.lines.is_empty() => self.line(),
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
    /// One word of a line on stdin: from the code, a name that is likely to come again, or a number.
    fn word(&mut self) -> Vec<u8> {
        let pool = self.pool;
        if let (Some(w), true) = (one(&mut self.r, &pool.fresh.words), self.r.chance(4)) {
            return w;
        }
        match self.r.below(20) {
            0..=7 if !pool.words.is_empty() => pool.words[self.r.below(pool.words.len())].clone(),
            0..=12 => ["a", "b", "c", "zoé"][self.r.below(4)].into(),
            13..=18 => if self.r.chance(3) { self.int(9) } else { self.r.range(0, 9) }.to_string().into(),
            _ => self.str(6).into_iter().filter(|c| *c != b'\n').collect(),
        }
    }
    fn line(&mut self) -> Vec<u8> {
        let pool = self.pool;
        match self.r.below(12) {
            0 => return self.str(12).into_iter().filter(|c| *c != b'\n').collect(),
            1..=5 if !pool.lines.is_empty() => {
                let l = pool.lines[self.r.below(pool.lines.len())].clone();
                return if self.r.chance(3) { l } else { self.reword(&l, &[]) };
            }
            _ => {}
        }
        let sep = if pool.seps.is_empty() || !self.r.chance(3) { b" ".to_vec() } else { pool.seps[self.r.below(pool.seps.len())].clone() };
        (0..1 + self.r.below(5)).map(|_| self.word()).collect::<Vec<_>>().join(&sep[..])
    }
    /// The same line with one word changed, a number often only a little, or with one more or less.
    /// Words of the lines around it come again: names are what connects them.
    fn reword(&mut self, l: &[u8], around: &[Vec<u8>]) -> Vec<u8> {
        if self.r.chance(3) {
            let l = self.reword_once(l, around);
            return self.reword_once(&l, around);
        }
        self.reword_once(l, around)
    }
    fn reword_once(&mut self, l: &[u8], around: &[Vec<u8>]) -> Vec<u8> {
        let all: Vec<usize> = (0..l.len()).filter(|&i| wordy(&l[i]) && (i == 0 || !wordy(&l[i - 1]))).collect();
        if all.is_empty() {
            return self.line();
        }
        let pool = self.pool;
        let i = all[self.r.below(all.len())];
        let n = l[i..].iter().take_while(|c| wordy(c)).count();
        match self.r.below(12) {
            0 => return [l, b" ", &self.word()].concat(),
            1 if i > 0 => return [&l[..i - 1], &l[i + n..]].concat(),
            // A field, such as a date, from another line. A field is what one kind of separator leaves whole.
            2..=5 if !(around.is_empty() && pool.lines.is_empty()) => {
                let k = self.r.below(around.len() + pool.lines.len());
                let from = match one(&mut self.r, &pool.fresh.lines) {
                    Some(l) if self.r.chance(3) => l,
                    _ if k < around.len() => around[k].clone(),
                    _ => pool.lines[k - around.len()].clone(),
                };
                let mut seps: Vec<u8> = l.iter().copied().filter(|c| !wordy(c)).collect();
                seps.sort();
                seps.dedup();
                let sep = if seps.is_empty() { b' ' } else { seps[self.r.below(seps.len())] };
                let mut new: Vec<&[u8]> = l.split(|c| *c == sep).collect();
                let old: Vec<&[u8]> = from.split(|c| *c == sep).collect();
                let i = self.r.below(new.len());
                new[i] = old[self.r.below(old.len())];
                return new.join(&sep);
            }
            _ => {}
        }
        let old = std::str::from_utf8(&l[i..i + n]).ok().and_then(|s| s.parse::<i64>().ok());
        let new = match (old, self.r.below(4)) {
            (Some(k), 0) => format!("{:0n$}", k.saturating_add(1)).into(),
            (Some(k), 1) => format!("{:0n$}", k.saturating_sub(1).max(0)).into(),
            // Another number of the same length.
            (Some(_), 2) => (0..n).map(|_| b"0011239"[self.r.below(7)]).collect(),
            _ => self.word(),
        };
        [&l[..i], &new, &l[i + n..]].concat()
    }
    fn input(&mut self) -> Vec<Vec<u8>> {
        (0..self.r.below(10)).map(|_| self.line()).collect()
    }
    /// `other`: lines of another input that reached new code.
    fn mutate_input(&mut self, v: &[Vec<u8>], other: &[Vec<u8>]) -> Vec<Vec<u8>> {
        let mut v = v.to_vec();
        if v.len() > 3 && self.r.chance(2) {
            // The start alone: it takes less time, and what is added comes soon.
            v.truncate(2 + self.r.below(v.len() - 2));
        }
        for _ in 0..1 + self.r.below(3) {
            let i = self.r.below(v.len());
            match self.r.below(12) {
                8..=11 if !other.is_empty() => {
                    let a = self.r.below(other.len());
                    let n = if self.r.chance(2) { 1 } else { 1 + self.r.below(other.len() - a) };
                    let at = if self.r.chance(2) { v.len() } else { self.r.below(v.len() + 1) };
                    let mut new = other[a..a + n].to_vec();
                    if self.r.chance(2) {
                        let k = self.r.below(n);
                        new[k] = self.reword(&new[k].clone(), &v);
                    }
                    v.splice(at..at, new);
                }
                0 if v.len() > 1 => {
                    v.remove(i);
                }
                1 if v.len() > 1 => {
                    let j = self.r.below(v.len());
                    v.swap(i, j);
                }
                2 if !v.is_empty() => {
                    let l = v[self.r.below(v.len())].clone();
                    v.insert(i, l);
                }
                3..=7 if !v.is_empty() => v[i] = self.reword(&v[i].clone(), &v),
                _ => {
                    let l = self.line();
                    v.insert(self.r.below(v.len() + 1), l);
                }
            }
        }
        v.truncate(40);
        v
    }
    /// Where the program compared a part of the input with something else, that takes its place.
    fn steer(&mut self, all: &Val, notes: &[Note]) -> Option<Val> {
        let text = |v: &Val| match v {
            Val::Int(i) => i.to_string().into_bytes(),
            v => v.text().to_vec(),
        };
        for _ in 0..16 {
            let Note { is: a, other: b, .. } = &notes[self.r.below(notes.len())];
            // Which of the two is the input?
            for (from, to) in [(a, b), (b, a)] {
                let to = match to {
                    Val::Int(i) => Val::Int(i.wrapping_add([0, 0, 1, -1][self.r.below(4)])),
                    v => v.clone(),
                };
                let (old, new) = (text(from), text(&to));
                let count = |v: &Val| match v {
                    Val::Str(s) => places(s, &old).len(),
                    v => v.same(from) as usize,
                };
                let mut n = 0;
                altered(all, &mut |v| {
                    n += count(v);
                    None
                });
                if n == 0 {
                    continue;
                }
                // One of the places.
                let mut k = self.r.below(n);
                return Some(altered(all, &mut |v| {
                    let here = count(v);
                    let hit = k < here;
                    let r = hit.then(|| match v {
                        Val::Str(s) => {
                            let i = places(s, &old)[k];
                            Val::str([&s[..i], &new, &s[i + old.len()..]].concat())
                        }
                        _ => to.clone(),
                    });
                    k = if hit { usize::MAX } else { k.saturating_sub(here) };
                    r
                }));
            }
        }
        None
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
                match self.r.below(8) {
                    5 | 6 => s = vec![self.reword(&s.concat(), &[])],
                    // A part falls out: `{"a": 1}` becomes `{}`.
                    7 if !s.is_empty() => {
                        let n = 1 + self.r.below(s.len() - i);
                        s.drain(i..i + n);
                    }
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
    /// The lines on stdin, for functions that read them.
    pub input: Rc<Vec<Vec<u8>>>,
    /// Files that the function may find, or miss. The seed decides about others.
    pub files: Rc<Vec<Named>>,
}

/// Every text and number in a value, keys included, once for each place.
fn atoms(v: &Val, out: &mut Vec<Val>) {
    match v {
        Val::Int(_) | Val::Str(_) => out.push(v.clone()),
        Val::Arr(x) | Val::Struct(x) | Val::Enum(_, Some(x)) => x.iter().for_each(|x| atoms(x, out)),
        Val::Some(x) => atoms(x, out),
        Val::Map(m) => m.iter().for_each(|(k, x)| {
            atoms(&k.val(), out);
            atoms(x, out);
        }),
        _ => {}
    }
}

/// How big the numbers and texts of an input are, for each argument and for what is on stdin.
fn weight(k: &Case) -> Vec<u64> {
    let of = |v: &Val| if let Val::Int(i) = v { 64 - i.unsigned_abs().leading_zeros() as u64 } else { 8 * v.text().len() as u64 };
    let one = |v: &Val| {
        let mut all = vec![];
        atoms(v, &mut all);
        all.iter().map(of).sum()
    };
    k.args.iter().map(one).chain(Some(k.input.iter().map(|l| 8 * l.len() as u64).sum())).collect()
}

/// How many entries each list and map in a value has: none, one, two or more. Those inside of
/// another list or map count together.
fn fill(v: &Val, at: u64, out: &mut Vec<(u64, u8)>) {
    let below = |i: usize| (at ^ (i as u64 + 1)).wrapping_mul(0x100000001b3);
    match v {
        Val::Struct(x) => x.iter().enumerate().for_each(|(i, x)| fill(x, below(i), out)),
        Val::Enum(t, Some(x)) => x.iter().enumerate().for_each(|(i, x)| fill(x, below(100 + 20 * *t as usize + i), out)),
        Val::Some(x) => fill(x, below(90), out),
        Val::Arr(x) => {
            out.push((at, x.len().min(3) as u8));
            x.iter().take(8).for_each(|x| fill(x, below(91), out));
        }
        Val::Map(m) => {
            out.push((at, m.len().min(3) as u8));
            m.iter().take(8).for_each(|(_, x)| fill(x, below(92), out));
        }
        _ => {}
    }
}

/// The same value with some of its texts and numbers replaced.
fn altered(v: &Val, f: &mut dyn FnMut(&Val) -> Option<Val>) -> Val {
    let mut all = |x: &Vec<Val>| Rc::new(x.iter().map(|x| altered(x, f)).collect::<Vec<_>>());
    match v {
        Val::Arr(x) => Val::Arr(all(x)),
        Val::Struct(x) => Val::Struct(all(x)),
        Val::Enum(t, Some(x)) => Val::Enum(*t, Some(all(x))),
        Val::Some(x) => Val::some(altered(x, f)),
        Val::Map(m) => {
            let mut n = OMap::default();
            m.iter().for_each(|(k, x)| n.insert(Key::of(&altered(&k.val(), f)), altered(x, f)));
            Val::Map(Rc::new(n))
        }
        Val::Int(_) | Val::Str(_) => f(v).unwrap_or_else(|| v.clone()),
        _ => v.clone(),
    }
}

/// The same value with one text or number replaced everywhere.
fn renamed(v: &Val, from: &Val, to: &Val) -> Val {
    altered(v, &mut |x| x.same(from).then(|| to.clone()))
}

/// Where a word or a field stands in a text.
fn places(text: &[u8], word: &[u8]) -> Vec<usize> {
    let n = word.len();
    if n == 0 || n > text.len() {
        return vec![];
    }
    let free = |i: usize| i == 0 || i == text.len() || !(wordy(&text[i - 1]) && wordy(&text[i]));
    (0..=text.len() - n).filter(|&i| text[i..i + n] == *word && free(i) && free(i + n)).collect()
}

/// Plainer names for texts and numbers that occur more than once, which have to change together.
fn plainer(c: &Case) -> Vec<Case> {
    let mut all = vec![];
    c.args.iter().for_each(|v| atoms(v, &mut all));
    let twice: Vec<&Val> = (0..all.len()).filter(|&i| all[i + 1..].iter().any(|v| v.same(&all[i])) && !all[..i].iter().any(|v| v.same(&all[i]))).map(|i| &all[i]).collect();
    let mut out = vec![];
    for v in twice {
        let short: Vec<Val> = match v {
            Val::Str(s) if s.count() > 1 => ["a", "b", "c", "d"].map(Val::str).into(),
            Val::Int(i) if i.unsigned_abs() > 4 => (1..5).map(Val::Int).collect(),
            _ => continue,
        };
        for to in short.iter().filter(|x| !all.iter().any(|v| v.same(x))) {
            out.push(Case { args: c.args.iter().map(|x| renamed(x, v, to)).collect(), ..c.clone() });
        }
    }
    out
}

pub fn shrink(p: &Prog, f: usize, c: Case, mut bad: impl FnMut(&Case) -> bool) -> Case {
    let mut c = c;
    let mut budget = 1500;
    'again: loop {
        for d in plainer(&c) {
            if budget == 0 {
                return c;
            }
            budget -= 1;
            if bad(&d) {
                c = d;
                continue 'again;
            }
        }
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
        let mut xs = vec![];
        smaller(p, &Ty::Arr(Rc::new(Ty::Str)), &Val::arr(c.input.iter().map(|l| Val::str(l.clone())).collect()), &mut xs);
        for x in xs {
            if budget == 0 {
                return c;
            }
            budget -= 1;
            let d = Case { input: Rc::new(x.items().iter().map(|l| l.text().to_vec()).collect()), ..c.clone() };
            if bad(&d) {
                c = d;
                continue 'again;
            }
        }
        for (i, (name, text)) in c.files.iter().enumerate() {
            let Some(text) = text else { continue };
            let lines: Vec<&[u8]> = text.split_inclusive(|c| *c == b'\n').collect();
            let n = lines.len();
            let less = (n > 1).then(|| [lines[..n / 2].concat(), lines[n / 2..].concat()]).into_iter().flatten();
            let less = less.chain((0..n.min(40)).map(|i| [&lines[..i], &lines[i + 1..]].concat().concat())).map(Some);
            for x in std::iter::once(None).chain(less).collect::<Vec<_>>() {
                if budget == 0 {
                    return c;
                }
                budget -= 1;
                let mut files = c.files.to_vec();
                files[i] = (name.clone(), x);
                let d = Case { files: Rc::new(files), ..c.clone() };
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
    /// It looked at something that is gone.
    Gone,
}

#[derive(Debug)]
pub struct Out {
    pub end: End,
    pub muts: Vec<Val>,
    pub log: Vec<Req>,
    /// Files as the function found them, and those that it wrote as it left them.
    pub read: Vec<Named>,
    pub wrote: Vec<Named>,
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
    /// Which numbers and texts the function compares when it runs, where that can lead to new code.
    fn compares(&mut self, c: &Case, limit: u64, calls: &Rc<Vec<Vec<Vec<Val>>>>) -> Vec<Note> {
        self.vm.notes = Some(Notes::new(calls.clone()));
        self.run(c, limit);
        self.vm.notes.take().unwrap().all()
    }
    pub fn run(&mut self, c: &Case, limit: u64) -> Out {
        self.vm.reset();
        self.vm.limit = limit;
        let eff = self.vm.p.fns[self.f].eff != 0;
        if eff {
            self.vm.world = Box::new(Virtual::given(c.seed, self.texts.clone(), c.input.clone(), &c.files));
        }
        let (r, muts) = self.vm.enter(self.f, c.args.clone());
        let Story { log, read, wrote } = if eff { self.vm.world.story() } else { Story::default() };
        let end = match r {
            Ok(v) => End::Done(v),
            Err(e) => match *e {
                Stop::Fail(m) => End::Fail(m.to_vec()),
                Stop::Trap(t) if t.kind == "depth" => End::Limit,
                Stop::Trap(t) => End::Trap(t),
                Stop::Hole(..) => End::Hole,
                Stop::Limit | Stop::Halt(_) => End::Limit,
                Stop::Gone => End::Gone,
            },
        };
        Out { end, muts, log, read, wrote, steps: self.vm.steps }
    }
    /// The call as code, what was on stdin, and which files there were.
    pub fn call(&self, c: &Case) -> String {
        let quoted = |s: &[u8]| lit(self.vm.p, &Ty::Str, &Val::str(s));
        let mut o = self.vm.literal_call(self.f, &c.args);
        if !c.input.is_empty() {
            o += &format!(" with stdin {}", quoted(&[c.input.join(&b'\n'), vec![b'\n']].concat()));
        }
        for (name, text) in c.files.iter() {
            match text {
                Some(t) => o += &format!(", file {} is {}", quoted(name), quoted(t)),
                None => o += &format!(", no file {}", quoted(name)),
            }
        }
        o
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
        let mut files: Vec<u32> = lines.iter().map(|l| l >> LINE_BITS).collect();
        files.sort();
        files.dedup();
        self.vm.ran = files.into_iter().map(|f| (f, vec![false; last + 1])).collect();
    }
    /// What ran so far. From now on, nothing has.
    fn take(&mut self) -> Seen {
        let ran = self.vm.ran.iter().map(|r| (r.0, vec![false; r.1.len()])).collect();
        let cov = vec![false; self.vm.cov.len()];
        Seen(std::mem::replace(&mut self.vm.cov, cov), std::mem::replace(&mut self.vm.ran, ran))
    }
    /// This ran as well.
    fn put(&mut self, s: &Seen) {
        join((&mut self.vm.cov, &mut self.vm.ran), s);
    }
    /// Edited lines with a statement that never started, or with a loop or arm never entered.
    fn untested(&self, e: &Edited) -> Vec<u32> {
        let p = self.vm.p;
        let ran = |l: u32| self.vm.ran.iter().any(|r| r.0 == l >> LINE_BITS && r.1.get((l & ((1 << LINE_BITS) - 1)) as usize) == Some(&true));
        // Where the statements start in the function that a line belongs to.
        let mut starts: HashMap<usize, Vec<u32>> = HashMap::new();
        let mut out = vec![];
        for &l in &e.lines {
            let of = (0..p.fns.len()).filter(|&i| p.fns[i].line >> LINE_BITS == l >> LINE_BITS && p.fns[i].line <= l);
            let Some(f) = of.max_by_key(|&i| p.fns[i].line) else { continue };
            let starts = starts.entry(f).or_insert_with(|| {
                let mut s = vec![];
                visit(&p.fns[f].body, &mut |v| {
                    if let V::Line(l) = v {
                        s.push(l);
                    }
                });
                s
            });
            // A line inside a longer statement counts as that statement.
            let missed = starts.iter().filter(|&&s| s <= l).max().is_some_and(|&s| !ran(s) && !e.dead.lines.contains(&s));
            let arm = |i: u32| p.branches[i as usize].said.is_none() && p.branches[i as usize].name != "default used";
            let (a, b) = p.fns[f].br;
            if missed || (a..b).any(|i| p.branches[i as usize].line == l && arm(i) && !self.vm.cov[i as usize] && !e.dead.ways.contains(&i)) {
                out.push(l);
            }
        }
        out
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
            End::Gone => "needs something that is gone".into(),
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
    seeds: Vec<Case>,
    corpus: Vec<Case>,
    /// For each of those: what the versions compared while they ran.
    notes: Vec<[Vec<Note>; 2]>,
    i: usize,
    max: usize,
    /// Does the function read stdin, and does it use files?
    io: bool,
    fs: bool,
    /// Files that it wrote in some case: the form that it may expect when it reads them.
    known: Vec<Named>,
    /// Names of files that it only read.
    asked: Vec<Vec<u8>>,
}

/// What the functions of a program are called with while its examples and its `main` run. A state
/// that the program has built itself fits together, which a random one seldom does.
#[derive(Clone, Debug, Default)]
pub struct Met {
    calls: Vec<Calls>,
    /// A few of those for each function.
    typical: Rc<Vec<Vec<Vec<Val>>>>,
    /// Input for `main` that reached new code.
    inputs: Vec<Case>,
}

#[derive(Clone, Debug, Default)]
struct Calls {
    /// From runs that reached new code, and some from other runs.
    good: Vec<Vec<Val>>,
    some: Vec<Vec<Val>>,
    seen: HashSet<u64>,
}

impl Calls {
    fn add(&mut self, args: Vec<Val>, good: bool, r: &mut Rng) {
        let mut h = FastHash::default();
        args.iter().for_each(|v| v.print(&mut h));
        if args.is_empty() || !self.seen.insert(h.finish()) {
            return;
        }
        if good && self.good.len() < 300 {
            self.good.push(args);
        } else if self.some.len() < 200 {
            self.some.push(args);
        } else if let Some(x) = self.some.get_mut(r.below(self.seen.len())) {
            *x = args;
        }
    }
}

fn typical(calls: &[Calls]) -> Rc<Vec<Vec<Vec<Val>>>> {
    // Those from examples come first.
    let some = |c: &Calls| c.good.iter().take(6).chain(c.good.iter().skip(6).step_by(c.good.len() / 3 + 1)).cloned().collect();
    Rc::new(calls.iter().map(some).collect())
}

fn met(p: &Prog) -> &Met {
    p.met.get_or_init(|| {
        let mut out = Met { calls: vec![Calls::default(); p.fns.len()], ..Met::default() };
        let mut rng = Rng::new(0x3e7);
        let mut take = |calls: &mut Vec<Calls>, vm: &mut Vm, good: bool| {
            for (c, w) in calls.iter_mut().zip(vm.watched.drain(..)) {
                w.into_iter().for_each(|a| c.add(a, good, &mut rng));
            }
        };
        for (i, h) in p.fns.iter().enumerate().filter(|f| !f.1.ex.is_empty()) {
            let mut pool = Pool::default();
            pool.mine(p, i);
            let mut r = Runner::new(p, i, &pool);
            r.vm.watch = 200;
            for x in &h.ex {
                r.vm.reset();
                r.vm.limit = 2_000_000;
                r.vm.world = Box::new(Virtual::new(1, pool.texts()));
                let _ = r.vm.example(i, x);
            }
            take(&mut out.calls, &mut r.vm, true);
        }
        out.typical = typical(&out.calls);
        let Some(m) = p.find("main") else { return out };
        let mut pool = Pool::default();
        pool.mine(p, m);
        pool.fresh = p.fresh.get().cloned().unwrap_or_default();
        let mut s = Search::over(p, m, &pool, 3000);
        let (most, long) = match pool.fresh.ways.is_empty() {
            true if p.brief.get() => (400, 1_000_000),
            true => (3000, 6_000_000),
            false => (6000, 20_000_000),
        };
        let mut first = samples(p).iter().map(|l| Case { args: vec![], seed: 1, input: Rc::new(l.clone()), files: Rc::default() });
        let mut r = Runner::new(p, m, &pool);
        let (mut seen, mut total, mut last) = (0, 0, 0);
        let mut fills: HashSet<(usize, u64, u8)> = HashSet::new();
        let mut steps = vec![];
        for i in 0..most {
            if total > long || i > last + most / 2 || i >= 3000 && pool.fresh.ways.iter().all(|&w| r.vm.cov[w]) {
                break;
            }
            let given = first.next();
            let mut good = given.is_some();
            let c = given.unwrap_or_else(|| s.next());
            r.vm.watch = 40;
            let o = r.run(&c, CASE_LIMIT / 8);
            r.vm.watch = 0;
            s.learn(&o);
            total += o.steps;
            steps.push(o.steps);
            if i == 12 && steps.iter().all(|s| *s == steps[0]) {
                // It does not look at its input.
                break;
            }
            let now = r.vm.cov.iter().filter(|b| **b).count();
            let new = now > seen;
            good |= new;
            // A state with more in it than any before can lead further, too.
            let mut more = false;
            for (f, calls) in r.vm.watched.iter().enumerate() {
                for a in calls {
                    let mut all = vec![];
                    a.iter().enumerate().for_each(|(i, v)| fill(v, i as u64, &mut all));
                    all.into_iter().for_each(|(at, n)| more |= fills.insert((f, at, n)));
                }
            }
            good |= more;
            if !good {
                r.vm.watched.iter_mut().for_each(|w| w.truncate(if i % 4 == 0 { 5 } else { 0 }));
            }
            take(&mut out.calls, &mut r.vm, good);
            if new || more {
                (seen, last) = (now, i);
                out.typical = typical(&out.calls);
                let notes = r.compares(&c, CASE_LIMIT / 8, &out.typical);
                s.keep(&c, [notes, vec![]], [&r.vm.cov, &[]]);
                out.inputs.push(c);
            }
        }
        out
    })
}

/// Numbers beyond this are far from any that these functions get when their programs run, and from
/// any in their code. If they are hardly called there, nothing is known, and no number is too large.
fn beyond(p: &Prog, f: usize, q: &Prog, g: usize, pool: &Pool) -> u64 {
    let real: Vec<&Vec<Val>> = seeds(p, f).chain(seeds(q, g)).collect();
    if real.len() < 20 {
        return u64::MAX;
    }
    let mut all = vec![];
    real.into_iter().flatten().for_each(|v| atoms(v, &mut all));
    let most = all.iter().filter_map(|v| if let Val::Int(i) = v { Some(i.unsigned_abs()) } else { None }).max();
    let named = pool.ints.iter().map(|i| i.unsigned_abs()).max();
    most.max(named).unwrap_or(0).saturating_mul(16).max(1 << 20)
}

fn seeds(p: &Prog, f: usize) -> impl Iterator<Item = &Vec<Val>> {
    let c = &met(p).calls[f];
    c.good.iter().chain(&c.some)
}

impl<'a> Search<'a> {
    fn over(p: &'a Prog, f: usize, pool: &'a Pool, max: usize) -> Search<'a> {
        let g = Gen { p, r: Rng::new(0x5eed), pool, recent: vec![] };
        Search { seeds: vec![], g, f, corpus: vec![], notes: vec![], i: 0, max, io: p.fns[f].eff & IO != 0, fs: p.fns[f].eff & FS != 0, known: vec![], asked: vec![] }
    }
    pub fn new(p: &'a Prog, f: usize, pool: &'a Pool, max: usize) -> Search<'a> {
        let mut s = Search::over(p, f, pool, max);
        seeds(p, f).for_each(|a| s.seed(a.clone()));
        if p.fns[f].name == "main" {
            s.seeds.extend(met(p).inputs.iter().cloned());
        }
        s
    }
    fn seed(&mut self, args: Vec<Val>) {
        let input = Rc::new(if self.io { self.g.input() } else { vec![] });
        self.seeds.push(Case { args, seed: self.g.r.next(), input, files: Rc::default() });
    }
    /// What the function wrote in one case is there in others, at times with a word changed. A file
    /// that it only read gets lines such as they could be on stdin.
    fn files(&mut self) -> Rc<Vec<Named>> {
        let (known, all) = (self.known.len(), self.known.len() + self.asked.len());
        if all == 0 || self.g.r.chance(3) {
            return Rc::default();
        }
        let mut out: Vec<Named> = vec![];
        for _ in 0..1 + self.g.r.below(3) {
            let i = self.g.r.below(all);
            if i >= known {
                let name = self.asked[i - known].clone();
                if !out.iter().any(|f| f.0 == name) {
                    let mut text = self.g.input().join(&b'\n');
                    if !text.is_empty() && !self.g.r.chance(5) {
                        text.push(b'\n');
                    }
                    out.push((name, Some(text)));
                }
                continue;
            }
            let (name, text) = self.known[i].clone();
            let mut text = text.unwrap_or_default();
            if self.g.r.chance(3) {
                let mut lines: Vec<Vec<u8>> = text.split(|c| *c == b'\n').map(|l| l.to_vec()).collect();
                let i = self.g.r.below(lines.len());
                lines[i] = self.g.reword(&lines[i].clone(), &lines);
                text = lines.join(&b'\n');
            }
            if !out.iter().any(|f| f.0 == name) {
                out.push((name, Some(text)));
            }
        }
        Rc::new(out)
    }
    /// Learn from what the function did.
    pub fn learn(&mut self, o: &Out) {
        for f in &o.read {
            if self.asked.len() < 40 && !self.asked.contains(&f.0) && !self.known.iter().any(|k| k.0 == f.0) {
                self.asked.push(f.0.clone());
            }
        }
        for f in &o.wrote {
            if !self.known.contains(f) && f.1.as_ref().is_some_and(|t| t.len() < 2000) {
                self.asked.retain(|n| *n != f.0);
                if self.known.len() < 40 {
                    self.known.push(f.clone());
                } else {
                    let i = self.g.r.below(40);
                    self.known[i] = f.clone();
                }
            }
        }
    }
    pub fn next(&mut self) -> Case {
        // By turns, so that both are tried if each takes long.
        let i = self.i / 2;
        self.i += 1;
        let seed = self.g.r.next();
        if self.i % 2 == 1 && i < self.seeds.len() {
            return self.seeds[i].clone();
        }
        let i = self.i - self.seeds.len().min(self.i.div_ceil(2));
        let size = 1 + (i * 24 / self.max.max(1)).min(24) as i64;
        let p = self.g.p;
        let ps = &p.fns[self.f].params;
        self.g.recent.clear();
        if !self.corpus.is_empty() && (self.g.r.chance(2) || self.io && self.g.r.chance(2)) {
            // What reached new code last may be close to more.
            let n = self.corpus.len();
            let k = if self.g.r.chance(2) { n - 1 - self.g.r.below(n.min(4)) } else { self.g.r.below(n) };
            let Case { mut args, seed: before, mut input, mut files } = self.corpus[k].clone();
            let mut seed = seed;
            let notes = &self.notes[k][if self.notes[k][0].is_empty() || self.g.r.chance(2) { 1 } else { 0 }];
            if !notes.is_empty() && self.g.r.chance(2) {
                let lines = Val::arr(input.iter().map(|l| Val::str(l.clone())).collect());
                let mut all = Val::arr(vec![Val::arr(args.clone()), lines]);
                let mut n = 0;
                while let Some(v) = self.g.steer(&all, notes) {
                    (all, n) = (v, n + 1);
                    if n == 3 || self.g.r.chance(2) {
                        break;
                    }
                }
                args = all.items()[0].items().to_vec();
                input = Rc::new(all.items()[1].items().iter().map(|l| l.text().to_vec()).collect());
                if n > 0 && !self.g.r.chance(3) {
                    return Case { args, seed: before, input, files };
                }
            }
            if self.io {
                let other = self.corpus[self.g.r.below(self.corpus.len())].input.clone();
                input = Rc::new(self.g.mutate_input(&input, &other));
            }
            if self.io || self.fs {
                if !self.g.r.chance(4) {
                    seed = before;
                } else {
                    files = self.files();
                }
            }
            if !args.is_empty() {
                for _ in 0..1 + self.g.r.below(2) {
                    let j = self.g.r.below(args.len());
                    args[j] = self.g.mutate(&ps[j].ty, &args[j].clone(), size);
                }
            }
            return Case { args, seed, input, files };
        }
        let args = ps.iter().map(|q| self.g.val(&q.ty, size, 0)).collect();
        let input = Rc::new(if self.io { self.g.input() } else { vec![] });
        Case { args, seed, input, files: self.files() }
    }
    /// This input reached new code. While it ran, these were compared. What was reached by now, in
    /// one version or two, is no longer worth a try.
    pub fn keep(&mut self, c: &Case, notes: [Vec<Note>; 2], reached: [&[bool]; 2]) {
        self.corpus.push(c.clone());
        self.notes.push(notes);
        for (n, done) in self.notes.iter_mut().flat_map(|n| n.iter_mut().zip(reached)) {
            n.retain(|n| n.ways == (0, 0) || (n.ways.0..n.ways.1).any(|w| !done[w as usize]));
        }
    }
    pub fn big(&mut self, n: i64) -> Case {
        let p = self.g.p;
        self.g.recent.clear();
        let args = p.fns[self.f].params.iter().map(|q| self.g.big(&q.ty, n)).collect();
        let input = if self.io { (0..n).map(|_| self.g.line()).collect() } else { vec![] };
        Case { args, seed: self.g.r.next(), input: Rc::new(input), files: Rc::default() }
    }
}

const CASE_LIMIT: u64 = 400_000;

/// Long runs get a quarter of the steps, so that short ones have their turn.
struct Quota {
    budget: u64,
    total: u64,
    runs: u64,
    long: u64,
    spent: u64,
    /// How many steps the next run may take.
    limit: u64,
}

impl Quota {
    fn new(budget: u64) -> Quota {
        Quota { budget, total: 0, runs: 0, long: 0, spent: 0, limit: CASE_LIMIT }
    }
    fn ran(&mut self, steps: u64) {
        self.total += steps;
        self.runs += 1;
        if steps > self.limit.min(CASE_LIMIT / 16) {
            self.long += 1;
            self.spent += steps;
        }
        // If nearly all of them are long, that is how they are.
        self.limit = CASE_LIMIT;
        if self.spent * 4 > self.budget && self.long * 8 < self.runs * 7 {
            let short = (self.total - self.spent) / (self.runs - self.long);
            self.limit = (short * 8).clamp(CASE_LIMIT / 200, CASE_LIMIT / 16);
        }
    }
}

/// For a second try, if the old version did not finish.
const LONG_LIMIT: u64 = 12_000_000;

/// Steps for making a counterexample smaller.
const SHRINK_LIMIT: u64 = 6_000_000;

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
                Stop::Gone => unreachable!(),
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
    let mut s = Search::new(p, f, &pool, 600 * effort);
    // What the program itself does comes on top of the inputs that are made up.
    let max = 600 * effort + s.seeds.len();
    let mut r = Runner::new(p, f, &pool);
    let (mut ran, mut tried, mut limited) = (0, 0, 0);
    let mut quota = Quota::new(4_000_000 * effort as u64);
    let mut overflow: Option<J> = None;
    let mut seen = 0;
    while ran < max && tried < max * 12 && quota.total < quota.budget {
        tried += 1;
        let c = s.next();
        if !r.admits(&c) {
            continue;
        }
        let o = r.run(&c, quota.limit);
        s.learn(&o);
        ran += 1;
        quota.ran(o.steps);
        match &o.end {
            End::Trap(t) if t.kind == "overflow" => {
                // Any sum overflows if its parts are absurd.
                let mut all = vec![];
                c.args.iter().for_each(|v| atoms(v, &mut all));
                let sane = all.iter().all(|v| !matches!(v, Val::Int(i) if i.unsigned_abs() > 1 << 32));
                if overflow.is_none() && sane {
                    let c = shrink(p, f, c, |c| r.admits(c) && matches!(r.run(c, CASE_LIMIT).end, End::Trap(t) if t.kind == "overflow"));
                    if let End::Trap(t) = r.run(&c, CASE_LIMIT).end {
                        overflow = Some(trap_json(p, f, r.call(&c), &t));
                    }
                }
                continue;
            }
            End::Trap(t) => {
                let k = t.kind;
                let c = shrink(p, f, c, |c| r.admits(c) && matches!(r.run(c, CASE_LIMIT).end, End::Trap(t) if t.kind == k));
                if let End::Trap(t) = r.run(&c, CASE_LIMIT).end {
                    out.failures.push(trap_json(p, f, r.call(&c), &t));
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
            let notes = r.compares(&c, CASE_LIMIT, &met(p).typical);
            s.keep(&c, [notes, vec![]], [&r.vm.cov, &[]]);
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
        // Each thread runs the program for itself, and `check` has to be quick.
        l.prog.brief.set(true);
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

/// Are two floats the same, up to this relative tolerance?
fn close(tol: f64) -> impl Fn(f64, f64) -> bool {
    move |x, y| x == y || x.is_nan() && y.is_nan() || (tol > 0.0 && (x - y).abs() <= tol * x.abs().max(y.abs()).max(1.0))
}

fn agree(a: &Out, b: &Out, mode: Mode, tol: f64) -> bool {
    let feq = close(tol);
    let r = match (&a.end, &b.end) {
        // The old version did not finish: nothing to compare.
        (End::Limit | End::Gone, _) => return true,
        (End::Hole, _) => return true,
        // The caller can handle the one, and the other stops the program.
        (End::Fail(_), End::Trap(_)) => return false,
        (End::Trap(_) | End::Fail(_), _) if mode == Mode::Extend => return true,
        (End::Done(x), End::Done(y)) => {
            x.eq_by(y, &feq) && a.muts.len() == b.muts.len() && a.muts.iter().zip(&b.muts).all(|(x, y)| x.eq_by(y, &feq))
        }
        (End::Fail(x), End::Fail(y)) => x == y,
        (End::Trap(_), End::Trap(_)) => return true,
        _ => false,
    };
    r && same_log(&a.log, &b.log)
}

/// The same effects? Two prints say the same as one with both lines.
pub fn same_log(a: &[Req], b: &[Req]) -> bool {
    let joined = |l: &[Req]| {
        let mut out: Vec<Req> = vec![];
        for r in l {
            match (out.last_mut(), r) {
                (Some(Req::Print(t)), Req::Print(s)) | (Some(Req::Eprint(t)), Req::Eprint(s)) => {
                    t.push(b'\n');
                    t.extend(s);
                }
                _ => out.push(r.clone()),
            }
        }
        out
    };
    a == b || joined(a) == joined(b)
}

#[derive(Default)]
pub struct Comparison {
    /// Smallest input found on which the versions disagree: call, old, new.
    pub differs: Option<(String, String, String)>,
    pub differing: usize,
    pub cases: usize,
    /// Cases in which the old version looked at something that is gone.
    pub open: usize,
    /// Inputs on which the old version did not finish, so that nothing was compared.
    pub long: usize,
    /// A difference that is only about numbers that the program never has.
    pub huge: Option<String>,
    pub branches: (usize, usize),
    pub missed: Vec<String>,
    /// Edited lines that no input reached, in the old and the new version.
    pub untested: (Vec<u32>, Vec<u32>),
    /// Those of the new version among them that ran where the old one did not finish.
    pub alone: Vec<u32>,
    /// Edited lines of the new version that ran only where a difference was allowed.
    pub excused: Vec<u32>,
    /// Which branches ran, by id.
    pub ran: (Vec<bool>, Vec<bool>),
    /// For each rewritten comparison: did some input tell the two forms apart?
    pub told: Vec<bool>,
    pub steps: (u64, u64),
    /// Input size, old steps, new steps.
    pub growth: Vec<(i64, u64, u64)>,
    /// If a type or the signature changed: new parts and the value that each had in the inputs.
    pub with: Vec<(String, String)>,
    /// New parts that could hold anything.
    pub any: Vec<String>,
    pub renamed: Vec<String>,
    /// What could not be compared.
    pub lost: Vec<String>,
    /// New parts of `mut` parameters that the new version changes. If that alone makes it differ, `by` names one.
    pub sets: Vec<String>,
    pub by: Option<String>,
    /// Differences where the old version trapped or failed, and the new one doesn't trap instead of failing.
    pub rescued: usize,
    /// Cases inside the scope, and those among them that differ, with one of them.
    pub inside: (usize, usize),
    pub changes: Option<(String, String, String)>,
    /// All differences by kind, if asked for.
    pub kinds: Vec<Kind>,
}

/// Differences that look the same but for numbers and words of the input.
pub struct Kind {
    /// What makes others the same: two ways to see it, if a word is both in the input and the program's own.
    pub keys: Vec<String>,
    pub cases: usize,
    /// The smallest input found, and the first thing that differs there. Empty if there were too many kinds.
    pub call: String,
    pub old: String,
    pub new: String,
    /// The new version crashes: where. And the old one.
    pub trap: Option<u32>,
    pub trapped: Option<u32>,
}

/// For more kinds than this, no small example is looked for.
const MOST_KINDS: usize = 12;

/// Everything that a run shows, piece by piece: each line printed, each other effect, and how it ended.
fn pieces(p: &Prog, f: usize, o: &Out) -> Vec<String> {
    let mut all = vec![];
    for r in &o.log {
        match r {
            Req::Print(t) => all.extend(String::from_utf8_lossy(t).split('\n').map(String::from)),
            Req::WriteFile(f, t) | Req::AppendFile(f, t) => {
                let how = if matches!(r, Req::WriteFile(..)) { "writes" } else { "appends to" };
                all.push(format!("{} {}", how, String::from_utf8_lossy(f)));
                all.extend(String::from_utf8_lossy(t).split('\n').map(|l| format!("in {}: {}", String::from_utf8_lossy(f), l)));
            }
            r => all.push(r.json().text()),
        }
    }
    match &o.end {
        End::Done(v) => {
            let h = &p.fns[f];
            if h.ret != Ty::Unit {
                all.push(lit(p, &h.ret, v));
            }
            let names = h.params.iter().enumerate().filter(|x| x.1.mutable);
            all.extend(names.zip(&o.muts).map(|((i, q), v)| format!("{} = {}", h.slots[i].name, lit(p, &q.ty, v))));
        }
        End::Fail(m) => all.push(format!("fails: {}", String::from_utf8_lossy(m))),
        End::Trap(t) => all.push(format!("CRASHES at {}: {}", p.at(t.line), t.msg)),
        End::Hole => all.push("reaches a hole".into()),
        End::Limit => all.push("does not finish".into()),
        End::Gone => {}
    }
    all
}

pub fn alike(a: &[String], b: &[String]) -> bool {
    a.iter().any(|x| b.contains(x))
}

/// The first piece that differs.
fn apart(a: Vec<String>, b: Vec<String>) -> (String, String) {
    let i = a.iter().zip(&b).take_while(|(x, y)| x == y).count();
    let at = |v: &[String]| v.get(i).cloned().unwrap_or("(nothing)".into());
    (at(&a), at(&b))
}

/// Words, numbers and what is between them.
fn split_words(t: &str) -> Vec<&str> {
    let kind = |c: char| if c.is_ascii_digit() { 1 } else if c.is_alphanumeric() || c == '_' { 2 } else { 3 };
    let mut v = vec![];
    let (mut at, mut last) = (0, 0);
    for (i, c) in t.char_indices() {
        if i > 0 && (kind(c) == 3 || kind(c) != last) {
            v.push(&t[at..i]);
            at = i;
        }
        last = kind(c);
    }
    v.extend((at < t.len()).then(|| &t[at..]));
    v
}

/// What makes two differences alike. Numbers don't count, nor words that only the input has. If
/// the program has a word too, it counts where the two versions differ, and may count elsewhere.
fn kind_of(old: &str, new: &str, crash: bool, input: &[Vec<u8>], own: &[Vec<u8>]) -> Vec<String> {
    let lines: Vec<_> = input.iter().map(|l| String::from_utf8_lossy(l)).collect();
    let given: Vec<&str> = lines.iter().flat_map(|l| split_words(l)).collect();
    let (a, b) = (split_words(old), split_words(new));
    let head = a.iter().zip(&b).take_while(|(x, y)| x == y).count();
    let shape = |ws: &[&str], mine: bool| -> String {
        let word = |(i, w): (usize, &&str)| {
            let c = w.chars().next().unwrap();
            let number = |i: usize| ws.get(i).is_some_and(|w| w.as_bytes()[0].is_ascii_digit());
            if *w == "-" && number(i + 1) && (i == 0 || !wordy(ws[i - 1].as_bytes().last().unwrap())) {
                return String::new();
            }
            let varies = c.is_ascii_digit() || c.is_alphanumeric() && given.contains(w) && (i < head && !mine || !own.iter().any(|o| o == w.as_bytes()));
            if varies { "_".to_string() } else { w.to_string() }
        };
        ws.iter().enumerate().map(word).collect()
    };
    // For a crash it matters where it is, not what came before.
    let mut keys: Vec<String> = [true, false].map(|m| if crash { shape(&b, m) } else { format!("{} -> {}", shape(&a, m), shape(&b, m)) }).into();
    keys.dedup();
    keys
}

impl Comparison {
    pub fn evidence(&self) -> Vec<(&'static str, J)> {
        let mut v = vec![("cases", self.cases.into())];
        if self.open > 0 {
            v.push(("undecided", self.open.into()));
        }
        if self.long > 0 {
            v.push(("unfinished", format!("the old version did not finish on {} more inputs, so nothing was compared there", self.long).into()));
        }
        if self.branches.1 > 0 {
            v.push(("branches", format!("{}/{}", self.branches.0, self.branches.1).into()));
        }
        if !self.missed.is_empty() {
            v.push(("never_reached", J::A(self.missed.iter().take(4).map(|m| m.clone().into()).collect())));
        }
        if !self.with.is_empty() {
            v.push(("with", J::O(self.with.iter().map(|w| (w.0.clone(), w.1.clone().into())).collect())));
        }
        if let Some(h) = &self.huge {
            v.push(("huge", h.clone().into()));
        }
        for (k, l) in [("any", &self.any), ("sets", &self.sets), ("renamed", &self.renamed), ("not_compared", &self.lost)] {
            if !l.is_empty() {
                v.push((k, J::A(l.iter().map(|x| x.clone().into()).collect())));
            }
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
    /// If a type or the signature changed: new parts can hold anything. Otherwise each has one
    /// value, with which the new version is most like the old one.
    pub free: bool,
    /// The new version must leave new parts of its `mut` parameters as they are.
    pub keep: bool,
    /// What can be compared is enough.
    pub part: bool,
    /// A function of the new program that says for which inputs the versions may differ.
    pub scope: Option<usize>,
    /// Sort all differences by kind.
    pub kinds: bool,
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

/// What ran: branches by id, and lines by file.
#[derive(Clone)]
struct Seen(Vec<bool>, Vec<(u32, Vec<bool>)>);

impl Seen {
    fn add(&mut self, more: &Seen) {
        join((&mut self.0, &mut self.1), more);
    }
}

fn join(to: (&mut Vec<bool>, &mut Vec<(u32, Vec<bool>)>), more: &Seen) {
    to.0.iter_mut().zip(&more.0).for_each(|(x, y)| *x |= y);
    to.1.iter_mut().flat_map(|r| &mut r.1).zip(more.1.iter().flat_map(|r| &r.1)).for_each(|(x, y)| *x |= y);
}

/// Both versions of a function, to be run on the same inputs.
struct Duel<'a, 'p> {
    a: Runner<'p>,
    b: Runner<'p>,
    /// Present if a type or the signature changed; then inputs are made for the new version.
    bridge: Option<&'a Bridge<'p>>,
    mode: Mode,
    tol: f64,
    scope: Option<Runner<'p>>,
    /// See `beyond`.
    huge: u64,
}

/// One input in both versions.
struct Round {
    old: Out,
    new: Out,
    fit: Fit,
    /// Nothing can be said: the old version looked at something that is gone, or one of them had to
    /// give up on this number, which the program never has.
    open: bool,
    /// What ran in the new version, if the old one did not finish. It counts for nothing yet.
    alone: Option<Seen>,
    huge: Option<i64>,
    /// Inside the scope, where a difference is no surprise.
    inside: bool,
    steps: u64,
}

impl<'a, 'p> Duel<'a, 'p> {
    fn new((p, f): (&'p Prog, usize), (q, g): (&'p Prog, usize), pool: &Pool, bridge: Option<&'a Bridge<'p>>, mode: Mode, tol: f64) -> Duel<'a, 'p> {
        let (mut a, b) = (Runner::new(p, f, pool), Runner::new(q, g, pool));
        a.vm.gone = bridge.is_some_and(|b| !b.lost.is_empty());
        let huge = beyond(p, f, q, g, pool);
        Duel { a, b, bridge, mode, tol, scope: None, huge }
    }
    /// `None`: the old version's `pre` rejects the input.
    fn run(&mut self, k: &Case, limit: u64) -> Option<Round> {
        self.race(k, limit, 1_000_000)
    }
    /// The new version may take this many steps more than 20 times those of the old one.
    fn race(&mut self, k: &Case, limit: u64, more: u64) -> Option<Round> {
        let pair;
        let (old, new) = match self.bridge {
            None => (k, k),
            Some(b) => {
                let (x, y) = b.args(&k.args);
                pair = (Case { args: x, ..k.clone() }, Case { args: y, ..k.clone() });
                (&pair.0, &pair.1)
            }
        };
        if !self.a.admits(old) {
            return None;
        }
        let told: Vec<bool> = self.a.vm.rivals.iter().chain(&self.b.vm.rivals).map(|r| r.told).collect();
        let x = self.a.run(old, limit);
        // Where the old one doesn't finish there is nothing to compare, only new code to reach.
        let before = matches!(x.end, End::Limit).then(|| self.b.take());
        let y = self.b.run(new, if matches!(x.end, End::Limit | End::Gone) { limit } else { x.steps.saturating_mul(20).saturating_add(more) });
        let alone = before.map(|s| {
            let now = self.b.take();
            self.b.put(&s);
            self.a.vm.rivals.iter_mut().chain(&mut self.b.vm.rivals).zip(told).for_each(|(r, t)| r.told = t);
            now
        });
        let mut fit = match self.bridge {
            Some(b) => b.agree(&x, &y, &new.args, self.mode, &close(self.tol)),
            None if agree(&x, &y, self.mode, self.tol) => Fit::Same,
            None => Fit::Differs,
        };
        let over = |e: &End| matches!(e, End::Trap(t) if t.kind == "overflow");
        let mut huge = None;
        if fit == Fit::Differs && (over(&x.end) || over(&y.end) || matches!(y.end, End::Limit)) {
            let mut all = vec![];
            new.args.iter().for_each(|v| atoms(v, &mut all));
            huge = all.iter().filter_map(|v| if let Val::Int(i) = v { Some(*i) } else { None }).find(|i| i.unsigned_abs() > self.huge);
        }
        if huge.is_some() {
            fit = Fit::Same;
        }
        // A condition that can't be told is not met. It may have one more parameter: what is on stdin.
        let inside = self.scope.as_mut().is_some_and(|s| {
            let more = s.vm.p.fns[s.f].params.len() > new.args.len();
            let text = Val::str(new.input.iter().flat_map(|l| [l, &b"\n"[..]].concat()).collect::<Vec<u8>>());
            let k = Case { args: new.args.iter().cloned().chain(more.then_some(text)).collect(), ..new.clone() };
            matches!(s.run(&k, limit).end, End::Done(Val::Bool(true)))
        });
        Some(Round { fit, open: matches!(x.end, End::Gone) || huge.is_some(), alone, huge, inside, steps: x.steps + y.steps, old: x, new: y })
    }
}

/// Give each new part the value with which the two versions differ least.
fn settle(bridge: &mut Bridge, p: &Prog, f: usize, q: &Prog, g: usize, pool: &Pool, mode: Mode, tol: f64) {
    let made = |t: &Ty| -> Vec<Val> {
        let all = q.fns.iter().enumerate().filter(|(_, h)| h.ret == *t && h.params.is_empty() && h.eff == 0 && !h.fails);
        all.take(3).filter_map(|(i, _)| match Runner::new(q, i, pool).run(&Case { args: vec![], seed: 0, input: Rc::default(), files: Rc::default() }, CASE_LIMIT).end {
            End::Done(v) => Some(v),
            _ => None,
        }).collect()
    };
    let choices = bridge.choices(&seeds(q, g).cloned().collect::<Vec<_>>(), &made);
    bridge.fixed = choices.iter().map(|(k, v)| (*k, v[0].clone())).collect();
    if choices.iter().all(|c| c.1.len() == 1) {
        return;
    }
    // What the old version was called with when it ran says more than random input: there a value that
    // makes no sense can be the best by accident.
    let real: Vec<&Vec<Val>> = seeds(p, f).collect();
    let real: Vec<&Vec<Val>> = real.iter().step_by(real.len() / 200 + 1).copied().collect();
    let more = if real.len() < 20 { 200 } else { 0 };
    // Counts no further than to `most`.
    let count = |b: &Bridge, most: usize| {
        let mut s = Search::over(q, g, pool, 200);
        let mut d = Duel::new((p, f), (q, g), pool, Some(b), mode, tol);
        let mut bad = 0;
        for i in 0..real.len() + more {
            let k = match real.get(i) {
                Some(k) => {
                    s.seed(b.carry(k));
                    s.seeds.pop().unwrap()
                }
                None => s.next(),
            };
            bad += d.race(&k, CASE_LIMIT / 8, CASE_LIMIT / 8).is_some_and(|r| r.fit == Fit::Differs) as usize;
            if bad >= most {
                break;
            }
        }
        bad
    };
    let mut best = count(bridge, usize::MAX);
    for (k, vs) in choices {
        for v in vs.into_iter().skip(1) {
            if best == 0 {
                return;
            }
            let before = bridge.fixed.insert(k, v).unwrap();
            let n = count(bridge, best);
            if n < best {
                best = n;
            } else {
                bridge.fixed.insert(k, before);
            }
        }
    }
}

pub fn compare(p: &Prog, f: usize, q: &Prog, g: usize, how: How) -> Comparison {
    let c = compare_as(p, f, q, g, how.clone(), true);
    if how.part && c.differs.is_some() && !c.renamed.is_empty() {
        // Perhaps those are not the same things under other names.
        let d = compare_as(p, f, q, g, how, false);
        if d.differs.is_none() {
            return d;
        }
    }
    c
}

fn compare_as(p: &Prog, f: usize, q: &Prog, g: usize, how: How, guess: bool) -> Comparison {
    let How { mode, tol, effort, growth, stop, edited, free, keep, scope, kinds, .. } = how;
    let mut pool = Pool::both(p, f, q, g);
    if let Some(s) = scope {
        pool.mine(q, s);
    }
    let mut c = Comparison::default();
    let mut bridge = (!comparable(p, f, q, g)).then(|| Bridge::guess(p, f, q, g, guess));
    if let Some(b) = &mut bridge {
        if free {
            c.any = b.added.iter().map(|a| a.1.clone()).chain(b.variants.iter().cloned()).collect();
        } else {
            settle(b, p, f, q, g, &pool, mode, tol);
            c.with = b.with();
        }
        (c.renamed, c.lost) = (b.renamed.clone(), b.lost.clone());
    }
    let bridge = bridge.as_ref();
    // The program that the inputs are made for.
    let (r, h) = if bridge.is_some() { (q, g) } else { (p, f) };
    let mut s = Search::new(r, h, &pool, 2000 * effort);
    // Examples of the other version are inputs worth trying too.
    match bridge {
        Some(b) => seeds(p, f).for_each(|k| s.seed(b.carry(k))),
        None => seeds(q, g).for_each(|k| s.seed(k.clone())),
    }
    let max = 2000 * effort + s.seeds.len();
    let mut d = Duel::new((p, f), (q, g), &pool, bridge, mode, tol);
    d.scope = scope.map(|s| Runner::new(q, s, &pool));
    d.a.follow(&edited.0.lines);
    d.b.follow(&edited.1.lines);
    d.a.vm.rivals = edited.0.rivals.clone();
    d.b.vm.rivals = edited.1.rivals.clone();
    let told = |d: &Duel| -> Vec<bool> { d.a.vm.rivals.iter().zip(&d.b.vm.rivals).map(|(x, y)| x.told || y.told).collect() };
    // Search longer while part of the edit has not run.
    let more = |d: &Duel, n: usize| n < max || (n < max * 8 && !(d.a.all_ran(&edited.0) && d.b.all_ran(&edited.1) && told(d).iter().all(|t| *t)));
    let differs = |f: &Fit| match f {
        Fit::Same => false,
        Fit::Differs => true,
        Fit::Touches(_) => keep,
    };
    let bad = |r: &Round| differs(&r.fit) && !r.inside;
    let enough = LONG_LIMIT * effort as u64;
    let first = |o: &Round| apart(pieces(p, f, &o.old), pieces(q, g, &o.new));
    let mut words = Pool::default();
    if kinds {
        words.mine_in(p, &p.reach(f), None);
        words.mine_in(q, &q.reach(g), None);
    }
    let own = &words.words;
    let key = |k: &Case, o: &Round| {
        let (x, y) = first(o);
        kind_of(&x, &y, matches!(o.new.end, End::Trap(_)) && y.starts_with("CRASHES"), &k.input, own)
    };
    // The smallest input like this one that `want` accepts, and what happens there.
    let smallest = |d: &mut Duel, k: &Case, lim: u64, want: &dyn Fn(&Case, &Round) -> bool| {
        // New parts keep the values that they were given.
        let mut k = Case { args: bridge.map_or(k.args.clone(), |b| b.args(&k.args).1), ..k.clone() };
        // The seed can't be read or made smaller; the files that it stands for can.
        k.files = Rc::new(d.run(&k, lim).map_or(vec![], |o| {
            let mut all = o.old.read;
            all.extend(o.new.read.into_iter().filter(|f| !o.old.wrote.iter().any(|g| g.0 == f.0)).filter(|f| !all.iter().any(|g| g.0 == f.0)).collect::<Vec<_>>());
            all
        }));
        let mut steps = 0;
        let mut still = |k: &Case| {
            if steps > SHRINK_LIMIT.max(lim * 5) || bridge.is_some_and(|b| !b.keeps(&k.args)) {
                return false;
            }
            let r = d.run(k, lim);
            steps += r.as_ref().map_or(0, |r| r.steps);
            r.is_some_and(|r| want(k, &r))
        };
        let k = if lim > enough { k } else { shrink(r, h, k, &mut still) };
        let o = d.run(&k, lim).unwrap();
        let call = if bridge.is_some() { d.b.call(&k) } else { d.a.call(&k) };
        let by = if let (Fit::Touches(k), Some(b)) = (&o.fit, bridge) { Some(b.name(*k).to_string()) } else { None };
        ((call, d.a.show(&o.old), d.b.show(&o.new)), by, first(&o))
    };
    let mut goal = max;
    let (mut tried, mut seen) = (0, 0);
    // What ran in the new version where it had to be like the old one, and where the old one did not finish.
    let mut proof = d.b.take();
    let mut alone = proof.clone();
    // Inputs on which the old version did not finish, and how big they are.
    let mut slow: Vec<(Vec<u64>, Case)> = vec![];
    // The biggest on which it did.
    let mut done = vec![0; p.fns[f].params.len().max(q.fns[g].params.len()) + 1];
    // For each branch of the new version: the smallest slow input that reaches it.
    let mut reach: Vec<Option<usize>> = vec![None; proof.0.len()];
    // They get a second try at the end, with more steps. With a branch: only to get there.
    let mut again: Option<std::vec::IntoIter<(Option<usize>, usize)>> = None;
    let mut quota = Quota::new(24_000_000 * effort as u64);
    let mut left = quota.budget;
    loop {
        if again.is_none() {
            let on = tried < goal * 12 && (quota.total < quota.budget || quota.total < quota.budget * 3 && more(&d, goal));
            if on && c.cases + c.long == goal && more(&d, goal) {
                goal += max;
            }
            if !on || c.cases + c.long == goal {
                // First what no other input reaches. Then those that are slow although each part of
                // them was no trouble elsewhere, so not just for their size: one of each size, then another.
                let mut of: HashMap<u64, usize> = HashMap::new();
                let mut rest: Vec<(u64, usize, u64, usize)> = vec![];
                for (i, (w, _)) in slow.iter().enumerate() {
                    let size = w.iter().sum();
                    let nth = of.entry(size).or_insert(0);
                    *nth += 1;
                    rest.push((w.iter().zip(&done).map(|(w, d)| w.saturating_sub(*d)).sum(), *nth, size, i));
                }
                rest.sort();
                let first = reach.iter().enumerate().filter_map(|(b, i)| Some((Some(b), (*i)?)));
                again = Some(first.chain(rest.into_iter().map(|x| (None, x.3))).collect::<Vec<_>>().into_iter());
            }
        }
        let mut retry = false;
        let (k, lim) = match &mut again {
            None => (s.next(), quota.limit),
            Some(i) => match i.next().filter(|_| left > 0) {
                None => break,
                Some((None, i)) => {
                    retry = true;
                    (slow[i].1.clone(), enough)
                }
                Some((Some(b), _)) if d.b.vm.cov[b] => continue,
                // The smallest that gets there is most likely to finish.
                Some((Some(b), i)) => {
                    let ran = d.b.take();
                    let mut steps = 0;
                    let k = shrink(r, h, slow[i].1.clone(), |k| {
                        let new = bridge.map_or(k.clone(), |b| Case { args: b.args(&k.args).1, ..k.clone() });
                        if steps > SHRINK_LIMIT / 4 || !d.b.admits(&new) {
                            return false;
                        }
                        steps += d.b.run(&new, CASE_LIMIT / 8).steps;
                        d.b.take().0[b]
                    });
                    d.b.take();
                    d.b.put(&ran);
                    left = left.saturating_sub(steps);
                    (k, enough)
                }
            },
        };
        tried += 1;
        // Code for what the old version can't know: the new one runs alone, to reach it.
        if again.is_none() && bridge.is_some_and(|b| !b.keeps(&k.args)) && d.b.admits(&k) {
            let o = d.b.run(&k, lim);
            quota.ran(o.steps);
        }
        let before = scope.map(|_| d.b.take());
        let round = d.run(&k, lim);
        if let Some(s) = before {
            let now = d.b.take();
            if round.as_ref().is_some_and(|o| !o.inside && !o.open) {
                proof.add(&now);
            }
            d.b.put(&s);
            d.b.put(&now);
        }
        let mut long = false;
        if let Some(o) = round {
            s.learn(&o.old);
            if again.is_some() {
                left = left.saturating_sub(o.steps);
            } else {
                quota.ran(o.steps);
            }
            if let (Some(n), None) = (o.huge, &c.huge) {
                let which = if matches!(&o.new.end, End::Limit) { "the new version does not finish" } else if matches!(&o.new.end, End::Trap(_)) { "the new version overflows" } else { "the old version overflows" };
                c.huge = Some(format!("{} on numbers like {}, far beyond any that the program has when it runs", which, n));
            }
            if let Some(now) = &o.alone {
                long = true;
                if o.inside {
                    // Nothing was promised here.
                    d.b.put(now);
                } else {
                    alone.add(now);
                }
                if again.is_none() {
                    c.long += 1;
                    let w = weight(&k);
                    let size: u64 = w.iter().sum();
                    for (r, _) in reach.iter_mut().zip(&now.0).filter(|x| *x.1) {
                        if r.is_none_or(|i| slow[i].0.iter().sum::<u64>() > size) {
                            *r = Some(slow.len());
                        }
                    }
                    slow.push((w, k.clone()));
                }
            } else if retry {
                c.long -= 1;
            } else if again.is_none() {
                done.iter_mut().zip(weight(&k)).for_each(|(d, w)| *d = w.max(*d));
            }
            if long || o.huge.is_some() {
                // Neither for nor against.
            } else if o.open {
                c.open += 1;
                if c.cases == 0 && c.open >= max {
                    break;
                }
            } else {
                c.cases += 1;
            }
            if let (Fit::Touches(k), Some(b)) = (&o.fit, bridge) {
                let n = b.name(*k).to_string();
                if !c.sets.contains(&n) {
                    c.sets.push(n);
                }
            }
            if bad(&o) {
                c.differing += 1;
                c.rescued += matches!((&o.old.end, &o.new.end), (End::Trap(_), _) | (End::Fail(_), End::Done(_) | End::Fail(_))) as usize;
                if c.differs.is_none() {
                    let (x, by, _) = smallest(&mut d, &k, lim.max(CASE_LIMIT), &|_, r| bad(r));
                    (c.differs, c.by) = (Some(x), by);
                }
                if stop {
                    break;
                }
                if !kinds {
                    continue;
                }
                let this = key(&k, &o);
                if let Some(x) = c.kinds.iter_mut().find(|x| alike(&x.keys, &this)) {
                    x.cases += 1;
                } else {
                    let ran = d.b.take();
                    let mut x = Kind { keys: this.clone(), cases: 1, call: String::new(), old: String::new(), new: String::new(), trap: None, trapped: None };
                    let at = |o: &Out| if let End::Trap(t) = &o.end { Some(t.line) } else { None };
                    (x.trap, x.trapped) = (at(&o.new), at(&o.old));
                    if c.kinds.len() < MOST_KINDS || x.trap.is_some() && c.kinds.len() < MOST_KINDS * 3 {
                        let (small, _, (old, new)) = smallest(&mut d, &k, lim.max(CASE_LIMIT), &|k, r| bad(r) && alike(&key(k, r), &this));
                        (x.call, x.old, x.new) = (small.0, old, new);
                    }
                    d.b.take();
                    d.b.put(&ran);
                    c.kinds.push(x);
                }
            }
            if long || o.open {
                // It ran, and that is all.
            } else if o.inside {
                c.inside.0 += 1;
                if differs(&o.fit) {
                    c.inside.1 += 1;
                    if c.changes.is_none() {
                        c.changes = Some(smallest(&mut d, &k, lim.max(CASE_LIMIT), &|_, r| differs(&r.fit) && r.inside).0);
                    }
                }
            } else if matches!((&o.old.end, &o.new.end), (End::Done(_), End::Done(_))) {
                c.steps.0 += o.old.steps;
                c.steps.1 += o.new.steps;
            }
        }
        let now = d.a.vm.cov.iter().chain(&d.b.vm.cov).chain(&alone.0).filter(|b| **b).count();
        if now > seen {
            seen = now;
            let (old, new) = bridge.map_or((k.args.clone(), k.args.clone()), |b| b.args(&k.args));
            let old = d.a.compares(&Case { args: old, ..k.clone() }, CASE_LIMIT, &met(p).typical);
            let before = long.then(|| d.b.take());
            let new = d.b.compares(&Case { args: new, ..k.clone() }, CASE_LIMIT, &met(q).typical);
            if let Some(s) = before {
                d.b.take();
                d.b.put(&s);
            }
            s.keep(&k, [old, new], [&d.a.vm.cov, &d.b.vm.cov]);
        }
    }
    if growth && c.differs.is_none() {
        for n in [16, 128, 1024] {
            let (mut so, mut sn, mut got) = (0, 0, 0);
            for _ in 0..12 {
                let k = s.big(n);
                if got == 3 {
                    continue;
                }
                let Some(o) = d.run(&k, 30_000_000) else { continue };
                if bad(&o) {
                    let (x, by, _) = smallest(&mut d, &k, 30_000_000, &|_, r| bad(r));
                    (c.differs, c.by) = (Some(x), by);
                    return c;
                }
                if matches!((&o.old.end, &o.new.end), (End::Done(_), End::Done(_))) {
                    so += o.old.steps;
                    sn += o.new.steps;
                    got += 1;
                }
            }
            if got > 0 {
                c.growth.push((n, so / got, sn / got));
            }
        }
    }
    let (h1, t1, _) = d.a.coverage();
    let (h2, t2, miss) = d.b.coverage();
    c.branches = (h1 + h2, t1 + t2);
    c.missed = miss;
    c.untested = (d.a.untested(&edited.0), d.b.untested(&edited.1));
    c.told = told(&d);
    let kept = d.b.take();
    if scope.is_some() {
        d.b.put(&proof);
        c.excused = d.b.untested(&edited.1);
        c.excused.retain(|l| !c.untested.1.contains(l));
    }
    d.b.put(&kept);
    d.b.put(&alone);
    let never = d.b.untested(&edited.1);
    c.alone = c.untested.1.iter().filter(|l| !never.contains(l)).copied().collect();
    d.b.take();
    d.b.put(&kept);
    c.ran = (d.a.vm.cov, d.b.vm.cov);
    c
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::diag::{Sources, SrcFile};
    use crate::project::analyze;

    /// If the last case that the budget allows is worse than the one before, that is still the end.
    #[test]
    fn shrinking_ends() {
        let l = analyze(Sources { files: vec![SrcFile { path: "m.oopsie".into(), text: "fn f(xs: [int]) { print(xs) }\n".into() }] });
        let p = &l.prog;
        // Numbers that occur twice, more of them than there are tries.
        let xs = (0..1000).map(|i| Val::Int(10 + i % 500)).collect();
        let c = Case { args: vec![Val::arr(xs)], seed: 1, input: Rc::default(), files: Rc::default() };
        let mut n = 0;
        shrink(p, p.find("f").unwrap(), c, |_| {
            n += 1;
            n >= 1500
        });
        assert_eq!(n, 1500);
    }
}
