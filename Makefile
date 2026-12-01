UUID := vitrin
EXT_DIR := $(HOME)/.local/share/cinnamon/extensions
VALIDATOR := https://raw.githubusercontent.com/linuxmint/cinnamon-spices-extensions/master/validate-spice

.PHONY: test unit integration validate install screenshot spice release

test: unit validate integration

unit:
	node --test tests/unit/*.test.js
	python3 -m unittest discover -s tests/unit -p 'test_*.py'

integration:
	tests/integration/run.py

validate:
	scripts/release.py check
	tmp="$$(mktemp -d)" && $(MAKE) -s spice SPICES="$$tmp" && curl -fsSL -o "$$tmp/validate-spice" $(VALIDATOR) \
		&& (cd "$$tmp" && python3 validate-spice $(UUID)); status=$$?; rm -rf "$$tmp"; exit $$status

spice:
	test -n "$(SPICES)" || { echo "usage: make spice SPICES=path/to/cinnamon-spices-extensions"; exit 1; }
	for po in "$(SPICES)/$(UUID)/files/$(UUID)/po/"*.po; do \
		[ -e "$$po" ] || continue; \
		cmp -s "$$po" "src/po/$${po##*/}" || { cp "$$po" src/po/ && echo "translation from Spices: src/po/$${po##*/}"; }; \
	done
	rm -rf "$(SPICES)/$(UUID)"
	mkdir -p "$(SPICES)/$(UUID)/files"
	cp -r src "$(SPICES)/$(UUID)/files/$(UUID)"
	cp spice/* "$(SPICES)/$(UUID)/"

install:
	rm -rf "$(EXT_DIR)/$(UUID)"
	mkdir -p "$(EXT_DIR)"
	cp -r src "$(EXT_DIR)/$(UUID)"
	gdbus call --session --dest org.Cinnamon --object-path /org/Cinnamon \
		--method org.Cinnamon.ReloadXlet $(UUID) EXTENSION >/dev/null

screenshot:
	tests/integration/preview.py

release:
	test -n "$(VERSION)" -a -n "$(SPICES)" || { echo "usage: make release VERSION=x.y.z SPICES=path/to/cinnamon-spices-extensions"; exit 1; }
	scripts/release.py "$(VERSION)" --spices "$(SPICES)"
