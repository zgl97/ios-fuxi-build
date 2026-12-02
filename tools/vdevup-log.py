#!/usr/bin/env python3
"""r698: record what WMI_VDEV_UP actually carries, and whether the assoc path runs.

Why this exists.  r651 added `vdev-up-early.py`: before the first WMI management
frame it called ath12k_wmi_vdev_up() with aid=0 and printed
"NWDIAG vdev up early n ... up %u aidset %u".  That line has been read since as
evidence about firmware state -- it is not.  `up` is arvif->is_up sampled before
the assignment below it (always 0 on entry) and `aidset` is the literal 0U, not a
value read back from anywhere.  So "up 0 aidset 0" says nothing except "we sent
aid 0", which is true by construction.

Two things are worth knowing instead, and neither needs a behavioural change:

  1. ath12k_wmi_vdev_up() is the single choke point every call site goes through
     (the r651 early send, ath12k_bss_assoc(), and the vendor paths).  Decoding
     the TLV there tells us which call sites ever ran, in what order, and with
     which vdev/assoc id/bssid -- including whether tx_bssid was appended, which
     is the field that differs between the MLO and the plain path.

  2. ath12k_mac_bss_info_changed() is where upstream learns about association.
     If BSS_CHANGED_ASSOC never arrives, arvif->is_up stays false forever except
     for the r651 poke, and the vdev is never brought up with a real assoc id.
     Printing the changed mask (capped, plus every ASSOC) settles that.

Read-only: two ath12k_info() calls, no control flow touched.
"""

import sys
from pathlib import Path

MARK = "NWDIAG vu vdev"

WMI_OLD = "\tret = ath12k_wmi_cmd_send(wmi, skb, WMI_VDEV_UP_CMDID);\n"
# r699: %pM is not implemented on this platform (it printed a pointer), so the
# bssid comes out as six bytes.  bssid is a const u8 * and may be NULL on a
# vendor path, hence the zeroed stand-in.
WMI_NEW = (
    WMI_OLD
    + "\t{\n"
    "\t\tconst u8 *dbg_b = params->bssid;\n"
    "\t\tu8 dbg_z[6] = {};\n"
    "\n"
    "\t\tif (!dbg_b)\n"
    "\t\t\tdbg_b = dbg_z;\n"
    "\t\tath12k_info(ar->ab,\n"
    "\t\t\t    \"NWDIAG vu vdev %u aid %u bssid %02x:%02x:%02x:%02x:%02x:%02x txbss %d nontx %u ret %d\\n\",\n"
    "\t\t\t    params->vdev_id, params->aid,\n"
    "\t\t\t    dbg_b[0], dbg_b[1], dbg_b[2], dbg_b[3], dbg_b[4], dbg_b[5],\n"
    "\t\t\t    params->tx_bssid ? 1 : 0, params->nontx_profile_idx, ret);\n"
    "\t}\n"
)

MAC_OLD = (
    "\tif (changed & BSS_CHANGED_BEACON_INT) {\n"
    "\t\tarvif->beacon_interval = info->beacon_int;\n"
)
MAC_NEW = (
    "\t{\n"
    "\t\tstatic unsigned int dbg_bic_n;\n"
    "\n"
    "\t\tdbg_bic_n++;\n"
    "\t\tif ((changed & BSS_CHANGED_ASSOC) || dbg_bic_n <= 8)\n"
    "\t\t\tath12k_info(ar->ab,\n"
    "\t\t\t\t    \"NWDIAG bic n %u changed 0x%llx vdev %u aid %u isup %u started %u assoc %d\\n\",\n"
    "\t\t\t\t    dbg_bic_n, (unsigned long long)changed, arvif->vdev_id,\n"
    "\t\t\t\t    vif->cfg.aid, (unsigned int)arvif->is_up,\n"
    "\t\t\t\t    (unsigned int)arvif->is_started, (int)vif->cfg.assoc);\n"
    "\t}\n"
    + MAC_OLD
)


def ath12k_dir(dest: Path) -> Path:
    for cand in (
        dest,
        dest / "ath12k",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k",
        dest / "drivers/net/wireless/ath/ath12k",
    ):
        if (cand / "mac.c").is_file():
            return cand
    raise SystemExit(f"r698: ath12k sources not found under {dest}")


def patch_file(path: Path, old: str, new: str) -> bool:
    text = path.read_text()
    if MARK in text:
        print(f"ok vdevup-log: {path.name} already carries the probe")
        return False
    if text.count(old) != 1:
        raise SystemExit(
            f"r698: {path.name} anchor count={text.count(old)}, refusing")
    text = text.replace(old, new, 1)
    path.write_text(text)
    return True


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: vdevup-log.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    root = ath12k_dir(Path(sys.argv[1]))
    n = 0
    if patch_file(root / "wmi.c", WMI_OLD, WMI_NEW):
        n += 1
        print("ok vdevup-log: patched ath12k/wmi.c (decode every WMI_VDEV_UP)")
    if patch_file(root / "mac.c", MAC_OLD, MAC_NEW):
        n += 1
        print("ok vdevup-log: patched ath12k/mac.c (bss_info_changed mask)")
    return 0 if n or MARK else 0


if __name__ == "__main__":
    sys.exit(main())
