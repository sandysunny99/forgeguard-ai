.PHONY: setup test lint lab attack data-hai smoke-hai
setup:      ; python -m venv .venv && .venv/bin/pip install -r requirements/dev.txt && .venv/bin/pip install -e .
test:       ; pytest -q
lint:       ; ruff check src tests experiments scripts
lab:        ; docker compose up --build
attack:     ; docker compose --profile attack run --rm injector attack --url opc.tcp://replay:4840/forgeguard/ --level insider --value 4.6
data-hai:   ; python scripts/fetch_open_data.py hai
smoke-hai:  ; python experiments/hai_baseline.py --train data/raw/hai/hai-21.03_train1.csv.gz --test data/raw/hai/hai-21.03_test1.csv.gz

paper:                ## regenerate paper/numbers.tex from results/*.json, then build the PDF (needs TeX Live)
	python scripts/paper_numbers.py
	cd paper && latexmk -pdf -interaction=nonstopmode -outdir=build main.tex
