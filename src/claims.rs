//! `patch`: replace definitions, each with a claim about behaviour, and apply the
//! edit only if the evidence supports every claim. `diff`: the same analysis on two
//! versions of a file.
use crate::ast::{Example, Expr, FnDef, Item};
use crate::diag::{apply_fixes, Diag, Sources, Span};
use crate::flow::trusted;
use crate::guard::{Verdict, Versions};
use crate::hir::{Prog, LINE_BITS};
use crate::json::{obj, J};
use crate::lexer::{hash_text, lex};
use crate::parser::parse;
use crate::project::{analyze, is_std, Loaded};
use crate::verify::*;

pub struct Edit {
    pub claim: String,
    pub name: String,
    pub hash: Option<String>,
    pub body: String,
}

pub const CLAIMS: &[(&str, &str)] = &[
    ("new", "a definition that does not exist yet"),
    ("same", "a refactor: identical results and effects on every input"),
    ("faster", "same, and fewer steps"),
    ("extend", "same wherever the old version succeeded; may differ where it trapped, failed or hit a hole"),
    ("fix", "behaviour changes; must add an `ex` that the old version fails"),
    ("change", "anything goes, including signature and contracts; differences are reported"),
    ("delete", "remove the definition"),
];

fn err(kind: &str, msg: impl Into<String>) -> J {
    obj(vec![("ok", false.into()), ("applied", false.into()), ("error", kind.into()), ("msg", msg.into().into())])
}

pub fn parse_patch(text: &str) -> Result<Vec<Edit>, J> {
    let mut out: Vec<Edit> = vec![];
    for (i, l) in text.lines().enumerate() {
        if let Some(h) = l.strip_prefix('@') {
            let mut w = h.split_whitespace();
            let mut claim = w.next().unwrap_or("").to_string();
            if claim == "claim" {
                claim = w.next().unwrap_or("").to_string();
            }
            let name = w.next().unwrap_or("").to_string();
            let hash = w.next().map(String::from);
            if !CLAIMS.iter().any(|c| c.0 == claim) || name.is_empty() {
                let list: Vec<String> = CLAIMS.iter().map(|c| format!("@{}: {}", c.0, c.1)).collect();
                return Err(err("patch_syntax", format!("line {}: write for example `@same some_fn a1b2c3d4e5`. {}", i + 1, list.join("; "))));
            }
            if !matches!(claim.as_str(), "new" | "change") && hash.is_none() {
                return Err(err("patch_syntax", format!("line {}: `@{} {}` needs the current hash; `ls` and `ctx` print it", i + 1, claim, name)));
            }
            out.push(Edit { claim, name, hash, body: String::new() });
        } else if let Some(e) = out.last_mut() {
            e.body.push_str(l);
            e.body.push('\n');
        } else if !l.trim().is_empty() {
            return Err(err("patch_syntax", format!("line {}: a patch starts with a claim, for example `@same some_fn a1b2c3d4e5`", i + 1)));
        }
    }
    if out.is_empty() {
        return Err(err("patch_syntax", "the patch is empty"));
    }
    Ok(out)
}

fn as_fn(l: &Loaded, name: &str) -> Option<FnDef> {
    match l.item(name) {
        Some(Item::Fn(f)) => Some(f.clone()),
        _ => None,
    }
}

pub fn norm(src: &Sources, s: Span) -> String {
    let t = src.text(s);
    let mut toks: Vec<&str> = lex(t, 0, 0, t.len(), &mut vec![]).iter().map(|k| &t[k.span.lo as usize..k.span.hi as usize]).collect();
    while toks.last().is_some_and(|t| t.is_empty() || *t == ";") {
        toks.pop();
    }
    toks.join(" ")
}

/// Lines of the bodies that an edit removed and added, ignoring layout and comments.
fn edited_lines(a: &Sources, f: &FnDef, b: &Sources, g: &FnDef) -> (Vec<u32>, Vec<u32>) {
    let lines = |src: &Sources, f: &FnDef| {
        let first = src.line_col(f.span.file, f.head.hi).0;
        let body = Span { file: f.span.file, lo: f.head.hi, hi: f.span.hi };
        let t = src.text(body);
        let mut v: Vec<(u32, String)> = vec![];
        for k in lex(t, 0, 0, t.len(), &mut vec![]) {
            let s = &t[k.span.lo as usize..k.span.hi as usize];
            let l = (first + t[..k.span.lo as usize].matches('\n').count()) as u32;
            if s.trim().is_empty() || s == ";" {
                continue;
            }
            match v.last_mut() {
                Some(x) if x.0 == l => x.1 += &format!(" {}", s),
                _ => v.push((l, s.into())),
            }
        }
        v.retain(|x| x.1.bytes().any(|c| c.is_ascii_alphanumeric()));
        v
    };
    let (x, y) = (lines(a, f), lines(b, g));
    // Longest common subsequence of lines.
    let mut t = vec![vec![0u32; y.len() + 1]; x.len() + 1];
    for i in (0..x.len()).rev() {
        for j in (0..y.len()).rev() {
            t[i][j] = if x[i].1 == y[j].1 { t[i + 1][j + 1] + 1 } else { t[i + 1][j].max(t[i][j + 1]) };
        }
    }
    let (mut i, mut j, mut out) = (0, 0, (vec![], vec![]));
    while i < x.len() || j < y.len() {
        if i < x.len() && j < y.len() && x[i].1 == y[j].1 {
            (i, j) = (i + 1, j + 1);
        } else if j == y.len() || (i < x.len() && t[i + 1][j] >= t[i][j + 1]) {
            out.0.push(f.span.file << LINE_BITS | x[i].0);
            i += 1;
        } else {
            out.1.push(g.span.file << LINE_BITS | y[j].0);
            j += 1;
        }
    }
    out
}

/// The edit as the search needs it: which lines and which clauses to reach.
fn touched(a: &Loaded, f: &FnDef, b: &Loaded, g: &FnDef) -> (Versions, (Edited, Edited)) {
    let v = Versions::new(a, f, b, g);
    let mut e = v.edited();
    (e.0.lines, e.1.lines) = edited_lines(&a.src, f, &b.src, g);
    (v, e)
}

/// Adds to the report what the inputs did not show.
fn gaps(v: &Versions, c: &Comparison, a: &Loaded, b: &Loaded, fix: bool, j: &mut J) -> Verdict {
    let mut r = v.judge(c, fix);
    let show = |l: &Loaded, n: u32, tag: &str| {
        let (file, line) = ((n >> LINE_BITS) as usize, (n & ((1 << LINE_BITS) - 1)) as usize);
        format!("{}{}", tag, l.src.files[file].text.lines().nth(line - 1).unwrap_or("").trim())
    };
    let excused = |n: u32| {
        let at = |s: u32, f: u32| f << LINE_BITS | b.src.line_col(f, s).0 as u32;
        r.excused.iter().any(|s| at(s.lo, s.file) <= n && n <= at(s.hi, s.file))
    };
    let mut lines: Vec<String> = c.untested.1.iter().filter(|&&n| !excused(n)).map(|&n| show(b, n, "+ ")).collect();
    if lines.is_empty() {
        lines = c.untested.0.iter().map(|&n| show(a, n, "- ")).collect();
    }
    lines.append(&mut r.untested);
    r.untested = lines;
    for (k, v) in [("untested", &r.untested), ("removed_guards", &[&r.removed[..], &r.gone[..]].concat()), ("guards", &r.guards), ("one_sided", &r.one_sided)] {
        if !v.is_empty() {
            j.push(k, J::A(v.iter().take(6).map(|x| x.clone().into()).collect()));
        }
    }
    r
}

/// Promises the old version made that the new one no longer makes.
pub fn weakened(a: &Loaded, f: &FnDef, b: &Loaded, g: &FnDef) -> Vec<String> {
    let mut out = vec![];
    // Compared by tokens, shown as written.
    type Texts = Vec<(String, String)>;
    let one = |l: &Loaded, s: Span| (norm(&l.src, s), l.src.text(s).split_whitespace().collect::<Vec<_>>().join(" "));
    let texts = |l: &Loaded, v: &[Expr]| -> Texts { v.iter().map(|e| one(l, e.span)).collect() };
    let exs = |l: &Loaded, v: &[Example]| -> Texts { v.iter().map(|e| one(l, e.span)).collect() };
    let lost = |a: &Texts, b: &Texts| -> Vec<String> { a.iter().filter(|x| !b.iter().any(|y| y.0 == x.0)).map(|x| x.1.clone()).collect() };
    let (p0, p1) = (texts(a, &f.post), texts(b, &g.post));
    out.extend(lost(&p0, &p1).iter().map(|x| format!("removed: post {}", x)));
    let (p0, p1) = (texts(a, &f.pre), texts(b, &g.pre));
    out.extend(lost(&p1, &p0).iter().map(|x| format!("added: pre {}", x)));
    let (p0, p1) = (exs(a, &f.ex), exs(b, &g.ex));
    out.extend(lost(&p0, &p1).iter().map(|x| format!("removed: {}", x)));
    if let Some(c) = &f.cost {
        let c = norm(&a.src, c.span);
        match &g.cost {
            None => out.push(format!("removed: cost {}", c)),
            Some(d) => {
                let d = norm(&b.src, d.span);
                if c != d {
                    out.push(format!("changed: cost {} to cost {}", c, d));
                }
            }
        }
    }
    let (Some(x), Some(y)) = (a.prog.find(&f.name), b.prog.find(&g.name)) else { return out };
    let (x, y) = (&a.prog.fns[x], &b.prog.fns[y]);
    let more = crate::hir::effect_names(y.eff & !x.eff);
    if !more.is_empty() {
        out.push(format!("added: uses {}", more.join(", ")));
    }
    if y.fails && !x.fails {
        out.push("added: fails".into());
    }
    if trusted(y).len() > trusted(x).len() {
        out.push("added: trust(...)".into());
    }
    // A `trust` in a helper counts for whoever starts to call it.
    let far = |l: &Loaded, h: &str| -> Vec<(String, usize)> {
        let p = &l.prog;
        let r = p.reach(p.find(h).unwrap()).into_iter().map(|i| &p.fns[i]);
        r.filter(|f| f.name != h).map(|f| (f.name.clone(), trusted(f).len())).filter(|f| f.1 > 0).collect()
    };
    let before = far(a, &x.name);
    for (h, n) in far(b, &y.name) {
        if !before.iter().any(|(k, m)| *k == h && *m >= n) {
            out.push(format!("added: trust(...) in {}, which it calls", h));
        }
    }
    out
}

/// Functions that can reach `f`, nearest first.
pub fn callers(p: &Prog, f: usize) -> Vec<usize> {
    let mut out: Vec<usize> = vec![];
    let mut layer = vec![f];
    while !layer.is_empty() {
        let mut up = vec![];
        for (i, h) in p.fns.iter().enumerate() {
            if i != f && !out.contains(&i) && h.calls.iter().any(|c| layer.contains(c)) {
                out.push(i);
                up.push(i);
            }
        }
        layer = up;
    }
    out
}

/// Long results are cut down to the place where they start to differ.
fn clip(a: &str, b: &str) -> (String, String) {
    const MAX: usize = 200;
    let same = a.char_indices().zip(b.chars()).find(|((_, x), y)| x != y).map_or(a.len().min(b.len()), |((i, _), _)| i);
    let cut = |s: &str| {
        if s.len() <= MAX {
            return s.to_string();
        }
        let mut lo = if same > MAX / 4 { same - MAX / 4 } else { 0 };
        while !s.is_char_boundary(lo) {
            lo -= 1;
        }
        let mut hi = (lo + MAX).min(s.len());
        while !s.is_char_boundary(hi) {
            hi -= 1;
        }
        format!("{}{}{}", if lo > 0 { "..." } else { "" }, &s[lo..hi], if hi < s.len() { "..." } else { "" })
    };
    (cut(a), cut(b))
}

fn case_json(d: &(String, String, String)) -> J {
    let (old, new) = clip(&d.1, &d.2);
    obj(vec![("call", d.0.clone().into()), ("old", old.into()), ("new", new.into())])
}

pub struct Opts {
    pub effort: usize,
    pub tol: f64,
    pub deny: Vec<String>,
    pub dry: bool,
    /// Accept claims about edited lines that no input reached.
    pub untested: bool,
}

/// Returns the report and, when every claim holds, the new sources.
pub fn patch(base: &Loaded, edits: &[Edit], o: &Opts) -> (J, Option<Loaded>) {
    match patch_inner(base, edits, o) {
        Ok((j, l)) => (j, Some(l)),
        Err(j) => (j, None),
    }
}

fn patch_inner(base: &Loaded, edits: &[Edit], o: &Opts) -> Result<(J, Loaded), J> {
    let mut src = base.src.clone();
    let mut cuts: Vec<(Span, String)> = vec![];
    let mut added = String::new();
    for e in edits {
        if o.deny.contains(&e.claim) {
            return Err(err("denied", format!("`@{}` is not allowed here; use a claim that can be checked", e.claim)));
        }
        let cur = base.span(&e.name);
        let body = e.body.trim();
        let (m, d) = parse(body, 0);
        if let Some(d) = d.iter().find(|d| d.code == "E001") {
            let s = Sources { files: vec![crate::diag::SrcFile { path: format!("patch:{}", e.name), text: body.into() }] };
            return Err(obj(vec![("ok", false.into()), ("applied", false.into()), ("error", "syntax".into()), ("errors", J::A(vec![d.json(&s)]))]));
        }
        let names: Vec<&str> = m.items.iter().map(|i| i.name()).collect();
        match (e.claim.as_str(), cur) {
            ("new", Some(_)) => {
                return Err(err("exists", format!("`{}` already exists; claim same, faster, extend, fix or change", e.name)));
            }
            ("new", None) => {
                if !names.contains(&e.name.as_str()) {
                    return Err(err("patch_syntax", format!("`@new {}` is followed by {}", e.name, if names.is_empty() { "nothing".into() } else { names.join(", ") })));
                }
                added += &format!("\n{}\n", body);
            }
            // The one way to add a function that trusts outside text.
            ("change", None) if e.hash.is_none() && names == [e.name.as_str()] => added += &format!("\n{}\n", body),
            (_, None) => return Err(err("missing", format!("`{}` does not exist; use `@new {}`", e.name, e.name))),
            (c, Some(sp)) => {
                if is_std(&base.src.files[sp.file as usize].path) {
                    return Err(err("missing", format!("`{}` belongs to the standard library", e.name)));
                }
                if e.hash.is_none() {
                    return Err(err("patch_syntax", format!("`@{} {}` needs the current hash; `ls` and `ctx` print it", c, e.name)));
                }
                let now = hash_text(base.src.text(sp));
                if e.hash.as_deref() != Some(&now) {
                    let mut j = err("stale", format!("`{}` changed since you read it; redo the edit on this version", e.name));
                    j.push("hash", now.into());
                    j.push("current", base.src.text(sp).into());
                    return Err(j);
                }
                if base.item(&e.name).is_none() && !matches!(c, "change" | "delete") {
                    return Err(err("claim", format!("`{}` does not parse, so there is nothing to compare with; use `@change`", e.name)));
                }
                if c == "delete" {
                    if !body.is_empty() {
                        return Err(err("patch_syntax", "`@delete` takes no code"));
                    }
                    cuts.push((sp, String::new()));
                } else {
                    if names != [e.name.as_str()] {
                        let got = if names.is_empty() { "nothing".to_string() } else { names.join(", ") };
                        return Err(err("patch_syntax", format!("`@{} {}` must be followed by exactly that definition, found {}; put helpers under `@new`", c, e.name, got)));
                    }
                    cuts.push((sp, body.into()));
                }
            }
        }
    }
    cuts.sort_by_key(|c| std::cmp::Reverse(c.0.lo));
    for (s, new) in cuts {
        src.files[s.file as usize].text.replace_range(s.lo as usize..s.hi as usize, &new);
    }
    let root = &mut src.files[0].text;
    if !added.is_empty() && !root.is_empty() && !root.ends_with('\n') {
        root.push('\n');
    }
    root.push_str(&added);

    let mut new = analyze(src);
    let mut fixed = 0;
    for _ in 0..8 {
        if new.ok() {
            break;
        }
        let n = apply_fixes(&mut new.src, &new.diags);
        if n == 0 {
            break;
        }
        fixed += n;
        new = analyze(new.src);
    }
    if !new.ok() {
        let inside = |d: &Diag| {
            edits.iter().find_map(|e| new.span(&e.name).filter(|s| s.file == d.span.file && s.lo <= d.span.lo && d.span.lo <= s.hi).map(|s| (&e.name, s)))
        };
        let errs = new.diags.iter().take(12).map(|d| {
            let mut j = d.json(&new.src);
            // Positions inside an edited definition are given relative to it.
            if let (Some((name, s)), J::O(kv)) = (inside(d), &mut j) {
                let l = new.src.line_col(d.span.file, d.span.lo).0 - new.src.line_col(s.file, s.lo).0 + 1;
                kv[1].1 = format!("{} line {}", name, l).into();
            }
            j
        });
        let errs = J::A(errs.collect());
        // A broken file may be repaired one definition at a time.
        let repair = edits.iter().all(|e| matches!(e.claim.as_str(), "change" | "new" | "delete"));
        if repair && !base.ok() && new.diags.len() < base.diags.len() && !new.diags.iter().any(|d| inside(d).is_some()) {
            let note = "the file still does not compile, so nothing was tested; these errors are left";
            return Ok((obj(vec![("ok", true.into()), ("applied", (!o.dry).into()), ("note", note.into()), ("errors", errs)]), new));
        }
        return Err(obj(vec![("ok", false.into()), ("applied", false.into()), ("error", "compile".into()), ("errors", errs)]));
    }

    if o.deny.iter().any(|d| d == "trust") {
        for e in edits {
            let n = |l: &Loaded| l.prog.find(&e.name).map_or(0, |f| trusted(&l.prog.fns[f]).len());
            if n(&new) > n(base) {
                return Err(err("denied", format!("`{}` adds `trust(...)`, which is not allowed here; check the text instead", e.name)));
            }
        }
    }

    // The old program must be sound enough to run before it can be compared.
    let old_ok = base.ok();
    let mut claims = vec![];
    let mut all_ok = true;
    let edited: Vec<&str> = edits.iter().map(|e| e.name.as_str()).collect();
    for e in edits {
        let mut j = obj(vec![("claim", e.claim.clone().into()), ("name", e.name.clone().into())]);
        let r = claim(base, &new, e, o, old_ok, &edited, &mut j);
        j.push("holds", r.is_ok().into());
        if let Err(m) = r {
            j.push("reason", m.into());
            all_ok = false;
        }
        claims.push(j);
    }
    if !all_ok {
        return Err(obj(vec![("ok", false.into()), ("applied", false.into()), ("error", "claim".into()), ("claims", J::A(claims))]));
    }

    let mut todo: Vec<usize> = vec![];
    for e in edits {
        if let Some(f) = new.prog.find(&e.name) {
            for g in std::iter::once(f).chain(callers(&new.prog, f)) {
                if !todo.contains(&g) && !new.in_std(g) {
                    todo.push(g);
                }
            }
        }
    }
    let c = check_all(&new, &todo, o.effort);
    let ok = c.failures.is_empty();
    let mut j = obj(vec![("ok", ok.into()), ("applied", (ok && !o.dry).into())]);
    if !ok {
        j.push("error", "check".into());
        j.push("failures", J::A(c.failures.into_iter().take(10).collect()));
    }
    j.push("claims", J::A(claims));
    if fixed > 0 {
        j.push("autofixed", fixed.into());
    }
    if !c.warnings.is_empty() {
        j.push("warnings", J::A(c.warnings));
    }
    if !c.gaps.is_empty() {
        j.push("gaps", J::A(c.gaps));
    }
    let hs: Vec<(String, J)> = edits
        .iter()
        .filter_map(|e| new.item(&e.name).map(|i| (e.name.clone(), hash_text(new.src.text(i.span())).into())))
        .collect();
    j.push("hashes", J::O(hs));
    if ok {
        Ok((j, new))
    } else {
        Err(j)
    }
}

fn claim(base: &Loaded, new: &Loaded, e: &Edit, o: &Opts, old_ok: bool, edited: &[&str], j: &mut J) -> Result<(), String> {
    if e.claim == "delete" {
        return Ok(());
    }
    if base.span(&e.name).is_none() {
        if new.prog.find(&e.name).is_some_and(|f| !trusted(&new.prog.fns[f]).is_empty()) {
            j.push("weakened", J::A(vec!["added: trust(...)".into()]));
            if e.claim == "new" {
                return Err("a new function that trusts outside text needs `@change`, without a hash".into());
            }
        }
        return Ok(());
    }
    let (Some(f), Some(g)) = (as_fn(base, &e.name), as_fn(new, &e.name)) else {
        return if e.claim == "change" { Ok(()) } else { Err(format!("`@{}` applies to functions; use `@change` for types and constants", e.claim)) };
    };
    let (fi, gi) = (base.prog.find(&e.name).unwrap(), new.prog.find(&e.name).unwrap());
    let comparable = comparable(&base.prog, fi, &new.prog, gi);
    let weak = weakened(base, &f, new, &g);
    if e.claim != "change" {
        if !comparable {
            return Err("the signature or a type it uses changed; that needs `@change`".into());
        }
        let weak: Vec<String> = weak.into_iter().filter(|w| !(e.claim == "faster" && w.starts_with("changed: cost"))).collect();
        if !weak.is_empty() {
            j.push("weakened", J::A(weak.into_iter().map(|w| w.into()).collect()));
            return Err("the edit takes back promises; that needs `@change`".into());
        }
    } else if !weak.is_empty() {
        j.push("weakened", J::A(weak.into_iter().map(|w| w.into()).collect()));
    }
    if !old_ok {
        if e.claim == "change" {
            j.push("note", "the previous version of the file did not compile, so behaviour was not compared".into());
            return Ok(());
        }
        return Err("the file did not compile before this edit, so there is nothing to compare with; use `@change`".into());
    }
    if !comparable {
        return Ok(());
    }
    let mode = if e.claim == "extend" { Mode::Extend } else { Mode::Strict };
    let strict = matches!(e.claim.as_str(), "same" | "faster" | "extend");
    let (versions, edited_at) = touched(base, &f, new, &g);
    let edited_at = if e.claim == "change" { Default::default() } else { edited_at };
    let how = How { mode, tol: o.tol, effort: o.effort, growth: e.claim == "faster", stop: strict, edited: edited_at };
    let c = compare(&base.prog, fi, &new.prog, gi, how);
    for (k, v) in c.evidence() {
        j.push(k, v);
    }
    match e.claim.as_str() {
        "same" | "extend" | "faster" => {
            if let Some(d) = &c.differs {
                j.push("counterexample", case_json(d));
                return Err(if e.claim == "extend" {
                    "the result differs on an input the old version handled".into()
                } else {
                    "the two versions behave differently".to_string()
                });
            }
            if c.cases == 0 {
                return Err("no generated input satisfied `pre`, so there is no evidence; add an `ex` that calls the function".into());
            }
            if e.claim == "faster" {
                let ratio = |a: u64, b: u64| (b as f64 / a.max(1) as f64 * 1000.0).round() / 1000.0;
                j.push("steps_ratio", J::F(ratio(c.steps.0, c.steps.1)));
                let gr = c.growth.iter().map(|(n, a, b)| obj(vec![("size", (*n).into()), ("old", (*a).into()), ("new", (*b).into())]));
                j.push("steps_by_size", J::A(gr.collect()));
                // Large inputs decide when they could be measured.
                let r = c.growth.last().map_or(ratio(c.steps.0, c.steps.1), |(_, a, b)| ratio(*a, *b));
                if r > 0.95 {
                    return Err(format!("not faster: {} times the steps of the old version, and 0.95 or less is needed", r));
                }
            }
        }
        "fix" => {
            let olds: Vec<String> = f.ex.iter().map(|x| norm(&base.src, x.span)).collect();
            let fresh: Vec<usize> = (0..g.ex.len()).filter(|&i| !olds.contains(&norm(&new.src, g.ex[i].span))).collect();
            if fresh.is_empty() {
                return Err("a fix must add an `ex` that shows the bug: one the old version fails".into());
            }
            // The old program, with the new version's examples attached.
            let mut s = base.src.clone();
            let head = new.src.text(g.head).to_string();
            s.files[f.head.file as usize].text.replace_range(f.head.lo as usize..f.head.hi as usize, &head);
            let hybrid = analyze(s);
            if !hybrid.ok() {
                return Err(format!("the new examples do not compile against the old version ({}); keep them independent of new helpers", hybrid.diags[0].msg));
            }
            let h = hybrid.prog.find(&e.name).unwrap();
            let mut r = Checked { failures: vec![], gaps: vec![], warnings: vec![], cases: 0, examples: 0 };
            run_examples(&hybrid.prog, h, &mut r);
            let bug = r.failures.iter().find(|x| {
                let t = x.get("ex").and_then(|t| t.bytes()).unwrap_or(b"");
                fresh.iter().any(|&i| new.prog.fns[gi].ex[i].text.as_bytes() == t)
            });
            match bug {
                None => return Err("the new examples already pass on the old version, so they do not show a bug".into()),
                Some(b) => {
                    j.push("fixes", b.get("ex").unwrap().clone());
                    j.push("before", b.get("msg").unwrap().clone());
                }
            }
        }
        _ => {}
    }
    if e.claim == "change" {
        let r = versions.judge(&c, false);
        let r = [r.removed, r.gone].concat();
        if !r.is_empty() {
            j.push("removed_guards", J::A(r.into_iter().map(|x| x.into()).collect()));
        }
    } else {
        let r = gaps(&versions, &c, base, new, e.claim == "fix", j);
        if !r.removed.is_empty() {
            return Err("the edit removes a guard; that no test needed it does not prove that nothing does. Keep it: a guard that is never needed does not count against a claim. Or use `@change`".into());
        }
        if !r.untested.is_empty() && !o.untested {
            return Err("no input tested these parts of the edit, so nothing supports the claim there; add an `ex` that does, or pass --untested".into());
        }
    }
    if !strict {
        if let Some(d) = &c.differs {
            j.push("changed_cases", format!("{}/{}", c.differing, c.cases).into());
            j.push("smallest_change", case_json(d));
        } else {
            j.push("changed_cases", format!("0/{}", c.cases).into());
        }
    }
    if e.claim != "same" && e.claim != "faster" {
        let mut hit = vec![];
        for k in callers(&base.prog, fi) {
            let n = &base.prog.fns[k].name;
            if edited.contains(&n.as_str()) || n == "main" {
                continue;
            }
            let Some(m) = new.prog.find(n) else { continue };
            if !crate::verify::comparable(&base.prog, k, &new.prog, m) {
                continue;
            }
            let how = How { mode: Mode::Strict, tol: o.tol, effort: 1, growth: false, stop: true, edited: Default::default() };
            if let Some(d) = compare(&base.prog, k, &new.prog, m, how).differs {
                hit.push(case_json(&d));
            }
            if hit.len() == 8 {
                break;
            }
        }
        if !hit.is_empty() {
            j.push("callers_changed", J::A(hit));
        }
    }
    Ok(())
}

/// Compare two versions of a program, definition by definition.
pub fn diff(a: &Loaded, b: &Loaded, o: &Opts) -> (J, bool) {
    let mut out = vec![];
    let mut clean = true;
    let mut unchanged = 0usize;
    for (it, _) in &a.items {
        if is_std(&a.src.files[it.span().file as usize].path) {
            continue;
        }
        let n = it.name();
        let entry = |s: &str| obj(vec![("name", n.into()), ("status", s.into())]);
        let Some(jt) = b.item(n) else {
            out.push(entry("removed"));
            clean = false;
            continue;
        };
        let text_same = hash_text(a.src.text(it.span())) == hash_text(b.src.text(jt.span()));
        let (Item::Fn(f), Item::Fn(g)) = (it, jt) else {
            if text_same {
                unchanged += 1;
            } else {
                out.push(entry("redefined"));
                clean = false;
            }
            continue;
        };
        let (fi, gi) = (a.prog.find(n).unwrap(), b.prog.find(n).unwrap());
        if a.prog.fns[fi].deep == b.prog.fns[gi].deep {
            unchanged += 1;
            continue;
        }
        let weak = weakened(a, f, b, g);
        let mut j;
        if !comparable(&a.prog, fi, &b.prog, gi) {
            j = entry("signature_changed");
            j.push("old", a.prog.sig(&a.prog.fns[fi]).into());
            j.push("new", b.prog.sig(&b.prog.fns[gi]).into());
            clean = false;
        } else {
            let (versions, edited) = touched(a, f, b, g);
            let how = How { mode: Mode::Strict, tol: o.tol, effort: o.effort, growth: false, stop: false, edited };
            let c = compare(&a.prog, fi, &b.prog, gi, how);
            match &c.differs {
                Some(d) => {
                    j = entry("behaviour_changed");
                    j.push("example", case_json(d));
                    j.push("changed_cases", format!("{}/{}", c.differing, c.cases).into());
                    clean = false;
                }
                None => {
                    if text_same {
                        unchanged += 1;
                        continue;
                    }
                    j = entry("same_behaviour");
                    for (k, v) in c.evidence() {
                        j.push(k, v);
                    }
                    let r = gaps(&versions, &c, a, b, false, &mut j);
                    clean &= r.untested.is_empty() && r.removed.is_empty();
                    if c.steps.0 > 0 {
                        j.push("steps_ratio", J::F((c.steps.1 as f64 / c.steps.0 as f64 * 1000.0).round() / 1000.0));
                    }
                }
            }
            if text_same {
                j.push("via", "a function it calls".into());
            }
        }
        if !weak.is_empty() {
            j.push("weakened", J::A(weak.into_iter().map(|w| w.into()).collect()));
            clean = false;
        }
        out.push(j);
    }
    for (it, _) in &b.items {
        if a.item(it.name()).is_none() && !is_std(&b.src.files[it.span().file as usize].path) {
            out.push(obj(vec![("name", it.name().into()), ("status", "added".into())]));
        }
    }
    (obj(vec![("unchanged", unchanged.into()), ("changes", J::A(out))]), clean)
}
