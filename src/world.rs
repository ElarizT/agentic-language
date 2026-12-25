//! Every effect goes through `World`: the real one, a recorded one, or a virtual one.
use crate::interp::Stop;
use crate::json::{obj, J};
use crate::value::FastHash;
use std::collections::BTreeMap;
use std::hash::Hasher;
use std::io::{BufRead, IsTerminal, Write};

type By = Vec<u8>;

/// A file and its text; `None`: there is no such file.
pub type Named = (By, Option<By>);

/// What a function did, for comparing two versions of it.
#[derive(Default)]
pub struct Story {
    pub log: Vec<Req>,
    /// Files as it found them, and those that it wrote as it left them.
    pub read: Vec<Named>,
    pub wrote: Vec<Named>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Req {
    Print(By),
    Eprint(By),
    ReadLine,
    Args,
    ReadFile(By),
    WriteFile(By, By),
    AppendFile(By, By),
    FileExists(By),
    ListDir(By),
    RemoveFile(By),
    RunCmd(Vec<By>, By),
    NowMs,
    RandInt(i64, i64),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Res {
    Unit,
    Str(By),
    OptStr(Option<By>),
    Bool(bool),
    Int(i64),
    Strs(Vec<By>),
    Cmd(i64, By, By),
    Fail(String),
}

impl Req {
    pub fn json(&self) -> J {
        let s = |b: &By| J::S(b.clone());
        J::A(match self {
            Req::Print(a) => vec!["print".into(), s(a)],
            Req::Eprint(a) => vec!["eprint".into(), s(a)],
            Req::ReadLine => vec!["read_line".into()],
            Req::Args => vec!["args".into()],
            Req::ReadFile(a) => vec!["read_file".into(), s(a)],
            Req::WriteFile(a, b) => vec!["write_file".into(), s(a), s(b)],
            Req::AppendFile(a, b) => vec!["append_file".into(), s(a), s(b)],
            Req::FileExists(a) => vec!["file_exists".into(), s(a)],
            Req::ListDir(a) => vec!["list_dir".into(), s(a)],
            Req::RemoveFile(a) => vec!["remove_file".into(), s(a)],
            Req::RunCmd(a, b) => vec!["run_cmd".into(), J::A(a.iter().map(s).collect()), s(b)],
            Req::NowMs => vec!["now_ms".into()],
            Req::RandInt(a, b) => vec!["rand_int".into(), J::Int(*a), J::Int(*b)],
        })
    }
}

impl Res {
    fn json(&self) -> J {
        let s = |b: &By| J::S(b.clone());
        match self {
            Res::Unit => J::Null,
            Res::Str(a) => obj(vec![("str", s(a))]),
            Res::OptStr(a) => obj(vec![("opt", a.as_ref().map_or(J::Null, s))]),
            Res::Bool(a) => obj(vec![("bool", J::Bool(*a))]),
            Res::Int(a) => obj(vec![("int", J::Int(*a))]),
            Res::Strs(a) => obj(vec![("strs", J::A(a.iter().map(s).collect()))]),
            Res::Cmd(c, o, e) => obj(vec![("code", J::Int(*c)), ("out", s(o)), ("err", s(e))]),
            Res::Fail(m) => obj(vec![("fail", m.clone().into())]),
        }
    }
    fn from(j: &J) -> Option<Res> {
        let by = |j: &J| j.bytes().map(|b| b.to_vec());
        let J::O(kv) = j else { return Some(Res::Unit) };
        let (k, v) = kv.first()?;
        Some(match (k.as_str(), v) {
            ("str", v) => Res::Str(by(v)?),
            ("opt", J::Null) => Res::OptStr(None),
            ("opt", v) => Res::OptStr(Some(by(v)?)),
            ("bool", J::Bool(b)) => Res::Bool(*b),
            ("int", J::Int(b)) => Res::Int(*b),
            ("strs", J::A(a)) => Res::Strs(a.iter().map(by).collect::<Option<_>>()?),
            ("code", J::Int(c)) => Res::Cmd(*c, by(j.get("out")?)?, by(j.get("err")?)?),
            ("fail", v) => Res::Fail(String::from_utf8_lossy(v.bytes()?).into_owned()),
            _ => return None,
        })
    }
}

pub trait World {
    fn perform(&mut self, r: &Req) -> Result<Res, Box<Stop>>;
    fn flush(&mut self) {}
    fn story(&mut self) -> Story {
        Story::default()
    }
}

pub struct Real {
    pub args: Vec<By>,
    out: Vec<u8>,
    tty: bool,
}

impl Real {
    pub fn new(args: Vec<By>) -> Real {
        Real { args, out: vec![], tty: std::io::stdout().is_terminal() }
    }
}

fn path(p: &[u8]) -> std::path::PathBuf {
    use std::os::unix::ffi::OsStrExt;
    std::ffi::OsStr::from_bytes(p).into()
}

fn why(op: &str, p: &[u8], e: std::io::Error) -> Res {
    // Rust refuses names with a null byte before the system sees them.
    let m = if e.kind() == std::io::ErrorKind::InvalidInput && e.raw_os_error().is_none() { "a null byte is not allowed here".into() } else { e.to_string() };
    let m = m.split(" (os error").next().unwrap();
    Res::Fail(format!("{} {}: {}", op, String::from_utf8_lossy(p), m))
}

impl World for Real {
    fn flush(&mut self) {
        let _ = std::io::stdout().write_all(&self.out);
        let _ = std::io::stdout().flush();
        self.out.clear();
    }
    fn perform(&mut self, r: &Req) -> Result<Res, Box<Stop>> {
        use std::os::unix::ffi::OsStrExt;
        let unit = |r: std::io::Result<()>, op: &str, p: &[u8]| r.map_or_else(|e| why(op, p, e), |_| Res::Unit);
        Ok(match r {
            Req::Print(s) => {
                self.out.extend(s);
                self.out.push(b'\n');
                if self.tty || self.out.len() > 1 << 16 {
                    self.flush();
                }
                Res::Unit
            }
            Req::Eprint(s) => {
                self.flush();
                let _ = std::io::stderr().write_all(&[&s[..], b"\n"].concat());
                Res::Unit
            }
            Req::ReadLine => {
                self.flush();
                let mut l = vec![];
                let n = std::io::stdin().lock().read_until(b'\n', &mut l).unwrap_or(0);
                if l.last() == Some(&b'\n') {
                    l.pop();
                }
                Res::OptStr(if n == 0 { None } else { Some(l) })
            }
            Req::Args => Res::Strs(self.args.clone()),
            Req::ReadFile(p) => std::fs::read(path(p)).map_or_else(|e| why("read_file", p, e), Res::Str),
            Req::WriteFile(p, d) => unit(std::fs::write(path(p), d), "write_file", p),
            Req::AppendFile(p, d) => {
                let f = std::fs::OpenOptions::new().append(true).create(true).open(path(p));
                unit(f.and_then(|mut f| f.write_all(d)), "append_file", p)
            }
            Req::FileExists(p) => Res::Bool(path(p).exists()),
            Req::ListDir(p) => match std::fs::read_dir(path(p)) {
                Ok(d) => {
                    let mut v: Vec<By> = d.flatten().map(|e| e.file_name().as_bytes().to_vec()).collect();
                    v.sort();
                    Res::Strs(v)
                }
                Err(e) => why("list_dir", p, e),
            },
            Req::RemoveFile(p) => unit(std::fs::remove_file(path(p)), "remove_file", p),
            Req::RunCmd(a, input) => {
                self.flush();
                if a.is_empty() {
                    return Ok(Res::Fail("run_cmd: empty command".into()));
                }
                use std::process::{Command, Stdio};
                let c = Command::new(path(&a[0]))
                    .args(a[1..].iter().map(|x| path(x)))
                    .stdin(Stdio::piped())
                    .stdout(Stdio::piped())
                    .stderr(Stdio::piped())
                    .spawn();
                match c {
                    Err(e) => why("run_cmd", &a[0], e),
                    Ok(mut c) => {
                        let mut si = c.stdin.take().unwrap();
                        let input = input.clone();
                        let t = std::thread::spawn(move || {
                            let _ = si.write_all(&input);
                        });
                        let o = c.wait_with_output();
                        let _ = t.join();
                        match o {
                            Ok(o) => {
                                use std::os::unix::process::ExitStatusExt;
                                let code = o.status.code().unwrap_or_else(|| 128 + o.status.signal().unwrap_or(0));
                                Res::Cmd(code as i64, o.stdout, o.stderr)
                            }
                            Err(e) => why("run_cmd", &a[0], e),
                        }
                    }
                }
            }
            Req::NowMs => {
                Res::Int(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_millis() as i64))
            }
            Req::RandInt(a, b) => {
                let mut s = [0u8; 8];
                if let Ok(mut f) = std::fs::File::open("/dev/urandom") {
                    let _ = std::io::Read::read_exact(&mut f, &mut s);
                }
                let span = b.wrapping_sub(*a) as u64;
                Res::Int(a.wrapping_add((u64::from_le_bytes(s) % span) as i64))
            }
        })
    }
}

/// Records every effect to a file, and replays what the file already holds. A run that
/// stopped at a hole or a bug continues after an edit without repeating its effects.
pub struct Session {
    real: Real,
    file: Option<std::fs::File>,
    old: Vec<(J, Res)>,
    pub pos: usize,
    pub live: usize,
    offline: bool,
}

impl Session {
    pub fn open(real: Real, p: &str, offline: bool, fork: Option<usize>) -> Result<Session, String> {
        let mut text = std::fs::read_to_string(p).unwrap_or_default();
        // A run killed mid-write leaves a partial last line.
        if !text.ends_with('\n') {
            text.truncate(text.rfind('\n').map_or(0, |i| i + 1));
        }
        let mut old = vec![];
        for (i, l) in text.lines().enumerate() {
            let r = J::parse(l).and_then(|j| match j {
                J::A(mut a) if a.len() == 2 => {
                    let r = Res::from(&a[1])?;
                    Some((a.swap_remove(0), r))
                }
                _ => None,
            });
            old.push(r.ok_or(format!("{}:{}: not a session record", p, i + 1))?);
        }
        if let Some(n) = fork {
            old.truncate(n);
        }
        let mut file = None;
        if !offline {
            let keep: usize = text.lines().take(old.len()).map(|l| l.len() + 1).sum();
            let f = std::fs::OpenOptions::new().create(true).write(true).truncate(false).open(p).map_err(|e| format!("{}: {}", p, e))?;
            f.set_len(keep as u64).map_err(|e| e.to_string())?;
            drop(f);
            file = Some(std::fs::OpenOptions::new().append(true).open(p).map_err(|e| e.to_string())?);
        }
        Ok(Session { real, file, old, pos: 0, live: 0, offline })
    }
}

impl World for Session {
    fn flush(&mut self) {
        self.real.flush()
    }
    fn perform(&mut self, r: &Req) -> Result<Res, Box<Stop>> {
        let j = r.json();
        if let Some((q, res)) = self.old.get(self.pos) {
            if *q != j {
                return Err(Box::new(Stop::Halt(obj(vec![
                    ("stopped", "diverged".into()),
                    ("effect", self.pos.into()),
                    ("recorded", q.clone()),
                    ("now", j),
                    ("hint", format!("the edited program does something else here; --fork {} keeps the effects before this one and continues live", self.pos).into()),
                ]))));
            }
            self.pos += 1;
            return Ok(res.clone());
        }
        if self.offline {
            return Err(Box::new(Stop::Halt(obj(vec![("stopped", "end_of_recording".into()), ("effect", self.pos.into()), ("now", j)]))));
        }
        let res = self.real.perform(r)?;
        self.live += 1;
        if let Some(f) = &mut self.file {
            let l = J::A(vec![j, res.json()]).text() + "\n";
            f.write_all(l.as_bytes()).map_err(|e| Box::new(Stop::Halt(obj(vec![("stopped", "session_write_failed".into()), ("msg", e.to_string().into())]))))?;
        }
        Ok(res)
    }
}

/// A deterministic world made from a seed, used by checks.
pub struct Virtual {
    seed: u64,
    n: u64,
    texts: std::rc::Rc<Vec<By>>,
    /// The lines on stdin, and how many were read.
    input: std::rc::Rc<Vec<By>>,
    line: usize,
    /// What files held before the program wrote them; `None`: there was no such file.
    first: BTreeMap<By, Option<By>>,
    files: BTreeMap<By, Option<By>>,
    log: Vec<Req>,
}

impl Virtual {
    pub fn new(seed: u64, texts: std::rc::Rc<Vec<By>>) -> Virtual {
        let mut v = Virtual::given(seed, texts, Default::default(), &[]);
        // Some first lines of texts.
        let lines = (1..=20u64).map(|i| v.h(2, &i.to_le_bytes())).take_while(|h| h % 5 != 0);
        v.input = std::rc::Rc::new(lines.map(|h| v.text(h / 5).split(|c| *c == b'\n').next().unwrap().to_vec()).collect());
        v
    }
    pub fn given(seed: u64, texts: std::rc::Rc<Vec<By>>, input: std::rc::Rc<Vec<By>>, files: &[Named]) -> Virtual {
        Virtual { seed, n: 0, texts, input, line: 0, first: BTreeMap::new(), files: files.iter().cloned().collect(), log: vec![] }
    }
    fn h(&self, tag: u8, b: &[u8]) -> u64 {
        let mut h = FastHash::default();
        h.write_u64(self.seed.wrapping_mul(31) + tag as u64);
        h.write(b);
        h.write_u64(b.len() as u64);
        h.finish() >> 7
    }
    fn text(&self, h: u64) -> By {
        self.texts[(h % self.texts.len() as u64) as usize].clone()
    }
    fn file(&mut self, p: &By) -> Option<By> {
        let f = match self.files.get(p) {
            Some(f) => f.clone(),
            None => {
                let h = self.h(1, p);
                if h % 4 == 0 { None } else { Some(self.text(h / 4)) }
            }
        };
        self.first.entry(p.clone()).or_insert_with(|| f.clone());
        self.files.insert(p.clone(), f.clone());
        f
    }
}

impl World for Virtual {
    fn story(&mut self) -> Story {
        let log = std::mem::take(&mut self.log);
        let wrote = |p: &By| log.iter().any(|r| matches!(r, Req::WriteFile(q, _) | Req::AppendFile(q, _) if q == p));
        let wrote = self.files.iter().filter(|f| f.1.is_some() && wrote(f.0)).map(|f| (f.0.clone(), f.1.clone())).collect();
        Story { log, read: std::mem::take(&mut self.first).into_iter().collect(), wrote }
    }
    fn perform(&mut self, r: &Req) -> Result<Res, Box<Stop>> {
        self.n += 1;
        let missing = |op: &str, p: &By| Res::Fail(format!("{} {}: No such file or directory", op, String::from_utf8_lossy(p)));
        if !matches!(r, Req::ReadLine | Req::Args | Req::ReadFile(_) | Req::FileExists(_) | Req::ListDir(_) | Req::NowMs | Req::RandInt(..)) {
            self.log.push(r.clone());
        }
        Ok(match r {
            Req::Print(_) | Req::Eprint(_) => Res::Unit,
            Req::ReadLine => {
                self.line += 1;
                Res::OptStr(self.input.get(self.line - 1).cloned())
            }
            Req::Args => {
                let h = self.h(3, b"");
                Res::Strs((0..h % 4).map(|i| self.text(h / 4 + i * 7)).collect())
            }
            Req::ReadFile(p) => self.file(p).map_or_else(|| missing("read_file", p), Res::Str),
            Req::WriteFile(p, d) => {
                self.files.insert(p.clone(), Some(d.clone()));
                Res::Unit
            }
            Req::AppendFile(p, d) => {
                let mut f = self.file(p).unwrap_or_default();
                f.extend(d);
                self.files.insert(p.clone(), Some(f));
                Res::Unit
            }
            Req::FileExists(p) => Res::Bool(self.file(p).is_some()),
            Req::ListDir(p) => {
                let h = self.h(4, p);
                let inside = |f: &By| f.strip_prefix(&p[..]).and_then(|f| f.strip_prefix(b"/")).map(|f| f.split(|c| *c == b'/').next().unwrap().to_vec());
                let mut known: Vec<By> = self.files.iter().filter(|f| f.1.is_some()).filter_map(|f| inside(f.0)).collect();
                known.dedup();
                if !known.is_empty() {
                    return Ok(Res::Strs(known));
                }
                if h % 4 == 0 {
                    missing("list_dir", p)
                } else {
                    Res::Strs((0..h / 4 % 4).map(|i| format!("file{}.txt", i).into_bytes()).collect())
                }
            }
            Req::RemoveFile(p) => {
                if self.file(p).is_none() {
                    missing("remove_file", p)
                } else {
                    self.files.insert(p.clone(), None);
                    Res::Unit
                }
            }
            Req::RunCmd(a, _) => {
                let h = self.h(5, a.first().map_or(b"", |a| a));
                match h % 4 {
                    0 => missing("run_cmd", a.first().unwrap_or(&vec![])),
                    1 => Res::Cmd(1, vec![], b"error\n".to_vec()),
                    _ => Res::Cmd(0, self.text(h / 4), vec![]),
                }
            }
            Req::NowMs => Res::Int(1_700_000_000_000 + self.n as i64 * 7),
            Req::RandInt(a, b) => Res::Int(a.wrapping_add((self.h(6, &self.n.to_le_bytes()) % (b.wrapping_sub(*a) as u64)) as i64)),
        })
    }
}
