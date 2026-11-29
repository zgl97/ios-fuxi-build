#!/usr/bin/env python3
"""r640: read the WBM idle-link ring registers while the receive path runs.

Every receive ring in this port is silent: RXDMA took 286 of the 511 buffers we
handed it and stopped, REO never wrote a destination descriptor, and WBM never
released anything.  WBM only feeds REO link descriptors from the idle-link ring,
and that ring carries an SRNG enable bit in its misc register at 0xd4c.  We have
never read it back: the ring's host side is full (hp 65534) and the hardware
tail never moved (tp 0), which is exactly what a disabled SRNG looks like.

Sample the four registers the setup path writes -- base 0xd3c, its msb/size at
0xd40, the misc/enable word at 0xd4c and the ring head at 0x30b8 -- from the RX
poll loop, so we see them after the firmware is up and over time.
"""

import sys
from pathlib import Path

MARK = "NWDIAG wbm regs"
HIF_INC = '#include "../hif.h"\n'
ANCHOR = "\tbool done = false;\n\tu64 desc_va;\n"

BLOCK = """\t{
\t\tstatic u32 dbg_wbmr;
\t\tu32 dbg_wbb = 0x00a34000u;

\t\tdbg_wbmr++;
\t\tif (dbg_wbmr <= 3 || !(dbg_wbmr & 8191))
\t\t\tath12k_info(ab, "NWDIAG wbm regs n %u base 0x%x msb 0x%x misc 0x%x hp 0x%x\\n",
\t\t\t\t    dbg_wbmr,
\t\t\t\t    ath12k_hif_read32(ab, dbg_wbb + 0xd3c),
\t\t\t\t    ath12k_hif_read32(ab, dbg_wbb + 0xd40),
\t\t\t\t    ath12k_hif_read32(ab, dbg_wbb + 0xd4c),
\t\t\t\t    ath12k_hif_read32(ab, dbg_wbb + 0x30b8));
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
    raise SystemExit(f"wbm-idle-regs: no ath12k tree under {dest}")


def main(argv):
    dest = Path(argv[1]) if len(argv) > 1 else Path(".")
    root = ath12k_dir(dest)
    path = root / "wifi7/dp_rx.c"
    text = path.read_text(errors="surrogateescape")

    if MARK in text:
        print(f"ok wbm-idle-regs: already patched (marker present)")
        return 0

    if ANCHOR not in text:
        print("FAIL wbm-idle-regs: poll anchor not found", file=sys.stderr)
        return 1
    if text.count(ANCHOR) != 1:
        print(f"FAIL wbm-idle-regs: poll anchor appears {text.count(ANCHOR)}x",
              file=sys.stderr)
        return 1

    if HIF_INC not in text:
        peer_inc = '#include "../peer.h"\n'
        if peer_inc not in text:
            print("FAIL wbm-idle-regs: include anchor not found", file=sys.stderr)
            return 1
        text = text.replace(peer_inc, peer_inc + HIF_INC, 1)

    text = text.replace(ANCHOR, ANCHOR + BLOCK, 1)
    path.write_text(text, errors="surrogateescape")
    print("ok wbm-idle-regs: sampling the WBM idle-link ring registers")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
