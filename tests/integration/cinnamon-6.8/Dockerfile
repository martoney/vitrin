FROM linuxmintd/mint27-amd64

RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        cinnamon mint-artwork mint-themes mint-x-icons mint-y-icons fonts-ubuntu \
        xserver-xorg-core xserver-xorg-video-dummy xcvt dbus dbus-user-session libglib2.0-bin \
        python3 python3-gi python3-pil gir1.2-gtk-3.0 imagemagick \
    && rm -rf /var/lib/apt/lists/*

COPY entrypoint.sh /usr/local/bin/vitrin-tests
WORKDIR /vitrin
ENTRYPOINT ["vitrin-tests"]
