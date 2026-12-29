//! The reference semantics: a tree-walking interpreter with deterministic step
//! counts, contract checks, branch coverage, transactions and holes.
use crate::ast::BinOp;
use crate::hir::*;
use crate::json::J;
use crate::value::*;
use crate::world::{Req, Res, World};
use std::collections::{BTreeMap, HashMap};
use std::rc::Rc;

#[derive(Debug, Clone)]
pub struct Trap {
    /// Stable identifier: overflow, div_zero, index, key, unwrap, assert, pre, post, cost, range, depth.
    pub kind: &'static str,
    pub msg: String,
    pub line: u32,
    pub func: usize,
    pub stack: Vec<usize>,
    pub locals: Vec<(String, String)>,
}

#[derive(Debug)]
pub enum Stop {
    Trap(Trap),
    Fail(Rc<Text>),
    Hole(usize, Vec<(String, String)>),
    /// Step limit reached.
    Limit,
    /// The world refused to continue.
    Halt(J),
    /// The program looked at something that has no value.
    Gone,
}

type R<T> = Result<T, Box<Stop>>;

enum Flow {
    Next,
    Break,
    Continue,
    Return(Val),
}

#[derive(Default)]
struct Tx {
    files: BTreeMap<Vec<u8>, Option<Vec<u8>>>,
    out: Vec<Req>,
    /// Lines consumed from stdin, to hand back on rollback.
    lines: Vec<Option<Vec<u8>>>,
}

/// Another form of a comparison in this program, from the other version of an edited function.
#[derive(Clone, Debug)]
pub struct Rival {
    /// Branch id of the comparison.
    pub of: u32,
    pub op: BinOp,
    /// Its operands, where they are other constants.
    pub sides: [Option<Val>; 2],
    /// Did the two forms ever decide differently?
    pub told: bool,
}

pub struct Vm<'p> {
    pub p: &'p Prog,
    stack: Vec<Val>,
    base: usize,
    pub steps: u64,
    pub limit: u64,
    pub max_depth: usize,
    frames: Vec<usize>,
    pub cov: Vec<bool>,
    pub covering: bool,
    pub rivals: Vec<Rival>,
    /// Which lines started a statement: for each file of interest its number, then a flag per line.
    pub ran: Vec<(u32, Vec<bool>)>,
    pub world: Box<dyn World + 'p>,
    tx: Vec<Tx>,
    unread: Vec<Option<Vec<u8>>>,
    pub contracts: bool,
    /// Capture locals when something goes wrong (costs time, so off in checks).
    pub capture: bool,
    /// Collect the arguments of this many calls of each function.
    pub watch: usize,
    pub watched: Vec<Vec<Vec<Val>>>,
    /// Some values are gone, see `adapt`: stop where the program looks at one. Changing one does nothing.
    pub gone: bool,
    /// While set: which different numbers and texts the program compares with each other.
    pub notes: Option<Notes>,
}

/// Two different values that the program compared, or could have been called with, and the ways that
/// depend on the outcome, if that is known.
#[derive(Clone)]
pub struct Note {
    pub is: Val,
    pub other: Val,
    pub ways: (u32, u32),
}

/// A few of them for each place in the program, in the order in which the places first ran.
#[derive(Default)]
pub struct Notes {
    places: HashMap<(usize, usize), usize>,
    seen: Vec<(usize, Vec<Note>)>,
    /// What each function has been called with in examples and in good runs.
    calls: Rc<Vec<Vec<Vec<Val>>>>,
}

impl Notes {
    pub fn new(calls: Rc<Vec<Vec<Vec<Val>>>>) -> Notes {
        Notes { calls, ..Notes::default() }
    }
    fn add(&mut self, place: (usize, usize), ways: (u32, u32), a: &Val, b: &Val) {
        let plain = match (a, b) {
            (Val::Int(x), Val::Int(y)) => x != y,
            (Val::Str(x), Val::Str(y)) => x != y && x.len().max(y.len()) < 40,
            _ => false,
        };
        if !plain {
            return;
        }
        let at = *self.places.entry(place).or_insert(self.seen.len());
        if at == self.seen.len() {
            self.seen.push((0, vec![]));
        }
        let (n, notes) = &mut self.seen[at];
        *n += 1;
        let note = || Note { is: a.clone(), other: b.clone(), ways };
        if notes.len() < 8 {
            notes.push(note());
        } else if *n % 5 == 0 {
            notes[*n / 5 % 8] = note();
        }
    }
    fn compared(&mut self, e: &HExpr, a: &Val, b: &Val) {
        self.add((e as *const HExpr as usize, 0), e.seen.map_or((0, 0), |s| (s, s + 2)), a, b);
    }
    /// What a search in a list or among keys could have found.
    fn sought(&mut self, e: &HExpr, x: &Val, all: &Val) {
        match all {
            Val::Map(m) => m.iter().take(8).for_each(|(k, _)| self.compared(e, x, &k.val())),
            Val::Arr(v) => v.iter().take(8).for_each(|y| self.compared(e, x, y)),
            _ => {}
        }
    }
    fn matched<'a>(&mut self, v: &Val, arms: impl Iterator<Item = &'a Vec<HPat>>, way: u32) {
        for (i, ps) in arms.enumerate() {
            let w = way + i as u32;
            for p in ps {
                let to = match p {
                    HPat::Int(i) => Val::Int(*i),
                    HPat::Str(s) => Val::Str(s.clone()),
                    _ => continue,
                };
                self.add((p as *const HPat as usize, 0), (w, w + 1), v, &to);
            }
        }
    }
    fn called(&mut self, f: usize, h: &HFn, args: &[Val]) {
        let calls = self.calls.clone();
        for good in calls.get(f).into_iter().flatten() {
            args.iter().zip(good).enumerate().for_each(|(i, (x, y))| self.add((f, 1 + i), h.br, x, y));
        }
    }
    pub fn all(self) -> Vec<Note> {
        self.seen.into_iter().flat_map(|x| x.1).collect()
    }
}

pub const DEPTH: usize = 100_000;

macro_rules! trap {
    ($s:expr, $k:expr, $l:expr, $($a:tt)*) => { return Err($s.trap($k, $l, format!($($a)*))) };
}

/// The place in a value that these fields lead to.
fn dig<'v>(mut v: &'v mut Val, at: &[usize]) -> &'v mut Val {
    for &i in at {
        v = match v {
            Val::Struct(f) => &mut Rc::make_mut(f)[i],
            _ => unreachable!(),
        };
    }
    v
}

/// What it takes to go back to an earlier state of a part that is not copied.
enum Part {
    Len(usize),
    Map(Kept),
}

/// What an `attempt` keeps of a variable. Some parts are left out: then they are not shared, so
/// not copied when they change.
fn set_aside(v: &Val, parts: &[Vec<usize>]) -> (Val, Vec<Part>) {
    let part = |at: &Vec<usize>| {
        let (mut v, mut shared) = (v, false);
        for &i in at {
            let Val::Struct(f) = v else { unreachable!() };
            shared |= Rc::strong_count(f) > 1;
            v = &f[i];
        }
        match v {
            Val::Arr(a) => Part::Len(a.len()),
            Val::Str(s) => Part::Len(s.len()),
            Val::Map(m) => Part::Map(Kept::new(m, shared)),
            _ => unreachable!(),
        }
    };
    let kept = parts.iter().map(part).collect();
    if parts.first().is_some_and(|g| g.is_empty()) {
        return (Val::Unit, kept);
    }
    let mut v = v.clone();
    parts.iter().for_each(|at| *dig(&mut v, at) = Val::Unit);
    (v, kept)
}

fn put_back(v: &mut Val, parts: &[Vec<usize>], (mut old, kept): (Val, Vec<Part>)) {
    for (at, k) in parts.iter().zip(kept) {
        let mut x = std::mem::replace(dig(v, at), Val::Unit);
        match (&mut x, k) {
            (Val::Arr(a), Part::Len(n)) if a.len() > n => Rc::make_mut(a).truncate(n),
            (Val::Str(s), Part::Len(n)) if s.len() > n => Rc::make_mut(s).truncate(n),
            (Val::Map(m), Part::Map(k)) => k.end(m, true),
            _ => {}
        }
        *dig(&mut old, at) = x;
    }
    *v = old;
}

/// A copy that shares nothing. A shared one would change what happens, as then every change copies.
#[cfg(debug_assertions)]
fn deep(v: &Val) -> Val {
    let all = |v: &[Val]| Rc::new(v.iter().map(deep).collect::<Vec<_>>());
    match v {
        Val::Str(s) => Val::Str(Rc::new(Text::clone(s))),
        Val::Arr(a) => Val::Arr(all(a)),
        Val::Struct(a) => Val::Struct(all(a)),
        Val::Enum(t, a) => Val::Enum(*t, a.as_ref().map(|a| all(a))),
        Val::Some(a) => Val::some(deep(a)),
        Val::Map(m) => {
            let mut n = OMap::default();
            m.iter().for_each(|(k, v)| n.insert(k.clone(), deep(v)));
            Val::Map(Rc::new(n))
        }
        v => v.clone(),
    }
}

/// The same value, also in the order of its maps.
#[cfg(debug_assertions)]
fn same(a: &Val, b: &Val) -> bool {
    let all = |a: &[Val], b: &[Val]| a.len() == b.len() && a.iter().zip(b).all(|(a, b)| same(a, b));
    match (a, b) {
        (Val::Map(a), Val::Map(b)) => a.sound() && a.len() == b.len() && a.iter().zip(b.iter()).all(|(a, b)| a.0 == b.0 && same(a.1, b.1)),
        (Val::Arr(a), Val::Arr(b)) | (Val::Struct(a), Val::Struct(b)) => all(a, b),
        (Val::Enum(t, Some(a)), Val::Enum(u, Some(b))) => t == u && all(a, b),
        (Val::Some(a), Val::Some(b)) => same(a, b),
        _ => a.eq_by(b, &|x, y| x.to_bits() == y.to_bits()),
    }
}

/// The attempt has succeeded.
fn let_go(v: &mut Val, parts: &[Vec<usize>], kept: Vec<Part>) {
    for (at, k) in parts.iter().zip(kept) {
        if let Part::Map(k) = k {
            if let Val::Map(m) = dig(v, at) {
                k.end(m, false);
            }
        }
    }
}

impl<'p> Vm<'p> {
    pub fn new(p: &'p Prog, world: Box<dyn World + 'p>) -> Vm<'p> {
        Vm {
            p,
            stack: vec![],
            base: 0,
            steps: 0,
            limit: u64::MAX,
            max_depth: DEPTH,
            frames: vec![],
            cov: vec![],
            covering: false,
            rivals: vec![],
            ran: vec![],
            world,
            tx: vec![],
            unread: vec![],
            contracts: true,
            capture: false,
            watch: 0,
            watched: vec![],
            gone: false,
            notes: None,
        }
    }

    pub fn reset(&mut self) {
        self.stack.clear();
        OMap::forget();
        self.base = 0;
        self.frames.clear();
        self.tx.clear();
        self.unread.clear();
        self.steps = 0;
    }

    fn locals(&self) -> Vec<(String, String)> {
        let Some(&f) = self.frames.last() else { return vec![] };
        let f = &self.p.fns[f];
        let mut out: Vec<(String, String)> = vec![];
        for (i, s) in f.slots.iter().enumerate() {
            let v = match self.stack.get(self.base + i) {
                Some(Val::Unit) | None => continue,
                Some(v) => v,
            };
            if s.name == "_" || s.name == "result" || s.name.starts_with("old(") {
                continue;
            }
            let mut t = lit(self.p, &s.ty, v);
            if t.len() > 200 {
                let mut c = 200;
                while !t.is_char_boundary(c) {
                    c -= 1;
                }
                t.truncate(c);
                t.push_str(" ...");
            }
            out.retain(|x| x.0 != s.name);
            out.push((s.name.clone(), t));
        }
        out
    }

    fn trap(&self, kind: &'static str, line: u32, msg: String) -> Box<Stop> {
        let mut stack = vec![];
        let mut locals = vec![];
        if self.capture {
            stack = self.frames.iter().rev().take(8).copied().collect();
            locals = self.locals();
        }
        Box::new(Stop::Trap(Trap { kind, msg, line, func: self.frames.last().copied().unwrap_or(0), stack, locals }))
    }

    #[inline]
    fn cover(&mut self, b: u32) {
        if self.covering {
            self.cov[b as usize] = true;
        }
    }

    /// A condition or a clause of one, noting how it turned out.
    #[inline]
    fn truth(&mut self, e: &'p HExpr) -> R<bool> {
        let v = self.eval(e)?.bool();
        if let Some(s) = e.seen {
            self.cover(s + !v as u32);
        }
        Ok(v)
    }

    pub fn literal_call(&self, f: usize, args: &[Val]) -> String {
        let h = &self.p.fns[f];
        let a: Vec<String> = args.iter().zip(&h.params).map(|(v, p)| lit(self.p, &p.ty, v)).collect();
        format!("{}({})", h.name, a.join(", "))
    }

    /// Call from outside. Returns the result and the final values of `mut` parameters.
    pub fn enter(&mut self, f: usize, args: Vec<Val>) -> (R<Val>, Vec<Val>) {
        let nb = self.stack.len();
        self.stack.extend(args);
        let mut muts = vec![];
        let r = self.call(f, nb, 0, Some(&mut muts));
        (r, muts)
    }

    /// Does `f`'s precondition accept these arguments? `None`: evaluating it went wrong.
    pub fn admits(&mut self, f: usize, args: &[Val]) -> Option<bool> {
        let p = self.p;
        if p.fns[f].pre.is_empty() {
            return Some(true);
        }
        let nb = self.stack.len();
        let ob = self.base;
        self.stack.extend(args.iter().cloned());
        self.stack.resize(nb + p.fns[f].slots.len(), Val::Unit);
        self.base = nb;
        self.frames.push(f);
        let mut ok = Some(true);
        for (e, _) in &p.fns[f].pre {
            match self.promise(e) {
                Ok(true) => {}
                Ok(_) => ok = Some(false),
                Err(_) => ok = None,
            }
            if ok != Some(true) {
                break;
            }
        }
        self.frames.pop();
        self.base = ob;
        self.stack.truncate(nb);
        ok
    }

    pub fn example(&mut self, f: usize, x: &'p HEx) -> R<bool> {
        let nb = self.stack.len();
        self.stack.resize(nb + self.p.fns[f].slots.len(), Val::Unit);
        self.base = nb;
        self.frames.push(f);
        let r = (|| {
            self.block(&x.setup)?;
            self.eval(&x.cond)
        })();
        self.frames.pop();
        self.base = 0;
        self.stack.truncate(nb);
        match r {
            Err(e) if x.fails && matches!(*e, Stop::Fail(_)) => Ok(true),
            Err(e) => Err(e),
            Ok(v) => Ok(!x.fails && v.bool()),
        }
    }

    /// Value of an example's expression, for reporting.
    pub fn example_value(&mut self, f: usize, e: &'p HExpr) -> R<Val> {
        self.limit = 200_000_000;
        self.stack.resize(self.p.fns[f].slots.len(), Val::Unit);
        self.frames.push(f);
        self.eval(e)
    }

    /// Arguments are already on the stack at `nb`.
    fn call(&mut self, f: usize, nb: usize, line: u32, muts: Option<&mut Vec<Val>>) -> R<Val> {
        let h = &self.p.fns[f];
        if self.frames.len() >= self.max_depth {
            let e = self.trap("depth", line, format!("recursion deeper than {} calls", self.max_depth));
            self.stack.truncate(nb);
            return Err(e);
        }
        if self.watch > 0 {
            self.watched.resize_with(self.p.fns.len(), Vec::new);
            if self.watched[f].len() < self.watch {
                self.watched[f].push(self.stack[nb..].to_vec());
            }
        }
        if let Some(n) = &mut self.notes {
            n.called(f, h, &self.stack[nb..]);
        }
        self.stack.resize(nb + h.slots.len(), Val::Unit);
        let ob = std::mem::replace(&mut self.base, nb);
        self.frames.push(f);
        let r = self.body(h, nb, line);
        if let Some(m) = muts {
            for (i, p) in h.params.iter().enumerate() {
                if p.mutable {
                    m.push(std::mem::take(&mut self.stack[nb + i]));
                }
            }
        }
        self.frames.pop();
        self.base = ob;
        self.stack.truncate(nb);
        r
    }

    /// Does this part of a contract hold? It counts as kept if it is about something that is gone.
    fn promise(&mut self, e: &'p HExpr) -> R<bool> {
        match self.eval(e) {
            Err(e) if matches!(*e, Stop::Gone) => Ok(true),
            v => Ok(v?.bool()),
        }
    }

    /// To be called where the program looks into a value as a whole.
    fn whole(&self, v: &Val) -> R<()> {
        fn hollow(v: &Val) -> bool {
            match v {
                Val::Unit => true,
                Val::Arr(x) | Val::Struct(x) | Val::Enum(_, Some(x)) => x.iter().any(hollow),
                Val::Map(m) => m.iter().any(|(_, x)| hollow(x)),
                Val::Some(x) => hollow(x),
                _ => false,
            }
        }
        if self.gone && hollow(v) {
            return Err(Box::new(Stop::Gone));
        }
        Ok(())
    }

    fn body(&mut self, h: &'p HFn, nb: usize, line: u32) -> R<Val> {
        let checked = self.contracts && (!h.pre.is_empty() || !h.post.is_empty() || h.cost.is_some());
        let mut bound = None;
        if checked {
            // Contracts are free: they never count toward steps.
            let s0 = self.steps;
            for (e, t) in &h.pre {
                if !self.promise(e)? {
                    let args: Vec<Val> = self.stack[nb..nb + h.params.len()].to_vec();
                    let c = self.literal_call(*self.frames.last().unwrap(), &args);
                    // Blame the caller.
                    let me = self.frames.pop().unwrap();
                    let line = if line == 0 { h.line } else { line };
                    let e = self.trap("pre", line, format!("{} breaks `pre {}`", c, t));
                    self.frames.push(me);
                    return Err(e);
                }
            }
            if let Some((e, _)) = &h.cost {
                bound = match self.eval(e) {
                    Err(e) if matches!(*e, Stop::Gone) => None,
                    b => Some(b?.int()),
                };
            }
            for (i, p) in h.params.iter().enumerate() {
                if let Some(o) = p.old {
                    self.stack[nb + o] = self.stack[nb + i].clone();
                }
            }
            self.steps = s0;
        }
        let start = self.steps;
        let r = match self.block(&h.body)? {
            Flow::Return(v) => v,
            _ => Val::Unit,
        };
        if checked {
            let s1 = self.steps;
            if let (Some(b), Some((_, t))) = (bound, &h.cost) {
                let used = (s1 - start) as i64;
                if used > b {
                    trap!(self, "cost", h.line, "{} used {} steps, `cost {}` allows {}", h.name, used, t, b);
                }
            }
            if !h.post.is_empty() {
                self.stack[nb + h.result] = r.clone();
                for (e, t) in &h.post {
                    if !self.promise(e)? {
                        let v = lit(self.p, &h.ret, &r);
                        trap!(self, "post", h.line, "{} returned {}, which breaks `post {}`", h.name, v, t);
                    }
                }
                self.stack[nb + h.result] = Val::Unit;
            }
            self.steps = s1;
        }
        Ok(r)
    }

    #[inline]
    fn tick(&mut self, n: u64) -> R<()> {
        self.steps += n;
        if self.steps > self.limit {
            return Err(Box::new(Stop::Limit));
        }
        Ok(())
    }

    fn block(&mut self, b: &'p [HStmt]) -> R<Flow> {
        for s in b {
            match self.stmt(s)? {
                Flow::Next => {}
                f => return Ok(f),
            }
        }
        Ok(Flow::Next)
    }

    fn stmt(&mut self, s: &'p HStmt) -> R<Flow> {
        self.tick(1)?;
        if self.covering {
            for (file, ran) in &mut self.ran {
                if s.line >> LINE_BITS == *file {
                    if let Some(r) = ran.get_mut((s.line & ((1 << LINE_BITS) - 1)) as usize) {
                        *r = true;
                    }
                }
            }
        }
        match &s.k {
            HS::Let(slot, e) => {
                let v = self.eval(e)?;
                let b = self.base;
                self.stack[b + slot] = v;
            }
            HS::Expr(e) => {
                self.eval(e)?;
            }
            HS::Assign(p, e) => {
                let v = self.eval(e)?;
                if p.path.is_empty() {
                    let b = self.base;
                    OMap::leave(&std::mem::replace(&mut self.stack[b + p.root], v));
                } else {
                    let ix = self.path(p)?;
                    // Assigning to a missing map key inserts it.
                    if let Some(Ix::Key(k)) = ix.last() {
                        match self.walk(p, &ix[..ix.len() - 1])? {
                            Val::Map(m) => OMap::own(m).insert(k.clone(), v),
                            Val::Unit => {}
                            _ => unreachable!(),
                        }
                    } else {
                        OMap::leave(&std::mem::replace(self.walk(p, &ix)?, v));
                    }
                }
            }
            HS::Append(p, e) => {
                let v = self.eval(e)?;
                let ix = self.path(p)?;
                let t = self.walk(p, &ix)?;
                let n = match (t, v) {
                    (Val::Str(a), Val::Str(b)) => {
                        Rc::make_mut(a).append(&b);
                        b.len() / 8
                    }
                    (Val::Arr(a), Val::Arr(b)) => {
                        Rc::make_mut(a).extend_from_slice(&b);
                        b.len()
                    }
                    (Val::Unit, _) => 0,
                    _ => unreachable!(),
                };
                self.tick(n as u64)?;
            }
            HS::OpAssign(p, op, e) => {
                let v = self.eval(e)?;
                let ix = self.path(p)?;
                let cur = self.walk(p, &ix)?.clone();
                if let Val::Unit = cur {
                    return if matches!(op, BinOp::Div | BinOp::Rem) { Err(Box::new(Stop::Gone)) } else { Ok(Flow::Next) };
                }
                let n = self.arith(*op, &cur, &v, s.line)?;
                *self.walk(p, &ix)? = n;
            }
            HS::If(c, a, b) => return if self.truth(c)? { self.block(a) } else { self.block(b) },
            HS::While(c, b) => {
                while self.truth(c)? {
                    self.tick(1)?;
                    match self.block(b)? {
                        Flow::Break => break,
                        f @ Flow::Return(_) => return Ok(f),
                        _ => {}
                    }
                }
            }
            HS::ForRange(v, l, h, b, br) => {
                let (l, h) = (self.eval(l)?.int(), self.eval(h)?.int());
                for i in l..h {
                    self.cover(*br);
                    self.tick(1)?;
                    let bs = self.base;
                    self.stack[bs + v] = Val::Int(i);
                    match self.block(b)? {
                        Flow::Break => break,
                        f @ Flow::Return(_) => return Ok(f),
                        _ => {}
                    }
                }
            }
            HS::ForArr(v, e, b, br) => {
                let a = self.eval(e)?;
                let a = a.items().clone();
                for x in a.iter() {
                    self.cover(*br);
                    self.tick(1)?;
                    let bs = self.base;
                    self.stack[bs + v] = x.clone();
                    match self.block(b)? {
                        Flow::Break => break,
                        f @ Flow::Return(_) => return Ok(f),
                        _ => {}
                    }
                }
            }
            HS::ForMap(k, v, e, b, br) => {
                let Val::Map(m) = self.eval(e)? else { unreachable!() };
                for (x, y) in m.iter() {
                    self.cover(*br);
                    self.tick(1)?;
                    let bs = self.base;
                    self.stack[bs + k] = x.val();
                    self.stack[bs + v] = y.clone();
                    match self.block(b)? {
                        Flow::Break => break,
                        f @ Flow::Return(_) => return Ok(f),
                        _ => {}
                    }
                }
            }
            HS::Match(e, arms, br) => {
                let v = self.eval(e)?;
                if let Some(n) = &mut self.notes {
                    n.matched(&v, arms.iter().map(|a| &a.0), *br);
                }
                for (i, (ps, b)) in arms.iter().enumerate() {
                    if ps.iter().any(|p| self.pat(p, &v)) {
                        self.cover(*br + i as u32);
                        return self.block(b);
                    }
                }
            }
            HS::Return(e) => {
                return Ok(Flow::Return(match e {
                    Some(e) => self.eval(e)?,
                    None => Val::Unit,
                }))
            }
            HS::Break => return Ok(Flow::Break),
            HS::Continue => return Ok(Flow::Continue),
            HS::Fail(e) => {
                let v = self.eval(e)?;
                return Err(Box::new(Stop::Fail(v.text().clone())));
            }
            HS::Assert(e, t) => {
                if !self.eval(e)?.bool() {
                    trap!(self, "assert", s.line, "assert {}", t);
                }
            }
            HS::Attempt { body, err, els, keep, br, .. } => {
                let bs = self.base;
                // What is gone has no parts.
                let whole = self.gone;
                let parts = |k: &'p crate::undo::Keep| if whole { &[][..] } else { &k.parts[..] };
                let kept: Vec<_> = keep.iter().map(|k| set_aside(&self.stack[bs + k.slot], parts(k))).collect();
                #[cfg(debug_assertions)]
                let was: Vec<Val> = keep.iter().map(|k| deep(&self.stack[bs + k.slot])).collect();
                let depth = self.tx.len();
                self.tx.push(Tx::default());
                let r = self.block(body);
                let r = match r {
                    Ok(f) => match self.commit()? {
                        None => {
                            keep.iter().zip(kept).for_each(|(k, v)| let_go(&mut self.stack[bs + k.slot], parts(k), v.1));
                            return Ok(f);
                        }
                        Some(m) => Rc::new(Text::from(m.into_bytes())),
                    },
                    Err(e) => match *e {
                        Stop::Fail(m) => {
                            debug_assert_eq!(self.tx.len(), depth + 1);
                            let t = self.tx.pop().unwrap();
                            self.unread.extend(t.lines.into_iter().rev());
                            m
                        }
                        e => return Err(Box::new(e)),
                    },
                };
                self.cover(*br);
                for (k, v) in keep.iter().zip(kept) {
                    put_back(&mut self.stack[bs + k.slot], parts(k), v);
                }
                #[cfg(debug_assertions)]
                keep.iter().zip(was).for_each(|(k, v)| assert!(same(&self.stack[bs + k.slot], &v), "not put back"));
                if let Some(s) = err {
                    self.stack[bs + s] = Val::Str(r);
                }
                return self.block(els);
            }
        }
        Ok(Flow::Next)
    }

    fn pat(&mut self, p: &HPat, v: &Val) -> bool {
        let b = self.base;
        match (p, v) {
            (HPat::Wild, _) => true,
            (HPat::Variant(t, bs), Val::Enum(u, xs)) => {
                if *t as u32 != *u {
                    return false;
                }
                if let Some(xs) = xs {
                    for (s, x) in bs.iter().zip(xs.iter()) {
                        if let Some(s) = s {
                            self.stack[b + s] = x.clone();
                        }
                    }
                }
                true
            }
            (HPat::Some(s), Val::Some(x)) => {
                if let Some(s) = s {
                    self.stack[b + s] = (**x).clone();
                }
                true
            }
            (HPat::None, Val::None) => true,
            (HPat::Int(a), Val::Int(b)) => a == b,
            (HPat::Bool(a), Val::Bool(b)) => a == b,
            (HPat::Str(a), Val::Str(b)) => a == b,
            _ => false,
        }
    }

    /// Evaluate the indices of a place, left to right.
    fn path(&mut self, p: &'p HPlace) -> R<Vec<Ix>> {
        let mut out = Vec::with_capacity(p.path.len());
        for (x, _) in &p.path {
            out.push(match x {
                HProj::Field(i) => Ix::At(*i as i64),
                HProj::Index(e) => Ix::At(self.eval(e)?.int()),
                HProj::Key(e) => Ix::Key(Key::of(&self.eval(e)?)),
            });
        }
        Ok(out)
    }

    fn walk(&mut self, p: &HPlace, ix: &[Ix]) -> R<&mut Val> {
        let mut bad = None;
        let mut copied = 0u64;
        let base = self.base;
        let mut cur: *mut Val = &mut self.stack[base + p.root];
        for i in ix {
            // SAFETY: `cur` always points into `self.stack` or into a value uniquely
            // owned through it, and nothing else touches the stack during this loop.
            let v = unsafe { &mut *cur };
            cur = match (v, i) {
                (Val::Arr(a), Ix::At(i)) | (Val::Struct(a), Ix::At(i)) => {
                    let n = a.len();
                    if *i < 0 || *i as usize >= n {
                        bad = Some(("index", format!("index {}, length {}", i, n)));
                        break;
                    }
                    if Rc::strong_count(a) > 1 {
                        copied += n as u64;
                    }
                    &mut Rc::make_mut(a)[*i as usize]
                }
                (Val::Map(m), Ix::Key(k)) => match OMap::own(m).get_mut(k) {
                    Some(v) => v,
                    None => {
                        let mut o = vec![];
                        literal(self.p, &Ty::Err, &k.val(), &mut o);
                        bad = Some(("key", format!("key {} is not in the map; use `m[k] = (get(m, k) ?? init) + ...`", String::from_utf8_lossy(&o))));
                        break;
                    }
                },
                (Val::Unit, _) => return Err(Box::new(Stop::Gone)),
                _ => unreachable!(),
            };
        }
        if let Some((k, m)) = bad {
            return Err(self.trap(k, p.line, m));
        }
        self.tick(copied)?;
        Ok(unsafe { &mut *cur })
    }

    fn arith(&mut self, op: BinOp, a: &Val, b: &Val, line: u32) -> R<Val> {
        use BinOp::*;
        Ok(match (a, b) {
            (Val::Int(a), Val::Int(b)) => {
                let (a, b) = (*a, *b);
                let r = match op {
                    Add => a.checked_add(b),
                    Sub => a.checked_sub(b),
                    Mul => a.checked_mul(b),
                    Div | Rem => {
                        if b == 0 {
                            trap!(self, "div_zero", line, "{} {} 0", a, op.text());
                        }
                        if op == Div {
                            a.checked_div(b)
                        } else {
                            Some(a.wrapping_rem(b))
                        }
                    }
                    BitAnd => Some(a & b),
                    BitOr => Some(a | b),
                    BitXor => Some(a ^ b),
                    Shl | Shr => {
                        if !(0..64).contains(&b) {
                            trap!(self, "range", line, "shift by {}", b);
                        }
                        Some(if op == Shl { a << b } else { a >> b })
                    }
                    Eq => return Ok(Val::Bool(a == b)),
                    Ne => return Ok(Val::Bool(a != b)),
                    Lt => return Ok(Val::Bool(a < b)),
                    Le => return Ok(Val::Bool(a <= b)),
                    Gt => return Ok(Val::Bool(a > b)),
                    Ge => return Ok(Val::Bool(a >= b)),
                    _ => unreachable!(),
                };
                match r {
                    Some(r) => Val::Int(r),
                    None => trap!(self, "overflow", line, "{} {} {} does not fit in int", a, op.text(), b),
                }
            }
            (Val::Float(a), Val::Float(b)) => match op {
                Add => Val::Float(a + b),
                Sub => Val::Float(a - b),
                Mul => Val::Float(a * b),
                Div => Val::Float(a / b),
                Rem => Val::Float(a % b),
                Eq => Val::Bool(a == b),
                Ne => Val::Bool(a != b),
                Lt => Val::Bool(a < b),
                Le => Val::Bool(a <= b),
                Gt => Val::Bool(a > b),
                Ge => Val::Bool(a >= b),
                _ => unreachable!(),
            },
            (Val::Str(a), Val::Str(b)) => {
                self.tick(a.len().min(b.len()) as u64 / 8)?;
                match op {
                    Add => {
                        let mut s = Vec::with_capacity(a.len() + b.len());
                        s.extend_from_slice(a);
                        s.extend_from_slice(b);
                        self.tick(s.len() as u64 / 8)?;
                        Val::str(s)
                    }
                    Eq => Val::Bool(a == b),
                    Ne => Val::Bool(a != b),
                    Lt => Val::Bool(a < b),
                    Le => Val::Bool(a <= b),
                    Gt => Val::Bool(a > b),
                    Ge => Val::Bool(a >= b),
                    _ => unreachable!(),
                }
            }
            (Val::Arr(a), Val::Arr(b)) if op == Add => {
                self.tick((a.len() + b.len()) as u64)?;
                Val::arr(a.iter().chain(b.iter()).cloned().collect())
            }
            _ => {
                if let Val::Arr(a) = a {
                    self.tick(a.len() as u64)?;
                }
                self.whole(a)?;
                self.whole(b)?;
                Val::Bool(a.same(b) == (op == Eq))
            }
        })
    }

    fn eval(&mut self, e: &'p HExpr) -> R<Val> {
        self.tick(1)?;
        Ok(match &e.k {
            HK::Int(i) => Val::Int(*i),
            HK::Float(i) => Val::Float(*i),
            HK::Bool(i) => Val::Bool(*i),
            HK::Str(i) => Val::Str(i.clone()),
            HK::NoneV => Val::None,
            HK::Some(x) => Val::some(self.eval(x)?),
            HK::Local(s) => match &self.stack[self.base + s] {
                Val::Unit => return Err(Box::new(Stop::Gone)),
                v => v.clone(),
            },
            HK::Hole(h) => {
                let l = if self.capture { self.locals() } else { vec![] };
                return Err(Box::new(Stop::Hole(*h, l)));
            }
            HK::Bin(op, a, b) => {
                let a = self.eval(a)?;
                let b = self.eval(b)?;
                if let Some(n) = self.notes.as_mut().filter(|_| op.is_cmp()) {
                    n.compared(e, &a, &b);
                }
                let v = self.arith(*op, &a, &b, e.line)?;
                if let Some(s) = e.seen {
                    self.cover(s + !v.bool() as u32);
                    let steps = self.steps;
                    for i in 0..self.rivals.len() {
                        let r = &self.rivals[i];
                        if r.of == s && !r.told {
                            let (op, x, y) = (r.op, r.sides[0].clone().unwrap_or(a.clone()), r.sides[1].clone().unwrap_or(b.clone()));
                            self.rivals[i].told = self.arith(op, &x, &y, e.line)?.bool() != v.bool();
                        }
                    }
                    self.steps = steps;
                }
                return Ok(v);
            }
            HK::And(a, b) => Val::Bool(self.truth(a)? && self.truth(b)?),
            HK::Or(a, b) => Val::Bool(self.truth(a)? || self.truth(b)?),
            HK::Coalesce(a, b, br) => match self.eval(a)? {
                Val::Some(v) => (*v).clone(),
                _ => {
                    self.cover(*br);
                    self.eval(b)?
                }
            },
            HK::Not(a) => Val::Bool(!self.truth(a)?),
            HK::BitNot(a) => Val::Int(!self.eval(a)?.int()),
            HK::Neg(a) => match self.eval(a)? {
                Val::Int(i) => match i.checked_neg() {
                    Some(i) => Val::Int(i),
                    None => trap!(self, "overflow", e.line, "-({}) does not fit in int", i),
                },
                v => Val::Float(-v.float()),
            },
            HK::Call(f, args) => return self.call_expr(*f, args, e.line),
            HK::Builtin(b, args) => return self.builtin(*b, args, e),
            HK::Index(a, i) => {
                let a = self.eval(a)?;
                let i = self.eval(i)?.int();
                let a = a.items();
                match a.get(i as usize) {
                    Some(v) if i >= 0 => v.clone(),
                    _ => trap!(self, "index", e.line, "index {}, length {}", i, a.len()),
                }
            }
            HK::Key(a, i) => {
                let a = self.eval(a)?;
                let i = self.eval(i)?;
                if let Some(n) = &mut self.notes {
                    n.sought(e, &i, &a);
                }
                let Val::Map(m) = &a else { unreachable!() };
                match m.get(&Key::of(&i)) {
                    Some(v) => v.clone(),
                    None => {
                        let k = lit(self.p, &Ty::Err, &i);
                        trap!(self, "key", e.line, "key {} is not in the map; get(m, k) returns an optional", k)
                    }
                }
            }
            HK::Field(a, i) => match &self.eval(a)?.items()[*i] {
                Val::Unit => return Err(Box::new(Stop::Gone)),
                v => v.clone(),
            },
            HK::Arr(xs) => {
                let mut v = Vec::with_capacity(xs.len());
                for x in xs {
                    v.push(self.eval(x)?);
                }
                Val::arr(v)
            }
            HK::Map(xs) => {
                let mut m = OMap::default();
                for (k, v) in xs {
                    let k = self.eval(k)?;
                    let v = self.eval(v)?;
                    m.insert(Key::of(&k), v);
                }
                Val::Map(Rc::new(m))
            }
            HK::Struct(_, xs) => {
                let mut v = Vec::with_capacity(xs.len());
                for x in xs {
                    v.push(self.eval(x)?);
                }
                Val::Struct(Rc::new(v))
            }
            HK::Variant(_, t, xs) => {
                if xs.is_empty() {
                    return Ok(Val::Enum(*t as u32, None));
                }
                let mut v = Vec::with_capacity(xs.len());
                for x in xs {
                    v.push(self.eval(x)?);
                }
                Val::Enum(*t as u32, Some(Rc::new(v)))
            }
            HK::If(c, a, b) => {
                if self.truth(c)? {
                    self.eval(a)?
                } else {
                    self.eval(b)?
                }
            }
            HK::Match(x, arms, br) => {
                let v = self.eval(x)?;
                if let Some(n) = &mut self.notes {
                    n.matched(&v, arms.iter().map(|a| &a.0), *br);
                }
                for (i, (ps, b)) in arms.iter().enumerate() {
                    if ps.iter().any(|p| self.pat(p, &v)) {
                        self.cover(*br + i as u32);
                        return self.eval(b);
                    }
                }
                unreachable!("match is exhaustive")
            }
            HK::Concat(xs) => {
                let mut o = vec![];
                for x in xs {
                    let v = self.eval(x)?;
                    self.whole(&v)?;
                    display(self.p, &x.ty, &v, &mut o);
                }
                self.tick(o.len() as u64 / 8)?;
                Val::str(o)
            }
        })
    }

    fn call_expr(&mut self, f: usize, args: &'p [HArg], line: u32) -> R<Val> {
        let nb = self.stack.len();
        // Temporaries sit above the current frame until the call takes them over.
        let mut places: Vec<(&'p HPlace, Vec<Ix>)> = vec![];
        for a in args {
            let v = match a {
                HArg::Val(e) => self.eval(e),
                HArg::Mut(p) => self.path(p).and_then(|ix| {
                    // Move the value out so that the callee holds the only reference.
                    let v = std::mem::take(self.walk(p, &ix)?);
                    places.push((p, ix));
                    Ok(v)
                }),
                HArg::Fun(_) => unreachable!(),
            };
            match v {
                Ok(v) => self.stack.push(v),
                Err(e) => {
                    // The call doesn't happen: what was moved out for it goes back.
                    let mut places = places.into_iter();
                    for (i, a) in (nb..self.stack.len()).zip(args) {
                        if let HArg::Mut(_) = a {
                            let v = std::mem::take(&mut self.stack[i]);
                            let (p, ix) = places.next().unwrap();
                            *self.walk(p, &ix)? = v;
                        }
                    }
                    self.stack.truncate(nb);
                    return Err(e);
                }
            }
        }
        if places.is_empty() {
            return self.call(f, nb, line, None);
        }
        let mut out = vec![];
        let r = self.call(f, nb, line, Some(&mut out));
        for ((p, ix), v) in places.into_iter().zip(out) {
            *self.walk(p, &ix)? = v;
        }
        r
    }

    fn builtin(&mut self, b: B, args: &'p [HArg], e: &'p HExpr) -> R<Val> {
        use B::*;
        let line = e.line;
        // Builtins that modify their first argument.
        if let Some(HArg::Mut(p)) = args.first() {
            let mut rest = vec![];
            for a in &args[1..] {
                if let HArg::Val(e) = a {
                    rest.push(self.eval(e)?);
                }
            }
            let ix = self.path(p)?;
            if self.gone && matches!(self.walk(p, &ix)?, Val::Unit) {
                return if matches!(b, Push | Remove) { Ok(Val::Unit) } else { Err(Box::new(Stop::Gone)) };
            }
            if let SortBy = b {
                let HArg::Fun(f) = args[1] else { unreachable!() };
                let items = match std::mem::take(self.walk(p, &ix)?) {
                    Val::Arr(a) => Rc::unwrap_or_clone(a),
                    _ => unreachable!(),
                };
                let mut keyed = Vec::with_capacity(items.len());
                for x in items {
                    let nb = self.stack.len();
                    self.stack.push(x.clone());
                    keyed.push((self.call(f, nb, line, None)?, x));
                }
                self.tick(sort_steps(keyed.len()))?;
                keyed.sort_by(|a, b| order(&a.0, &b.0));
                *self.walk(p, &ix)? = Val::arr(keyed.into_iter().map(|x| x.1).collect());
                return Ok(Val::Unit);
            }
            let t = self.walk(p, &ix)?;
            if let (Remove, Val::Map(m)) = (b, &mut *t) {
                OMap::own(m).remove(&Key::of(&rest[0]));
                self.tick(4)?;
                return Ok(Val::Unit);
            }
            let Val::Arr(a) = t else { unreachable!() };
            let n = a.len();
            let copy = if Rc::strong_count(a) > 1 { n as u64 } else { 0 };
            let a = Rc::make_mut(a);
            let mut cost = 1 + copy;
            let bad = |i: i64, hi: usize| i < 0 || i as usize >= hi;
            let mut oob = None;
            let r = match b {
                Push => {
                    a.push(rest.pop().unwrap());
                    Val::Unit
                }
                Pop => Val::opt(a.pop()),
                Insert => {
                    let i = rest[0].int();
                    if bad(i, n + 1) {
                        oob = Some(i);
                    } else {
                        cost += (n - i as usize) as u64 / 4;
                        a.insert(i as usize, rest.pop().unwrap());
                    }
                    Val::Unit
                }
                RemoveAt => {
                    let i = rest[0].int();
                    if bad(i, n) {
                        oob = Some(i);
                        Val::Unit
                    } else {
                        cost += (n - i as usize) as u64 / 4;
                        a.remove(i as usize)
                    }
                }
                Swap => {
                    let (i, j) = (rest[0].int(), rest[1].int());
                    if bad(i, n) {
                        oob = Some(i);
                    } else if bad(j, n) {
                        oob = Some(j);
                    } else {
                        a.swap(i as usize, j as usize);
                    }
                    Val::Unit
                }
                Reverse => {
                    a.reverse();
                    cost += n as u64 / 4;
                    Val::Unit
                }
                Sort => {
                    a.sort_by(order);
                    cost += sort_steps(n);
                    Val::Unit
                }
                _ => unreachable!(),
            };
            if let Some(i) = oob {
                trap!(self, "index", line, "index {}, length {}", i, n);
            }
            self.tick(cost)?;
            return Ok(r);
        }
        let mut a: [Val; 3] = Default::default();
        for (i, x) in args.iter().enumerate() {
            let HArg::Val(x) = x else { unreachable!() };
            a[i] = self.eval(x)?;
        }
        let [a0, a1, a2] = &a;
        if let (Some(n), Contains | IndexOf | Get) = (&mut self.notes, b) {
            n.sought(e, a1, a0);
        }
        let f1 = |f: fn(f64) -> f64| Ok(Val::Float(f(a0.float())));
        Ok(match b {
            Len => Val::Int(match a0 {
                Val::Str(s) => s.count(),
                Val::Arr(s) => s.len(),
                Val::Map(m) => m.len(),
                _ => unreachable!(),
            } as i64),
            Slice | ByteSlice => {
                let (lo, hi) = (a1.int(), a2.int());
                let n = match a0 {
                    Val::Str(s) if b == Slice => s.count(),
                    Val::Str(s) => s.len(),
                    _ => a0.items().len(),
                };
                if lo < 0 || hi < lo || hi as usize > n {
                    trap!(self, "range", line, "slice {}..{}, length {}", lo, hi, n);
                }
                let (lo, hi) = (lo as usize, hi as usize);
                match a0 {
                    Val::Str(s) => {
                        let r = if b == Slice { s.part(lo, hi) } else { Text::from(s[lo..hi].to_vec()) };
                        self.tick(r.len() as u64 / 8)?;
                        Val::Str(Rc::new(r))
                    }
                    _ => {
                        self.tick((hi - lo) as u64 / 2)?;
                        Val::arr(a0.items()[lo..hi].to_vec())
                    }
                }
            }
            Contains => match a0 {
                Val::Map(m) => Val::Bool(m.get(&Key::of(a1)).is_some()),
                Val::Str(s) => {
                    self.tick(s.len() as u64 / 4)?;
                    Val::Bool(find(s, a1.text(), 0).is_some())
                }
                _ => {
                    self.whole(a0)?;
                    self.tick(a0.items().len() as u64)?;
                    Val::Bool(a0.items().iter().any(|x| x.same(a1)))
                }
            },
            IndexOf => match a0 {
                Val::Str(s) => {
                    self.tick(s.len() as u64 / 4)?;
                    Val::opt(find(s, a1.text(), 0).map(|i| Val::Int(s.position(i) as i64)))
                }
                _ => {
                    self.whole(a0)?;
                    self.tick(a0.items().len() as u64)?;
                    Val::opt(a0.items().iter().position(|x| x.same(a1)).map(|i| Val::Int(i as i64)))
                }
            },
            Fill => {
                let n = a0.int();
                if !(0..=1 << 31).contains(&n) {
                    trap!(self, "range", line, "fill with {} elements", n);
                }
                self.tick(n as u64 / 4)?;
                Val::arr(vec![a1.clone(); n as usize])
            }
            Get => {
                let Val::Map(m) = a0 else { unreachable!() };
                Val::opt(m.get(&Key::of(a1)).cloned())
            }
            Keys | Values => {
                let Val::Map(m) = a0 else { unreachable!() };
                self.tick(m.len() as u64)?;
                Val::arr(if b == Keys { m.iter().map(|x| x.0.val()).collect() } else { m.iter().map(|x| x.1.clone()).collect() })
            }
            Split => {
                let (s, sep) = (a0.text(), a1.text());
                self.tick(s.len() as u64 / 2)?;
                let mut out = vec![];
                if sep.is_empty() {
                    out.extend((0..s.count()).map(|i| Val::Str(Rc::new(s.part(i, i + 1)))));
                } else {
                    let mut at = 0;
                    while let Some(i) = find(s, sep, at) {
                        out.push(Val::str(&s[at..i]));
                        at = i + sep.len();
                    }
                    out.push(Val::str(&s[at..]));
                }
                Val::arr(out)
            }
            Join => {
                let mut o = vec![];
                for (i, x) in a0.items().iter().enumerate() {
                    if i > 0 {
                        o.extend_from_slice(a1.text());
                    }
                    o.extend_from_slice(x.text());
                }
                self.tick(a0.items().len() as u64 + o.len() as u64 / 8)?;
                Val::str(o)
            }
            Trim => Val::str(trim(a0.text())),
            Upper => {
                self.tick(a0.text().len() as u64 / 4)?;
                Val::str(a0.text().to_ascii_uppercase())
            }
            Lower => {
                self.tick(a0.text().len() as u64 / 4)?;
                Val::str(a0.text().to_ascii_lowercase())
            }
            Replace => {
                let (s, from, to) = (a0.text(), a1.text(), a2.text());
                self.tick(s.len() as u64 / 2)?;
                if from.is_empty() {
                    return Ok(a0.clone());
                }
                let mut o = vec![];
                let mut at = 0;
                while let Some(i) = find(s, from, at) {
                    o.extend_from_slice(&s[at..i]);
                    o.extend_from_slice(to);
                    at = i + from.len();
                }
                o.extend_from_slice(&s[at..]);
                Val::str(o)
            }
            StartsWith => Val::Bool(a0.text().starts_with(a1.text())),
            EndsWith => Val::Bool(a0.text().ends_with(a1.text())),
            ToStr => {
                let mut o = vec![];
                let HArg::Val(x) = &args[0] else { unreachable!() };
                self.whole(a0)?;
                display(self.p, &x.ty, a0, &mut o);
                self.tick(o.len() as u64 / 8)?;
                Val::str(o)
            }
            ParseInt => Val::opt(parse_int(a0.text()).map(Val::Int)),
            ParseFloat => Val::opt(parse_float(a0.text()).map(Val::Float)),
            Code | ByteAt => {
                let (s, i) = (a0.text(), a1.int());
                let n = if b == Code { s.count() } else { s.len() };
                if i < 0 || i as usize >= n {
                    trap!(self, "index", line, "index {}, length {}", i, n);
                }
                Val::Int(if b == Code { s.code(i as usize) as i64 } else { s[i as usize] as i64 })
            }
            ByteLen => Val::Int(a0.text().len() as i64),
            Chr => match encode(a0.int()) {
                Some(s) => Val::str(s),
                None => trap!(self, "range", line, "chr({}) is not a character", a0.int()),
            },
            Fixed => {
                let (x, d) = (a0.float(), a1.int());
                if !(0..=100).contains(&d) {
                    trap!(self, "range", line, "fixed with {} digits", d);
                }
                Val::str(if x.is_finite() { format!("{:.*}", d as usize, x) } else { fmt_float(x) })
            }
            Abs => match a0 {
                Val::Int(i) => match i.checked_abs() {
                    Some(i) => Val::Int(i),
                    None => trap!(self, "overflow", line, "abs({}) does not fit in int", i),
                },
                v => Val::Float(v.float().abs()),
            },
            Min => match (a0, a1) {
                (Val::Int(a), Val::Int(b)) => Val::Int(*a.min(b)),
                _ => Val::Float(if a1.float() < a0.float() { a1.float() } else { a0.float() }),
            },
            Max => match (a0, a1) {
                (Val::Int(a), Val::Int(b)) => Val::Int(*a.max(b)),
                _ => Val::Float(if a1.float() > a0.float() { a1.float() } else { a0.float() }),
            },
            Pow => match (a0, a1) {
                (Val::Int(a), Val::Int(n)) => {
                    if *n < 0 {
                        trap!(self, "range", line, "pow with negative exponent {}; use floats", n);
                    }
                    match ipow(*a, *n) {
                        Some(r) => Val::Int(r),
                        None => trap!(self, "overflow", line, "pow({}, {}) does not fit in int", a, n),
                    }
                }
                _ => Val::Float(a0.float().powf(a1.float())),
            },
            Sqrt => return f1(f64::sqrt),
            Floor => return f1(f64::floor),
            Ceil => return f1(f64::ceil),
            Round => return f1(f64::round),
            Sin => return f1(f64::sin),
            Cos => return f1(f64::cos),
            Exp => return f1(f64::exp),
            Ln => return f1(f64::ln),
            Atan2 => Val::Float(a0.float().atan2(a1.float())),
            ToFloat => Val::Float(a0.int() as f64),
            ToInt => {
                let x = a0.float();
                if !(-9223372036854775808.0..9223372036854775808.0).contains(&x) {
                    trap!(self, "overflow", line, "to_int({}) does not fit in int", fmt_float(x));
                }
                Val::Int(x as i64)
            }
            WrapAdd => Val::Int(a0.int().wrapping_add(a1.int())),
            WrapSub => Val::Int(a0.int().wrapping_sub(a1.int())),
            WrapMul => Val::Int(a0.int().wrapping_mul(a1.int())),
            CheckedAdd => Val::opt(a0.int().checked_add(a1.int()).map(Val::Int)),
            CheckedSub => Val::opt(a0.int().checked_sub(a1.int()).map(Val::Int)),
            CheckedMul => Val::opt(a0.int().checked_mul(a1.int()).map(Val::Int)),
            Unwrap => match a0 {
                Val::Some(v) => (**v).clone(),
                _ => trap!(self, "unwrap", line, "unwrap of none"),
            },
            IsSome => Val::Bool(matches!(a0, Val::Some(_))),
            _ => {
                let HArgTy(ty) = HArgTy::of(args);
                return self.effect(b, &a, ty, line);
            }
        })
    }

    fn effect(&mut self, b: B, a: &[Val; 3], ty: Option<&Ty>, line: u32) -> R<Val> {
        self.tick(10)?;
        let by = |v: &Val| v.text().to_vec();
        let req = match b {
            B::Print | B::Eprint => {
                let mut o = vec![];
                self.whole(&a[0])?;
                display(self.p, ty.unwrap(), &a[0], &mut o);
                if b == B::Print {
                    Req::Print(o)
                } else {
                    Req::Eprint(o)
                }
            }
            B::ReadLine => Req::ReadLine,
            B::Args => Req::Args,
            B::ReadFile => Req::ReadFile(by(&a[0])),
            B::WriteFile => Req::WriteFile(by(&a[0]), by(&a[1])),
            B::AppendFile => Req::AppendFile(by(&a[0]), by(&a[1])),
            B::FileExists => Req::FileExists(by(&a[0])),
            B::ListDir => Req::ListDir(by(&a[0])),
            B::RemoveFile => Req::RemoveFile(by(&a[0])),
            B::RunCmd => Req::RunCmd(a[0].items().iter().map(by).collect(), by(&a[1])),
            B::NowMs => Req::NowMs,
            B::RandInt => {
                if a[0].int() >= a[1].int() {
                    trap!(self, "range", line, "rand_int({}, {}) has no values", a[0].int(), a[1].int());
                }
                Req::RandInt(a[0].int(), a[1].int())
            }
            _ => unreachable!(),
        };
        let r = if self.tx.is_empty() { self.outer(req)? } else { self.buffered(req)? };
        Ok(match r {
            Res::Unit => Val::Unit,
            Res::Str(s) => Val::str(s),
            Res::OptStr(s) => Val::opt(s.map(Val::str)),
            Res::Bool(b) => Val::Bool(b),
            Res::Int(b) => Val::Int(b),
            Res::Strs(s) => Val::arr(s.into_iter().map(Val::str).collect()),
            Res::Cmd(c, o, e) => Val::Struct(Rc::new(vec![Val::Int(c), Val::str(o), Val::str(e)])),
            Res::Fail(m) => return Err(Box::new(Stop::Fail(Rc::new(Text::from(m.into_bytes()))))),
        })
    }

    fn outer(&mut self, r: Req) -> R<Res> {
        if r == Req::ReadLine {
            if let Some(l) = self.unread.pop() {
                return Ok(Res::OptStr(l));
            }
        }
        self.world.perform(&r)
    }

    /// Inside `attempt`, writes are held back and reads see them.
    fn buffered(&mut self, r: Req) -> R<Res> {
        let seen = |tx: &Vec<Tx>, p: &Vec<u8>| tx.iter().rev().find_map(|t| t.files.get(p).cloned());
        match r {
            Req::Print(_) | Req::Eprint(_) => {
                self.tx.last_mut().unwrap().out.push(r);
                Ok(Res::Unit)
            }
            Req::ReadLine => {
                let r = self.outer(r)?;
                if let Res::OptStr(l) = &r {
                    self.tx.last_mut().unwrap().lines.push(l.clone());
                }
                Ok(r)
            }
            Req::ReadFile(ref p) => match seen(&self.tx, p) {
                Some(Some(d)) => Ok(Res::Str(d)),
                Some(None) => Ok(Res::Fail(format!("read_file {}: No such file or directory", String::from_utf8_lossy(p)))),
                None => self.outer(r),
            },
            Req::FileExists(ref p) => match seen(&self.tx, p) {
                Some(f) => Ok(Res::Bool(f.is_some())),
                None => self.outer(r),
            },
            Req::WriteFile(p, d) => {
                self.tx.last_mut().unwrap().files.insert(p, Some(d));
                Ok(Res::Unit)
            }
            Req::AppendFile(p, d) => {
                let mut cur = match seen(&self.tx, &p) {
                    Some(f) => f.unwrap_or_default(),
                    None => match self.outer(Req::FileExists(p.clone()))? {
                        Res::Bool(true) => match self.outer(Req::ReadFile(p.clone()))? {
                            Res::Str(s) => s,
                            r => return Ok(r),
                        },
                        _ => vec![],
                    },
                };
                cur.extend(d);
                self.tx.last_mut().unwrap().files.insert(p, Some(cur));
                Ok(Res::Unit)
            }
            Req::RemoveFile(p) => {
                let there = match seen(&self.tx, &p) {
                    Some(f) => f.is_some(),
                    None => self.outer(Req::FileExists(p.clone()))? == Res::Bool(true),
                };
                if !there {
                    return Ok(Res::Fail(format!("remove_file {}: No such file or directory", String::from_utf8_lossy(&p))));
                }
                self.tx.last_mut().unwrap().files.insert(p, None);
                Ok(Res::Unit)
            }
            Req::ListDir(ref p) => {
                let dir = p.clone();
                let r = self.outer(r)?;
                let Res::Strs(mut v) = r else { return Ok(r) };
                for t in &self.tx {
                    for (f, d) in &t.files {
                        let (fd, name) = match f.iter().rposition(|c| *c == b'/') {
                            Some(i) => (&f[..i], &f[i + 1..]),
                            None => (&b"."[..], &f[..]),
                        };
                        let dir = dir.strip_suffix(b"/").unwrap_or(&dir);
                        if fd != dir {
                            continue;
                        }
                        v.retain(|x| x != name);
                        if d.is_some() {
                            v.push(name.to_vec());
                        }
                    }
                }
                v.sort();
                Ok(Res::Strs(v))
            }
            r => self.outer(r),
        }
    }

    /// Publish the innermost `attempt`. `Some(reason)` if a write was refused; files
    /// already written by this commit are put back first.
    fn commit(&mut self) -> R<Option<String>> {
        let t = self.tx.pop().unwrap();
        if let Some(up) = self.tx.last_mut() {
            up.files.extend(t.files);
            up.out.extend(t.out);
            up.lines.extend(t.lines);
            return Ok(None);
        }
        let mut done: Vec<(Vec<u8>, Option<Vec<u8>>)> = vec![];
        for (p, d) in t.files {
            let had = self.outer(Req::FileExists(p.clone()))? == Res::Bool(true);
            let before = if had {
                match self.outer(Req::ReadFile(p.clone()))? {
                    Res::Str(s) => Some(s),
                    _ => None,
                }
            } else {
                None
            };
            let r = match d {
                Some(d) => self.outer(Req::WriteFile(p.clone(), d))?,
                None if had => self.outer(Req::RemoveFile(p.clone()))?,
                None => Res::Unit,
            };
            if let Res::Fail(m) = r {
                for (p, b) in done.into_iter().rev() {
                    let undo = match b {
                        Some(b) => Req::WriteFile(p, b),
                        None => Req::RemoveFile(p),
                    };
                    self.outer(undo)?;
                }
                self.unread.extend(t.lines.into_iter().rev());
                return Ok(Some(m));
            }
            done.push((p, before));
        }
        for o in t.out {
            self.outer(o)?;
        }
        Ok(None)
    }
}

struct HArgTy<'a>(Option<&'a Ty>);
impl<'a> HArgTy<'a> {
    fn of(a: &'a [HArg]) -> HArgTy<'a> {
        HArgTy(match a.first() {
            Some(HArg::Val(e)) => Some(&e.ty),
            _ => None,
        })
    }
}

#[derive(Debug, Clone)]
enum Ix {
    At(i64),
    Key(Key),
}

fn sort_steps(n: usize) -> u64 {
    n as u64 * (usize::BITS - n.leading_zeros()) as u64
}

pub fn order(a: &Val, b: &Val) -> std::cmp::Ordering {
    match (a, b) {
        (Val::Int(a), Val::Int(b)) => a.cmp(b),
        (Val::Float(a), Val::Float(b)) => a.total_cmp(b),
        (Val::Str(a), Val::Str(b)) => a.cmp(b),
        _ => unreachable!("sort key"),
    }
}

pub fn find(s: &[u8], n: &[u8], from: usize) -> Option<usize> {
    if n.is_empty() {
        return if from <= s.len() { Some(from) } else { None };
    }
    if s.len() < n.len() {
        return None;
    }
    (from..=s.len() - n.len()).find(|&i| s[i] == n[0] && s[i..].starts_with(n))
}

fn trim(s: &[u8]) -> &[u8] {
    let ws = |c: &u8| matches!(c, b' ' | b'\t' | b'\n' | b'\r');
    let a = s.iter().position(|c| !ws(c)).unwrap_or(s.len());
    let z = s.iter().rposition(|c| !ws(c)).map_or(a, |i| i + 1);
    &s[a..z]
}

pub fn parse_int(s: &[u8]) -> Option<i64> {
    let d = s.strip_prefix(b"-").or(s.strip_prefix(b"+")).unwrap_or(s);
    if d.is_empty() || !d.iter().all(|c| c.is_ascii_digit()) {
        return None;
    }
    std::str::from_utf8(s).ok()?.parse().ok()
}

pub fn parse_float(s: &[u8]) -> Option<f64> {
    let mut i = 0;
    let digits = |i: &mut usize| {
        let st = *i;
        while *i < s.len() && s[*i].is_ascii_digit() {
            *i += 1;
        }
        *i - st
    };
    if matches!(s.first(), Some(b'+' | b'-')) {
        i = 1;
    }
    let mut n = digits(&mut i);
    if s.get(i) == Some(&b'.') {
        i += 1;
        n += digits(&mut i);
    }
    if n == 0 {
        return None;
    }
    if matches!(s.get(i), Some(b'e' | b'E')) {
        i += 1;
        if matches!(s.get(i), Some(b'+' | b'-')) {
            i += 1;
        }
        if digits(&mut i) == 0 {
            return None;
        }
    }
    if i != s.len() {
        return None;
    }
    std::str::from_utf8(s).ok()?.parse().ok()
}

fn ipow(mut a: i64, mut n: i64) -> Option<i64> {
    let mut r: i64 = 1;
    while n > 0 {
        if n & 1 == 1 {
            r = r.checked_mul(a)?;
        }
        n >>= 1;
        if n > 0 {
            a = a.checked_mul(a)?;
        }
    }
    Some(r)
}
