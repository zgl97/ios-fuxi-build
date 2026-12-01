#!/usr/bin/env python3
# r678: ask for a counter snapshot after every management frame, not just once.
#
# Why this exists
# ---------------
# r677 gave the sixty counters a baseline (fired before the first mgmt frame)
# and showed that two of them moved by exactly 1 while two frames went out:
# index 15 (3 -> 4) and index 36 (2 -> 3), plus index 25 (1469 -> 1757).  Two
# frames, +1 each -- so either these are not per-frame counters, or one of the
# two frames was not counted at all (a broadcast probe request is the obvious
# candidate).
#
# One snapshot per frame settles it: a counter that is really "frames handed to
# the hardware" grows by one after every send, in step, four times.  A counter
# that only tracks a state transition moves once and then stops.
#
# Output:
#   NWDIAG stsq n 1 ret 0
import sys
from pathlib import Path

MARK = "NWDIAG stsq n"

ANCHOR = "\tret = ath12k_wmi_cmd_send(wmi, skb, WMI_MGMT_TX_SEND_CMDID);\n"

PROBE = """\t{
\t\t/* r678: snapshot after this frame, so the per-frame delta is visible. */
\t\tstatic unsigned int nw_stsq_k;
\t\tint nw_stsq_ret;

\t\tnw_stsq_k++;
\t\tnw_stsq_ret = ath12k_wmi_send_stats_request_cmd(ar, WMI_REQUEST_VDEV_STAT,
\t\t\t\t\t\t\tvdev_id, 0);
\t\tath12k_info(ab, "NWDIAG stsq n %u ret %d vdev %u\\n", nw_stsq_k, nw_stsq_ret, vdev_id);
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
        print("stats-per-send: already patched")
        return
    n = text.count(ANCHOR)
    if n != 1:
        raise SystemExit(f"FAIL wmi.c mgmt send: anchor count {n}")
    # After the anchor line: the frame has been queued by then, and the earlier
    # tools (probe injection, baseline snapshot) all insert in front of it.
    path.write_text(text.replace(ANCHOR, ANCHOR + PROBE, 1),
                    encoding="utf-8", errors="surrogateescape")
    print("stats-per-send: patched wmi.c")


if __name__ == "__main__":
    main()
