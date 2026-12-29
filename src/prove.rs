//! Which ways through a function can never be taken, whatever the input: a small sound
//! analysis of int variables, lengths, the characters of texts and keys known to be in a map.
//! It proves little, but what it calls dead is dead. Everything else that tests never saw is
//! only "not seen".
use crate::ast::BinOp;
use crate::check::{diverges, has_break, visit, visit_e, V};
use crate::hir::*;
use crate::value::{chars, single, Text};
use std::cell::RefCell;
use std::collections::HashMap;
use std::rc::Rc;

#[derive(Clone, Default)]
pub struct Dead {
    /// Branch ids.
    pub ways: Vec<u32>,
    /// Lines on which no statement can start.
    pub lines: Vec<u32>,
}

/// Which element of an array: the one at a position, or any.
#[derive(Clone, Copy, PartialEq, Debug)]
enum Ix {
    Int(i64),
    Var(usize),
    Any,
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum Atom {
    Zero,
    Var(usize),
    Len(usize),
    /// The length of the element at a position in an array of texts.
    LenAt(usize, Ix),
    /// The code of the character that is in a text where a variable says.
    Code(usize, usize),
}

/// A text: a variable, an element of an array, or one character of a variable. What holds for
/// `Any` element holds for each of them.
#[derive(Clone, Copy, PartialEq, Debug)]
enum Place {
    Var(usize),
    At(usize, Ix),
    One(usize, usize),
}

/// Codes of characters: sorted ranges that don't touch.
type Set = Vec<(u32, u32)>;

const DIGITS: (u32, u32) = ('0' as u32, '9' as u32);

/// What all characters of a text are.
#[derive(Clone, PartialEq, Debug)]
enum Chars {
    In(Set),
    /// Characters that this variable has, too.
    Of(usize),
}

fn union(mut a: Set, b: &Set) -> Set {
    a.extend(b);
    a.sort();
    let mut out: Set = vec![];
    for (lo, hi) in a {
        match out.last_mut() {
            Some(l) if lo <= l.1.saturating_add(1) => l.1 = l.1.max(hi),
            _ => out.push((lo, hi)),
        }
    }
    out
}

fn common(a: &Set, b: &Set) -> Set {
    let all = a.iter().flat_map(|x| b.iter().map(move |y| (x.0.max(y.0), x.1.min(y.1))));
    let mut out: Set = all.filter(|r| r.0 <= r.1).collect();
    out.sort();
    out
}

fn set_of(t: &Text) -> Set {
    union(chars(t).map(|c| single(c).map_or((0, u32::MAX), |c| (c, c))).collect(), &vec![])
}

#[derive(Clone, PartialEq)]
enum Key {
    Var(usize),
    Int(i64),
    Str(Rc<Text>),
}

/// What holds at one point of the function.
#[derive(Clone, Default)]
struct Env {
    /// `a - b <= c`
    le: Vec<(Atom, Atom, i128)>,
    /// These maps have these keys.
    has: Vec<(usize, Key)>,
    text: Vec<(Place, Chars)>,
    /// The least and the greatest length of any element of these arrays, which may be empty.
    lens: Vec<(usize, Span)>,
}

type Span = (i128, Option<i128>);

/// What a call says about its arguments, as facts about the parameters: when the result is true,
/// when it is false, and when there is a result at all. `None`: that never happens.
#[derive(Clone, Default)]
struct Says {
    yes: Option<Env>,
    no: Option<Env>,
    done: Option<Env>,
}

/// What is known about the other functions of the program. `None`: being worked out.
struct Others<'a> {
    p: &'a Prog,
    says: RefCell<HashMap<usize, Option<Rc<Says>>>>,
}

fn local(e: &HExpr) -> Option<usize> {
    if let HK::Local(s) = e.k { Some(s) } else { None }
}

fn arg(a: &[HArg], i: usize) -> Option<&HExpr> {
    if let Some(HArg::Val(e)) = a.get(i) { Some(e) } else { None }
}

fn index(e: &HExpr) -> Ix {
    match &e.k {
        HK::Int(i) => Ix::Int(*i),
        HK::Local(s) => Ix::Var(*s),
        _ => Ix::Any,
    }
}

/// `xs[i]`, where the elements are texts.
fn element(e: &HExpr) -> Option<(usize, Ix)> {
    match &e.k {
        HK::Index(a, i) if e.ty == Ty::Str && a.ty == Ty::Arr(Rc::new(Ty::Str)) => Some((local(a)?, index(i))),
        _ => None,
    }
}

/// Where a text is, if that is one place.
fn place(e: &HExpr) -> Option<Place> {
    match &e.k {
        HK::Local(s) if e.ty == Ty::Str => Some(Place::Var(*s)),
        // `slice(t, i, i + 1)`
        HK::Builtin(B::Slice, a) if e.ty == Ty::Str => {
            let (t, i) = (local(arg(a, 0)?)?, local(arg(a, 1)?)?);
            (linear(arg(a, 2)?)? == (Atom::Var(i), 1)).then_some(Place::One(t, i))
        }
        _ => element(e).filter(|x| x.1 != Ix::Any).map(|(s, i)| Place::At(s, i)),
    }
}

/// The length of this text or array, plus a number.
fn length(e: &HExpr) -> Option<(Atom, i128)> {
    match &e.k {
        HK::Local(s) => Some((Atom::Len(*s), 0)),
        HK::Str(t) => Some((Atom::Zero, t.count() as i128)),
        _ => element(e).filter(|x| x.1 != Ix::Any).map(|(s, i)| (Atom::LenAt(s, i), 0)),
    }
}

fn linear(e: &HExpr) -> Option<(Atom, i128)> {
    match &e.k {
        HK::Int(i) => Some((Atom::Zero, *i as i128)),
        HK::Local(s) if e.ty == Ty::Int => Some((Atom::Var(*s), 0)),
        HK::Builtin(B::Len, a) => length(arg(a, 0)?),
        HK::Builtin(B::Code, a) => Some((Atom::Code(local(arg(a, 0)?)?, local(arg(a, 1)?)?), 0)),
        // Overflow traps, so a sum that has a value is exact.
        HK::Bin(op @ (BinOp::Add | BinOp::Sub), x, y) if e.ty == Ty::Int => match (linear(x)?, linear(y)?, op) {
            ((a, c), (Atom::Zero, d), BinOp::Add) | ((Atom::Zero, d), (a, c), BinOp::Add) => Some((a, c + d)),
            ((a, c), (Atom::Zero, d), _) => Some((a, c - d)),
            _ => None,
        },
        _ => None,
    }
}

fn key(e: &HExpr) -> Option<Key> {
    match &e.k {
        HK::Local(s) => Some(Key::Var(*s)),
        HK::Int(i) => Some(Key::Int(*i)),
        HK::Str(s) => Some(Key::Str(s.clone())),
        _ => None,
    }
}

/// `m, k` when these arguments are a map variable and a simple key.
fn entry(a: &[HArg]) -> Option<(usize, Key)> {
    match a {
        [HArg::Val(HExpr { k: HK::Local(m), ty: Ty::Map(..), .. }), HArg::Val(k)] => Some((*m, key(k)?)),
        _ => None,
    }
}

/// Variables that may change somewhere: as a whole, or only elements, so that the length stays.
#[derive(Default)]
struct Changes {
    whole: Vec<usize>,
    parts: Vec<usize>,
}

impl Changes {
    fn none(&self) -> bool {
        self.whole.is_empty() && self.parts.is_empty()
    }
    fn any(&self, s: usize) -> bool {
        self.whole.contains(&s) || self.parts.contains(&s)
    }
}

fn changed(go: impl FnOnce(&mut dyn FnMut(V))) -> Changes {
    let mut out = Changes::default();
    go(&mut |v| match v {
        V::Mut(s) => out.whole.push(s),
        V::Part => out.parts.extend(out.whole.pop()),
        _ => {}
    });
    out
}
fn in_expr(e: &HExpr) -> Changes {
    changed(|f| visit_e(e, f))
}
fn in_block(b: &[HStmt]) -> Changes {
    changed(|f| visit(b, f))
}

/// Does each round of the loop with this body end at the end of the body?
fn runs_through(b: &[HStmt]) -> bool {
    fn skips(b: &[HStmt]) -> bool {
        b.iter().any(|s| match &s.k {
            HS::Continue => true,
            HS::If(_, a, b) => skips(a) || skips(b),
            HS::Match(_, a, _) => a.iter().any(|a| skips(&a.1)),
            HS::Attempt { body, els, .. } => skips(body) || skips(els),
            _ => false,
        })
    }
    !has_break(b) && !skips(b)
}

/// A contradiction.
const NEVER: (Atom, Atom, i128) = (Atom::Zero, Atom::Zero, -1);

impl Env {
    /// `a - b <= c` follows.
    fn entails(&self, a: Atom, b: Atom, c: i128) -> bool {
        self.far(b, a).is_none_or(|d| d.iter().any(|x| x.0 == a && x.1 <= c))
    }
    /// The greatest that each atom, `to` among them, can exceed `from` by. `None`: the facts
    /// contradict each other.
    fn far(&self, from: Atom, to: Atom) -> Option<Vec<(Atom, i128)>> {
        let mut le = self.le.clone();
        let mut atoms: Vec<Atom> = le.iter().flat_map(|f| [f.0, f.1]).chain([from, to]).collect();
        // What holds for each element holds for this one.
        for &a in &atoms {
            if let Atom::LenAt(s, _) = a {
                for (_, (lo, hi)) in self.lens.iter().filter(|l| l.0 == s) {
                    le.push((Atom::Zero, a, -lo));
                    le.extend(hi.map(|h| (a, Atom::Zero, h)));
                }
            }
        }
        atoms.retain(|a| matches!(a, Atom::Len(_) | Atom::LenAt(_, _) | Atom::Code(_, _)));
        le.extend(atoms.into_iter().map(|l| (Atom::Zero, l, 0)));
        // A contradiction anywhere counts, so every atom is also a start, far away.
        const FAR: i128 = 1 << 100;
        let mut d = vec![(from, 0)];
        for f in &le {
            for a in [f.0, f.1] {
                if !d.iter().any(|x| x.0 == a) {
                    d.push((a, FAR));
                }
            }
        }
        for round in 0..=d.len() {
            let mut moved = false;
            for (a, b, c) in &le {
                let y = d.iter().find(|x| x.0 == *b).unwrap().1 + c;
                let x = d.iter_mut().find(|x| x.0 == *a).unwrap();
                if y < x.1 {
                    x.1 = y;
                    moved = true;
                }
            }
            if !moved {
                break;
            }
            if round == d.len() - 1 {
                return None;
            }
        }
        d.retain(|x| x.1 < FAR / 2);
        Some(d)
    }
    /// The least and the greatest that `a - b` can be.
    fn range(&self, a: Atom, b: Atom) -> (Option<i128>, Option<i128>) {
        let up = |from: Atom, to: Atom| self.far(from, to).unwrap_or_default().iter().find(|x| x.0 == to).map(|x| x.1);
        (up(a, b).map(|x| -x), up(b, a))
    }
    fn dead(&self) -> bool {
        self.far(Atom::Zero, Atom::Zero).is_none()
    }
    /// These variables change: forget what is known about them, and where they say which element.
    fn forget_vars(&mut self, s: &[usize]) {
        let ix = |i: &Ix| matches!(i, Ix::Var(x) if s.contains(x));
        let hit = |a: &Atom| s.iter().any(|s| mentions(a, *s));
        self.lens.retain(|l| !s.contains(&l.0));
        self.le.retain(|f| !hit(&f.0) && !hit(&f.1));
        self.has.retain(|h| !s.contains(&h.0) && !matches!(h.1, Key::Var(x) if s.contains(&x)));
        self.text.retain(|(p, c)| {
            let at = match p {
                Place::Var(x) => s.contains(x),
                Place::At(x, i) => s.contains(x) || ix(i),
                Place::One(x, i) => s.contains(x) || s.contains(i),
            };
            !at && !matches!(c, Chars::Of(x) if s.contains(x))
        });
    }
    fn forget(&mut self, c: &Changes) {
        self.forget_vars(&c.whole);
        let hit = |a: &Atom| matches!(a, Atom::LenAt(x, _) if c.parts.contains(x));
        self.le.retain(|f| !hit(&f.0) && !hit(&f.1));
        self.text.retain(|t| !matches!(t.0, Place::At(x, _) if c.parts.contains(&x)));
        self.lens.retain(|l| !c.parts.contains(&l.0));
    }
    /// This variable is counted up or down: facts about it move along, but it says where else.
    fn moved(&mut self, s: usize, by: i128) {
        let x = Atom::Var(s);
        self.le.retain(|f| [f.0, f.1].iter().all(|a| *a == x || !mentions(a, s)));
        for f in &mut self.le {
            f.2 += by * ((f.0 == x) as i128 - (f.1 == x) as i128);
        }
        self.has.retain(|h| h.1 != Key::Var(s));
        self.text.retain(|t| !matches!(t.0, Place::At(_, Ix::Var(i)) | Place::One(_, i) if i == s));
    }
    fn add(&mut self, a: Atom, b: Atom, c: i128) {
        // Enough for hand-written code, and it bounds the work.
        if self.le.len() < 60 && !self.entails(a, b, c) {
            self.le.push((a, b, c));
        }
    }
    fn equal(&mut self, a: Atom, b: Atom, c: i128) {
        self.add(a, b, c);
        self.add(b, a, -c);
    }
    fn within(&mut self, a: Atom, (lo, hi): Span) {
        self.add(Atom::Zero, a, -lo);
        hi.into_iter().for_each(|hi| self.add(a, Atom::Zero, hi));
    }
    fn say(&mut self, p: Place, c: Chars) {
        if self.text.len() < 60 && !self.text.contains(&(p, c.clone())) {
            self.text.push((p, c));
        }
    }

    /// The characters that a text in this place can have.
    fn known(&self, p: Place) -> Option<Set> {
        self.known_by(p, 3)
    }
    fn known_by(&self, p: Place, depth: u32) -> Option<Set> {
        let mut out: Option<Set> = None;
        let mut also = |s: Set| out = Some(out.take().map_or(s.clone(), |o| common(&o, &s)));
        for (q, c) in &self.text {
            // What holds for each element holds for this one.
            if *q == p || matches!((q, p), (Place::At(a, Ix::Any), Place::At(b, _)) if *a == b) {
                match c {
                    Chars::In(s) => also(s.clone()),
                    Chars::Of(s) if depth > 0 => self.known_by(Place::Var(*s), depth - 1).into_iter().for_each(&mut also),
                    _ => {}
                }
            }
        }
        if let Place::One(t, i) = p {
            let (lo, hi) = self.range(Atom::Code(t, i), Atom::Zero);
            let (lo, hi) = (lo.unwrap_or(0).max(0), hi.unwrap_or(-1).min(u32::MAX as i128));
            if lo <= hi {
                also(vec![(lo as u32, hi as u32)]);
            }
        }
        out
    }
    /// The least and the greatest length of any element.
    fn lens(&self, s: usize) -> Span {
        let own = self.lens.iter().filter(|l| l.0 == s).map(|l| l.1);
        own.fold((0, None), |a, b| (a.0.max(b.0), a.1.into_iter().chain(b.1).min()))
    }
    fn chars(&self, e: &HExpr) -> Option<Set> {
        let at = place(e).or_else(|| element(e).map(|(s, i)| Place::At(s, i)));
        if let Some(s) = at.and_then(|p| self.known(p)) {
            return Some(s);
        }
        let all = |v: &mut dyn Iterator<Item = &HExpr>| {
            let sets: Option<Vec<Set>> = v.map(|e| self.chars(e)).collect();
            Some(sets?.iter().fold(vec![], union))
        };
        match &e.k {
            HK::Str(t) => Some(set_of(t)),
            HK::Builtin(B::Slice | B::Trim, a) => self.chars(arg(a, 0)?),
            HK::Builtin(B::ToStr, a) if arg(a, 0)?.ty == Ty::Int => Some(vec![('-' as u32, '-' as u32), DIGITS]),
            HK::Bin(BinOp::Add, a, b) => all(&mut [&**a, &**b].into_iter()),
            HK::If(_, a, b) => all(&mut [&**a, &**b].into_iter()),
            HK::Concat(v) => all(&mut v.iter()),
            _ => None,
        }
    }
    /// The least and the greatest length of a text.
    fn len(&self, e: &HExpr) -> Span {
        let sum = |v: &mut dyn Iterator<Item = &HExpr>| v.map(|e| self.len(e)).fold((0, Some(0)), |a, b| (a.0 + b.0, a.1.zip(b.1).map(|x| x.0 + x.1)));
        if let Some((a, c)) = length(e) {
            let (lo, hi) = self.range(a, Atom::Zero);
            return (lo.unwrap_or(0).max(0) + c, hi.map(|h| h + c));
        }
        if let Some((s, _)) = element(e) {
            return self.lens(s);
        }
        match &e.k {
            HK::Builtin(B::Slice, a) => {
                // A slice that is out of range traps, so its length is `hi - lo`.
                let whole = arg(a, 0).map_or((0, None), |t| self.len(t)).1;
                let ends = arg(a, 1).and_then(linear).zip(arg(a, 2).and_then(linear));
                ends.map_or((0, whole), |((a, c), (b, d))| {
                    let (lo, hi) = self.range(b, a);
                    let hi = hi.map(|h| h + d - c);
                    (lo.map_or(0, |l| (l + d - c).max(0)), hi.into_iter().chain(whole).min())
                })
            }
            HK::Builtin(B::Trim, a) => (0, arg(a, 0).and_then(|t| self.len(t).1)),
            HK::Builtin(B::ToStr, a) if arg(a, 0).is_some_and(|x| x.ty == Ty::Int) => (1, Some(20)),
            HK::Bin(BinOp::Add, a, b) => sum(&mut [&**a, &**b].into_iter()),
            HK::Concat(v) => sum(&mut v.iter()),
            HK::If(_, a, b) => {
                let (a, b) = (self.len(a), self.len(b));
                (a.0.min(b.0), a.1.zip(b.1).map(|x| x.0.max(x.1)))
            }
            _ => (0, None),
        }
    }
    /// Is there always a value in this optional?
    fn some(&self, e: &HExpr) -> bool {
        match &e.k {
            HK::Builtin(B::Get, a) => entry(a).is_some_and(|x| self.has.contains(&x)),
            // Up to 18 digits always fit.
            HK::Builtin(B::ParseInt, a) => arg(a, 0).is_some_and(|t| {
                let (lo, hi) = self.len(t);
                lo > 0 && hi.is_some_and(|h| h <= 18) && self.chars(t).is_some_and(|s| s.iter().all(|r| DIGITS.0 <= r.0 && r.1 <= DIGITS.1))
            }),
            HK::Some(_) => true,
            _ => false,
        }
    }

    /// What holds in an arm of a match on `e`.
    fn arm(&self, e: &HExpr, p: &[HPat]) -> Env {
        let mut x = self.clone();
        if p.iter().all(|p| matches!(p, HPat::None)) && self.some(e) {
            x.le.push(NEVER);
        }
        x
    }

    /// Does this condition always turn out the same here?
    fn decide(&self, e: &HExpr) -> Option<bool> {
        if !in_expr(e).none() {
            return None;
        }
        match &e.k {
            HK::Bool(b) => Some(*b),
            HK::Builtin(B::Contains, a) => entry(a).filter(|x| self.has.contains(x)).map(|_| true),
            HK::Bin(op, x, y) => {
                let ((a, c), (b, d)) = (linear(x)?, linear(y)?);
                // `x - y <= n`, and the other way round.
                let (le, ge) = (|n: i128| self.entails(a, b, d - c + n), |n: i128| self.entails(b, a, c - d + n));
                let is = |yes: bool, no: bool| if yes { Some(true) } else if no { Some(false) } else { None };
                match op {
                    BinOp::Lt => is(le(-1), ge(0)),
                    BinOp::Le => is(le(0), ge(-1)),
                    BinOp::Gt => is(ge(-1), le(0)),
                    BinOp::Ge => is(ge(0), le(-1)),
                    BinOp::Eq => is(le(0) && ge(0), le(-1) || ge(-1)),
                    BinOp::Ne => is(le(-1) || ge(-1), le(0) && ge(0)),
                    _ => None,
                }
            }
            _ => None,
        }
    }

    /// Learn from a condition that turned out `truth`.
    fn learn(&mut self, e: &HExpr, truth: bool, cx: &Others) {
        let mut new = Env::default();
        std::mem::swap(&mut new, self);
        new.learn_in(e, truth, cx);
        // Something the condition itself changed may no longer be as it was when a clause looked.
        let gone = in_expr(e);
        if !gone.none() {
            new.forget(&gone);
        }
        *self = new;
    }
    fn learn_in(&mut self, e: &HExpr, truth: bool, cx: &Others) {
        match &e.k {
            HK::Not(x) => self.learn_in(x, !truth, cx),
            HK::And(x, y) if truth => {
                self.learn_in(x, true, cx);
                self.learn_in(y, true, cx);
            }
            HK::Or(x, y) if !truth => {
                self.learn_in(x, false, cx);
                self.learn_in(y, false, cx);
            }
            HK::Bool(b) if *b != truth => self.le.push(NEVER),
            HK::Builtin(B::Contains, a) => {
                if truth {
                    self.has.extend(entry(a));
                }
                let (Some(all), Some(x)) = (arg(a, 0), arg(a, 1)) else { return };
                match (&all.ty, place(x), &x.k) {
                    // A part of a text has only characters that the text has.
                    (Ty::Str, Some(p), _) if truth => match (self.chars(all), local(all)) {
                        (Some(s), _) => self.say(p, Chars::In(s)),
                        (None, Some(s)) if p != Place::Var(s) => self.say(p, Chars::Of(s)),
                        _ => {}
                    },
                    // No element is empty.
                    (Ty::Arr(_), _, HK::Str(t)) if !truth && t.is_empty() => {
                        self.lens.extend(local(all).map(|s| (s, (1, None))));
                    }
                    _ => {}
                }
            }
            HK::Call(f, a) if e.ty == Ty::Bool => {
                let says = cx.says(*f);
                match if truth { &says.yes } else { &says.no } {
                    Some(facts) => self.told(facts, a),
                    None => self.le.push(NEVER),
                }
            }
            HK::Bin(op @ (BinOp::Eq | BinOp::Ne), x, y) if x.ty == Ty::Str => {
                let (t, x) = match (&x.k, &y.k) {
                    (_, HK::Str(t)) => (t, x),
                    (HK::Str(t), _) => (t, y),
                    _ => return,
                };
                let Some((l, c)) = length(x) else { return };
                if (*op == BinOp::Eq) == truth {
                    self.equal(l, Atom::Zero, t.count() as i128 - c);
                    place(x).into_iter().for_each(|p| self.say(p, Chars::In(set_of(t))));
                } else if t.is_empty() {
                    self.add(Atom::Zero, l, c - 1);
                }
            }
            HK::Bin(op, x, y) => {
                let (Some((a, c)), Some((b, d))) = (linear(x), linear(y)) else { return };
                let (le, ge) = ((a, b, d - c), (b, a, c - d));
                let mut add = |f: (Atom, Atom, i128), n: i128| self.add(f.0, f.1, f.2 + n);
                match (op, truth) {
                    (BinOp::Lt, true) | (BinOp::Ge, false) => add(le, -1),
                    (BinOp::Le, true) | (BinOp::Gt, false) => add(le, 0),
                    (BinOp::Gt, true) | (BinOp::Le, false) => add(ge, -1),
                    (BinOp::Ge, true) | (BinOp::Lt, false) => add(ge, 0),
                    (BinOp::Eq, true) | (BinOp::Ne, false) => {
                        add(le, 0);
                        add(ge, 0);
                    }
                    (BinOp::Ne, true) | (BinOp::Eq, false) => {
                        // At an end of the range, "not equal" moves the end.
                        let (at_most, at_least) = (self.entails(le.0, le.1, le.2), self.entails(ge.0, ge.1, ge.2));
                        if at_most {
                            self.add(le.0, le.1, le.2 - 1);
                        }
                        if at_least {
                            self.add(ge.0, ge.1, ge.2 - 1);
                        }
                    }
                    _ => {}
                }
            }
            _ => {}
        }
    }

    /// What each element of an array of texts is like.
    fn elements(&self, e: &HExpr) -> (Option<Set>, Span) {
        match &e.k {
            HK::Local(s) => (self.known(Place::At(*s, Ix::Any)), self.lens(*s)),
            HK::Builtin(B::Slice, a) => arg(a, 0).map_or((None, (0, None)), |a| self.elements(a)),
            HK::Builtin(B::Split, a) => (arg(a, 0).and_then(|t| self.chars(t)), if split_all(e).is_some() { (1, Some(1)) } else { (0, None) }),
            _ => (None, (0, None)),
        }
    }

    /// `slot` now holds the value of `e`, which was computed before the change.
    fn bind(&mut self, slot: usize, e: &HExpr) {
        let (text, texts) = (e.ty == Ty::Str, e.ty == Ty::Arr(Rc::new(Ty::Str)));
        let (set, span) = if text { (self.chars(e), self.len(e)) } else if texts { self.elements(e) } else { (None, (0, None)) };
        self.forget_vars(&[slot]);
        if let Some((a, c)) = linear(e).filter(|x| !mentions(&x.0, slot)) {
            self.equal(Atom::Var(slot), a, c);
        }
        match (&e.k, &e.ty) {
            (_, Ty::Arr(_) | Ty::Str) if length(e).is_some_and(|l| !mentions(&l.0, slot)) => {
                let (a, c) = length(e).unwrap();
                self.equal(Atom::Len(slot), a, c);
            }
            (HK::Arr(v), _) => self.equal(Atom::Len(slot), Atom::Zero, v.len() as i128),
            _ => {}
        }
        let to = if text { Place::Var(slot) } else { Place::At(slot, Ix::Any) };
        set.into_iter().for_each(|s| self.say(to, Chars::In(s)));
        if text {
            self.within(Atom::Len(slot), span);
            // What is learnt about the variable later is true of the place it came from.
            if let Some(p) = place(e).filter(|p| !matches!(p, Place::Var(s) | Place::At(s, _) | Place::One(s, _) if *s == slot) && !matches!(p, Place::At(_, Ix::Var(i)) | Place::One(_, i) if *i == slot)) {
                self.say(p, Chars::Of(slot));
            }
        } else if texts {
            self.lens.push((slot, span));
        }
    }

    /// Facts about the parameters of a call, for its arguments.
    fn told(&mut self, facts: &Env, a: &[HArg]) {
        let atom = |x: Atom| match x {
            Atom::Zero => Some((Atom::Zero, 0)),
            Atom::Var(i) => linear(arg(a, i)?),
            Atom::Len(i) => length(arg(a, i)?),
            _ => None,
        };
        for (x, y, c) in &facts.le {
            if let (Some((x, i)), Some((y, j))) = (atom(*x), atom(*y)) {
                self.add(x, y, c - i + j);
            }
        }
        for (p, c) in &facts.text {
            let Place::Var(i) = p else { continue };
            let Some(p) = arg(a, *i).and_then(place) else { continue };
            match c {
                Chars::In(s) => self.say(p, Chars::In(s.clone())),
                Chars::Of(j) => {
                    let Some(from) = arg(a, *j) else { continue };
                    match (self.chars(from), local(from)) {
                        (Some(s), _) => self.say(p, Chars::In(s)),
                        (None, Some(s)) if p != Place::Var(s) => self.say(p, Chars::Of(s)),
                        _ => {}
                    }
                }
            }
        }
    }

    /// Only what is known about these parameters, in one normal form.
    fn about(&self, ints: &[usize], texts: &[usize]) -> Env {
        let mut atoms = vec![Atom::Zero];
        atoms.extend(ints.iter().map(|&i| Atom::Var(i)));
        atoms.extend(texts.iter().map(|&i| Atom::Len(i)));
        let mut out = Env::default();
        for &b in &atoms {
            let far = self.far(b, b).unwrap_or_default();
            out.le.extend(far.into_iter().filter(|x| x.0 != b && atoms.contains(&x.0)).map(|(a, c)| (a, b, c)));
        }
        for &t in texts {
            out.text.extend(self.known(Place::Var(t)).map(|s| (Place::Var(t), Chars::In(s))));
            out.text.extend(self.text.iter().filter(|x| x.0 == Place::Var(t) && matches!(x.1, Chars::Of(s) if texts.contains(&s))).cloned());
        }
        out
    }
    /// What holds in both cases.
    fn meet(&self, o: &Env) -> Env {
        let mut out = Env::default();
        for (a, b, c) in &self.le {
            out.le.extend(o.le.iter().find(|x| x.0 == *a && x.1 == *b).map(|x| (*a, *b, x.2.max(*c))));
        }
        for (p, c) in &self.text {
            match c {
                Chars::In(s) => out.text.extend(o.known(*p).map(|t| (*p, Chars::In(union(s.clone(), &t))))),
                c => out.text.extend(o.text.contains(&(*p, c.clone())).then(|| (*p, c.clone()))),
            }
        }
        out
    }
}

/// `split(t, "")`: the text whose characters these are.
fn split_all(e: &HExpr) -> Option<&HExpr> {
    match &e.k {
        HK::Builtin(B::Split, a) if matches!(&arg(a, 1)?.k, HK::Str(s) if s.is_empty()) => arg(a, 0),
        _ => None,
    }
}

fn mentions(a: &Atom, s: usize) -> bool {
    match a {
        Atom::Zero => false,
        Atom::Var(x) | Atom::Len(x) => *x == s,
        Atom::LenAt(x, i) => *x == s || *i == Ix::Var(s),
        Atom::Code(x, i) => *x == s || *i == s,
    }
}

impl Others<'_> {
    fn says(&self, f: usize) -> Rc<Says> {
        let unknown = || Rc::new(Says { yes: Some(Env::default()), no: Some(Env::default()), done: Some(Env::default()) });
        if let Some(s) = self.says.borrow().get(&f) {
            return s.clone().unwrap_or_else(unknown);
        }
        let h = &self.p.fns[f];
        // A `mut` parameter can change on the way.
        let pick = |t: Ty| (0..h.params.len()).filter(|&i| !h.params[i].mutable && h.params[i].ty == t).collect::<Vec<_>>();
        let (ints, texts) = (pick(Ty::Int), pick(Ty::Str));
        self.says.borrow_mut().insert(f, None);
        let r = if texts.is_empty() && ints.is_empty() || h.body.len() > 40 {
            unknown()
        } else {
            let mut w = Walk { dead: Dead::default(), alive: vec![], cx: self, returns: vec![] };
            let mut env = w.start(f);
            w.block(&h.body, &mut env);
            if !diverges(&h.body) {
                w.returns.push((env, None));
            }
            let mut s = Says::default();
            let mut note = |to: fn(&mut Says) -> &mut Option<Env>, env: &Env| {
                if !env.dead() {
                    let (to, new) = (to(&mut s), env.about(&ints, &texts));
                    *to = Some(to.take().map_or(new.clone(), |old| old.meet(&new)));
                }
            };
            for (env, e) in std::mem::take(&mut w.returns) {
                note(|s| &mut s.done, &env);
                for truth in [true, false] {
                    let mut x = env.clone();
                    e.iter().filter(|e| e.ty == Ty::Bool).for_each(|e| x.learn(e, truth, self));
                    note(if truth { |s| &mut s.yes } else { |s| &mut s.no }, &x);
                }
            }
            Rc::new(s)
        };
        self.says.borrow_mut().insert(f, Some(r.clone()));
        r
    }
}

struct Walk<'a> {
    dead: Dead,
    alive: Vec<u32>,
    cx: &'a Others<'a>,
    /// What holds at each `return`, and what it returns.
    returns: Vec<(Env, Option<HExpr>)>,
}

pub fn dead(p: &Prog, f: usize) -> Dead {
    let cx = Others { p, says: RefCell::default() };
    let mut w = Walk { dead: Dead::default(), alive: vec![], cx: &cx, returns: vec![] };
    let mut env = w.start(f);
    w.block(&p.fns[f].body, &mut env);
    let Walk { mut dead, alive, .. } = w;
    dead.lines.retain(|l| !alive.contains(l));
    dead
}

impl Walk<'_> {
    fn start(&mut self, f: usize) -> Env {
        let mut env = Env::default();
        for (e, _) in &self.cx.p.fns[f].pre {
            env.learn(e, true, self.cx);
        }
        env
    }
    fn way(&mut self, b: u32, env: &Env) {
        if env.dead() {
            self.dead.ways.push(b);
        }
    }
    fn block(&mut self, b: &[HStmt], env: &mut Env) {
        for s in b {
            if env.dead() {
                self.dead.lines.push(s.line);
            } else {
                self.alive.push(s.line);
            }
            self.stmt(s, env);
        }
    }
    /// A loop with the variable `v` went through all of something, and each round reached the end of
    /// the body, where `x` holds: what `x` says about the one that it looked at is then true of all.
    fn each(x: &Env, from: Place, to: Place, v: usize, gone: &Changes, env: &mut Env) {
        x.known(from).into_iter().for_each(|s| env.say(to, Chars::In(s)));
        for (_, c) in x.text.iter().filter(|t| t.0 == from) {
            // Only a variable from before the loop is the same in each round.
            if matches!(c, Chars::Of(s) if *s < v && !gone.any(*s) && to != Place::Var(*s)) {
                env.say(to, c.clone());
            }
        }
        let len = match from {
            Place::Var(v) => Atom::Len(v),
            Place::At(a, i) => Atom::LenAt(a, i),
            Place::One(..) => return,
        };
        if let Place::At(a, Ix::Any) = to {
            let (lo, hi) = x.range(len, Atom::Zero);
            env.lens.push((a, (lo.unwrap_or(0).max(0), hi)));
        }
    }

    fn stmt(&mut self, s: &HStmt, env: &mut Env) {
        match &s.k {
            HS::Let(slot, e) => {
                self.expr(e, env);
                env.bind(*slot, e);
            }
            HS::Assign(p, e) => {
                self.expr(e, env);
                self.place(p, env);
                match &p.path[..] {
                    [] => env.bind(p.root, e),
                    [(HProj::Key(k), _)] => env.has.extend(key(k).map(|k| (p.root, k))),
                    _ => {}
                }
            }
            HS::OpAssign(p, op, e) => {
                self.expr(e, env);
                match (&p.path[..], op, linear(e)) {
                    ([], BinOp::Add | BinOp::Sub, Some((Atom::Zero, c))) if p.root_ty == Ty::Int => env.moved(p.root, if *op == BinOp::Add { c } else { -c }),
                    _ => self.place(p, env),
                }
            }
            HS::Append(p, e) => {
                self.expr(e, env);
                self.place(p, env);
            }
            HS::If(c, a, b) => {
                self.expr(c, env);
                let (mut x, mut y) = (env.clone(), env.clone());
                x.learn(c, true, self.cx);
                y.learn(c, false, self.cx);
                self.block(a, &mut x);
                self.block(b, &mut y);
                match (diverges(a), diverges(b)) {
                    (true, false) => *env = y,
                    (false, true) => *env = x,
                    _ => {
                        env.forget(&in_block(a));
                        env.forget(&in_block(b));
                    }
                }
            }
            HS::While(c, b) => {
                // What the loop changes is unknown whenever the condition is evaluated.
                env.forget(&in_expr(c));
                env.forget(&in_block(b));
                let mut x = env.clone();
                self.expr(c, &mut x);
                if !has_break(b) {
                    *env = x.clone();
                    env.learn(c, false, self.cx);
                }
                x.learn(c, true, self.cx);
                self.block(b, &mut x);
            }
            HS::ForRange(v, l, h, b, br) => {
                self.expr(l, env);
                self.expr(h, env);
                let gone = in_block(b);
                env.forget(&gone);
                let mut x = env.clone();
                x.forget_vars(&[*v]);
                let kept = |a: &Atom| !gone.whole.iter().any(|s| mentions(a, *s)) && !matches!(a, Atom::LenAt(s, _) if gone.parts.contains(s));
                if let Some((a, c)) = linear(l).filter(|a| kept(&a.0)) {
                    x.add(a, Atom::Var(*v), -c);
                }
                if let Some((a, c)) = linear(h).filter(|a| kept(&a.0)) {
                    x.add(Atom::Var(*v), a, c - 1);
                }
                self.way(*br, &x);
                self.block(b, &mut x);
                // `for i in 0..len(t)` looked at all of `t`.
                if let (Some((Atom::Zero, 0)), HK::Builtin(B::Len, a)) = (linear(l), &h.k) {
                    let of = arg(a, 0).and_then(|e| Some((local(e)?, &e.ty))).filter(|t| !gone.any(t.0) && !gone.any(*v) && runs_through(b));
                    match of {
                        Some((t, Ty::Str)) => Self::each(&x, Place::One(t, *v), Place::Var(t), *v, &gone, env),
                        Some((t, Ty::Arr(e))) if **e == Ty::Str => Self::each(&x, Place::At(t, Ix::Var(*v)), Place::At(t, Ix::Any), *v, &gone, env),
                        _ => {}
                    }
                }
            }
            HS::ForArr(v, e, b, br) => {
                self.expr(e, env);
                let texts = e.ty == Ty::Arr(Rc::new(Ty::Str));
                let one = if texts { env.elements(e) } else { (None, (0, None)) };
                let gone = in_block(b);
                env.forget(&gone);
                let mut x = env.clone();
                x.forget_vars(&[*v]);
                match &e.k {
                    HK::Local(s) if !gone.whole.contains(s) => x.add(Atom::Zero, Atom::Len(*s), -1),
                    HK::Builtin(B::Keys, a) => match &a[..] {
                        [HArg::Val(HExpr { k: HK::Local(m), .. })] if !gone.whole.contains(m) => x.has.push((*m, Key::Var(*v))),
                        _ => {}
                    },
                    _ => {}
                }
                if texts {
                    one.0.into_iter().for_each(|s| x.say(Place::Var(*v), Chars::In(s)));
                    x.within(Atom::Len(*v), one.1);
                }
                self.way(*br, &x);
                self.block(b, &mut x);
                if texts && !gone.any(*v) && runs_through(b) {
                    let of = split_all(e).and_then(local).map(|t| (t, Place::Var(t))).or_else(|| local(e).map(|a| (a, Place::At(a, Ix::Any))));
                    if let Some((_, to)) = of.filter(|t| !gone.any(t.0)) {
                        Self::each(&x, Place::Var(*v), to, *v, &gone, env);
                    }
                }
            }
            HS::ForMap(k, v, e, b, br) => {
                self.expr(e, env);
                let gone = in_block(b);
                env.forget(&gone);
                let mut x = env.clone();
                x.forget_vars(&[*k, *v]);
                match &e.k {
                    HK::Local(m) if !gone.whole.contains(m) => x.has.push((*m, Key::Var(*k))),
                    _ => {}
                }
                self.way(*br, &x);
                self.block(b, &mut x);
            }
            HS::Match(e, arms, br) => {
                self.expr(e, env);
                let start = env.clone();
                for (i, (p, b)) in arms.iter().enumerate() {
                    let mut x = start.arm(e, p);
                    self.way(*br + i as u32, &x);
                    self.block(b, &mut x);
                    env.forget(&in_block(b));
                }
            }
            HS::Attempt { body, els, br, .. } => {
                self.way(*br, env);
                self.block(body, &mut env.clone());
                env.forget(&in_block(body));
                self.block(els, &mut env.clone());
                env.forget(&in_block(els));
            }
            HS::Assert(e, _) => {
                self.expr(e, env);
                env.learn(e, true, self.cx);
            }
            HS::Fail(e) | HS::Expr(e) => self.expr(e, env),
            HS::Return(e) => {
                e.iter().for_each(|e| self.expr(e, env));
                self.returns.push((env.clone(), e.clone()));
            }
            HS::Break | HS::Continue => {}
        }
    }

    /// Walk a target's indices, then forget what assigning to it changes.
    fn place(&mut self, p: &HPlace, env: &mut Env) {
        for (x, _) in &p.path {
            if let HProj::Index(e) | HProj::Key(e) = x {
                self.expr(e, env);
            }
        }
        let part = !p.path.is_empty() && matches!(p.root_ty, Ty::Arr(_));
        env.forget(&if part { Changes { whole: vec![], parts: vec![p.root] } } else { Changes { whole: vec![p.root], parts: vec![] } });
    }

    /// Walk an expression in the order it runs. Afterwards `env` holds without what it changed.
    fn expr(&mut self, e: &HExpr, env: &mut Env) {
        if let Some(b) = e.seen {
            if env.dead() {
                self.dead.ways.extend([b, b + 1]);
            } else if let Some(v) = env.decide(e) {
                self.dead.ways.push(b + v as u32);
            }
        }
        match &e.k {
            HK::And(a, b) | HK::Or(a, b) => {
                self.expr(a, env);
                let mut x = env.clone();
                x.learn(a, matches!(e.k, HK::And(..)), self.cx);
                self.expr(b, &mut x);
                env.forget(&in_expr(b));
            }
            HK::If(c, a, b) => {
                self.expr(c, env);
                for (arm, truth) in [(a, true), (b, false)] {
                    let mut x = env.clone();
                    x.learn(c, truth, self.cx);
                    self.expr(arm, &mut x);
                }
                env.forget(&in_expr(a));
                env.forget(&in_expr(b));
            }
            HK::Coalesce(a, b, br) => {
                self.expr(a, env);
                if env.some(a) || env.dead() {
                    self.dead.ways.push(*br);
                }
                self.expr(b, &mut env.clone());
                env.forget(&in_expr(b));
            }
            HK::Match(a, arms, br) => {
                self.expr(a, env);
                let start = env.clone();
                for (i, (p, b)) in arms.iter().enumerate() {
                    let mut x = start.arm(a, p);
                    self.way(*br + i as u32, &x);
                    self.expr(b, &mut x);
                    env.forget(&in_expr(b));
                }
            }
            HK::Some(a) | HK::Not(a) | HK::Neg(a) | HK::BitNot(a) | HK::Field(a, _) => self.expr(a, env),
            HK::Bin(_, a, b) | HK::Index(a, b) | HK::Key(a, b) => {
                self.expr(a, env);
                self.expr(b, env);
            }
            HK::Call(_, a) | HK::Builtin(_, a) => {
                for a in a {
                    match a {
                        HArg::Val(e) => self.expr(e, env),
                        HArg::Mut(p) => self.place(p, env),
                        HArg::Fun(_) => {}
                    }
                }
                if let HK::Call(f, _) = &e.k {
                    match &self.cx.says(*f).done {
                        Some(facts) => env.told(facts, a),
                        None => env.le.push(NEVER),
                    }
                    let gone = in_expr(e);
                    if !gone.none() {
                        env.forget(&gone);
                    }
                }
            }
            HK::Arr(a) | HK::Struct(_, a) | HK::Variant(_, _, a) | HK::Concat(a) => a.iter().for_each(|a| self.expr(a, env)),
            HK::Map(a) => a.iter().for_each(|(k, v)| {
                self.expr(k, env);
                self.expr(v, env);
            }),
            HK::Int(_) | HK::Float(_) | HK::Bool(_) | HK::Str(_) | HK::NoneV | HK::Local(_) | HK::Hole(_) => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::diag::{Sources, SrcFile};
    use crate::project::analyze;
    use crate::verify::{Pool, Rng, Runner, Search};

    struct Gen {
        r: Rng,
        n: usize,
        /// Int variables in scope, and which of them can be assigned.
        ints: Vec<(String, bool)>,
        loops: usize,
        /// Texts, if this program has any.
        texts: Vec<String>,
    }
    impl Gen {
        fn pick<'a>(&mut self, xs: &[&'a str]) -> &'a str {
            xs[self.r.below(xs.len())]
        }
        fn name(&mut self) -> String {
            self.n += 1;
            format!("v{}", self.n)
        }
        /// A text, and at times one that is not a variable.
        fn text(&mut self) -> String {
            let v = self.texts[self.r.below(self.texts.len())].clone();
            match self.r.below(14) {
                0 => format!("slice({}, 1, len({}))", v, v),
                1 => format!("slice({} + \"000\", 0, 3)", v),
                2 => format!("trim({})", v),
                3 => format!("({} + {})", v, self.pick(&["s", "\"7\"", "\"\"", "\"x\""])),
                4 => self.pick(&["ws[0]", "ws[1]", "ws[i]", "ws[i + 1]"]).into(),
                5 => format!("to_str({})", self.atom()),
                6 => format!("(if {} {{ {} }} else {{ \"12\" }})", self.cond(0), v),
                7 => format!("f\"{{{}}}{{{}}}\"", v, self.pick(&["s", "n"])),
                _ => v,
            }
        }
        fn texts_cond(&mut self) -> String {
            let v = self.text();
            let c = match self.r.below(12) {
                0 => format!("{} == {}", v, self.pick(&["\"\"", "\"12\"", "s"])),
                1 => format!("len({}) {} {}", v, self.pick(&["<", ">", "==", "<="]), self.r.below(5)),
                2 => format!("contains({}, {})", self.pick(&["\"0123456789\"", "\"01a\"", "s"]), v),
                3 | 4 => format!("only({}, {})", v, self.pick(&["\"0123456789\"", "\"0123456789\"", "\"19\"", "s", "\"5-\""])),
                5 => format!("contains(ws, {})", self.pick(&["\"\"", "\"1\""])),
                6 => format!("small({}, {})", v, self.atom()),
                _ => format!("digits({})", v),
            };
            if self.r.below(3) == 0 { c } else { format!("!({})", c) }
        }
        fn texts_stmt(&mut self, d: usize, out: &mut String) {
            let leave = if self.loops > 0 { self.pick(&["return 1", "return 1", "break", "continue"]) } else { "return 1" };
            match self.r.below(if d == 0 { 10 } else { 16 }) {
                0 | 1 => *out += &format!("i = parse_int({}) ?? 7\n", self.text()),
                2 => {
                    let (n, e) = (self.name(), self.text());
                    *out += &format!("let {} = {}\n", n, e);
                    self.texts.push(n);
                }
                3 => *out += &format!("u = {}\n", self.text()),
                4 => {
                    let e = self.text();
                    *out += &match self.r.below(6) {
                        0 => format!("push(mut ws, {})\n", e),
                        1 => format!("if len(ws) > 0 {{ ws[0] = {} }}\n", e),
                        2 => "ws = qs\n".into(),
                        3 => format!("ws = split({}, \"\")\n", e),
                        4 => "if len(ws) > 1 { ws = slice(ws, 1, len(ws)) }\n".into(),
                        _ => format!("ws = split({}, \"-\")\n", e),
                    };
                }
                5 => *out += &format!("match parse_int({}) {{ none => {{ i += 1 }}\nsome(z) => {{ i = z }} }}\n", self.text()),
                6 => *out += &format!("attempt {{ need({})? }} else {{ {} }}\n", self.text(), leave),
                7..=9 => *out += &format!("if {} {{ {} }}\n", self.texts_cond(), leave),
                k => {
                    // A loop over characters or elements, usually with a check, and more in it.
                    let (n, c, v) = (self.name(), self.name(), self.texts[self.r.below(self.texts.len())].clone());
                    let digit = |c: &str| format!("{} < '0' || {} > '9'", c, c);
                    let scope = self.texts.len();
                    let from = if self.r.below(5) == 0 { 1 } else { 0 };
                    let (head, test) = match k {
                        10 => (format!("for {} in {}..len({}) {{\nlet {} = code({}, {})\n", n, from, v, c, v, n), digit(&c)),
                        11 => (format!("for {} in {}..len({}) {{\n", n, from, v), digit(&format!("code({}, {})", v, n))),
                        12 => (format!("for {} in split({}, \"\") {{\n", c, v), format!("!contains({}, {})", self.pick(&["\"0123456789\"", "s"]), c)),
                        13 => (format!("for {} in {}..len({}) {{\nlet {} = slice({}, {}, {} + 1)\n", n, from, v, c, v, n, n), format!("!contains(\"0123456789\", {})", c)),
                        14 => (format!("for {} in {}..len(ws) {{\n", n, from), format!("!digits(ws[{}])", n)),
                        _ => (format!("for {} in ws {{\n", c), format!("!digits({}) || len({}) > 3", c, c)),
                    };
                    *out += &head;
                    self.loops += 1;
                    if self.r.below(4) == 0 {
                        self.block(d - 1, out);
                    }
                    if self.r.below(6) > 0 {
                        *out += &format!("if {} {{ {} }}\n", test, self.pick(&["return 1", "return 1", "return 1", "break", "continue", "i += 1"]));
                    }
                    if self.r.below(3) == 0 {
                        self.block(d - 1, out);
                    }
                    self.loops -= 1;
                    self.texts.truncate(scope);
                    *out += "}\n";
                }
            }
        }
        /// Helpers that check texts, right and nearly right.
        fn helpers(&mut self) -> String {
            let first = self.pick(&["if a == \"\" { return false }", "if a == \"\" { return false }", "if a == \"\" { return true }", "if len(a) > 9 { return false }"]);
            let from = self.pick(&["0", "0", "0", "1"]);
            let test = self.pick(&["c < '0' || c > '9'", "c < '0' || c > '9'", "!(c >= '0' && c <= '9')", "c < '0' && c > '9'", "c < '0' || c > ':'"]);
            let out = self.pick(&["return false", "return false", "return false", "break", "continue", "return true"]);
            let last = self.pick(&["return true", "return true", "return true", "return a != \"12\"", "return len(a) < 4"]);
            let digits = format!("fn digits(a: str) -> bool {{\n{}\nfor i in {}..len(a) {{\nlet c = code(a, i)\nif {} {{ {} }}\n}}\n{}\n}}\n", first, from, test, out, last);
            let out = self.pick(&["return false", "return false", "break"]);
            let only = format!("fn only(a: str, b: str) -> bool {{\nfor c in split(a, \"\") {{ if !contains(b, c) {{ {} }} }}\nreturn {}\n}}\n", out, self.pick(&["true", "true", "len(a) > 0"]));
            let small = format!("fn small(a: str, k: int) -> bool {{ return {} }}\n", self.pick(&["len(a) <= k && k < 9", "k > 2 || len(a) < k", "len(a) > 0 && len(a) < 3"]));
            let need = format!("fn need(a: str) fails {{\nif {} {{ fail \"no\" }}\n}}\n", self.pick(&["!digits(a) || len(a) > 5", "!digits(a) && len(a) > 5", "!only(a, \"0123456789\") || a == \"\""]));
            digits + &only + &small + &need
        }
        fn atom(&mut self) -> String {
            match self.r.below(8) {
                0 => self.r.below(4).to_string(),
                1 | 2 => format!("len({})", self.pick(&["xs", "ys", "m"])),
                _ => self.ints[self.r.below(self.ints.len())].0.clone(),
            }
        }
        fn int(&mut self) -> String {
            let a = self.atom();
            match self.r.below(4) {
                0 => format!("{} + {}", a, self.r.below(3)),
                1 => format!("{} - {}", a, self.r.below(3)),
                _ => a,
            }
        }
        fn cond(&mut self, d: usize) -> String {
            match self.r.below(if d == 0 { 7 } else { 11 }) {
                0 => format!("contains(m, {})", self.atom()),
                7 | 8 => format!("({} && {})", self.cond(d - 1), self.cond(d - 1)),
                9 => format!("({} || {})", self.cond(d - 1), self.cond(d - 1)),
                10 => format!("!({})", self.cond(d - 1)),
                // Things that change what an earlier clause saw.
                1 if self.r.below(3) == 0 => format!("(pop(mut {}) ?? 0) < {}", self.pick(&["xs", "ys"]), self.atom()),
                _ => format!("{} {} {}", self.int(), self.pick(&["<", "<=", ">", ">=", "==", "!="]), self.int()),
            }
        }
        fn block(&mut self, d: usize, out: &mut String) {
            let (scope, texts) = (self.ints.len(), self.texts.len());
            for _ in 0..1 + self.r.below(4) {
                self.stmt(d, out);
            }
            self.ints.truncate(scope);
            self.texts.truncate(texts);
        }
        fn inner(&mut self, d: usize, var: Option<String>, out: &mut String) {
            self.loops += 1;
            let scope = self.ints.len();
            self.ints.extend(var.map(|v| (v, false)));
            self.block(d, out);
            self.ints.truncate(scope);
            self.loops -= 1;
        }
        fn stmt(&mut self, d: usize, out: &mut String) {
            if !self.texts.is_empty() && self.r.below(2) == 0 {
                return self.texts_stmt(d, out);
            }
            let vars: Vec<String> = self.ints.iter().filter(|v| v.1).map(|v| v.0.clone()).collect();
            let v = vars[self.r.below(vars.len())].clone();
            match self.r.below(if d == 0 { 9 } else { 17 }) {
                0 => {
                    let (n, var, e) = (self.name(), self.r.below(2) == 0, self.int());
                    *out += &format!("{} {} = {}\n", if var { "var" } else { "let" }, n, e);
                    self.ints.push((n, var));
                }
                1 => *out += &format!("{} = {}\n", v, self.int()),
                2 => *out += &format!("{} {} {}\n", v, self.pick(&["+=", "-="]), self.r.below(3)),
                3 => *out += &format!("push(mut {}, {})\n", self.pick(&["xs", "ys"]), self.atom()),
                4 => *out += self.pick(&["let _ = pop(mut xs)\n", "xs = ys\n", "ys = xs\n", "ys = []\n", "xs += ys\n", "if len(xs) > 0 { xs[0] = 1 }\n"]),
                5 => *out += &format!("m[{}] = 1\n", self.atom()),
                6 => *out += &format!("remove(mut m, {})\n", self.atom()),
                7 => *out += &format!("{} = get(m, {}) ?? 7\n", v, self.atom()),
                8 => {
                    let c = self.cond(1);
                    let leave = if self.loops > 0 { self.pick(&["return 1", "break", "continue"]) } else { "return 1" };
                    *out += &format!("if {} {{ {} }}\n", c, leave);
                }
                9..=11 => {
                    *out += &format!("if {} {{\n", self.cond(2));
                    self.block(d - 1, out);
                    if self.r.below(2) == 0 {
                        *out += "} else {\n";
                        self.block(d - 1, out);
                    }
                    *out += "}\n";
                }
                12 => {
                    *out += &format!("while {} {{\n{} += 1\n", self.cond(1), v);
                    self.inner(d - 1, None, out);
                    *out += "}\n";
                }
                13 => {
                    let (n, a, b) = (self.name(), self.int(), self.int());
                    *out += &format!("for {} in {}..{} {{\n", n, a, b);
                    self.inner(d - 1, Some(n), out);
                    *out += "}\n";
                }
                14 => {
                    let n = self.name();
                    *out += &format!("for {} in {} {{\n", n, self.pick(&["xs", "ys", "keys(m)"]));
                    self.inner(d - 1, Some(n), out);
                    *out += "}\n";
                }
                15 => {
                    let (n, w) = (self.name(), self.name());
                    *out += &format!("for {}, {} in m {{\n", n, w);
                    self.inner(d - 1, Some(n), out);
                    *out += "}\n";
                }
                _ => {
                    *out += &format!("match {} {{\n0 => {{\n", self.atom());
                    self.block(d - 1, out);
                    *out += "}\n_ => {\n";
                    self.block(d - 1, out);
                    *out += "}\n}\n";
                }
            }
        }
    }

    /// Runs functions that are full of guards: nothing that is proven dead may ever happen.
    /// Returns how many programs, outcomes, lines, and defaults of `parse_int` there were.
    fn never_runs(seeds: std::ops::Range<u64>, texts: bool, cases: usize) -> [usize; 4] {
        let mut n = [0; 4];
        for seed in seeds {
            let ints = vec![("i".to_string(), true), ("n".to_string(), false), ("k".to_string(), false)];
            let mut g = Gen { r: Rng::new(seed), n: 0, ints, loops: 0, texts: if texts { vec!["s".into(), "u".into()] } else { vec![] } };
            let helpers = if texts { g.helpers() } else { String::new() };
            let mut body = String::new();
            g.block(3, &mut body);
            let pre = if seed % 3 == 0 { format!("  pre {}\n", ["n < len(as)", "n <= k && k < 5", "len(as) == len(bs)"][seed as usize / 3 % 3]) } else { String::new() };
            let (more, start) = if texts { (", s: str, qs: [str]", "var u = s\nvar ws = qs\n") } else { ("", "") };
            let text = format!("fn f(as: [int], bs: [int], q: {{int: int}}, n: int, k: int{}) -> int\n{}{{\nvar xs = as\nvar ys = bs\nvar m = q\nvar i = 0\n{}{}return 0\n}}\n{}", more, pre, start, body, helpers);
            let l = analyze(Sources { files: vec![SrcFile { path: "gen.oopsie".into(), text: text.clone() }] });
            // Some have statements after a `return`, or read a list they change; those don't compile.
            if !l.ok() {
                assert!(l.diags.iter().all(|d| matches!(d.code, "E108" | "E109")), "{}\n{}", l.diags[0].msg, text);
                continue;
            }
            n[0] += 1;
            let f = l.prog.find("f").unwrap();
            let d = dead(&l.prog, f);
            let mut pool = Pool::default();
            pool.mine(&l.prog, f);
            let mut s = Search::new(&l.prog, f, &pool, cases);
            let mut r = Runner::new(&l.prog, f, &pool);
            let all: Vec<u32> = (0..text.lines().count() as u32 + 1).collect();
            r.follow(&all);
            for _ in 0..cases {
                let c = s.next();
                if r.admits(&c) {
                    r.run(&c, 3000);
                }
            }
            for &w in &d.ways {
                let b = &l.prog.branches[w as usize];
                assert!(!r.vm.cov[w as usize], "seed {}: {:?} ran in\n{}", seed, b, text);
                n[3] += (b.name == "default used") as usize;
            }
            for &k in &d.lines {
                assert!(!r.vm.ran[0].1[k as usize], "seed {}: line {} ran in\n{}", seed, k, text);
            }
            n[1] += d.ways.len();
            n[2] += d.lines.len();
        }
        n
    }

    /// Is a default of `parse_int`, or the arm for `none`, proven dead in this body?
    fn default_dead(body: &str) -> bool {
        let text = format!(
            "const DIGITS: str = \"0123456789\"\nfn f(s: str, u: str) -> int fails {{\n{}\n}}\n\
             fn digits(a: str) -> bool {{\nif a == \"\" {{ return false }}\nfor i in 0..len(a) {{\nlet c = code(a, i)\nif c < '0' || c > '9' {{ return false }}\n}}\nreturn true\n}}\n\
             fn only(a: str, b: str) -> bool {{\nfor c in split(a, \"\") {{ if !contains(b, c) {{ return false }} }}\nreturn true\n}}\n\
             fn digit(c: int) -> bool {{ return c >= '0' && c <= '9' }}\n\
             fn need(a: str) fails {{ if !digits(a) || len(a) > 9 {{ fail \"no\" }} }}\n",
            body
        );
        let l = analyze(Sources { files: vec![SrcFile { path: "f.oopsie".into(), text: text.clone() }] });
        assert!(l.ok(), "{}: {}\n{}", l.src.at(l.diags[0].span), l.diags[0].msg, text);
        let f = l.prog.find("f").unwrap();
        let all = &l.prog.branches;
        dead(&l.prog, f).ways.iter().any(|&w| all[w as usize].name == "default used" || l.src.text(all[w as usize].at).contains("none"))
    }

    #[test]
    fn a_default_is_dead_only_after_a_full_check() {
        let yes = [
            // As agents wrote it.
            "let p = split(s, \"-\")\nif len(p) != 2 || len(p[0]) != 4 || len(p[1]) != 2 { fail \"x\" }\nfor x in p { if !only(x, DIGITS) { fail \"x\" } }\nreturn parse_int(p[1]) ?? 0",
            "if s == \"\" || len(s) > 9 { fail \"x\" }\nfor i in 0..len(s) {\nlet c = code(s, i)\nif c < '0' || c > '9' { fail \"x\" }\n}\nreturn parse_int(s) ?? 0",
            "if len(s) == 0 || len(s) > 9 { fail \"x\" }\nfor i in 0..len(s) { if !digit(code(s, i)) { fail \"x\" } }\nreturn parse_int(s) ?? 0",
            "if !digits(s) || len(s) > 18 { fail \"x\" }\nmatch parse_int(s) { none => { fail \"x\" }\nsome(n) => { return n } }",
            "need(s)?\nreturn parse_int(s) ?? 0",
            "let p = split(s, \"-\")\nfor x in p { if !digits(x) || len(x) > 9 { fail \"x\" } }\nreturn parse_int(p[0]) ?? 0",
            "let p = split(s, \" \")\nif contains(p, \"\") || len(p) != 2 { fail \"x\" }\nfor i in 0..len(p) { if !only(p[i], DIGITS) || len(p[i]) > 5 { fail \"x\" } }\nlet a = p[0]\nreturn parse_int(a) ?? 0",
            "for i in 0..len(s) { if !contains(DIGITS, slice(s, i, i + 1)) { fail \"x\" } }\nreturn parse_int(slice(s + \"000\", 0, 3)) ?? 0",
            "let t = if digits(s) { s } else { \"0\" }\nif len(s) > 9 { fail \"x\" }\nif !digits(s) { fail \"x\" }\nreturn len(t) + (parse_int(s) ?? 0)",
        ];
        for b in yes {
            assert!(default_dead(b), "not proven:\n{}", b);
        }
        let no = [
            // Many digits don't fit into an int, and no digits are no number.
            "if !digits(s) { fail \"x\" }\nreturn parse_int(s) ?? 0",
            "if !only(s, DIGITS) || len(s) > 9 { fail \"x\" }\nreturn parse_int(s) ?? 0",
            // Something else than what was checked.
            "if !digits(s) || len(s) > 9 { fail \"x\" }\nreturn parse_int(u) ?? 0",
            "var t = s\nif !digits(t) || len(t) > 9 { fail \"x\" }\nt = u\nreturn parse_int(t) ?? 0",
            "var p = split(s, \"-\")\nfor x in p { if !digits(x) || len(x) > 9 { fail \"x\" } }\np[0] = u\nreturn parse_int(p[0]) ?? 0",
            "var p = split(s, \"-\")\nfor x in p { if !digits(x) || len(x) > 9 { fail \"x\" } }\npush(mut p, u)\nreturn parse_int(p[len(p) - 1]) ?? 0",
            "let p = split(s, \"-\")\nvar i = 0\nif !digits(p[i]) || len(p[i]) > 9 { fail \"x\" }\ni += 1\nreturn parse_int(p[i]) ?? 0",
            "let p = split(s, \"-\")\nif !digits(p[0]) || len(p[0]) > 9 { fail \"x\" }\nreturn parse_int(p[1]) ?? 0",
            "let p = split(s, \"-\")\nlet i = len(p)\nif !digits(p[i - 1]) || len(p[i - 1]) > 9 { fail \"x\" }\nreturn parse_int(p[0]) ?? 0",
            // Not all of it.
            "if s == \"\" || len(s) > 9 { fail \"x\" }\nfor i in 1..len(s) { if !digit(code(s, i)) { fail \"x\" } }\nreturn parse_int(s) ?? 0",
            "if s == \"\" || len(s) > 9 { fail \"x\" }\nfor i in 0..len(s) { if !digit(code(s, i)) { break } }\nreturn parse_int(s) ?? 0",
            "if s == \"\" || len(s) > 9 { fail \"x\" }\nfor i in 0..len(s) {\nif i == 2 { continue }\nif !digit(code(s, i)) { fail \"x\" }\n}\nreturn parse_int(s) ?? 0",
            "if s == \"\" || len(s) > 9 { fail \"x\" }\nvar bad = 0\nfor i in 0..len(s) { if !digit(code(s, i)) { bad += 1 } }\nreturn parse_int(s) ?? bad",
            // Only one of the two has to hold.
            "if !digits(s) && len(s) > 9 { fail \"x\" }\nreturn parse_int(s) ?? 0",
            "if digits(s) || len(s) > 9 { fail \"x\" }\nreturn parse_int(s) ?? 0",
            "var bad = 0\nattempt { need(s)? } else { bad = 1 }\nreturn parse_int(s) ?? bad",
        ];
        for b in no {
            assert!(!default_dead(b), "wrongly proven:\n{}", b);
        }
    }

    #[test]
    fn what_is_proven_dead_never_runs() {
        let n = never_runs(0..1500, false, 150);
        // Not an empty promise: there was much to prove.
        assert!(n[0] > 1000 && n[1] > 2000 && n[2] > 1000, "{:?}", n);
    }

    #[test]
    fn what_is_proven_dead_about_texts_never_runs() {
        let n = never_runs(0..2500, true, 200);
        assert!(n[0] > 1000 && n[3] > 100, "{:?}", n);
    }
}
