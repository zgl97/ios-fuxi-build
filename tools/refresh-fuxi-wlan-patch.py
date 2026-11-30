#!/usr/bin/env python3
"""Regenerate the bsd/dev/wlan.c hunk of patch 0099 from the shim source.

xnu/fuxi-wlan/fuxi_wlan.c:383 does `#include "wlan.c"`, and that wlan.c is not a
file under version control: patch 0099 carries it as a whole-file hunk whose
bytes must equal shim/fuxi-probe/wlan.c. Nothing else regenerates it, so a shim
edit without this step leaves the kernel building the previous revision.

Reads with universal newlines (git checks the shim out CRLF on this host, the
patch is LF) and writes LF. Other files in the patch are left untouched byte for
byte. Idempotent: running it twice changes nothing.
"""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / 'xnu/patches/0099-fuxi-wlan.patch'
SRC = ROOT / 'shim/fuxi-probe/wlan.c'
TARGET = 'bsd/dev/wlan.c'
HUNK = re.compile(r'^@@ -0,0 \+1,(\d+) @@$')


def main():
    lines = PATCH.read_text(encoding='utf-8').splitlines()
    try:
        at = lines.index('--- a/' + TARGET)
    except ValueError:
        raise SystemExit('FAIL: %s section not found in %s' % (TARGET, PATCH))
    if lines[at + 1] != '+++ b/' + TARGET:
        raise SystemExit('FAIL: header pair does not match at line %d' % (at + 2))
    m = HUNK.match(lines[at + 2])
    if not m:
        raise SystemExit('FAIL: unexpected hunk header %r' % lines[at + 2])
    old_count = int(m.group(1))
    body = lines[at + 3:at + 3 + old_count]
    if len(body) != old_count:
        raise SystemExit('FAIL: hunk claims %d lines, found %d' % (old_count, len(body)))
    if not all(line.startswith('+') for line in body):
        raise SystemExit('FAIL: hunk body has a line that is not an addition')
    after = lines[at + 3 + old_count:]
    if after and not after[0].startswith(('--- a/', 'diff --git')):
        raise SystemExit('FAIL: hunk body overruns into %r' % after[0])

    want = SRC.read_text(encoding='utf-8').splitlines()
    new_body = ['+' + line for line in want]

    if body == new_body:
        print('WLAN_HUNK_OK %s lines=%d (unchanged)' % (TARGET, len(new_body)))
        return 0

    out = lines[:at + 2] + ['@@ -0,0 +1,%d @@' % len(want)] + new_body + after
    PATCH.write_text('\n'.join(out) + '\n', encoding='utf-8', newline='\n')
    print('WLAN_HUNK_REFRESHED %s lines %d -> %d (%s)'
          % (TARGET, old_count, len(new_body), SRC.relative_to(ROOT)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
