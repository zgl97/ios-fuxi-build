# A1: why the WLAN QMI exchange stops after the BDF download

The stop is not at MHI bring-up. It is at the last BDF segment, and the run
history points at the board image that replaced the staged BDF in r711. This
note records the evidence, ranks the hypotheses, and fixes the order of the
next experiments so each one can kill a hypothesis on its own.

Nothing here is a device fix. The one experiment that has not been run yet is
listed first because it costs no CI build: same kernel, one boot argument.

## OBSERVED: run history, precise markers

Counts per `build/monitor-r*/boot.log`. `ready` counts
`FW_READY (0x38) indication`, `q25` counts `reply txn N msg 0x25`. A timeout
line such as `W15 timeout WLAN_INI reply (10000 ms)` does not match either
pattern, so the earlier crude grep over the same trees gave wrong answers;
these numbers come from the success prints only.

| run | ready | m3 0x3c | ini 0x2f | q25 replies |
| --- | --- | --- | --- | --- |
| r472 | 0 | 0 | 0 | 19 |
| r476-r483 | 1 | 1 | 1 | 19 |
| r484 | 0 | 0 | 0 | 18 |
| r485-r495 | 1 | 1 | 1 | 19 |
| r719-r756 | 0 | 0 | 0 | 18 |

r495 is the last run with a complete exchange; r719 is the first kept run
without one. No boot log exists between them (r496-r718), so the change is
bounded by commits, not by logs.

r484 is the same kernel family as its neighbours and differs only by one
missing reply, so the failure is not a clean function of the revision: at
least one earlier revision could lose the last acknowledgement and still be
saved by a retry. Treat single runs as evidence of shape, not as proof of a
deterministic cause.

## OBSERVED: the segments that differ

r495, `bd_ath12k_255.bin`, type 1, 88,760 bytes, 6,144-byte segments:

- regdb 4 segments, every one acknowledged.
- BDF 15 segments (seg 0 to seg 14, last 2,744 bytes). Seg 14 carried
  `end=1` and was acknowledged. All 19 `0x25` transactions answered.
- Then `reply txn 24 msg 0x3c` (M3_INFO), `FW_READY (0x38) indication queued
  during M3_INFO reply wait`, `reply txn 25 msg 0x2f` (WLAN_INI).

r755, `board.bin` sliced out of `board-2.bin`, type 1, 88,728 bytes, same
6,144-byte segments:

- regdb 4 segments acknowledged, seg 3 `end=1`.
- BDF 15 segments (last 2,712 bytes), seg 0 to seg 13 acknowledged, seg 14
  (the `end=1` segment) not acknowledged, then the probe and every later
  transaction unanswered.
- The same 18-reply ceiling appears in every r719+ run that was sampled.

The 32-byte size difference is not the point; the bytes are different images.
`bd_ath12k_255.bin` came from the vendor tree and was used by the last working
run. The r711 commit `3da19a2` ("feed the W14 BDF from board-2.bin instead of
a staged file") made `wl14_b2 = 1` the default and made the driver cut the
board file out of `board-2.bin` at runtime. That commit sits inside the
unlogged window r496-r718.

## OBSERVED: r755 channel-context values, for the record

`build/monitor-r755/boot.log:1114` and `:1116` print eleven words of the ch20
and ch21 channel contexts. ch20 is
`00000002 00000001 00000001 a0660000 00000000 00000400 00000000 00000001
00000001 a0660000 00000000`; ch21 differs in word 1 (2), word 3 (a0660400),
word 7 (2) and word 9 (a06607f0). Word 7 tracks the type word exactly, and
`rp` as decoded by the current offsets (`struct wl_context`, 44 bytes, rp at
28) reads `0x100000001` for ch20 and `0x100000002` for ch21 in every sample of
every run. Whatever word 7 and word 8 are, they are not a consumer pointer
into the ring, and no run has ever shown them advancing. W16 already reached
that conclusion; the new runs add no counter-example.

Consequence: the driver cannot use context RP to prove whether the firmware
read a TRE. Only reply transactions prove consumption, and the last BDF
segment is deliberately not waited on (`wl14_download`, `fuxi_wlan.c:5347`
`bool last = off + n == size;` and `:5349` `(!last && wl12_wait(0, ...))`).
So "the firmware went quiet" is inferred from the transactions that follow,
not observed at the segment itself.

## RANKED HYPOTHESES

H1 (prime). The `board-2.bin` slice is not the image the firmware expects, so
the download ends in a state the WLAN application never leaves; the missing
last acknowledgement and the silence of 0x3c/0x2f/0x38 are all downstream of
that. Discriminator: `fuxiwlanb2=0 fuxiwlanbdf=bd_ath12k_255.bin` on the
current kernel. If M3 or FW_READY appears, H1 is confirmed and the fix belongs
in the board-2 extraction, not in the transport. If the run looks exactly like
r755, H1 is dead and the transport hypotheses below come forward.

H2. The firmware did consume the last segment and rebooted into a state where
it no longer polls channel 20 — an MHI/channel problem. Discriminator: H1's
run. If the identical transport with the old BDF works, H2 is unnecessary. If
it does not, H2 needs its own evidence beyond "no reply": read back MHICTRL
(the driver only ever writes reset, `fuxi_wlan.c:1629` and `:3302`, never an
enable bit), MHISTATUS state, CCABAP/CRDBAP at 0x58/0x60/0x68
(`fuxi_wlan.c:5877`), and CHDBOFF/ERDBOFF before and after the wait. Reading
back what the host wrote proves nothing about device consumption, so H2 also
requires a transaction the firmware is known to answer (0x25) to fail after
the last segment — which is what r755's pre-M0 probe already shows, and that
is why H2 stays on the list.

H3. The last-segment transaction is lost in the transport (doorbell, ring
slot, or cache), and the firmware is waiting for a segment it never saw. The
r753/r754 probe rules out most of this: the TRE was published and the doorbell
was written, the context and ring words changed only by host writes, and no
device write appeared in 30 s under Normal-NC mappings. What is still open is
whether the firmware was alive at all at that moment, which H1 answers more
cheaply.

H4. The 15-segment split itself matters (a boundary at 88 KiB, or a maximum
segment count). Discriminator: after H1, run the old image again and count
acknowledgements; if the old image acks 15 of 15 with the current driver, the
split is not the variable and H4 dies.

H5. The reply is dropped on the host side (ring walk stops early, RX ring
wraps, or the match rejects a slow reply). The reply match is strict
(`fuxi_wlan.c:4777` requires `txn == wl12_txn && msg == wl12_msg`), and the
`wl12_reply` flag is cleared per send (`fuxi_wlan.c:4259`), so a stale entry
cannot satisfy it. The remaining hole is a reply that arrives after the
window; the 10 s window makes that implausible for a 6 KiB segment.

## NEXT EXPERIMENTS, IN ORDER

E1 (no CI build, 300 s). Boot-arg override only: cmdline from r756 with
`fuxiwlanb2=0` and `fuxiwlanbdf=bd_ath12k_255.bin`, the r753/r754/r755 probe
flags dropped to stay inside the length budget, same r756 kernel, ADT pinned
to `build/adt-fuxi-r733.bin`. Pass: `reply txn ... msg 0x3c` or
`FW_READY (0x38) indication` in the log. Fail: reply count 18 again.

E2 (only if E1 passes). Same kernel, `fuxiwlanb2=1`, but log the extracted
bytes' header and compare against `bd_ath12k_255.bin`: offset mapping, EI
header, and the two words that differ at the start. The extraction code is the
suspect, so the comparison is byte-exact, not size-exact.

E3 (only if E1 fails). Wait on the last segment too, with a short window, and
print the outcome. That turns the inference into an observation and decides
between "firmware never read it" and "firmware read it and died".

E4 (only if E3 shows a read and no reply). Then the transport hypotheses H2/H4
get their own instrumented run: MHICTRL/MHISTATUS/CCABAP readbacks, plus a
0x25 probe immediately after the last segment.

## ACCEPTANCE

A run is evidence for a fix only when it prints a matching successful reply
for 0x3c or the `FW_READY (0x38)` indication, plus the same W14 WLAN lines
that r495 printed. A run that boots the OS with no WLAN lines is not a fix; it
is r753's ADT mistake repeated in a different costume.

Every run keeps its `build/monitor-rN` directory and boots with the ADT it was
built with; the ADT must be stated in the report because a default ADT once
cost a whole run to a root-mount failure.

## 结果（2026-12-05，E1 已执行）

H1 成立，其余假设作废。

**决定性对照**：同一块内核（r755 内核）只换 boot-arg，两者都是 300 s：

| 运行 | BDF 来源 | 长度 | BDF 段应答 | 0x3C | FW_READY | 0x2f INI | 0x23 CFG |
| --- | --- | --- | --- | --- | --- | --- | --- |
| r755 | board-2.bin 抽取 | 88,728 B | 0–13 应答，seg 14 无 | 无 | 无 | 无 | 无 |
| r757 | bd_ath12k_255.bin（`fuxiwlanb2=0`） | 88,760 B | 0–14 全应答 | result 0 | 收到 | result 0 | result 0 |

r757 之后的下一个卡点是 `WLAN_MODE`(0x22) 10 s 超时（`W15 timeout WLAN_MODE reply (10000 ms); contain, no retry`），与 r495 完全一致 —— 传输层已恢复，前端推进到 W16 议题。

## 根因

`board-2.bin` 的记录布局实测：`[u32 名称长度][名称][填充][u32 1][u32 载荷长度][ELF 载荷]`。选中记录（`subsystem-device=1107,qmi-chip-id=2,qmi-board-id=255`）载荷起始偏移 **1784252**，载荷长度字段 = **88,760**，其内容与 `bd_ath12k_255.bin` **逐字节相同**（前 88,760 B diff=0）。

但 `wl_b2_elf_tail()`（`fuxi_wlan_board.c:846`）只看 ELF 头：`e_shoff=88528`、`e_shentsize=40`、`e_shnum=5` → 88,528+200 = **88,728**。末尾 32 字节是哈希样尾巴（`96 ac f4 8b … dd 40 31 8e`），被截掉了。

固件收到的是 88,728 字节的残缺 BDF：末段 `end=1` 且 `wl14_download` 对末段本就不等待（`fuxi_wlan.c:5347-5349`），因此主机侧看不到任何错误，只看到之后所有 QMI 事务静默 —— 正是 r719…r756 的现象。

## 修复（r758）

`fuxi_wlan_board.c`：新增 `wl_b2_paylen()` 读载荷前的长度字段并在边界内校验，`wl_b2_select()` 取 `max(elf_tail, plen)`。

红绿过程：先在 `tools/test-fuxi-wlan-m6.py` 加三条断言（`wl_b2_paylen(`、`wl_b2_paylen(c, bytes, at)`、`if (plen > size) { size = plen; }`），跑出 `AssertionError: r758 board-2 payload length missing: wl_b2_paylen(`；改完 `HUNK_REFRESHED bsd/dev/fuxi_wlan_board.c lines 1545 -> 1564`，m6 三行过，全量 `ALLTESTS_FAIL=0`（15 个脚本）。提交 `d8892fc`，已推 `wlan-b-ci`，CI run `47469272907`。

## 验收（待做）

用默认 `fuxiwlanb2=1` 跑 r758，必须与 r757 等价：BDF seg 0–14 全应答 → `reply txn 24 msg 0x3c result 0` → `FW_READY` → `0x2f`、`0x23` 应答 → 只剩 `WLAN_MODE` 超时。若 r758 复现 r757 的全部行，则 board-2 路径修复成立，本 lane 关闭，转 W16（MODE/通道配置）。
## r758 验收通过（2026-12-05 11:35）

默认路径 `fuxiwlanb2=1` 复跑，日志 `build\monitor-r758\boot.log` 427,036 B：

```
L1 board-2 picked ...qmi-board-id=255 (88760 bytes elf) for 0x17cb:0x1107
W14 board source board.bin bytes 88760 from board-2
W12 reply txn 24 msg 0x3c result 0 error 0
W14 FW_READY (0x38) indication queued during M3_INFO reply wait
W15 reply txn 25 msg 0x2f result 0 error 0
W15 reply txn 26 msg 0x23 result 0 error 0
W15 elapsed 21 ms since FW_READY: MODE send
W15 timeout WLAN_MODE reply (10000 ms); contain, no retry
```

与 r757 逐项等价 ⇒ board-2 抽取修复成立，r719–r756 的"AMSS 之后全静默"是 board-2 截断，不是 MHI/时序/缓存问题。本 lane 关闭。

构建坑（写进流程，别重复踩）：`mk-image-ci.sh` 用 `${ADT:-build/adt-fuxi-r3.bin}`；从 pwsh 设 `$env:ADT` **不会**传进 WSL bash，必须写成 `ADT=build/adt-fuxi-r733.bin bash build/mk-image-ci.sh N KDIR`。同一条命令若漏了前缀，镜像里是 r3 设备树，表现是 `unknown Volume Signature : 6769` + `cannot mount root, errno = 19` 满屏、日志只有 73,802 B。另：`run-rev.sh` 必须在 **Git Bash** 下跑（`bash` 若是 WSL，`/d/...` 不可见，ad b 报 No such file）。

## 下一个前端：WLAN_MODE(0x22)

r758 的 MODE 超时诊断里有一个高信息量字段：

```
WLAN_MODE reply ipcr tx wp 0.a0660230 rp 1.00000001 idx 35/35 rx wp 0.a06605f0 rp 1.00000002 idx 32/31 er0 5 er1 67
```

`er1 67` = 事件环 1 上有 67 个条目未被消费。而事件解析严格按 `(ev.d1 >> 24) != 21` 且 msg==0x22 过滤（`fuxi_wlan.c:5111`），若固件把 MODE 响应用别的 MHI 事件类型/通道投递，现有解析会整体跳过 —— 这正好解释"环里堆着事件、主机却报超时"。下一轮（r759）应做只读诊断：把 er0/er1 的原始条目按 `type/chan/len` 全量打印一次，确认 67 个未消费条目到底是什么，再决定是放宽容错还是改消费逻辑。
## r759 / r760 诊断结果（2026-12-05 12:57）

**r759 事件环**（`build\monitor-r759\boot.log` 429,592 B）：两个事件环 `pending 0`，RP 已等于主机读位置 ⇒ r758 诊断里的 `er1 67` 是**已消费计数**，不是积压，"事件积压/过滤过窄"假设作废。ch20 xfers 35、ch21 xfers 32 ⇒ MODE 的 TRE 确被固件取走，RX 通道也在搬。

**r760 RX 环**（`build\monitor-r760\boot.log` 431,713 B）：

```
W16 RX raw host read 0 write 63 base 0xa0660400 buf 0xa06e1000
W16 RX raw [0] ptr 0xa06e1000 d0 0x2000 len 8192 hdr 00000001 00000002 00000007 fffffffe
W16 RX raw [1..7] ... hdr 00000000 00000000 00000000 00000000
W16 RX raw host read 32 write 31
W16 RX raw [32..39] ... hdr 全 0
```

只有 slot 0 有历史内容（一条早期 QMI 头，`type 1 / id 2 / txn 7`），其余缓冲区全空。**MODE 超时时 RX 缓冲区里没有任何应答** ⇒ 固件确实没有回应 `WLAN_MODE(0x22)`，不是"应答在但被解析器拒"。

至此已排除：时序/缓存/槽位复用（r754）、raw 消息形态（r753/r754）、地址形态 IOVA/PA（r756）、M0 前后时机（r755/r756）、事件积压与过滤（r759）、应答被解析器拒绝（r760）。

**剩余最可能的解释**（待验证，未证实）：
1. 固件在 `WLAN_INI`/`WLAN_CFG` 之后进入了只接受特定序列的状态，`MODE` 需要前置的 `WLAN_HOST_CAP`/`PHY_CAP` 或 `WLAN_ENABLE` 次序（代码里 0x57 PHY_CAP 在 MODE 之后发，见 `fuxi_wlan.c:5520`）。
2. `0x22` 请求 TLV 不合本固件版本预期（当前 `0x01 u32=0` + `0x10 u8=0`，`fuxi_wlan.c:5384-5387`），固件静默丢弃而不是回错误码。
3. 固件在 CFG 之后内部异常但未更新 `BHI_ERRCODE`（一直是 `0xcafecace` 静态值），需要读 `BHIE_TXVECSTATUS`/MHI 状态确认。

下一步建议按 1 → 2 → 3 顺序做可证伪实验，每轮只改一个变量。