#!/usr/bin/env python3
"""Print where the in-kernel ath12k bring-up actually goes.

An earlier round proved this kernel never calls ath12k_qmi_* (the probes in
qmi.c print nothing), so the question moved one level up: does the stack even
reach its own PCI probe, and does ath12k_core_init get as far as the QMI
service? These five prints answer that in one boot. Print-only; no behaviour
changes.

usage: stack-entry-log.py /path/to/Ath12kWifi [--dry-run]
"""
import sys
from pathlib import Path

ENTRY = '''\tpr_info("NWDIAG stack pci init entry\\n");\n'''
PROBE7 = '''\tpr_info("NWDIAG stack wifi7 probe ven %#x dev %#x\\n", pdev->vendor, pdev->device);\n'''
PROBEP = '''\tpr_info("NWDIAG stack pci probe ven %#x dev %#x\\n", pdev->vendor, pdev->device);\n'''
COREE = '''\tath12k_info(ab, "NWDIAG stack core init entry\\n");\n'''
QMIN = '''\tath12k_info(ab, "NWDIAG stack core: qmi_init_service next\\n");\n'''

EDITS = [
    ('out/ath12k-src/wifi7/pci.c',
     '\tint ret;\n\n\tret = ath12k_pci_register_driver(ATH12K_DEVICE_FAMILY_WIFI7,',
     '\tint ret;\n\n' + ENTRY + '\tret = ath12k_pci_register_driver(ATH12K_DEVICE_FAMILY_WIFI7,'),
    ('out/ath12k-src/wifi7/pci.c',
     '\tab = pci_get_drvdata(pdev);\n\tif (!ab)',
     PROBE7 + '\tab = pci_get_drvdata(pdev);\n\tif (!ab)'),
    ('out/ath12k-src/pci.c',
     '\tab = ath12k_core_alloc(&pdev->dev, sizeof(*ab_pci), ATH12K_BUS_PCI);',
     PROBEP + '\tab = ath12k_core_alloc(&pdev->dev, sizeof(*ab_pci), ATH12K_BUS_PCI);'),
    ('out/ath12k-src/core.c',
     'int ath12k_core_init(struct ath12k_base *ab)\n{\n\tstruct ath12k_hw_group *ag;',
     'int ath12k_core_init(struct ath12k_base *ab)\n{\n' + COREE + '\tstruct ath12k_hw_group *ag;'),
    ('out/ath12k-src/core.c',
     '\tret = ath12k_qmi_init_service(ab);',
     QMIN + '\tret = ath12k_qmi_init_service(ab);'),
]

DEPS = 'deps/linux/drivers/net/wireless/ath/ath12k'


def resolve(dest, rel):
    """Prefer the staged copy, fall back to the pinned Linux tree it links to.

    out/ath12k-src is a symlink farm over deps/linux, so in the CI tree both
    names reach the same file. The selftest replays this tool on a copy where
    prepare.sh never ran, and there only the deps path exists."""
    staged = dest / rel
    if staged.is_file():
        return staged
    tail = rel.split('out/ath12k-src/', 1)[-1]
    fallback = dest / DEPS / tail
    return fallback if fallback.is_file() else staged


def main():
    dest = Path(sys.argv[1]).resolve()
    dry = '--dry-run' in sys.argv
    failed = 0
    for rel, old, new in EDITS:
        path = resolve(dest, rel)
        if not path.is_file():
            print(f'MISSING {rel}')
            failed += 1
            continue
        text = path.read_text()
        if new in text:
            print(f'SKIP {rel} already patched')
            continue
        count = text.count(old)
        if count != 1:
            print(f'ANCHOR {rel} count={count}')
            failed += 1
            continue
        if not dry:
            path.write_text(text.replace(old, new, 1))
        print(f'PATCHED {rel}')
    print('STACK_ENTRY_LOG_OK' if not failed else f'STACK_ENTRY_LOG_FAILED {failed}')
    return 1 if failed else 0

if __name__ == '__main__':
    sys.exit(main())