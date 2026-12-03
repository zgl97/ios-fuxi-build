#!/usr/bin/env python3
"""r715: load the board data even if the firmware never asks for it.

r714 prints three links: the request advertises fw_mem_ready_enable, the
firmware sends QMI_WLFW_FW_MEM_READY_IND_V01 (0x37), and the driver enters
ath12k_qmi_load_bdf_qmi(ELF).  If the middle link never fires, the endpoint
runs on whatever board data is baked into amss.bin - which would explain a
firmware that accepts every command and answers nothing on the air.

This is the counterpart: once RESPOND_MEM has been accepted, post the
FW_MEM_READY event ourselves, once, so the driver walks its normal BDF path
(fetch board-2.bin through the board layer, then
QMI_WLANFW_BDF_DOWNLOAD_REQ_V01).  A late indication from the firmware is
logged and skipped instead of loading the same blob twice.

Ordering is unchanged: the force sits at the very end of
ath12k_qmi_respond_fw_mem_request(), after the reply was validated.
"""

import sys
from pathlib import Path

MARK = "NWDIAG qmi bdf forced"

FLAG_ANCHOR = "static const struct qmi_elem_info qmi_wlanfw_respond_mem_req_msg_v01_ei[] = {\n"
FLAG_PROBE = ("/* r715: set when the mem-ready path has been taken, by firmware or by us. */\n"
              "static bool nw_mem_ready_seen;\n")

CB_ANCHOR = "\tath12k_info(ab, \"NWDIAG qmi bdf mem_ready ind\\n\");\n"
CB_PROBE = ("\tif (nw_mem_ready_seen) {\n"
            "\t\tath12k_info(ab, \"NWDIAG qmi bdf mem_ready after force, skipped\\n\");\n"
            "\t\treturn;\n"
            "\t}\n"
            "\tnw_mem_ready_seen = true;\n")

FORCE_ANCHOR = "\t\tret = -EINVAL;\n\t\tgoto out;\n\t}\nout:\n\tkfree(req);\n"
FORCE_PROBE = (
    "\tif (!delayed && ret == 0 && !nw_mem_ready_seen) {\n"
    "\t\tnw_mem_ready_seen = true;\n"
    "\t\tath12k_info(ab, \"NWDIAG qmi bdf forced mem_ready\"\n"
    "\t\t\t    \" (firmware did not ask)\");\n"
    "\t\tath12k_qmi_driver_event_post(&ab->qmi,\n"
    "\t\t\t\t\t     ATH12K_QMI_EVENT_FW_MEM_READY, NULL);\n"
    "\t}\n"
)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: qmi-force-bdf.py <Ath12kWifi-root>")

    # The compiled file is the prepared copy: 9999-stage-ath12k.sh maps
    # out/ath12k-src/qmi.c to bsd/fuxi_ath12k/out/ath12k-src/fxa_qmi.c and the
    # build never sees the deps/linux path.  Keep the fallback for the case
    # where this runs before tools/prepare.sh.
    root = Path(sys.argv[1])
    path = root / "out/ath12k-src/qmi.c"
    if not path.exists():
        path = (root / "deps/linux/drivers/net/wireless/ath/ath12k/qmi.c")
    src = path.read_text()

    if MARK in src:
        print("qmi-force-bdf: already patched")
        return

    for anchor, name in ((FLAG_ANCHOR, "flag slot"),
                         (CB_ANCHOR, "mem_ready callback"),
                         (FORCE_ANCHOR, "respond_mem end")):
        if src.count(anchor) != 1:
            raise SystemExit("qmi-force-bdf: %s anchor not unique" % name)

    src = src.replace(FLAG_ANCHOR, FLAG_PROBE + FLAG_ANCHOR)
    src = src.replace(CB_ANCHOR, CB_PROBE + CB_ANCHOR)
    src = src.replace(FORCE_ANCHOR, FORCE_ANCHOR[:FORCE_ANCHOR.index("out:\n")] + FORCE_PROBE + "out:\n\tkfree(req);\n")

    path.write_text(src)
    print("qmi-force-bdf: patched")


if __name__ == "__main__":
    main()
