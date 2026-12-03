FROM linuxmintd/mint27-amd64

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        cinnamon mint-artwork mint-themes mint-x-icons mint-y-icons fonts-ubuntu \
        xserver-xorg-core xserver-xorg-video-dummy xcvt dbus dbus-user-session libglib2.0-bin \
        python3 python3-gi python3-pil gir1.2-gtk-3.0 imagemagick gnupg apt-utils \
    && rm -rf /var/lib/apt/lists/*

RUN printf '[Desktop Entry]\nType=Application\nName=Firefox\nExec=true\nIcon=firefox\n' > /usr/share/applications/firefox.desktop \
    && printf '[Desktop Entry]\nType=Application\nName=Terminal\nExec=true\nIcon=org.gnome.Terminal\n' > /usr/share/applications/org.gnome.Terminal.desktop \
    && python3 -c "import json; p = '/usr/share/cinnamon/applets/grouped-window-list@cinnamon.org/settings-schema.json'; s = json.load(open(p)); s['pinned-apps']['default'] = ['nemo.desktop', 'firefox.desktop', 'org.gnome.Terminal.desktop']; json.dump(s, open(p, 'w'), indent=4)"

COPY entrypoint.sh /usr/local/bin/vitrin-tests
WORKDIR /vitrin
ENTRYPOINT ["vitrin-tests"]
