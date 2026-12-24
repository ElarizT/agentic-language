//! The smallest context that is enough to edit one definition. It can be small because
//! a signature with its contracts and effects says everything a caller may rely on.
use crate::ast::{Item, TypeExpr};
use crate::claims::callers;
use crate::lexer::{hash_text, lex, Tok};
use crate::project::{is_std, Loaded};

pub fn list(l: &Loaded) -> String {
    let mut o = String::new();
    for (it, file) in &l.items {
        let path = &l.src.files[*file as usize].path;
        if is_std(path) {
            continue;
        }
        let t = l.src.text(it.span());
        let sig = match it {
            Item::Fn(f) => l.prog.find(&f.name).map_or(f.name.clone(), |i| l.prog.sig(&l.prog.fns[i])),
            _ => t.split_whitespace().collect::<Vec<_>>().join(" "),
        };
        o += &format!("{} {}\n", hash_text(t), sig);
    }
    for (n, s) in &l.broken {
        o += &format!("{} {} // does not parse\n", hash_text(l.src.text(*s)), n);
    }
    for d in l.diags.iter().take(3) {
        o += &format!("// {} {}: {}\n", d.code, l.src.at(d.span), d.msg);
    }
    o
}

fn type_names(t: &TypeExpr, out: &mut Vec<String>) {
    match t {
        TypeExpr::Name(n, _) => out.push(n.clone()),
        TypeExpr::Arr(t) | TypeExpr::Opt(t) => type_names(t, out),
        TypeExpr::Map(k, v) => {
            type_names(k, out);
            type_names(v, out);
        }
    }
}

pub fn context(l: &Loaded, name: &str, tokens: usize) -> Result<String, String> {
    if let (None, Some(s)) = (l.item(name), l.span(name)) {
        let text = l.src.text(s);
        return Ok(format!("// {} {}\n// does not parse; replace it with `@change`\n{}\n", name, hash_text(text), text));
    }
    let it = l.item(name).ok_or(format!("there is no `{}`", name))?;
    let text = l.src.text(it.span());
    let mut must = format!("// {} {}\n{}\n", name, hash_text(text), text);
    // Types and constants mentioned, following types into their fields.
    let mut names: Vec<String> = lex(text, 0, 0, text.len(), &mut vec![])
        .into_iter()
        .filter_map(|t| if let Tok::Id(n) = t.t { Some(n) } else { None })
        .collect();
    let mut types = String::new();
    let mut funcs = vec![];
    let mut seen = vec![name.to_string()];
    let mut i = 0;
    while i < names.len() {
        let n = names[i].clone();
        i += 1;
        // A variant name brings in its enum.
        let n = l
            .items
            .iter()
            .find_map(|(x, _)| match x {
                Item::Enum(e) if e.variants.iter().any(|v| v.0 == n) => Some(e.name.clone()),
                _ => None,
            })
            .unwrap_or(n);
        if seen.contains(&n) {
            continue;
        }
        let Some(x) = l.item(&n) else { continue };
        seen.push(n);
        match x {
            Item::Fn(f) => {
                funcs.push(f);
                f.params.iter().for_each(|p| type_names(&p.ty, &mut names));
                f.ret.iter().for_each(|t| type_names(t, &mut names));
            }
            Item::Struct(s) => {
                types += &format!("{}\n", l.src.text(s.span));
                s.fields.iter().for_each(|f| type_names(&f.1, &mut names));
            }
            Item::Enum(s) => {
                types += &format!("{}\n", l.src.text(s.span));
                s.variants.iter().flat_map(|v| &v.1).for_each(|t| type_names(t, &mut names));
            }
            Item::Const(s) => types += &format!("{}\n", l.src.text(s.span)),
        }
    }
    if !types.is_empty() {
        must += &format!("\n// types\n{}", types);
    }
    // Optional parts, most useful first, until the budget is spent. About 3.5 bytes a token.
    let budget = tokens * 7 / 2;
    let mut left = budget.saturating_sub(must.len());
    let mut dropped = 0;
    let mut section = |title: &str, parts: Vec<String>, o: &mut String| {
        let mut first = true;
        for p in parts {
            if p.len() + 1 > left {
                dropped += 1;
                continue;
            }
            if first {
                *o += &format!("\n// {}\n", title);
                first = false;
            }
            left -= p.len() + 1;
            *o += &p;
            o.push('\n');
        }
    };
    let mut o = must;
    section("calls (bodies are not needed: the contract is all you may rely on)", funcs.iter().map(|f| l.src.text(f.head).to_string()).collect(), &mut o);
    if let Some(f) = l.prog.find(name) {
        let up = callers(&l.prog, f);
        let direct: Vec<usize> = up.iter().copied().filter(|&c| l.prog.fns[c].calls.contains(&f)).collect();
        let mut sites = vec![];
        for &c in &direct {
            let Some(Item::Fn(d)) = l.item(&l.prog.fns[c].name) else { continue };
            let t = l.src.text(d.span);
            let toks = lex(t, 0, 0, t.len(), &mut vec![]);
            let mut last = usize::MAX;
            for w in toks.windows(2) {
                if w[0].t == Tok::Id(name.into()) && w[1].t == Tok::P("(") {
                    let lo = t[..w[0].span.lo as usize].rfind('\n').map_or(0, |i| i + 1);
                    if lo != last {
                        let hi = t[lo..].find('\n').map_or(t.len(), |i| lo + i);
                        sites.push(format!("{}: {}", d.name, t[lo..hi].trim()));
                    }
                    last = lo;
                }
            }
        }
        section("called from", sites, &mut o);
        let far: Vec<String> = up.iter().filter(|c| !direct.contains(c)).map(|&c| l.prog.fns[c].name.clone()).collect();
        if !far.is_empty() {
            section("also reached from", vec![far.join(", ")], &mut o);
        }
    }
    if dropped > 0 {
        o += &format!("\n// {} item(s) left out; raise --tokens\n", dropped);
    }
    Ok(o)
}
