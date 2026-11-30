#!/usr/bin/env python
"""Host test for wl_vrm() in ../wlan.c.

Lifts the function text verbatim out of a given wlan.c, drops it into
wl-vrm-test.c.tmpl and compiles the result with gcc inside WSL.  Point --src at
an older revision to see the harness fail (red) before the fix (green):

  python tests/run-wl-vrm-test.py                       # worktree = green
  python tests/run-wl-vrm-test.py --src _scratch/old.c   # pre-fix  = red
"""
import argparse
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_SRC = HERE.parent / 'wlan.c'
DEFAULT_OUT = pathlib.Path(r'D:\DeepSeek\scratch\xiaomi13\r663-test')
TEMPLATE = HERE / 'wl-vrm-test.c.tmpl'
FUNC = 'wl_vrm'


def extract(text, name):
    """Return the full definition of `static ... name(...) { ... }`."""
    marker = ' ' + name + '('
    start = -1
    for i, line in enumerate(text.splitlines(True)):
        if line.lstrip().startswith('static') and marker in line and start < 0:
            start = sum(len(x) for x in text.splitlines(True)[:i])
    if start < 0:
        raise SystemExit('FAIL: %s() not found in the source' % name)
    open_brace = text.index('{', start)
    depth = 0
    i = start
    in_line = in_block = False
    while i < len(text):
        ch = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ''
        if in_line:
            if ch == '\n':
                in_line = False
        elif in_block:
            if ch == '*' and nxt == '/':
                in_block = False
                i += 1
        elif ch == '/' and nxt == '/':
            in_line = True
            i += 1
        elif ch == '/' and nxt == '*':
            in_block = True
            i += 1
        elif ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0 and i >= open_brace:
                return text[start:i + 1]
        i += 1
    raise SystemExit('FAIL: unbalanced braces around %s()' % name)


def to_wsl(path):
    p = pathlib.Path(path).resolve()
    drive = p.drive.rstrip(':').lower()
    return '/mnt/%s/%s' % (drive, str(p)[3:].replace('\\', '/'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=str(DEFAULT_SRC))
    ap.add_argument('--out', default=str(DEFAULT_OUT))
    args = ap.parse_args()

    src = pathlib.Path(args.src)
    if not src.is_file():
        raise SystemExit('FAIL: source not found: %s' % src)
    func = extract(src.read_text(encoding='utf-8', errors='replace'), FUNC)

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    unit = out / 'wl-vrm-test.c'
    unit.write_text(TEMPLATE.read_text(encoding='utf-8').replace('@@FUNC@@', func),
                    encoding='utf-8')

    exe = out / 'wl-vrm-test'
    cmd = ('set -e; gcc -std=c99 -Wall -Wextra -Werror -Wno-unused-function -O1'
           ' -o %s %s; %s' % (to_wsl(exe), to_wsl(unit), to_wsl(exe)))
    print('source : %s' % src)
    print('unit   : %s' % unit)
    rc = subprocess.run(['wsl', '-d', 'Ubuntu', '--', 'bash', '-lc', cmd]).returncode

    if rc == 0:
        print('RESULT : GREEN')
    else:
        print('RESULT : RED (exit %d)' % rc)
    return rc


if __name__ == '__main__':
    sys.exit(main())
