import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

SOURCE = Path(__file__).resolve().parents[2] / 'src' / '6.6' / 'Preview.py'


class SettingsWidget:
    def __init__(self):
        self.handlers = {}

    def pack_start(self, *args):
        pass

    def get_parent(self):
        return None

    def connect(self, name, handler):
        self.handlers[name] = handler


def load(installed_at):
    repository = types.ModuleType('gi.repository')
    repository.Gio, repository.GLib, repository.GObject = mock.MagicMock(), mock.MagicMock(), mock.MagicMock()
    repository.GLib.get_user_data_dir.return_value = '/home/user/.local/share'
    widgets = types.ModuleType('xapp.SettingsWidgets')
    widgets.SettingsWidget, widgets.SettingsLabel = SettingsWidget, str
    modules = {'gi': types.ModuleType('gi'), 'gi.repository': repository, 'xapp': types.ModuleType('xapp'), 'xapp.SettingsWidgets': widgets}
    spec = importlib.util.spec_from_file_location('preview', SOURCE)
    module = importlib.util.module_from_spec(spec)
    module.__file__ = installed_at
    with mock.patch.dict(sys.modules, modules), mock.patch('gettext.bindtextdomain') as bind, \
            mock.patch.object(sys, 'dont_write_bytecode', True):
        spec.loader.exec_module(module)
    return module, repository.Gio, bind


class Preview(unittest.TestCase):
    def test_translations_come_from_the_home_folder_only_for_a_home_install(self):
        _, _, bind = load('/home/user/.local/share/cinnamon/extensions/vitrin/6.6/Preview.py')
        bind.assert_called_once_with('vitrin', '/home/user/.local/share/locale')
        _, _, bind = load('/usr/share/cinnamon/extensions/vitrin/6.6/Preview.py')
        bind.assert_not_called()

    def test_showing_the_sample_saves_the_flag_and_tells_cinnamon_without_blocking_and_hiding_it_waits_so_closing_cannot_lose_it(self):
        module, gio, _ = load('/usr/share/cinnamon/extensions/vitrin/6.6/Preview.py')
        settings = mock.MagicMock(settings={'notification-preview': {'value': 0}}, instance_id='vitrin')
        widget = module.Preview({'target': 'notification-preview', 'description': 'Sample'}, 'key', settings)
        with mock.patch.object(module.os, 'getpid', return_value=4242):
            widget.handlers['map']()
        self.assertEqual(settings.settings['notification-preview']['value'], 4242)
        settings.save_settings.assert_called_once_with()
        gio.bus_get_sync.assert_not_called()
        gio.bus_get.call_args.args[2](None, 'result')
        connection = gio.bus_get_finish.return_value
        connection.call_sync.assert_not_called()
        self.assertEqual(connection.call.call_args.args[:4], ('org.Cinnamon', '/org/Cinnamon', 'org.Cinnamon', 'updateSetting'))
        widget.handlers['unmap']()
        self.assertEqual(settings.settings['notification-preview']['value'], 0)
        hidden = gio.bus_get_sync.return_value.call_sync.call_args.args
        self.assertEqual(hidden[:4], ('org.Cinnamon', '/org/Cinnamon', 'org.Cinnamon', 'updateSetting'))
        self.assertEqual(settings.save_settings.call_count, 2)



SCHEMA = json.loads((SOURCE.parent / 'settings-schema.json').read_text())


class Handler:
    def __init__(self):
        self.settings = {key: {'value': item.get('default')} for key, item in SCHEMA.items() if isinstance(item, dict) and 'default' in item}
        self.settings['preset']['presets'] = SCHEMA['preset']['presets']
        self.bindings, self.listeners, self.widgets, self.saves = {}, {}, {}, 0

    def get_value(self, key):
        return self.settings[key]['value']

    def get_property(self, key, prop):
        return self.settings[key][prop]

    def listen(self, key, callback):
        self.listeners.setdefault(key, []).append(callback)

    def bind(self, key):
        self.bindings.setdefault(key, []).append({'key': key})

    def set_object_value(self, info, value):
        self.widgets[info['key']] = value

    def set_value(self, key, value):
        if value != self.settings[key]['value']:
            self.settings[key]['value'] = value
            self.saves += 1
            for callback in self.listeners.get(key, []):
                callback(key, value)


class Presets(unittest.TestCase):
    def setUp(self):
        module, _, _ = load('/usr/share/cinnamon/extensions/vitrin/6.6/Preview.py')
        self.handler = Handler()
        self.presets = SCHEMA['preset']['presets']
        for key in self.presets['morion']:
            self.handler.bind(key)
        self.handler.bind('preset')
        self.sync = module.Presets(self.handler)

    def test_picking_a_preset_shows_its_values_at_once_without_saving_or_leaving_it(self):
        self.handler.set_value('preset', 'howlite')
        for key, value in self.presets['howlite'].items():
            self.assertEqual(self.handler.get_value(key), value, key)
        changed = {key for key in self.presets['howlite'] if self.presets['howlite'][key] != self.presets['morion'][key]}
        self.assertEqual({key for key in self.handler.widgets if key != 'preset'}, changed)
        self.assertEqual(self.handler.get_value('preset'), 'howlite')
        self.assertEqual(self.handler.saves, 1)

    def test_moving_a_slider_switches_to_custom_at_once_and_back_when_it_matches_again(self):
        self.handler.set_value('preset', 'onyx')
        self.handler.set_value('blur', 7.5)
        self.assertEqual(self.handler.get_value('preset'), 'manual')
        self.assertEqual(self.handler.widgets['preset'], 'manual')
        self.handler.set_value('blur', self.presets['onyx']['blur'])
        self.assertEqual(self.handler.get_value('preset'), 'onyx')

    def test_picking_custom_keeps_the_values(self):
        self.handler.set_value('preset', 'diamond')
        self.handler.set_value('preset', 'manual')
        for key, value in self.presets['diamond'].items():
            self.assertEqual(self.handler.get_value(key), value, key)

    def test_matching_ignores_rounding_and_color_formatting(self):
        module, _, _ = load('/usr/share/cinnamon/extensions/vitrin/6.6/Preview.py')
        noisy = {**self.presets['howlite'], 'frost': self.presets['howlite']['frost'] + 1e-12, 'highlight-color': 'rgba(255, 255, 255, 0.22)'}
        self.assertEqual(module.match(noisy, self.presets), 'howlite')
        self.assertEqual(module.match({**noisy, 'highlight-color': 'rgba(255,255,255,0.3)'}, self.presets), 'manual')
        self.assertEqual(module.match({**noisy, 'adapt-glyphs': False}, self.presets), 'manual')


if __name__ == '__main__':
    unittest.main()
