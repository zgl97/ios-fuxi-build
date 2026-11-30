#!/usr/bin/env python3
# r655: print the printable text inside every firmware diagnostics blob.
#
# r654 showed that WMI_DIAG_EVENTID (0x1d011) arrives as a ~1.4 KB binary
# container: the first four bytes are its length (0x5b8 = 1464 = 1468 - 4) and
# the rest is a packed record stream, mostly non-printable.  Our r654 dump only
# looked at the first 100 bytes, and it capped the number of events at 24 -- the
# boot burst alone used all 24, so anything the firmware said later (during the
# authentication attempts) was suppressed.
#
# This probe walks the whole payload, pulls out every printable run of four or
# more characters and prints up to eight per event, for the first 96 events.
# Binary containers will produce nothing; text will come out verbatim.

import sys
from pathlib import Path

MARK = "NWDIAG diag2"

ANCHOR = "\tid = le32_get_bits(cmd_hdr->cmd_id, WMI_CMD_HDR_CMD_ID);\n"

BLOCK = """\t{
\t\tstatic unsigned int nw_diag2_n;
\t\tif (id == 0x1d011 || id == 0x1d003 || id == 0x1d005) {
\t\t\tunsigned int nw_l = skb->len > sizeof(struct wmi_cmd_hdr) ?
\t\t\t\tskb->len - sizeof(struct wmi_cmd_hdr) : 0;
\t\t\tconst u8 *nw_p = skb->data + sizeof(struct wmi_cmd_hdr);
\t\t\tunsigned int nw_i, nw_s = 0, nw_runs = 0;
\t\t\tchar nw_buf[41];

\t\t\tnw_diag2_n++;
\t\t\tif (nw_diag2_n <= 96) {
\t\t\t\tfor (nw_i = 0; nw_i <= nw_l && nw_runs < 8; nw_i++) {
\t\t\t\t\tu8 nw_c = nw_i < nw_l ? nw_p[nw_i] : 0;

\t\t\t\t\tif (nw_c >= 0x20 && nw_c < 0x7f) {
\t\t\t\t\t\tif (nw_s < 40)
\t\t\t\t\t\t\tnw_buf[nw_s++] = (char)nw_c;
\t\t\t\t\t\tcontinue;
\t\t\t\t\t}
\t\t\t\t\tif (nw_s >= 4) {
\t\t\t\t\t\tnw_buf[nw_s] = '\\0';
\t\t\t\t\t\tath12k_info(ab, "NWDIAG diag2 n %u len %u r %s\\n",
\t\t\t\t\t\t\t    nw_diag2_n, nw_l, nw_buf);
\t\t\t\t\t\tnw_runs++;
\t\t\t\t\t}
\t\t\t\t\tnw_s = 0;
\t\t\t\t}
\t\t\t\tif (!nw_runs)
\t\t\t\t\tath12k_info(ab, "NWDIAG diag2 n %u len %u r none\\n",
\t\t\t\t\t\t    nw_diag2_n, nw_l);
\t\t\t} else if ((nw_diag2_n % 64) == 0) {
\t\t\t\tath12k_info(ab, "NWDIAG diag2 total %u\\n", nw_diag2_n);
\t\t\t}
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
    raise SystemExit(f"r655: cannot locate ath12k/ under {dest}")


def main() -> int:
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
        "/mnt/d/DeepSeek/scratch/xiaomi13/r575ci2")
    adir = ath12k_dir(dest)
    wmi = adir / "wmi.c"
    text = wmi.read_bytes().decode("utf-8", "surrogateescape")

    if MARK in text:
        print("ok diag-text-runs: already present (skipped)")
        return 0

    count = text.count(ANCHOR)
    if count != 1:
        print(f"FAIL diag-text-runs: anchor count={count} (need 1)", file=sys.stderr)
        return 1

    text = text.replace(ANCHOR, ANCHOR + BLOCK, 1)
    wmi.write_bytes(text.encode("utf-8", "surrogateescape"))
    print("ok diag-text-runs: patched ath12k/wmi.c (printable runs of every diag blob)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
