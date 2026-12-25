//! Where text from outside can go. Files, command output and standard input may hold
//! text written by someone else, so it must not choose a command, pass for an option, or
//! pick the file that is written. The analysis needs no annotations: it follows values
//! through variables, fields and calls, and it understands ordinary checks such as
//! `contains(ALLOWED, x)`. Only flows of data count, not which branch was taken: picking
//! one of your own constants after looking at the text is the intended way to use it.
use crate::ast::BinOp;
use crate::diag::{Diag, Sources, Span};
use crate::hir::*;
use std::collections::{BTreeMap, HashMap};

/// Holds text from outside.
const TEXT: u8 = 1;
/// May begin with text from outside.
const HEAD: u8 = 2;
/// Text from outside in it may contain `/`.
const PATH: u8 = 4;
/// Not known to begin with fixed text, so what is appended may come first.
const LOOSE: u8 = 8;
/// The rest is about paths: what comes after the last `/` may be ...
/// ... nothing at all,
const BARE: u8 = 16;
/// ... only dots,
const DOTS: u8 = 32;
/// ... `..`, put there by text from outside.
const UP: u8 = 64;
/// A `/` of the program's own may be in it.
const SLASH: u8 = 128;
/// Text from outside that nothing is known about.
const RAW: u8 = TEXT | HEAD | PATH | LOOSE | BARE | DOTS | UP;

/// Where the text came from: a builtin and its line, or a parameter of this function.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
enum Who {
    Src(&'static str, u32),
    Param(usize),
    Nobody,
}

/// What is known about a value, following the shape of its type. A leaf stands for
/// everything below it; arrays and optionals look like their elements.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
enum Sh {
    Leaf(u8, Who),
    Rec(Vec<Sh>),
}

const OWN: Sh = Sh::Leaf(LOOSE | BARE | SLASH, Who::Nobody);
const FIXED: Sh = Sh::Leaf(0, Who::Nobody);

fn rec(v: Vec<Sh>) -> Sh {
    match v.first() {
        Some(a @ Sh::Leaf(..)) if v.iter().all(|x| x == a) => a.clone(),
        None => FIXED,
        _ => Sh::Rec(v),
    }
}

impl Sh {
    fn zip(&self, b: &Sh, f: &dyn Fn(u8, Who, u8, Who) -> Sh) -> Sh {
        match (self, b) {
            (Sh::Leaf(x, p), Sh::Leaf(y, q)) => f(*x, *p, *y, *q),
            (Sh::Rec(x), Sh::Rec(y)) => rec(x.iter().zip(y).map(|(a, b)| a.zip(b, f)).collect()),
            (Sh::Rec(x), y) => rec(x.iter().map(|a| a.zip(y, f)).collect()),
            (x, Sh::Rec(y)) => rec(y.iter().map(|b| x.zip(b, f)).collect()),
        }
    }
    fn join(&self, b: &Sh) -> Sh {
        self.zip(b, &|x, p, y, q| Sh::Leaf(x | y, p.min(q)))
    }
    /// Keep only what both say; used when a check has ruled something out.
    fn meet(&self, b: &Sh) -> Sh {
        self.zip(b, &|x, p, y, _| leaf(x & y, p))
    }
    fn map(&self, f: &dyn Fn(u8, Who) -> Sh) -> Sh {
        match self {
            Sh::Leaf(x, p) => f(*x, *p),
            Sh::Rec(v) => rec(v.iter().map(|a| a.map(f)).collect()),
        }
    }
    /// All of it in one leaf.
    fn all(&self) -> (u8, Who) {
        match self {
            Sh::Leaf(x, p) => (*x, *p),
            Sh::Rec(v) => v.iter().map(|a| a.all()).fold((0, Who::Nobody), |a, b| (a.0 | b.0, a.1.min(b.1))),
        }
    }
    fn part(&self, i: usize) -> Sh {
        match self {
            Sh::Rec(v) => v[i].clone(),
            l => l.clone(),
        }
    }
    fn without(&self, f: u8) -> Sh {
        self.map(&|x, p| if f & TEXT != 0 && x & TEXT != 0 { OWN } else { leaf(x & !f, p) })
    }
}

fn leaf(x: u8, p: Who) -> Sh {
    if x & TEXT == 0 {
        Sh::Leaf(x & (LOOSE | BARE | DOTS | SLASH), Who::Nobody)
    } else {
        Sh::Leaf(x, p)
    }
}

/// Text cut or put together in a way that loses track of how it begins.
fn rough(s: (u8, Who)) -> Sh {
    if s.0 & TEXT != 0 {
        Sh::Leaf(s.0 | HEAD | LOOSE | BARE | DOTS | UP, s.1)
    } else {
        OWN
    }
}

/// Characters made by calculating with some from outside can be anything.
fn mixed(s: Sh) -> Sh {
    s.map(&|x, p| leaf(if x & TEXT != 0 { x | PATH } else { x }, p))
}

fn lit(s: &[u8]) -> u8 {
    let last = s.rsplit(|c| *c == b'/').next().unwrap_or(s);
    let end = if last.is_empty() {
        BARE
    } else if last.iter().all(|c| *c == b'.') {
        DOTS
    } else {
        0
    };
    end | if s.is_empty() { LOOSE } else { 0 } | if s.contains(&b'/') { SLASH } else { 0 }
}

/// A piece of text being put together: what is known of it, and what it says if it is a literal.
type Part<'a> = (u8, Who, Option<&'a [u8]>);

fn glue<'a>(parts: impl Iterator<Item = Part<'a>>) -> Sh {
    let (mut all, mut who) = (LOOSE | BARE, Who::Nobody);
    for (x, p, text) in parts {
        who = who.min(p);
        // Could `..` from outside, or dots completed by it, become a whole step of a path?
        // Or could it be empty, so that the path starts with `/`?
        let gone = all & (TEXT | LOOSE | BARE) == TEXT | LOOSE | BARE;
        let climbs = match text {
            Some(t) if t.contains(&b'/') => {
                let first = t.split(|c| *c == b'/').next().unwrap();
                first.is_empty() && gone || first.iter().all(|c| *c == b'.') && all & TEXT != 0 && all & (if first.is_empty() { UP } else { UP | DOTS }) != 0
            }
            Some(_) => false,
            None => x & SLASH != 0 && (gone || all & UP != 0 || all & DOTS != 0 && x & TEXT != 0),
        };
        let mut end = x & (BARE | DOTS | UP);
        if x & (SLASH | PATH) == 0 || text.is_none() {
            // The last step may have begun before this part.
            end = 0;
            if all & (BARE | DOTS) != 0 {
                end |= x & (DOTS | UP);
            }
            if x & BARE != 0 {
                end |= all & (BARE | DOTS | UP);
            } else if x & DOTS != 0 {
                end |= all & UP;
            }
            if all & DOTS != 0 && x & DOTS != 0 && (all | x) & TEXT != 0 {
                end |= UP;
            }
            if x & (SLASH | PATH) != 0 {
                end |= x & (BARE | DOTS | UP);
            }
        }
        let head = if all & LOOSE != 0 { x & (HEAD | LOOSE) } else { 0 };
        all = all & (TEXT | PATH | HEAD | SLASH) | x & (TEXT | PATH | SLASH) | head | end | if climbs { PATH } else { 0 };
    }
    leaf(all, who)
}

#[derive(Clone, Debug, PartialEq)]
struct Sum {
    ret: Sh,
    fail: Sh,
    /// The parameters after a normal return, and after returning true or false.
    /// None while no such return is known.
    out: Option<Vec<Sh>>,
    yes: Option<Vec<Sh>>,
    no: Option<Vec<Sh>>,
}

struct Ctx {
    f: usize,
    args: Vec<Sh>,
    sum: Sum,
    /// The call that first led here, and where each argument's text came from there.
    from: Option<(usize, u32, Vec<Who>)>,
    round: u32,
}

type Env = Option<Vec<Sh>>;

struct Found {
    ctx: usize,
    who: Who,
    msg: String,
    hint: String,
}

struct Flow<'p> {
    p: &'p Prog,
    ctxs: Vec<Ctx>,
    index: HashMap<(usize, Vec<Sh>), usize>,
    round: u32,
    changed: bool,
    found: BTreeMap<(u32, String), Found>,
}

/// One function being analysed.
struct Act {
    ctx: usize,
    env: Env,
    sum: Sum,
    /// States at `break` and `continue` of each enclosing loop.
    loops: Vec<(Env, Env)>,
}

fn merge(a: &mut Env, b: &Env) {
    match (&mut *a, b) {
        (Some(x), Some(y)) => x.iter_mut().zip(y).for_each(|(x, y)| {
            if x != y {
                *x = x.join(y)
            }
        }),
        (None, Some(_)) => *a = b.clone(),
        _ => {}
    }
}

type Spot = (usize, Vec<usize>);

fn spot(e: &HExpr) -> Option<Spot> {
    match &e.k {
        HK::Local(s) => Some((*s, vec![])),
        HK::Field(b, i) => {
            let mut s = spot(b)?;
            s.1.push(*i);
            Some(s)
        }
        _ => None,
    }
}

fn text_lit(a: &HExpr) -> Option<&[u8]> {
    match &a.k {
        HK::Str(s) => Some(s),
        _ => None,
    }
}

/// Programs that run what they are given as code.
const RUNNERS: &[&str] = &[
    "sh", "bash", "zsh", "dash", "ksh", "fish", "python", "python3", "node", "deno", "bun", "perl", "ruby", "php", "lua", "osascript", "powershell", "pwsh", "cmd", "eval", "env", "xargs",
    "sudo", "ssh", "awk", "gawk", "psql", "sqlite3", "mysql", "docker", "kubectl", "nohup", "timeout", "nice", "watch", "sed", "gsed", "ed", "ex", "vi", "vim", "make", "gmake", "m4", "tclsh",
    "expect", "busybox", "doas", "su", "setsid", "stdbuf", "strace", "parallel", "npx",
];

impl<'p> Flow<'p> {
    fn norm(&self, s: &Sh, t: &Ty, on: &mut Vec<usize>) -> Sh {
        match t {
            Ty::Arr(t) | Ty::Opt(t) => self.norm(s, t, on),
            Ty::Map(k, v) => rec(vec![self.norm(&s.part(0), k, on), self.norm(&s.part(1), v, on)]),
            Ty::Struct(i) if !on.contains(i) => {
                on.push(*i);
                let v = self.p.structs[*i].fields.iter().enumerate().map(|(k, f)| self.norm(&s.part(k), &f.1, on)).collect();
                on.pop();
                rec(v)
            }
            _ => {
                let (x, p) = s.all();
                Sh::Leaf(x, p)
            }
        }
    }

    /// Change part of a value. `strong` when the old content is gone.
    fn set(&self, s: &Sh, t: &Ty, path: &[usize], v: &Sh, strong: bool) -> Sh {
        let Some((&i, rest)) = path.split_first() else { return if strong { v.clone() } else { s.join(v) } };
        let kids: Vec<Ty> = match t {
            Ty::Arr(t) | Ty::Opt(t) => return self.set(s, t, path, v, strong),
            Ty::Map(k, w) => vec![(**k).clone(), (**w).clone()],
            Ty::Struct(n) => self.p.structs[*n].fields.iter().map(|f| f.1.clone()).collect(),
            _ => return s.join(v),
        };
        rec(kids.iter().enumerate().map(|(k, t)| if k == i { self.set(&s.part(k), t, rest, v, strong) } else { s.part(k) }).collect())
    }

    fn call(&mut self, by: usize, f: usize, args: &[Sh], line: u32) -> (usize, Vec<Who>) {
        let who: Vec<Who> = args.iter().map(|a| a.all().1).collect();
        let label = |i: usize, a: &Sh| self.norm(&a.map(&|x, _| if x & TEXT != 0 { Sh::Leaf(x, Who::Param(i)) } else { OWN }), &self.p.fns[f].params[i].ty, &mut vec![]);
        let mut key: Vec<Sh> = args.iter().enumerate().map(|(i, a)| label(i, a)).collect();
        if !self.index.contains_key(&(f, key.clone())) && self.ctxs.iter().filter(|c| c.f == f).count() > 60 {
            // Too many ways to call it: treat all outside text alike.
            key = args.iter().enumerate().map(|(i, a)| if a.all().0 & TEXT != 0 { Sh::Leaf(RAW | SLASH, Who::Param(i)) } else { OWN }).collect();
        }
        let c = match self.index.get(&(f, key.clone())) {
            Some(&c) => c,
            None => {
                let sum = Sum { ret: FIXED, fail: FIXED, out: None, yes: None, no: None };
                self.ctxs.push(Ctx { f, args: key.clone(), sum, from: Some((by, line, who.clone())), round: 0 });
                self.index.insert((f, key), self.ctxs.len() - 1);
                self.changed = true;
                self.ctxs.len() - 1
            }
        };
        self.visit(c);
        (c, who)
    }

    fn visit(&mut self, c: usize) {
        if self.ctxs[c].round == self.round {
            return;
        }
        self.ctxs[c].round = self.round;
        let p = self.p;
        let h = &p.fns[self.ctxs[c].f];
        let mut env = self.ctxs[c].args.clone();
        env.resize(h.slots.len(), OWN);
        let sum = Sum { ret: FIXED, fail: FIXED, out: None, yes: None, no: None };
        let mut a = Act { ctx: c, env: Some(env), sum, loops: vec![] };
        // A violated `pre` stops the program, so past it the condition holds.
        for (e, _) in &h.pre {
            self.assume(&mut a, e, true);
        }
        self.block(&mut a, &h.body);
        self.leave(&mut a, h, None);
        if a.sum != self.ctxs[c].sum {
            self.ctxs[c].sum = a.sum;
            self.changed = true;
        }
    }

    /// The function returns here.
    fn leave(&mut self, a: &mut Act, h: &'p HFn, e: Option<&'p HExpr>) {
        let n = h.params.len();
        let take = |a: &Act| a.env.as_ref().map(|v| v[..n].to_vec());
        let now = take(a);
        merge(&mut a.sum.out, &now);
        if let (Some(e), Ty::Bool) = (e, &h.ret) {
            for truth in [true, false] {
                if matches!(e.k, HK::Bool(b) if b != truth) {
                    continue;
                }
                let save = a.env.clone();
                self.assume(a, e, truth);
                let now = take(a);
                merge(if truth { &mut a.sum.yes } else { &mut a.sum.no }, &now);
                a.env = save;
            }
        }
        a.env = None;
    }

    fn block(&mut self, a: &mut Act, b: &'p [HStmt]) {
        for s in b {
            if a.env.is_none() {
                return;
            }
            self.stmt(a, s);
        }
    }

    fn assign(&mut self, a: &mut Act, p: &'p HPlace, v: &Sh, add: bool) {
        let mut path = vec![];
        let mut strong = !add;
        let mut keys = vec![];
        for (x, _) in &p.path {
            match x {
                HProj::Field(i) => path.push(*i),
                HProj::Index(e) => {
                    self.expr(a, e);
                    strong = false;
                }
                HProj::Key(e) => {
                    let k = self.expr(a, e);
                    path.push(0);
                    keys.push((path.clone(), k));
                    *path.last_mut().unwrap() = 1;
                    strong = false;
                }
            }
        }
        let Some(env) = &mut a.env else { return };
        let mut s = env[p.root].clone();
        for (at, k) in keys {
            s = self.set(&s, &p.root_ty, &at, &k, false);
        }
        s = self.set(&s, &p.root_ty, &path, v, strong);
        env[p.root] = self.norm(&s, &p.root_ty, &mut vec![]);
    }

    fn read(&mut self, a: &mut Act, p: &'p HPlace) -> Sh {
        let mut s = a.env.as_ref().map_or(FIXED, |e| e[p.root].clone());
        for (x, _) in &p.path {
            match x {
                HProj::Field(i) => s = s.part(*i),
                HProj::Index(e) => {
                    self.expr(a, e);
                }
                HProj::Key(e) => {
                    self.expr(a, e);
                    s = s.part(1);
                }
            }
        }
        s
    }

    fn looped(&mut self, a: &mut Act, cond: Option<&'p HExpr>, vars: Vec<(usize, Sh)>, b: &'p [HStmt]) {
        loop {
            let top = a.env.clone();
            if let Some(c) = cond {
                self.expr(a, c);
                self.assume(a, c, true);
            }
            if let Some(env) = &mut a.env {
                for (s, v) in &vars {
                    env[*s] = v.clone();
                }
            }
            a.loops.push((None, None));
            self.block(a, b);
            let (brk, cont) = a.loops.pop().unwrap();
            let mut next = top.clone();
            merge(&mut next, &a.env);
            merge(&mut next, &cont);
            if next == top {
                a.env = top;
                match cond {
                    Some(HExpr { k: HK::Bool(true), .. }) => a.env = None,
                    Some(c) => self.assume(a, c, false),
                    None => {}
                }
                merge(&mut a.env, &brk);
                return;
            }
            a.env = next;
        }
    }

    fn stmt(&mut self, a: &mut Act, s: &'p HStmt) {
        match &s.k {
            HS::Let(x, e) => {
                let v = self.expr(a, e);
                if let Some(env) = &mut a.env {
                    env[*x] = v;
                }
            }
            HS::Expr(e) => {
                self.expr(a, e);
            }
            HS::Assign(p, e) => {
                let v = self.expr(a, e);
                self.assign(a, p, &v, false);
            }
            HS::Append(p, e) => {
                let v = self.expr(a, e);
                if *p.ty() == Ty::Str {
                    let old = self.read(a, p);
                    let (o, v) = (old.all(), v.all());
                    let v = glue([(o.0, o.1, None), (v.0, v.1, text_lit(e))].into_iter());
                    self.assign(a, p, &v, false);
                } else {
                    self.assign(a, p, &v, true);
                }
            }
            HS::OpAssign(p, _, e) => {
                let v = self.expr(a, e);
                let v = mixed(self.read(a, p).join(&v));
                self.assign(a, p, &v, true);
            }
            HS::If(c, x, y) => {
                self.expr(a, c);
                let save = a.env.clone();
                self.assume(a, c, true);
                self.block(a, x);
                let then = std::mem::replace(&mut a.env, save);
                self.assume(a, c, false);
                self.block(a, y);
                merge(&mut a.env, &then);
            }
            HS::While(c, b) => self.looped(a, Some(c), vec![], b),
            HS::ForRange(x, l, h, b, _) => {
                self.expr(a, l);
                self.expr(a, h);
                self.looped(a, None, vec![(*x, OWN)], b);
            }
            HS::ForArr(x, e, b, _) => {
                let v = self.expr(a, e);
                self.looped(a, None, vec![(*x, v)], b);
            }
            HS::ForMap(k, v, e, b, _) => {
                let m = self.expr(a, e);
                self.looped(a, None, vec![(*k, m.part(0)), (*v, m.part(1))], b);
            }
            HS::Match(e, arms, _) => {
                let v = self.expr(a, e);
                let start = a.env.clone();
                let mut end = None;
                for (ps, b) in arms {
                    a.env = start.clone();
                    self.bind(a, e, &v, ps);
                    self.block(a, b);
                    merge(&mut end, &a.env);
                }
                a.env = end;
            }
            HS::Return(e) => {
                let h = &self.p.fns[self.ctxs[a.ctx].f];
                if let Some(e) = e {
                    let v = self.expr(a, e);
                    if a.env.is_some() {
                        a.sum.ret = self.norm(&a.sum.ret.join(&v), &h.ret, &mut vec![]);
                    }
                }
                self.leave(a, h, e.as_ref());
            }
            HS::Break => {
                let env = a.env.take();
                merge(&mut a.loops.last_mut().unwrap().0, &env);
            }
            HS::Continue => {
                let env = a.env.take();
                merge(&mut a.loops.last_mut().unwrap().1, &env);
            }
            HS::Fail(e) => {
                let v = self.expr(a, e);
                a.sum.fail = a.sum.fail.join(&v);
                a.env = None;
            }
            HS::Assert(e, _) => {
                self.expr(a, e);
                self.assume(a, e, true);
            }
            HS::Attempt { body, err, els, .. } => {
                // On failure every variable is back to what it was here.
                let start = a.env.clone();
                let outer = std::mem::replace(&mut a.sum.fail, FIXED);
                self.block(a, body);
                let done = std::mem::replace(&mut a.env, start);
                let msg = std::mem::replace(&mut a.sum.fail, outer);
                if let (Some(x), Some(env)) = (err, &mut a.env) {
                    env[*x] = rough(msg.all());
                }
                self.block(a, els);
                merge(&mut a.env, &done);
            }
        }
    }

    /// Bind the variables of an arm. Text equal to a literal is no longer from outside.
    fn bind(&mut self, a: &mut Act, e: &HExpr, v: &Sh, ps: &[HPat]) {
        if ps.iter().all(|p| matches!(p, HPat::Str(_) | HPat::Int(_))) {
            self.clear(a, e, TEXT);
        }
        let Some(env) = &mut a.env else { return };
        for p in ps {
            match p {
                HPat::Variant(_, xs) => xs.iter().flatten().for_each(|&x| {
                    let (f, w) = v.all();
                    env[x] = Sh::Leaf(f, w)
                }),
                HPat::Some(Some(x)) => env[*x] = v.clone(),
                _ => {}
            }
        }
    }

    fn clear(&self, a: &mut Act, e: &HExpr, f: u8) {
        if let (Some((s, path)), Some(env)) = (spot(e), &mut a.env) {
            let now = path.iter().fold(env[s].clone(), |v, i| v.part(*i)).without(f);
            let t = &self.p.fns[self.ctxs[a.ctx].f].slots[s].ty;
            env[s] = self.set(&env[s], t, &path, &now, true);
        }
    }

    /// The whole text is not `..`, which says something about its last step only if it has one step.
    fn no_dots(&mut self, a: &mut Act, x: &'p HExpr, f: u8) {
        if self.expr(a, x).all().0 & SLASH == 0 {
            self.clear(a, x, f);
        }
    }

    /// Learn from a condition that turned out true or false. Evaluates nothing.
    fn assume(&mut self, a: &mut Act, e: &'p HExpr, truth: bool) {
        if a.env.is_none() {
            return;
        }
        match &e.k {
            HK::Not(x) => self.assume(a, x, !truth),
            HK::And(x, y) if truth => {
                self.assume(a, x, true);
                self.assume(a, y, true);
            }
            HK::Or(x, y) if !truth => {
                self.assume(a, x, false);
                self.assume(a, y, false);
            }
            HK::Bin(op @ (BinOp::Eq | BinOp::Ne), x, y) if truth != (*op == BinOp::Eq) => {
                for (x, y) in [(x, y), (y, x)] {
                    match text_lit(y) {
                        Some(b"..") => self.no_dots(a, x, UP),
                        Some(b"") => self.no_dots(a, x, LOOSE | BARE),
                        _ => {}
                    }
                }
            }
            HK::Bin(BinOp::Eq | BinOp::Ne, x, y) => {
                for (x, y) in [(x, y), (y, x)] {
                    if self.expr(a, y).all().0 & TEXT == 0 {
                        self.clear(a, x, TEXT);
                    }
                }
            }
            HK::Builtin(B::Contains, v) => {
                let [HArg::Val(x), HArg::Val(y)] = &v[..] else { return };
                if truth && self.expr(a, x).all().0 & TEXT == 0 {
                    self.clear(a, y, TEXT);
                }
                if !truth && x.ty == Ty::Str {
                    match text_lit(y) {
                        Some(b"/") => self.clear(a, x, PATH | SLASH),
                        Some(b"..") => self.clear(a, x, UP),
                        Some(b".") => self.clear(a, x, UP | DOTS),
                        _ => {}
                    }
                }
            }
            HK::Builtin(B::StartsWith, v) => {
                let [HArg::Val(x), HArg::Val(y)] = &v[..] else { return };
                let dash = |s: &[u8]| s.first() == Some(&b'-');
                if text_lit(y).is_some_and(|s| (!truth && s == b"-") || (truth && !s.is_empty() && !dash(s))) {
                    self.clear(a, x, HEAD);
                }
                if !truth && text_lit(y) == Some(b".") {
                    self.no_dots(a, x, UP | DOTS);
                }
            }
            HK::Call(f, args) if self.p.fns[*f].ret == Ty::Bool => {
                let vals: Vec<Sh> = args.iter().map(|x| self.peek(a, x)).collect();
                let (c, _) = self.call(a.ctx, *f, &vals, e.line);
                let s = &self.ctxs[c].sum;
                let known = if truth { s.yes.clone() } else { s.no.clone() };
                self.learn(a, args, &known);
            }
            _ => {}
        }
    }

    fn peek(&mut self, a: &mut Act, x: &'p HArg) -> Sh {
        match x {
            HArg::Val(e) => self.expr(a, e),
            HArg::Mut(p) => self.read(a, p),
            HArg::Fun(_) => OWN,
        }
    }

    /// Arguments that are plain variables take on what the callee found out about them.
    fn learn(&mut self, a: &mut Act, args: &'p [HArg], known: &Option<Vec<Sh>>) {
        let Some(known) = known else {
            a.env = None;
            return;
        };
        for (x, k) in args.iter().zip(known) {
            let HArg::Val(e) = x else { continue };
            if let (Some((s, path)), Some(env)) = (spot(e), &mut a.env) {
                let now = path.iter().fold(env[s].clone(), |v, i| v.part(*i)).meet(k);
                let t = &self.p.fns[self.ctxs[a.ctx].f].slots[s].ty;
                env[s] = self.set(&env[s], t, &path, &now, true);
            }
        }
    }

    fn report(&mut self, a: &Act, line: u32, s: (u8, Who), msg: &str, hint: &str) {
        if a.env.is_some() {
            self.found.entry((line, msg.into())).or_insert(Found { ctx: a.ctx, who: s.1, msg: msg.into(), hint: hint.into() });
        }
    }

    fn command(&mut self, a: &mut Act, line: u32, argv: &'p HExpr, input: &'p HExpr) {
        let given = self.expr(a, input).all();
        let HK::Arr(xs) = &argv.k else {
            let s = self.expr(a, argv).all();
            if s.0 & TEXT != 0 {
                self.report(a, line, s, "is in this command, and the command is not written out as a list here, so its use can't be checked", "write the list in the call: `run_cmd([\"grep\", \"--\", x], \"\")`");
            }
            return;
        };
        let vs: Vec<(u8, Who)> = xs.iter().map(|x| self.expr(a, x).all()).collect();
        let Some(first) = vs.first() else { return };
        if first.0 & TEXT != 0 {
            return self.report(a, line, *first, "chooses the command that runs here", "pick the command from a fixed list: `if contains([\"ls\", \"wc\"], x) { ... }`");
        }
        let name = text_lit(&xs[0]).and_then(|s| std::str::from_utf8(s.rsplit(|c| *c == b'/').next().unwrap_or(s)).ok());
        // `python3.13` and `perl5` are what they were without the number.
        let runner = name.is_some_and(|n| RUNNERS.contains(&n) || RUNNERS.contains(&n.trim_end_matches(|c: char| c.is_ascii_digit() || c == '.')));
        let mut open = true;
        for (x, v) in xs.iter().zip(&vs).skip(1) {
            open &= text_lit(x) != Some(b"--");
            if v.0 & TEXT == 0 {
                continue;
            }
            if runner {
                return self.report(a, line, *v, "becomes an argument of a program that can run it as code", "run the command you need directly, without a shell, or pass the text as standard input");
            }
            if open && v.0 & HEAD != 0 {
                return self.report(a, line, *v, "begins an argument of this command, where it can pass for an option", "put `\"--\"` before it, give it a fixed start (`\"--name=\" + x`), or rule it out: `if starts_with(x, \"-\") { fail \"...\" }`");
            }
        }
        // `sh` with nothing to run reads the program from its input.
        let bare = xs[1..].iter().all(|x| text_lit(x).is_some_and(|s| s.starts_with(b"-") && s != b"-c" && s != b"-e"));
        if runner && bare && given.0 & TEXT != 0 {
            self.report(a, line, given, "is run as code by this program, which reads it from standard input", "run the command you need directly, without a shell");
        }
    }

    fn vals(&mut self, a: &mut Act, args: &'p [HArg]) -> Vec<Sh> {
        args.iter().map(|x| self.peek(a, x)).collect()
    }

    fn expr(&mut self, a: &mut Act, e: &'p HExpr) -> Sh {
        let v = self.value(a, e);
        if e.trust {
            return v.map(&|_, _| OWN);
        }
        v
    }

    fn value(&mut self, a: &mut Act, e: &'p HExpr) -> Sh {
        if a.env.is_none() {
            return FIXED;
        }
        match &e.k {
            HK::Str(s) => Sh::Leaf(lit(s), Who::Nobody),
            HK::Int(_) | HK::Float(_) | HK::Bool(_) | HK::NoneV | HK::Hole(_) => FIXED,
            HK::Local(s) => a.env.as_ref().unwrap()[*s].clone(),
            HK::Some(x) => self.expr(a, x),
            HK::Neg(x) | HK::BitNot(x) => mixed(self.expr(a, x)),
            HK::Not(x) => {
                self.expr(a, x);
                FIXED
            }
            HK::Bin(op, x, y) => {
                let (l, r) = (text_lit(x), text_lit(y));
                let (x, y) = (self.expr(a, x), self.expr(a, y));
                if op.is_cmp() {
                    FIXED
                } else if e.ty == Ty::Str {
                    let (x, y) = (x.all(), y.all());
                    glue([(x.0, x.1, l), (y.0, y.1, r)].into_iter())
                } else if matches!(e.ty, Ty::Int | Ty::Float) {
                    mixed(x.join(&y))
                } else {
                    x.join(&y)
                }
            }
            HK::And(x, y) | HK::Or(x, y) => {
                self.expr(a, x);
                let save = a.env.clone();
                self.assume(a, x, matches!(e.k, HK::And(..)));
                self.expr(a, y);
                a.env = save;
                FIXED
            }
            HK::Coalesce(x, y, _) => self.expr(a, x).join(&self.expr(a, y)),
            HK::If(c, x, y) => {
                self.expr(a, c);
                let save = a.env.clone();
                self.assume(a, c, true);
                let u = self.expr(a, x);
                let then = std::mem::replace(&mut a.env, save);
                self.assume(a, c, false);
                let v = self.expr(a, y);
                merge(&mut a.env, &then);
                u.join(&v)
            }
            HK::Match(x, arms, _) => {
                let v = self.expr(a, x);
                let start = a.env.clone();
                let (mut end, mut out) = (None, None::<Sh>);
                for (ps, y) in arms {
                    a.env = start.clone();
                    self.bind(a, x, &v, ps);
                    let w = self.expr(a, y);
                    out = Some(out.map_or(w.clone(), |o| o.join(&w)));
                    merge(&mut end, &a.env);
                }
                a.env = end;
                out.unwrap_or(FIXED)
            }
            HK::Index(x, i) => {
                self.expr(a, i);
                self.expr(a, x)
            }
            HK::Key(m, k) => {
                self.expr(a, k);
                self.expr(a, m).part(1)
            }
            HK::Field(x, i) => self.expr(a, x).part(*i),
            HK::Arr(xs) => {
                let vs: Vec<Sh> = xs.iter().map(|x| self.expr(a, x)).collect();
                vs.into_iter().reduce(|x, y| x.join(&y)).unwrap_or(FIXED)
            }
            HK::Map(kv) => {
                let (mut k, mut v) = (FIXED, FIXED);
                for (x, y) in kv {
                    k = k.join(&self.expr(a, x));
                    v = v.join(&self.expr(a, y));
                }
                rec(vec![k, v])
            }
            HK::Struct(_, xs) => {
                let v = rec(xs.iter().map(|x| self.expr(a, x)).collect());
                self.norm(&v, &e.ty, &mut vec![])
            }
            HK::Variant(_, _, xs) => {
                let vs: Vec<(u8, Who)> = xs.iter().map(|x| self.expr(a, x).all()).collect();
                vs.iter().fold(FIXED, |s, v| s.join(&Sh::Leaf(v.0, v.1)))
            }
            HK::Concat(xs) => {
                let vs: Vec<Part> = xs.iter().map(|x| self.shown(a, x)).map(|v| (v.0, v.1, None)).collect();
                glue(vs.into_iter().zip(xs).map(|(v, x)| (v.0, v.1, text_lit(x))))
            }
            HK::Call(f, args) => {
                let vals = self.vals(a, args);
                let (c, who) = self.call(a.ctx, *f, &vals, e.line);
                let s = self.ctxs[c].sum.clone();
                // Text the callee was given keeps the origin it has here.
                let back = |v: &Sh| {
                    v.map(&|x, p| {
                        leaf(
                            x,
                            match p {
                                Who::Param(i) => who[i],
                                p => p,
                            },
                        )
                    })
                };
                a.sum.fail = a.sum.fail.join(&back(&s.fail));
                self.learn(a, args, &s.out);
                if let Some(out) = &s.out {
                    for (x, v) in args.iter().zip(out) {
                        if let HArg::Mut(p) = x {
                            self.assign(a, p, &back(v), false);
                        }
                    }
                }
                back(&s.ret)
            }
            HK::Builtin(b, args) => self.builtin(a, e, *b, args),
        }
    }

    /// How a value begins once it is turned into text.
    fn shown(&mut self, a: &mut Act, x: &'p HExpr) -> (u8, Who) {
        let v = self.expr(a, x).all();
        if x.ty != Ty::Str && v.0 & TEXT == 0 {
            return (0, Who::Nobody);
        }
        v
    }

    fn builtin(&mut self, a: &mut Act, e: &'p HExpr, b: B, args: &'p [HArg]) -> Sh {
        let src = |f: u8| Sh::Leaf(f, Who::Src(BUILTINS.iter().find(|x| x.b == b).map_or("?", |x| x.name), e.line));
        if b == B::RunCmd {
            if let [HArg::Val(argv), HArg::Val(input)] = args {
                self.command(a, e.line, argv, input);
            }
            // code, out, err
            return rec(vec![FIXED, src(RAW), src(RAW)]);
        }
        let vs = self.vals(a, args);
        let v = |i: usize| vs[i].clone();
        match b {
            B::ReadLine => src(RAW),
            B::ReadFile | B::ListDir | B::WriteFile | B::AppendFile | B::RemoveFile => {
                let s = v(0).all();
                a.sum.fail = a.sum.fail.join(&rough(s));
                match b {
                    B::ReadFile => return src(RAW),
                    B::ListDir => return src(TEXT | HEAD | LOOSE),
                    _ => {}
                }
                if s.0 & (TEXT | PATH) == TEXT | PATH {
                    let msg = if b == B::RemoveFile { "chooses the file that is removed here" } else { "chooses the file that is written here" };
                    self.report(a, e.line, s, msg, "rule out other directories: `if contains(x, \"/\") { fail \"...\" }`, and also `if x == \"\" || contains(x, \"..\") { fail \"...\" }` when a `/` follows it, or pick the name from a fixed list");
                }
                FIXED
            }
            B::Push => {
                self.add(a, args, &vs[1]);
                FIXED
            }
            B::Insert => {
                self.add(a, args, &vs[2]);
                FIXED
            }
            B::Pop | B::RemoveAt | B::Unwrap | B::Upper | B::Lower => v(0),
            B::Abs => mixed(v(0)),
            B::Slice if e.ty != Ty::Str => v(0),
            B::Slice | B::ByteSlice | B::Trim | B::Split | B::Fixed => rough(v(0).all()),
            B::Chr => rough(v(0).all()),
            B::Join => {
                let (x, s) = (v(0).all(), v(1).all());
                let sep = match &args[1] {
                    HArg::Val(e) => text_lit(e),
                    _ => None,
                };
                rough(glue([(x.0, x.1, None), (s.0, s.1, sep), (x.0, x.1, None)].into_iter()).all())
            }
            B::Replace => {
                let (x, y) = (v(0).all(), v(2).all());
                let cut = if x.0 & TEXT != 0 && y.0 & SLASH != 0 { PATH } else { 0 };
                rough((x.0 | y.0 | cut, x.1.min(y.1)))
            }
            B::ToStr => {
                let [HArg::Val(x)] = args else { return OWN };
                let (f, w) = self.shown(a, x);
                Sh::Leaf(f, w)
            }
            B::Code | B::ByteAt => rough(v(0).all()),
            B::Get => v(0).part(1),
            B::Keys => v(0).part(0),
            B::Values => v(0).part(1),
            B::Fill => v(1),
            B::Min | B::Max | B::Pow | B::WrapAdd | B::WrapSub | B::WrapMul | B::CheckedAdd | B::CheckedSub | B::CheckedMul => mixed(v(0).join(&v(1))),
            // Lengths, positions, answers and parsed numbers are not text.
            _ if e.ty == Ty::Str => OWN,
            _ if b == B::Args => OWN,
            _ => FIXED,
        }
    }

    fn add(&mut self, a: &mut Act, args: &'p [HArg], v: &Sh) {
        if let HArg::Mut(p) = &args[0] {
            self.assign(a, p, v, true);
        }
    }

    /// The source of the text, and the calls it came through, innermost first.
    fn trace(&self, f: &Found) -> (String, Vec<String>) {
        let (mut c, mut who, mut via) = (f.ctx, f.who, vec![]);
        loop {
            match (who, &self.ctxs[c].from) {
                (Who::Param(i), Some((up, line, args))) => {
                    via.push(format!("{} at {}", self.p.fns[self.ctxs[c].f].name, self.p.at(*line)));
                    who = args[i];
                    c = *up;
                }
                (Who::Src(n, l), _) => return (format!("`{}` at {}", n, self.p.at(l)), via),
                _ => return ("outside".into(), via),
            }
            if via.len() > 8 {
                return ("outside".into(), via);
            }
        }
    }
}

/// The lines where a function uses `trust`.
pub fn trusted(h: &HFn) -> Vec<u32> {
    let mut out = vec![];
    crate::check::visit(&h.body, &mut |v| {
        if let crate::check::V::Trust(l) = v {
            out.push(l);
        }
    });
    out
}

/// Errors for outside text that reaches a command or chooses a file.
pub fn check(src: &Sources, p: &Prog) -> Vec<Diag> {
    if p.fns.iter().all(|f| f.eff & (FS | PROC) == 0) {
        return vec![];
    }
    let mut w = Flow { p, ctxs: vec![], index: HashMap::new(), round: 0, changed: true, found: BTreeMap::new() };
    for (f, h) in p.fns.iter().enumerate().filter(|f| f.1.eff != 0) {
        let args = vec![OWN; h.params.len()];
        let sum = Sum { ret: FIXED, fail: FIXED, out: None, yes: None, no: None };
        w.ctxs.push(Ctx { f, args: args.clone(), sum, from: None, round: 0 });
        w.index.insert((f, args), w.ctxs.len() - 1);
    }
    let roots = w.ctxs.len();
    while w.changed && w.round < 100 {
        w.changed = false;
        w.round += 1;
        (0..roots).for_each(|c| w.visit(c));
    }
    let mut out = vec![];
    for ((line, _), f) in &w.found {
        let (from, via) = w.trace(f);
        let mut hint = format!("{}. If any text is fine here, say so with `trust(x)`", f.hint);
        if !via.is_empty() {
            hint = format!("it arrives through {}; {}", via.join(", from "), hint);
        }
        let mut d = Diag::new("E130", line_span(src, *line), format!("text from {} {}", from, f.msg)).hint(hint);
        d.func = Some(p.fns[w.ctxs[f.ctx].f].name.clone());
        out.push(d);
    }
    out
}

pub fn line_span(src: &Sources, line: u32) -> Span {
    let (file, n) = (line >> LINE_BITS, (line & ((1 << LINE_BITS) - 1)) as usize);
    let t = &src.files[file as usize].text;
    let lo: usize = t.split_inclusive('\n').take(n - 1).map(|l| l.len()).sum();
    let l = t[lo..].lines().next().unwrap_or("");
    let lead = l.len() - l.trim_start().len();
    Span { file, lo: (lo + lead) as u32, hi: (lo + l.len()) as u32 }
}
