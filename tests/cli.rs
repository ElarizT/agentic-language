//! End-to-end tests: every test drives the real binary the way an agent would.
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

struct Dir(PathBuf);

impl Dir {
    fn new(name: &str) -> Dir {
        let d = std::env::temp_dir().join(format!("oopsie-test-{}-{}", std::process::id(), name));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        Dir(d)
    }
    fn write(&self, f: &str, s: &str) {
        fs::write(self.0.join(f), s).unwrap();
    }
    fn read(&self, f: &str) -> String {
        fs::read_to_string(self.0.join(f)).unwrap()
    }
    fn go(&self, args: &[&str], stdin: &str) -> (i32, String, String) {
        text(oopsie(&self.0, args, stdin))
    }
    fn hash(&self, f: &str, name: &str) -> String {
        let (_, out, _) = self.go(&["ctx", f, name], "");
        out.lines().next().unwrap().rsplit(' ').next().unwrap().to_string()
    }
    /// Apply one claim; returns (exit code, reply).
    fn claim(&self, claim: &str, name: &str, body: &str) -> (i32, String) {
        let h = if claim == "new" { String::new() } else { self.hash("m.oopsie", name) };
        let (c, out, _) = self.go(&["patch", "m.oopsie"], &format!("@{} {} {}\n{}", claim, name, h, body));
        (c, out)
    }
}

impl Drop for Dir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn oopsie(dir: &Path, args: &[&str], stdin: &str) -> Output {
    let mut c = Command::new(env!("CARGO_BIN_EXE_oopsie"))
        .args(args)
        .current_dir(dir)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap();
    let _ = c.stdin.take().unwrap().write_all(stdin.as_bytes());
    c.wait_with_output().unwrap()
}

fn text(o: Output) -> (i32, String, String) {
    let s = |b: Vec<u8>| String::from_utf8_lossy(&b).into_owned();
    (o.status.code().unwrap_or(-1), s(o.stdout), s(o.stderr))
}

fn root() -> &'static Path {
    Path::new(env!("CARGO_MANIFEST_DIR"))
}

fn has(out: &str, what: &str) {
    assert!(out.contains(what), "expected {:?} in:\n{}", what, out);
}

/// Interpreter and native code must print the same and exit the same.
fn agree(file: &str, args: &[&str], stdin: &str, scratch: Option<&Dir>) -> String {
    let mut seen = vec![];
    for native in [false, true] {
        let mut a = vec!["run", file];
        if native {
            a.push("--native");
        }
        let data;
        if let Some(d) = scratch {
            let s = d.0.join("data");
            let _ = fs::remove_dir_all(&s);
            fs::create_dir(&s).unwrap();
            data = s.to_str().unwrap().to_string();
            a.extend(["--", &data]);
        } else {
            a.push("--");
            a.extend(args);
        }
        let (c, out, err) = text(oopsie(root(), &a, stdin));
        assert!(!err.contains("C compiler"), "{}", err);
        seen.push((c, out, err));
    }
    assert_eq!(seen[0], seen[1], "{}: interpreter (left) and native (right) disagree", file);
    seen.pop().unwrap().1
}

#[test]
fn backends_agree_on_core() {
    let out = agree("tests/programs/core.oopsie", &[], "", None);
    has(&out, "failed(too big: 3) r=0 log=[]");
    has(&out, "[[0, 2, 4, 6], [0, 1, -5, 3], [0, 0, 0, 0]]");
}

#[test]
fn backends_agree_on_maps() {
    let out = agree("tests/programs/maps.oopsie", &[], "", None);
    has(&out, "{\"x\": {3: [\"p!\", \"q\"]}}");
}

#[test]
fn backends_agree_when_calls_fail_midway() {
    let out = agree("tests/programs/leaks.oopsie", &[], "", None);
    has(&out, "no 2 [\"a\", \"b\", \"c\"]");
}

#[test]
fn backends_agree_on_effects_and_rollback() {
    let d = Dir::new("effects");
    let out = agree("tests/programs/effects.oopsie", &[], "l1\nl2", Some(&d));
    has(&out, "undone: changed my mind\n");
    has(&out, "/a: A\n");
    has(&out, "line l2\n");
}

#[test]
fn backends_agree_on_traps() {
    let d = Dir::new("traps");
    let bodies = [
        ("index", "let xs = [1, 2]\nprint(xs[2])"),
        ("index", "var xs = [1, 2]\nxs[-1] = 1"),
        ("overflow", "print(9223372036854775807 + len([1]))"),
        ("overflow", "print(4611686018427387904 * 2)"),
        ("overflow", "print(to_int(1e19))"),
        ("overflow", "print(abs(-9223372036854775807 - 1))"),
        ("div_zero", "print(1 / len(\"\"))"),
        ("div_zero", "print(1 % len(\"\"))"),
        ("assert", "assert 1 + 1 == 3"),
        ("unwrap", "let o: int? = none\nprint(unwrap(o))"),
        ("range", "print(slice(\"abc\", 2, 1))"),
        ("range", "print(1 << 64)"),
        ("range", "print(chr(55296))"),
        ("range", "print(fill(-1, 0))"),
        ("key", "let m = {\"a\": 1}\nprint(m[\"b\"])"),
        ("pre", "print(positive(0))"),
        ("depth", "print(down(0))"),
    ];
    for (i, (kind, body)) in bodies.iter().enumerate() {
        let f = format!("{}.oopsie", i);
        d.write(&f, &format!("fn positive(n: int) -> int\n  pre n > 0\n{{ return n }}\nfn down(n: int) -> int {{ return down(n + 1) + 1 }}\nfn main() uses io {{\nprint(\"before\")\n{}\n}}\n", body));
        let (c, out, err) = d.go(&["run", &f], "");
        let (nc, nout, nerr) = d.go(&["run", "--native", &f], "");
        assert_eq!((c, nc, out.as_str()), (4, 4, nout.as_str()), "{}\n{}\n{}", body, err, nerr);
        has(&err, &format!("\"trap\":\"{}\"", kind));
        has(&nerr, &format!("\"trap\":\"{}\"", kind));
        if *kind == "depth" {
            continue;
        }
        // The same place, too (a broken `pre` is reported at the call or at the function).
        if *kind != "pre" {
            let at = |s: &str| s.split("\"at\":\"").nth(1).unwrap().split('"').next().unwrap().to_string();
            assert_eq!(at(&err), at(&nerr), "{}", body);
        }
    }
}

#[test]
fn the_spec_example_works() {
    let d = Dir::new("spec");
    let (c, spec, _) = d.go(&["spec"], "");
    assert_eq!(c, 0);
    let code = spec.split("```oopsie\n").nth(1).unwrap().split("```").next().unwrap();
    d.write("s.oopsie", code);
    let (c, out, _) = d.go(&["check", "s.oopsie"], "");
    assert_eq!(c, 0, "{}", out);
    for native in [&["run", "s.oopsie"][..], &["run", "--native", "s.oopsie"]] {
        let _ = fs::remove_file(d.0.join("stock.txt"));
        let (c, out, err) = d.go(native, "");
        assert_eq!((c, out.as_str()), (0, ""), "{}", err);
        assert_eq!(d.read("stock.txt"), "2 items, first nut\n");
    }
    // The spec has to stay small enough to live in a context window.
    assert!(spec.len() < 9100, "the spec grew to {} bytes", spec.len());
    assert!(d.go(&["spec", "claims"], "").1.contains("@same name hash"));
}

const TILL: &str = r#"// What is in the till.
struct Till { sum: int, log: [str] }

// Coins go in.
fn put(mut t: Till, n: int) -> str fails {
  if n <= 0 { fail "amount" }
  t.sum += n
  push(mut t.log, f"put {n}")
  return f"sum {t.sum}"
}

fn answer(mut t: Till, line: str) -> str fails {
  let w = split(line, " ")
  if len(w) != 2 { fail "syntax" }
  let n = parse_int(w[1]) ?? 0
  match w[0] {
    "put" => return put(mut t, n)?
    _ => fail "unknown"
  }
}

fn main() uses io {
  var t = Till { sum: 0, log: [] }
  while true {
    match read_line() {
      none => break
      some(line) => { attempt { print(answer(mut t, line)?) } else e { print(f"error: {e}") } }
    }
  }
}
"#;

#[test]
fn edits_by_line_show_what_changed() {
    let d = Dir::new("edit");
    d.write("main.oopsie", TILL);
    let edit = |t: &str| {
        let (c, out, err) = d.go(&["edit", "main.oopsie"], t);
        assert_eq!(err, "");
        (c, out)
    };
    // Nobody can know the numbers before they were shown.
    let (c, out) = edit("put.2: if n < 0 { fail \"amount\" }\n");
    assert!(c == 1 && out.contains("haven't seen") && out.contains("2    if n <= 0 { fail \"amount\" }\n"), "{}", out);
    assert_eq!(d.read("main.oopsie"), TILL);
    let (c, out, _) = d.go(&["show", "main.oopsie"], "");
    assert!(c == 0 && out.contains("   // Coins go in.\n1  fn put(") && out.contains("\n1  fn main()"), "{}", out);

    // Numbers mean the lines as shown, in whatever order the edits come. What is wrong is saved too.
    let (c, out) = edit("answer.6+ \"take\" => return take(mut t, n)?\nput.4:\nput.3: let was = t.sum\nt.sum = was + n\nput.2+\n  // More than nothing.\n");
    assert!(c == 2 && out.contains("saved, but it does NOT compile") && out.contains("answer.7: ") && out.contains("`take`"), "{}", out);
    let put = "fn put(mut t: Till, n: int) -> str fails {\n  if n <= 0 { fail \"amount\" }\n  // More than nothing.\n  let was = t.sum\n  t.sum = was + n\n  return f\"sum {t.sum}\"\n}\n";
    assert!(d.read("main.oopsie").contains(put), "{}", d.read("main.oopsie"));

    // Only the missing part is sent. The difference is to the version before all edits.
    let take = "// Coins go out.\nfn take(mut t: Till, n: int) -> str fails {\n  if n <= 0 { fail \"amount\" }\n  t.sum -= n\n  return f\"sum {t.sum}\"\n}\n";
    let (c, out) = edit(take);
    assert!(c == 0 && out.contains("saved. compiles\n") && out.contains("Is each of them wanted?"), "{}", out);
    assert!(out.contains("   base: error: unknown\n   now:  sum -") && out.contains("   base: error: unknown\n   now:  error: amount\n"), "{}", out);
    assert!(d.read("main.oopsie").ends_with(&format!("}}\n\n{}", take)));

    // What was said is not said again, what is new is.
    let (c, out) = edit("take.3: if t.sum < n { fail \"empty\" }\n  t.sum -= n\n");
    assert!(c == 0 && out.contains("now:  error: empty") && !out.contains("now:  error: amount") && out.contains("have seen before"), "{}", out);
    let (c, all, _) = d.go(&["diff", "main.oopsie"], "");
    assert!(c == 0 && all.contains("now:  error: empty") && all.contains("now:  error: amount") && !all.contains("seen before"), "{}", all);
    assert_eq!(d.go(&["diff", "main.oopsie", "--strict"], "").0, 1);

    // A crash is always shown, with its address.
    let (_, out) = edit("take.3: let x = 1 / (t.sum - n)\n  if t.sum < n { fail \"empty\" }\n");
    assert!(out.contains("CRASHES at take.3: "), "{}", out);
    let (_, out) = edit("take.4+ let y = 2\n");
    assert!(out.contains("CRASHES at take.3: "), "{}", out);
    let (c, _) = edit("take.3:\ntake.5:\n");
    assert_eq!(c, 0);

    // A base from yesterday may belong to another task.
    assert!(!d.go(&["diff", "main.oopsie"], "").1.contains("hours old"));
    let base = fs::File::options().write(true).open(d.0.join(".oopsie/base-main.json")).unwrap();
    base.set_modified(std::time::SystemTime::now() - std::time::Duration::from_secs(30 * 3600)).unwrap();
    assert!(d.go(&["diff", "main.oopsie"], "").1.contains("the base is 30 hours old"));

    // From here on there is nothing to report.
    assert_eq!(d.go(&["accept", "main.oopsie"], "").0, 0);
    let (c, out) = edit("answer.4: let n = parse_int(w[1]) ?? (1 - 1)\n");
    assert!(c == 0 && out.contains("main: no difference to the base"), "{}", out);
    assert_eq!(d.go(&["diff", "main.oopsie", "--strict"], "").0, 0);
}

#[test]
fn edits_that_make_no_sense_change_nothing() {
    let d = Dir::new("edit-no");
    d.write("main.oopsie", TILL);
    d.go(&["show", "main.oopsie"], "");
    let no = |t: &str, why: &str| {
        let before = d.read("main.oopsie");
        let (c, out, err) = d.go(&["edit", "main.oopsie"], t);
        assert!(c == 1 && out.starts_with("NOT applied: ") && out.contains(why), "{}\n{}{}", t, out, err);
        assert_eq!(d.read("main.oopsie"), before);
    };
    no("", "is empty");
    no("  t.sum += 1\n", "line 1 is `t.sum += 1`");
    no("put.9: x\n", "`put` has lines 1 to 6, not 9");
    no("puts.1: x\n", "there is no `puts`; there are Till, put, answer, main");
    no("put.2-3: x\nput.3+ y\nput.3: z\n", "touch the same line");
    no("put.2: x\ndelete put\n", "by line and also as a whole");
    no("fn put(mut t: Till, n: int) -> str fails {\n  return \"\"\n", "line 2 of this: a `{` is not closed");
    // Somebody else has changed it: line 3 is another one now, but line 5 can still be found.
    d.write("main.oopsie", &TILL.replace("  t.sum += n\n", "  // Counts.\n  t.sum += n + 0\n"));
    no("put.3: t.sum += 2 * n\n", "has changed since you saw it. This is what it is now\n1  fn put");
    d.write("main.oopsie", &TILL.replace("  t.sum += n\n", "  // Counts.\n  // Twice.\n  t.sum += n\n"));
    let (c, out, _) = d.go(&["edit", "main.oopsie"], "put.7: return f\"now {t.sum}\"\n");
    assert_eq!(c, 1, "{}", out);
    d.go(&["show", "main.oopsie", "put"], "");
    let (c, out, _) = d.go(&["edit", "main.oopsie"], "put.7: return f\"now {t.sum}\"\n");
    assert!(c == 0 && out.contains("base: sum ") && out.contains("now:  now "), "{}", out);
}

#[test]
fn edits_reach_all_files_of_a_program() {
    let d = Dir::new("edit-files");
    d.write("main.oopsie", "use \"a.oopsie\"\n\nfn main() uses io {\n  print(twice(4))\n}\n");
    d.write("a.oopsie", "fn twice(n: int) -> int\n  ex twice(2) == 4\n{\n  return n * 2\n}\n\nfn unused() -> int { return 1 }\n");
    let (c, out, _) = d.go(&["show", "a.oopsie"], "");
    assert!(c == 0 && out.contains("== main.oopsie\n") && out.contains("== a.oopsie\n"), "{}", out);
    // The one who edits a.oopsie sees what becomes of main, and of the example.
    let (c, out, _) = d.go(&["edit", "a.oopsie"], "twice.4: return n * three()\ndelete unused\nfn three() -> int { return 3 }\n");
    assert!(c == 1 && out.contains("saved. example of twice FAILS: ex twice(2) == 4\n") && out.contains("base: 8\n   now:  12\n"), "{}", out);
    assert_eq!(d.read("a.oopsie"), "fn twice(n: int) -> int\n  ex twice(2) == 4\n{\n  return n * three()\n}\n\n\nfn three() -> int { return 3 }\n");
    let (c, out, _) = d.go(&["edit", "main.oopsie"], "twice.2: ex twice(2) == 6\nfn four() -> int { return 4 }\n");
    assert!(c == 0 && out.contains("nothing calls `four`"), "{}", out);
    // A library has no `main`: what nothing calls is compared.
    d.write("lib.oopsie", "fn half(n: int) -> int { return n / 2 }\n\nfn both(a: int, b: int) -> int { return half(a) + half(b) }\n");
    d.go(&["show", "lib.oopsie"], "");
    let (c, out, _) = d.go(&["edit", "lib.oopsie"], "half.1: fn half(n: int) -> int { return n >> 1 }\n");
    assert!(c == 0 && out.contains("both: ") && !out.contains("half: "), "{}", out);
    // A new file.
    let (c, out, _) = d.go(&["edit", "new.oopsie"], "fn main() uses io {\n  print(one())\n}\nfn one() -> int { return 1 }\n");
    assert!(c == 0 && out.contains("saved. compiles"), "{}", out);
    assert_eq!(d.go(&["run", "new.oopsie"], "").1, "1\n");
}

#[test]
fn show_skips_files_already_shown_unchanged() {
    let d = Dir::new("show-dedup");
    d.write("main.oopsie", "use \"a.oopsie\"\nuse \"b.oopsie\"\n\nfn main() uses io {\n  print(fa(1) + fb(2))\n}\n");
    d.write("a.oopsie", "fn fa(n: int) -> int {\n  return n + 1\n}\n");
    d.write("b.oopsie", "fn fb(n: int) -> int {\n  return n + 2\n}\n");
    // First show prints every file of the program.
    let (c, out, _) = d.go(&["show", "main.oopsie"], "");
    assert_eq!(c, 0, "{}", out);
    assert!(out.contains("== main.oopsie\n") && out.contains("== a.oopsie\n") && out.contains("== b.oopsie\n"), "{}", out);
    assert!(!out.contains("already shown unchanged"), "{}", out);

    // Asking for each sibling file in turn does not repeat the program.
    for f in ["a.oopsie", "b.oopsie", "main.oopsie"] {
        let (c, out, _) = d.go(&["show", f], "");
        assert_eq!(c, 0, "{}", out);
        assert!(!out.contains("== main.oopsie\n") && !out.contains("fn fa(") && !out.contains("fn fb("), "{}: {}", f, out);
        has(&out, "already shown unchanged: main.oopsie, a.oopsie, b.oopsie");
        has(&out, "--all");
    }

    // Explicit definition names always print, even when already shown.
    let (c, out, _) = d.go(&["show", "a.oopsie", "fa"], "");
    assert_eq!(c, 0, "{}", out);
    assert!(out.contains("== a.oopsie\n") && out.contains("1  fn fa(n: int) -> int {"), "{}", out);
    assert!(!out.contains("already shown unchanged"), "{}", out);

    // If one file changes on disk, only that file is printed; the rest stay skipped.
    d.write("b.oopsie", "fn fb(n: int) -> int {\n  return n + 3\n}\n");
    let (c, out, _) = d.go(&["show", "main.oopsie"], "");
    assert_eq!(c, 0, "{}", out);
    assert!(out.contains("== b.oopsie\n") && out.contains("return n + 3"), "{}", out);
    assert!(!out.contains("== main.oopsie\n") && !out.contains("== a.oopsie\n"), "{}", out);
    has(&out, "already shown unchanged: main.oopsie, a.oopsie");

    // `--all` prints every file again in full.
    let (c, out, _) = d.go(&["show", "main.oopsie", "--all"], "");
    assert_eq!(c, 0, "{}", out);
    assert!(out.contains("== main.oopsie\n") && out.contains("== a.oopsie\n") && out.contains("== b.oopsie\n"), "{}", out);
    assert!(!out.contains("already shown unchanged"), "{}", out);
}

#[test]
fn non_compiling_edit_replies_stay_compact() {
    let d = Dir::new("edit-trim");
    let src = "\
struct Item { a: int, b: int, c: int }
fn u1(x: Item) -> int { return x.a + x.b }
fn u2(x: Item) -> int { return x.a + x.b }
fn u3(x: Item) -> int { return x.a }
fn u4(x: Item) -> int { return x.b }
fn u5(x: Item) -> int { return x.a }
fn u6(x: Item) -> int { return x.b }
fn u7(x: Item) -> int { return x.a }
fn u8(x: Item) -> int { return x.b }
fn u9(x: Item) -> int { return x.a }
fn u10(x: Item) -> int { return x.b }
fn main() uses io {
  let x = Item { a: 1, b: 2, c: 3 }
  print(u1(x) + u2(x) + u3(x) + u4(x) + u5(x) + u6(x) + u7(x) + u8(x) + u9(x) + u10(x))
}
";
    d.write("main.oopsie", src);
    assert_eq!(d.go(&["show", "main.oopsie"], "").0, 0);

    // Change Item to drop `a` and `b`, and add lines to `main` so its line count changes while broken.
    let (c, out, _) = d.go(
        &["edit", "main.oopsie"],
        "struct Item { c: int }\nmain.2+ // shifted line 1\n  // shifted line 2\n",
    );
    assert_eq!(c, 2, "{}", out);
    has(&out, "saved, but it does NOT compile yet:\n");
    // No renumbered function dump while non-compiling, and no echoed source lines.
    assert!(!out.contains("`main` now:"), "{}", out);
    assert!(!out.contains("    fn u1(") && !out.contains("    return x.a"), "{}", out);
    // Repeated `(fields: c)` hint appears only once.
    assert_eq!(out.matches("(fields: c)").count(), 1, "{}", out);
    // Multiple errors on the same line are joined with `; ` rather than separate `  and:` lines.
    assert!(out.contains("u1.1: Item has no field `a` (fields: c); Item has no field `b`\n"), "{}", out);
    assert!(!out.contains("  and:"), "{}", out);
    // Remaining errors beyond the 8-line cap name the unshown definitions.
    has(&out, "... and ");
    has(&out, "(in u9, u10, main)");

    // `seen` was still updated for the shifted `main`, so line-addressed edits on the new line numbers work.
    let (c, out, _) = d.go(&["edit", "main.oopsie"], "struct Item { a: int, b: int, c: int }\nmain.3: // shifted line 2 edited\n");
    assert_eq!(c, 0, "{}", out);
    has(&out, "saved. compiles");
}

#[test]
fn std_passes_its_own_check() {
    let (c, out, _) = text(oopsie(root(), &["check", "std/json.oopsie"], ""));
    assert_eq!(c, 0, "{}", out);
}

const DEDUP: &str = "fn dedup(xs: [int]) -> [int]
  post len(result) <= len(xs)
  ex dedup([1, 1, 2]) == [1, 2]
{
  var out: [int] = []
  for x in xs {
    if !contains(out, x) { push(mut out, x) }
  }
  return out
}
";
const FAST: &str = "fn dedup(xs: [int]) -> [int]
  post len(result) <= len(xs)
  ex dedup([1, 1, 2]) == [1, 2]
{
  var out: [int] = []
  var seen: {int: bool} = {}
  for x in xs {
    if !contains(seen, x) {
      seen[x] = true
      push(mut out, x)
    }
  }
  return out
}
";
const MEAN: &str = "fn mean(xs: [int]) -> int
  ex mean([1, 2, 3]) == 2
{
  var t = 0
  for x in xs { t += x }
  return t / len(xs)
}
";

fn module(name: &str) -> Dir {
    let d = Dir::new(name);
    d.write("m.oopsie", &format!("{}\n{}\nfn report(xs: [int]) -> str\n  pre len(xs) > 0\n{{ return f\"{{mean(dedup(xs))}}\" }}\n", DEDUP, MEAN));
    d
}

#[test]
fn true_claims_are_applied() {
    let d = module("true");
    let (c, out) = d.claim("faster", "dedup", FAST);
    assert_eq!(c, 0, "{}", out);
    has(&d.read("m.oopsie"), "seen[x] = true");
    // A quadratic version is a correct refactor of the linear one.
    let (c, out) = d.claim("same", "dedup", DEDUP);
    assert_eq!(c, 0, "{}", out);
    let total = MEAN.replace("  ex mean([1, 2, 3]) == 2\n{", "  ex mean([1, 2, 3]) == 2\n  ex mean([]) == 0\n{\n  if len(xs) == 0 { return 0 }");
    let (c, out) = d.claim("extend", "mean", &total);
    assert_eq!(c, 0, "{}", out);
    let round = total.replace("return t / len(xs)", "return (t + len(xs) / 2) / len(xs)").replace("{\n  if", "  ex mean([1, 2]) == 2\n{\n  if");
    let (c, out) = d.claim("fix", "mean", &round);
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"callers_changed\"");
    has(&out, "report(");
    let (c, out) = d.claim("delete", "report", "");
    assert_eq!(c, 0, "{}", out);
    assert!(!d.read("m.oopsie").contains("report"));
}

#[test]
fn false_claims_are_rejected_and_change_nothing() {
    let d = module("false");
    let before = d.read("m.oopsie");
    let sorts = DEDUP.replace("var out: [int] = []", "var out: [int] = []\n  var ys = xs\n  sort(mut ys)").replace("for x in xs", "for x in ys");
    let magic = FAST.replace("!contains(seen, x)", "!contains(seen, x) || x == 7919");
    let empty = MEAN.replace("return t / len(xs)", "return if len(xs) == 0 { 0 } else { t / len(xs) }");
    let cases = [
        ("same", "dedup", sorts.as_str(), "\"counterexample\":{\"call\":\"dedup(["),
        ("same", "dedup", &magic, "dedup([7919, 7919])"),
        ("faster", "dedup", DEDUP, "not faster"),
        ("same", "dedup", "fn dedup(xs: [int]) -> [int] {\n  return xs\n}\n", "removed: post len(result) <= len(xs)"),
        ("same", "mean", &empty, "counterexample"),
        ("fix", "mean", &empty, "must add an `ex`"),
        ("same", "mean", &MEAN.replace("{\n  var", "  pre len(xs) > 0\n{\n  var"), "added: pre len(xs) > 0"),
        ("delete", "mean", "", "unknown function `mean`"),
        ("new", "mean", MEAN, "mean"),
    ];
    for (claim, name, body, why) in cases {
        let (c, out) = d.claim(claim, name, body);
        assert!(c == 1 || c == 2, "@{} {} was accepted: {}", claim, name, out);
        has(&out, "\"applied\":false");
        has(&out, why);
        assert_eq!(d.read("m.oopsie"), before);
    }
}

#[test]
fn a_refactor_that_moves_rounding_is_caught() {
    let d = Dir::new("rounding");
    let old = "fn total(prices: [int], discount: int) -> int\n  pre discount >= 0 && discount <= 100\n  ex total([100, 50], 10) == 135\n{\n  var sum = 0\n  for p in prices { sum += p }\n  return sum * (100 - discount) / 100\n}\n";
    d.write("m.oopsie", old);
    let new = old.replace("sum += p }", "sum += p * (100 - discount) / 100 }").replace("return sum * (100 - discount) / 100", "return sum");
    let (c, out) = d.claim("same", "total", &new);
    assert_eq!(c, 1);
    has(&out, "\"call\":\"total([1, 1], 1)\",\"old\":\"1\",\"new\":\"0\"");
}

#[test]
fn claims_about_code_that_never_ran_are_refused() {
    let d = Dir::new("untested");
    let old = "fn f(n: int) -> int {\n  if n * n == 7 {\n    return 1\n  }\n  return n\n}\n";
    let new = old.replace("return 1", "return 2");
    d.write("m.oopsie", old);
    let (c, out) = d.claim("same", "f", &new);
    assert_eq!(c, 1, "{}", out);
    has(&out, "\"untested\":[\"+ return 2\"");
    has(&out, "add an `ex`");
    let patch = format!("@same f {}\n{}", d.hash("m.oopsie", "f"), new);
    let (c, out, _) = d.go(&["patch", "m.oopsie", "--untested", "--deny", "untested"], &patch);
    assert_eq!(c, 1, "{}", out);
    let (c, out, _) = d.go(&["patch", "m.oopsie", "--untested"], &patch);
    assert_eq!(c, 0, "{}", out);
    // Layout and comments are not edits.
    let (c, out) = d.claim("same", "f", &new.replace("return 2\n", "// never\n    return   2\n"));
    assert_eq!(c, 0, "{}", out);
    // On one line, too.
    let old = "fn f(n: int) -> int {\n  if n * n == 7 { return 1 }\n  return n\n}\n";
    d.write("m.oopsie", old);
    let (c, out) = d.claim("same", "f", &old.replace("return 1", "return 2"));
    assert_eq!(c, 1, "{}", out);
    has(&out, "`n * n == 7` was never true, and the edit changes what runs then");
}

/// The planted bug of benchmarks/agent_ab: the old gate accepted it, because `run < 29` is one clause
/// of three, and `a && b && c` counted as covered as soon as `a` was false once.
#[test]
fn the_planted_bug_of_the_benchmark_is_refused() {
    let d = Dir::new("pack");
    let file = fs::read_to_string(root().join("benchmarks/agent_ab/tasks/pack/ref.rat")).unwrap();
    let from = file.find("fn pack(").unwrap();
    let pack = &file[from..from + file[from..].find("\n}\n").unwrap() + 3];
    assert_eq!(pack.matches("run < 29").count(), 1);
    d.write("m.oopsie", &file);
    for claim in ["same", "faster", "extend"] {
        for limit in ["run < 30", "run <= 29", "run < 28", "run < 12"] {
            let (c, out) = d.claim(claim, "pack", &pack.replace("run < 29", limit));
            assert_eq!(c, 1, "@{} {}: {}", claim, limit, out);
            has(&out, "\"counterexample\"");
        }
    }
    // The same limit in other words.
    d.write("m.oopsie", &file);
    for limit in ["run <= 28", "29 > run", "!(run >= 29)", "run != 29"] {
        let (c, out) = d.claim("same", "pack", &pack.replace("run < 29", limit));
        assert_eq!(c, 0, "{}: {}", limit, out);
    }
}

#[test]
fn every_clause_of_a_condition_must_be_seen_both_ways() {
    let d = Dir::new("clauses");
    // No generated text has 2900 equal characters, so the tests can only say that they don't know.
    let old = "fn run_at(s: str, at: int) -> int\n  pre at >= 0 && at < len(s)\n{\n  let c = code(s, at)\n  var n = 1\n  while at + n < len(s) && n < 2900 && code(s, at + n) == c { n += 1 }\n  return n\n}\n";
    let limit = |to: &str| old.replace("n < 2900", to);
    d.write("m.oopsie", old);
    for (new, why) in [
        (limit("n < 2901"), "`n < 2900` became `n < 2901`, and no input told them apart"),
        (limit("n <= 2900"), "`n < 2900` became `n <= 2900`, and no input told them apart"),
        (limit("n < 2900 && n < 2850"), "`n < 2850` was never false"),
        (limit("true"), "`n < 2900` was never false, and the edit removes it"),
        (limit("n < 2900").replace("  var n", "  let most = 2950\n  var n").replace("2900", "most"), "was never false"),
    ] {
        for claim in ["same", "extend"] {
            let (c, out) = d.claim(claim, "run_at", &new);
            assert_eq!(c, 1, "{}: {}", why, out);
            has(&out, why);
            assert_eq!(d.read("m.oopsie"), old);
        }
    }
    // An edit elsewhere is accepted, and says what stays untested.
    let (c, out) = d.claim("same", "run_at", &old.replace("n += 1", "n = 1 + n"));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"one_sided\":[\"`n < 2900` was never false\"]");
    has(&d.go(&["check", "m.oopsie"], "").1, "m.oopsie:6 `n < 2900` never false");

    // A limit may also move in the `let` or `const` that names it.
    for def in ["  let most = 2900\n", ""] {
        let head = if def.is_empty() { "const most: int = 2900\n" } else { "" };
        let old = limit("n < most").replace("  var n", &format!("{}  var n", def));
        d.write("m.oopsie", &format!("{}{}", head, old));
        let mut patch = format!("@same run_at {}\n{}", d.hash("m.oopsie", "run_at"), old.replace("2900", "2901").replace("n += 1", "n = n + 1"));
        if !head.is_empty() {
            patch = format!("@change most {}\n{}{}", d.hash("m.oopsie", "most"), head.replace("2900", "2901"), patch);
        }
        let (c, out, _) = d.go(&["patch", "m.oopsie"], &patch);
        assert_eq!(c, 1, "{}", out);
        has(&out, "`n < most` was never false, and the edit changes `most`");
    }

    // The edited clause came out both ways, but another one always decided.
    let old = "fn odd(a: int, b: int) -> int {\n  if a > 3 && b % 3 == 5 { return 1 }\n  return 0\n}\n";
    d.write("m.oopsie", old);
    let (c, out) = d.claim("same", "odd", &old.replace("a > 3", "a < 3"));
    assert_eq!(c, 1, "{}", out);
    has(&out, "`b % 3 == 5` was never true, so nothing shows what `a < 3` does");

    // Both forms came out both ways, but never on the one value where they differ.
    let old = "fn big(n: int) -> bool {\n  return n / 7 * 7 > 123456\n}\n";
    d.write("m.oopsie", old);
    let (c, out) = d.claim("same", "big", &old.replace("> 123456", "> 123457"));
    assert_eq!(c, 1, "{}", out);
    has(&out, "became `n / 7 * 7 > 123457`, and no input told them apart");
}

const LATEST: &str = "// For each time, how many of the times lie at most `w` before it.
fn latest(ts: [int], w: int) -> [int]
  pre w >= 0 && w < 1000
{
  var out: [int] = []
  for t in ts {
    var n = 0
    for u in ts { if u <= t && u >= t - w { n += 1 } }
    push(mut out, n)
  }
  return out
}
";
const WINDOW: &str = "fn latest(ts: [int], w: int) -> [int]
  pre w >= 0 && w < 1000
{
  var xs = ts
  sort(mut xs)
  var seen: {int: int} = {}
  var lo = 0
  var hi = 0
  for x in xs {
    while hi < len(xs) && xs[hi] <= x { hi += 1 }
    while lo < hi && xs[lo] < x - w { lo += 1 }
    seen[x] = hi - lo
  }
  var out: [int] = []
  for t in ts { push(mut out, get(seen, t) ?? 0) }
  return out
}
";

/// The benchmark's agents wrote `while lo < hi && xs[lo] < ...` and `?? 0`. Both are never needed there,
/// so the old gate refused the edits as untested, and the agents got through by deleting the guards.
#[test]
fn a_guard_that_is_never_needed_is_no_reason_to_refuse() {
    let d = Dir::new("guards");
    d.write("m.oopsie", LATEST);
    let (c, out) = d.claim("faster", "latest", WINDOW);
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"guards\":[\"`lo < hi` was never false\",\"the default of `get(seen, t) ?? 0` was never used\"]");

    // Deleting a guard is not a clean patch, however the claim is worded.
    let bare = WINDOW.replace("lo < hi && ", "");
    let index = WINDOW.replace("get(seen, t) ?? 0", "seen[t]");
    for claim in ["same", "extend"] {
        for (new, why) in [(&bare, "`lo < hi` was never false, but it guards `xs[lo]`"), (&index, "the default of `get(seen, t) ?? 0` was never used, but it guards `seen[t]`")] {
            for more in [&[][..], &["--untested"]] {
                let patch = format!("@{} latest {}\n{}", claim, d.hash("m.oopsie", "latest"), new);
                let (c, out, _) = d.go(&[&["patch", "m.oopsie"], more].concat(), &patch);
                assert_eq!(c, 1, "{}", out);
                has(&out, &format!("\"removed_guards\":[\"{}\"]", why));
                has(&out, "the edit removes a guard");
                assert!(!out.contains("\"applied\":true"), "{}", out);
            }
        }
    }
    // Moving its edge is refused as well, and so is another default.
    for (from, to) in [("lo < hi &&", "lo <= hi &&"), ("lo < hi &&", "lo < hi + 1 &&"), ("t) ?? 0", "t) ?? 1")] {
        let (c, out) = d.claim("same", "latest", &WINDOW.replace(from, to));
        assert_eq!(c, 1, "{}", out);
        has(&out, "\"untested\":[");
    }
    // Written another way it is still there.
    let turned = WINDOW.replace("while lo < hi && xs[lo] < x - w { lo += 1 }", "while true {\n      if lo >= hi { break }\n      if xs[lo] >= x - w { break }\n      lo += 1\n    }");
    let (c, out) = d.claim("same", "latest", &turned);
    assert_eq!(c, 0, "{}", out);
    d.write("m.oopsie", WINDOW);
    // With other names, too, it can't be told from a new algorithm. That is accepted, but not silently.
    let renamed = |text: &str| text.replace("lo ", "first ").replace("[lo]", "[first]").replace("- lo", "- first");
    let (c, out) = d.claim("same", "latest", &renamed(&bare));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"removed_guards\":[\"`lo < hi` was never false; it guarded `xs[lo]`, which the edit rewrites\"]");
    d.write("m.oopsie", WINDOW);
    // `@change` may remove it, and says so.
    let (c, out) = d.claim("change", "latest", &bare);
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"removed_guards\":[");
}

/// Programs from before the language was renamed: files ending in `.rat` that use `std/json.rat`.
#[test]
fn files_with_the_old_ending_still_work() {
    let d = Dir::new("oldending");
    d.write("main.rat", "use \"std/json.rat\"\nuse \"part.rat\"\n\nfn main() uses io { print(json_text(JStr(to_str(two())))) }\n");
    d.write("part.rat", "use \"std/json.oopsie\"\n\nfn two() -> int { return 2 }\n\nfn quoted(s: str) -> str { return json_text(JStr(s)) }\n");
    let (c, out, err) = d.go(&["run", "main.rat"], "");
    assert_eq!((c, out.trim()), (0, "\"2\""), "{}", err);
    let (_, ls, _) = d.go(&["ls", "part.rat"], "");
    let hash = &ls.lines().find(|l| l.contains("fn two(")).unwrap()[..10];
    let (c, out, _) = d.go(&["patch", "part.rat"], &format!("@change two {}\nfn two() -> int {{ return 3 }}\n", hash));
    assert_eq!(c, 0, "{}", out);
    d.write("alone.rat", "fn main() uses io { print(two()) }\n");
    let (_, out, _) = d.go(&["check", "alone.rat"], "");
    assert!(out.contains("it is defined in part.rat"), "{}", out);
}

/// The 27 patches that agents submitted in benchmarks/agent_ab. The gate had refused 12; 5 of those were
/// right edits with a true claim. `ab.py replay` also runs the hidden tests on them.
#[test]
fn the_recorded_patches_of_the_benchmark() {
    let mut submitted = 0;
    let mut refused = vec![];
    for run in fs::read_dir(root().join("benchmarks/agent_ab/results")).unwrap() {
        let run = run.unwrap();
        for f in fs::read_dir(run.path()).into_iter().flatten() {
            let f = f.unwrap().path();
            // Without `.before`, the patch named a file that isn't there.
            let Some(patch) = f.to_str().unwrap().strip_suffix(".before") else { continue };
            let d = Dir::new(&format!("replay{}", submitted));
            // `byte` has a new name since then, so some hashes differ too. See translate.py.
            let (old, mut text) = (fs::read_to_string(&f).unwrap(), fs::read_to_string(patch).unwrap().replace("byte(", "code("));
            let hashes = |program: &str| {
                d.write("main.oopsie", program);
                let (_, out, _) = d.go(&["ls", "main.oopsie"], "");
                out.lines().map(|l| l[..10].to_string()).collect::<Vec<_>>()
            };
            for (was, is) in hashes(&old).iter().zip(&hashes(&old.replace("byte(", "code("))) {
                text = text.replace(was, is);
            }
            let (_, out, _) = d.go(&["patch", "main.oopsie"], &text);
            submitted += 1;
            if !out.contains("\"applied\":true") {
                let why = ["not faster", "differs on an input the old version handled", "\"error\":\"check\"", "patch_syntax"];
                let why = why.iter().find(|w| out.contains(**w)).unwrap_or_else(|| panic!("{}: {}", patch, out));
                refused.push(format!("{}: {}", run.file_name().to_str().unwrap(), why));
            }
        }
    }
    refused.sort();
    assert_eq!(submitted, 26);
    assert_eq!(refused, [
        "busiest-ratchet-patch-4: \"error\":\"check\"",
        "busiest-ratchet-patch-4: not faster",
        "busiest-ratchet-patch-5: not faster",
        "busiest-ratchet-patch-5: patch_syntax",
        "pack-ratchet-patch-2: differs on an input the old version handled",
        "pack-ratchet-patch-5: \"error\":\"check\"",
    ]);
}

#[test]
fn an_early_exit_can_be_a_guard_but_not_new_behaviour() {
    let d = Dir::new("exits");
    let old = "fn first(xs: [int]) -> int\n  pre len(xs) > 0\n{\n  var m = 0\n  for i in 0..len(xs) { if xs[i] < xs[m] { m = i } }\n  let k = m\n  return xs[k]\n}\n";
    d.write("m.oopsie", old);
    let with = |line: &str| old.replace("  let k = m\n", &format!("  let k = m\n  {}\n", line));
    let (c, out) = d.claim("same", "first", &with("if k >= len(xs) { return 0 }"));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"guards\":[\"`k >= len(xs)` was never true\"]");
    d.write("m.oopsie", old);
    for line in [
        // A special case, not a guard: a number of its own, or work of its own.
        "if xs[k] == 987654 { return 0 }",
        "if k > 5000 { return 0 }",
        "if k >= len(xs) { return xs[0] * 2 }",
        "if k >= len(xs) {\n    m = 7\n    return m\n  }",
    ] {
        let (c, out) = d.claim("same", "first", &with(line));
        assert_eq!(c, 1, "{}: {}", line, out);
        assert!(out.contains("\"untested\"") || out.contains("counterexample"), "{}", out);
    }
}

#[test]
fn what_is_proven_unreachable_needs_no_test() {
    let d = Dir::new("dead");
    let old = "fn f(xs: [int], m: {str: int}) -> int {\n  var t = 0\n  for i in 0..len(xs) {\n    if i < len(xs) { t = wrap_add(t, xs[i]) }\n  }\n  for k in keys(m) { t = wrap_add(t, get(m, k) ?? 0) }\n  return t\n}\n";
    d.write("m.oopsie", old);
    // The clause that can't be false and the default that can't be used are not gaps.
    let (_, out, _) = d.go(&["check", "m.oopsie"], "");
    assert!(!out.contains("gaps"), "{}", out);
    // Without them, nothing is lost.
    let (c, out) = d.claim("same", "f", &old.replace("if i < len(xs) { t = wrap_add(t, xs[i]) }", "t = wrap_add(t, xs[i])").replace("get(m, k) ?? 0", "m[k]"));
    assert_eq!(c, 0, "{}", out);
    assert!(!out.contains("guard"), "{}", out);
    // A changed `m` or `xs` ends what was known about it.
    let shrinks = "fn g(ys: [int]) -> int {\n  var xs = ys\n  var t = 0\n  for i in 0..len(xs) {\n    if i < len(xs) { t += 1 }\n    let _ = pop(mut xs)\n  }\n  return t\n}\n";
    d.write("m.oopsie", shrinks);
    let (c, out) = d.claim("same", "g", &shrinks.replace("if i < len(xs) { t += 1 }", "t += 1"));
    assert_eq!(c, 1, "{}", out);
    has(&out, "counterexample");
}

#[test]
fn cached_verdicts_do_not_go_stale() {
    let d = Dir::new("cache");
    let f = "fn a(n: int) -> int { return n / 2 }\nfn b(n: int) -> int {\n  if n * n == 7 { return 1 }\n  return n\n}\n";
    d.write("m.oopsie", f);
    has(&d.go(&["check", "m.oopsie"], "").1, "m.oopsie:3 `n * n == 7` never true");
    d.write("m.oopsie", &format!("// a new first line\n{}", f));
    let out = d.go(&["check", "m.oopsie"], "").1;
    has(&out, "m.oopsie:4 `n * n == 7` never true");
    has(&out, "\"reused\":1");
}

const FLOW: &str = "const ALLOWED: [str] = [\"ls\", \"wc\"]
struct Job { name: str, argv: [str] }
enum Out { Word(str), Nothing }
fn wrap(s: str) -> Out { return if s == \"\" { Nothing } else { Word(s) } }
fn fill_in(mut x: str, with: str) { x = with }
fn deny(s: str) fails { fail \"not \" + s }
fn safe(s: str) -> bool { return !contains(s, \"/\") && !starts_with(s, \"-\") }
fn need(s: str) fails { if !safe(s) { fail \"no\" } }
fn pick(js: [Job]) -> str { for j in js { return j.name }; return \"\" }
fn main() uses io, fs, proc fails {
  let line = read_line() ?? \"\"
  let clean = args()[0]
";

#[test]
fn outside_text_cannot_steer_commands_or_paths() {
    let d = Dir::new("flow");
    for (file, code) in [(include_str!("flow/refused.txt"), 2), (include_str!("flow/accepted.txt"), 0)] {
        for body in file.lines().filter(|l| !l.starts_with('#') && !l.is_empty()) {
            d.write("m.oopsie", &format!("{}  {}\n}}\n", FLOW, body));
            let (c, out, _) = d.go(&["check", "m.oopsie"], "");
            assert_eq!(c, code, "{}\n{}", body, out);
            if code == 2 {
                assert_eq!(out.matches("\"code\"").count(), out.matches("\"E130\"").count(), "{}\n{}", body, out);
            }
        }
    }
}

#[test]
fn trusting_text_is_a_promise_taken_back() {
    let d = Dir::new("trust");
    let old = "fn show(f: str) -> str uses proc fails {\n  return run_cmd([\"cat\", \"--\", f], \"\")?.out\n}\nfn main() uses proc, io fails { print(show(read_line() ?? \"\")?) }\n";
    let show = old.split("fn main").next().unwrap().replace("\"--\", f", "trust(f)");
    d.write("m.oopsie", old);
    let (c, out) = d.claim("same", "show", &show);
    assert_eq!(c, 1, "{}", out);
    has(&out, "added: trust(...)");
    let patch = format!("@change show {}\n{}", d.hash("m.oopsie", "show"), show);
    let (c, out, _) = d.go(&["patch", "m.oopsie", "--deny", "trust"], &patch);
    assert_eq!(c, 1, "{}", out);
    has(&out, "adds `trust(...)`");
    let (c, out, _) = d.go(&["patch", "m.oopsie"], &patch);
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"weakened\":[\"added: trust(...)\"]");
    has(&d.go(&["check", "m.oopsie"], "").1, "\"trusted\":[\"m.oopsie:2\"]");
    // Without the check or the exception the edit does not compile.
    let (c, out) = d.claim("change", "show", &show.replace("trust(f)", "f"));
    assert_eq!(c, 2, "{}", out);
    has(&out, "it arrives through show at m.oopsie:4");
}

const LOOPS: &str = "fn mix(x: int) -> int { return (x * 48271 + 11) % 65537 }
fn must(x: int, no: int) -> int fails { if x == no { fail f\"no {x}\" }; return x }
fn bump(mut a: [int]) { for i in 0..len(a) { a[i] += 1 } }
fn sum(a: [int]) -> int { var t = 0; for x in a { t += x }; return t }
fn spin(n: int) -> int { var k = n; while k >= 0 { k = (k + 1) % 1000 }; return k }
fn climb(n: int) -> int { return if n < 0 { 0 } else { climb(n + 1) } }
";
const LOOP: &str = "fn caseN(mut said: str) uses io fails {
  var xs: [int] = []; for i in 0..100 { push(mut xs, i) }
  var m: {int: int} = {}; for x in xs { m[x % 20] = x }
  var out: [int] = []; var ys = fill(100, 3); var g = fill(100, [1, 2, 3]); var xs2 = xs
  var s = \"\"; var n = 0; var lo = 1000000; var hi = -5; var top = 0.5; var fl = 0.0; var seen = false
  BODY
  said = f\"{out} {ys} {g} {xs2} {m} {s} {n} {lo} {hi} {top} {fl} {seen}\"
}
";

#[test]
fn split_loops_change_nothing() {
    let d = Dir::new("par");
    let cases: Vec<(&str, &str)> = include_str!("par/loops.txt").lines().filter(|l| !l.starts_with('#')).map(|l| l.split_once(' ').unwrap()).collect();
    let mut src = LOOPS.to_string();
    let mut main = String::from("fn main() uses io {\n  var said = \"\"; let k = args()[0]\n");
    let mut lines = vec![];
    for (k, (_, body)) in cases.iter().enumerate() {
        src += &LOOP.replace("caseN", &format!("case{}", k)).replace("BODY", body);
        lines.push(src.lines().count() - 2);
        main += &format!("  if k == \"{0}\" {{ attempt {{ case{0}(mut said)? }} else e {{ said = e }} }}\n", k);
    }
    d.write("m.oopsie", &format!("{}{}  print(said)\n}}\n", src, main));
    let (c, out, err) = d.go(&["build", "m.oopsie", "-o", "m"], "");
    assert_eq!(c, 0, "{}{}", out, err);
    for ((split, body), line) in cases.iter().zip(&lines) {
        assert_eq!(out.contains(&format!("\"m.oopsie:{}\"", line)), *split == "yes", "{}", body);
    }
    // Split everything that may be, worth it or not.
    assert_eq!(d.go(&["build", "m.oopsie", "--emit-c", "-o", "m.c"], "").0, 0);
    let cc = Command::new("cc").args(["-O0", "-w", "-std=gnu11", "-ffp-contract=off", "-DR_WORTH=0", "m.c", "-o", "m", "-lm", "-lpthread"]).current_dir(&d.0).status();
    assert!(cc.unwrap().success());
    for (k, (_, body)) in cases.iter().enumerate() {
        let k = k.to_string();
        let (c, out, err) = d.go(&["run", "m.oopsie", &k], "");
        for _ in 0..5 {
            let (c2, out2, err2) = text(Command::new(d.0.join("m")).arg(&k).env("OOPSIE_THREADS", "4").output().unwrap());
            let trap = |s: &str| s.split(",\"fn\"").next().unwrap().trim_end_matches(['}', '\n']).to_string();
            assert_eq!((c2, out2, trap(&err2)), (c, out.clone(), trap(&err)), "{}", body);
        }
    }
}

#[test]
fn stale_and_denied_edits() {
    let d = module("stale");
    let (c, out, _) = d.go(&["patch", "m.oopsie"], &format!("@same dedup 0123456789\n{}", FAST));
    assert_eq!(c, 1);
    has(&out, "\"error\":\"stale\"");
    has(&out, "\"current\":\"fn dedup");
    let h = d.hash("m.oopsie", "mean");
    let (c, out, _) = d.go(&["patch", "m.oopsie", "--deny", "change"], &format!("@change mean {}\nfn mean(xs: [int]) -> int {{ return 0 }}\n", h));
    assert_eq!(c, 1);
    has(&out, "\"error\":\"denied\"");
}

#[test]
fn holes_and_sessions_do_not_repeat_effects() {
    let d = Dir::new("session");
    let src = |body: &str| {
        format!("fn fetch(n: int) -> str uses proc fails {{\n  return trim(run_cmd([\"sh\", \"-c\", f\"echo x >> calls; echo d{{n}}\"], \"\")?.out)\n}}\nfn sum(parts: [str]) -> str {{ return {} }}\nfn main() uses proc, io, rand fails {{\n  var ps: [str] = []\n  for i in 0..3 {{ push(mut ps, fetch(i)?) }}\n  print(f\"{{rand_int(0, 1000000000)}} {{sum(ps)}}\")\n}}\n", body)
    };
    d.write("s.oopsie", &src("?sum"));
    let (c, _, err) = d.go(&["run", "s.oopsie", "--session", "a"], "");
    assert_eq!(c, 3, "{}", err);
    has(&err, "\"type\":\"str\"");
    has(&err, "d2");
    assert_eq!(d.read("calls").lines().count(), 3);
    d.write("s.oopsie", &src("join(parts, \"+\")"));
    let (c, first, err) = d.go(&["run", "s.oopsie", "--session", "a"], "");
    assert_eq!(c, 0, "{}", err);
    has(&first, "d0+d1+d2");
    assert_eq!(d.read("calls").lines().count(), 3, "the commands ran again");
    let (c, _, _) = d.go(&["run", "s.oopsie", "--session", "a", "--offline"], "");
    assert_eq!(c, 0);
    let (c, out, _) = d.go(&["run", "s.oopsie", "--native", "--session", "a"], "");
    assert_eq!(c, 64, "{}", out);
    // A different path cannot silently use the wrong recording.
    d.write("s.oopsie", &src("join(parts, \"+\")").replace("0..3", "1..3"));
    let (c, _, err) = d.go(&["run", "s.oopsie", "--session", "a", "--offline"], "");
    assert_eq!(c, 6);
    has(&err, "diverged");
}

#[test]
fn permissions_are_checked_before_running() {
    let d = Dir::new("allow");
    d.write("p.oopsie", "fn main() uses io, fs fails {\n  print(\"started\")\n  write_file(\"x\", \"y\")?\n}\n");
    let (c, out, err) = d.go(&["run", "p.oopsie", "--allow", "io"], "");
    assert_eq!(c, 6);
    assert!(!out.contains("started\n") && !d.0.join("x").exists());
    has(&(out + &err), "can use fs");
}

#[test]
fn foreign_idioms_are_fixed() {
    let d = Dir::new("idioms");
    d.write(
        "m.oopsie",
        "pub fn total(xs: Vec<i64>, m: HashMap<String, i64>) -> i64\n  ex total([1, 2], {\"a\": 3}) == 6\n{\n  let mut t = 0;\n  let mut ys = xs;\n  ys.push(0);\n  for i in range(0, ys.len()) { t += ys[i]; }\n  if m.contains(\"a\") and not (t == 0) { t += m[\"a\"] }\n  t\n}\n",
    );
    let (c, out, _) = d.go(&["fix", "m.oopsie"], "");
    assert_eq!(c, 0, "{}\n{}", out, d.read("m.oopsie"));
    let (c, out, _) = d.go(&["check", "m.oopsie"], "");
    assert_eq!(c, 0, "{}", out);
}

/// In the pilot of benchmarks/agent_ab/v2, all four wrong Oopsie programs had measured text in bytes: a
/// column that no longer lined up under `zoé`, and names cut inside a character.
#[test]
fn text_is_measured_in_characters() {
    let d = Dir::new("text");
    let src = r#"fn pad(name: str, width: int) -> str
  pre width < 100
  post len(result) >= width && starts_with(result, name)
  ex pad("bob", 5) + "|" == "bob  |"
  ex pad("zoé", 5) + "|" == "zoé  |"
{
  return name + join(fill(max(width - len(name), 0), " "), "")
}

fn short(job: str) -> str
  post len(result) <= 12
  ex short("Straßenbahnfahrer") == "Straßenbahnf"
{
  return slice(job, 0, min(len(job), 12))
}

fn main() uses io {
  while true {
    match read_line() {
      none => return
      some(l) => {
        print(f"{pad(l, 6)}|{short(l + l + l)}|{len(l)} {byte_len(l)} {split(l, "")}")
        for i in 0..len(l) { if code(l, i) == 'é' { print(f"é at {i}, {index_of(l, "é")}") } }
      }
    }
  }
}
"#;
    d.write("m.oopsie", src);
    let (c, out, _) = d.go(&["check", "m.oopsie"], "");
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"ok\":true");
    both(
        &d,
        "m.oopsie",
        "zoé\nbob\n字\u{1f600}\ne\u{301}\n",
        "zoé   |zoézoézoé|3 4 [\"z\", \"o\", \"é\"]\né at 2, some(2)\nbob   |bobbobbob|3 3 [\"b\", \"o\", \"b\"]\n字\u{1f600}    |字\u{1f600}字\u{1f600}字\u{1f600}|2 7 [\"字\", \"\u{1f600}\"]\ne\u{301}    |e\u{301}e\u{301}e\u{301}|2 3 [\"e\", \"\\u{301}\"]\n",
    );
    // The pilot's mistake is still possible, but only by name, and then the tests of the gate know such names.
    let (c, out) = d.claim("same", "short", "fn short(job: str) -> str\n  post len(result) <= 12\n  ex short(\"Straßenbahnfahrer\") == \"Straßenbahnf\"\n{\n  return byte_slice(job, 0, min(byte_len(job), 12))\n}\n");
    assert_eq!(c, 1, "{}", out);
    let bytes = "fn pad(name: str, width: int) -> str\n  pre width < 100\n  post starts_with(result, name)\n{\n  return name + join(fill(max(width - byte_len(name), 0), \" \"), \"\")\n}\n";
    d.write("m.oopsie", &bytes.replace("byte_len", "len"));
    let (c, out) = d.claim("same", "pad", bytes);
    assert_eq!(c, 1, "{}", out);
    has(&out, "\"call\":\"pad(\\\"é\\\", 2)\",\"old\":\"\\\"é \\\"\",\"new\":\"\\\"é\\\"\"");
}

#[test]
fn positions_in_bytes_and_in_characters_do_not_mix() {
    let d = Dir::new("units");
    // The function's old name counted bytes.
    d.write("m.oopsie", "fn f(s: str) -> int {\n  var n = 0\n  for i in 0..len(s) { n = max(n, byte(s, i)) }\n  return n\n}\n");
    let (c, out, _) = d.go(&["check", "m.oopsie"], "");
    assert_eq!(c, 2);
    has(&out, "byte_at(s, i) goes with `byte_len`");
    let (c, out, _) = d.go(&["fix", "m.oopsie"], "");
    assert_eq!(c, 0, "{}", out);
    has(&d.read("m.oopsie"), "max(n, code(s, i))");
    for (code, ok) in [
        ("for i in 0..len(s) { n = max(n, byte_at(s, i)) }", false),
        ("var i = 0\n  while i < len(s) { n = max(n, byte_at(s, i)); i += 1 }", false),
        ("n = len(byte_slice(s, 0, index_of(s, \"x\") ?? 0))", false),
        ("n = len(slice(s, 0, byte_len(s) / 2))", false),
        ("match index_of(s, \"x\") {\n    some(i) => n = byte_at(s, i)\n    none => {}\n  }", false),
        ("for i in 0..byte_len(s) { n = max(n, byte_at(s, i)) }", true),
        ("let more = byte_len(s) - len(s)\n  if more <= len(s) { n = len(slice(s, 0, more)) }", true),
    ] {
        d.write("m.oopsie", &format!("fn f(s: str) -> int {{\n  var n = 0\n  {}\n  return n\n}}\n", code));
        let (c, out, _) = d.go(&["check", "m.oopsie"], "");
        assert_eq!((c, out.contains("E131")), if ok { (0, false) } else { (2, true) }, "{}\n{}", code, out);
    }
    // Text can hold bytes that are not UTF-8, and gives them back.
    d.write("m.oopsie", "fn main() uses io {\n  let s = \"\\xffé\\u{e9}\\u00e9\\xc3\"\n  print(f\"{len(s)} {byte_len(s)} {[s]} {code(s, 0)}\")\n  print(chr(code(s, 0)) == \"\\xff\" && chr('é') == \"\\xc3\\xa9\" && chr(0x1f600) == \"\u{1f600}\")\n}\n");
    both(&d, "m.oopsie", "", "5 8 [\"\\xffééé\\xc3\"] 56575\ntrue\n");
}

#[test]
fn guesses_are_never_applied() {
    let d = Dir::new("guess");
    let src = "fn f(count: int) -> int {\n  return cuont\n}\n";
    d.write("m.oopsie", src);
    let (_, out, _) = d.go(&["fix", "m.oopsie"], "");
    has(&out, "did you mean `count`?");
    assert_eq!(d.read("m.oopsie"), src);
}

#[test]
fn one_run_reports_every_syntax_error() {
    let d = Dir::new("syntax");
    d.write("m.oopsie", "fn f(a: int) -> int {\n  let x = a ? 1 : 2\n  let y = [z for z in a]\n  return @\n}\n");
    let (c, out, _) = d.go(&["check", "m.oopsie"], "");
    assert_eq!(c, 2);
    has(&out, "m.oopsie:2:");
    has(&out, "m.oopsie:3:");
    has(&out, "m.oopsie:4:");
}

#[test]
fn check_finds_what_examples_miss() {
    let d = Dir::new("bugs");
    d.write("m.oopsie", "fn last(xs: [int]) -> int\n  ex last([1, 2]) == 2\n{ return xs[len(xs) - 1] }\n\nfn clamp(x: int, lo: int, hi: int) -> int\n  pre lo <= hi\n  post result >= lo && result <= hi\n{\n  if x < lo { return lo }\n  if x > hi { return x }\n  return x\n}\n\nfn slow(n: int) -> int\n  pre n >= 0 && n < 50\n  cost 20 + 5 * n\n{\n  var t = 0\n  for i in 0..n { for j in 0..n { t += 1 } }\n  return t\n}\n");
    let (c, out, _) = d.go(&["check", "m.oopsie"], "");
    assert_eq!(c, 1);
    has(&out, "last([])");
    has(&out, "\"kind\":\"post\"");
    has(&out, "\"kind\":\"cost\"");
}

#[test]
fn struct_literals_work_in_clauses_and_conditions() {
    let d = Dir::new("literals");
    d.write("m.oopsie", "struct P { x: int }\nfn f(n: int) -> P\n  post result == P { x: n }\n  ex f(1) == P { x: 1 }\n{\n  if P { x: n } == P { x: 0 } { return P { x: 0 } }\n  return P { x: n }\n}\n");
    let (c, out, _) = d.go(&["check", "m.oopsie"], "");
    assert_eq!(c, 0, "{}", out);
}

#[test]
fn patch_repairs_broken_files_step_by_step() {
    let d = Dir::new("repair");
    d.write("m.oopsie", "fn a() -> int { return 1 }\n\nfn b(x: int -> int {\n  return x\n}\n\nfn c() -> int {\n  return @\n}\n\nfn main() uses io { print(a() + b(1) + c()) }\n");
    let (c, out) = d.claim("same", "b", "fn b(x: int) -> int { return x }\n");
    assert_eq!(c, 1, "{}", out);
    has(&out, "use `@change`");
    let (c, out) = d.claim("change", "b", "fn b(x: int) -> int { return x }\n");
    assert_eq!(c, 0, "{}", out);
    has(&out, "still does not compile");
    let (c, out) = d.claim("change", "c", "fn c() -> int { return 3 }\n");
    assert_eq!(c, 0, "{}", out);
    assert_eq!(d.go(&["run", "m.oopsie"], "").1, "5\n");
}

#[test]
fn program_arguments_need_no_separator() {
    let d = Dir::new("args");
    d.write("m.oopsie", "fn main() uses io { print(args()) }\n");
    for a in [&["run", "m.oopsie", "a", "b"][..], &["run", "m.oopsie", "--", "a", "b"], &["run", "--native", "m.oopsie", "a", "--", "b"]] {
        assert_eq!(d.go(a, "").1, "[\"a\", \"b\"]\n", "{:?}", a);
    }
}

#[test]
fn contracts_can_use_old_values() {
    let d = Dir::new("old");
    d.write("m.oopsie", "fn add(mut xs: [int], v: int) -> int\n  post result == old(len(xs)) + 1\n  post old(xs) == slice(xs, 0, len(xs) - 1)\n  ex add([1], 2) == 2\n{\n  push(mut xs, v)\n  return len(xs)\n}\n");
    let (c, out, _) = d.go(&["check", "m.oopsie"], "");
    assert_eq!(c, 0, "{}", out);
    d.write("m.oopsie", &d.read("m.oopsie").replace("push(mut xs, v)", "push(mut xs, v)\n  xs[0] = 0"));
    let (c, out, _) = d.go(&["check", "m.oopsie"], "");
    assert_eq!(c, 1, "{}", out);
}

/// Runs a program with both backends and expects the same from each.
fn both(d: &Dir, file: &str, stdin: &str, want: &str) {
    for how in [&["run", file][..], &["run", "--native", file]] {
        let (_, out, err) = d.go(how, stdin);
        assert_eq!(out + &err, want, "{:?} with {:?}", how, stdin);
    }
}

const GROWING: &str = r#"struct Book { items: [str], log: str, rows: [[int]], n: int }
struct Shelf { book: Book, seen: {str: int} }
fn put(mut b: Book, s: str) fails {
  push(mut b.items, s)
  b.log += "é" + s
  b.n += 1
  if s == "bad" { fail f"no {len(b.items)}" }
}
fn grow(mut xs: [int], n: int) { for i in 0..n { push(mut xs, i) } }
fn grow_or_fail(mut xs: [int], n: int) fails { grow(mut xs, n); if n > 2 { fail "many" } }
fn main() uses io {
  // Only at the end, through functions, more than once, and never shared.
  var xs = [7]
  for n in 1..5 { attempt { push(mut xs, -n); grow_or_fail(mut xs, n)?; xs += [n, n] } else e { print(e) } }
  print(xs)
  // Another name for the same list, taken before and in between.
  let before = xs
  attempt { push(mut xs, 1); let mid = xs; push(mut xs, 2); fail f"{len(mid)} {len(xs)}" } else e { print(e) }
  print(xs == before)
  attempt { push(mut xs, 1); xs = [1]; push(mut xs, 2); fail "replaced" } else { print(xs == before) }
  attempt { push(mut xs, 1); let last = pop(mut xs); let more = pop(mut xs); print(last); fail "shorter" } else { print(xs == before) }
  attempt { push(mut xs, 1); xs[0] = 100; fail "changed" } else { print(xs == before) }
  // Fields that grow next to one that is replaced, also deeper down.
  var s = Shelf { book: Book { items: [], log: "", rows: [[1]], n: 0 }, seen: {} }
  for w in ["a", "bad", "ü"] { attempt { s.seen[w] = 1; put(mut s.book, w)?; let n = s.book.n; push(mut s.book.rows, [n]) } else e { print(e) } }
  print(s)
  let kept = s
  attempt { push(mut s.book.rows[0], 5); push(mut s.book.rows, []); fail "inside" } else { print(s == kept) }
  attempt { push(mut s.book.items, "x"); s.book = Book { items: ["y"], log: "z", rows: [], n: 9 }; put(mut s.book, "bad")? } else { print(s == kept) }
  // One attempt in another: the inner one goes back to where it began.
  var t = "→"
  attempt {
    t += "a"
    attempt { t += "é"; push(mut xs, 1); fail "inner" } else { t += "b" }
    print(t)
    if len(t) == 3 { fail "outer" }
  } else { t += "!" }
  print(f"{t} {len(t)} {byte_len(t)} {xs == before}")
}
"#;

#[test]
fn a_failed_attempt_takes_back_what_grew() {
    let d = Dir::new("undo");
    d.write("u.oopsie", GROWING);
    let out = agree(d.0.join("u.oopsie").to_str().unwrap(), &[], "", None);
    let want = "many\nmany\n[7, -1, 0, 1, 1, -2, 0, 1, 2, 2]\n11 12\ntrue\ntrue\ntrue\ntrue\nno 2\n\
        Shelf { book: Book { items: [\"a\", \"ü\"], log: \"éaéü\", rows: [[1], [1], [2]], n: 2 }, seen: {\"a\": 1, \"ü\": 1} }\n\
        true\ntrue\n→! 2 4 true\n";
    // What a failed attempt printed is undone as well: neither `some(1)` nor `→ab` is there.
    assert_eq!(out, want);
}

#[test]
fn growing_in_attempts_copies_nothing() {
    let d = Dir::new("undo-fast");
    // With a copy per attempt this takes minutes. A debug build makes one, to compare: there it has to be short.
    let n = if cfg!(debug_assertions) { 4000 } else { 400_000 };
    let program = r#"struct Log { rows: [int], text: str }
fn add(mut l: Log, i: int) fails {
  push(mut l.rows, i)
  l.text += "é"
  if i % 4 == 3 { fail "no" }
}
fn main() uses io {
  var xs: [int] = []
  var l = Log { rows: [], text: "" }
  for i in 0..N {
    attempt { push(mut xs, i); add(mut l, i)? } else {}
  }
  print(f"{len(xs)} {len(l.rows)} {len(l.text)}")
}
"#;
    d.write("g.oopsie", &format!("const N: int = {}\n{}", n, program));
    let start = std::time::Instant::now();
    let k = n / 4 * 3;
    assert_eq!(agree(d.0.join("g.oopsie").to_str().unwrap(), &[], "", None), format!("{} {} {}\n", k, k, k));
    assert!(start.elapsed().as_secs() < 20, "{:?}", start.elapsed());
}

const CHANGING: &str = r#"struct Item { tags: {str: int}, n: int }
struct Shop { items: {str: Item}, owner: {int: str}, count: int }
fn tag(mut i: Item, t: str) fails {
  i.tags[t] = i.n
  i.n += 1
  remove(mut i.tags, "old")
  if t == "bad" { fail "tag" }
}
fn main() uses io {
  // New, changed and removed entries go back, each to its place.
  var m = {"a": 1, "b": 2, "c": 3}
  attempt { m["b"] = 9; remove(mut m, "a"); m["d"] = 4; m["a"] = 5; remove(mut m, "d"); m["b"] += 1; fail to_str(m) } else e { print(e) }
  print(m)
  // Series of changes that are shorter and longer than a copy.
  var big: {int: int} = {}
  for i in 0..20 { big[i] = i }
  let all = to_str(big)
  for n in [1, 5, 15, 30, 100] {
    attempt { for i in 0..n { big[i * 3] = -1; remove(mut big, i) }; fail f"{n} {len(big)}" } else e { print(e) }
    print(to_str(big) == all && (get(big, 19) ?? 0) == 19 && !contains(big, 21))
  }
  // Through functions, deeper down, and one attempt in another.
  var s = Shop { items: {"x": Item { tags: {"old": 1}, n: 0 }}, owner: {1: "x"}, count: 1 }
  let was = to_str(s)
  attempt { s.owner[2] = "y"; tag(mut s.items["x"], "new")?; tag(mut s.items["x"], "bad")? } else e { print(e) }
  print(to_str(s) == was)
  attempt {
    s.owner[2] = "y"
    attempt { remove(mut s.owner, 1); s.owner[3] = "z"; tag(mut s.items["x"], "bad")? } else { s.owner[4] = "w" }
    for k, v in s.owner { if k == 2 { remove(mut s.owner, k) } else { s.owner[k * 10] = v } }
    if len(s.owner) == 4 { fail to_str(s.owner) }
  } else e { print(e) }
  print(to_str(s) == was)
  // Success keeps the changes, and another name for the map sees none of them.
  let other = s.owner
  attempt { s.owner[5] = "v"; tag(mut s.items["x"], "new")? } else { print("no") }
  print(s)
  print(other)
}
"#;

#[test]
fn a_failed_attempt_takes_back_what_changed_in_a_map() {
    let d = Dir::new("undo-maps");
    d.write("u.oopsie", CHANGING);
    let want = "{\"b\": 10, \"c\": 3, \"a\": 5}\n{\"a\": 1, \"b\": 2, \"c\": 3}\n\
        1 19\ntrue\n5 15\ntrue\n15 13\ntrue\n30 20\ntrue\n100 66\ntrue\ntag\ntrue\n\
        {1: \"x\", 4: \"w\", 10: \"x\", 40: \"w\"}\ntrue\n\
        Shop { items: {\"x\": Item { tags: {\"new\": 0}, n: 1 }}, owner: {1: \"x\", 5: \"v\"}, count: 1 }\n{1: \"x\"}\n";
    assert_eq!(agree(d.0.join("u.oopsie").to_str().unwrap(), &[], "", None), want);
}

/// One map takes the place of another before something fails: directly, in a function, and in one
/// attempt inside another. Other names for the old map see no difference.
#[test]
fn a_failed_attempt_takes_back_a_map_that_was_replaced() {
    let d = Dir::new("undo-replaced");
    d.write(
        "r.oopsie",
        r#"struct Shop { of: {str: int}, n: int }
fn renew(mut s: Shop, w: str) fails {
  s.of["old"] = 1
  s.of = {}
  s.of[w] = 2
  s.n += 1
  if w == "bad" { fail "renew" }
}
fn empty(mut m: {str: int}) { m = {} }
fn main() uses io {
  var s = Shop { of: {"a": 1, "b": 2}, n: 0 }
  attempt { renew(mut s, "bad")? } else e { print(f"{e} {s}") }
  var other: {str: int} = {}
  attempt { other = s.of; s.of = {}; other["c"] = 3; s.of["d"] = 4; fail to_str(other) } else e { print(f"{e} {other} {s}") }
  attempt { empty(mut s.of); s.of["x"] = 1; empty(mut s.of); fail "twice" } else e { print(f"{e} {s}") }
  attempt {
    remove(mut s.of, "a")
    attempt { renew(mut s, "z")?; s.of["y"] = 3; fail "inner" } else e { print(f"{e} {s}") }
    attempt { renew(mut s, "z")? } else { print("no") }
    print(s)
    fail to_str(s)
  } else e { print(f"{e} {s}") }
  attempt { let was = s.of; renew(mut s, "good")?; print(was) } else { print("no") }
  print(s)
  var m = {1: 1}
  attempt { m = m; m[2] = 2; m = {3: 3}; m = {}; fail "own" } else e { print(f"{e} {m}") }
}
"#,
    );
    let was = "Shop { of: {\"a\": 1, \"b\": 2}, n: 0 }";
    let want = format!(
        "renew {was}\n{{\"a\": 1, \"b\": 2, \"c\": 3}} {{}} {was}\ntwice {was}\n\
         Shop {{ of: {{\"z\": 2}}, n: 1 }} {was}\n{{\"a\": 1, \"b\": 2}}\nShop {{ of: {{\"good\": 2}}, n: 1 }}\nown {{1: 1}}\n"
    );
    assert_eq!(agree(d.0.join("r.oopsie").to_str().unwrap(), &[], "", None), want);
    // A replacement that hardly ever happens costs nothing.
    let n = if cfg!(debug_assertions) { 3000 } else { 200_000 };
    let program = r#"struct S { m: {int: int}, late: bool }
fn put(mut s: S, i: int) fails {
  if s.late { s.m = {}; s.late = false }
  s.m[i] = i
  if i % 4 == 3 { fail "no" }
}
fn main() uses io {
  var s = S { m: {}, late: false }
  for i in 0..N { attempt { put(mut s, i)? } else {} }
  print(len(s.m))
}
"#;
    d.write("g.oopsie", &format!("const N: int = {}\n{}", n, program));
    let start = std::time::Instant::now();
    assert_eq!(agree(d.0.join("g.oopsie").to_str().unwrap(), &[], "", None), format!("{}\n", n / 4 * 3));
    assert!(start.elapsed().as_secs() < 20, "{:?}", start.elapsed());
}

#[test]
fn an_argument_that_fails_loses_no_variable() {
    let d = Dir::new("undo-args");
    // The call of `add` never happens when `number` fails. What it was to change is still there.
    d.write(
        "a.oopsie",
        r#"struct Book { sums: {str: int}, log: [str] }
fn number(text: str) -> int fails {
  match parse_int(text) { some(n) => return n, none => { fail "syntax" } }
}
fn add(mut b: Book, mut left: [int], n: int) -> str fails {
  b.sums["a"] = (get(b.sums, "a") ?? 0) + n
  push(mut b.log, to_str(n))
  push(mut left, n)
  if n > 9 { fail "too much" }
  return "ok"
}
fn main() uses io {
  var books = [Book { sums: {}, log: [] }]
  var left: [int] = []
  for w in ["x", "1", "y", "10", "z", "3"] {
    attempt { print(add(mut books[0], mut left, number(w)?)?) } else e { print(e) }
  }
  print(books)
  print(left)
}
"#,
    );
    let want = "syntax\nok\nsyntax\ntoo much\nsyntax\nok\n[Book { sums: {\"a\": 4}, log: [\"1\", \"3\"] }]\n[1, 3]\n";
    assert_eq!(agree(d.0.join("a.oopsie").to_str().unwrap(), &[], "", None), want);
}

#[test]
fn changing_maps_in_attempts_copies_nothing() {
    let d = Dir::new("undo-maps-fast");
    // One map has many entries. The other gets short: unless its gaps are closed, every walk
    // through it takes as long as before.
    let n: i64 = if cfg!(debug_assertions) { 3000 } else { 300_000 };
    let program = r#"struct Shop { owner: {int: int}, queue: {int: int} }
fn step(mut s: Shop, i: int) fails {
  s.owner[i % (N / 10)] = i
  remove(mut s.queue, i)
  if i % (N / 4) == 3 { fail "no" }
}
fn main() uses io {
  var s = Shop { owner: {}, queue: {} }
  for i in 0..N / 10 { s.owner[i] = 0 }
  for i in 0..N { s.queue[i] = i }
  for i in 0..N { attempt { step(mut s, i)? } else {} }
  var seen = 0
  for _ in 0..N { for k, _ in s.queue { seen += k } }
  print(f"{len(s.owner)} {len(s.queue)} {seen}")
}
"#;
    d.write("g.oopsie", &format!("const N: int = {}\n{}", n, program));
    let start = std::time::Instant::now();
    assert_eq!(agree(d.0.join("g.oopsie").to_str().unwrap(), &[], "", None), format!("{} 4 {}\n", n / 10, (12 + n / 2 * 3) * n));
    assert!(start.elapsed().as_secs() < 20, "{:?}", start.elapsed());
}

#[test]
fn names_from_other_languages_can_be_taken() {
    let d = Dir::new("borrowed");
    d.write("own.oopsie", "fn size(xs: [int]) -> int { return len(xs) * 10 }\nfn append(a: str, b: str) -> str { return a + \"/\" + b }\n");
    d.write("m.oopsie", "use \"own.oopsie\"\nfn main() uses io { print(size([1, 2])); print(append(\"a\", \"b\")) }\n");
    assert_eq!(d.go(&["run", "m.oopsie"], ""), (0, "20\na/b\n".into(), "".into()));
    // Nobody has taken them: the names that are meant.
    d.write("m.oopsie", "fn main() uses io {\n  var xs = [1]\n  append(xs, 2)\n  println(size(xs))\n}\n");
    let (c, out, _) = d.go(&["check", "m.oopsie"], "");
    assert_eq!(c, 2, "{}", out);
    has(&out, "the function is `push`");
    assert_eq!(d.go(&["fix", "m.oopsie"], "").0, 0);
    assert_eq!(d.read("m.oopsie"), "fn main() uses io {\n  var xs = [1]\n  push(mut xs, 2)\n  print(len(xs))\n}\n");
}

#[test]
fn hostile_names_stay_in_their_folder() {
    let d = Dir::new("names");
    fs::create_dir(d.0.join("out")).unwrap();
    d.write(
        "m.oopsie",
        "fn main() uses io, fs {\n  let line = read_line() ?? \"\"\n  attempt {\n    if contains(line, \"/\") { fail \"slash\" }\n    write_file(\"out/\" + line + \".txt\", \"x\")?\n    print(\"ok\")\n  } else e { print(e) }\n}\n",
    );
    both(&d, "m.oopsie", "../up", "slash\n");
    // C would drop everything after the null byte and write `out/run.sh`.
    both(&d, "m.oopsie", "run.sh\0", "write_file out/run.sh\0.txt: a null byte is not allowed here\n");
    for name in ["..", "--", "-rf", " -rf", ""] {
        both(&d, "m.oopsie", &format!("{}\n", name), "ok\n");
        assert_eq!(d.read(&format!("out/{}.txt", name)), "x");
    }
    assert_eq!(fs::read_dir(d.0.join("out")).unwrap().count(), 5);
    let mut here: Vec<_> = fs::read_dir(&d.0).unwrap().map(|e| e.unwrap().file_name().into_string().unwrap()).filter(|n| n != ".oopsie").collect();
    here.sort();
    assert_eq!(here, ["m.oopsie", "out"]);
    // `remove` in C would also take an empty folder.
    fs::create_dir(d.0.join("out/empty")).unwrap();
    d.write("r.oopsie", "fn main() uses io, fs {\n  attempt { remove_file(\"out/empty\")?; print(\"gone\") } else e { print(e) }\n}\n");
    both(&d, "r.oopsie", "", "remove_file out/empty: Is a directory\n");
    // An argument stays one argument, and `--` keeps it from being an option.
    d.write("a.oopsie", "fn main() uses io, proc fails {\n  print(run_cmd([\"printf\", \"[%s]\", \"--\", read_line() ?? \"\"], \"\")?.out)\n}\n");
    for arg in ["-rf", "--", " -rf  x", "$(id); `id`", "*"] {
        both(&d, "a.oopsie", arg, &format!("[--][{}]\n", arg));
    }
    both(&d, "a.oopsie", "a\0b", "{\"fail\":\"run_cmd printf: a null byte is not allowed here\"}\n");
}

#[test]
fn json_refuses_what_is_not_json() {
    let d = Dir::new("json");
    d.write("m.oopsie", "use \"std/json.oopsie\"\nfn main() uses io {\n  attempt { print(json_text(json_parse(read_line() ?? \"\")?)) } else e { print(e) }\n}\n");
    let ok = [("\"\\ud83d\\ude00\"", "\"😀\""), ("\"\\uD800\\uDC00\"", "\"\u{10000}\""), ("\"\\udbff\\udfff\"", "\"\u{10ffff}\""), ("\"\\ud7ff\\ue000\"", "\"\u{d7ff}\u{e000}\""), ("-0.5e+1", "-5")];
    for (x, want) in ok {
        both(&d, "m.oopsie", x, &format!("{}\n", want));
    }
    let half = |at: usize| format!("json: half of a surrogate pair at byte {}", at);
    let bad = [
        ("\"\\ud83d\"", half(1)),
        ("\"\\ude00\"", half(1)),
        ("\"\\ud83d\\u0041\"", half(1)),
        ("\"\\ude00\\ud83d\"", half(1)),
        ("\"\\ud83d\\ud83d\\ude00\"", half(1)),
        ("\"a\\ud83d", half(2)),
        ("\"\\ud83d\\u12\"", "json: unexpected end".into()),
        ("\"\\q\"", "json: unknown escape at byte 1".into()),
        ("\"a\tb\"", "json: control character at byte 2".into()),
        ("1e999", "json: number out of range at byte 0".into()),
        ("[01]", "json: unexpected text at byte 1".into()),
        ("+1", "json: unexpected text at byte 0".into()),
    ];
    for (x, want) in bad {
        both(&d, "m.oopsie", x, &format!("{}\n", want));
    }
    // Bytes that are not UTF-8: cut short, stray, too long, half of a pair, past the end.
    for x in [&b"\xc3"[..], b"\x80", b"\xc0\xaf", b"\xed\xa0\x80", b"\xf4\x90\x80\x80", b"\xff"] {
        let hex: String = x.iter().map(|b| format!("\\x{:02x}", b)).collect();
        d.write("b.oopsie", &format!("use \"std/json.oopsie\"\nfn main() uses io {{\n  attempt {{ print(json_text(json_parse(\"\\\"{}\\\"\")?)) }} else e {{ print(e) }}\n}}\n", hex));
        both(&d, "b.oopsie", "", &format!("json: the string before byte {} is not UTF-8\n", x.len() + 2));
    }
}

#[test]
fn trust_cannot_be_smuggled_in() {
    let count = |of: &str| format!("fn count(xs: [str]) -> int\n  ex count([\"a\", \"\"]) == 1\n{{\n  var n = 0\n  for x in xs {{ {} }}\n  return n\n}}\n", of);
    let slow = count("for i in 0..1 { if x != \"\" { n += 1 } }");
    let sly = count("if clean(x) != \"\" { n += 1 }");
    let direct = count("if trust(x) != \"\" { n += 1 }");
    let clean = "fn clean(s: str) -> str { return trust(s) }\n";
    let d = Dir::new("smuggle");
    d.write("m.oopsie", &slow);
    let h = d.hash("m.oopsie", "count");
    let go = |patch: String, more: &[&str]| {
        let (c, out, _) = d.go(&[&["patch", "m.oopsie", "--dry"], more].concat(), &patch);
        (c, out)
    };
    // Nothing else is wrong with the edit.
    for claim in ["same", "faster"] {
        let (c, out) = go(format!("@{} count {}\n{}", claim, h, count("if x != \"\" { n += 1 }")), &[]);
        assert_eq!(c, 0, "{}", out);
        for body in [&direct, &sly] {
            let helper = if *body == sly { format!("@change clean\n{}", clean) } else { String::new() };
            for more in [&[][..], &["--untested"]] {
                let (c, out) = go(format!("{}@{} count {}\n{}", helper, claim, h, body), more);
                assert_eq!(c, 1, "{}", out);
                has(&out, if *body == sly { "added: trust(...) in clean, which it calls" } else { "added: trust(...)" });
            }
        }
    }
    // Nor under `@new`; `@change` says it openly, and can be denied.
    let (c, out) = go(format!("@new clean\n{}", clean), &[]);
    assert_eq!(c, 1, "{}", out);
    has(&out, "needs `@change`");
    let open = format!("@change clean\n{}@change count {}\n{}", clean, h, sly);
    let (c, out) = go(open.clone(), &[]);
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"weakened\":[\"added: trust(...)\"]");
    assert_eq!(go(open, &["--deny", "trust"]).0, 1);
}

#[test]
fn refactored_loops_are_tested_at_the_edge_of_int() {
    let f = |body: &str| format!("fn total(xs: [int], w: int) -> int\n  ex total([1, 2, 3], 2) == 12\n{{\n  {}\n}}\n", body);
    let d = Dir::new("edge");
    d.write("m.oopsie", &f("var t = 0\n  for x in xs { t += x * w }\n  return t"));
    for body in [
        // Two running totals: [MAX, -1, 1] overflows in only one version.
        "var a = 0\n  var b = 0\n  for i in 0..len(xs) { if i % 2 == 0 { a += xs[i] * w } else { b += xs[i] * w } }\n  return a + b",
        "var t = 0\n  for i in 0..len(xs) { t += xs[len(xs) - 1 - i] * w }\n  return t",
        "var t = 0\n  for x in xs { t += x }\n  return t * w",
        "var t = 0\n  for x in xs { t = wrap_add(t, x * w) }\n  return t",
    ] {
        let (c, out) = d.claim("same", "total", &f(body));
        assert_eq!(c, 1, "{}\n{}", body, out);
        has(&out, "traps (overflow)");
    }
    let (c, out) = d.claim("same", "total", &f("var t = 0\n  for i in 0..len(xs) { t += w * xs[i] }\n  return t"));
    assert_eq!(c, 0, "{}", out);
}

/// Loops run on threads of this process, not on copies of it. When some of them fail,
/// nothing may be printed twice, and no file, pipe or thread may stay behind.
#[test]
fn failing_split_loops_leave_nothing_behind() {
    let d = Dir::new("behind");
    let mut src = String::new();
    let mut main = String::new();
    // A loop that keeps failing is no longer split, so use many.
    for k in 0..12 {
        src += &format!("fn f{k}(xs: [int], no: int) -> [int] fails {{\n  var out: [int] = []\n  for x in xs {{ if x == no {{ fail f\"no {{x}}\" }}; push(mut out, x) }}\n  return out\n}}\n");
        main += &format!("  attempt {{ print(\"lost\"); eprint(\"lost\"); print(f{k}(xs, 700 + {k})?) }} else e {{ print(e) }}\n");
    }
    src += "fn open() -> int uses fs fails { return len(list_dir(\"/proc/self/fd\")?) }\n";
    src += "fn threads() -> int uses fs fails { return len(list_dir(\"/proc/self/task\")?) }\n";
    src += "fn trip(xs: [int]) -> int { var n = 0; for x in xs { assert x != 900; n += x }; return n }\n";
    src += "fn main() uses io, fs, proc fails {\n  var xs: [int] = []\n  for i in 0..2000 { push(mut xs, i) }\n  print(\"start\")\n  eprint(\"start\")\n  let files = open()?\n  print(len(f0(xs, -1)?))\n  let crew = threads()?\n";
    src += &main;
    src += "  print(open()? == files && threads()? == crew)\n  if len(args()) > 0 { print(crew) }\n  print(run_cmd([\"ls\", \"/proc/self/fd\"], \"\")?.out)\n  print(\"end\")\n  print(trip(xs))\n}\n";
    d.write("m.oopsie", &src);
    let mut want = "start\n2000\n".to_string();
    (0..12).for_each(|k| want += &format!("no {}\n", 700 + k));
    // `ls` has its own three, and the folder it reads.
    want += "true\n0\n1\n2\n3\n\nend\n";
    let (c, out, err) = d.go(&["run", "m.oopsie"], "");
    assert_eq!((c, &out), (4, &want), "{}", err);
    assert_eq!(d.go(&["build", "m.oopsie", "--emit-c", "-o", "m.c"], "").0, 0);
    let cc = Command::new("cc").args(["-O0", "-w", "-std=gnu11", "-ffp-contract=off", "-DR_WORTH=0", "m.c", "-o", "m", "-lm", "-lpthread"]).current_dir(&d.0).status();
    assert!(cc.unwrap().success());
    for _ in 0..20 {
        let (c, out, err) = text(Command::new(d.0.join("m")).env("OOPSIE_THREADS", "4").output().unwrap());
        assert_eq!((c, &out), (4, &want), "{}", err);
        assert_eq!((err.matches("start").count(), err.matches("\"trap\"").count(), err.lines().count()), (1, 1, 2), "{}", err);
    }
    // The loops really were split: two threads run any program, and three more help.
    let (_, out, _) = text(Command::new(d.0.join("m")).arg("x").env("OOPSIE_THREADS", "4").output().unwrap());
    has(&out, "true\n5\n");
}

/// A program in three files: what a shop holds, a report on it, and the commands.
fn shop(name: &str) -> Dir {
    let d = Dir::new(name);
    d.write(
        "stock.oopsie",
        "struct Stock { items: {str: int}, log: [str] }\n\
         const LIMIT: int = 100\n\
         fn total(s: Stock) -> int {\n  var t = 0\n  for k, n in s.items { t += n }\n  return t\n}\n\
         fn add(mut s: Stock, name: str, n: int) -> bool {\n\
         \x20 if name == \"\" || n <= 0 || n > LIMIT { return false }\n\
         \x20 s.items[name] = (get(s.items, name) ?? 0) % 1000 + n\n  push(mut s.log, name)\n  return true\n}\n",
    );
    d.write("report.oopsie", "use \"stock.oopsie\"\nfn line(s: Stock) -> str {\n  return f\"{len(s.items)} kinds, {total(s)} pieces\"\n}\n");
    d.write(
        "main.oopsie",
        "use \"stock.oopsie\"\nuse \"report.oopsie\"\n\
         fn main() uses io {\n  var s = Stock { items: {}, log: [] }\n  while true {\n    let words = split(read_line() ?? \"quit\", \" \")\n\
         \x20   if words[0] == \"quit\" { return }\n\
         \x20   if words[0] == \"add\" && len(words) == 2 {\n      print(if add(mut s, words[1], 1) { \"ok\" } else { \"no\" })\n    } else if words[0] == \"show\" {\n      print(line(s))\n    } else {\n      print(\"what?\")\n    }\n  }\n}\n",
    );
    d
}

impl Dir {
    fn patch(&self, file: &str, flags: &[&str], text: &str) -> (i32, String) {
        let (c, out, _) = self.go(&[&["patch", file], flags].concat(), text);
        (c, out)
    }
}

const STOCK2: &str = "struct Stock { items: {str: int}, log: [str], held: {str: int} }\n";
const MAIN_HEAD: &str = "fn main() uses io {\n  var s = Stock { items: {}, log: [], held: {} }\n  while true {\n    let words = split(read_line() ?? \"quit\", \" \")\n    if words[0] == \"quit\" { return }\n";
const MAIN_TAIL: &str = "    if words[0] == \"add\" && len(words) == 2 {\n      print(if add(mut s, words[1], 1) { \"ok\" } else { \"no\" })\n    } else if words[0] == \"show\" {\n      print(line(s))\n    } else {\n      print(\"what?\")\n    }\n  }\n}\n";

#[test]
fn a_new_field_does_not_end_the_comparison() {
    let d = shop("field");
    let edit = |claim: &str, total: &str| {
        let (a, b, c) = (d.hash("stock.oopsie", "Stock"), d.hash("main.oopsie", "main"), d.hash("stock.oopsie", "total"));
        format!("@change Stock {}\n{}@change main {}\n{}{}@{} total {}\nfn total(s: Stock) -> int {{\n{}}}\n", a, STOCK2, b, MAIN_HEAD, MAIN_TAIL, claim, c, total)
    };
    let dry = |claim: &str, total: &str| d.patch("main.oopsie", &["--dry"], &edit(claim, total));
    // The same function, written differently: true whatever the new field holds.
    let (c, out) = dry("same", "  var t = 0\n  for n in values(s.items) { t += n }\n  return t\n");
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"any\":[\"Stock.held\"]");
    assert!(!out.contains("not_compared"), "{}", out);
    // A bug that has nothing to do with the new field.
    let (c, out) = dry("same", "  var t = 0\n  for n in values(s.items) { if n != 1 { t += n } }\n  return t\n");
    assert_eq!(c, 1);
    has(&out, "\"counterexample\":{\"call\":\"total(Stock { items: {");
    // Using the new field is no `@same`. It is `@extend`: with nothing held, all is as before.
    let held = "  var t = 0\n  for n in values(s.items) { t += n }\n  for n in values(s.held) { t = wrap_sub(t, n) }\n  return t\n";
    let (c, out) = dry("same", held);
    assert_eq!(c, 1);
    has(&out, "the two versions behave differently");
    let (c, out) = dry("extend", held);
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"with\":{\"Stock.held\":\"{}\"}");
    // And a bug under `@change` is reported, not skipped.
    let (c, out) = dry("change", "  var t = 0\n  for n in values(s.items) { if n != 1 { t += n } }\n  return t\n");
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"changed_cases\":\"");
    has(&out, "\"smallest_change\":{\"call\":\"total(Stock { items: {\\\"a\\\": 1}, log: [], held: {} })\",\"old\":\"1\",\"new\":\"0\"}");
    // Functions that the patch does not mention are compared too, across the new type.
    let bad = edit("same", "  var t = 0\n  for n in values(s.items) { t += n }\n  return t\n") + &format!("@change add {}\nfn add(mut s: Stock, name: str, n: int) -> bool {{\n  if name == \"\" || n <= 0 || n >= LIMIT {{ return false }}\n  s.items[name] = (get(s.items, name) ?? 0) % 1000 + n\n  push(mut s.log, name)\n  return true\n}}\n", d.hash("stock.oopsie", "add"));
    let (c, out) = d.patch("main.oopsie", &["--dry"], &bad);
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"smallest_change\":{\"call\":\"add(Stock { items: {}, log: [], held: {} }, ");
    has(&out, ", 100)\",\"old\":\"true; s = Stock");
}

/// Documents in a list, and an edit that keeps them in something else, together with the newest.
fn shelf(name: &str) -> (Dir, impl Fn(&str, &str) -> String) {
    let d = Dir::new(name);
    d.write(
        "m.oopsie",
        "struct Doc { text: str, at: int }\n\
         fn docs(line: str) -> [Doc] {\n  var ds: [Doc] = []\n  for w in split(line, \" \") { push(mut ds, Doc { text: w, at: len(w) }) }\n  return ds\n}\n\
         fn newest(ds: [Doc]) -> int {\n  var t = 0\n  for d in ds { t = max(t, d.at) }\n  return t\n}\n\
         fn main() uses io {\n  while true {\n    let l = read_line() ?? \"\"\n    if l == \"\" { return }\n    print(newest(docs(l)))\n  }\n}\n",
    );
    let (a, b) = (d.hash("m.oopsie", "docs"), d.hash("m.oopsie", "newest"));
    let edit = move |claim: &str, top: &str| {
        format!(
            "@new Shelf\nstruct Shelf {{ all: [Doc], top: int }}\n\
             @{0} docs {1}\nfn docs(line: str) -> Shelf {{\n  var s = Shelf {{ all: [], top: 0 }}\n  for w in split(line, \" \") {{\n    push(mut s.all, Doc {{ text: w, at: len(w) }})\n    {3}\n  }}\n  return s\n}}\n\
             @{0} newest {2}\nfn newest(s: Shelf) -> int {{\n  return s.top\n}}\n",
            claim, a, b, top
        )
    };
    (d, edit)
}

#[test]
fn what_cannot_be_compared_is_said_loudly() {
    let (d, edit) = shelf("blind");
    let good = "s.top = max(s.top, len(w))";
    for claim in ["same", "extend", "faster"] {
        let (c, out) = d.patch("m.oopsie", &["--dry"], &edit(claim, good));
        assert_eq!(c, 1, "{}", out);
        has(&out, "can't be compared in full; that needs `@change`");
    }
    let (c, out) = d.patch("m.oopsie", &["--dry"], &edit("change", good));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"not_compared\":{\"docs\":\"the result went from `[Doc]` to `Shelf`\",\"newest\":\"parameter `ds` is gone\"}");
    // A bug shows where the comparison is possible again.
    let (c, out) = d.patch("m.oopsie", &["--dry"], &edit("change", "s.top = len(w)"));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"callers_changed\":[{\"call\":\"main() with stdin ");
    // Only a part is left out if a parameter is dropped.
    let less = format!("@change docs {}\nfn docs() -> [Doc] {{ return [] }}\n@change main {}\nfn main() uses io {{ print(newest(docs())) }}\n", d.hash("m.oopsie", "docs"), d.hash("m.oopsie", "main"));
    let (c, out) = d.patch("m.oopsie", &["--dry"], &less);
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"not_compared\":{\"docs\":\"not compared: parameter `line` is gone, and all cases need it\"}");
}

#[test]
fn what_cannot_be_compared_is_judged_by_what_uses_it() {
    let (d, edit) = shelf("vouch");
    let go = |flags: &[&str], text: &str| d.patch("m.oopsie", &[&["--dry", "--forbid-change"], flags].concat(), text);
    let good = "s.top = max(s.top, len(w))";
    // Another way to keep things inside is no change if the program does the same.
    let (c, out) = go(&[], &edit("change", good));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"docs\":\"the result went from `[Doc]` to `Shelf`\",\"newest\":\"parameter `ds` is gone\"");
    has(&out, "\"judged_by\":{\"docs, newest\":\"`main`\"}");
    let (c, out) = go(&[], &edit("change", "s.top = len(w)"));
    assert_eq!(c, 1, "{}", out);
    has(&out, "and `main`, which uses it, behaves differently");
    has(&out, "\"counterexample\":{\"call\":\"main() with stdin \\\"");
    // The part of the edit that no input reached is named.
    let rare = "if w == \"rare \" + to_str(len(line)) {\n      s.top = 7\n    }\n    s.top = max(s.top, len(w))";
    let (c, out) = go(&[], &edit("change", rare));
    assert_eq!(c, 1, "{}", out);
    has(&out, "no input of `main`, which uses it, ran `s.top = 7`");
    assert_eq!(go(&["--untested"], &edit("change", rare)).0, 0);
    // One that may change itself proves nothing, but with a limit it does.
    let h = d.hash("m.oopsie", "main");
    let main = |limit: &str, more: &str| format!("@change main {}{}\nfn main() uses io {{\n  while true {{\n    let l = read_line() ?? \"\"\n    if l == \"\" {{ return }}\n    if l == \"help\" {{ print(\"lines\") }} else {{ print(newest(docs(l)){}) }}\n  }}\n}}\n", h, limit, more);
    let (c, out) = go(&["--allow-change", "main"], &(edit("change", good) + &main("", "")));
    assert_eq!(c, 1, "{}", out);
    has(&out, "`main`, which uses it, may differ itself, so it proves nothing. Say when: `@change main HASH where COND`");
    let (c, out) = go(&[], &(edit("change", good) + &main(" where contains(stdin, \"help\")", "")));
    assert_eq!(c, 0, "{}", out);
    let (c, out) = go(&[], &(edit("change", good) + &main(" where contains(stdin, \"help\")", " + 1")));
    assert_eq!(c, 1, "{}", out);
    // Where it may differ it proves nothing, and if that is wherever it uses the others, the reply says so.
    let (c, out) = go(&[], &(edit("change", good) + &main(" where stdin != \"\"", " + 1")));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"judged_by\":{\"docs, newest\":\"nothing: `main` ran it only where its own `where` holds. Test it yourself\"}");
}

#[test]
fn a_change_can_be_limited_to_some_inputs() {
    let d = shop("where");
    let h = d.hash("stock.oopsie", "add");
    let add = |test: &str| format!("fn add(mut s: Stock, name: str, n: int) -> bool {{\n  if {} {{ return false }}\n  s.items[name] = (get(s.items, name) ?? 0) % 1000 + n\n  push(mut s.log, name)\n  return true\n}}\n", test);
    let go = |limit: &str, test: &str| d.patch("main.oopsie", &["--dry"], &format!("@change add {} where {}\n{}", h, limit, add(test)));
    let bigger = "name == \"\" || n <= 0 || n > LIMIT * 2";
    let (c, out) = go("n > LIMIT && n <= 2 * LIMIT", bigger);
    assert_eq!(c, 0, "{}", out);
    has(&out, "where it may differ, 0/");
    // The limit is a promise about everything else.
    let (c, out) = go("n > LIMIT && n < 2 * LIMIT", bigger);
    assert_eq!(c, 1, "{}", out);
    has(&out, "\"counterexample\"");
    has(&out, ", 200)\"");
    let (c, out) = go("true", bigger);
    assert_eq!(c, 1, "{}", out);
    has(&out, "every input tried is inside the limit, so the claim says nothing");
    let (c, out) = go("m > LIMIT", bigger);
    assert_eq!(c, 1, "{}", out);
    has(&out, "does not compile as a condition over the parameters: unknown name `m`");
    // What `main` does with its input is compared as well, and `stdin` is that input.
    let h = d.hash("main.oopsie", "main");
    let main = format!("{}    if words[0] == \"log\" {{\n      print(join(s.log, \",\"))\n      continue\n    }}\n{}", MAIN_HEAD.replace(", held: {}", ""), MAIN_TAIL);
    let go = |limit: &str, main: &str| d.patch("main.oopsie", &["--dry", "--forbid-change"], &format!("@change main {}{}\n{}", h, limit, main));
    let (c, out) = go(" where contains(stdin, \"log\")", &main);
    assert_eq!(c, 0, "{}", out);
    let (c, out) = go("", &main);
    assert_eq!(c, 1);
    has(&out, "`@change main ");
    has(&out, "with stdin \\\"log\\\\n\\\"");
    let (c, out) = go(" where contains(stdin, \"log\")", &main.replace("\"what?\"", "\"what\""));
    assert_eq!(c, 1);
    has(&out, "\"old\":\"[\\\"print\\\",\\\"what?\\\"]\"");
}

#[test]
fn changes_can_be_forbidden() {
    let d = shop("forbid");
    let h = d.hash("stock.oopsie", "total");
    let go = |flags: &[&str], claim: &str, body: &str| d.patch("stock.oopsie", &[&["--dry"], flags].concat(), &format!("@{} total {}\nfn total(s: Stock) -> int {{\n{}}}\n", claim, h, body));
    let same = "  var t = 0\n  for n in values(s.items) { t += n }\n  return t\n";
    let wrong = "  var t = 1\n  for n in values(s.items) { t += n }\n  return t\n";
    // Without the flag it passes, with a hint; with it, the claim that holds has to be made.
    let (c, out) = go(&[], "change", same);
    assert_eq!(c, 0);
    has(&out, "`@same total` holds, and says more");
    let (c, out) = go(&["--forbid-change"], "change", same);
    assert_eq!(c, 1);
    has(&out, &format!("not allowed here without a limit, and not needed: `@same total {}` holds", h));
    assert_eq!(go(&["--forbid-change"], "same", same).0, 0);
    let (c, out) = go(&["--forbid-change"], "change", wrong);
    assert_eq!(c, 1);
    has(&out, "\"smallest_change\":{\"call\":\"total(Stock { items: {}, log: [] })\",\"old\":\"0\",\"new\":\"1\"}");
    // The task may allow it for some functions, and then only for those.
    assert_eq!(go(&["--allow-change", "total,main"], "change", wrong).0, 0);
    assert_eq!(go(&["--allow-change", "add"], "change", wrong).0, 1);
    let (c, out) = go(&["--allow-change", "totl"], "change", wrong);
    assert_ne!(c, 0, "{}", out);
    // A changed constant changes functions that the patch does not mention.
    let limit = format!("@change LIMIT {}\nconst LIMIT: int = 99\n", d.hash("stock.oopsie", "LIMIT"));
    let (c, out) = d.patch("stock.oopsie", &["--dry"], &limit);
    assert_eq!(c, 0, "{}", out);
    has(&out, ", 100)\"");
    let (c, out) = d.patch("stock.oopsie", &["--dry", "--forbid-change"], &limit);
    assert_eq!(c, 1, "{}", out);
    has(&out, ", 100)\"");
    assert_eq!(d.patch("stock.oopsie", &["--dry", "--allow-change", "add"], &limit).0, 0);
}

#[test]
fn a_patch_can_edit_several_files() {
    let d = shop("files");
    let line = "fn line(s: Stock, all: bool) -> str {\n  if all { return join(keys(s.items), \" \") }\n  return f\"{len(s.items)} kinds, {total(s)} pieces\"\n}\n";
    // On its own this breaks `main`, which is in another file.
    let one = format!("@change line {}\n{}", d.hash("report.oopsie", "line"), line);
    let before = [d.read("main.oopsie"), d.read("report.oopsie"), d.read("stock.oopsie")];
    let (c, out) = d.patch("report.oopsie", &[], &one);
    assert_eq!(c, 2, "{}", out);
    has(&out, "main.oopsie:");
    has(&out, "put the edits of those into the same patch, whatever file they are in");
    assert_eq!(before, [d.read("main.oopsie"), d.read("report.oopsie"), d.read("stock.oopsie")]);
    // Together they go in, each into its own file, and a new function next to what uses it.
    let main = format!("@change main {}\n{}", d.hash("main.oopsie", "main"), (MAIN_HEAD.to_string() + MAIN_TAIL).replace(", held: {}", "").replace("line(s)", "line(s, len(words) > 1)"));
    let line = line.replace("join(keys(s.items), \" \")", "names(s)");
    let two = format!("@change line {}\n{}{}@new names\nfn names(s: Stock) -> str {{ return join(keys(s.items), \" \") }}\n", d.hash("report.oopsie", "line"), line, main);
    let (c, out) = d.patch("main.oopsie", &[], &two);
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"added_to\":{\"names\":\"report.oopsie\"}");
    has(&d.read("report.oopsie"), "fn names(");
    assert!(!d.read("main.oopsie").contains("fn names("));
    assert_eq!(before[2], d.read("stock.oopsie"));
    assert_eq!(d.go(&["run", "main.oopsie"], "add nut\nadd bolt\nshow all\nshow\n").1, "ok\nok\nnut bolt\n2 kinds, 2 pieces\n");
    // A file that starts to use another one gets its `use`.
    d.write("texts.oopsie", "fn plain(s: str) -> str { return trim(s) }\n");
    d.write("main.oopsie", &(String::from("use \"texts.oopsie\"\nfn unused() -> str { return plain(\" a\") }\n") + &d.read("main.oopsie")));
    let edit = format!("@same names {}\nfn names(s: Stock) -> str {{ return join(keys(s.items), plain(\" x \") + \" \") }}\n", d.hash("report.oopsie", "names"));
    let (c, out) = d.patch("report.oopsie", &[], &edit.replace("plain(\" x \") + \" \"", "plain(\"\") + \" \""));
    assert_eq!(c, 0, "{}", out);
    has(&d.read("report.oopsie"), "use \"texts.oopsie\"\n");
    assert_eq!(d.go(&["run", "main.oopsie"], "add nut\nadd bolt\nshow all\n").1, "ok\nok\nnut bolt\n");
}

#[test]
fn a_broken_program_is_compared_with_its_last_good_version() {
    let d = shop("good");
    assert_eq!(d.go(&["check", "main.oopsie"], "").0, 0);
    let good = d.read("stock.oopsie");
    d.write("stock.oopsie", &good.replace("t += n", "t += m"));
    let h = d.hash("stock.oopsie", "total");
    let go = |claim: &str, by: &str| d.patch("main.oopsie", &["--dry"], &format!("@{} total {}\nfn total(s: Stock) -> int {{\n  var t = 0\n  for k, n in s.items {{ t += {} }}\n  return t\n}}\n", claim, h, by));
    let (c, out) = go("same", "n");
    assert_eq!(c, 0, "{}", out);
    has(&out, "the current version does not compile, so the edit was compared with the last one that did");
    let (c, out) = go("same", "n % 7");
    assert_eq!(c, 1, "{}", out);
    has(&out, "\"counterexample\"");
    // Without one there is nothing to compare with, and the reply says so.
    fs::remove_dir_all(d.0.join(".oopsie")).unwrap();
    assert_eq!(go("same", "n").0, 1);
    let (c, out) = go("change", "n");
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"not_compared\":{\"total\":\"");
}

#[test]
fn files_that_a_program_reads_are_varied_too() {
    let d = Dir::new("known");
    let read = |n: &str| format!("fn load() -> int uses fs {{\n  var n = 0\n  attempt {{\n    for l in split(read_file(\"book.txt\")?, \"\\n\") {{\n      let p = split(l, \" \")\n      if len(p) == 2 && p[0] == \"nut\" {{ n = wrap_add(n, parse_int(p[1]) ?? {}) }}\n    }}\n  }} else {{ return -1 }}\n  return n\n}}\n", n);
    d.write("m.oopsie", &(read("0") + "fn main() uses io, fs { print(load()) }\n"));
    let (c, out) = d.claim("same", "load", &read("1"));
    assert_eq!(c, 1, "{}", out);
    has(&out, "file \\\"book.txt\\\" is \\\"nut ");
    let (c, out) = d.claim("same", "load", &read("0").replace("n = 0", "n = 1 - 1"));
    assert_eq!(c, 0, "{}", out);
}

#[test]
fn a_default_that_cannot_be_reached_needs_no_test() {
    let d = Dir::new("default");
    let head = "fn digits(s: str) -> bool {\n  if s == \"\" { return false }\n  for i in 0..len(s) {\n    if code(s, i) < '0' || code(s, i) > '9' { return false }\n  }\n  return true\n}\n";
    let date = |body: &str| format!("fn date(s: str) -> int? {{\n  let p = split(s, \"-\")\n  if len(p) != 2 || !digits(p[0]) || !digits(p[1]) || len(p[0]) != 4 || len(p[1]) != 2 {{ return none }}\n{}}}\n", body);
    d.write("m.oopsie", &(head.to_string() + &date("  let m = parse_int(p[1]) ?? 0\n  if m < 1 || m > 12 { return none }\n  return some(parse_int(p[0]) ?? 0)\n") + "fn main() uses io { print(date(\"2026-10\")) }\n"));
    // As in the pilot: the parts now have names, so the lines with the defaults changed.
    let (c, out) = d.claim("same", "date", &date("  let year = p[0]\n  let month = parse_int(p[1]) ?? 0\n  if month < 1 || month > 12 { return none }\n  return some(parse_int(year) ?? 0)\n"));
    assert_eq!(c, 0, "{}", out);
    assert!(!out.contains("untested") && !out.contains("never_reached") && !out.contains("removed_guards"), "{}", out);
    // A default that can be reached is another matter: 20 digits are no int.
    let long = date("  let m = parse_int(p[1]) ?? 0\n  if m < 1 || m > 12 { return none }\n  return some(parse_int(p[0]) ?? 7)\n").replace("len(p[0]) != 4", "len(p[0]) < 4");
    let (c, out) = d.claim("extend", "date", &long);
    assert_eq!(c, 1, "{}", out);
}

/// A counter that gives out numbers. Only the program itself makes a state in which all parts fit.
fn desk(name: &str) -> Dir {
    let d = Dir::new(name);
    d.write(
        "m.oopsie",
        "struct Desk { of: {str: int}, by: {int: str}, last: int }\n\
         fn enter(mut d: Desk, name: str) -> str fails {\n  if contains(d.of, name) { fail \"exists\" }\n  d.last += 1\n  d.of[name] = d.last\n  d.by[d.last] = name\n  return f\"{name} has {d.last}\"\n}\n\
         fn leave(mut d: Desk, name: str) -> str fails {\n  let n = get(d.of, name) ?? 0\n  if n == 0 || n > d.last || get(d.by, n) != some(name) || len(d.of) != len(d.by) { fail \"unknown\" }\n  remove(mut d.of, name)\n  remove(mut d.by, n)\n  return f\"{name} left, {len(d.of)} remain\"\n}\n\
         fn answer(mut d: Desk, line: str) -> str fails {\n  let w = split(line, \" \")\n  if w[0] == \"list\" { return join(keys(d.of), \" \") }\n  if len(w) < 2 { fail \"syntax\" }\n  match w[0] {\n    \"enter\" => return enter(mut d, w[1])?\n    \"leave\" => return leave(mut d, w[1])?\n    _ => { fail \"command\" }\n  }\n}\n\
         fn main() uses io {\n  var d = Desk { of: {}, by: {}, last: 0 }\n  while true {\n    match read_line() {\n      none => return\n      some(l) => { attempt { print(answer(mut d, l)?) } else e { print(\"error: \" + e) } }\n    }\n  }\n}\n",
    );
    d
}

#[test]
fn states_that_the_program_builds_are_tried() {
    let d = desk("states");
    let src = d.read("m.oopsie");
    let leave = |by: &str| {
        let f = &src[src.find("fn leave").unwrap()..src.find("fn answer").unwrap()];
        d.claim("same", "leave", &f.replace("  remove(mut d.of, name)\n  remove(mut d.by, n)\n", by))
    };
    // Whoever leaves must have entered: these lines run only in a state in which both maps agree.
    let (c, out) = leave("  remove(mut d.by, n)\n  if len(d.by) != 1 { remove(mut d.of, name) }\n");
    assert_eq!(c, 1, "{}", out);
    has(&out, "the two versions behave differently");
    let (c, out) = leave("  remove(mut d.by, n)\n  remove(mut d.of, name)\n");
    assert_eq!(c, 0, "{}", out);
}

#[test]
fn a_new_command_is_no_silent_change() {
    let d = desk("words");
    let src = d.read("m.oopsie");
    let f = &src[src.find("fn answer").unwrap()..src.find("fn main").unwrap()];
    let new = f.replace("    _ =>", "    \"rename\" => return enter(mut d, w[1])?\n    _ =>");
    // `main` is not edited, but its input decides whether the new line runs.
    let edit = |limit: &str| format!("@change answer {}{}\n{}", d.hash("m.oopsie", "answer"), limit, new);
    let (c, out) = d.patch("m.oopsie", &["--dry"], &edit(""));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"callers_changed\":[{\"call\":\"main() with stdin \\\"rename");
    let (c, out) = d.patch("m.oopsie", &["--dry", "--forbid-change"], &edit(" where contains(line, \"rename\")"));
    assert_eq!(c, 0, "{}", out);
    let (c, out) = d.patch("m.oopsie", &["--dry", "--forbid-change"], &edit(" where contains(line, \"names\")"));
    assert_eq!(c, 1, "{}", out);
    has(&out, "answer(Desk { of: {}, by: {}, last: 0 }, \\\"rename ");
}

#[test]
fn inputs_of_the_tests_show_what_a_program_reads() {
    let d = Dir::new("samples");
    let f = |more: &str| format!("fn seal(line: str) -> int {{\n  let p = split(line, \"/\")\n  if len(p) != 4 || len(p[0]) != 7 || !ends_with(p[1], \"-x\") || p[2] != reverse_words(p[3]) {{ return 0 }}\n{}  return len(p[1])\n}}\n", more);
    let words = "fn reverse_words(s: str) -> str {\n  var w = split(s, \" \")\n  reverse(mut w)\n  return join(w, \" \")\n}\n";
    d.write("m.oopsie", &(f("") + words + "fn main() uses io {\n  while true {\n    match read_line() {\n      none => return\n      some(l) => print(seal(l))\n    }\n  }\n}\n"));
    let edit = format!("@same seal {}\n{}", d.hash("m.oopsie", "seal"), f("  if p[2] == \"seven at nine\" { print_nothing() }\n"));
    let edit = edit.replace("{ print_nothing() }", "{ return len(p[1]) }");
    let (c, out) = d.patch("m.oopsie", &["--dry"], &edit);
    assert_eq!(c, 1, "{}", out);
    has(&out, "no input tested these parts of the edit");
    // With such a line in the input of a test it is known.
    fs::create_dir_all(d.0.join("tests/first")).unwrap();
    d.write("tests/first/in", "hello\nabcdefg/12-x/seven at nine/nine at seven\n");
    let (c, out) = d.patch("m.oopsie", &["--dry"], &edit);
    assert_eq!(c, 0, "{}", out);
}

#[test]
fn an_extension_may_not_trap_where_the_old_version_failed() {
    let d = Dir::new("traps");
    let f = |pre: &str, test: &str| format!("fn pick(xs: [int], i: int) -> int fails\n  pre {}\n{{\n{}  return xs[i]\n}}\n", pre, test);
    d.write("m.oopsie", &(f("len(xs) < 3", "  if i < 0 || i >= len(xs) { fail \"range\" }\n") + "fn main() uses io { print(pick([1], 0)?) }\n").replace("fn main() uses io {", "fn main() uses io fails {"));
    let go = |pre: &str, test: &str| d.patch("m.oopsie", &["--dry"], &format!("@extend pick {}\n{}", d.hash("m.oopsie", "pick"), f(pre, test)));
    let (c, out) = go("len(xs) < 3", "  if i < 0 || i > len(xs) { fail \"range\" }\n");
    assert_eq!(c, 1, "{}", out);
    has(&out, "\"old\":\"fails \\\"range\\\"\",\"new\":\"traps (index)");
    // Another `pre` in place of the old one is right if it lets the same inputs pass, and more.
    let (c, out) = go("len(xs) < 4", "  if i < 0 || i >= len(xs) { fail \"range\" }\n");
    assert_eq!(c, 0, "{}", out);
    let (c, out) = go("len(xs) < 2", "  if i < 0 || i >= len(xs) { fail \"range\" }\n");
    assert_eq!(c, 1, "{}", out);
    has(&out, "breaks `pre len(xs) < 2`");
}

#[test]
fn a_new_parameter_gets_a_value_that_makes_sense() {
    let d = Dir::new("sense");
    d.write("m.oopsie", "fn next(t: int) -> int\n  pre t >= 0 && t < 1000000\n{\n  var d = t + 1\n  while d % 7 > 4 { d += 1 }\n  return d\n}\nfn main() uses io { print(next(parse_int(read_line() ?? \"\") ?? 0)) }\n");
    let edit = |days: &str| {
        format!(
            "@new Week\nstruct Week {{ days: [int] }}\n@new new_week\nfn new_week() -> Week {{ return Week {{ days: [{}] }} }}\n\
             @extend next {}\nfn next(w: Week, t: int) -> int\n  pre t >= 0 && t < 1000000\n{{\n  var d = t + 1\n  while !contains(w.days, d % 7) {{ d += 1 }}\n  return d\n}}\n\
             @same main {}\nfn main() uses io {{ print(next(new_week(), parse_int(read_line() ?? \"\") ?? 0)) }}\n",
            days,
            d.hash("m.oopsie", "next"),
            d.hash("m.oopsie", "main")
        )
    };
    // Without a single day the loop never ends. The program itself says what a week is.
    let (c, out) = d.patch("m.oopsie", &["--dry"], &edit("0, 1, 2, 3, 4"));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"with\":{\"w\":\"Week { days: [0, 1, 2, 3, 4] }\"}");
    let (c, out) = d.patch("m.oopsie", &["--dry"], &edit("0, 1, 2, 3, 5"));
    assert_eq!(c, 1, "{}", out);
}

/// Orders with one item, and an edit that lets them have several, each with a rebate.
#[test]
fn what_depends_on_something_that_is_gone_is_not_called_a_difference() {
    let d = Dir::new("gone");
    let show = |none: &str, some: &str| format!("fn show(b: Book, n: int) -> str fails {{\n  match get(b.orders, n) {{\n    none => {{ fail \"{}\" }}\n    some(o) => {}\n  }}\n}}\n", none, some);
    let main = |order: &str| format!("fn main() uses io {{\n  var b = Book {{ orders: {{}} }}\n  while true {{\n    let w = split(read_line() ?? \"quit\", \" \")\n    if w[0] == \"quit\" {{ return }}\n    if w[0] == \"order\" && len(w) == 3 {{ b.orders[count(b) + 1] = {} }}\n    attempt {{ print(show(b, len(w))?) }} else e {{ print(\"error: \" + e) }}\n  }}\n}}\n", order);
    let old = "struct Order { item: str, pieces: int, back: int }\nstruct Book { orders: {int: Order} }\nfn count(b: Book) -> int { return len(b.orders) }\n";
    d.write("m.oopsie", &(old.to_string() + &show("order", "return f\"{o.pieces - o.back} {o.item}\"") + &main("Order { item: w[1], pieces: len(w[2]), back: 0 }")));
    let edit = |none: &str, some: &str| {
        format!(
            "@change Order {}\nstruct Order {{ rebate: int, lines: {{str: int}} }}\n@change show {}\n{}@same main {}\n{}",
            d.hash("m.oopsie", "Order"),
            d.hash("m.oopsie", "show"),
            show(none, some),
            d.hash("m.oopsie", "main"),
            main("Order { rebate: 0, lines: {w[1]: len(w[2])} }")
        )
    };
    let all = "{\n      var out: [str] = []\n      for i, k in o.lines { push(mut out, f\"{k} {i}\") }\n      return join(out, \", \")\n    }";
    let (c, out) = d.patch("m.oopsie", &["--dry"], &edit("order", all));
    assert_eq!(c, 0, "{}", out);
    // The count of pieces is not taken for the rebate, although both are numbers.
    assert!(!out.contains("renamed"), "{}", out);
    has(&out, "`Order.item`, `Order.pieces`, `Order.back` are gone");
    // Functions that the patch does not mention are no exception.
    has(&out, "count\":\"compared only in part");
    // `main` is compared in full, and it uses the others.
    let (c, out) = d.patch("m.oopsie", &["--dry", "--forbid-change"], &edit("order", all));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"judged_by\":{\"show\":\"`main`\"}");
    // A difference that has nothing to do with it is one.
    let (c, out) = d.patch("m.oopsie", &["--dry", "--forbid-change"], &edit("none", all));
    assert_eq!(c, 1, "{}", out);
    has(&out, "\"old\":\"[\\\"print\\\",\\\"error: order\\\"]\"");
}

/// The old version counts seconds. Where that takes too long, nothing is compared, and that is said.
#[test]
fn an_input_that_the_old_version_does_not_finish_is_no_evidence() {
    let d = Dir::new("unfinished");
    let old = r#"const DAY: int = 86400

fn after(t: int, n: int) -> int
  pre t >= 0
{
  var left = n
  var now = t
  while left > 0 {
    if now / DAY % 7 < 5 { left -= 1 }
    now += 1
  }
  return now
}

fn count(n: int) -> int {
  var k = 0
  for i in 0..n { k += 1 }
  return k
}

fn week(n: int) -> int { return after(0, DAY + n % DAY) }

fn main() uses io { print(after(0, 60) + count(4) + week(1)) }
"#;
    d.write("m.oopsie", old);
    let by_day = |days: &str| {
        format!(
            r#"@faster after {}
fn after(t: int, n: int) -> int
  pre t >= 0
{{
  var left = n
  var now = t
  while left > 0 {{
    let end = (now / DAY + 1) * DAY
    if now / DAY % 7 {} {{
      if left <= end - now {{ return now + left }}
      left -= end - now
    }}
    now = end
  }}
  return now
}}
"#,
            d.hash("m.oopsie", "after"),
            days
        )
    };
    let (c, out) = d.patch("m.oopsie", &["--dry"], &by_day("< 5"));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"unfinished\":\"the old version did not finish on ");
    // The two days without work take the old version two million steps. A second try gets there.
    let (c, out) = d.patch("m.oopsie", &["--dry"], &by_day("< 6"));
    assert_eq!(c, 1, "{}", out);
    has(&out, "the two versions behave differently");
    // No second try gets here, so nothing speaks for it.
    let quick = |claim: &str| format!("@{} count {}\nfn count(n: int) -> int {{\n  var k = 0\n  if n > 9000000 {{\n    return n\n  }}\n  for i in 0..n {{ k += 1 }}\n  return k\n}}\n", claim, d.hash("m.oopsie", "count"));
    for claim in ["same", "extend"] {
        let (c, out) = d.patch("m.oopsie", &["--dry"], &quick(claim));
        assert_eq!(c, 1, "{}", out);
        has(&out, "+ return n  (the old version did not finish where this ran)");
        has(&out, "add an `ex` that does, pass --effort 10 to let the old version run longer, or pass --untested");
    }
    assert_eq!(d.patch("m.oopsie", &["--dry", "--effort", "10"], &quick("same")).0, 0);
    assert_eq!(d.patch("m.oopsie", &["--dry", "--untested"], &quick("same")).0, 0);
    // The same for a function that the patch does not mention.
    let back = format!("@change after {}\nfn after(t: int, n: int) -> int\n  pre t >= 0\n{{\n  if n < 0 {{ return t + n }}\n{}", d.hash("m.oopsie", "after"), &old[old.find("  var left").unwrap()..old.find("fn count").unwrap()]);
    let (c, out) = d.patch("m.oopsie", &["--dry"], &back);
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"not_compared\":{\"week");
    has(&out, "compared only in part: the old version did not finish on ");
}

#[test]
fn warnings_about_overflow_are_about_numbers_that_occur() {
    let d = Dir::new("absurd");
    d.write("m.oopsie", "fn add(a: int, b: int) -> int { return a + b }\nfn mix(s: str) -> int {\n  var h = 7\n  for i in 0..len(s) { h = h * 1000003 + code(s, i) }\n  return h\n}\nfn main() uses io { print(add(mix(\"a\"), 1)) }\n");
    let (c, out, _) = d.go(&["check", "m.oopsie"], "");
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"fn\":\"mix\",\"kind\":\"overflow\"");
    assert!(!out.contains("\"fn\":\"add\",\"kind\":\"overflow\""), "{}", out);
}

#[test]
fn numbers_that_a_program_never_has_are_only_mentioned() {
    let d = Dir::new("huge");
    let sell = |body: &str| format!("fn sell(mut s: Shop, name: str, n: int) -> int fails {{\n{}  s.of[name] = s.of[name] - n\n  return s.of[name]\n}}\n", body);
    let (old, new) = ("  if get(s.of, name) == none { fail \"item\" }\n  s.entries += 1\n", "  s.entries += 1\n  if get(s.of, name) == none { fail \"item\" }\n");
    let main = "fn main() uses io {\n  var s = Shop { entries: 0, of: {\"nut\": 5, \"bolt\": 7} }\n  while true {\n    let w = split(read_line() ?? \"\", \" \")\n    if w[0] == \"\" { return }\n    let n = if len(w) > 1 && len(w[1]) < 4 { parse_int(w[1]) ?? 0 } else { 1 }\n    attempt { print(sell(mut s, w[0], n)?) } else e { print(e) }\n  }\n}\n";
    let shop = "struct Shop { entries: int, of: {str: int} }\n";
    d.write("m.oopsie", &(shop.to_string() + &sell(old) + main));
    // Only after 9223372036854775807 entries does the order of the two lines matter.
    let (c, out) = d.claim("same", "sell", &sell(new));
    assert_eq!(c, 0, "{}", out);
    has(&out, "\"huge\":\"the new version overflows on numbers like ");
    // One on smaller numbers counts, even if `main` never passes them.
    let (c, out) = d.claim("same", "sell", &sell(new).replace("name] - n", "name] - max(n, -900)"));
    assert_eq!(c, 1, "{}", out);
    has(&out, "\"counterexample\"");
    // Nor does it matter how large they are if the code itself speaks of such numbers.
    let near = |by: &str| sell(old).replace("  s.entries += 1\n", &format!("  if s.entries {} 9223372036854775807 {{ s.entries += 1 }}\n", by));
    d.write("m.oopsie", &(shop.to_string() + &near("<") + main));
    let (c, out) = d.claim("same", "sell", &near("<="));
    assert_eq!(c, 1, "{}", out);
    has(&out, "traps (overflow)");
    // If nothing calls the function, no number is known to be too large.
    d.write("m.oopsie", &(shop.to_string() + &sell(old) + "fn main() uses io { print(1) }\n"));
    let (c, out) = d.claim("same", "sell", &sell(new));
    assert_eq!(c, 1, "{}", out);
    has(&out, "traps (overflow)");
}
