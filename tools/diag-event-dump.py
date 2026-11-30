#!/usr/bin/env python3
# r654: dump the payload of the firmware diagnostics events.
#
# The firmware talks to us through WMI.  Besides the events the driver knows
# about there are three "tell me what you think" events in the MISC group:
#
#   0x1d011  WMI_DIAG_EVENTID          - firmware diagnostic blob
#   0x1d003  WMI_DEBUG_MESG_EVENTID    - firmware debug message (num_args + args)
#   0x1d005  WMI_DEBUG_PRINT_EVENTID   - firmware print buffer
#
# None of them is decoded by this port (ath12k_wmi_diag_event() only calls a
# tracepoint that does not exist here), so whatever the firmware wanted to tell
# us has been dropped on the floor.  We keep the first 32 bytes of every such
# payload and a printable rendering of the first 100 bytes.
#
# Everything is printed in short lines: wl_board_log() truncates at 180 chars.

import sys
from pathlib import Path

MARK = "NWDIAG diag"

ANCHOR = "\tid = le32_get_bits(cmd_hdr->cmd_id, WMI_CMD_HDR_CMD_ID);\n"

BLOCK = """\t{
\t\tstatic unsigned int nw_diag_n;
\t\tunsigned int nw_dl = skb->len > sizeof(struct wmi_cmd_hdr) ?
\t\t\tskb->len - sizeof(struct wmi_cmd_hdr) : 0;
\t\tconst u8 *nw_dp = skb->data + sizeof(struct wmi_cmd_hdr);
\t\tunsigned int nw_i;
\t\tchar nw_txt[101];

\t\tif ((id == 0x1d011 || id == 0x1d003 || id == 0x1d005) &&
\t\t    nw_diag_n++ < 24) {
\t\t\tath12k_info(ab, "NWDIAG diag id 0x%x len %u n %u\\n",
\t\t\t\t    id, nw_dl, nw_diag_n);
\t\t\tfor (nw_i = 0; nw_i + 7 < nw_dl && nw_i < 32; nw_i += 8)
\t\t\t\tath12k_info(ab,
\t\t\t\t\t    "NWDIAG diag b%u %02x %02x %02x %02x %02x %02x %02x %02x\\n",
\t\t\t\t\t    nw_i, nw_dp[nw_i], nw_dp[nw_i + 1],
\t\t\t\t\t    nw_dp[nw_i + 2], nw_dp[nw_i + 3],
\t\t\t\t\t    nw_dp[nw_i + 4], nw_dp[nw_i + 5],
\t\t\t\t\t    nw_dp[nw_i + 6], nw_dp[nw_i + 7]);
\t\t\tfor (nw_i = 0; nw_i < 100 && nw_i < nw_dl; nw_i++) {
\t\t\t\tu8 nw_c = nw_dp[nw_i];

\t\t\t\tnw_txt[nw_i] = (nw_c >= 0x20 && nw_c < 0x7f) ?
\t\t\t\t\t(char)nw_c : '.';
\t\t\t}
\t\t\tnw_txt[nw_i] = '\\0';
\t\t\tath12k_info(ab, "NWDIAG diag txt %s\\n", nw_txt);
\t\t}
\t}
"""


def ath12k_dir(dest: Path) -> Path:
    for cand in (dest,
                 dest / "ath12k",
                 dest / "deps/linux/drivers/net/wireless/ath/ath12k",
                 dest / "drivers/net/wireless/ath/ath12k"):
        if (cand / "wmi.c").is_file():
            return cand
    raise SystemExit(f"r654: cannot locate ath12k/ under {dest}")


def main() -> int:
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
        "/mnt/d/DeepSeek/scratch/xiaomi13/r575ci2")
    adir = ath12k_dir(dest)
    wmi = adir / "wmi.c"
    text = wmi.read_bytes().decode("utf-8", "surrogateescape")

    if MARK in text:
        print("ok diag-event-dump: already present (skipped)")
        return 0

    count = text.count(ANCHOR)
    if count != 1:
        print(f"FAIL diag-event-dump: anchor count={count} (need 1)", file=sys.stderr)
        return 1

    text = text.replace(ANCHOR, ANCHOR + BLOCK, 1)
    wmi.write_bytes(text.encode("utf-8", "surrogateescape"))
    print("ok diag-event-dump: patched ath12k/wmi.c (firmware diag payload)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
