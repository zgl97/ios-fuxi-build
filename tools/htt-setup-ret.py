#!/usr/bin/env python3
"""Print the return code of every HTT receive-setup step.

ath12k_dp_rx_htt_setup() aborts on the first error and only emits an
ath12k_warn() when it does, which this serial console loses.  r630 showed the
ring addresses we send are correct, so the open question is whether all of the
setup steps actually returned 0 -- if one of them fails, the firmware never
gets the last piece and the data path stays dead while the management path
(which uses the mac buffer ring) keeps working.

The probe prints one line per step and changes no control flow.
"""

import re
import sys
from pathlib import Path

MARK = "NWDIAG htt step"

CALL_RE = re.compile(
    r"(?P<indent>\t+)ret = ath12k_dp_tx_htt_srng_setup\((?P<args>[^;]*?)\);\n")
SEL_RE = re.compile(
    r"(?P<indent>\t+)ret = ab->hw_params->hw_ops->rxdma_ring_sel_config\(ab\);\n")

LABELS = {
    "HAL_RXDMA_BUF": ["refill", "mac_buf"],
    "HAL_RXDMA_DST": ["err_dst"],
    "HAL_RXDMA_MONITOR_STATUS": ["mon_status"],
    "HAL_RXDMA_MONITOR_BUF": ["mon_buf"],
}


def ath12k_dir(dest: Path) -> Path:
    for cand in (
        dest,
        dest / "ath12k",
        dest / "deps/linux/drivers/net/wireless/ath/ath12k",
        dest / "drivers/net/wireless/ath/ath12k",
    ):
        if (cand / "dp_rx.c").is_file():
            return cand
    raise SystemExit("htt-setup-ret: cannot find ath12k/dp_rx.c under %s" % dest)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: htt-setup-ret.py <ath12k dir or tree root>")
        return 2

    root = ath12k_dir(Path(sys.argv[1]))
    path = root / "dp_rx.c"
    text = path.read_bytes().decode()

    if MARK in text:
        print("skip htt-setup-ret: already patched")
        return 0

    start = text.find("int ath12k_dp_rx_htt_setup(struct ath12k_base *ab)")
    if start < 0:
        print("htt-setup-ret: ath12k_dp_rx_htt_setup not found, refusing")
        return 1
    end = text.find("\nint ath12k_dp_rx_alloc", start)
    if end < 0:
        print("htt-setup-ret: end of ath12k_dp_rx_htt_setup not found, refusing")
        return 1

    body = text[start:end]
    seen = {}

    def repl(m):
        args = m.group("args")
        kind = args.rsplit(",", 1)[-1].strip()
        names = LABELS.get(kind)
        if not names:
            return m.group(0)
        idx = seen.get(kind, 0)
        seen[kind] = idx + 1
        label = names[min(idx, len(names) - 1)]
        indent = m.group("indent")
        return (m.group(0) + indent +
                'ath12k_info(ab, "NWDIAG htt step %s ret %%d\\n", ret);\n' % label)

    body = CALL_RE.sub(repl, body)
    body = SEL_RE.sub(
        lambda m: m.group(0) + m.group("indent") +
        'ath12k_info(ab, "NWDIAG htt step ring_sel ret %d\\n", ret);\n',
        body)

    if MARK not in body:
        print("htt-setup-ret: no call sites matched, refusing")
        return 1

    text = text[:start] + body + text[end:]
    path.write_bytes(text.encode())
    n = body.count(MARK)
    print("ok htt-setup-ret: %d step(s) instrumented" % n)
    return 0 if n >= 5 else 1


if __name__ == "__main__":
    raise SystemExit(main())
