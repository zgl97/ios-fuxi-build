#!/usr/bin/env python3
"""r708: which pdev does the driver think it is sending from?

r707 showed the firmware answering VDEV_START for vdev 0 on **pdev 1** with
2 tx streams, chain mask 0x3 and 21 dBm, while every WMI_MGMT_TX_SEND carries
only `vdev 0`.  If the driver built this vif on pdev 0 while the firmware put
it on pdev 1, the command would be accepted (the vdev id exists) and the frame
would still never be handed to a radio.  That is exactly the shape of the
failure, so print both sides of the identity at the moment of the send:

    ar->pdev_idx          - the pdev the driver uses for this frame
    ab->num_radios        - how many radios the firmware reported
    cmd->vdev_id          - what goes on the wire
    cmd->desc_id          - the txmgmt id the completion must echo
    idr_find(desc)        - whether this desc was still tracked at send time

Read-only: nothing in the command changes.
"""

import sys
from pathlib import Path

MARK = "NWDIAG mgmt send id"

ANCHOR = (
    "\tath12k_info(ab, \"NWDIAG wmi mgmt send vdev %u buf %u flen %u blen %u freq %u\\n\",\n"
    "\t\t    vdev_id, buf_id, frame->len, buf_len,\n"
    "\t\t    le32_to_cpu(cmd->chanfreq));\n"
)

PROBE = (
    "\tath12k_info(ab,\n"
    "\t\t    \"" + MARK + " pdev_idx %u num_radios %d cmd_vdev %u desc %u tracked %d\\n\",\n"
    "\t\t    (unsigned)ar->pdev_idx, ab->num_radios,\n"
    "\t\t    le32_to_cpu(cmd->vdev_id), le32_to_cpu(cmd->desc_id),\n"
    "\t\t    idr_find(&ar->txmgmt_idr, le32_to_cpu(cmd->desc_id)) ? 1 : 0);\n"
)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: mgmt-send-id-log.py <Ath12kWifi-root>")

    path = (Path(sys.argv[1]) /
            "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c")
    src = path.read_text()

    if MARK in src:
        print("mgmt-send-id-log: already patched")
        return

    if src.count(ANCHOR) != 1:
        raise SystemExit("mgmt-send-id-log: send anchor not unique")

    src = src.replace(ANCHOR, ANCHOR + PROBE)
    path.write_text(src)
    print("mgmt-send-id-log: patched")


if __name__ == "__main__":
    main()
