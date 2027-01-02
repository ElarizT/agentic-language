//! Native code by way of C. Ownership discipline: parameters and loop variables are
//! borrowed, every other local owns its value, and an expression yields either a
//! borrowed value or a named temporary that can be moved out exactly once.
use crate::ast::BinOp;
use crate::check::{visit, visit_e, V};
use crate::hir::*;
use crate::par::{self, Acc, Plan};
use crate::lexer::Fnv;
use crate::project::Loaded;
use std::collections::{HashMap, HashSet};
use std::fmt::Write;
use std::path::PathBuf;
use std::process::Command;

pub const RUNTIME: &str = include_str!("../runtime/oopsie.h");

struct Types<'p> {
    p: &'p Prog,
    all: Vec<Ty>,
    eq: Vec<Ty>,
    fmt: Vec<Ty>,
    sort: Vec<Ty>,
}

fn add(v: &mut Vec<Ty>, t: &Ty) -> bool {
    if v.contains(t) {
        false
    } else {
        v.push(t.clone());
        true
    }
}

impl<'p> Types<'p> {
    fn parts(&self, t: &Ty) -> Vec<Ty> {
        match t {
            Ty::Arr(t) | Ty::Opt(t) => vec![(**t).clone()],
            Ty::Map(k, v) => vec![(**k).clone(), (**v).clone()],
            Ty::Struct(s) => self.p.structs[*s].fields.iter().map(|f| f.1.clone()).collect(),
            Ty::Enum(e) => self.p.enums[*e].variants.iter().flat_map(|v| v.1.iter().cloned()).collect(),
            _ => vec![],
        }
    }
    fn close(&mut self, which: for<'a> fn(&'a mut Types<'p>) -> &'a mut Vec<Ty>, t: &Ty) {
        if add(which(self), t) {
            for x in self.parts(t) {
                self.close(which, &x);
            }
        }
    }
    fn need(&mut self, t: &Ty) {
        self.close(|s| &mut s.all, t);
    }
    fn need_eq(&mut self, t: &Ty) {
        self.need(t);
        self.close(|s| &mut s.eq, t);
    }
    fn need_fmt(&mut self, t: &Ty) {
        self.need(t);
        self.close(|s| &mut s.fmt, t);
    }
    /// Name used in C identifiers.
    fn n(&self, t: &Ty) -> String {
        match t {
            Ty::Int => "I".into(),
            Ty::Float => "F".into(),
            Ty::Bool => "B".into(),
            Ty::Str => "S".into(),
            Ty::Arr(t) => format!("A_{}", self.n(t)),
            Ty::Map(k, v) => format!("M_{}_{}", self.n(k), self.n(v)),
            Ty::Opt(t) => format!("O_{}", self.n(t)),
            Ty::Struct(i) => format!("T{}_{}", i, self.p.structs[*i].name),
            Ty::Enum(i) => format!("E{}_{}", i, self.p.enums[*i].name),
            Ty::Unit | Ty::Err => "void".into(),
        }
    }
    /// C type.
    fn c(&self, t: &Ty) -> String {
        match t {
            Ty::Int => "int64_t".into(),
            Ty::Float => "double".into(),
            Ty::Bool => "bool".into(),
            t => self.n(t),
        }
    }
    fn plain_enum(&self, e: usize) -> bool {
        self.p.enums[e].variants.iter().all(|v| v.1.is_empty())
    }
    /// Does copying or dropping this value touch a reference count?
    fn rc(&self, t: &Ty) -> bool {
        match t {
            Ty::Str | Ty::Arr(_) | Ty::Map(..) => true,
            Ty::Opt(x) => self.boxed(t) || self.rc(x),
            Ty::Struct(s) => self.p.structs[*s].fields.iter().any(|f| self.rc(&f.1)),
            Ty::Enum(e) => !self.plain_enum(*e),
            _ => false,
        }
    }
    fn holds(&self, t: &Ty, s: usize, seen: &mut Vec<usize>) -> bool {
        match t {
            Ty::Opt(t) => self.holds(t, s, seen),
            Ty::Struct(i) => {
                if *i == s {
                    return true;
                }
                if seen.contains(i) {
                    return false;
                }
                seen.push(*i);
                self.p.structs[*i].fields.iter().any(|f| self.holds(&f.1, s, seen))
            }
            _ => false,
        }
    }
    /// An optional struct that contains itself lives behind a pointer.
    fn boxed(&self, t: &Ty) -> bool {
        match t {
            Ty::Opt(x) => match &**x {
                Ty::Struct(s) => self.p.structs[*s].fields.iter().any(|f| self.holds(&f.1, *s, &mut vec![])),
                _ => false,
            },
            _ => false,
        }
    }
    fn ret(&self, t: &Ty) -> String {
        if self.rc(t) { format!("ret_{}", self.n(t)) } else { "ID".into() }
    }
    fn rel(&self, t: &Ty) -> String {
        if self.rc(t) { format!("rel_{}", self.n(t)) } else { "NOP".into() }
    }
    /// A list, a map or a text with nothing in it.
    fn empty(&self, t: &Ty) -> String {
        match t {
            Ty::Str => "EMPTY_S".into(),
            Ty::Map(..) => format!("new_{}()", self.n(t)),
            _ => format!("({})&r_empty", self.n(t)),
        }
    }
    fn cut(&self, t: &Ty) -> String {
        if *t == Ty::Str { "s_cut".into() } else { format!("cut_{}", self.n(t)) }
    }
    fn has(&self, t: &Ty, x: &str) -> String {
        if self.boxed(t) { format!("({} != NULL)", x) } else { format!("{}.has", x) }
    }
    fn val(&self, t: &Ty, x: &str) -> String {
        if self.boxed(t) { format!("{}->v", x) } else { format!("{}.v", x) }
    }
    fn some(&self, t: &Ty, v: &str) -> String {
        let n = self.n(t);
        if self.boxed(t) { format!("some_{}({})", n, v) } else { format!("({}){{true, {}}}", n, v) }
    }
    fn tag(&self, e: usize, x: &str) -> String {
        if self.plain_enum(e) { x.to_string() } else { format!("tag_{}({})", self.n(&Ty::Enum(e)), x) }
    }

    fn emit_value_type(&self, t: &Ty, done: &mut Vec<Ty>, o: &mut String) {
        if done.contains(t) {
            return;
        }
        let n = self.n(t);
        match t {
            Ty::Struct(s) => {
                done.push(t.clone());
                for f in &self.p.structs[*s].fields {
                    self.emit_value_type(&f.1, done, o);
                }
                let _ = write!(o, "typedef struct {{ ");
                for (i, f) in self.p.structs[*s].fields.iter().enumerate() {
                    let _ = write!(o, "{} f{}; ", self.c(&f.1), i);
                }
                if self.p.structs[*s].fields.is_empty() {
                    o.push_str("char f0; ");
                }
                let _ = writeln!(o, "}} {};", n);
            }
            Ty::Opt(x) if !self.boxed(t) => {
                done.push(t.clone());
                self.emit_value_type(x, done, o);
                if **x != Ty::Str {
                    let _ = writeln!(o, "typedef struct {{ bool has; {} v; }} {};", self.c(x), n);
                }
            }
            _ => {}
        }
    }

    fn emit(&self, o: &mut String) {
        let builtin = |t: &Ty| *t == Ty::Arr(std::rc::Rc::new(Ty::Str)) || *t == Ty::Opt(std::rc::Rc::new(Ty::Str));
        for t in &self.all {
            let n = self.n(t);
            match t {
                Ty::Enum(e) if self.plain_enum(*e) => {
                    let _ = writeln!(o, "typedef int32_t {};", n);
                }
                Ty::Arr(_) | Ty::Map(..) | Ty::Enum(_) if !builtin(t) => {
                    let _ = writeln!(o, "typedef struct {}_ *{};", n, n);
                }
                Ty::Opt(_) if self.boxed(t) => {
                    let _ = writeln!(o, "typedef struct {}_ *{};", n, n);
                }
                _ => {}
            }
        }
        let mut done = vec![];
        for t in &self.all {
            self.emit_value_type(t, &mut done, o);
        }
        for t in &self.all {
            let n = self.n(t);
            match t {
                Ty::Arr(e) if !builtin(t) => {
                    let _ = writeln!(o, "ARR_TYPE({}, {})", n, self.c(e));
                }
                Ty::Map(k, v) => {
                    let _ = writeln!(o, "MAP_TYPE({}, {}, {})", n, self.c(k), self.c(v));
                }
                Ty::Opt(x) if self.boxed(t) => {
                    let _ = writeln!(o, "struct {}_ {{ int64_t rc; {} v; }};", n, self.c(x));
                }
                Ty::Enum(e) if !self.plain_enum(*e) => {
                    let _ = write!(o, "struct {}_ {{ int64_t rc; int32_t tag; union {{ ", n);
                    for (i, v) in self.p.enums[*e].variants.iter().enumerate().filter(|v| !v.1 .1.is_empty()) {
                        let _ = write!(o, "struct {{ ");
                        for (j, t) in v.1.iter().enumerate() {
                            let _ = write!(o, "{} p{}; ", self.c(t), j);
                        }
                        let _ = write!(o, "}} v{}; ", i);
                    }
                    let _ = writeln!(o, "}} u; }};");
                }
                _ => {}
            }
        }
        for t in self.all.iter().filter(|t| self.rc(t) && **t != Ty::Str && !(builtin(t) && matches!(t, Ty::Arr(_)))) {
            let n = self.n(t);
            let _ = writeln!(o, "FN {0} ret_{0}({0}); FN void rel_{0}({0});", n);
        }
        for t in self.eq.iter().filter(|t| !matches!(t, Ty::Int | Ty::Float | Ty::Bool | Ty::Str)) {
            let _ = writeln!(o, "FN bool eq_{0}({0}, {0});", self.n(t));
        }
        for t in self.fmt.iter().filter(|t| !matches!(t, Ty::Int | Ty::Float | Ty::Bool | Ty::Str)) {
            let _ = writeln!(o, "FN void fmt_{0}(S *, {0});", self.n(t));
        }
        for t in &self.all {
            self.emit_ops(t, builtin(t), o);
        }
        for t in &self.eq {
            self.emit_eq(t, o);
        }
        for t in &self.fmt {
            self.emit_fmt(t, o);
        }
        for t in &self.sort {
            let n = self.n(t);
            let _ = writeln!(o, "SORT(sort_{}, {}, lt_{})", n, self.c(t), n);
        }
    }

    fn emit_ops(&self, t: &Ty, builtin: bool, o: &mut String) {
        let n = self.n(t);
        match t {
            Ty::Arr(e) if !builtin => {
                let _ = writeln!(o, "ARR({}, {}, {}, {})", n, self.c(e), self.ret(e), self.rel(e));
            }
            Ty::Map(k, v) => {
                let kn = self.n(k);
                let _ = writeln!(
                    o,
                    "MAP({}, {}, {}, hash_{}, eq_{}, {}, {}, {}, {})",
                    n,
                    self.c(k),
                    self.c(v),
                    kn,
                    kn,
                    self.ret(k),
                    self.rel(k),
                    self.ret(v),
                    self.rel(v)
                );
            }
            Ty::Opt(x) if self.boxed(t) => {
                let _ = writeln!(o, "FN {0} some_{0}({1} v) {{ {0} o = r_alloc(sizeof *o); o->rc = 1; o->v = v; return o; }}", n, self.c(x));
                let _ = writeln!(o, "FN {0} ret_{0}({0} o) {{ if (o) r_inc(&o->rc); return o; }}", n);
                let _ = writeln!(o, "FN void rel_{0}({0} o) {{ if (o && r_dec(&o->rc)) {{ {1}(o->v); r_free(o, sizeof *o); }} }}", n, self.rel(x));
            }
            Ty::Opt(x) if self.rc(t) => {
                let _ = writeln!(o, "IL {0} ret_{0}({0} o) {{ if (o.has) {1}(o.v); return o; }}", n, self.ret(x));
                let _ = writeln!(o, "IL void rel_{0}({0} o) {{ if (o.has) {1}(o.v); }}", n, self.rel(x));
            }
            Ty::Struct(s) if self.rc(t) => {
                let _ = write!(o, "IL {0} ret_{0}({0} x) {{ ", n);
                let fs = &self.p.structs[*s].fields;
                for (i, f) in fs.iter().enumerate().filter(|f| self.rc(&f.1 .1)) {
                    let _ = write!(o, "{}(x.f{}); ", self.ret(&f.1), i);
                }
                let _ = write!(o, "return x; }}\nIL void rel_{0}({0} x) {{ ", n);
                for (i, f) in fs.iter().enumerate().filter(|f| self.rc(&f.1 .1)) {
                    let _ = write!(o, "{}(x.f{}); ", self.rel(&f.1), i);
                }
                o.push_str("}\n");
            }
            Ty::Enum(e) if !self.plain_enum(*e) => {
                let _ = writeln!(o, "IL int32_t tag_{0}({0} x) {{ return ((uintptr_t)x & 1) ? (int32_t)((uintptr_t)x >> 1) : x->tag; }}", n);
                let _ = writeln!(o, "IL {0} ret_{0}({0} x) {{ if (!((uintptr_t)x & 1)) r_inc(&x->rc); return x; }}", n);
                let _ = write!(o, "FN __attribute__((noinline)) void drop_{0}({0} x) {{ switch (x->tag) {{ ", n);
                for (i, v) in self.p.enums[*e].variants.iter().enumerate().filter(|v| !v.1 .1.is_empty()) {
                    let _ = write!(o, "case {}: ", i);
                    for (j, t) in v.1.iter().enumerate().filter(|t| self.rc(t.1)) {
                        let _ = write!(o, "{}(x->u.v{}.p{}); ", self.rel(t), i, j);
                    }
                    let _ = write!(o, "r_free(x, offsetof(struct {0}_, u) + sizeof x->u.v{1}); break; ", n, i);
                }
                o.push_str("} }\n");
                let _ = writeln!(o, "IL void rel_{0}({0} x) {{ if (!((uintptr_t)x & 1) && r_dec(&x->rc)) drop_{0}(x); }}", n);
                for (i, v) in self.p.enums[*e].variants.iter().enumerate().filter(|v| !v.1 .1.is_empty()) {
                    let ps: Vec<String> = v.1.iter().enumerate().map(|(j, t)| format!("{} p{}", self.c(t), j)).collect();
                    let _ = write!(o, "IL {0} mk{1}_{0}({2}) {{ {0} x = r_alloc(offsetof(struct {0}_, u) + sizeof x->u.v{1}); x->rc = 1; x->tag = {1}; ", n, i, ps.join(", "));
                    for j in 0..v.1.len() {
                        let _ = write!(o, "x->u.v{0}.p{1} = p{1}; ", i, j);
                    }
                    o.push_str("return x; }\n");
                }
            }
            _ => {}
        }
    }

    fn emit_eq(&self, t: &Ty, o: &mut String) {
        let n = self.n(t);
        match t {
            Ty::Arr(e) => {
                let _ = writeln!(o, "ARR_EQ({}, {}, eq_{})", n, self.c(e), self.n(e));
            }
            Ty::Map(_, v) => {
                let _ = writeln!(o, "MAP_EQ({}, eq_{})", n, self.n(v));
            }
            Ty::Opt(x) => {
                let (ha, hb, va, vb) = (self.has(t, "a"), self.has(t, "b"), self.val(t, "a"), self.val(t, "b"));
                let _ = writeln!(o, "FN bool eq_{0}({0} a, {0} b) {{ return {1} == {2} && (!{1} || eq_{3}({4}, {5})); }}", n, ha, hb, self.n(x), va, vb);
            }
            Ty::Struct(s) => {
                let c: Vec<String> = self.p.structs[*s].fields.iter().enumerate().map(|(i, f)| format!("eq_{}(a.f{}, b.f{})", self.n(&f.1), i, i)).collect();
                let c = if c.is_empty() { "true".into() } else { c.join(" && ") };
                let _ = writeln!(o, "FN bool eq_{0}({0} a, {0} b) {{ return {1}; }}", n, c);
            }
            Ty::Enum(e) if self.plain_enum(*e) => {
                let _ = writeln!(o, "FN bool eq_{0}({0} a, {0} b) {{ return a == b; }}", n);
            }
            Ty::Enum(e) => {
                let _ = write!(o, "FN bool eq_{0}({0} a, {0} b) {{ int32_t t = tag_{0}(a); if (t != tag_{0}(b)) return false; switch (t) {{ ", n);
                for (i, v) in self.p.enums[*e].variants.iter().enumerate().filter(|v| !v.1 .1.is_empty()) {
                    let c: Vec<String> = v.1.iter().enumerate().map(|(j, t)| format!("eq_{0}(a->u.v{1}.p{2}, b->u.v{1}.p{2})", self.n(t), i, j)).collect();
                    let _ = write!(o, "case {}: return {}; ", i, c.join(" && "));
                }
                o.push_str("} return true; }\n");
            }
            _ => {}
        }
    }

    fn emit_fmt(&self, t: &Ty, o: &mut String) {
        let n = self.n(t);
        match t {
            Ty::Arr(e) => {
                let _ = writeln!(o, "FN void fmt_{0}(S *o, {0} a) {{ LIT(o, \"[\"); for (int64_t i = 0; i < a->len; i++) {{ if (i) LIT(o, \", \"); fmt_{1}(o, a->d[i]); }} LIT(o, \"]\"); }}", n, self.n(e));
            }
            Ty::Map(k, v) => {
                let _ = writeln!(o, "FN void fmt_{0}(S *o, {0} m) {{ LIT(o, \"{{\"); bool c = false; for (int64_t i = 0; i < m->used; i++) if (m->e[i].live) {{ if (c) LIT(o, \", \"); c = true; fmt_{1}(o, m->e[i].k); LIT(o, \": \"); fmt_{2}(o, m->e[i].v); }} LIT(o, \"}}\"); }}", n, self.n(k), self.n(v));
            }
            Ty::Opt(x) => {
                let _ = writeln!(o, "FN void fmt_{0}(S *o, {0} x) {{ if ({1}) {{ LIT(o, \"some(\"); fmt_{2}(o, {3}); LIT(o, \")\"); }} else LIT(o, \"none\"); }}", n, self.has(t, "x"), self.n(x), self.val(t, "x"));
            }
            Ty::Struct(s) => {
                let s = &self.p.structs[*s];
                let _ = write!(o, "FN void fmt_{0}(S *o, {0} x) {{ LIT(o, \"{1} {{ \"); ", n, s.name);
                for (i, f) in s.fields.iter().enumerate() {
                    let _ = write!(o, "LIT(o, \"{}{}: \"); fmt_{}(o, x.f{}); ", if i > 0 { ", " } else { "" }, f.0, self.n(&f.1), i);
                }
                o.push_str("LIT(o, \" }\"); }\n");
            }
            Ty::Enum(e) => {
                let _ = write!(o, "FN void fmt_{0}(S *o, {0} x) {{ switch ({1}) {{ ", n, self.tag(*e, "x"));
                for (i, v) in self.p.enums[*e].variants.iter().enumerate() {
                    let _ = write!(o, "case {}: LIT(o, \"{}\"); ", i, v.0);
                    for (j, t) in v.1.iter().enumerate() {
                        let _ = write!(o, "LIT(o, \"{}\"); fmt_{}(o, x->u.v{}.p{}); ", if j > 0 { ", " } else { "(" }, self.n(t), i, j);
                    }
                    if !v.1.is_empty() {
                        o.push_str("LIT(o, \")\"); ");
                    }
                    o.push_str("break; ");
                }
                o.push_str("} }\n");
            }
            _ => {}
        }
    }
}

enum Kind {
    Block,
    Loop,
    /// A C `switch`, which would swallow a plain `break`.
    Switch,
    /// Label number, and whether the body has effects to commit.
    Attempt(usize, bool),
}

struct Scope {
    kind: Kind,
    /// Values to release when the scope ends. `m, mark` is a map that an attempt keeps.
    rel: Vec<(String, Ty)>,
    slots: Vec<usize>,
}

struct Gen<'p> {
    p: &'p Prog,
    t: Types<'p>,
    lits: Vec<Vec<u8>>,
    features: HashSet<&'static str>,
    f: &'p HFn,
    o: String,
    names: HashMap<usize, String>,
    scopes: Vec<Scope>,
    tmps: Vec<(String, Ty)>,
    /// Temporaries of enclosing expressions while one branch of them is generated.
    outer: Vec<Vec<(String, Ty)>>,
    n: usize,
    /// Label after each enclosing loop, whether something jumps there, and whether
    /// every `break` must because the C loop is nested in another.
    loops: Vec<(usize, bool, bool)>,
    /// Arrays whose buffer is known not to move during the current loop.
    pins: HashMap<usize, (String, String)>,
    /// Loops of the current function that may run on several threads.
    plans: &'p HashMap<usize, Plan>,
    /// Inside a piece of such a loop: its int sums.
    piece: Option<Vec<usize>>,
    /// The current function can be called from a piece, so its loops look for a stop.
    polled: bool,
    /// The pieces, as C functions.
    pieces: String,
}

/// A `for` loop, reduced to counting.
struct Count<'p> {
    /// C name of the counter, and its range.
    at: String,
    lo: String,
    hi: String,
    /// Known to start at 0 or above. The C compiler needs this to drop bounds checks.
    natural: bool,
    /// The array or map gone through, when there is one.
    over: Option<(String, Ty)>,
    vars: Vec<usize>,
    body: &'p [HStmt],
}

fn c_str(s: &[u8]) -> String {
    let mut o = String::from("\"");
    for &c in s {
        match c {
            b'"' => o.push_str("\\\""),
            b'\\' => o.push_str("\\\\"),
            b'?' => o.push_str("\\?"),
            0x20..=0x7e => o.push(c as char),
            c => o.push_str(&format!("\\{:03o}", c)),
        }
    }
    o.push('"');
    o
}

fn root(e: &HExpr) -> Option<usize> {
    match &e.k {
        HK::Local(s) => Some(*s),
        HK::Index(b, _) | HK::Key(b, _) | HK::Field(b, _) => root(b),
        _ => None,
    }
}

fn mutates(b: &[HStmt], slot: usize) -> bool {
    let mut y = false;
    visit(b, &mut |v| y |= matches!(v, V::Mut(s) if s == slot));
    y
}

#[derive(Default, Clone, Copy)]
struct Use {
    read: bool,
    write: bool,
    /// Used as a whole value, which may share it.
    whole: bool,
    /// Reassigned, resized or lent out as `mut`.
    moved: bool,
}

/// How a loop uses each array variable.
fn uses(b: &[HStmt], u: &mut HashMap<usize, Use>) {
    for s in b {
        match &s.k {
            HS::Let(_, e) | HS::Fail(e) | HS::Assert(e, _) | HS::Expr(e) | HS::Return(Some(e)) => uses_e(e, u),
            HS::Assign(p, e) | HS::OpAssign(p, _, e) => {
                uses_e(e, u);
                uses_p(p, false, u);
            }
            HS::Append(p, e) => {
                uses_e(e, u);
                uses_p(p, false, u);
            }
            HS::If(c, a, b) => {
                uses_e(c, u);
                uses(a, u);
                uses(b, u);
            }
            HS::While(c, b) | HS::ForMap(_, _, c, b, _) => {
                uses_e(c, u);
                uses(b, u);
            }
            HS::ForArr(_, c, b, _) => {
                uses_e(c, u);
                uses(b, u);
            }
            HS::ForRange(_, l, h, b, _) => {
                uses_e(l, u);
                uses_e(h, u);
                uses(b, u);
            }
            HS::Match(e, a, _) => {
                uses_e(e, u);
                a.iter().for_each(|a| uses(&a.1, u));
            }
            HS::Attempt { body, els, saved, .. } => {
                for s in saved {
                    u.entry(*s).or_default().moved = true;
                }
                uses(body, u);
                uses(els, u);
            }
            HS::Return(None) | HS::Break | HS::Continue => {}
        }
    }
}

fn uses_p(p: &HPlace, lent: bool, u: &mut HashMap<usize, Use>) {
    let x = u.entry(p.root).or_default();
    match p.path.first() {
        Some((HProj::Index(_), _)) if !lent => x.write = true,
        // Lending an element for mutation does not move the outer buffer either.
        Some((HProj::Index(_), _)) => x.write = true,
        _ => x.moved = true,
    }
    for (q, _) in &p.path {
        if let HProj::Index(e) | HProj::Key(e) = q {
            uses_e(e, u);
        }
    }
}

fn uses_e(e: &HExpr, u: &mut HashMap<usize, Use>) {
    match &e.k {
        HK::Local(s) => u.entry(*s).or_default().whole = true,
        HK::Index(b, i) => {
            match b.k {
                HK::Local(s) => u.entry(s).or_default().read = true,
                _ => uses_e(b, u),
            }
            uses_e(i, u);
        }
        HK::Builtin(B::Len, a) if matches!(&a[0], HArg::Val(HExpr { k: HK::Local(_), .. })) => {}
        HK::Call(_, a) | HK::Builtin(_, a) => {
            for a in a {
                match a {
                    HArg::Val(e) => uses_e(e, u),
                    HArg::Mut(p) => uses_p(p, true, u),
                    HArg::Fun(_) => {}
                }
            }
        }
        HK::Some(a) | HK::Not(a) | HK::Neg(a) | HK::BitNot(a) | HK::Field(a, _) => uses_e(a, u),
        HK::Bin(_, a, b) | HK::And(a, b) | HK::Or(a, b) | HK::Coalesce(a, b, _) | HK::Key(a, b) => {
            uses_e(a, u);
            uses_e(b, u);
        }
        HK::Arr(a) | HK::Struct(_, a) | HK::Variant(_, _, a) | HK::Concat(a) => a.iter().for_each(|a| uses_e(a, u)),
        HK::Map(a) => a.iter().for_each(|(a, b)| {
            uses_e(a, u);
            uses_e(b, u);
        }),
        HK::If(a, b, c) => [a, b, c].iter().for_each(|a| uses_e(a, u)),
        HK::Match(a, b, _) => {
            uses_e(a, u);
            b.iter().for_each(|a| uses_e(&a.1, u));
        }
        _ => {}
    }
}

fn simple(s: &str) -> bool {
    s.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')
}

macro_rules! w {
    ($s:expr, $($a:tt)*) => {{ let l = format!($($a)*); $s.o.push_str(&l); $s.o.push('\n'); }};
}

impl<'p> Gen<'p> {
    fn tmp(&mut self) -> String {
        self.n += 1;
        format!("t{}", self.n)
    }
    fn lit(&mut self, s: &[u8]) -> String {
        if s.is_empty() {
            return "EMPTY_S".into();
        }
        let i = match self.lits.iter().position(|l| l == s) {
            Some(i) => i,
            None => {
                self.lits.push(s.to_vec());
                self.lits.len() - 1
            }
        };
        format!("((S)&s_{})", i)
    }
    fn var(&self, slot: usize) -> String {
        self.names[&slot].clone()
    }
    fn is_mut_param(&self, s: usize) -> bool {
        self.f.params.get(s).is_some_and(|p| p.mutable)
    }
    fn name(&mut self, slot: usize) -> String {
        let n: String = self.f.slots[slot].name.chars().filter(|c| c.is_ascii_alphanumeric() || *c == '_').collect();
        let n = format!("v{}_{}", slot, n);
        self.names.insert(slot, n.clone());
        self.scopes.last_mut().unwrap().slots.push(slot);
        n
    }
    fn push_scope(&mut self, kind: Kind) {
        self.scopes.push(Scope { kind, rel: vec![], slots: vec![] });
    }
    /// End a scope that control can fall out of.
    fn pop_scope(&mut self, reachable: bool) {
        let s = self.scopes.pop().unwrap();
        if reachable {
            self.release(&s.rel);
        }
    }
    fn release(&mut self, all: &[(String, Ty)]) {
        for (n, t) in all.iter().rev() {
            let f = if n.contains(',') { format!("done_{}", self.t.n(t)) } else { self.t.rel(t) };
            w!(self, "{}({});", f, n);
        }
    }
    fn hold(&mut self, n: &str, t: &Ty) {
        if self.t.rc(t) {
            self.scopes.last_mut().unwrap().rel.push((n.into(), t.clone()));
        }
    }
    /// Materialise an owned value as a temporary that dies with the statement.
    fn owned(&mut self, t: &Ty, e: String) -> String {
        self.t.need(t);
        let n = self.tmp();
        w!(self, "{} {} = {};", self.t.c(t), n, e);
        if self.t.rc(t) {
            self.tmps.push((n.clone(), t.clone()));
        }
        n
    }
    fn settle(&mut self, t: &Ty, e: String) -> String {
        if simple(&e) {
            return e;
        }
        let n = self.tmp();
        w!(self, "{} {} = {};", self.t.c(t), n, e);
        n
    }
    /// Turn a value into one that the consumer owns: move a temporary, or share.
    fn take(&mut self, e: String, t: &Ty) -> String {
        if !self.t.rc(t) {
            return e;
        }
        if let Some(i) = self.tmps.iter().position(|x| x.0 == e) {
            self.tmps.remove(i);
            return e;
        }
        format!("{}({})", self.t.ret(t), e)
    }
    fn end_stmt(&mut self) {
        for (n, t) in std::mem::take(&mut self.tmps).into_iter().rev() {
            w!(self, "{}({});", self.t.rel(&t), n);
        }
    }
    /// Run `f` with its own output buffer and temporaries. Returns (statements, value).
    fn aside(&mut self, f: impl FnOnce(&mut Self) -> String) -> (String, String) {
        let o = std::mem::take(&mut self.o);
        let v = f(self);
        (std::mem::replace(&mut self.o, o), v)
    }

    // ---- leaving scopes early ----

    /// Release everything in scopes above `to` (exclusive), committing attempts on the way.
    fn leave(&mut self, to: usize, keep: Option<&str>, result: Option<(&str, &Ty)>) {
        for i in (to..self.scopes.len()).rev() {
            let rel: Vec<(String, Ty)> = self.scopes[i].rel.iter().filter(|r| Some(r.0.as_str()) != keep).cloned().collect();
            if let Kind::Attempt(k, eff) = self.scopes[i].kind {
                if eff {
                    let r = result.map_or(String::new(), |(r, t)| format!("{}({}); ", self.t.rel(t), r));
                    w!(self, "if (!r_commit(&err{})) {{ {}goto else{}; }}", k, r, k);
                }
            }
            self.release(&rel);
        }
    }

    /// Fail with an owned message: to the nearest attempt, or out of the function.
    fn fail(&mut self, msg: &str) {
        let all: Vec<(String, Ty)> = self.outer.iter().flatten().chain(&self.tmps).cloned().collect();
        for (n, t) in all.iter().rev().filter(|t| t.0 != msg) {
            w!(self, "{}({});", self.t.rel(t), n);
        }
        for i in (0..self.scopes.len()).rev() {
            if let Kind::Attempt(k, eff) = self.scopes[i].kind {
                if eff {
                    w!(self, "r_rollback();");
                }
                w!(self, "err{} = {}; goto else{};", k, msg, k);
                return;
            }
            self.release(&self.scopes[i].rel.clone());
        }
        if let Some(sums) = self.piece.clone() {
            // A sum may have overflowed before this.
            for s in sums {
                let n = self.var(s);
                w!(self, "r->{n}_lo = {n}_lo; r->{n}_hi = {n}_hi;");
            }
            w!(self, "*err_ = {}; return RS_FAILED;", msg);
            return;
        }
        w!(self, "*err_ = {}; return false;", msg);
    }

    // ---- statements ----

    fn block(&mut self, b: &'p [HStmt], kind: Kind) {
        self.push_scope(kind);
        for (i, s) in b.iter().enumerate() {
            self.stmt(s, &b[i + 1..]);
        }
        let falls = !crate::check::diverges(b);
        self.pop_scope(falls);
    }

    /// The body of a loop. Returns the label to put after it.
    fn loop_body(&mut self, b: &'p [HStmt]) -> String {
        self.n += 1;
        self.loops.push((self.n, false, false));
        self.block(b, Kind::Loop);
        self.after_loop()
    }

    fn after_loop(&mut self) -> String {
        match self.loops.pop() {
            Some((k, true, _)) => format!("brk{}:;", k),
            _ => String::new(),
        }
    }

    /// The part of a counted loop between its braces.
    fn turn(&mut self, l: &Count<'p>) {
        self.push_scope(Kind::Block);
        let names: Vec<String> = l.vars.iter().map(|v| self.name(*v)).collect();
        if let Some((a, t)) = &l.over {
            let i = &l.at;
            if matches!(t, Ty::Map(..)) {
                w!(self, "if (!{a}->e[{i}].live) continue;");
                for (n, (v, f)) in names.iter().zip(l.vars.iter().zip(["k", "v"])) {
                    w!(self, "{} {n} = {a}->e[{i}].{f};", self.t.c(&self.f.slots[*v].ty));
                }
            } else {
                w!(self, "{} {} = {a}->d[{i}];", self.t.c(&self.f.slots[l.vars[0]].ty), names[0]);
            }
        }
        self.block(l.body, Kind::Loop);
        self.pop_scope(false);
    }

    fn counted(&mut self, s: &'p HStmt, l: Count<'p>) {
        let (at, lo, hi) = (&l.at, &l.lo, &l.hi);
        let plan = if self.piece.is_none() { self.plans.get(&(s as *const HStmt as usize)) } else { None };
        let mut u = HashMap::new();
        uses(l.body, &mut u);
        w!(self, "{{");
        let saved = self.pin(u);
        self.n += 1;
        let k = self.n;
        let strips = (self.polled || self.piece.is_some()) && l.over.is_none();
        self.loops.push((k, false, plan.is_some() || strips));
        let known = if l.natural { format!("R_KNOW({at} >= 0);\n") } else { String::new() };
        if let Some(plan) = plan {
            self.features.insert("R_PAR");
            self.outline(&l, plan, k);
            // A small body gets a plain copy: short runs then cost what they always did.
            let small = plan.min > 2;
            if small {
                w!(self, "if (LIKELY(r_span({lo}, {hi}) < {} && R_WORTH)) {{\nfor (int64_t {at} = {lo}, end{k} = {hi}; {at} < end{k}; {at}++) {{", plan.min);
                self.turn(&l);
                w!(self, "}}\n}} else {{");
            }
            w!(self, "static R_TLS RSite site{k}; RProbe pr{k}; int64_t {at} = {lo}; const int64_t end{k} = {hi}; int64_t lim{k} = r_first(&pr{k}, &site{k}, {at}, end{k}, {});", plan.min);
            w!(self, "for (;;) {{\n{known}for (; {at} < lim{k}; {at}++) {{");
            self.turn(&l);
            w!(self, "}}\nif (LIKELY({at} >= end{k})) break;\nlim{k} = r_step(&pr{k}, &site{k}, {at}, end{k});\nif (lim{k} > {at}) continue;");
            self.split(&l, plan, k);
            w!(self, "lim{k} = end{k};\n}}{}", if small { "\n}" } else { "" });
        } else if strips {
            // The C compiler does best with a plain loop.
            let light = par::light(l.body);
            if light {
                w!(self, "R_POLL();\nif (LIKELY({lo} >= {hi} || (uint64_t){hi} - (uint64_t){lo} <= 4096)) {{\nfor (int64_t {at} = {lo}, end{k} = {hi}; {at} < end{k}; {at}++) {{");
                self.turn(&l);
                w!(self, "}}\n}} else {{");
            }
            w!(self, "int64_t {at} = {lo}; const int64_t end{k} = {hi};\nwhile ({at} < end{k}) {{\n{known}for (int64_t lim{k} = r_strip({at}, end{k}); {at} < lim{k}; {at}++) {{");
            self.turn(&l);
            w!(self, "}}\n}}{}", if light { "\n}" } else { "" });
        } else {
            w!(self, "for (int64_t {at} = {lo}, end{k} = {hi}; {at} < end{k}; {at}++) {{");
            self.turn(&l);
            w!(self, "}}");
        }
        let after = self.after_loop();
        w!(self, "{} }}", after);
        self.pins = saved;
    }

    /// Declare an outside variable inside a piece under its usual name.
    fn bring(&mut self, s: usize, from: &str) {
        let (c, n) = (self.t.c(&self.f.slots[s].ty), self.var(s));
        if self.is_mut_param(s) {
            w!(self, "{c} {n}_in = {from}, *{n} = &{n}_in;");
        } else {
            w!(self, "{c} {n} = {from};");
        }
        self.scopes.last_mut().unwrap().slots.push(s);
    }

    /// The loop as a function that runs a range of it into results of its own.
    fn outline(&mut self, l: &Count<'p>, plan: &Plan, k: usize) {
        let code = std::mem::take(&mut self.o);
        let scopes = std::mem::take(&mut self.scopes);
        let tmps = std::mem::take(&mut self.tmps);
        let outer = std::mem::take(&mut self.outer);
        // Arrays written by index are reached through the buffer the loop already pinned.
        let slots: Vec<usize> = plan.accs.iter().filter(|a| a.1 == Acc::Slots).map(|a| a.0).collect();
        let kept = slots.iter().map(|s| (*s, self.pins[s].clone())).collect();
        let pins = std::mem::replace(&mut self.pins, kept);
        let loops = std::mem::replace(&mut self.loops, vec![(k, false, false)]);
        self.piece = Some(plan.accs.iter().filter(|a| a.1 == Acc::Sum).map(|a| a.0).collect());

        let field = |g: &Self, s: usize| (g.t.c(&g.f.slots[s].ty), g.var(s));
        let shared: Vec<usize> = plan.reads.iter().chain(&slots).copied().collect();
        let mut o = String::from("typedef struct { char none; ");
        if let Some((a, t)) = &l.over {
            let _ = write!(o, "{} {}; ", self.t.c(t), a);
        }
        for s in &shared {
            let (c, n) = field(self, *s);
            let _ = write!(o, "{c} {n}; ");
        }
        for s in &slots {
            let ((d, n), Ty::Arr(e)) = (&self.pins[s], &self.f.slots[*s].ty) else { unreachable!() };
            let _ = write!(o, "{} *{d}; int64_t {n}; ", self.t.c(e));
        }
        let _ = write!(o, "}} C{k};\ntypedef struct __attribute__((aligned(64))) {{ RRes h; ");
        for (s, a) in &plan.accs {
            let (c, n) = field(self, *s);
            match a {
                Acc::Slots => {}
                Acc::Sum => {
                    let _ = write!(o, "int64_t {n}, {n}_from, {n}_lo, {n}_hi; ");
                }
                _ => {
                    let _ = write!(o, "{c} {n}; ");
                }
            }
        }
        let _ = writeln!(o, "}} R{k};");
        self.o = o;

        let at = &l.at;
        w!(self, "static int piece{k}(void *c_, int64_t {at}, int64_t end{k}, void *r_, S *err_) {{\nC{k} *c = c_; R{k} *r = r_; int st_ = RS_OK;");
        self.push_scope(Kind::Block);
        if let Some((a, t)) = &l.over {
            w!(self, "{} {a} = c->{a};", self.t.c(t));
        }
        for s in shared {
            let n = self.var(s);
            self.bring(s, &format!("c->{}", n));
        }
        for s in &slots {
            let ((d, n), Ty::Arr(e)) = (self.pins[s].clone(), self.f.slots[*s].ty.clone()) else { unreachable!() };
            w!(self, "{} *restrict {d} = c->{d}; const int64_t {n} = c->{n};", self.t.c(&e));
        }
        for (s, a) in &plan.accs {
            let (ty, n) = (self.f.slots[*s].ty.clone(), self.var(*s));
            let from = match a {
                Acc::Slots => continue,
                Acc::Push => format!("({})&r_empty", self.t.c(&ty)),
                Acc::Text => "EMPTY_S".into(),
                Acc::Sum => format!("r->{}_from", n),
                Acc::Min => (if ty == Ty::Int { "INT64_MAX" } else { "INFINITY" }).into(),
                Acc::Max => (if ty == Ty::Int { "INT64_MIN" } else { "-INFINITY" }).into(),
                Acc::Flag(b) => (!b).to_string(),
            };
            self.bring(*s, &from);
            let v = self.lvalue(*s);
            self.hold(&v, &ty);
            if *a == Acc::Sum {
                w!(self, "int64_t {n}_lo = {v}, {n}_hi = {v};");
            }
        }
        let mut u = HashMap::new();
        uses(l.body, &mut u);
        self.pin(u);
        if l.natural {
            w!(self, "R_KNOW({at} >= 0);");
        }
        w!(self, "for (; {at} < end{k}; {at}++) {{");
        self.turn(l);
        let after = self.after_loop();
        w!(self, "}} {}", after);
        for (s, a) in &plan.accs {
            let (n, v) = (self.var(*s), self.lvalue(*s));
            match a {
                Acc::Slots => {}
                Acc::Sum => w!(self, "r->{n} = {v}; r->{n}_lo = {n}_lo; r->{n}_hi = {n}_hi;"),
                _ => w!(self, "r->{n} = {v};"),
            }
        }
        w!(self, "return st_;\n}}");
        // Later pieces are dropped when an earlier one ends the loop.
        w!(self, "FN void drop{k}(R{k} *r, int64_t from, int64_t n) {{\nfor (int64_t i = from; i < n; i++) {{\nif (r[i].h.state == RS_FAILED) rel_S(r[i].h.err);\nif (r[i].h.state > RS_BROKE) continue;");
        for (s, a) in &plan.accs {
            if matches!(a, Acc::Push | Acc::Text) {
                w!(self, "{}(r[i].{});", self.t.rel(&self.f.slots[*s].ty), self.var(*s));
            }
        }
        w!(self, "}}\nfree(r);\n}}\n");

        self.pieces += &std::mem::replace(&mut self.o, code);
        self.piece = None;
        self.scopes = scopes;
        self.tmps = tmps;
        self.outer = outer;
        self.pins = pins;
        self.loops = loops;
    }

    /// Run the rest of the loop in pieces and put their results together in order.
    fn split(&mut self, l: &Count<'p>, plan: &Plan, k: usize) {
        let at = &l.at;
        let mut fields = vec!["0".to_string()];
        fields.extend(l.over.iter().map(|o| o.0.clone()));
        fields.extend(plan.reads.iter().map(|s| self.lvalue(*s)));
        let slots: Vec<usize> = plan.accs.iter().filter(|a| a.1 == Acc::Slots).map(|a| a.0).collect();
        fields.extend(slots.iter().map(|s| self.lvalue(*s)));
        fields.extend(slots.iter().flat_map(|s| [self.pins[s].0.clone(), self.pins[s].1.clone()]));
        w!(self, "C{k} c{k} = {{{}}}; int64_t n{k}; R{k} *r{k} = r_run(piece{k}, &c{k}, sizeof(R{k}), {at}, end{k}, &n{k});", fields.join(", "));
        w!(self, "for (int64_t k = 0; k < n{k}; k++) {{\nR{k} *r = &r{k}[k]; const int64_t to = r_cut(k + 1); bool again = false;");
        let mut bad = vec!["r->h.state > RS_FAILED".to_string()];
        let mut starts = String::new();
        let sums: Vec<usize> = plan.accs.iter().filter(|a| a.1 == Acc::Sum).map(|a| a.0).collect();
        for s in &sums {
            let (n, v) = (self.var(*s), self.lvalue(*s));
            bad.push(format!("__builtin_add_overflow({v}, r->{n}_lo, &sum) || __builtin_add_overflow({v}, r->{n}_hi, &sum)"));
            starts += &format!("r->{n}_from = {v}; ");
        }
        if !sums.is_empty() {
            w!(self, "int64_t sum;");
        }
        // An overflow, or a trap that may be one: only the true starting value can tell.
        w!(self, "if (UNLIKELY({})) {{", bad.join(" || "));
        if plan.redo {
            w!(self, "{starts}again = true; r->h.state = piece{k}(&c{k}, r_cut(k), to, r, (S *)&r->h.err);");
        } else {
            w!(self, "r_replay(&r->h);");
        }
        w!(self, "}}");
        w!(self, "if (UNLIKELY(r->h.state != RS_OK) && ++site{k}.bad >= 3) site{k}.wait = INT64_MAX;");
        if self.f.fails || self.scopes.iter().any(|s| matches!(s.kind, Kind::Attempt(..))) {
            let m = self.tmp();
            w!(self, "if (UNLIKELY(r->h.state == RS_FAILED)) {{ S {m} = r->h.err; drop{k}(r{k}, k + 1, n{k});");
            self.fail(&m);
            w!(self, "}}");
        }
        for (s, a) in &plan.accs {
            let (ty, n, v) = (self.f.slots[*s].ty.clone(), self.var(*s), self.lvalue(*s));
            match a {
                Acc::Slots => {}
                Acc::Push => w!(self, "join_{}(&{v}, r->{n});", self.t.n(&ty)),
                Acc::Text => w!(self, "s_append(&{v}, r->{n}->d, r->{n}->len); rel_S(r->{n});"),
                Acc::Sum => w!(self, "{v} = again ? r->{n} : {v} + r->{n};"),
                Acc::Min => w!(self, "{v} = r_min({v}, r->{n});"),
                Acc::Max => w!(self, "{v} = r_max({v}, r->{n});"),
                Acc::Flag(b) => w!(self, "if (r->{n} == {b}) {v} = {b};"),
            }
        }
        w!(self, "{at} = to;\nif (r->h.state == RS_BROKE) {at} = end{k};\nif (again || r->h.state == RS_BROKE) {{ drop{k}(r{k}, k + 1, n{k}); r{k} = NULL; break; }}\n}}\nfree(r{k});");
    }

    fn cond(&mut self, e: &'p HExpr) -> String {
        let c = self.ex(e);
        if self.tmps.is_empty() {
            return c;
        }
        let n = self.tmp();
        w!(self, "bool {} = {};", n, c);
        self.end_stmt();
        n
    }

    fn stmt(&mut self, s: &'p HStmt, rest: &'p [HStmt]) {
        match &s.k {
            HS::Let(slot, e) => {
                let ty = self.f.slots[*slot].ty.clone();
                self.t.need(&ty);
                let v = self.ex(e);
                // A fixed name for part of something that stays put needs no count.
                let lend = self.t.rc(&ty) && root(e).is_some_and(|r| !mutates(rest, r)) && !mutates(rest, *slot);
                let v = if lend { v } else { self.take(v, &ty) };
                let n = self.name(*slot);
                w!(self, "{} {} = {};", self.t.c(&ty), n, v);
                self.end_stmt();
                if !lend {
                    self.hold(&n, &ty);
                }
            }
            HS::Expr(e) => {
                if matches!(e.k, HK::Hole(_)) {
                    self.ex(e);
                    return;
                }
                let v = self.ex(e);
                if !v.is_empty() && !simple(&v) {
                    w!(self, "(void)({});", v);
                }
                self.end_stmt();
            }
            HS::Assign(p, e) => {
                let ty = p.ty().clone();
                if self.count_up(p, e) {
                    return;
                }
                let v = self.ex(e);
                if let Some((HProj::Key(k), _)) = p.path.last() {
                    let Ty::Map(kt, _) = p.path.iter().rev().nth(1).map_or(&p.root_ty, |x| &x.1).clone() else { unreachable!() };
                    let v = self.settle_owned(v, &ty);
                    let k = self.ex(k);
                    let k = self.settle_owned(k, &kt);
                    let m = self.place(p, p.path.len() - 1);
                    let mt = self.t.n(&Ty::Map(kt, std::rc::Rc::new(ty)));
                    self.hand_over(&k);
                    self.hand_over(&v);
                    w!(self, "put_{}(&{}, {}, {});", mt, m, k, v);
                } else if self.t.rc(&ty) {
                    let v = self.settle_owned(v, &ty);
                    let q = self.place(p, p.path.len());
                    self.hand_over(&v);
                    // Release the old value last: it may keep others alive until now.
                    let old = self.tmp();
                    w!(self, "{} {} = {}; {} = {}; {}({});", self.t.c(&ty), old, q, q, v, self.t.rel(&ty), old);
                } else {
                    let v = if p.path.is_empty() { v } else { self.settle(&ty, v) };
                    let q = self.place(p, p.path.len());
                    w!(self, "{} = {};", q, v);
                }
                self.track(p);
                self.end_stmt();
            }
            HS::Append(p, e) => {
                let ty = p.ty().clone();
                // `s += a + b` appends the pieces one by one.
                let mut parts = vec![];
                fn split<'e>(e: &'e HExpr, o: &mut Vec<&'e HExpr>) {
                    match &e.k {
                        HK::Bin(BinOp::Add, a, b) if e.ty == Ty::Str => {
                            split(a, o);
                            split(b, o);
                        }
                        HK::Concat(xs) => xs.iter().for_each(|x| if x.ty == Ty::Str { split(x, o) } else { o.push(x) }),
                        _ => o.push(e),
                    }
                }
                split(e, &mut parts);
                let reads_self = root(e).is_none() && {
                    let mut u = HashMap::new();
                    uses_e(e, &mut u);
                    u.contains_key(&p.root)
                };
                if ty == Ty::Str && !reads_self {
                    let vs: Vec<String> = parts.iter().map(|x| self.ex(x)).collect();
                    let vs: Vec<String> = vs.into_iter().zip(&parts).map(|(v, x)| if matches!(x.k, HK::Str(_)) { v } else { self.settle(&x.ty, v) }).collect();
                    let q = self.place(p, p.path.len());
                    for (v, x) in vs.iter().zip(&parts) {
                        self.append_str(&format!("&{}", q), v, x);
                    }
                } else {
                    let v = self.ex(e);
                    let v = self.settle(&ty, v);
                    let q = self.place(p, p.path.len());
                    if ty == Ty::Str {
                        w!(self, "s_append(&{}, {}->d, {}->len);", q, v, v);
                    } else {
                        w!(self, "append_{}(&{}, {});", self.t.n(&ty), q, v);
                    }
                }
                self.end_stmt();
            }
            HS::OpAssign(p, op, e) => {
                let ty = p.ty().clone();
                let v = self.ex(e);
                let v = if p.path.is_empty() && self.tmps.is_empty() { v } else { self.settle(&ty, v) };
                let q = self.place(p, p.path.len());
                if p.path.is_empty() || self.pins.contains_key(&p.root) && p.path.len() == 1 && simple_index(&q) {
                    let r = self.arith(*op, &ty, q.clone(), v, s.line);
                    w!(self, "{} = {};", q, r);
                } else {
                    let ptr = self.tmp();
                    w!(self, "{} *{} = &{};", self.t.c(&ty), ptr, q);
                    let r = self.arith(*op, &ty, format!("*{}", ptr), v, s.line);
                    w!(self, "*{} = {};", ptr, r);
                }
                self.track(p);
                self.end_stmt();
            }
            HS::If(c, a, b) => {
                let c = self.cond(c);
                w!(self, "if ({}) {{", c);
                self.block(a, Kind::Block);
                if !b.is_empty() {
                    w!(self, "}} else {{");
                    self.block(b, Kind::Block);
                }
                w!(self, "}}");
            }
            HS::While(c, b) => {
                let mut u = HashMap::new();
                uses_e(c, &mut u);
                uses(b, &mut u);
                w!(self, "{{");
                let saved = self.pin(u);
                let (pre, v) = self.aside(|g| g.cond(c));
                if pre.is_empty() {
                    w!(self, "while ({}) {{", v);
                } else {
                    w!(self, "for (;;) {{\n{}if (!({})) break;", pre, v);
                }
                if self.polled || self.piece.is_some() {
                    w!(self, "R_POLL();");
                }
                let l = self.loop_body(b);
                w!(self, "}} {} }}", l);
                self.pins = saved;
            }
            HS::ForRange(slot, l, h, b, _) => {
                let natural = matches!(l.k, HK::Int(0..));
                let l = self.ex(l);
                let l = self.settle(&Ty::Int, l);
                let h = self.ex(h);
                let h = self.settle(&Ty::Int, h);
                self.end_stmt();
                self.push_scope(Kind::Block);
                let at = self.name(*slot);
                self.counted(s, Count { at, lo: l, hi: h, natural, over: None, vars: vec![*slot], body: b });
                self.pop_scope(false);
            }
            HS::ForArr(_, e, b, _) | HS::ForMap(_, _, e, b, _) => {
                w!(self, "{{");
                self.push_scope(Kind::Block);
                let a = self.borrow_for(e, b);
                let at = self.tmp();
                let (vars, len) = match &s.k {
                    HS::ForMap(k, v, ..) => (vec![*k, *v], "used"),
                    HS::ForArr(x, ..) => (vec![*x], "len"),
                    _ => unreachable!(),
                };
                let hi = format!("{}->{}", a, len);
                self.counted(s, Count { at, lo: "0".into(), hi, natural: true, over: Some((a, e.ty.clone())), vars, body: b });
                self.pop_scope(true);
                w!(self, "}}");
            }
            HS::Match(e, arms, _) => {
                w!(self, "{{");
                self.push_scope(Kind::Block);
                let v = self.ex(e);
                let lend = root(e).is_some_and(|r| !arms.iter().any(|a| mutates(&a.1, r)));
                let n = self.tmp();
                let v = if lend { v } else { self.take(v, &e.ty) };
                w!(self, "{} {} = {};", self.t.c(&e.ty), n, v);
                self.end_stmt();
                if !lend {
                    self.hold(&n, &e.ty);
                }
                let falls = arms.iter().any(|a| !crate::check::diverges(&a.1));
                self.arms(&n, &e.ty, arms, |g, b| g.block(b, Kind::Block));
                self.pop_scope(falls);
                w!(self, "}}");
            }
            HS::Return(e) => {
                let ret = self.f.ret.clone();
                let fails = self.f.fails;
                let Some(e) = e else {
                    self.leave(0, None, None);
                    w!(self, "return{};", if fails { " true" } else { "" });
                    return;
                };
                let done = |g: &mut Self, v: &str| {
                    if fails {
                        w!(g, "*out_ = {}; return true;", v);
                    } else {
                        w!(g, "return {};", v);
                    }
                };
                // Returning a local moves it out.
                if let HK::Local(s) = e.k {
                    let n = self.var(s);
                    if self.scopes.iter().any(|x| x.rel.iter().any(|r| r.0 == n)) && !self.scopes.iter().any(|s| matches!(s.kind, Kind::Attempt(..))) {
                        self.leave(0, Some(&n), None);
                        done(self, &n);
                        return;
                    }
                }
                let v = self.ex(e);
                let quiet = self.tmps.is_empty() && self.scopes.iter().all(|s| s.rel.is_empty() && !matches!(s.kind, Kind::Attempt(_, true)));
                let v = self.take(v, &ret);
                if quiet {
                    done(self, &v);
                    return;
                }
                let r = self.tmp();
                w!(self, "{} {} = {};", self.t.c(&ret), r, v);
                self.end_stmt();
                self.leave(0, None, Some((&r, &ret)));
                done(self, &r);
            }
            HS::Break | HS::Continue => {
                let to = self.scopes.iter().rposition(|s| matches!(s.kind, Kind::Loop)).unwrap();
                self.leave(to, None, None);
                let nested = self.loops.last().unwrap().2;
                if matches!(s.k, HS::Break) && self.piece.is_some() && self.loops.len() == 1 {
                    w!(self, "st_ = RS_BROKE;");
                }
                if matches!(s.k, HS::Continue) {
                    w!(self, "continue;");
                } else if nested || self.scopes[to..].iter().any(|s| matches!(s.kind, Kind::Switch)) {
                    let l = self.loops.last_mut().unwrap();
                    l.1 = true;
                    let k = l.0;
                    w!(self, "goto brk{};", k);
                } else {
                    w!(self, "break;");
                }
            }
            HS::Fail(e) => {
                let v = self.ex(e);
                let v = self.take(v, &Ty::Str);
                let n = self.tmp();
                w!(self, "S {} = {};", n, v);
                self.end_stmt();
                self.fail(&n);
            }
            HS::Assert(e, t) => {
                let c = self.cond(e);
                w!(self, "if (UNLIKELY(!({}))) r_trap({}, \"assert\", {});", c, s.line, c_str(format!("assert {}", t).as_bytes()));
            }
            HS::Attempt { body, err, els, keep, eff, .. } => {
                self.n += 1;
                let k = self.n;
                let tx = eff & (IO | FS) != 0;
                w!(self, "{{ S err{};", k);
                self.push_scope(Kind::Block);
                let mut snaps = vec![];
                for Keep { slot, parts } in keep {
                    let t = self.f.slots[*slot].ty.clone();
                    let v = self.lvalue(*slot);
                    // A second owner would have these parts copied. Of a list or a text the length
                    // is enough, and a map writes down what changes.
                    let ends: Vec<(String, Ty, String)> = parts
                        .iter()
                        .map(|g| {
                            let (mut at, mut ty) = (String::new(), &t);
                            for &i in g {
                                let Ty::Struct(s) = ty else { unreachable!() };
                                at += &format!(".f{}", i);
                                ty = &self.t.p.structs[*s].fields[i].1;
                            }
                            (at, ty.clone(), self.tmp())
                        })
                        .collect();
                    for (at, ty, x) in &ends {
                        if let Ty::Map(..) = ty {
                            self.features.insert("R_KEEP");
                            w!(self, "{} {x} = {v}{at}; int64_t {x}_ = keep_{}({x});", self.t.c(ty), self.t.n(ty));
                            self.scopes.last_mut().unwrap().rel.push((format!("{x}, {x}_"), ty.clone()));
                        } else {
                            w!(self, "int64_t {x} = {v}{at}->len;");
                        }
                    }
                    if ends.first().is_some_and(|e| e.0.is_empty()) {
                        snaps.push((None, v, t, ends));
                        continue;
                    }
                    let n = self.tmp();
                    w!(self, "{} {} = {}({});", self.t.c(&t), n, self.t.ret(&t), v);
                    for (at, ty, _) in &ends {
                        w!(self, "{}({}{}); {}{} = {};", self.t.rel(ty), n, at, n, at, self.t.empty(ty));
                    }
                    self.hold(&n, &t);
                    snaps.push((Some(n), v, t, ends));
                }
                if tx {
                    w!(self, "r_begin();");
                }
                self.push_scope(Kind::Attempt(k, tx));
                w!(self, "{{");
                self.block(body, Kind::Block);
                w!(self, "}}");
                self.scopes.pop();
                let held = std::mem::take(&mut self.scopes.last_mut().unwrap().rel);
                if !crate::check::diverges(body) {
                    if tx {
                        w!(self, "if (!r_commit(&err{})) goto else{};", k, k);
                    }
                    self.release(&held);
                    w!(self, "goto ok{};", k);
                }
                w!(self, "else{}:;", k);
                for (n, v, t, ends) in &snaps {
                    for (at, ty, x) in ends {
                        if let Ty::Map(..) = ty {
                            w!(self, "undo_{}(&{v}{at}, {x}, {x}_);", self.t.n(ty));
                        } else {
                            w!(self, "{}(&{v}{at}, {x});", self.t.cut(ty));
                        }
                    }
                    let Some(n) = n else { continue };
                    if !self.t.rc(t) {
                        w!(self, "{} = {};", v, n);
                        continue;
                    }
                    let old = self.tmp();
                    w!(self, "{} {} = {}; {} = {};", self.t.c(t), old, v, v, n);
                    for (at, ty, _) in ends {
                        w!(self, "{v}{at} = {old}{at}; {old}{at} = {};", self.t.empty(ty));
                    }
                    w!(self, "{}({});", self.t.rel(t), old);
                }
                self.push_scope(Kind::Block);
                if let Some(s) = err {
                    let n = self.name(*s);
                    w!(self, "S {} = err{};", n, k);
                    self.hold(&n, &Ty::Str);
                } else {
                    w!(self, "rel_S(err{});", k);
                }
                w!(self, "{{");
                self.block(els, Kind::Block);
                w!(self, "}}");
                self.pop_scope(!crate::check::diverges(els));
                w!(self, "ok{}:;", k);
                self.pop_scope(true);
                w!(self, "}}");
            }
        }
    }

    /// In a piece, note how far a sum strays, to tell later whether it overflowed.
    fn track(&mut self, p: &HPlace) {
        if p.path.is_empty() && self.piece.as_ref().is_some_and(|s| s.contains(&p.root)) {
            let (n, v) = (self.var(p.root), self.lvalue(p.root));
            w!(self, "if ({v} < {n}_lo) {n}_lo = {v}; if ({v} > {n}_hi) {n}_hi = {v};");
        }
    }

    /// `m[k] = (get(m, k) ?? a) op b` on numbers: one lookup instead of two.
    fn count_up(&mut self, p: &'p HPlace, e: &'p HExpr) -> bool {
        let [(HProj::Key(k), vt)] = &p.path[..] else { return false };
        let (HK::Bin(op, l, b), Ty::Int | Ty::Float) = (&e.k, vt) else { return false };
        let (HK::Coalesce(g, a, _), HK::Local(ks)) = (&l.k, &k.k) else { return false };
        let HK::Builtin(B::Get, args) = &g.k else { return false };
        let same = |a: &HArg, s: usize| matches!(a, HArg::Val(HExpr { k: HK::Local(x), .. }) if *x == s);
        if e.ty != *vt || !same(&args[0], p.root) || !same(&args[1], *ks) || !matches!(a.k, HK::Int(_) | HK::Float(_)) {
            return false;
        }
        let (a, b, k2) = (self.ex(a), self.ex(b), self.ex(k));
        let b = self.settle(vt, b);
        let k2 = self.take(k2, &k.ty);
        let (q, had) = (self.tmp(), self.tmp());
        let (n, m, c) = (self.t.n(&p.root_ty), self.lvalue(p.root), self.t.c(vt));
        w!(self, "bool {had}; {c} *{q} = slot_{n}(&{m}, {k2}, &{had}); if (!{had}) *{q} = {a};");
        let r = self.arith(*op, vt, format!("*{}", q), b, e.line);
        w!(self, "*{} = {};", q, r);
        self.end_stmt();
        true
    }

    /// A named value the statement owns. It stays registered, so that a failure while
    /// the target is worked out releases it; `hand_over` it just before storing it.
    fn settle_owned(&mut self, v: String, t: &Ty) -> String {
        if !self.t.rc(t) {
            return self.settle(t, v);
        }
        if self.tmps.iter().any(|x| x.0 == v) {
            return v;
        }
        let v = self.take(v, t);
        self.owned(t, v)
    }

    fn hand_over(&mut self, v: &str) {
        self.tmps.retain(|x| x.0 != v);
    }

    /// A container to iterate: borrowed when the body leaves it alone, shared otherwise.
    fn borrow_for(&mut self, e: &'p HExpr, b: &'p [HStmt]) -> String {
        let v = self.ex(e);
        let lend = root(e).is_some_and(|r| !mutates(b, r));
        let v = if lend { v } else { self.take(v, &e.ty) };
        let n = self.tmp();
        w!(self, "{} {} = {};", self.t.c(&e.ty), n, v);
        self.end_stmt();
        if !lend {
            self.hold(&n, &e.ty);
        }
        n
    }

    /// Before a loop: load the buffer and length of arrays that cannot move inside it.
    fn pin(&mut self, u: HashMap<usize, Use>) -> HashMap<usize, (String, String)> {
        let saved = self.pins.clone();
        let mut us: Vec<(usize, Use)> = u.into_iter().collect();
        us.sort_by_key(|x| x.0);
        for (s, x) in us {
            let live = self.scopes.iter().any(|c| c.slots.contains(&s));
            let Ty::Arr(e) = self.f.slots[s].ty.clone() else { continue };
            if !live || x.moved || self.pins.contains_key(&s) || !(x.read || x.write) || (x.write && x.whole) {
                continue;
            }
            let v = self.lvalue(s);
            if x.write {
                w!(self, "uniq_{}(&{});", self.t.n(&self.f.slots[s].ty), v);
            }
            let (d, n) = (self.tmp(), self.tmp());
            w!(self, "{} *{}{} = {}->d; const int64_t {} = {}->len;", self.t.c(&e), if x.write { "restrict " } else { "" }, d, v, n, v);
            self.pins.insert(s, (d, n));
        }
        saved
    }

    fn arms<T>(&mut self, n: &str, ty: &Ty, arms: &'p [(Vec<HPat>, T)], mut body: impl FnMut(&mut Self, &'p T)) {
        let scalar = matches!(ty, Ty::Enum(_));
        if scalar {
            let Ty::Enum(e) = ty else { unreachable!() };
            w!(self, "switch ({}) {{", self.t.tag(*e, n));
            let mut seen = HashSet::new();
            let mut wild = false;
            for (ps, b) in arms {
                if wild {
                    break;
                }
                let mut any = false;
                for p in ps {
                    match p {
                        HPat::Wild => {
                            w!(self, "default:");
                            wild = true;
                            any = true;
                        }
                        HPat::Variant(t, _) if seen.insert(*t) => {
                            w!(self, "case {}:", t);
                            any = true;
                        }
                        _ => {}
                    }
                }
                if !any {
                    continue;
                }
                w!(self, "{{");
                self.push_scope(Kind::Switch);
                if let [HPat::Variant(t, slots)] = &ps[..] {
                    for (j, s) in slots.iter().enumerate() {
                        if let Some(s) = s {
                            let ty = self.f.slots[*s].ty.clone();
                            let v = self.name(*s);
                            w!(self, "{} {} = {}->u.v{}.p{};", self.t.c(&ty), v, n, t, j);
                        }
                    }
                }
                body(self, b);
                self.pop_scope(false);
                w!(self, "}} break;");
            }
            if !wild {
                w!(self, "default: __builtin_unreachable();");
            }
            w!(self, "}}");
            return;
        }
        let mut first = true;
        let mut closed = false;
        for (i, (ps, b)) in arms.iter().enumerate() {
            let mut tests = vec![];
            let mut wild = false;
            for p in ps {
                match p {
                    HPat::Wild => wild = true,
                    HPat::Some(_) => tests.push(self.t.has(ty, n)),
                    HPat::None => tests.push(format!("!{}", self.t.has(ty, n))),
                    HPat::Int(k) => tests.push(format!("{} == {}", n, int(*k))),
                    HPat::Bool(k) => tests.push(format!("{} == {}", n, k)),
                    HPat::Str(s) => {
                        let l = self.lit(s);
                        tests.push(format!("eq_S({}, {})", n, l));
                    }
                    HPat::Variant(..) => unreachable!(),
                }
            }
            // The last arm of an exhaustive match needs no test.
            wild |= i + 1 == arms.len();
            let head = if wild { String::new() } else { format!("if ({}) ", tests.join(" || ")) };
            w!(self, "{}{}{{", if first { "" } else { "else " }, head);
            first = false;
            self.push_scope(Kind::Block);
            if let [HPat::Some(Some(s))] = &ps[..] {
                let ty2 = self.f.slots[*s].ty.clone();
                let v = self.name(*s);
                w!(self, "{} {} = {};", self.t.c(&ty2), v, self.t.val(ty, n));
            }
            body(self, b);
            self.pop_scope(false);
            w!(self, "}}");
            if wild {
                closed = true;
                break;
            }
        }
        debug_assert!(closed);
    }

    // ---- places ----

    fn lvalue(&self, s: usize) -> String {
        if self.is_mut_param(s) { format!("(*{})", self.var(s)) } else { self.var(s) }
    }

    /// C lvalue for the first `n` projections of a place, unshared along the way.
    fn place(&mut self, p: &'p HPlace, n: usize) -> String {
        let mut cur = self.lvalue(p.root);
        let mut ty = p.root_ty.clone();
        for (i, (x, after)) in p.path[..n].iter().enumerate() {
            match x {
                HProj::Field(k) => cur = format!("{}.f{}", cur, k),
                HProj::Index(e) => {
                    let ix = self.ex(e);
                    if let (0, Some((d, len))) = (i, self.pins.get(&p.root).cloned()) {
                        cur = format!("{}[r_idx({}, {}, {})]", d, ix, len, p.line);
                    } else {
                        let ix = self.settle(&Ty::Int, ix);
                        let q = self.tmp();
                        w!(self, "uniq_{}(&{});", self.t.n(&ty), cur);
                        w!(self, "{} *{} = &{}->d[r_idx({}, {}->len, {})];", self.t.c(after), q, cur, ix, cur, p.line);
                        cur = format!("(*{})", q);
                    }
                }
                HProj::Key(e) => {
                    let k = self.ex(e);
                    let mt = self.t.n(&ty);
                    let (s, q) = (self.tmp(), self.tmp());
                    w!(self, "uniq_{}(&{}); int64_t {} = at_{}({}, {});", mt, cur, s, mt, cur, k);
                    w!(self, "if (UNLIKELY({} < 0)) r_trap({}, \"key\", \"key is not in the map; use get(m, k) ?? init\");", s, p.line);
                    w!(self, "if (KEPT({cur})) note_{mt}({cur}, {s}, true);");
                    w!(self, "{} *{} = &{}->e[{}].v;", self.t.c(after), q, cur, s);
                    cur = format!("(*{})", q);
                }
            }
            ty = after.clone();
        }
        cur
    }

    // ---- expressions ----

    fn append_str(&mut self, to: &str, v: &str, x: &HExpr) {
        match (&x.k, &x.ty) {
            (HK::Str(s), _) => {
                if !s.is_empty() {
                    w!(self, "s_append({}, {}, {});", to, c_str(s), s.len());
                }
            }
            (_, Ty::Str) => w!(self, "s_append({}, {}->d, {}->len);", to, v, v),
            (_, t) => {
                self.t.need_fmt(t);
                w!(self, "fmt_{}({}, {});", self.t.n(t), to, v);
            }
        }
    }

    fn arith(&mut self, op: BinOp, t: &Ty, a: String, b: String, line: u32) -> String {
        use BinOp::*;
        match (t, op) {
            (Ty::Int, Add | Sub | Mul | Div | Rem | Shl | Shr) => {
                let f = match op {
                    Add => "add",
                    Sub => "sub",
                    Mul => "mul",
                    Div => "div",
                    Rem => "rem",
                    Shl => "shl",
                    _ => "shr",
                };
                // Division by a nonzero constant needs no checks.
                if matches!(op, Div | Rem) && b.strip_prefix("INT64_C(").and_then(|x| x.strip_suffix(')')).is_some_and(|x| x.parse::<i64>().is_ok_and(|x| x > 0)) {
                    return format!("({} {} {})", a, op.text(), b);
                }
                format!("r_{}({}, {}, {})", f, a, b, line)
            }
            (Ty::Float, Rem) => format!("fmod({}, {})", a, b),
            (Ty::Int | Ty::Float, _) => format!("({} {} {})", a, op.text(), b),
            (Ty::Str, Lt | Le | Gt | Ge) => format!("(cmp_S({}, {}) {} 0)", a, b, op.text()),
            (_, Eq | Ne) => {
                self.t.need_eq(t);
                format!("{}eq_{}({}, {})", if op == Ne { "!" } else { "" }, self.t.n(t), a, b)
            }
            (Ty::Str, Add) => self.owned(t, format!("s_cat({}, {})", a, b)),
            (_, Add) => {
                let n = self.t.n(t);
                self.owned(t, format!("cat_{}({}, {})", n, a, b))
            }
            _ => unreachable!(),
        }
    }

    /// `if`-like expressions: a ternary when both sides are plain, else a variable.
    fn choose(&mut self, t: &Ty, c: String, a: &mut dyn FnMut(&mut Self) -> String, b: &mut dyn FnMut(&mut Self) -> String) -> String {
        let outer = std::mem::take(&mut self.tmps);
        self.outer.push(outer);
        let rc = self.t.rc(t);
        let side = |g: &mut Self, f: &mut dyn FnMut(&mut Self) -> String| {
            let (pre, v) = g.aside(|g| f(g));
            let v = if rc { g.take(v, t) } else { v };
            let rel = std::mem::take(&mut g.tmps);
            (pre, v, rel)
        };
        let x = side(self, a);
        let y = side(self, b);
        self.tmps = self.outer.pop().unwrap();
        if !rc && x.0.is_empty() && y.0.is_empty() {
            return format!("({} ? {} : {})", c, x.1, y.1);
        }
        let n = self.tmp();
        self.t.need(t);
        w!(self, "{} {};", self.t.c(t), n);
        w!(self, "if ({}) {{", c);
        for (i, (pre, v, rel)) in [x, y].into_iter().enumerate() {
            if i == 1 {
                w!(self, "}} else {{");
            }
            self.o.push_str(&pre);
            w!(self, "{} = {};", n, v);
            for (m, t) in rel.iter().rev() {
                w!(self, "{}({});", self.t.rel(t), m);
            }
        }
        w!(self, "}}");
        if rc {
            self.tmps.push((n.clone(), t.clone()));
        }
        n
    }

    /// A value to borrow until the end of the statement. Never evaluated more than once
    /// unless `simple`.
    fn ex(&mut self, e: &'p HExpr) -> String {
        match &e.k {
            HK::Int(i) => int(*i),
            HK::Float(f) => {
                if f.is_infinite() {
                    return if *f > 0.0 { "INFINITY".into() } else { "(-INFINITY)".into() };
                }
                let s = format!("{:?}", f);
                if *f < 0.0 || s.starts_with('-') { format!("({})", s) } else { s }
            }
            HK::Bool(b) => b.to_string(),
            HK::Str(s) => self.lit(s),
            HK::Local(s) => self.lvalue(*s),
            HK::NoneV => {
                self.t.need(&e.ty);
                format!("(({}){{0}})", self.t.n(&e.ty))
            }
            HK::Some(x) => {
                self.t.need(&e.ty);
                let v = self.ex(x);
                let v = self.take(v, &x.ty);
                let v = self.t.some(&e.ty, &v);
                if self.t.rc(&e.ty) { self.owned(&e.ty, v) } else { format!("({})", v) }
            }
            HK::Hole(h) => {
                w!(self, "r_trap({}, \"hole\", {});", e.line, c_str(format!("reached hole ?{}", self.p.holes[*h].name).as_bytes()));
                if e.ty == Ty::Unit {
                    return String::new();
                }
                self.t.need(&e.ty);
                format!("(({}){{0}})", self.t.c(&e.ty))
            }
            HK::Bin(op, a, b) => {
                let x = self.ex(a);
                let y = self.ex(b);
                self.arith(*op, &a.ty, x, y, e.line)
            }
            HK::And(a, b) => {
                let c = self.ex(a);
                self.choose(&Ty::Bool, c, &mut |g| g.ex(b), &mut |_| "false".into())
            }
            HK::Or(a, b) => {
                let c = self.ex(a);
                self.choose(&Ty::Bool, c, &mut |_| "true".into(), &mut |g| g.ex(b))
            }
            HK::Coalesce(a, b, _) => {
                let o = self.ex(a);
                let o = self.settle(&a.ty, o);
                let (h, v) = (self.t.has(&a.ty, &o), self.t.val(&a.ty, &o));
                self.choose(&e.ty, h, &mut |_| v.clone(), &mut |g| g.ex(b))
            }
            HK::If(c, a, b) => {
                let c = self.ex(c);
                self.choose(&e.ty, c, &mut |g| g.ex(a), &mut |g| g.ex(b))
            }
            HK::Match(x, arms, _) => {
                self.t.need(&e.ty);
                let v = self.ex(x);
                let v = self.settle(&x.ty, v);
                let n = self.tmp();
                w!(self, "{} {};", self.t.c(&e.ty), n);
                let outer = std::mem::take(&mut self.tmps);
                self.outer.push(outer);
                self.arms(&v, &x.ty, arms, |g, b| {
                    let r = g.ex(b);
                    let r = g.take(r, &b.ty);
                    w!(g, "{} = {};", n, r);
                    g.end_stmt();
                });
                self.tmps = self.outer.pop().unwrap();
                if self.t.rc(&e.ty) {
                    self.tmps.push((n.clone(), e.ty.clone()));
                }
                n
            }
            HK::Not(a) => format!("(!{})", self.ex(a)),
            HK::BitNot(a) => format!("(~{})", self.ex(a)),
            HK::Neg(a) => {
                let v = self.ex(a);
                if e.ty == Ty::Int { format!("r_neg({}, {})", v, e.line) } else { format!("(-{})", v) }
            }
            HK::Index(a, i) => {
                if let HK::Local(s) = a.k {
                    if let Some((d, n)) = self.pins.get(&s).cloned() {
                        let i = self.ex(i);
                        return format!("{}[r_idx({}, {}, {})]", d, i, n, e.line);
                    }
                }
                let b = self.ex(a);
                let b = if simple(&b) { b } else { self.settle(&a.ty, b) };
                let i = self.ex(i);
                format!("{}->d[r_idx({}, {}->len, {})]", b, i, b, e.line)
            }
            HK::Key(a, k) => {
                let b = self.ex(a);
                let b = self.settle(&a.ty, b);
                let k = self.ex(k);
                let s = self.tmp();
                w!(self, "int64_t {} = at_{}({}, {});", s, self.t.n(&a.ty), b, k);
                w!(self, "if (UNLIKELY({} < 0)) r_trap({}, \"key\", \"key is not in the map; get(m, k) returns an optional\");", s, e.line);
                format!("{}->e[{}].v", b, s)
            }
            HK::Field(a, i) => {
                let b = self.ex(a);
                format!("{}.f{}", b, i)
            }
            HK::Arr(xs) => {
                self.t.need(&e.ty);
                let Ty::Arr(et) = &e.ty else { unreachable!() };
                let n = self.t.n(&e.ty);
                if xs.is_empty() {
                    return format!("(({})&r_empty)", n);
                }
                let vs: Vec<String> = xs.iter().map(|x| self.ex(x)).collect();
                let vs: Vec<String> = vs.into_iter().map(|v| self.take(v, et)).collect();
                let a = self.owned(&e.ty, format!("new_{}({})", n, vs.len()));
                for (i, v) in vs.iter().enumerate() {
                    w!(self, "{}->d[{}] = {};", a, i, v);
                }
                w!(self, "{}->len = {};", a, vs.len());
                a
            }
            HK::Map(xs) => {
                self.t.need(&e.ty);
                let Ty::Map(kt, vt) = &e.ty else { unreachable!() };
                let n = self.t.n(&e.ty);
                if xs.is_empty() {
                    return format!("(({})&r_empty_m)", n);
                }
                let m = self.owned(&e.ty, format!("new_{}()", n));
                for (k, v) in xs {
                    let k = self.ex(k);
                    let v = self.ex(v);
                    let (k, v) = (self.take(k, kt), self.take(v, vt));
                    w!(self, "put_{}(&{}, {}, {});", n, m, k, v);
                }
                m
            }
            HK::Struct(s, xs) => {
                self.t.need(&e.ty);
                let vs: Vec<String> = xs.iter().map(|x| self.ex(x)).collect();
                let vs: Vec<String> = vs.into_iter().zip(xs).map(|(v, x)| self.take(v, &x.ty)).collect();
                let _ = s;
                let v = format!("(({}){{{}}})", self.t.n(&e.ty), if vs.is_empty() { "0".into() } else { vs.join(", ") });
                if self.t.rc(&e.ty) { self.owned(&e.ty, v) } else { v }
            }
            HK::Variant(en, tag, xs) => {
                self.t.need(&e.ty);
                let n = self.t.n(&e.ty);
                if self.t.plain_enum(*en) {
                    return tag.to_string();
                }
                if xs.is_empty() {
                    return format!("(({})(uintptr_t){})", n, tag * 2 + 1);
                }
                let vs: Vec<String> = xs.iter().map(|x| self.ex(x)).collect();
                let vs: Vec<String> = vs.into_iter().zip(xs).map(|(v, x)| self.take(v, &x.ty)).collect();
                self.owned(&e.ty, format!("mk{}_{}({})", tag, n, vs.join(", ")))
            }
            HK::Concat(xs) => {
                let vs: Vec<String> = xs.iter().map(|x| {
                    let v = self.ex(x);
                    if matches!(x.k, HK::Str(_)) { v } else { self.settle(&x.ty, v) }
                }).collect();
                let s = self.owned(&Ty::Str, "EMPTY_S".into());
                for (v, x) in vs.iter().zip(xs) {
                    self.append_str(&format!("&{}", s), v, x);
                }
                s
            }
            HK::Call(f, args) => self.call(*f, args, e),
            HK::Builtin(b, args) => self.builtin(*b, args, e),
        }
    }

    fn call(&mut self, f: usize, args: &'p [HArg], e: &'p HExpr) -> String {
        let h = &self.p.fns[f];
        let mut vs = vec![];
        let mut quiet = h.eff == 0 && !h.fails;
        for a in args {
            vs.push(match a {
                HArg::Val(e) => self.ex(e),
                HArg::Mut(p) => {
                    quiet = false;
                    let q = self.place(p, p.path.len());
                    format!("&{}", q)
                }
                HArg::Fun(_) => unreachable!(),
            });
        }
        self.t.need(&e.ty);
        let name = format!("f_{}", h.name);
        if h.fails {
            let r = if e.ty == Ty::Unit { String::new() } else { self.tmp() };
            if e.ty != Ty::Unit {
                w!(self, "{} {};", self.t.c(&e.ty), r);
                vs.push(format!("&{}", r));
            }
            let m = self.tmp();
            vs.push(format!("&{}", m));
            w!(self, "S {}; if (UNLIKELY(!{}({}))) {{", m, name, vs.join(", "));
            self.fail(&m);
            w!(self, "}}");
            if self.t.rc(&e.ty) {
                self.tmps.push((r.clone(), e.ty.clone()));
            }
            return r;
        }
        let c = format!("{}({})", name, vs.join(", "));
        if e.ty == Ty::Unit {
            w!(self, "{};", c);
            return String::new();
        }
        if quiet && !self.t.rc(&e.ty) {
            return c;
        }
        self.owned(&e.ty, c)
    }

    fn builtin(&mut self, b: B, args: &'p [HArg], e: &'p HExpr) -> String {
        use B::*;
        let l = e.line;
        self.t.need(&e.ty);
        if let Some(HArg::Mut(p)) = args.first() {
            let mut vs = vec![];
            for a in &args[1..] {
                if let HArg::Val(x) = a {
                    let v = self.ex(x);
                    vs.push(if matches!(b, Push | Insert) && std::ptr::eq(a, args.last().unwrap()) { self.settle_owned(v, &x.ty) } else { self.settle(&x.ty, v) });
                }
            }
            let t = p.ty().clone();
            let n = self.t.n(&t);
            let q = self.place(p, p.path.len());
            if let (Push | Insert, Some(v)) = (b, vs.last()) {
                self.hand_over(v);
            }
            let et = match &t {
                Ty::Arr(e) => (**e).clone(),
                _ => Ty::Unit,
            };
            match b {
                Push => w!(self, "push_{}(&{}, {});", n, q, vs[0]),
                Insert => w!(self, "insert_{}(&{}, {}, {}, {});", n, q, vs[0], vs[1], l),
                Swap => w!(self, "swap_{}(&{}, {}, {}, {});", n, q, vs[0], vs[1], l),
                Reverse => w!(self, "reverse_{}(&{});", n, q),
                Remove => w!(self, "remove_{}(&{}, {});", n, q, vs[0]),
                Sort => {
                    add(&mut self.t.sort, &et);
                    w!(self, "uniq_{}(&{}); sort_{}({}->d, {}->len);", n, q, self.t.n(&et), q, q);
                }
                SortBy => {
                    let HArg::Fun(f) = args[1] else { unreachable!() };
                    w!(self, "uniq_{}(&{}); by_{}_{}({}->d, {}->len);", n, q, f, n, q, q);
                }
                RemoveAt => return self.owned(&e.ty, format!("remove_{}(&{}, {}, {})", n, q, vs[0], l)),
                Pop => {
                    let r = self.tmp();
                    w!(self, "{} {} = {{0}}; if ({}->len) {{ uniq_{}(&{}); {} = {}; }}", self.t.n(&e.ty), r, q, n, q, r, self.t.some(&e.ty, &format!("{}->d[--{}->len]", q, q)));
                    if self.t.rc(&e.ty) {
                        self.tmps.push((r.clone(), e.ty.clone()));
                    }
                    return r;
                }
                _ => unreachable!(),
            }
            return String::new();
        }
        let xs: Vec<&'p HExpr> = args.iter().map(|a| if let HArg::Val(e) = a { e } else { unreachable!() }).collect();
        let mut a: Vec<String> = xs.iter().map(|x| self.ex(x)).collect();
        // Pinned arrays know their length.
        if b == Len {
            if let HK::Local(s) = xs[0].k {
                if let Some((_, n)) = self.pins.get(&s) {
                    return n.clone();
                }
            }
        }
        let t0 = xs.first().map_or(Ty::Unit, |x| x.ty.clone());
        let n0 = self.t.n(&t0);
        let own = |g: &mut Self, s: String| g.owned(&e.ty, s);
        let int0 = t0 == Ty::Int;
        match b {
            Len if t0 == Ty::Str => format!("s_count({})", a[0]),
            Len => format!("{}->len", a[0]),
            ByteLen => format!("{}->len", a[0]),
            ByteSlice => own(self, format!("s_bslice({}, {}, {}, {})", a[0], a[1], a[2], l)),
            Slice => {
                let f = if t0 == Ty::Str { "s_slice".into() } else { format!("slice_{}", n0) };
                own(self, format!("{}({}, {}, {}, {})", f, a[0], a[1], a[2], l))
            }
            Contains => match t0 {
                Ty::Str => format!("(s_find({}, {}, 0) >= 0)", a[0], a[1]),
                Ty::Map(..) => format!("(at_{}({}, {}) >= 0)", n0, a[0], a[1]),
                _ => {
                    self.t.need_eq(&t0);
                    format!("(find_{}({}, {}) >= 0)", n0, a[0], a[1])
                }
            },
            IndexOf => {
                let f = if t0 == Ty::Str {
                    let s = self.settle(&t0, a[0].clone());
                    format!("s_pos({}, s_find({}, {}, 0))", s, s, a[1])
                } else {
                    self.t.need_eq(&t0);
                    format!("find_{}({}, {})", n0, a[0], a[1])
                };
                let i = self.tmp();
                w!(self, "int64_t {} = {};", i, f);
                format!("((O_I){{{} >= 0, {}}})", i, i)
            }
            Fill => own(self, format!("fill_{}({}, {}, {})", self.t.n(&e.ty), a[0], a[1], l)),
            Get => {
                let m = self.settle(&t0, a[0].clone());
                let Ty::Map(_, vt) = &t0 else { unreachable!() };
                let i = self.tmp();
                w!(self, "int64_t {} = at_{}({}, {});", i, n0, m, a[1]);
                let v = format!("{}({}->e[{}].v)", self.t.ret(vt), m, i);
                let v = self.t.some(&e.ty, &v);
                own(self, format!("{} < 0 ? ({}){{0}} : {}", i, self.t.n(&e.ty), v))
            }
            Keys | Values => {
                let m = self.settle(&t0, a[0].clone());
                let Ty::Map(kt, vt) = &t0 else { unreachable!() };
                let (f, ft) = if b == Keys { ("k", kt) } else { ("v", vt) };
                let n = self.t.n(&e.ty);
                let r = own(self, format!("new_{}({}->len)", n, m));
                let i = self.tmp();
                w!(self, "for (int64_t {i} = 0; {i} < {m}->used; {i}++) if ({m}->e[{i}].live) {r}->d[{r}->len++] = {}({m}->e[{i}].{f});", self.t.ret(ft));
                r
            }
            Split => own(self, format!("s_split({}, {})", a[0], a[1])),
            Join => own(self, format!("s_join({}, {})", a[0], a[1])),
            Trim => own(self, format!("s_trim({})", a[0])),
            Upper => own(self, format!("s_case({}, 'a', 'z')", a[0])),
            Lower => own(self, format!("s_case({}, 'A', 'Z')", a[0])),
            Replace => own(self, format!("s_replace({}, {}, {})", a[0], a[1], a[2])),
            StartsWith => format!("s_starts({}, {})", a[0], a[1]),
            EndsWith => format!("s_ends({}, {})", a[0], a[1]),
            ToStr => {
                if t0 == Ty::Str {
                    return a.remove(0);
                }
                let v = self.settle(&t0, a.remove(0));
                let s = own(self, "EMPTY_S".into());
                self.append_str(&format!("&{}", s), &v, xs[0]);
                s
            }
            ParseInt | ParseFloat => {
                let o = self.tmp();
                w!(self, "{} {} = {{0}}; {}.has = s_parse_{}({}, &{}.v);", self.t.n(&e.ty), o, o, if b == ParseInt { "int" } else { "float" }, a[0], o);
                o
            }
            Code | ByteAt => {
                let s = self.settle(&t0, a[0].clone());
                format!("{}({}, {}, {})", if b == Code { "s_code" } else { "s_byte" }, s, a[1], l)
            }
            Chr => own(self, format!("s_chr({}, {})", a[0], l)),
            Fixed => own(self, format!("s_fixed({}, {}, {})", a[0], a[1], l)),
            Abs if int0 => format!("r_abs({}, {})", a[0], l),
            Abs => format!("fabs({})", a[0]),
            Min => format!("r_min({}, {})", a[0], a[1]),
            Max => format!("r_max({}, {})", a[0], a[1]),
            Pow if int0 => format!("r_ipow({}, {}, {})", a[0], a[1], l),
            Pow => format!("pow({}, {})", a[0], a[1]),
            Sqrt => format!("sqrt({})", a[0]),
            Floor => format!("floor({})", a[0]),
            Ceil => format!("ceil({})", a[0]),
            Round => format!("round({})", a[0]),
            Sin => format!("sin({})", a[0]),
            Cos => format!("cos({})", a[0]),
            Exp => format!("exp({})", a[0]),
            Ln => format!("log({})", a[0]),
            Atan2 => format!("atan2({}, {})", a[0], a[1]),
            ToFloat => format!("((double){})", a[0]),
            ToInt => format!("r_toint({}, {})", a[0], l),
            WrapAdd | WrapSub | WrapMul => {
                let op = [(WrapAdd, "+"), (WrapSub, "-"), (WrapMul, "*")].iter().find(|x| x.0 == b).unwrap().1;
                format!("((int64_t)((uint64_t){} {} (uint64_t){}))", a[0], op, a[1])
            }
            CheckedAdd | CheckedSub | CheckedMul => {
                let op = [(CheckedAdd, "add"), (CheckedSub, "sub"), (CheckedMul, "mul")].iter().find(|x| x.0 == b).unwrap().1;
                let o = self.tmp();
                w!(self, "O_I {}; {}.has = !__builtin_{}_overflow({}, {}, &{}.v);", o, o, op, a[0], a[1], o);
                o
            }
            Unwrap => {
                let o = self.settle(&t0, a[0].clone());
                w!(self, "if (UNLIKELY(!{})) r_trap({}, \"unwrap\", \"unwrap of none\");", self.t.has(&t0, &o), l);
                self.t.val(&t0, &o)
            }
            IsSome => {
                let o = self.settle(&t0, a[0].clone());
                self.t.has(&t0, &o)
            }
            Print | Eprint => {
                let err = b == Eprint;
                let s = if t0 == Ty::Str {
                    let v = a.remove(0);
                    self.take(v, &Ty::Str)
                } else {
                    let v = self.settle(&t0, a.remove(0));
                    let s = self.tmp();
                    w!(self, "S {} = EMPTY_S;", s);
                    self.append_str(&format!("&{}", s), &v, xs[0]);
                    s
                };
                w!(self, "r_print({}, {});", s, err);
                String::new()
            }
            ReadLine => own(self, "r_read_line()".into()),
            Args => own(self, "r_args()".into()),
            FileExists => {
                let v = self.tmp();
                w!(self, "bool {} = r_file_exists({});", v, a[0]);
                v
            }
            NowMs => {
                let v = self.tmp();
                w!(self, "int64_t {} = r_now_ms();", v);
                v
            }
            RandInt => {
                let v = self.tmp();
                w!(self, "int64_t {} = r_rand_int({}, {}, {});", v, a[0], a[1], l);
                v
            }
            ReadFile | WriteFile | AppendFile | ListDir | RemoveFile | RunCmd => {
                let m = self.tmp();
                let r = self.tmp();
                let c = match b {
                    ReadFile => {
                        w!(self, "S {};", r);
                        format!("r_read_file({}, &{}, &{})", a[0], r, m)
                    }
                    ListDir => {
                        self.features.insert("R_LIST_DIR");
                        w!(self, "A_S {};", r);
                        format!("r_list_dir({}, &{}, &{})", a[0], r, m)
                    }
                    WriteFile => format!("r_write_file({}, {}, &{})", a[0], a[1], m),
                    AppendFile => format!("r_append_file({}, {}, &{})", a[0], a[1], m),
                    RemoveFile => format!("r_remove_file({}, &{})", a[0], m),
                    _ => {
                        self.features.insert("R_RUN_CMD");
                        w!(self, "{} {};", self.t.n(&e.ty), r);
                        format!("r_run_cmd({}, {}, &{r}.f0, &{r}.f1, &{r}.f2, &{m})", a[0], a[1])
                    }
                };
                w!(self, "S {}; if (UNLIKELY(!{})) {{", m, c);
                self.fail(&m);
                w!(self, "}}");
                if e.ty == Ty::Unit {
                    return String::new();
                }
                self.tmps.push((r.clone(), e.ty.clone()));
                r
            }
            _ => unreachable!(),
        }
    }

    fn proto(&self, h: &HFn) -> String {
        let mut ps: Vec<String> = h
            .params
            .iter()
            .enumerate()
            .map(|(i, p)| {
                let n: String = format!("v{}_{}", i, h.slots[i].name);
                if p.mutable { format!("{} *restrict {}", self.t.c(&p.ty), n) } else { format!("{} {}", self.t.c(&p.ty), n) }
            })
            .collect();
        let mut ret = self.t.c(&h.ret);
        if h.fails {
            if h.ret != Ty::Unit {
                ps.push(format!("{} *restrict out_", ret));
            }
            ps.push("S *restrict err_".into());
            ret = "bool".into();
        }
        format!("static {} f_{}({})", ret, h.name, if ps.is_empty() { "void".into() } else { ps.join(", ") })
    }

    fn func(&mut self, h: &'p HFn) {
        self.f = h;
        self.names.clear();
        self.pins.clear();
        self.scopes.clear();
        self.push_scope(Kind::Block);
        for i in 0..h.params.len() {
            self.name(i);
            self.t.need(&h.params[i].ty);
        }
        self.t.need(&h.ret);
        w!(self, "{} {{", self.proto(h));
        // Endless recursion must notice a stop too.
        if self.polled && h.calls.iter().any(|c| std::ptr::eq(&self.p.fns[*c], h) || self.p.reach(*c).iter().any(|r| std::ptr::eq(&self.p.fns[*r], h))) {
            w!(self, "R_POLL();");
        }
        for (e, t) in &h.pre {
            let c = self.cond(e);
            w!(self, "if (UNLIKELY(!({}))) r_trap({}, \"pre\", {});", c, h.line, c_str(format!("a call to {} breaks `pre {}`", h.name, t).as_bytes()));
        }
        self.block(&h.body, Kind::Block);
        if !crate::check::diverges(&h.body) && h.fails {
            w!(self, "return true;");
        }
        w!(self, "}}\n");
    }
}

fn simple_index(q: &str) -> bool {
    // `d[r_idx(i, n, line)]` with a plain index may be written twice.
    q.split_once("[r_idx(").is_some_and(|(_, r)| r.split_once(',').is_some_and(|(i, _)| simple(i)))
}

fn int(i: i64) -> String {
    if i == i64::MIN {
        "INT64_MIN".into()
    } else if i < 0 {
        format!("(INT64_C({}))", i)
    } else {
        format!("INT64_C({})", i)
    }
}

pub fn generate(l: &Loaded, main: usize) -> Result<String, String> {
    Ok(generate_with(l, main, false)?.0)
}

fn generate_with(l: &Loaded, main: usize, separate: bool) -> Result<(String, bool), String> {
    let p = &l.prog;
    let fns = p.reach(main);
    // `pre` clauses and sort keys are calls too.
    let mut fns_all = fns;
    let mut i = 0;
    while i < fns_all.len() {
        let mut more = vec![];
        for (e, _) in &p.fns[fns_all[i]].pre {
            visit_e(e, &mut |v| {
                if let V::Call(c) = v {
                    more.push(c)
                }
            });
        }
        for m in more {
            for r in p.reach(m) {
                if !fns_all.contains(&r) {
                    fns_all.push(r);
                }
            }
        }
        i += 1;
    }
    let plans: HashMap<usize, HashMap<usize, Plan>> = fns_all.iter().map(|&f| (f, par::plans(p, &p.fns[f]))).collect();
    let polled = par::reached(p, plans.iter().map(|(f, x)| (&p.fns[*f], x)));
    let none = HashMap::new();
    let types = Types { p, all: vec![], eq: vec![], fmt: vec![], sort: vec![] };
    let mut g = Gen {
        p,
        t: types,
        lits: vec![],
        features: HashSet::new(),
        f: &p.fns[main],
        o: String::new(),
        names: HashMap::new(),
        scopes: vec![],
        tmps: vec![],
        outer: vec![],
        n: 0,
        loops: vec![],
        pins: HashMap::new(),
        plans: &none,
        piece: None,
        polled: false,
        pieces: String::new(),
    };
    let int_opt = Ty::Opt(std::rc::Rc::new(Ty::Int));
    g.t.need(&int_opt);
    let mut keys: Vec<(usize, Ty)> = vec![];
    for &f in &fns_all {
        g.plans = &plans[&f];
        g.polled = polled.contains(&f);
        g.func(&p.fns[f]);
        sort_keys(&p.fns[f].body, &mut keys);
    }
    let has_par = g.features.contains("R_PAR");
    let mut o = String::from("// Generated by oopsie; edit the .oopsie source instead.\n");
    if separate {
        o.push_str("#define R_DECL\n");
    }
    let mut fs: Vec<_> = g.features.iter().collect();
    fs.sort();
    for f in fs {
        let _ = writeln!(o, "#define {}", f);
    }
    o.push_str(RUNTIME);
    let _ = write!(o, "\n{}const char *r_files[] = {{", if separate { "" } else { "static " });
    for f in &p.files {
        let _ = write!(o, "{}, ", c_str(f.as_bytes()));
    }
    o.push_str("0};\n");
    for (i, s) in g.lits.iter().enumerate() {
        let _ = writeln!(o, "static struct {{ int64_t rc, len; uint64_t x; char d[{}]; }} s_{} = {{IMMORTAL, {}, {}, {}}};", s.len() + 1, i, s.len(), s.is_ascii() as u8, c_str(s));
    }
    g.t.emit(&mut o);
    for &f in &fns_all {
        let _ = writeln!(o, "{};", g.proto(&p.fns[f]));
    }
    for (f, at) in &keys {
        let Ty::Arr(et) = at else { unreachable!() };
        let h = &p.fns[*f];
        let (n, k, et) = (g.t.n(at), g.t.n(&h.ret), g.t.c(et));
        let rel = g.t.rel(&h.ret);
        let kt = g.t.c(&h.ret);
        // Keys are computed once per element.
        let _ = writeln!(o, "typedef struct {{ {kt} k; {et} v; }} by_{f}_{n}_e;\n#define by_{f}_{n}_lt(a, b) lt_{k}((a).k, (b).k)\nSORT(by_{f}_{n}_sort, by_{f}_{n}_e, by_{f}_{n}_lt)");
        let _ = writeln!(o, "FN void by_{f}_{n}({et} *d, int64_t n) {{ if (n < 2) return; by_{f}_{n}_e *t = malloc(n * sizeof *t); if (!t) r_oom(); for (int64_t i = 0; i < n; i++) {{ t[i].k = f_{}(d[i]); t[i].v = d[i]; }} by_{f}_{n}_sort(t, n); for (int64_t i = 0; i < n; i++) {{ d[i] = t[i].v; {rel}(t[i].k); }} free(t); }}", h.name);
    }
    o.push_str(&g.pieces);
    o.push_str(&g.o);
    let _ = writeln!(o, "{}void *r_main(void *a) {{\n  (void)a;", if separate { "" } else { "static " });
    if p.fns[main].fails {
        o.push_str("  S err;\n  if (!f_main(&err)) {\n    r_fail_main(err);\n    return (void *)5;\n  }\n");
    } else {
        o.push_str("  f_main();\n");
    }
    o.push_str("  return NULL;\n}\n");
    Ok((o, has_par))
}

fn sort_keys(b: &[HStmt], out: &mut Vec<(usize, Ty)>) {
    fn e(x: &HExpr, out: &mut Vec<(usize, Ty)>) {
        if let HK::Builtin(B::SortBy, a) = &x.k {
            if let (HArg::Mut(p), HArg::Fun(f)) = (&a[0], &a[1]) {
                let k = (*f, p.ty().clone());
                if !out.contains(&k) {
                    out.push(k);
                }
            }
        }
    }
    for s in b {
        match &s.k {
            // sort_by returns nothing, so it is always a statement.
            HS::Expr(x) => e(x, out),
            HS::If(_, a, b) => {
                sort_keys(a, out);
                sort_keys(b, out);
            }
            HS::While(_, b) | HS::ForRange(_, _, _, b, _) | HS::ForArr(_, _, b, _) | HS::ForMap(_, _, _, b, _) => sort_keys(b, out),
            HS::Match(_, a, _) => a.iter().for_each(|a| sort_keys(&a.1, out)),
            HS::Attempt { body, els, .. } => {
                sort_keys(body, out);
                sort_keys(els, out);
            }
            _ => {}
        }
    }
}

const CC_FLAGS: &[&str] = &["-O2", "-std=gnu11", "-w", "-fno-math-errno", "-ffp-contract=off", "-falign-functions=64"];

fn runtime_obj(cc: &str, dir: &std::path::Path, has_par: bool) -> Result<(PathBuf, u64), String> {
    let mut h = Fnv::new();
    h.write(cc.as_bytes());
    for f in CC_FLAGS {
        h.write(f.as_bytes());
    }
    h.write(if has_par { b"par" } else { b"seq" });
    h.write(RUNTIME.as_bytes());
    let key = h.finish();
    let obj = dir.join(format!("rt-{:016x}.o", key));
    if !obj.exists() {
        let mut rt = String::from("#define R_IMPL\n#define R_LIST_DIR\n#define R_RUN_CMD\n");
        if has_par {
            rt.push_str("#define R_PAR\n");
        }
        rt.push_str(RUNTIME);
        let c = dir.join(format!("rt-{:016x}.{}.c", key, std::process::id()));
        let tmp = c.with_extension("o");
        std::fs::write(&c, &rt).map_err(|e| e.to_string())?;
        let r = Command::new(cc)
            .arg("-c")
            .args(CC_FLAGS)
            .arg("-o")
            .arg(&tmp)
            .arg(&c)
            .output()
            .map_err(|e| format!("{}: {}", cc, e))?;
        let _ = std::fs::remove_file(&c);
        if !r.status.success() {
            let _ = std::fs::remove_file(&tmp);
            let e = String::from_utf8_lossy(&r.stderr);
            let first: Vec<&str> = e.lines().filter(|l| l.contains("error")).take(3).collect();
            return Err(format!("the C compiler rejected the runtime (a bug in oopsie): {}", first.join(" | ")));
        }
        std::fs::rename(&tmp, &obj).map_err(|e| e.to_string())?;
    }
    Ok((obj, key))
}

/// Compile to `out`, or to a cache keyed by the generated code.
pub fn build(l: &Loaded, main: usize, out: Option<&str>) -> Result<PathBuf, String> {
    let (code, has_par) = generate_with(l, main, true)?;
    let have = |c: &str| std::env::var_os("PATH").is_some_and(|p| std::env::split_paths(&p).any(|d| d.join(c).is_file()));
    let cc = std::env::var("CC").ok().or_else(|| ["clang", "gcc", "cc"].iter().find(|c| have(c)).map(|c| c.to_string()));
    let cc = cc.ok_or("native builds need clang or gcc; `oopsie run` works without")?;
    let dir = std::env::var_os("XDG_CACHE_HOME").map(PathBuf::from).or_else(|| std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".cache")));
    let dir = dir.unwrap_or_else(std::env::temp_dir).join("oopsie");
    std::fs::create_dir_all(&dir).map_err(|e| format!("{}: {}", dir.display(), e))?;
    let (rt_obj, rt_key) = runtime_obj(&cc, &dir, has_par)?;
    let mut h = Fnv::new();
    h.write(cc.as_bytes());
    h.write(&rt_key.to_le_bytes());
    h.write(code.as_bytes());
    let exe = dir.join(format!("{:016x}", h.finish()));
    if !exe.exists() {
        let c = dir.join(format!("{:016x}.{}.c", h.finish(), std::process::id()));
        std::fs::write(&c, &code).map_err(|e| e.to_string())?;
        let tmp = c.with_extension("out");
        let r = Command::new(&cc)
            .args(CC_FLAGS)
            .arg("-o")
            .arg(&tmp)
            .arg(&c)
            .arg(&rt_obj)
            .args(["-lm", "-lpthread"])
            .output()
            .map_err(|e| format!("{}: {}", cc, e))?;
        if !r.status.success() {
            let e = String::from_utf8_lossy(&r.stderr);
            let first: Vec<&str> = e.lines().filter(|l| l.contains("error")).take(3).collect();
            return Err(format!("the C compiler rejected generated code (a bug in oopsie; source kept at {}): {}", c.display(), first.join(" | ")));
        }
        let _ = std::fs::remove_file(&c);
        std::fs::rename(&tmp, &exe).map_err(|e| e.to_string())?;
    }
    if let Some(o) = out {
        std::fs::copy(&exe, o).map_err(|e| format!("{}: {}", o, e))?;
        return Ok(o.into());
    }
    Ok(exe)
}
