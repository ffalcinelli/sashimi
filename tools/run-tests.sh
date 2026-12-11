#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Fabio Falcinelli
#
# Run the whole test suite. Tests that need f3d, sushi or a display skip
# themselves when those are missing. In headless CI, wrap with `xvfb-run -a`.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "== Python unit and protocol tests"
python3 -m unittest discover -s tests -v

echo "== Plugin smoke test (GJS)"
if ! command -v gjs >/dev/null; then
    echo "SKIP: gjs not installed"
    exit 0
fi
status=0
gjs -m tests/plugin_smoke.js || status=$?
if [ "$status" = 77 ]; then
    echo "SKIP: sushi not installed"
elif [ "$status" != 0 ]; then
    exit "$status"
fi
