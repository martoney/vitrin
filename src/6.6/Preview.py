import gettext
import json
import os
import re

from gi.repository import Gio, GLib, GObject
from xapp.SettingsWidgets import SettingsWidget, SettingsLabel

UUID = 'vitrin'
if not __file__.startswith('/usr/'):
    gettext.bindtextdomain(UUID, GLib.get_user_data_dir() + '/locale')


def color_parts(text):
    parts = [float(part) for part in re.findall(r'[\d.]+', str(text))]
    return parts + [1.0] if len(parts) == 3 else parts


def same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 0.005
    x, y = color_parts(a), color_parts(b)
    if isinstance(a, str) and len(x) == 4 and len(y) == 4:
        return all(abs(p - q) < 0.005 for p, q in zip(x, y))
    return a == b


def match(values, presets):
    return next((name for name, preset in presets.items() if all(same(values.get(key), value) for key, value in preset.items())), 'manual')


def descendants(widget):
    yield widget
    for child in widget.get_children() if hasattr(widget, 'get_children') else []:
        yield from descendants(child)


class Presets:
    def __init__(self, settings):
        self.settings = settings
        self.presets = settings.get_property('preset', 'presets')
        self.keys = list(next(iter(self.presets.values())))
        self.applying = False
        settings.listen('preset', self.picked)
        for key in self.keys:
            settings.listen(key, self.edited)

    def show(self, key, value):
        self.settings.settings[key]['value'] = value
        for info in self.settings.bindings.get(key, []):
            self.settings.set_object_value(info, value)
        for callback in self.settings.listeners.get(key, []):
            callback(key, value)

    def picked(self, key, name):
        preset = self.presets.get(name)
        if not preset or self.applying:
            return
        self.applying = True
        try:
            for key, value in preset.items():
                if not same(self.settings.get_value(key), value):
                    self.show(key, value)
        finally:
            self.applying = False

    def edited(self, *args):
        if self.applying:
            return
        name = match({key: self.settings.get_value(key) for key in self.keys}, self.presets)
        if self.settings.get_value('preset') != name:
            self.show('preset', name)


class Preview(SettingsWidget):
    def __init__(self, info, key, settings):
        SettingsWidget.__init__(self)
        self.settings = settings
        self.target = info['target']
        if not hasattr(settings, 'vitrin_presets'):
            settings.vitrin_presets = Presets(settings)
        self.pack_start(SettingsLabel(gettext.dgettext(UUID, info['description'])), False, False, 0)
        self.connect('map', lambda *args: self.publish(os.getpid()))
        self.connect('unmap', lambda *args: self.publish(0))
        GLib.idle_add(self.collapse)

    def collapse(self):
        page = self.get_parent()
        while page and type(page).__name__ != 'SettingsPage':
            page = page.get_parent()
        for child in page.get_children() if page else []:
            if hasattr(child, 'set_reveal_child'):
                child.bind_property('reveal-child', child, 'visible', GObject.BindingFlags.SYNC_CREATE)
        for widget in descendants(page) if page else []:
            if getattr(widget, 'op', None) == '=' and str(widget.key).endswith('-background'):
                self.require_custom(widget)
        return False

    def require_custom(self, revealer):
        style = revealer.key[:-len('background')] + 'style'

        def update(*args):
            revealer.set_reveal_child(self.settings.get_value(style) == 'own' and self.settings.get_value(revealer.key) == revealer.value)
        self.settings.listen(style, update)
        self.settings.listen(revealer.key, update)
        update()

    def publish(self, value):
        self.settings.settings[self.target]['value'] = value
        self.settings.save_settings()
        args = ('org.Cinnamon', '/org/Cinnamon', 'org.Cinnamon', 'updateSetting',
                GLib.Variant('(ssss)', (UUID, self.settings.instance_id, self.target, json.dumps(value))), None, Gio.DBusCallFlags.NONE, 1000)
        if value:
            Gio.bus_get(Gio.BusType.SESSION, None, lambda source, result: Gio.bus_get_finish(result).call(*args, None, None, None))
        else:
            Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(*args, None)
