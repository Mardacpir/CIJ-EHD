PYTHON ?= python3

.PHONY: reproduce verify documents

reproduce:
	$(PYTHON) src/study.py
	$(PYTHON) src/figures.py
	$(PYTHON) src/check.py

verify:
	$(PYTHON) src/check.py

documents:
	cd documents && latexmk -xelatex -interaction=nonstopmode -halt-on-error manuscript.tex technical-fa.tex
