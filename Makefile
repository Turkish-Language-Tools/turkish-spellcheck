PYTHON ?= $(shell command -v python3 >/dev/null 2>&1 && python3 -c "print('ok')" >/dev/null 2>&1 && echo python3 || echo /Library/Developer/CommandLineTools/usr/bin/python3)

.PHONY: all build test bench

all: build test

build:
	$(PYTHON) tools/build_spellcheck.py \
		--base-dic upstream/hunspell-tr/tr_TR.dic \
		--base-aff upstream/hunspell-tr/tr_TR.aff \
		--data-dir data \
		--out-dic tr_TR.dic \
		--out-aff tr_TR.aff

test: build
	$(PYTHON) tools/test_spellcheck.py \
		--aff tr_TR.aff \
		--dic tr_TR.dic

bench: build
	$(PYTHON) tools/bench_spellcheck.py \
		--dic enhanced=tr_TR.dic:tr_TR.aff \
		--dic tdd=upstream/hunspell-tr/tr_TR.dic:upstream/hunspell-tr/tr_TR.aff \
		--dataset upstream/hunspell-tr/trspell10.csv
