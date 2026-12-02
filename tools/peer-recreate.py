#!/usr/bin/env python3
"""r690: re-create the BSS peer after the vdev is actually brought up.

r689 showed the driver is happy: macstart ret 0, vdevmap 0x1, peers 1, and by
the second management send is_up is 1 with freq 2417 in the command.  The
firmware still transmits nothing.

The ordering is the suspect.  In this boot the peer create command went out at
jiffies 98411 while the first vdev up did not happen until the first
management send, i.e. the firmware was asked to create a peer on a vdev that
was still down.  It never answered that command, and the driver never retries.

This probe re-sends the same WMI peer create for the BSS peer immediately
after the vdev is marked up, and prints the return code:

    NWDIAG peercreate2 ret <n> vdev <n>

If a peer appears in firmware this time, management TX may finally go out.
"""

import sys
from pathlib import Path

MARK = "NWDIAG peercreate2"

# inserted right after the existing r676-era vdev-up hack flips is_up
ANCHOR = "\t\tif (!dbg_up_ret)\n\t\t\tarvif->is_up = true;\n"

NEW = (
    "\t\tif (!dbg_up_ret)\n"
    "\t\t\tarvif->is_up = true;\n"
    "\n"
    "\t\tif (!dbg_up_ret) {\n"
    "\t\t\tstruct ath12k_wmi_peer_create_arg nw_pa = {};\n"
    "\t\t\tint nw_pret;\n"
    "\n"
    "\t\t\tnw_pa.vdev_id = arvif->vdev_id;\n"
    "\t\t\tnw_pa.peer_addr = arvif->bssid;\n"
    "\t\t\tnw_pa.peer_type = WMI_PEER_TYPE_DEFAULT;\n"
    "\t\t\tnw_pret = ath12k_wmi_send_peer_create_cmd(ar, &nw_pa);\n"
    "\t\t\tath12k_info(ab, \"NWDIAG peercreate2 ret %d vdev %u\\n\",\n"
    "\t\t\t\t    nw_pret, (unsigned int)nw_pa.vdev_id);\n"
    "\t\t}\n"
)


def mac_path(dest: Path) -> Path:
    for cand in (
        dest / "mac.c",
        dest / "ath12k" / "mac.c",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k/mac.c",
        dest / "drivers/net/wireless/ath/ath12k/mac.c",
    ):
        if cand.is_file():
            return cand
    raise SystemExit(f"r690: mac.c not found under {dest}")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: peer-recreate.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    path = mac_path(Path(sys.argv[1]))
    text = path.read_text()
    if MARK in text:
        print(f"ok peer-recreate: {path.name} already carries the probe")
        return 0
    if text.count(ANCHOR) != 1:
        raise SystemExit(
            f"r690: vdev-up hack anchor count={text.count(ANCHOR)} in {path.name}")
    path.write_text(text.replace(ANCHOR, NEW, 1))
    print("ok peer-recreate: patched mac.c (peer create retried after vdev up)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
