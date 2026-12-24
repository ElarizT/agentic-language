//! Source files, spans, and diagnostics that carry machine-applicable fixes.
use crate::json::{obj, J};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub struct Span {
    pub file: u32,
    pub lo: u32,
    pub hi: u32,
}

impl Span {
    pub fn to(self, o: Span) -> Span {
        Span { file: self.file, lo: self.lo, hi: o.hi.max(self.lo) }
    }
    pub fn start(self) -> Span {
        Span { hi: self.lo, ..self }
    }
    pub fn end(self) -> Span {
        Span { lo: self.hi, ..self }
    }
}

#[derive(Clone, Debug)]
pub struct SrcFile {
    pub path: String,
    pub text: String,
}

#[derive(Clone, Debug, Default)]
pub struct Sources {
    pub files: Vec<SrcFile>,
}

impl Sources {
    pub fn text(&self, s: Span) -> &str {
        &self.files[s.file as usize].text[s.lo as usize..s.hi as usize]
    }
    pub fn line_col(&self, file: u32, off: u32) -> (usize, usize) {
        let t = &self.files[file as usize].text.as_bytes()[..off as usize];
        let line = t.iter().filter(|&&c| c == b'\n').count() + 1;
        let col = t.iter().rev().take_while(|&&c| c != b'\n').count() + 1;
        (line, col)
    }
    pub fn at(&self, s: Span) -> String {
        let (l, c) = self.line_col(s.file, s.lo);
        format!("{}:{}:{}", self.files[s.file as usize].path, l, c)
    }
    pub fn line_text(&self, s: Span) -> &str {
        let t = &self.files[s.file as usize].text;
        let lo = t[..s.lo as usize].rfind('\n').map_or(0, |i| i + 1);
        let hi = t[s.lo as usize..].find('\n').map_or(t.len(), |i| i + s.lo as usize);
        t[lo..hi].trim()
    }
}

#[derive(Clone, Debug)]
pub struct Diag {
    pub code: &'static str,
    pub msg: String,
    pub span: Span,
    pub fix: Vec<(Span, String)>,
    pub hint: Option<String>,
    pub func: Option<String>,
}

impl Diag {
    pub fn new(code: &'static str, span: Span, msg: impl Into<String>) -> Diag {
        Diag { code, msg: msg.into(), span, fix: vec![], hint: None, func: None }
    }
    pub fn fix(mut self, span: Span, new: impl Into<String>) -> Diag {
        self.fix.push((span, new.into()));
        self
    }
    pub fn hint(mut self, h: impl Into<String>) -> Diag {
        self.hint = Some(h.into());
        self
    }
    pub fn json(&self, src: &Sources) -> J {
        let mut j = obj(vec![
            ("code", self.code.into()),
            ("at", src.at(self.span).into()),
            ("msg", self.msg.clone().into()),
            ("src", src.line_text(self.span).into()),
        ]);
        if let Some(f) = &self.func {
            j.push("fn", f.clone().into());
        }
        if let Some(h) = &self.hint {
            j.push("hint", h.clone().into());
        }
        if !self.fix.is_empty() {
            let e = self.fix.iter().map(|(s, n)| J::A(vec![src.text(*s).into(), n.clone().into()])).collect();
            j.push("fix", J::A(e));
        }
        j
    }
}

/// Apply as many non-overlapping fixes as possible. Returns how many diagnostics were fixed.
pub fn apply_fixes(src: &mut Sources, diags: &[Diag]) -> usize {
    let mut taken: Vec<(Span, String)> = vec![];
    let mut n = 0;
    for d in diags.iter().filter(|d| !d.fix.is_empty()) {
        let clash = d.fix.iter().any(|(a, na)| {
            taken.iter().any(|(b, nb)| {
                a.file == b.file && a.lo < b.hi.max(b.lo + 1) && b.lo < a.hi.max(a.lo + 1) && !(a == b && na == nb && a.lo < a.hi)
            })
        });
        if clash {
            continue;
        }
        for f in &d.fix {
            if !taken.contains(f) {
                taken.push(f.clone());
            }
        }
        n += 1;
    }
    taken.sort_by(|a, b| b.0.lo.cmp(&a.0.lo));
    for (s, new) in taken {
        src.files[s.file as usize].text.replace_range(s.lo as usize..s.hi as usize, &new);
    }
    n
}
