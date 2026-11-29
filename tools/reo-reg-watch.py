#!/usr/bin/env python3
"""r649: watch the REO destination ring registers over time.

r625 re-armed the eight REO destination rings after the firmware was up and
read the base addresses back correct.  Nothing has checked whether those
writes survive: if the firmware reprograms or clears the ring registers later
in bring-up, the re-arm is a no-op no matter how many times we repeat it.

This probe reads the R0 base/MSB pair of rings 0..7 from the RX poll path and
prints a line whenever a value changes, plus a heartbeat every 2048 polls, so
one boot tells us whether the firmware kept our programming.
"""

import sys
from pathlib import Path

MARK = "NWDIAG reo watch"
HIF_INC = '#include "../hif.h"\n'
ANCHOR = "\tbool done = false;\n\tu64 desc_va;\n"

BLOCK = """\t{
\t\tstatic u32 dbg_rw_n, dbg_rw_prev[8];
\t\tstruct hal_srng *dbg_rw_s;
\t\tu32 dbg_rw_i, dbg_rw_pb, dbg_rw_pm;

\t\tdbg_rw_n++;
\t\tif (dbg_rw_n <= 2 || !(dbg_rw_n & 2047)) {
\t\t\tfor (dbg_rw_i = 0; dbg_rw_i < 8; dbg_rw_i++) {
\t\t\t\tdbg_rw_s = &hal->srng_list[dp->reo_dst_ring[dbg_rw_i].ring_id];
\t\t\t\tif (!dbg_rw_s->hwreg_base[0])
\t\t\t\t\tcontinue;
\t\t\t\tdbg_rw_pb = ath12k_hif_read32(ab, dbg_rw_s->hwreg_base[0]);
\t\t\t\tdbg_rw_pm = ath12k_hif_read32(ab, dbg_rw_s->hwreg_base[0] + 4);
\t\t\t\tif (dbg_rw_prev[dbg_rw_i] != dbg_rw_pb) {
\t\t\t\t\tdbg_rw_prev[dbg_rw_i] = dbg_rw_pb;
\t\t\t\t\tath12k_info(ab, "NWDIAG reo watch n %u id %d base 0x%x msb 0x%x\\n",
\t\t\t\t\t\t    dbg_rw_n, dbg_rw_i, dbg_rw_pb, dbg_rw_pm);
\t\t\t\t}
\t\t\t}
\t\t\tath12k_info(ab, "NWDIAG reo watch beat n %u base0 0x%x\\n",
\t\t\t\t    dbg_rw_n, dbg_rw_prev[0]);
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
    raise SystemExit(f"reo-reg-watch: no ath12k tree under {dest}")


def main(argv):
    dest = Path(argv[1]) if len(argv) > 1 else Path(".")
    root = ath12k_dir(dest)
    path = root / "wifi7/dp_rx.c"
    text = path.read_text(errors="surrogateescape")

    if MARK in text:
        print("ok reo-reg-watch: already patched (marker present)")
        return 0

    if ANCHOR not in text:
        print("FAIL reo-reg-watch: poll anchor not found", file=sys.stderr)
        return 1
    if text.count(ANCHOR) != 1:
        print(f"FAIL reo-reg-watch: poll anchor appears {text.count(ANCHOR)}x",
              file=sys.stderr)
        return 1

    if HIF_INC not in text:
        peer_inc = '#include "../peer.h"\n'
        if peer_inc not in text:
            print("FAIL reo-reg-watch: include anchor not found", file=sys.stderr)
            return 1
        text = text.replace(peer_inc, peer_inc + HIF_INC, 1)

    text = text.replace(ANCHOR, ANCHOR + BLOCK, 1)
    path.write_text(text, errors="surrogateescape")
    print("ok reo-reg-watch: watching the REO destination ring registers")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
