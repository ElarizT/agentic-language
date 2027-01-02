//! Name resolution, bidirectional type checking, effect checking, lowering to HIR.
use crate::ast::*;
use crate::diag::{Diag, Sources, Span};
use crate::hir::*;
use crate::lexer::{hash_text, Fnv};
use crate::value::Text;
use std::collections::{HashMap, HashSet};
use std::rc::Rc;

struct Sig {
    params: Vec<(String, Ty, bool)>,
    ret: Ty,
    eff: u8,
    fails: bool,
    sig_end: Span,
    has_effects: bool,
}

struct Local {
    slot: usize,
    mutable: bool,
    /// The `let` keyword, so that the fix for assigning to it is exact.
    kw: Option<Span>,
    is_param: bool,
}

pub struct Checker<'a> {
    src: &'a Sources,
    pub p: Prog,
    pub diags: Vec<Diag>,
    names: HashMap<String, Ty>,
    variants: HashMap<String, (usize, usize)>,
    fns: HashMap<String, usize>,
    sigs: Vec<Sig>,
    consts: HashMap<String, (Expr, u32)>,
    // Per function:
    cur: usize,
    scopes: Vec<HashMap<String, Local>>,
    slots: Vec<Slot>,
    calls: Vec<usize>,
    attempts: u32,
    loops: u32,
    olds: Vec<Option<usize>>,
    spec: Spec,
    /// Inside `assert`.
    asserting: bool,
    /// Values passed to `mut` parameters by the example being lowered.
    ex_lets: Vec<HStmt>,
    line_cache: Vec<Vec<u32>>,
}

#[derive(PartialEq, Clone, Copy)]
enum Spec {
    Body,
    Pre,
    Post,
    Ex,
}

const CMD_RESULT: usize = 0;

pub fn check(src: &Sources, items: &[(Item, u32)]) -> (Prog, Vec<Diag>) {
    let line_cache = src
        .files
        .iter()
        .map(|f| std::iter::once(0).chain(f.text.bytes().enumerate().filter(|(_, b)| *b == b'\n').map(|(i, _)| i as u32 + 1)).collect())
        .collect();
    let mut c = Checker {
        src,
        p: Prog { files: src.files.iter().map(|f| f.path.clone()).collect(), ..Default::default() },
        diags: vec![],
        names: HashMap::new(),
        variants: HashMap::new(),
        fns: HashMap::new(),
        sigs: vec![],
        consts: HashMap::new(),
        cur: 0,
        scopes: vec![],
        slots: vec![],
        calls: vec![],
        attempts: 0,
        loops: 0,
        olds: vec![],
        spec: Spec::Body,
        asserting: false,
        ex_lets: vec![],
        line_cache,
    };
    c.run(items);
    if c.diags.is_empty() {
        crate::undo::plan(&mut c.p);
    }
    (c.p, c.diags)
}

/// Insertions, deletions, substitutions and swaps of neighbours.
fn edit_distance(a: &str, b: &str) -> usize {
    let (a, b): (Vec<char>, Vec<char>) = (a.chars().collect(), b.chars().collect());
    let mut d = vec![vec![0; b.len() + 1]; a.len() + 1];
    for i in 0..=a.len() {
        for j in 0..=b.len() {
            if i == 0 || j == 0 {
                d[i][j] = i + j;
                continue;
            }
            let c = (a[i - 1] != b[j - 1]) as usize;
            d[i][j] = (d[i - 1][j - 1] + c).min(d[i - 1][j] + 1).min(d[i][j - 1] + 1);
            if i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1] {
                d[i][j] = d[i][j].min(d[i - 2][j - 2] + 1);
            }
        }
    }
    d[a.len()][b.len()]
}

fn closest<'s>(n: &str, pool: impl Iterator<Item = &'s str>) -> Option<&'s str> {
    if n.len() < 3 {
        return None;
    }
    let limit = (n.len() / 3).clamp(1, 3);
    pool.map(|p| (edit_distance(n, p), p)).filter(|(d, _)| *d <= limit).min().map(|x| x.1)
}

impl<'a> Checker<'a> {
    fn line(&self, s: Span) -> u32 {
        let l = self.line_cache[s.file as usize].partition_point(|&x| x <= s.lo) as u32;
        s.file << LINE_BITS | l
    }
    fn e(&mut self, code: &'static str, s: Span, m: impl Into<String>) {
        self.diag(Diag::new(code, s, m));
    }
    fn diag(&mut self, mut d: Diag) {
        if d.func.is_none() {
            d.func = self.p.fns.get(self.cur).map(|f| f.name.clone());
        }
        self.diags.push(d);
    }
    fn branch(&mut self, at: Span, name: &'static str) -> u32 {
        self.p.branches.push(Way { line: self.line(at), name, at, said: None });
        self.p.branches.len() as u32 - 1
    }

    /// Track both outcomes of each clause of a condition: what `&&`, `||` and `!` combine.
    fn clauses(&mut self, h: &mut HExpr, e: &Expr) {
        match (&mut h.k, &e.k) {
            (HK::Not(h), ExprKind::Un(_, e)) => self.clauses(h, e),
            (HK::And(..) | HK::Or(..), _) => {}
            _ if self.spec != Spec::Body || self.asserting || h.seen.is_some() || h.ty != Ty::Bool => {}
            _ => {
                let text: Rc<str> = self.src.text(e.span).split_whitespace().collect::<Vec<_>>().join(" ").into();
                h.seen = Some(self.p.branches.len() as u32);
                for (said, name) in [(true, "never true"), (false, "never false")] {
                    self.p.branches.push(Way { line: self.line(e.span), name, at: e.span, said: Some((said, text.clone())) });
                }
            }
        }
    }

    fn arm_branches(&mut self, arms: impl Iterator<Item = Span>) -> u32 {
        let b = self.p.branches.len() as u32;
        for s in arms {
            self.branch(s, "match arm");
        }
        b
    }

    fn run(&mut self, items: &[(Item, u32)]) {
        self.names.insert("CmdResult".into(), Ty::Struct(CMD_RESULT));
        self.p.structs.push(HStruct {
            name: "CmdResult".into(),
            fields: vec![("code".into(), Ty::Int), ("out".into(), Ty::Str), ("err".into(), Ty::Str)],
        });
        let mut seen: HashMap<&str, Span> = HashMap::new();
        for (it, _) in items {
            if let Some(o) = seen.insert(it.name(), it.span()) {
                let at = self.src.at(o);
                self.diags.push(Diag::new("E102", it.span(), format!("`{}` is already defined at {}", it.name(), at)));
            }
            match it {
                Item::Struct(s) => {
                    self.names.insert(s.name.clone(), Ty::Struct(self.p.structs.len()));
                    self.p.structs.push(HStruct { name: s.name.clone(), fields: vec![] });
                }
                Item::Enum(s) => {
                    self.names.insert(s.name.clone(), Ty::Enum(self.p.enums.len()));
                    self.p.enums.push(HEnum { name: s.name.clone(), variants: vec![] });
                }
                Item::Const(c) => {
                    self.consts.insert(c.name.clone(), (c.value.clone(), 0));
                }
                _ => {}
            }
        }
        for (it, _) in items {
            match it {
                Item::Struct(s) => {
                    let fields = s.fields.iter().map(|(n, t)| (n.clone(), self.ty(t))).collect();
                    if let Some(Ty::Struct(i)) = self.names.get(&s.name) {
                        self.p.structs[*i].fields = fields;
                    }
                }
                Item::Enum(s) => {
                    let id = match self.names.get(&s.name) {
                        Some(Ty::Enum(i)) => *i,
                        _ => continue,
                    };
                    let mut vs = vec![];
                    for (tag, (n, tys)) in s.variants.iter().enumerate() {
                        if self.variants.insert(n.clone(), (id, tag)).is_some() {
                            self.diags.push(Diag::new("E102", s.span, format!("variant `{}` exists in two enums; variant names are global", n)));
                        }
                        vs.push((n.clone(), tys.iter().map(|t| self.ty(t)).collect()));
                    }
                    self.p.enums[id].variants = vs;
                }
                _ => {}
            }
        }
        for (it, _) in items {
            if let Item::Struct(s) = it {
                let id = match self.names.get(&s.name) {
                    Some(Ty::Struct(i)) => *i,
                    _ => continue,
                };
                if self.contains_self(&Ty::Struct(id), id, &mut vec![]) {
                    let h = "make the recursive field optional (`next: Node?`) or an array";
                    self.diags.push(Diag::new("E103", s.span, format!("struct `{}` contains itself directly", s.name)).hint(h));
                }
            }
        }
        let fdefs: Vec<&FnDef> = items.iter().filter_map(|(i, _)| if let Item::Fn(f) = i { Some(f) } else { None }).collect();
        for f in &fdefs {
            let mut eff = 0;
            for (n, s) in &f.effects {
                match EFFECTS.iter().find(|e| e.0 == n) {
                    Some(e) => eff |= e.1,
                    None => self.diags.push(Diag::new("E104", *s, format!("unknown effect `{}`; effects are io, fs, proc, time, rand", n))),
                }
            }
            let params: Vec<(String, Ty, bool)> = f.params.iter().map(|p| (p.name.clone(), self.ty(&p.ty), p.mutable)).collect();
            let ret = f.ret.as_ref().map_or(Ty::Unit, |t| self.ty(t));
            if BUILTINS.iter().any(|b| b.name == f.name) || matches!(f.name.as_str(), "some" | "old" | "result") {
                self.diags.push(Diag::new("E102", f.name_span, format!("`{}` is a built-in function; choose another name", f.name)));
            }
            self.fns.insert(f.name.clone(), self.sigs.len());
            self.p.fns.push(HFn {
                name: f.name.clone(),
                params: params.iter().map(|p| HParam { ty: p.1.clone(), mutable: p.2, old: None }).collect(),
                ret: ret.clone(),
                eff,
                fails: f.fails,
                pre: vec![],
                post: vec![],
                cost: None,
                ex: vec![],
                body: vec![],
                slots: params.iter().map(|p| Slot { name: p.0.clone(), ty: p.1.clone() }).collect(),
                result: 0,
                br: (0, 0),
                line: self.line(f.span),
                calls: vec![],
                hash: hash_text(self.src.text(f.span)),
                deep: String::new(),
            });
            self.sigs.push(Sig { params, ret, eff, fails: f.fails, sig_end: f.sig_end, has_effects: !f.effects.is_empty() });
        }
        for (i, f) in fdefs.iter().enumerate() {
            self.func(i, f);
        }
        self.deep_hashes(items);
    }

    fn deep_hashes(&mut self, items: &[(Item, u32)]) {
        // Types and constants are few; any change to one of them re-verifies everything.
        let mut g = Fnv::new();
        for (it, _) in items {
            if !matches!(it, Item::Fn(_)) {
                g.write(hash_text(self.src.text(it.span())).as_bytes());
            }
        }
        for i in 0..self.p.fns.len() {
            let mut hs: Vec<&str> = self.p.reach(i).iter().skip(1).map(|&j| self.p.fns[j].hash.as_str()).collect();
            hs.sort();
            let mut h = Fnv::new();
            h.write(&g.finish().to_le_bytes());
            h.write(self.p.fns[i].hash.as_bytes());
            for x in hs {
                h.write(x.as_bytes());
            }
            self.p.fns[i].deep = format!("{:016x}", h.finish());
        }
    }

    fn contains_self(&self, t: &Ty, id: usize, seen: &mut Vec<usize>) -> bool {
        match t {
            Ty::Struct(i) => {
                if seen.contains(i) {
                    return *i == id;
                }
                seen.push(*i);
                self.p.structs[*i].fields.iter().any(|f| self.contains_self(&f.1, id, seen))
            }
            _ => false,
        }
    }

    fn ty(&mut self, t: &TypeExpr) -> Ty {
        match t {
            TypeExpr::Arr(t) => Ty::Arr(Rc::new(self.ty(t))),
            TypeExpr::Opt(t) => Ty::Opt(Rc::new(self.ty(t))),
            TypeExpr::Map(k, v) => {
                let kt = self.ty(k);
                if !matches!(kt, Ty::Int | Ty::Str | Ty::Bool | Ty::Err) {
                    if let TypeExpr::Name(_, s) = &**k {
                        self.e("E105", *s, "map keys are int, str or bool");
                    }
                }
                Ty::Map(Rc::new(kt), Rc::new(self.ty(v)))
            }
            TypeExpr::Name(n, s) => match n.as_str() {
                "int" => Ty::Int,
                "float" => Ty::Float,
                "bool" => Ty::Bool,
                "str" => Ty::Str,
                _ => match self.names.get(n) {
                    Some(t) => t.clone(),
                    None => {
                        let near = closest(n, self.names.keys().map(|s| s.as_str()).chain(["int", "float", "bool", "str"])).map(String::from);
                        let mut d = Diag::new("E100", *s, format!("unknown type `{}`", n));
                        if let Some(c) = near {
                            d = d.hint(format!("did you mean `{}`?", c));
                        }
                        self.diag(d);
                        Ty::Err
                    }
                },
            },
        }
    }

    fn slot(&mut self, name: &str, ty: Ty) -> usize {
        self.slots.push(Slot { name: name.into(), ty });
        self.slots.len() - 1
    }

    fn declare(&mut self, name: &str, ty: Ty, mutable: bool, kw: Option<Span>, at: Span) -> usize {
        let slot = self.slot(name, ty);
        if name != "_" {
            if self.scopes.iter().any(|s| s.contains_key(name)) {
                self.e("E106", at, format!("`{}` is already in scope; pick a different name (no shadowing)", name));
            }
            let l = Local { slot, mutable, kw, is_param: false };
            self.scopes.last_mut().unwrap().insert(name.into(), l);
        }
        slot
    }

    fn find(&self, name: &str) -> Option<&Local> {
        self.scopes.iter().rev().find_map(|s| s.get(name))
    }

    fn func(&mut self, i: usize, f: &FnDef) {
        self.cur = i;
        self.scopes = vec![HashMap::new()];
        self.slots = vec![];
        self.calls = vec![];
        self.attempts = 0;
        self.loops = 0;
        self.olds = vec![None; f.params.len()];
        let ps: Vec<_> = self.sigs[i].params.iter().map(|p| (p.0.clone(), p.1.clone(), p.2)).collect();
        for (k, (n, t, m)) in ps.into_iter().enumerate() {
            let s = self.slot(&n, t);
            let l = Local { slot: s, mutable: m, kw: None, is_param: true };
            if self.scopes[0].insert(n.clone(), l).is_some() {
                self.e("E106", f.params[k].span, format!("two parameters are named `{}`", n));
            }
        }
        let ret = self.sigs[i].ret.clone();
        let result = self.slot("result", ret.clone());
        self.p.fns[i].result = result;

        self.spec = Spec::Body;
        let b0 = self.p.branches.len() as u32;
        let body = self.block(&f.body);
        let b1 = self.p.branches.len() as u32;
        if ret != Ty::Unit && !diverges(&body) {
            let end = Span { lo: f.span.hi - 1, ..f.span };
            let mut d = Diag::new("E107", end, format!("`{}` can reach its end without returning {}", f.name, self.p.ty(&ret)));
            if let (Some(Stmt { k: StmtKind::Expr(e), .. }), Some(HStmt { k: HS::Expr(h), .. })) = (f.body.last(), body.last()) {
                if h.ty == ret {
                    d = d.fix(e.span.start(), "return ");
                }
            }
            self.diag(d);
        }

        self.spec = Spec::Pre;
        let text = |c: &Self, e: &Expr| -> Rc<str> { c.src.text(e.span).split_whitespace().collect::<Vec<_>>().join(" ").into() };
        let pre = f.pre.iter().map(|e| (self.want(e, &Ty::Bool), text(self, e))).collect();
        let cost = f.cost.as_ref().map(|e| (self.want(e, &Ty::Int), text(self, e)));
        self.spec = Spec::Post;
        if ret != Ty::Unit && self.find("result").is_none() {
            self.scopes[0].insert("result".into(), Local { slot: result, mutable: false, kw: None, is_param: false });
        }
        let post = f.post.iter().map(|e| (self.want(e, &Ty::Bool), text(self, e))).collect();
        self.spec = Spec::Ex;
        let mut exs = vec![];
        for x in &f.ex {
            self.scopes = vec![HashMap::new()];
            let mut setup = self.block_in(&x.setup);
            let cond = if x.fails { self.expr(&x.cond, None) } else { self.want(&x.cond, &Ty::Bool) };
            setup.append(&mut self.ex_lets);
            let t = self.src.text(x.span).trim_start_matches("ex").split_whitespace().collect::<Vec<_>>().join(" ");
            exs.push(HEx { setup, cond, fails: x.fails, text: t.into(), line: self.line(x.span) });
        }
        self.spec = Spec::Body;
        let h = &mut self.p.fns[i];
        h.body = body;
        h.pre = pre;
        h.post = post;
        h.cost = cost;
        h.ex = exs;
        h.br = (b0, b1);
        h.slots = std::mem::take(&mut self.slots);
        for (k, o) in self.olds.iter().enumerate() {
            h.params[k].old = *o;
        }
        self.calls.sort();
        self.calls.dedup();
        h.calls = std::mem::take(&mut self.calls);
    }

    fn block(&mut self, b: &[Stmt]) -> Vec<HStmt> {
        self.scopes.push(HashMap::new());
        let r = self.block_in(b);
        self.scopes.pop();
        r
    }

    fn block_in(&mut self, b: &[Stmt]) -> Vec<HStmt> {
        let mut out = vec![];
        for (i, s) in b.iter().enumerate() {
            let last = i + 1 == b.len();
            if let Some(h) = self.stmt(s, last) {
                if out.last().is_some_and(|p: &HStmt| diverges(std::slice::from_ref(p))) {
                    self.e("E108", s.span, "this statement can never run");
                }
                out.push(h);
            }
        }
        out
    }

    fn alias_rule(&mut self, exprs: &[&Expr]) {
        let mut uses = vec![];
        for e in exprs {
            vars(e, false, &mut uses);
        }
        for (n, m, s) in &uses {
            if *m && uses.iter().filter(|u| u.0 == *n).count() > 1 {
                let h = "compute the other part into a `let` first";
                self.diag(Diag::new("E109", *s, format!("`{}` is modified and also read in the same statement", n)).hint(h));
                return;
            }
        }
    }

    fn stmt(&mut self, s: &Stmt, last: bool) -> Option<HStmt> {
        let line = self.line(s.span);
        let k = match &s.k {
            StmtKind::Let(n, t, e, m, kw) => {
                self.alias_rule(&[e]);
                let t = t.as_ref().map(|t| self.ty(t));
                let h = match &t {
                    Some(t) => self.want(e, t),
                    None => self.expr(e, None),
                };
                if h.ty == Ty::Unit {
                    self.e("E101", e.span, "this call returns nothing, so there is no value to bind");
                }
                let ty = t.unwrap_or_else(|| h.ty.clone());
                let slot = self.declare(n, ty, *m, Some(*kw), s.span);
                HS::Let(slot, h)
            }
            StmtKind::Assign(p, op, e) => {
                match &p.k {
                    ExprKind::Var(_) => self.alias_rule(&[e]),
                    _ => self.alias_rule(&[p, e]),
                }
                let place = self.place(p, true)?;
                let pt = place.ty().clone();
                // `x = x + a + b + ...` is the same operation as `x += a + b + ...`.
                if op.is_none() && matches!(pt, Ty::Str | Ty::Arr(_)) {
                    if let ExprKind::Var(v) = &p.k {
                        let mut cur = e;
                        let mut tail: Vec<(&Expr, Span)> = vec![];
                        while let ExprKind::Bin(BinOp::Add, l, r) = &cur.k {
                            tail.push((r, cur.span));
                            cur = l;
                        }
                        if !tail.is_empty() && matches!(&cur.k, ExprKind::Var(w) if w == v) {
                            tail.reverse();
                            let mut it = tail.into_iter();
                            let (first, _) = it.next().unwrap();
                            let mut h = self.want(first, &pt);
                            for (rhs, sp) in it {
                                let r = self.want(rhs, &pt);
                                h = HExpr { k: HK::Bin(BinOp::Add, Box::new(h), Box::new(r)), ty: pt.clone(), line: self.line(sp), trust: false, seen: None };
                            }
                            return Some(HStmt { k: HS::Append(place, h), line });
                        }
                    }
                }
                let h = self.want(e, &pt);
                match op {
                    None => HS::Assign(place, h),
                    Some(BinOp::Add) if matches!(pt, Ty::Str | Ty::Arr(_)) => HS::Append(place, h),
                    Some(op) => {
                        if !matches!(pt, Ty::Int | Ty::Float | Ty::Err) {
                            let t = self.p.ty(&pt);
                            self.e("E101", s.span, format!("`{}=` needs a number, but the target is {}", op.text(), t));
                        }
                        HS::OpAssign(place, *op, h)
                    }
                }
            }
            StmtKind::If(c, a, b) => {
                self.alias_rule(&[c]);
                let c = self.cond(c);
                HS::If(c, self.block(a), b.as_ref().map_or(vec![], |b| self.block(b)))
            }
            StmtKind::While(c, b) => {
                self.alias_rule(&[c]);
                // `while true` decides nothing.
                let c = if matches!(c.k, ExprKind::Bool(true)) { self.want(c, &Ty::Bool) } else { self.cond(c) };
                self.loops += 1;
                let b = self.block(b);
                self.loops -= 1;
                HS::While(c, b)
            }
            StmtKind::For(a, b, it, body) => {
                let br = self.branch(s.span, "loop body");
                let r = match it {
                    ForIter::Range(l, h) => {
                        if b.is_some() {
                            self.e("E101", s.span, "a range has one loop variable");
                        }
                        let (l, h) = (self.want(l, &Ty::Int), self.want(h, &Ty::Int));
                        self.scopes.push(HashMap::new());
                        let v = self.declare(a, Ty::Int, false, None, s.span);
                        self.loops += 1;
                        let b = self.block(body);
                        self.loops -= 1;
                        HS::ForRange(v, l, h, b, br)
                    }
                    ForIter::Each(e) => {
                        self.alias_rule(&[e]);
                        let h = self.expr(e, None);
                        self.scopes.push(HashMap::new());
                        let r = match (h.ty.clone(), b) {
                            (Ty::Arr(t), None) => {
                                let v = self.declare(a, (*t).clone(), false, None, s.span);
                                self.loops += 1;
                                let b = self.block(body);
                                self.loops -= 1;
                                HS::ForArr(v, h, b, br)
                            }
                            (Ty::Map(k, v), Some(vn)) => {
                                let ks = self.declare(a, (*k).clone(), false, None, s.span);
                                let vs = self.declare(vn, (*v).clone(), false, None, s.span);
                                self.loops += 1;
                                let b = self.block(body);
                                self.loops -= 1;
                                HS::ForMap(ks, vs, h, b, br)
                            }
                            (t, _) => {
                                let hint = match &t {
                                    Ty::Arr(_) => "for an index, loop over `0..len(xs)`",
                                    Ty::Map(..) => "loop with `for k, v in m {`",
                                    Ty::Int => "loop over a range: `for i in 0..n {`",
                                    Ty::Str => "loop over positions: `for i in 0..len(s) { let c = code(s, i) ...`, or over `split(s, \"\")`",
                                    _ => "arrays, maps and ranges can be looped over",
                                };
                                if t != Ty::Err {
                                    let t = self.p.ty(&t);
                                    self.diag(Diag::new("E101", e.span, format!("cannot loop over {} this way", t)).hint(hint));
                                }
                                self.declare(a, Ty::Err, false, None, s.span);
                                if let Some(b) = b {
                                    self.declare(b, Ty::Err, false, None, s.span);
                                }
                                self.loops += 1;
                                self.block(body);
                                self.loops -= 1;
                                HS::Break
                            }
                        };
                        r
                    }
                };
                self.scopes.pop();
                r
            }
            StmtKind::Match(e, arms) => {
                self.alias_rule(&[e]);
                let h = self.expr(e, None);
                let br = self.arm_branches(arms.iter().map(|a| a.0[0].span));
                let mut out = vec![];
                for (ps, b) in arms {
                    self.scopes.push(HashMap::new());
                    let ps = self.pats(ps, &h.ty);
                    out.push((ps, self.block(b)));
                    self.scopes.pop();
                }
                self.exhaustive(&h.ty, out.iter().flat_map(|a| a.0.iter()), s.span);
                HS::Match(h, out, br)
            }
            StmtKind::Return(e) => {
                if self.spec == Spec::Ex {
                    self.e("E110", s.span, "`return` is not allowed in an example");
                }
                let rt = self.sigs[self.cur].ret.clone();
                match (e, rt) {
                    (None, Ty::Unit) => HS::Return(None),
                    (None, t) => {
                        let t = self.p.ty(&t);
                        self.e("E101", s.span, format!("this function returns {}, so `return` needs a value", t));
                        HS::Return(None)
                    }
                    (Some(e), Ty::Unit) => {
                        self.expr(e, None);
                        let end = self.sigs[self.cur].sig_end;
                        let h = self.src.at(end);
                        let h = format!("add `-> type` after the parameters at {}, or drop the value", h);
                        self.diag(Diag::new("E101", e.span, "this function has no return type").hint(h));
                        HS::Return(None)
                    }
                    (Some(e), t) => {
                        self.alias_rule(&[e]);
                        HS::Return(Some(self.want(e, &t)))
                    }
                }
            }
            StmtKind::Break | StmtKind::Continue => {
                if self.loops == 0 {
                    self.e("E110", s.span, "`break` and `continue` only work inside a loop");
                }
                if matches!(s.k, StmtKind::Break) {
                    HS::Break
                } else {
                    HS::Continue
                }
            }
            StmtKind::Fail(e) => {
                let h = self.want(e, &Ty::Str);
                self.need_fails(s.span, "`fail`");
                HS::Fail(h)
            }
            StmtKind::Attempt(b, n, els) => {
                let first = self.slots.len();
                let br = self.branch(s.span, "attempt recovers");
                self.attempts += 1;
                let before = self.sigs[self.cur].eff;
                let _ = before;
                let body = self.block(b);
                self.attempts -= 1;
                let mut eff = 0;
                let mut saved = vec![];
                let sigs = &self.sigs;
                visit(&body, &mut |x| match x {
                    V::Mut(s) => {
                        if s < first && !saved.contains(&s) {
                            saved.push(s)
                        }
                    }
                    V::Call(f) => eff |= sigs[f].eff,
                    V::Builtin(b) => eff |= BUILTINS.iter().find(|x| x.b == b).unwrap().eff,
                    _ => {}
                });
                if eff & PROC != 0 {
                    let h = "run the command before the `attempt`, or handle its failure without rollback";
                    self.diag(Diag::new("E111", s.span, "`proc` cannot be undone, so it cannot run inside `attempt`").hint(h));
                }
                self.scopes.push(HashMap::new());
                let err = if n == "_" { None } else { Some(self.declare(n, Ty::Str, false, None, s.span)) };
                let els = self.block(els);
                self.scopes.pop();
                let keep = saved.iter().map(|&slot| Keep { slot, parts: vec![] }).collect();
                HS::Attempt { body, err, els, saved, keep, eff, br }
            }
            StmtKind::Assert(e) => {
                let t = self.src.text(e.span).to_string();
                // An assertion is meant never to be false.
                self.asserting = true;
                let h = self.want(e, &Ty::Bool);
                self.asserting = false;
                HS::Assert(h, t.into())
            }
            StmtKind::Expr(e) => {
                self.alias_rule(&[e]);
                let h = self.expr(e, None);
                let pure = match &h.k {
                    HK::Call(f, a) => self.sigs[*f].eff == 0 && !a.iter().any(|a| matches!(a, HArg::Mut(_))),
                    HK::Builtin(b, a) => {
                        BUILTINS.iter().find(|x| x.b == *b).unwrap().eff == 0 && !a.iter().any(|a| matches!(a, HArg::Mut(_)))
                    }
                    HK::Hole(_) => false,
                    _ => true,
                };
                if pure && h.ty != Ty::Err && h.ty != Ty::Unit {
                    let mut d = Diag::new("E112", s.span, "this value is not used");
                    d = if last && self.scopes.len() == 2 && h.ty == self.sigs[self.cur].ret && self.spec == Spec::Body {
                        d.fix(s.span.start(), "return ")
                    } else {
                        d.hint("bind it with `let`, `return` it, or delete it")
                    };
                    self.diag(d);
                }
                if h.ty == Ty::Err && matches!(e.k, ExprKind::Hole(_)) {
                    return None;
                }
                HS::Expr(h)
            }
        };
        Some(HStmt { k, line })
    }

    fn need_fails(&mut self, s: Span, what: &str) {
        if self.attempts > 0 || self.spec == Spec::Ex {
            return;
        }
        if self.spec != Spec::Body {
            return self.e("E113", s, "contracts cannot use operations that fail");
        }
        let sig = &self.sigs[self.cur];
        if !sig.fails {
            let end = sig.sig_end;
            let d = Diag::new("E113", s, format!("{} needs an enclosing `attempt`, or a function marked `fails`", what));
            self.diag(d.fix(end, " fails"));
        }
    }

    fn need_effects(&mut self, s: Span, eff: u8, what: &str) {
        if eff == 0 || self.spec == Spec::Ex {
            return;
        }
        if self.spec != Spec::Body {
            return self.e("E114", s, format!("contracts must be pure, but {} has effects", what));
        }
        let sig = &self.sigs[self.cur];
        let miss = eff & !sig.eff;
        if miss != 0 {
            let n = effect_names(miss).join(", ");
            let end = sig.sig_end;
            // One fix per effect so that identical fixes from other calls merge.
            let mut d = Diag::new("E114", s, format!("{} uses {}, which `{}` does not declare", what, n, self.p.fns[self.cur].name));
            if sig.has_effects {
                let known = effect_names(sig.eff).join(", ");
                d = d.hint(format!("declare `uses {}, {}`", known, n));
                if !sig.fails {
                    d = d.fix(end, format!(", {}", n));
                }
            } else if sig.fails {
                let fl = Span { lo: end.lo - "fails".len() as u32, hi: end.lo, ..end };
                d = if self.src.text(fl) == "fails" { d.fix(fl.start(), format!("uses {} ", n)) } else { d };
            } else {
                d = d.fix(end, format!(" uses {}", n));
            }
            self.diag(d);
        }
    }

    fn pats(&mut self, ps: &[Pat], t: &Ty) -> Vec<HPat> {
        let many = ps.len() > 1;
        ps.iter().map(|p| self.pat(p, t, many)).collect()
    }

    fn pat(&mut self, p: &Pat, t: &Ty, many: bool) -> HPat {
        let mismatch = |c: &mut Self, what: &str| {
            if *t != Ty::Err {
                let t = c.p.ty(t);
                c.e("E101", p.span, format!("pattern {} cannot match a value of type {}", what, t));
            }
            HPat::Wild
        };
        match (&p.k, t) {
            (PatKind::Wild, _) => HPat::Wild,
            (PatKind::Int(i), Ty::Int) => HPat::Int(*i),
            (PatKind::Str(i), Ty::Str) => HPat::Str(Rc::new(Text::from(i.clone()))),
            (PatKind::Bool(i), Ty::Bool) => HPat::Bool(*i),
            (PatKind::Name(n, None), Ty::Opt(_)) if n == "none" => HPat::None,
            (PatKind::Name(n, Some(b)), Ty::Opt(t)) if n == "some" && b.len() == 1 => {
                HPat::Some(if b[0] == "_" || many { None } else { Some(self.declare(&b[0], (**t).clone(), false, None, p.span)) })
            }
            (PatKind::Name(n, b), Ty::Enum(e)) => {
                let Some(tag) = self.p.enums[*e].variants.iter().position(|v| v.0 == *n) else {
                    let en = &self.p.enums[*e];
                    let names: Vec<&str> = en.variants.iter().map(|v| v.0.as_str()).collect();
                    let near = closest(n, names.iter().copied()).map(String::from);
                    let mut d = Diag::new("E100", p.span, format!("`{}` is not a variant of {} ({})", n, en.name, names.join(", ")));
                    if let (Some(c), None) = (near, b) {
                        d = d.hint(format!("did you mean `{}`?", c));
                    }
                    self.diag(d);
                    return HPat::Wild;
                };
                let tys = self.p.enums[*e].variants[tag].1.clone();
                let b = b.clone().unwrap_or_default();
                if b.len() != tys.len() {
                    self.e("E115", p.span, format!("`{}` carries {} value(s), the pattern binds {}", n, tys.len(), b.len()));
                    for x in &b {
                        if x != "_" {
                            self.declare(x, Ty::Err, false, None, p.span);
                        }
                    }
                    return HPat::Wild;
                }
                if many && b.iter().any(|x| x != "_") {
                    self.e("E115", p.span, "alternatives joined with `|` cannot bind names");
                }
                let slots = b.iter().zip(tys).map(|(x, t)| if x == "_" { None } else { Some(self.declare(x, t, false, None, p.span)) }).collect();
                HPat::Variant(tag, slots)
            }
            (PatKind::Name(n, b), _) => {
                let r = mismatch(self, &format!("`{}`", n));
                for x in b.iter().flatten().filter(|x| *x != "_") {
                    self.declare(x, Ty::Err, false, None, p.span);
                }
                r
            }
            _ => mismatch(self, "literal"),
        }
    }

    fn exhaustive<'p>(&mut self, t: &Ty, ps: impl Iterator<Item = &'p HPat>, s: Span) {
        let (mut wild, mut tags, mut some, mut none, mut tr, mut fl) = (false, HashSet::new(), false, false, false, false);
        for p in ps {
            match p {
                HPat::Wild => wild = true,
                HPat::Variant(t, _) => {
                    tags.insert(*t);
                }
                HPat::Some(_) => some = true,
                HPat::None => none = true,
                HPat::Bool(true) => tr = true,
                HPat::Bool(false) => fl = true,
                _ => {}
            }
        }
        if wild {
            return;
        }
        let miss: Vec<String> = match t {
            Ty::Enum(e) => {
                self.p.enums[*e].variants.iter().enumerate().filter(|(i, _)| !tags.contains(i)).map(|(_, v)| v.0.clone()).collect()
            }
            Ty::Opt(_) => [(some, "some(x)"), (none, "none")].iter().filter(|x| !x.0).map(|x| x.1.into()).collect(),
            Ty::Bool => [(tr, "true"), (fl, "false")].iter().filter(|x| !x.0).map(|x| x.1.into()).collect(),
            Ty::Err => vec![],
            _ => vec!["_".into()],
        };
        if !miss.is_empty() {
            self.e("E116", s.start(), format!("match does not cover: {}", miss.join(", ")));
        }
    }

    fn place(&mut self, e: &Expr, assign: bool) -> Option<HPlace> {
        let line = self.line(e.span);
        match &e.k {
            ExprKind::Var(n) => {
                let Some(l) = self.find(n) else {
                    self.unknown(n, e.span);
                    return None;
                };
                let (slot, mutable, kw, is_param) = (l.slot, l.mutable, l.kw, l.is_param);
                let ty = self.slots[slot].ty.clone();
                if !mutable {
                    let what = if assign { "assign to" } else { "modify" };
                    let d = Diag::new("E117", e.span, format!("cannot {} `{}`: it is not mutable", what, n));
                    self.diag(match kw {
                        Some(k) => d.fix(k, "var"),
                        None if is_param => d.hint(format!("copy it first (`var x = {}`), or declare the parameter `mut {}`", n, n)),
                        None => d.hint("loop and pattern variables are read-only; copy into a `var`"),
                    });
                }
                Some(HPlace { root: slot, root_ty: ty, path: vec![], line })
            }
            ExprKind::Field(b, n, ns) => {
                let mut p = self.place(b, assign)?;
                let t = p.ty().clone();
                let (i, ft) = self.field(&t, n, *ns)?;
                p.path.push((HProj::Field(i), ft));
                Some(p)
            }
            ExprKind::Index(b, i) => {
                let mut p = self.place(b, assign)?;
                match p.ty().clone() {
                    Ty::Arr(t) => {
                        let i = self.want(i, &Ty::Int);
                        p.path.push((HProj::Index(i), (*t).clone()));
                    }
                    Ty::Map(k, v) => {
                        let i = self.want(i, &k);
                        p.path.push((HProj::Key(i), (*v).clone()));
                    }
                    Ty::Err => return None,
                    t => {
                        let t = self.p.ty(&t);
                        self.e("E101", e.span, format!("cannot assign into {}; strings are immutable, build a new one", t));
                        return None;
                    }
                }
                Some(p)
            }
            _ => {
                self.e("E117", e.span, "this is not something that can be modified; use a variable, a field or an element");
                None
            }
        }
    }

    fn field(&mut self, t: &Ty, n: &str, s: Span) -> Option<(usize, Ty)> {
        match t {
            Ty::Struct(i) => {
                let st = &self.p.structs[*i];
                if let Some(k) = st.fields.iter().position(|f| f.0 == n) {
                    return Some((k, st.fields[k].1.clone()));
                }
                let names: Vec<&str> = st.fields.iter().map(|f| f.0.as_str()).collect();
                let near = closest(n, names.iter().copied()).map(String::from);
                let mut d = Diag::new("E100", s, format!("{} has no field `{}` (fields: {})", st.name, n, names.join(", ")));
                if let Some(c) = near {
                    d = d.hint(format!("did you mean `{}`?", c));
                }
                self.diag(d);
                None
            }
            Ty::Err => None,
            t => {
                let map = matches!(t, Ty::Map(k, _) if **k == Ty::Str);
                let t = self.p.ty(t);
                let mut d = Diag::new("E100", s, format!("{} has no fields", t));
                if map {
                    d = d.hint(format!("index it: m[\"{0}\"], or get(m, \"{0}\") for an optional", n));
                }
                self.diag(d);
                None
            }
        }
    }

    fn unknown(&mut self, n: &str, s: Span) {
        let mut pool: Vec<String> = self.scopes.iter().flat_map(|s| s.keys().cloned()).collect();
        pool.extend(self.consts.keys().cloned());
        pool.sort();
        let mut d = Diag::new("E100", s, format!("unknown name `{}`", n));
        if let Some(c) = closest(n, pool.iter().map(|s| s.as_str())) {
            d = d.hint(format!("did you mean `{}`?", c));
        } else if self.fns.contains_key(n) || BUILTINS.iter().any(|b| b.name == n) {
            d = d.hint("functions are not values; call it, or pass its name to sort_by");
        } else if n == "result" {
            d = d.hint("`result` exists only in `post`");
        }
        self.diag(d);
    }

    /// Check `e` against a known type.
    fn want(&mut self, e: &Expr, t: &Ty) -> HExpr {
        let h = self.expr(e, Some(t));
        if h.ty == *t || h.ty == Ty::Err || *t == Ty::Err {
            return h;
        }
        let (a, b) = (self.p.ty(t), self.p.ty(&h.ty));
        let mut d = Diag::new("E101", e.span, format!("expected {}, found {}", a, b));
        let txt = self.src.text(e.span);
        let wrap = |f: &str| format!("{}({})", f, txt);
        d = match (t, &h.ty) {
            (Ty::Float, Ty::Int) => match e.k {
                ExprKind::Int(_) => d.fix(e.span.end(), ".0"),
                _ => d.fix(e.span, wrap("to_float")),
            },
            (Ty::Int, Ty::Float) => d.hint("to_int(x) truncates toward zero; there is no implicit conversion"),
            (Ty::Str, Ty::Int | Ty::Float | Ty::Bool) => d.fix(e.span, wrap("to_str")),
            (Ty::Opt(i), x) if **i == *x => d.fix(e.span, wrap("some")),
            (x, Ty::Opt(i)) if **i == *x => d.hint("handle `none`: `x ?? default`, `match`, or `unwrap(x)`"),
            (Ty::Bool, Ty::Int) => d.hint("conditions are bool; compare explicitly, e.g. `x != 0`"),
            (Ty::Int, Ty::Str) => d.hint("parse_int(s) returns int?; 'x' is the code of a character"),
            _ => d,
        };
        self.diag(d);
        HExpr { ty: Ty::Err, ..h }
    }

    /// A condition: both outcomes of each of its clauses count for coverage.
    fn cond(&mut self, e: &Expr) -> HExpr {
        let mut h = self.want(e, &Ty::Bool);
        self.clauses(&mut h, e);
        h
    }

    fn expr(&mut self, e: &Expr, exp: Option<&Ty>) -> HExpr {
        let line = self.line(e.span);
        let mk = |k: HK, ty: Ty| HExpr { k, ty, line, trust: false, seen: None };
        let bad = || HExpr { k: HK::Int(0), ty: Ty::Err, line, trust: false, seen: None };
        match &e.k {
            ExprKind::Int(i) => {
                if exp == Some(&Ty::Float) && !e.paren {
                    self.diag(Diag::new("E101", e.span, "expected float, found int").fix(e.span.end(), ".0"));
                    return mk(HK::Float(*i as f64), Ty::Float);
                }
                mk(HK::Int(*i), Ty::Int)
            }
            ExprKind::Float(i) => mk(HK::Float(*i), Ty::Float),
            ExprKind::Bool(i) => mk(HK::Bool(*i), Ty::Bool),
            ExprKind::Str(i) => mk(HK::Str(Rc::new(Text::from(i.clone()))), Ty::Str),
            ExprKind::FStr(ps) => {
                let mut out = vec![];
                for p in ps {
                    out.push(match p {
                        FPart::Lit(l) => mk(HK::Str(Rc::new(Text::from(l.clone()))), Ty::Str),
                        FPart::Expr(e) => self.expr(e, None),
                    });
                }
                mk(HK::Concat(out), Ty::Str)
            }
            ExprKind::NoneLit => match exp {
                Some(t @ Ty::Opt(_)) => mk(HK::NoneV, t.clone()),
                Some(Ty::Err) => bad(),
                Some(t) => {
                    let t = self.p.ty(t);
                    self.e("E101", e.span, format!("expected {}, found none", t));
                    bad()
                }
                None => {
                    self.e("E118", e.span, "the type of `none` is unknown here; annotate: `let x: int? = none`");
                    bad()
                }
            },
            ExprKind::Var(n) => {
                if let Some(l) = self.find(n) {
                    let s = l.slot;
                    let t = self.slots[s].ty.clone();
                    return mk(HK::Local(s), t);
                }
                if let Some(&(en, tag)) = self.variants.get(n) {
                    let want = self.p.enums[en].variants[tag].1.len();
                    if want != 0 {
                        self.e("E115", e.span, format!("`{}` carries {} value(s): {}(...)", n, want, n));
                        return bad();
                    }
                    return mk(HK::Variant(en, tag, vec![]), Ty::Enum(en));
                }
                if let Some((c, depth)) = self.consts.get(n).cloned() {
                    if depth > 8 {
                        self.e("E100", e.span, format!("constant `{}` refers to itself", n));
                        return bad();
                    }
                    self.consts.get_mut(n).unwrap().1 += 1;
                    let h = self.expr(&c, exp);
                    self.consts.get_mut(n).unwrap().1 -= 1;
                    return HExpr { line, ..h };
                }
                self.unknown(n, e.span);
                bad()
            }
            ExprKind::Hole(n) => {
                let Some(t) = exp else {
                    self.e("E118", e.span, "the type of this hole is unknown; use it where a type is expected, e.g. `let x: int = ?x`");
                    return bad();
                };
                let mut scope: Vec<usize> = self.scopes.iter().flat_map(|s| s.values().map(|l| l.slot)).collect();
                scope.sort();
                self.p.holes.push(HoleInfo { name: n.clone(), ty: t.clone(), func: self.cur, at: self.src.at(e.span), scope });
                mk(HK::Hole(self.p.holes.len() - 1), t.clone())
            }
            ExprKind::Try(c) => {
                if !matches!(c.k, ExprKind::Call(..)) {
                    self.e("E119", e.span, "`?` follows a call to a function that `fails`");
                    return self.expr(c, exp);
                }
                self.call(c, exp, true)
            }
            ExprKind::Call(..) => self.call(e, exp, false),
            ExprKind::Un(op, x) => match op {
                UnOp::Not => {
                    let h = self.cond(x);
                    mk(HK::Not(Box::new(h)), Ty::Bool)
                }
                UnOp::BitNot => {
                    let h = self.want(x, &Ty::Int);
                    mk(HK::BitNot(Box::new(h)), Ty::Int)
                }
                UnOp::Neg => {
                    let h = self.expr(x, exp);
                    let t = h.ty.clone();
                    if !matches!(t, Ty::Int | Ty::Float | Ty::Err) {
                        let t = self.p.ty(&t);
                        self.e("E101", x.span, format!("cannot negate {}", t));
                        return bad();
                    }
                    mk(HK::Neg(Box::new(h)), t)
                }
            },
            ExprKind::Bin(op, a, b) => self.binary(e, *op, a, b, exp),
            ExprKind::Index(b, i) => {
                let h = self.expr(b, None);
                match h.ty.clone() {
                    Ty::Arr(t) => {
                        let i = self.want(i, &Ty::Int);
                        mk(HK::Index(Box::new(h), Box::new(i)), (*t).clone())
                    }
                    Ty::Map(k, v) => {
                        let i = self.want(i, &k);
                        mk(HK::Key(Box::new(h), Box::new(i)), (*v).clone())
                    }
                    Ty::Str => {
                        let (s, t) = (self.src.text(b.span), self.src.text(i.span));
                        let new = format!("code({}, {})", s, t);
                        let d = Diag::new("E101", e.span, "strings are indexed with code(s, i) -> int, or slice(s, i, i + 1) -> str");
                        self.diag(d.fix(e.span, new));
                        let i = self.want(i, &Ty::Int);
                        mk(HK::Builtin(B::Code, vec![HArg::Val(h), HArg::Val(i)]), Ty::Int)
                    }
                    Ty::Err => {
                        self.expr(i, None);
                        bad()
                    }
                    t => {
                        let t = self.p.ty(&t);
                        self.e("E101", e.span, format!("cannot index {}", t));
                        bad()
                    }
                }
            }
            ExprKind::Field(b, n, ns) => {
                // `Shape.Circle` written for `Circle`.
                if let ExprKind::Var(en) = &b.k {
                    if self.find(en).is_none() && matches!(self.names.get(en), Some(Ty::Enum(_))) && self.variants.contains_key(n) {
                        let s = Span { hi: ns.lo, ..b.span };
                        self.diag(Diag::new("E010", s, "variants are written without the enum name").fix(s, ""));
                        return self.expr(&Expr { k: ExprKind::Var(n.clone()), span: *ns, paren: false }, exp);
                    }
                }
                let h = self.expr(b, None);
                match self.field(&h.ty.clone(), n, *ns) {
                    Some((i, t)) => mk(HK::Field(Box::new(h), i), t),
                    None => bad(),
                }
            }
            ExprKind::Arr(xs) => {
                let mut t = match exp {
                    Some(Ty::Arr(t)) => Some((**t).clone()),
                    _ => None,
                };
                let mut out = vec![];
                for x in xs {
                    let h = match &t {
                        Some(t) => self.want(x, t),
                        None => self.expr(x, None),
                    };
                    if t.is_none() && h.ty != Ty::Err {
                        t = Some(h.ty.clone());
                    }
                    out.push(h);
                }
                match t {
                    Some(Ty::Unit) => {
                        self.e("E101", e.span, "array elements must be values");
                        bad()
                    }
                    Some(t) => mk(HK::Arr(out), Ty::Arr(Rc::new(t))),
                    None => {
                        if xs.is_empty() && exp != Some(&Ty::Err) {
                            self.e("E118", e.span, "the element type of `[]` is unknown here; annotate: `var xs: [int] = []`");
                        }
                        bad()
                    }
                }
            }
            ExprKind::Map(xs) => {
                let (mut kt, mut vt) = match exp {
                    Some(Ty::Map(k, v)) => (Some((**k).clone()), Some((**v).clone())),
                    _ => (None, None),
                };
                let mut out = vec![];
                for (k, v) in xs {
                    let k2 = match &kt {
                        Some(t) => self.want(k, t),
                        None => self.expr(k, None),
                    };
                    let v2 = match &vt {
                        Some(t) => self.want(v, t),
                        None => self.expr(v, None),
                    };
                    if !matches!(k2.ty, Ty::Int | Ty::Str | Ty::Bool | Ty::Err) {
                        self.e("E105", k.span, "map keys are int, str or bool");
                    }
                    kt.get_or_insert(k2.ty.clone());
                    vt.get_or_insert(v2.ty.clone());
                    out.push((k2, v2));
                }
                match (kt, vt) {
                    (Some(k), Some(v)) => mk(HK::Map(out), Ty::Map(Rc::new(k), Rc::new(v))),
                    _ => {
                        self.e("E118", e.span, "the type of `{}` is unknown here; annotate: `var m: {str: int} = {}`");
                        bad()
                    }
                }
            }
            ExprKind::Struct(n, ns, fs) => {
                let Some(Ty::Struct(id)) = self.names.get(n).cloned() else {
                    let pool: Vec<String> = self.p.structs.iter().map(|s| s.name.clone()).collect();
                    let mut d = Diag::new("E100", *ns, format!("unknown struct `{}`", n));
                    if let Some(c) = closest(n, pool.iter().map(|s| s.as_str())) {
                        d = d.hint(format!("did you mean `{}`?", c));
                    }
                    self.diag(d);
                    return bad();
                };
                let decl = self.p.structs[id].fields.clone();
                let mut vals: Vec<Option<HExpr>> = decl.iter().map(|_| None).collect();
                for (f, fs, v) in fs {
                    match self.field(&Ty::Struct(id), f, *fs) {
                        Some((i, t)) => {
                            if vals[i].is_some() {
                                self.e("E102", *fs, format!("field `{}` is given twice", f));
                            }
                            vals[i] = Some(self.want(v, &t));
                        }
                        None => {
                            self.expr(v, None);
                        }
                    }
                }
                let miss: Vec<&str> = decl.iter().zip(&vals).filter(|(_, v)| v.is_none()).map(|(d, _)| d.0.as_str()).collect();
                if !miss.is_empty() {
                    self.e("E120", e.span, format!("missing fields of {}: {}", n, miss.join(", ")));
                    return HExpr { ty: Ty::Struct(id), ..bad() };
                }
                mk(HK::Struct(id, vals.into_iter().flatten().collect()), Ty::Struct(id))
            }
            ExprKind::If(c, a, b) => {
                let c = self.cond(c);
                let a = self.expr(a, exp);
                let t = if a.ty == Ty::Err { exp.cloned().unwrap_or(Ty::Err) } else { a.ty.clone() };
                let b = self.want(b, &t);
                mk(HK::If(Box::new(c), Box::new(a), Box::new(b)), t)
            }
            ExprKind::Match(x, arms) => {
                let h = self.expr(x, None);
                let br = self.arm_branches(arms.iter().map(|a| a.0[0].span));
                let mut t = exp.cloned();
                let mut out = vec![];
                for (ps, v) in arms {
                    self.scopes.push(HashMap::new());
                    let ps = self.pats(ps, &h.ty);
                    let v = match &t {
                        Some(t) => self.want(v, t),
                        None => self.expr(v, None),
                    };
                    self.scopes.pop();
                    if t.is_none() && v.ty != Ty::Err {
                        t = Some(v.ty.clone());
                    }
                    out.push((ps, v));
                }
                self.exhaustive(&h.ty, out.iter().flat_map(|a| a.0.iter()), e.span);
                mk(HK::Match(Box::new(h), out, br), t.unwrap_or(Ty::Err))
            }
        }
    }

    fn binary(&mut self, e: &Expr, op: BinOp, a: &Expr, b: &Expr, exp: Option<&Ty>) -> HExpr {
        use BinOp::*;
        let line = self.line(e.span);
        let mk = |k: HK, ty: Ty| HExpr { k, ty, line, trust: false, seen: None };
        let bad = || HExpr { k: HK::Int(0), ty: Ty::Err, line, trust: false, seen: None };
        match op {
            And | Or => {
                let a = Box::new(self.cond(a));
                let b = Box::new(self.cond(b));
                return mk(if op == And { HK::And(a, b) } else { HK::Or(a, b) }, Ty::Bool);
            }
            Coalesce => {
                let want = exp.map(|t| Ty::Opt(Rc::new(t.clone())));
                let l = self.expr(a, want.as_ref());
                let t = match &l.ty {
                    Ty::Opt(t) => (**t).clone(),
                    Ty::Err => {
                        self.expr(b, exp);
                        return bad();
                    }
                    t => {
                        let t = self.p.ty(t);
                        self.e("E101", a.span, format!("`??` needs an optional on the left, found {}", t));
                        return bad();
                    }
                };
                let br = self.branch(e.span, "default used");
                let r = self.want(b, &t);
                return mk(HK::Coalesce(Box::new(l), Box::new(r), br), t);
            }
            _ => {}
        }
        if op.is_bit() {
            let a = Box::new(self.want(a, &Ty::Int));
            let b = Box::new(self.want(b, &Ty::Int));
            return mk(HK::Bin(op, a, b), Ty::Int);
        }
        // Let a literal or `none`/`[]` take its type from the other side.
        let flexible = |e: &Expr| matches!(&e.k, ExprKind::NoneLit | ExprKind::Hole(_)) || matches!(&e.k, ExprKind::Arr(x) if x.is_empty()) || matches!(&e.k, ExprKind::Map(x) if x.is_empty());
        let down = if op.is_cmp() { None } else { exp };
        let (l, r);
        if flexible(a) && !flexible(b) {
            r = self.expr(b, down);
            l = self.want(a, &r.ty.clone());
        } else {
            l = self.expr(a, down);
            let int_lit = |e: &Expr| matches!(e.k, ExprKind::Int(_));
            if l.ty == Ty::Int && int_lit(a) {
                let r0 = self.expr(b, None);
                if r0.ty == Ty::Float {
                    self.diag(Diag::new("E101", a.span, "expected float, found int").fix(a.span.end(), ".0"));
                    return mk(HK::Int(0), Ty::Err);
                }
                r = r0;
            } else if flexible(b) || int_lit(b) || matches!(l.ty, Ty::Opt(_) | Ty::Arr(_) | Ty::Map(..)) {
                r = self.expr(b, Some(&l.ty.clone()));
            } else {
                r = self.expr(b, None);
            }
        }
        if l.ty == Ty::Err || r.ty == Ty::Err {
            return if op.is_cmp() { HExpr { ty: Ty::Bool, ..bad() } } else { bad() };
        }
        if l.ty != r.ty {
            let (x, y) = (self.p.ty(&l.ty), self.p.ty(&r.ty));
            let mut d = Diag::new("E101", e.span, format!("`{}` needs both sides to have one type, found {} and {}", op.text(), x, y));
            let conv = |e: &Expr, f: &str| format!("{}({})", f, self.src.text(e.span));
            d = match (&l.ty, &r.ty) {
                (Ty::Int, Ty::Float) => d.fix(a.span, conv(a, "to_float")),
                (Ty::Float, Ty::Int) => d.fix(b.span, conv(b, "to_float")),
                (Ty::Str, Ty::Int | Ty::Float | Ty::Bool) if op == Add => d.fix(b.span, conv(b, "to_str")),
                (Ty::Int | Ty::Float | Ty::Bool, Ty::Str) if op == Add => d.fix(a.span, conv(a, "to_str")),
                (Ty::Opt(t), x) if **t == *x && op.is_cmp() => d.fix(b.span, conv(b, "some")),
                (Ty::Opt(_), _) | (_, Ty::Opt(_)) => d.hint("handle `none` first: `(x ?? default)`"),
                _ => d,
            };
            self.diag(d);
            return if op.is_cmp() { HExpr { ty: Ty::Bool, ..bad() } } else { bad() };
        }
        let t = l.ty.clone();
        let ok = match op {
            Eq | Ne => t != Ty::Unit,
            Lt | Le | Gt | Ge => matches!(t, Ty::Int | Ty::Float | Ty::Str),
            Add => matches!(t, Ty::Int | Ty::Float | Ty::Str | Ty::Arr(_)),
            _ => matches!(t, Ty::Int | Ty::Float),
        };
        if !ok {
            let t = self.p.ty(&t);
            self.e("E101", e.span, format!("`{}` does not work on {}", op.text(), t));
            return bad();
        }
        let rt = if op.is_cmp() { Ty::Bool } else { t };
        let mut h = mk(HK::Bin(op, Box::new(l), Box::new(r)), rt);
        if op.is_cmp() {
            self.clauses(&mut h, e);
        }
        h
    }

    fn call(&mut self, e: &Expr, exp: Option<&Ty>, tried: bool) -> HExpr {
        let ExprKind::Call(n, ns, args) = &e.k else { unreachable!() };
        let line = self.line(e.span);
        let mk = |k: HK, ty: Ty| HExpr { k, ty, line, trust: false, seen: None };
        let bad = || HExpr { k: HK::Int(0), ty: Ty::Err, line, trust: false, seen: None };
        if n == "some" {
            if args.len() != 1 {
                self.e("E115", e.span, "some(x) takes one value");
                return bad();
            }
            let inner = match exp {
                Some(Ty::Opt(t)) => self.want(&args[0].e, t),
                _ => self.expr(&args[0].e, None),
            };
            let t = Ty::Opt(Rc::new(inner.ty.clone()));
            if inner.ty == Ty::Err {
                return bad();
            }
            return mk(HK::Some(Box::new(inner)), t);
        }
        if n == "old" {
            if self.spec != Spec::Post {
                self.e("E110", e.span, "`old(...)` exists only in `post`");
                return bad();
            }
            if let [Arg { e: inner, .. }] = &args[..] {
                // Evaluate the expression with `mut` parameters standing for their entry values.
                let mut names = vec![];
                vars(inner, false, &mut names);
                let mut scope = HashMap::new();
                for (k, p) in self.sigs[self.cur].params.clone().into_iter().enumerate() {
                    if !p.2 || !names.iter().any(|n| n.0 == p.0) {
                        continue;
                    }
                    let slot = match self.olds[k] {
                        Some(s) => s,
                        None => {
                            let s = self.slot(&format!("old({})", p.0), p.1.clone());
                            self.olds[k] = Some(s);
                            s
                        }
                    };
                    scope.insert(p.0, Local { slot, mutable: false, kw: None, is_param: false });
                }
                if let Some(r) = names.iter().find(|n| n.0 == "result") {
                    self.e("E115", r.2, "`result` has no old value");
                    return bad();
                }
                self.scopes.push(scope);
                let h = self.expr(inner, exp);
                self.scopes.pop();
                return h;
            }
            self.e("E115", e.span, "old(e) takes one expression");
            return bad();
        }
        if let Some(&(en, tag)) = self.variants.get(n) {
            let tys = self.p.enums[en].variants[tag].1.clone();
            if tys.len() != args.len() {
                self.e("E115", e.span, format!("`{}` carries {} value(s), {} given", n, tys.len(), args.len()));
                return HExpr { ty: Ty::Enum(en), ..bad() };
            }
            let vals = args.iter().zip(&tys).map(|(a, t)| self.want(&a.e, t)).collect();
            return mk(HK::Variant(en, tag, vals), Ty::Enum(en));
        }
        if let Some(&f) = self.fns.get(n) {
            if self.spec == Spec::Body || self.spec == Spec::Ex || f != self.cur {
                self.calls.push(f);
            }
            let ps = self.sigs[f].params.clone();
            let (ret, eff, fails) = (self.sigs[f].ret.clone(), self.sigs[f].eff, self.sigs[f].fails);
            if ps.len() != args.len() {
                let sig = self.p.sig(&self.p.fns[f]);
                self.diag(Diag::new("E115", e.span, format!("`{}` takes {} argument(s), {} given", n, ps.len(), args.len())).hint(sig));
                return HExpr { ty: ret, ..bad() };
            }
            let mut out = vec![];
            for (a, (pn, t, m)) in args.iter().zip(&ps) {
                match self.arg(a, t, *m, pn) {
                    Some(a) => out.push(a),
                    None => return HExpr { ty: ret, ..bad() },
                }
            }
            self.need_effects(e.span, eff, &format!("`{}`", n));
            self.tried(e, n, fails, tried);
            return mk(HK::Call(f, out), ret);
        }
        let Some(bi) = BUILTINS.iter().find(|b| b.name == n) else {
            // Names from other languages. A program may have functions of its own with these names.
            let ours = match n.as_str() {
                "Some" => "some",
                "println" | "printf" | "puts" | "echo" => "print",
                "str" | "String" | "repr" => "to_str",
                "int" => "to_int",
                "float" => "to_float",
                "length" | "size" => "len",
                "append" => "push",
                _ => "",
            };
            if !ours.is_empty() {
                self.diag(Diag::new("E010", *ns, format!("the function is `{}`", ours)).fix(*ns, ours));
                return self.call(&Expr { k: ExprKind::Call(ours.into(), *ns, args.clone()), ..e.clone() }, exp, tried);
            }
            let mut d = Diag::new("E100", *ns, format!("unknown function `{}`", n));
            if n == "byte" {
                // Its old name. Positions were bytes then, those of `len` and `slice` as well.
                d = d.fix(*ns, "code").hint("code(s, i) goes with `len` and `slice`, which count characters; byte_at(s, i) goes with `byte_len` and `byte_slice`");
            }
            let pool = self.fns.keys().map(|s| s.as_str()).chain(BUILTINS.iter().map(|b| b.name));
            let mut pool: Vec<&str> = pool.collect();
            pool.sort();
            let hint = match n.as_str() {
                "input" | "readline" => Some("read_line() -> str?"),
                "open" => Some("read_file(path)? and write_file(path, text)?"),
                "map" | "filter" | "reduce" | "sum" | "any" | "all" => Some("write a loop; there are no closures"),
                "ord" | "char_at" | "charAt" | "charCodeAt" | "codePointAt" => Some("code(s, i) -> int is the character at position i; 'x' is the code of a literal one"),
                "format" => Some("use an f-string: f\"x = {x}\""),
                "range" => Some("for i in lo..hi {"),
                "panic" | "exit" | "error" => Some("`fail \"reason\"` for recoverable errors, `assert cond` for bugs"),
                "parse" => Some("parse_int(s) -> int?, parse_float(s) -> float?"),
                "enumerate" => Some("for i in 0..len(xs) { let x = xs[i] ..."),
                _ => None,
            };
            if let Some(h) = hint {
                d = d.hint(h);
            } else if let Some(c) = closest(n, pool.into_iter()) {
                d = d.hint(format!("did you mean `{}`?", c));
            }
            self.diag(d);
            for a in args {
                self.expr(&a.e, None);
            }
            return bad();
        };
        if bi.b == B::Trust {
            if args.len() != 1 || args[0].mutable {
                self.e("E115", e.span, format!("the form is {}", bi.sig));
                return bad();
            }
            return HExpr { trust: true, line, ..self.expr(&args[0].e, exp) };
        }
        let r = self.builtin(bi, e, args, exp);
        self.need_effects(e.span, bi.eff, &format!("`{}`", n));
        self.tried(e, n, bi.fails, tried);
        match r {
            Some((a, t)) => mk(HK::Builtin(bi.b, a), t),
            None => bad(),
        }
    }

    fn tried(&mut self, e: &Expr, n: &str, fails: bool, tried: bool) {
        if fails && !tried {
            // An `ex ... fails` states the outcome instead of propagating it.
            if self.spec == Spec::Ex {
                return;
            }
            self.diag(Diag::new("E119", e.span, format!("`{}` can fail; mark the call with `?`", n)).fix(e.span.end(), "?"));
        }
        if !fails && tried {
            self.diag(Diag::new("E119", e.span, format!("`{}` cannot fail; remove the `?`", n)).fix(Span { lo: e.span.hi, hi: e.span.hi + 1, ..e.span }, ""));
            return;
        }
        if fails {
            self.need_fails(e.span, &format!("`{}`", n));
        }
    }

    fn arg(&mut self, a: &Arg, t: &Ty, m: bool, pn: &str) -> Option<HArg> {
        if m {
            // Examples may pass a plain value and ignore what becomes of it.
            if self.spec == Spec::Ex && !matches!(a.e.k, ExprKind::Var(_) | ExprKind::Index(..) | ExprKind::Field(..)) {
                let h = self.want(&a.e, t);
                let line = h.line;
                let slot = self.slot("_", t.clone());
                self.ex_lets.push(HStmt { k: HS::Let(slot, h), line });
                return Some(HArg::Mut(HPlace { root: slot, root_ty: t.clone(), path: vec![], line }));
            }
            if !a.mutable {
                self.diag(Diag::new("E121", a.e.span, format!("`{}` is modified by the call; write `mut`", pn)).fix(a.e.span.start(), "mut "));
            }
            let p = self.place(&a.e, false)?;
            if p.ty() != t && *t != Ty::Err {
                let (x, y) = (self.p.ty(t), self.p.ty(p.ty()));
                self.e("E101", a.e.span, format!("expected {}, found {}", x, y));
                return None;
            }
            Some(HArg::Mut(p))
        } else {
            if a.mutable {
                let s = Span { lo: a.e.span.lo - 4, hi: a.e.span.lo, ..a.e.span };
                let mut d = Diag::new("E121", a.e.span, format!("`{}` is not modified by the call; remove `mut`", pn));
                if self.src.text(s) == "mut " {
                    d = d.fix(s, "");
                }
                self.diag(d);
            }
            Some(HArg::Val(self.want(&a.e, t)))
        }
    }

    fn builtin(&mut self, bi: &Bi, e: &Expr, args: &[Arg], exp: Option<&Ty>) -> Option<(Vec<HArg>, Ty)> {
        use Ty::*;
        let inner = bi.sig.split('(').nth(1).unwrap().split(')').next().unwrap();
        let arity = if inner.is_empty() { 0 } else { inner.split(", ").count() };
        if args.len() != arity {
            self.diag(Diag::new("E115", e.span, format!("`{}` takes {} argument(s), {} given", bi.name, arity, args.len())).hint(bi.sig));
            return None;
        }
        let wrong = |c: &mut Self, i: usize, t: &Ty| {
            if *t != Err {
                let t = c.p.ty(t);
                c.diag(Diag::new("E101", args[i].e.span, format!("`{}` does not accept {}", bi.name, t)).hint(bi.sig));
            }
            None
        };
        let opt = |t: Ty| Opt(Rc::new(t));
        let arr = |t: Ty| Arr(Rc::new(t));
        // Fixed signatures.
        let fixed: Option<(&[Ty], Ty)> = match bi.b {
            B::Split => Some((&[Str, Str], arr(Str))),
            B::Trim | B::Upper | B::Lower => Some((&[Str], Str)),
            B::Replace => Some((&[Str, Str, Str], Str)),
            B::StartsWith | B::EndsWith => Some((&[Str, Str], Bool)),
            B::ParseInt => Some((&[Str], opt(Int))),
            B::ParseFloat => Some((&[Str], opt(Float))),
            B::Code | B::ByteAt => Some((&[Str, Int], Int)),
            B::ByteLen => Some((&[Str], Int)),
            B::ByteSlice => Some((&[Str, Int, Int], Str)),
            B::Chr => Some((&[Int], Str)),
            B::Fixed => Some((&[Float, Int], Str)),
            B::Sqrt | B::Floor | B::Ceil | B::Round | B::Sin | B::Cos | B::Exp | B::Ln => Some((&[Float], Float)),
            B::Atan2 => Some((&[Float, Float], Float)),
            B::ToFloat => Some((&[Int], Float)),
            B::ToInt => Some((&[Float], Int)),
            B::WrapAdd | B::WrapSub | B::WrapMul => Some((&[Int, Int], Int)),
            B::CheckedAdd | B::CheckedSub | B::CheckedMul => Some((&[Int, Int], opt(Int))),
            B::ReadLine => Some((&[], opt(Str))),
            B::Args => Some((&[], arr(Str))),
            B::ReadFile => Some((&[Str], Str)),
            B::WriteFile | B::AppendFile => Some((&[Str, Str], Unit)),
            B::FileExists => Some((&[Str], Bool)),
            B::ListDir => Some((&[Str], arr(Str))),
            B::RemoveFile => Some((&[Str], Unit)),
            B::NowMs => Some((&[], Int)),
            B::RandInt => Some((&[Int, Int], Int)),
            _ => None,
        };
        if let Some((ps, r)) = fixed {
            let out = args.iter().zip(ps).map(|(a, t)| self.arg(a, t, false, "it")).collect::<Option<Vec<_>>>()?;
            return Some((out, r));
        }
        match bi.b {
            B::Join | B::RunCmd => {
                let a = self.arg(&args[0], &arr(Str), false, "it")?;
                let b = self.arg(&args[1], &Str, false, "it")?;
                Some((vec![a, b], if bi.b == B::Join { Str } else { Struct(CMD_RESULT) }))
            }
            B::Print | B::Eprint | B::ToStr => {
                let h = self.expr(&args[0].e, None);
                if h.ty == Unit {
                    return wrong(self, 0, &Unit);
                }
                Some((vec![HArg::Val(h)], if bi.b == B::ToStr { Str } else { Unit }))
            }
            B::Push | B::Pop | B::Insert | B::RemoveAt | B::Swap | B::Sort | B::SortBy | B::Reverse => {
                if !args[0].mutable {
                    self.diag(Diag::new("E121", args[0].e.span, format!("`{}` modifies its argument; write `mut`", bi.name)).fix(args[0].e.span.start(), "mut "));
                }
                let p = self.place(&args[0].e, false)?;
                let pt = p.ty().clone();
                let Arr(t) = &pt else { return wrong(self, 0, &pt) };
                let t = (**t).clone();
                let mut out = vec![HArg::Mut(p)];
                let ret = match bi.b {
                    B::Push => {
                        out.push(self.arg(&args[1], &t, false, "it")?);
                        Unit
                    }
                    B::Pop => opt(t),
                    B::Insert => {
                        out.push(self.arg(&args[1], &Int, false, "it")?);
                        out.push(self.arg(&args[2], &t, false, "it")?);
                        Unit
                    }
                    B::RemoveAt => {
                        out.push(self.arg(&args[1], &Int, false, "it")?);
                        t
                    }
                    B::Swap => {
                        out.push(self.arg(&args[1], &Int, false, "it")?);
                        out.push(self.arg(&args[2], &Int, false, "it")?);
                        Unit
                    }
                    B::Sort => {
                        if !matches!(t, Int | Float | Str) {
                            let h = "sort_by(mut xs, key) sorts by a function's result";
                            let t = self.p.ty(&pt);
                            self.diag(Diag::new("E101", args[0].e.span, format!("`sort` does not order {}", t)).hint(h));
                            return None;
                        }
                        Unit
                    }
                    B::SortBy => {
                        let ExprKind::Var(k) = &args[1].e.k else {
                            self.diag(Diag::new("E101", args[1].e.span, "the key is the name of a function").hint(bi.sig));
                            return None;
                        };
                        let Some(&f) = self.fns.get(k) else {
                            self.e("E100", args[1].e.span, format!("unknown function `{}`", k));
                            return None;
                        };
                        let s = &self.sigs[f];
                        let ok = s.params.len() == 1 && s.params[0].1 == t && !s.params[0].2 && s.eff == 0 && !s.fails;
                        if !ok || !matches!(s.ret, Int | Float | Str) {
                            let t = self.p.ty(&t);
                            self.e("E101", args[1].e.span, format!("the key must be a pure fn({}) -> int, float or str", t));
                            return None;
                        }
                        self.calls.push(f);
                        out.push(HArg::Fun(f));
                        Unit
                    }
                    _ => Unit,
                };
                Some((out, ret))
            }
            B::Remove => {
                if !args[0].mutable {
                    self.diag(Diag::new("E121", args[0].e.span, "`remove` modifies its argument; write `mut`").fix(args[0].e.span.start(), "mut "));
                }
                let p = self.place(&args[0].e, false)?;
                let pt = p.ty().clone();
                let Map(k, _) = &pt else {
                    if matches!(pt, Arr(_)) {
                        self.diag(Diag::new("E101", args[0].e.span, "`remove` works on maps").hint("remove_at(mut xs, i) for arrays"));
                        return None;
                    }
                    return wrong(self, 0, &pt);
                };
                let a = self.arg(&args[1], k, false, "it")?;
                Some((vec![HArg::Mut(p), a], Unit))
            }
            B::Fill => {
                let n = self.arg(&args[0], &Int, false, "it")?;
                let h = match exp {
                    Some(Arr(t)) => self.want(&args[1].e, t),
                    _ => self.expr(&args[1].e, None),
                };
                if matches!(h.ty, Err | Unit) {
                    return None;
                }
                let t = arr(h.ty.clone());
                Some((vec![n, HArg::Val(h)], t))
            }
            B::Len | B::Slice | B::Contains | B::IndexOf | B::Get | B::Keys | B::Values | B::Unwrap | B::IsSome | B::Abs | B::Min | B::Max | B::Pow => {
                let down = match (bi.b, exp) {
                    (B::Slice | B::Abs | B::Min | B::Max | B::Pow, Some(t)) => Some(t.clone()),
                    (B::Unwrap, Some(t)) => Some(opt(t.clone())),
                    _ => None,
                };
                let down = down.filter(|t| !matches!((bi.b, t), (B::Slice, Int | Float | Bool)));
                let h = self.expr(&args[0].e, down.as_ref());
                let t = h.ty.clone();
                if t == Err {
                    for a in &args[1..] {
                        self.expr(&a.e, None);
                    }
                    return None;
                }
                let mut out = vec![HArg::Val(h)];
                let ret = match (bi.b, &t) {
                    (B::Len, Str | Arr(_) | Map(..)) => Int,
                    (B::Slice, Str | Arr(_)) => {
                        out.push(self.arg(&args[1], &Int, false, "it")?);
                        out.push(self.arg(&args[2], &Int, false, "it")?);
                        t.clone()
                    }
                    (B::Contains | B::IndexOf, Str) => {
                        out.push(self.arg(&args[1], &Str, false, "it")?);
                        if bi.b == B::Contains { Bool } else { opt(Int) }
                    }
                    (B::Contains | B::IndexOf, Arr(x)) => {
                        out.push(self.arg(&args[1], x, false, "it")?);
                        if bi.b == B::Contains { Bool } else { opt(Int) }
                    }
                    (B::Contains, Map(k, _)) => {
                        out.push(self.arg(&args[1], k, false, "it")?);
                        Bool
                    }
                    (B::Get, Map(k, v)) => {
                        out.push(self.arg(&args[1], k, false, "it")?);
                        opt((**v).clone())
                    }
                    (B::Keys, Map(k, _)) => arr((**k).clone()),
                    (B::Values, Map(_, v)) => arr((**v).clone()),
                    (B::Unwrap, Opt(x)) => (**x).clone(),
                    (B::IsSome, Opt(_)) => Bool,
                    (B::Abs, Int | Float) => t.clone(),
                    (B::Min | B::Max | B::Pow, Int | Float) => {
                        out.push(self.arg(&args[1], &t, false, "it")?);
                        t.clone()
                    }
                    _ => return wrong(self, 0, &t),
                };
                Some((out, ret))
            }
            _ => unreachable!("{}", bi.name),
        }
    }
}

/// Variables mentioned by an expression, and whether each is passed as `mut`.
fn vars(e: &Expr, m: bool, out: &mut Vec<(String, bool, Span)>) {
    match &e.k {
        ExprKind::Var(n) => out.push((n.clone(), m, e.span)),
        ExprKind::FStr(ps) => ps.iter().for_each(|p| {
            if let FPart::Expr(e) = p {
                vars(e, false, out)
            }
        }),
        ExprKind::Bin(_, a, b) => {
            vars(a, false, out);
            vars(b, false, out);
        }
        ExprKind::Index(a, b) => {
            vars(a, m, out);
            vars(b, false, out);
        }
        ExprKind::Field(a, ..) => vars(a, m, out),
        ExprKind::Un(_, a) | ExprKind::Try(a) => vars(a, false, out),
        ExprKind::Call(_, _, a) => a.iter().for_each(|a| vars(&a.e, a.mutable, out)),
        ExprKind::Arr(a) => a.iter().for_each(|a| vars(a, false, out)),
        ExprKind::Map(a) => a.iter().for_each(|(a, b)| {
            vars(a, false, out);
            vars(b, false, out);
        }),
        ExprKind::Struct(_, _, a) => a.iter().for_each(|a| vars(&a.2, false, out)),
        ExprKind::If(a, b, c) => [a, b, c].iter().for_each(|a| vars(a, false, out)),
        ExprKind::Match(a, b) => {
            vars(a, false, out);
            b.iter().for_each(|a| vars(&a.1, false, out));
        }
        _ => {}
    }
}

/// Does control never pass the end of these statements?
pub fn diverges(b: &[HStmt]) -> bool {
    b.last().is_some_and(|s| match &s.k {
        HS::Return(_) | HS::Fail(_) | HS::Break | HS::Continue => true,
        HS::If(_, a, b) => diverges(a) && diverges(b),
        HS::Match(_, a, _) => !a.is_empty() && a.iter().all(|a| diverges(&a.1)),
        HS::Attempt { body, els, .. } => diverges(body) && diverges(els),
        HS::While(c, b) => matches!(c.k, HK::Bool(true)) && !has_break(b),
        HS::Expr(HExpr { k: HK::Hole(_), .. }) => true,
        _ => false,
    })
}

pub fn has_break(b: &[HStmt]) -> bool {
    b.iter().any(|s| match &s.k {
        HS::Break => true,
        HS::If(_, a, b) => has_break(a) || has_break(b),
        HS::Match(_, a, _) => a.iter().any(|a| has_break(&a.1)),
        HS::Attempt { body, els, .. } => has_break(body) || has_break(els),
        _ => false,
    })
}

pub enum V<'a> {
    Stmt(&'a HStmt),
    Expr(&'a HExpr),
    /// A statement starts on this line.
    Line(u32),
    /// `trust(...)` on this line.
    Trust(u32),
    Mut(usize),
    /// What the last `Mut` changes is inside an element of an array.
    Part,
    Call(usize),
    Builtin(B),
    Int(i64),
    Float(f64),
    Str(&'a Rc<Text>),
}

/// Walk every statement and expression, reporting mutated roots and calls.
pub fn visit<'a>(b: &'a [HStmt], f: &mut dyn FnMut(V<'a>)) {
    for s in b {
        f(V::Line(s.line));
        f(V::Stmt(s));
        match &s.k {
            HS::Let(_, e) | HS::Fail(e) | HS::Assert(e, _) | HS::Expr(e) | HS::Return(Some(e)) => visit_e(e, f),
            HS::Assign(p, e) | HS::Append(p, e) | HS::OpAssign(p, _, e) => {
                visit_p(p, f);
                visit_e(e, f);
            }
            HS::If(c, a, b) => {
                visit_e(c, f);
                visit(a, f);
                visit(b, f);
            }
            HS::While(c, b) | HS::ForArr(_, c, b, _) | HS::ForMap(_, _, c, b, _) => {
                visit_e(c, f);
                visit(b, f);
            }
            HS::ForRange(_, l, h, b, _) => {
                visit_e(l, f);
                visit_e(h, f);
                visit(b, f);
            }
            HS::Match(e, a, _) => {
                visit_e(e, f);
                a.iter().for_each(|a| {
                    visit_pat(&a.0, f);
                    visit(&a.1, f)
                });
            }
            HS::Attempt { body, els, .. } => {
                visit(body, f);
                visit(els, f);
            }
            HS::Return(None) | HS::Break | HS::Continue => {}
        }
    }
}

fn visit_p<'a>(p: &'a HPlace, f: &mut dyn FnMut(V<'a>)) {
    f(V::Mut(p.root));
    if !p.path.is_empty() && matches!(p.root_ty, Ty::Arr(_)) {
        f(V::Part);
    }
    for (x, _) in &p.path {
        if let HProj::Index(e) | HProj::Key(e) = x {
            visit_e(e, f);
        }
    }
}

fn visit_pat<'a>(p: &'a [HPat], f: &mut dyn FnMut(V<'a>)) {
    for p in p {
        match p {
            HPat::Int(i) => f(V::Int(*i)),
            HPat::Str(s) => f(V::Str(s)),
            _ => {}
        }
    }
}

pub fn visit_e<'a>(e: &'a HExpr, f: &mut dyn FnMut(V<'a>)) {
    fn args<'a>(a: &'a [HArg], f: &mut dyn FnMut(V<'a>)) {
        for a in a {
            match a {
                HArg::Val(e) => visit_e(e, f),
                HArg::Mut(p) => visit_p(p, f),
                HArg::Fun(i) => f(V::Call(*i)),
            }
        }
    }
    f(V::Expr(e));
    if e.trust {
        f(V::Trust(e.line));
    }
    match &e.k {
        HK::Some(a) | HK::Not(a) | HK::Neg(a) | HK::BitNot(a) | HK::Field(a, _) => visit_e(a, f),
        HK::Bin(_, a, b) | HK::And(a, b) | HK::Or(a, b) | HK::Coalesce(a, b, _) | HK::Index(a, b) | HK::Key(a, b) => {
            visit_e(a, f);
            visit_e(b, f);
        }
        HK::Call(i, a) => {
            f(V::Call(*i));
            args(a, f);
        }
        HK::Builtin(b, a) => {
            f(V::Builtin(*b));
            args(a, f);
        }
        HK::Arr(a) | HK::Struct(_, a) | HK::Variant(_, _, a) | HK::Concat(a) => a.iter().for_each(|a| visit_e(a, f)),
        HK::Map(a) => a.iter().for_each(|(a, b)| {
            visit_e(a, f);
            visit_e(b, f);
        }),
        HK::If(a, b, c) => [a, b, c].iter().for_each(|a| visit_e(a, f)),
        HK::Match(a, b, _) => {
            visit_e(a, f);
            b.iter().for_each(|a| {
                visit_pat(&a.0, f);
                visit_e(&a.1, f)
            });
        }
        HK::Int(i) => f(V::Int(*i)),
        HK::Float(i) => f(V::Float(*i)),
        HK::Str(i) => f(V::Str(i)),
        _ => {}
    }
}
