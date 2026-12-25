//! Old and new values side by side, when an edit changes a type or a signature. What both
//! versions know is carried over by name and compared; what only one of them knows is named.
use crate::check::{visit, V};
use crate::hir::*;
use crate::value::{lit, Key, OMap, Val};
use crate::verify::{same_log, same_type, End, Mode, Out};
use std::cell::RefCell;
use std::collections::HashMap;
use std::rc::Rc;

/// Something that only the new version has: a field, a value in a variant, a parameter.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Part {
    Field(usize, usize),
    Payload(usize, usize, usize),
    Param(usize),
}

/// For each place in the new version, its place in the old one.
type Link = Vec<Option<usize>>;

pub struct Bridge<'a> {
    p: &'a Prog,
    f: usize,
    q: &'a Prog,
    g: usize,
    structs: HashMap<(usize, usize), Link>,
    /// For each new variant, the old one and where its values were.
    enums: HashMap<(usize, usize), Vec<Option<(usize, Link)>>>,
    params: Link,
    /// Take what is gone and what is new for the same thing under another name, if the types say so.
    guess: bool,
    same: RefCell<HashMap<(Ty, Ty), bool>>,
    /// Can the results be compared?
    ret: bool,
    /// What only the new version has: values, and variants, which are never made for the old one.
    pub added: Vec<(Part, String, Ty)>,
    pub variants: Vec<String>,
    pub renamed: Vec<String>,
    /// What the old version had and the new one has no counterpart for.
    pub lost: Vec<String>,
    /// Why the two can't be compared at all.
    pub blind: Option<String>,
    /// What the new parts are set to. A part that is not here can hold anything.
    pub fixed: HashMap<Part, Val>,
}

/// How two outcomes compare.
#[derive(PartialEq)]
pub enum Fit {
    Same,
    Differs,
    /// The old parts agree, but this new part of a `mut` parameter was changed.
    Touches(Part),
}

/// The plainest value of a type.
fn neutral(p: &Prog, t: &Ty, depth: u32) -> Val {
    match t {
        Ty::Int => Val::Int(0),
        Ty::Float => Val::Float(0.0),
        Ty::Bool => Val::Bool(false),
        Ty::Str => Val::str(""),
        Ty::Arr(_) => Val::arr(vec![]),
        Ty::Map(..) => Val::Map(Rc::new(OMap::default())),
        Ty::Opt(_) => Val::None,
        Ty::Unit | Ty::Err => Val::Unit,
        Ty::Struct(s) => Val::Struct(Rc::new(p.structs[*s].fields.iter().map(|f| neutral(p, &f.1, depth + 1)).collect())),
        Ty::Enum(e) => variant(p, *e, |_| true, depth),
    }
}

/// The plainest value of an enum among these variants: the first without values, or else the first.
fn variant(p: &Prog, e: usize, known: impl Fn(usize) -> bool, depth: u32) -> Val {
    let vs = &p.enums[e].variants;
    let ok = || (0..vs.len()).filter(|&i| known(i));
    // A variant that holds the enum itself has no plainest value.
    let i = ok().find(|&i| vs[i].1.is_empty()).or_else(|| ok().find(|_| depth < 8)).unwrap_or(0);
    let xs: Vec<Val> = if depth < 8 { vs[i].1.iter().map(|t| neutral(p, t, depth + 1)).collect() } else { vec![] };
    Val::Enum(i as u32, if xs.is_empty() { None } else { Some(Rc::new(xs)) })
}

/// The value of an expression made of literals only.
fn constant(e: &HExpr) -> Option<Val> {
    let all = |v: &[HExpr]| v.iter().map(constant).collect::<Option<Vec<_>>>();
    Some(match &e.k {
        HK::Int(i) => Val::Int(*i),
        HK::Float(x) => Val::Float(*x),
        HK::Bool(b) => Val::Bool(*b),
        HK::Str(s) => Val::Str(s.clone()),
        HK::NoneV => Val::None,
        HK::Some(x) => Val::some(constant(x)?),
        HK::Neg(x) => match constant(x)? {
            Val::Int(i) => Val::Int(i.checked_neg()?),
            Val::Float(x) => Val::Float(-x),
            _ => return None,
        },
        HK::Arr(v) => Val::arr(all(v)?),
        HK::Map(v) => {
            let mut m = OMap::default();
            for (k, x) in v {
                m.insert(Key::of(&constant(k)?), constant(x)?);
            }
            Val::Map(Rc::new(m))
        }
        HK::Struct(_, v) => Val::Struct(Rc::new(all(v)?)),
        HK::Variant(_, i, v) => Val::Enum(*i as u32, if v.is_empty() { None } else { Some(Rc::new(all(v)?)) }),
        _ => return None,
    })
}

impl<'a> Bridge<'a> {
    pub fn new(p: &'a Prog, f: usize, q: &'a Prog, g: usize) -> Bridge<'a> {
        Bridge::guess(p, f, q, g, true)
    }
    pub fn guess(p: &'a Prog, f: usize, q: &'a Prog, g: usize, guess: bool) -> Bridge<'a> {
        let (x, y) = (&p.fns[f], &q.fns[g]);
        let mut b = Bridge {
            p,
            f,
            q,
            g,
            structs: HashMap::new(),
            enums: HashMap::new(),
            params: vec![None; y.params.len()],
            guess,
            same: RefCell::new(HashMap::new()),
            ret: true,
            added: vec![],
            variants: vec![],
            renamed: vec![],
            lost: vec![],
            blind: None,
            fixed: HashMap::new(),
        };
        // Parameters go together by name, and what is left by type and order.
        let (old, new) = (|i: usize| &x.slots[i].name, |j: usize| &y.slots[j].name);
        let mut changed = vec![];
        for j in 0..y.params.len() {
            if let Some(i) = (0..x.params.len()).find(|&i| old(i) == new(j)) {
                if b.relate(&x.params[i].ty, &y.params[j].ty) {
                    b.params[j] = Some(i);
                } else {
                    changed.push((i, j));
                }
            }
        }
        for i in 0..x.params.len() {
            if b.params.contains(&Some(i)) || changed.iter().any(|c| c.0 == i) {
                continue;
            }
            let fits = |b: &mut Bridge, j: usize| b.params[j].is_none() && !changed.iter().any(|c| c.1 == j) && b.relate(&x.params[i].ty, &y.params[j].ty);
            match (0..y.params.len()).find(|&j| guess && fits(&mut b, j)) {
                Some(j) => {
                    b.params[j] = Some(i);
                    b.renamed.push(format!("parameter `{}` is now `{}`", old(i), new(j)));
                }
                None => b.lost.push(format!("parameter `{}` is gone", old(i))),
            }
        }
        // What one of them is told, the other never learns.
        if !b.lost.is_empty() && !y.params.is_empty() && b.params.iter().all(|i| i.is_none()) {
            b.blind = Some(b.lost[0].clone());
        }
        for &(i, j) in &changed {
            let what = format!("parameter `{}` {}", old(i), b.went(&x.params[i].ty, &y.params[j].ty));
            b.blind.get_or_insert(what.clone());
            b.lost.push(what);
        }
        for j in 0..y.params.len() {
            match b.params[j] {
                None if !changed.iter().any(|c| c.1 == j) => {
                    b.added.push((Part::Param(j), new(j).clone(), y.params[j].ty.clone()));
                }
                Some(i) if x.params[i].mutable && !y.params[j].mutable => b.lost.push(format!("parameter `{}` is no longer `mut`", old(i))),
                _ => {}
            }
        }
        if x.ret != Ty::Unit && !(b.relate(&x.ret, &y.ret) && b.shares(&x.ret, &y.ret)) {
            b.ret = false;
            let what = format!("the result {}", b.went(&x.ret, &y.ret));
            // Whether it fails or traps is not worth calling a comparison.
            if x.eff == 0 && !(0..y.params.len()).any(|j| y.params[j].mutable && b.params[j].is_some()) {
                b.blind.get_or_insert(what.clone());
            }
            b.lost.push(what);
        } else if x.ret == Ty::Unit && y.ret != Ty::Unit {
            b.ret = false;
        }
        b
    }

    fn went(&self, a: &Ty, b: &Ty) -> String {
        let (a, b) = (self.p.ty(a), self.q.ty(b));
        if a == b { format!("is `{}`, of which nothing is left but the name", a) } else { format!("went from `{}` to `{}`", a, b) }
    }

    /// Does a value of these related types have any part left that can be compared?
    fn shares(&self, a: &Ty, b: &Ty) -> bool {
        let (Ty::Struct(i), Ty::Struct(j)) = (a, b) else { return true };
        self.p.structs[*i].fields.is_empty() || self.structs[&(*i, *j)].iter().any(|l| l.is_some())
    }

    fn plain(&self, a: &Ty, b: &Ty) -> bool {
        if !matches!(b, Ty::Arr(_) | Ty::Map(..) | Ty::Opt(_) | Ty::Struct(_) | Ty::Enum(_)) {
            return a == b;
        }
        *self.same.borrow_mut().entry((a.clone(), b.clone())).or_insert_with(|| same_type(self.p, a, self.q, b, &mut HashMap::new()))
    }

    /// Can values of the old type `a` be carried over into the new type `b`? Notes what is left out.
    fn relate(&mut self, a: &Ty, b: &Ty) -> bool {
        match (a, b) {
            (Ty::Arr(a), Ty::Arr(b)) | (Ty::Opt(a), Ty::Opt(b)) => self.relate(a, b),
            (Ty::Map(k, a), Ty::Map(l, b)) => k == l && self.relate(a, b),
            (Ty::Struct(i), Ty::Struct(j)) => self.relate_structs(*i, *j),
            (Ty::Enum(i), Ty::Enum(j)) => self.relate_enums(*i, *j),
            // `T` may become `T?`; the other way round `none` is lost.
            (a, Ty::Opt(b)) => self.relate(a, b),
            (Ty::Opt(a), b) => {
                let ok = self.relate(a, b);
                if ok {
                    self.lose(format!("`{}` became `{}`, which can't be `none`", self.p.ty(&Ty::Opt(a.clone())), self.q.ty(b)));
                }
                ok
            }
            (a, b) => a == b,
        }
    }

    fn lose(&mut self, what: String) {
        if !self.lost.contains(&what) {
            self.lost.push(what);
        }
    }

    /// The same type, or one that took the place of another.
    fn heir(&self, old: &str, new: &str) -> bool {
        let known = |p: &Prog, n: &str| p.structs.iter().any(|s| s.name == n) || p.enums.iter().any(|e| e.name == n);
        old == new || !known(self.q, old) && !known(self.p, new)
    }

    fn relate_structs(&mut self, i: usize, j: usize) -> bool {
        if self.structs.contains_key(&(i, j)) {
            return true;
        }
        let (p, q) = (self.p, self.q);
        let (x, y) = (&p.structs[i], &q.structs[j]);
        if !self.heir(&x.name, &y.name) {
            return false;
        }
        let before = (self.added.len(), self.renamed.len(), self.lost.len());
        // A type may contain itself.
        self.structs.insert((i, j), vec![]);
        let mut link: Link = vec![None; y.fields.len()];
        let mut other = vec![];
        for (n, (name, t)) in y.fields.iter().enumerate() {
            if let Some(m) = x.fields.iter().position(|f| f.0 == *name) {
                if self.relate(&x.fields[m].1, t) {
                    link[n] = Some(m);
                } else {
                    self.lose(format!("`{}.{}` went from `{}` to `{}`", y.name, name, p.ty(&x.fields[m].1), q.ty(t)));
                    other.push(n);
                }
            }
        }
        for (m, (name, t)) in x.fields.iter().enumerate() {
            if y.fields.iter().any(|f| f.0 == *name) {
                continue;
            }
            // One field gone and one of the same type new: it has another name now.
            let came: Vec<usize> = (0..link.len()).filter(|&n| !x.fields.iter().any(|f| f.0 == y.fields[n].0) && self.plain(t, &y.fields[n].1)).collect();
            let went = x.fields.iter().filter(|f| !y.fields.iter().any(|g| g.0 == f.0) && f.1 == *t).count();
            match came[..] {
                [n] if self.guess && went == 1 => {
                    link[n] = Some(m);
                    self.renamed.push(format!("`{}.{}` is now `{}.{}`", x.name, name, y.name, y.fields[n].0));
                }
                _ => self.lose(format!("`{}.{}` is gone", x.name, name)),
            }
        }
        if link.iter().all(|l| l.is_none()) && !x.fields.is_empty() && x.name != y.name {
            self.structs.remove(&(i, j));
            self.added.truncate(before.0);
            self.renamed.truncate(before.1);
            self.lost.truncate(before.2);
            return false;
        }
        for n in (0..link.len()).filter(|&n| link[n].is_none()) {
            self.added.push((Part::Field(j, n), format!("{}.{}", y.name, y.fields[n].0), y.fields[n].1.clone()));
        }
        self.structs.insert((i, j), link);
        true
    }

    fn relate_enums(&mut self, i: usize, j: usize) -> bool {
        if self.enums.contains_key(&(i, j)) {
            return true;
        }
        let (p, q) = (self.p, self.q);
        let (x, y) = (&p.enums[i], &q.enums[j]);
        if !self.heir(&x.name, &y.name) || !y.variants.iter().any(|v| x.variants.iter().any(|w| w.0 == v.0)) {
            return false;
        }
        self.enums.insert((i, j), vec![]);
        let mut link = vec![None; y.variants.len()];
        for (n, (name, ts)) in y.variants.iter().enumerate() {
            let Some(m) = x.variants.iter().position(|v| v.0 == *name) else {
                self.variants.push(format!("`{}`", name));
                continue;
            };
            let us = &x.variants[m].1;
            let mut l: Link = vec![None; ts.len()];
            for k in 0..ts.len() {
                if k < us.len() && self.relate(&us[k], &ts[k]) {
                    l[k] = Some(k);
                } else {
                    self.added.push((Part::Payload(j, n, k), format!("{}.{}", name, k), ts[k].clone()));
                }
            }
            if (0..us.len()).any(|k| !l.contains(&Some(k))) {
                let list = |p: &Prog, ts: &[Ty]| ts.iter().map(|t| p.ty(t)).collect::<Vec<_>>().join(", ");
                self.lose(format!("`{}({})` became `{}({})`", name, list(p, us), name, list(q, ts)));
            }
            link[n] = Some((m, l));
        }
        for v in x.variants.iter().filter(|v| !y.variants.iter().any(|w| w.0 == v.0)) {
            self.lose(format!("`{}` is gone from `{}`", v.0, x.name));
        }
        self.enums.insert((i, j), link);
        true
    }

    /// Does everything that the old version took or gave have a counterpart in the new one?
    pub fn wider(&self) -> bool {
        self.lost.is_empty() && self.blind.is_none()
    }

    fn part(&self, k: Part, v: &Val) -> Val {
        self.fixed.get(&k).unwrap_or(v).clone()
    }

    /// A new value as the old version knows it, and that value itself, without what the old one
    /// can't express and with the new parts set as they should be. What is gone has no value: the
    /// interpreter stops where the old version looks at it.
    fn split(&self, a: &Ty, b: &Ty, v: &Val) -> (Val, Val) {
        if self.plain(a, b) {
            return (v.clone(), v.clone());
        }
        match (a, b, v) {
            (Ty::Arr(a), Ty::Arr(b), Val::Arr(x)) => {
                let (o, n): (Vec<_>, Vec<_>) = x.iter().map(|x| self.split(a, b, x)).unzip();
                (Val::arr(o), Val::arr(n))
            }
            (Ty::Map(_, a), Ty::Map(_, b), Val::Map(m)) => {
                let (mut o, mut n) = (OMap::default(), OMap::default());
                for (k, x) in m.iter() {
                    let (x, y) = self.split(a, b, x);
                    o.insert(k.clone(), x);
                    n.insert(k.clone(), y);
                }
                (Val::Map(Rc::new(o)), Val::Map(Rc::new(n)))
            }
            (Ty::Opt(a), Ty::Opt(b), Val::Some(x)) => {
                let (o, n) = self.split(a, b, x);
                (Val::some(o), Val::some(n))
            }
            (Ty::Opt(_), Ty::Opt(_), _) => (Val::None, Val::None),
            (a, Ty::Opt(b), v) => {
                let plain;
                let x = match v {
                    Val::Some(x) => &**x,
                    _ => {
                        plain = neutral(self.q, b, 0);
                        &plain
                    }
                };
                let (o, n) = self.split(a, b, x);
                (o, Val::some(n))
            }
            (Ty::Opt(a), b, v) => {
                let (o, n) = self.split(a, b, v);
                (Val::some(o), n)
            }
            (Ty::Struct(i), Ty::Struct(j), Val::Struct(x)) => {
                let (from, to) = (&self.p.structs[*i].fields, &self.q.structs[*j].fields);
                let mut old: Vec<Option<Val>> = vec![None; from.len()];
                let mut new = vec![];
                for (n, m) in self.structs[&(*i, *j)].iter().enumerate() {
                    new.push(match *m {
                        Some(m) => {
                            let (o, v) = self.split(&from[m].1, &to[n].1, &x[n]);
                            old[m] = Some(o);
                            v
                        }
                        None => self.part(Part::Field(*j, n), &x[n]),
                    });
                }
                let old = old.into_iter().map(Option::unwrap_or_default);
                (Val::Struct(Rc::new(old.collect())), Val::Struct(Rc::new(new)))
            }
            (Ty::Enum(i), Ty::Enum(j), Val::Enum(t, x)) => {
                let links = &self.enums[&(*i, *j)];
                let Some((m, link)) = &links[*t as usize] else {
                    return self.split(a, b, &variant(self.q, *j, |k| links[k].is_some(), 0));
                };
                let (from, to) = (&self.p.enums[*i].variants[*m].1, &self.q.enums[*j].variants[*t as usize].1);
                let mut old: Vec<Option<Val>> = vec![None; from.len()];
                let mut new = vec![];
                for (n, k) in link.iter().enumerate() {
                    let v = &x.as_ref().unwrap()[n];
                    new.push(match *k {
                        Some(k) => {
                            let (o, v) = self.split(&from[k], &to[n], v);
                            old[k] = Some(o);
                            v
                        }
                        None => self.part(Part::Payload(*j, *t as usize, n), v),
                    });
                }
                let old: Vec<Val> = old.into_iter().map(Option::unwrap_or_default).collect();
                let pack = |v: Vec<Val>| if v.is_empty() { None } else { Some(Rc::new(v)) };
                (Val::Enum(*m as u32, pack(old)), Val::Enum(*t, pack(new)))
            }
            _ => unreachable!("{:?} and {:?} are not related", a, b),
        }
    }

    /// An old value in the new types.
    fn lift(&self, a: &Ty, b: &Ty, v: &Val) -> Val {
        if self.plain(a, b) {
            return v.clone();
        }
        let q = self.q;
        let part = |k: Part, t: &Ty| self.fixed.get(&k).cloned().unwrap_or_else(|| neutral(q, t, 0));
        match (a, b, v) {
            (Ty::Arr(a), Ty::Arr(b), Val::Arr(x)) => Val::arr(x.iter().map(|x| self.lift(a, b, x)).collect()),
            (Ty::Map(_, a), Ty::Map(_, b), Val::Map(m)) => {
                let mut n = OMap::default();
                m.iter().for_each(|(k, x)| n.insert(k.clone(), self.lift(a, b, x)));
                Val::Map(Rc::new(n))
            }
            (Ty::Opt(a), Ty::Opt(b), Val::Some(x)) => Val::some(self.lift(a, b, x)),
            (Ty::Opt(_), Ty::Opt(_), _) => Val::None,
            (a, Ty::Opt(b), v) => Val::some(self.lift(a, b, v)),
            (Ty::Opt(a), b, Val::Some(x)) => self.lift(a, b, x),
            (Ty::Struct(i), Ty::Struct(j), Val::Struct(x)) => {
                let (from, to) = (&self.p.structs[*i].fields, &q.structs[*j].fields);
                let one = |(n, m): (usize, &Option<usize>)| match *m {
                    Some(m) => self.lift(&from[m].1, &to[n].1, &x[m]),
                    None => part(Part::Field(*j, n), &to[n].1),
                };
                Val::Struct(Rc::new(self.structs[&(*i, *j)].iter().enumerate().map(one).collect()))
            }
            (Ty::Enum(i), Ty::Enum(j), Val::Enum(t, x)) => {
                let links = &self.enums[&(*i, *j)];
                let Some(n) = links.iter().position(|l| l.as_ref().is_some_and(|l| l.0 == *t as usize)) else {
                    return variant(q, *j, |k| links[k].is_some(), 0);
                };
                let (from, to) = (&self.p.enums[*i].variants[*t as usize].1, &q.enums[*j].variants[n].1);
                let one = |(k, m): (usize, &Option<usize>)| match *m {
                    Some(m) => self.lift(&from[m], &to[k], &x.as_ref().unwrap()[m]),
                    None => part(Part::Payload(*j, n, k), &to[k]),
                };
                let xs: Vec<Val> = links[n].as_ref().unwrap().1.iter().enumerate().map(one).collect();
                Val::Enum(n as u32, if xs.is_empty() { None } else { Some(Rc::new(xs)) })
            }
            _ => neutral(q, b, 0),
        }
    }

    /// Is this old value the same as that new one, as far as the old version knows?
    fn eq(&self, a: &Ty, b: &Ty, x: &Val, y: &Val, feq: &dyn Fn(f64, f64) -> bool) -> bool {
        if self.plain(a, b) {
            return x.eq_by(y, feq);
        }
        match (a, b, x, y) {
            (Ty::Arr(a), Ty::Arr(b), Val::Arr(x), Val::Arr(y)) => x.len() == y.len() && x.iter().zip(y.iter()).all(|(x, y)| self.eq(a, b, x, y, feq)),
            (Ty::Map(_, a), Ty::Map(_, b), Val::Map(x), Val::Map(y)) => x.len() == y.len() && x.iter().all(|(k, x)| y.get(k).is_some_and(|y| self.eq(a, b, x, y, feq))),
            (Ty::Opt(a), Ty::Opt(b), Val::Some(x), Val::Some(y)) => self.eq(a, b, x, y, feq),
            (Ty::Opt(_), Ty::Opt(_), x, y) => matches!((x, y), (Val::None, Val::None)),
            (a, Ty::Opt(b), x, Val::Some(y)) => self.eq(a, b, x, y, feq),
            (Ty::Opt(a), b, Val::Some(x), y) => self.eq(a, b, x, y, feq),
            (Ty::Struct(i), Ty::Struct(j), Val::Struct(x), Val::Struct(y)) => {
                let (from, to) = (&self.p.structs[*i].fields, &self.q.structs[*j].fields);
                self.structs[&(*i, *j)].iter().enumerate().all(|(n, m)| m.is_none_or(|m| self.eq(&from[m].1, &to[n].1, &x[m], &y[n], feq)))
            }
            (Ty::Enum(i), Ty::Enum(j), Val::Enum(s, x), Val::Enum(t, y)) => {
                let Some((m, link)) = &self.enums[&(*i, *j)][*t as usize] else { return false };
                let (from, to) = (&self.p.enums[*i].variants[*m].1, &self.q.enums[*j].variants[*t as usize].1);
                let one = |(n, k): (usize, &Option<usize>)| k.is_none_or(|k| self.eq(&from[k], &to[n], &x.as_ref().unwrap()[k], &y.as_ref().unwrap()[n], feq));
                m == &(*s as usize) && link.iter().enumerate().all(one)
            }
            _ => false,
        }
    }

    /// The first new part that differs between the value before a call and after it. In a list or a
    /// map only elements count that are the same for the old version, because they may have moved.
    fn touched(&self, a: &Ty, b: &Ty, x: &Val, y: &Val) -> Option<Part> {
        if self.plain(a, b) {
            return None;
        }
        let kept = |a: &Ty, b: &Ty, x: &Val, y: &Val| self.split(a, b, x).0.same(&self.split(a, b, y).0);
        match (a, b, x, y) {
            (Ty::Arr(a), Ty::Arr(b), Val::Arr(x), Val::Arr(y)) if x.len() == y.len() => {
                x.iter().zip(y.iter()).filter(|(x, y)| kept(a, b, x, y)).find_map(|(x, y)| self.touched(a, b, x, y))
            }
            (Ty::Map(_, a), Ty::Map(_, b), Val::Map(x), Val::Map(y)) => {
                x.iter().filter_map(|(k, x)| Some((x, y.get(k)?))).filter(|(x, y)| kept(a, b, x, y)).find_map(|(x, y)| self.touched(a, b, x, y))
            }
            (Ty::Opt(a), Ty::Opt(b), Val::Some(x), Val::Some(y)) => self.touched(a, b, x, y),
            (a, Ty::Opt(b), Val::Some(x), Val::Some(y)) => self.touched(a, b, x, y),
            (Ty::Opt(a), b, x, y) => self.touched(a, b, x, y),
            (Ty::Struct(i), Ty::Struct(j), Val::Struct(x), Val::Struct(y)) => {
                let (from, to) = (&self.p.structs[*i].fields, &self.q.structs[*j].fields);
                self.structs[&(*i, *j)].iter().enumerate().find_map(|(n, m)| match *m {
                    Some(m) => self.touched(&from[m].1, &to[n].1, &x[n], &y[n]),
                    None => (!x[n].same(&y[n])).then_some(Part::Field(*j, n)),
                })
            }
            _ => None,
        }
    }

    /// Arguments for the old version and for the new one, from any arguments of the new one.
    pub fn args(&self, new: &[Val]) -> (Vec<Val>, Vec<Val>) {
        let (x, y) = (&self.p.fns[self.f].params, &self.q.fns[self.g].params);
        let mut old: Vec<Option<Val>> = vec![None; x.len()];
        let mut out = vec![];
        for (j, v) in new.iter().enumerate() {
            out.push(match self.params[j] {
                Some(i) => {
                    let (o, n) = self.split(&x[i].ty, &y[j].ty, v);
                    old[i] = Some(o);
                    n
                }
                None => self.part(Part::Param(j), v),
            });
        }
        (old.into_iter().map(Option::unwrap_or_default).collect(), out)
    }

    /// Arguments that an example gives the old version, for the new one.
    pub fn carry(&self, old: &[Val]) -> Vec<Val> {
        let (x, y) = (&self.p.fns[self.f].params, &self.q.fns[self.g].params);
        let one = |(j, i): (usize, &Option<usize>)| match *i {
            Some(i) => self.lift(&x[i].ty, &y[j].ty, &old[i]),
            None => self.fixed.get(&Part::Param(j)).cloned().unwrap_or_else(|| neutral(self.q, &y[j].ty, 0)),
        };
        self.params.iter().enumerate().map(one).collect()
    }

    /// Compares what both versions know. `args`: those of the new version.
    pub fn agree(&self, a: &Out, b: &Out, args: &[Val], mode: Mode, feq: &dyn Fn(f64, f64) -> bool) -> Fit {
        let (x, y) = match (&a.end, &b.end) {
            (End::Limit | End::Hole | End::Gone, _) => return Fit::Same,
            (End::Fail(_), End::Trap(_)) => return Fit::Differs,
            (End::Trap(_) | End::Fail(_), _) if mode == Mode::Extend => return Fit::Same,
            (End::Trap(_), End::Trap(_)) => return Fit::Same,
            (End::Fail(x), End::Fail(y)) => return if x == y && same_log(&a.log, &b.log) { Fit::Same } else { Fit::Differs },
            (End::Done(x), End::Done(y)) => (x, y),
            _ => return Fit::Differs,
        };
        let (f, g) = (&self.p.fns[self.f], &self.q.fns[self.g]);
        if !same_log(&a.log, &b.log) || self.ret && !self.eq(&f.ret, &g.ret, x, y, feq) {
            return Fit::Differs;
        }
        // The final values of `mut` parameters come in the order of the parameters.
        let place = |ps: &[HParam], i: usize| ps[..i].iter().filter(|q| q.mutable).count();
        let mut touches = Fit::Same;
        for (j, i) in self.params.iter().enumerate().filter(|(j, _)| g.params[*j].mutable) {
            let after = &b.muts[place(&g.params, j)];
            let Some(i) = *i else { continue };
            let (s, t) = (&f.params[i].ty, &g.params[j].ty);
            let before;
            // What the old version could not change should be as it was.
            let old = if f.params[i].mutable {
                &a.muts[place(&f.params, i)]
            } else {
                before = self.split(s, t, &args[j]).0;
                &before
            };
            if !self.eq(s, t, old, after, feq) {
                return Fit::Differs;
            }
            if let (Fit::Same, Some(k)) = (&touches, self.touched(s, t, &args[j], after)) {
                touches = Fit::Touches(k);
            }
        }
        touches
    }

    /// Would the old version know all of these arguments, with the new parts as they were set?
    pub fn keeps(&self, new: &[Val]) -> bool {
        self.args(new).1.iter().zip(new).all(|(x, y)| x.same(y))
    }

    pub fn name(&self, k: Part) -> &str {
        self.added.iter().find(|a| a.0 == k).map_or("?", |a| &a.1)
    }

    /// Values to try for each new part: constants that the new program gives it, what it has in
    /// `calls`, which are those when the program runs, what functions without parameters return
    /// (`made`), and the plainest value. The most frequent come first.
    pub fn choices(&self, calls: &[Vec<Val>], made: &dyn Fn(&Ty) -> Vec<Val>) -> Vec<(Part, Vec<Val>)> {
        type Seen = HashMap<Part, Vec<(Val, usize)>>;
        fn count(all: &mut Seen, k: Part, v: Val) {
            let list = all.entry(k).or_default();
            match list.iter().position(|x| x.0.same(&v)) {
                Some(i) => list[i].1 += 1,
                None if list.len() < 50 => list.push((v, 1)),
                None => {}
            }
        }
        let mut seen = Seen::new();
        let mut note = |k: Part, e: &HExpr| {
            if let Some(v) = constant(e) {
                count(&mut seen, k, v);
            }
        };
        for h in &self.q.fns {
            visit(&h.body, &mut |v| {
                let V::Expr(e) = v else { return };
                match &e.k {
                    HK::Struct(s, xs) => xs.iter().enumerate().for_each(|(n, x)| note(Part::Field(*s, n), x)),
                    HK::Variant(s, t, xs) => xs.iter().enumerate().for_each(|(n, x)| note(Part::Payload(*s, *t, n), x)),
                    HK::Call(c, xs) if *c == self.g => {
                        for (n, x) in xs.iter().enumerate() {
                            if let HArg::Val(x) = x {
                                note(Part::Param(n), x);
                            }
                        }
                    }
                    _ => {}
                }
            });
        }
        let mut met = Seen::new();
        for args in calls {
            for (n, (x, q)) in args.iter().zip(&self.q.fns[self.g].params).enumerate() {
                let mut new = |k: Part, v: &Val| {
                    if self.added.iter().any(|a| a.0 == k) {
                        count(&mut met, k, v.clone());
                    }
                };
                new(Part::Param(n), x);
                self.parts(&q.ty, x, &mut new);
            }
        }
        let pick = |(k, _, t): &(Part, String, Ty)| {
            let most = |of: &mut Seen, n: usize| {
                let mut v = of.remove(k).unwrap_or_default();
                v.sort_by_key(|x| std::cmp::Reverse(x.1));
                v.into_iter().take(n).map(|x| x.0).collect::<Vec<_>>()
            };
            let mut all = most(&mut seen, 4);
            all.extend(most(&mut met, 3));
            all.extend(made(t));
            all.push(neutral(self.q, t, 0));
            if *t == Ty::Bool {
                all.push(Val::Bool(true));
            }
            let mut out: Vec<Val> = vec![];
            for v in all {
                if !out.iter().any(|w| w.same(&v)) {
                    out.push(v);
                }
            }
            (*k, out)
        };
        self.added.iter().map(pick).collect()
    }

    /// Every value in the fields and variants of a new value.
    fn parts(&self, t: &Ty, v: &Val, f: &mut dyn FnMut(Part, &Val)) {
        match (t, v) {
            (Ty::Arr(t), Val::Arr(xs)) => xs.iter().for_each(|x| self.parts(t, x, f)),
            (Ty::Map(_, t), Val::Map(m)) => m.iter().for_each(|(_, x)| self.parts(t, x, f)),
            (Ty::Opt(t), Val::Some(x)) => self.parts(t, x, f),
            (Ty::Struct(s), Val::Struct(xs)) => {
                for (n, (x, (_, t))) in xs.iter().zip(&self.q.structs[*s].fields).enumerate() {
                    f(Part::Field(*s, n), x);
                    self.parts(t, x, f);
                }
            }
            (Ty::Enum(e), Val::Enum(i, Some(xs))) => {
                for (n, (x, t)) in xs.iter().zip(&self.q.enums[*e].variants[*i as usize].1).enumerate() {
                    f(Part::Payload(*e, *i as usize, n), x);
                    self.parts(t, x, f);
                }
            }
            _ => {}
        }
    }

    /// The new parts and what they are set to, as the verdict shows it.
    pub fn with(&self) -> Vec<(String, String)> {
        let short = |s: String| if s.chars().count() > 120 { s.chars().take(110).collect::<String>() + " ..." } else { s };
        self.added.iter().filter_map(|(k, n, t)| Some((n.clone(), short(lit(self.q, t, self.fixed.get(k)?))))).collect()
    }
}
