//! What an `attempt` keeps, to put variables back when its body fails. A copy of each would be
//! right, but then a list or a map that a loop of attempts adds to is copied every time.
use crate::check::{visit, V};
use crate::hir::*;

/// A variable that a failure can find changed.
#[derive(Clone, Debug, PartialEq)]
pub struct Keep {
    pub slot: usize,
    /// Parts of it, by the path of fields, that need no copy. The body only appends to these lists
    /// and texts: then the length is enough to go back. Or it only changes entries of these maps:
    /// they write down what was there before. The empty path is the variable itself.
    pub parts: Vec<Vec<usize>>,
}

#[derive(Clone, Copy, PartialEq)]
enum How {
    /// Something is added at the end of a list or a text.
    Appends,
    /// Entries of a map are added, changed or removed, or another map takes its place.
    Entries,
    Else,
}

/// How code changes a variable, and where: a path of fields.
type Change = (Vec<usize>, How);
/// For each function, what it does to each parameter.
type Sums = Vec<Vec<Vec<Change>>>;

/// Decides for every `attempt` what it has to keep.
pub fn plan(p: &mut Prog) {
    let mut sums: Sums = p.fns.iter().map(|f| vec![vec![]; f.params.len()]).collect();
    loop {
        let mut more = false;
        for (i, f) in p.fns.iter().enumerate() {
            let mut new = vec![];
            changes(&f.body, &sums, &mut |s, c| new.push((s, c)));
            for (s, c) in new {
                if s < f.params.len() && !sums[i][s].contains(&c) {
                    sums[i][s].push(c);
                    more = true;
                }
            }
        }
        if !more {
            break;
        }
    }
    for i in 0..p.fns.len() {
        let mut body = std::mem::take(&mut p.fns[i].body);
        let mut ex = std::mem::take(&mut p.fns[i].ex);
        fill(&mut body, p, &sums);
        ex.iter_mut().for_each(|x| fill(&mut x.setup, p, &sums));
        (p.fns[i].body, p.fns[i].ex) = (body, ex);
    }
}

fn fill(b: &mut [HStmt], p: &Prog, sums: &Sums) {
    for s in b {
        match &mut s.k {
            HS::If(_, a, b) => {
                fill(a, p, sums);
                fill(b, p, sums);
            }
            HS::While(_, b) | HS::ForRange(_, _, _, b, _) | HS::ForArr(_, _, b, _) | HS::ForMap(_, _, _, b, _) => fill(b, p, sums),
            HS::Match(_, arms, _) => arms.iter_mut().for_each(|a| fill(&mut a.1, p, sums)),
            HS::Attempt { body, els, saved, eff, keep, .. } => {
                fill(body, p, sums);
                fill(els, p, sums);
                let mut o = Order { p, sums, dirty: vec![], found: vec![] };
                o.block(body);
                // Files are written at the end, and that can fail too.
                let late = *eff & FS != 0;
                let mut all = vec![];
                changes(body, sums, &mut |s, c| all.push((s, c)));
                *keep = saved
                    .iter()
                    .filter(|s| late || o.found.contains(s))
                    .map(|&slot| Keep { slot, parts: parts(all.iter().filter(|c| c.0 == slot).map(|c| &c.1)) })
                    .collect();
            }
            _ => {}
        }
    }
}

/// The places that these changes only append to, or where they only change entries of a map.
fn parts<'a>(all: impl Iterator<Item = &'a Change> + Clone) -> Vec<Vec<usize>> {
    let apart = |a: &[usize], b: &[usize]| a.iter().zip(b).any(|(x, y)| x != y);
    let mut out: Vec<Vec<usize>> = vec![];
    for (at, how) in all.clone() {
        if *how != How::Else && !out.contains(at) && all.clone().all(|(b, h)| b == at && h == how || apart(at, b)) {
            out.push(at.clone());
        }
    }
    out
}

/// A change to a place: `whole` is how, if fields lead all the way to it.
fn change(p: &HPlace, whole: How) -> Change {
    let at: Vec<usize> = p.path.iter().map_while(|x| if let HProj::Field(i) = x.0 { Some(i) } else { None }).collect();
    let how = match p.path.get(at.len()) {
        // The old map is set aside as it is, and comes back if need be.
        None if whole == How::Else && matches!(p.ty(), Ty::Map(..)) => How::Entries,
        None => whole,
        Some((HProj::Key(_), _)) => How::Entries,
        _ => How::Else,
    };
    (at, how)
}

/// Reports every change that this code makes to a variable, also through functions that it calls.
fn changes(b: &[HStmt], sums: &Sums, f: &mut dyn FnMut(usize, Change)) {
    visit(b, &mut |v| match v {
        V::Stmt(HStmt { k: HS::Assign(p, _) | HS::OpAssign(p, _, _), .. }) => f(p.root, change(p, How::Else)),
        V::Stmt(HStmt { k: HS::Append(p, _), .. }) => f(p.root, change(p, How::Appends)),
        V::Expr(HExpr { k: HK::Builtin(b, a), .. }) => {
            let how = match b {
                B::Push => How::Appends,
                B::Remove => How::Entries,
                _ => How::Else,
            };
            a.iter().filter_map(|a| if let HArg::Mut(p) = a { Some(p) } else { None }).for_each(|p| f(p.root, change(p, how)));
        }
        V::Expr(HExpr { k: HK::Call(g, a), .. }) => {
            for (k, a) in a.iter().enumerate() {
                let HArg::Mut(p) = a else { continue };
                for (more, how) in &sums[*g][k] {
                    let (mut at, how) = change(p, *how);
                    if at.len() == p.path.len() {
                        at.extend(more);
                    }
                    f(p.root, (at, how));
                }
            }
        }
        _ => {}
    });
}

/// Goes through a body in the order in which it runs.
struct Order<'a> {
    p: &'a Prog,
    sums: &'a Sums,
    /// Variables that may have changed by now, and those that a failure can find changed.
    dirty: Vec<usize>,
    found: Vec<usize>,
}

impl Order<'_> {
    fn fails(&mut self) {
        self.found.extend(&self.dirty);
    }

    fn soil(&mut self, s: usize) {
        if !self.dirty.contains(&s) {
            self.dirty.push(s);
        }
    }

    /// One of these runs, or none.
    fn either<T>(&mut self, ways: &[T], go: &mut dyn FnMut(&mut Self, &T)) {
        let start = self.dirty.clone();
        for w in ways {
            let so_far = std::mem::replace(&mut self.dirty, start.clone());
            go(self, w);
            so_far.into_iter().for_each(|s| self.soil(s));
        }
    }

    fn block(&mut self, b: &[HStmt]) {
        b.iter().for_each(|s| self.stmt(s));
    }

    fn stmt(&mut self, s: &HStmt) {
        match &s.k {
            HS::Let(_, e) | HS::Expr(e) | HS::Assert(e, _) | HS::Return(Some(e)) => self.expr(e),
            HS::Assign(p, e) | HS::Append(p, e) | HS::OpAssign(p, _, e) => {
                self.expr(e);
                self.place(p);
                self.soil(p.root);
            }
            HS::Fail(e) => {
                self.expr(e);
                self.fails();
            }
            HS::If(c, a, b) => {
                self.expr(c);
                self.either(&[a, b], &mut |o, b| o.block(b));
            }
            HS::Match(e, arms, _) => {
                self.expr(e);
                self.either(arms, &mut |o, a| o.block(&a.1));
            }
            // What one round changes, the next one may find when it fails.
            HS::While(c, b) => {
                for _ in 0..2 {
                    self.expr(c);
                    self.block(b);
                }
            }
            HS::ForRange(_, l, h, b, _) => {
                self.expr(l);
                self.expr(h);
                self.block(b);
                self.block(b);
            }
            HS::ForArr(_, e, b, _) | HS::ForMap(_, _, e, b, _) => {
                self.expr(e);
                self.block(b);
                self.block(b);
            }
            HS::Attempt { body, els, .. } => {
                // A failure in the body goes no further, one in `els` does.
                let found = self.found.clone();
                self.block(body);
                self.found = found;
                self.block(els);
            }
            HS::Return(None) | HS::Break | HS::Continue => {}
        }
    }

    fn place(&mut self, p: &HPlace) {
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
                HArg::Mut(p) => self.place(p),
                HArg::Fun(_) => {}
            }
        }
    }

    fn expr(&mut self, e: &HExpr) {
        match &e.k {
            HK::Call(g, a) => {
                self.args(a);
                // It may change something first and fail then.
                for (k, a) in a.iter().enumerate() {
                    if let HArg::Mut(p) = a {
                        if !self.sums[*g][k].is_empty() {
                            self.soil(p.root);
                        }
                    }
                }
                if self.p.fns[*g].fails {
                    self.fails();
                }
            }
            HK::Builtin(b, a) => {
                self.args(a);
                if BUILTINS.iter().any(|x| x.b == *b && x.fails) {
                    self.fails();
                }
                for a in a {
                    if let HArg::Mut(p) = a {
                        self.soil(p.root);
                    }
                }
            }
            HK::If(c, a, b) => {
                self.expr(c);
                self.either(&[a, b], &mut |o, e| o.expr(e));
            }
            HK::Match(e, arms, _) => {
                self.expr(e);
                self.either(arms, &mut |o, a| o.expr(&a.1));
            }
            HK::Some(a) | HK::Not(a) | HK::Neg(a) | HK::BitNot(a) | HK::Field(a, _) => self.expr(a),
            HK::Bin(_, a, b) | HK::And(a, b) | HK::Or(a, b) | HK::Coalesce(a, b, _) | HK::Key(a, b) | HK::Index(a, b) => {
                self.expr(a);
                self.expr(b);
            }
            HK::Arr(v) | HK::Struct(_, v) | HK::Variant(_, _, v) | HK::Concat(v) => v.iter().for_each(|e| self.expr(e)),
            HK::Map(v) => v.iter().for_each(|(a, b)| {
                self.expr(a);
                self.expr(b);
            }),
            HK::Int(_) | HK::Float(_) | HK::Bool(_) | HK::Str(_) | HK::NoneV | HK::Local(_) | HK::Hole(_) => {}
        }
    }
}
