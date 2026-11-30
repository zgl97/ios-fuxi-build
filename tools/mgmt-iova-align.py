#!/usr/bin/env python3
"""r652: map the WMI management payload on a 128-byte aligned IOVA.

Upstream carries a WCN7850 hardware workaround (commit 38055789d15, "wifi:
ath12k: use 128 bytes aligned iova in transmit path for WCN7850"): the PCIe TLP
maximum payload size is 128 bytes, and this die does not split a packet whose
IOVA is unaligned the way the spec expects, which shows up as "packet
send/receive failure, WMI command send timeout".  The requirement is advertised
as hw_params->iova_mask (wifi7/hw.c:500, wcn7850 hw2.0) and the DP path honours
it in ath12k_dp_tx_align_payload() (dp_tx.c:149).

ath12k_mac_mgmt_tx_wmi() does not: it pads skb->data to a 4-byte boundary at
most and then calls dma_map_single() directly.  Our two authentication frames
came out at IOVA 0xa63140a4 / 0xa63580a4 -- 0x24 into a 128-byte slot -- and the
firmware never reported a completion for either, while the same frame on the DP
path was acked.  This patch moves the payload to an aligned offset inside the
existing buffer (no reallocation, so skb ownership is untouched) and prints the
offset before and after, right before the DMA mapping.
"""

import sys
from pathlib import Path

MARK = "NWDIAG iova"

MAC_PATH = "mac.c"
MAP_LINE = "\tpaddr = dma_map_single(ab->dev, skb->data, skb->len, DMA_TO_DEVICE);\n"

BLOCK = (
    "\t/* WCN7850 requires the transmit payload to sit on a 128-byte aligned\n"
    "\t * IOVA; the DP path re-aligns it, this WMI path did not.\n"
    "\t */\n"
    "\t{\n"
    "\t\tstatic unsigned int dbg_iova_n;\n"
    "\t\tu32 dbg_mask = ab->hw_params->iova_mask;\n"
    "\t\tunsigned long dbg_off = (unsigned long)skb->data & dbg_mask;\n"
    "\t\tunsigned int dbg_hr = skb_headroom(skb);\n"
    "\t\tint dbg_moved = -1;\n"
    "\n"
    "\t\tif (!dbg_mask || !dbg_off) {\n"
    "\t\t\tdbg_moved = 0;\n"
    "\t\t} else if (dbg_hr >= dbg_off) {\n"
    "\t\t\tmemmove(skb->data - dbg_off, skb->data, skb->len);\n"
    "\t\t\tskb->data -= dbg_off;\n"
    "\t\t\tdbg_moved = (int)dbg_off;\n"
    "\t\t} else {\n"
    "\t\t\tdbg_moved = -2;\n"
    "\t\t}\n"
    "\t\tath12k_info(ab, \"NWDIAG iova n %u mask 0x%x off %lu hr %u moved %d now %lu\\n\",\n"
    "\t\t\t    ++dbg_iova_n, dbg_mask, dbg_off, dbg_hr, dbg_moved,\n"
    "\t\t\t    (unsigned long)skb->data & dbg_mask);\n"
    "\t}\n"
)


def ath12k_dir(dest: Path) -> Path:
    for cand in (
        dest,
        dest / "ath12k",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k",
        dest / "drivers/net/wireless/ath/ath12k",
    ):
        if (cand / "mac.c").is_file():
            return cand
    raise SystemExit(f"r652: ath12k sources not found under {dest}")


def patch_file(path: Path, anchor: str, before: str, marker: str, label: str) -> bool:
    text = path.read_text()
    if marker in text:
        print(f"ok mgmt-iova-align: {path.name} already carries the probe")
        return False
    if text.count(anchor) != 1:
        raise SystemExit(
            f"r652: {path.name} anchor count={text.count(anchor)}, refusing")
    text = text.replace(anchor, before + anchor, 1)
    path.write_text(text)
    return True


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: mgmt-iova-align.py <ath12k tree or dest>", file=sys.stderr)
        return 2
    root = ath12k_dir(Path(sys.argv[1]))
    mac = root / MAC_PATH
    changed = patch_file(mac, MAP_LINE, BLOCK, MARK, "mgmt DMA map")
    if changed:
        print(f"ok mgmt-iova-align: patched ath12k/{MAC_PATH} (128-byte aligned mgmt TX IOVA)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
