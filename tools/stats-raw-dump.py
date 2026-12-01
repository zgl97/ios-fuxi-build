#!/usr/bin/env python3
# r671: dump the raw payload of WMI_UPDATE_STATS_EVENTID before it is parsed.
#
# mgmt-tx-liveness-diag.py already fires one WMI_REQUEST_PDEV_STAT right after
# the management frame is queued and prints the event's pdev_id, so the event
# does arrive -- the firmware is alive.  r633/r634 asked the same event for the
# MAC counters and printed a block that decoded as all zeros (rx 0 tx 0 fcs 0
# nobcn 0 phy 0), which was read as "the firmware has no counters".  All zeros
# is also what a struct mismatch looks like: the wifi7 stats TLV layout is not
# the wifi6 one, and a wrong offset turns real counters into zero fields.
#
# So dump the payload as words, from the top of the skb, capped at six events.
# If the words are all zero the counters really are absent; if they are not,
# the values are on the wire and the parse is what lost them.
#
# Ten words per line, twelve events, the whole payload: what a 60-word counter\n# array looks like only shows up if the dump is not cut at word 60.  Nothing changes the
# request or the parse.
import sys
from pathlib import Path

# Anchor on the end of the declaration block, not on the function brace: the
# dump is a statement, and the kernel is built with -Wdeclaration-after-
# statement, so it must not land in front of `struct ath12k_fw_stats stats`.
ANCHOR = ("\tstruct ath12k *ar;\n"
          "\tint ret;\n"
          "\n"
          "\tINIT_LIST_HEAD(&stats.pdevs);\n")

PROBE = """\t{
\t\tstatic unsigned int nw_st_n;
\t\tconst __le32 *nw_stw = (const __le32 *)skb->data;
\t\tunsigned int nw_stl = skb->len >> 2;
\t\tunsigned int nw_i;

\t\tif (nw_st_n++ < 12) {
\t\t\tath12k_info(ab, "NWDIAG sts n %u len %u dwords %u\\n",
\t\t\t\t    nw_st_n, skb->len, nw_stl);
\t\t\tfor (nw_i = 0; nw_i < nw_stl && nw_i < 86; nw_i += 10)
\t\t\t\tath12k_info(ab,
\t\t\t\t\t    "NWDIAG sts %u %08x %08x %08x %08x %08x %08x %08x %08x %08x %08x\\n",
\t\t\t\t\t    nw_i,
\t\t\t\t\t    le32_to_cpu(nw_stw[nw_i]),
\t\t\t\t\t    nw_i + 1 < nw_stl ? le32_to_cpu(nw_stw[nw_i + 1]) : 0,
\t\t\t\t\t    nw_i + 2 < nw_stl ? le32_to_cpu(nw_stw[nw_i + 2]) : 0,
\t\t\t\t\t    nw_i + 3 < nw_stl ? le32_to_cpu(nw_stw[nw_i + 3]) : 0,
\t\t\t\t\t    nw_i + 4 < nw_stl ? le32_to_cpu(nw_stw[nw_i + 4]) : 0,
\t\t\t\t\t    nw_i + 5 < nw_stl ? le32_to_cpu(nw_stw[nw_i + 5]) : 0,
\t\t\t\t\t    nw_i + 6 < nw_stl ? le32_to_cpu(nw_stw[nw_i + 6]) : 0,
\t\t\t\t\t    nw_i + 7 < nw_stl ? le32_to_cpu(nw_stw[nw_i + 7]) : 0,
\t\t\t\t\t    nw_i + 8 < nw_stl ? le32_to_cpu(nw_stw[nw_i + 8]) : 0,
\t\t\t\t\t    nw_i + 9 < nw_stl ? le32_to_cpu(nw_stw[nw_i + 9]) : 0);
\t\t}
\t}
"""


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: stats-raw-dump.py <ath12kWifi-root>")
    wmi = (Path(sys.argv[1]) /
           "deps/linux/drivers/net/wireless/ath/ath12k/wmi.c")
    if not wmi.is_file():
        raise SystemExit(f"FAIL stats-raw-dump: no wmi.c under {sys.argv[1]}")

    src = wmi.read_text(encoding="utf-8", errors="surrogateescape")
    if "NWDIAG sts n" in src:
        print("stats-raw-dump: already instrumented")
        return 0
    count = src.count(ANCHOR)
    if count != 1:
        raise SystemExit(
            f"FAIL stats-raw-dump: ath12k_update_stats_event anchor count={count} (need 1)")
    wmi.write_text(src.replace(ANCHOR, ANCHOR + PROBE, 1), encoding="utf-8",
                   errors="surrogateescape")
    print("ok stats-raw-dump: patched ath12k/wmi.c (raw stats payload)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
