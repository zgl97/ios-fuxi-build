#!/usr/bin/env python3
"""r706: print the transmit power the firmware grants this channel.

Why: r701 showed the firmware's own scan engine cannot put a wildcard probe on
the air, and r607..r665 showed a forced DP management frame comes back as a
WBM release sourced from the firmware.  Both say "accepted, then dropped",
which is what a radio that may not transmit looks like.  The one host-visible
number that decides whether transmit is allowed at all is
max_allowed_tx_power in the VDEV_START_RESPONSE: ath12k_vdev_start_resp_event()
already stores it in ar->max_allowed_tx_power, so print it next to the existing
status line.

Zero functional change: the probe only reads the event that was just parsed.
Idempotent via the NWDIAG vdev_start_resp txp marker.
"""

import sys
from pathlib import Path

MARK = "NWDIAG vdev_start_resp txp"

WMI_ANCHOR = (
    "\tath12k_info(ab, \"NWDIAG vdev_start_resp vdev %u status %d jiffies %lu\\n\",\n"
    "\t\t    le32_to_cpu(vdev_start_resp.vdev_id), status, jiffies);\n"
)

WMI_PROBE = (
    "\tath12k_info(ab,\n"
    "\t\t    \"NWDIAG vdev_start_resp txp vdev %u status %d max_txp %d stored %d\\n\",\n"
    "\t\t    le32_to_cpu(vdev_start_resp.vdev_id), status,\n"
    "\t\t    (int)(s8)le32_to_cpu(vdev_start_resp.max_allowed_tx_power),\n"
    "\t\t    ar ? (int)ar->max_allowed_tx_power : -1);\n"
)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: txpower-log.py <Ath12kWifi-root>")

    path = (Path(sys.argv[1]) /
            "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c")
    src = path.read_text()

    if MARK in src:
        print("txpower-log: already patched")
        return

    if src.count(WMI_ANCHOR) != 1:
        raise SystemExit("txpower-log: vdev_start_resp anchor not unique")

    src = src.replace(WMI_ANCHOR, WMI_ANCHOR + WMI_PROBE)
    path.write_text(src)
    print("txpower-log: patched")


if __name__ == "__main__":
    main()
