#!/usr/bin/env python3
"""Audit Hunspell Turkish dictionaries and run trspell-10 benchmark when hunspell is available."""

import argparse
import csv
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KEY_DIRECTIVES = (
    "LANG", "SET", "TRY", "FLAG", "ICONV", "OCONV",
    "KEY", "MAP", "REP", "BREAK", "WORDCHARS", "NOSUGGEST",
    "KEEPCASE", "CHECKSHARPS", "COMPOUNDRULE", "COMPOUNDFLAG",
)
CIRCUMFLEX_CHARS = set("âîûÂÎÛ")
TURKISH_UPPER = set("ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZ")


def audit_aff(aff_path):
    counts = {}
    sfx_rules = 0
    sfx_flags = 0
    pfx_flags = 0
    with open(aff_path, encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            head = stripped.split()[0]
            if head == "SFX":
                parts = stripped.split()
                if len(parts) >= 4 and parts[2] in ("Y", "N") and parts[3].isdigit():
                    sfx_flags += 1
                else:
                    sfx_rules += 1
            elif head == "PFX":
                parts = stripped.split()
                if len(parts) >= 4 and parts[2] in ("Y", "N") and parts[3].isdigit():
                    pfx_flags += 1
            elif head in KEY_DIRECTIVES:
                counts[head] = counts.get(head, 0) + 1
    return {
        "bytes": aff_path.stat().st_size,
        "sfx_flags": sfx_flags,
        "sfx_rules": sfx_rules,
        "pfx_flags": pfx_flags,
        "directives": counts,
    }


def audit_dic(dic_path):
    entries = 0
    with_flags = 0
    total_flag_refs = 0
    max_flags = 0
    max_line_len = 0
    uppercase = 0
    circumflex = 0
    apostrophe = 0

    with open(dic_path, encoding="utf-8") as f:
        for idx, raw_line in enumerate(f):
            line = raw_line.rstrip("\r\n")
            if idx == 0 and line.isdigit():
                continue
            if not line:
                continue
            entries += 1
            if len(line) > max_line_len:
                max_line_len = len(line)
            if "/" in line:
                word, flags = line.split("/", 1)
                n_flags = len(flags.split(",")) if flags else 0
                if n_flags:
                    with_flags += 1
                    total_flag_refs += n_flags
                    if n_flags > max_flags:
                        max_flags = n_flags
            else:
                word = line
            if word and word[0] in TURKISH_UPPER:
                uppercase += 1
            if any(ch in CIRCUMFLEX_CHARS for ch in word):
                circumflex += 1
            if "'" in word or "\u2019" in word:
                apostrophe += 1

    return {
        "bytes": dic_path.stat().st_size,
        "entries": entries,
        "with_flags": with_flags,
        "avg_flags": (total_flag_refs / with_flags) if with_flags else 0.0,
        "max_flags": max_flags,
        "max_line_len": max_line_len,
        "total_flag_refs": total_flag_refs,
        "uppercase": uppercase,
        "circumflex": circumflex,
        "apostrophe": apostrophe,
    }


def run_hunspell_bench(hunspell_bin, dic_path, aff_path, dataset_path):
    rows = []
    with open(dataset_path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            inp = (row.get("input") or "").strip()
            gold = (row.get("gold") or "").strip()
            if inp:
                rows.append((gold, inp))

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        dic_stem = tmp_dir / "tr_TR"
        shutil.copy2(dic_path, dic_stem.with_suffix(".dic"))
        shutil.copy2(aff_path, dic_stem.with_suffix(".aff"))

        inp_text = "\n".join(inp for _, inp in rows) + "\n"
        proc = subprocess.run(
            [hunspell_bin, "-d", str(dic_stem), "-a"],
            input=inp_text,
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=True,
        )

    outputs = []
    for line in proc.stdout.splitlines():
        if not line or line.startswith("@"):
            continue
        if line[0] in ("*", "+", "-", "#", "&"):
            outputs.append(line)

    tp = fp = fn = tn = corr_ok = corr_tot = 0
    for (gold, inp), out in zip(rows, outputs):
        is_err = bool(gold)
        flagged = out[0] in ("&", "#")
        if is_err and flagged:
            tp += 1
            corr_tot += 1
            if out[0] == "&" and ":" in out:
                sugs = [s.strip() for s in out.split(":", 1)[1].split(",")]
                if gold in sugs:
                    corr_ok += 1
        elif is_err and not flagged:
            fn += 1
        elif not is_err and flagged:
            fp += 1
        else:
            tn += 1

    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    corr = corr_ok / corr_tot if corr_tot else 0.0
    return {
        "total": len(rows),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": prec, "recall": rec, "f1": f1,
        "correction_any": corr,
    }


def main():
    parser = argparse.ArgumentParser(description="Audit/benchmark Turkish Hunspell dictionaries")
    parser.add_argument(
        "--dic",
        action="append",
        required=True,
        help="LABEL=PATH_TO_DIC:PATH_TO_AFF",
    )
    parser.add_argument("--dataset", type=Path, default=None, help="Path to trspell10.csv")
    args = parser.parse_args()

    hunspell_bin = shutil.which("hunspell")
    for spec in args.dic:
        label, paths = spec.split("=", 1)
        dic_s, aff_s = paths.split(":", 1)
        dic_p, aff_p = Path(dic_s), Path(aff_s)
        d = audit_dic(dic_p)
        a = audit_aff(aff_p)
        present = [k for k in KEY_DIRECTIVES if k in a["directives"]]
        missing = [k for k in ("ICONV", "OCONV", "KEY", "MAP", "REP", "WORDCHARS", "BREAK") if k not in a["directives"]]
        print(f"=== {label} ({dic_p}) ===")
        print(f"  Sizes:      dic={d['bytes'] / 1024 / 1024:.2f} MB, aff={a['bytes'] / 1024:.1f} KB")
        print(f"  Entries:    {d['entries']:,} (with flags: {d['with_flags']:,}, avg flags: {d['avg_flags']:.1f}, max flags: {d['max_flags']:,}, max line: {d['max_line_len']:,} chars)")
        print(f"  Affixes:    SFX flags={a['sfx_flags']:,}, SFX rules={a['sfx_rules']:,}, PFX flags={a['pfx_flags']:,}")
        print(f"  Coverage:   uppercase={d['uppercase']:,}, circumflex={d['circumflex']:,}, apostrophe={d['apostrophe']:,}")
        print(f"  Directives: present={present}")
        print(f"  Missing:    {missing}")

        if args.dataset and args.dataset.exists():
            if hunspell_bin:
                res = run_hunspell_bench(hunspell_bin, dic_p, aff_p, args.dataset)
                print(
                    f"  trspell10:  P={res['precision']*100:.2f}% R={res['recall']*100:.2f}% "
                    f"F1={res['f1']*100:.2f}% corr@any={res['correction_any']*100:.2f}% "
                    f"(n={res['total']})"
                )
            else:
                print("  trspell10:  SKIPPED (hunspell CLI binary not installed in PATH)")
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
