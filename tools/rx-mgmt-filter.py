#!/usr/bin/env python3
# r684: let the operational RX rings accept every management subtype.
#
# Why this exists
# ---------------
# The rings we receive on are programmed with pkt_filter_flags0 = 0 and
# pkt_filter_flags1 = 0 (NWDIAG htt filter: ring 161/169, rx_filter 0xd),
# i.e. the driver never asked the firmware for probe requests, probe responses,
# authentication or association frames on that ring.  Every "no probe response
# came back" verdict so far therefore compared against a filter that could not
# have delivered one: the absence proved nothing about transmit.
#
# Widen the two management bitmaps to all-ones and the forced-probe scan becomes
# decisive: a probe response to our own broadcast probe means the transmit path
# works; only other stations' frames mean our transmit never reaches the air.
#
# Output: NWDIAG rxmgmt ring %u f0 0x%x f1 0x%x
import sys
from pathlib import Path

MARK = "NWDIAG rxmgmt"

SIG = "int ath12k_dp_tx_htt_rx_filter_setup(struct ath12k_base *ab, u32 ring_id,"

LAST_DECL = "\tint ret;\n"

BODY = """
\t/* r684: accept every management subtype on this ring, so a probe response
\t * cannot be filtered away before it reaches the log.
\t */
\ttlv_filter->pkt_filter_flags0 |= 0xffffffff;
\ttlv_filter->pkt_filter_flags1 |= 0xffffffff;
\tath12k_info(ab, "NWDIAG rxmgmt ring %u f0 0x%x f1 0x%x\\n",
\t\t    ring_id, tlv_filter->pkt_filter_flags0,
\t\t    tlv_filter->pkt_filter_flags1);
"""


def dp_htt_path(root: Path) -> Path:
    direct = root / "dp_htt.c"
    if direct.exists():
        return direct
    return root / "deps/linux/drivers/net/wireless/ath/ath12k/dp_htt.c"


def main() -> None:
    path = dp_htt_path(Path(sys.argv[1]))
    text = path.read_text(encoding="utf-8", errors="surrogateescape")
    if MARK in text:
        print("rx-mgmt-filter: already patched")
        return
    start = text.find(SIG)
    if start < 0:
        raise SystemExit("FAIL dp_htt.c: filter setup signature not found")
    end = text.find(LAST_DECL, start)
    if end < 0:
        raise SystemExit("FAIL dp_htt.c: no int ret after the signature")
    end += len(LAST_DECL)
    path.write_text(text[:end] + BODY + text[end:],
                    encoding="utf-8", errors="surrogateescape")
    print("rx-mgmt-filter: patched dp_htt.c")


if __name__ == "__main__":
    main()
