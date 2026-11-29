#!/bin/bash
# A trial on GitHub's throwaway macOS machine only: what /usr/bin/python3, xcode-select -p and the dashboard's own
# first act do once Apple's developer tools are moved aside. Nothing is installed, no installer is run or answered,
# nothing is restored (the machine is thrown away after the job). Program names only, never command lines.
set -u
LIMIT=60          # seconds a command may run before the trial ends it (its own child, by its exact number)
AFTER=15          # seconds the process list is read after each command ends, for an installer that starts late

now() { /usr/bin/perl -MTime::HiRes=time -e 'printf "%.3f\n", time'; }
names() { /bin/ps -A -o comm= | /usr/bin/sed 's#.*/##' | /usr/bin/sort -u; }
BASE=$(mktemp); names > "$BASE"
new_names() { names | /usr/bin/comm -13 "$BASE" - | /usr/bin/grep -i 'install' | /usr/bin/tr '\n' ';'; }

# The read that starts nothing: file reads of the tools' places, three answers each.
tools_read() {
  for p in /Library/Developer/CommandLineTools/usr/bin/python3 /var/db/xcode_select_link; do
    if [ -L "$p" ] || [ -e "$p" ]; then
      if [ -L "$p" ]; then
        t=$(/usr/bin/readlink "$p" 2>/dev/null) && { [ -e "$t" ] && w="there, a link to a place that is there" || w="there, a link to a place that is not there"; } || w="could not be read"
      else w="there"; fi
    else
      w="not there (or a folder above it could not be searched)"
    fi
    echo "   read (starts nothing): $p: $w"
  done
}

measure() {
  local label=$1; shift
  local out err t0 t1 pid code seen="" killed=no
  out=$(mktemp); err=$(mktemp)
  t0=$(now)
  env -u DEVELOPER_DIR "$@" >"$out" 2>"$err" </dev/null &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    seen="$seen$(new_names)"
    if /usr/bin/perl -e "exit(!($(now) - $t0 > $LIMIT))"; then kill "$pid" 2>/dev/null; killed=yes; break; fi
    sleep 0.5
  done
  wait "$pid"; code=$?
  t1=$(now)
  for _ in $(seq 1 $((AFTER * 2))); do seen="$seen$(new_names)"; sleep 0.5; done
  seen=$(echo "$seen" | /usr/bin/tr ';' '\n' | /usr/bin/sed '/^$/d' | /usr/bin/sort -u | /usr/bin/tr '\n' ';')
  echo "-- $label"
  echo "   exit: $code; ended by the trial at ${LIMIT} s: $killed; wall time: $(/usr/bin/perl -e "printf '%.2f', $t1 - $t0") s"
  echo "   first output line: $(head -1 "$out")"
  echo "   first error line: $(head -1 "$err")"
  echo "   error lines: $(wc -l < "$err" | tr -d ' ')"
  echo "   a new program whose name holds 'install' (by name, during the run and ${AFTER} s after): ${seen:-none}"
  rm -f "$out" "$err"
}

run_all() {
  tools_read
  measure "/usr/bin/python3 -V" /usr/bin/python3 -V
  measure "/usr/bin/python3 -V (a second time)" /usr/bin/python3 -V
  measure "/usr/bin/xcode-select -p" /usr/bin/xcode-select -p
  measure "/usr/bin/python3 -I scripts/dashboard.py --version (the tool's first act)" /usr/bin/python3 -I scripts/dashboard.py --version
}

echo "== the image: ${ImageOS:-?} ${ImageVersion:-?}; macOS $(/usr/bin/sw_vers -productVersion) ($(/usr/bin/sw_vers -buildVersion)); $(/usr/bin/uname -m)"
echo "== programs already running whose name holds 'install' (left out of every count below): $(/usr/bin/grep -i install "$BASE" | /usr/bin/tr '\n' ';')"
echo
echo "== A. with the developer tools as the image has them (control)"
run_all
echo
echo "== B. the developer tools moved aside (STEERED, inside this throwaway machine only; nothing is restored)"
ASIDE="${RUNNER_TEMP:?}/trial-aside"  # the runner's own temp folder, on the same volume
sudo /bin/mkdir -p "$ASIDE"
moved=0
for p in /Applications/Xcode*.app /Library/Developer/CommandLineTools /var/db/xcode_select_link; do
  if [ -L "$p" ] || [ -e "$p" ]; then
    sudo /bin/mv "$p" "$ASIDE/$(echo "$p" | /usr/bin/tr '/' '_')" && moved=$((moved + 1)) || echo "   could not move aside: $(basename "$p")"
  fi
done
echo "   moved aside: $moved place(s) (the Xcode apps, the command line tools, the selected tools' link)"
run_all
echo
echo "== B, 60 s later, once more (does a second look start anything new?)"
sleep 60
measure "/usr/bin/python3 -V (60 s later)" /usr/bin/python3 -V
echo
echo "== the words: seen once on a hosted macOS image ${ImageOS:-?} ${ImageVersion:-?} with the developer tools moved aside by the trial (steered)"
