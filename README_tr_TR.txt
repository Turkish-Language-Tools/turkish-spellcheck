Turkish Spellcheck Dictionary (tr_TR.aff / tr_TR.dic)
=====================================================

Source & Acknowledgements
-------------------------
Base dictionary: hunspell-tr by Turkish Data Depository (tdd-ai):
  https://github.com/tdd-ai/hunspell-tr
  Contributors (alphabetically): Ali Safaya, Arda Göktoğan, Deniz Yuret,
  Emirhan Kurtuluş, Taner Sezer.

Overhaul & enhancements by LibreOffice Turkish Language Tools (2026):
  - Added ICONV (curly apostrophes, ligatures), KEY (Turkish Q & F),
    MAP (diacritics & circumflexes), BREAK, REP (77 high-precision typos),
    KEEPCASE, NOSUGGEST, and FORBIDDENWORD directives.
  - Added curated TDK circumflex (â, î, û) words with exact Turkish vowel
    harmony and consonant softening SFX classes (flags 60000-60011).
  - Added TDK 2023+ updates (ünvan, kayyım, yakantop, Doğubayazıt).
  - Added Turkish & international uppercase acronyms (KEEPCASE).
  - Added names and abbreviations of Turkish institutions (KEEPCASE).
  - Added missing standalone apostrophe-suffix fragments (NOSUGGEST) so
    ProperNoun'suffix works cleanly when LibreOffice splits on apostrophe.
  - Flagged unambiguous typo leaks (yada, tükçe, deyil) with FORBIDDENWORD
    and legacy variant (makina) with NOSUGGEST.

License
-------
Mozilla Public License Version 2.0 (MPL-2.0).
  https://mozilla.org/MPL/2.0/
