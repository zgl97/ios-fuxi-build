#!/usr/bin/env python3
# r674: send the firmware debug-log configuration a second time, after the vdev
# exists, with the vdev-scoped parameters r673 never tried.
#
# Why this exists
# ---------------
# r673 sent WMI_DBGLOG_CFG twice (LOG_LEVEL=1, MOD_ENABLE_BITMAP=all ones) from
# ath12k_wmi_pdev_set_param(): both returned 0, so the command builds and the
# firmware accepts it -- and the text channels stayed silent (NWDIAG dba n = 0
# over 12,792 lines).  Two things were never tested:
#
#   1. the vdev-scoped parameters, VDEV_ENABLE (0x2) and VDEV_ENABLE_BITMAP
#      (0x3).  ath11k's ath11k_wmi_fw_dbglog_cfg() carries the same fixed
#      parameter struct and relies on them for per-vdev logging.
#   2. the moment of sending.  pdev_set_param runs before any vdev exists;
#      a firmware that only keeps text logging for an enabled vdev would drop
#      a configuration applied that early.
#
# So this sends the full set (0x1, 0x2, 0x3, 0x5) from ath12k_wmi_mgmt_send(),
# which runs with the vdev up and the station associated, once per boot.
#
# Output:
#   NWDIAG dbglog tx param 0x1 ret 0      (one line per parameter)
import sys
from pathlib import Path

MARK = "NWDIAG dbglog tx param"

HELPER_ANCHOR = (
    "int ath12k_wmi_mgmt_send(struct ath12k_link_vif *arvif, u32 buf_id,\n"
)

HELPER = """/* r674: firmware debug-log config, re-sent once the vdev is up. */
struct nw_dbglog_fp {
\t__le32 tlv_header;
\t__le32 dbg_log_param;
\t__le32 value;
} __packed;

static int nw_dbglog_send(struct ath12k_wmi_pdev *wmi, u32 param, u32 value,
\t\t\t  const u32 *bitmap, unsigned int words)
{
\tstruct sk_buff *skb;
\tstruct nw_dbglog_fp *fp;
\tu32 len = sizeof(*fp);
\tint ret;

\tif (bitmap && words)
\t\tlen += TLV_HDR_SIZE + words * sizeof(u32);

\tskb = ath12k_wmi_alloc_skb(wmi->wmi_ab, len);
\tif (!skb)
\t\treturn -ENOMEM;

\tfp = (struct nw_dbglog_fp *)skb->data;
\tfp->tlv_header = ath12k_wmi_tlv_cmd_hdr(WMI_TAG_DEBUG_LOG_CONFIG_CMD,
\t\t\t\t\t\t sizeof(*fp));
\tfp->dbg_log_param = cpu_to_le32(param);
\tfp->value = cpu_to_le32(value);

\tif (bitmap && words) {
\t\tstruct wmi_tlv *tlv = (struct wmi_tlv *)(skb->data + sizeof(*fp));

\t\ttlv->header = ath12k_wmi_tlv_hdr(WMI_TAG_ARRAY_UINT32,
\t\t\t\t\t\t words * sizeof(u32));
\t\tmemcpy(tlv->value, bitmap, words * sizeof(u32));
\t}

\tret = ath12k_wmi_cmd_send(wmi, skb, WMI_DBGLOG_CFG_CMDID);
\tif (ret)
\t\tdev_kfree_skb(skb);

\treturn ret;
}

static void nw_dbglog_all(struct ath12k *ar, const char *where)
{
\tstatic const u32 nw_bm[4] = { ~0U, ~0U, ~0U, ~0U };
\tint ret;

\t/* 0x1 LOG_LEVEL: 3 = most verbose the firmware exposes. */
\tret = nw_dbglog_send(ar->wmi, 0x1, 3, NULL, 0);
\tath12k_info(ar->ab, "NWDIAG dbglog %s param 0x1 ret %d\\n", where, ret);
\t/* 0x2 VDEV_ENABLE for vdev 0. */
\tret = nw_dbglog_send(ar->wmi, 0x2, 0, NULL, 0);
\tath12k_info(ar->ab, "NWDIAG dbglog %s param 0x2 val 0 ret %d\\n", where, ret);
\t/* 0x3 VDEV_ENABLE_BITMAP, all modules on for the vdev. */
\tret = nw_dbglog_send(ar->wmi, 0x3, 0, nw_bm, 4);
\tath12k_info(ar->ab, "NWDIAG dbglog %s param 0x3 bitmap ret %d\\n", where, ret);
\t/* 0x5 MOD_ENABLE_BITMAP, all modules on. */
\tret = nw_dbglog_send(ar->wmi, 0x5, 0, nw_bm, 4);
\tath12k_info(ar->ab, "NWDIAG dbglog %s param 0x5 bitmap ret %d\\n", where, ret);
}

"""

CALL_ANCHOR = "\tret = ath12k_wmi_cmd_send(wmi, skb, WMI_MGMT_TX_SEND_CMDID);\n"

CALL = """\t{
\t\t/* r674: vdev exists now -- apply the vdev-scoped log parameters. */
\t\tstatic unsigned int nw_dbglog_tx_once;

\t\tif (!nw_dbglog_tx_once) {
\t\t\tnw_dbglog_tx_once = 1;
\t\t\tnw_dbglog_all(ar, "tx");
\t\t}
\t}
"""


def wmi_path(root: Path) -> Path:
    direct = root / "wmi.c"
    if direct.exists():
        return direct
    return root / "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c"


def patch(text: str, anchor: str, insert: str, what: str) -> str:
    if MARK in text:
        return text
    n = text.count(anchor)
    if n != 1:
        raise SystemExit(f"FAIL {what}: anchor count {n}")
    return text.replace(anchor, insert + anchor, 1)


def main() -> None:
    path = wmi_path(Path(sys.argv[1]))
    text = path.read_text()
    text = patch(text, HELPER_ANCHOR, HELPER, "wmi.c helper")
    text = patch(text, CALL_ANCHOR, CALL, "wmi.c mgmt_send call")
    path.write_text(text)
    print("dbglog-vdev: patched wmi.c")


if __name__ == "__main__":
    main()
