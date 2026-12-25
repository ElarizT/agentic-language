//! Loading: a root file, the files it uses, and the analysed program.
use crate::ast::Item;
use crate::check::check;
use crate::diag::{Diag, Sources, Span, SrcFile};
use crate::hir::Prog;
use crate::parser::parse;

pub struct Loaded {
    pub src: Sources,
    pub items: Vec<(Item, u32)>,
    pub prog: Prog,
    pub diags: Vec<Diag>,
    pub broken: Vec<(String, Span)>,
}

const STD: &[(&str, &str)] = &[("std/json.rat", include_str!("../std/json.rat"))];

pub fn is_std(path: &str) -> bool {
    path.starts_with("std:")
}

pub fn load(path: &str) -> Result<Loaded, String> {
    let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {}", path, e))?;
    Ok(analyze(Sources { files: vec![SrcFile { path: path.into(), text }] }))
}

/// Parse and check. `src.files[0]` is the root; used files not present yet are read.
pub fn analyze(src: Sources) -> Loaded {
    analyze_with(src, &|p| std::fs::read_to_string(p).map_err(|e| e.to_string()))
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
            let (path, text) = match STD.iter().find(|s| s.0 == u) {
                Some(s) => (format!("std:{}", u), Ok(s.1.to_string())),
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
