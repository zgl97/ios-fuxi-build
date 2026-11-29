#!/usr/bin/env python3
"""r636: the RXDMA-side rings - the one place a dropped frame can hide.

r635 showed the WBM block is programmed (SW cookie cfg 0x113000/0x51310, MISC
words plausible) but every WBM release ring is empty, and the REO dst rings are
empty too.  The RXDMA block still has rings we have never looked at:

  id 161 / 169   HAL_RXDMA_BUF   (rx_mac_buf_ring, one per pdev)
  id 185 / 193   HAL_RXDMA_MONITOR_BUFFER / _STATUS
  id 186         HAL_RXDMA_DST   (rxdma_err_dst_ring)

If the hardware is receiving and then dropping, the copies land in the error
destination ring; if every one of these is zero as well, nothing was received
at all.  For each ring print the pointer pair and the number of non-zero dwords
in the whole ring, so a single descriptor is enough to show up.

MARK: NWDIAG rxdmad
"""

import sys
from pathlib import Path

MARK = "NWDIAG rxdmad"

ANCHOR = "\tnwdiag_reo_mem_dump(ab);\n"

BLOCK = (
    "\n"
    "\t{\n"
    "\t\tstatic const u8 dbg_rids[] = { 160, 161, 169, 185, 186, 193 };\n"
    "\t\tstruct hal_srng *dbg_rs;\n"
    "\t\tu32 *dbg_rw;\n"
    "\t\tu32 dbg_nz, dbg_words;\n"
    "\t\tint dbg_ri, dbg_rj;\n"
    "\n"
    "\t\tfor (dbg_ri = 0;\n"
    "\t\t     dbg_ri < (int)ARRAY_SIZE(dbg_rids); dbg_ri++) {\n"
    "\t\t\tdbg_rs = &ab->hal.srng_list[dbg_rids[dbg_ri]];\n"
    "\t\t\tath12k_info(ab, \"NWDIAG rxdmad id %u n %u hp %u chp %u\\n\",\n"
    "\t\t\t\t    dbg_rids[dbg_ri], dbg_rs->num_entries,\n"
    "\t\t\t\t    dbg_rs->u.src_ring.hp, dbg_rs->u.dst_ring.cached_hp);\n"
    "\t\t\tif (!dbg_rs->ring_base_vaddr)\n"
    "\t\t\t\tcontinue;\n"
    "\t\t\tdbg_rw = (u32 *)dbg_rs->ring_base_vaddr;\n"
    "\t\t\tdbg_words = dbg_rs->num_entries * dbg_rs->entry_size;\n"
    "\t\t\tdbg_nz = 0;\n"
    "\t\t\tfor (dbg_rj = 0; dbg_rj < (int)dbg_words; dbg_rj++) {\n"
    "\t\t\t\tif (dbg_rw[dbg_rj])\n"
    "\t\t\t\t\tdbg_nz++;\n"
    "\t\t\t}\n"
    "\t\t\tath12k_info(ab, \"NWDIAG rxdmad id %u nz %u/%u d %x %x %x %x\\n\",\n"
    "\t\t\t\t    dbg_rids[dbg_ri], dbg_nz, dbg_words,\n"
    "\t\t\t\t    dbg_rw[0], dbg_rw[1], dbg_rw[2], dbg_rw[3]);\n"
    "\t\t}\n"
    "\t}\n"
)


def ath12k_dir(dest: Path) -> Path:
    for cand in (dest, dest / "ath12k",
                 dest / "drivers/net/wireless/ath/ath12k",
                 dest / "deps/linux/drivers/net/wireless/ath/ath12k"):
        if (cand / "dp_rx.c").is_file():
            return cand
    raise SystemExit("rxdma-ring-dump: no ath12k/dp_rx.c under %s" % dest)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: rxdma-ring-dump.py <linux tree | ath12k dir>")
    path = ath12k_dir(Path(sys.argv[1])) / "dp_rx.c"
    text = path.read_bytes().decode()

    # r648: ring 160 (the refill ring) joined the census.  A tree patched by the
    # r636 tool already carries the marker, so refresh the list in place instead
    # of treating that as done.
    OLD_RIDS = "static const u8 dbg_rids[] = { 161, 169, 185, 186, 193 };"
    NEW_RIDS = "static const u8 dbg_rids[] = { 160, 161, 169, 185, 186, 193 };"
    if OLD_RIDS in text:
        text = text.replace(OLD_RIDS, NEW_RIDS)
        path.write_bytes(text.encode())
        print("ok rxdma-ring-dump: added ring 160 to the census")
        return

    if MARK in text:
        print("ok rxdma-ring-dump: already patched (marker present)")
        return

    n = text.count(ANCHOR)
    if n != 1:
        raise SystemExit("rxdma-ring-dump: anchor count=%d, refusing" % n)

    path.write_bytes(text.replace(ANCHOR, ANCHOR + BLOCK).encode())
    print("ok rxdma-ring-dump: patched ath12k/dp_rx.c (RXDMA ring census)")


if __name__ == "__main__":
    main()
