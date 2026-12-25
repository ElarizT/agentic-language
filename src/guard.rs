//! The clauses of a function's conditions, as written: which ones an edit touches, what runs
//! only on one side of them, and which of them guard an operation that could trap.
use crate::ast::*;
use crate::diag::{Sources, Span};
use crate::project::Loaded;
use crate::prove::{dead, Dead};
use crate::interp::Rival;
use crate::value::Val;
use crate::verify::{Comparison, Edited};
use std::collections::HashMap;

/// An operation that can trap.
#[derive(Clone)]
pub struct Op {
    key: String,
    pub text: String,
    vars: Vec<String>,
}

/// Code that runs only when a clause turns out one way.
#[derive(Clone, Default)]
pub struct Run {
    pub at: Option<Span>,
    pub code: String,
    risky: Vec<Op>,
    /// It is nothing, or only leaves with a plain value.
    pub quiet: bool,
}

/// One operand of `&&`, `||` or `!`, a whole simple condition, a comparison, or a `??`.
#[derive(Clone)]
pub struct Clause {
    pub at: Span,
    pub text: String,
    /// The same for every way to write it: `a < b`, `b > a` and, with `flip`, `a >= b`.
    pub key: String,
    pub flip: bool,
    /// Variables it mentions, sorted.
    pub names: Vec<String>,
    /// What runs when it is false, and when it is true. For `??`, true: the default is used.
    pub runs: [Run; 2],
    pub fallback: bool,
    /// For a comparison: its operands as text, and their values where they are constants.
    sides: Option<(BinOp, [(String, Option<Val>); 2])>,
    /// Clauses of one condition share this, and `go` is the outcome after which the others decide.
    cond: usize,
    go: Option<bool>,
    /// Compares positions or sizes with each other, as guards do, and not with a limit like 29.
    bounds: bool,
}

impl Clause {
    /// The outcome of `key` that belongs to this outcome of the clause.
    pub fn norm(&self, outcome: bool) -> bool {
        outcome != self.flip
    }
    /// Operations that `outcome` keeps from running and that use the same variables.
    pub fn spares(&self, outcome: bool) -> Vec<&Op> {
        if !self.bounds {
            return vec![];
        }
        let ops = self.runs[!outcome as usize].risky.iter();
        ops.filter(|o| o.vars.iter().any(|n| self.names.contains(n))).collect()
    }
}

pub struct Shape {
    pub clauses: Vec<Clause>,
    risky: Vec<Op>,
    /// What each variable is set to: the tokens, sorted, without parentheses, and the variables in it.
    sets: HashMap<String, Vec<(String, Vec<String>)>>,
}

impl Shape {
    pub fn has(&self, op: &Op) -> bool {
        self.risky.iter().any(|o| o.key == op.key)
    }
    pub fn guards_of(&self, op: &Op) -> usize {
        self.clauses.iter().filter(|c| [false, true].iter().any(|&o| c.spares(o).iter().any(|x| x.key == op.key))).count()
    }
    /// Variables set in one place to something else than in `old`, directly or through another:
    /// limits and sizes, not positions that move as a loop runs.
    pub fn moved(&self, old: &Shape, consts: Vec<String>) -> Vec<String> {
        let once = |s: &Shape, n: &str| s.sets.get(n).filter(|v| v.len() == 1).map(|v| v[0].clone());
        let mut out = consts;
        out.extend(self.sets.keys().filter(|n| matches!((once(self, n), once(old, n)), (Some(a), Some(b)) if a.0 != b.0)).cloned());
        loop {
            let more: Vec<String> = self.sets.keys().filter(|n| !out.contains(n) && once(self, n).is_some_and(|v| v.1.iter().any(|x| out.contains(x)))).cloned().collect();
            if more.is_empty() {
                return out;
            }
            out.extend(more);
        }
    }
}

/// `consts`: the names of the program's constants, which are limits as literals are.
pub fn shape(src: &Sources, f: &FnDef, consts: &[&str]) -> Shape {
    let mut w = Walk { src, limits: consts.iter().map(|c| c.to_string()).collect(), conds: 0, out: Shape { clauses: vec![], risky: vec![], sets: HashMap::new() } };
    w.out.risky = w.risky(&f.body.iter().collect::<Vec<_>>(), &[]);
    w.block(&f.body);
    w.out
}

/// Every expression directly inside a statement, without the statements inside it.
fn exprs(s: &Stmt) -> Vec<&Expr> {
    match &s.k {
        StmtKind::Let(_, _, e, ..) | StmtKind::Return(Some(e)) | StmtKind::Fail(e) | StmtKind::Assert(e) | StmtKind::Expr(e) => vec![e],
        StmtKind::If(e, ..) | StmtKind::While(e, _) | StmtKind::Match(e, _) | StmtKind::For(_, _, ForIter::Each(e), _) => vec![e],
        StmtKind::Assign(a, _, b) | StmtKind::For(_, _, ForIter::Range(a, b), _) => vec![a, b],
        StmtKind::Attempt(..) | StmtKind::Return(None) | StmtKind::Break | StmtKind::Continue => vec![],
    }
}

fn blocks(s: &Stmt) -> Vec<&Block> {
    match &s.k {
        StmtKind::If(_, a, b) => std::iter::once(a).chain(b).collect(),
        StmtKind::While(_, b) | StmtKind::For(_, _, _, b) => vec![b],
        StmtKind::Match(_, a) => a.iter().map(|a| &a.1).collect(),
        StmtKind::Attempt(a, _, b) => vec![a, b],
        _ => vec![],
    }
}

fn parts(e: &Expr) -> Vec<&Expr> {
    match &e.k {
        ExprKind::FStr(p) => p.iter().filter_map(|p| if let FPart::Expr(e) = p { Some(e) } else { None }).collect(),
        ExprKind::Bin(_, a, b) | ExprKind::Index(a, b) => vec![a, b],
        ExprKind::Un(_, a) | ExprKind::Try(a) | ExprKind::Field(a, ..) => vec![a],
        ExprKind::Call(_, _, a) => a.iter().map(|a| &a.e).collect(),
        ExprKind::Arr(a) => a.iter().collect(),
        ExprKind::Map(a) => a.iter().flat_map(|a| [&a.0, &a.1]).collect(),
        ExprKind::Struct(_, _, a) => a.iter().map(|a| &a.2).collect(),
        ExprKind::If(a, b, c) => vec![a, b, c],
        ExprKind::Match(a, b) => std::iter::once(&**a).chain(b.iter().map(|b| &b.1)).collect(),
        _ => vec![],
    }
}

fn every<'a>(e: &'a Expr, f: &mut dyn FnMut(&'a Expr)) {
    f(e);
    parts(e).into_iter().for_each(|x| every(x, f));
}

fn names(e: &Expr) -> Vec<String> {
    let mut out = vec![];
    every(e, &mut |x| {
        if let ExprKind::Var(n) = &x.k {
            out.push(n.clone());
        }
    });
    out.sort();
    out.dedup();
    out
}

/// A value that needs no work, so a default or an early exit with it hides nothing.
fn plain(e: &Expr) -> bool {
    match &e.k {
        ExprKind::Int(_) | ExprKind::Float(_) | ExprKind::Bool(_) | ExprKind::Str(_) | ExprKind::NoneLit | ExprKind::Var(_) => true,
        ExprKind::Un(_, a) => plain(a),
        ExprKind::Arr(_) | ExprKind::Struct(..) | ExprKind::Map(_) => parts(e).into_iter().all(plain),
        _ => false,
    }
}

fn constant(e: &Expr) -> Option<Val> {
    match &e.k {
        ExprKind::Int(i) => Some(Val::Int(*i)),
        ExprKind::Float(i) => Some(Val::Float(*i)),
        ExprKind::Bool(i) => Some(Val::Bool(*i)),
        ExprKind::Str(i) => Some(Val::str(i.clone())),
        _ => None,
    }
}

fn leaves(b: &[Stmt]) -> bool {
    match b {
        [s] => match &s.k {
            StmtKind::Break | StmtKind::Continue | StmtKind::Return(None) | StmtKind::Fail(_) => true,
            StmtKind::Return(Some(e)) => plain(e),
            _ => false,
        },
        _ => false,
    }
}

/// Does control never pass the end of this block?
fn exits(b: &[Stmt]) -> bool {
    b.last().is_some_and(|s| match &s.k {
        StmtKind::Break | StmtKind::Continue | StmtKind::Return(_) | StmtKind::Fail(_) => true,
        StmtKind::If(_, a, Some(b)) => exits(a) && exits(b),
        _ => false,
    })
}

struct Walk<'a> {
    src: &'a Sources,
    /// Constants, and variables that a plain number was assigned to.
    limits: Vec<String>,
    conds: usize,
    out: Shape,
}

impl Walk<'_> {
    fn text(&self, s: Span) -> String {
        self.src.text(s).split_whitespace().collect::<Vec<_>>().join(" ")
    }
    fn norm(&self, s: Span) -> String {
        crate::claims::norm(self.src, s)
    }

    /// Operations that can trap in these statements and expressions.
    fn risky(&self, b: &[&Stmt], e: &[&Expr]) -> Vec<Op> {
        let mut out: Vec<Op> = vec![];
        let mut see = |e: &Expr| {
            let vars = match &e.k {
                ExprKind::Index(..) => names(e),
                ExprKind::Bin(BinOp::Div | BinOp::Rem, _, d) => names(d),
                ExprKind::Call(n, _, _) if matches!(n.as_str(), "code" | "byte_at" | "slice" | "byte_slice" | "unwrap" | "remove_at" | "insert" | "swap" | "chr" | "fill") => names(e),
                _ => return,
            };
            let key = self.norm(e.span);
            if !vars.is_empty() && !out.iter().any(|o| o.key == key) {
                out.push(Op { key, text: self.text(e.span), vars });
            }
        };
        fn go<'a>(b: &[&'a Stmt], f: &mut dyn FnMut(&'a Expr)) {
            for s in b {
                exprs(s).into_iter().for_each(|e| every(e, f));
                blocks(s).into_iter().for_each(|b| go(&b.iter().collect::<Vec<_>>(), f));
            }
        }
        go(b, &mut see);
        e.iter().for_each(|e| every(e, &mut see));
        out
    }

    fn run_block(&self, b: &[Stmt]) -> Run {
        let (Some(a), Some(z)) = (b.first(), b.last()) else { return Run { quiet: true, ..Run::default() } };
        let at = a.span.to(z.span);
        Run { at: Some(at), code: self.norm(at), risky: self.risky(&b.iter().collect::<Vec<_>>(), &[]), quiet: leaves(b) }
    }
    fn run_expr(&self, e: &Expr) -> Run {
        Run { at: Some(e.span), code: self.norm(e.span), risky: self.risky(&[], &[e]), quiet: plain(e) }
    }

    fn block(&mut self, b: &[Stmt]) {
        for (i, s) in b.iter().enumerate() {
            match &s.k {
                StmtKind::If(c, x, y) => {
                    let yes = self.run_block(x);
                    let no = match y {
                        Some(y) => self.run_block(y),
                        // After `if c { return }`, the rest runs only when `c` is false.
                        None if exits(x) => Run { quiet: false, ..self.run_block(&b[i + 1..]) },
                        None => Run { quiet: true, ..Run::default() },
                    };
                    self.top(c, &yes, &no);
                }
                StmtKind::While(c, x) if !matches!(c.k, ExprKind::Bool(true)) => {
                    let yes = self.run_block(x);
                    self.top(c, &yes, &Run { quiet: true, ..Run::default() });
                }
                // An assertion is itself the check.
                StmtKind::Assert(_) => {}
                _ => exprs(s).into_iter().for_each(|e| self.expr(e)),
            }
            let set = match &s.k {
                StmtKind::Let(n, _, e, ..) => Some((n, String::new(), e)),
                StmtKind::Assign(Expr { k: ExprKind::Var(n), .. }, op, e) => Some((n, op.map_or(String::new(), |op| format!("{} {} ", n, op.text())), e)),
                _ => None,
            };
            if let Some((n, own, e)) = set {
                let t = own + &self.norm(e.span);
                let mut t: Vec<&str> = t.split(' ').filter(|t| !matches!(*t, "(" | ")")).collect();
                t.sort();
                self.out.sets.entry(n.clone()).or_default().push((t.join(" "), names(e)));
                let mut big = false;
                every(e, &mut |x| big |= matches!(x.k, ExprKind::Int(i) if i.unsigned_abs() > 1));
                let vars = names(e);
                if !vars.is_empty() && vars.iter().all(|v| self.limits.contains(v)) || big && vars.is_empty() {
                    self.limits.push(n.clone());
                }
            }
            blocks(s).into_iter().for_each(|b| self.block(b));
        }
    }

    /// An expression outside a condition; it may hold conditions.
    fn expr(&mut self, e: &Expr) {
        let nothing = Run { quiet: true, ..Run::default() };
        match &e.k {
            ExprKind::Bin(op, ..) if op.is_cmp() || matches!(op, BinOp::And | BinOp::Or) => self.top(e, &nothing, &nothing),
            ExprKind::Un(UnOp::Not, _) => self.top(e, &nothing, &nothing),
            ExprKind::If(c, a, b) => {
                let (x, y) = (self.run_expr(a), self.run_expr(b));
                self.top(c, &x, &y);
                self.expr(a);
                self.expr(b);
            }
            ExprKind::Bin(BinOp::Coalesce, a, b) => {
                let vars = names(a);
                let op = |key: String, text: String| Op { key, text, vars: vars.clone() };
                let mut risky = vec![op(format!("unwrap ( {} )", self.norm(a.span)), format!("unwrap({})", self.text(a.span)))];
                if let ExprKind::Call(f, _, v) = &a.k {
                    if let ("get", [m, k]) = (f.as_str(), &v[..]) {
                        let (m, k) = (m.e.span, k.e.span);
                        risky.push(op(format!("{} [ {} ]", self.norm(m), self.norm(k)), format!("{}[{}]", self.text(m), self.text(k))));
                    }
                }
                self.out.clauses.push(Clause {
                    at: e.span,
                    text: self.text(e.span),
                    key: self.norm(e.span),
                    flip: false,
                    bounds: true,
                    sides: None,
                    cond: 0,
                    go: None,
                    names: vars,
                    runs: [Run { risky, ..Run::default() }, self.run_expr(b)],
                    fallback: true,
                });
                self.expr(a);
                self.expr(b);
            }
            _ => parts(e).into_iter().for_each(|x| self.expr(x)),
        }
    }

    /// A whole condition.
    fn top(&mut self, e: &Expr, yes: &Run, no: &Run) {
        self.conds += 1;
        self.cond(e, yes, no, self.conds, None);
    }

    fn cond(&mut self, e: &Expr, yes: &Run, no: &Run, id: usize, go: Option<bool>) {
        // `then` runs only after `e` was evaluated as well.
        let with = |w: &Self, e: &Expr, then: &Run| {
            let mut r = w.run_expr(e);
            r.code += &format!(" : {}", then.code);
            r.risky.extend(then.risky.iter().cloned());
            r.quiet = false;
            r
        };
        match &e.k {
            ExprKind::Un(UnOp::Not, x) => self.cond(x, no, yes, id, go.map(|g| !g)),
            ExprKind::Bin(BinOp::And, a, b) => {
                let then = with(self, b, yes);
                self.cond(a, &then, no, id, Some(true));
                self.cond(b, yes, no, id, Some(true));
            }
            ExprKind::Bin(BinOp::Or, a, b) => {
                let then = with(self, b, no);
                self.cond(a, yes, &then, id, Some(false));
                self.cond(b, yes, no, id, Some(false));
            }
            _ => {
                let (key, flip) = self.key(e);
                let runs = [no.clone(), yes.clone()];
                let bounds = self.bounds(e, &runs);
                let sides = match &e.k {
                    ExprKind::Bin(op, a, b) if op.is_cmp() => Some((*op, [a, b].map(|x| (self.norm(x.span), constant(x))))),
                    _ => None,
                };
                self.out.clauses.push(Clause { at: e.span, text: self.text(e.span), key, flip, names: names(e), runs, fallback: false, sides, cond: id, go, bounds });
                parts(e).into_iter().for_each(|x| self.expr(x));
            }
        }
    }

    fn key(&self, e: &Expr) -> (String, bool) {
        let ExprKind::Bin(op, a, b) = &e.k else { return (self.norm(e.span), false) };
        let (x, y) = (self.norm(a.span), self.norm(b.span));
        let (l, r, flip) = match op {
            BinOp::Lt => ((x, a), (y, b), false),
            BinOp::Ge => ((x, a), (y, b), true),
            BinOp::Gt => ((y, b), (x, a), false),
            BinOp::Le => ((y, b), (x, a), true),
            BinOp::Eq | BinOp::Ne => return (format!("{} == {}", (&x).min(&y), (&x).max(&y)), *op == BinOp::Ne),
            _ => return (self.norm(e.span), false),
        };
        // `29 < n` is the opposite of `n < 30`.
        match l.1.k {
            ExprKind::Int(i) if i < i64::MAX => (format!("{} < {}", r.0, i + 1), !flip),
            _ => (format!("{} < {}", l.0, r.0), flip),
        }
    }

    /// Could this clause be a guard? Positions, sizes, divisors, keys and optionals; a number other
    /// than -1, 0 and 1 is a limit, unless it is the size that a fixed index needs.
    fn bounds(&self, e: &Expr, runs: &[Run; 2]) -> bool {
        let form = match &e.k {
            ExprKind::Bin(op, ..) => op.is_cmp(),
            ExprKind::Call(n, ..) => matches!(n.as_str(), "contains" | "is_some"),
            _ => false,
        };
        let mut ok = form;
        every(e, &mut |x| match &x.k {
            ExprKind::Int(i) if i.unsigned_abs() > 1 => {
                let index = |n: i64| runs.iter().flat_map(|r| &r.risky).any(|o| o.key.ends_with(&format!("[ {} ]", n)) || o.key.ends_with(&format!(", {} )", n)));
                ok &= index(*i) || index(i - 1);
            }
            ExprKind::Float(_) | ExprKind::Str(_) | ExprKind::FStr(_) => ok = false,
            ExprKind::Var(n) if self.limits.contains(n) => ok = false,
            _ => {}
        });
        ok
    }
}

/// Both versions of an edited function, with their clauses paired up.
pub struct Versions {
    old: Side,
    new: Side,
    /// For each clause of the new version, the clause of the old one that means the same.
    pair: Vec<Option<usize>>,
    /// Or else the one it replaces: the same variables, compared differently.
    was: Vec<Option<usize>>,
    /// Those of them that differ only in the operator or in constants: new, old.
    rivals: Vec<(usize, usize)>,
    moved: Vec<String>,
}

struct Side {
    shape: Shape,
    dead: Dead,
    /// Branch ids of the outcomes (false, true) of each clause.
    ways: Vec<[Option<u32>; 2]>,
}

/// What the tests say about an edit, apart from the results themselves.
#[derive(Default)]
pub struct Verdict {
    /// Parts of the edit that no input tested.
    pub untested: Vec<String>,
    /// Guards in the edit that were never needed. They cost the claim nothing.
    pub guards: Vec<String>,
    /// Clauses outside the edit that always turned out the same.
    pub one_sided: Vec<String>,
    /// Guards that the edit takes away although nothing shows that they are not needed.
    pub removed: Vec<String>,
    /// The same, but what they guarded is no longer there as it was: renamed, or a new algorithm.
    /// That can't be told apart, so it is reported and not refused.
    pub gone: Vec<String>,
    /// Early exits that belong to an accepted guard; that they never ran is no gap.
    pub excused: Vec<Span>,
}

impl Side {
    fn new(l: &Loaded, f: &FnDef, consts: &[&str]) -> Side {
        let i = l.prog.find(&f.name).unwrap();
        let shape = shape(&l.src, f, consts);
        let (a, b) = l.prog.fns[i].br;
        let find = |c: &Clause, o: bool| {
            (a..b).find(|&i| {
                let w = &l.prog.branches[i as usize];
                w.at == c.at && if c.fallback { o && w.name == "default used" } else { w.said.as_ref().is_some_and(|s| s.0 == o) }
            })
        };
        let ways = shape.clauses.iter().map(|c| [find(c, false), find(c, true)]).collect();
        Side { shape, dead: dead(&l.prog, i), ways }
    }
    /// Outcomes of clause `i` that never came up although nothing proves them impossible.
    fn unseen(&self, i: usize, ran: &[bool]) -> Vec<bool> {
        let open = |o: &bool| self.ways[i][*o as usize].is_some_and(|w| !ran[w as usize] && !self.dead.ways.contains(&w));
        [false, true].into_iter().filter(open).collect()
    }
    /// Did this code run after some other clause?
    fn reached(&self, r: &Run, ran: &[bool]) -> bool {
        let hit = |i: usize, o: usize| self.shape.clauses[i].runs[o].at == r.at && self.ways[i][o].is_some_and(|w| ran[w as usize]);
        r.at.is_some() && (0..self.ways.len()).any(|i| hit(i, 0) || hit(i, 1))
    }
    /// A clause that always stopped the condition of clause `i` before it could matter what `i` says.
    fn masks(&self, i: usize, ran: &[bool]) -> Option<String> {
        let cs = &self.shape.clauses;
        let k = (0..cs.len()).find(|&k| k != i && !cs[k].fallback && cs[k].cond == cs[i].cond && cs[k].go.is_some_and(|g| self.unseen(k, ran).contains(&g)))?;
        Some(never(&cs[k], cs[k].go.unwrap()))
    }
}

/// How an outcome that never came up reads.
fn never(c: &Clause, o: bool) -> String {
    match c.fallback {
        true => format!("the default of `{}` was never used", c.text),
        false => format!("`{}` was never {}", c.text, o),
    }
}

/// What runs in `d` when `c`, which means the same, comes out as `o`.
fn code<'a>(c: &Clause, d: &'a Clause, o: bool) -> &'a str {
    &d.runs[(c.norm(o) != d.flip) as usize].code
}

impl Versions {
    pub fn new(a: &Loaded, f: &FnDef, b: &Loaded, g: &FnDef) -> Versions {
        let consts = |l: &Loaded| -> Vec<(String, String)> {
            let c = l.items.iter().filter_map(|i| if let Item::Const(c) = &i.0 { Some(c) } else { None });
            c.map(|c| (c.name.clone(), crate::claims::norm(&l.src, c.span))).collect()
        };
        let (x, y) = (consts(a), consts(b));
        let old = Side::new(a, f, &x.iter().map(|c| c.0.as_str()).collect::<Vec<_>>());
        let new = Side::new(b, g, &y.iter().map(|c| c.0.as_str()).collect::<Vec<_>>());
        let changed = y.iter().filter(|c| x.iter().any(|d| d.0 == c.0 && d.1 != c.1)).map(|c| c.0.clone()).collect();
        let moved = new.shape.moved(&old.shape, changed);
        let (p, q) = (&old.shape.clauses, &new.shape.clauses);
        let mut pair: Vec<Option<usize>> = vec![None; q.len()];
        // The same clause may occur often: prefer the one that decides about the same code.
        for alike in [2, 1, 0] {
            for i in (0..q.len()).filter(|&i| pair[i].is_none()).collect::<Vec<_>>() {
                let same = |j: &usize| {
                    let (c, d) = (&q[i], &p[*j]);
                    let equal = [false, true].iter().filter(|&&o| c.runs[o as usize].code == code(c, d, o)).count();
                    // Written the other way round it must also decide the other way round.
                    let turned = c.flip == d.flip || equal == 2 || [false, true].iter().any(|&o| !c.spares(o).is_empty() && !d.spares(c.norm(o) != d.flip).is_empty());
                    c.key == d.key && c.fallback == d.fallback && equal >= alike && turned && !pair.contains(&Some(*j))
                };
                pair[i] = (0..p.len()).find(same);
            }
        }
        let mut was: Vec<Option<usize>> = vec![None; q.len()];
        let mut rivals = vec![];
        for close in [true, false] {
            for i in (0..q.len()).filter(|&i| pair[i].is_none() && was[i].is_none()).collect::<Vec<_>>() {
                let other = |j: &usize| {
                    let (c, d) = (&q[i], &p[*j]);
                    // `i < n` and `i != n` may well mean the same here; `i < n` and `i <= n` hardly.
                    let eq = |op: &BinOp| matches!(op, BinOp::Eq | BinOp::Ne);
                    let near = match (&c.sides, &d.sides) {
                        (Some((s, x)), Some((t, y))) => (eq(s) == eq(t) || (0..2).any(|k| x[k].0 != y[k].0)) && (0..2).all(|k| x[k].0 == y[k].0 || (x[k].1.is_some() && y[k].1.is_some())),
                        _ => false,
                    };
                    c.names == d.names && c.fallback == d.fallback && (near || !close) && !pair.contains(&Some(*j)) && !was.contains(&Some(*j))
                };
                was[i] = (0..p.len()).find(other);
                if let (true, Some(j)) = (close, was[i]) {
                    if new.ways[i][1].is_some() && old.ways[j][1].is_some() {
                        rivals.push((i, j));
                    }
                }
            }
        }
        Versions { old, new, pair, was, rivals, moved }
    }

    /// What to reach in both versions, except for the lines.
    pub fn edited(&self) -> (Edited, Edited) {
        let open = |s: &Side, i: usize| s.ways[i].iter().flatten().copied().filter(|w| !s.dead.ways.contains(w)).collect::<Vec<_>>();
        let alone = |i: usize, j: usize| self.rivals.contains(&(i, j));
        let old = (0..self.old.ways.len()).filter(|&j| !self.pair.contains(&Some(j)) && !self.rivals.iter().any(|r| r.1 == j));
        let new = (0..self.new.ways.len()).filter(|&i| self.pair[i].is_none_or(|j| self.touches(i, j)) && !self.was[i].is_some_and(|j| alone(i, j)));
        let rival = |s: &Side, i: usize, c: &Clause| {
            let (op, sides) = c.sides.clone().unwrap();
            Some(Rival { of: s.ways[i][1]?, op, sides: sides.map(|x| x.1), told: false })
        };
        let (p, q) = (&self.old.shape.clauses, &self.new.shape.clauses);
        let both = self.rivals.iter().filter_map(|&(i, j)| Some((rival(&self.old, j, &q[i])?, rival(&self.new, i, &p[j])?)));
        let (x, y) = both.unzip();
        (
            Edited { ways: old.flat_map(|j| open(&self.old, j)).collect(), rivals: x, dead: self.old.dead.clone(), ..Edited::default() },
            Edited { ways: new.flat_map(|i| open(&self.new, i)).collect(), rivals: y, dead: self.new.dead.clone(), ..Edited::default() },
        )
    }

    /// Does the edit change a limit that the clause uses, or the code it decides about?
    fn touches(&self, i: usize, j: usize) -> bool {
        let (c, d) = (&self.new.shape.clauses[i], &self.old.shape.clauses[j]);
        c.names.iter().any(|n| self.moved.contains(n)) || [false, true].iter().any(|&o| c.runs[o as usize].code != code(c, d, o))
    }

    /// `fix`: an example shows what the edit is about. Then a rewritten clause counts as tested
    /// when either form of it came out both ways.
    pub fn judge(&self, c: &Comparison, fix: bool) -> Verdict {
        let mut v = Verdict::default();
        let (x, y) = (&c.ran.0, &c.ran.1);
        let (p, q) = (&self.old.shape.clauses, &self.new.shape.clauses);
        for (i, c) in q.iter().enumerate() {
            let Some(j) = self.pair[i] else { continue };
            for o in self.new.unseen(i, y) {
                let (run, before) = (&c.runs[o as usize], code(c, &p[j], o));
                // A guard may be turned round: `while a && b` and `if !a { break }`.
                let turned = !c.spares(o).is_empty() && run.quiet && (run.code.is_empty() || before.is_empty());
                let what = never(c, o);
                let moved: Vec<String> = c.names.iter().filter(|n| self.moved.contains(n)).map(|n| format!("`{}`", n)).collect();
                if !moved.is_empty() {
                    v.untested.push(format!("{}, and the edit changes {}", what, moved.join(", ")));
                } else if run.code == before || turned || self.new.reached(run, y) {
                    v.one_sided.push(what);
                } else {
                    v.untested.push(format!("{}, and the edit changes what runs then", what));
                }
            }
        }
        for (i, j) in self.was.iter().enumerate().filter_map(|(i, j)| Some((i, (*j)?))) {
            let (now, before) = (&q[i], &p[j]);
            let both = format!("`{}` became `{}`", before.text, now.text);
            if let Some(k) = self.rivals.iter().position(|r| *r == (i, j)).filter(|&k| k < c.told.len()) {
                if !c.told[k] {
                    v.untested.push(format!("{}, and no input told them apart", both));
                } else {
                    v.one_sided.extend(self.new.unseen(i, y).into_iter().map(|o| never(now, o)));
                }
                continue;
            }
            let (s, t) = (self.old.unseen(j, x), self.new.unseen(i, y));
            if fix && (s.is_empty() || t.is_empty()) {
                continue;
            }
            if let Some(what) = t.first().map(|&o| never(now, o)).or(s.first().map(|&o| never(before, o))) {
                v.untested.push(format!("{}, but {}", both, what));
            }
        }
        for (i, c) in q.iter().enumerate().filter(|x| self.pair[x.0].is_none()) {
            if let Some(m) = self.new.masks(i, y) {
                v.untested.push(format!("{}, so nothing shows what `{}` does", m, c.text));
            } else if self.was[i].is_none() {
                for o in self.new.unseen(i, y) {
                    let run = &c.runs[o as usize];
                    if !c.spares(o).is_empty() && (run.quiet || self.new.reached(run, y)) {
                        v.guards.push(never(c, o));
                        v.excused.extend(run.at.filter(|_| run.quiet));
                    } else {
                        v.untested.push(never(c, o));
                    }
                }
            }
        }
        for (j, d) in p.iter().enumerate().filter(|x| !self.pair.contains(&Some(x.0)) && !self.was.contains(&Some(x.0))) {
            for o in self.old.unseen(j, x) {
                let what = never(d, o);
                let ops = d.spares(o);
                let bare = ops.iter().find(|op| self.new.shape.has(op) && self.new.shape.guards_of(op) < self.old.shape.guards_of(op));
                let lost = ops.iter().find(|op| !self.new.shape.has(op));
                match (bare, lost) {
                    (Some(op), _) => v.removed.push(format!("{}, but it guards `{}`", what, op.text)),
                    (_, Some(op)) => v.gone.push(format!("{}; it guarded `{}`, which the edit rewrites", what, op.text)),
                    _ if ops.is_empty() => v.untested.push(format!("{}, and the edit removes it", what)),
                    _ => {}
                }
            }
        }
        v
    }
}
