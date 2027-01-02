mod adapt;
mod ast;
mod cgen;
mod check;
mod claims;
mod ctx;
mod diag;
mod edit;
mod flow;
mod guard;
mod par;
mod hir;
mod interp;
mod json;
mod lexer;
mod parser;
mod project;
mod prove;
mod undo;
mod units;
mod value;
mod verify;
mod world;

use diag::{apply_fixes, Sources, SrcFile};
use hir::EFFECTS;
use interp::{Stop, Vm};
use json::{obj, J};
use project::{analyze, analyze_with, is_std, kept, load, programs, recall, remember, Loaded};
use std::io::{Read, Write};

const USAGE: &str = "oopsie: a language for agents. After every edit you see what the program does differently.

  oopsie spec [claims]                     the whole language, for your context window; or how to prove an edit
  oopsie show FILE [NAME...] [--all]       the program with line numbers for `edit` (skips unchanged files already shown)
  oopsie edit FILE                         edits on stdin (`NAME.3: code`, `NAME.3-5:`, `NAME.3+ code`, `delete NAME`,
                                           whole definitions); saves them and shows what changed since the base
  oopsie diff FILE                         all differences to the base, the version before the first edit
  oopsie accept FILE                       the current version becomes the base
  oopsie check FILE [--fix] [--effort N]   types, effects, examples, contracts on generated inputs
  oopsie run FILE [--native] [--allow io,fs] [--session S [--offline] [--fork N]] [-- ARGS]
  oopsie build FILE [-o OUT] [--emit-c]    native executable
  oopsie ls FILE                           every definition: hash and signature
  oopsie ctx FILE NAME [--tokens N]        what you need to edit NAME, and nothing else
  oopsie patch FILE [--forbid-change] [--allow-change F,G] [--deny trust,untested] [--dry] [--untested] [--tol X] [--effort N]
                                           claims and code on stdin; --forbid-change: a `@change` or `@fix` must say
                                           `where` it changes something, except for F and G
  oopsie diff OLD NEW [--strict]           behavioural diff; OLD may be GITREV:path
  oopsie fix FILE                          apply every machine-applicable fix

Exit: 0 ok, 1 check or claim failed, 2 does not compile, 3 reached a hole, 4 bug trapped,
5 program failed, 6 session stopped, 64 bad usage.
";

struct Cli {
    pos: Vec<String>,
    flags: Vec<(String, String)>,
    rest: Vec<String>,
}

const VALUED: &[&str] = &["effort", "allow", "session", "fork", "o", "tokens", "deny", "tol", "allow-change"];
const BARE: &[&str] = &["fix", "native", "offline", "emit-c", "dry", "strict", "untested", "forbid-change", "all"];

impl Cli {
    fn parse(a: Vec<String>) -> Result<Cli, String> {
        let mut c = Cli { pos: vec![], flags: vec![], rest: vec![] };
        let mut it = a.into_iter();
        while let Some(x) = it.next() {
            if x == "--" {
                c.rest.extend(it.by_ref());
                break;
            }
            match x.strip_prefix("--").or(x.strip_prefix('-')) {
                Some(f) if !f.is_empty() => {
                    let (n, v) = match f.split_once('=') {
                        Some((n, v)) => (n.to_string(), Some(v.to_string())),
                        None => (f.to_string(), None),
                    };
                    if VALUED.contains(&n.as_str()) {
                        let v = v.or_else(|| it.next()).ok_or(format!("--{} needs a value", n))?;
                        c.flags.push((n, v));
                    } else if BARE.contains(&n.as_str()) {
                        c.flags.push((n, String::new()));
                    } else {
                        return Err(format!("unknown option {}", x));
                    }
                }
                _ => c.pos.push(x),
            }
        }
        Ok(c)
    }
    fn get(&self, n: &str) -> Option<&str> {
        self.flags.iter().rev().find(|f| f.0 == n).map(|f| f.1.as_str())
    }
    fn has(&self, n: &str) -> bool {
        self.get(n).is_some()
    }
    fn num<T: std::str::FromStr>(&self, n: &str, d: T) -> Result<T, String> {
        self.get(n).map_or(Ok(d), |v| v.parse().map_err(|_| format!("--{} needs a number", n)))
    }
}

fn main() {
    // Deep recursion in the interpreted program is recursion here too.
    let h = std::thread::Builder::new().stack_size(2 << 30).spawn(|| {
        let a: Vec<String> = std::env::args_os().skip(1).map(|a| a.to_string_lossy().into_owned()).collect();
        match run(a) {
            Ok(c) => c,
            Err(e) => {
                println!("{}", obj(vec![("ok", false.into()), ("error", "usage".into()), ("msg", e.into())]).text());
                64
            }
        }
    });
    let code = h.unwrap().join().unwrap_or(70);
    std::process::exit(code);
}

fn say(j: &J) {
    let _ = writeln!(std::io::stdout(), "{}", j.text());
}

const MAX_ERRORS: usize = 12;

fn errors_json(l: &Loaded) -> J {
    // What needs thought comes first; the rest is one command away.
    let mut ds: Vec<&diag::Diag> = l.diags.iter().collect();
    ds.sort_by_key(|d| !d.fix.is_empty());
    let shown: Vec<J> = ds.iter().take(MAX_ERRORS).map(|d| d.json(&l.src)).collect();
    let fixable = l.diags.iter().filter(|d| !d.fix.is_empty()).count();
    let mut j = obj(vec![("ok", false.into()), ("errors", J::A(shown))]);
    if ds.len() > MAX_ERRORS {
        j.push("more", (ds.len() - MAX_ERRORS).into());
    }
    if fixable > 0 {
        j.push("fixable", format!("{}/{}: run `oopsie fix`", fixable, l.diags.len()).into());
    }
    j
}

/// Apply fixes until none are left. Returns the number applied.
fn autofix(mut l: Loaded) -> (Loaded, usize) {
    let mut total = 0;
    for _ in 0..12 {
        // Fixing one mistake can reveal another; never touch the standard library.
        let ds: Vec<_> = l.diags.iter().filter(|d| !is_std(&l.src.files[d.span.file as usize].path)).cloned().collect();
        let n = apply_fixes(&mut l.src, &ds);
        if n == 0 {
            break;
        }
        total += n;
        l = analyze(l.src);
    }
    (l, total)
}

fn write_atomic(path: &str, text: &str) -> std::io::Result<()> {
    let tmp = format!("{}.{}.tmp", path, std::process::id());
    std::fs::write(&tmp, text)?;
    if let Ok(m) = std::fs::metadata(path) {
        let _ = std::fs::set_permissions(&tmp, m.permissions());
    }
    std::fs::rename(&tmp, path)
}

fn save(new: &Sources, old: &Sources) -> Result<(), String> {
    for f in &new.files {
        let before = old.files.iter().find(|g| g.path == f.path);
        if !is_std(&f.path) && before.map(|b| &b.text) != Some(&f.text) {
            write_atomic(&f.path, &f.text).map_err(|e| format!("{}: {}", f.path, e))?;
        }
    }
    Ok(())
}

/// Saves the new version. Returns other programs that use a changed file, such as a scratch file
/// with tests, and no longer compile.
fn save_all(new: &Loaded, old: &Loaded) -> Result<Vec<String>, String> {
    let works = |t: &String| load(t).is_ok_and(|l| l.ok());
    let changed = new.src.files.iter().filter(|f| old.src.files.iter().any(|g| g.path == f.path && g.text != f.text));
    let mut others: Vec<String> = changed.flat_map(|f| programs(&f.path)).filter(|t| old.file(t).is_none() && works(t)).collect();
    others.sort();
    others.dedup();
    save(&new.src, &old.src)?;
    others.retain(|t| !works(t));
    Ok(others)
}

/// `.oopsie/` beside the source holds only things that can be recomputed.
fn cache_dir(file: &str) -> Option<std::path::PathBuf> {
    let d = std::path::Path::new(file).parent()?.join(".oopsie");
    if !d.exists() {
        std::fs::create_dir(&d).ok()?;
        std::fs::write(d.join(".gitignore"), "*\n").ok()?;
    }
    Some(d)
}

fn lock(file: &str) -> Option<std::fs::File> {
    let f = std::fs::File::create(cache_dir(file)?.join("lock")).ok()?;
    f.lock().ok()?;
    Some(f)
}

fn holes_json(l: &Loaded) -> J {
    let p = &l.prog;
    let hs = p.holes.iter().map(|h| {
        let f = &p.fns[h.func];
        let scope = h.scope.iter().map(|&s| (f.slots[s].name.clone(), p.ty(&f.slots[s].ty).into())).collect();
        let makes = p.fns.iter().filter(|g| g.ret == h.ty && h.ty != hir::Ty::Unit).take(8).map(|g| p.sig(g).into()).collect();
        obj(vec![
            ("hole", h.name.clone().into()),
            ("fn", f.name.clone().into()),
            ("type", p.ty(&h.ty).into()),
            ("at", h.at.clone().into()),
            ("scope", J::O(scope)),
            ("functions_of_this_type", J::A(makes)),
        ])
    });
    J::A(hs.collect())
}

fn cmd_check(c: &Cli, file: &str) -> Result<i32, String> {
    let t0 = std::time::Instant::now();
    let mut l = load(file)?;
    let mut fixed = 0;
    if c.has("fix") && !l.ok() {
        let old = l.src.clone();
        (l, fixed) = autofix(l);
        save(&l.src, &old)?;
    }
    if !l.ok() {
        say(&errors_json(&l));
        return Ok(2);
    }
    let effort: usize = c.num("effort", 1)?;
    let fns: Vec<usize> = (0..l.prog.fns.len()).filter(|&f| !l.in_std(f) || l.src.files[0].path.starts_with("std/")).collect();
    // A clean verdict is reused while the function, everything it reaches and this program
    // are unchanged. Anything with something to report runs again, so line numbers are right.
    let cache = cache_dir(file).map(|d| d.join("verified"));
    let me = std::env::current_exe().and_then(std::fs::metadata).and_then(|m| Ok((m.len(), m.modified()?)));
    let me = me.map_or(String::new(), |m| lexer::hash_text(&format!("{:?}", m)));
    let tag = |f: usize| format!("{}:{}:{}", me, effort, l.prog.fns[f].deep);
    let known: Vec<String> = cache.as_ref().and_then(|p| std::fs::read_to_string(p).ok()).unwrap_or_default().lines().map(String::from).collect();
    let todo: Vec<usize> = fns.iter().copied().filter(|&f| !known.contains(&tag(f))).collect();
    let r = verify::check_all(&l, &todo, effort);
    let clean = |f: &&usize| {
        let name = J::from(l.prog.fns[**f].name.clone());
        !r.failures.iter().chain(&r.gaps).chain(&r.warnings).any(|j| j.get("fn") == Some(&name))
    };
    if let Some(p) = cache {
        let keep: Vec<String> = fns.iter().filter(clean).map(|&f| tag(f)).collect();
        let _ = write_atomic(&p.to_string_lossy(), &(keep.join("\n") + "\n"));
        remember(&l, p.parent().unwrap(), "good");
    }
    let (gaps, warnings) = (r.gaps, r.warnings);
    let ok = r.failures.is_empty();
    let mut j = obj(vec![("ok", ok.into())]);
    if fixed > 0 {
        j.push("autofixed", fixed.into());
    }
    j.push("functions", fns.len().into());
    j.push("reused", (fns.len() - todo.len()).into());
    j.push("examples", r.examples.into());
    j.push("cases", r.cases.into());
    j.push("ms", (t0.elapsed().as_millis() as i64).into());
    if !ok {
        j.push("failures", J::A(r.failures));
    }
    let trusts: Vec<J> = l.prog.fns.iter().flat_map(flow::trusted).map(|n| l.prog.at(n).into()).collect();
    if !trusts.is_empty() {
        j.push("trusted", J::A(trusts));
    }
    if !l.prog.holes.is_empty() {
        j.push("holes", holes_json(&l));
    }
    if !warnings.is_empty() {
        j.push("warnings", J::A(warnings));
    }
    if !gaps.is_empty() {
        j.push("gaps", J::A(gaps));
    }
    say(&j);
    Ok(if ok { 0 } else { 1 })
}

/// The program that a file is part of.
fn whole(file: &str) -> String {
    programs(file).first().cloned().unwrap_or(file.to_string())
}

/// `show`, `edit`, `diff FILE`, `accept`: they share what the agent has seen and the base.
fn cmd_edit(c: &Cli, cmd: &str, file: &str) -> Result<i32, String> {
    let fresh = !std::path::Path::new(file).exists() && cmd == "edit";
    let top = if fresh { file.to_string() } else { whole(file) };
    let _guard = lock(&top);
    let dir = cache_dir(&top).ok_or(format!("can't write to the folder of {}", top))?;
    let now = if fresh { analyze(Sources { files: vec![SrcFile { path: file.into(), text: String::new() }] }) } else { load(&top)? };
    let at = kept("seen", &top, &dir);
    let mut seen = edit::seen_from(std::fs::read_to_string(&at).ok().and_then(|t| J::parse(&t)));
    let keep = |s: &edit::Seen| std::fs::write(&at, edit::seen_json(s).text()).map_err(|e| format!("{}: {}", at.display(), e));
    let base = || recall(&top, &dir, "base");
    let effort: usize = c.num("effort", 1)?;
    // Differences that the agent has been told about.
    let told = kept("told", &top, &dir);
    let mut known: Vec<String> = std::fs::read_to_string(&told).unwrap_or_default().lines().map(String::from).collect();
    let hold = |k: &[String]| std::fs::write(&told, k.iter().map(|k| k.replace('\n', " ") + "\n").collect::<String>()).map_err(|e| format!("{}: {}", told.display(), e));
    // A base left over from another task explains nothing.
    let age = || {
        let hours = std::fs::metadata(kept("base", &top, &dir)).and_then(|m| m.modified()).ok().and_then(|t| t.elapsed().ok()).map_or(0, |t| t.as_secs() / 3600);
        if hours >= 12 { format!("the base is {} hours old; `oopsie accept {}` makes the current version the base\n", hours, file) } else { String::new() }
    };
    match cmd {
        "show" => {
            print!("{}", edit::show(&now, &c.pos[1..], c.has("all"), &mut seen)?);
            keep(&seen)?;
            Ok(0)
        }
        "accept" => {
            if !now.ok() {
                print!("{}", edit::errors(&now));
                return Ok(2);
            }
            remember(&now, &dir, "base");
            hold(&[])?;
            println!("this version is the base now");
            Ok(0)
        }
        "diff" => {
            if !now.ok() {
                print!("{}", edit::errors(&now));
                return Ok(2);
            }
            let old = base().ok_or(format!("there is no base yet: the first `oopsie edit {}` keeps the version before it, or write `oopsie diff OLD NEW`", file))?;
            known.clear();
            let r = edit::report(&old, &now, effort, &mut known);
            hold(&known)?;
            print!("{}{}", r.text, if r.same { String::new() } else { age() });
            Ok(if r.broken || c.has("strict") && !r.same { 1 } else { 0 })
        }
        _ => {
            let mut text = String::new();
            std::io::stdin().read_to_string(&mut text).map_err(|e| e.to_string())?;
            let r = edit::edit(&now, now.file(file).unwrap_or(0), &text, &mut seen);
            keep(&seen)?;
            let done = match r {
                Ok(d) => d,
                Err(m) => {
                    println!("NOT applied: {}", m);
                    return Ok(1);
                }
            };
            let mut from = if fresh { None } else { base() };
            if from.is_none() {
                // What was there before the first edit. If that is broken, the last version that wasn't.
                if !now.ok() {
                    if let Some(l) = recall(&top, &dir, "good") {
                        remember(&l, &dir, "base");
                        from = Some(l);
                    } else {
                        remember(&now, &dir, "base");
                    }
                } else {
                    remember(&now, &dir, "base");
                }
            }
            for t in save_all(&done.new, &now)? {
                println!("{} no longer compiles", t);
            }
            for n in &done.notes {
                println!("{}", n);
            }
            if !done.new.ok() {
                print!("saved, but it {}", edit::errors(&done.new));
                return Ok(2);
            }
            remember(&done.new, &dir, "good");
            let base_ref = if fresh {
                &done.new
            } else if let Some(ref l) = from {
                l
            } else if now.ok() {
                &now
            } else {
                &done.new
            };
            let r = edit::report(base_ref, &done.new, effort, &mut known);
            print!("saved. {}{}", r.text, if r.same { String::new() } else { age() });
            hold(&known)?;
            Ok(if r.broken { 1 } else { 0 })
        }
    }
}

fn eprint_json(j: &J) {
    let _ = writeln!(std::io::stderr(), "{}", j.text());
}

fn allowed(c: &Cli, l: &Loaded, main: usize) -> Result<Option<i32>, String> {
    let Some(a) = c.get("allow") else { return Ok(None) };
    let mut mask = 0;
    for w in a.split(',').filter(|w| !w.is_empty()) {
        mask |= EFFECTS.iter().find(|e| e.0 == w).ok_or(format!("unknown effect {}", w))?.1;
    }
    let extra = l.prog.fns[main].eff & !mask;
    if extra == 0 {
        return Ok(None);
    }
    eprint_json(&obj(vec![
        ("ok", false.into()),
        ("error", "denied".into()),
        ("msg", format!("the program can use {}, which --allow does not include; nothing was run", hir::effect_names(extra).join(", ")).into()),
    ]));
    Ok(Some(6))
}

fn cmd_run(c: &Cli, file: &str) -> Result<i32, String> {
    let l = load(file)?;
    if !l.ok() {
        eprint_json(&errors_json(&l));
        return Ok(2);
    }
    let p = &l.prog;
    let main = p.find("main").ok_or("there is no `fn main()`")?;
    if !p.fns[main].params.is_empty() {
        return Err("`main` takes no parameters; use args()".into());
    }
    if let Some(code) = allowed(c, &l, main)? {
        return Ok(code);
    }
    if c.has("native") && (c.has("session") || c.has("offline") || c.has("fork")) {
        return Err("sessions need the interpreter; drop --native".into());
    }
    if (c.has("offline") || c.has("fork")) && !c.has("session") {
        return Err("--offline and --fork need --session".into());
    }
    if c.has("native") {
        let exe = cgen::build(&l, main, None)?;
        use std::os::unix::process::CommandExt;
        let e = std::process::Command::new(&exe).args(&c.rest).exec();
        return Err(format!("{}: {}", exe.display(), e));
    }
    let real = world::Real::new(c.rest.iter().map(|a| a.clone().into_bytes()).collect());
    let world: Box<dyn world::World> = match c.get("session") {
        Some(s) => {
            let fork = if c.has("fork") { Some(c.num("fork", 0usize)?) } else { None };
            Box::new(world::Session::open(real, s, c.has("offline"), fork)?)
        }
        None => Box::new(real),
    };
    let mut vm = Vm::new(p, world);
    vm.capture = true;
    let (r, _) = vm.enter(main, vec![]);
    vm.world.flush();
    let locals = |v: Vec<(String, String)>| J::O(v.into_iter().map(|(k, v)| (k, v.into())).collect());
    let resume = c.get("session").map(|s| format!("edit, then run again with --session {}: effects already performed are not repeated", s));
    match r {
        Ok(_) => Ok(0),
        Err(e) => match *e {
            Stop::Fail(m) => {
                eprint_json(&obj(vec![("fail", J::S(m.to_vec()))]));
                Ok(5)
            }
            Stop::Trap(t) => {
                let mut j = obj(vec![
                    ("trap", t.kind.into()),
                    ("msg", t.msg.into()),
                    ("at", p.at(t.line).into()),
                    ("fn", p.fns[t.func].name.clone().into()),
                    ("stack", J::A(t.stack.iter().map(|&f| p.fns[f].name.clone().into()).collect())),
                    ("locals", locals(t.locals)),
                ]);
                if let Some(r) = resume {
                    j.push("resume", r.into());
                }
                eprint_json(&j);
                Ok(4)
            }
            Stop::Hole(h, ls) => {
                let h = &p.holes[h];
                let mut j = obj(vec![
                    ("hole", h.name.clone().into()),
                    ("type", p.ty(&h.ty).into()),
                    ("fn", p.fns[h.func].name.clone().into()),
                    ("at", h.at.clone().into()),
                    ("locals", locals(ls)),
                ]);
                if let Some(r) = resume {
                    j.push("resume", r.into());
                }
                eprint_json(&j);
                Ok(3)
            }
            Stop::Halt(j) => {
                eprint_json(&j);
                Ok(6)
            }
            Stop::Limit | Stop::Gone => unreachable!(),
        },
    }
}

fn load_version(spec: &str) -> Result<Loaded, String> {
    if std::path::Path::new(spec).exists() {
        return load(spec);
    }
    let Some((rev, path)) = spec.split_once(':') else { return load(spec) };
    let show = |p: &str| {
        let o = std::process::Command::new("git").args(["show", &format!("{}:./{}", rev, p)]).output().map_err(|e| e.to_string())?;
        if o.status.success() {
            Ok(String::from_utf8_lossy(&o.stdout).into_owned())
        } else {
            Err(String::from_utf8_lossy(&o.stderr).trim().to_string())
        }
    };
    let text = show(path)?;
    Ok(analyze_with(Sources { files: vec![SrcFile { path: path.into(), text }] }, &show))
}

fn run(a: Vec<String>) -> Result<i32, String> {
    let mut a = a.into_iter();
    let cmd = a.next().unwrap_or_default();
    let a: Vec<String> = a.collect();
    let own = a.iter().position(|x| x == "--").unwrap_or(a.len());
    if !matches!(cmd.as_str(), "run") && a[..own].iter().any(|x| x == "--help" || x == "-h") {
        print!("{}", USAGE);
        return Ok(0);
    }
    let c = Cli::parse(a)?;
    let file = || c.pos.first().map(|s| s.as_str()).ok_or("which file?".to_string());
    match cmd.as_str() {
        "" | "help" | "--help" | "-h" => {
            print!("{}", USAGE);
            Ok(0)
        }
        "--version" | "version" => {
            println!("oopsie {}", env!("CARGO_PKG_VERSION"));
            Ok(0)
        }
        "spec" => {
            match c.pos.first().map(|s| s.as_str()) {
                None => print!("{}", include_str!("../SPEC.md")),
                Some("claims") => print!("{}", include_str!("../CLAIMS.md")),
                Some(x) => return Err(format!("there is no `spec {}`, only `spec` and `spec claims`", x)),
            }
            Ok(0)
        }
        "check" => cmd_check(&c, file()?),
        "run" => {
            let mut c = c;
            // `run F a b` means the same as `run F -- a b`.
            let extra = if c.pos.len() > 1 { c.pos.split_off(1) } else { vec![] };
            c.rest.splice(0..0, extra);
            cmd_run(&c, &c.pos.first().ok_or("which file?")?.clone())
        }
        "fix" => {
            let l = load(file()?)?;
            let old = l.src.clone();
            let (l, n) = autofix(l);
            save(&l.src, &old)?;
            let left = l.diags.len();
            let mut j = obj(vec![("ok", (left == 0).into()), ("fixed", n.into())]);
            if left > 0 {
                j.push("errors", J::A(l.diags.iter().take(25).map(|d| d.json(&l.src)).collect()));
            }
            say(&j);
            Ok(if left == 0 { 0 } else { 2 })
        }
        "build" => {
            let f = file()?;
            let l = load(f)?;
            if !l.ok() {
                say(&errors_json(&l));
                return Ok(2);
            }
            let main = l.prog.find("main").ok_or("there is no `fn main()`")?;
            let stem = std::path::Path::new(f).file_stem().unwrap().to_string_lossy().into_owned();
            if c.has("emit-c") {
                let code = cgen::generate(&l, main)?;
                match c.get("o") {
                    Some(o) => std::fs::write(o, code).map_err(|e| e.to_string())?,
                    None => print!("{}", code),
                }
                return Ok(0);
            }
            let out = c.get("o").unwrap_or(&stem).to_string();
            let t = std::time::Instant::now();
            cgen::build(&l, main, Some(&out))?;
            let size = std::fs::metadata(&out).map_or(0, |m| m.len());
            let mut j = vec![("ok", true.into()), ("exe", out.into()), ("bytes", size.into()), ("ms", (t.elapsed().as_millis() as i64).into())];
            let splits: Vec<J> = par::splits(&l.prog, main).into_iter().map(|n| l.prog.at(n).into()).collect();
            if !splits.is_empty() {
                j.push(("splits", J::A(splits)));
            }
            say(&obj(j));
            Ok(0)
        }
        "ls" => {
            print!("{}", ctx::list(&load(file()?)?));
            Ok(0)
        }
        "ctx" => {
            let f = file()?;
            let n = c.pos.get(1).ok_or("which definition?")?;
            // The program that uses the file knows who else calls it.
            let whole = programs(f).first().and_then(|t| load(t).ok()).filter(|l| l.ok() && l.span(n).is_some());
            let l = whole.map_or_else(|| load(f), Ok)?;
            print!("{}", ctx::context(&l, n, c.num("tokens", 2000)?)?);
            Ok(0)
        }
        "patch" => {
            let f = file()?;
            let mut text = String::new();
            std::io::stdin().read_to_string(&mut text).map_err(|e| e.to_string())?;
            let edits = match claims::parse_patch(&text) {
                Ok(e) => e,
                Err(j) => {
                    say(&j);
                    return Ok(1);
                }
            };
            // The edit is to the program that the file is part of.
            let tops = programs(f);
            let top = tops.first().cloned().unwrap_or(f.to_string());
            // Two agents patching one program take turns; the hashes catch lost updates.
            let _guard = lock(&top);
            let cache = cache_dir(&top);
            let mut base = load(&top)?;
            let mut note = None;
            if !base.ok() && top != f {
                let own = load(f)?;
                if own.ok() && edits.iter().all(|e| own.span(&e.name).is_some() || base.span(&e.name).is_none()) {
                    note = Some(format!("{} uses {} and does not compile ({}: {}); only {} and what it uses was compared and checked", top, f, base.src.at(base.diags[0].span), base.diags[0].msg, f));
                    base = own;
                }
            }
            let good = if base.ok() { None } else { cache.as_ref().and_then(|d| recall(&base.src.files[0].path, d, "good")) };
            if let Some(d) = &cache {
                remember(&base, d, "good");
            }
            if good.is_some() {
                note = Some("the current version does not compile, so the edit was compared with the last one that did".into());
            }
            let deny = c.get("deny").unwrap_or("").split(',').map(|s| s.trim_start_matches('@').to_string()).collect();
            let deny: Vec<String> = deny;
            let untested = c.has("untested") && !deny.iter().any(|d| d == "untested");
            let forbid = (c.has("forbid-change") || c.has("allow-change")).then(|| c.get("allow-change").unwrap_or("").split(',').map(String::from).collect());
            let o = claims::Opts { effort: c.num("effort", 1)?, tol: c.num("tol", 0.0)?, deny, dry: c.has("dry"), untested, forbid, home: base.file(f).unwrap_or(0) };
            let (mut j, new) = claims::patch(&base, good.as_ref().unwrap_or(&base), &edits, &o);
            if let (Some(n), false) = (&new, o.dry) {
                let broken: Vec<J> = save_all(n, &base)?.into_iter().map(|t| t.into()).collect();
                if let Some(d) = &cache {
                    remember(n, d, "good");
                }
                if !broken.is_empty() {
                    j.push("no_longer_compile", J::A(broken));
                }
            }
            if let Some(n) = note {
                j.push("note", n.into());
            }
            say(&j);
            Ok(if new.is_some() {
                0
            } else if j.get("error") == Some(&"compile".into()) || j.get("error") == Some(&"syntax".into()) {
                2
            } else {
                1
            })
        }
        "show" | "edit" | "accept" => cmd_edit(&c, &cmd, file()?),
        "diff" if c.pos.len() == 1 => cmd_edit(&c, &cmd, file()?),
        "diff" => {
            let (a, b) = (load_version(file()?)?, load_version(c.pos.get(1).ok_or("diff OLD NEW")?)?);
            for (l, w) in [(&a, "old"), (&b, "new")] {
                if !l.ok() {
                    let mut j = errors_json(l);
                    j.push("version", w.into());
                    say(&j);
                    return Ok(2);
                }
            }
            let o = claims::Opts { effort: c.num("effort", 1)?, tol: c.num("tol", 0.0)?, deny: vec![], dry: true, untested: false, forbid: None, home: 0 };
            let (j, clean) = claims::diff(&a, &b, &o);
            say(&j);
            Ok(if c.has("strict") && !clean { 1 } else { 0 })
        }
        _ => Err(format!("unknown command `{}`; `oopsie` alone lists them", cmd)),
    }
}
