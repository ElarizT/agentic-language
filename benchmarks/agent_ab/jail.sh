#!/bin/bash
# Runs one shell command of an agent, or one holdout test, where it can see its own folder and
# the tools of its language, and nothing else: no network, no home folders, no other runs.
#   AB_LANG=python|ratchet|oopsie (the same language under its new name)  AB_WORK=its folder  AB_LOG=folder for the logs  AB_TMP=its /tmp
#   AB_RATCHET=the binary  AB_FOLDER=1: the program is all source files in the folder, not one (v2)
#   AB_PATCH_FLAGS=what each `ratchet patch` gets as well, such as --forbid-change
#   AB_GATE=1: the command `gate` of pygate is there (v3). 0: it isn't, all else is the same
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
echo "$AB_PATCH_FLAGS" > $b/flags
cat > $b/keep <<'END'
# Saves this version of the program under its hash.
save() {
  f=$(ls /run/ab/work/main.py /run/ab/work/main.rat 2>/dev/null | head -1)
  [ -n "$f" ] || { h=none; return; }
  h=$(md5sum < "$f" | cut -c1-8)
  [ ! -d /run/ab/log ] || cp -n "$f" /run/ab/log/version-$h 2>/dev/null
}
END
[ -z "$AB_FOLDER" ] || cat > $b/keep <<'END'
# Saves this version of all source files, tests left out, in a folder named after its hash.
save() {
  fs=$(cd /run/ab/work; ls *.py *.rat *.oopsie 2>/dev/null | grep -v test)
  [ -n "$fs" ] || { h=none; return; }
  h=$(cd /run/ab/work; md5sum $fs | md5sum | cut -c1-8)
  [ ! -d /run/ab/log ] || [ -d /run/ab/log/version-$h ] || (mkdir -p /run/ab/log/version-$h && cd /run/ab/work && cp $fs /run/ab/log/version-$h)
}
END
cat > $b/shim <<'END'
# Like `real`, but notes the call, the program before and after it, and the exit code. An agent may start its
# program a thousand times, so few others run here, and what a Python program changes is seen at the next start.
. /run/ab/keep
# Sets `h` to the hash of the program. It is worked out again only if a file is not as it was.
keep() {
  look=$(stat -c '%n %z %s %i' /run/ab/work/*.py /run/ab/work/*.rat /run/ab/work/*.oopsie 2>/dev/null)
  [ -z "$look" ] || { [ -f /run/ab/look ] && [ "$look" = "$(< /run/ab/look)" ] && h=$(< /run/ab/hash) && return; }
  save
  echo "$look" > /run/ab/look
  echo $h > /run/ab/hash
}
keep; before=$h id= from=${EPOCHREALTIME/./}
if [ "$name $1" = "ratchet patch" ] || [ "$name $1" = "oopsie edit" ] || [ "$name $1" = "oopsie patch" ]; then
  id=${EPOCHREALTIME/./}000
  p=/run/ab/log/patch-$id flags=$(< /run/ab/flags)
  cat > $p; [ ! -f "$2" ] || cp "$2" $p.before 2>/dev/null
  if [ -n "$flags" ] && [[ " $* " == *" --allow-change"* ]]; then
    echo '{"ok":false,"applied":false,"error":"usage","msg":"`--allow-change` can'"'"'t be used here. Say with `where COND` for which inputs the task asks for something else"}' > $p.out; code=1
  else
    "$real" "$@" $flags < $p > $p.out; code=$?
  fi
  cat $p.out
else
  "$real" "$@"; code=$?
fi
ms=$(( (${EPOCHREALTIME/./} - from) / 1000 ))
args="$* "; args=${args:0:200}; args=${args//[\\\"]/}; args=${args//[^[:print:]]/ }
[ $name != ratchet ] && [ $name != oopsie ] && [ $name != gate ] || keep
printf '{"tool": "%s", "args": "%s", "before": "%s", "after": "%s", "exit": %d, "ms": %d, "patch": "%s"}\n' "$name" "$args" "$before" "$h" $code $ms "$id" >> /run/ab/log/tools.jsonl
exit $code
END
shim() { printf '#!/bin/bash\nname=%s real=%s\n. /run/ab/shim\n' "$1" "$2" > $b/bin/$1; chmod +x $b/bin/$1; }
if [ "$AB_LANG" = ratchet ]; then
  cp "$AB_RATCHET" $b/real/ratchet
  shim ratchet $b/real/ratchet
fi
if [ "$AB_LANG" = oopsie ]; then
  cp "$AB_RATCHET" $b/real/oopsie
  shim oopsie $b/real/oopsie
fi
if [ -n "$AB_GATE" ]; then      # what other runs keep in memory is not to be seen
  mount -t tmpfs none /dev/shm
fi
if [ "$AB_GATE" = 1 ]; then
  mkdir -p $b/pygate
  cp -r "$(dirname "$0")/../../pygate/pygate" $b/pygate/
  # The version to compare with is the one from before the first command, not from before the first `gate`.
  [ ! -d $b/log ] || [ -d $b/log/gate/old ] || (mkdir -p $b/log/gate && cp -r $b/work $b/log/gate/old)
  printf '#!/bin/bash\nGATE_STATE=/run/ab/log/gate PYTHONPATH=/run/ab/pygate exec %s -B -m pygate.agent "$@"\n' "$(PATH=/usr/local/bin:/usr/bin:/bin command -v python3)" > $b/real/gate
  chmod +x $b/real/gate
  shim gate $b/real/gate
fi
if [ "$AB_LANG" = python ]; then
  # Resolve against the system PATH that survives masking /home and /opt below; never create a broken empty-real shim.
  for t in python3 pytest mypy; do
    real=$(PATH=/usr/local/bin:/usr/bin:/bin command -v "$t" || true)
    [ -z "$real" ] || shim "$t" "$real"
  done
  [ ! -f $b/bin/python3 ] || cp $b/bin/python3 $b/bin/python
else
  for t in /usr/bin/python3* /usr/bin/pytest* /usr/bin/mypy* /usr/local/bin/python* /usr/local/bin/pytest /usr/local/bin/mypy; do [ ! -f "$t" ] || mount --bind /dev/null "$t"; done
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
