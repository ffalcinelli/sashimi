# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
#
# System-wide install, for distribution packages:
#
#   make install PREFIX=/usr DESTDIR="$pkgdir"
#
# For a per-user install, use ./install.sh instead.
#
# SUSHI_PLUGINDIR must be the directory sushi was built to load system
# plugins from (its SYSTEM_PLUGIN_DIRECTORY): /usr/lib/sushi/plugins-1 on
# Arch Linux and Debian; it may be /usr/lib64/sushi/plugins-1 where sushi is
# built with libdir=lib64. Override it if yours differs.

VERSION := $(shell cat VERSION)

PREFIX ?= /usr/local
BINDIR ?= $(PREFIX)/bin
LIBDIR ?= $(PREFIX)/lib
SUSHI_PLUGINDIR ?= $(LIBDIR)/sushi/plugins-1
SYSTEMD_USERUNITDIR ?= $(LIBDIR)/systemd/user
DOCDIR ?= $(PREFIX)/share/doc/sashimi
LICENSEDIR ?= $(PREFIX)/share/licenses/sashimi

PLUGIN_MODULES := $(notdir $(wildcard src/sashimi/*.js))
SAMPLES := $(notdir $(wildcard docs/samples/*))
UNIT := sashimi-accent-sync.service
REF ?= HEAD

.PHONY: all install uninstall dist check clean

all: build/$(UNIT)

build/$(UNIT): data/$(UNIT).in
	@mkdir -p build
	sed 's|@bindir@|$(BINDIR)|g' $< > $@

install: build/$(UNIT)
	install -Dm644 src/sashimi.js "$(DESTDIR)$(SUSHI_PLUGINDIR)/sashimi.js"
	for f in $(PLUGIN_MODULES); do \
		install -Dm644 "src/sashimi/$$f" "$(DESTDIR)$(SUSHI_PLUGINDIR)/sashimi/$$f" || exit 1; \
	done
	install -Dm755 src/sashimi/render.py "$(DESTDIR)$(SUSHI_PLUGINDIR)/sashimi/render.py"
	install -Dm644 VERSION "$(DESTDIR)$(SUSHI_PLUGINDIR)/sashimi/VERSION"
	install -Dm755 src/sashimi-accent-sync.py "$(DESTDIR)$(BINDIR)/sashimi-accent-sync"
	install -Dm644 build/$(UNIT) "$(DESTDIR)$(SYSTEMD_USERUNITDIR)/$(UNIT)"
	install -Dm644 README.md CHANGELOG.md -t "$(DESTDIR)$(DOCDIR)"
	for f in $(SAMPLES); do \
		install -Dm644 "docs/samples/$$f" "$(DESTDIR)$(DOCDIR)/samples/$$f" || exit 1; \
	done
	install -Dm644 LICENSE "$(DESTDIR)$(LICENSEDIR)/LICENSE"

uninstall:
	rm -f "$(DESTDIR)$(SUSHI_PLUGINDIR)/sashimi.js"
	rm -rf "$(DESTDIR)$(SUSHI_PLUGINDIR)/sashimi"
	rm -f "$(DESTDIR)$(BINDIR)/sashimi-accent-sync"
	rm -f "$(DESTDIR)$(SYSTEMD_USERUNITDIR)/$(UNIT)"
	rm -rf "$(DESTDIR)$(DOCDIR)" "$(DESTDIR)$(LICENSEDIR)"

# Release tarball of the committed tree (see .gitattributes for what is left out).
dist:
	@mkdir -p dist
	git archive --format=tar.gz --prefix=sashimi-$(VERSION)/ \
		-o dist/sashimi-$(VERSION).tar.gz $(REF)
	cd dist && sha256sum sashimi-$(VERSION).tar.gz > sashimi-$(VERSION).tar.gz.sha256

check:
	tools/run-tests.sh

clean:
	rm -rf build dist
