#!/usr/bin/env python3
"""Render the README previews on a private virtual desktop, with Vitrin's default settings.

    tests/integration/preview.py              render every preview
    tests/integration/preview.py NAME...      render some: bar, neon, menu
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

import run

W, H = 2560, 1440
MARGIN = 60
NAME = 'John Doe'

PREVIEWS = {
    'bar': dict(wallpaper='stripes', out=run.ROOT / 'spice' / 'screenshot.png'),
    'neon': dict(wallpaper='synthwave', out=run.ROOT / 'docs' / 'screenshot-neon.png'),
    'menu': dict(wallpaper='stripes', out=run.ROOT / 'docs' / 'screenshot-menu.png', menu=True),
}


def render(name, tmp):
    from PIL import Image
    spec = PREVIEWS[name]
    sc = dict(run.DEFAULTS, res=(W, H), scale=2, wallpaper=spec['wallpaper'])
    procs = []
    try:
        cin, display, *_ = run.boot(sc, tmp, procs)
        cin.eval('global.__vt.move(%d, %d)' % (W // 2, H // 3))
        top = H - 280 * 2
        if spec.get('menu'):
            cin.wait('global.__vt.menuApplet().userIcon._user.is_loaded')
            cin.eval('global.__vt.openMenu()')
            cin.wait('global.__vt.menuState().open')
            time.sleep(2)
            cin.eval(f'global.__vt.menuApplet().userIcon._label.text = {json.dumps(NAME)}')
            time.sleep(0.5)
            shown = cin.eval('global.__vt.menuApplet().userIcon._label.text')
            if shown != NAME:
                raise RuntimeError(f'the menu shows {shown!r} instead of {NAME!r}')
            top = max(0, round(cin.eval('global.__vt.menuState()')['y']) - MARGIN)
        time.sleep(1)
        shot = tmp / 'shot.png'
        subprocess.run(['import', '-display', display, '-window', 'root', str(shot)], check=True)
        image = Image.open(shot).convert('RGB').crop((0, top, W, H))
        if not spec.get('menu'):
            image = image.resize((W // 2, (H - top) // 2), Image.LANCZOS)
        image.save(tmp / 'preview.png')
    finally:
        for proc in reversed(procs):
            proc.terminate()
            proc.wait(5)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('names', nargs='*', help='previews to render: bar, neon, menu (default: all)')
    parser.add_argument('--inner', nargs=2, metavar=('NAME', 'DIR'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.inner:
        try:
            render(args.inner[0], Path(args.inner[1]))
        except Exception:
            (Path(args.inner[1]) / 'error.txt').write_text(traceback.format_exc())
        return 0
    unknown = [n for n in args.names if n not in PREVIEWS]
    if unknown:
        parser.error(f'unknown previews: {", ".join(unknown)}')
    failed = 0
    for name in args.names or PREVIEWS:
        tmp = Path(tempfile.mkdtemp(prefix=f'vitrin-preview-{name}-'))
        run.session(tmp, [__file__, '--inner', name, str(tmp)])
        result = tmp / 'preview.png'
        if result.exists():
            out = PREVIEWS[name]['out']
            out.parent.mkdir(exist_ok=True)
            shutil.copy(result, out)
            print(f'{name}: {out.relative_to(run.ROOT)}')
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            failed += 1
            error = tmp / 'error.txt'
            print(f'{name}: failed, session kept in {tmp}\n{error.read_text() if error.exists() else ""}', file=sys.stderr)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
