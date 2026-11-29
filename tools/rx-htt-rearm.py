#!/usr/bin/env python3
"""Re-send the whole HTT RX setup once the firmware is up.

r643/r644 proved that the host hands 511 buffers to the RXDMA and the device
takes 286 of them, yet not one byte is ever written into any of them and the
REO destination rings never move.  The management path is alive (beacons arrive
through the rx_mac_buf_ring + WMI), so the radio and the RXDMA front end work --
what is missing is the data path into REO.

This probe repeats ath12k_dp_rx_htt_setup() from ath12k_dp_rx_pdev_alloc(),
i.e. after ath12k_wmi_wait_for_unified_ready(), when the firmware is known to
be up, and reports the return code plus the refill ring's current hp/tp.  If
the REO rings start moving afterwards, the setup we send during probe load is
being discarded by the firmware and has to be re-sent late.
"""

import sys
from pathlib import Path

MARK = "NWDIAG htt rearm"

GLOBALS_ANCHOR = '#include "dp_rx.h"\n'
GLOBALS = (
    "#include \"dp_rx.h\"\n"
    "\n"
    "static unsigned int nwdiag_htt_rearm_n;\n"
)

INSERT_ANCHOR = "\tnwdiag_reo_mem_dump(ab);\n"
INSERT = (
    "\t{\n"
    "\t\tstruct hal_srng *dbg_rs = &ab->hal.srng_list\n"
    "\t\t\t[ath12k_ab_to_dp(ab)->rx_refill_buf_ring.refill_buf_ring.ring_id];\n"
    "\t\tint dbg_ret;\n"
    "\n"
    "\t\tdbg_ret = ath12k_dp_rx_htt_setup(ab);\n"
    "\t\tnwdiag_htt_rearm_n++;\n"
    "\t\tath12k_info(ab, \"NWDIAG htt rearm n %u ret %d refill hp %u tp %u\\n\",\n"
    "\t\t\t    nwdiag_htt_rearm_n, dbg_ret,\n"
    "\t\t\t    dbg_rs->u.src_ring.hp, *dbg_rs->u.src_ring.tp_addr);\n"
    "\t}\n"
    "\n"
    "\tnwdiag_reo_mem_dump(ab);\n"
)


def ath12k_dir(dest: Path) -> Path:
    for cand in (
        dest,
        dest / "ath12k",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k",
        dest / "drivers/net/wireless/ath/ath12k",
    ):
        if (cand / "dp_rx.c").is_file():
            return cand
    raise SystemExit("rx-htt-rearm: cannot find ath12k/dp_rx.c under %s" % dest)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: rx-htt-rearm.py <ath12k dir or tree root>")
        return 2

    root = ath12k_dir(Path(sys.argv[1]))
    path = root / "dp_rx.c"
    text = path.read_bytes().decode()

    if MARK in text:
        print("skip rx-htt-rearm: already patched")
        return 0

    if text.count(GLOBALS_ANCHOR) != 1:
        print("rx-htt-rearm: include anchor count=%d, refusing"
              % text.count(GLOBALS_ANCHOR))
        return 1
    if text.count(INSERT_ANCHOR) != 1:
        print("rx-htt-rearm: dump anchor count=%d, refusing"
              % text.count(INSERT_ANCHOR))
        return 1
    if "int ath12k_dp_rx_htt_setup(struct ath12k_base *ab)" not in text:
        print("rx-htt-rearm: ath12k_dp_rx_htt_setup not in dp_rx.c, refusing")
        return 1

    body = text.replace(GLOBALS_ANCHOR, GLOBALS, 1)
    body = body.replace(INSERT_ANCHOR, INSERT, 1)
    path.write_bytes(body.encode())
    print("ok rx-htt-rearm: re-send the HTT RX setup after the firmware is up")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
