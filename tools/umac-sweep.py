#!/usr/bin/env python3
"""r637: sweep the UMAC low blocks for a latched error after init.

r636 proved the RXDMA side is silent in every ring, including the error
destination ring, so no frame ever reaches the descriptor engine.  The one
thing left that the host has not looked at is the UMAC status/error latches
themselves: global, WBM, REO and TCL low blocks.  Read them once, after the
firmware is up, and print only the lines that hold anything.
"""

import sys
from pathlib import Path

MARK = "NWDIAG umac"

DUMP_ANCHOR = "\tnwdiag_reo_mem_dump(ab);\n"

DUMP_LINES = [
    "\t{",
    "\t\tstatic const u32 dbg_base[4] = { 0x00a00000u, 0x00a34000u,",
    "\t\t\t\t\t\t0x00a38000u, 0x00a44000u };",
    "\t\tu32 dbg_b, dbg_off, dbg_v0, dbg_v1, dbg_v2, dbg_v3;",
    "",
    "\t\tfor (dbg_b = 0; dbg_b < 4; dbg_b++) {",
    "\t\t\tfor (dbg_off = 0; dbg_off < 0x100; dbg_off += 16) {",
    "\t\t\t\tdbg_v0 = ath12k_hif_read32(ab, dbg_base[dbg_b] + dbg_off);",
    "\t\t\t\tdbg_v1 = ath12k_hif_read32(ab, dbg_base[dbg_b] + dbg_off + 4);",
    "\t\t\t\tdbg_v2 = ath12k_hif_read32(ab, dbg_base[dbg_b] + dbg_off + 8);",
    "\t\t\t\tdbg_v3 = ath12k_hif_read32(ab, dbg_base[dbg_b] + dbg_off + 12);",
    "\t\t\t\tif (!(dbg_v0 | dbg_v1 | dbg_v2 | dbg_v3))",
    "\t\t\t\t\tcontinue;",
    "\t\t\t\tath12k_info(ab, \"NWDIAG umac %05x %x %x %x %x\\n\",",
    "\t\t\t\t\t    dbg_base[dbg_b] + dbg_off,",
    "\t\t\t\t\t    dbg_v0, dbg_v1, dbg_v2, dbg_v3);",
    "\t\t\t}",
    "\t\t}",
    "\t}",
]


def block():
    return "\n".join(DUMP_LINES) + "\n"


def ath12k_dir(dest):
    dest = Path(dest)
    for cand in (
        dest,
        dest / "ath12k",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k",
        dest / "drivers/net/wireless/ath/ath12k",
    ):
        if (cand / "dp_rx.c").is_file():
            return cand
    raise SystemExit(f"umac-sweep: no ath12k source under {dest}")


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: umac-sweep.py <tree>")
    dp_rx = ath12k_dir(sys.argv[1]) / "dp_rx.c"
    src = dp_rx.read_text()

    if MARK in src:
        print("ok umac-sweep: already patched (marker present)")
        return

    count = src.count(DUMP_ANCHOR)
    if count != 1:
        raise SystemExit(f"umac-sweep: anchor count={count}, refusing to patch")

    src = src.replace(DUMP_ANCHOR, DUMP_ANCHOR + block())
    dp_rx.write_text(src)
    print("ok umac-sweep: patched ath12k/dp_rx.c (UMAC low-block sweep)")


if __name__ == "__main__":
    main()
