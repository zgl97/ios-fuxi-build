#!/usr/bin/env python3
"""r692: print TX-path state at every mgmt send and force one TX_CHAIN_MASK.

Hypothesis under test: firmware has zero transmit chains (or a stale chain
mask) for this pdev, so every WMI mgmt frame is dropped before it reaches the
PHY and no completion event is ever posted.  We therefore

  1. print num_tx_chains / cfg_tx_chainmask / cfg_rx_chainmask / vdev state at
     every ath12k_wmi_mgmt_send() call, and
  2. push WMI_PDEV_PARAM_TX_CHAIN_MASK with the advertised capability once,
     right after ath12k_mac_start() succeeded.

Markers:  NWDIAG txstate n <k> ...        NWDIAG txmask set 0x<mask> ret <r>
"""
import os
import sys

MARK_TX = "NWDIAG txstate n %u"
MARK_MASK = "NWDIAG txmask set 0x%x ret %d"

GLOBALS = "static unsigned int nw_txstate_n;\n"

ANCHOR_GLOBALS = "int ath12k_wmi_mgmt_send(struct ath12k_link_vif *arvif, u32 buf_id,\n"

ANCHOR_SEND = "\tret = ath12k_wmi_cmd_send(wmi, skb, WMI_MGMT_TX_SEND_CMDID);\n"
SEND_INSERT = (
    "\tath12k_info(ab, \"NWDIAG txstate n %u chains %u txmask 0x%x rxmask 0x%x vdev %u link %u up %u vif %u\\n\",\n"
    "\t\t    nw_txstate_n++, ar->num_tx_chains, ar->cfg_tx_chainmask,\n"
    "\t\t    ar->cfg_rx_chainmask, vdev_id, arvif->link_id, arvif->is_up,\n"
    "\t\t    (u32)vif->type);\n"
)

ANCHOR_MACSTART = "\t\tret = ath12k_mac_start(ar);\n"
# nw_txmask_sent lives in mac.c (the flag guards the one-shot push), so it must
# be declared at file scope there -- wmi.c only owns nw_txstate_n.
MAC_GLOBALS = "static unsigned int nw_txmask_sent;\n"
ANCHOR_MAC_GLOBALS = "static int ath12k_mac_start(struct ath12k *ar)\n"
MACSTART_INSERT = (
    "\t\tif (!ret && !nw_txmask_sent) {\n"
    "\t\t\tint nw_txmask_ret;\n"
    "\n"
    "\t\t\tnw_txmask_sent = 1;\n"
    "\t\t\tnw_txmask_ret = ath12k_wmi_pdev_set_param(ar,\n"
    "\t\t\t\t\t\tWMI_PDEV_PARAM_TX_CHAIN_MASK,\n"
    "\t\t\t\t\t\tar->pdev->cap.tx_chain_mask,\n"
    "\t\t\t\t\t\tar->pdev->pdev_id);\n"
    "\t\t\tath12k_info(ar->ab, \"NWDIAG txmask set 0x%x ret %d\\n\",\n"
    "\t\t\t\t    ar->pdev->cap.tx_chain_mask, nw_txmask_ret);\n"
    "\t\t}\n"
)


def wmi_path(root):
    a = os.path.join(root, "wmi.c")
    if os.path.exists(a):
        return a
    return os.path.join(root, "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c")


def mac_path(root):
    a = os.path.join(root, "mac.c")
    if os.path.exists(a):
        return a
    return os.path.join(root, "deps/linux/drivers/net/wireless/ath/ath12k/mac.c")


def patch(path, anchor, insert, marker, before=False):
    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.readlines()
    if any(marker in l for l in lines):
        print("ok %s already" % path)
        return 0
    want = anchor.rstrip("\n")
    hits = [i for i, l in enumerate(lines) if l.rstrip("\n") == want]
    if len(hits) != 1:
        raise SystemExit("FAIL %s anchor count=%d" % (path, len(hits)))
    i = hits[0]
    at = i if before else i + 1
    lines[at:at] = insert.splitlines(True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(lines)
    print("ok %s" % path)
    return 0


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: mgmt-tx-state.py <tree-root>")
    root = sys.argv[1]
    wmi = wmi_path(root)
    mac = mac_path(root)
    patch(wmi, ANCHOR_GLOBALS, GLOBALS, "nw_txstate_n", before=True)
    patch(wmi, ANCHOR_SEND, SEND_INSERT, MARK_TX, before=True)
    patch(mac, ANCHOR_MAC_GLOBALS, MAC_GLOBALS, "nw_txmask_sent", before=True)
    patch(mac, ANCHOR_MACSTART, MACSTART_INSERT, MARK_MASK, before=False)


if __name__ == "__main__":
    main()
