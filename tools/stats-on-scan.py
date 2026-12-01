#!/usr/bin/env python3
# r682: take a pdev counter snapshot on every scan event.
#
# Why this exists
# ---------------
# r681 proved the forced broadcast-probe flag reached the firmware
# (NWDIAG scanforce probes 2 bcast 1 flags 0x12, bit 0x2 = ADD_BCAST_PROBE_REQ)
# and that the scan ran: beacons came in on 2412/2417/2422, and not one probe
# response followed.  Eight beacons on the same channels mean the receive path
# was alive during the scan, so either the firmware never sent the probes, or it
# sent them and they never left the radio.
#
# The only counter that can tell those apart is the one the firmware bumps when
# its own scan engine transmits.  Snapshot the pdev counters *around* the scan
# (start event, channel events, completion) and diff them: a counter that moves
# while the scan runs means the firmware did transmit; a counter set that is
# byte-identical means its scan engine transmitted nothing either.
#
# Output: NWDIAG stsscan n 1 type 1 ret 0
import sys
from pathlib import Path

MARK = "NWDIAG stsscan n"

# The r675 scan-event print ends with this line; our block goes right after it,
# so both live in the same scope as scan_ev and ar.
ANCHOR = "\t\t    ar->scan.state, jiffies);\n"

PROBE = """\t{
\t\t/* r682: pdev counters around the scan, to see if the scan engine transmitted. */
\t\tstatic unsigned int nw_ss_n;
\t\tint nw_ss_ret;

\t\tnw_ss_n++;
\t\tnw_ss_ret = ath12k_wmi_send_stats_request_cmd(ar, WMI_REQUEST_PDEV_STAT, 0, 0);
\t\tath12k_info(ab, "NWDIAG stsscan n %u type %u ret %d\\n",
\t\t\t    nw_ss_n, le32_to_cpu(scan_ev.event_type), nw_ss_ret);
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
        print("stats-on-scan: already patched")
        return
    n = text.count(ANCHOR)
    if n != 1:
        raise SystemExit(f"FAIL wmi.c scan event print: anchor count {n}")
    path.write_text(text.replace(ANCHOR, ANCHOR + PROBE, 1),
                    encoding="utf-8", errors="surrogateescape")
    print("stats-on-scan: patched wmi.c")


if __name__ == "__main__":
    main()
