//! Which ways through a function can never be taken, whatever the input: a small sound
//! analysis of int variables, lengths and keys known to be in a map. It proves little, but
//! what it calls dead is dead. Everything else that tests never saw is only "not seen".
use crate::ast::BinOp;
use crate::check::{diverges, has_break, visit, visit_e, V};
use crate::hir::*;
use crate::value::Text;
use std::rc::Rc;

#[derive(Clone, Default)]
pub struct Dead {
    /// Branch ids.
    pub ways: Vec<u32>,
    /// Lines on which no statement can start.
    pub lines: Vec<u32>,
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum Atom {
    Zero,
    Var(usize),
    Len(usize),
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
}

fn linear(e: &HExpr) -> Option<(Atom, i128)> {
    match &e.k {
        HK::Int(i) => Some((Atom::Zero, *i as i128)),
        HK::Local(s) if e.ty == Ty::Int => Some((Atom::Var(*s), 0)),
        HK::Builtin(B::Len, a) => match &a[..] {
            [HArg::Val(HExpr { k: HK::Local(s), .. })] => Some((Atom::Len(*s), 0)),
            _ => None,
        },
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

/// Variables whose value or length may change here.
fn changed(go: impl FnOnce(&mut dyn FnMut(V))) -> Vec<usize> {
    let mut out = vec![];
    go(&mut |v| match v {
        V::Mut(s) => out.push(s),
        // Only an element: the length stays.
        V::Part => drop(out.pop()),
        _ => {}
    });
    out
}
fn in_expr(e: &HExpr) -> Vec<usize> {
    changed(|f| visit_e(e, f))
}
fn in_block(b: &[HStmt]) -> Vec<usize> {
    changed(|f| visit(b, f))
}

impl Env {
    /// `a - b <= c` follows.
    fn entails(&self, a: Atom, b: Atom, c: i128) -> bool {
        self.far(b).is_none_or(|d| d.iter().any(|x| x.0 == a && x.1 <= c))
    }
    /// The greatest that each atom can exceed `from` by. `None`: the facts contradict each other.
    fn far(&self, from: Atom) -> Option<Vec<(Atom, i128)>> {
        let mut le = self.le.clone();
        let lens: Vec<Atom> = le.iter().flat_map(|f| [f.0, f.1]).chain([from]).filter(|a| matches!(a, Atom::Len(_))).collect();
        le.extend(lens.into_iter().map(|l| (Atom::Zero, l, 0)));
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
    fn dead(&self) -> bool {
        self.far(Atom::Zero).is_none()
    }
    fn forget(&mut self, s: &[usize]) {
        let hit = |a: &Atom| matches!(a, Atom::Var(x) | Atom::Len(x) if s.contains(x));
        self.le.retain(|f| !hit(&f.0) && !hit(&f.1));
        self.has.retain(|h| !s.contains(&h.0) && !matches!(h.1, Key::Var(x) if s.contains(&x)));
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

    /// Does this condition always turn out the same here?
    fn decide(&self, e: &HExpr) -> Option<bool> {
        if !in_expr(e).is_empty() {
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
    fn learn(&mut self, e: &HExpr, truth: bool) {
        let mut new = Env::default();
        std::mem::swap(&mut new, self);
        new.learn_in(e, truth);
        // Something the condition itself changed may no longer be as it was when a clause looked.
        let gone = in_expr(e);
        if !gone.is_empty() {
            new.forget(&gone);
        }
        *self = new;
    }
    fn learn_in(&mut self, e: &HExpr, truth: bool) {
        match &e.k {
            HK::Not(x) => self.learn_in(x, !truth),
            HK::And(x, y) if truth => {
                self.learn_in(x, true);
                self.learn_in(y, true);
            }
            HK::Or(x, y) if !truth => {
                self.learn_in(x, false);
                self.learn_in(y, false);
            }
            HK::Bool(b) if *b != truth => self.le.push((Atom::Zero, Atom::Zero, -1)),
            HK::Builtin(B::Contains, a) if truth => self.has.extend(entry(a)),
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

    /// `slot` now holds the value of `e`, which was computed before the change.
    fn bind(&mut self, slot: usize, e: &HExpr) {
        self.forget(&[slot]);
        if let Some((a, c)) = linear(e).filter(|x| x.0 != Atom::Var(slot)) {
            self.equal(Atom::Var(slot), a, c);
        }
        match (&e.k, &e.ty) {
            (HK::Local(s), Ty::Arr(_) | Ty::Str) if *s != slot => self.equal(Atom::Len(slot), Atom::Len(*s), 0),
            (HK::Arr(v), _) => self.equal(Atom::Len(slot), Atom::Zero, v.len() as i128),
            _ => {}
        }
    }
}

struct Walk {
    dead: Dead,
    alive: Vec<u32>,
}

pub fn dead(p: &Prog, f: usize) -> Dead {
    let h = &p.fns[f];
    let mut env = Env::default();
    for (e, _) in &h.pre {
        env.learn(e, true);
    }
    let mut w = Walk { dead: Dead::default(), alive: vec![] };
    w.block(&h.body, &mut env);
    let Walk { mut dead, alive } = w;
    dead.lines.retain(|l| !alive.contains(l));
    dead
}

impl Walk {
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
                    ([], BinOp::Add | BinOp::Sub, Some((Atom::Zero, c))) => {
                        let (x, c) = (Atom::Var(p.root), if *op == BinOp::Add { c } else { -c });
                        for f in &mut env.le {
                            f.2 += c * ((f.0 == x) as i128 - (f.1 == x) as i128);
                        }
                        env.has.retain(|h| h.1 != Key::Var(p.root));
                    }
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
                x.learn(c, true);
                y.learn(c, false);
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
                self.expr(c, env);
                let mut x = env.clone();
                x.learn(c, true);
                self.block(b, &mut x);
                if !has_break(b) {
                    env.learn(c, false);
                }
            }
            HS::ForRange(v, l, h, b, br) => {
                self.expr(l, env);
                self.expr(h, env);
                let gone = in_block(b);
                env.forget(&gone);
                let mut x = env.clone();
                x.forget(&[*v]);
                let kept = |a: &Atom| !matches!(a, Atom::Var(s) | Atom::Len(s) if gone.contains(s));
                if let Some((a, c)) = linear(l).filter(|a| kept(&a.0)) {
                    x.add(a, Atom::Var(*v), -c);
                }
                if let Some((a, c)) = linear(h).filter(|a| kept(&a.0)) {
                    x.add(Atom::Var(*v), a, c - 1);
                }
                self.way(*br, &x);
                self.block(b, &mut x);
            }
            HS::ForArr(v, e, b, br) => {
                self.expr(e, env);
                let gone = in_block(b);
                env.forget(&gone);
                let mut x = env.clone();
                x.forget(&[*v]);
                match &e.k {
                    HK::Local(s) if !gone.contains(s) => x.add(Atom::Zero, Atom::Len(*s), -1),
                    HK::Builtin(B::Keys, a) => match &a[..] {
                        [HArg::Val(HExpr { k: HK::Local(m), .. })] if !gone.contains(m) => x.has.push((*m, Key::Var(*v))),
                        _ => {}
                    },
                    _ => {}
                }
                self.way(*br, &x);
                self.block(b, &mut x);
            }
            HS::ForMap(k, v, e, b, br) => {
                self.expr(e, env);
                let gone = in_block(b);
                env.forget(&gone);
                let mut x = env.clone();
                x.forget(&[*k, *v]);
                match &e.k {
                    HK::Local(m) if !gone.contains(m) => x.has.push((*m, Key::Var(*k))),
                    _ => {}
                }
                self.way(*br, &x);
                self.block(b, &mut x);
            }
            HS::Match(e, arms, br) => {
                self.expr(e, env);
                let start = env.clone();
                for (i, (_, b)) in arms.iter().enumerate() {
                    self.way(*br + i as u32, &start);
                    self.block(b, &mut start.clone());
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
                env.learn(e, true);
            }
            HS::Return(Some(e)) | HS::Fail(e) | HS::Expr(e) => self.expr(e, env),
            HS::Return(None) | HS::Break | HS::Continue => {}
        }
    }

    /// Walk a target's indices, then forget what assigning to it changes.
    fn place(&mut self, p: &HPlace, env: &mut Env) {
        for (x, _) in &p.path {
            if let HProj::Index(e) | HProj::Key(e) = x {
                self.expr(e, env);
            }
        }
        if p.path.is_empty() || !matches!(p.root_ty, Ty::Arr(_)) {
            env.forget(&[p.root]);
        }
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
                x.learn(a, matches!(e.k, HK::And(..)));
                self.expr(b, &mut x);
                env.forget(&in_expr(b));
            }
            HK::If(c, a, b) => {
                self.expr(c, env);
                for (arm, truth) in [(a, true), (b, false)] {
                    let mut x = env.clone();
                    x.learn(c, truth);
                    self.expr(arm, &mut x);
                }
                env.forget(&in_expr(a));
                env.forget(&in_expr(b));
            }
            HK::Coalesce(a, b, br) => {
                self.expr(a, env);
                let known = matches!(&a.k, HK::Builtin(B::Get, g) if entry(g).is_some_and(|x| env.has.contains(&x)));
                if known || env.dead() {
                    self.dead.ways.push(*br);
                }
                self.expr(b, &mut env.clone());
                env.forget(&in_expr(b));
            }
            HK::Match(a, arms, br) => {
                self.expr(a, env);
                let start = env.clone();
                for (i, (_, b)) in arms.iter().enumerate() {
                    self.way(*br + i as u32, &start);
                    self.expr(b, &mut start.clone());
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
    }
    impl Gen {
        fn pick<'a>(&mut self, xs: &[&'a str]) -> &'a str {
            xs[self.r.below(xs.len())]
        }
        fn name(&mut self) -> String {
            self.n += 1;
            format!("v{}", self.n)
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
            let scope = self.ints.len();
            for _ in 0..1 + self.r.below(4) {
                self.stmt(d, out);
            }
            self.ints.truncate(scope);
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

    /// Random functions full of guards: nothing that is proven dead may ever happen.
    #[test]
    fn what_is_proven_dead_never_runs() {
        let (mut ran, mut proven, mut lines) = (0, 0, 0);
        for seed in 0..1500 {
            let ints = vec![("i".to_string(), true), ("n".to_string(), false), ("k".to_string(), false)];
            let mut g = Gen { r: Rng::new(seed), n: 0, ints, loops: 0 };
            let mut body = String::new();
            g.block(3, &mut body);
            let pre = if seed % 3 == 0 { format!("  pre {}\n", ["n < len(as)", "n <= k && k < 5", "len(as) == len(bs)"][seed as usize / 3 % 3]) } else { String::new() };
            let text = format!("fn f(as: [int], bs: [int], q: {{int: int}}, n: int, k: int) -> int\n{}{{\nvar xs = as\nvar ys = bs\nvar m = q\nvar i = 0\n{}return 0\n}}\n", pre, body);
            let l = analyze(Sources { files: vec![SrcFile { path: "gen.rat".into(), text: text.clone() }] });
            // Some have statements after a `return`, or read a list they change; those don't compile.
            if !l.ok() {
                assert!(l.diags.iter().all(|d| matches!(d.code, "E108" | "E109")), "{}\n{}", l.diags[0].msg, text);
                continue;
            }
            ran += 1;
            let d = dead(&l.prog, 0);
            let mut pool = Pool::default();
            pool.mine(&l.prog, 0);
            let mut s = Search::new(&l.prog, 0, &pool, 150);
            let mut r = Runner::new(&l.prog, 0, &pool);
            let all: Vec<u32> = (0..text.lines().count() as u32 + 1).collect();
            r.follow(&all);
            for _ in 0..150 {
                let c = s.next();
                if r.admits(&c) {
                    r.run(&c, 3000);
                }
            }
            for &w in &d.ways {
                let w = &l.prog.branches[w as usize];
                assert!(!r.vm.cov[l.prog.branches.iter().position(|x| std::ptr::eq(x, w)).unwrap()], "seed {}: {:?} ran in\n{}", seed, w, text);
            }
            for &n in &d.lines {
                assert!(!r.vm.ran.1[n as usize], "seed {}: line {} ran in\n{}", seed, n, text);
            }
            proven += d.ways.len();
            lines += d.lines.len();
        }
        // Not an empty promise: there was much to prove.
        assert!(ran > 1000 && proven > 2000 && lines > 1000, "{} programs, {} outcomes, {} lines", ran, proven, lines);
    }
}
