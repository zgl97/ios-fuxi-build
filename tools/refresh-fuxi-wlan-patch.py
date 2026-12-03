#!/usr/bin/env python3
"""Regenerate the whole-file hunks of patch 0099 from their sources.

Two files in the kernel tree are not standalone: they are carried whole in
patch 0099 and included from bsd/dev/fuxi_wlan.c.

  bsd/dev/fuxi_wlan.c  <- xnu/fuxi-wlan/fuxi_wlan.c
  bsd/dev/wlan.c       <- shim/fuxi-probe/wlan.c   (fuxi_wlan.c:383 includes it)

Nothing else regenerates them, so an edit without this step leaves the kernel
building the previous revision (and the m6o/rails host tests reject the patch
because the hunk and its source disagree byte for byte).

Reads with universal newlines (git checks the shim out CRLF on this host, the
patch is LF) and writes LF. Other sections of the patch are left untouched.
Idempotent: running it twice changes nothing.
"""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / 'xnu/patches/0099-fuxi-wlan.patch'

# (target inside the kernel tree, source path relative to the repo root)
SOURCES = [
    ('bsd/dev/fuxi_wlan.c', ROOT / 'xnu/fuxi-wlan/fuxi_wlan.c'),
    ('bsd/dev/wlan.c', ROOT / 'shim/fuxi-probe/wlan.c'),
    ('bsd/dev/fuxi_wlan_board.c', ROOT / 'xnu/fuxi-wlan/fuxi_wlan_board.c'),
]
HUNK = re.compile(r'^@@ -0,0 \+1,(\d+) @@$')


def refresh(lines, target, src):
    at = lines.index('--- a/' + target)
    if lines[at + 1] != '+++ b/' + target:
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

    want = src.read_text(encoding='utf-8').splitlines()
    new_body = ['+' + line for line in want]
    if body == new_body:
        print('HUNK_OK %s lines=%d (unchanged)' % (target, len(new_body)))
        return lines
    out = lines[:at + 2] + ['@@ -0,0 +1,%d @@' % len(want)] + new_body + after
    print('HUNK_REFRESHED %s lines %d -> %d (%s)'
          % (target, old_count, len(new_body), src.relative_to(ROOT)))
    return out


def main():
    lines = PATCH.read_text(encoding='utf-8').splitlines()
    for target, src in SOURCES:
        lines = refresh(lines, target, src)
    PATCH.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
