# WLAN W18: the CE/HTC stop becomes a knob, and a read-only BAR0 survey

## Findings

W15 ends on `FUXI WLAN: W15 wlan mode normal ok; stop before CE/HTC` because the
lane has no host-side CE programming at all: nothing in this tree has ever
established where ath12k's copy engines live in BAR0. The only CE numbers in
the tree are the shadow addresses handed to firmware in the CFG request
(`0x1b80000 + ce * 0x2000 + 0x400`), which are firmware-space, not host BAR0.
The six-source host CE table in the W15 fixture (src 0/3/4, dst 1/2) is likewise
a firmware-side map.

So the first change is not a write but a map. `fuxiwlance=1` lets the lane pass
the stop and walk BAR0 once at the 4 KiB granularity the window allocates:

```text
FUXI WLAN: W18 CE/HTC continue 1 (0 no survey, 1 read-only CE survey) valid 1
FUXI WLAN: W15 wlan mode normal ok; continue into CE/HTC
FUXI WLAN: W18 CE page +<offset> word <first non-blank word>
FUXI WLAN: W18 CE survey pages 512 live <L> blank <B> more <L-printed> faults <F>
```

The fixture fixes `pages 512`; the live/blank split and the printed page words
come from the device and are exactly what the survey exists to report.

Pages are classified as blank (`0` or `~0`), live, or faulted. Faults are
contained by `fw_safe_rd32()`, so a page outside the mapping is counted, not
fatal. The walk is bounded at 512 pages, never arms a DMA, never writes a
register, and never allocates.

Output semantics:

- `live` counts pages whose first word is neither `0` nor `~0`. The first word
  is the page base, not a register inside the page; a page can be live with its
  base word blank and registers above it set. `more` is how many live pages were
  not printed (the first 32 are printed).
- `faults` counts reads that faulted. Zero means BAR0's full 2 MiB window is
  readable, which matches the W15 window allocation (`{0x60400000, 0x200000, 0}`).
- With `fuxiwlance=0` or the argument absent, the historical line is unchanged:
  `FUXI WLAN: W15 wlan mode normal ok; stop before CE/HTC`.

## What this does not answer

The survey narrows the CE base. It does not prove which offsets are ring
registers, does not program a ring, and does not start HTC. A next change still
needs a CE register map — from the vendor driver or from reading more of a live
page — before any write is defensible.

## Fixture coverage

`tools/test-fuxi-wlan-w15.py` now runs both settings. `fuxiwlance=1` asserts the
`continue into CE/HTC` line, the `W18 CE survey pages 512` summary and the
unchanged 2 s observation window; `fuxiwlance=0` and the absent case assert the
historical stop line and that no survey line appears. `check_no_ce()` still
proves there is no allocation, no ring write and no memory free after INI — the
survey is read-only by construction.

`tools/test-fuxi-wlan-m6.py` and `tools/test-fuxi-wlan-m6o.py` both build a
slice of the driver that starts at the milestone-5 marker (line 726), after
`fw_access()`/`fw_safe_rd32()`. Both now supply a slice-local equivalent built
on `wl_prd()` and the shared `fw_faults` counter, and `m6.py` gained the
`WL_BAR0_END` define its slice needed.

## Files

- `xnu/fuxi-wlan/fuxi_wlan.c`: `wl18_ce` knob, `fuxiwlance` parse in
  `wl_probe_configure()`, `wl18_ce_survey()`, and the stop line split into
  continue/stop variants.
- `xnu/patches/0099-fuxi-wlan.patch`: refreshed by
  `tools/refresh-fuxi-wlan-patch.py`.
- `tools/test-fuxi-wlan-{w15,m6,m6o}.py`: coverage and slice-local
  `fw_safe_rd32`.
