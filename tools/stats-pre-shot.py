#!/usr/bin/env python3
# r677: take a counter snapshot *before* the first management frame, so the
# post-send snapshot has something to be compared against.
#
# Why this exists
# ---------------
# r676 handed four management frames to the firmware (three auth, one broadcast
# probe request as desc 1), got ret 0 for all four, and never saw a completion
# event or a probe response.  "Firmware accepted but never transmitted" and
# "firmware never even counted the frame" look the same from the host side.
#
# The firmware does answer WMI_REQUEST_PDEV_STAT, and the answer carries a
# WMI_TAG_ARRAY_UINT32 of sixty counters -- real values, not the zeros r634
# decoded.  The counters cannot be named without the firmware's own layout, but
# they do not need names to be useful: take one snapshot before the frames go
# out and one after, and every counter that moved belongs to the transmit path.
# If nothing moves while four frames go by, the firmware never counted them.
#
# mgmt-tx-liveness-diag.py already fires the post-send request; this adds the
# baseline in front of it.
#
# Output:
#   NWDIAG stsp n 1 ret 0
import sys
from pathlib import Path

MARK = "NWDIAG stsp n"

ANCHOR = "\tret = ath12k_wmi_cmd_send(wmi, skb, WMI_MGMT_TX_SEND_CMDID);\n"

PROBE = """\t{
\t\t/* r677: baseline counter snapshot, before this frame is handed over. */
\t\tstatic unsigned int nw_stsp_once;

\t\tif (!nw_stsp_once) {
\t\t\tint nw_stsp_ret;

\t\t\tnw_stsp_once = 1;
\t\t\tnw_stsp_ret = ath12k_wmi_send_stats_request_cmd(ar,
\t\t\t\t\t\t\t\tWMI_REQUEST_VDEV_STAT, vdev_id, 0);
\t\t\tath12k_info(ab, "NWDIAG stsp n 1 ret %d vdev %u\\n", nw_stsp_ret, vdev_id);
\t\t}
\t}
"""


def wmi_path(root: Path) -> Path:
    direct = root / "wmi.c"
    if direct.exists():
        return direct
    return root / "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c"


def main() -> None:
    path = wmi_path(Path(sys.argv[1]))
    text = path.read_text(encoding="utf-8", errors="surrogateescape")
    if MARK in text:
        print("stats-pre-shot: already patched")
        return
    n = text.count(ANCHOR)
    if n != 1:
        raise SystemExit(f"FAIL wmi.c mgmt send: anchor count {n}")
    path.write_text(text.replace(ANCHOR, PROBE + ANCHOR, 1),
                    encoding="utf-8", errors="surrogateescape")
    print("stats-pre-shot: patched wmi.c")


if __name__ == "__main__":
    main()
