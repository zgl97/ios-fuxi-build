# WLAN_MODE(0x22) TLV 形态实验（r763–r765）

背景：r761/r762 已排除前置 PHY_CAP 与 MHICTRL Enable；RX/事件环干净；`0x22` 发出后固件 10 s 静默。
静态比对（`xnu/fuxi-wlan/fuxi_wlan.c:5452`）显示当前形态与 ath12k `wlan_mode_req` 一致：
`wl12_tlv(&e, 1, 0, 4)` + `wl12_tlv(&e, 0x10, 0, 1)`。因此只能靠单变量设备实验证伪。

发送点：`fuxi_wlan.c:5450-5454`（`printf("FUXI WLAN: W15 wlan mode normal hw_debug 0\n")` 之后、`wl12_send(&e, 0x22, WL15_MODE)` 之前）。
建议统一加一个枚举旋钮 `fuxiwlanmodeform=0|1|2`（0 保持现状），一轮只换一个值：

| 形态 | TLV 序列 | 说明 |
| --- | --- | --- |
| 0（现状） | `1:u32=0` + `0x10:u8=0` | 基线，已两次静默 |
| 1 | `1:u32=0` | 去掉可选 hw_debug |
| 2 | `1:u32=0` + `0x10:u32=0` | hw_debug 用 u32 长度 |
| 3 | `1:u32=0` + `0x02:u32=0`（host_mode） | 部分固件要求该组 |

验收：日志出现 `W15 reply txn N msg 0x22 result 0 error 0` 即成立；仍 `timeout WLAN_MODE reply (10000 ms)` 即该形态作废，进入下一形态。
三种形态全部失败后，转为读 `BHIE_TXVECSTATUS` + MHI 状态位，判定固件是否在 CFG 之后内部异常（不再猜 TLV）。

夹具注意：新增 boot-arg 必须同时加进 `tools/test-fuxi-wlan-m6.py` 里 `PE_parse_boot_argn` 的白名单断言，否则 CI 会在 harness 断言处 SIGABRT（r762 已踩过）。
