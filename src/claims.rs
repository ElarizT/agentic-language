//! `patch`: replace definitions, each with a claim about behaviour, and apply the
//! edit only if the evidence supports every claim. `diff`: the same analysis on two
//! versions of a file.
use crate::adapt::Bridge;
use crate::ast::{Example, Expr, FnDef, Item};
use crate::diag::{apply_fixes, Diag, Sources, Span};
use crate::flow::trusted;
use crate::guard::{Verdict, Versions};
use crate::hir::{HFn, Prog, IO, LINE_BITS};
use crate::json::{obj, J};
use crate::lexer::{hash_text, lex, Tok};
use crate::parser::parse;
use crate::prove::dead;
use crate::project::{alone, analyze, is_std, sees, Loaded};
use crate::verify::*;

#[derive(Clone)]
pub struct Edit {
    pub claim: String,
    pub name: String,
    pub hash: Option<String>,
    /// `where COND`: for all other inputs the edit changes nothing.
    pub scope: Option<String>,
    pub body: String,
}

pub const CLAIMS: &[(&str, &str)] = &[
    ("new", "a definition that does not exist yet"),
    ("same", "a refactor: identical results and effects on every input"),
    ("faster", "same, and fewer steps"),
    ("extend", "same wherever the old version succeeded; may differ where it trapped, failed or hit a hole"),
    ("fix", "behaviour changes; must add an `ex` that the old version fails"),
    ("change", "anything goes, including signature and contracts; differences are reported. With `where COND` after the hash, nothing may differ unless COND holds for the parameters"),
    ("delete", "remove the definition"),
];

fn err(kind: &str, msg: impl Into<String>) -> J {
    obj(vec![("ok", false.into()), ("applied", false.into()), ("error", kind.into()), ("msg", msg.into().into())])
}

pub fn parse_patch(text: &str) -> Result<Vec<Edit>, J> {
    let mut out: Vec<Edit> = vec![];
    for (i, l) in text.lines().enumerate() {
        if let Some(h) = l.strip_prefix('@') {
            let (h, scope) = match h.split_once(" where") {
                Some((h, w)) if w.is_empty() || w.starts_with(' ') => (h, Some(w.trim().to_string())),
                _ => (h, None),
            };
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
            if (!matches!(claim.as_str(), "new" | "change") || scope.is_some()) && hash.is_none() {
                return Err(err("patch_syntax", format!("line {}: `@{} {}` needs the current hash; `ls` and `ctx` print it", i + 1, claim, name)));
            }
            if scope.as_ref().is_some_and(|s| s.is_empty() || !matches!(claim.as_str(), "change" | "fix")) {
                return Err(err("patch_syntax", format!("line {}: a limit is for `@change` and `@fix`, for example `@change take a1b2c3d4e5 where n > 9`", i + 1)));
            }
            out.push(Edit { claim, name, hash, scope, body: String::new() });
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

/// The lines of a body that have code, with it.
fn code_lines(src: &Sources, f: &FnDef) -> Vec<(u32, String)> {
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
}

/// All lines of a new function.
pub fn edited_code(src: &Sources, f: &FnDef) -> Vec<u32> {
    code_lines(src, f).into_iter().map(|x| f.span.file << LINE_BITS | x.0).collect()
}

/// Lines of the bodies that an edit removed and added, ignoring layout and comments.
fn edited_lines(a: &Sources, f: &FnDef, b: &Sources, g: &FnDef) -> (Vec<u32>, Vec<u32>) {
    let (x, y) = (code_lines(a, f), code_lines(b, g));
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
pub fn touched(a: &Loaded, f: &FnDef, b: &Loaded, g: &FnDef) -> (Versions, (Edited, Edited)) {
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
    let slow = |n: &u32| if c.alone.contains(n) { "  (the old version did not finish where this ran)" } else { "" };
    let mut lines: Vec<String> = c.untested.1.iter().filter(|&&n| !excused(n)).map(|n| show(b, *n, "+ ") + slow(n)).collect();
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
    /// Refuse `@change` and `@fix` without a `where`, except for these functions.
    pub forbid: Option<Vec<String>>,
    /// The file for new definitions.
    pub home: usize,
}

impl Opts {
    fn forbids(&self, name: &str) -> bool {
        self.forbid.as_ref().is_some_and(|f| !f.iter().any(|n| n == name))
    }
}

/// A new definition goes into the file that the command names, unless files that can't see that
/// one use it. For the others: the file they are in.
pub fn homes(base: &Loaded, edits: &[Edit], home: usize) -> Vec<usize> {
    let ids = |e: &Edit| -> Vec<String> { lex(&e.body, 0, 0, e.body.len(), &mut vec![]).into_iter().filter_map(|k| if let Tok::Id(n) = k.t { Some(n) } else { None }).collect() };
    let ids: Vec<Vec<String>> = edits.iter().map(ids).collect();
    let file = |e: &Edit| base.span(&e.name).map(|s| s.file as usize);
    let names = |e: &Edit| match parse(&e.body, 0).0.items.pop() {
        Some(Item::Enum(x)) => x.variants.into_iter().map(|v| v.0).chain([e.name.clone()]).collect(),
        _ => vec![e.name.clone()],
    };
    let place = |i: usize| {
        if let Some(f) = file(&edits[i]) {
            return f;
        }
        let (mut same, mut users, mut k) = (vec![i], vec![], 0);
        while k < same.len() {
            let n = names(&edits[same[k]]);
            for j in 0..edits.len() {
                if !same.contains(&j) && ids[j].iter().any(|x| n.contains(x)) {
                    match file(&edits[j]) {
                        Some(f) => users.push(f),
                        None => same.push(j),
                    }
                }
            }
            k += 1;
        }
        let seen: Vec<Vec<usize>> = users.iter().map(|&u| sees(&base.src, u)).collect();
        let fits = |f: &usize| seen.iter().all(|s| s.contains(f));
        if fits(&home) { home } else { users.iter().copied().find(fits).unwrap_or(home) }
    };
    (0..edits.len()).map(place).collect()
}

/// Adds the `use` lines that a changed file needs to compile on its own.
pub fn supply(mut new: Loaded, base: &Loaded) -> (Loaded, usize) {
    let mut n = 0;
    for _ in 0..8 {
        let mut fixes = vec![];
        for (i, f) in new.src.files.iter().enumerate() {
            if (i == 0 && new.ok()) || is_std(&f.path) || base.src.files.iter().any(|g| g.path == f.path && g.text == f.text) {
                continue;
            }
            let a = alone(&new.src, i);
            for d in a.diags.iter().filter(|d| d.fix.iter().any(|f| f.1.starts_with("use "))) {
                let Some(k) = new.src.files.iter().position(|g| g.path == a.src.files[d.span.file as usize].path) else { continue };
                fixes.push(Diag { fix: vec![(Span { file: k as u32, lo: 0, hi: 0 }, d.fix[0].1.clone())], ..d.clone() });
            }
        }
        let k = apply_fixes(&mut new.src, &fixes);
        if k == 0 {
            break;
        }
        n += k;
        new = analyze(new.src);
    }
    (new, n)
}

/// Returns the report and, when every claim holds, the new sources. `old` is what the edits are
/// compared with: the same as `base`, or if that does not compile, the last version that did.
pub fn patch(base: &Loaded, old: &Loaded, edits: &[Edit], o: &Opts) -> (J, Option<Loaded>) {
    match patch_inner(base, old, edits, o) {
        Ok((j, l)) => (j, Some(l)),
        Err(j) => (j, None),
    }
}

fn patch_inner(base: &Loaded, old: &Loaded, edits: &[Edit], o: &Opts) -> Result<(J, Loaded), J> {
    let mut src = base.src.clone();
    let mut cuts: Vec<(Span, String)> = vec![];
    let homes = homes(base, edits, o.home);
    let mut added = vec![String::new(); src.files.len()];
    let mut elsewhere = vec![];
    for (e, &home) in edits.iter().zip(&homes) {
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
                added[home] += &format!("\n{}\n", body);
                if home != o.home {
                    elsewhere.push((e.name.clone(), src.files[home].path.clone().into()));
                }
            }
            // The one way to add a function that trusts outside text.
            ("change", None) if e.hash.is_none() && names == [e.name.as_str()] => added[home] += &format!("\n{}\n", body),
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
    for (f, new) in src.files.iter_mut().zip(added).filter(|x| !x.1.is_empty()) {
        if !f.text.is_empty() && !f.text.ends_with('\n') {
            f.text.push('\n');
        }
        f.text.push_str(&new);
    }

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
    if new.ok() {
        let (n, k) = supply(new, base);
        (new, fixed) = (n, fixed + k);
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
        let mut j = obj(vec![("ok", false.into()), ("applied", false.into()), ("error", "compile".into())]);
        if base.ok() && !new.diags.iter().any(|d| inside(d).is_some()) {
            j.push("msg", "the edit breaks definitions that it does not mention; put the edits of those into the same patch, whatever file they are in".into());
        }
        j.push("errors", errs);
        return Err(j);
    }

    if o.deny.iter().any(|d| d == "trust") {
        for e in edits {
            let n = |l: &Loaded| l.prog.find(&e.name).map_or(0, |f| trusted(&l.prog.fns[f]).len());
            if n(&new) > n(base) {
                return Err(err("denied", format!("`{}` adds `trust(...)`, which is not allowed here; check the text instead", e.name)));
            }
        }
    }

    acquaint(&old.prog, &new.prog);
    let mut claims = vec![];
    // What could not be compared with the old version, or not in full, and why.
    let mut blind: Vec<(String, J)> = vec![];
    // Who judged them instead.
    let mut judged: Vec<(String, J)> = vec![];
    // Those among them that must not simply change.
    let mut open: Vec<Open> = vec![];
    let mut verdicts = vec![];
    for e in edits {
        let mut j = obj(vec![("claim", e.claim.clone().into()), ("name", e.name.clone().into())]);
        if let Some(w) = &e.scope {
            j.push("where", w.clone().into());
        }
        let r = claim(old, &new, e, o, &mut j).and_then(|why| match why {
            Some((why, true)) if old.ok() && o.forbids(&e.name) && e.scope.is_none() && as_fn(old, &e.name).is_some() => {
                open.push(Open::new(old, &new, &e.name, why));
                Ok(None)
            }
            why => allowed(old, &new, e, o, &mut j).map(|_| why.map(|w| w.0)),
        });
        claims.push(j);
        verdicts.push(r);
    }
    if verdicts.iter().all(|v| v.is_ok()) {
        for (x, r) in open.iter().zip(vouch(old, &new, edits, &open, o)) {
            let i = edits.iter().position(|e| e.name == x.name).unwrap();
            match r {
                Ok(by) => {
                    blind.push((x.name.clone(), x.why.clone().into()));
                    judged.push((x.name.clone(), by.into()));
                }
                Err((why, case)) => {
                    if let Some(d) = case {
                        claims[i].push("counterexample", d);
                    }
                    verdicts[i] = Err(format!("`@{}` is not allowed here without a limit. The old version can't be compared in full ({}), and {}", edits[i].claim, x.why, why));
                }
            }
        }
    }
    let all_ok = verdicts.iter().all(|v| v.is_ok());
    for ((e, j), v) in edits.iter().zip(&mut claims).zip(verdicts) {
        j.push("holds", v.is_ok().into());
        match v {
            Ok(None) => {}
            Ok(Some(why)) => blind.push((e.name.clone(), why.into())),
            Err(m) => j.push("reason", m.into()),
        }
    }
    if !all_ok {
        // What speaks for the others is told when all hold.
        for j in claims.iter_mut().filter(|j| j.get("holds") == Some(&true.into())) {
            if let J::O(o) = j {
                o.retain(|x| matches!(x.0.as_str(), "claim" | "name" | "holds"));
            }
        }
        return Err(obj(vec![("ok", false.into()), ("applied", false.into()), ("error", "claim".into()), ("claims", J::A(claims))]));
    }
    let others = others(old, &new, edits, &open, o);
    blind.extend(others.blind);
    if !others.strays.is_empty() {
        let mut j = err("claim", "functions behave differently that the patch does not mention, and nothing allows that");
        j.push("changed", J::A(others.strays));
        return Err(j);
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
    let mut c = check_all(&new, &todo, o.effort);
    // What failed before, in a function that the patch does not mention, is not its fault.
    let who = |j: &J| j.get("fn").and_then(|n| n.bytes()).map(|n| String::from_utf8_lossy(n).into_owned()).unwrap_or_default();
    let mut before = vec![];
    if old.ok() {
        let rest: Vec<usize> = c.failures.iter().map(who).filter(|n| !edits.iter().any(|e| e.name == *n)).filter_map(|n| old.prog.find(&n)).collect();
        if !rest.is_empty() {
            let was: Vec<String> = check_all(old, &rest, o.effort).failures.iter().map(who).collect();
            (before, c.failures) = c.failures.into_iter().partition(|j| was.contains(&who(j)) && !edits.iter().any(|e| e.name == who(j)));
        }
    }
    // The comparison may have reached what the check did not.
    let all = |j: &J| j.get("branches").and_then(|b| b.bytes()).is_some_and(|b| b.split(|c| *c == b'/').collect::<Vec<_>>().windows(2).all(|w| w[0] == w[1]));
    let done: Vec<&String> = edits.iter().zip(&claims).filter(|x| all(x.1)).map(|x| &x.0.name).collect();
    c.gaps.retain(|g| !done.contains(&&who(g)));
    let ok = c.failures.is_empty();
    let mut j = obj(vec![("ok", ok.into()), ("applied", (ok && !o.dry).into())]);
    if !ok {
        j.push("error", "check".into());
        j.push("failures", J::A(c.failures.into_iter().take(10).collect()));
    }
    if !blind.is_empty() {
        claims.iter_mut().for_each(|c| drop(c.take("not_compared")));
        for (k, of) in [("not_compared", blind), ("judged_by", judged)] {
            let mut all: Vec<(String, J)> = vec![];
            for (name, why) in of {
                match all.iter_mut().find(|x| x.1 == why) {
                    Some(x) => x.0 += &format!(", {}", name),
                    None => all.push((name, why)),
                }
            }
            if !all.is_empty() {
                j.push(k, J::O(all));
            }
        }
    }
    // What several claims took for granted is said once.
    for k in ["with", "renamed"] {
        let all: Vec<J> = claims.iter().filter_map(|c| c.get(k).cloned()).collect();
        if all.len() > 1 && all.windows(2).all(|w| w[0] == w[1]) {
            claims.iter_mut().for_each(|c| drop(c.take(k)));
            j.push(k, all[0].clone());
        } else if let ("with", true) = (k, all.len() > 1) {
            let of = |j: &J| if let J::O(o) = j { o.clone() } else { vec![] };
            let every: Vec<(String, J)> = all.iter().flat_map(of).collect();
            let usual = |x: &(String, J)| every.iter().filter(|y| *y == x).count() > 1 && every.iter().all(|y| y.0 != x.0 || y.1 == x.1);
            let mut most: Vec<(String, J)> = vec![];
            every.iter().filter(|x| usual(x)).for_each(|x| if !most.contains(x) { most.push(x.clone()) });
            for c in &mut claims {
                let Some(J::O(mut o)) = c.take(k) else { continue };
                o.retain(|x| !most.contains(x));
                if !o.is_empty() {
                    c.push(k, J::O(o));
                }
            }
            if !most.is_empty() {
                j.push(k, J::O(most));
            }
        }
    }
    if !others.changed.is_empty() {
        j.push("callers_changed", J::A(others.changed));
    }
    j.push("claims", J::A(claims));
    if !elsewhere.is_empty() {
        j.push("added_to", J::O(elsewhere));
    }
    if !before.is_empty() {
        j.push("failed_before", J::A(before.into_iter().take(4).collect()));
    }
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

/// The name of the function that says where a change may show.
const SCOPE: &str = "where_";

/// In a `where`: all of the text on stdin, for a function that can read it.
const STDIN: &str = "stdin";

fn about_stdin(f: &HFn, cond: &str) -> bool {
    let named = lex(cond, 0, 0, cond.len(), &mut vec![]).iter().any(|k| matches!(&k.t, Tok::Id(n) if n == STDIN));
    named && f.eff & IO != 0 && !f.slots[..f.params.len()].iter().any(|s| s.name == STDIN)
}

/// What the condition of a `where` can speak of.
fn over(f: &HFn) -> &'static str {
    match (f.eff & IO != 0, f.params.is_empty()) {
        (true, true) => "`stdin`, the whole input as text",
        (true, false) => "the parameters and `stdin`, the whole input as text",
        _ => "the parameters",
    }
}

/// The program with the condition of a `where` as one more function over the parameters of `g`.
fn with_scope(l: &Loaded, g: &FnDef, cond: &str) -> Result<Loaded, String> {
    let p = &l.prog;
    let f = &p.fns[p.find(&g.name).unwrap()];
    let mut ps: Vec<String> = f.params.iter().enumerate().map(|(i, q)| format!("{}: {}", f.slots[i].name, p.ty(&q.ty))).collect();
    if about_stdin(f, cond) {
        ps.push(format!("{}: str", STDIN));
    }
    let mut src = l.src.clone();
    src.files[0].text += &format!("\nfn {}({}) -> bool {{ return {} }}\n", SCOPE, ps.join(", "), cond);
    let new = analyze(src);
    match new.diags.first() {
        Some(d) => Err(format!("`where {}` does not compile as a condition over {}: {}", cond, over(f), d.msg)),
        None => Ok(new),
    }
}

/// Decides about one edit and adds the evidence to the report. If the claim holds but nothing could
/// be compared with the old version, the result says why.
/// `Ok(Some(..))`: what could not be compared, and whether what could be does nothing worse than before.
fn claim(base: &Loaded, new: &Loaded, e: &Edit, o: &Opts, j: &mut J) -> Result<Option<(String, bool)>, String> {
    if e.claim == "delete" {
        return Ok(None);
    }
    if base.span(&e.name).is_none() {
        if new.prog.find(&e.name).is_some_and(|f| !trusted(&new.prog.fns[f]).is_empty()) {
            j.push("weakened", J::A(vec!["added: trust(...)".into()]));
            if e.claim == "new" {
                return Err("a new function that trusts outside text needs `@change`, without a hash".into());
            }
        }
        if !matches!(e.claim.as_str(), "new" | "change") || e.scope.is_some() {
            return Err("the last version that compiled does not have it, so there is nothing to compare with; that needs `@change` without a limit".into());
        }
        return Ok(None);
    }
    let (Some(f), Some(g)) = (as_fn(base, &e.name), as_fn(new, &e.name)) else {
        return match (e.claim.as_str(), &e.scope) {
            ("change", None) => Ok(None),
            ("change", _) => Err("`where` applies to functions".into()),
            _ => Err(format!("`@{}` applies to functions; use `@change` for types and constants", e.claim)),
        };
    };
    let limited;
    let new = match &e.scope {
        Some(w) => {
            limited = with_scope(new, &g, w)?;
            hand_on(&new.prog, &limited.prog);
            &limited
        }
        None => new,
    };
    let (fi, gi) = (base.prog.find(&e.name).unwrap(), new.prog.find(&e.name).unwrap());
    let bridge = (!comparable(&base.prog, fi, &new.prog, gi)).then(|| Bridge::new(&base.prog, fi, &new.prog, gi));
    // Without a limit, `@change` promises nothing.
    let free = e.claim == "change" && e.scope.is_none();
    let mut weak = weakened(base, &f, new, &g);
    if e.claim != "change" {
        if let Some(b) = bridge.as_ref().filter(|b| !b.wider()) {
            return Err(format!("{}, so the old version can't be compared in full; that needs `@change`", b.lost[0]));
        }
        // Old examples may not fit the new types, but their inputs are compared. A `pre` about
        // something new, or in place of another, may take nothing back: whether old inputs still
        // pass is tried out.
        let names: Vec<&str> = bridge.iter().flat_map(|b| &b.added).filter_map(|a| a.1.rsplit('.').next()).collect();
        let about = |w: &str| lex(w, 0, 0, w.len(), &mut vec![]).iter().any(|k| matches!(&k.t, Tok::Id(n) if names.contains(&n.as_str())));
        let pres = |l: &Loaded, f: &FnDef| -> Vec<String> { f.pre.iter().map(|e| norm(&l.src, e.span)).collect() };
        let kept = pres(new, &g);
        let replaced = pres(base, &f).iter().any(|w| !kept.contains(w));
        weak.retain(|w| !(e.claim == "faster" && w.starts_with("changed: cost") || bridge.is_some() && w.starts_with("removed: ex") || e.claim == "extend" && w.starts_with("added: pre") && (replaced || about(w))));
        if !weak.is_empty() {
            j.push("weakened", J::A(weak.into_iter().map(|w| w.into()).collect()));
            return Err("the edit takes back promises; that needs `@change`".into());
        }
    } else if !weak.is_empty() {
        j.push("weakened", J::A(weak.into_iter().map(|w| w.into()).collect()));
    }
    let blind = if !base.ok() { Some("the previous version of the program does not compile".to_string()) } else { bridge.as_ref().and_then(|b| b.blind.clone()) };
    if let Some(why) = blind {
        return if free { Ok(Some((why, true))) } else { Err(format!("{}, so there is nothing to compare with; that needs `@change` without a limit", why)) };
    }
    let plain = matches!(e.claim.as_str(), "same" | "faster");
    let strict = plain || e.claim == "extend";
    // Does the limit speak of something new? Then it is meant for all values of that.
    let named = e.scope.as_ref().zip(bridge.as_ref()).is_some_and(|(w, b)| {
        let ids: Vec<Tok> = lex(w, 0, 0, w.len(), &mut vec![]).into_iter().map(|k| k.t).collect();
        b.added.iter().any(|a| ids.contains(&Tok::Id(a.1.rsplit('.').next().unwrap().into())))
    });
    let (versions, edited) = touched(base, &f, new, &g);
    let how = How {
        mode: if e.claim == "extend" { Mode::Extend } else { Mode::Strict },
        tol: o.tol,
        effort: o.effort,
        growth: e.claim == "faster",
        stop: strict || e.scope.is_some(),
        edited: if free { Default::default() } else { edited },
        free: plain || named,
        keep: plain,
        part: !strict,
        scope: e.scope.as_ref().and_then(|_| new.prog.find(SCOPE)),
        kinds: false,
    };
    let c = compare(&base.prog, fi, &new.prog, gi, how);
    for (k, v) in c.evidence() {
        j.push(k, v);
    }
    if strict || e.scope.is_some() {
        if let Some(d) = &c.differs {
            j.push("counterexample", case_json(d));
            return Err(match (&e.scope, &c.by) {
                (Some(w), _) => format!("the two versions behave differently although `{}` is not true", w),
                (_, Some(n)) => format!("the edit also changes `{}`, which is new; that is `@extend`", n),
                _ if e.claim == "extend" => "the result differs on an input the old version handled".into(),
                _ => "the two versions behave differently".into(),
            });
        }
        if c.cases == 0 {
            return Err(match c.long {
                0 => "no generated input satisfied `pre`, so there is no evidence; add an `ex` that calls the function".into(),
                _ => "the old version did not finish on any input, so there is no evidence; add an `ex` with a smaller one".into(),
            });
        }
        if c.inside.0 == c.cases {
            return Err("every input tried is inside the limit, so the claim says nothing; narrow it, or add an `ex` outside it".into());
        }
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
    if e.claim == "fix" {
        shows_bug(base, &f, new, &g, j)?;
    }
    if free {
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
            let longer = if c.alone.is_empty() { "" } else { " pass --effort 10 to let the old version run longer," };
            return Err(format!("no input tested these parts of the edit, so nothing supports the claim there; add an `ex` that does,{} or pass --untested", longer));
        }
    }
    if e.scope.is_some() {
        j.push("changed_cases", format!("{}/{} where it may differ, 0/{} elsewhere", c.inside.1, c.inside.0, c.cases - c.inside.0).into());
        if let Some(d) = &c.changes {
            j.push("smallest_change", case_json(d));
        }
    } else if !strict {
        j.push("changed_cases", format!("{}/{}", c.differing, c.cases).into());
        if let Some(d) = &c.differs {
            j.push("smallest_change", case_json(d));
        }
        // Say so if the edit does less than it claims.
        if free && c.differing == c.rescued && !o.forbids(&e.name) {
            if let Ok(s) = stronger(base, new, e, o) {
                j.push("note", format!("`@{} {}` holds, and says more", s, e.name).into());
            }
        }
    }
    Ok((!c.lost.is_empty()).then(|| (in_part(&c), c.differing == c.rescued)))
}

/// Says what of a comparison is missing.
fn in_part(c: &Comparison) -> String {
    // Those of a kind together.
    let mut gone: Vec<&str> = vec![];
    let mut said = vec![];
    for l in &c.lost {
        match l.strip_suffix(" is gone").filter(|l| l.starts_with('`') && !l.contains(' ')) {
            Some(l) => gone.push(l),
            None => said.push(l.clone()),
        }
    }
    if !gone.is_empty() {
        said.insert(0, format!("{} {} gone", gone.join(", "), if gone.len() == 1 { "is" } else { "are" }));
    }
    match c.open {
        _ if said.is_empty() => {}
        n if n > 0 && c.cases == 0 => *said.last_mut().unwrap() += ", and all cases need it",
        n if n > c.cases => *said.last_mut().unwrap() += ", and most cases need it",
        _ => {}
    }
    if c.long > c.cases {
        said.push(format!("the old version did not finish on {} of {} inputs", c.long, c.long + c.cases + c.open));
    }
    format!("{}: {}", if c.cases == 0 { "not compared" } else { "compared only in part" }, said.join("; "))
}

/// The new examples of a `@fix` must fail in the old version.
fn shows_bug(base: &Loaded, f: &FnDef, new: &Loaded, g: &FnDef, j: &mut J) -> Result<(), String> {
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
    let h = hybrid.prog.find(&f.name).unwrap();
    let mut r = Checked { failures: vec![], gaps: vec![], warnings: vec![], cases: 0, examples: 0 };
    run_examples(&hybrid.prog, h, &mut r);
    let ex = &new.prog.fns[new.prog.find(&g.name).unwrap()].ex;
    let bug = r.failures.iter().find(|x| {
        let t = x.get("ex").and_then(|t| t.bytes()).unwrap_or(b"");
        fresh.iter().any(|&i| ex[i].text.as_bytes() == t)
    });
    let Some(b) = bug else { return Err("the new examples already pass on the old version, so they do not show a bug".into()) };
    j.push("fixes", b.get("ex").unwrap().clone());
    j.push("before", b.get("msg").unwrap().clone());
    Ok(())
}

/// The strongest claim that holds for an edit that says less, or what speaks against `@extend`.
fn stronger(base: &Loaded, new: &Loaded, e: &Edit, o: &Opts) -> Result<&'static str, (J, String)> {
    let attempt = |c: &str| {
        let mut j = obj(vec![]);
        let e = Edit { claim: c.into(), scope: None, ..e.clone() };
        claim(base, new, &e, o, &mut j).map_err(|m| (j, m))
    };
    match attempt("same") {
        Ok(_) => Ok("same"),
        Err(_) => attempt("extend").map(|_| "extend"),
    }
}

/// With `--forbid-change`: does the edit say where it changes something?
fn allowed(base: &Loaded, new: &Loaded, e: &Edit, o: &Opts, j: &mut J) -> Result<(), String> {
    let open = matches!(e.claim.as_str(), "change" | "fix") && e.scope.is_none();
    if !open || !base.ok() || !o.forbids(&e.name) || as_fn(base, &e.name).is_none() {
        return Ok(());
    }
    let h = e.hash.as_deref().unwrap_or("HASH");
    let (k, why) = match stronger(base, new, e, o) {
        Ok(s) => return Err(format!("`@{}` is not allowed here without a limit, and not needed: `@{} {} {}` holds", e.claim, s, e.name, h)),
        Err(x) => x,
    };
    if let (Some(d), None) = (k.get("counterexample"), j.get("smallest_change")) {
        j.push("smallest_change", d.clone());
    }
    let why = if k.get("counterexample").is_some() { String::new() } else { format!(" `@extend` does not hold: {}.", why) };
    Err(format!("`@{0}` is not allowed here without a limit.{3} If the task asks for a difference, say for which inputs: `@{0} {1} {2} where COND`. Nothing may differ where COND, over {4}, is false", e.claim, e.name, h, why, over(&new.prog.fns[new.prog.find(&e.name).unwrap()])))
}

/// An edited function that can't be compared with its old version, or not in full.
struct Open {
    name: String,
    why: String,
    /// What has to run for a verdict: the edited lines, and the first one.
    edited: Edited,
}

impl Open {
    fn new(base: &Loaded, new: &Loaded, name: &str, why: String) -> Open {
        let (f, g) = (as_fn(base, name).unwrap(), as_fn(new, name).unwrap());
        let mut lines = edited_lines(&base.src, &f, &new.src, &g).1;
        let id = new.prog.find(name).unwrap();
        lines.extend(new.prog.fns[id].body.first().map(|s| s.line).filter(|l| !lines.contains(l)));
        Open { name: name.into(), why, edited: Edited { lines, dead: dead(&new.prog, id), ..Edited::default() } }
    }
}

/// Judges functions that can't be compared themselves by functions that use them and can be. On
/// inputs that run all of the edit, those must behave as before, or as their own claims say.
/// For each function: who judged it, or what is wrong, with an example if there is one.
fn vouch(base: &Loaded, new: &Loaded, edits: &[Edit], open: &[Open], o: &Opts) -> Vec<Result<String, (String, Option<J>)>> {
    let p = &new.prog;
    let ids: Vec<usize> = open.iter().map(|x| p.find(&x.name).unwrap()).collect();
    let mut left: Vec<Vec<u32>> = open.iter().map(|x| x.edited.lines.clone()).collect();
    // Lines that ran only where the one that uses them may differ itself, and which one that is.
    let mut excused: Vec<Vec<u32>> = vec![vec![]; open.len()];
    let mut judges: Vec<String> = vec![String::new(); open.len()];
    let mut by: Vec<Vec<String>> = vec![vec![]; open.len()];
    let mut free: Vec<Vec<String>> = vec![vec![]; open.len()];
    let mut bad: Vec<Option<(String, J)>> = vec![None; open.len()];
    // Lines that ran where the old version did not finish.
    let mut alone: Vec<u32> = vec![];
    // The nearest first: they run more of it.
    let mut users: Vec<usize> = vec![];
    for u in ids.iter().flat_map(|&f| callers(p, f)) {
        if !users.contains(&u) && !ids.contains(&u) && !new.in_std(u) {
            users.push(u);
        }
    }
    for u in users {
        let name = &p.fns[u].name;
        let reach = p.reach(u);
        let mine: Vec<usize> = (0..open.len()).filter(|&i| !(left[i].is_empty() && excused[i].is_empty()) && reach.contains(&ids[i])).collect();
        let Some(was) = base.prog.find(name).filter(|_| !mine.is_empty()) else { continue };
        let loose = |e: &Edit| matches!(e.claim.as_str(), "change" | "fix") && !open.iter().any(|x| x.name == e.name);
        let own = edits.iter().find(|e| e.name == *name);
        if own.is_some_and(|e| loose(e) && e.scope.is_none()) {
            mine.iter().for_each(|&i| free[i].push(name.clone()));
            continue;
        }
        if !comparable(&base.prog, was, p, u) && !Bridge::new(&base.prog, was, p, u).wider() {
            continue;
        }
        let limited = own.and_then(|e| with_scope(new, &as_fn(new, name)?, e.scope.as_ref()?).ok());
        if let Some(l) = &limited {
            hand_on(&new.prog, &l.prog);
        }
        let q = &limited.as_ref().unwrap_or(new).prog;
        let mut edited = Edited::default();
        for &i in &mine {
            edited.lines.extend(left[i].iter().chain(&excused[i]));
            edited.dead.lines.extend(&open[i].edited.dead.lines);
            edited.dead.ways.extend(&open[i].edited.dead.ways);
        }
        let claim = own.map_or("", |e| e.claim.as_str());
        let how = How {
            mode: if claim == "extend" { Mode::Extend } else { Mode::Strict },
            tol: o.tol,
            effort: o.effort,
            growth: false,
            stop: true,
            kinds: false,
            free: matches!(claim, "same" | "faster"),
            keep: false,
            part: false,
            scope: limited.as_ref().and_then(|l| l.prog.find(SCOPE)),
            edited: (Edited::default(), edited),
        };
        let c = compare(&base.prog, was, q, q.find(name).unwrap(), how);
        if let Some(d) = &c.differs {
            // Another edit below it may be allowed to show.
            if !o.forbids(name) || reach.iter().any(|&i| edits.iter().any(|e| loose(e) && e.name == p.fns[i].name)) {
                mine.iter().for_each(|&i| free[i].push(name.clone()));
                continue;
            }
            for &i in &mine {
                bad[i] = Some((format!("`{}`, which uses it, behaves differently", name), case_json(d)));
            }
            break;
        }
        alone.extend(&c.alone);
        for i in mine {
            let n = left[i].len() + excused[i].len();
            excused[i].retain(|l| c.untested.1.contains(l) || c.excused.contains(l));
            excused[i].extend(left[i].iter().filter(|l| c.excused.contains(l)));
            let had = left[i].len();
            left[i].retain(|l| c.untested.1.contains(l));
            if left[i].len() < had || left[i].len() + excused[i].len() < n {
                by[i].push(format!("`{}`", name));
            }
            if !c.excused.is_empty() {
                judges[i] = format!("`{}`", name);
            }
        }
    }
    let line = |l: &u32| {
        let (file, line) = ((l >> LINE_BITS) as usize, (l & ((1 << LINE_BITS) - 1)) as usize);
        format!("`{}`", new.src.files[file].text.lines().nth(line - 1).unwrap_or("").trim())
    };
    let verdict = |i: usize| {
        if let Some((why, case)) = &bad[i] {
            return Err((why.clone(), Some(case.clone())));
        }
        if by[i].is_empty() {
            let why = match free[i].last() {
                Some(n) => format!("`{0}`, which uses it, may differ itself, so it proves nothing. Say when: `@change {0} HASH where COND`", n),
                None => "nothing that uses it can be compared either".into(),
            };
            return Err((why, None));
        }
        if !left[i].is_empty() && !o.untested {
            let l: Vec<String> = left[i].iter().take(4).map(line).collect();
            let slow = if left[i].iter().any(|l| alone.contains(l)) { " and let the old version finish" } else { "" };
            return Err((format!("no input of {}, which uses it, ran {}{}. If that is right as it is, pass --untested", by[i].join(", "), l.join(", "), slow), None));
        }
        let sure: Vec<&u32> = open[i].edited.lines.iter().filter(|l| !excused[i].contains(l) && !left[i].contains(l)).collect();
        let l: Vec<String> = excused[i].iter().filter(|l| line(l).len() > 3).map(line).collect();
        Ok(match (sure.is_empty(), l.len()) {
            (true, _) => format!("nothing: {} ran it only where its own `where` holds. Test it yourself", judges[i]),
            (_, 0) => by[i].join(", "),
            (_, n) => format!("{}, but {}{} ran only where its own `where` holds. Test that yourself", by[i].join(", "), l[..n.min(2)].join(", "), if n > 2 { format!(" and {} more line{}", n - 2, if n > 3 { "s" } else { "" }) } else { String::new() }),
        })
    };
    (0..open.len()).map(verdict).collect()
}

/// Functions that the patch does not mention.
#[derive(Default)]
struct Others {
    /// Those that behave differently now.
    changed: Vec<J>,
    /// Those among them that no edited function explains, where that is forbidden.
    strays: Vec<J>,
    blind: Vec<(String, J)>,
}

fn others(base: &Loaded, new: &Loaded, edits: &[Edit], open: &[Open], o: &Opts) -> Others {
    let mut out = Others::default();
    let quiet = |e: &Edit| matches!(e.claim.as_str(), "same" | "faster" | "new" | "delete");
    if !base.ok() || edits.iter().all(quiet) {
        return out;
    }
    let edited = |n: &str| edits.iter().any(|e| e.name == n);
    for (k, f) in base.prog.fns.iter().enumerate() {
        if edited(&f.name) {
            continue;
        }
        let Some(m) = new.prog.find(&f.name) else { continue };
        if f.deep == new.prog.fns[m].deep {
            continue;
        }
        if !comparable(&base.prog, k, &new.prog, m) {
            if let Some(why) = Bridge::new(&base.prog, k, &new.prog, m).blind {
                out.blind.push((f.name.clone(), why.into()));
                continue;
            }
        }
        let how = How { mode: Mode::Strict, tol: o.tol, effort: 1, growth: false, stop: true, edited: Default::default(), free: false, keep: false, part: true, scope: None, kinds: false };
        let c = compare(&base.prog, k, &new.prog, m, how);
        if !c.lost.is_empty() || c.long > c.cases {
            out.blind.push((f.name.clone(), in_part(&c).into()));
        }
        if let Some(d) = c.differs {
            let d = case_json(&d);
            // What had to be judged by others is no excuse for them.
            let known = |i: usize| edits.iter().any(|e| !quiet(e) && e.name == new.prog.fns[i].name && !open.iter().any(|x| x.name == e.name));
            if o.forbids(&f.name) && !new.prog.reach(m).into_iter().any(known) {
                out.strays.push(d.clone());
            }
            out.changed.push(d);
        }
        if out.changed.len() == 8 {
            break;
        }
    }
    out
}

/// Compare two versions of a program, definition by definition.
pub fn diff(a: &Loaded, b: &Loaded, o: &Opts) -> (J, bool) {
    acquaint(&a.prog, &b.prog);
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
        let bridge = (!comparable(&a.prog, fi, &b.prog, gi)).then(|| Bridge::new(&a.prog, fi, &b.prog, gi));
        let sigs = |j: &mut J| {
            let (x, y) = (a.prog.sig(&a.prog.fns[fi]), b.prog.sig(&b.prog.fns[gi]));
            if x != y {
                j.push("old", x.into());
                j.push("new", y.into());
            }
        };
        if let Some(why) = bridge.as_ref().and_then(|b| b.blind.clone()) {
            j = entry("signature_changed");
            sigs(&mut j);
            j.push("not_compared", why.into());
            clean = false;
        } else {
            clean &= bridge.is_none();
            let (versions, edited) = touched(a, f, b, g);
            let how = How { mode: Mode::Strict, tol: o.tol, effort: o.effort, growth: false, stop: false, edited, free: false, keep: false, part: true, scope: None, kinds: false };
            let c = compare(&a.prog, fi, &b.prog, gi, how);
            match &c.differs {
                Some(d) => {
                    j = entry("behaviour_changed");
                    sigs(&mut j);
                    j.push("example", case_json(d));
                    j.push("changed_cases", format!("{}/{}", c.differing, c.cases).into());
                    clean = false;
                }
                None => {
                    if text_same && c.lost.is_empty() && c.long <= c.cases {
                        unchanged += 1;
                        continue;
                    }
                    j = entry(if c.cases == 0 { "not_compared" } else { "same_behaviour" });
                    clean &= c.cases > 0;
                    sigs(&mut j);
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
