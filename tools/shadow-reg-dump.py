#!/usr/bin/env python3
"""r641: read the shadow registers the host uses to publish ring pointers.

wcn7850 has supports_shadow_regs = true, so the host does not write ring head
and tail pointers to the real MMIO registers: it writes them into a bank of 40
shadow registers at BAR0 0x8fc + 4 * index, and the firmware is supposed to
copy each one into the register named by the QMI shadow-v3 list the port hands
over at startup.

The WBM idle-link ring is the ring that never moves: its host side is full
(hp 65534) and the hardware tail stays at 0, which is what a shadow the
firmware never mirrors also looks like.  Read the whole bank back, print the
non-zero entries with the target register the driver paired them with, and
compare both against the QMI list in xnu/fuxi-wlan/fuxi_wlan.c.
"""

import sys
from pathlib import Path

MARK = "NWDIAG shadow"
ANCHOR = """\t\t\t\t    ath12k_hif_read32(ab, dbg_wbb + 0x30b8));
\t}
"""

BLOCK = """\t{
\t\tstatic u32 dbg_shn;

\t\tdbg_shn++;
\t\tif (dbg_shn <= 2 || !(dbg_shn & 16383)) {
\t\t\tint dbg_si;

\t\t\tath12k_info(ab, "NWDIAG shadow n %d cfg %d\\n",
\t\t\t\t    dbg_shn, ab->hal.num_shadow_reg_configured);
\t\t\tfor (dbg_si = 0; dbg_si < 40; dbg_si++) {
\t\t\t\tu32 dbg_sv = ath12k_hif_read32(ab, 0x8fc + 4 * dbg_si);

\t\t\t\tif (!dbg_sv)
\t\t\t\t\tcontinue;
\t\t\t\tath12k_info(ab, "NWDIAG shadow idx %d val 0x%x tgt 0x%x\\n",
\t\t\t\t\t    dbg_si, dbg_sv,
\t\t\t\t\t    ab->hal.shadow_reg_addr[dbg_si]);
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
    raise SystemExit(f"shadow-reg-dump: no ath12k tree under {dest}")


def main(argv):
    dest = Path(argv[1]) if len(argv) > 1 else Path(".")
    root = ath12k_dir(dest)
    path = root / "wifi7/dp_rx.c"
    text = path.read_text(errors="surrogateescape")

    if MARK in text:
        print("ok shadow-reg-dump: already patched (marker present)")
        return 0

    n = text.count(ANCHOR)
    if n != 1:
        print(f"FAIL shadow-reg-dump: wbm anchor appears {n}x", file=sys.stderr)
        return 1

    text = text.replace(ANCHOR, ANCHOR + BLOCK, 1)
    path.write_text(text, errors="surrogateescape")
    print("ok shadow-reg-dump: reading the 40 shadow pointer registers")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
