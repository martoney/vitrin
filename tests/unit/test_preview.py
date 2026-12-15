import importlib.util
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

    def connect(self, name, handler):
        self.handlers[name] = handler


def load(installed_at):
    repository = types.ModuleType('gi.repository')
    repository.Gio, repository.GLib = mock.MagicMock(), mock.MagicMock()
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

    def test_showing_the_tab_saves_the_flag_and_tells_cinnamon_without_blocking(self):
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


if __name__ == '__main__':
    unittest.main()
