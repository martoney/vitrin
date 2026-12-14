#!/usr/bin/env python3
"""Render the README previews on a private virtual desktop, with Vitrin's default settings. The menu
preview also turns on glass title bars and shows a terminal beside the home menu.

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
TERMINAL_FRAME = (1580, 600, 940, 236)
COMMAND = 'toilet VITRIN --font future | lolcat -F 0.7 -S 5'

TERMINAL_PY = '''
import os, sys, gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, GLib, Gtk, Pango, Vte


def rgba(spec):
    color = Gdk.RGBA()
    color.parse(spec)
    return color


def type_command():
    t.feed_child((sys.argv[1] + "\\n").encode())
    return GLib.SOURCE_REMOVE


w = Gtk.Window(title="Terminal")
t = Vte.Terminal()
t.set_font(Pango.FontDescription("Monospace 11"))
t.set_colors(rgba("#d8d8d8"), rgba("#16181d"), None)
t.set_cursor_blink_mode(Vte.CursorBlinkMode.OFF)
w.add(t)
w.set_default_size(int(sys.argv[4]), int(sys.argv[5]))
w.move(int(sys.argv[2]), int(sys.argv[3]))
w.connect("destroy", Gtk.main_quit)
env = ["PS1=$ ", "TERM=xterm-256color", "PATH=" + os.environ["PATH"] + ":/usr/games", "HOME=" + os.environ["HOME"]]
t.spawn_async(Vte.PtyFlags.DEFAULT, os.environ["HOME"], ["/bin/bash", "--norc", "--noprofile", "-i"], env,
              GLib.SpawnFlags.DEFAULT, None, None, -1, None, None)
GLib.timeout_add(1000, type_command)
w.show_all()
Gtk.main()
'''

PREVIEWS = {
    'bar': dict(wallpaper='stripes', out=run.ROOT / 'spice' / 'screenshot.png'),
    'neon': dict(wallpaper='synthwave', out=run.ROOT / 'docs' / 'screenshot-neon.png'),
    'menu': dict(wallpaper='stripes', out=run.ROOT / 'docs' / 'screenshot-menu.png', menu=True, settings={'titlebar-enabled': True}),
}


def render(name, tmp):
    from PIL import Image
    spec = PREVIEWS[name]
    sc = dict(run.DEFAULTS, res=(W, H), scale=2, xsettings=spec.get('menu', False), wallpaper=spec['wallpaper'], settings=spec.get('settings', {}))
    procs = []
    try:
        cin, display, env, log, *_ = run.boot(sc, tmp, procs)
        cin.eval('global.__vt.move(%d, %d)' % (W // 2, H // 3))
        top = H - 280 * 2
        if spec.get('menu'):
            frame = [str(v // 2) for v in TERMINAL_FRAME]
            procs.append(subprocess.Popen([sys.executable, '-c', TERMINAL_PY, COMMAND, *frame], env=dict(env, GDK_SCALE='2', GDK_DPI_SCALE='0.5'), stdout=log, stderr=log))
            cin.wait('global.__vt.colorWindow("Terminal") !== null', 15)
            time.sleep(5)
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
