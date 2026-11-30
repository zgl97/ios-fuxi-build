#!/usr/bin/env python3
"""r662: what transmit chain mask did the firmware end up with?

r659/r660/r661 proved the host side (descriptor bytes, IOVA, TCL hand-off, rail
policy) is not what stops the frame: the chip consumes the descriptor and never
returns the buffer or raises a completion.  One remaining host-visible input to
the firmware's TX engine is the chain mask: ath12k_mac_op_set_antenna() clamps
ar->cfg_tx_chainmask to ar->pdev->cap.tx_chain_mask and pushes
WMI_PDEV_PARAM_TX_CHAIN_MASK.  The cap comes from the firmware's own
SERVICE_READY_EXT mac_phy_caps (wmi.c tx_chain_mask_2g/5g).  A zero mask means
"no chain selected", which the firmware answers by dropping frames silently
while RX keeps working -- exactly the symptom.

This patch prints the pdev chain-mask parameters as they are sent (and their
return code), then dumps the host's chain-mask state right before the first WMI
management frame.
"""

import sys
from pathlib import Path

MARK_WMI = "NWDIAG pdev param"
MARK_MAC = "NWDIAG chain"

WMI_OLD = "\tret = ath12k_wmi_cmd_send(wmi, skb, WMI_PDEV_SET_PARAM_CMDID);\n"
WMI_NEW = (
    WMI_OLD +
    "\tif (param_id == WMI_PDEV_PARAM_TX_CHAIN_MASK ||\n"
    "\t    param_id == WMI_PDEV_PARAM_RX_CHAIN_MASK ||\n"
    "\t    param_id == WMI_PDEV_PARAM_TX_CHAIN_MASK_2G ||\n"
    "\t    param_id == WMI_PDEV_PARAM_RX_CHAIN_MASK_2G ||\n"
    "\t    param_id == WMI_PDEV_PARAM_TX_CHAIN_MASK_5G ||\n"
    "\t    param_id == WMI_PDEV_PARAM_RX_CHAIN_MASK_5G ||\n"
    "\t    param_id == WMI_PDEV_PARAM_TX_CHAIN_MASK_CCK ||\n"
    "\t    param_id == WMI_PDEV_PARAM_TX_CHAIN_MASK_1SS)\n"
    "\t\tath12k_info(ar->ab, \"NWDIAG pdev param id 0x%x val 0x%x pdev %u ret %d\\n\",\n"
    "\t\t\t    param_id, param_value, (unsigned int)pdev_id, ret);\n"
)

MAC_OLD = "\tret = ath12k_wmi_mgmt_send(arvif, buf_id, skb);\n"
MAC_NEW = (
    "\t{\n"
    "\t\tstatic unsigned int dbg_chain_n;\n"
    "\n"
    "\t\tdbg_chain_n++;\n"
    "\t\tif (dbg_chain_n <= 3)\n"
    "\t\t\tath12k_info(ab, \"NWDIAG chain n %u tx 0x%x rx 0x%x ptx 0x%x prx 0x%x ntx %u nrx %u shift %u bands 0x%x lim2g %u\\n\",\n"
    "\t\t\t\t    dbg_chain_n, (unsigned int)ar->cfg_tx_chainmask,\n"
    "\t\t\t\t    (unsigned int)ar->cfg_rx_chainmask,\n"
    "\t\t\t\t    ar->pdev->cap.tx_chain_mask, ar->pdev->cap.rx_chain_mask,\n"
    "\t\t\t\t    (unsigned int)ar->num_tx_chains, (unsigned int)ar->num_rx_chains,\n"
    "\t\t\t\t    ar->pdev->cap.tx_chain_mask_shift,\n"
    "\t\t\t\t    ar->pdev->cap.supported_bands, ar->txpower_limit_2g);\n"
    "\t}\n"
    "\n" + MAC_OLD
)


def ath12k_dir(dest: Path) -> Path:
    for cand in (
        dest,
        dest / "ath12k",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k",
        dest / "drivers/net/wireless/ath/ath12k",
    ):
        if (cand / "mac.c").is_file():
            return cand
    raise SystemExit(f"r662: ath12k sources not found under {dest}")


def patch_file(path: Path, mark: str, old: str, new: str) -> bool:
    text = path.read_text()
    if mark in text:
        print(f"ok chainmask-probe: {path.name} already carries {mark}")
        return False
    if text.count(old) != 1:
        raise SystemExit(
            f"r662: {path.name} anchor count={text.count(old)}, refusing")
    path.write_text(text.replace(old, new, 1))
    return True


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: chainmask-probe.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    root = ath12k_dir(Path(sys.argv[1]))
    changed = False
    changed |= patch_file(root / "wmi.c", MARK_WMI, WMI_OLD, WMI_NEW)
    changed |= patch_file(root / "mac.c", MARK_MAC, MAC_OLD, MAC_NEW)
    if changed:
        print("ok chainmask-probe: patched ath12k/{wmi.c,mac.c} (chain mask state)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
