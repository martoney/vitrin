import gettext
import json
import os

from gi.repository import Gio, GLib
from xapp.SettingsWidgets import SettingsWidget, SettingsLabel

UUID = 'vitrin'
if not __file__.startswith('/usr/'):
    gettext.bindtextdomain(UUID, GLib.get_user_data_dir() + '/locale')


class Preview(SettingsWidget):
    def __init__(self, info, key, settings):
        SettingsWidget.__init__(self)
        self.settings = settings
        self.target = info['target']
        self.pack_start(SettingsLabel(gettext.dgettext(UUID, info['description'])), False, False, 0)
        self.connect('map', lambda *args: self.publish(os.getpid()))
        self.connect('unmap', lambda *args: self.publish(0))

    def publish(self, value):
        self.settings.settings[self.target]['value'] = value
        self.settings.save_settings()
        Gio.bus_get(Gio.BusType.SESSION, None, lambda source, result: Gio.bus_get_finish(result).call(
            'org.Cinnamon', '/org/Cinnamon', 'org.Cinnamon', 'updateSetting',
            GLib.Variant('(ssss)', (UUID, self.settings.instance_id, self.target, json.dumps(value))),
            None, Gio.DBusCallFlags.NONE, -1, None, None))
