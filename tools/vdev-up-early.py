#!/usr/bin/env python3
"""r651: bring the vdev up before the first WMI management transmission.

r650 proved the firmware advertises WMI management TX (svc bit set), the
command buffer is byte-correct (vdev 0, chan 2417, the frame body in the TLV),
ath12k_wmi_mgmt_send() returns 0 -- and the completion event never arrives.
The DP/TCL path, for the same frame, does reach the air (r611 FRAME_ACKED).

The one state difference between the two paths is the vdev: the WMI send
happens with arvif->is_up == 0, because upstream only sends WMI_VDEV_UP once
mac80211 reports association.  This patch sends WMI_VDEV_UP once, right before
the first WMI management frame, and prints the firmware's answer.  If the
completion event then appears, the firmware was gating management TX on the
vdev being up.
"""

import sys
from pathlib import Path

MARK = "NWDIAG vdev up early"

MAC_PATH = "mac.c"
MAC_OLD = "\tret = ath12k_wmi_mgmt_send(arvif, buf_id, skb);\n"
MAC_NEW = (
    "\tif (!arvif->is_up) {\n"
    "\t\tstatic unsigned int dbg_up_n;\n"
    "\t\tstruct ath12k_wmi_vdev_up_params dbg_up_p = {};\n"
    "\t\tint dbg_up_ret;\n"
    "\n"
    "\t\tdbg_up_n++;\n"
    "\t\tdbg_up_p.vdev_id = arvif->vdev_id;\n"
    "\t\tdbg_up_p.aid = 0;\n"
    "\t\tdbg_up_p.bssid = arvif->bssid;\n"
    "\t\tdbg_up_p.tx_bssid = NULL;\n"
    "\t\tdbg_up_ret = ath12k_wmi_vdev_up(ar, &dbg_up_p);\n"
    # r698: `aidset` used to print the literal 0U, which read as "firmware has
    # no assoc id" when it only ever meant "we sent aid 0".  Print the aid that
    # actually went into the TLV, plus the state the poke left behind.
    "\t\tath12k_info(ab, \"NWDIAG vdev up early n %u ret %d up %u aidset %u\\n\",\n"
    "\t\t\t    dbg_up_n, dbg_up_ret, (unsigned int)arvif->is_up,\n"
    "\t\t\t    dbg_up_p.aid);\n"
    "\t\tif (!dbg_up_ret)\n"
    "\t\t\tarvif->is_up = true;\n"
    "\t\tath12k_info(ab,\n"
    "\t\t\t    \"NWDIAG vdev up early after n %u isup %u started %u peers %u bssid %pM\\n\",\n"
    "\t\t\t    dbg_up_n, (unsigned int)arvif->is_up,\n"
    "\t\t\t    (unsigned int)arvif->is_started,\n"
    "\t\t\t    (unsigned int)ar->num_peers, arvif->bssid);\n"
    "\t}\n"
    "\n" + MAC_OLD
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
    raise SystemExit(f"r651: ath12k sources not found under {dest}")


def patch_file(path: Path, old: str, new: str) -> bool:
    text = path.read_text()
    if MARK in text:
        print(f"ok vdev-up-early: {path.name} already carries the probe")
        return False
    if text.count(old) != 1:
        raise SystemExit(
            f"r651: {path.name} anchor count={text.count(old)}, refusing")
    text = text.replace(old, new, 1)
    path.write_text(text)
    return True


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: vdev-up-early.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    root = ath12k_dir(Path(sys.argv[1]))
    mac = root / MAC_PATH
    changed = patch_file(mac, MAC_OLD, MAC_NEW)
    if changed:
        print(f"ok vdev-up-early: patched ath12k/{MAC_PATH} (vdev up before WMI mgmt tx)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
