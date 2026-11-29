#!/usr/bin/env python3
"""r635: ask whether the device touched ANY ring, and whether the WBM block
recorded anything at all.

The port disables PCI MSI (fuxi_wlan.c:2642 "Disable both PCI message
interrupt mechanisms") and polls completions, so there is no RX interrupt to
count; the useful question is whether the endpoint wrote anything into the
rings we handed it.  We already know the REO dst rings are all zero.  This
round reads the two rings the device itself owns:

  * WBM idle link ring (id 120)  - the device writes link descriptors here
  * WBM release rings  (128/130/131) - the device returns buffers here

plus a one-shot scan of the WBM register block (0x00a34000..0x00a340ff) that
prints only the non-zero words, so any latched RX/error status shows up
without needing a named register.

MARK: NWDIAG act
"""

import sys
from pathlib import Path

MARK = "NWDIAG act"

ANCHOR = "\tnwdiag_reo_mem_dump(ab);\n"

BLOCK = (
    "\n"
    "\t{\n"
    "\t\tstatic const u8 dbg_ids[] = { 1, 120, 121, 128, 130, 131 };\n"
    "\t\tstruct hal_srng *dbg_s;\n"
    "\t\tu32 *dbg_w;\n"
    "\t\tu32 dbg_v;\n"
    "\t\tint dbg_i, dbg_k;\n"
    "\n"
    "\t\tfor (dbg_i = 0; dbg_i < (int)ARRAY_SIZE(dbg_ids); dbg_i++) {\n"
    "\t\t\tdbg_s = &ab->hal.srng_list[dbg_ids[dbg_i]];\n"
    "\t\t\tif (!dbg_s->ring_base_vaddr)\n"
    "\t\t\t\tcontinue;\n"
    "\t\t\tdbg_w = (u32 *)dbg_s->ring_base_vaddr;\n"
    "\t\t\tath12k_info(ab, \"NWDIAG act ring %u d %x %x %x %x\\n\",\n"
    "\t\t\t\t    dbg_ids[dbg_i], dbg_w[0], dbg_w[1], dbg_w[2], dbg_w[3]);\n"
    "\t\t}\n"
    "\n"
    "\t\tfor (dbg_k = 0; dbg_k < 0x40; dbg_k++) {\n"
    "\t\t\tdbg_v = ath12k_hif_read32(ab, 0x00a34000u + dbg_k * 4);\n"
    "\t\t\tif (dbg_v)\n"
    "\t\t\t\tath12k_info(ab, \"NWDIAG act wbm %03x %x\\n\",\n"
    "\t\t\t\t\t    dbg_k * 4, dbg_v);\n"
    "\t\t}\n"
    "\t}\n"
)


def ath12k_dir(dest: Path) -> Path:
    for cand in (dest, dest / "ath12k",
                 dest / "drivers/net/wireless/ath/ath12k",
                 dest / "deps/linux/drivers/net/wireless/ath/ath12k"):
        if (cand / "dp_rx.c").is_file():
            return cand
    raise SystemExit("rx-activity-dump: no ath12k/dp_rx.c under %s" % dest)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: rx-activity-dump.py <linux tree | ath12k dir>")
    path = ath12k_dir(Path(sys.argv[1])) / "dp_rx.c"
    text = path.read_bytes().decode()

    if MARK in text:
        print("ok rx-activity-dump: already patched (marker present)")
        return

    n = text.count(ANCHOR)
    if n != 1:
        raise SystemExit("rx-activity-dump: anchor count=%d, refusing" % n)

    path.write_bytes(text.replace(ANCHOR, ANCHOR + BLOCK).encode())
    print("ok rx-activity-dump: patched ath12k/dp_rx.c (ring + WBM activity)")


if __name__ == "__main__":
    main()
