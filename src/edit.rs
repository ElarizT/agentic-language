//! `show`, `edit`, `diff FILE` and `accept`: change lines by their address, and look at what the
//! program does differently since the base. A difference never blocks an edit. `patch` does.
use crate::ast::Item;
use crate::claims::{edited_code, homes, supply, touched, Edit};
use crate::diag::{Diag, Span};
use crate::hir::{Prog, LINE_BITS};
use crate::json::J;
use crate::parser::parse;
use crate::project::{analyze, is_std, Loaded};
use crate::verify::{alike, acquaint, compare, run_examples, Checked, Comparison, Edited, How, Mode};
use std::collections::BTreeMap;

/// Definitions by name, as they were last shown. Addresses mean these lines.
pub type Seen = BTreeMap<String, String>;

pub fn seen_from(j: Option<J>) -> Seen {
    let text = |j: &J| j.bytes().map(|b| String::from_utf8_lossy(b).into_owned());
    match j {
        Some(J::O(kv)) => kv.into_iter().filter_map(|(k, v)| Some((k, text(&v)?))).collect(),
        _ => Seen::new(),
    }
}

pub fn seen_json(s: &Seen) -> J {
    J::O(s.iter().map(|(k, v)| (k.clone(), v.clone().into())).collect())
}

/// Every definition of the program itself, whether or not it parses, in the order of the files.
fn all(l: &Loaded) -> Vec<(String, Span)> {
    let own = |s: &Span| !is_std(&l.src.files[s.file as usize].path);
    let good = l.items.iter().map(|(i, _)| (i.name().to_string(), i.span()));
    let mut v: Vec<(String, Span)> = good.chain(l.broken.iter().cloned()).filter(|x| own(&x.1)).collect();
    v.sort_by_key(|x| (x.1.file, x.1.lo));
    v
}

fn numbered(text: &str, from: usize, to: usize) -> String {
    text.lines().enumerate().skip(from).take(to.saturating_sub(from)).map(|(i, l)| format!("{:<3}{}\n", i + 1, l)).collect()
}

/// The source with the number of each line inside its definition.
pub fn show(l: &Loaded, names: &[String], all_files: bool, seen: &mut Seen) -> Result<String, String> {
    let defs = all(l);
    for n in names {
        if !defs.iter().any(|d| d.0 == *n) {
            return Err(format!("there is no `{}`; there are {}", n, defs.iter().map(|d| d.0.as_str()).collect::<Vec<_>>().join(", ")));
        }
    }
    let mut o = String::new();
    let mut skipped: Vec<&str> = vec![];
    for (i, f) in l.src.files.iter().enumerate().filter(|f| !is_std(&f.1.path)) {
        let here: Vec<_> = defs.iter().filter(|d| d.1.file as usize == i && (names.is_empty() || names.contains(&d.0))).collect();
        if here.is_empty() && !names.is_empty() {
            continue;
        }
        if names.is_empty() && !all_files && !here.is_empty() && here.iter().all(|(n, s)| seen.get(n).map(String::as_str) == Some(l.src.text(*s))) {
            skipped.push(&f.path);
            continue;
        }
        o += &format!("== {}\n", f.path);
        let mut at = 0;
        for (n, s) in here {
            // What is between definitions: comments and `use`.
            if names.is_empty() {
                let between = f.text[at..(s.lo as usize).max(at)].trim_matches('\n');
                if !between.trim().is_empty() {
                    o += &between.lines().map(|l| if l.is_empty() { "\n".into() } else { format!("   {}\n", l) }).collect::<String>();
                }
            }
            let text = l.src.text(*s);
            o += &numbered(text, 0, usize::MAX);
            seen.insert(n.clone(), text.into());
            at = s.hi as usize;
        }
        if names.is_empty() && !f.text[at..].trim().is_empty() {
            o += &f.text[at..].trim_matches('\n').lines().map(|l| format!("   {}\n", l)).collect::<String>();
        }
    }
    if !skipped.is_empty() {
        o += &format!("already shown unchanged: {} (pass --all or a definition name to print again)\n", skipped.join(", "));
    }
    Ok(o)
}

#[derive(Debug, PartialEq)]
enum Change {
    /// Lines `from..=to` become this. Nothing: they go.
    Lines { name: String, from: usize, to: usize, text: Vec<String> },
    After { name: String, line: usize, text: Vec<String> },
    Def { name: String, text: String },
    Delete(String),
}

/// `take.3: code`, `take.3-5: code`, `take.3+ code`.
fn address(l: &str) -> Option<(&str, usize, Option<usize>, bool, &str)> {
    let word = |c: char| c.is_alphanumeric() || c == '_';
    let (name, rest) = l.split_once('.')?;
    if name.is_empty() || !name.chars().all(word) || name.starts_with(|c: char| c.is_ascii_digit()) {
        return None;
    }
    let number = |t: &str| t.find(|c: char| !c.is_ascii_digit()).unwrap_or(t.len());
    let n = number(rest);
    let (from, mut rest) = (rest[..n].parse().ok()?, &rest[n..]);
    let mut to = None;
    if let Some(r) = rest.strip_prefix('-') {
        let n = number(r);
        to = Some(r[..n].parse().ok()?);
        rest = &r[n..];
    }
    let after = rest.starts_with('+');
    if after && to.is_some() {
        return None;
    }
    let rest = rest.strip_prefix(if after { '+' } else { ':' })?;
    // `take.3+: code` is clear enough too.
    let rest = if after { rest.strip_prefix(':').unwrap_or(rest) } else { rest };
    Some((name, from, to, after, rest.strip_prefix(' ').unwrap_or(rest)))
}

const HOW: &str = "write `NAME.3: code` for a new line 3, `NAME.3-5: code` for lines 3 to 5, `NAME.3-5:` alone to remove them, `NAME.3+ code` to add after line 3, `delete NAME`, or a whole definition. More lines of code can follow each";

fn read(text: &str) -> Result<Vec<Change>, String> {
    let mut out: Vec<Change> = vec![];
    // Comments in the first column go with the definition that follows them.
    let mut notes: Vec<String> = vec![];
    let add = |out: &mut Vec<Change>, l: &str| match out.last_mut() {
        Some(Change::Lines { text, .. } | Change::After { text, .. }) => text.push(l.into()),
        Some(Change::Def { text, .. }) => {
            text.push('\n');
            text.push_str(l);
        }
        _ => {}
    };
    for (i, l) in text.lines().enumerate() {
        let mut words = l.split(|c: char| !(c.is_alphanumeric() || c == '_')).filter(|w| !w.is_empty());
        let first = if l.starts_with(|c: char| c.is_alphabetic()) { words.next().unwrap_or("") } else { "" };
        if l.starts_with("//") {
            notes.push(l.into());
            continue;
        }
        let place = address(l);
        let new = match (&place, first) {
            (Some((name, from, to, after, code)), _) => {
                let (name, text) = (name.to_string(), if code.trim().is_empty() { vec![] } else { vec![code.to_string()] });
                if *after {
                    Some(Change::After { name, line: *from, text })
                } else {
                    Some(Change::Lines { name, from: *from, to: to.unwrap_or(*from), text })
                }
            }
            (_, "fn" | "struct" | "enum" | "const") => {
                let mut text = std::mem::take(&mut notes);
                text.push(l.into());
                Some(Change::Def { name: words.next().unwrap_or("").into(), text: text.join("\n") })
            }
            (_, "delete") => Some(Change::Delete(words.next().unwrap_or("").into())),
            _ => None,
        };
        for n in std::mem::take(&mut notes) {
            add(&mut out, &n);
        }
        if let Some(c) = new {
            out.push(c);
        } else if matches!(out.last(), None | Some(Change::Delete(_))) {
            if !l.trim().is_empty() {
                return Err(format!("line {} is `{}`: {}", i + 1, l.trim(), HOW));
            }
        } else {
            add(&mut out, l);
        }
    }
    if out.is_empty() {
        return Err(format!("the edit is empty: {}", HOW));
    }
    for c in &mut out {
        match c {
            Change::Lines { text, .. } | Change::After { text, .. } => {
                while text.last().is_some_and(|l| l.trim().is_empty()) {
                    text.pop();
                }
            }
            Change::Def { text, .. } => text.truncate(text.trim_end().len()),
            Change::Delete(_) => {}
        }
    }
    Ok(out)
}

/// For each line of `a`, the line of `b` that it became, if it is still there.
fn follow(a: &[&str], b: &[&str]) -> Vec<Option<usize>> {
    let mut t = vec![vec![0u32; b.len() + 1]; a.len() + 1];
    for i in (0..a.len()).rev() {
        for j in (0..b.len()).rev() {
            t[i][j] = if a[i].trim() == b[j].trim() { t[i + 1][j + 1] + 1 } else { t[i + 1][j].max(t[i][j + 1]) };
        }
    }
    let (mut i, mut j, mut out) = (0, 0, vec![None; a.len()]);
    while i < a.len() && j < b.len() {
        if a[i].trim() == b[j].trim() {
            out[i] = Some(j);
            (i, j) = (i + 1, j + 1);
        } else if t[i + 1][j] >= t[i][j + 1] {
            i += 1;
        } else {
            j += 1;
        }
    }
    out
}

fn indent(l: &str) -> &str {
    &l[..l.len() - l.trim_start().len()]
}

pub struct Edits {
    pub new: Loaded,
    /// What the agent should know about its edit, besides errors.
    pub notes: Vec<String>,
}

/// Applies edits. `Err`: nothing was changed, and why.
pub fn edit(base: &Loaded, home: usize, text: &str, seen: &mut Seen) -> Result<Edits, String> {
    let changes = read(text)?;
    let mut lines: BTreeMap<String, Vec<(usize, usize, Vec<String>)>> = BTreeMap::new();
    let mut cuts: Vec<(Span, String)> = vec![];
    let mut added = vec![];
    let mut whole: Vec<String> = vec![];
    for c in changes {
        let name = match &c {
            Change::Lines { name, .. } | Change::After { name, .. } | Change::Def { name, .. } | Change::Delete(name) => name.clone(),
        };
        let at = base.span(&name);
        if at.is_some_and(|s| is_std(&base.src.files[s.file as usize].path)) {
            return Err(format!("`{}` belongs to the standard library", name));
        }
        match (c, at) {
            (Change::Def { text, .. }, at) => {
                if whole.contains(&name) {
                    return Err(format!("`{}` is there twice", name));
                }
                whole.push(name.clone());
                match at {
                    Some(s) => cuts.push((s, text)),
                    None => added.push(Edit { claim: "new".into(), name, hash: None, scope: None, body: text }),
                }
            }
            (_, None) => return Err(format!("there is no `{}`; there are {}", name, all(base).iter().map(|d| d.0.as_str()).collect::<Vec<_>>().join(", "))),
            (Change::Delete(_), Some(s)) => {
                whole.push(name);
                cuts.push((s, String::new()));
            }
            (c, Some(s)) => {
                let now = base.src.text(s);
                let Some(was) = seen.get(&name).cloned() else {
                    seen.insert(name.clone(), now.into());
                    return Err(format!("you haven't seen the line numbers of `{}` yet. Here they are; send the edit again if they are what you meant\n{}", name, numbered(now, 0, usize::MAX)));
                };
                let (a, b): (Vec<&str>, Vec<&str>) = (was.lines().collect(), now.lines().collect());
                let to = follow(&a, &b);
                let (from, upto, text, after) = match c {
                    Change::Lines { from, to, text, .. } => (from, to, text, false),
                    Change::After { line, text, .. } => (line, line, text, true),
                    _ => unreachable!(),
                };
                if from == 0 || upto < from || upto > a.len() {
                    return Err(format!("`{}` has lines 1 to {}, not {}", name, a.len(), if from == upto { from.to_string() } else { format!("{}-{}", from, upto) }));
                }
                let place: Option<Vec<usize>> = to[from - 1..upto].iter().copied().collect();
                let Some(place) = place.filter(|p| p.windows(2).all(|w| w[1] == w[0] + 1)) else {
                    seen.insert(name.clone(), now.into());
                    return Err(format!("`{}` has changed since you saw it. This is what it is now\n{}", name, numbered(now, 0, usize::MAX)));
                };
                let (lo, hi) = (place[0], place[place.len() - 1] + 1);
                let mut text = text;
                // The first line can come without its indentation.
                if text.first().is_some_and(|l| indent(l).is_empty()) {
                    let like = if after && b[lo].trim_end().ends_with('{') { format!("{}  ", indent(b[lo])) } else { indent(b[lo]).to_string() };
                    // If others have none either, they all move.
                    let all = text[1..].iter().any(|l| !l.is_empty() && indent(l).is_empty());
                    for (_, l) in text.iter_mut().enumerate().filter(|(i, l)| *i == 0 || all && !l.is_empty()) {
                        l.insert_str(0, &like);
                    }
                }
                lines.entry(name).or_default().push(if after { (hi, hi, text) } else { (lo, hi, text) });
            }
        }
    }
    let mut notes = vec![];
    for (name, mut v) in lines {
        if whole.contains(&name) {
            return Err(format!("`{}` is edited by line and also as a whole", name));
        }
        let s = base.span(&name).unwrap();
        let mut now: Vec<String> = base.src.text(s).lines().map(String::from).collect();
        // Additions at one place keep their order.
        v.sort_by_key(|x| (x.0, x.1));
        if v.windows(2).any(|w| w[1].0 < w[0].1) {
            return Err(format!("two edits of `{}` touch the same line", name));
        }
        for (lo, hi, text) in v.into_iter().rev() {
            now.splice(lo..hi, text);
        }
        cuts.push((s, now.join("\n")));
    }
    let mut src = base.src.clone();
    cuts.sort_by_key(|c| std::cmp::Reverse((c.0.file, c.0.lo)));
    for (s, new) in &cuts {
        let t = &mut src.files[s.file as usize].text;
        let mut hi = s.hi as usize;
        if new.is_empty() {
            hi += t[hi..].len() - t[hi..].trim_start_matches('\n').len();
        }
        // A definition may come with comments; those that were there stay unless it does.
        let lo = if new.starts_with("//") { t[..s.lo as usize].trim_end().rfind("\n\n").map_or(0, |i| i + 2) } else { s.lo as usize };
        let lo = if t[lo..s.lo as usize].lines().all(|l| l.starts_with("//") || l.trim().is_empty()) { lo } else { s.lo as usize };
        t.replace_range(lo..hi, new);
    }
    for (e, i) in added.iter().zip(homes(base, &added, home)) {
        let t = &mut src.files[i].text;
        if !t.is_empty() && !t.ends_with('\n') {
            t.push('\n');
        }
        *t += &format!("\n{}\n", e.body);
        if i != home {
            notes.push(format!("`{}` went into {}", e.name, src.files[i].path));
        }
    }
    let mut new = analyze(src);
    // A lost brace can swallow what follows. Then the text can't be addressed any more.
    let gone: Vec<String> = all(base).into_iter().map(|d| d.0).filter(|n| !whole.contains(n) && new.span(n).is_none()).collect();
    let lost: Vec<&str> = gone.iter().map(String::as_str).chain(added.iter().map(|e| e.name.as_str()).filter(|n| new.span(n).is_none())).collect();
    if !lost.is_empty() {
        let texts = cuts.iter().map(|c| &c.1).chain(added.iter().map(|e| &e.body));
        let bad = texts.filter(|t| !t.is_empty()).find_map(|t| {
            let (_, ds) = parse(t, 0);
            let d = ds.last()?;
            let line = t[..(d.span.lo as usize).min(t.len())].matches('\n').count();
            Some(format!("\n{}\n   ^ line {} of this: {}", numbered(t, 0, usize::MAX).trim_end(), line + 1, d.msg))
        });
        return Err(format!("the braces don't match, so {} would be lost{}", lost.join(", "), bad.unwrap_or_default()));
    }
    for _ in 0..12 {
        if new.ok() {
            break;
        }
        let ds: Vec<Diag> = new.diags.iter().filter(|d| !d.fix.is_empty() && !is_std(&new.src.files[d.span.file as usize].path)).cloned().collect();
        let told: Vec<String> = ds.iter().map(|d| format!("repaired {}: {}", place(&new, d.span), d.msg)).collect();
        if crate::diag::apply_fixes(&mut new.src, &ds) == 0 {
            break;
        }
        notes.extend(told);
        new = analyze(new.src);
    }
    if new.ok() {
        let (n, k) = supply(new, base);
        new = n;
        if k > 0 {
            notes.push(format!("added {} `use`", k));
        }
    }
    notes.dedup();
    if !new.ok() {
        let repaired = notes.iter().filter(|n| n.starts_with("repaired ")).count();
        if repaired > 1 {
            notes.retain(|n| !n.starts_with("repaired "));
            notes.insert(0, format!("repaired {} lines", repaired));
        }
    }
    if notes.len() > 8 {
        let more = notes.len() - 8;
        notes.truncate(8);
        notes.push(format!("... and {} more like these", more));
    }
    // Where numbers have moved, show them once the program compiles: nobody should have to count.
    for (name, s) in all(&new) {
        let now = new.src.text(s);
        let Some(was) = base.span(&name).map(|s| base.src.text(s)) else {
            seen.insert(name, now.into());
            continue;
        };
        if was == now {
            continue;
        }
        let (a, b): (Vec<&str>, Vec<&str>) = (was.lines().collect(), now.lines().collect());
        if new.ok() && !whole.contains(&name) && a.len() != b.len() {
            let same = a.iter().zip(&b).take_while(|(x, y)| x == y).count();
            let tail = a[same..].iter().rev().zip(b[same..].iter().rev()).take_while(|(x, y)| x == y).count();
            let (lo, hi) = if b.len() <= 16 { (0, b.len()) } else { (same.saturating_sub(1), (b.len() - tail + 1).min(b.len())) };
            let mut t = format!("`{}` now:\n{}", name, numbered(now, lo, hi));
            if hi < b.len() {
                t += &format!("   (old line {} is now {}, and so on)\n", a.len() - tail + 1, b.len() - tail + 1);
            }
            notes.push(t.trim_end().into());
        }
        seen.insert(name, now.into());
    }
    for n in &whole {
        if new.span(n).is_none() {
            seen.remove(n);
        }
    }
    Ok(Edits { new, notes })
}

/// `take.3`, or `file:line` outside of a definition.
fn place(l: &Loaded, s: Span) -> String {
    match all(l).iter().rev().find(|d| d.1.file == s.file && d.1.lo <= s.lo && s.lo <= d.1.hi) {
        Some((n, d)) => format!("{}.{}", n, l.src.line_col(s.file, s.lo).0 - l.src.line_col(d.file, d.lo).0 + 1),
        None => l.src.at(s),
    }
}

/// The same for a line number of the compiled program.
fn spot(l: &Loaded, line: u32) -> String {
    let (file, n) = (line >> LINE_BITS, (line & ((1 << LINE_BITS) - 1)) as usize);
    let first = |s: &Span| l.src.line_col(s.file, s.lo).0;
    match all(l).iter().rev().find(|d| d.1.file == file && first(&d.1) <= n) {
        Some((name, d)) => format!("{}.{}", name, n + 1 - first(d)),
        None => l.prog.at(line),
    }
}

/// `take.3-5, done.2`
fn ranges(l: &Loaded, lines: &[u32]) -> Vec<String> {
    let mut lines = lines.to_vec();
    lines.sort();
    lines.dedup();
    let mut out: Vec<(String, String, String)> = vec![];
    for s in lines.iter().map(|&x| spot(l, x)) {
        let (name, n) = s.rsplit_once('.').unwrap_or((&s, ""));
        match out.last_mut() {
            Some(o) if o.0 == name && o.2.parse::<u32>().is_ok_and(|p| n.parse() == Ok(p + 1)) => o.2 = n.into(),
            _ => out.push((name.into(), n.into(), n.into())),
        }
    }
    out.into_iter().map(|(f, a, b)| if a == b { format!("{}.{}", f, a) } else { format!("{}.{}-{}", f, a, b) }).collect()
}

pub fn errors(l: &Loaded) -> String {
    const MAX_LINES: usize = 8;
    let mut o = String::from("does NOT compile yet:\n");
    let mut seen_hints: Vec<&str> = vec![];
    let mut groups: Vec<(String, Vec<&str>, Vec<String>)> = vec![];
    let mut shown = 0usize;
    let mut rest_defs: Vec<String> = vec![];
    for d in &l.diags {
        let at = place(l, d.span);
        let idx = groups.iter().position(|g| g.0 == at);
        if idx.is_none() && groups.len() >= MAX_LINES {
            if let Some((def, _)) = at.split_once('.') {
                if !rest_defs.iter().any(|x| x == def) {
                    rest_defs.push(def.into());
                }
            }
            continue;
        }
        shown += 1;
        let g = match idx {
            Some(i) => &mut groups[i],
            None => {
                groups.push((at, vec![], vec![]));
                groups.last_mut().unwrap()
            }
        };
        if g.1.contains(&d.msg.as_str()) {
            continue;
        }
        g.1.push(&d.msg);
        let (body, inline) = match d.msg.rsplit_once(" (fields: ") {
            Some((head, tail)) if tail.ends_with(')') => (head, Some(&d.msg[head.len() + 2..d.msg.len() - 1])),
            _ => (d.msg.as_str(), None),
        };
        let inline_str = match inline {
            Some(h) if !seen_hints.contains(&h) => {
                seen_hints.push(h);
                format!(" ({})", h)
            }
            _ => String::new(),
        };
        let hint = match d.hint.as_deref() {
            Some(h) if !seen_hints.contains(&h) => {
                seen_hints.push(h);
                format!(" ({})", h)
            }
            _ => String::new(),
        };
        g.2.push(format!("{}{}{}", body, inline_str, hint));
    }
    for (at, _, msgs) in groups {
        o += &format!("{}: {}\n", at, msgs.join("; "));
    }
    let more = l.diags.len() - shown;
    if more > 0 {
        let where_in = if rest_defs.is_empty() {
            String::new()
        } else {
            let shown_defs = rest_defs.iter().take(6).cloned().collect::<Vec<_>>().join(", ");
            let extra = if rest_defs.len() > 6 { ", ..." } else { "" };
            format!(" (in {}{})", shown_defs, extra)
        };
        o += &format!("... and {} more error{}{}\n", more, if more == 1 { "" } else { "s" }, where_in);
    }
    o
}

fn clip(t: &str, most: usize) -> String {
    let t = t.replace('\n', "\\n");
    if t.chars().count() <= most {
        return t;
    }
    format!("{} ...", t.chars().take(most).collect::<String>())
}

/// Do all examples hold?
fn examples(l: &Loaded) -> (usize, Vec<String>) {
    let mut c = Checked { failures: vec![], gaps: vec![], warnings: vec![], cases: 0, examples: 0 };
    for f in (0..l.prog.fns.len()).filter(|&f| !l.in_std(f)) {
        run_examples(&l.prog, f, &mut c);
    }
    let text = |j: &J, k: &str| j.get(k).and_then(|x| x.bytes()).map_or(String::new(), |b| String::from_utf8_lossy(b).into_owned());
    (c.examples, c.failures.iter().map(|j| format!("example of {} FAILS: ex {}\n    {}", text(j, "fn"), clip(&text(j, "ex"), 200), clip(&addressed(l, &text(j, "msg")), 300))).collect())
}

/// `traps at jobs.oopsie:40:` becomes `traps at expire.6:`.
fn addressed(l: &Loaded, msg: &str) -> String {
    let Some((a, rest)) = msg.split_once("traps at ") else { return msg.into() };
    for (i, f) in l.src.files.iter().enumerate() {
        let Some(r) = rest.strip_prefix(f.path.as_str()).and_then(|r| r.strip_prefix(':')) else { continue };
        let n = r.find(|c: char| !c.is_ascii_digit()).unwrap_or(r.len());
        if let Ok(line) = r[..n].parse::<u32>() {
            return format!("{}traps at {}{}", a, spot(l, (i as u32) << LINE_BITS | line), &r[n..]);
        }
    }
    msg.into()
}

/// Has anything that this function does been touched?
fn moved(a: &Prog, b: &Prog, f: usize) -> Option<usize> {
    let g = b.find(&a.fns[f].name)?;
    (a.fns[f].deep != b.fns[g].deep).then_some(g)
}

/// What was already said about the program is not said again: only how often it was.
fn told(b: &Loaded, l: &Loaded, name: &str, c: &Comparison, known: &mut Vec<String>) -> String {
    let mut o = String::new();
    let all = c.cases;
    if c.kinds.is_empty() {
        o += &format!("{}: no difference to the base on {} inputs{}\n", name, all, if c.long > 0 { format!(" ({} more were too slow in the base to compare)", c.long) } else { String::new() });
        return o;
    }
    let mut ks: Vec<_> = c.kinds.iter().collect();
    let before = std::mem::take(known);
    known.extend(ks.iter().flat_map(|k| k.keys.clone()));
    ks.retain(|k| k.trap.is_some() || !alike(&k.keys, &before));
    let old = c.kinds.len() - ks.len();
    if ks.is_empty() {
        o += &format!("{}: no new difference to the base; {} that you have seen before\n", name, old);
        return o;
    }
    ks.sort_by_key(|k| (k.trap.is_none(), k.call.is_empty(), std::cmp::Reverse(k.cases)));
    o += &format!("{}: {} of {} inputs give something else than the base, in {}{} way{}{}. Is each of them wanted?\n", name, c.differing, all, ks.len(), if old > 0 { " new" } else { "" }, if ks.len() == 1 { "" } else { "s" }, if old > 0 { format!(" (and {} that you have seen before)", old) } else { String::new() });
    let mut left = 0;
    for (i, k) in ks.iter().enumerate() {
        if i >= 8 || k.call.is_empty() {
            left += k.cases;
            continue;
        }
        let input = k.call.strip_prefix("main() with ").unwrap_or(&k.call);
        let crash = |l: &Loaded, at: Option<u32>, t: &str| match (at, t.strip_prefix("CRASHES at ").and_then(|t| t.split_once(": "))) {
            (Some(at), Some((_, msg))) => format!("CRASHES at {}: {}", spot(l, at), msg),
            _ => t.to_string(),
        };
        let (old, new) = (crash(b, k.trapped, &k.old), crash(l, k.trap, &k.new));
        o += &format!("{}. {}x {}\n   base: {}\n   now:  {}\n", i + 1, k.cases, clip(input, 240), clip(&old, 160), clip(&new, 160));
    }
    if left > 0 {
        o += &format!("   and {} input{} with other differences\n", left, if left == 1 { "" } else { "s" });
    }
    o
}

pub struct Report {
    pub text: String,
    /// Nothing differs, as far as was seen.
    pub same: bool,
    /// An example fails.
    pub broken: bool,
}

/// What the program does differently since the base. Compared is `main`, on whole runs of the
/// program: no state that it can't get into. Without `main`, each function that nothing else calls.
pub fn report(base: &Loaded, new: &Loaded, effort: usize, known: &mut Vec<String>) -> Report {
    acquaint(&base.prog, &new.prog);
    let (n, bad) = examples(new);
    let mut o = String::new();
    for b in bad.iter().take(6) {
        o += &format!("{}\n", b);
    }
    if bad.is_empty() && n > 0 {
        o += &if n == 1 { "compiles, the example holds\n".to_string() } else { format!("compiles, all {} examples hold\n", n) };
    } else if bad.is_empty() {
        o += "compiles\n";
    }
    let (p, q) = (&base.prog, &new.prog);
    // Everything that was edited, whatever function it is in.
    let mut edited = (Edited::default(), Edited::default());
    for (it, _) in new.items.iter() {
        let Item::Fn(g) = it else { continue };
        if is_std(&new.src.files[g.span.file as usize].path) {
            continue;
        }
        match base.item(&g.name) {
            Some(Item::Fn(f)) if base.src.text(f.span) == new.src.text(g.span) => {}
            Some(Item::Fn(f)) => {
                let (_, (x, y)) = touched(base, f, new, g);
                edited.0.lines.extend(x.lines);
                edited.1.lines.extend(y.lines);
                edited.1.ways.extend(y.ways);
                edited.1.dead.lines.extend(y.dead.lines);
                edited.1.dead.ways.extend(y.dead.ways);
            }
            _ => edited.1.lines.extend(edited_code(&new.src, g)),
        }
    }
    // Helpers of examples are fine; so is what an example shows.
    let named = |n: &str| q.fns.iter().any(|h| h.calls.iter().any(|&c| q.fns[c].name == n));
    let idle: Vec<String> = q.fns.iter().filter(|h| h.name != "main" && p.find(&h.name).is_none() && h.ex.is_empty() && !named(&h.name)).map(|h| format!("`{}`", h.name)).collect();
    let in_examples = |n: &String| new.items.iter().any(|(i, _)| matches!(i, Item::Fn(f) if f.ex.iter().any(|x| new.src.text(x.span).contains(n.trim_matches('`')))));
    let idle: Vec<String> = idle.into_iter().filter(|n| !in_examples(n)).collect();
    if !idle.is_empty() {
        o += &format!("nothing calls {}\n", idle.join(", "));
    }
    let changed: Vec<(usize, usize)> = (0..p.fns.len()).filter(|&f| !base.in_std(f)).filter_map(|f| Some((f, moved(p, q, f)?))).collect();
    let main = changed.iter().copied().find(|x| p.fns[x.0].name == "main");
    let called = |f: usize| changed.iter().any(|x| x.0 != f && p.fns[x.0].calls.contains(&f));
    let roots: Vec<(usize, usize)> = if p.find("main").is_some() { main.into_iter().collect() } else { changed.iter().copied().filter(|x| !called(x.0)).take(6).collect() };
    let mut same = bad.is_empty();
    if roots.is_empty() {
        o += if changed.is_empty() { "nothing that the base has was touched\n" } else { "`main` does the same as in the base\n" };
        return Report { text: o, same, broken: !bad.is_empty() };
    }
    let single = roots.len() == 1;
    let mut now = vec![];
    for (f, g) in roots {
        let bridge = (!crate::verify::comparable(p, f, q, g)).then(|| crate::adapt::Bridge::new(p, f, q, g));
        if let Some(why) = bridge.and_then(|b| b.blind) {
            o += &format!("{}: can't be compared, {}\n", p.fns[f].name, why);
            same = false;
            continue;
        }
        let mut edited = if single { edited.clone() } else { Default::default() };
        // What this function never uses can't run here.
        let used = q.reach(g);
        let owner = |l: u32| (0..q.fns.len()).filter(|&i| q.fns[i].line >> LINE_BITS == l >> LINE_BITS && q.fns[i].line <= l).max_by_key(|&i| q.fns[i].line);
        edited.1.lines.retain(|&l| owner(l).is_some_and(|i| used.contains(&i)));
        let how = How { mode: Mode::Strict, tol: 0.0, effort, growth: false, stop: false, free: false, keep: false, part: true, scope: None, kinds: true, edited };
        let c = compare(p, f, q, g, how);
        same &= c.kinds.is_empty();
        let mut mine = known.clone();
        o += &told(base, new, &p.fns[f].name, &c, &mut mine);
        now.extend(mine);
        if single && !c.untested.1.is_empty() {
            let (mut at, n) = (ranges(new, &c.untested.1), c.untested.1.len());
            let more = at.len().saturating_sub(8);
            at.truncate(8);
            o += &format!("no input reached {}{}: test {} yourself, with an `ex` or an input file tests/NAME.in\n", at.join(", "), if more > 0 { format!(" and {} more places", more) } else { String::new() }, if n == 1 { "it" } else { "them" });
        }
    }
    *known = now;
    Report { text: o, same, broken: !bad.is_empty() }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn lines(name: &str, from: usize, to: usize, text: &[&str]) -> Change {
        Change::Lines { name: name.into(), from, to, text: text.iter().map(|s| s.to_string()).collect() }
    }

    #[test]
    fn reads_edits() {
        let t = "take.3: x = 1\ntake.5-6:\ntake.7+ if a {\n    b.c = 2\n  }\n\n// says so\nfn f() {\n}\ndelete old\n";
        let after = Change::After { name: "take".into(), line: 7, text: vec!["if a {".into(), "    b.c = 2".into(), "  }".into()] };
        let def = Change::Def { name: "f".into(), text: "// says so\nfn f() {\n}".into() };
        assert_eq!(read(t).unwrap(), [lines("take", 3, 3, &["x = 1"]), lines("take", 5, 6, &[]), after, def, Change::Delete("old".into())]);
        assert!(read("x = 1").is_err() && read("").is_err());
    }

    #[test]
    fn follows_lines() {
        assert_eq!(follow(&["a", "b", "c"], &["x", "a", "  b", "d"]), [Some(1), Some(2), None]);
    }
}
