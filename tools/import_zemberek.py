#!/usr/bin/env python3
"""Extract clean, high-value Turkish word banks from zemberek-src (Apache-2.0).

Outputs (inside libreoffice-tr/data/):
  - tr_circumflex_zemberek.tsv  (modern TDK + older Ottoman circumflex words)
  - tr_zemberek_core.tsv        (missing core Turkish roots from master-dictionary.dict)
  - tr_zemberek_proper.txt      (missing Turkish locations, person names, proper nouns)

Strictly excludes any old_form listed in data/tdk_sync.tsv and never modifies
zemberek-src/.
"""

import argparse
from pathlib import Path

VOWELS_BACK_UNR = set("aıâ")
VOWELS_BACK_RND = set("ouû")
VOWELS_FRONT_UNR = set("eiî")
VOWELS_FRONT_RND = set("öü")
ALL_VOWELS = VOWELS_BACK_UNR | VOWELS_BACK_RND | VOWELS_FRONT_UNR | VOWELS_FRONT_RND
TURKISH_ALPHA_LOWER = set("abcçdefgğhıijklmnoöprsştuüvyzâîû")
TURKISH_ALPHA_UPPER = set("ABCÇDEFGĞHIİJKLMNOÖPRSŞTUÜVYZÂÎÛ")
TURKISH_ALPHA = TURKISH_ALPHA_LOWER | TURKISH_ALPHA_UPPER


def tr_lower(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def is_clean_alpha(w):
    return bool(w) and all(ch in TURKISH_ALPHA for ch in w)


def infer_class(word, attrs=""):
    """Conservatively infer a build_spellcheck.py SFX class from word + Zemberek attrs."""
    if word.endswith(("mak", "mek")) and len(word) > 4:
        return "invar"
    if "P:Adv" in attrs or "P:Conj" in attrs or "P:Interj" in attrs or "P:Postp" in attrs:
        return "invar"

    # Find last vowel.
    last_v = None
    for ch in reversed(tr_lower(word)):
        if ch in ALL_VOWELS:
            last_v = ch
            break
    if last_v is None:
        return "invar"

    # Circumflex -î (nispet) words take front vowel harmony and -lik/-leşme/-leştir.
    if word.endswith("î"):
        return "nispet_i"

    # Respect InverseHarmony tag (front vowel harmony even after back vowel).
    inv = "InverseHarmony" in attrs
    no_voicing = "NoVoicing" in attrs or word.endswith("î")
    ends_v = tr_lower(word[-1]) in ALL_VOWELS

    if ends_v:
        if (last_v in VOWELS_FRONT_UNR or last_v in VOWELS_FRONT_RND) or inv:
            return "noun_e_v"
        return "noun_av"

    last_c = tr_lower(word[-1])
    if inv or last_v in VOWELS_FRONT_UNR:
        if not no_voicing and last_c == "p":
            return "noun_e_p"
        if not no_voicing and last_c == "ç":
            return "noun_e_c"
        return "noun_e"
    if last_v in VOWELS_FRONT_RND:
        return "noun_e_u"
    if last_v in VOWELS_BACK_RND:
        return "noun_u"
    # Back unrounded (a, ı, â)
    if not no_voicing and last_c == "t":
        return "noun_a_t"
    if not no_voicing and last_c == "p":
        return "noun_a_p"
    if not no_voicing and last_c == "k":
        return "noun_a_k"
    return "noun_a"


def load_base_index(dic_path, aff_path):
    sfx = {}
    with open(aff_path, encoding="utf-8") as f:
        for line in f:
            p = line.split()
            if len(p) == 5 and p[0] == "SFX" and p[2] == "0" and p[4] == ".":
                sfx[p[1]] = p[3]
    roots = {}
    with open(dic_path, encoding="utf-8") as f:
        next(f)
        for line in f:
            line = line.rstrip("\r\n")
            if "/" in line:
                w, fl = line.split("/", 1)
                roots[w] = set(fl.split(","))
            elif line:
                roots[line] = set()
    return roots, sfx


def has_word(word, roots, sfx):
    if word in roots and "60099" not in roots[word]:
        return True
    lw = tr_lower(word)
    if lw in roots and "60099" not in roots[lw] and "60097" not in roots[lw]:
        return True
    for base in (word, lw):
        for i in range(1, len(base)):
            st = base[:i]
            fls = roots.get(st)
            if fls and "60099" not in fls:
                if base == lw and "60097" in fls:
                    continue
                suf = base[i:]
                if any(sfx.get(fl) == suf for fl in fls):
                    return True
    return False


def main():
    parser = argparse.ArgumentParser(description="Extract curated word banks from zemberek-src")
    parser.add_argument("--zemberek", type=Path, default=Path("../other/zemberek-src"))
    parser.add_argument("--base-dic", type=Path, default=Path("upstream/hunspell-tr/tr_TR.dic"))
    parser.add_argument("--base-aff", type=Path, default=Path("upstream/hunspell-tr/tr_TR.aff"))
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args()

    z = args.zemberek
    dd = args.data_dir

    # Load forbidden old forms from data/tdk_sync.tsv & existing curated circumflexes.
    forbidden = set()
    for line in (dd / "tdk_sync.tsv").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            old_f = s.split("\t")[0]
            forbidden.add(old_f)
            forbidden.add(tr_lower(old_f))

    existing_circ = set()
    for line in (dd / "tr_circumflex.tsv").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            existing_circ.add(s.split("\t")[0])

    existing_acr = set()
    for line in (dd / "tr_acronyms.tsv").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            existing_acr.add(s.split("\t")[0])

    roots, sfx = load_base_index(args.base_dic, args.base_aff)

    # 1. Circumflex words (modern + older Ottoman/literary)
    circ_entries = {}
    for rel, tag in (
        ("data/vocabulary/words-with-circumflex.txt", "zemberek-modern"),
        ("data/vocabulary/words-with-circumflex-obsolete.txt", "zemberek-ottoman"),
    ):
        for line in (z / rel).read_text(encoding="utf-8").splitlines():
            w = line.strip()
            if not w or w.startswith("#") or not is_clean_alpha(w):
                continue
            if w in forbidden or tr_lower(w) in forbidden or w in existing_circ or w in circ_entries:
                continue
            if w in roots:
                continue
            circ_entries[w] = (infer_class(w), tag)

    circ_out = dd / "tr_circumflex_zemberek.tsv"
    with open(circ_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Extracted from ahmetaa/zemberek-nlp (Apache-2.0) — modern + older Ottoman circumflexes.\n")
        f.write("# Format: word<TAB>class<TAB>source\n")
        for w in sorted(circ_entries):
            cls, tag = circ_entries[w]
            f.write(f"{w}\t{cls}\t{tag}\n")

    # Known typos / non-TDK fused spellings / raw English found during audit of master-dictionary.dict.
    skip_core = {
        "afedersin", "afedersinin", "ardarda", "apartopar", "çöğunlukla",
        "önyüz", "akılalmaz", "avane", "anchorman", "arkabahçe", "altsoy",
    }

    # 2. Core missing Turkish words from master-dictionary.dict
    core_entries = {}
    for line in (z / "morphology/src/main/resources/tr/master-dictionary.dict").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if "[" in s:
            w, attrs = s.split("[", 1)
            w = w.strip()
            attrs = attrs.rstrip("]")
        else:
            w, attrs = s, ""
        if any(skip in attrs for skip in ("P:Punc", "P:Dup", "P:Abbrv", "P:Prop", "P:Time", "P:Num", "P:Interj")):
            continue
        if not is_clean_alpha(w) or len(w) < 2 or w in skip_core:
            continue
        if w in forbidden or tr_lower(w) in forbidden:
            continue
        if w in existing_circ or w in circ_entries or w in core_entries:
            continue
        if has_word(w, roots, sfx):
            continue
        # Only add lowercase common words (proper nouns handled below).
        if w[0] in TURKISH_ALPHA_UPPER:
            continue
        # Skip single-token verbs that are bare inflections? master-dict stores citation forms (-mak/-mek).
        cls = infer_class(w, attrs)
        core_entries[w] = (cls, attrs or "zemberek-master")

    core_out = dd / "tr_zemberek_core.tsv"
    with open(core_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Extracted from ahmetaa/zemberek-nlp master-dictionary.dict (Apache-2.0).\n")
        f.write("# Format: word<TAB>class<TAB>source_attrs\n")
        for w in sorted(core_entries):
            cls, attrs = core_entries[w]
            f.write(f"{w}\t{cls}\t{attrs}\n")

    # 3. Proper nouns: locations-tr.dict + person-names.dict + proper.dict
    # Keep strictly clean capitalized single-token Turkish names.
    proper_set = set()
    for rel in (
        "morphology/src/main/resources/tr/proper.dict",
        "morphology/src/main/resources/tr/person-names.dict",
        "morphology/src/main/resources/tr/locations-tr.dict",
    ):
        for line in (z / rel).read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            w = s.split("[", 1)[0].strip()
            if not is_clean_alpha(w) or len(w) < 2:
                continue
            if w[0] not in TURKISH_ALPHA_UPPER:
                continue
            # Filter noisy ALL-CAPS entries (acronyms live in tr_acronyms.tsv)
            if len(w) >= 2 and w.isupper():
                continue
            if w in forbidden or tr_lower(w) in forbidden or w in existing_acr:
                continue
            if w in roots:
                continue
            proper_set.add(w)

    proper_out = dd / "tr_zemberek_proper.txt"
    with open(proper_out, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Extracted from ahmetaa/zemberek-nlp proper/person-names/locations-tr (Apache-2.0).\n")
        f.write("# Added with KEEPCASE (60097); apostrophe inflections handled via BREAK ' + NOSUGGEST.\n")
        for w in sorted(proper_set):
            f.write(f"{w}\n")

    print(
        f"Extracted from Zemberek: "
        f"circumflex={len(circ_entries):,} -> {circ_out}, "
        f"core={len(core_entries):,} -> {core_out}, "
        f"proper={len(proper_set):,} -> {proper_out}"
    )


if __name__ == "__main__":
    main()
