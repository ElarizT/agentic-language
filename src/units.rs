//! `len`, `slice` and `code` count characters, `byte_len`, `byte_slice` and `byte_at` bytes. A
//! position of one kind used as the other works until the text holds an `é`, so it is an error.
use crate::ast::BinOp::*;
use crate::check::{visit, visit_e, V};
use crate::diag::{Diag, Sources};
use crate::flow::line_span;
use crate::hir::*;
use std::collections::HashMap;

const CHARS: u8 = 1;
const BYTES: u8 = 2;

fn on_text(a: &[HArg]) -> bool {
    matches!(&a[0], HArg::Val(x) if x.ty == Ty::Str)
}

/// What a number counts, as far as this function shows. Both at once means that nobody knows.
fn unit(e: &HExpr, of: &HashMap<usize, u8>) -> u8 {
    let any = |xs: &[&HExpr]| xs.iter().fold(0, |u, x| u | unit(x, of));
    match &e.k {
        HK::Local(s) => of.get(s).copied().unwrap_or(0),
        HK::Builtin(B::Len | B::IndexOf, a) if on_text(a) => CHARS,
        HK::Builtin(B::ByteLen, _) => BYTES,
        HK::Builtin(B::Min | B::Max | B::Unwrap, a) => a.iter().fold(0, |u, x| if let HArg::Val(x) = x { u | unit(x, of) } else { u }),
        HK::Bin(Add | Sub | Div, a, b) | HK::Coalesce(a, b, _) | HK::If(_, a, b) => any(&[a, b]),
        HK::Some(a) => unit(a, of),
        _ => 0,
    }
}

pub fn check(src: &Sources, p: &Prog) -> Vec<Diag> {
    let mut out = vec![];
    for h in &p.fns {
        let mut of: HashMap<usize, u8> = HashMap::new();
        loop {
            let mut found = vec![];
            let payload = |arm: &[HPat], u: u8, found: &mut Vec<(usize, u8)>| {
                arm.iter().for_each(|p| if let HPat::Some(Some(s)) = p { found.push((*s, u)) });
            };
            let mut see = |v: V| match v {
                V::Stmt(HStmt { k: HS::Let(s, e), .. }) => found.push((*s, unit(e, &of))),
                V::Stmt(HStmt { k: HS::Assign(p, e) | HS::OpAssign(p, Add | Sub, e), .. }) if p.path.is_empty() => found.push((p.root, unit(e, &of))),
                V::Stmt(HStmt { k: HS::ForRange(s, a, b, ..), .. }) => found.push((*s, unit(a, &of) | unit(b, &of))),
                V::Stmt(HStmt { k: HS::Match(e, arms, _), .. }) => arms.iter().for_each(|a| payload(&a.0, unit(e, &of), &mut found)),
                V::Expr(HExpr { k: HK::Match(e, arms, _), .. }) => arms.iter().for_each(|a| payload(&a.0, unit(e, &of), &mut found)),
                // `while i < len(s)`
                V::Expr(HExpr { k: HK::Bin(Lt | Le | Gt | Ge | Eq | Ne, a, b), .. }) => {
                    for (x, y) in [(a, b), (b, a)] {
                        if let HK::Local(s) = x.k {
                            found.push((s, unit(y, &of)));
                        }
                    }
                }
                _ => {}
            };
            visit(&h.body, &mut see);
            h.pre.iter().for_each(|e| visit_e(&e.0, &mut see));
            let known = of.clone();
            found.into_iter().filter(|f| f.1 != 0).for_each(|(s, u)| *of.entry(s).or_default() |= u);
            if of == known {
                break;
            }
        }
        visit(&h.body, &mut |v| {
            let V::Expr(HExpr { k: HK::Builtin(b, a), line, .. }) = v else { return };
            let (wrong, msg, hint) = match b {
                B::ByteAt | B::ByteSlice => (CHARS, "takes a position in bytes, and this one counts characters", "use `code` or `slice`, which count characters as `len` and `index_of` do, or take the position from `byte_len`"),
                B::Code | B::Slice if on_text(a) => (BYTES, "takes a position in characters, and this one counts bytes", "use `byte_at` or `byte_slice`, or take the position from `len`"),
                _ => return,
            };
            if a[1..].iter().any(|x| matches!(x, HArg::Val(x) if unit(x, &of) == wrong)) {
                let name = BUILTINS.iter().find(|x| x.b == *b).unwrap().name;
                let mut d = Diag::new("E131", line_span(src, *line), format!("`{}` {}", name, msg)).hint(hint);
                d.func = Some(h.name.clone());
                out.push(d);
            }
        });
    }
    out
}
