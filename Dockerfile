# syntax=docker/dockerfile:1
ARG BASE_IMAGE=ghcr.io/games-on-whales/steam:fedora@sha256:0041c8ac97394c8c0f50561e6a62d3568d881197283a22de4fa73546589caa1a
FROM ${BASE_IMAGE} AS probe-builder
COPY build/check-support.sh /tmp/check-support.sh
RUN bash /tmp/check-support.sh && test "$(uname -m)" = x86_64 && \
    dnf -y --refresh --setopt=*.skip_if_unavailable=False upgrade && \
    dnf -y install gcc glibc-devel.x86_64 glibc-devel.i686 vulkan-loader-devel.x86_64 vulkan-loader-devel.i686
COPY tests/vulkan-device.c /src/vulkan-device.c
RUN gcc -Wall -Wextra -Werror /src/vulkan-device.c -lvulkan -o /vulkan-device-64 && \
    gcc -m32 -Wall -Wextra -Werror /src/vulkan-device.c -lvulkan -o /vulkan-device-32
FROM ${BASE_IMAGE} AS runtime
ARG IMAGE_SOURCE=""
ARG IMAGE_REVISION=local
ARG BASE_IMAGE
ARG BASE_DIGEST=sha256:0041c8ac97394c8c0f50561e6a62d3568d881197283a22de4fa73546589caa1a
LABEL org.opencontainers.image.title="wolf-steam" \
       org.opencontainers.image.source=$IMAGE_SOURCE \
       org.opencontainers.image.revision=$IMAGE_REVISION \
       org.opencontainers.image.base.name=$BASE_IMAGE \
       org.opencontainers.image.base.digest=$BASE_DIGEST \
       io.github.joshcollis.wolf-steam.support-end="2027-12-08" \
       org.opencontainers.image.licenses="MIT"
COPY build/check-support.sh build/package-evidence.py /tmp/
# Preserve GoW's capability-aware patched bwrap across RPM upgrades. Do not run
# upstream s6/cont-init (Decky, home migrations, host services): our entrypoint owns
# the session. Steam and its multilib dependencies already come from GoW.
RUN bash /tmp/check-support.sh && test "$(uname -m)" = x86_64 && \
    test "${BASE_IMAGE##*@}" = "$BASE_DIGEST" && \
    cp /usr/bin/bwrap /tmp/gow-bwrap && \
    dnf -y --refresh --setopt=*.skip_if_unavailable=False upgrade && \
    dnf -y install \
      ca-certificates curl python3 python3-dbus python3-gobject util-linux \
      dbus-daemon dbus-tools NetworkManager ibus zenity pulseaudio-utils \
      glibc-langpack-en pciutils sway gamescope xorg-x11-server-Xwayland \
      wayland-utils glx-utils mesa-demos \
      mesa-vulkan-drivers.x86_64 mesa-vulkan-drivers.i686 \
      mesa-dri-drivers.x86_64 mesa-dri-drivers.i686 \
      vulkan-loader.x86_64 vulkan-loader.i686 vulkan-tools \
      dejavu-sans-fonts xdg-utils procps-ng jq libcap && \
    test -x /usr/bin/gosu && \
    install -m 755 /tmp/gow-bwrap /usr/bin/bwrap && \
    if [ -n "$(getcap /usr/bin/gamescope)" ]; then setcap -r /usr/bin/gamescope; fi && \
    test -z "$(getcap /usr/bin/gamescope)" && \
    groupadd -g 1000 retro && useradd -m -u 1000 -g retro -s /bin/bash retro && \
    mkdir -p /usr/share/wolf-steam && \
    cp /etc/os-release /usr/share/wolf-steam/base-os-release && \
    printf '%s\n' "$BASE_IMAGE" > /usr/share/wolf-steam/base-image.txt && \
    sha256sum /usr/bin/bwrap > /usr/share/wolf-steam/gow-bwrap.sha256 && \
    python3 /tmp/package-evidence.py /usr/share/wolf-steam && \
    dnf clean all && rm /tmp/gow-bwrap /tmp/check-support.sh /tmp/package-evidence.py
COPY --from=probe-builder /vulkan-device-64 /vulkan-device-32 /opt/whale-steam/
COPY --chmod=755 scripts/ /opt/whale-steam/
COPY --chmod=644 scripts/NetworkManager.conf /etc/NetworkManager/NetworkManager.conf
COPY --chmod=644 scripts/session-power.conf /etc/dbus-1/system.d/wolf-steam.conf
RUN cp /usr/bin/steam /usr/share/wolf-steam/gow-steam-wrapper.sh && \
    ln -sf /opt/whale-steam/steam-launch /usr/bin/steam && \
    mkdir -p /usr/games && ln -s /opt/whale-steam/steam-launch /usr/games/steam && \
    ln -sf /opt/whale-steam/steamos-session-select /usr/bin/steamos-session-select && \
    chown -R retro:retro /home/retro
# The chown above applies only to inherited image files (GoW seeds root-owned
# .local/share/wget). Runtime mounts are NEVER recursively chowned.
COPY LICENSE NOTICE.md /usr/share/doc/wolf-steam/
COPY vendor/gow/LICENSE /usr/share/doc/wolf-steam/gow-LICENSE
COPY tests/ /opt/whale-steam/tests/
ENV HOME=/home/retro PUID=1000 PGID=1000 RUN_SWAY=false RUN_GAMESCOPE=true LANG=en_US.UTF-8
ENTRYPOINT ["/opt/whale-steam/entrypoint.sh"]
