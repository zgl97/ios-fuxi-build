#!/usr/bin/env python3
"""r718: what are the 0x1D011 records the firmware keeps sending?

The firmware answers our management frames with nothing, but it does send a
steady stream of WMI_GRP_MISC records (0x1D011) that the driver ignores in its
default branch.  Those records are probably the firmware's own debug log; if so
they already say why the transmit is dropped.  Dump the first three verbatim so
the format can be identified offline.

Read-only: holds a copy of the header bytes, changes no field.

usage: misc-record-dump.py /path/to/Ath12kWifi [--dry-run]
"""
import sys
from pathlib import Path

DEPS = 'deps/linux/drivers/net/wireless/ath/ath12k'
ANCHOR = '\tid = le32_get_bits(cmd_hdr->cmd_id, WMI_CMD_HDR_CMD_ID);\n'

PROBE = (
    '\tif (id == 0x1d011) {\n'
    '\t\tstatic unsigned nw_misc_seen;\n'
    '\t\tunsigned nw_misc = __atomic_add_fetch(&nw_misc_seen, 1u, __ATOMIC_RELAXED);\n'
    '\t\tif (nw_misc <= 3u) {\n'
    '\t\t\tchar nw_hex[3u * 24u + 1u];\n'
    '\t\t\tunsigned nw_i;\n'
    '\t\t\tfor (nw_i = 0; nw_i < 24u; nw_i++) {\n'
    '\t\t\t\tunsigned nw_b = nw_i + sizeof(*cmd_hdr) < skb->len ?\n'
    '\t\t\t\t    ((const unsigned char *)skb->data)[nw_i + sizeof(*cmd_hdr)] : 0u;\n'
    '\t\t\t\tnw_hex[nw_i * 3u] = "0123456789abcdef"[nw_b >> 4];\n'
    '\t\t\t\tnw_hex[nw_i * 3u + 1u] = "0123456789abcdef"[nw_b & 15u];\n'
    '\t\t\t\tnw_hex[nw_i * 3u + 2u] = nw_i + 1u < 24u ? \' \' : 0;\n'
    '\t\t\t}\n'
    '\t\t\tath12k_info(ab, "NWDIAG misc n %u len %u %s\\n", nw_misc, skb->len, nw_hex);\n'
    '\t\t}\n'
    '\t}\n'
)


def resolve(root):
    staged = root / 'out/ath12k-src/wmi.c'
    if staged.is_file():
        return staged
    fallback = root / DEPS / 'wmi.c'
    return fallback if fallback.is_file() else staged


def main():
    root = Path(sys.argv[1]).resolve()
    dry = '--dry-run' in sys.argv
    path = resolve(root)
    if not path.is_file():
        raise SystemExit(f'misc-record-dump: {path} missing')
    src = path.read_text()
    if 'NWDIAG misc n' in src:
        print('misc-record-dump: already patched')
        return
    if src.count(ANCHOR) != 1:
        raise SystemExit(f'misc-record-dump: anchor count {src.count(ANCHOR)}')
    if not dry:
        path.write_text(src.replace(ANCHOR, ANCHOR + PROBE, 1))
    print('MISC_RECORD_DUMP_OK')


if __name__ == '__main__':
    main()