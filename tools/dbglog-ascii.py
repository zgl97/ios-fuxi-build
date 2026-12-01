#!/usr/bin/env python3
# r673: print the text the firmware sends on WMI_DEBUG_MESG_EVENTID (0x1d003)
# and WMI_DEBUG_PRINT_EVENTID (0x1d005), which ath12k has no handler for.
#
# Why this exists
# ---------------
# dbglog-cfg.py sends the WMI_DBGLOG_CFG the driver never sent; this is the
# other half -- if the firmware answers on 0x1d003/0x1d005, those events reach
# ath12k_wmi_op_rx() and fall through the switch at wmi.c:9935 unhandled, so
# their content is invisible.  r654/r655 looked for ASCII inside 0x1d011
# records and found none, which is expected: 0x1d011 is the binary diag stream,
# the human-readable log rides on these two IDs.
#
# The payload is not a clean C string: WOW-style debug print events start with
# a header before the text, and firmware format strings can carry binary args.
# So instead of decoding the header, every printable run of four characters or
# more is printed with its offset -- that is what makes a "%s" visible without
# knowing the layout.
#
# Output (bounded: 64 events, 12 runs each):
#   NWDIAG dba n <n> id 0x<id> len <bytes>
#   NWDIAG dba n <n> off <o> "<text>"
import sys
from pathlib import Path

MARK = "NWDIAG dba n"

ANCHOR = "\tid = le32_get_bits(cmd_hdr->cmd_id, WMI_CMD_HDR_CMD_ID);\n"

PROBE = """\t{
\t\t/* r673: text debug events, printed without decoding their header. */
\t\tstatic unsigned int nw_dba_n;

\t\tif ((id == 0x1d003 || id == 0x1d005) && nw_dba_n < 64) {
\t\t\tunsigned int nw_dl = skb->len > sizeof(struct wmi_cmd_hdr) ?
\t\t\t\tskb->len - sizeof(struct wmi_cmd_hdr) : 0;
\t\t\tconst u8 *nw_dp = skb->data + sizeof(struct wmi_cmd_hdr);
\t\t\tunsigned int nw_i = 0, nw_runs = 0;

\t\t\tnw_dba_n++;
\t\t\tath12k_info(ab, "NWDIAG dba n %u id 0x%x len %u\\n",
\t\t\t\t    nw_dba_n, id, nw_dl);
\t\t\twhile (nw_i < nw_dl && nw_runs < 12) {
\t\t\t\tunsigned int nw_s = nw_i, nw_e;

\t\t\t\twhile (nw_i < nw_dl &&
\t\t\t\t       (nw_dp[nw_i] >= 0x20 && nw_dp[nw_i] < 0x7f))
\t\t\t\t\tnw_i++;
\t\t\t\tnw_e = nw_i;
\t\t\t\tif (nw_e - nw_s >= 4) {
\t\t\t\t\tchar nw_txt[96];
\t\t\t\t\tunsigned int nw_c = nw_e - nw_s;

\t\t\t\t\tif (nw_c > sizeof(nw_txt) - 1)
\t\t\t\t\t\tnw_c = sizeof(nw_txt) - 1;
\t\t\t\t\tmemcpy(nw_txt, nw_dp + nw_s, nw_c);
\t\t\t\t\tnw_txt[nw_c] = '\\0';
\t\t\t\t\tath12k_info(ab,
\t\t\t\t\t\t    "NWDIAG dba n %u off %u \\"%s\\"\\n",
\t\t\t\t\t\t    nw_dba_n, nw_s, nw_txt);
\t\t\t\t\tnw_runs++;
\t\t\t\t} else {
\t\t\t\t\tnw_i = nw_s + 1;
\t\t\t\t}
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
        raise SystemExit(f"FAIL {path}: cmd_id read found {count} times")
    text = text.replace(ANCHOR, ANCHOR + PROBE, 1)
    print(f"ok {path} text debug events printed as printable runs")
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
