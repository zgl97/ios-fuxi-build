#!/bin/bash
# Stage the Ath12kWifi sources and the Linux/supplicant subset they compile
# against, then run the stack's own tools/prepare.sh to generate its include
# trees. Nothing here builds; see tools/fuxi-ath12k-build.sh for that.
#
# Usage: tools/fuxi-ath12k-stage.sh DEST CACHE_DIR
#
# DEST becomes a complete Ath12kWifi work tree (sources + deps/ + out/).
# CACHE_DIR holds the pinned tarballs so a re-run does not download again.
#
# The pinned Linux tree is the kernel.org tarball, not a git checkout: the
# tarball is one 157 MB download with a published SHA256, while fetching the
# same commit from git.kernel.org means a packfile of the same order and a
# server that resets the TLS handshake often enough to fail CI reruns. Only the
# paths source-lock.json names are extracted, which is what the stack needs.
set -euo pipefail

[[ $# == 2 ]] || { echo 'usage: fuxi-ath12k-stage.sh DEST CACHE_DIR' >&2; exit 2; }
DEST=$1
CACHE=$2
root=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$CACHE"

# shellcheck source=tools/ci/pins.env
source "$root/tools/ci/pins.env"
[[ -n ${ATH12K_SHA:-} ]] || { echo 'pins.env has no ATH12K_SHA' >&2; exit 2; }

stage() { printf '\n=== %s ===\n' "$*"; }

stage "ath12kWifi $ATH12K_SHA"
if [[ ! -d $DEST/.git ]]; then
    git init -q "$DEST"
    git -C "$DEST" remote add origin "$ATH12K_URL"
fi
git -C "$DEST" fetch --no-tags --depth 1 origin "$ATH12K_SHA"
git -C "$DEST" checkout -q --detach FETCH_HEAD
[[ $(git -C "$DEST" rev-parse HEAD) == "$ATH12K_SHA" ]] || { echo 'ath12kWifi revision mismatch' >&2; exit 1; }
echo "files=$(git -C "$DEST" ls-files | wc -l | tr -d ' ')"

# The lock file in the checkout is the authority for what to extract: it is the
# same file tools/fetch-sources.py verifies against.
python3 - "$DEST" <<'PY'
import json, sys
from pathlib import Path
dest = Path(sys.argv[1])
lock = json.loads((dest / 'tools/source-lock.json').read_text())
linux = lock['linux']
(dest / 'deps').mkdir(exist_ok=True)
(dest / 'deps/linux-paths.txt').write_text('\n'.join(p.lstrip('/') for p in linux['paths']) + '\n')
(dest / 'deps/linux-required.txt').write_text('\n'.join(linux['required']) + '\n')
(dest / 'deps/supplicant-required.txt').write_text('\n'.join(lock['supplicant']['required']) + '\n')
print(f"linux paths={len(linux['paths'])} required={len(linux['required'])}")
print(f"supplicant required={len(lock['supplicant']['required'])}")
print(f"linux sha256={lock['linux'].get('archive_sha256', '(tarball, see pins.env)')}")
PY

stage 'linux tarball'
archive=$CACHE/$LINUX_ARCHIVE
if [[ ! -s $archive ]]; then
    curl --fail --location --retry 3 --connect-timeout 30 "$LINUX_URL" -o "$archive.part"
    mv "$archive.part" "$archive"
fi
echo "$LINUX_SHA256  $archive" | shasum -a 256 -c -
rm -rf "$DEST/deps/linux"
# The selection is done in python, not with tar -T: bsdtar strips the leading
# component before matching the list, so `--strip-components=1 -T paths` misses
# every entry on macOS while working under GNU tar. Only the paths the stack
# includes are extracted, so the tree is ~74 MB instead of 1.4 GB.
python3 "$root/tools/ci/extract-linux-subset.py" \
    "$archive" "$DEST/deps/linux" "$DEST/deps/linux-paths.txt"
echo "linux files=$(find "$DEST/deps/linux" -type f | wc -l | tr -d ' ')"

stage 'supplicant tarball'
supp=$CACHE/$SUPPLICANT_ARCHIVE
if [[ ! -s $supp ]]; then
    curl --fail --location --retry 3 --connect-timeout 30 "$SUPPLICANT_URL" -o "$supp.part"
    mv "$supp.part" "$supp"
fi
echo "$SUPPLICANT_SHA256  $supp" | shasum -a 256 -c -
tar -xzf "$supp" -C "$DEST/deps"
echo "supplicant files=$(find "$DEST/deps/$SUPPLICANT_DIR" -type f | wc -l | tr -d ' ')"

stage 'toolchain compatibility'
# Two patches the stack needs on this toolchain rather than on the pinned
# commit. The first is the source-lock bypass above. The second turns
# BUILD_BUG_ON into a statement: mac80211 uses it straight after case labels,
# which is a C23 extension, and clang 16 rejects it there where clang 21 only
# warns. Both are applied before prepare.sh, which symlinks the headers they
# change.
patch --batch --forward --fuzz=0 -p1 -d "$DEST" -i "$root/tools/patches/ath12k-skip-source-lock.patch"
patch --batch --forward --fuzz=0 -p1 -d "$DEST" -i "$root/tools/patches/ath12k-build-bug-on-statement.patch"
patch --batch --forward --fuzz=0 -p1 -d "$DEST" -i "$root/tools/patches/ath12k-skip-soc-reset.patch"
patch --batch --forward --fuzz=0 -p1 -d "$DEST" -i "$root/tools/patches/mhi-cache-current-ee.patch"
patch --batch --forward --fuzz=0 -p1 -d "$DEST" -i "$root/tools/patches/nw-wifi-debug-mask.patch"
patch --batch --forward --fuzz=0 -p1 -d "$DEST" -i "$root/tools/patches/ath12k-register-note.patch"
patch --batch --forward --fuzz=0 -p1 -d "$DEST" -i "$root/tools/patches/ath12k-qmi-note.patch"
patch --batch --forward --fuzz=0 -p1 -d "$DEST" -i "$root/tools/patches/nw-qrtr-seed-wlfw-server.patch"
patch --batch --forward --fuzz=0 -p1 -d "$DEST" -i "$root/tools/patches/nw-mode-timeout-diag.patch"
patch --batch --forward --fuzz=0 -p1 -d "$DEST" -i "$root/tools/patches/nw-test-scan.patch"
python3 "$root/tools/htc-no-wmi-credits.py" "$DEST"
python3 "$root/tools/wmi-op-rx-log.py" "$DEST"
# r564: the first scan makes the debug firmware emit a burst of ~106
# WMI_DIAG_EVENTID (0x1d011) messages of ~1.5 KB.  Printing every one of them
# on the slow console stalls the CE2 rx work long enough that the ring fills
# and the firmware goes silent (no vdev delete/start response, no PEER_MAP).
# Quiet the diag flood and grow the WMI receive ring so the burst fits.
python3 "$root/tools/wmi-log-quiet.py" "$DEST"
python3 "$root/tools/ce2-ring-512.py" "$DEST"
# r541: keep the scan vdev created but do not start it; standard mac80211
# scan only creates a scan vdev and lets WMI_START_SCAN drive the scan.
# python3 "$root/tools/scan-vdev-start.py" "$DEST"
python3 "$root/tools/max-scan-ssids.py" "$DEST"
python3 "$root/tools/bss-age-refresh.py" "$DEST"
python3 "$root/tools/delay-first-scan.py" "$DEST"
python3 "$root/tools/reg-chan-list-fallback.py" "$DEST"
python3 "$root/tools/idle-ps-off.py" "$DEST"
python3 "$root/tools/chan-list-2g-only.py" "$DEST"
python3 "$root/tools/nw-scan-stuck-diag.py" "$DEST"
# r561: instrument the STA-connect 3 s stall (ath12k_wait_for_peer_created waits
# 3*HZ for the HTT PEER_MAP that never arrives). Probes CE/HTC RX liveness
# (ce irq / ce wq / ce service / ce rx pipe / replenish retry), every HTT t2h
# type incl PEER_MAP, peer create send/wait, dp link peer map, and mac station_add
# / vdev_start (is_created/is_started, setup_sync ret). See HANDOFF §30.7.
python3 "$root/tools/peer-htt-diag.py" "$DEST"
# r563: break the STA start-order deadlock. r562 NWDIAG showed sta_add
# created=1 started=0, peer create TX ok, wait_event_timeout(PEER_MAP)=0 (no
# HTT PEER_MAP, no dppeer map): with vdev_start_delay=true the STA vdev is
# never started before peer_create, so the firmware never maps the peer. Flip
# wcn7850 hw2.0 vdev_start_delay to false so assign_vif_chanctx starts the vdev
# first. qcc2072's identical line is left untouched.
python3 "$root/tools/vdev-start-delay-off.py" "$DEST"
# r565/r566: the boot scan must not run while wpa_supplicant initializes: it
# holds the interface locks long enough that wpa's INFO request times out at
# 3 s, wpa cancels the scan and every later WMI command times out.  r565 tried
# skipping it entirely, but the device wpa binary still uses the board-scan
# reuse path and never scans on its own.  r566 delays the same single 2.4 GHz
# passive scan until wpa has initialized, then the board scan fills the BSS
# cache its reuse path reads.  r570 tried to gate on a "ready control client"
# instead of a fixed delay, but that predicate never turned true and the scan
# landed a minute late, on top of wpa's authentication attempt.  r571 goes back
# to the fixed 12 s delay that r567 used to reach HTT PEER_MAP.
python3 "$root/tools/defer-first-scan.py" "$DEST"
python3 "$root/tools/no-board-scan.py" "$DEST"
# r571: scan-after-client.py is unhooked - its gate is what broke r570.  If the
# gating idea comes back, fix nw_cfg80211_client_ready() first (assign
# last_info_jiffies on a successful INFO, and only count GET_BSS batches of a
# session that already exchanged INFO); otherwise the poll always expires.
# python3 "$root/tools/scan-after-client.py" "$DEST"
python3 "$root/tools/sheng-scan-real.py" "$DEST"
# r565: keep a late regulatory update from rewriting WMI_SCAN_CHAN_LIST while
# the first scan is starting (the second list command cancels it), and log all
# scan events so COMPLETED/DEQUEUED is visible.
python3 "$root/tools/reg-scan-chan-list-guard.py" "$DEST"
# r590: bring the station vdev up at interface-add time, before any scan, so
# the first WMI_VDEV_START lands on a live vdev instead of the one the scan
# just tore down (that unanswered command jammed every later WMI command).
python3 "$root/tools/vdev-start-on-add.py" "$DEST"
# r598: r597 proved only the first WMI_VDEV_START of the boot is answered; the
# later ones (at authentication) are dropped while mac80211 waits 15 s and then
# gives up on the channel, so no auth frame is ever built.  Track the firmware
# side in arvif->fw_started, reuse a vdev that is still running, and put r590's
# early start on 2417 MHz (where both "409" BSSes live).
python3 "$root/tools/vdev-start-skip.py" "$DEST"
python3 "$root/tools/scan-event-log.py" "$DEST"
# r575: r574 booted, wpa's INFO timed out three times, and every "Remove
# interface en0 from radio" killed the scan that was already running on vdev 0:
# the firmware's WMI_SCAN_EVENT_COMPLETED then arrived for a vdev that no
# longer had an interface, ath12k_scan_event() could not resolve the radio and
# dropped the event, so the BSS cache stayed empty and wpa reported "No
# suitable network found" forever.  Attribute such events to the single active
# radio instead of dropping them.
python3 "$root/tools/scan-event-fallback.py" "$DEST"
# r567: this firmware never sends WMI_SCAN_EVENT_COMPLETED for the first scan,
# so cap max_scan_time at 8 s, skip the always-timing-out WMI scan-stop, and
# keep the scan vdev (it is the primary interface's link-0 vdev the station
# connection needs) instead of deleting it.  Also keep wpa from reading the
# BSS cache while the scan is still running: it would otherwise authenticate
# before the vdev is free and every vdev-start would time out.
python3 "$root/tools/scan-finish-fast.py" "$DEST"
python3 "$root/tools/scan-stop-ok.py" "$DEST"
python3 "$root/tools/scan-stop-finish.py" "$DEST"
python3 "$root/tools/scan-time-wide.py" "$DEST"
python3 "$root/tools/scan-dwell.py" "$DEST"
python3 "$root/tools/scan-result-gate.py" "$DEST"
# r589: open that gate when the scan ends instead of three seconds after it
# starts, so a 1.5 s firmware-completed scan still hands its BSS list to wpa.
python3 "$root/tools/scan-gate-on-done.py" "$DEST"
# r570: log which kernel path aborts the one scan the firmware will complete.
python3 "$root/tools/scan-abort-diag.py" "$DEST"
# r568: follow an authentication frame from mac80211 into WMI/CE3.  The probes
# are rare (one line per frame), so they stay; the CE3/CE4 tx-completion cap
# widening that came with them is gone (r571) - it printed from the CE
# completion path and broke the r567 scan/auth timing.
python3 "$root/tools/mgmt-tx-diag.py" "$DEST"
# r574: r573 booted the byte-identical r567 payload and still timed out in
# ath12k_mac_vdev_setup_sync() (four times, -110 after exactly 5000 jiffies)
# while the firmware was mid-scan, then the WMI queue filled up (-105 on every
# PDEV_SET_PARAM).  Give WMI_VDEV_START 15 s and print the elapsed wait plus
# the response event, so one boot log separates "slow" from "wedged".
python3 "$root/tools/vdev-setup-timeout.py" "$DEST"
# r575: keep the interface alive when the board-path scan makes the first
# NW_CONTROL_INFO time out (that failure is what cascaded into r574), and stamp
# both vdev teardown paths so the console shows when vdev 0 disappears.
python3 "$root/tools/vdev-start-cmd-diag.py" "$DEST"
python3 "$root/tools/mgmt-rx-log.py" "$DEST"
python3 "$root/tools/mgmt-tx-liveness-diag.py" "$DEST"
python3 "$root/tools/mgmt-tx-align.py" "$DEST"
# r605: the station vdev is started before mac80211 knows the AP, so the frame
# and the vdev could disagree on the channel while chanfreq stayed 0.  Report
# the bound channel and hand it to the firmware.
python3 "$root/tools/mgmt-tx-freq.py" "$DEST"
# r606: r605 read the channel from the driver's chanctx copy and found it
# empty.  Take mac80211's own chandef instead, and name the pdev the vdev
# lives on.
python3 "$root/tools/mgmt-tx-bss-chan.py" "$DEST"
# r602: r601 aligns the frame and shows a well-formed auth header, yet the
# firmware neither transmits nor complains.  Print the vdev/chanctx state the
# command is judged against and give chanfreq the vdev's channel instead of 0.
python3 "$root/tools/mgmt-tx-state-diag.py" "$DEST"
# r607: the AUTH frame leaves the host as WMI_MGMT_TX_SEND_CMDID (ret 0) and
# the firmware never answers -- no completion event, nothing on air.  Frame,
# alignment, vdev state, channel and TLV header are all ruled out, so hand the
# frame to the DP/TCL path (NATIVE_WIFI encap) whose peer is already in the AST.
python3 "$root/tools/mgmt-tx-via-dp.py" "$DEST"

# r650: only the first auth attempt uses the DP shortcut, the retries take
# the firmware's own management path, and we print whether it accepts them.
python3 "$root/tools/mgmt-wmi-try.py" "$DEST"

# r651: the WMI management path never reports a completion while the DP path
# puts the same frame on the air; send WMI_VDEV_UP once before the first WMI
# management frame so the firmware state matches what it expects.
python3 "$root/tools/vdev-up-early.py" "$DEST"

# r656: r599 skipped the txpower WMI call because it used to hang.  The WMI
# path answers again, so hand the firmware a 2G limit before the first
# management frame and print what it says.
python3 "$root/tools/txpower-force.py" "$DEST"

# r657: the second and later authentication attempts carry a different
# source address, so the AP log tells us whether the radio transmits at all
# or only refuses to serve this particular station.
python3 "$root/tools/mgmt-spoof-mac.py" "$DEST"
# r652: WCN7850 needs a 128-byte aligned IOVA, the DP path re-aligns the
# payload (ath12k_dp_tx_align_payload) but ath12k_mac_mgmt_tx_wmi() maps
# the skb as is. Our auth frames landed 0x24 into a 128-byte slot and the
# firmware never completed them, while the same frame on the DP path was
# acked. Move the payload to an aligned offset before the DMA mapping.
python3 "$root/tools/mgmt-iova-align.py" "$DEST"
# r608: dp_tx rejects anything that is not data (-EOPNOTSUPP), which is what
# r607 hit.  Management frames travel as raw 802.11 inside NATIVE_WIFI encap,
# and the ap peer is already in the AST, so allow them through.
python3 "$root/tools/mgmt-tx-dp-allow.py" "$DEST"
# r609: dp_tx now returns 0 for the auth frame but the ap still stays silent.
# Print the wbm release ring on every completion pass so an empty ring (firmware
# never consumed the tcl entry) is distinguishable from a drop reason.
python3 "$root/tools/dp-tx-compl-log.py" "$DEST"
# r610: r609 shows the firmware consumed the tcl entry and released it as
# FRAME_ACKED, yet the ap still answers nothing and no auth response reaches
# the host.  Print the 802.11 header of the frame right before it is queued
# -- addr2 must be the mac the firmware registered for this vdev, or the
# ap's unicast reply is dropped by the rx address filter -- and give the
# mgmt rx line the same fields so a reply is unmistakable.  The ring print is
# throttled: head 1 / tail 0 is the empty-ring state (the loop tests
# ATH12K_TX_COMPL_NEXT(head) != tail), so printing it every pass only
# perturbs the tx hot path.
python3 "$root/tools/mgmt-auth-hdr-log.py" "$DEST"
python3 "$root/tools/mgmt-rx-hdr-log.py" "$DEST"
python3 "$root/tools/dp-tx-ring-throttle.py" "$DEST"
# r611: the r610 header probe printed pointers, not MACs -- this kernel's
# kprintf shim has no %pM.  Print each byte with %02x instead, and add a
# probe at the single DP RX funnel (ath12k_dp_rx_deliver_msdu, just before
# ieee80211_rx_napi): r610 only watched the WMI mgmt rx event, which is one
# of two ways a received MPDU can reach the host.  A management frame at
# that funnel means the firmware did deliver it and the host drops it;
# nothing there means the firmware discarded the auth response itself.
python3 "$root/tools/mac-bytes-log.py" "$DEST"
python3 "$root/tools/dp-rx-fc-log.py" "$DEST"
# r612: the r611 round proved the uplink works (AP acked the auth frame)
# and killed the address theory, but the downlink side is still blind: the
# WMI mgmt rx event only ever carried beacons, and r611's funnel probe was
# silent whether the funnel ran zero times or a few times.  Four probes:
#   dp-rx-ring-log      -- is the WiFi7 RX ring polled at all
#   dp-rx-funnel-log    -- what does the firmware actually hand up, and how
#   mgmt-consumed-log   -- firmware says it ate a mgmt frame instead
#   htt-filter-log      -- which frame types the RX ring was told to accept
python3 "$root/tools/dp-rx-ring-log.py" "$DEST"
python3 "$root/tools/dp-rx-funnel-log.py" "$DEST"
python3 "$root/tools/mgmt-consumed-log.py" "$DEST"
python3 "$root/tools/htt-filter-log.py" "$DEST"

# r614: tracer bullets down the DP RX init chain -- r613 showed the refill
# ring never received a buffer, so find out which init step is skipped.
python3 "$root/tools/rx-init-trace.py" "$DEST"

# r615: r614's per-step prints got eaten by the lossy console, so record the
# steps as bits and print one summary from a point that logs reliably.
python3 "$root/tools/rx-init-summary.py" "$DEST"
# r613: r612 found the RX rings polled but silent -- 150 polls over rings
# 0..3 with zero MSDUs delivered, and every beacon came up through the WMI
# mgmt-rx path instead of the data path.  So ask the two rings directly:
#   reo-ring-state -- does FW ever write the REO destination ring (hp moves)
#   refill-state   -- does FW ever consume the RXDMA buffers (src tp moves)
python3 "$root/tools/reo-ring-state.py" "$DEST"

# r638: the ring probe printed once per 64 polls while the poll loop ran
# 265,984 times in one 420 s window -- 4,161 lines of synchronous port writes.
# The same boot never got its scan started.  Print only when the hardware
# write pointer moves, plus a heartbeat every 8,192 polls: same stall signal,
# ~130x less console.
python3 "$root/tools/reo-ring-quiet.py" "$DEST"
# r640: WBM never hands REO a link descriptor (the idle-link ring is full,
# its hardware tail never moved) and every receive ring behind it stays
# empty.  The idle-link ring carries its own SRNG enable bit at 0xd4c;
# sample base/msb/misc/hp from the RX poll loop and see whether it is set.
python3 "$root/tools/wbm-idle-regs.py" "$DEST"
# r653: the chip logs no transmit completion, so ask the TCL rings whether
# the firmware ever consumed the descriptor we handed it.
python3 "$root/tools/tcl-ring-log.py" "$DEST"
# r658: the firmware consumed the descriptors, so read what was in them.
python3 "$root/tools/tcl-desc-dump.py" "$DEST"

# r662: the chain mask is the last host-visible input to the firmware TX
# engine: a zero tx mask drops frames silently while RX keeps working.
python3 "$root/tools/chainmask-probe.py" "$DEST"

# r666: wcn7850 hw2.0 declares .idle_ps = true, so mac_start() hands the
# firmware WMI_PDEV_PARAM_IDLE_PS_CONFIG = 1 and nothing in this port ever
# votes the link back awake.  A firmware in IMPS still answers the DTIM listen
# window -- RX works -- but it does not pull frames out of TCL, does not
# complete WMI management transmits and never sends WMI_SCAN_EVENT_COMPLETED,
# which is the exact three-way shape of the r662-r665 logs.  Send 0 instead.
python3 "$root/tools/no-idle-ps.py" "$DEST"

# r654: keep the first 32 bytes of every firmware diagnostics payload plus a
# printable rendering of the first 100 bytes.  ath12k_wmi_diag_event() only
# calls a tracepoint that does not exist in this port, so the firmware has
# been shouting into a void: WMI_DIAG_EVENTID (0x1d011), WMI_DEBUG_MESG
# (0x1d003) and WMI_DEBUG_PRINT (0x1d005) are all dropped.
python3 "$root/tools/diag-event-dump.py" "$DEST"

# r655: the diag blob is a ~1.4 KB binary container, and r654 stopped after
# the first 100 bytes and 24 events.  Walk the whole payload and print every
# printable run of four or more characters, for up to 96 events.
python3 "$root/tools/diag-text-runs.py" "$DEST"

# r649: the re-arm only counts if it survives.  Read the REO destination
# ring registers from the RX poll path and print every change, so one boot
# shows whether the firmware reprograms or clears them after we set them.
python3 "$root/tools/reo-reg-watch.py" "$DEST"
# r641: wcn7850 publishes ring pointers through 40 shadow registers at BAR0
# 0x8fc + 4 * index, and the firmware is meant to mirror the ones the QMI
# shadow-v3 list names.  The idle-link ring is full on the host side and its
# hardware tail never moved; read the bank back and pair each entry with the
# target register so the two lists can be compared.
python3 "$root/tools/shadow-reg-dump.py" "$DEST"
# r642: the shadow bank keeps the host HP (idx 19 == 0xfffe) while the
# register it names, 0x00a370b8, still reads zero.  Write the value into
# that register ourselves and dump the ring-pointer words around it, so a
# wrong offset shows up as a sane value living somewhere else.
python3 "$root/tools/hp-bypass.py" "$DEST"
# r643: RXDMA took 286 refill buffers and stopped.  Keep the first eight
# skbs handed to that ring and look at their contents from the receive
# poll: a real receiver leaves 802.11 headers in them.
python3 "$root/tools/rx-buf-content.py" "$DEST"
python3 "$root/tools/refill-state.py" "$DEST"
# r616: r615 proved replenish() does run (steps 0x1f) yet not one buffer
# is ever posted, so stash the first call's num_free/req/num_remain and
# print them later, from a point the lossy console does not eat.
python3 "$root/tools/refill-summary.py" "$DEST"
# r617: r616 cleared refill (511 buffers posted) but the RXDMA tail stops at 286
# and the REO rings never move, so check the two things that can still be wrong
# at that point: the buffer addresses handed to RXDMA, and each REO ring's base
# plus hardware HP address (printed by the widened reo-ring-state).
python3 "$root/tools/rx-buf-addr-log.py" "$DEST"
# r619: r618 puts every buffer in one 11 MB window and shows rdp/wrp where
# they belong, so the question is whether RXDMA ever wrote a descriptor into
# a REO dst ring at all.  Host memory at 0xa6260000 is also host-readable:
# non-zero words there mean the device DMA'd descriptors and only the head
# pointer is stuck, all-zero words mean the ring was never enabled.
python3 "$root/tools/reo-mem-dump.py" "$DEST"
# r620: r619 finds all eight REO dst rings full of zeros, so check the layer
# below: read back the base/size/ring-id registers the host programmed per
# ring, and the REO global enable plus destination-ring control registers.
# A base that reads back equal means the register window works and the ring
# was simply never fed; a zero base means our write32 path never landed.
python3 "$root/tools/reo-reg-readback.py" "$DEST"

# r622: which dst rings got a hw init, and what the ring registers read
# back once the firmware is up. The bitmask survives the lossy console.
python3 "$root/tools/srng-map-dump.py" "$DEST"
#
# r624: r620 and r623 read the REO ring registers before the firmware init cmd
# and both boots came up without en0; those reads return 0xffffffff.  Only
# read after init, and dump the whole ring-bank window instead of guessing
# which register holds which ring.
python3 "$root/tools/reo-bank-dump.py" "$DEST"
#
# r625: the rings were armed before the firmware init and the bank dump shows
# only ring 0 still holding its base.  Arm all eight again after unified ready
# and read each base register straight back.
python3 "$root/tools/reo-ring-rearm.py" "$DEST"
#
# r626: the rings hold their programming now, so ask the REO block to come up
# again on top of them and read the enable word straight back.
python3 "$root/tools/reo-reenable.py" "$DEST"
#
# r627: the destination rings stay empty even with the REO block enabled, so
# read the two rings the hardware uses to hand frames back or drop them.
python3 "$root/tools/rx-release-log.py" "$DEST"
#
# r628: the firmware init resets the receive block, so arm every ring we own
# again after it is up and hand the hardware a fresh set of buffers.
python3 "$root/tools/rx-restart.py" "$DEST"
# r629: the link descriptors that REO needs come from the WBM idle link
# ring.  If its hardware tail never moves, REO never asked for one and the
# receive block is dead upstream of descriptor memory; if it moves, the
# descriptors are flowing and the fault is back in RXDMA.
python3 "$root/tools/wbm-idle-log.py" "$DEST"
# r630: the firmware only learns about the refill ring from an HTT srng
# setup command, so print the ring type, id, entry count and the base and
# HP/TP addresses it was told.  If those do not match what the host
# programmed, the firmware fetches buffers from nowhere and RX stays dead.
python3 "$root/tools/htt-srng-log.py" "$DEST"
# r647: every HTT receive-setup step returns a code that only an ath12k_warn
# would report, and this console loses those.  Print each one.
python3 "$root/tools/htt-setup-ret.py" "$DEST"
# r631: REO only delivers a peer's frames if the peer was told which ring to
# use, and that mapping is written exactly once, in ath12k_dp_peer_setup().
# Print the routing command, its reo_dest and the reorder queue loop result:
# a peer with no destination leaves every RX ring empty however often the
# host re-arms it.
python3 "$root/tools/peer-reo-log.py" "$DEST"

# r632: what we actually tell the firmware -- per-vdev parameters
# (RX decap / filter) and the resource config TLV inside WMI_INIT_CMDID.
# Every host-side RX precondition reads back clean (r611-r631), so the
# remaining suspicion is a parameter the firmware dislikes.
python3 "$root/tools/wmi-param-log.py" "$DEST"

# r633: the firmware keeps its own MAC counters.  Ask for them right after
# the station is removed (auth attempt failed) so we can tell whether the
# air ever carried the AP response or the firmware saw it and never handed
# it to us.  rx_frame_count vs the beacon baseline is the discriminator.
python3 "$root/tools/fw-stats-log.py" "$DEST"

# r634: the firmware counters live in the stats event, so print them there
# and issue the request from bss_info_changed (station_remove never ran).
python3 "$root/tools/fw-stats-event-log.py" "$DEST"

# r635: the port disables PCI MSI, so there is no RX interrupt to count.
# Ask the other question instead: did the endpoint ever write a descriptor
# into the rings it owns (WBM idle link / release), and did the WBM block
# latch any non-zero status word.
python3 "$root/tools/rx-activity-dump.py" "$DEST"

# r636: the WBM block is alive but nothing ever came back through it, and
# the REO rings are empty.  Look at the rings only the RXDMA side writes:
# rx_mac_buf_ring (161/169), the monitor pair (185/193) and the error
# destination ring 186.  A dropped frame leaves a copy there; if all five
# rings are all-zero, nothing was received at all.
python3 "$root/tools/rxdma-ring-dump.py" "$DEST"

# r592: r590 finally lands WMI_VDEV_START (154 ms, status 0) and adds en0, but
# the very next request returns as `sheng: rpc op=0 result=-1`; from then on the
# control socket answers nothing, so 26 wpa restarts each burn eight INFO
# timeouts (errno 60).  Log every control request/result plus the session
# open/close paths so the handler that wedges the worker names itself.
python3 "$root/tools/control-request-log.py" "$DEST"
# r595: r594 reaches mac80211 authentication and then goes quiet - no
# `op_tx mgmt`, no `wmi mgmt send`, and the NW_CONTROL_AUTHENTICATE request
# never returns, so wpa_supplicant times out after 3 s and removes en0.
# Stamp prep_connection/sta_info_insert/ieee80211_auth so the blocking driver
# callback names itself.
python3 "$root/tools/auth-path-log.py" "$DEST"
# r596: r595 prints `mac auth prep begin` and the vdev_start that
# drv_assign_vif_chanctx() issues (ret 0), then nothing - no notify, no
# ieee80211_auth, no mgmt frame.  Bracket every step after the assign so the
# callback or recalc that never returns names itself.
python3 "$root/tools/chanctx-path-log.py" "$DEST"
# r599: with the channel finally assigned (chan assign done 0), the next stamp
# is bss_info changed 0x40000 = BSS_CHANGED_TXPOWER and it never returns:
# ath12k_mac_txpower_recalc() -> ath12k_wmi_pdev_set_param() blocks on the
# saturated WMI path, so mac80211 never builds the authentication frame.
python3 "$root/tools/bss-info-skip-txpower.py" "$DEST"
# r593: op 1 is INFO, so r592's trace means the second client wedges inside its
# first INFO (dev_open under rtnl_lock, then the handler under the wiphy lock).
# Stamp the stages so the log shows whether dev_open or the handler blocks.
python3 "$root/tools/control-stage-log.py" "$DEST"
# r594: the second client's INFO wedges inside dev_open, because the session
# close before it called dev_close() on a vdev r590 started in add_interface().
# Keep the netdev up across clients instead of re-entering op_start.
python3 "$root/tools/keep-netdev-open.py" "$DEST"
python3 "$root/tools/sheng-info-retry.py" "$DEST"
python3 "$root/tools/vdev-delete-diag.py" "$DEST"
# r603: r602 shows the vdev created, started and fw_started while the firmware
# neither transmits the authentication frame nor reports completion.  Clean the
# cache for DMA-to-device buffers the way arm64 dma_map_single() does, and dump
# the whole WMI_MGMT_TX_SEND command so the next round can tell a stale frame
# from a rejected command.
python3 "$root/tools/dma-cache-clean.py" "$DEST"
python3 "$root/tools/mgmt-tx-cmdbuf.py" "$DEST"
# r604: the r603 dump shows the MGMT_TX_SEND header claiming a 32-byte command
# while the frame TLV actually starts at 36, so the firmware reads an empty
# frame array and drops it without an error.  Take the length from the address
# the frame TLV really has, and print sizeof/offsetof to expose the layout.
python3 "$root/tools/mgmt-tx-tlv-len.py" "$DEST"
# r671: the host side of the auth frame is exhausted -- frame, alignment, vdev
# state, channel, TLV length and the DP/TCL hand-off are all ruled out, and the
# firmware answers WMI_MGMT_TX_SEND_CMDID with a bare completion that says
# nothing about acceptance.  Stop staring at the host and ask the firmware two
# questions it answers by itself:
#   diag-count-log   -- one line per 0x1d011 diagnostic event, plus a stamp
#                       printed right before the mgmt command is queued.
#                       Without the stamp a diag event cannot be placed on the
#                       console timeline, so "the firmware logged something
#                       while holding our frame" was indistinguishable from
#                       "the firmware logged startup noise" (r654/r655: all 96
#                       instrumented events were still pre-auth).  The full
#                       payload of the first event is printed once, because
#                       r654's "binary, no ASCII" verdict came from a truncated
#                       view of it.
#   stats-raw-dump   -- the words of WMI_UPDATE_STATS_EVENTID before parsing.
#                       r633/r634 read all-zero counters out of it and called
#                       them absent; a wrong TLV offset in the wifi7 layout
#                       produces exactly the same zeros, and the two read very
#                       differently.
# Both are observation only: no command is added, none is reordered, and
# ath12k_wmi_mgmt_send()'s tx_params_valid stays 0 in this round.
python3 "$root/tools/diag-count-log.py" "$DEST"
python3 "$root/tools/stats-raw-dump.py" "$DEST"
# r677: the pre-send counter snapshot.  Without a baseline the post-send
# snapshot cannot show which counters the four transmitted frames moved.
python3 "$root/tools/stats-pre-shot.py" "$DEST"
# r678: one snapshot per mgmt frame.  r677 saw two counters move by exactly 1
# while two frames went out; per-send snapshots say whether that is per-frame.
python3 "$root/tools/stats-per-send.py" "$DEST"

# r673: the two rounds above ended at the same place -- the host cannot see what
# the firmware decided about the frame.  Both remaining ways to ask it are
# driver-side and fit in one round:
#
#   dbglog-cfg         -- send WMI_DBGLOG_CFG_CMDID, which ath12k declares
#                         (wmi.h:585) and never sends, so the firmware has
#                         never been asked to emit its text log.  ath11k has the
#                         sender (ath11k/wmi.c:9167); this is the same command
#                         with LOG_LEVEL 1 and an all-ones module bitmap.
#   stats-tlv-walk     -- read WMI_UPDATE_STATS_EVENTID as the TLV chain it is
#                         (tag in bits 31:16, length in 15:0, wmi.h:79-80) and
#                         print every tag.  r672's first event walks as
#                         tag 0x46/len 60 then tag 0x11/len 240 holding 60 u32:
#                         the driver's puller expects a flat layout, which is
#                         why it reads zeros, not because the counters are gone.
#   dbglog-ascii       -- 0x1d003 / 0x1d005 fall through the switch at
#                         wmi.c:9935 with no handler; print their printable runs
#                         so the answered log is visible whatever its header.
#
# dbglog-cfg sends one command the driver never sent; nothing in the transmit
# path is touched, tx_params_valid stays 0.
python3 "$root/tools/dbglog-cfg.py" "$DEST"
python3 "$root/tools/stats-tlv-walk.py" "$DEST"
python3 "$root/tools/dbglog-ascii.py" "$DEST"
# r674: r673 sent LOG_LEVEL + MOD_ENABLE_BITMAP and the firmware accepted them
# (ret 0) but no 0x1d003/0x1d005 event ever arrived; the vdev-scoped
# parameters were never tried.  dbglog-vdev re-sends the full set
# (0x1, 0x2, 0x3, 0x5) from ath12k_wmi_mgmt_send, where the vdev is up.
# stats-tlv-walk is corrected to start the chain at skb->data + 0 -- the
# wmi_cmd_hdr is already pulled, so r673 walked into the first TLV.
python3 "$root/tools/dbglog-vdev.py" "$DEST"
# r675: the chip has never been proven to transmit anything ("frames 0 scans 0",
# DP TX rings at head 0).  A wildcard probe request injected through the same
# mgmt queue as auth makes the access point the witness: a probe response in the
# RX log proves the frame left the antenna, without a monitor card.
python3 "$root/tools/probe-req-inject.py" "$DEST"
# r676: a scan ran in r675 and no probe response appeared, but a passive scan
# sends no probe request at all.  Print the scan request so "no probe
# response" can be told apart from "probe was never sent".
python3 "$root/tools/scan-start-log.py" "$DEST"
# r680: let the firmware send its own broadcast probes.  A probe response would
# prove the transmit path works below mgmt_tx, which every WMI frame so far has not.
python3 "$root/tools/scan-force-probe.py" "$DEST"
# r682: pdev counters on every scan event.  The scan sent no probe response even
# with the broadcast-probe bit set; a counter that moves during the scan says the
# firmware did transmit, a frozen set says its scan engine sent nothing either.
python3 "$root/tools/stats-on-scan.py" "$DEST"
# r684: the rings we receive on were programmed with pkt_filter_flags0/1 = 0,
# so no probe response could ever reach the log.  Widen both bitmaps and the
# forced-probe scan finally answers the transmit question.
python3 "$root/tools/rx-mgmt-filter.py" "$DEST"
# r685: the monitor on the AP channel caught 21,946 frames and not one auth frame,
# while the same phone under MIUI does transmit Authentication on 5 GHz.  The one
# field we hand the firmware that is provably wrong-looking is chanfreq: upstream
# only fills it during remain-on-channel, so our command says "transmit on 0 MHz".
# Substitute the vif's channel centre frequency when it is zero and print which
# branch ran, so the next boot log shows what the firmware was actually told.
python3 "$root/tools/mgmt-send-freq.py" "$DEST"
# r688: r686 proved nothing in the driver knows a channel when we build the
# management TX command.  The only place it ever exists is the ctx that
# ath12k_mac_vdev_start_restart() receives, so stash it there and let the
# fallback chain above read it as the last resort.
python3 "$root/tools/vdev-freq-stash.py" "$DEST"
# r689: r688 fixed the channel and nothing changed, while the same handset on
# Android transmits fine.  So the question is upstream: does the driver think
# this vdev is up, and does it have any peer at all?  Read-only dump.
python3 "$root/tools/mac-state-dump.py" "$DEST"
# r690: the peer create went out before the vdev was up and firmware never
# answered it.  Retry it right after the vdev is marked up.
python3 "$root/tools/peer-recreate.py" "$DEST"
# mgmt-tx-state (r692) -- every mgmt send prints num_tx_chains /
#   cfg_tx_chainmask / cfg_rx_chainmask / vdev up, and mac_start pushes
# WMI_PDEV_PARAM_TX_CHAIN_MASK once.  A zero or stale transmit chain mask is
# the cheapest remaining explanation for "the firmware accepts the frame,
# never posts a completion, and nothing radiates".
python3 "$root/tools/mgmt-tx-state.py" "$DEST"
# r696: does the driver itself still believe a management frame is outstanding?
# Nothing in this port times a pending mgmt frame out; upstream mac80211 does it
# through the tx status path.  Record each desc_id with a timestamp, clear it in
# the completion handler, and report entries older than 500 ms on the next send.
# A stall line proves the driver also thinks the frame was never transmitted.
python3 "$root/tools/mgmt-stall-probe.py" "$DEST"
# r698: "NWDIAG vdev up early ... up 0 aidset 0" was read as firmware state, but
# the `up` field is sampled before this patch assigns it and `aidset` was the
# literal 0U.  Decode WMI_VDEV_UP where it is actually encoded (wmi.c: one choke
# point for the r651 poke, ath12k_bss_assoc() and the vendor paths) and log the
# bss_info_changed mask, so we learn whether BSS_CHANGED_ASSOC ever reaches the
# driver at all.  Print-only; no control flow changes.
python3 "$root/tools/vdevup-log.py" "$DEST"
# r702: the descriptor is built from dp_link_vif: bank_id selects a TCL bank
# register at 0x00a4408c + 4*bank_id, and that register holds the encapsulation,
# address-search and vdev-check bits.  Print the context and read the register
# for the first four frames.  A zero config on the bank in use means the
# hardware has nothing to route the frame with - a silent drop, no completion.
python3 "$root/tools/tx-bank-log.py" "$DEST"
python3 "$root/tools/txpower-log.py" "$DEST"
python3 "$root/tools/rf-streams-log.py" "$DEST"
python3 "$root/tools/mgmt-send-id-log.py" "$DEST"
NW_SKIP_SOURCE_LOCK=1 python3 "$DEST/tools/fetch-sources.py" --check

stage 'prepare.sh'
(cd "$DEST" && NW_SKIP_SOURCE_LOCK=1 bash tools/prepare.sh)
# r714: the QMI probes must land on the *prepared* copy.  9999-stage-ath12k.sh
# maps out/ath12k-src/qmi.c to bsd/fuxi_ath12k/out/ath12k-src/fxa_qmi.c and the
# build compiles that, never deps/linux/.../ath12k/qmi.c, so patching before
# prepare.sh patches a file nothing reads.
python3 "$root/tools/qmi-bdf-log.py" "$DEST"
python3 "$root/tools/stack-entry-log.py" "$DEST"
python3 "$root/tools/wmi-event-trace.py" "$DEST"
python3 "$root/tools/misc-record-dump.py" "$DEST"
echo "pinned=$(find "$DEST/out/pinned" -type l | wc -l | tr -d ' ') ath12k=$(find "$DEST/out/ath12k-src" -type l | wc -l | tr -d ' ') mac80211=$(find "$DEST/out/mac80211" -type l | wc -l | tr -d ' ') cfg80211=$(find "$DEST/out/cfg80211" -type l | wc -l | tr -d ' ')"



