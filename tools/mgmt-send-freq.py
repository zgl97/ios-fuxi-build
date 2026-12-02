#!/usr/bin/env python3
"""r688: give WMI_MGMT_TX_SEND_CMDID a channel from whatever the driver knows.

History: r685 printed "keep 0" (chanfreq really is zero), r686 printed "none"
(neither the per-vif chanctx nor hw->conf.chandef holds a channel at send
time).  The only moment the driver ever sees the channel is vdev start, so
vdev-freq-stash.py records it into the file-scope nw_vdev_freq that this tool
declares, and the fallback chain here reads it last.

Log line names the source that answered:
  src 1  arvif->ahvif->chanctx.def         (per-vif copy)
  src 2  ath12k_ar_to_hw(ar)->conf.chandef (hw channel)
  src 3  nw_vdev_freq                      (remembered from vdev start)
  none   nothing knows a frequency -- itself the finding
"""

import sys
from pathlib import Path

MARK = "NWDIAG mgmtfreq"

NOLID = "unsigned int nw_dg_n;"
NOLID_CORE = '#define ATH12K_SCAN_TIMEOUT_HZ (20 * HZ)'

DECL = "\n/* r688: last channel an ath12k vdev was started on. */\nunsigned int nw_vdev_freq;\n"

OLD = "\tcmd->chanfreq = cpu_to_le32(ath12k_wmi_mgmt_get_freq(ar, info));\n"

NEW = (
    "\tcmd->chanfreq = cpu_to_le32(ath12k_wmi_mgmt_get_freq(ar, info));\n"
    "\tif (!cmd->chanfreq) {\n"
    "\t\tconst struct cfg80211_chan_def *nw_cd = NULL;\n"
    "\t\tint nw_src = 0;\n"
    "\n"
    "\t\tif (arvif->ahvif && arvif->ahvif->chanctx.def.chan) {\n"
    "\t\t\tnw_cd = &arvif->ahvif->chanctx.def;\n"
    "\t\t\tnw_src = 1;\n"
    "\t\t} else if (ath12k_ar_to_hw(ar)->conf.chandef.chan) {\n"
    "\t\t\tnw_cd = &ath12k_ar_to_hw(ar)->conf.chandef;\n"
    "\t\t\tnw_src = 2;\n"
    "\t\t}\n"
    "\n"
    "\t\tif (nw_cd) {\n"
    "\t\t\tcmd->chanfreq = cpu_to_le32(nw_cd->chan->center_freq);\n"
    "\t\t\tath12k_info(ab, \"NWDIAG mgmtfreq set %u src %d\\n\",\n"
    "\t\t\t\t    (u32)nw_cd->chan->center_freq, nw_src);\n"
    "\t\t} else if (nw_vdev_freq) {\n"
    "\t\t\tcmd->chanfreq = cpu_to_le32(nw_vdev_freq);\n"
    "\t\t\tath12k_info(ab, \"NWDIAG mgmtfreq set %u src 3\\n\",\n"
    "\t\t\t\t    nw_vdev_freq);\n"
    "\t\t} else {\n"
    "\t\t\tath12k_info(ab, \"NWDIAG mgmtfreq none\\n\");\n"
    "\t\t}\n"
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
    raise SystemExit(f"r688: wmi.c not found under {dest}")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: mgmt-send-freq.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    path = wmi_path(Path(sys.argv[1]))
    text = path.read_text()
    if "nw_vdev_freq" in text and "NWDIAG mgmtfreq set %u src 3" in text:
        print(f"ok mgmt-send-freq: {path.name} already carries the r688 probe")
        return 0
    if MARK in text:
        raise SystemExit(
            "r688: an older mgmtfreq probe is already in wmi.c; unstage it first")
    if text.count(OLD) != 1:
        raise SystemExit(
            f"r688: anchor count={text.count(OLD)}, refusing to patch {path}")
    if text.count(NOLID) != 1:
        raise SystemExit("r688: cannot find the diag counter to anchor the declaration")
    text = text.replace(NOLID, NOLID + DECL, 1)
    path.write_text(text.replace(OLD, NEW, 1))

    # mac.c writes it, wmi.c defines it; the extern has to live in a header
    # both see, and core.h is already included by both.
    core = path.with_name("core.h")
    ctext = core.read_text()
    if "extern unsigned int nw_vdev_freq;" not in ctext:
        ctext = ctext.replace(
            "/* r688: defined in wmi.c, set by ath12k_mac_vdev_start_restart(). */\n",
            "", 1)
        ctext = ctext.replace(
            NOLID_CORE,
            "/* r688: defined in wmi.c, set by ath12k_mac_vdev_start_restart(). */\n"
            "extern unsigned int nw_vdev_freq;\n\n" + NOLID_CORE, 1)
        core.write_text(ctext)
    print("ok mgmt-send-freq: patched wmi.c (chanfreq from chanctx/hw/vdev_start)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

