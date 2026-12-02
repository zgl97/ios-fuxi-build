#!/usr/bin/env python3
"""r689: dump the vdev/peer state the driver actually believes at send time.

r688 fixed the channel and changed nothing: the firmware still emits no
completion and no frame reaches the air, while the same handset on Android
puts probe requests out on the same radio.  So the question moved upstream —
does the driver think this vdev is up and does it have any peer?

Two probes, both read-only:
  NWDIAG macstart ret <n>       ath12k_mac_start() outcome
  NWDIAG macstate is_up <n> peers <n> vdevmap <hex>
                                state seen inside ath12k_mac_mgmt_tx_wmi()
"""

import sys
from pathlib import Path

MARK = "NWDIAG macstate"

PADDR = "\tskb_cb->paddr = paddr;\n"

STATE = (
    "\tskb_cb->paddr = paddr;\n"
    "\tath12k_info(ab, \"NWDIAG macstate is_up %u peers %u vdevmap %#llx vdev %u\\n\",\n"
    "\t\t    (unsigned int)arvif->is_up, (unsigned int)ar->num_peers,\n"
    "\t\t    (unsigned long long)ar->allocated_vdev_map,\n"
    "\t\t    (unsigned int)arvif->vdev_id);\n"
)

START_CALL = "\t\tret = ath12k_mac_start(ar);\n"
START_NEW = (
    "\t\tret = ath12k_mac_start(ar);\n"
    "\t\tath12k_info(ar->ab, \"NWDIAG macstart ret %d\\n\", ret);\n"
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
    raise SystemExit(f"r689: mac.c not found under {dest}")


def patch_start(text: str) -> str:
    """Make ath12k_mac_start()'s return value visible at the call site."""
    if "NWDIAG macstart" in text:
        return text
    if text.count(START_CALL) != 1:
        raise SystemExit(f"r689: mac_start call count={text.count(START_CALL)}")
    return text.replace(START_CALL, START_NEW, 1)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: mac-state-dump.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    path = mac_path(Path(sys.argv[1]))
    text = path.read_text()
    if MARK in text:
        print(f"ok mac-state-dump: {path.name} already carries the probe")
        return 0
    if text.count(PADDR) != 1:
        raise SystemExit(
            f"r689: paddr anchor count={text.count(PADDR)} in {path.name}")
    text = text.replace(PADDR, STATE, 1)
    text = patch_start(text)
    path.write_text(text)
    print("ok mac-state-dump: patched mac.c (macstart + macstate)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

