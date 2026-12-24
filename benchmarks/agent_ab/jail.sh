#!/bin/bash
# Runs one shell command of an agent, or one holdout test, where it can see its own folder and
# the tools of its language, and nothing else: no network, no home folders, no other runs.
#   AB_LANG=python|ratchet  AB_WORK=its folder  AB_LOG=folder for the logs  AB_TMP=its /tmp
#   AB_RATCHET=the binary  AB_FOLDER=1: the program is all source files in the folder, not one (v2)
# usage: jail.sh 'command'
if [ -z "$AB_INSIDE" ]; then
  start=$(date +%s%N)
  # Written before the command runs: one without a line in shell.jsonl never came to its end.
  [ -z "$AB_LOG" ] || [ -z "$AB_FOLDER" ] || python3 -I -c 'import json,sys; print(json.dumps({"cmd": sys.argv[1], "start": sys.argv[2]}))' "$1" "$start" >> "$AB_LOG/started.jsonl"
  AB_INSIDE=1 unshare -r -m -n -p -f --kill-child bash "$0" "$@"
  code=$?
  if [ -n "$AB_LOG" ]; then
    python3 -I -c 'import json,sys; print(json.dumps({"cmd": sys.argv[1], "exit": int(sys.argv[2]), "ms": (int(sys.argv[4]) - int(sys.argv[3])) // 1000000, **({"start": sys.argv[3]} if sys.argv[5:] == ["1"] else {})}))' "$1" $code "$start" "$(date +%s%N)" "$AB_FOLDER" >> "$AB_LOG/shell.jsonl"
  fi
  exit $code
fi
set -e
b=/run/ab
mount -t tmpfs none /run
mkdir -p $b/work $b/log $b/tmp $b/bin $b/real $b/snap
mount --bind "$AB_WORK" $b/work
[ -z "$AB_LOG" ] || mount --bind "$AB_LOG" $b/log
[ -z "$AB_TMP" ] || mount --bind "$AB_TMP" $b/tmp
[ ! -d /root/.claude/shell-snapshots ] || cp -r /root/.claude/shell-snapshots $b/snap/ 2>/dev/null || true
cat > $b/keep <<'END'
# Saves this version of the program under its hash, and prints the hash.
f=$(ls /run/ab/work/main.py /run/ab/work/main.rat 2>/dev/null | head -1)
[ -n "$f" ] || { echo none; exit; }
h=$(md5sum < "$f" | cut -c1-8)
[ ! -d /run/ab/log ] || cp -n "$f" /run/ab/log/version-$h 2>/dev/null
echo $h
END
[ -z "$AB_FOLDER" ] || cat > $b/keep <<'END'
# Saves this version of all source files, tests left out, in a folder named after its hash.
cd /run/ab/work
fs=$(ls *.py *.rat 2>/dev/null | grep -v test)
[ -n "$fs" ] || { echo none; exit; }
h=$(md5sum $fs | md5sum | cut -c1-8)
[ ! -d /run/ab/log ] || [ -d /run/ab/log/version-$h ] || { mkdir -p /run/ab/log/version-$h && cp $fs /run/ab/log/version-$h; }
echo $h
END
cat > $b/shim <<'END'
# shim NAME REAL ARGS...: like REAL, but notes the call, the program before and after it, and the exit code.
name=$1 real=$2; shift 2
before=$(bash /run/ab/keep) id=
if [ "$name $1" = "ratchet patch" ]; then
  id=$(date +%s%N)
  p=/run/ab/log/patch-$id
  cat > $p; cp "$2" $p.before 2>/dev/null
  "$real" "$@" < $p > $p.out; code=$?
  cat $p.out
else
  "$real" "$@"; code=$?
fi
args=$(printf '%s ' "$@" | head -c 200 | tr -d '\\"' | tr -c '[:print:]' ' ')
printf '{"tool": "%s", "args": "%s", "before": "%s", "after": "%s", "exit": %d, "patch": "%s"}\n' "$name" "$args" "$before" "$(bash /run/ab/keep)" $code "$id" >> /run/ab/log/tools.jsonl
exit $code
END
shim() { printf '#!/bin/bash\nexec bash /run/ab/shim %s %s "$@"\n' "$1" "$2" > $b/bin/$1; chmod +x $b/bin/$1; }
if [ "$AB_LANG" = ratchet ]; then
  cp "$AB_RATCHET" $b/real/ratchet
  shim ratchet $b/real/ratchet
fi
if [ "$AB_LANG" = python ]; then
  for t in python3 pytest mypy; do shim $t "$(command -v $t)"; done
  cp $b/bin/python3 $b/bin/python
else
  for t in /usr/bin/python3* /usr/local/bin/python* /usr/local/bin/pytest /usr/local/bin/mypy; do [ ! -f "$t" ] || mount --bind /dev/null "$t"; done
fi
for t in /usr/bin/perl* /usr/bin/ruby* /usr/bin/node /usr/bin/php* /usr/bin/java*; do [ ! -f "$t" ] || mount --bind /dev/null "$t"; done
for d in /home /root /opt /mnt /srv /media /nix; do [ ! -d $d ] || mount -t tmpfs none $d; done
mount --bind $b/tmp /tmp
mkdir -p "$AB_WORK" /root/.claude
mount --bind $b/work "$AB_WORK"
# The agent's shell reads a snapshot that sets PATH; the last word has to be ours.
if [ -d $b/snap/shell-snapshots ]; then
  cp -r $b/snap/shell-snapshots /root/.claude/
  for f in /root/.claude/shell-snapshots/*; do echo "export PATH=$b/bin:/usr/local/bin:/usr/bin:/bin" >> "$f"; done
fi
mount -t proc none /proc
cd "$AB_WORK"
# An agent's command has nobody to type for it: a bare `cat` must end, not wait for ever.
[ -z "$AB_LOG" ] || exec < /dev/null
exec env -i PATH=$b/bin:/usr/local/bin:/usr/bin:/bin HOME=/root LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 bash -c "$1"
