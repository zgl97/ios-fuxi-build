#!/usr/bin/env python3
# r680: let the firmware send its own probe requests during a scan.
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
# no WMI management frame involved.  If a probe response (fc 0x0050) comes back,
# the firmware's transmit path works and the fault is confined to mgmt_tx.  If
# nothing comes back, the transmit path is broken below mgmt_tx.
#
# The two flags are a driver-level decision (scan_ctrl_flags) plus a probe count;
# both are plain scan parameters, no frame injection.
#
# Output: NWDIAG scanforce probes 2 bcast 1
import sys
from pathlib import Path

MARK = "NWDIAG scanforce probes"

ANCHOR = "\tcmd->n_probes = cpu_to_le32(arg->n_probes);\n"

PATCH = (
    "\t/* r680: broadcast probe requests from the firmware's own scan engine. */\n"
    "\tcmd->scan_ctrl_flags |= cpu_to_le32(WMI_SCAN_ADD_BCAST_PROBE_REQ);\n"
    "\tcmd->n_probes = cpu_to_le32(2);\n"
    "\t/* ath12k_info, not ath12k_dbg: r680 lost this line to debug_mask. */\n"
    "\tath12k_info(ar->ab,\n"
    "\t\t    \"NWDIAG scanforce probes 2 bcast 1 flags 0x%x\\n\",\n"
    "\t\t    (u32)le32_to_cpu(cmd->scan_ctrl_flags));\n"
)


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
