#!/usr/bin/env python3
"""r688: remember the channel the vdev was started on, so mgmt send can use it.

r686 settled that neither ath12k_vif.chanctx nor hw->conf.chandef holds a
frequency at the moment we build WMI_MGMT_TX_SEND_CMDID.  The only place the
driver ever sees the channel is the ctx mac80211 hands to
ath12k_mac_vdev_start_restart(); after that call returns, it is gone.

This stashes it: a single file-scope u32 in wmi.c (declared by
mgmt-send-freq.py) gets the centre frequency every time a vdev starts, and the
fallback chain in ath12k_wmi_mgmt_send() reads it as the last resort.
"""

import sys
from pathlib import Path

MARK = "NWDIAG vdevstart freq"

FUNC = "ath12k_mac_vdev_start_restart(struct ath12k_link_vif *arvif,"
ANCHOR = "\tret = ath12k_mac_vdev_setup_sync(ar);\n"

NEW = (
    "\tif (ctx && ctx->def.chan) {\n"
    "\t\tnw_vdev_freq = ctx->def.chan->center_freq;\n"
    "\t\tath12k_info(ab, \"NWDIAG vdevstart freq %u\\n\", nw_vdev_freq);\n"
    "\t}\n"
    "\n"
    "\tret = ath12k_mac_vdev_setup_sync(ar);\n"
)


def mac_path(dest: Path) -> Path:
    for cand in (
        dest / "mac.c",
        dest / "ath12k" / "mac.c",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k/mac.c",
        dest / "drivers/net/wireless/ath/ath12k/mac.c",
    ):
        if cand.is_file():
            return cand
    raise SystemExit(f"r688: mac.c not found under {dest}")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: vdev-freq-stash.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    path = mac_path(Path(sys.argv[1]))
    text = path.read_text()
    if MARK in text:
        print(f"ok vdev-freq-stash: {path.name} already carries the probe")
        return 0
    if text.count(ANCHOR) < 1:
        raise SystemExit(f"r688: setup_sync anchor missing in {path}")
    # setup_sync appears four times in mac.c (restart, up, down, restart-link);
    # the one we want is inside ath12k_mac_vdev_start_restart(), whose ctx
    # argument is the only place a channel exists.
    head = text.index(FUNC)
    pos = text.index(ANCHOR, head)
    if pos - head > 6000:
        raise SystemExit("r688: setup_sync anchor is not inside vdev_start_restart")
    path.write_text(text[:pos] + NEW + text[pos + len(ANCHOR):])
    print("ok vdev-freq-stash: patched mac.c (vdev start channel remembered)")
    return 0


if __name__ == "__main__":
    sys.exit(main())


