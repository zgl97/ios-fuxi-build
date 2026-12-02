#!/usr/bin/env python3
# Print the TX context the TCL descriptor is built from, and the bank register
# the hardware will read.
#
# Why this exists
# ---------------
# r698/r699 showed that neither the vdev's is_up state nor the association AID
# gates management transmit: the firmware takes the WMI command, the TCL
# descriptor is consumed, and nothing comes back.  That leaves the TCL context
# itself: bank_id selects one of the TCL software-configured banks
# (HAL_TCL_SW_CONFIG_BANK_ADDR + 4 * bank_id, 0x00a4408c), and that bank carries
# the encapsulation, address-search and vdev-check bits the hardware uses to
# classify the frame.  A bank that was never written reads as zero, which means
# "no address search, no vdev check, encap type 0" - a frame the hardware has no
# way to route, dropped without a completion.
#
# The probe prints, for the first four frames, the bank id and its register,
# the TCL metadata word (pdev/vdev id live there), the encapsulation type and
# the address search flags.  cfg 0x0 on a bank the descriptor actually uses is
# the finding this looks for.
#
# Output: NWDIAG txbank n %d bank %u meta 0x%x encap %u flg 0x%x st %d vid %u cfg 0x%x
import sys
from pathlib import Path

MARK = "NWDIAG txbank n"

ANCHOR = '\tti.meta_data_flags = dp_link_vif->tcl_metadata;\n'

# hif_read32 lives in ../hif.h, which dp_tx.c does not pull in (dp_rx.c does).
INC_ANCHOR = '#include "../peer.h"\n'
INC_PATCH = '\t/* r702: ath12k_hif_read32() is declared here, not in core.h. */\n' \
            '#include "../hif.h"\n'

PATCH = '''\t/* r702: does the TCL bank the descriptor selects actually hold a config? */
\t{
\t\tstatic int nw_txbank_n;
\t\tif (nw_txbank_n < 4) {
\t\t\tnw_txbank_n++;
\t\t\tath12k_info(ab,
\t\t\t\t    "NWDIAG txbank n %d bank %u meta 0x%x encap %u flg 0x%x st %d vid %u cfg 0x%x\\n",
\t\t\t\t    nw_txbank_n, (u32)dp_link_vif->bank_id,
\t\t\t\t    (u32)dp_link_vif->tcl_metadata,
\t\t\t\t    (u32)dp_vif->tx_encap_type,
\t\t\t\t    (u32)dp_link_vif->hal_addr_search_flags,
\t\t\t\t    (int)dp_link_vif->search_type, (u32)arvif->vdev_id,
\t\t\t\t    ath12k_hif_read32(ab,
\t\t\t\t\t\t      0x00a4408cu + 4u * dp_link_vif->bank_id));
\t\t}
\t}
'''


def tx_path(root: Path) -> Path:
    direct = root / "dp_tx.c"
    if direct.exists():
        return direct
    return root / "deps/linux/drivers/net/wireless/ath/ath12k/wifi7/dp_tx.c"


def main() -> None:
    path = tx_path(Path(sys.argv[1]))
    text = path.read_text(encoding="utf-8", errors="surrogateescape")
    if MARK in text:
        print("tx-bank-log: already patched")
        return
    n = text.count(ANCHOR)
    if n != 1:
        raise SystemExit(f"FAIL dp_tx.c meta_data_flags: anchor count {n}")
    if 'hif.h' not in text:
        inc_n = text.count(INC_ANCHOR)
        if inc_n != 1:
            raise SystemExit(f"FAIL dp_tx.c peer.h include: anchor count {inc_n}")
        text = text.replace(INC_ANCHOR, INC_ANCHOR + INC_PATCH, 1)
    path.write_text(text.replace(ANCHOR, ANCHOR + PATCH, 1),
                    encoding="utf-8", errors="surrogateescape")
    print("tx-bank-log: patched wifi7/dp_tx.c")


if __name__ == "__main__":
    main()
