#!/bin/bash
# Builds ReelArabic.ttf (Cairo 800, Arabic + Latin) into $1
set -e
OUT=${1:-/home/claude/fonts3}; mkdir -p "$OUT"; T=$(mktemp -d); cd "$T"
npm pack @fontsource/cairo --silent >/dev/null 2>&1
tar xzf fontsource-cairo-*.tgz
pip install --quiet --break-system-packages fonttools brotli >/dev/null 2>&1 || true
python3 - "$OUT" <<'PY'
import sys
from fontTools.ttLib import TTFont
from fontTools.merge import Merger
out = sys.argv[1]
fs = []
for sub in ['arabic', 'latin']:
    f = TTFont(f'package/files/cairo-{sub}-800-normal.woff2'); f.flavor = None
    p = f'{sub}.ttf'; f.save(p); fs.append(p)
m = Merger(); font = m.merge(fs)
for rec in font['name'].names:
    if rec.nameID in (1, 4, 6, 16):
        rec.string = 'ReelArabic'
font.save(f'{out}/ReelArabic.ttf')
print('font ok')
PY
