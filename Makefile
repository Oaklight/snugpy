ZENSICAL ?= zensical

.PHONY: html serve clean

html:
	$(ZENSICAL) build

serve:
	$(ZENSICAL) serve

clean:
	$(ZENSICAL) build --clean
