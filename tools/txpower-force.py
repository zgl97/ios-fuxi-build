#!/usr/bin/env python3
"""r656: tell the firmware how much transmit power the vdev may use.

Every host-side knob has been checked and the authentication frame still never
reaches the radio: the descriptors are consumed by the firmware (r653), the WMI
management command is accepted with ret 0, and neither the AP nor the satellite
node ever logs a frame from 02:11:22:33:44:55.

One thing this port never does is hand the firmware a transmit power limit.  The
upstream path is ath12k_mac_txpower_recalc(), and r599 removed its only call site
because the WMI send it performs never returned at that time:

    L9182  NWDIAG bss_info begin changed 0x40000   <- BSS_CHANGED_TXPOWER
    (no `bss_info done`)

r599 kept the value and skipped the firmware call, so ar->txpower_limit_2g stays
at ar->max_tx_power -- which is itself copied from target_caps.hw_max_tx_power.
If the service-ready parsing of this port never filled that field, the firmware
is running the vdev at a zero limit, and a frame handed to it at zero power is
dropped silently: no completion event, no airtime, nothing in the AP log.

Print the numbers, then set the 2G limit once (40 = 20 dBm, the firmware counts
two units per dBm) and keep the answer visible.
"""

import pathlib
import sys

MAC = "deps/linux/drivers/net/wireless/ath/ath12k/mac.c"
MARK = "NWDIAG txpower"

ANCHOR = "\tret = ath12k_wmi_mgmt_send(arvif, buf_id, skb);\n"

BLOCK = """	{
		static unsigned int dbg_pwr_n;

		if (!dbg_pwr_n++) {
			u32 dbg_pwr_cap = ab->target_caps.hw_max_tx_power;
			int dbg_pwr_ret;
			int dbg_pwr_idx = ar->pdev ? (int)ar->pdev->pdev_id : -1;

			ath12k_info(ab, "NWDIAG txpower caps %u max %u min %u lim2g %u pdev %d\\n",
				    dbg_pwr_cap, ar->max_tx_power,
				    ar->min_tx_power, ar->txpower_limit_2g,
				    dbg_pwr_idx);
			dbg_pwr_ret = ath12k_wmi_pdev_set_param(ar,
					WMI_PDEV_PARAM_TXPOWER_LIMIT2G,
					40, ar->pdev->pdev_id);
			ath12k_info(ab, "NWDIAG txpower force 2g 40 ret %d\\n",
				    dbg_pwr_ret);
			if (!dbg_pwr_ret)
				ar->txpower_limit_2g = 40;
		}
	}

"""


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: txpower-force.py <tree>")
    root = pathlib.Path(sys.argv[1])
    mac = None
    for cand in (root / MAC,
                 root / "drivers/net/wireless/ath/ath12k/mac.c",
                 root / "ath12k" / "mac.c",
                 root / "mac.c"):
        if cand.exists():
            mac = cand
            break
    if mac is None:
        raise SystemExit("txpower-force: mac.c not found under %s" % root)

    text = mac.read_text()
    if MARK in text:
        print("txpower-force: already patched")
        return 0

    count = text.count(ANCHOR)
    if count != 1:
        raise SystemExit("txpower-force: anchor count %d (expected 1)" % count)

    text = text.replace(ANCHOR, BLOCK + ANCHOR, 1)
    mac.write_text(text)
    print("txpower-force: patched ath12k/mac.c (2G txpower limit before mgmt tx)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
