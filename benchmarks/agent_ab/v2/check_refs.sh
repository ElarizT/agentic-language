#!/bin/bash
# Do the reference solutions compile, and pass the tests that the agents see? usage: check_refs.sh [TASK...]
cd "$(dirname "$0")/tasks"
bin=$(mktemp -d); ln -s "$(cd ../../../../target/release && pwd)/oopsie" $bin/ratchet; export PATH=$PATH:$bin
for t in ${*:-*}; do for l in python ratchet; do
  w=$(mktemp -d); cp $t/$l/* $w; cp $t/ref/$l/* $w 2>/dev/null; cp -r $t/tests $w; cp ../run.sh $w/tests
  if [ $l = python ]; then (cd $w && mypy main.py | grep -v Success); else (cd $w && ratchet check main.rat | cut -c1-900 | grep -v '^{"ok":true'); fi
  (cd $w && bash tests/run.sh > out) && echo "$t $l: visible tests ok" || { echo "$t $l:"; grep -v ^ok $w/out | head -20; }
done; done
