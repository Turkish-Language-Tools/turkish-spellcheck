#!/usr/bin/env python3
"""Build an enhanced Turkish Hunspell dictionary (tr_TR.aff / tr_TR.dic).

Takes the MPL-2.0 tdd-ai/hunspell-tr snapshot untouched and deterministically
layers on:
  1. Missing Hunspell directives: ICONV, KEY (Turkish Q & F), MAP (diacritics),
     REP (high-precision Turkish typos), BREAK, KEEPCASE, NOSUGGEST, FORBIDDENWORD.
  2. Curated TDK circumflex (â, î, û) words with exact vowel/consonant harmony SFX.
  3. TDK 2023+ updates (ünvan, kayyım, yakantop, Doğubayazıt).
  4. Turkish & international uppercase acronyms (KEEPCASE) so lowercase typos stay flagged.
  5. Missing standalone Turkish apostrophe-suffix fragments (NOSUGGEST) so
     ProperNoun'suffix works for EVERY proper noun when LibreOffice splits on '.
  6. FORBIDDENWORD flags on unambiguous typo leaks (yada, tükçe, deyil).
"""

import argparse
import re
from pathlib import Path

FLAG_KEEPCASE = "60097"
FLAG_NOSUGGEST = "60098"
FLAG_FORBIDDEN = "60099"

# Reusable Turkish inflectional SFX classes (well above TDD's max flag 59265).
SFX_CLASSES = {
    "noun_a": (
        "60000",
        [
            ("0", "ı", "."), ("0", "ım", "."), ("0", "ın", "."), ("0", "ımda", "."),
            ("0", "ında", "."), ("0", "ımca", "."), ("0", "a", "."), ("0", "dan", "[^çfhkpsşt]"),
            ("0", "da", "[^çfhkpsşt]"), ("0", "dır", "[^çfhkpsşt]"), ("0", "dı", "[^çfhkpsşt]"),
            ("0", "tan", "[çfhkpsşt]"), ("0", "ta", "[çfhkpsşt]"), ("0", "tır", "[çfhkpsşt]"),
            ("0", "tı", "[çfhkpsşt]"), ("0", "la", "."), ("0", "lar", "."), ("0", "ları", "."),
            ("0", "ların", "."), ("0", "lara", "."), ("0", "larda", "."), ("0", "lardan", "."),
            ("0", "larla", "."), ("0", "lı", "."), ("0", "lık", "."), ("0", "lığı", "."),
            ("0", "sız", "."), ("0", "sızlık", "."), ("0", "ca", "[^çfhkpsşt]"),
            ("0", "ça", "[çfhkpsşt]"), ("0", "daki", "[^çfhkpsşt]"), ("0", "taki", "[çfhkpsşt]"),
            ("0", "mış", "."), ("0", "sa", "."), ("0", "ken", "."),
        ],
    ),
    "noun_a_t": (
        "60001",
        [
            ("t", "dı", "t"), ("t", "dım", "t"), ("t", "dın", "t"), ("t", "da", "t"),
            ("t", "dına", "t"), ("t", "dını", "t"), ("t", "dının", "t"), ("t", "dında", "t"),
            ("t", "dından", "t"), ("0", "ta", "t"), ("0", "tan", "t"), ("0", "tır", "t"),
            ("0", "tı", "t"), ("0", "la", "t"), ("0", "lar", "t"), ("0", "ları", "t"),
            ("0", "ların", "t"), ("0", "lara", "t"), ("0", "larda", "t"), ("0", "lardan", "t"),
            ("0", "larla", "t"), ("0", "lı", "t"), ("0", "sız", "t"), ("0", "ça", "t"),
            ("0", "taki", "t"),
        ],
    ),
    "noun_a_p": (
        "60002",
        [
            ("p", "bı", "p"), ("p", "bım", "p"), ("p", "bın", "p"), ("p", "ba", "p"),
            ("p", "bına", "p"), ("p", "bını", "p"), ("p", "bının", "p"), ("p", "bında", "p"),
            ("p", "bından", "p"), ("0", "ta", "p"), ("0", "tan", "p"), ("0", "tır", "p"),
            ("0", "la", "p"), ("0", "lar", "p"), ("0", "ları", "p"), ("0", "ların", "p"),
            ("0", "lara", "p"), ("0", "larda", "p"), ("0", "lardan", "p"), ("0", "lı", "p"),
            ("0", "sız", "p"), ("0", "taki", "p"),
        ],
    ),
    "noun_av": (
        "60003",
        [
            ("0", "sı", "."), ("0", "sını", "."), ("0", "sına", "."), ("0", "sında", "."),
            ("0", "sından", "."), ("0", "sının", "."), ("0", "sıyla", "."), ("0", "m", "."),
            ("0", "n", "."), ("0", "yı", "."), ("0", "ya", "."), ("0", "nın", "."),
            ("0", "da", "."), ("0", "dan", "."), ("0", "yla", "."), ("0", "dır", "."),
            ("0", "lar", "."), ("0", "ları", "."), ("0", "ların", "."), ("0", "lara", "."),
            ("0", "larda", "."), ("0", "lardan", "."), ("0", "lı", "."), ("0", "sız", "."),
            ("0", "daki", "."), ("0", "ca", "."), ("0", "ymış", "."), ("0", "ysa", "."),
            ("0", "ydı", "."),
        ],
    ),
    "noun_e": (
        "60004",
        [
            ("0", "i", "."), ("0", "im", "."), ("0", "in", "."), ("0", "imde", "."),
            ("0", "inde", "."), ("0", "e", "."), ("0", "den", "[^çfhkpsşt]"),
            ("0", "de", "[^çfhkpsşt]"), ("0", "dir", "[^çfhkpsşt]"), ("0", "di", "[^çfhkpsşt]"),
            ("0", "ten", "[çfhkpsşt]"), ("0", "te", "[çfhkpsşt]"), ("0", "tir", "[çfhkpsşt]"),
            ("0", "ti", "[çfhkpsşt]"), ("0", "le", "."), ("0", "ler", "."), ("0", "leri", "."),
            ("0", "lerin", "."), ("0", "lere", "."), ("0", "lerde", "."), ("0", "lerden", "."),
            ("0", "lerle", "."), ("0", "li", "."), ("0", "lik", "."), ("0", "liği", "."),
            ("0", "siz", "."), ("0", "sizlik", "."), ("0", "ce", "[^çfhkpsşt]"),
            ("0", "çe", "[çfhkpsşt]"), ("0", "deki", "[^çfhkpsşt]"), ("0", "teki", "[çfhkpsşt]"),
            ("0", "miş", "."), ("0", "se", "."), ("0", "ken", "."),
        ],
    ),
    "noun_e_p": (
        "60005",
        [
            ("p", "bi", "p"), ("p", "bim", "p"), ("p", "bin", "p"), ("p", "be", "p"),
            ("p", "bine", "p"), ("p", "bini", "p"), ("p", "binin", "p"), ("p", "binde", "p"),
            ("p", "binden", "p"), ("0", "te", "p"), ("0", "ten", "p"), ("0", "tir", "p"),
            ("0", "le", "p"), ("0", "ler", "p"), ("0", "leri", "p"), ("0", "lerin", "p"),
            ("0", "lere", "p"), ("0", "lerde", "p"), ("0", "lerden", "p"), ("0", "li", "p"),
            ("0", "lik", "p"), ("0", "siz", "p"), ("0", "teki", "p"),
        ],
    ),
    "noun_e_v": (
        "60006",
        [
            ("0", "si", "."), ("0", "sini", "."), ("0", "sine", "."), ("0", "sinde", "."),
            ("0", "sinden", "."), ("0", "sinin", "."), ("0", "siyle", "."), ("0", "m", "."),
            ("0", "n", "."), ("0", "yi", "."), ("0", "ye", "."), ("0", "nin", "."),
            ("0", "de", "."), ("0", "den", "."), ("0", "yle", "."), ("0", "dir", "."),
            ("0", "ler", "."), ("0", "leri", "."), ("0", "lerin", "."), ("0", "lere", "."),
            ("0", "lerde", "."), ("0", "lerden", "."), ("0", "li", "."), ("0", "siz", "."),
            ("0", "deki", "."), ("0", "ce", "."), ("0", "ymiş", "."), ("0", "yse", "."),
            ("0", "ydi", "."),
        ],
    ),
    "noun_e_u": (
        "60007",
        [
            ("0", "ü", "."), ("0", "üm", "."), ("0", "ün", "."), ("0", "e", "."),
            ("0", "de", "[^çfhkpsşt]"), ("0", "den", "[^çfhkpsşt]"), ("0", "dür", "[^çfhkpsşt]"),
            ("0", "te", "[çfhkpsşt]"), ("0", "ten", "[çfhkpsşt]"), ("0", "tür", "[çfhkpsşt]"),
            ("0", "le", "."), ("0", "ler", "."), ("0", "leri", "."), ("0", "lerin", "."),
            ("0", "lere", "."), ("0", "lerde", "."), ("0", "lerden", "."), ("0", "lü", "."),
            ("0", "lük", "."), ("0", "süz", "."), ("0", "deki", "[^çfhkpsşt]"), ("0", "teki", "[çfhkpsşt]"),
        ],
    ),
    "noun_u": (
        "60008",
        [
            ("0", "u", "."), ("0", "um", "."), ("0", "un", "."), ("0", "a", "."),
            ("0", "da", "[^çfhkpsşt]"), ("0", "dan", "[^çfhkpsşt]"), ("0", "dur", "[^çfhkpsşt]"),
            ("0", "ta", "[çfhkpsşt]"), ("0", "tan", "[çfhkpsşt]"), ("0", "tur", "[çfhkpsşt]"),
            ("0", "la", "."), ("0", "lar", "."), ("0", "ları", "."), ("0", "ların", "."),
            ("0", "lara", "."), ("0", "larda", "."), ("0", "lardan", "."), ("0", "lu", "."),
            ("0", "luk", "."), ("0", "suz", "."), ("0", "daki", "[^çfhkpsşt]"), ("0", "taki", "[çfhkpsşt]"),
        ],
    ),
    "nispet_i": (
        "60009",
        [
            ("0", "si", "."), ("0", "yi", "."), ("0", "ye", "."), ("0", "nin", "."),
            ("0", "de", "."), ("0", "den", "."), ("0", "yle", "."), ("0", "dir", "."),
            ("0", "ler", "."), ("0", "leri", "."), ("0", "lik", "."), ("0", "liği", "."),
            ("0", "leşme", "."), ("0", "leşmek", "."), ("0", "leşti", "."), ("0", "leşiyor", "."),
            ("0", "leştir", "."), ("0", "leştirme", "."), ("0", "leştirmek", "."),
            ("0", "leştirildi", "."), ("0", "ce", "."), ("0", "yse", "."), ("0", "ydi", "."),
            ("0", "ymiş", "."),
        ],
    ),
    "noun_a_k": (
        "60010",
        [
            ("k", "ğı", "k"), ("k", "ğım", "k"), ("k", "ğın", "k"), ("k", "ğa", "k"),
            ("k", "ğına", "k"), ("k", "ğını", "k"), ("k", "ğının", "k"), ("k", "ğında", "k"),
            ("k", "ğından", "k"), ("0", "ta", "k"), ("0", "tan", "k"), ("0", "tır", "k"),
            ("0", "la", "k"), ("0", "lar", "k"), ("0", "ları", "k"), ("0", "ların", "k"),
            ("0", "lara", "k"), ("0", "larda", "k"), ("0", "lardan", "k"), ("0", "taki", "k"),
        ],
    ),
    "noun_e_c": (
        "60011",
        [
            ("ç", "ci", "ç"), ("ç", "cim", "ç"), ("ç", "cin", "ç"), ("ç", "ce", "ç"),
            ("ç", "cine", "ç"), ("ç", "cini", "ç"), ("ç", "cinin", "ç"), ("ç", "cinde", "ç"),
            ("ç", "cinden", "ç"), ("0", "te", "ç"), ("0", "ten", "ç"), ("0", "tir", "ç"),
            ("0", "le", "ç"), ("0", "ler", "ç"), ("0", "leri", "ç"), ("0", "lerin", "ç"),
            ("0", "lere", "ç"), ("0", "lerde", "ç"), ("0", "lerden", "ç"), ("0", "teki", "ç"),
        ],
    ),
}


def _demonym_rules(i, a):
    """Endings after -lı/-li/-lu/-lü (Londralı+lar, Üsküplü+yüm), without apostrophe."""
    after_plural = "ı" if a == "a" else "i"  # Üsküplüyü but Üsküplülerin
    return [("0", s.replace("I", after_plural if s.startswith("lAr") else i).replace("A", a), ".") for s in (
        "yI", "yA", "nIn", "dA", "dAn", "ylA", "dIr", "yIm", "sIn", "yIz", "sInIz", "ydI", "ymIş", "ysA", "sI", "mIz",
        "lAr", "lArI", "lArIn", "lArA", "lArdA", "lArdAn", "lArlA", "lArdIr", "lIk", "dAki", "nInki",
    )]


for _flag, _i, _a in (("60012", "ı", "a"), ("60013", "i", "e"), ("60014", "u", "a"), ("60015", "ü", "e")):
    SFX_CLASSES[f"demonym_{_i}"] = (_flag, _demonym_rules(_i, _a))

# Plain stem -> circumflex stem; endings are identical, so inflection can be copied.
CIRCUMFLEX_TWINS = (("kağı", "kâğı"), ("reklam", "reklâm"), ("imkan", "imkân"), ("erkan", "erkân"))

ICONV_PAIRS = [
    ("\u2019", "'"),  # right single quotation mark / curly apostrophe
    ("\u2018", "'"),  # left single quotation mark
    ("ﬁ", "fi"),
    ("ﬂ", "fl"),
    ("ﬀ", "ff"),
    ("ﬃ", "ffi"),
    ("ﬄ", "ffl"),
]

# Turkish Q and F keyboard rows for typo suggestions.
KEY_GROUPS = [
    "qwertyuıopğü|asdfghjklşi|zxcvbnmöç",
    "fgğıodrnhpqwu|uieaütkmlyş|jövczsb",
]

# Diacritic & circumflex equivalence classes for suggestions.
MAP_GROUPS = [
    "aâ", "eé", "ıi", "iî", "oö", "uüû", "cç", "gğ", "sş",
    "AÂ", "Iİ", "İÎ", "OÖ", "UÜÛ", "CÇ", "GĞ", "SŞ",
]

BREAK_PATTERNS = ["-", "^-", "-$", "–", "—", "'", "\u2019"]


def _int_to_roman(n):
    vals = (
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    )
    out = []
    for v, sym in vals:
        c, n = divmod(n, v)
        if c:
            out.append(sym * c)
    return "".join(out)


def load_tsv_pairs(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = s.split("\t")
            rows.append(parts)
    return rows


def load_word_list(path):
    words = []
    seen = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#") or s in seen:
                continue
            seen.add(s)
            words.append(s)
    return words


def load_tdd_aff_index(base_aff):
    sfx_map = {}
    with open(base_aff, encoding="utf-8") as f:
        for line in f:
            p = line.split()
            if len(p) == 5 and p[0] == "SFX" and p[2] not in ("Y", "N"):
                sfx_map[p[1]] = p[3]
    return sfx_map


def tdd_has_word(word, roots, sfx_map):
    if word in roots:
        return True
    for i in range(1, len(word)):
        st = word[:i]
        fl_list = roots.get(st)
        if fl_list:
            suf = word[i:]
            for fl in fl_list:
                if sfx_map.get(fl) == suf:
                    return True
    return False


def tr_lower(word):
    return word.replace("İ", "i").replace("I", "ı").lower()


def add_places(rows, roots_order, roots, sfx_map):
    """Add data/tr_places.tsv: names (KEEPCASE), inflected language names and -lı/-li forms."""
    before = len(roots_order)

    def add(word, cls=None):
        # A capitalized common word (Doğu, Cumhuriyeti) is already accepted.
        if cls is None and tdd_has_word(tr_lower(word), roots, sfx_map):
            return
        add_flag(roots_order, roots, word, FLAG_KEEPCASE)
        if cls:
            add_flag(roots_order, roots, word, SFX_CLASSES[cls][0])

    for name, kind, demonym, *_ in rows:
        if kind == "language":
            add(name, {"a": "noun_av", "e": "noun_e_v"}.get(name[-1]))
            continue
        for token in name.replace("-", " ").split():
            if token[0].isupper():
                add(token)
        if demonym:
            last = demonym.replace("-", " ").split()[-1]
            add(last, f"demonym_{last[-1]}")
    return len(roots_order) - before


def add_institutions(rows, roots_order, roots, sfx_map):
    """Add data/tr_institutions.tsv: words of the names and the abbreviations (KEEPCASE)."""
    before = len(roots_order)
    for name, abbreviations, *_ in rows:
        for token in re.split(r"[\s,-]+", f"{name} {abbreviations}"):
            # Lowercase words (ve, için) and numbers need no entry.
            if not token[:1].isupper() or token in roots:
                continue
            # A known lowercase word covers ORAN and Bakanlığı, but not mixed case (ÖzÜ).
            regular_case = token.isupper() or tr_lower(token[1:]) == token[1:]
            low = tr_lower(token)
            if regular_case and not {FLAG_KEEPCASE, FLAG_FORBIDDEN} & set(roots.get(low, ())) and tdd_has_word(low, roots, sfx_map):
                continue
            add_flag(roots_order, roots, token, FLAG_KEEPCASE)
            # Short abbreviations (AÜ, TBB, BARÜ) would crowd the suggestions for ordinary typos.
            if token.isupper() and len(token) <= 4:
                add_flag(roots_order, roots, token, FLAG_NOSUGGEST)
    return len(roots_order) - before


def add_flag(roots_order, roots, word, flag):
    if word in roots:
        if flag not in roots[word]:
            roots[word].append(flag)
    else:
        roots[word] = [flag]
        roots_order.append(word)


def build_aff_additions(rep_pairs):
    lines = [
        "",
        f"KEEPCASE {FLAG_KEEPCASE}",
        f"NOSUGGEST {FLAG_NOSUGGEST}",
        f"FORBIDDENWORD {FLAG_FORBIDDEN}",
        "",
        f"ICONV {len(ICONV_PAIRS)}",
    ]
    for src, dst in ICONV_PAIRS:
        lines.append(f"ICONV {src} {dst}")

    lines.append("")
    lines.append("KEY " + "|".join(KEY_GROUPS))

    lines.append("")
    lines.append(f"MAP {len(MAP_GROUPS)}")
    for grp in MAP_GROUPS:
        lines.append(f"MAP {grp}")

    lines.append("")
    lines.append(f"BREAK {len(BREAK_PATTERNS)}")
    for pat in BREAK_PATTERNS:
        lines.append(f"BREAK {pat}")

    lines.append("")
    lines.append(f"REP {len(rep_pairs)}")
    for wrong, right in rep_pairs:
        lines.append(f"REP {wrong} {right}")

    lines.append("")
    return "\n".join(lines) + "\n"


def build_sfx_additions():
    lines = ["# --- LibreOffice Turkish Language Tools SFX classes ---"]
    for name, (flag, rules) in SFX_CLASSES.items():
        lines.append(f"")
        lines.append(f"# {name}")
        lines.append(f"SFX {flag} Y {len(rules)}")
        for strip, add, cond in rules:
            lines.append(f"SFX {flag} {strip} {add} {cond}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Build enhanced Turkish Hunspell dictionary")
    parser.add_argument("--base-dic", type=Path, required=True)
    parser.add_argument("--base-aff", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--out-dic", type=Path, required=True)
    parser.add_argument("--out-aff", type=Path, required=True)
    args = parser.parse_args()

    # Load base TDD .aff and split header vs SFX body.
    base_aff_text = args.base_aff.read_text(encoding="utf-8")
    header_lines = []
    body_lines = []
    in_body = False
    for line in base_aff_text.splitlines():
        if not in_body and (line.startswith("SFX ") or line.startswith("PFX ")):
            in_body = True
        if in_body:
            body_lines.append(line)
        else:
            header_lines.append(line)

    # Guard against flag collisions with TDD.
    existing_flags = set()
    for line in body_lines:
        p = line.split()
        if len(p) >= 2 and p[0] in ("SFX", "PFX"):
            existing_flags.add(p[1])
    new_flags = {f for f, _ in SFX_CLASSES.values()} | {FLAG_KEEPCASE, FLAG_NOSUGGEST, FLAG_FORBIDDEN}
    collisions = existing_flags & new_flags
    if collisions:
        raise RuntimeError(f"Flag collision with base .aff: {sorted(collisions)}")

    sfx_map = load_tdd_aff_index(args.base_aff)

    # Load base TDD .dic preserving order and deduplicating.
    roots_order = []
    roots = {}
    with open(args.base_dic, encoding="utf-8") as f:
        for idx, raw in enumerate(f):
            line = raw.rstrip("\r\n")
            if idx == 0 and line.isdigit():
                continue
            if not line:
                continue
            if "/" in line:
                w, fl = line.split("/", 1)
                fl_list = [x for x in fl.split(",") if x]
            else:
                w, fl_list = line, []
            if w in roots:
                for x in fl_list:
                    if x not in roots[w]:
                        roots[w].append(x)
            else:
                roots[w] = fl_list
                roots_order.append(w)

    base_count = len(roots_order)

    # 1. Circumflex words (curated + Zemberek modern/Ottoman) & TDK 2023+ updates.
    circ_rows = load_tsv_pairs(args.data_dir / "tr_circumflex.tsv")
    z_circ_path = args.data_dir / "tr_circumflex_zemberek.tsv"
    if z_circ_path.exists():
        circ_rows.extend(load_tsv_pairs(z_circ_path))
    z_core_path = args.data_dir / "tr_zemberek_core.tsv"
    z_core_rows = load_tsv_pairs(z_core_path) if z_core_path.exists() else []
    tdk_rows = load_tsv_pairs(args.data_dir / "tr_tdk_updates.tsv")
    added_circ = 0
    added_tdk = 0
    for row in circ_rows + tdk_rows + z_core_rows:
        word, cls = row[0], row[1]
        is_tdk = row in tdk_rows
        if cls == "invar":
            if word not in roots:
                roots[word] = []
                roots_order.append(word)
                if is_tdk:
                    added_tdk += 1
                else:
                    added_circ += 1
        elif cls == "keepcase":
            existed = word in roots
            add_flag(roots_order, roots, word, FLAG_KEEPCASE)
            if not existed:
                added_tdk += 1
        else:
            flag = SFX_CLASSES[cls][0]
            existed = word in roots
            add_flag(roots_order, roots, word, flag)
            # Keep capitalized circumflex entries (e.g. Alevî, Abbasî) case-protected.
            if word and word[0].isupper():
                add_flag(roots_order, roots, word, FLAG_KEEPCASE)
            if not existed:
                if is_tdk:
                    added_tdk += 1
                else:
                    added_circ += 1

    # 1b. Give circumflex spellings every suffix the base dictionary has for the plain ones.
    for plain, hatted in CIRCUMFLEX_TWINS:
        for word in [w for w in roots_order if w.startswith(plain)]:
            twin = hatted + word[len(plain):]
            existed = twin in roots
            for flag in list(roots[word]) or [None]:
                if flag is not None:
                    add_flag(roots_order, roots, twin, flag)
                elif not existed:
                    roots[twin] = []
                    roots_order.append(twin)
            if not existed:
                added_circ += 1

    # 2. Acronyms & Zemberek proper nouns (KEEPCASE).
    acronym_rows = load_tsv_pairs(args.data_dir / "tr_acronyms.tsv")
    added_acr = 0
    for row in acronym_rows:
        tok = row[0]
        existed = tok in roots
        add_flag(roots_order, roots, tok, FLAG_KEEPCASE)
        if not existed:
            added_acr += 1

    z_proper_path = args.data_dir / "tr_zemberek_proper.txt"
    added_proper = 0
    if z_proper_path.exists():
        for tok in load_word_list(z_proper_path):
            existed = tok in roots
            add_flag(roots_order, roots, tok, FLAG_KEEPCASE)
            if not existed:
                added_proper += 1

    # 2a. Turkish given names dictionary (KEEPCASE only so typos get name suggestions).
    names_path = args.data_dir / "tr_names.tsv"
    added_names = 0
    if names_path.exists():
        for row in load_tsv_pairs(names_path):
            tok = row[0]
            existed = tok in roots
            add_flag(roots_order, roots, tok, FLAG_KEEPCASE)
            if not existed:
                added_names += 1

    # 2a'. Places and languages.
    added_places = add_places(load_tsv_pairs(args.data_dir / "tr_places.tsv"), roots_order, roots, sfx_map)

    # 2b. Standard Turkish & SI/unit abbreviations (NOSUGGEST; optional KEEPCASE).
    abbr_path = args.data_dir / "tr_abbreviations.tsv"
    added_abbr = 0
    if abbr_path.exists():
        for row in load_tsv_pairs(abbr_path):
            tok = row[0]
            mode = row[1] if len(row) > 1 else "nosuggest"
            if mode == "keepcase_nosuggest":
                existed = tok in roots
                add_flag(roots_order, roots, tok, FLAG_KEEPCASE)
                add_flag(roots_order, roots, tok, FLAG_NOSUGGEST)
                if not existed:
                    added_abbr += 1
            elif not tdd_has_word(tok, roots, sfx_map):
                add_flag(roots_order, roots, tok, FLAG_NOSUGGEST)
                added_abbr += 1

    # 2c. Canonical Roman numerals I–MMMCMXCIX (KEEPCASE + NOSUGGEST).
    added_roman = 0
    for n in range(1, 4000):
        rn = _int_to_roman(n)
        existed = rn in roots
        add_flag(roots_order, roots, rn, FLAG_KEEPCASE)
        add_flag(roots_order, roots, rn, FLAG_NOSUGGEST)
        if not existed:
            added_roman += 1

    # 3. Missing standalone apostrophe-suffix fragments (NOSUGGEST only when absent from TDD).
    ap_suffixes = load_word_list(args.data_dir / "tr_apostrophe_suffixes.txt")
    added_ap = 0
    for suf in ap_suffixes:
        if not tdd_has_word(suf, roots, sfx_map):
            add_flag(roots_order, roots, suf, FLAG_NOSUGGEST)
            added_ap += 1

    # 4. NOSUGGEST on non-preferred variants (e.g., makina).
    nosuggest_words = load_word_list(args.data_dir / "tr_nosuggest.txt")
    for w in nosuggest_words:
        if w in roots or tdd_has_word(w, roots, sfx_map):
            add_flag(roots_order, roots, w, FLAG_NOSUGGEST)

    # 5. FORBIDDENWORD on unambiguous typo leaks (overrides suffix-generated forms in Hunspell).
    forbidden_words = load_word_list(args.data_dir / "tr_forbidden.txt")
    for w in forbidden_words:
        add_flag(roots_order, roots, w, FLAG_FORBIDDEN)

    # 6. REP pairs (base curated list + auto-synced from data/tdk_sync.tsv).
    rep_rows = load_tsv_pairs(args.data_dir / "tr_rep.tsv")
    rep_pairs = [(r[0], r[1]) for r in rep_rows]
    rep_seen = set(rep_pairs)

    # 7. Single-source post-2023 TDK sync (shared with build_thesaurus.py).
    sync_path = args.data_dir / "tdk_sync.tsv"
    synced_count = 0
    if sync_path.exists():
        for old_form, new_form, spell_cls, *_ in load_tsv_pairs(sync_path):
            synced_count += 1
            if " " not in old_form:
                add_flag(roots_order, roots, old_form, FLAG_FORBIDDEN)
                pair = (old_form, new_form.replace(" ", "_"))
                if pair not in rep_seen:
                    rep_pairs.append(pair)
                    rep_seen.add(pair)
            if " " not in new_form and spell_cls != "phrase":
                if spell_cls == "invar":
                    if new_form not in roots:
                        roots[new_form] = []
                        roots_order.append(new_form)
                elif spell_cls == "keepcase":
                    add_flag(roots_order, roots, new_form, FLAG_KEEPCASE)
                else:
                    flag = SFX_CLASSES[spell_cls][0]
                    add_flag(roots_order, roots, new_form, flag)

    # 8. Institutions and their abbreviations (after 5 and 7: Makina is accepted although makina is forbidden).
    added_institutions = add_institutions(
        load_tsv_pairs(args.data_dir / "tr_institutions.tsv"), roots_order, roots, sfx_map
    )

    # Write outputs cleanly (UTF-8, LF, no BOM).
    args.out_aff.parent.mkdir(parents=True, exist_ok=True)
    args.out_dic.parent.mkdir(parents=True, exist_ok=True)

    aff_out = (
        "\n".join(header_lines).rstrip()
        + "\n"
        + build_aff_additions(rep_pairs)
        + "\n"
        + "\n".join(body_lines).rstrip()
        + "\n\n"
        + build_sfx_additions()
    )
    with open(args.out_aff, "w", encoding="utf-8", newline="\n") as f:
        f.write(aff_out)

    with open(args.out_dic, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{len(roots_order)}\n")
        for w in roots_order:
            fl = roots[w]
            if fl:
                f.write(f"{w}/{','.join(fl)}\n")
            else:
                f.write(f"{w}\n")

    print(
        f"Built {args.out_dic} ({len(roots_order):,} entries, base={base_count:,}, "
        f"+{added_circ} circ/core, +{added_tdk} tdk2023, +{added_acr} acronyms, +{added_abbr} abbrs, +{added_roman} roman, +{added_places} places, +{added_institutions} institutions, "
        f"+{added_proper} zemberek-proper, +{added_names} names, +{added_ap} apostrophe-suffixes, "
        f"{len(nosuggest_words)} nosuggest, {len(forbidden_words)} forbidden, "
        f"{synced_count} tdk_sync rules)"
    )
    print(f"Built {args.out_aff} ({len(rep_pairs)} REP pairs, {len(SFX_CLASSES)} new SFX classes)")


if __name__ == "__main__":
    main()
