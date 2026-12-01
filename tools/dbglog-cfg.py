#!/usr/bin/env python3
# r673: ask the firmware to send its own log by actually sending
# WMI_DBGLOG_CFG_CMDID -- the command ath12k declares (wmi.h:585) and never sends.
#
# Why this exists
# ---------------
# The ring already carries WMI_DIAG_EVENTID (0x1d011) records -- up to 701 of
# them by the time we hand over the authentication frame (r672) -- but a diag
# record is a binary stream: first dword is a length-shaped value (it moves with
# the record length in r672's capture), the rest is opaque.  What the firmware
# thinks about our frame is in the *text* log, which rides on
# WMI_DEBUG_MESG_EVENTID (0x1d003) / WMI_DEBUG_PRINT_EVENTID (0x1d005), and
# ath12k has no handler and no sender for either.  ath11k has one:
# ath11k_wmi_fw_dbglog_cfg() (ath11k/wmi.c:9167) builds
# struct wmi_debug_log_config_cmd_fixed_param { tlv_header, dbg_log_param,
# value } followed by a WMI_TAG_ARRAY_UINT32 TLV holding the module bitmap.
#
# This probe does exactly that, once, from inside ath12k_wmi_pdev_set_param()
# (the earliest place a pdev wmi handle exists), with:
#   param 0x1 (LOG_LEVEL)          value 0x1   want errors/warnings at least
#   param 0x5 (MOD_ENABLE_BITMAP)  value 0x0   4 words of bitmap = 0xffffffff
# The bitmap is all ones on purpose: this round is "does the firmware say
# anything at all", narrowing comes after we know the channel works.  If it
# floods, the r671/r672 event caps keep the console bounded -- degrading to
# "too much output" is a useful failure, "no output" is the one we are testing
# for.
#
# The driver's own tlv helper subtracts the header (wmi.c:212:
# ath12k_wmi_tlv_cmd_hdr() -> ath12k_wmi_tlv_hdr(cmd, len - TLV_HDR_SIZE)), so
# WMI_TLV_LEN is the payload length, and values copied into a second TLV must
# use FIELD_PREP(WMI_TLV_LEN, <bytes>) directly, exactly as ath11k does.
import sys
from pathlib import Path

MARK = "NWDIAG dbglog send"

ANCHOR = (
    "\tstruct ath12k_wmi_pdev *wmi = ar->wmi;\n"
    "\tstruct wmi_pdev_set_param_cmd *cmd;\n"
    "\tstruct sk_buff *skb;\n"
    "\tint ret;\n"
    "\n"
)

PROBE = """\t{
\t\t/* r673: one-shot WMI_DBGLOG_CFG so the firmware emits its text log. */
\t\tstatic const u32 nw_dbglog_cfg[2][2] = { { 0x1, 0x1 }, { 0x5, 0x0 } };
\t\tstatic bool nw_dbglog_done;
\t\tunsigned int nw_k;

\t\tif (!nw_dbglog_done) {
\t\t\tnw_dbglog_done = true;
\t\t\tfor (nw_k = 0; nw_k < 2; nw_k++) {
\t\t\t\tstruct {
\t\t\t\t\t__le32 tlv_header;
\t\t\t\t\t__le32 dbg_log_param;
\t\t\t\t\t__le32 value;
\t\t\t\t} __packed *nw_dc;
\t\t\t\tstruct {
\t\t\t\t\t__le32 header;
\t\t\t\t\t__le32 bitmap[4];
\t\t\t\t} __packed *nw_dt;
\t\t\t\tstruct sk_buff *nw_skb;
\t\t\t\tint nw_ret;

\t\t\t\tnw_skb = ath12k_wmi_alloc_skb(wmi->wmi_ab,
\t\t\t\t\t\t\t      sizeof(*nw_dc) + sizeof(*nw_dt));
\t\t\t\tif (!nw_skb) {
\t\t\t\t\tath12k_info(ar->ab, "NWDIAG dbglog send %u skip nomem\\n",
\t\t\t\t\t\t    nw_k);
\t\t\t\t\tcontinue;
\t\t\t\t}
\t\t\t\tnw_dc = (void *)nw_skb->data;
\t\t\t\tnw_dc->tlv_header =
\t\t\t\t\tath12k_wmi_tlv_cmd_hdr(WMI_TAG_DEBUG_LOG_CONFIG_CMD,
\t\t\t\t\t\t\t       sizeof(*nw_dc));
\t\t\t\tnw_dc->dbg_log_param = cpu_to_le32(nw_dbglog_cfg[nw_k][0]);
\t\t\t\tnw_dc->value = cpu_to_le32(nw_dbglog_cfg[nw_k][1]);
\t\t\t\tnw_dt = (void *)(nw_skb->data + sizeof(*nw_dc));
\t\t\t\tnw_dt->header =
\t\t\t\t\tcpu_to_le32(FIELD_PREP(WMI_TLV_TAG,
\t\t\t\t\t\t\t       WMI_TAG_ARRAY_UINT32) |
\t\t\t\t\t\t    FIELD_PREP(WMI_TLV_LEN,
\t\t\t\t\t\t\t       sizeof(nw_dt->bitmap)));
\t\t\t\tnw_dt->bitmap[0] = cpu_to_le32(0xffffffff);
\t\t\t\tnw_dt->bitmap[1] = cpu_to_le32(0xffffffff);
\t\t\t\tnw_dt->bitmap[2] = cpu_to_le32(0xffffffff);
\t\t\t\tnw_dt->bitmap[3] = cpu_to_le32(0xffffffff);
\t\t\t\tnw_ret = ath12k_wmi_cmd_send(wmi, nw_skb,
\t\t\t\t\t\t\t     WMI_DBGLOG_CFG_CMDID);
\t\t\t\tath12k_info(ar->ab,
\t\t\t\t\t    "NWDIAG dbglog send %u param 0x%x value 0x%x ret %d\\n",
\t\t\t\t\t    nw_k, nw_dbglog_cfg[nw_k][0],
\t\t\t\t\t    nw_dbglog_cfg[nw_k][1], nw_ret);
\t\t\t\tif (nw_ret)
\t\t\t\t\tdev_kfree_skb(nw_skb);
\t\t\t}
\t\t}
\t}
"""


def patch(text: str, path: Path) -> str:
    if MARK in text:
        print(f"ok {path} already patched")
        return text
    count = text.count(ANCHOR)
    if count != 1:
        raise SystemExit(f"FAIL {path}: pdev_set_param head found {count} times")
    text = text.replace(ANCHOR, ANCHOR + PROBE, 1)
    print(f"ok {path} WMI_DBGLOG_CFG sent from ath12k_wmi_pdev_set_param()")
    return text


def wmi_path(root: Path) -> Path:
    """Stage order passes the pinned tree root; a manual run passes ath12k."""
    direct = root / "wmi.c"
    if direct.exists():
        return direct
    return root / "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c"


def main() -> None:
    tree = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    wmi = wmi_path(tree)
    if not wmi.exists():
        print(f"SKIP {wmi} not present")
        return
    text = wmi.read_text(encoding="utf-8", errors="replace")
    text = patch(text, wmi)
    wmi.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
