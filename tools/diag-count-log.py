#!/usr/bin/env python3
# r671: count every firmware diagnostic event, dump the first one in full, and
# stamp that count on the management transmit path.
#
# Why this exists
# ---------------
# The firmware is asked for its log in the QMI WLAN_INI request
# (ath12k_qmi_wlanfw_wlan_ini_send(): enable_fwlog_valid = true,
# enable_fwlog = 1), so it does produce WMI_DIAG_EVENTID (0x1d011) records.
# r654 read the first 32 bytes of 24 of them and r655 printed the printable
# runs of 96 -- and the boot burst alone used up both caps, which means every
# record the firmware wrote *later*, in particular while it was dropping our
# authentication frame, was never printed.  Both rounds also looked for ASCII,
# and the payload is a binary record stream.
#
# This probe changes the question from "what does the log say" to "does the
# firmware log anything at the moment it is handed the frame at all":
#
#   NWDIAG dg n <n> id <id> len <l> w0 <word0> w1 <word1>   one line per event
#   NWDIAG dgf ...                                          first payload, full
#   NWDIAG dgsend n <n> ...                                 counter at mgmt tx
#   NWDIAG dgtotal n <n>                                    uncapped running total
#   NWDIAG dgpost ...                                       first record after tx
#
# Any later NWDIAG dg line with n greater than the dgsend counter is a record
# the firmware wrote after it took the frame; zero such lines mean the transmit
# path never reaches a logging point, which is a different kind of answer.
#
# r671 measured it and the line cap got in the way: the per-event lines stopped
# at 400 while the send stamp already read 658/679/679, so "did anything arrive
# after the frame" could not be answered -- the cap, not the firmware, was the
# silence.  r672 therefore (a) raises the per-event cap to 1200, (b) prints the
# total every 256 events with no cap at all, and (c) marks the counter at hand-
# off (nw_dg_frame_n) and dumps the first record whose number is past it.  That
# record is the answer to the round's question, in the firmware's own bytes.
#
# Cost: one short line per event (capped), instead of eight dump lines, so the
# burst that r563 found can still stall the CE2 ring if this grows.  The cap and
# the heartbeat keep it in the same order of magnitude as r655.
#
# Runs last, after diag-text-runs.py: both anchor on the same cmd_id read.
import sys
from pathlib import Path

GLOBAL_MARK = "nw_dg_n"

GLOBAL_ANCHOR = ("int ath12k_wmi_mgmt_send(struct ath12k_link_vif *arvif, u32 buf_id,\n")
GLOBAL = (
    "/* r671: firmware diagnostic events seen so far; the management transmit\n"
    " * path prints this so a later record can be ordered against the frame.\n"
    " */\n"
    "unsigned int nw_dg_n;\n"
    "/* r672: nw_dg_n at the moment the last management frame was handed to the\n"
    " * firmware; a later diagnostic record with a bigger n was written after\n"
    " * it.  0 means no frame has been queued yet.\n"
    " */\n"
    "unsigned int nw_dg_frame_n;\n"
    "\n"
)

EV_ANCHOR = "\tid = le32_get_bits(cmd_hdr->cmd_id, WMI_CMD_HDR_CMD_ID);\n"

EV_PROBE = """\t{
\t\tstatic unsigned int nw_dg_dumped;
\t\tstatic unsigned int nw_dg_post_dumped;
\t\tstatic unsigned int nw_dg_tick;
\t\tif (id == 0x1d011 || id == 0x1d003 || id == 0x1d005) {
\t\t\tunsigned int nw_dl = skb->len > sizeof(struct wmi_cmd_hdr) ?
\t\t\t\tskb->len - sizeof(struct wmi_cmd_hdr) : 0;
\t\t\tconst u8 *nw_dp = skb->data + sizeof(struct wmi_cmd_hdr);
\t\t\tunsigned int nw_i;

\t\t\tnw_dg_n++;
\t\t\tif (nw_dg_n <= 1200) {
\t\t\t\tu32 nw_w0 = 0, nw_w1 = 0;

\t\t\t\tif (nw_dl >= 4)
\t\t\t\t\tnw_w0 = nw_dp[0] | nw_dp[1] << 8 |
\t\t\t\t\t\tnw_dp[2] << 16 | (u32)nw_dp[3] << 24;
\t\t\t\tif (nw_dl >= 8)
\t\t\t\t\tnw_w1 = nw_dp[4] | nw_dp[5] << 8 |
\t\t\t\t\t\tnw_dp[6] << 16 | (u32)nw_dp[7] << 24;
\t\t\t\tath12k_info(ab,
\t\t\t\t\t    "NWDIAG dg n %u id 0x%x len %u w0 %08x w1 %08x\\n",
\t\t\t\t\t    nw_dg_n, id, nw_dl, nw_w0, nw_w1);
\t\t\t}
\t\t\t/* The count past the line cap: r671 stopped printing at 400 and
\t\t\t * could say nothing about the moment after the frame.  This line
\t\t\t * is not capped, so the total keeps moving whatever the frame did.
\t\t\t */
\t\t\tif (nw_dg_n - nw_dg_tick >= 256) {
\t\t\t\tnw_dg_tick = nw_dg_n;
\t\t\t\tath12k_info(ab, "NWDIAG dgtotal n %u\\n", nw_dg_n);
\t\t\t}
\t\t\tif (!nw_dg_dumped && nw_dl >= 16) {
\t\t\t\tnw_dg_dumped = 1;
\t\t\t\tath12k_info(ab, "NWDIAG dgf n %u len %u\\n",
\t\t\t\t\t    nw_dg_n, nw_dl);
\t\t\t\tfor (nw_i = 0; nw_i + 7 < nw_dl && nw_i < 512; nw_i += 8)
\t\t\t\t\tath12k_info(ab,
\t\t\t\t\t\t    "NWDIAG dgf %u %02x %02x %02x %02x %02x %02x %02x %02x\\n",
\t\t\t\t\t\t    nw_i, nw_dp[nw_i], nw_dp[nw_i + 1],
\t\t\t\t\t\t    nw_dp[nw_i + 2], nw_dp[nw_i + 3],
\t\t\t\t\t\t    nw_dp[nw_i + 4], nw_dp[nw_i + 5],
\t\t\t\t\t\t    nw_dp[nw_i + 6], nw_dp[nw_i + 7]);
\t\t\t}
\t\t\t/* r672: the record written right after the management frame was
\t\t\t * handed over -- the one line the whole round is for.
\t\t\t */
\t\t\tif (nw_dg_frame_n && nw_dg_n > nw_dg_frame_n &&
\t\t\t    !nw_dg_post_dumped && nw_dl >= 16) {
\t\t\t\tnw_dg_post_dumped = 1;
\t\t\t\tath12k_info(ab, "NWDIAG dgpost n %u len %u frame_n %u\\n",
\t\t\t\t\t    nw_dg_n, nw_dl, nw_dg_frame_n);
\t\t\t\tfor (nw_i = 0; nw_i + 7 < nw_dl && nw_i < 512; nw_i += 8)
\t\t\t\t\tath12k_info(ab,
\t\t\t\t\t\t    "NWDIAG dgpost %u %02x %02x %02x %02x %02x %02x %02x %02x\\n",
\t\t\t\t\t\t    nw_i, nw_dp[nw_i], nw_dp[nw_i + 1],
\t\t\t\t\t\t    nw_dp[nw_i + 2], nw_dp[nw_i + 3],
\t\t\t\t\t\t    nw_dp[nw_i + 4], nw_dp[nw_i + 5],
\t\t\t\t\t\t    nw_dp[nw_i + 6], nw_dp[nw_i + 7]);
\t\t\t}
\t\t}
\t}
"""

SEND_ANCHOR = "\tret = ath12k_wmi_cmd_send(wmi, skb, WMI_MGMT_TX_SEND_CMDID);\n"

SEND_PROBE = """\tnw_dg_frame_n = nw_dg_n;
\tath12k_info(ab, "NWDIAG dgsend n %u vdev %u desc %u freq %u len %u\\n",
\t\t    nw_dg_n, vdev_id, buf_id, le32_to_cpu(cmd->chanfreq),
\t\t    frame->len);
"""


def patch(path: Path, anchor: str, probe: str, marker: str, label: str,
          append: bool = False) -> None:
    src = path.read_text(encoding="utf-8", errors="surrogateescape")
    if marker in src:
        print(f"diag-count-log: {label} already instrumented")
        return
    count = src.count(anchor)
    if count != 1:
        raise SystemExit(
            f"FAIL diag-count-log: {label} anchor count={count} (need 1)")
    joined = anchor + probe if append else probe + anchor
    path.write_text(src.replace(anchor, joined, 1), encoding="utf-8",
                    errors="surrogateescape")
    print(f"ok diag-count-log: patched {label}")


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: diag-count-log.py <ath12kWifi-root>")
    root = Path(sys.argv[1])
    wmi = root / "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c"
    if not wmi.is_file():
        raise SystemExit(f"FAIL diag-count-log: no wmi.c under {root}")

    src = wmi.read_text(encoding="utf-8", errors="surrogateescape")
    if GLOBAL_MARK not in src and src.count(GLOBAL_ANCHOR) != 1:
        raise SystemExit(
            "FAIL diag-count-log: ath12k_wmi_mgmt_send definition not unique")
    if GLOBAL_MARK not in src:
        wmi.write_text(src.replace(GLOBAL_ANCHOR, GLOBAL + GLOBAL_ANCHOR, 1),
                       encoding="utf-8", errors="surrogateescape")
        print("ok diag-count-log: added nw_dg_n")
    else:
        print("diag-count-log: nw_dg_n already present")

    # append=True: the probe reads `id`, which the anchor line assigns.  In
    # front of it the count would run on an uninitialised local and both the
    # id filter and the ordering against dgsend would be meaningless.
    patch(wmi, EV_ANCHOR, EV_PROBE, "NWDIAG dg n", "wmi.c diag counter",
          append=True)
    patch(wmi, SEND_ANCHOR, SEND_PROBE, "NWDIAG dgsend", "wmi.c mgmt send stamp")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
