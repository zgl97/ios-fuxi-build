# WLAN_MODE(0x22) 现状与下一步（r767 后）

## 已封死的变量（全部单变量实测）

| 变量 | 取值 | 结果 |
| --- | --- | --- |
| `hw_debug` TLV `0x10` | u8 | 10 s 静默 |
| 同上 | 省略 | 10 s 静默 |
| 同上 | u32 | `result 1 error 1`（MALFORMED） |
| `host_mode` TLV `0x02` | u32 | `error 58` |
| 同上 | u8 | `error 58` |
| 两者并存 | `0x10:u8` + `0x02:u32` | `error 58` |
| MHICTRL bit0 | 0 → 1（读回 0x201） | 静默不变 |
| 前置 PHY_CAP | 开启（num_phy 2） | 静默不变 |
| M3 地址形态 | IOVA / PA | 静默不变 |
| DMA 可见性 | Normal-NC 已验证 | 排除缓存假象 |

结论：`1:u32=0` + `0x10:u8=0` 是唯一被"接受"的形态（不报错），但固件不应答；任何偏离都被明确拒绝 ⇒ 报文形状不是病灶，卡在固件 MODE 处理体内部。

## 下一任务（只读诊断，一轮 CI）

目标：把"MODE 处理体内崩"与"回了但主机没接"彻底分开。

实现要点：
1. 在 `wl12_wait_opt()` 的等待循环里，每次 tick 扫描 IPCR RX 环中 `host read != write` 的新条目，逐条打印 `msg id / txn / len / 前 16 字节`，不受 `0x22` 过滤。
2. 打印点加在现有 `wl_m3p_tick()` 旁，复用同一轮询节奏，避免新增 boot-arg（新增必须同步 `tools/test-fuxi-wlan-m6.py` 的 `PE_parse_boot_argn` 白名单，否则 CI 在 harness 断言处 SIGABRT —— r762 已踩）。
3. 时间窗：MODE 发送后 10 s 内全量，输出受 32 条上限节制，避免日志爆炸。

判读：
- 若窗口内出现任何非 `0x22` 的 indication/错误消息 ⇒ 固件有反应，改查分派器漏接；
- 若窗口内 RX 环完全静止且 `BHIE_RXVECSTATUS 0` ⇒ 固件处理体内部停止，转查其需要的额外前置消息（按 r495 成功序列逐条补发）。

## 参考：最后一次完整成功序列（r495）

regdb 4 段 → BDF 15 段 → `0x3c result 0` → `FW_READY indication` → `0x2f result 0` → `0x23 result 0` → `0x22 result 0`。
当前 r758 之后已复现到 `0x23 result 0`，仅差 `0x22`。
