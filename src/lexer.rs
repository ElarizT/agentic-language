//! Lexer. Foreign spellings that are unambiguous (`===`, `#` comments, ...) are
//! accepted here with a diagnostic that carries the fix, so one pass reports everything.
use crate::diag::{Diag, Span};
use crate::value::{encode, single};

#[derive(Clone, Debug, PartialEq)]
pub enum Tok {
    Id(String),
    Int(i64),
    Float(f64),
    Str(Vec<u8>),
    /// Literal pieces, and source ranges of embedded expressions.
    FStr(Vec<FTok>),
    P(&'static str),
    Eof,
}

#[derive(Clone, Debug, PartialEq)]
pub enum FTok {
    Lit(Vec<u8>),
    Expr(u32, u32),
}

#[derive(Clone, Debug)]
pub struct Token {
    pub t: Tok,
    pub span: Span,
    /// A newline (or start of file) comes before this token.
    pub nl: bool,
}

const PUNCT: &[&str] = &[
    "===", "!==", "**=", "..=", "<<=", ">>=", "->", "=>", "==", "!=", "<=", ">=", "&&", "||", "??", "<<", ">>", "..", "+=", "-=", "*=", "/=",
    "%=", "++", "--", "**", "::", "(", ")", "[", "]", "{", "}", ",", ":", ";", ".", "+", "-", "*", "/", "%", "<", ">", "=", "!", "&", "|", "^",
    "~", "?", "@",
];

pub fn lex(src: &str, file: u32, lo: usize, hi: usize, diags: &mut Vec<Diag>) -> Vec<Token> {
    let b = src.as_bytes();
    let mut i = lo;
    let mut out = vec![];
    let mut nl = true;
    let sp = |a: usize, z: usize| Span { file, lo: a as u32, hi: z as u32 };
    while i < hi {
        let c = b[i];
        if c == b'\n' {
            nl = true;
            i += 1;
            continue;
        }
        if c.is_ascii_whitespace() {
            i += 1;
            continue;
        }
        if b[i..hi].starts_with(b"//") {
            while i < hi && b[i] != b'\n' {
                i += 1;
            }
            continue;
        }
        if c == b'#' {
            diags.push(Diag::new("E010", sp(i, i + 1), "comments start with `//`").fix(sp(i, i + 1), "//"));
            while i < hi && b[i] != b'\n' {
                i += 1;
            }
            continue;
        }
        if b[i..hi].starts_with(b"/*") {
            let end = src[i + 2..hi].find("*/").map_or(hi, |e| i + 2 + e + 2);
            let mut d = Diag::new("E010", sp(i, i + 2), "block comments do not exist; start each line with `//`");
            let body = &src[i..end];
            if body.ends_with("*/") {
                let txt = body[2..body.len() - 2].trim().replace('\n', "\n//");
                d = d.fix(sp(i, end), format!("// {}", txt));
            }
            diags.push(d);
            i = end;
            continue;
        }
        let st = i;
        let mut push = |t: Tok, a: usize, z: usize, nl: &mut bool| {
            out.push(Token { t, span: sp(a, z), nl: *nl });
            *nl = false;
        };
        if c.is_ascii_alphabetic() || c == b'_' {
            while i < hi && (b[i].is_ascii_alphanumeric() || b[i] == b'_') {
                i += 1;
            }
            let id = &src[st..i];
            if id == "f" && i < hi && b[i] == b'"' {
                let parts = fstring(src, file, &mut i, hi, diags);
                push(Tok::FStr(parts), st, i, &mut nl);
                continue;
            }
            push(Tok::Id(id.to_string()), st, i, &mut nl);
            continue;
        }
        if c.is_ascii_digit() {
            let mut float = false;
            if c == b'0' && i + 1 < hi && matches!(b[i + 1], b'x' | b'b') {
                let radix = if b[i + 1] == b'x' { 16 } else { 2 };
                i += 2;
                while i < hi && (b[i].is_ascii_alphanumeric() || b[i] == b'_') {
                    i += 1;
                }
                let t = src[st + 2..i].replace('_', "");
                match u64::from_str_radix(&t, radix) {
                    Ok(v) => push(Tok::Int(v as i64), st, i, &mut nl),
                    Err(_) => {
                        diags.push(Diag::new("E001", sp(st, i), "bad integer literal"));
                        push(Tok::Int(0), st, i, &mut nl);
                    }
                }
                continue;
            }
            while i < hi && (b[i].is_ascii_digit() || b[i] == b'_') {
                i += 1;
            }
            if i + 1 < hi && b[i] == b'.' && b[i + 1].is_ascii_digit() {
                float = true;
                i += 1;
                while i < hi && (b[i].is_ascii_digit() || b[i] == b'_') {
                    i += 1;
                }
            }
            if i < hi && matches!(b[i], b'e' | b'E') {
                let mut k = i + 1;
                if k < hi && matches!(b[k], b'+' | b'-') {
                    k += 1;
                }
                if k < hi && b[k].is_ascii_digit() {
                    float = true;
                    i = k;
                    while i < hi && b[i].is_ascii_digit() {
                        i += 1;
                    }
                }
            }
            let t = src[st..i].replace('_', "");
            if float {
                push(Tok::Float(t.parse().unwrap_or(0.0)), st, i, &mut nl);
            } else {
                // 9223372036854775808 is accepted so that its negation can be written.
                match t.parse::<u64>() {
                    Ok(v) if v <= 1 << 63 => push(Tok::Int(v as i64), st, i, &mut nl),
                    _ => {
                        diags.push(Diag::new("E001", sp(st, i), "integer literal does not fit in 64 bits"));
                        push(Tok::Int(0), st, i, &mut nl);
                    }
                }
            }
            continue;
        }
        if c == b'"' {
            i += 1;
            let mut s = vec![];
            let closed = string_body(src, file, &mut i, hi, b'"', &mut s, diags);
            if !closed {
                diags.push(Diag::new("E001", sp(st, st + 1), "string is not closed"));
            }
            push(Tok::Str(s), st, i, &mut nl);
            continue;
        }
        if c == b'\'' {
            i += 1;
            let mut s = vec![];
            let closed = string_body(src, file, &mut i, hi, b'\'', &mut s, diags);
            if let Some(c) = single(&s).filter(|_| closed) {
                push(Tok::Int(c as i64), st, i, &mut nl);
            } else {
                let mut d = Diag::new("E010", sp(st, i), "strings use double quotes; 'x' is the code of one character");
                if closed && !s.contains(&b'"') {
                    d = d.fix(sp(st, st + 1), "\"").fix(sp(i - 1, i), "\"");
                }
                diags.push(d);
                push(Tok::Str(s), st, i, &mut nl);
            }
            continue;
        }
        if let Some(p) = PUNCT.iter().find(|p| b[i..hi].starts_with(p.as_bytes())) {
            i += p.len();
            let p: &'static str = match *p {
                "===" => {
                    diags.push(Diag::new("E010", sp(st, i), "equality is `==`").fix(sp(st, i), "=="));
                    "=="
                }
                "!==" => {
                    diags.push(Diag::new("E010", sp(st, i), "inequality is `!=`").fix(sp(st, i), "!="));
                    "!="
                }
                p => p,
            };
            push(Tok::P(p), st, i, &mut nl);
            continue;
        }
        let ch = src[i..].chars().next().unwrap();
        diags.push(Diag::new("E001", sp(i, i + ch.len_utf8()), format!("unexpected character `{}`", ch)));
        i += ch.len_utf8();
    }
    out.push(Token { t: Tok::Eof, span: sp(hi, hi), nl: true });
    out
}

fn escape(src: &str, file: u32, i: &mut usize, hi: usize, out: &mut Vec<u8>, diags: &mut Vec<Diag>) {
    let b = src.as_bytes();
    let st = *i;
    *i += 1;
    if *i >= hi {
        return;
    }
    let e = b[*i];
    *i += 1;
    match e {
        b'n' => out.push(b'\n'),
        b't' => out.push(b'\t'),
        b'r' => out.push(b'\r'),
        b'0' => out.push(0),
        b'\\' | b'"' | b'\'' | b'{' | b'}' => out.push(e),
        b'x' if *i + 2 <= hi && u8::from_str_radix(src.get(*i..*i + 2).unwrap_or("zz"), 16).is_ok() => {
            out.push(u8::from_str_radix(&src[*i..*i + 2], 16).unwrap());
            *i += 2;
        }
        _ => {
            // \u{e9}, or \u00e9 as in JSON
            let rest = src.get(*i..hi).filter(|_| e == b'u').unwrap_or("");
            let (hex, n) = match rest.strip_prefix('{') {
                Some(r) => r.find('}').map_or(("", 0), |n| (&r[..n], n + 2)),
                None => (rest.get(..4).unwrap_or(""), 4),
            };
            let code = Some(hex).filter(|h| h.bytes().all(|c| c.is_ascii_hexdigit())).and_then(|h| i64::from_str_radix(h, 16).ok());
            if let Some(c) = code.and_then(encode) {
                out.extend(c);
                *i += n;
                return;
            }
            while !src.is_char_boundary(*i) {
                *i += 1;
            }
            let sp = Span { file, lo: st as u32, hi: *i as u32 };
            diags.push(Diag::new("E001", sp, "unknown escape; use \\n \\t \\r \\0 \\\\ \\\" \\xNN \\u{NNNN}"));
        }
    }
}

fn string_body(src: &str, file: u32, i: &mut usize, hi: usize, q: u8, out: &mut Vec<u8>, diags: &mut Vec<Diag>) -> bool {
    let b = src.as_bytes();
    while *i < hi {
        match b[*i] {
            c if c == q => {
                *i += 1;
                return true;
            }
            b'\\' => escape(src, file, i, hi, out, diags),
            b'\n' if q == b'\'' => return false,
            c => {
                out.push(c);
                *i += 1;
            }
        }
    }
    false
}

fn fstring(src: &str, file: u32, i: &mut usize, hi: usize, diags: &mut Vec<Diag>) -> Vec<FTok> {
    let b = src.as_bytes();
    let open = *i;
    *i += 1;
    let mut parts = vec![];
    let mut lit = vec![];
    while *i < hi {
        match b[*i] {
            b'"' => {
                *i += 1;
                if !lit.is_empty() {
                    parts.push(FTok::Lit(lit));
                }
                return parts;
            }
            b'\\' => escape(src, file, i, hi, &mut lit, diags),
            b'{' if *i + 1 < hi && b[*i + 1] == b'{' => {
                lit.push(b'{');
                *i += 2;
            }
            b'}' if *i + 1 < hi && b[*i + 1] == b'}' => {
                lit.push(b'}');
                *i += 2;
            }
            b'{' => {
                if !lit.is_empty() {
                    parts.push(FTok::Lit(std::mem::take(&mut lit)));
                }
                let st = *i + 1;
                let mut depth = 1;
                *i += 1;
                while *i < hi && depth > 0 {
                    match b[*i] {
                        b'{' => depth += 1,
                        b'}' => depth -= 1,
                        b'"' => {
                            *i += 1;
                            while *i < hi && b[*i] != b'"' {
                                *i += if b[*i] == b'\\' { 2 } else { 1 };
                            }
                        }
                        _ => {}
                    }
                    *i += 1;
                }
                *i = (*i).min(hi);
                parts.push(FTok::Expr(st as u32, (*i).saturating_sub(1).max(st) as u32));
            }
            c => {
                lit.push(c);
                *i += 1;
            }
        }
    }
    diags.push(Diag::new("E001", Span { file, lo: open as u32, hi: open as u32 + 1 }, "string is not closed"));
    parts
}

/// Hash of a definition's token stream: insensitive to comments and layout.
pub fn hash_text(text: &str) -> String {
    let toks = lex(text, 0, 0, text.len(), &mut vec![]);
    let mut h = Fnv::new();
    for t in &toks {
        h.write(text[t.span.lo as usize..t.span.hi as usize].as_bytes());
        h.write(b"\x00");
    }
    format!("{:010x}", h.finish() >> 24)
}

pub struct Fnv(u64);
impl Fnv {
    pub fn new() -> Fnv {
        Fnv(0xcbf29ce484222325)
    }
    pub fn write(&mut self, b: &[u8]) {
        for c in b {
            self.0 = (self.0 ^ *c as u64).wrapping_mul(0x100000001b3);
        }
    }
    pub fn finish(&self) -> u64 {
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z ^ (z >> 31)
    }
}
