#!/usr/bin/env python3
# r675/r676: make the chip transmit a probe request, so the access point on the
# other side can witness that our radio works.
#
# Why this exists
# ---------------
# Every round so far measured the transmit path from the inside: the driver
# counts three mgmt sends, the firmware never produces a completion.  The one
# thing never tested is whether this chip can transmit *anything* -- the L1
# stage log says "frames 0 scans 0", and the DP TX rings sit at head 0, so a
# broken transmit path is still on the table.
#
# A probe request answers that without a monitor card, because the witness is
# the access point, not our own radio: a probe request goes to the broadcast
# address, every AP on the channel answers with a probe response, and a probe
# response arriving in the RX log is cross-device proof that our frame left the
# antenna.  Auth and probe request then differ only in their management
# subtype, so the pair isolates the fault to the frame or to the AP's policy.
#
# The frame is injected through ath12k_mac_mgmt_tx(), the same queue auth uses,
# so the work item maps the buffer and fills the paddr the firmware DMAs from;
# nothing is re-implemented.
#
# r676 adds a second, mandatory trigger.  r675 keyed the probe on the first
# mgmt send, assuming the stack would authenticate; that boot never reached
# auth (zero "Trying to authenticate", zero WMI mgmt send), so the probe never
# fired and the round proved nothing.  ath12k_mac_vdev_start_restart() runs as
# soon as the vdev comes up, which happened in every single boot, so the probe
# is now armed there -- the mgmt-send site stays as a second chance.
#
# Output:
#   NWDIAG prq tx queue ret 0 len 26      (from ath12k_wmi_mgmt_send)
#   NWDIAG prq mac tx ret 0 len 26        (from ath12k_mac_vdev_start_restart)
import sys
from pathlib import Path

MARK = "NWDIAG prq tx queue"
MARK_MAC = "NWDIAG prq mac tx"

ANCHOR = "\tret = ath12k_wmi_cmd_send(wmi, skb, WMI_MGMT_TX_SEND_CMDID);\n"

VFUNC = "ath12k_mac_vdev_start_restart(struct ath12k_link_vif *arvif,"
VANCHOR = "\tret = ath12k_mac_vdev_setup_sync(ar);\n"

FRAME = """\t\t\tnw_prq = dev_alloc_skb(64);
\t\t\tif (!nw_prq) {
\t\t\t\tath12k_warn(ab, "NWDIAG prq alloc failed\\n");
\t\t\t} else {
\t\t\t\tnw_mg = skb_put(nw_prq, 24 + 2);
\t\t\t\tmemset(nw_mg, 0, 24 + 2);
\t\t\t\tnw_mg->frame_control =
\t\t\t\t\tcpu_to_le16(IEEE80211_FTYPE_MGMT |
\t\t\t\t\t\t    IEEE80211_STYPE_PROBE_REQ);
\t\t\t\teth_broadcast_addr(nw_mg->da);
\t\t\t\tether_addr_copy(nw_mg->sa, nw_vif->addr);
\t\t\t\teth_broadcast_addr(nw_mg->bssid);
\t\t\t\tnw_ie = (u8 *)nw_mg + 24;
\t\t\t\tnw_ie[0] = WLAN_EID_SSID;
\t\t\t\tnw_ie[1] = 0;

\t\t\t\tnw_pi = IEEE80211_SKB_CB(nw_prq);
\t\t\t\tnw_pi->band = NL80211_BAND_2GHZ;
\t\t\t\tnw_pc = ATH12K_SKB_CB(nw_prq);
\t\t\t\tnw_pc->vif = nw_vif;
\t\t\t\tnw_pc->link_id = nw_link_id;

\t\t\t\tnw_pr = ath12k_mac_mgmt_tx(ar, nw_prq, false);
\t\t\t\tath12k_info(ab, "@M@ ret %d len %u\\n",
\t\t\t\t\t    nw_pr, nw_prq->len);
\t\t\t}
"""

PROBE = """\t{
\t\t/* r675: one wildcard probe request, sent through the mgmt queue so the
\t\t * access point can witness the transmit path.  Second chance: keyed on
\t\t * the first mgmt send (the auth frame), because the vdev is up by then.
\t\t */
\t\tstatic unsigned int nw_prq_once;

\t\tif (!nw_prq_once) {
\t\t\tstruct sk_buff *nw_prq;
\t\t\tstruct ieee80211_mgmt *nw_mg;
\t\t\tstruct ieee80211_tx_info *nw_pi;
\t\t\tstruct ath12k_skb_cb *nw_pc;
\t\t\tstruct ieee80211_vif *nw_vif = vif;
\t\t\tint nw_link_id = arvif->link_id;
\t\t\tu8 *nw_ie;
\t\t\tint nw_pr;

\t\t\tnw_prq_once = 1;
""" + FRAME.replace("@M@", "NWDIAG prq tx queue") + """\t\t}
\t}
"""

PROBE_MAC = """\t{
\t\t/* r676: same wildcard probe request, armed where the vdev finishes
\t\t * coming up.  r675 keyed this on the first mgmt send and that boot
\t\t * never authenticated, so nothing was transmitted and the round
\t\t * answered nothing; vdev start happens in every boot.
\t\t */
\t\tstatic unsigned int nw_prq_mac_once;

\t\tif (!nw_prq_mac_once && !ret) {
\t\t\tstruct sk_buff *nw_prq;
\t\t\tstruct ieee80211_mgmt *nw_mg;
\t\t\tstruct ieee80211_tx_info *nw_pi;
\t\t\tstruct ath12k_skb_cb *nw_pc;
\t\t\tstruct ieee80211_vif *nw_vif = ahvif->vif;
\t\t\tint nw_link_id = arvif->link_id;
\t\t\tu8 *nw_ie;
\t\t\tint nw_pr;

\t\t\tnw_prq_mac_once = 1;
""" + FRAME.replace("@M@", "NWDIAG prq mac tx") + """\t\t}
\t}
"""


def src_path(root: Path, name: str) -> Path:
    direct = root / name
    if direct.exists():
        return direct
    return root / "deps/linux/drivers/net/wireless/ath/ath12k" / name


def main() -> None:
    root = Path(sys.argv[1])

    wmi = src_path(root, "wmi.c")
    text = wmi.read_text()
    if MARK not in text:
        n = text.count(ANCHOR)
        if n != 1:
            raise SystemExit(f"FAIL wmi.c mgmt send: anchor count {n}")
        wmi.write_text(text.replace(ANCHOR, PROBE + ANCHOR, 1))
        print("probe-req-inject: patched wmi.c")
    else:
        print("probe-req-inject: wmi.c already patched")

    mac = src_path(root, "mac.c")
    body = mac.read_text()
    if MARK_MAC in body:
        print("probe-req-inject: mac.c already patched")
        return
    head = body.find(VFUNC)
    if head < 0:
        raise SystemExit("FAIL mac.c: vdev_start_restart signature not found")
    at = body.find(VANCHOR, head)
    if at < 0:
        raise SystemExit("FAIL mac.c: vdev setup_sync anchor not found")
    end = at + len(VANCHOR)
    mac.write_text(body[:end] + PROBE_MAC + body[end:])
    print("probe-req-inject: patched mac.c")


if __name__ == "__main__":
    main()
