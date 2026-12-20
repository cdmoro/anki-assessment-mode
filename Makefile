PYTHON ?= python3

.PHONY: build-addon install-addon test

build-addon:
	$(PYTHON) utils/package_addon.py

install-addon: build-addon
	$(PYTHON) utils/install_addon.py

test:
	$(PYTHON) -m unittest discover -s tests
