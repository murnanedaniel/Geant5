#!/usr/bin/env python3
"""Cases for --em-settings of stack/ddsim_golden.py: which texts are refused, and what the others give."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "stack"))
from ddsim_golden import em_settings

REFUSED = ["%s=%s%s" % (k, v, more) for k, more in (("emin", ",born=1"), ("emin", ""), ("deep_eb", ""), ("born_he", ""), ("factor", ",deep_eb=0.3"), ("ecal_cut", ""), ("cut", ""), ("msc_factor", ""))
           for v in ("nan", "inf", "-inf", "-0.1")] + ["factor=0,deep_eb=0.3", "deep_eb=0.3,born=1", "deep_eb=0.3,emin=0.3", "other=1"]


def main():
    wrong = []
    for text in REFUSED:
        try:
            em_settings(text)
            wrong.append(text)
        except SystemExit:
            pass
    em, drop, chosen = em_settings("emin=0.3,born=1")
    if (em["emin"], em["born"], chosen) != (0.3, 1, set()):
        wrong.append("born2")
    em, drop, chosen = em_settings("deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3")
    if [drop["deep_" + c] for c in ("eb", "ee", "hb", "he")] != [0.3] * 4 or any(drop["born_" + c] for c in ("eb", "ee", "hb", "he")) or em["born"] or em["emin"] or len(chosen) != 4:
        wrong.append("safe03")
    if em_settings("print")[2]:
        wrong.append("print")
    print("%d cases, wrong: %s" % (len(REFUSED) + 3, ", ".join(wrong) or "none"))
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
