#!/usr/bin/env python3
"""r653: did the firmware ever consume a transmit descriptor?

Both access points that can hear this chip keep a log of every authentication
frame they receive, and neither of them has ever seen ours.  The host stack is
clean: the WMI command bytes are right, the payload IOVA is 128-byte aligned,
the vdev is up, the peer is routed to REO2SW1 and every ring is armed and reads
back.  So the question narrows to the chip: does it even take our frame?

The TCL data rings are the chip's transmit queue -- the host writes a descriptor
there and rings the doorbell, the firmware advances the ring's tail as it
consumes.  Those rings are ids 24, 25 and 26 (SW2TCL1..3).  Sample host head
and device tail from the receive poll loop; a tail that never moves means the
firmware never touched the frame, and the failure is upstream of the PHY.
"""

import sys
from pathlib import Path

MARK = "NWDIAG tcl"
HIF_INC = '#include "../hif.h"\n'
ANCHOR = "\tbool done = false;\n\tu64 desc_va;\n"

BLOCK = """\t{
\t\tstatic u32 dbg_tcl_n;
\t\tstatic u32 dbg_tcl_tp[3];
\t\tstatic u32 dbg_tcl_sw[2];
\t\tstatic const u32 dbg_tcl_rids[3] = { 24, 25, 26 };
\t\tint dbg_ti;

\t\tdbg_tcl_n++;
\t\tfor (dbg_ti = 0; dbg_ti < 3; dbg_ti++) {
\t\t\tstruct hal_srng *dbg_ts = &hal->srng_list[dbg_tcl_rids[dbg_ti]];
\t\t\tu32 dbg_ttp;

\t\t\tif (!dbg_ts->ring_base_vaddr || !dbg_ts->u.src_ring.tp_addr)
\t\t\t\tcontinue;
\t\t\tdbg_ttp = *dbg_ts->u.src_ring.tp_addr;
\t\t\tif (dbg_ttp != dbg_tcl_tp[dbg_ti] || !(dbg_tcl_n & 4095))
\t\t\t\tath12k_info(ab, "NWDIAG tcl n %u id %u hp %u tp %u\\n",
\t\t\t\t\t    dbg_tcl_n, dbg_tcl_rids[dbg_ti],
\t\t\t\t\t    dbg_ts->u.src_ring.hp, dbg_ttp);
\t\t\tdbg_tcl_tp[dbg_ti] = dbg_ttp;
\t\t}
\t\t{
\t\t\tu32 dbg_sw0 = ath12k_hif_read32(ab, 0x00a34000u + 0x3010);
\t\t\tu32 dbg_sw1 = ath12k_hif_read32(ab, 0x00a34000u + 0x3018);

\t\t\tif (dbg_sw0 != dbg_tcl_sw[0] || dbg_sw1 != dbg_tcl_sw[1] ||
\t\t\t    !(dbg_tcl_n & 4095))
\t\t\t\tath12k_info(ab, "NWDIAG tcl sw n %u hp 0x%x 0x%x\\n",
\t\t\t\t\t    dbg_tcl_n, dbg_sw0, dbg_sw1);
\t\t\tdbg_tcl_sw[0] = dbg_sw0;
\t\t\tdbg_tcl_sw[1] = dbg_sw1;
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
    raise SystemExit(f"tcl-ring-log: no ath12k tree under {dest}")


def main(argv):
    dest = Path(argv[1]) if len(argv) > 1 else Path(".")
    root = ath12k_dir(dest)
    path = root / "wifi7/dp_rx.c"
    text = path.read_text(errors="surrogateescape")

    if MARK in text:
        print("ok tcl-ring-log: already patched (marker present)")
        return 0

    if ANCHOR not in text:
        print("FAIL tcl-ring-log: poll anchor not found", file=sys.stderr)
        return 1
    if text.count(ANCHOR) != 1:
        print(f"FAIL tcl-ring-log: poll anchor appears {text.count(ANCHOR)}x",
              file=sys.stderr)
        return 1

    if HIF_INC not in text:
        peer_inc = '#include "../peer.h"\n'
        if peer_inc not in text:
            print("FAIL tcl-ring-log: include anchor not found", file=sys.stderr)
            return 1
        text = text.replace(peer_inc, peer_inc + HIF_INC, 1)

    text = text.replace(ANCHOR, ANCHOR + BLOCK, 1)
    path.write_text(text, errors="surrogateescape")
    print("ok tcl-ring-log: sampling the TCL transmit rings")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
