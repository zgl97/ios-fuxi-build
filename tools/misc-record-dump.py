#!/usr/bin/env python3
"""r718/r726: what do the firmware's 0x1D011 records actually say?

The firmware answers our management frames with nothing, yet it keeps sending
WMI_GRP_MISC records (cmd 0x1D011) that the driver drops in its default branch.
Those records are the firmware's own account of what it did with the frame.

r718 dumped 24 raw bytes so the framing could be identified offline:

    w0 = (module << 16) | (record_len - 8)      module 0x11, len 1472..1488
    w1 = 0                                       reserved
    w2 = 0x0400 / 0x10                           flags
    w3 = 0x10018568                              timestamp (us since boot)
    w4.. = payload

r726 prints the decoded header plus twelve payload words, which is what the
sub-type tables are matched against.  Read-only: copies bytes out of the skb,
changes no field.

usage: misc-record-dump.py /path/to/Ath12kWifi [--dry-run]
"""
import sys
from pathlib import Path

DEPS = 'deps/linux/drivers/net/wireless/ath/ath12k'
ANCHOR = '\tid = le32_get_bits(cmd_hdr->cmd_id, WMI_CMD_HDR_CMD_ID);\n'

PROBE = (
    '\tif (id == 0x1d011) {\n'
    '\t\tstatic unsigned nw_misc_seen;\n'
    '\t\tconst unsigned char *nw_p = (const unsigned char *)skb->data;\n'
    '\t\tunsigned nw_off = sizeof(*cmd_hdr);\n'
    '\t\tunsigned nw_n = __atomic_add_fetch(&nw_misc_seen, 1u, __ATOMIC_RELAXED);\n'
    '\t\tif (nw_n <= 3u && skb->len >= nw_off + 8u) {\n'
    '\t\t\tunsigned nw_w[12], nw_i;\n'
    '\t\t\tfor (nw_i = 0; nw_i < 12u; nw_i++) {\n'
    '\t\t\t\tunsigned nw_b = nw_off + nw_i * 4u;\n'
    '\t\t\t\tnw_w[nw_i] = nw_b + 4u <= skb->len ?\n'
    '\t\t\t\t    (unsigned)nw_p[nw_b] | ((unsigned)nw_p[nw_b + 1u] << 8) |\n'
    '\t\t\t\t    ((unsigned)nw_p[nw_b + 2u] << 16) | ((unsigned)nw_p[nw_b + 3u] << 24) : 0u;\n'
    '\t\t\t}\n'
    '\t\t\tath12k_info(ab, "NWDIAG misc n %u len %u mod %u rlen %u w %#x %#x %#x %#x %#x %#x %#x %#x %#x %#x %#x %#x\\n",\n'
    '\t\t\t    nw_n, (unsigned)skb->len, (nw_w[0] >> 16) & 0xffffu, nw_w[0] & 0xffffu,\n'
    '\t\t\t    nw_w[0], nw_w[1], nw_w[2], nw_w[3], nw_w[4], nw_w[5],\n'
    '\t\t\t    nw_w[6], nw_w[7], nw_w[8], nw_w[9], nw_w[10], nw_w[11]);\n'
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
