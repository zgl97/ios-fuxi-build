#!/usr/bin/env python3
"""r638: stop the REO ring probe from flooding the port console.

r637's log was 17,435 lines for a 420 s window; 4,161 of them were the ring
probe alone, printing every 64th poll of a poll loop that ran 265,984 times.
Those prints are synchronous port writes, and the same boot could not get its
scan started while every earlier boot printed a tenth as much.  So print only
when the hardware write pointer actually moves, plus a heartbeat every 8,192
polls.  Same information about a stall, ~130x less noise.
"""

import sys
from pathlib import Path

MARK = "dbg_hp_seen[8]"

OLD_DECL = (
    "\t\tstatic u32 dbg_reo;\n"
    "\t\tu32 dbg_hw_hp = *srng->u.dst_ring.hp_addr;\n"
)

NEW_DECL = (
    "\t\tstatic u32 dbg_reo;\n"
    "\t\tstatic u32 dbg_hp_seen[8];\n"
    "\t\tu32 dbg_hw_hp = *srng->u.dst_ring.hp_addr;\n"
    "\t\tbool dbg_new = (ring_id < 8 && dbg_hp_seen[ring_id] != dbg_hw_hp);\n"
)

OLD_GATE = (
    "\t\tdbg_reo++;\n"
    "\t\tif (dbg_reo <= 5 || !(dbg_reo & 63))\n"
)

NEW_GATE = (
    "\t\tdbg_reo++;\n"
    "\t\tif (ring_id < 8)\n"
    "\t\t\tdbg_hp_seen[ring_id] = dbg_hw_hp;\n"
    "\t\tif (dbg_new || dbg_reo <= 5 || !(dbg_reo & 8191))\n"
)


def ath12k_dir(dest):
    p = Path(dest)
    if (p / "wifi7" / "dp_rx.c").is_file():
        return p
    cand = p / "deps/linux/drivers/net/wireless/ath/ath12k"
    if (cand / "wifi7" / "dp_rx.c").is_file():
        return cand
    raise SystemExit(f"reo-ring-quiet: no ath12k sources under {dest}")


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: reo-ring-quiet.py <tree>")
    path = ath12k_dir(sys.argv[1]) / "wifi7" / "dp_rx.c"
    src = path.read_text()

    if MARK in src:  # the block we insert is the marker itself
        print("ok reo-ring-quiet: already patched (marker present)")
        return

    n_decl = src.count(OLD_DECL)
    n_gate = src.count(OLD_GATE)
    if n_decl != 1 or n_gate != 1:
        raise SystemExit(
            "reo-ring-quiet: anchors decl=%d gate=%d, refusing" % (n_decl, n_gate)
        )

    src = src.replace(OLD_DECL, NEW_DECL).replace(OLD_GATE, NEW_GATE)
    path.write_text(src)
    print("ok reo-ring-quiet: throttled the reo ring probe (change + 1/8192 beat)")


if __name__ == "__main__":
    main()
