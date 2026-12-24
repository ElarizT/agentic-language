//! Finds loops whose iterations may run on several threads and still give exactly
//! the result, failure or trap of running them in order. The C backend decides at run
//! time whether that pays. Values are never aliased, so what a loop body can touch is
//! what it names: a loop qualifies when it has no effects and everything it changes
//! outside itself is a total that can be built in pieces, or the element with its own
//! index. Adding floats is left alone, because the order changes the last digits.
use crate::ast::BinOp;
use crate::check::{visit, V};
use crate::hir::*;
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Acc {
    /// `push(mut x, v)` and `x += [v]`.
    Push,
    /// `s += text`.
    Text,
    /// `n += v` and `n -= v` on ints.
    Sum,
    Min,
    Max,
    /// `seen = true`: every assignment stores the same value.
    Flag(bool),
    /// `xs[i] = v`, where `i` is the loop's own index.
    Slots,
}

pub struct Plan {
    pub accs: Vec<(usize, Acc)>,
    /// Other outside variables the body reads.
    pub reads: Vec<usize>,
    /// Fewer iterations than this can't be worth it.
    pub min: u64,
    /// Whether running a piece again gives the same result.
    pub redo: bool,
}

#[derive(Clone, Copy, PartialEq)]
enum Ev {
    Acc(Acc),
    /// Assignment to `xs[i]` or part of it: path length, and whether the old value is unused.
    Write(usize, bool),
    ReadAt,
    Len,
    /// Any other use as a value.
    Whole,
    /// Any other change.
    Change,
    /// Put back when an `attempt` fails.
    Saved,
}

struct Walk<'a> {
    p: &'a Prog,
    index: Option<usize>,
    bound: HashSet<usize>,
    ev: BTreeMap<usize, Vec<Ev>>,
    ok: bool,
    breaks: bool,
    depth: usize,
    work: u64,
    heavy: bool,
}

/// Plans for the loops of a function, keyed by the address of the statement.
pub fn plans(p: &Prog, f: &HFn) -> HashMap<usize, Plan> {
    let mut out = HashMap::new();
    find(p, &f.body, &mut out);
    out
}

fn find(p: &Prog, b: &[HStmt], out: &mut HashMap<usize, Plan>) {
    for s in b {
        let (vars, index, body) = match &s.k {
            HS::ForRange(i, _, _, b, _) => (vec![*i], Some(*i), b),
            HS::ForArr(x, _, b, _) => (vec![*x], None, b),
            HS::ForMap(k, v, _, b, _) => (vec![*k, *v], None, b),
            HS::While(_, b, _) => {
                find(p, b, out);
                continue;
            }
            HS::If(_, a, b, _) => {
                find(p, a, out);
                find(p, b, out);
                continue;
            }
            HS::Match(_, a, _) => {
                a.iter().for_each(|a| find(p, &a.1, out));
                continue;
            }
            HS::Attempt { body, els, .. } => {
                find(p, body, out);
                find(p, els, out);
                continue;
            }
            _ => continue,
        };
        if let Some(x) = plan(p, &vars, index, body) {
            out.insert(s as *const HStmt as usize, x);
        }
        find(p, body, out);
    }
}

fn plan(p: &Prog, vars: &[usize], index: Option<usize>, b: &[HStmt]) -> Option<Plan> {
    // The cheap test first: most loops that don't qualify have an effect.
    let mut pure = true;
    visit(b, &mut |v| match v {
        V::Call(f) => pure &= p.fns[f].eff == 0,
        V::Builtin(b) => pure &= BUILTINS.iter().all(|x| x.b != b || x.eff == 0),
        _ => {}
    });
    if !pure {
        return None;
    }
    let mut w = Walk { p, index, bound: vars.iter().copied().collect(), ev: BTreeMap::new(), ok: true, breaks: false, depth: 0, work: 0, heavy: false };
    w.block(b);
    if !w.ok {
        return None;
    }
    let (mut accs, mut reads, mut redo) = (vec![], vec![], true);
    for (s, ev) in &w.ev {
        if w.bound.contains(s) || ev.iter().all(|e| *e == Ev::Saved) {
            continue;
        }
        let kinds: Vec<Ev> = ev.iter().copied().filter(|e| *e != Ev::Saved).collect();
        if kinds.iter().all(|e| matches!(e, Ev::ReadAt | Ev::Len | Ev::Whole)) {
            reads.push(*s);
            continue;
        }
        if let Ev::Acc(a) = kinds[0] {
            if kinds.iter().any(|k| *k != kinds[0]) {
                return None;
            }
            accs.push((*s, a));
            continue;
        }
        // Undoing one iteration, or stopping early, must not touch another one's element.
        if kinds.iter().any(|e| !matches!(e, Ev::Write(..) | Ev::ReadAt | Ev::Len)) || ev.contains(&Ev::Saved) || w.breaks {
            return None;
        }
        let first = kinds.iter().find(|e| matches!(e, Ev::Write(..)));
        redo &= kinds.iter().all(|e| *e == Ev::Len || matches!(e, Ev::Write(_, true)) && Some(e) == first);
        accs.push((*s, Acc::Slots));
    }
    // An overflowing sum is traced by running its piece again.
    if accs.is_empty() || !redo && accs.iter().any(|a| a.1 == Acc::Sum) {
        return None;
    }
    let min = if w.heavy { 2 } else { (200_000 / w.work.max(1)).max(2) };
    Some(Plan { accs, reads, min, redo })
}

impl Walk<'_> {
    fn on(&mut self, s: usize, e: Ev) {
        self.ev.entry(s).or_default().push(e);
    }

    fn block(&mut self, b: &[HStmt]) {
        b.iter().for_each(|s| self.stmt(s));
    }

    fn inner(&mut self, b: &[HStmt]) {
        self.heavy = true;
        self.depth += 1;
        self.block(b);
        self.depth -= 1;
    }

    fn stmt(&mut self, s: &HStmt) {
        self.work += 1;
        match &s.k {
            HS::Let(x, e) => {
                self.bound.insert(*x);
                self.expr(e);
            }
            HS::Fail(e) | HS::Assert(e, _) => self.expr(e),
            HS::Expr(e) => match &e.k {
                HK::Builtin(B::Push, a) => match &a[..] {
                    [HArg::Mut(p), HArg::Val(v)] if p.path.is_empty() => {
                        self.on(p.root, Ev::Acc(Acc::Push));
                        self.expr(v);
                    }
                    _ => self.expr(e),
                },
                _ => self.expr(e),
            },
            HS::Append(p, e) if p.path.is_empty() => {
                self.on(p.root, Ev::Acc(if p.root_ty == Ty::Str { Acc::Text } else { Acc::Push }));
                self.expr(e);
            }
            HS::OpAssign(p, BinOp::Add | BinOp::Sub, e) if p.path.is_empty() && p.root_ty == Ty::Int => {
                self.on(p.root, Ev::Acc(Acc::Sum));
                self.expr(e);
            }
            HS::Assign(p, e) if p.path.is_empty() => {
                if let Some((a, v)) = total(p, e) {
                    self.on(p.root, Ev::Acc(a));
                    if let Some(v) = v {
                        self.expr(v);
                    }
                } else {
                    self.on(p.root, Ev::Change);
                    self.expr(e);
                }
            }
            HS::Assign(p, e) => {
                self.place(p, true);
                self.expr(e);
            }
            HS::Append(p, e) | HS::OpAssign(p, _, e) => {
                self.place(p, false);
                self.expr(e);
            }
            HS::If(c, a, b, _) => {
                self.expr(c);
                self.block(a);
                self.block(b);
            }
            HS::While(c, b, _) => {
                self.expr(c);
                self.inner(b);
            }
            HS::ForRange(i, l, h, b, _) => {
                self.bound.insert(*i);
                self.expr(l);
                self.expr(h);
                self.inner(b);
            }
            HS::ForArr(x, e, b, _) => {
                self.bound.insert(*x);
                self.expr(e);
                self.inner(b);
            }
            HS::ForMap(k, v, e, b, _) => {
                self.bound.extend([*k, *v]);
                self.expr(e);
                self.inner(b);
            }
            HS::Match(e, arms, _) => {
                self.expr(e);
                for (p, b) in arms {
                    self.pats(p);
                    self.block(b);
                }
            }
            HS::Attempt { body, err, els, saved, .. } => {
                self.bound.extend(err);
                saved.iter().for_each(|s| self.on(*s, Ev::Saved));
                self.block(body);
                self.block(els);
            }
            HS::Return(_) => self.ok = false,
            HS::Break => self.breaks |= self.depth == 0,
            HS::Continue => {}
        }
    }

    fn pats(&mut self, p: &[HPat]) {
        for p in p {
            match p {
                HPat::Variant(_, s) => self.bound.extend(s.iter().flatten()),
                HPat::Some(s) => self.bound.extend(s),
                _ => {}
            }
        }
    }

    /// A change to a place other than a plain variable's own total.
    fn place(&mut self, p: &HPlace, plain: bool) {
        let own = matches!(p.path.first(), Some((HProj::Index(HExpr { k: HK::Local(i), .. }), _)) if Some(*i) == self.index);
        self.on(p.root, if own { Ev::Write(p.path.len(), plain) } else { Ev::Change });
        for (x, _) in &p.path {
            if let HProj::Index(e) | HProj::Key(e) = x {
                self.expr(e);
            }
        }
    }

    fn args(&mut self, a: &[HArg]) {
        for a in a {
            match a {
                HArg::Val(e) => self.expr(e),
                HArg::Mut(p) => self.place(p, false),
                HArg::Fun(_) => self.heavy = true,
            }
        }
    }

    fn expr(&mut self, e: &HExpr) {
        self.work += 1;
        match &e.k {
            HK::Local(s) => self.on(*s, Ev::Whole),
            HK::Index(a, i) => match (&a.k, &i.k) {
                (HK::Local(s), HK::Local(x)) if Some(*x) == self.index => self.on(*s, Ev::ReadAt),
                _ => {
                    self.expr(a);
                    self.expr(i);
                }
            },
            HK::Builtin(B::Len, a) if matches!(&a[0], HArg::Val(HExpr { k: HK::Local(_), .. })) => {
                if let HArg::Val(HExpr { k: HK::Local(s), .. }) = a[0] {
                    self.on(s, Ev::Len);
                }
            }
            HK::Call(f, a) => {
                self.heavy |= !self.p.fns[*f].calls.is_empty() || !self.p.fns[*f].body.iter().all(|s| matches!(s.k, HS::Let(..) | HS::Return(_)));
                self.work += 10;
                self.args(a);
            }
            HK::Builtin(b, a) => {
                use B::*;
                self.heavy |= matches!(b, Contains | IndexOf | Slice | Sort | SortBy | Reverse | Fill | Keys | Values | Split | Join | Replace | Upper | Lower);
                self.work += 5;
                self.args(a);
            }
            HK::Some(a) | HK::Not(a) | HK::Neg(a) | HK::BitNot(a) | HK::Field(a, _) => self.expr(a),
            HK::Bin(_, a, b) | HK::And(a, b, _) | HK::Or(a, b, _) | HK::Coalesce(a, b, _) | HK::Key(a, b) => {
                self.expr(a);
                self.expr(b);
            }
            HK::Arr(a) | HK::Struct(_, a) | HK::Variant(_, _, a) | HK::Concat(a) => {
                self.work += 10;
                a.iter().for_each(|a| self.expr(a));
            }
            HK::Map(a) => {
                self.work += 50;
                a.iter().for_each(|(k, v)| {
                    self.expr(k);
                    self.expr(v);
                });
            }
            HK::If(a, b, c, _) => [a, b, c].iter().for_each(|a| self.expr(a)),
            HK::Match(a, arms, _) => {
                self.expr(a);
                for (p, e) in arms {
                    self.pats(p);
                    self.expr(e);
                }
            }
            HK::Int(_) | HK::Float(_) | HK::Bool(_) | HK::Str(_) | HK::NoneV | HK::Hole(_) => {}
        }
    }
}

/// `x = max(x, v)`, `x = x + v`, `x = true`: the kind of total, and `v`.
pub fn total<'a>(p: &HPlace, e: &'a HExpr) -> Option<(Acc, Option<&'a HExpr>)> {
    let me = |e: &HExpr| matches!(e.k, HK::Local(s) if s == p.root);
    match &e.k {
        HK::Bool(b) => Some((Acc::Flag(*b), None)),
        HK::Bin(BinOp::Add | BinOp::Sub, a, b) if e.ty == Ty::Int && me(a) => Some((Acc::Sum, Some(b))),
        HK::Bin(BinOp::Add, a, b) if e.ty == Ty::Int && me(b) => Some((Acc::Sum, Some(a))),
        HK::Builtin(b @ (B::Min | B::Max), a) => {
            let k = if *b == B::Min { Acc::Min } else { Acc::Max };
            match &a[..] {
                [HArg::Val(x), HArg::Val(v)] if me(x) => Some((k, Some(v))),
                // With floats the order matters when one of them is nan.
                [HArg::Val(v), HArg::Val(x)] if me(x) && e.ty == Ty::Int => Some((k, Some(v))),
                _ => None,
            }
        }
        _ => None,
    }
}

/// Lines of the loops that `main`'s native code can split.
pub fn splits(p: &Prog, main: usize) -> Vec<u32> {
    let mut out = vec![];
    for f in p.reach(main) {
        let plans = plans(p, &p.fns[f]);
        each_loop(&p.fns[f].body, &mut |s, _| {
            if plans.contains_key(&(s as *const HStmt as usize)) {
                out.push(s.line);
            }
        });
    }
    out.sort();
    out
}

/// Functions that loop bodies in `plans` can reach.
pub fn reached<'a>(p: &Prog, fns: impl Iterator<Item = (&'a HFn, &'a HashMap<usize, Plan>)>) -> BTreeSet<usize> {
    let mut out = BTreeSet::new();
    for (f, plans) in fns {
        each_loop(&f.body, &mut |s, b| {
            if plans.contains_key(&(s as *const HStmt as usize)) {
                visit(b, &mut |v| {
                    if let V::Call(c) = v {
                        if out.insert(c) {
                            out.extend(p.reach(c));
                        }
                    }
                });
            }
        });
    }
    out
}

/// A short body without loops or calls of its own.
pub fn light(b: &[HStmt]) -> bool {
    let (mut lines, mut yes) = (0, true);
    visit(b, &mut |v| match v {
        V::Line(_) => lines += 1,
        V::Call(_) => yes = false,
        _ => {}
    });
    each_loop(b, &mut |_, _| yes = false);
    yes && lines <= 8
}

fn each_loop(b: &[HStmt], f: &mut dyn FnMut(&HStmt, &[HStmt])) {
    for s in b {
        match &s.k {
            HS::ForRange(_, _, _, b, _) | HS::ForArr(_, _, b, _) | HS::ForMap(_, _, _, b, _) | HS::While(_, b, _) => {
                f(s, b);
                each_loop(b, f);
            }
            HS::If(_, a, b, _) => {
                each_loop(a, f);
                each_loop(b, f);
            }
            HS::Match(_, a, _) => a.iter().for_each(|a| each_loop(&a.1, f)),
            HS::Attempt { body, els, .. } => {
                each_loop(body, f);
                each_loop(els, f);
            }
            _ => {}
        }
    }
}
