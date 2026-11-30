#!/usr/bin/env python3
"""r658: read back the transmit descriptors the firmware has already consumed.

r653 proved the chip advances the TCL ring's tail: the descriptor we queued was
taken.  That rules out "the host never handed the frame over", but it says
nothing about what it was handed.  A descriptor whose length, vdev, or buffer
address the TCL parser rejects is dropped without a WMI event, without a TCL
status ring entry (this port never sets one up) and without a single byte
leaving the PHY -- exactly the signature we see.

So dump the bytes the chip reads: the entries of ring 24, eight dwords each, as
soon as the host head advances.  Fields decode against HAL_TCL_DATA_CMD_INFO0..5
in deps/linux/.../wifi7/hal_desc.h.

Note the units: hal.c stores HAL_SRNG entry_size and the head/tail pointers in
**dwords**, not bytes (hal.c:224 `srng_config->entry_size << 2`, hal.c:596), and
the TCL data entry is sizeof(struct hal_tcl_data_cmd) >> 2 == 8 dwords.
"""

import sys
from pathlib import Path

MARK = "NWDIAG tcl cmd"
ANCHOR = "\tbool done = false;\n\tu64 desc_va;\n"

BLOCK = """\t{
\t\tstatic u32 dbg_tcd_done;
\t\tstruct hal_srng *dbg_tcd = &hal->srng_list[24];
\t\tu32 dbg_tcd_cnt;

\t\tif (dbg_tcd->ring_base_vaddr && dbg_tcd->entry_size == 8) {
\t\t\tdbg_tcd_cnt = dbg_tcd->u.src_ring.hp / dbg_tcd->entry_size;
\t\t\tif (dbg_tcd_cnt > dbg_tcd_done && dbg_tcd_done < 8) {
\t\t\t\tu32 dbg_tcd_i = dbg_tcd_done;

\t\t\t\tath12k_info(ab, "NWDIAG tcl cmd n %u ent %u hp %u cnt %u num %u\\n",
\t\t\t\t\t    dbg_tcd_done, dbg_tcd->entry_size,
\t\t\t\t\t    dbg_tcd->u.src_ring.hp, dbg_tcd_cnt,
\t\t\t\t\t    dbg_tcd->num_entries);

\t\t\t\twhile (dbg_tcd_i < dbg_tcd_cnt && dbg_tcd_i < 8) {
\t\t\t\t\tu32 *dbg_tcd_d = dbg_tcd->ring_base_vaddr + (dbg_tcd_i * 8);

\t\t\t\t\tath12k_info(ab, "NWDIAG tcl cmd i %u d %08x %08x %08x %08x %08x %08x %08x %08x\\n",
\t\t\t\t\t\t    dbg_tcd_i, dbg_tcd_d[0], dbg_tcd_d[1],
\t\t\t\t\t\t    dbg_tcd_d[2], dbg_tcd_d[3], dbg_tcd_d[4],
\t\t\t\t\t\t    dbg_tcd_d[5], dbg_tcd_d[6], dbg_tcd_d[7]);
\t\t\t\t\tdbg_tcd_i++;
\t\t\t\t}
\t\t\t\tdbg_tcd_done = dbg_tcd_i;
\t\t\t}
\t\t}
\t}
"""


def ath12k_dir(dest: Path) -> Path:
    for cand in (
        dest,
        dest / "ath12k",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k",
        dest / "drivers/net/wireless/ath/ath12k",
    ):
        if (cand / "wifi7/dp_rx.c").is_file():
            return cand
    raise SystemExit(f"tcl-desc-dump: no ath12k tree under {dest}")


def main(argv):
    dest = Path(argv[1]) if len(argv) > 1 else Path(".")
    root = ath12k_dir(dest)
    path = root / "wifi7/dp_rx.c"
    text = path.read_text(errors="surrogateescape")

    if MARK in text:
        print("ok tcl-desc-dump: already patched (marker present)")
        return 0

    if text.count(ANCHOR) != 1:
        print(f"FAIL tcl-desc-dump: poll anchor appears {text.count(ANCHOR)}x",
              file=sys.stderr)
        return 1

    text = text.replace(ANCHOR, ANCHOR + BLOCK, 1)
    path.write_text(text, errors="surrogateescape")
    print("ok tcl-desc-dump: dumping the consumed TCL descriptors")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
