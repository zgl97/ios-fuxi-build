#!/usr/bin/env python3
"""r714: does the stack ever get asked for board data, and does it fetch it?

r713 printed every firmware name the host loader was asked for and got only
firmware-2.bin, amss.bin and wlan_mac.bin: no board.bin, no board-2.bin.  In
Linux the BDF is not loaded on a hunch.  ath12k_qmi_load_bdf_qmi() runs from
ATH12K_QMI_EVENT_FW_MEM_READY, which is posted only by
ath12k_qmi_msg_mem_ready_cb() when the firmware sends
QMI_WLFW_FW_MEM_READY_IND_V01 (0x37), and the firmware only sends it when the
host asked for it in WLANFW_IND_REGISTER_REQ (fw_mem_ready_enable).

So three links can each explain the silence, and the boot log cannot tell them
apart today:

    IND_REGISTER carries mem_ready   - was the request even advertised?
    mem_ready callback fires         - did the firmware ask?
    load_bdf_qmi(ELF) entered        - did the driver then go for board data?

Print one line at each link.  Read-only: no field, no ordering, no reply
changes.
"""

import sys
from pathlib import Path

MARK = "NWDIAG qmi bdf"

IND_ANCHOR = "\treq->fw_init_done_enable = 1;\n"
MEM_ANCHOR = "\tath12k_qmi_driver_event_post(qmi, ATH12K_QMI_EVENT_FW_MEM_READY, NULL);\n"
ELF_ANCHOR = "\tcase ATH12K_QMI_BDF_TYPE_ELF:\n"

IND_PROBE = (
    "\tath12k_info(ab,\n"
    "\t\t    \"" + MARK + " ind_register mem_ready %u fw_ready %u req_mem %u\"\n"
    "\t\t    \" cal_done %u init_done %u\\n\",\n"
    "\t\t    (unsigned)req->fw_mem_ready_enable,\n"
    "\t\t    (unsigned)req->fw_ready_enable,\n"
    "\t\t    (unsigned)req->request_mem_enable,\n"
    "\t\t    (unsigned)req->cal_done_enable,\n"
    "\t\t    (unsigned)req->fw_init_done_enable);\n"
)

MEM_PROBE = (
    "\tath12k_info(ab, \"" + MARK + " mem_ready ind\\n\");\n"
)

ELF_PROBE = (
    "\t\tath12k_info(ab, \"" + MARK + " elf begin\\n\");\n"
)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: qmi-bdf-log.py <Ath12kWifi-root>")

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
        print("qmi-bdf-log: already patched")
        return

    for anchor, name in ((IND_ANCHOR, "ind_register"),
                         (MEM_ANCHOR, "mem_ready callback"),
                         (ELF_ANCHOR, "load_bdf_qmi")):
        if src.count(anchor) != 1:
            raise SystemExit("qmi-bdf-log: %s anchor not unique" % name)

    src = src.replace(IND_ANCHOR, IND_ANCHOR + IND_PROBE)
    src = src.replace(MEM_ANCHOR, MEM_PROBE + MEM_ANCHOR)
    src = src.replace(ELF_ANCHOR, ELF_ANCHOR + ELF_PROBE)

    path.write_text(src)
    print("qmi-bdf-log: patched")


if __name__ == "__main__":
    main()
