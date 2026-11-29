#!/usr/bin/env python3
"""r643: keep the first refill buffers and look inside them later.

RXDMA took 286 buffers and stopped.  If it was really receiving, the buffers it
took are full of 802.11 frames; if it only read the addresses, they are still
zeroed.  Capture the first eight skbs handed to the refill ring and print their
first four words from the receive poll, long after the traffic should have
landed.
"""
import sys
from pathlib import Path

MARK = "NWDIAG bufseen"

INCLUDE_A = '#include "dp_rx.h"\n'
GLOBALS = """struct sk_buff *nwdiag_buf[8];
int nwdiag_bufn;
"""

CAPTURE_ANCHOR = (
    "\t\tath12k_hal_rx_buf_addr_info_set(dp->hal, desc, paddr, cookie,\n"
    "\t\t\t\t\t\tmgr);\n"
)
CAPTURE = """\t\t{
\t\t\tif (nwdiag_bufn < 8)
\t\t\t\tnwdiag_buf[nwdiag_bufn++] = skb;
\t\t}
"""

EXTERN_ANCHOR = '#include "hal_qcc2072.h"\n'
EXTERN = """extern struct sk_buff *nwdiag_buf[8];
extern int nwdiag_bufn;
"""

PRINT_ANCHOR = "\tsrng = &hal->srng_list[dp->reo_dst_ring[ring_id].ring_id];\n"
PRINT = """\t{
\t\tstatic u32 dbg_bsn;
\t\tint dbg_bi;

\t\tdbg_bsn++;
\t\tif (dbg_bsn == 400 || !(dbg_bsn & 8191)) {
\t\t\tath12k_info(ab, "NWDIAG bufseen n %u cap %d\\n",
\t\t\t\t    dbg_bsn, nwdiag_bufn);
\t\t\tfor (dbg_bi = 0; dbg_bi < nwdiag_bufn && dbg_bi < 8; dbg_bi++) {
\t\t\t\tstruct sk_buff *dbg_bsk = nwdiag_buf[dbg_bi];
\t\t\t\tu32 *dbg_bw;

\t\t\t\tif (!dbg_bsk || !dbg_bsk->data)
\t\t\t\t\tcontinue;
\t\t\t\tdma_sync_single_for_cpu(dp->dev,
\t\t\t\t\t\t\tATH12K_SKB_RXCB(dbg_bsk)->paddr,
\t\t\t\t\t\t\t64, DMA_FROM_DEVICE);
\t\t\t\tdbg_bw = (u32 *)dbg_bsk->data;
\t\t\t\tath12k_info(ab, "NWDIAG bufseen %d d 0x%x 0x%x 0x%x 0x%x\\n",
\t\t\t\t\t    dbg_bi, dbg_bw[0], dbg_bw[1],
\t\t\t\t\t    dbg_bw[2], dbg_bw[3]);
\t\t\t}
\t\t}
\t}
"""


def ath12k_dir(dest: Path) -> Path:
    for c in (dest, dest / "ath12k",
              dest / "deps/linux/drivers/net/wireless/ath/ath12k",
              dest / "drivers/net/wireless/ath/ath12k"):
        if (c / "dp_rx.c").exists():
            return c
    raise SystemExit("no ath12k tree under %s" % dest)


def patch(path: Path, anchor: str, add: str, name: str) -> bool:
    text = path.read_text()
    if text.count(anchor) != 1:
        print("FAIL %s: %s anchor count=%d" % (path.name, name,
                                               text.count(anchor)))
        return False
    path.write_text(text.replace(anchor, anchor + add, 1))
    return True


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: rx-buf-content.py <ath12k tree or parent>")
        return 2
    root = ath12k_dir(Path(sys.argv[1]))
    dp_rx = root / "dp_rx.c"
    wdp_rx = root / "wifi7" / "dp_rx.c"
    if MARK in dp_rx.read_text() or MARK in wdp_rx.read_text():
        print("ok rx-buf-content: already patched")
        return 0
    if not patch(dp_rx, INCLUDE_A, GLOBALS, "globals"):
        return 1
    if not patch(dp_rx, CAPTURE_ANCHOR, CAPTURE, "capture"):
        return 1
    if not patch(wdp_rx, EXTERN_ANCHOR, EXTERN, "extern"):
        return 1
    if not patch(wdp_rx, PRINT_ANCHOR, PRINT, "print"):
        return 1
    print("ok rx-buf-content: keeps the first refill buffers and prints them")
    return 0


if __name__ == "__main__":
    sys.exit(main())