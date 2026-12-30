#!/usr/bin/env python3
"""Validate generated Turkish Hunspell dictionary (structure, rules, harmony, flags)."""

import argparse
import re
import sys
from pathlib import Path

FLAG_KEEPCASE = "60097"
FLAG_NOSUGGEST = "60098"
FLAG_FORBIDDEN = "60099"


def parse_aff(aff_path):
    raw = aff_path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM found in .aff"
    assert b"\r\n" not in raw, "CRLF found in .aff"
    lines = raw.decode("utf-8").splitlines()

    declared = {}
    actual = {}
    sfx = {}
    current_sfx = None
    directives = {}

    for lineno, line in enumerate(lines, 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        p = s.split()
        head = p[0]

        if head in ("ICONV", "OCONV", "MAP", "BREAK", "REP"):
            if len(p) == 2 and p[1].isdigit():
                assert head not in declared, f"Duplicate {head} count at line {lineno}"
                declared[head] = int(p[1])
                actual[head] = 0
            else:
                actual[head] = actual.get(head, 0) + 1
            continue

        if head in ("KEEPCASE", "NOSUGGEST", "FORBIDDENWORD", "FLAG", "LANG", "SET", "TRY", "KEY"):
            directives[head] = p[1]
            continue

        if head == "SFX":
            if len(p) == 4 and p[2] in ("Y", "N") and p[3].isdigit():
                flag = p[1]
                assert flag not in sfx, f"Duplicate SFX flag {flag} at line {lineno}"
                sfx[flag] = {"cross": p[2], "expected": int(p[3]), "rules": []}
                current_sfx = flag
            elif len(p) == 5:
                assert current_sfx == p[1], f"Mismatched SFX rule flag {p[1]} at line {lineno}"
                sfx[p[1]]["rules"].append((p[2], p[3], p[4]))
            else:
                raise AssertionError(f"Malformed SFX line {lineno}: {line}")

    for k, exp in declared.items():
        got = actual.get(k, 0)
        assert got == exp, f"{k} declared {exp} entries, found {got}"

    for flag, info in sfx.items():
        assert len(info["rules"]) == info["expected"], (
            f"SFX {flag} declared {info['expected']} rules, found {len(info['rules'])}"
        )

    return directives, declared, sfx


def parse_dic(dic_path):
    raw = dic_path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM found in .dic"
    assert b"\r\n" not in raw, "CRLF found in .dic"
    lines = raw.decode("utf-8").splitlines()
    declared = int(lines[0])
    roots = {}
    for lineno, line in enumerate(lines[1:], 2):
        assert line, f"Blank line at {dic_path}:{lineno}"
        if "/" in line:
            w, fl = line.split("/", 1)
            flags = set(fl.split(","))
        else:
            w, flags = line, set()
        assert w not in roots, f"Duplicate root {w!r} at line {lineno}"
        roots[w] = flags
    assert len(roots) == declared, f".dic header declares {declared}, found {len(roots)}"
    return roots


def expands_word(word, roots, sfx):
    if word in roots and FLAG_FORBIDDEN not in roots[word]:
        return True
    for i in range(1, len(word)):
        st = word[:i]
        flags = roots.get(st)
        if not flags or FLAG_FORBIDDEN in flags:
            continue
        suf = word[i:]
        for fl in flags:
            info = sfx.get(fl)
            if not info:
                continue
            for strip, add, cond in info["rules"]:
                # Fast path for TDD (0, add, .)
                if strip == "0" and cond == ".":
                    if add == suf:
                        return True
                else:
                    if strip != "0" and not st.endswith(strip):
                        continue
                    stem_core = st if strip == "0" else st[: -len(strip)]
                    if stem_core + add == word:
                        if cond == "." or re.search(f"(?:{cond})$", st):
                            return True
    # Also check stripping SFX rules that strip a trailing char (e.g., kâğıt -> kâğıdı)
    for flag, info in sfx.items():
        if flag in ("60001", "60002", "60005", "60010", "60011"):
            for strip, add, cond in info["rules"]:
                if strip != "0" and word.endswith(add):
                    candidate = word[: -len(add)] + strip
                    if candidate in roots and flag in roots[candidate]:
                        if cond == "." or re.search(f"(?:{cond})$", candidate):
                            return True
    return False


def check_places(path, roots, sfx):
    """Check the format of tr_places.tsv and that every name in it reached the dictionary."""
    lines = [s for s in path.read_text(encoding="utf-8").splitlines() if s and not s.startswith("#")]
    seen = set()
    for line in lines:
        name, kind, demonym, source, _english = line.split("\t")
        assert name not in seen, f"Duplicate place {name}"
        seen.add(name)
        assert kind in ("continent", "country", "region", "province", "city", "nature", "language"), line
        assert source in ("cldr", "wikidata", "curated"), line
        assert not demonym or demonym[-2:] in ("lı", "li", "lu", "lü"), line
        for token in f"{name} {demonym}".replace("-", " ").split():
            low = token.replace("İ", "i").replace("I", "ı").lower()
            assert token[0].islower() or any(expands_word(w, roots, sfx) for w in (token, low)), f"Missing {token}"
        assert kind == "language" or not demonym or FLAG_KEEPCASE in roots[demonym.replace("-", " ").split()[-1]]
    return len(lines)


INSTITUTION_TYPES = {
    "state", "ministry", "judiciary", "regulator", "agency", "security", "soe", "finance", "research", "municipal",
    "regional", "professional", "business", "union", "party", "sport", "media", "ngo", "intergov", "trnc", "university",
}


def check_institutions(path, roots, sfx):
    """Check the format of tr_institutions.tsv and that every name and abbreviation in it is accepted."""
    lines = [s for s in path.read_text(encoding="utf-8").splitlines() if s and not s.startswith("#")]
    seen = set()
    for line in lines:
        name, abbreviations, kind, status, checked = line.split("\t")
        assert name not in seen, f"Duplicate institution {name}"
        seen.add(name)
        assert kind in INSTITUTION_TYPES and status in ("current", "former"), line
        assert checked in ("wikipedia", "curated", ""), line
        assert bool(checked) == bool(abbreviations), line
        for token in re.split(r"[\s,-]+", f"{name} {abbreviations}"):
            if not token[:1].isupper():
                continue
            low = token.replace("İ", "i").replace("I", "ı").lower()
            forms = (token, low) if token.isupper() or token[1:] == low[1:] else (token,)
            assert any(expands_word(w, roots, sfx) for w in forms), f"Missing {token} ({name})"
    return len(lines)


def main():
    parser = argparse.ArgumentParser(description="Validate generated Turkish Hunspell files")
    parser.add_argument("--aff", type=Path, required=True)
    parser.add_argument("--dic", type=Path, required=True)
    args = parser.parse_args()

    directives, declared, sfx = parse_aff(args.aff)
    roots = parse_dic(args.dic)

    for req in ("LANG", "SET", "TRY", "FLAG", "KEY", "KEEPCASE", "NOSUGGEST", "FORBIDDENWORD"):
        assert req in directives, f"Missing required directive {req}"
    for req in ("ICONV", "MAP", "BREAK", "REP"):
        assert req in declared and declared[req] > 0, f"Missing required block {req}"

    # Ensure BREAK handles ASCII and curly apostrophes for ProperNoun'suffix tokens
    assert declared["BREAK"] >= 7, f"Expected BREAK to include apostrophes, got {declared['BREAK']}"
    aff_text = args.aff.read_text(encoding="utf-8")
    assert "BREAK '\n" in aff_text and "BREAK \u2019\n" in aff_text, "Missing apostrophe BREAK rules"

    places = check_places(args.dic.parent / "data" / "tr_places.tsv", roots, sfx)
    institutions = check_institutions(args.dic.parent / "data" / "tr_institutions.tsv", roots, sfx)

    must_accept = [
        # Places, -lı/-li forms and languages (data/tr_places.tsv)
        "Paris", "Londra", "Moskova", "Bakü", "Üsküp", "Kerkük", "Girne", "Gazimağusa", "Çekya", "Belarus", "Çad",
        "Çelyabinsk", "Tümen", "Nijniy", "Şizuoka", "Şençen", "Ravalpindi", "Hiroşimalılar", "Kavasaki",
        "Londralı", "Londralılar", "Parislilerin", "Bakülüyüm", "Üsküplüler", "Üsküplülerin", "Bakülüleri", "Bonnluların", "Berlinliyiz", "Ukraynaca",
        "Ukraynacayı", "Estoncadan", "Zazacanın", "Vietnamcaya", "Zazaca", "Almancaya",
        # Circumflex words + inflections (harmony & consonant voicing)
        "hâlâ", "kâr", "kârı", "kârda", "kârlı",
        "kâğıt", "kâğıdı", "kâğıda", "kâğıtta", "kâğıtlar",
        "kâtip", "kâtibi", "kâtibe", "kâtipte", "kâtipler",
        "âşık", "âşığı", "âşığa", "âşıkta", "âşıklar",
        "hâriç", "hârici", "hârice", "hâriçte",
        "âlem", "âlemi", "âlemde", "âlemler",
        "âdet", "âdeti", "âdette", "âdetler",
        "dükkân", "dükkânı", "dükkânda", "dükkânlar",
        "mekân", "mekânı", "mekânda", "mekânlar",
        "imkân", "imkânı", "imkânsız",
        "rüzgâr", "rüzgârı", "rüzgârda",
        "hikâye", "hikâyesi", "hikâyede", "hikâyeler",
        "zekâ", "zekâsı", "zekâyla",
        "kâbus", "kâbusta", "kâbustan",
        "mahkûm", "mahkûmu", "mahkûmlar",
        "hükûmet", "hükûmeti", "hükûmette", "hükûmetten",
        "millî", "millîleştir", "millîleştirmek", "millîlik",
        "resmî", "resmîleşme", "resmîdir",
        "dinî", "ilmî", "siyasî", "tarihî", "edebî", "fikrî", "hukukî",
        # Retained older Ottoman/literary circumflex forms (per user policy)
        "sanayî", "maddî", "ciddî", "mânâ", "lâkap", "lâkabı", "lânet", "lâkin", "selâ",
        # Zemberek-extracted modern/Ottoman circumflex, core words & proper nouns
        "âdem", "agâh", "karargâh", "kelâm", "katî", "klâsik", "aciliyet", "alzaymır",
        "özçekim", "şınav", "Alevî", "Adapazarı", "Didim", "Bayraklı",
        # TDK 2023+ updates & missing Turkish provinces
        "ünvan", "ünvanı", "ünvanlar", "ünvansız", "kayyım", "yakantop",
        "Doğubayazıt", "Hakkâri", "Isparta", "Iğdır",
        # Acronyms
        "TBMM", "TDK", "TÜBİTAK", "YÖK", "UNESCO", "KVKK", "İTÜ", "ODTÜ", "HTTP", "JSON", "PDF",
        "DVD", "LCD", "LED", "SMS", "DNA", "PVC",
        # Institutions (data/tr_institutions.tsv)
        "MASAK", "KOSGEB", "TÜSEB", "TÜRMOB", "ÇOMÜ", "MSGSÜ", "ESOGÜ", "ÖzÜ", "YÖDAK", "BOTAŞ", "İETT", "TİHEK",
        "Danıştay", "Sayıştay", "Hacettepe", "Özyeğin", "Bezmiâlem", "Takasbank", "Yeşilay",
        # Every circumflex form suggested by the grammar checker must be accepted
        "hükûmetimiz", "hükûmetiniz", "hükûmetini", "hükûmetine", "hükûmetinin", "hükûmetinden", "hükûmetiyle",
        "hükûmetimizin", "hükûmetimize", "hükûmetlerini", "hükûmetlerinin", "hükûmetlerine", "hükûmetlerinde", "hükûmetlerinden",
        "imkânımız", "imkânınız", "imkânını", "imkânına", "imkânının", "imkânından", "imkânlarını",
        "imkânlarının", "imkânlarına", "imkânlarında", "imkânlarından", "imkânlarımız", "erkânımız", "erkânımızı",
        "erkânımızın", "erkânımıza", "erkânımızla", "erkânınız", "erkânını", "erkânına", "erkânının",
        "erkânından", "erkânıyla", "erkânlarını", "erkânlarının", "erkânlarına", "erkânlarında", "erkânlarından",
        "erkânlarıyla", "erkânlarımız", "hükûmet", "hükûmetin", "hükûmetler", "imkân", "imkânı",
        "imkânsız", "imkânsızlık", "imkânlar", "erkân", "erkânı", "erkânın",
        "kâğıdım", "kâğıdını", "kâğıdında", "kâğıtçı", "kâğıtçıya", "kâğıtları", "kâğıtlarını",
        "kâğıtlarında", "kâğıtsız", "üçkâğıt", "üçkâğıtçı", "reklâm", "reklâmı", "reklâmın",
        "reklâmda", "reklâmlar", "reklâmları", "reklâmlarını", "reklâmlarında", "reklâmcı", "reklâmcılar",
        "reklâmcılık", "reklâmcılığı", "reklâmsız",
        "hâriçti", "hâriçse", "hâriçken", "hâriçtekiler", "hâricindeki", "hâricindekiler", "hâriciyeci",
        "hâriciyecisi", "dâhiliz", "dâhilsin", "dâhilsiniz", "dâhilindeki", "dâhilindekiler", "dâhilinden",
        "dâhiline", "dâhiliyeci", "dâhiliyecisi", "dâhiyim", "dâhisin", "dâhiyiz", "tâbidirler",
        "tâbiyiz", "tâbiydiler", "tâbiyken", "hâriç", "hâriçten", "hâricinde", "hâricî",
        "hâriciye", "hâricen", "dâhil", "dâhilinde", "dâhilî", "dâhiliye", "dâhiyane",
        "dâhi", "dâhide", "dâhisi", "dâhiler", "tabiî", "tabiîdir", "tabiîliği",
        "gayritabiî", "tâbi", "tâbidir", "tâbiler",
        # Roman numerals (canonical I–MMMCMXCIX)
        "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
        "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX",
        "XXI", "XXIV", "XXX", "XL", "L", "LX", "XC", "C", "CD", "D", "CM", "M", "MCMXXIII", "MMXXVI",
        # Turkish given names (archaic, modern, contemporary & Öz Türkçe; boys, girls & unisex)
        "Abdülhamit", "Abdülmecit", "Mübeccel", "Şükriye", "Taceddin", "Alaeddin", "Zübeyde", "Nebahat",
        "Ahmet", "Mehmet", "Mustafa", "Ali", "Hüseyin", "İbrahim", "İsmail", "Ömer", "Yusuf", "Eymen",
        "Fatma", "Ayşe", "Emine", "Hatice", "Zeynep", "Elif", "Defne", "Asya", "Ecrin", "Azra", "Nehir",
        "Alya", "Mila", "Alin", "Aden", "Aren", "Atlas", "Karan", "Mirza", "Pars", "Lavin", "Efnan", "Elya",
        "Göktuğ", "Alparslan", "Metehan", "Uras", "Poyraz", "Rüzgâr", "Balkın", "Çağıl", "Çağın",
        "Kürşat", "Oğuzhan", "Aybüke", "Tomris", "Umay", "İlbay", "Aykız", "Gülbike", "Bengisu", "Bumin",
        "İstemi", "Kültigin", "İlteriş", "Tuğrul", "Tuğçe", "Tuğba", "Ertuğrul", "Börteçine", "Alptekin",
        # Prose, reference & unit abbreviations
        "vb", "vs", "vd", "bkz", "örn", "yy", "sf", "dk", "sn", "sa", "san",
        "kg", "km", "cm", "mm", "mg", "lt", "ml", "mL", "B", "kB", "MB", "GB", "TB", "PB",
        "KiB", "MiB", "GiB", "TiB", "PiB", "kb", "Mb", "Gb", "Tb", "Pb",
        "Kib", "Mib", "Gib", "Tib", "Pib", "Hz", "kHz", "MHz", "GHz", "THz", "PHz",
        "V", "kV", "MV", "GV", "TV", "PV", "W", "kW", "MW", "GW", "TW", "PW",
        "Wsa", "kWsa", "MWsa", "GWsa", "TWsa", "PWsa", "A", "kA", "MA", "GA", "TA", "PA",
        "RPM", "dB", "dBm", "TL", "kr",
        # Standalone apostrophe-suffix fragments
        "nın", "ın", "daki", "dakiler", "yla", "yle", "ydı", "ydi",
        "ymış", "ymiş", "ysa", "yse", "lılar", "liler", "lular", "lüler",
        "sünüz", "yız", "yiz", "lar", "ler",
        "nci", "ncı", "ncu", "ncü", "inci", "ıncı", "uncu", "üncü", "üncüsü", "ncide",
    ]
    missing = [w for w in must_accept if not expands_word(w, roots, sfx)]
    assert not missing, f"Expected words NOT accepted: {missing}"

    # Verify post-2023 TDK forbidden old forms (via data/tdk_sync.tsv)
    for old_w in ("unvan", "kayyum", "doğubeyazıt", "herhalde", "makina", "yeşilzeytin", "yeşilbiber", "yeşilsoğan", "hasıraltı", "akzambak", "pilili", "Yürük"):
        assert old_w in roots and FLAG_FORBIDDEN in roots[old_w], f"Pre-2023 form {old_w!r} missing FORBIDDENWORD"

    # Verify KEEPCASE on acronyms, proper nouns, names, and case-sensitive SI/IEC units
    for w in (
        "TBMM", "TDK", "TÜBİTAK", "YÖK", "UNESCO", "Doğubayazıt", "Hakkâri", "Isparta", "Iğdır",
        "kB", "PiB", "Kib", "THz", "PHz", "kV", "TV", "W", "PW", "kWsa", "PWsa", "kA", "PA", "RPM", "dBm",
        "I", "II", "III", "IV", "IX", "XIV", "XVIII", "XXI", "XL", "XC", "CD", "CM", "MMXXVI",
        "Ahmet", "Mehmet", "Ayşe", "Zeynep", "Abdülhamit", "Tomris", "Alya", "Göktuğ", "Kürşat",
    ):
        assert w in roots and FLAG_KEEPCASE in roots[w], f"{w} missing KEEPCASE"
    # Verify corrupted appendix spellings were excluded
    for bad_nm in ("Çağil", "Çağin", "Kayyum"):
        assert bad_nm not in roots, f"Bad/outdated name {bad_nm!r} should not be in roots"
    # Verify non-canonical Roman numeral is not added
    for bad_rn in ("IIII", "VV", "XXXX", "LL", "CCCC", "DD", "İİ", "İV", "XVİİİ"):
        assert bad_rn not in roots, f"Invalid Roman numeral {bad_rn!r} should not be in roots"

    # Verify English-only unit variants were not added to the dictionary
    for eng_u in ("kWh", "bps", "kbps", "Mbps", "Gbps", "KB"):
        assert eng_u not in roots, f"English/non-SI unit {eng_u!r} should not be in roots"

    # Verify FORBIDDENWORD on unambiguous typo leaks
    for w in ("yada", "tükçe", "deyil"):
        assert w in roots and FLAG_FORBIDDEN in roots[w], f"{w} missing FORBIDDENWORD"

    # Official names are accepted (Makina Mühendisleri Odası); the grammar checker flags them elsewhere.
    for w in ("Makina", "Etüd"):
        assert FLAG_KEEPCASE in roots[w] and FLAG_FORBIDDEN in roots[w.lower()], f"{w} must be accepted only capitalized"

    # Verify NOSUGGEST on newly added apostrophe fragments, but NOT on common standalone words
    for w in ("nın", "ın", "daki", "dakiler"):
        assert FLAG_NOSUGGEST in roots[w], f"{w} missing NOSUGGEST"
    for w in ("de", "da", "in", "un", "la", "le", "ki", "a", "e"):
        assert FLAG_NOSUGGEST not in roots.get(w, set()), f"Real word {w} wrongly marked NOSUGGEST"

    print(
        f"PASS: {len(roots):,} roots, {len(sfx):,} SFX flags, "
        f"directives={sorted(directives)}, blocks={declared}, "
        f"{len(must_accept)}/{len(must_accept)} linguistic checks passed, {places} places and {institutions} institutions present."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
