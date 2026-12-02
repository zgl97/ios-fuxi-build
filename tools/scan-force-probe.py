#!/usr/bin/env python3
# Let the firmware send its own probe requests, and open the receive filter.
#
# Why this exists
# ---------------
# Every experiment so far asked the firmware to transmit a frame we handed it
# through WMI_MGMT_TX_SEND, and every one of them ended the same way: the frame
# was accepted (ret 0), no completion event, and the vdev stats say the vdev
# transmitted nothing at all (HANDOFF section 52.6).
#
# A scan with broadcast probes moves the transmission one layer down: the
# firmware builds and schedules the probe itself, from its own scan engine, with
# no WMI management frame involved.
#
# The same scan also sets WMI_SCAN_FILTER_PROMISCUOS, so the scan delivers every
# frame heard on the channel instead of only beacons.  That separates two things
# that look identical in the log otherwise:
#   - other stations' probe requests (fc 0x0040) appear  -> the receive filter is
#     open, so silence towards our own probes is a transmit finding;
#   - still nothing but beacons                        -> the filter stayed shut
#     and the absence of probe responses proves nothing about transmit.
#
# Output: NWDIAG scanforce probes 2 bcast 1 flags 0x%x
import sys
from pathlib import Path

MARK = "NWDIAG scanforce probes"

ANCHOR = '\tcmd->n_probes = cpu_to_le32(arg->n_probes);\n'

PATCH = '''\t/* r680/r683: firmware-driven broadcast probes, receive filter open.
\t * r701: n_probes must stay 0.  This driver has no probe-TLV writer, so a
\t * nonzero count announces SSID TLVs that are never appended; the scan then
\t * carries a truncated request and the silence that follows proves nothing.
\t * With count 0 plus BCAST_PROBE the firmware builds the wildcard probe on
\t * its own, which is the transmission this experiment wants to see.
\t */
\tcmd->scan_ctrl_flags |= cpu_to_le32(WMI_SCAN_ADD_BCAST_PROBE_REQ);
\tcmd->scan_ctrl_flags |= cpu_to_le32(WMI_SCAN_FILTER_PROMISCUOS);
\tcmd->n_probes = cpu_to_le32(0);
\tath12k_info(ar->ab, "NWDIAG scanforce probes 0 bcast 1 flags 0x%x\\n",
\t\t    (u32)le32_to_cpu(cmd->scan_ctrl_flags));
'''


def wmi_path(root: Path) -> Path:
    direct = root / "wmi.c"
    if direct.exists():
        return direct
    return root / "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c"


def main() -> None:
    path = wmi_path(Path(sys.argv[1]))
    text = path.read_text(encoding="utf-8", errors="surrogateescape")
    if MARK in text:
        print("scan-force-probe: already patched")
        return
    n = text.count(ANCHOR)
    if n != 1:
        raise SystemExit(f"FAIL wmi.c n_probes: anchor count {n}")
    path.write_text(text.replace(ANCHOR, ANCHOR + PATCH, 1),
                    encoding="utf-8", errors="surrogateescape")
    print("scan-force-probe: patched wmi.c")


if __name__ == "__main__":
    main()
