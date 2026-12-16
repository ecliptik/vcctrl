# Home Assistant over MQTT (read-only)

`daemon/vcmqtt.py` announces a vcctrl target to Home Assistant through MQTT
discovery, as one device. It is **read-only**: it never subscribes and has
no command topic. Power and input keep their own gates (rig power needs the
owner's passkey), so Home Assistant can watch the rig but not drive it.

The idea comes from espkvm's `kvm_mqtt` (owner's choice, 2026-12-16). Why it
matters here: HA switches the Gateway's plug and pings the Gateway on its
own, without knowing whether a round is running. An HA plug switch leaves no
line in vcctrl's power log, and every round needs a hand-made pause of HA's
pings. With a "round in progress" sensor, HA can leave the target alone by
itself.

## What HA sees

| Entity | From `/public.json` |
|---|---|
| Plug (binary_sensor, power) | `power.on` |
| Power draw (sensor, W) | `power.power_mw` / 1000; null on an unmetered plug |
| Round in progress (binary_sensor, running) | the input lock is held; attributes: holder, seconds held |
| Video (sensor) | `video.state`: locked, frozen, nosignal, unavailable |
| Board (sensor, diagnostic) | `board.target` |
| CPU (sensor, diagnostic) | the dinspect reading; attributes: every field and the reading's age |
| Screen (camera) | `/shot.jpg`, at most once a minute, only when there is a picture |

Topics: `vcctrl/<id>/state`, `/lock`, `/sysinfo`, `/screen` and
`/availability` (retained; the last will sets it `offline`). Discovery goes
under `homeassistant/<component>/<id>/<object>/config`.

## How it runs

A separate process on the daemon host, as the unprivileged `vcctrl-ro` user
(like the public mirror). It makes only loopback GETs to the private KVM,
plus one connection to the broker. It speaks MQTT 3.1.1 itself (connect with
a last will, retained QoS 0 publish, ping), because the daemon host has no
internet route to install a client library.

**Opt-in by a file the operator writes:** `/etc/vcctrl/mqtt.env` with
`VCCTRL_MQTT_HOST`, `VCCTRL_MQTT_USER` and `VCCTRL_MQTT_PASSWORD_FILE` (a
file readable only by `vcctrl-ro`; never the password itself). The other
settings and their defaults are in the module docstring. Without the env
file, `pi/install.sh` installs nothing, so no deploy turns the publisher on
or writes a credential to the Pi. With it, a deploy or
`pi/install.sh --mqtt-only` installs and restarts `vcctrl-mqtt.service`.

## Status, 2026-12-16

Built and tested against a fake broker and a fake KVM
(`test_vcmqtt_publishes_read_only_home_assistant_discovery`). Not deployed.
The broker (HA's Mosquitto add-on) had no ACLs, so any login could publish
to every topic. The owner approved an ACL-limited login for vcctrl, which
services sets up. The publisher goes live once that login exists.
