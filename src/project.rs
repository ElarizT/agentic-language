//! Loading: a root file, the files it uses, and the analysed program.
use crate::ast::Item;
use crate::check::check;
use crate::diag::{Diag, Sources, Span, SrcFile};
use crate::hir::Prog;
use crate::json::J;
use crate::parser::parse;
use std::path::{Component, Path, PathBuf};

pub struct Loaded {
    pub src: Sources,
    pub items: Vec<(Item, u32)>,
    pub prog: Prog,
    pub diags: Vec<Diag>,
    pub broken: Vec<(String, Span)>,
}

const STD: &[(&str, &str)] = &[("std/json.oopsie", include_str!("../std/json.oopsie"))];

/// A file of the standard library. Programs written before the language was renamed say `std/json.rat`.
fn std_file(name: &str) -> Option<&'static (&'static str, &'static str)> {
    STD.iter().find(|s| s.0 == name || name.strip_suffix(".rat").is_some_and(|n| s.0.strip_suffix(".oopsie") == Some(n)))
}

pub fn is_std(path: &str) -> bool {
    path.starts_with("std:")
}

pub fn load(path: &str) -> Result<Loaded, String> {
    let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {}", path, e))?;
    Ok(analyze(Sources { files: vec![SrcFile { path: path.into(), text }] }))
}

/// Parse and check. `src.files[0]` is the root; used files not present yet are read.
pub fn analyze(src: Sources) -> Loaded {
    let l = analyze_with(src, &|p| std::fs::read_to_string(p).map_err(|e| e.to_string()));
    let known = l.src.clone();
    supplied(l, &known)
}

/// A name that a file beside this one defines needs only a `use`.
fn supplied(mut l: Loaded, known: &Sources) -> Loaded {
    for d in l.diags.iter_mut().filter(|d| d.code == "E100" && d.msg.starts_with("unknown ")) {
        if let Some(u) = supplier(known, &l.src.files[d.span.file as usize].path, l.src.text(d.span)) {
            d.hint = Some(format!("it is defined in {}", u));
            d.fix = vec![(Span { file: d.span.file, lo: 0, hi: 0 }, format!("use \"{}\"\n", u))];
        }
    }
    l
}

/// A file of a program with only what it uses itself.
pub fn alone(all: &Sources, file: usize) -> Loaded {
    let read = |p: &str| match all.files.iter().find(|f| f.path == p) {
        Some(f) => Ok(f.text.clone()),
        None => std::fs::read_to_string(p).map_err(|e| e.to_string()),
    };
    supplied(analyze_with(Sources { files: vec![all.files[file].clone()] }, &read), all)
}

/// Where something about a program is kept: `good-main.json`.
pub fn kept(kind: &str, top: &str, dir: &Path) -> PathBuf {
    dir.join(format!("{}-{}.json", kind, Path::new(top).file_stem().unwrap_or_default().to_string_lossy()))
}

/// Keeps a version that compiles, to compare with: `good` is the last one, `base` the one before the edits.
pub fn remember(l: &Loaded, dir: &Path, kind: &str) {
    let top = Path::new(&l.src.files[0].path);
    let from = top.parent().unwrap_or(Path::new(""));
    let own = l.src.files.iter().filter(|f| !is_std(&f.path));
    let text = J::A(own.map(|f| J::A(vec![relative(from, Path::new(&f.path)).into(), f.text.clone().into()])).collect()).text();
    let file = kept(kind, &l.src.files[0].path, dir);
    if l.ok() && std::fs::read_to_string(&file).ok().as_ref() != Some(&text) {
        let _ = std::fs::write(file, text);
    }
}

pub fn recall(top: &str, dir: &Path, kind: &str) -> Option<Loaded> {
    let file = kept(kind, top, dir);
    let top = Path::new(top);
    let from = top.parent().unwrap_or(Path::new(""));
    let text = std::fs::read_to_string(file).ok()?;
    let text_of = |j: &J| j.bytes().map(|b| String::from_utf8_lossy(b).into_owned());
    let J::A(files) = J::parse(&text)? else { return None };
    let file = |j: J| match j {
        J::A(x) if x.len() == 2 => Some(SrcFile { path: from.join(text_of(&x[0])?).to_string_lossy().into_owned(), text: text_of(&x[1])? }),
        _ => None,
    };
    let l = analyze_with(Sources { files: files.into_iter().map(file).collect::<Option<_>>()? }, &|_| Err("gone".into()));
    l.ok().then_some(l)
}

/// The Oopsie files in a folder. `.rat` is the ending from before the language was renamed.
fn listed(dir: &Path) -> Vec<PathBuf> {
    let d = if dir.as_os_str().is_empty() { Path::new(".") } else { dir };
    let mut v: Vec<PathBuf> = std::fs::read_dir(d).into_iter().flatten().flatten().map(|e| dir.join(e.file_name())).filter(|p| p.extension().is_some_and(|x| x == "oopsie" || x == "rat") && p.is_file()).collect();
    v.sort();
    v
}

/// How a file in `dir` names another one.
fn relative(dir: &Path, to: &Path) -> String {
    let real = |p: &Path| std::fs::canonicalize(if p.as_os_str().is_empty() { Path::new(".") } else { p }).unwrap_or(p.to_path_buf());
    let (a, b) = (real(dir), real(to.parent().unwrap_or(Path::new(""))));
    let (a, b): (Vec<Component>, Vec<Component>) = (a.components().collect(), b.components().collect());
    let same = a.iter().zip(&b).take_while(|(x, y)| x == y).count();
    let mut p: PathBuf = a[same..].iter().map(|_| "..").collect();
    p.extend(&b[same..]);
    p.join(to.file_name().unwrap_or_default()).to_string_lossy().into_owned()
}

/// What to `use` in a file so that it knows a name: the one file that defines it.
fn supplier(src: &Sources, file: &str, name: &str) -> Option<String> {
    let me = Path::new(file);
    let dir = me.parent().unwrap_or(Path::new(""));
    let defines = |t: &str| {
        let items = parse(t, 0).0.items;
        let has = |i: &Item| i.name() == name || matches!(i, Item::Enum(e) if e.variants.iter().any(|v| v.0 == name));
        items.iter().any(has) && !items.iter().any(|i| i.name() == "main")
    };
    let mut found: Vec<String> = src.files.iter().filter(|f| Path::new(&f.path) != me && !is_std(&f.path) && defines(&f.text)).map(|f| relative(dir, Path::new(&f.path))).collect();
    let fresh = listed(dir).into_iter().filter(|p| !src.files.iter().any(|f| Path::new(&f.path) == p));
    found.extend(fresh.filter(|p| std::fs::read_to_string(p).is_ok_and(|t| defines(&t))).map(|p| relative(dir, &p)));
    if found.len() == 1 { found.pop() } else { None }
}

/// The files that a file needs, itself included, by the `use` lines.
fn needs(file: &Path, read: &dyn Fn(&Path) -> Option<String>) -> Vec<PathBuf> {
    let mut all = vec![file.to_path_buf()];
    let mut i = 0;
    while i < all.len() {
        let dir = all[i].parent().unwrap_or(Path::new("")).to_path_buf();
        for l in read(&all[i]).unwrap_or_default().lines() {
            let Some(u) = l.trim_start().strip_prefix("use").and_then(|r| r.trim_start().strip_prefix('"')).and_then(|r| r.split('"').next()) else { continue };
            let p = dir.join(u);
            let p = std::fs::canonicalize(&p).unwrap_or(p);
            if !all.contains(&p) && std_file(u).is_none() {
                all.push(p);
            }
        }
        i += 1;
    }
    all
}

/// Which files of the program can file `a` see?
pub fn sees(src: &Sources, a: usize) -> Vec<usize> {
    let real = |f: &SrcFile| std::fs::canonicalize(&f.path).unwrap_or(PathBuf::from(&f.path));
    let paths: Vec<PathBuf> = src.files.iter().map(real).collect();
    let read = |p: &Path| paths.iter().position(|q| q == p).map(|i| src.files[i].text.clone());
    needs(&paths[a], &read).iter().filter_map(|p| paths.iter().position(|q| q == p)).collect()
}

/// The programs that a file is part of: files beside or above it that use it, and that no other
/// such file uses. `main.oopsie` comes first, then the largest.
pub fn programs(file: &str) -> Vec<String> {
    let read = |p: &Path| std::fs::read_to_string(p).ok();
    let Ok(me) = std::fs::canonicalize(file) else { return vec![] };
    let mut dir = Path::new(file).parent().unwrap_or(Path::new("")).to_path_buf();
    let mut found: Vec<(PathBuf, PathBuf, Vec<PathBuf>)> = vec![];
    for level in 0..4 {
        let here = listed(&dir);
        if level > 0 && here.is_empty() {
            break;
        }
        for p in here {
            let Ok(real) = std::fs::canonicalize(&p) else { continue };
            let all = needs(&real, &read);
            if real != me && all.contains(&me) {
                found.push((p, real, all));
            }
        }
        dir = match dir.components().next_back() {
            Some(Component::Normal(_)) => dir.parent().unwrap().to_path_buf(),
            _ => dir.join(".."),
        };
    }
    let top = |x: &(PathBuf, PathBuf, Vec<PathBuf>)| found.iter().all(|y| !y.2.contains(&x.1) || x.2.contains(&y.1));
    let mut tops: Vec<&(PathBuf, PathBuf, Vec<PathBuf>)> = found.iter().filter(|x| top(x)).collect();
    tops.sort_by_key(|x| (!(x.0.ends_with("main.oopsie") || x.0.ends_with("main.rat")), std::cmp::Reverse(x.2.len())));
    tops.into_iter().map(|x| x.0.to_string_lossy().into_owned()).collect()
}

pub fn analyze_with(mut src: Sources, read: &dyn Fn(&str) -> Result<String, String>) -> Loaded {
    let mut items = vec![];
    let mut diags = vec![];
    let mut broken = vec![];
    let mut i = 0;
    while i < src.files.len() {
        let (m, d) = parse(&src.files[i].text, i as u32);
        diags.extend(d);
        broken.extend(m.broken);
        items.extend(m.items.into_iter().map(|x| (x, i as u32)));
        for (u, sp) in m.uses {
            let dir = std::path::Path::new(&src.files[i].path).parent().map(|p| p.to_path_buf()).unwrap_or_default();
            let (path, text) = match std_file(&u) {
                Some(s) => (format!("std:{}", s.0), Ok(s.1.to_string())),
                None => {
                    let p = dir.join(&u).to_string_lossy().into_owned();
                    let t = read(&p);
                    (p, t)
                }
            };
            if src.files.iter().any(|f| f.path == path) {
                continue;
            }
            match text {
                Ok(text) => src.files.push(SrcFile { path, text }),
                Err(e) => diags.push(Diag::new("E002", sp, format!("cannot read {}: {}", path, e))),
            }
        }
        i += 1;
    }
    let (prog, mut d) = check(&src, &items);
    if diags.is_empty() && d.is_empty() {
        d = crate::flow::check(&src, &prog);
        d.extend(crate::units::check(&src, &prog));
    }
    // A syntax error hides definitions, so name errors that follow from it are noise.
    if diags.iter().any(|d| d.code == "E001") {
        diags.extend(d.into_iter().filter(|d| d.code != "E100"));
    } else {
        diags.extend(d);
    }
    Loaded { src, items, prog, diags, broken }
}

impl Loaded {
    pub fn ok(&self) -> bool {
        self.diags.is_empty()
    }
    /// The place of a file among the sources.
    pub fn file(&self, path: &str) -> Option<usize> {
        let real = |p: &str| std::fs::canonicalize(p).ok();
        self.src.files.iter().position(|f| f.path == path || real(&f.path).is_some_and(|p| real(path) == Some(p)))
    }
    pub fn item(&self, name: &str) -> Option<&Item> {
        self.items.iter().map(|x| &x.0).find(|i| i.name() == name)
    }
    /// Where a definition is, whether or not it parses.
    pub fn span(&self, name: &str) -> Option<Span> {
        self.item(name).map(|i| i.span()).or_else(|| self.broken.iter().find(|b| b.0 == name).map(|b| b.1))
    }
    pub fn in_std(&self, f: usize) -> bool {
        is_std(&self.prog.files[(self.prog.fns[f].line >> crate::hir::LINE_BITS) as usize])
    }
}
