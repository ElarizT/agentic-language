//! Surface syntax tree.
use crate::diag::Span;

#[derive(Clone, Debug)]
pub enum TypeExpr {
    Name(String, Span),
    Arr(Box<TypeExpr>),
    Map(Box<TypeExpr>, Box<TypeExpr>),
    Opt(Box<TypeExpr>),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum BinOp {
    Or,
    And,
    Eq,
    Ne,
    Lt,
    Le,
    Gt,
    Ge,
    BitOr,
    BitXor,
    BitAnd,
    Shl,
    Shr,
    Add,
    Sub,
    Mul,
    Div,
    Rem,
    Coalesce,
}

impl BinOp {
    pub fn text(self) -> &'static str {
        use BinOp::*;
        match self {
            Or => "||",
            And => "&&",
            Eq => "==",
            Ne => "!=",
            Lt => "<",
            Le => "<=",
            Gt => ">",
            Ge => ">=",
            BitOr => "|",
            BitXor => "^",
            BitAnd => "&",
            Shl => "<<",
            Shr => ">>",
            Add => "+",
            Sub => "-",
            Mul => "*",
            Div => "/",
            Rem => "%",
            Coalesce => "??",
        }
    }
    pub fn is_cmp(self) -> bool {
        use BinOp::*;
        matches!(self, Eq | Ne | Lt | Le | Gt | Ge)
    }
    pub fn is_bit(self) -> bool {
        use BinOp::*;
        matches!(self, BitOr | BitXor | BitAnd | Shl | Shr)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum UnOp {
    Neg,
    Not,
    BitNot,
}

#[derive(Clone, Debug)]
pub struct Expr {
    pub k: ExprKind,
    pub span: Span,
    pub paren: bool,
}

#[derive(Clone, Debug)]
pub struct Arg {
    pub mutable: bool,
    pub e: Expr,
}

#[derive(Clone, Debug)]
pub enum FPart {
    Lit(Vec<u8>),
    Expr(Expr),
}

#[derive(Clone, Debug)]
pub enum ExprKind {
    Int(i64),
    Float(f64),
    Bool(bool),
    Str(Vec<u8>),
    FStr(Vec<FPart>),
    NoneLit,
    Var(String),
    Hole(String),
    Bin(BinOp, Box<Expr>, Box<Expr>),
    Un(UnOp, Box<Expr>),
    Call(String, Span, Vec<Arg>),
    Try(Box<Expr>),
    Index(Box<Expr>, Box<Expr>),
    Field(Box<Expr>, String, Span),
    Arr(Vec<Expr>),
    Map(Vec<(Expr, Expr)>),
    Struct(String, Span, Vec<(String, Span, Expr)>),
    If(Box<Expr>, Box<Expr>, Box<Expr>),
    Match(Box<Expr>, Vec<(Vec<Pat>, Expr)>),
}

#[derive(Clone, Debug)]
pub enum PatKind {
    Wild,
    Name(String, Option<Vec<String>>),
    Int(i64),
    Str(Vec<u8>),
    Bool(bool),
}

#[derive(Clone, Debug)]
pub struct Pat {
    pub k: PatKind,
    pub span: Span,
}

pub type Block = Vec<Stmt>;

#[derive(Clone, Debug)]
pub struct Stmt {
    pub k: StmtKind,
    pub span: Span,
}

#[derive(Clone, Debug)]
pub enum ForIter {
    Range(Expr, Expr),
    Each(Expr),
}

#[derive(Clone, Debug)]
pub enum StmtKind {
    /// name, type, initialiser, is `var`, span of the `let`/`var` keyword
    Let(String, Option<TypeExpr>, Expr, bool, Span),
    Assign(Expr, Option<BinOp>, Expr),
    If(Expr, Block, Option<Block>),
    While(Expr, Block),
    For(String, Option<String>, ForIter, Block),
    Match(Expr, Vec<(Vec<Pat>, Block)>),
    Return(Option<Expr>),
    Break,
    Continue,
    Fail(Expr),
    Attempt(Block, String, Block),
    Assert(Expr),
    Expr(Expr),
}

#[derive(Clone, Debug)]
pub struct Param {
    pub name: String,
    pub ty: TypeExpr,
    pub mutable: bool,
    pub span: Span,
}

#[derive(Clone, Debug)]
pub struct Example {
    pub setup: Block,
    pub cond: Expr,
    pub fails: bool,
    pub span: Span,
}

#[derive(Clone, Debug)]
pub struct FnDef {
    pub name: String,
    pub name_span: Span,
    pub params: Vec<Param>,
    pub ret: Option<TypeExpr>,
    pub effects: Vec<(String, Span)>,
    pub fails: bool,
    /// Where ` uses x` / ` fails` would be inserted.
    pub sig_end: Span,
    pub pre: Vec<Expr>,
    pub post: Vec<Expr>,
    pub cost: Option<Expr>,
    pub ex: Vec<Example>,
    pub body: Block,
    /// Signature plus contracts, without the body.
    pub head: Span,
    pub span: Span,
}

#[derive(Clone, Debug)]
pub struct StructDef {
    pub name: String,
    pub fields: Vec<(String, TypeExpr)>,
    pub span: Span,
}

#[derive(Clone, Debug)]
pub struct EnumDef {
    pub name: String,
    pub variants: Vec<(String, Vec<TypeExpr>)>,
    pub span: Span,
}

#[derive(Clone, Debug)]
pub struct ConstDef {
    pub name: String,
    pub value: Expr,
    pub span: Span,
}

#[derive(Clone, Debug)]
pub enum Item {
    Fn(FnDef),
    Struct(StructDef),
    Enum(EnumDef),
    Const(ConstDef),
}

impl Item {
    pub fn name(&self) -> &str {
        match self {
            Item::Fn(f) => &f.name,
            Item::Struct(s) => &s.name,
            Item::Enum(s) => &s.name,
            Item::Const(s) => &s.name,
        }
    }
    pub fn span(&self) -> Span {
        match self {
            Item::Fn(f) => f.span,
            Item::Struct(s) => s.span,
            Item::Enum(s) => s.span,
            Item::Const(s) => s.span,
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct Module {
    pub items: Vec<Item>,
    pub uses: Vec<(String, Span)>,
    /// Definitions that do not parse, up to where the next one starts.
    pub broken: Vec<(String, Span)>,
}
