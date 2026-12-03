UUID := vitrin
EXT_DIR := $(HOME)/.local/share/cinnamon/extensions
VALIDATOR := https://raw.githubusercontent.com/linuxmint/cinnamon-spices-extensions/master/validate-spice

.PHONY: test unit integration integration-6.8 integration-deb validate install deb screenshot spice submit release

test: unit validate integration integration-6.8 integration-deb

unit:
	node --test tests/unit/*.test.js
	python3 -m unittest discover -s tests/unit -p 'test_*.py'

integration:
	tests/integration/run.py

integration-6.8:
	docker build -q -t vitrin-cinnamon-6.8 tests/integration/cinnamon-6.8 >/dev/null
	docker run --rm -v "$(CURDIR)":/vitrin -e VITRIN_OUT=/vitrin/tests/integration/out-6.8 vitrin-cinnamon-6.8 $(SCENARIOS)

integration-deb:
	rm -rf build/deb-test
	scripts/deb.sh build/deb-test >/dev/null
	docker build -q -t vitrin-cinnamon-6.8 tests/integration/cinnamon-6.8 >/dev/null
	docker run --rm -v "$(CURDIR)":/vitrin -e VITRIN_SYSTEM=1 -e VITRIN_OUT=/vitrin/tests/integration/out-deb \
		--entrypoint tests/integration/cinnamon-6.8/package-test.sh vitrin-cinnamon-6.8 build/deb-test 1080p-glass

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
	mkdir -p "$(SPICES)/$(UUID)/files/$(UUID)"
	tar -C src --exclude=__pycache__ -c . | tar -C "$(SPICES)/$(UUID)/files/$(UUID)" -x
	cp spice/* "$(SPICES)/$(UUID)/"

install:
	rm -rf "$(EXT_DIR)/$(UUID)"
	mkdir -p "$(EXT_DIR)"
	mkdir "$(EXT_DIR)/$(UUID)"
	tar -C src --exclude=__pycache__ -c . | tar -C "$(EXT_DIR)/$(UUID)" -x
	gdbus call --session --dest org.Cinnamon --object-path /org/Cinnamon \
		--method org.Cinnamon.ReloadXlet $(UUID) EXTENSION >/dev/null

deb:
	scripts/deb.sh build

screenshot:
	tests/integration/preview.py

submit:
	test -n "$(VERSION)" -a -n "$(SPICES)" || { echo "usage: make submit VERSION=x.y.z SPICES=path/to/cinnamon-spices-extensions [BRANCH=name]"; exit 1; }
	scripts/release.py submit "$(VERSION)" --spices "$(SPICES)" $(if $(BRANCH),--branch "$(BRANCH)")

release:
	test -n "$(VERSION)" -a -n "$(SPICES)" || { echo "usage: make release VERSION=x.y.z SPICES=path/to/cinnamon-spices-extensions"; exit 1; }
	scripts/release.py release "$(VERSION)" --spices "$(SPICES)"
