#!/usr/bin/env python3
"""r657: ask the AP a question it has to answer in its own log.

Fifteen rounds of host-side probes agree: the firmware consumes the frame, the
WMI command returns 0, and neither the router nor the satellite node ever logs a
frame from 02:11:22:33:44:55.  Two explanations are left and they are not the
same bug:

  a) the frame never leaves the radio (TX dead), or
  b) the frame leaves the radio and the AP quietly ignores this particular
     station (stale entry, blackhole, address filter).

Make the second authentication attempt use a different source address.  If the
AP logs an authentication for the new address, the radio transmits and the
problem is about *this station*; if the AP logs nothing at all, the radio does
not transmit, whatever the address.

Only unicast authentication frames are touched, and only from the second
attempt on, so the real attempt keeps its normal identity.

r665: the experiment has answered what it could.  From here every attempt must
carry the station's real identity, otherwise a frame that now does reach the
datapath path is judged by an address the AP has never seen.  The injection is
therefore disabled; the code below is kept so the history stays readable.
"""

import pathlib
import sys

MAC = "deps/linux/drivers/net/wireless/ath/ath12k/mac.c"
MARK = "NWDIAG spoof"

ANCHOR = "\tskb_queue_tail(q, skb);\n"

BLOCK = """	{
		static unsigned int dbg_spoof_n;

		if (++dbg_spoof_n >= 2 && skb->len >= 24 &&
		    ((const u8 *)skb->data)[0] == 0xb0) {
			struct ieee80211_hdr *dbg_h = (struct ieee80211_hdr *)skb->data;

			dbg_h->addr2[0] = 0x02;
			dbg_h->addr2[1] = 0xaa;
			dbg_h->addr2[2] = 0xbb;
			dbg_h->addr2[3] = 0xcc;
			dbg_h->addr2[4] = 0xdd;
			dbg_h->addr2[5] = 0xee;
			ath12k_info(ar->ab,
				    "NWDIAG spoof n %u a1 %02x:%02x:%02x:%02x:%02x:%02x a2 %02x:%02x:%02x:%02x:%02x:%02x\\n",
				    dbg_spoof_n,
				    dbg_h->addr1[0], dbg_h->addr1[1], dbg_h->addr1[2],
				    dbg_h->addr1[3], dbg_h->addr1[4], dbg_h->addr1[5],
				    dbg_h->addr2[0], dbg_h->addr2[1], dbg_h->addr2[2],
				    dbg_h->addr2[3], dbg_h->addr2[4], dbg_h->addr2[5]);
		}
	}

"""

ENABLED = False


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: mgmt-spoof-mac.py <tree>")

    if not ENABLED:
        print("mgmt-spoof-mac: disabled, every attempt keeps the station address")
        return 0

    root = pathlib.Path(sys.argv[1])
    mac = None
    for cand in (root / MAC,
                 root / "drivers/net/wireless/ath/ath12k/mac.c",
                 root / "ath12k" / "mac.c",
                 root / "mac.c"):
        if cand.exists():
            mac = cand
            break
    if mac is None:
        raise SystemExit("mgmt-spoof-mac: mac.c not found under %s" % root)

    text = mac.read_text()
    if MARK in text:
        print("mgmt-spoof-mac: already patched")
        return 0

    count = text.count(ANCHOR)
    if count != 1:
        raise SystemExit("mgmt-spoof-mac: anchor count %d (expected 1)" % count)

    text = text.replace(ANCHOR, BLOCK + ANCHOR, 1)
    mac.write_text(text)
    print("mgmt-spoof-mac: patched ath12k/mac.c (second auth uses a test address)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
