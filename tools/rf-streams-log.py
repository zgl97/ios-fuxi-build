#!/usr/bin/env python3
"""r707: print every field of VDEV_START_RESPONSE, not just the power.

r706 showed the firmware grants 21 dBm on 2417 MHz, so "may this channel
transmit at all" is answered yes and the power/CTL theory is dead.  The same
event also reports what the firmware actually configured: chain_mask,
smps_mode, pdev/mac id, cfgd_tx_streams and cfgd_rx_streams.  A zero tx-stream
count (or a zero chain mask) is the remaining way a fully accepted frame can
never reach the air, and it costs nothing to read because the event is already
parsed here.
"""

import sys
from pathlib import Path

MARK = "NWDIAG vdev_start_resp rf"

ANCHOR = (
    "\tath12k_info(ab,\n"
    "\t\t    \"NWDIAG vdev_start_resp txp vdev %u status %d max_txp %d stored %d\\n\",\n"
    "\t\t    le32_to_cpu(vdev_start_resp.vdev_id), status,\n"
    "\t\t    (int)(s8)le32_to_cpu(vdev_start_resp.max_allowed_tx_power),\n"
    "\t\t    ar ? (int)ar->max_allowed_tx_power : -1);\n"
)

PROBE = (
    "\tath12k_info(ab,\n"
    "\t\t    \"NWDIAG vdev_start_resp rf vdev %u req %u type %u chain 0x%x smps %u pdev %u txstreams %u rxstreams %u\\n\",\n"
    "\t\t    le32_to_cpu(vdev_start_resp.vdev_id),\n"
    "\t\t    le32_to_cpu(vdev_start_resp.requestor_id),\n"
    "\t\t    le32_to_cpu(vdev_start_resp.resp_type),\n"
    "\t\t    le32_to_cpu(vdev_start_resp.chain_mask),\n"
    "\t\t    le32_to_cpu(vdev_start_resp.smps_mode),\n"
    "\t\t    le32_to_cpu(vdev_start_resp.pdev_id),\n"
    "\t\t    le32_to_cpu(vdev_start_resp.cfgd_tx_streams),\n"
    "\t\t    le32_to_cpu(vdev_start_resp.cfgd_rx_streams));\n"
)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: rf-streams-log.py <Ath12kWifi-root>")

    path = (Path(sys.argv[1]) /
            "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c")
    src = path.read_text()

    if MARK in src:
        print("rf-streams-log: already patched")
        return

    if src.count(ANCHOR) != 1:
        raise SystemExit("rf-streams-log: r706 anchor not unique")

    src = src.replace(ANCHOR, ANCHOR + PROBE)
    path.write_text(src)
    print("rf-streams-log: patched")


if __name__ == "__main__":
    main()
