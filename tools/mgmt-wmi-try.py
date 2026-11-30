#!/usr/bin/env python3
"""r650: let the auth retries take the firmware's own management path.

r607 routes auth frames through DP/TCL for one reason only: the WMI management
path silently swallowed them.  The frame then reaches the air (r611 saw
FRAME_ACKED) but no authentication response ever comes back, while beacons
arrive normally through WMI mgmt-RX.  Those two facts fit one story: the
firmware tracks its own management transmissions, and a response to a frame it
never sent is not delivered.

So stop guessing and measure the firmware path itself: send only the first
auth attempt through DP, and let the retries go through
ath12k_mac_mgmt_tx() -> ath12k_wmi_mgmt_send() as upstream does.  Print the
send result and keep the existing completion probe, so one boot says whether
the firmware acknowledges the command at all.
"""

import sys
from pathlib import Path

# r669: this tool splits the auth attempts between the two paths -- first one
# over DP, the retries over WMI -- and it does that by rewriting the
# "mg_pdev = ath12k_dp_to_pdev_dp(...)" line that mgmt-tx-via-dp.py installs.
# That detour is off now: the firmware advertises
# WMI_TLV_SERVICE_MGMT_TX_HTT = 0, so every attempt belongs on the WMI path and
# there is no split left to make.
ENABLED = False

MARK = "NWDIAG mgmt wmi send"

HW_PATH = "wifi7/hw.c"
HW_OLD = "\t\t\tmg_pdev = ath12k_dp_to_pdev_dp(ar->ab->dp, ar->pdev_idx);\n"
HW_NEW = (
    "\t\t\tstatic unsigned int dbg_auth_n;\n"
    "\n"
    "\t\t\tdbg_auth_n++;\n"
    "\t\t\tmg_pdev = (dbg_auth_n <= 1) ?\n"
    "\t\t\t\tath12k_dp_to_pdev_dp(ar->ab->dp, ar->pdev_idx) : NULL;\n"
)

MAC_PATH = "mac.c"
MAC_OLD = "\tret = ath12k_wmi_mgmt_send(arvif, buf_id, skb);\n"
MAC_NEW = MAC_OLD + (
    "\tath12k_info(ar->ab, \"NWDIAG mgmt wmi send buf %d len %u ret %d\\n\",\n"
    "\t\t    buf_id, skb->len, ret);\n"
)


def ath12k_dir(dest: Path) -> Path:
    for cand in (
        dest,
        dest / "ath12k",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k",
        dest / "drivers/net/wireless/ath/ath12k",
    ):
        if (cand / HW_PATH).is_file():
            return cand
    raise SystemExit(f"mgmt-wmi-try: no ath12k tree under {dest}")


def patch(path: Path, old: str, new: str, label: str) -> int:
    text = path.read_text(errors="surrogateescape")
    count = text.count(old)
    if count != 1:
        print(f"FAIL mgmt-wmi-try: {label} anchor count={count}", file=sys.stderr)
        return 1
    path.write_text(text.replace(old, new, 1), errors="surrogateescape")
    return 0


def main(argv):
    if not ENABLED:
        print("mgmt-wmi-try: disabled, every auth attempt stays on the WMI path")
        return 0

    dest = Path(argv[1]) if len(argv) > 1 else Path(".")
    root = ath12k_dir(dest)

    if MARK in (root / MAC_PATH).read_text(errors="surrogateescape"):
        print("ok mgmt-wmi-try: already patched (marker present)")
        return 0

    if patch(root / HW_PATH, HW_OLD, HW_NEW, "hw dp gate"):
        return 1
    if patch(root / MAC_PATH, MAC_OLD, MAC_NEW, "wmi send"):
        return 1

    print("ok mgmt-wmi-try: auth retries go through the WMI management path")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
