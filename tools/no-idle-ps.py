#!/usr/bin/env python3
"""r666: keep the firmware out of IMPS.

Why this matters.  `ath12k_wifi7_hw_params[]` describes wcn7850 hw2.0 with
`.idle_ps = true` (wifi7/hw.c:467), so `ath12k_mac_start()` takes the
`if (ab->hw_params->idle_ps)` branch (mac.c:9657) and sends

    WMI_PDEV_PARAM_IDLE_PS_CONFIG = 1

which is what allows the firmware to enter IMPS (idle mode power save) whenever
the link looks quiet.  On a real Linux host the wake-up path is the PCIe link
plus the host's own PM-QoS votes; nothing here votes, and the board layer only
enables the clocks the PCIe window needs.  A firmware that is asleep still
answers the DTIM listen interval - which is why RX works - but it does not pull
frames out of TCL, does not complete WMI management transmits and never sends
WMI_SCAN_EVENT_COMPLETED.  That is exactly the three-way shape the r662-r665
logs show.

Send 0 instead of 1: the parameter is a plain enable flag, so 0 means "never
enter IMPS".  The call is kept (rather than deleted) so the firmware still
receives an explicit value instead of falling back to its own default.
"""
import pathlib
import sys

MARK = "NWDIAG idle ps off"

OLD = """	if (ab->hw_params->idle_ps) {
		ret = ath12k_wmi_pdev_set_param(ar, WMI_PDEV_PARAM_IDLE_PS_CONFIG,
						1, pdev->pdev_id);
		if (ret) {
			ath12k_err(ab, "failed to enable idle ps: %d\\n", ret);
			goto err;
		}
	}
"""

NEW = """	if (ab->hw_params->idle_ps) {
		ret = ath12k_wmi_pdev_set_param(ar, WMI_PDEV_PARAM_IDLE_PS_CONFIG,
						0, pdev->pdev_id);
		if (ret) {
			ath12k_err(ab, "failed to leave idle ps alone: %d\\n", ret);
			goto err;
		}
		ath12k_info(ab, "NWDIAG idle ps off pdev %u ret %d\\n",
			    (unsigned int)pdev->pdev_id, ret);
	}
"""


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: no-idle-ps.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    root = pathlib.Path(sys.argv[1])
    if not (root / "mac.c").is_file():
        for cand in (
            root / "ath12k",
            root / "deps/linux/drivers/net/wireless/ath/ath12k",
            root / "drivers/net/wireless/ath/ath12k",
        ):
            if (cand / "mac.c").is_file():
                root = cand
                break
        else:
            raise SystemExit("r666: ath12k sources not found under %s" % sys.argv[1])
    path = root / "mac.c"
    text = path.read_text()
    if MARK in text:
        print("ok no-idle-ps: mac.c already leaves idle ps alone")
        return 0
    if text.count(OLD) != 1:
        raise SystemExit(
            "r666: mac.c idle-ps anchor count=%d, refusing" % text.count(OLD))
    path.write_text(text.replace(OLD, NEW, 1))
    print("ok no-idle-ps: mac.c sends IDLE_PS_CONFIG 0 and logs the result")
    return 0


if __name__ == "__main__":
    sys.exit(main())
