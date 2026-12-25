//! Typed, resolved program. The interpreter and the C backend both consume this,
//! so there is one definition of what a program means.
use crate::ast::BinOp;
use crate::diag::Span;
pub use crate::undo::Keep;
use crate::value::Text;
use std::rc::Rc;

#[derive(Clone, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub enum Ty {
    Int,
    Float,
    Bool,
    Str,
    Unit,
    Arr(Rc<Ty>),
    Map(Rc<Ty>, Rc<Ty>),
    Opt(Rc<Ty>),
    Struct(usize),
    Enum(usize),
    /// Type of an expression that already produced a diagnostic.
    Err,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[rustfmt::skip]
pub enum B {
    Len, Push, Pop, Insert, RemoveAt, Swap, Slice, Contains, IndexOf, Sort, SortBy, Reverse, Fill,
    Get, Remove, Keys, Values,
    Split, Join, Trim, Upper, Lower, Replace, StartsWith, EndsWith, ToStr, ParseInt, ParseFloat, Code, Chr, Fixed,
    ByteLen, ByteAt, ByteSlice,
    Abs, Min, Max, Pow, Sqrt, Floor, Ceil, Round, ToFloat, ToInt, Sin, Cos, Exp, Ln, Atan2,
    WrapAdd, WrapSub, WrapMul, CheckedAdd, CheckedSub, CheckedMul, Unwrap, IsSome, Trust,
    Print, Eprint, ReadLine, Args, ReadFile, WriteFile, AppendFile, FileExists, ListDir, RemoveFile, RunCmd, NowMs, RandInt,
}

pub const IO: u8 = 1;
pub const FS: u8 = 2;
pub const PROC: u8 = 4;
pub const TIME: u8 = 8;
pub const RAND: u8 = 16;
pub const EFFECTS: &[(&str, u8)] = &[("io", IO), ("fs", FS), ("proc", PROC), ("time", TIME), ("rand", RAND)];

pub fn effect_names(mask: u8) -> Vec<&'static str> {
    EFFECTS.iter().filter(|e| e.1 & mask != 0).map(|e| e.0).collect()
}

pub struct Bi {
    pub name: &'static str,
    pub b: B,
    pub eff: u8,
    pub fails: bool,
    /// Shown by `ratchet spec` and in arity errors.
    pub sig: &'static str,
}

const fn bi(name: &'static str, b: B, sig: &'static str) -> Bi {
    Bi { name, b, eff: 0, fails: false, sig }
}
const fn eff(name: &'static str, b: B, eff: u8, fails: bool, sig: &'static str) -> Bi {
    Bi { name, b, eff, fails, sig }
}

pub const BUILTINS: &[Bi] = &[
    bi("len", B::Len, "len(x: str|[T]|{K: V}) -> int"),
    bi("push", B::Push, "push(mut xs: [T], v: T)"),
    bi("pop", B::Pop, "pop(mut xs: [T]) -> T?"),
    bi("insert", B::Insert, "insert(mut xs: [T], i: int, v: T)"),
    bi("remove_at", B::RemoveAt, "remove_at(mut xs: [T], i: int) -> T"),
    bi("swap", B::Swap, "swap(mut xs: [T], i: int, j: int)"),
    bi("slice", B::Slice, "slice(x: str|[T], lo: int, hi: int) -> same"),
    bi("contains", B::Contains, "contains(x: str|[T]|{K: V}, item: str|T|K) -> bool"),
    bi("index_of", B::IndexOf, "index_of(x: str|[T], item: str|T) -> int?"),
    bi("sort", B::Sort, "sort(mut xs: [int|float|str])"),
    bi("sort_by", B::SortBy, "sort_by(mut xs: [T], key: fn(T) -> int|float|str)"),
    bi("reverse", B::Reverse, "reverse(mut xs: [T])"),
    bi("fill", B::Fill, "fill(n: int, v: T) -> [T]"),
    bi("get", B::Get, "get(m: {K: V}, k: K) -> V?"),
    bi("remove", B::Remove, "remove(mut m: {K: V}, k: K)"),
    bi("keys", B::Keys, "keys(m: {K: V}) -> [K]"),
    bi("values", B::Values, "values(m: {K: V}) -> [V]"),
    bi("split", B::Split, "split(s: str, sep: str) -> [str]"),
    bi("join", B::Join, "join(xs: [str], sep: str) -> str"),
    bi("trim", B::Trim, "trim(s: str) -> str"),
    bi("upper", B::Upper, "upper(s: str) -> str"),
    bi("lower", B::Lower, "lower(s: str) -> str"),
    bi("replace", B::Replace, "replace(s: str, from: str, to: str) -> str"),
    bi("starts_with", B::StartsWith, "starts_with(s: str, prefix: str) -> bool"),
    bi("ends_with", B::EndsWith, "ends_with(s: str, suffix: str) -> bool"),
    bi("to_str", B::ToStr, "to_str(x: any) -> str"),
    bi("parse_int", B::ParseInt, "parse_int(s: str) -> int?"),
    bi("parse_float", B::ParseFloat, "parse_float(s: str) -> float?"),
    bi("code", B::Code, "code(s: str, i: int) -> int"),
    bi("chr", B::Chr, "chr(code: int) -> str"),
    bi("byte_len", B::ByteLen, "byte_len(s: str) -> int"),
    bi("byte_at", B::ByteAt, "byte_at(s: str, i: int) -> int"),
    bi("byte_slice", B::ByteSlice, "byte_slice(s: str, lo: int, hi: int) -> str"),
    bi("fixed", B::Fixed, "fixed(x: float, digits: int) -> str"),
    bi("abs", B::Abs, "abs(x: int|float) -> same"),
    bi("min", B::Min, "min(a: int|float, b: same) -> same"),
    bi("max", B::Max, "max(a: int|float, b: same) -> same"),
    bi("pow", B::Pow, "pow(a: int|float, b: same) -> same"),
    bi("sqrt", B::Sqrt, "sqrt(x: float) -> float"),
    bi("floor", B::Floor, "floor(x: float) -> float"),
    bi("ceil", B::Ceil, "ceil(x: float) -> float"),
    bi("round", B::Round, "round(x: float) -> float"),
    bi("to_float", B::ToFloat, "to_float(x: int) -> float"),
    bi("to_int", B::ToInt, "to_int(x: float) -> int"),
    bi("sin", B::Sin, "sin(x: float) -> float"),
    bi("cos", B::Cos, "cos(x: float) -> float"),
    bi("exp", B::Exp, "exp(x: float) -> float"),
    bi("ln", B::Ln, "ln(x: float) -> float"),
    bi("atan2", B::Atan2, "atan2(y: float, x: float) -> float"),
    bi("wrap_add", B::WrapAdd, "wrap_add(a: int, b: int) -> int"),
    bi("wrap_sub", B::WrapSub, "wrap_sub(a: int, b: int) -> int"),
    bi("wrap_mul", B::WrapMul, "wrap_mul(a: int, b: int) -> int"),
    bi("checked_add", B::CheckedAdd, "checked_add(a: int, b: int) -> int?"),
    bi("checked_sub", B::CheckedSub, "checked_sub(a: int, b: int) -> int?"),
    bi("checked_mul", B::CheckedMul, "checked_mul(a: int, b: int) -> int?"),
    bi("unwrap", B::Unwrap, "unwrap(x: T?) -> T"),
    bi("is_some", B::IsSome, "is_some(x: T?) -> bool"),
    bi("trust", B::Trust, "trust(x: T) -> T"),
    eff("print", B::Print, IO, false, "print(x: any)"),
    eff("eprint", B::Eprint, IO, false, "eprint(x: any)"),
    eff("read_line", B::ReadLine, IO, false, "read_line() -> str?"),
    eff("args", B::Args, IO, false, "args() -> [str]"),
    eff("read_file", B::ReadFile, FS, true, "read_file(path: str) -> str fails"),
    eff("write_file", B::WriteFile, FS, true, "write_file(path: str, text: str) fails"),
    eff("append_file", B::AppendFile, FS, true, "append_file(path: str, text: str) fails"),
    eff("file_exists", B::FileExists, FS, false, "file_exists(path: str) -> bool"),
    eff("list_dir", B::ListDir, FS, true, "list_dir(path: str) -> [str] fails"),
    eff("remove_file", B::RemoveFile, FS, true, "remove_file(path: str) fails"),
    eff("run_cmd", B::RunCmd, PROC, true, "run_cmd(argv: [str], stdin: str) -> CmdResult fails"),
    eff("now_ms", B::NowMs, TIME, false, "now_ms() -> int"),
    eff("rand_int", B::RandInt, RAND, false, "rand_int(lo: int, hi: int) -> int"),
];

#[derive(Clone, Debug)]
pub struct HExpr {
    pub k: HK,
    pub ty: Ty,
    pub line: u32,
    /// Written inside `trust(...)`: text from outside that is used as it is on purpose.
    pub trust: bool,
    /// One clause of a condition: the branch id for true; the next one is for false.
    pub seen: Option<u32>,
}

pub type BE = Box<HExpr>;

#[derive(Clone, Debug)]
pub enum HK {
    Int(i64),
    Float(f64),
    Bool(bool),
    Str(Rc<Text>),
    NoneV,
    Some(BE),
    Local(usize),
    Hole(usize),
    Bin(BinOp, BE, BE),
    And(BE, BE),
    Or(BE, BE),
    Coalesce(BE, BE, u32),
    Not(BE),
    Neg(BE),
    BitNot(BE),
    Call(usize, Vec<HArg>),
    Builtin(B, Vec<HArg>),
    Index(BE, BE),
    Key(BE, BE),
    Field(BE, usize),
    Arr(Vec<HExpr>),
    Map(Vec<(HExpr, HExpr)>),
    Struct(usize, Vec<HExpr>),
    Variant(usize, usize, Vec<HExpr>),
    If(BE, BE, BE),
    Match(BE, Vec<(Vec<HPat>, HExpr)>, u32),
    Concat(Vec<HExpr>),
}

#[derive(Clone, Debug)]
pub enum HArg {
    Val(HExpr),
    Mut(HPlace),
    Fun(usize),
}

#[derive(Clone, Debug)]
pub struct HPlace {
    pub root: usize,
    pub root_ty: Ty,
    /// Projection and the type after it.
    pub path: Vec<(HProj, Ty)>,
    pub line: u32,
}

impl HPlace {
    pub fn ty(&self) -> &Ty {
        self.path.last().map_or(&self.root_ty, |p| &p.1)
    }
}

#[derive(Clone, Debug)]
pub enum HProj {
    Field(usize),
    Index(HExpr),
    Key(HExpr),
}

#[derive(Clone, Debug)]
pub enum HPat {
    Wild,
    Variant(usize, Vec<Option<usize>>),
    Some(Option<usize>),
    None,
    Int(i64),
    Str(Rc<Text>),
    Bool(bool),
}

#[derive(Clone, Debug)]
pub enum HS {
    Let(usize, HExpr),
    Assign(HPlace, HExpr),
    /// `x += v` on strings and arrays: appends in place when unshared.
    Append(HPlace, HExpr),
    OpAssign(HPlace, BinOp, HExpr),
    If(HExpr, Vec<HStmt>, Vec<HStmt>),
    While(HExpr, Vec<HStmt>),
    ForRange(usize, HExpr, HExpr, Vec<HStmt>, u32),
    ForArr(usize, HExpr, Vec<HStmt>, u32),
    ForMap(usize, usize, HExpr, Vec<HStmt>, u32),
    Match(HExpr, Vec<(Vec<HPat>, Vec<HStmt>)>, u32),
    Return(Option<HExpr>),
    Break,
    Continue,
    Fail(HExpr),
    /// `saved` are the variables from outside that the body changes, `keep` is what it takes to go back.
    Attempt { body: Vec<HStmt>, err: Option<usize>, els: Vec<HStmt>, saved: Vec<usize>, keep: Vec<Keep>, eff: u8, br: u32 },
    Assert(HExpr, Rc<str>),
    Expr(HExpr),
}

#[derive(Clone, Debug)]
pub struct HStmt {
    pub k: HS,
    pub line: u32,
}

#[derive(Clone, Debug)]
pub struct Slot {
    pub name: String,
    pub ty: Ty,
}

#[derive(Clone, Debug)]
pub struct HParam {
    pub ty: Ty,
    pub mutable: bool,
    /// Slot holding the entry value, when a `post` mentions `old(param)`.
    pub old: Option<usize>,
}

#[derive(Clone, Debug)]
pub struct HEx {
    pub setup: Vec<HStmt>,
    pub cond: HExpr,
    pub fails: bool,
    pub text: Rc<str>,
    pub line: u32,
}

#[derive(Clone, Debug)]
pub struct HFn {
    pub name: String,
    pub params: Vec<HParam>,
    pub ret: Ty,
    pub eff: u8,
    pub fails: bool,
    pub pre: Vec<(HExpr, Rc<str>)>,
    pub post: Vec<(HExpr, Rc<str>)>,
    pub cost: Option<(HExpr, Rc<str>)>,
    pub ex: Vec<HEx>,
    pub body: Vec<HStmt>,
    pub slots: Vec<Slot>,
    pub result: usize,
    /// Range of program-wide branch ids that belong to this function's body.
    pub br: (u32, u32),
    pub line: u32,
    pub calls: Vec<usize>,
    /// Hash of the definition's tokens, and of everything it can reach.
    pub hash: String,
    pub deep: String,
}

#[derive(Clone, Debug)]
pub struct HStruct {
    pub name: String,
    pub fields: Vec<(String, Ty)>,
}

#[derive(Clone, Debug)]
pub struct HEnum {
    pub name: String,
    pub variants: Vec<(String, Vec<Ty>)>,
}

#[derive(Clone, Debug)]
pub struct HoleInfo {
    pub name: String,
    pub ty: Ty,
    pub func: usize,
    pub at: String,
    /// Slots in scope at the hole.
    pub scope: Vec<usize>,
}

#[derive(Clone, Debug, Default)]
pub struct Prog {
    pub files: Vec<String>,
    pub structs: Vec<HStruct>,
    pub enums: Vec<HEnum>,
    pub fns: Vec<HFn>,
    pub holes: Vec<HoleInfo>,
    pub branches: Vec<Way>,
    /// What happens when the program runs, once somebody asked.
    pub met: std::cell::OnceCell<crate::verify::Met>,
    /// Find that out with fewer runs.
    pub brief: std::cell::Cell<bool>,
    /// What sets it apart from the version that it is compared with.
    pub fresh: std::cell::OnceCell<crate::verify::Fresh>,
    /// Input that the project has for its tests, as lines.
    pub samples: std::cell::OnceCell<Vec<Vec<Vec<u8>>>>,
}

/// One way that running code can go, for coverage.
#[derive(Clone, Debug)]
pub struct Way {
    pub line: u32,
    pub name: &'static str,
    /// The clause, loop, arm or `??` that decides.
    pub at: Span,
    /// For a clause: what it said, and its text.
    pub said: Option<(bool, Rc<str>)>,
}

pub const LINE_BITS: u32 = 22;

impl Prog {
    pub fn find(&self, name: &str) -> Option<usize> {
        self.fns.iter().position(|f| f.name == name)
    }
    /// Lines carry their file in the high bits.
    pub fn at(&self, line: u32) -> String {
        format!("{}:{}", self.files.get((line >> LINE_BITS) as usize).map_or("?", |s| s), line & ((1 << LINE_BITS) - 1))
    }
    pub fn ty(&self, t: &Ty) -> String {
        match t {
            Ty::Int => "int".into(),
            Ty::Float => "float".into(),
            Ty::Bool => "bool".into(),
            Ty::Str => "str".into(),
            Ty::Unit => "nothing".into(),
            Ty::Arr(t) => format!("[{}]", self.ty(t)),
            Ty::Map(k, v) => format!("{{{}: {}}}", self.ty(k), self.ty(v)),
            Ty::Opt(t) => format!("{}?", self.ty(t)),
            Ty::Struct(i) => self.structs[*i].name.clone(),
            Ty::Enum(i) => self.enums[*i].name.clone(),
            Ty::Err => "unknown".into(),
        }
    }
    pub fn sig(&self, f: &HFn) -> String {
        let ps: Vec<String> = f
            .params
            .iter()
            .enumerate()
            .map(|(i, p)| format!("{}{}: {}", if p.mutable { "mut " } else { "" }, f.slots[i].name, self.ty(&p.ty)))
            .collect();
        let mut s = format!("fn {}({})", f.name, ps.join(", "));
        if f.ret != Ty::Unit {
            s += &format!(" -> {}", self.ty(&f.ret));
        }
        if f.eff != 0 {
            s += &format!(" uses {}", effect_names(f.eff).join(", "));
        }
        if f.fails {
            s += " fails";
        }
        s
    }
    /// Every function reachable from `f`, including `f`.
    pub fn reach(&self, f: usize) -> Vec<usize> {
        let mut seen = vec![f];
        let mut i = 0;
        while i < seen.len() {
            for &c in &self.fns[seen[i]].calls {
                if !seen.contains(&c) {
                    seen.push(c);
                }
            }
            i += 1;
        }
        seen
    }
}
