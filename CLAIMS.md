# Claims: edits that must prove something

`oopsie edit` writes what you send and tells you what became different. `oopsie patch` writes an edit only if a claim about it holds. Use it where a difference must be impossible: refactoring, making something faster, or a change that may show only under a condition.

A claim is tested against the old version, `main` also on the files `in` and `*.in` below `tests`. If false, you get a counterexample and nothing changes. A patch can edit all files of the program, and must include what the edit would break.

```
oopsie ls F              # hash and signature of every definition
oopsie ctx F NAME        # the source of NAME, its hash, and what it depends on
oopsie patch F <<'END'
@same area 3f2a9c01de
fn area(s: Shape) -> float ...whole new definition...
@new helper
fn helper() -> int ...
END
```

A claim passes only if:
- `@new name`: it did not exist; its examples and contracts hold
- `@same name hash`: same results and effects on every tested input
- `@faster name hash`: same, with at most 0.95 of the steps
- `@extend name hash`: same wherever the old version succeeded; where it failed, anything but a trap
- `@fix name hash`: it adds an `ex` that the old version fails
- `@change name hash`: always; differences are reported
- `@change name hash where COND` (also `@fix`): no difference unless COND holds, which is over the parameters (`where n > LIMIT`) and, if the function reads it, `stdin`, the whole input (`where contains(stdin, "undo")`)
- `@delete name hash`: nothing uses it any more

With `--forbid-change`, `@change` and `@fix` need a `where`, except for `--allow-change f,g`.

An edit may change types and signatures: values are matched by the names of fields and parameters. A new field can hold anything under `@same` (`any`) and has one value under `@extend` (`with`). `not_compared` lists what has no counterpart, `judged_by` the callers that were compared instead; test the rest yourself.

Only `@change` may drop or loosen a `post`, `ex`, `cost`, `pre` or effect list, add `trust` (also by calling a helper that has it; a new such helper is `@change name` without a hash), or replace a definition that doesn't compile. A claim is refused as `untested` if the edit touches a line that never ran or a condition (each part of `a && b` counts) that never came out both ways: add an `ex` that does it, or pass `--untested`. Keep bounds checks and `?? default` even if nothing ever needs them: a new one is only noted (`guards`), and deleting one is refused (`removed_guards`) except under `@change`. A stale hash gets you the current source.
