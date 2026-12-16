#!/usr/bin/env python3
"""Publish a vcctrl target to Home Assistant over MQTT, read-only.

The owner chose this on 2026-12-16 after reviewing espkvm (its kvm_mqtt).
What it is for: Home Assistant switches the Gateway's plug and pings the
Gateway on its own, knowing nothing about vcctrl -- an HA switch leaves no
line in vcctrl's power log, and every round needs a hand-made pause of HA's
pings. With this, HA sees the rig as one device: whether the plug is on and
what it draws, the video state, the board, the DOS hardware reading, a still
of the screen, and ROUND IN PROGRESS (someone holds the input lock), which
HA can use to leave the target alone.

READ-ONLY, BY DESIGN. It never subscribes and has no command topic: power
and input stay behind their own gates (rig power needs the owner's passkey),
and an MQTT button would be a way around that. It only issues GETs to the
private KVM on loopback (the same /public.json and /shot.jpg the public
mirror polls), so it can see nothing the mirror cannot.

No paho: the daemon host has no internet route to install one, and the
subset needed here (CONNECT with a last will, retained PUBLISH at QoS 0,
PINGREQ) is a page of MQTT 3.1.1.

Configuration, all from the environment (see pi/vcctrl-mqtt.service):
  VCCTRL_MQTT_HOST           broker host (required)
  VCCTRL_MQTT_PORT           1883
  VCCTRL_MQTT_USER           login (optional)
  VCCTRL_MQTT_PASSWORD_FILE  file holding the password (optional; never the
                             password itself in the environment)
  VCCTRL_MQTT_PREFIX         discovery prefix, "homeassistant"
  VCCTRL_MQTT_ID             device id and topic base, "vcctrl_gateway2000"
  VCCTRL_MQTT_UPSTREAM       private KVM, "http://127.0.0.1:8080"
  VCCTRL_MQTT_INTERVAL       state poll seconds, 15
  VCCTRL_MQTT_SHOT_INTERVAL  screen still seconds, 60 (0 disables)
"""

import json
import os
import socket
import struct
import sys
import threading
import time
import urllib.error
import urllib.request

# -- MQTT 3.1.1, publish-only ------------------------------------------------


def _remaining_length(n):
    out = bytearray()
    while True:
        byte = n % 128
        n //= 128
        if n:
            byte |= 0x80
        out.append(byte)
        if not n:
            return bytes(out)


def _str(s):
    b = s.encode("utf-8") if isinstance(s, str) else s
    return struct.pack("!H", len(b)) + b


def connect_packet(client_id, keepalive, will_topic, will_payload,
                   user=None, password=None):
    """CONNECT with a retained QoS 0 last will and a clean session."""
    flags = 0x02 | 0x04 | 0x20          # clean session, will, will retain
    payload = _str(client_id) + _str(will_topic) + _str(will_payload)
    if user is not None:
        flags |= 0x80
        payload += _str(user)
        if password is not None:
            flags |= 0x40
            payload += _str(password)
    var = _str("MQTT") + bytes([4, flags]) + struct.pack("!H", keepalive)
    body = var + payload
    return bytes([0x10]) + _remaining_length(len(body)) + body


def publish_packet(topic, payload, retain=True):
    """PUBLISH at QoS 0."""
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    body = _str(topic) + payload
    return (bytes([0x30 | (0x01 if retain else 0)]) +
            _remaining_length(len(body)) + body)


PINGREQ = b"\xc0\x00"
DISCONNECT = b"\xe0\x00"

CONNACK_REASONS = {1: "unacceptable protocol version",
                   2: "client id rejected", 3: "server unavailable",
                   4: "bad user name or password", 5: "not authorised"}


class MqttClient(object):
    def __init__(self, host, port, client_id, will_topic, will_payload,
                 user=None, password=None, keepalive=60, timeout=10.0):
        self.host, self.port = host, port
        self.client_id = client_id
        self.will = (will_topic, will_payload)
        self.user, self.password = user, password
        self.keepalive = keepalive
        self.timeout = timeout
        self.sock = None
        self.lock = threading.Lock()
        self.last_send = 0.0

    def connect(self):
        s = socket.create_connection((self.host, self.port), self.timeout)
        s.settimeout(self.timeout)
        s.sendall(connect_packet(self.client_id, self.keepalive,
                                 self.will[0], self.will[1],
                                 self.user, self.password))
        ack = _recv_exact(s, 4)
        if ack[0] != 0x20:
            s.close()
            raise ConnectionError("broker answered 0x%02x, not CONNACK"
                                  % ack[0])
        if ack[3] != 0:
            s.close()
            raise ConnectionError("broker refused the connection: %s"
                                  % CONNACK_REASONS.get(ack[3], ack[3]))
        self.sock = s
        self.last_send = time.time()

    def publish(self, topic, payload, retain=True):
        with self.lock:
            self.sock.sendall(publish_packet(topic, payload, retain))
            self.last_send = time.time()

    def ping_if_due(self):
        """Keep the session alive. The broker's PINGRESP is not read: this
        client never reads after CONNACK, and a dead link shows up as a
        failed send, which reconnects."""
        if time.time() - self.last_send > self.keepalive / 2.0:
            with self.lock:
                self.sock.sendall(PINGREQ)
                self.last_send = time.time()
            self._drain()

    def _drain(self):
        """Discard whatever the broker sent (PINGRESPs), without blocking."""
        try:
            self.sock.setblocking(False)
            while self.sock.recv(4096):
                pass
        except (BlockingIOError, InterruptedError):
            pass
        finally:
            self.sock.settimeout(self.timeout)

    def close(self, graceful=True):
        if self.sock is None:
            return
        try:
            if graceful:
                self.sock.sendall(DISCONNECT)
        except OSError:
            pass
        try:
            self.sock.close()
        finally:
            self.sock = None


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("broker closed the connection")
        buf += chunk
    return buf


# -- Home Assistant discovery ------------------------------------------------

# (component, object id, name, template, extra config). Templates read the
# one retained state document this publishes (see state_doc).
ENTITIES = [
    ("binary_sensor", "plug", "Plug",
     "{{ 'ON' if value_json.plug_on else 'OFF' }}",
     {"device_class": "power"}),
    ("sensor", "draw", "Power draw",
     "{{ value_json.draw_w }}",
     {"device_class": "power", "unit_of_measurement": "W",
      "state_class": "measurement"}),
    ("binary_sensor", "round", "Round in progress",
     "{{ 'ON' if value_json.round else 'OFF' }}",
     {"device_class": "running", "icon": "mdi:test-tube",
      "json_attributes_topic": None,       # filled in: the lock holder
      }),
    ("sensor", "video", "Video",
     "{{ value_json.video }}",
     {"icon": "mdi:video-input-component"}),
    ("sensor", "board", "Board",
     "{{ value_json.board }}",
     {"icon": "mdi:expansion-card", "entity_category": "diagnostic"}),
    ("sensor", "cpu", "CPU",
     "{{ value_json.cpu }}",
     {"icon": "mdi:cpu-32-bit", "entity_category": "diagnostic",
      "json_attributes_topic": None}),     # filled in: the whole reading
]


def topics(dev_id, prefix):
    base = "vcctrl/%s" % dev_id
    return {"base": base,
            "state": base + "/state",
            "avail": base + "/availability",
            "lock": base + "/lock",
            "sysinfo": base + "/sysinfo",
            "screen": base + "/screen",
            "prefix": prefix}


def discovery(dev_id, prefix, device_name, model, sw_version):
    """[(topic, payload)] announcing every entity, retained."""
    t = topics(dev_id, prefix)
    device = {"identifiers": [dev_id], "name": device_name,
              "manufacturer": "vcctrl", "model": model,
              "sw_version": sw_version}
    out = []
    for comp, obj, name, tmpl, extra in ENTITIES:
        cfg = {"name": name,
               "unique_id": "%s_%s" % (dev_id, obj),
               "state_topic": t["state"],
               "value_template": tmpl,
               "availability_topic": t["avail"],
               "device": device}
        for k, v in extra.items():
            if k == "json_attributes_topic":
                cfg[k] = t["lock"] if obj == "round" else t["sysinfo"]
            else:
                cfg[k] = v
        out.append(("%s/%s/%s/%s/config" % (prefix, comp, dev_id, obj),
                    json.dumps(cfg, separators=(",", ":"))))
    cam = {"name": "Screen", "unique_id": "%s_screen" % dev_id,
"topic": t["screen"],
           "availability_topic": t["avail"], "device": device}
    out.append(("%s/camera/%s/screen/config" % (prefix, dev_id),
                json.dumps(cam, separators=(",", ":"))))
    return out


def state_doc(pub):
    """The retained state document, from the daemon's /public.json.

    `round` is the input lock being held: every harness round, file job and
    session typing at the target holds it, and nothing else does."""
    power = pub.get("power") or {}
    lock = pub.get("lock") or {}
    video = pub.get("video") or {}
    board = pub.get("board") or {}
    fields = ((pub.get("sysinfo") or {}).get("fields") or {})
    mw = power.get("power_mw")
    return {
        "plug_on": bool(power.get("on")),
        "draw_w": round(mw / 1000.0, 1) if isinstance(mw, (int, float)) else None,
        "round": lock.get("owner") is not None,
        "video": video.get("state") or "unknown",
        "board": board.get("target") or board.get("name") or "unknown",
        "cpu": fields.get("CPU") or "unknown",
    }


def lock_doc(pub):
    lock = pub.get("lock") or {}
    return {"holder": lock.get("owner"), "held_s": lock.get("held_s")}


def sysinfo_doc(pub):
    s = pub.get("sysinfo") or {}
    out = dict(s.get("fields") or {})
    out["reading_age_s"] = s.get("age_s")
    return out


# -- the loop ----------------------------------------------------------------


def _get(upstream, path, timeout=5.0):
    try:
        with urllib.request.urlopen(upstream + path, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as exc:
        return exc.code, b""
    except Exception:
        return None, None


def _env(name, default=None):
    v = os.environ.get(name)
    return v if v not in (None, "") else default


def main():
    host = _env("VCCTRL_MQTT_HOST")
    if not host:
        sys.exit("vcmqtt: VCCTRL_MQTT_HOST is not set")
    port = int(_env("VCCTRL_MQTT_PORT", "1883"))
    user = _env("VCCTRL_MQTT_USER")
    password = None
    pw_file = _env("VCCTRL_MQTT_PASSWORD_FILE")
    if pw_file:
        with open(pw_file) as fh:
            password = fh.read().strip()
    prefix = _env("VCCTRL_MQTT_PREFIX", "homeassistant")
    dev_id = _env("VCCTRL_MQTT_ID", "vcctrl_gateway2000")
    upstream = _env("VCCTRL_MQTT_UPSTREAM", "http://127.0.0.1:8080")
    interval = float(_env("VCCTRL_MQTT_INTERVAL", "15"))
    shot_every = float(_env("VCCTRL_MQTT_SHOT_INTERVAL", "60"))
    t = topics(dev_id, prefix)

    backoff = 5.0
    while True:
        client = MqttClient(host, port, dev_id, t["avail"], "offline",
                            user, password)
        try:
            client.connect()
            print("vcmqtt: connected to %s:%d as %s" % (host, port, dev_id))
            backoff = 5.0
            _run(client, t, dev_id, prefix, upstream, interval, shot_every)
        except (OSError, ConnectionError) as exc:
            print("vcmqtt: %s; retrying in %.0f s" % (exc, backoff))
        finally:
            client.close(graceful=False)
        time.sleep(backoff)
        backoff = min(backoff * 2, 300.0)


def _run(client, t, dev_id, prefix, upstream, interval, shot_every):
    announced = None
    last_shot = 0.0
    avail = None
    while True:
        status, body = _get(upstream, "/public.json")
        pub = None
        if status == 200 and body:
            try:
                pub = json.loads(body)
            except ValueError:
                pub = None
        now_avail = "online" if pub is not None else "offline"
        if pub is not None:
            board = pub.get("board") or {}
            name = "vcctrl %s" % (board.get("target") or dev_id)
            model = "%s (%s)" % (board.get("name") or "unknown board",
                                 (pub.get("machine") or {}).get("kind")
                                 or "unknown")
            key = (name, model, pub.get("build"))
            if key != announced:
                for topic, payload in discovery(dev_id, t["prefix"], name,
                                                model, pub.get("build")):
                    client.publish(topic, payload)
                announced = key
            client.publish(t["state"], json.dumps(state_doc(pub)))
            client.publish(t["lock"], json.dumps(lock_doc(pub)))
            client.publish(t["sysinfo"], json.dumps(sysinfo_doc(pub)))
            if shot_every and time.time() - last_shot >= shot_every:
                s_status, jpeg = _get(upstream, "/shot.jpg")
                # Only a real picture: /shot.jpg answers non-200 when there
                # is none, and an old still is better than a blank one.
                if s_status == 200 and jpeg:
                    client.publish(t["screen"], jpeg)
                last_shot = time.time()
        if now_avail != avail:
            client.publish(t["avail"], now_avail)
            avail = now_avail
        client.ping_if_due()
        time.sleep(interval)


if __name__ == "__main__":
    main()
