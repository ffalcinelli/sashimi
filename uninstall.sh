#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
#
# Remove everything install.sh set up: same as `./install.sh --uninstall`.
exec "$(dirname "${BASH_SOURCE[0]}")/install.sh" --uninstall "$@"
