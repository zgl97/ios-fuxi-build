#!/usr/bin/env python3
# r676: print the scan request the driver hands to the firmware.
#
# Why this exists
# ---------------
# r675 finally ran a real scan: "NWDIAG scan ev type 1/8" on 2412/2417/2422,
# twelve beacons received on those channels, and not one probe response.  That
# looked like evidence about the transmit path, but it is not, because a
# passive scan sends no probe request at all -- and nothing in the log says
# which kind of scan the stack asked for.  n_probes is the field that answers
# it: zero means the firmware was told to listen only, so "no probe response"
# says nothing about our radio.  flags carry WMI_SCAN_FLAG_PASSIVE (0x1).
#
# Output:
#   NWDIAG scanstart passive 0 bcastprobe 1 nprobes 1 dwell_act 20 dwell_pas 110 nchan 3
import sys
from pathlib import Path

MARK = "NWDIAG scanstart passive"

ANCHOR = "\tcmd->n_probes = cpu_to_le32(arg->n_probes);\n"

PROBE = """\tath12k_info(ar->ab, "NWDIAG scanstart passive %u bcastprobe %u nprobes %u dwell_act %u dwell_pas %u nchan %u\\n",
\t\t    arg->scan_f_passive, arg->scan_f_bcast_probe, arg->n_probes,
\t\t    arg->dwell_time_active, arg->dwell_time_passive, arg->num_chan);
"""


def wmi_path(root: Path) -> Path:
    direct = root / "wmi.c"
    if direct.exists():
        return direct
    return root / "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c"


def main() -> None:
    path = wmi_path(Path(sys.argv[1]))
    text = path.read_text()
    if MARK in text:
        print("scan-start-log: already patched")
        return
    n = text.count(ANCHOR)
    if n != 1:
        raise SystemExit(f"FAIL wmi.c scan start: anchor count {n}")
    path.write_text(text.replace(ANCHOR, PROBE + ANCHOR, 1))
    print("scan-start-log: patched wmi.c")


if __name__ == "__main__":
    main()
