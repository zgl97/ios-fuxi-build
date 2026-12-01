#!/usr/bin/env python3
# r673: walk the firmware statistics event as a TLV chain and print tag/length.
#
# Why this exists
# ---------------
# r634 concluded "the firmware has no counters" from an all-zero parse, and
# r671's raw dump proved that wrong: 96 of 360 printed dwords are non-zero.
# The reason the driver's own puller finds nothing is visible once the payload
# is read as what it is -- a TLV chain.  The first stats event of r672 is 344
# bytes and starts:
#
#   0x0046003c  tag 0x46 len 60    (WMI_TLV_TAG = GENMASK(31,16), wmi.h:80)
#   ...
#   0x001100f0  tag 0x11 len 240   WMI_TAG_ARRAY_UINT32, 60 u32 values
#
# The driver's ath12k_wmi_pull_fw_stats() looks for fixed tag names on a flat
# layout, so it walks off the wrong offsets and reads zeros.  Printing the real
# chain costs nothing, runs on the same bytes, and tells us which tags the
# firmware actually sends -- that is what a later round needs before it can
# decode a single counter.
#
# Output:
#   NWDIAG stl n <n> len <bytes>                 one line per event (6 events)
#   NWDIAG stl t off <o> tag <tag> len <bytes>   one line per TLV
#
# r674: the wmi_cmd_hdr is already pulled by the time this function runs, so the
# chain starts at skb->data + 0 -- r673 started at sizeof(struct wmi_cmd_hdr)
# and walked into the middle of the first TLV.  Offset is relative to the chain
# start, which lines up with the raw dump from stats-raw-dump.py.
import sys
from pathlib import Path

MARK = "NWDIAG stl t off"

ANCHOR = (
    "\tstruct ath12k *ar;\n"
    "\tint ret;\n"
    "\n"
    "\tINIT_LIST_HEAD(&stats.pdevs);\n"
)

PROBE = """\t{
\t\t/* r673: the stats payload is a TLV chain, not a flat struct. */
\t\tstatic unsigned int nw_stl_n;

\t\tif (nw_stl_n < 6 &&
\t\t    skb->len > 8) {
\t\t\tunsigned int nw_off = 0;
\t\t\tunsigned int nw_left = skb->len;

\t\t\tnw_stl_n++;
\t\t\tath12k_info(ab, "NWDIAG stl n %u len %u\\n", nw_stl_n, nw_left);
\t\t\twhile (nw_left >= 4) {
\t\t\t\t__le32 nw_hh;
\t\t\t\tu32 nw_h;

\t\t\t\tmemcpy(&nw_hh, skb->data + nw_off, sizeof(nw_hh));
\t\t\t\tnw_h = le32_to_cpu(nw_hh);
\t\t\t\tu32 nw_tag = FIELD_GET(WMI_TLV_TAG, nw_h);
\t\t\t\tu32 nw_len = FIELD_GET(WMI_TLV_LEN, nw_h);

\t\t\t\tath12k_info(ab,
\t\t\t\t\t    "NWDIAG stl t off %u tag 0x%x len %u\\n",
\t\t\t\t\t    nw_off,
\t\t\t\t\t    nw_tag, nw_len);
\t\t\t\tif (!nw_len || nw_off + 4 + nw_len > skb->len)
\t\t\t\t\tbreak;
\t\t\t\tnw_off += 4 + nw_len;
\t\t\t\tnw_left = skb->len - nw_off;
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
        raise SystemExit(f"FAIL {path}: stats declaration block found {count} times")
    text = text.replace(ANCHOR, ANCHOR + PROBE, 1)
    print(f"ok {path} stats event walked as a TLV chain")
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
