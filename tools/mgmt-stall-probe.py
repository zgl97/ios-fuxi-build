#!/usr/bin/env python3
"""r696: report management frames that never got a TX completion.

r670-r695 established that the firmware accepts every WMI_MGMT_TX_SEND_CMDID
(ret 0), never reports a completion, and never puts a frame on air.  What we
could not tell from those traces is whether the driver itself still believes
the frame is outstanding, because nothing in the port ever times a pending
management frame out -- upstream relies on mac80211's tx status path for that.

This adds the timer-free equivalent: every send records its desc_id with a
timestamp, the completion handler clears the matching entry, and the next send
reports any entry older than STALL_MS that is still outstanding.

Both halves live in wmi.c, so the bookkeeping is one translation unit.
"""

import sys

STALL_MS = 500

MARK = "NWDIAG mgmt stall desc"

GLOBALS_ANCHOR = """int ath12k_wmi_mgmt_send(struct ath12k_link_vif *arvif, u32 buf_id,
"""

GLOBALS = """#define NW_MGMT_PEND_SLOTS 16
struct nw_mgmt_pend {
\tu32 desc;
\tunsigned long stamp;
\tbool stale;
};
static struct nw_mgmt_pend nw_mgmt_pend[NW_MGMT_PEND_SLOTS];
static unsigned int nw_mgmt_pend_next;

static void nw_mgmt_stall_scan(struct ath12k *ar)
{
\tunsigned long now = jiffies;
\tunsigned int i;

\tfor (i = 0; i < NW_MGMT_PEND_SLOTS; i++) {
\t\tif (!nw_mgmt_pend[i].desc || nw_mgmt_pend[i].stale)
\t\t\tcontinue;
\t\tif (now - nw_mgmt_pend[i].stamp < HZ / 2)
\t\t\tcontinue;
\t\tnw_mgmt_pend[i].stale = true;
\t\tath12k_info(ar->ab, "NWDIAG mgmt stall desc %%u age_j %%lu\\n",
\t\t\t    nw_mgmt_pend[i].desc,
\t\t\t    now - nw_mgmt_pend[i].stamp);
\t}
}

static void nw_mgmt_stall_record(struct ath12k *ar, u32 desc)
{
\tnw_mgmt_stall_scan(ar);
\tnw_mgmt_pend[nw_mgmt_pend_next].desc = desc;
\tnw_mgmt_pend[nw_mgmt_pend_next].stamp = jiffies;
\tnw_mgmt_pend[nw_mgmt_pend_next].stale = false;
\tnw_mgmt_pend_next = (nw_mgmt_pend_next + 1) %% NW_MGMT_PEND_SLOTS;
}

static void nw_mgmt_stall_clear(u32 desc)
{
\tunsigned int i;

\tfor (i = 0; i < NW_MGMT_PEND_SLOTS; i++) {
\t\tif (nw_mgmt_pend[i].desc != desc)
\t\t\tcontinue;
\t\tnw_mgmt_pend[i].desc = 0;
\t\tnw_mgmt_pend[i].stale = false;
\t}
}

"""

SEND_ANCHOR = "\tret = ath12k_wmi_cmd_send(wmi, skb, WMI_MGMT_TX_SEND_CMDID);\n"
SEND_INSERT = """\tif (!ret)
\t\tnw_mgmt_stall_record(ar, buf_id);
"""

COMP_ANCHOR = "\tspin_lock_bh(&ar->txmgmt_idr_lock);\n\tmsdu = idr_find(&ar->txmgmt_idr, desc_id);\n"
COMP_INSERT = "\tnw_mgmt_stall_clear(desc_id);\n"


def wmi_path(root):
    import os
    for cand in (os.path.join(root, "wmi.c"),
                 os.path.join(root, "deps", "linux", "drivers", "net",
                              "wireless", "ath", "ath12k", "wmi.c")):
        if os.path.exists(cand):
            return cand
    raise SystemExit("FAIL wmi.c not found under %s" % root)


def patch(text, anchor, insert, after=True):
    n = text.count(anchor)
    if n != 1:
        raise SystemExit("FAIL anchor count %d for %r" % (n, anchor[:60]))
    return text.replace(anchor, anchor + insert if after else insert + anchor), 1


def main(root):
    path = wmi_path(root)
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if MARK in text:
        print("mgmt-stall-probe: already patched")
        return 0

    text, _ = patch(text, GLOBALS_ANCHOR, GLOBALS, after=False)
    text, _ = patch(text, SEND_ANCHOR, SEND_INSERT, after=True)
    text, _ = patch(text, COMP_ANCHOR, COMP_INSERT, after=False)

    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print("mgmt-stall-probe: patched %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
