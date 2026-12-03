#!/usr/bin/env python3
"""r717: what does the firmware send back after we hand it a management frame?

The host queue counts a stall and never sees a completion, and the air stays
empty.  Either the firmware drops the frame silently, or it answers with an
event the driver already handles but does not print.  Print the first 48 WMI
event ids and every management-tx completion, so one boot tells which.

Read-only: no field, no ordering, no reply changes.

usage: wmi-event-trace.py /path/to/Ath12kWifi [--dry-run]
"""
import sys
from pathlib import Path

DEPS = 'deps/linux/drivers/net/wireless/ath/ath12k'

ANCHOR = '\tid = le32_get_bits(cmd_hdr->cmd_id, WMI_CMD_HDR_CMD_ID);\n'

PROBE = (
    '\t{\n'
    '\t\tstatic unsigned nw_ev_seen;\n'
    '\t\tunsigned nw_ev = __atomic_add_fetch(&nw_ev_seen, 1u, __ATOMIC_RELAXED);\n'
    '\t\tif (nw_ev <= 48u)\n'
    '\t\t\tath12k_info(ab, "NWDIAG wmi ev id %u n %u\\n", (unsigned)id, nw_ev);\n'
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
        raise SystemExit(f'wmi-event-trace: {path} missing')
    src = path.read_text()
    if 'NWDIAG wmi ev id' in src:
        print('wmi-event-trace: already patched')
        return
    if src.count(ANCHOR) != 1:
        raise SystemExit(f'wmi-event-trace: anchor count {src.count(ANCHOR)}')
    if not dry:
        path.write_text(src.replace(ANCHOR, ANCHOR + PROBE, 1))
    print('WMI_EVENT_TRACE_OK' if not dry else 'WMI_EVENT_TRACE_DRY_OK')


if __name__ == '__main__':
    main()