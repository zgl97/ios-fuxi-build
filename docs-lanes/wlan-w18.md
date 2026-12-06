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

## Measured on hardware (r774, `fuxiwlance=1`)

Boot r774 ran the survey once, after `W16 MODE reply variant 3 txn 28`, with no
allocation and no ring write:

```text
FUXI WLAN: W18 CE/HTC continue 1 (0 no survey, 1 read-only CE survey) valid 1
FUXI WLAN: W15 wlan mode normal ok; continue into CE/HTC
FUXI WLAN: W18 CE page +000000 word 0x100
FUXI WLAN: W18 CE page +0x8000 word 0x124c9
FUXI WLAN: W18 CE page +0x9000 word 0x12132d
FUXI WLAN: W18 CE page +0xb000 word 0x2e51d
FUXI WLAN: W18 CE page +0x88000 word 0x124c9
FUXI WLAN: W18 CE page +0x89000 word 0x12132d
FUXI WLAN: W18 CE page +0x8b000 word 0x2e51d
FUXI WLAN: W18 CE page +0x108000 word 0x124c9
FUXI WLAN: W18 CE page +0x109000 word 0x12132d
FUXI WLAN: W18 CE page +0x10b000 word 0x2e51d
FUXI WLAN: W18 CE page +0x188000 word 0x124c9
FUXI WLAN: W18 CE page +0x189000 word 0x12132d
FUXI WLAN: W18 CE page +0x18b000 word 0x2e51d
FUXI WLAN: W18 CE survey pages 512 live 13 blank 499 more 0 faults 0
```

Measured facts: the whole 2 MiB window reads without a fault, 13 pages are
non-blank, and the live pages form one page at `+0x0` plus four identical
blocks at `+0x8000 + k*0x80000` (k = 0..3), each live at `+0`, `+0x1000` and
`+0x3000` with the same three words. The W15 lane then finished normally
(`W15 complete; keep requested...`) and userland carried on.

Inference, not fact: four identically-shaped blocks spaced `0x80000` are
consistent with four per-copy-engine register windows, and the repeated words
look like per-window counters or pointers. This is a hypothesis from one
sample; it does not yet name a ring base, host index or tail pointer, and no
write has been attempted.

## Widening the lens: `fuxiwlance=2`

The single-word-per-page survey cannot tell which word inside a live page is a
ring base. `fuxiwlance=2` runs the same survey and then prints the first sixteen
words (0x40 bytes) of the MHI page and of every page classified live:

```text
FUXI WLAN: W18 CE/HTC continue 2 (0 no survey, 1 read-only survey, 2 survey plus sixteen-word dump) valid 1
FUXI WLAN: W18 dump +000000 [ 0] <word>
...
FUXI WLAN: W18 dump pages <P> words 16 faults <F>
```

`fuxiwlance=1` stays summary-only, `0` stays the historical stop. The
classification is untouched, so the r774 numbers stay comparable; only the
print widens. Reads still go through `fw_safe_rd32()`, a faulted word prints as
`0 faulted`, and the dump never writes, allocates or arms anything. The knob is a
value on the existing argument rather than a second boot-arg because the cmdline
is capped at 607 bytes and r774 already uses 606.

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

## Removing the base-word blind spot: `fuxiwlance=3`

The survey calls a page live when its *first* word is non-blank, so a page whose
base word is zero but whose body is alive stays invisible, and the r775 groups
already hint at bodies that differ while their base words agree. `fuxiwlance=3`
classifies every page over its whole first 0x40 bytes and prints one line per
live page:

```text
FUXI WLAN: W18 map +<offset> <w0> <w1> ... <w15>
FUXI WLAN: W18 map pages 512 live <L> blank <B> more <L-printed> faults <F>
```

Up to 128 pages are printed, the rest counted in `more`. Still read-only: no
write, no allocation, no ring, and every read stays fault contained.
## Naming the ring registers: `fuxiwlance=5`

`=3` widened the classification but still printed only the first 0x40 bytes of a
page, so a ring base register sitting deeper in a page stayed invisible. `=5`
stops guessing where to look: it walks the whole 2 MiB BAR0 four bytes at a time
and keeps every word that is eight-byte aligned and inside the DRAM window
`0x40000000..0xc0000000`:

```text
FUXI WLAN: W18 ptr +<offset> <word>
FUXI WLAN: W18 ptr scan words 524288 found <N> more <N-printed> faults <F>
```

A ring base register has to hold such a pointer, so this turns "which offset is
the ring base" into a short candidate list instead of a search. Only reads.

### r776 measurement (`=3`), the reason `=5` exists

Whole-page classification found 17 live pages instead of 13 — the extra four are
`+0x3000`, `+0x83000`, `+0x103000`, `+0x183000`. Per 0x80000 window the live
pages are `+0x3000`, `+0x8000`, `+0x9000`, `+0xb000`, and the four windows are
near-identical: `+0x3000` pages differ only in three words (`0x2b211aa1` vs
`0xab211aa1`, `0x00058950` vs `0x00068950`, `0x89152c45` vs `0x98153445`), while
the `+0x8000/+0x9000/+0xb000` pages are byte-identical across windows once past
the first window. So the 0x80000 period is real, and none of these words looks
like a ring base — which is why the next probe hunts pointers instead of reading
fixed offsets.
## Where the CE registers actually are: `fuxiwlance=6`

The pointer hunt settled it: BAR0's static part carries no CE registers, because
they are not in the static part at all. `wifi7/hal_wcn7850.c` puts them at WCSS
`umac_ce0_src_reg_base = 0x01b80000`, `umac_ce0_dest_reg_base = 0x01b81000`,
`umac_ce1_src_reg_base = 0x01b82000`, `umac_ce1_dest_reg_base = 0x01b83000`, and
`ath12k_hal_srng_create_config_wcn7850()` starts a ring at
`HAL_SEQ_WCSS_UMAC_CE0_SRC_REG(hal) + HAL_CE_DST_RING_BASE_LSB` (0x0) with the
host pointers at `HAL_CE_DST_RING_HP` (0x400). That matches the shadow list this
driver already sends: CE0 source HP is `0x01b80400`.

Host side, those WCSS addresses are reached through the register window
(`WINDOW_SHIFT` 19, mask 0x3f, start 0x80000, enable bit 30 at 0x310c), so CE0
source is window 0x37 and every CE pair lives inside one 512 KiB page.

`fuxiwlance=6` therefore reads, for CE0..CE4, the source R0 head (0x0/0x40), the
source R2 host pointers (0x400), the destination R0 head (0x1000), the
destination status base (0x1058) and the destination R2 pointers (0x1400), each
as sixteen words:

```text
FUXI WLAN: W18 ce <n> +<row offset> <16 words>
FUXI WLAN: W18 win base 0x1b80000 window 0x37 lines <N> more <N-128> faults <F>
```

Reads go through `wl_soc_read`, which saves and restores 0x310c and contains
faults, so the probe leaves no window selected and refuses nothing else.
## The measured CE0 block: `fuxiwlance=7`

Walking the whole source block and the destination head through the window gives
six implemented rows in each (`lines 6 dead 66 faults 0`), and everything else
reads back the `deadc0de` marker. The source block at WCSS `0x01b80000`:

```text
+0x000  00000000 00000000 00000000 00000000 00000080 deadc0de deadc0de 00000000
+0x020  00000000 deadc0de deadc0de deadc0de 00000000 00000000 00000000 00000000
+0x040  00000003 00000000 00000000 00000000 00000000 00000000 00000000 00000001
+0x060  0000ffff deadc0de deadc0de deadc0de deadc0de deadc0de deadc0de deadc0de
+0x400  00000000 00000000 deadc0de deadc0de deadc0de deadc0de deadc0de deadc0de
```

The destination block mirrors it and adds `0xb0 = 0x00000080`,
`0xb4 = 0x00000001` — `0xb0` is upstream's `HAL_CE_DST_RING_CTRL` and `0x58` its
`HAL_CE_DST_STATUS_RING_BASE_LSB`, both present and zero, while `0x400`/`0x408`
are the R2 host pointers. So the block layout matches the upstream offsets, and
`0x14 = 0x80` is the depth field holding 128.
## The write path works on hardware: `fuxiwlance=8`

r780 is the first run that writes a CE register and proves it:

```text
FUXI WLAN: W18 wr original +0x000 0
FUXI WLAN: M6l SOC write [0x1b80000] 0xdeadb000 ok window restore checked
FUXI WLAN: W18 wr +0x000 0xdeadb000 -> 0xdeadb000 matched
FUXI WLAN: M6l SOC write [0x1b80000] 0 ok window restore checked
FUXI WLAN: W18 wr restore +0x000 0 restored
FUXI WLAN: W18 wr base 0x1b80000 matched 1 restored 1 faults 0
```

So CE0's source `BASE_LSB` accepts a host write through the window, reads back
exactly, and returns to zero afterwards. `BASE_MSB` (which carries the ring size)
is never touched, so the ring stays size zero: nothing was allocated, no DMA was
armed, no doorbell was rung, and `W15 complete` still closes the boot normally.
## Programming an actual ring: `fuxiwlance=9`

r781–r783 walk the CE0 source ring from "nothing" towards "programmed":

| run | observation |
| --- | --- |
| r781 | a wired 16 KiB page is allocated (`pa 0x8e36fc000 iova 0xa28cc000`), the base low word takes the address, but writing zero to `+0x010` read back `0x80` and the probe returned failure, which sent the boot down its abort path |
| r782 | the same word is now only reported (`+0x0010 wrote 0 read 0x80 kept`), the probe returns success, and `W15 complete` closes the boot again |
| r783 | the high base word carries `0x00080400` (page address in bits 31:16, the 1024-byte ring length in bits 15:0) and reads back exactly |

So on this hardware: `+0x0` and `+0x4` take host writes for the ring address and
length, while `+0xc` and `+0x10` keep their own values (`+0x10` stays `0x80`,
matching the depth word at `+0x14`). Those two are therefore not the writable
host pointers on this block, and the probe restores all four words and frees the
page afterwards.
## The host-pointer rows are empty: `fuxiwlance=10`

r784 read `+0x400`–`+0x4ff` for the CE0 source and destination blocks. Of the
128 words, 122 read `deadc0de`; the only implemented ones are source
`+0x400/+0x404` and destination `+0x400..+0x40c`, all zero.

So the words a source ring would use for host index/tail are not in that half of
the block either. Combined with r783 (`+0xc` and `+0x10` keep values the host
cannot change), the CE0 register file has no writable host-pointer register that
this measurement can find, which makes a "program the ring, ring the doorbell"
step unattemptable on evidence rather than merely risky.
## Every WCSS ring is still at zero: `fuxiwlance=11`

r785 read all 36 shadow addresses the CONFIG message publishes. Every one reads
zero, and none reads `deadc0de`, so those indices are implemented registers that
the firmware has registered but never advanced:

```text
W18 sh +0x0a3b04c 0          (REO_DST 0 TP)
...  31 more zeros ...
W18 sh +0x1b80400 0          (CE0 SRC HP)
W18 sh probe 36 written 0 dead 0 faults 0
```

Together with `W17 ch 21 ... xfers 33` this separates the two possible worlds:
the MHI channel did carry 33 transfer events while every DP/CE ring index stayed
at zero, so the traffic observed so far is not ring traffic. Programming a CE
ring cannot produce those events either, which makes the CE lane a dead end for
HTC on this platform and points the next question at what those 33 events carry.
## What the transfer events carry: `fuxiwlance=12`

r787 first showed the pointers were not in the context allocation; r788 searches
every DMA allocation and resolves them:

```text
W18 ev 64 payload a06a3000 00000000 0000002c 00020200 a06a5000 00000000
W18 ev 66 payload a06a5000 00000000 00000228 00020200 a06a7000 00000000
W18 ev 65 payload a0721000 00000000 00002000 00020200 a0721000 00000000
```

Each element is a four-field descriptor, not the message itself: a buffer IOVA,
a zero word, a length that matches the event's byte count (`0x2c`, `0x228`,
`0x2000`), a flag word `0x00020200`, and a second IOVA that looks like the next
element's buffer. The channel-21 elements all carry `0x2000`, the full IPCR
buffer size, and their two IOVAs are equal.

So the message body sits one indirection further out, behind the first word, and
that is where the next read has to go.