#!/usr/bin/env python3
"""r686: give WMI_MGMT_TX_SEND_CMDID the channel the vdev was actually started on.

r685 proved the field is empty rather than wrong: every send printed
"NWDIAG mgmtfreq keep 0", i.e. ath12k_wmi_mgmt_get_freq() returned 0, and the
first fallback source -- ath12k_vif.chanctx, the copy the driver keeps for
exactly this -- was empty too, so the substitution never fired.  That tells us
mac80211 never assigned a channel context to this vif in the hybrid flow,
which is itself consistent with a vdev that firmware may not know how to
transmit on.

Two sources are tried now, most specific first, and the log line says which
one answered:
  1. arvif->ahvif->chanctx.def            (per-vif copy, empty in r685)
  2. ath12k_ar_to_hw(ar)->conf.chandef    (hw-level channel, set whenever
                                           mac80211 programmed a channel)
If neither has a channel the line is "NWDIAG mgmtfreq none", which is a
finding in itself: nothing in the driver knows a frequency at that moment.
"""

import sys
from pathlib import Path

MARK = "NWDIAG mgmtfreq"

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
    raise SystemExit(f"r686: wmi.c not found under {dest}")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: mgmt-send-freq.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    path = wmi_path(Path(sys.argv[1]))
    text = path.read_text()
    if "NWDIAG mgmtfreq none" in text:
        print(f"ok mgmt-send-freq: {path.name} already carries the r686 probe")
        return 0
    if MARK in text:
        raise SystemExit(
            "r686: an older mgmtfreq probe is already in wmi.c; unstage it first")
    if text.count(OLD) != 1:
        raise SystemExit(
            f"r686: anchor count={text.count(OLD)}, refusing to patch {path}")
    path.write_text(text.replace(OLD, NEW, 1))
    print("ok mgmt-send-freq: patched wmi.c (chanfreq from chanctx/hw conf)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
