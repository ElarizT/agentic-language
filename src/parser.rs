//! Recursive-descent parser. Foreign idioms parse as what they mean and leave an
//! `E010` diagnostic with an exact fix; precedence traps leave `E020`.
use crate::ast::*;
use crate::diag::{Diag, Span};
use crate::lexer::{lex, FTok, Tok, Token};

type R<T> = Result<T, ()>;

pub struct Parser<'a> {
    toks: Vec<Token>,
    pos: usize,
    file: u32,
    src: &'a str,
    pub diags: Vec<Diag>,
    no_struct: bool,
}

const TOP: &[&str] = &["fn", "struct", "enum", "const", "use"];
const MUTATORS: &[&str] = &["push", "pop", "sort", "sort_by", "reverse", "insert", "remove", "remove_at", "swap"];

pub fn parse(src: &str, file: u32) -> (Module, Vec<Diag>) {
    let mut diags = vec![];
    let toks = lex(src, file, 0, src.len(), &mut diags);
    let mut p = Parser { toks, pos: 0, file, src, diags, no_struct: false };
    let mut m = Module::default();
    while p.peek() != &Tok::Eof {
        let st = p.pos;
        p.no_struct = false;
        if p.item(&mut m).is_err() {
            if p.pos == st {
                p.pos += 1;
            }
            p.recover();
            let all = p.toks[st].span.to(p.prev());
            let mut head = p.toks[st..p.pos].iter().filter_map(|t| if let Tok::Id(w) = &t.t { Some(w.as_str()) } else { None });
            let kw = head.find(|w| !matches!(*w, "pub" | "export" | "async")).unwrap_or("");
            if TOP.contains(&kw) {
                m.broken.push((head.next().unwrap_or("").to_string(), all));
            } else if let Some(b) = m.broken.last_mut().filter(|b| m.items.last().is_none_or(|i| i.span().lo < b.1.lo)) {
                b.1.hi = all.hi;
            } else if let Some(i) = m.items.pop() {
                // Stray code after a definition is the rest of it.
                m.broken.push((i.name().to_string(), i.span().to(all)));
            }
        }
    }
    (m, p.diags)
}

impl<'a> Parser<'a> {
    fn peek(&self) -> &Tok {
        &self.toks[self.pos].t
    }
    fn peek_at(&self, n: usize) -> &Tok {
        &self.toks[(self.pos + n).min(self.toks.len() - 1)].t
    }
    fn span(&self) -> Span {
        self.toks[self.pos].span
    }
    fn prev(&self) -> Span {
        self.toks[self.pos.saturating_sub(1)].span
    }
    fn nl(&self) -> bool {
        self.toks[self.pos].nl
    }
    fn bump(&mut self) -> Token {
        let t = self.toks[self.pos].clone();
        if self.pos + 1 < self.toks.len() {
            self.pos += 1;
        }
        t
    }
    fn is(&self, p: &str) -> bool {
        matches!(self.peek(), Tok::P(q) if *q == p)
    }
    fn is_id(&self, w: &str) -> bool {
        matches!(self.peek(), Tok::Id(q) if q == w)
    }
    fn eat(&mut self, p: &str) -> bool {
        let y = self.is(p);
        if y {
            self.bump();
        }
        y
    }
    fn eat_id(&mut self, w: &str) -> bool {
        let y = self.is_id(w);
        if y {
            self.bump();
        }
        y
    }
    fn show(&self) -> String {
        match self.peek() {
            Tok::Eof => "end of file".into(),
            _ => {
                let s = self.span();
                format!("`{}`", &self.src[s.lo as usize..s.hi as usize])
            }
        }
    }
    fn err<T>(&mut self, msg: impl Into<String>) -> R<T> {
        let s = self.span();
        self.diags.push(Diag::new("E001", s, msg));
        Err(())
    }
    fn expect(&mut self, p: &str, what: &str) -> R<Span> {
        if self.is(p) {
            return Ok(self.bump().span);
        }
        let got = self.show();
        self.err(format!("expected `{}` {}, found {}", p, what, got))
    }
    fn foreign(&mut self, span: Span, msg: &str, new: impl Into<String>) {
        self.diags.push(Diag::new("E010", span, msg).fix(span, new));
    }
    fn ident(&mut self, what: &str) -> R<(String, Span)> {
        if let Tok::Id(s) = self.peek().clone() {
            let sp = self.bump().span;
            return Ok((s, sp));
        }
        let got = self.show();
        self.err(format!("expected {}, found {}", what, got))
    }
    fn text(&self, s: Span) -> &'a str {
        &self.src[s.lo as usize..s.hi as usize]
    }
    fn at_line_start(&self) -> bool {
        let lo = self.span().lo as usize;
        lo == 0 || self.src.as_bytes()[lo - 1] == b'\n'
    }
    fn recover(&mut self) {
        while self.peek() != &Tok::Eof {
            if let Tok::Id(w) = self.peek() {
                if self.at_line_start() && TOP.contains(&w.as_str()) {
                    return;
                }
            }
            self.pos += 1;
        }
    }

    fn item(&mut self, m: &mut Module) -> R<()> {
        while matches!(self.peek(), Tok::Id(w) if w == "pub" || w == "export" || w == "async") {
            let s = self.bump().span;
            let sp = Span { hi: self.span().lo, ..s };
            self.foreign(sp, "there are no visibility or async modifiers", "");
        }
        let lo = self.span();
        let w = match self.peek().clone() {
            Tok::Id(w) => w,
            _ => {
                let got = self.show();
                return self.err(format!("expected `fn`, `struct`, `enum`, `const` or `use`, found {}", got));
            }
        };
        match w.as_str() {
            "use" | "import" => {
                self.bump();
                if w == "import" {
                    self.foreign(lo, "files are included with `use \"path.rat\"`", "use");
                }
                match self.bump().t {
                    Tok::Str(s) => m.uses.push((String::from_utf8_lossy(&s).into_owned(), self.prev())),
                    _ => {
                        self.pos -= 1;
                        return self.err("expected a path string: use \"util.rat\"");
                    }
                }
                self.eat(";");
                Ok(())
            }
            "const" => {
                self.bump();
                let (name, _) = self.ident("a constant name")?;
                if self.eat(":") {
                    self.ty()?;
                }
                self.expect("=", "after the constant name")?;
                let value = self.expr()?;
                self.eat(";");
                m.items.push(Item::Const(ConstDef { name, value, span: lo.to(self.prev()) }));
                Ok(())
            }
            "struct" | "class" | "type" | "record" => {
                self.bump();
                if w != "struct" {
                    self.foreign(lo, "record types are declared with `struct`", "struct");
                }
                let (name, _) = self.ident("a struct name")?;
                self.eat("=");
                self.expect("{", "after the struct name")?;
                let mut fields = vec![];
                while !self.is("}") {
                    let (f, _) = self.ident("a field name")?;
                    self.expect(":", "after the field name")?;
                    fields.push((f, self.ty()?));
                    if !self.eat(",") && !self.eat(";") && !self.is("}") && !self.nl() {
                        return self.err("expected `,` or a new line between fields");
                    }
                }
                self.bump();
                m.items.push(Item::Struct(StructDef { name, fields, span: lo.to(self.prev()) }));
                Ok(())
            }
            "enum" => {
                self.bump();
                let (name, _) = self.ident("an enum name")?;
                self.expect("{", "after the enum name")?;
                let mut variants = vec![];
                while !self.is("}") {
                    let (v, _) = self.ident("a variant name")?;
                    let mut tys = vec![];
                    if self.eat("(") {
                        while !self.is(")") {
                            // Optional field labels are documentation only.
                            if matches!(self.peek(), Tok::Id(_)) && matches!(self.peek_at(1), Tok::P(":")) {
                                let s = self.span().to(self.toks[self.pos + 1].span);
                                self.pos += 2;
                                let s = Span { hi: self.span().lo, ..s };
                                self.foreign(s, "variant payloads are positional: Circle(float)", "");
                            }
                            tys.push(self.ty()?);
                            if !self.eat(",") {
                                break;
                            }
                        }
                        self.expect(")", "after the variant payload")?;
                    }
                    variants.push((v, tys));
                    if !self.eat(",") && !self.eat("|") && !self.is("}") && !self.nl() {
                        return self.err("expected `,` or a new line between variants");
                    }
                }
                self.bump();
                m.items.push(Item::Enum(EnumDef { name, variants, span: lo.to(self.prev()) }));
                Ok(())
            }
            "fn" | "def" | "func" | "function" => {
                self.bump();
                if w != "fn" {
                    self.foreign(lo, "functions are declared with `fn`", "fn");
                }
                let f = self.func(lo)?;
                m.items.push(Item::Fn(f));
                Ok(())
            }
            _ => self.err(format!("expected `fn`, `struct`, `enum`, `const` or `use`, found `{}`", w)),
        }
    }

    fn func(&mut self, lo: Span) -> R<FnDef> {
        let (name, name_span) = self.ident("a function name")?;
        if self.is("<") {
            return self.err("generic functions do not exist; write the function for the concrete type");
        }
        self.expect("(", "after the function name")?;
        let mut params = vec![];
        while !self.is(")") {
            let pst = self.span();
            let mut mutable = self.eat_id("mut") || self.eat_id("inout");
            let (n, sp) = self.ident("a parameter name")?;
            self.expect(":", "after the parameter name (every parameter has a type)")?;
            if self.is("&") {
                let a = self.bump().span;
                if self.is_id("mut") {
                    self.bump();
                    let s = Span { hi: self.span().lo, ..a };
                    self.diags.push(Diag::new("E010", s, "mutable parameters are written `mut name: type`").fix(pst.start(), "mut ").fix(s, ""));
                    mutable = true;
                } else {
                    self.foreign(a, "there are no references; pass the value (no copy is made)", "");
                }
            }
            let ty = self.ty()?;
            params.push(Param { name: n, ty, mutable, span: pst.to(sp) });
            if !self.eat(",") {
                break;
            }
        }
        self.expect(")", "after the parameters")?;
        let mut ret = None;
        if self.is("->") || self.is(":") {
            let s = self.bump().span;
            if self.text(s) == ":" {
                self.foreign(s, "the return type follows `->`", " ->");
            }
            let tlo = self.span();
            if self.is_id("void") || self.is_id("unit") || self.is_id("None") || (self.is("(") && matches!(self.peek_at(1), Tok::P(")"))) {
                if self.eat("(") {
                    self.bump();
                } else {
                    self.bump();
                }
                let s = Span { lo: s.lo, ..tlo.to(self.prev()) };
                self.foreign(s, "a function without a result has no `->`", "");
            } else {
                ret = Some(self.ty()?);
            }
        }
        let mut sig_end = self.prev().end();
        let mut effects = vec![];
        let mut fails = false;
        loop {
            if self.eat_id("uses") {
                loop {
                    let (e, s) = self.ident("an effect: io, fs, proc, time or rand")?;
                    effects.push((e, s));
                    if !self.eat(",") {
                        break;
                    }
                }
                sig_end = self.prev().end();
            } else if self.is_id("fails") || self.is_id("throws") || self.is_id("raises") {
                let s = self.bump().span;
                if self.text(s) != "fails" {
                    self.foreign(s, "fallible functions are marked `fails`", "fails");
                }
                fails = true;
            } else {
                break;
            }
        }
        let (mut pre, mut post, mut ex, mut cost) = (vec![], vec![], vec![], None);
        loop {
            let w = match self.peek() {
                Tok::Id(w) => w.clone(),
                _ => break,
            };
            let st = self.span();
            match w.as_str() {
                "pre" | "requires" | "post" | "ensures" => {
                    self.bump();
                    let canon = if w == "pre" || w == "requires" { "pre" } else { "post" };
                    if w != canon {
                        self.foreign(st, "contract clauses are `pre` and `post`", canon);
                    }
                    let e = self.cond()?;
                    if canon == "pre" {
                        pre.push(e)
                    } else {
                        post.push(e)
                    }
                }
                "cost" => {
                    self.bump();
                    cost = Some(self.cond()?);
                }
                "ex" => {
                    self.bump();
                    let mut setup = vec![];
                    let cond;
                    if self.is("{") {
                        let bs = self.span();
                        let mut b = self.block()?;
                        match b.pop() {
                            Some(Stmt { k: StmtKind::Expr(e), .. }) => cond = e,
                            _ => {
                                self.diags.push(Diag::new("E001", bs, "an `ex { ... }` block must end with a bool expression"));
                                return Err(());
                            }
                        }
                        setup = b;
                    } else {
                        cond = self.cond()?;
                    }
                    let fails = !self.nl() && self.eat_id("fails");
                    ex.push(Example { setup, cond, fails, span: st.to(self.prev()) });
                }
                _ => break,
            }
            self.eat(";");
        }
        let head = lo.to(self.prev());
        if self.is("=") || self.is("=>") || self.is(":") {
            return self.err("function bodies are blocks: fn f(x: int) -> int { return x }");
        }
        let body = self.block()?;
        let span = lo.to(self.prev());
        Ok(FnDef { name, name_span, params, ret, effects, fails, sig_end, pre, post, cost, ex, body, head, span })
    }

    pub fn ty(&mut self) -> R<TypeExpr> {
        let lo = self.span();
        let mut t = if self.eat("[") {
            let e = self.ty()?;
            self.expect("]", "after the element type")?;
            TypeExpr::Arr(Box::new(e))
        } else if self.eat("{") {
            let k = self.ty()?;
            self.expect(":", "between key and value types")?;
            let v = self.ty()?;
            self.expect("}", "after the value type")?;
            TypeExpr::Map(Box::new(k), Box::new(v))
        } else if self.is("&") {
            let s = self.bump().span;
            self.foreign(s, "there are no references", "");
            return self.ty();
        } else {
            let (n, sp) = self.ident("a type")?;
            if self.is("<") || (self.is("[") && !self.nl() && !matches!(self.peek_at(1), Tok::P("]"))) {
                return self.foreign_generic(&n, lo);
            }
            let canon = match n.as_str() {
                "i8" | "i16" | "i32" | "i64" | "u8" | "u16" | "u32" | "u64" | "usize" | "isize" | "long" | "Int" | "integer" => Some("int"),
                "f32" | "f64" | "double" | "Float" | "number" => Some("float"),
                "String" | "string" | "Str" => Some("str"),
                "boolean" | "Bool" => Some("bool"),
                _ => None,
            };
            match canon {
                Some(c) => {
                    self.foreign(sp, &format!("the type is `{}`", c), c);
                    TypeExpr::Name(c.into(), sp)
                }
                None => TypeExpr::Name(n, sp),
            }
        };
        loop {
            if self.is("?") {
                self.bump();
                t = TypeExpr::Opt(Box::new(t));
            } else if self.is("[") && !self.nl() && matches!(self.peek_at(1), Tok::P("]")) {
                let inner = Span { hi: self.span().lo, ..lo };
                self.bump();
                self.bump();
                let whole = lo.to(self.prev());
                let new = format!("[{}]", self.text(inner));
                self.foreign(whole, "array types are written `[T]`", new);
                t = TypeExpr::Arr(Box::new(t));
            } else {
                return Ok(t);
            }
        }
    }

    fn foreign_generic(&mut self, n: &str, lo: Span) -> R<TypeExpr> {
        let close = if self.is("<") { ">" } else { "]" };
        self.bump();
        let mut args = vec![];
        let mut texts = vec![];
        loop {
            let a = self.span();
            args.push(self.ty()?);
            texts.push(self.text(a.to(self.prev())).to_string());
            if !self.eat(",") {
                break;
            }
        }
        if close == ">" && self.is(">>") {
            // Split `>>` for nested generics.
            let t = &mut self.toks[self.pos];
            t.t = Tok::P(">");
            t.span.lo += 1;
        } else {
            self.expect(close, "after type arguments")?;
        }
        let sp = Span { hi: if close == ">" && self.is(">") && self.span().hi - self.span().lo == 1 { self.prev().hi } else { self.prev().hi }, ..lo };
        let mut it = args.into_iter();
        let (t, new) = match (n, texts.len()) {
            ("Vec" | "List" | "list" | "Array" | "array" | "Set" | "HashSet" | "set", 1) => {
                (TypeExpr::Arr(Box::new(it.next().unwrap())), format!("[{}]", texts[0]))
            }
            ("Option" | "Optional" | "Maybe", 1) => (TypeExpr::Opt(Box::new(it.next().unwrap())), format!("{}?", texts[0])),
            ("HashMap" | "BTreeMap" | "Map" | "map" | "dict" | "Dict" | "Record", 2) => {
                (TypeExpr::Map(Box::new(it.next().unwrap()), Box::new(it.next().unwrap())), format!("{{{}: {}}}", texts[0], texts[1]))
            }
            _ => {
                self.diags.push(Diag::new("E001", sp, format!("no generic type `{}`; the containers are [T], {{K: V}} and T?", n)));
                return Err(());
            }
        };
        self.foreign(sp, "container types are [T], {K: V} and T?", new);
        Ok(t)
    }

    pub fn block(&mut self) -> R<Block> {
        let save = std::mem::replace(&mut self.no_struct, false);
        self.expect("{", "to open a block")?;
        let mut out = vec![];
        loop {
            while self.eat(";") {}
            if self.eat("}") {
                break;
            }
            if self.peek() == &Tok::Eof {
                if self.diags.last().is_some_and(|d| d.span == self.span()) {
                    return Err(());
                }
                return self.err("a `{` is not closed before the end of the file");
            }
            let before = self.pos;
            match self.stmt() {
                Ok(s) => out.push(s),
                Err(()) => {
                    self.next_stmt(before);
                    continue;
                }
            }
            if !self.nl() && !self.is("}") && !self.is(";") {
                if self.toks[self.pos - 1].t == Tok::P("?") {
                    let _ = self.err::<()>("there is no `c ? a : b`; write if c { a } else { b }. `f(x)?` passes a failure on");
                } else {
                    let got = self.show();
                    let _ = self.err::<()>(format!("expected a new line after the statement, found {}", got));
                }
                self.next_stmt(before);
            }
        }
        self.no_struct = save;
        Ok(out)
    }

    /// After a syntax error, go on with the next line so that one run reports them all.
    fn next_stmt(&mut self, before: usize) {
        self.no_struct = false;
        if self.pos == before {
            self.pos += 1;
        }
        let mut depth = 0;
        while self.peek() != &Tok::Eof {
            if depth == 0 && (self.nl() || self.is("}")) {
                return;
            }
            match self.peek() {
                Tok::P("(" | "[" | "{") => depth += 1,
                Tok::P(")" | "]" | "}") if depth > 0 => depth -= 1,
                _ => {}
            }
            self.pos += 1;
        }
    }

    /// An expression in a position where `{` opens a block.
    fn cond(&mut self) -> R<Expr> {
        let save = std::mem::replace(&mut self.no_struct, true);
        let e = self.expr();
        self.no_struct = save;
        e
    }

    fn stmt(&mut self) -> R<Stmt> {
        let lo = self.span();
        let w = match self.peek() {
            Tok::Id(w) => w.clone(),
            _ => String::new(),
        };
        let next_is_name = matches!(self.peek_at(1), Tok::Id(_));
        let k = match w.as_str() {
            "let" | "var" | "const" | "auto" if next_is_name => {
                self.bump();
                let mut mutable = w == "var";
                let mut kw = lo;
                if w == "const" || w == "auto" {
                    self.foreign(lo, "local bindings are `let` (fixed) or `var` (mutable)", "let");
                }
                if self.is_id("mut") {
                    let m = self.bump().span;
                    kw = lo.to(m);
                    self.foreign(kw, "a mutable binding is `var`", "var");
                    mutable = true;
                }
                let (n, _) = self.ident("a variable name")?;
                let ty = if self.eat(":") { Some(self.ty()?) } else { None };
                self.expect("=", "(every variable has an initial value)")?;
                let e = self.expr()?;
                StmtKind::Let(n, ty, e, mutable, kw)
            }
            "if" => return self.if_stmt(),
            "while" => {
                self.bump();
                let c = self.cond()?;
                StmtKind::While(c, self.block()?)
            }
            "loop" if matches!(self.peek_at(1), Tok::P("{")) => {
                self.bump();
                self.foreign(lo, "an endless loop is `while true`", "while true");
                StmtKind::While(Expr { k: ExprKind::Bool(true), span: lo, paren: false }, self.block()?)
            }
            "for" => {
                self.bump();
                if self.is("(") {
                    let s = self.span();
                    self.diags.push(Diag::new("E001", s, "for loops are `for i in 0..n {`, `for x in xs {` or `for k, v in m {`"));
                    return Err(());
                }
                let (a, _) = self.ident("a loop variable")?;
                let b = if self.eat(",") { Some(self.ident("a second loop variable")?.0) } else { None };
                if !self.eat_id("in") {
                    return self.err("for loops are `for i in 0..n {`, `for x in xs {` or `for k, v in m {`");
                }
                let it = self.span();
                let e = self.cond()?;
                let iter = if self.is("..") || self.is("..=") {
                    let op = self.bump().span;
                    let h = self.cond()?;
                    if self.text(op) == "..=" {
                        let hs = h.span;
                        self.diags.push(
                            Diag::new("E010", op, "ranges exclude the end: 0..n+1").fix(op, "..").fix(hs.end(), " + 1"),
                        );
                    }
                    ForIter::Range(e, h)
                } else if let ExprKind::Call(n, _, args) = &e.k {
                    if n == "range" && (1..=2).contains(&args.len()) {
                        let t: Vec<&str> = args.iter().map(|a| self.text(a.e.span)).collect();
                        let new = if t.len() == 1 { format!("0..{}", t[0]) } else { format!("{}..{}", t[0], t[1]) };
                        self.foreign(it.to(e.span), "ranges are written `lo..hi`", new);
                        let mut a = args.clone();
                        let h = a.pop().unwrap().e;
                        let l = a.pop().map_or(Expr { k: ExprKind::Int(0), span: it, paren: false }, |a| a.e);
                        ForIter::Range(l, h)
                    } else {
                        ForIter::Each(e)
                    }
                } else {
                    ForIter::Each(e)
                };
                StmtKind::For(a, b, iter, self.block()?)
            }
            "match" | "switch" => {
                self.bump();
                if w == "switch" {
                    self.foreign(lo, "branching on a value is `match`", "match");
                }
                let e = self.cond()?;
                self.expect("{", "to open the match arms")?;
                let save = std::mem::replace(&mut self.no_struct, false);
                let mut arms = vec![];
                while !self.eat("}") {
                    let pats = self.pats()?;
                    self.expect("=>", "after the pattern")?;
                    let body = if self.is("{") { self.block()? } else { vec![self.stmt()?] };
                    arms.push((pats, body));
                    if !self.eat(",") && !self.eat(";") && !self.nl() && !self.is("}") {
                        return self.err("expected a new line between match arms");
                    }
                }
                self.no_struct = save;
                StmtKind::Match(e, arms)
            }
            "return" => {
                self.bump();
                if self.nl() || self.is("}") || self.is(";") || self.is(",") {
                    StmtKind::Return(None)
                } else {
                    StmtKind::Return(Some(self.expr()?))
                }
            }
            "break" => {
                self.bump();
                StmtKind::Break
            }
            "continue" => {
                self.bump();
                StmtKind::Continue
            }
            "fail" | "throw" | "raise" => {
                self.bump();
                if w != "fail" {
                    self.foreign(lo, "failures are raised with `fail \"reason\"`", "fail");
                }
                StmtKind::Fail(self.expr()?)
            }
            "assert" => {
                self.bump();
                let e = self.expr()?;
                StmtKind::Assert(e)
            }
            "attempt" | "try" if matches!(self.peek_at(1), Tok::P("{")) => {
                self.bump();
                if w == "try" {
                    self.foreign(lo, "recoverable code is `attempt { ... } else err { ... }`", "attempt");
                }
                let body = self.block()?;
                let s = self.span();
                if self.is_id("catch") || self.is_id("except") {
                    self.bump();
                    self.foreign(s, "the handler of `attempt` is `else err { ... }`", "else");
                    if self.is("(") {
                        let a = self.bump().span;
                        let (n, _) = self.ident("an error name")?;
                        let z = self.expect(")", "after the error name")?;
                        self.foreign(a.to(z), "no parentheses around the error name", n.clone());
                        let els = self.block()?;
                        return Ok(Stmt { k: StmtKind::Attempt(body, n, els), span: lo.to(self.prev()) });
                    }
                } else if !self.eat_id("else") {
                    return self.err("`attempt { ... }` needs `else err { ... }`");
                }
                let n = if self.is("{") { "_".to_string() } else { self.ident("a name for the error message")?.0 };
                StmtKind::Attempt(body, n, self.block()?)
            }
            _ => {
                let e = self.expr()?;
                let op = match self.peek() {
                    Tok::P("=") => Some(None),
                    Tok::P("+=") => Some(Some(BinOp::Add)),
                    Tok::P("-=") => Some(Some(BinOp::Sub)),
                    Tok::P("*=") => Some(Some(BinOp::Mul)),
                    Tok::P("/=") => Some(Some(BinOp::Div)),
                    Tok::P("%=") => Some(Some(BinOp::Rem)),
                    Tok::P("++") | Tok::P("--") => {
                        let s = self.bump().span;
                        let (op, t) = if self.text(s) == "++" { (BinOp::Add, " += 1") } else { (BinOp::Sub, " -= 1") };
                        self.foreign(s, "increment with `+= 1`", t);
                        let one = Expr { k: ExprKind::Int(1), span: s, paren: false };
                        return Ok(Stmt { k: StmtKind::Assign(e, Some(op), one), span: lo.to(self.prev()) });
                    }
                    _ => None,
                };
                match op {
                    Some(op) => {
                        self.bump();
                        let v = self.expr()?;
                        StmtKind::Assign(e, op, v)
                    }
                    None => StmtKind::Expr(e),
                }
            }
        };
        Ok(Stmt { k, span: lo.to(self.prev()) })
    }

    fn if_stmt(&mut self) -> R<Stmt> {
        let lo = self.bump().span;
        let c = self.cond()?;
        let then = self.block()?;
        let mut els = None;
        if self.is_id("elif") || self.is_id("elsif") {
            let s = self.span();
            self.foreign(s, "write `else if`", "else if");
            els = Some(vec![self.if_stmt()?]);
        } else if self.eat_id("else") {
            els = Some(if self.is_id("if") { vec![self.if_stmt()?] } else { self.block()? });
        }
        Ok(Stmt { k: StmtKind::If(c, then, els), span: lo.to(self.prev()) })
    }

    fn pats(&mut self) -> R<Vec<Pat>> {
        let mut out = vec![self.pat()?];
        while self.eat("|") {
            out.push(self.pat()?);
        }
        Ok(out)
    }

    fn pat(&mut self) -> R<Pat> {
        let lo = self.span();
        let k = match self.peek().clone() {
            Tok::Int(i) => {
                self.bump();
                PatKind::Int(i)
            }
            Tok::P("-") if matches!(self.peek_at(1), Tok::Int(_)) => {
                self.bump();
                match self.bump().t {
                    Tok::Int(i) => PatKind::Int(i.wrapping_neg()),
                    _ => unreachable!(),
                }
            }
            Tok::Str(s) => {
                self.bump();
                PatKind::Str(s)
            }
            Tok::Id(mut n) => {
                self.bump();
                if self.is("::") || self.is(".") {
                    self.bump();
                    let s = lo.to(self.prev());
                    self.foreign(s, "variants are written without the enum name", "");
                    n = self.ident("a variant name")?.0;
                }
                match n.as_str() {
                    "_" | "default" | "else" => {
                        if n != "_" {
                            self.foreign(lo, "the catch-all pattern is `_`", "_");
                        }
                        PatKind::Wild
                    }
                    "true" => PatKind::Bool(true),
                    "false" => PatKind::Bool(false),
                    _ => {
                        let canon = match n.as_str() {
                            "None" | "null" | "nil" => Some("none"),
                            "Some" => Some("some"),
                            _ => None,
                        };
                        if let Some(c) = canon {
                            self.foreign(lo, "optional values are `some(x)` and `none`", c);
                            n = c.into();
                        }
                        if self.eat("(") {
                            let mut b = vec![];
                            while !self.is(")") {
                                let (x, _) = match self.ident("a name to bind") {
                                    Ok(x) => x,
                                    Err(()) => {
                                        self.diags.last_mut().unwrap().hint = Some("patterns are one level deep; bind the payload, then match it".into());
                                        return Err(());
                                    }
                                };
                                if self.is("(") {
                                    return self.err("patterns are one level deep; bind the payload to a name, then match that name");
                                }
                                b.push(x);
                                if !self.eat(",") {
                                    break;
                                }
                            }
                            self.expect(")", "after the pattern")?;
                            PatKind::Name(n, Some(b))
                        } else {
                            PatKind::Name(n, None)
                        }
                    }
                }
            }
            _ => {
                let got = self.show();
                return self.err(format!("expected a pattern (variant, literal or `_`), found {}", got));
            }
        };
        if self.is_id("if") {
            return self.err("match arms have no guards; put an `if` inside the arm");
        }
        Ok(Pat { k, span: lo.to(self.prev()) })
    }

    pub fn expr(&mut self) -> R<Expr> {
        self.bin(0)
    }

    fn binop(&mut self) -> Option<(BinOp, u8)> {
        use BinOp::*;
        Some(match self.peek() {
            Tok::P(p) => match *p {
                "||" => (Or, 1),
                "&&" => (And, 2),
                "==" => (Eq, 3),
                "!=" => (Ne, 3),
                "<" => (Lt, 3),
                "<=" => (Le, 3),
                ">" => (Gt, 3),
                ">=" => (Ge, 3),
                "|" => (BitOr, 4),
                "^" => (BitXor, 5),
                "&" => (BitAnd, 6),
                "<<" => (Shl, 7),
                ">>" => (Shr, 7),
                "+" => (Add, 8),
                "-" => (Sub, 8),
                "*" => (Mul, 9),
                "/" => (Div, 9),
                "%" => (Rem, 9),
                "??" => (Coalesce, 10),
                _ => return None,
            },
            Tok::Id(w) if !self.nl() && (w == "and" || w == "or") => {
                let and = w == "and";
                let s = self.span();
                self.foreign(s, "boolean operators are `&&`, `||` and `!`", if and { "&&" } else { "||" });
                self.toks[self.pos].t = Tok::P(if and { "&&" } else { "||" });
                if and {
                    (And, 2)
                } else {
                    (Or, 1)
                }
            }
            _ => return None,
        })
    }

    fn bin(&mut self, min: u8) -> R<Expr> {
        let mut l = self.unary()?;
        while let Some((op, p)) = self.binop() {
            if p <= min {
                break;
            }
            let os = self.bump().span;
            let r = self.bin(p)?;
            for s in [&l, &r] {
                self.ambiguous(op, s);
            }
            if op.is_cmp() {
                if let ExprKind::Bin(o2, _, m) = &l.k {
                    if o2.is_cmp() && !l.paren {
                        let new = format!(" && {} ", self.text(m.span));
                        let at = Span { hi: os.lo, lo: l.span.hi, ..os };
                        self.diags.push(Diag::new("E020", os, "comparisons do not chain").fix(at, new));
                    }
                }
            }
            let span = Span { file: self.file, lo: l.span.lo, hi: r.span.hi };
            l = Expr { k: ExprKind::Bin(op, Box::new(l), Box::new(r)), span, paren: false };
        }
        Ok(l)
    }

    /// Mixed operators whose grouping differs between languages, or is easy to
    /// misread, must be parenthesised.
    fn ambiguous(&mut self, op: BinOp, side: &Expr) {
        use BinOp::*;
        if side.paren {
            return;
        }
        if let ExprKind::Bin(s, ..) = &side.k {
            let mixed_logic = op == Or && *s == And;
            let mixed_bits = *s != op && (s.is_bit() || (op.is_bit() && *s != Coalesce));
            if mixed_logic || mixed_bits {
                let d = Diag::new("E020", side.span, format!("`{}` mixed with `{}` needs parentheses", s.text(), op.text()));
                self.diags.push(d.fix(side.span.start(), "(").fix(side.span.end(), ")"));
            } else if *s == Coalesce && op != Coalesce {
                let t = self.text(side.span);
                let h = format!("write `({}) {} ...`, or parenthesise the other grouping", t, op.text());
                self.diags.push(Diag::new("E020", side.span, format!("`??` mixed with `{}` needs parentheses", op.text())).hint(h));
            }
        }
    }

    fn unary(&mut self) -> R<Expr> {
        let lo = self.span();
        let op = match self.peek() {
            Tok::P("-") => Some(UnOp::Neg),
            Tok::P("!") => Some(UnOp::Not),
            Tok::P("~") => Some(UnOp::BitNot),
            Tok::Id(w) if w == "not" => {
                let s = Span { hi: self.toks[self.pos + 1].span.lo, ..lo };
                self.foreign(s, "boolean operators are `&&`, `||` and `!`", "!");
                Some(UnOp::Not)
            }
            Tok::P("&") => {
                self.bump();
                if self.is_id("mut") {
                    self.bump();
                }
                let s = Span { hi: self.span().lo, ..lo };
                self.foreign(s, "there are no references; pass the value", "");
                return self.unary();
            }
            _ => None,
        };
        if let Some(op) = op {
            self.bump();
            let e = self.unary()?;
            let span = lo.to(e.span);
            if let (UnOp::Neg, ExprKind::Int(i)) = (op, &e.k) {
                return Ok(Expr { k: ExprKind::Int(i.wrapping_neg()), span, paren: false });
            }
            if let (UnOp::Neg, ExprKind::Float(f)) = (op, &e.k) {
                return Ok(Expr { k: ExprKind::Float(-f), span, paren: false });
            }
            return Ok(Expr { k: ExprKind::Un(op, Box::new(e)), span, paren: false });
        }
        let e = self.atom()?;
        self.postfix(e, lo)
    }

    fn args(&mut self) -> R<Vec<Arg>> {
        let save = std::mem::replace(&mut self.no_struct, false);
        let mut a = vec![];
        while !self.is(")") {
            let s = self.span();
            let mut mutable = false;
            if self.is_id("mut") {
                self.bump();
                mutable = true;
            } else if self.is("&") && matches!(self.peek_at(1), Tok::Id(w) if w == "mut") {
                self.bump();
                self.bump();
                let s = Span { hi: self.span().lo, ..s };
                self.foreign(s, "mutable arguments are written `f(mut x)`", "mut ");
                mutable = true;
            }
            if self.is("|") || self.is("||") || self.is_id("lambda") {
                return self.err("there are no closures; write a loop, or pass the name of a function to sort_by");
            }
            if matches!(self.peek(), Tok::Id(_)) && matches!(self.peek_at(1), Tok::P(":") | Tok::P("=")) {
                let s = Span { hi: self.toks[(self.pos + 2).min(self.toks.len() - 1)].span.lo, ..self.span() };
                self.pos += 2;
                self.foreign(s, "arguments are positional", "");
            }
            a.push(Arg { mutable, e: self.expr()? });
            if !self.eat(",") {
                break;
            }
        }
        self.no_struct = save;
        self.expect(")", "after the arguments")?;
        Ok(a)
    }

    fn postfix(&mut self, mut e: Expr, lo: Span) -> R<Expr> {
        loop {
            if self.nl() && !self.is(".") {
                return Ok(e);
            }
            match self.peek() {
                Tok::P("?") => {
                    let s = self.bump().span;
                    e = Expr { k: ExprKind::Try(Box::new(e)), span: lo.to(s), paren: false };
                }
                Tok::P("[") => {
                    self.bump();
                    let save = std::mem::replace(&mut self.no_struct, false);
                    if self.is(":") || self.is("..") {
                        return self.err("sub-ranges are `slice(x, lo, hi)`");
                    }
                    let i = self.expr()?;
                    if self.is(":") || self.is("..") {
                        self.bump();
                        let base = self.text(e.span).to_string();
                        let a = self.text(i.span).to_string();
                        let hi = if self.is("]") { None } else { Some(self.expr()?) };
                        let z = self.expect("]", "after the range")?;
                        let h = hi.as_ref().map_or(format!("len({})", base), |h| self.text(h.span).to_string());
                        let whole = lo.to(z);
                        self.foreign(whole, "sub-ranges are `slice(x, lo, hi)`", format!("slice({}, {}, {})", base, a, h));
                        let len = Expr { k: ExprKind::Call("len".into(), z, vec![Arg { mutable: false, e: e.clone() }]), span: z, paren: false };
                        let args = vec![e, i, hi.unwrap_or(len)].into_iter().map(|e| Arg { mutable: false, e }).collect();
                        e = Expr { k: ExprKind::Call("slice".into(), lo, args), span: whole, paren: false };
                        self.no_struct = save;
                        continue;
                    }
                    let z = self.expect("]", "after the index")?;
                    self.no_struct = save;
                    e = Expr { k: ExprKind::Index(Box::new(e), Box::new(i)), span: lo.to(z), paren: false };
                }
                Tok::P(".") => {
                    self.bump();
                    let (n, ns) = self.ident("a field name")?;
                    if self.is("(") && !self.nl() {
                        let base = self.text(e.span).to_string();
                        self.bump();
                        let args = self.args()?;
                        let whole = lo.to(self.prev());
                        let canon = match n.as_str() {
                            "length" | "size" | "count" => "len",
                            "append" | "add" => "push",
                            "to_string" | "toString" | "str" => "to_str",
                            "strip" => "trim",
                            "startswith" | "startsWith" => "starts_with",
                            "endswith" | "endsWith" => "ends_with",
                            "includes" | "contains_key" | "has" => "contains",
                            n => n,
                        }
                        .to_string();
                        let mutable = MUTATORS.contains(&canon.as_str());
                        if matches!(canon.as_str(), "clone" | "iter" | "as_str" | "to_owned" | "copy" | "into_iter" | "to_vec") && args.is_empty() {
                            self.foreign(whole, "values are copied by assignment; this call does nothing", base);
                            continue;
                        }
                        if canon == "unwrap_or" && args.len() == 1 {
                            let r = self.text(args[0].e.span).to_string();
                            self.foreign(whole, "the default of an optional is `x ?? default`", format!("({} ?? {})", base, r));
                            let r = args.into_iter().next().unwrap().e;
                            e = Expr { k: ExprKind::Bin(BinOp::Coalesce, Box::new(e), Box::new(r)), span: whole, paren: true };
                            continue;
                        }
                        let mut new = format!("{}({}{}", canon, if mutable { "mut " } else { "" }, base);
                        for a in &args {
                            new += ", ";
                            new += self.text(a.e.span);
                        }
                        new += ")";
                        self.foreign(whole, "there are no methods; call the function", new);
                        let mut all = vec![Arg { mutable, e }];
                        all.extend(args);
                        e = Expr { k: ExprKind::Call(canon, ns, all), span: whole, paren: false };
                        continue;
                    }
                    if n == "length" {
                        let whole = lo.to(ns);
                        let new = format!("len({})", self.text(e.span));
                        self.foreign(whole, "the length is `len(x)`", new);
                        e = Expr { k: ExprKind::Call("len".into(), ns, vec![Arg { mutable: false, e }]), span: whole, paren: false };
                        continue;
                    }
                    e = Expr { k: ExprKind::Field(Box::new(e), n, ns), span: lo.to(ns), paren: false };
                }
                Tok::Id(w) if w == "as" => {
                    self.bump();
                    let t = self.ty()?;
                    let f = match &t {
                        TypeExpr::Name(n, _) if n == "int" => "to_int",
                        TypeExpr::Name(n, _) if n == "float" => "to_float",
                        _ => return self.err("conversions are to_int(x), to_float(x) and to_str(x)"),
                    };
                    let whole = lo.to(self.prev());
                    let new = format!("{}({})", f, self.text(e.span));
                    self.foreign(whole, "conversions are to_int(x), to_float(x) and to_str(x)", new);
                    e = Expr { k: ExprKind::Call(f.into(), whole, vec![Arg { mutable: false, e }]), span: whole, paren: false };
                }
                _ => return Ok(e),
            }
        }
    }

    fn atom(&mut self) -> R<Expr> {
        let lo = self.span();
        let mk = |k: ExprKind, s: Span| Ok(Expr { k, span: s, paren: false });
        match self.peek().clone() {
            Tok::Int(i) => {
                self.bump();
                mk(ExprKind::Int(i), lo)
            }
            Tok::Float(i) => {
                self.bump();
                mk(ExprKind::Float(i), lo)
            }
            Tok::Str(s) => {
                self.bump();
                mk(ExprKind::Str(s), lo)
            }
            Tok::FStr(parts) => {
                self.bump();
                let mut out = vec![];
                for p in parts {
                    out.push(match p {
                        FTok::Lit(l) => FPart::Lit(l),
                        FTok::Expr(a, z) => {
                            let toks = lex(self.src, self.file, a as usize, z as usize, &mut self.diags);
                            let save = (std::mem::replace(&mut self.toks, toks), std::mem::replace(&mut self.pos, 0));
                            let ns = std::mem::replace(&mut self.no_struct, false);
                            let r = self.expr();
                            let r = match r {
                                Ok(e) if self.peek() != &Tok::Eof => {
                                    let _ = e;
                                    self.err("f-strings hold one expression per {...}, without format specifiers; use fixed(x, digits)")
                                }
                                r => r,
                            };
                            self.toks = save.0;
                            self.pos = save.1;
                            self.no_struct = ns;
                            FPart::Expr(r?)
                        }
                    });
                }
                mk(ExprKind::FStr(out), lo)
            }
            Tok::P("(") => {
                self.bump();
                let save = std::mem::replace(&mut self.no_struct, false);
                let mut e = self.expr()?;
                self.no_struct = save;
                if self.is(",") {
                    return self.err("there are no tuples; declare a struct");
                }
                let z = self.expect(")", "to close the parenthesis")?;
                e.paren = true;
                e.span = lo.to(z);
                Ok(e)
            }
            Tok::P("[") => {
                self.bump();
                let save = std::mem::replace(&mut self.no_struct, false);
                let mut a = vec![];
                while !self.is("]") {
                    a.push(self.expr()?);
                    if self.is(";") {
                        self.bump();
                        let n = self.expr()?;
                        let z = self.expect("]", "after the array")?;
                        let v = a.pop().unwrap();
                        let new = format!("fill({}, {})", self.text(n.span), self.text(v.span));
                        self.foreign(lo.to(z), "a repeated array is `fill(n, value)`", new);
                        self.no_struct = save;
                        let args = vec![Arg { mutable: false, e: n }, Arg { mutable: false, e: v }];
                        return mk(ExprKind::Call("fill".into(), lo, args), lo.to(z));
                    }
                    if self.is_id("for") {
                        return self.err("there are no comprehensions; build the array with a loop and push(mut out, x)");
                    }
                    if !self.eat(",") {
                        break;
                    }
                }
                self.no_struct = save;
                let z = self.expect("]", "to close the array")?;
                mk(ExprKind::Arr(a), lo.to(z))
            }
            Tok::P("{") => {
                self.bump();
                let save = std::mem::replace(&mut self.no_struct, false);
                let mut a = vec![];
                while !self.is("}") {
                    let k = self.expr()?;
                    self.expect(":", "between key and value")?;
                    a.push((k, self.expr()?));
                    if !self.eat(",") {
                        break;
                    }
                }
                self.no_struct = save;
                let z = self.expect("}", "to close the map")?;
                mk(ExprKind::Map(a), lo.to(z))
            }
            Tok::P("?") => {
                self.bump();
                let mut n = "hole".to_string();
                if let (Tok::Id(w), false) = (self.peek().clone(), self.nl()) {
                    self.bump();
                    n = w;
                }
                mk(ExprKind::Hole(n), lo.to(self.prev()))
            }
            Tok::Id(w) => {
                self.bump();
                match w.as_str() {
                    "true" | "false" => return mk(ExprKind::Bool(w == "true"), lo),
                    "True" | "False" => {
                        self.foreign(lo, "booleans are `true` and `false`", w.to_lowercase());
                        return mk(ExprKind::Bool(w == "True"), lo);
                    }
                    "none" => return mk(ExprKind::NoneLit, lo),
                    "None" | "null" | "nil" | "undefined" => {
                        self.foreign(lo, "the empty optional is `none`", "none");
                        return mk(ExprKind::NoneLit, lo);
                    }
                    "if" => {
                        let c = self.cond()?;
                        let a = self.branch()?;
                        if !self.eat_id("else") {
                            return self.err("an `if` used as a value needs an `else`");
                        }
                        let b = if self.is_id("if") { self.atom()? } else { self.branch()? };
                        return mk(ExprKind::If(Box::new(c), Box::new(a), Box::new(b)), lo.to(self.prev()));
                    }
                    "match" => {
                        let e = self.cond()?;
                        self.expect("{", "to open the match arms")?;
                        let save = std::mem::replace(&mut self.no_struct, false);
                        let mut arms = vec![];
                        while !self.eat("}") {
                            let p = self.pats()?;
                            self.expect("=>", "after the pattern")?;
                            let v = if self.is("{") && !self.map_ahead() {
                                self.branch()?
                            } else {
                                self.expr()?
                            };
                            arms.push((p, v));
                            if !self.eat(",") && !self.nl() && !self.is("}") {
                                return self.err("expected `,` or a new line between match arms");
                            }
                        }
                        self.no_struct = save;
                        return mk(ExprKind::Match(Box::new(e), arms), lo.to(self.prev()));
                    }
                    "fn" | "lambda" => {
                        return self.err("there are no closures; write a loop, or pass the name of a function to sort_by");
                    }
                    "new" if matches!(self.peek(), Tok::Id(_)) => {
                        let s = Span { hi: self.span().lo, ..lo };
                        self.foreign(s, "structs are built with `Name { field: value }`", "");
                        return self.atom();
                    }
                    _ => {}
                }
                let mut name = w;
                let mut nspan = lo;
                while self.is("::") {
                    self.bump();
                    let s = nspan.to(self.prev());
                    self.foreign(s, "names are written without a path", "");
                    let (n, ns) = self.ident("a name")?;
                    name = n;
                    nspan = ns;
                }
                if self.is("!") && matches!(self.peek_at(1), Tok::P("(")) && !self.nl() {
                    let s = self.bump().span;
                    self.foreign(s, "there are no macros", "");
                }
                if self.is("(") && !self.nl() {
                    self.bump();
                    let canon = match name.as_str() {
                        "Some" => Some("some"),
                        "println" | "printf" | "puts" | "echo" => Some("print"),
                        "str" | "String" | "repr" => Some("to_str"),
                        "int" => Some("to_int"),
                        "float" => Some("to_float"),
                        "length" | "size" => Some("len"),
                        "append" => Some("push"),
                        "ord" => None,
                        _ => None,
                    };
                    if let Some(c) = canon {
                        self.foreign(nspan, &format!("the function is `{}`", c), c);
                        name = c.into();
                    }
                    let a = self.args()?;
                    return mk(ExprKind::Call(name, nspan, a), lo.to(self.prev()));
                }
                let upper = name.chars().next().is_some_and(|c| c.is_ascii_uppercase());
                // `Name { field:` cannot start a block, so it is a literal even before one.
                let literal = matches!(self.peek_at(1), Tok::Id(_)) && self.peek_at(2) == &Tok::P(":");
                if self.is("{") && upper && (!self.no_struct || literal) && !self.nl() {
                    self.bump();
                    let mut fs = vec![];
                    while !self.is("}") {
                        let (f, fsp) = self.ident("a field name")?;
                        if self.is(",") || self.is("}") {
                            let v = Expr { k: ExprKind::Var(f.clone()), span: fsp, paren: false };
                            fs.push((f.clone(), fsp, v));
                            self.foreign(fsp, "fields are always written `name: value`", format!("{}: {}", f, f));
                        } else {
                            if self.is("=") {
                                let s = self.span();
                                self.foreign(s, "fields are written `name: value`", ":");
                                self.bump();
                            } else {
                                self.expect(":", "after the field name")?;
                            }
                            fs.push((f, fsp, self.expr()?));
                        }
                        if !self.eat(",") && !self.is("}") && !self.nl() {
                            return self.err("expected `,` between fields");
                        }
                    }
                    let z = self.bump().span;
                    return mk(ExprKind::Struct(name, nspan, fs), lo.to(z));
                }
                mk(ExprKind::Var(name), nspan)
            }
            _ => {
                let got = self.show();
                self.err(format!("expected an expression, found {}", got))
            }
        }
    }

    /// Does the `{` here open a map literal rather than a branch?
    fn map_ahead(&self) -> bool {
        let mut depth = 0;
        for t in &self.toks[self.pos..] {
            match &t.t {
                Tok::P("(" | "[" | "{") => depth += 1,
                Tok::P(")" | "]") => depth -= 1,
                Tok::P("}") if depth > 1 => depth -= 1,
                Tok::P("}") => return self.peek_at(1) == &Tok::P("}"),
                Tok::P(":") if depth == 1 => return true,
                Tok::P("," | ";") if depth == 1 => return false,
                Tok::Eof => return false,
                _ => {}
            }
        }
        false
    }

    /// `{ expr }` — one arm of an `if` or `match` used as a value.
    fn branch(&mut self) -> R<Expr> {
        self.expect("{", "to open the branch")?;
        let save = std::mem::replace(&mut self.no_struct, false);
        let e = self.expr()?;
        self.no_struct = save;
        if !self.is("}") {
            return self.err("an `if`/`match` used as a value holds one expression per branch; for statements, assign to a `var` inside each branch");
        }
        self.bump();
        Ok(e)
    }
}
