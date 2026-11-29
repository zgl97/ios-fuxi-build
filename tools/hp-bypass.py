#!/usr/bin/env python3
"""r642: push the idle-link HP straight into the real register.

The shadow bank holds the value the host wrote (idx 19 == 0xfffe) while the
register the bank names (0x00a370b8) still reads zero, so either the firmware
never mirrors the slot or the slot names a register this silicon does not use.
Write the host HP into that register directly, print what comes back, and dump
the surrounding ring-pointer words once so a wrong offset can be spotted.
"""
import sys
from pathlib import Path

MARK = "NWDIAG hpbypass"
ANCHOR = (
    '\t\t\t\t    ath12k_hif_read32(ab, dbg_wbb + 0x30b8));\n'
    '\t}\n'
)
BLOCK = """\t{
\t\tstatic u32 dbg_hpn;
\t\tstruct hal_srng *dbg_hps;
\t\tu32 dbg_hpv, dbg_tpv;
\t\tint dbg_hbi;

\t\tdbg_hps = &ab->hal.srng_list[HAL_SRNG_RING_ID_WBM_IDLE_LINK];
\t\tdbg_hpv = dbg_hps->u.src_ring.hp;
\t\tdbg_tpv = dbg_hps->u.src_ring.tp_addr ?
\t\t\t  *dbg_hps->u.src_ring.tp_addr : 0;
\t\tdbg_hpn++;
\t\tif (dbg_hpn <= 2) {
\t\t\tath12k_info(ab, "NWDIAG hpbypass pre n %u hp 0x%x tp 0x%x real 0x%x\\n",
\t\t\t\t    dbg_hpn, dbg_hpv, dbg_tpv,
\t\t\t\t    ath12k_hif_read32(ab, 0x00a370b8u));
\t\t\tfor (dbg_hbi = 0; dbg_hbi < 64; dbg_hbi++) {
\t\t\t\tu32 dbg_hbv = ath12k_hif_read32(ab,
\t\t\t\t\t\t0x00a37000u + 4 * dbg_hbi);

\t\t\t\tif (dbg_hbv)
\t\t\t\t\tath12k_info(ab, "NWDIAG hpbypass bank %03x %x\\n",
\t\t\t\t\t\t    0x3000 + 4 * dbg_hbi, dbg_hbv);
\t\t\t}
\t\t\twmb();
\t\t\tath12k_hif_write32(ab, 0x00a370b8u, dbg_hpv);
\t\t\tath12k_info(ab, "NWDIAG hpbypass wrote 0x%x read 0x%x\\n",
\t\t\t\t    dbg_hpv,
\t\t\t\t    ath12k_hif_read32(ab, 0x00a370b8u));
\t\t} else if (!(dbg_hpn & 8191)) {
\t\t\tath12k_info(ab, "NWDIAG hpbypass now n %u real 0x%x tp 0x%x\\n",
\t\t\t\t    dbg_hpn,
\t\t\t\t    ath12k_hif_read32(ab, 0x00a370b8u), dbg_tpv);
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


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: hp-bypass.py <ath12k tree or parent>")
        return 2
    root = ath12k_dir(Path(sys.argv[1]))
    f = root / "wifi7" / "dp_rx.c"
    text = f.read_text()
    if MARK in text:
        print("ok hp-bypass: already patched")
        return 0
    if text.count(ANCHOR) != 1:
        print("FAIL hp-bypass: anchor count=%d" % text.count(ANCHOR))
        return 1
    if '#include "../hif.h"' not in text:
        print("FAIL hp-bypass: hif.h not included")
        return 1
    f.write_text(text.replace(ANCHOR, ANCHOR + BLOCK, 1))
    print("ok hp-bypass: wrote the idle-link HP into the real register")
    return 0


if __name__ == "__main__":
    sys.exit(main())