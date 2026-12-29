#!/bin/bash
# Runs the tests in this folder: each has the input `in` and the output `out` that it must give.
# The files in `before`, if there are any, are there at the start; those in `after` at the end.
here=$(cd "$(dirname "$0")" && pwd)
d=$(mktemp -d)
if [ -f "$here/../main.rat" ]; then
  ratchet build "$here/../main.rat" -o "$d/program" > "$d/built" || { cat "$d/built"; exit 1; }
  run="$d/program"
elif [ -f "$here/../main.oopsie" ]; then
  oopsie build "$here/../main.oopsie" -o "$d/program" > "$d/built" || { cat "$d/built"; exit 1; }
  run="$d/program"
else
  run="python3 $here/../main.py"
fi
bad=0
for t in "$here"/*/; do
  w=$(mktemp -d)
  [ ! -d "$t/before" ] || cp -r "$t/before/." "$w"
  (cd "$w" && timeout 20 $run < "$t/in" > "$d/out" 2> "$d/err")
  if diff "$t/out" "$d/out" > "$d/diff" && { [ ! -d "$t/after" ] || diff -r "$t/after" "$w" >> "$d/diff"; }; then
    echo "ok   $(basename "$t")"
  else
    echo "FAIL $(basename "$t")"; cat "$d/diff"; tail -5 "$d/err"; bad=1
  fi
done
exit $bad
