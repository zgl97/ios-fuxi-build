#!/usr/bin/env python3
"""r685: give WMI_MGMT_TX_SEND_CMDID a real channel frequency.

Why: r684 put a monitor on the AP's 2.4 GHz channel and watched a whole
boot.  The host handed four management frames to the firmware (WMI mgmt send
ret 0 each), the firmware wrote 700+ diagnostic records, and not one AUTH
frame appeared on the air.  The same phone under MIUI transmits
Authentication on 5 GHz ch36 (captured 23:11:54, SA 42:5c:1b:73:5d:1c), so
the radio and the firmware's management TX engine do work.

The one field in our command that is known-wrong-looking is chanfreq:
ath12k_wmi_mgmt_get_freq() only reports a frequency during remain-on-channel
and returns 0 otherwise, so we ask the firmware to transmit a frame while
telling it the frequency is 0.  Upstream relies on the vdev already knowing
its channel; this firmware may not.  Patch: when the computed value is 0,
substitute the vif's channel centre frequency, and print which branch ran so
the next boot log says what the firmware was told.
"""

import sys
from pathlib import Path

MARK = "NWDIAG mgmtfreq"

OLD = "\tcmd->chanfreq = cpu_to_le32(ath12k_wmi_mgmt_get_freq(ar, info));\n"

NEW = (
    "\tcmd->chanfreq = cpu_to_le32(ath12k_wmi_mgmt_get_freq(ar, info));\n"
    "\tif (!cmd->chanfreq && arvif->ahvif && arvif->ahvif->chanctx.def.chan) {\n"
    "\t\tu32 nw_freq = arvif->ahvif->chanctx.def.chan->center_freq;\n"
    "\n"
    "\t\tcmd->chanfreq = cpu_to_le32(nw_freq);\n"
    "\t\tath12k_info(ab, \"NWDIAG mgmtfreq set %u\\n\", nw_freq);\n"
    "\t} else {\n"
    "\t\tath12k_info(ab, \"NWDIAG mgmtfreq keep %u\\n\",\n"
    "\t\t\t    (u32)le32_to_cpu(cmd->chanfreq));\n"
    "\t}\n"
)


def wmi_path(dest: Path) -> Path:
    for cand in (
        dest / "wmi.c",
        dest / "ath12k" / "wmi.c",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c",
        dest / "drivers/net/wireless/ath/ath12k/wmi.c",
    ):
        if cand.is_file():
            return cand
    raise SystemExit(f"r685: wmi.c not found under {dest}")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: mgmt-send-freq.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    path = wmi_path(Path(sys.argv[1]))
    text = path.read_text()
    if MARK in text:
        print(f"ok mgmt-send-freq: {path.name} already carries the probe")
        return 0
    if text.count(OLD) != 1:
        raise SystemExit(
            f"r685: anchor count={text.count(OLD)}, refusing to patch {path}")
    path.write_text(text.replace(OLD, NEW, 1))
    print("ok mgmt-send-freq: patched wmi.c (chanfreq fallback to vif chandef)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
