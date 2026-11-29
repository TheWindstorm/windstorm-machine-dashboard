#!/bin/bash
# A trial on GitHub's throwaway macOS machine only (the second, mended): which python3 answers, and what xcode-select -p
# and the dashboard's own first act do, with the developer tools as the image has them, then moved aside, under a clean
# environment and with the PATH as the image has it. Nothing is installed, no installer is started by a line of this
# trial or answered, nothing is restored (the machine is thrown away after the job). Program names only.
set -u
LIMIT=60          # seconds a command may run before the trial ends it (its own child, by its exact number)
AFTER=15          # seconds the process list is read after each command ends, for a helper that starts late

now() { /usr/bin/perl -MTime::HiRes=time -e 'printf "%.3f\n", time'; }
names() { /bin/ps -A -o comm= | /usr/bin/sed 's#.*/##' | /usr/bin/sort -u; }
BASE=$(mktemp); names > "$BASE"
new_names() { names | /usr/bin/comm -13 "$BASE" - | /usr/bin/tr '\n' ';'; }
CLEAN=(/usr/bin/env -i "HOME=$HOME" "PATH=/usr/bin:/bin:/usr/sbin:/sbin")
IMAGE=(/usr/bin/env -u DEVELOPER_DIR)

# The read: the shell's own test on each name (a link is followed by the test itself), and whether a link's text
# begins with a slash. The tests start nothing; readlink is started only to read a link's first character.
tools_read() {
  for p in /Library/Developer/CommandLineTools/usr/bin/python3 /var/db/xcode_select_link; do
    if [ -e "$p" ]; then w="there (followed)"; else w="not there (followed), or a folder on the way could not be searched"; fi
    if [ -L "$p" ]; then
      t=$(/usr/bin/readlink "$p" 2>/dev/null)
      case "$t" in /*) w="$w; a link whose text begins with a slash";; "") w="$w; a link whose text could not be read";; *) w="$w; a link whose text does not begin with a slash";; esac
    fi
    echo "   read: $p: $w"
  done
}

measure() {  # label, then the command
  local label=$1; shift
  local out err t0 t1 pid code seen="" killed=no
  out=$(mktemp); err=$(mktemp)
  t0=$(now)
  "$@" >"$out" 2>"$err" </dev/null &
  pid=$!
  while kill -0 "$pid" 2>/dev/null; do
    seen="$seen$(new_names)"
    if /usr/bin/perl -e "exit(!($(now) - $t0 > $LIMIT))"; then kill "$pid" 2>/dev/null; killed=yes; break; fi
    sleep 0.5
  done
  wait "$pid"; code=$?
  t1=$(now)
  for _ in $(seq 1 $((AFTER * 2))); do seen="$seen$(new_names)"; sleep 0.5; done
  seen=$(echo "$seen" | /usr/bin/tr ';' '\n' | /usr/bin/sed '/^$/d' | /usr/bin/sort -u \
         | /usr/bin/awk 'tolower($0) ~ /install/ {printf "%s [holds install];", $0; next} {printf "%s;", $0}')
  echo "-- $label"
  echo "   exit: $code; ended by the trial at ${LIMIT} s: $killed; wall time: $(/usr/bin/perl -e "printf '%.2f', $t1 - $t0") s"
  echo "   first output line: $(head -1 "$out")"
  echo "   first error line: $(head -1 "$err")"
  echo "   error lines: $(wc -l < "$err" | tr -d ' ')"
  echo "   new program names (during the run and ${AFTER} s after, against the list at the start): ${seen:-none}"
  rm -f "$out" "$err"
}

part() {  # the part's name, then the env command it runs every command under
  local env_name=$1; shift
  echo "   PATH in this part: $("$@" /bin/sh -c 'echo "$PATH"' </dev/null)"
  tools_read
  measure "[$env_name] /usr/bin/python3 -V" "$@" /usr/bin/python3 -V
  measure "[$env_name] which answered for /usr/bin/python3" "$@" /usr/bin/python3 -I -c 'import sys; print(sys.executable, sys.version.split()[0])'
  measure "[$env_name] which answered for python3 by name" "$@" python3 -I -c 'import sys; print(sys.executable, sys.version.split()[0])'
  measure "[$env_name] /usr/bin/xcode-select -p" "$@" /usr/bin/xcode-select -p
  measure "[$env_name] /usr/bin/python3 -I scripts/dashboard.py --version (the tool's first act)" "$@" /usr/bin/python3 -I scripts/dashboard.py --version
  measure "[$env_name] python3 -I scripts/dashboard.py --version, by name as the mod's line starts it" "$@" python3 -I scripts/dashboard.py --version
}

echo "== the image: ${ImageOS:-?} ${ImageVersion:-?}; macOS $(/usr/bin/sw_vers -productVersion) ($(/usr/bin/sw_vers -buildVersion)); $(/usr/bin/uname -m)"
echo "== programs already running at the start: $(wc -l < "$BASE" | tr -d ' ') names (left out of every list below)"
echo
echo "== 1. the control: the developer tools as the image has them, the PATH as the image has it"
part "control" "${IMAGE[@]}"
echo
echo "== 2. the developer tools moved aside (STEERED, inside this throwaway machine only; nothing is restored)"
ASIDE="${RUNNER_TEMP:?}/trial-aside"  # the runner's own temp folder, on the same volume
sudo /bin/mkdir -p "$ASIDE"
moved=0
for p in /Applications/Xcode*.app /Library/Developer/CommandLineTools /var/db/xcode_select_link; do
  if [ -L "$p" ] || [ -e "$p" ]; then
    sudo /bin/mv "$p" "$ASIDE/$(echo "$p" | /usr/bin/tr '/' '_')" && moved=$((moved + 1)) || echo "   could not move aside: $(basename "$p")"
  fi
done
echo "   moved aside: $moved place(s) (the Xcode apps, the command line tools, the selected tools' link)"
echo
echo "== 2a. tools aside, a clean environment (env -i: HOME, and PATH /usr/bin:/bin:/usr/sbin:/sbin)"
part "clean" "${CLEAN[@]}"
echo
echo "== 2b. tools aside, the PATH as the image has it"
part "image PATH" "${IMAGE[@]}"
echo
echo "== 2a once more, 60 s later (does a second look start anything new?)"
sleep 60
measure "[clean, 60 s later] /usr/bin/python3 -V" "${CLEAN[@]}" /usr/bin/python3 -V
echo
echo "== the words: seen once on a hosted macOS image ${ImageOS:-?} ${ImageVersion:-?} with the developer tools moved aside by the trial (steered)"
