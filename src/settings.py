from gi.repository import Gtk
from xapp.SettingsWidgets import SettingsWidget


class TabReset(SettingsWidget):
    def __init__(self, info, key, settings):
        super().__init__()
        self.connect('realize', self.attach)

    def attach(self, widget):
        self.get_ancestor(Gtk.ListBox).get_parent().hide()
        stack = self.get_ancestor(Gtk.Stack)
        scroll = self.get_ancestor(Gtk.ScrolledWindow)
        stack.set_vhomogeneous(False)
        if scroll:
            stack.connect('notify::visible-child', lambda *args: scroll.get_vadjustment().set_value(0))
