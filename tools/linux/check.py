import os
import socket
import struct
import subprocess
import sys
import traceback
from collections import deque

from gi.repository import Gio, GLib

SERVICE = "ai.pamir.Lapis1"
PATH = "/ai/pamir/Lapis1/"
HEADER = struct.Struct("<4sHHHHIIIQQQII")
LED = 4294967301
IMU = 4294967303
CAPS = (1, 400, 240, 50, "MONO_1BPP_MSB_FIRST", 40, 30, 24, 2, "private-test-daemon")
MANAGER = "AppWindowManager"
WINDOW = "/ai/pamir/Lapis1/AppWindows/Fixture"

EXPECTED_CALLS = [
    (MANAGER, "GetCapabilities", "", (), "uqqqsyqyqs", CAPS),
    (MANAGER, "GetCapabilities", "", (), "uqqqsyqyqs", CAPS),
    (MANAGER, "GetChromeCapabilities", "", (), "qqqqq", (4, 0, 215, 400, 25)),
    (MANAGER, "ListIcons", "", (), "as", (["test-icon"],)),
    (MANAGER, "GetInputCapabilities", "", (), "u", (3,)),
    (MANAGER, "CreateWindow", "ssh", ("Fixture", "test-icon", 0), "o", (WINDOW,)),
    (MANAGER, "GetPresentationState", "", (), "tsouuss", (1, "window", WINDOW, 2, 1, "Fixture", "test-icon")),
    ("LedControl", "Acquire", "uuu", (1, 2, 1500), "t", (LED,)),
    ("LedControl", "Renew", "tu", (LED, 2500)),
    ("LedControl", "StartPreset", "tysb", (LED, 3, "amber", True)),
    ("LedControl", "StartPresetHsv", "tyqyyb", (LED, 4, 359, 128, 200, False)),
    ("LedControl", "SetPixels", "ta(yyy)", (LED, [(10, 20, 30)] * 8)),
    ("LedControl", "SetBrightness", "ty", (LED, 64)),
    ("LedControl", "SetStepInterval", "tq", (LED, 8)),
    ("LedControl", "Release", "t", (LED,)),
    ("Audio", "GetVolume", "", (), "y", (77,)),
    ("Audio", "SetVolume", "y", (33,)),
    ("Audio", "SetMute", "b", (True,)),
    ("Audio", "SetMicMuted", "b", (True,)),
    ("Audio", "SelectSink", "s", ("Bluetooth",)),
    ("Audio", "SelectSource", "s", ("Auto",)),
    ("Nfc", "ReadNdef", "", (), "ay", ([0, 127, 255],)),
    ("Nfc", "WriteNdef", "ay", ([],)),
    ("Nfc", "WriteNdef", "ay", ([0, 127, 255],)),
    ("Kvm", "CaptureFrameWithMetadata", "u", (640,), "ttuuay", (4294967302, 12345, 640, 360, [255, 216, 255, 217])),
    ("Kvm", "ArmHid", "u", (1500,), "u", (1500,)),
    ("Kvm", "ArmHidAs", "us", (2000, "Fixture"), "u", (2000,)),
    ("Kvm", "SendKeyboardReport", "ay", ([0] * 8,)),
    ("Kvm", "TapKey", "sasu", ("enter", ["ctrl", "shift"], 50)),
    ("Kvm", "SendText", "su", ("abc", 20), "u", (3,)),
    ("Kvm", "SendRelativeMouse", "ynnn", (0, -127, 9, -1)),
    ("Kvm", "SendAbsoluteMouse", "yuun", (1, 2048, 1024, -3)),
    ("Kvm", "ClickAbsolute", "yuuyu", (1, 2048, 1024, 2, 40)),
    ("Kvm", "ExtendHid", "u", (2500,), "u", (2500,)),
    ("Kvm", "ExtendHid", "u", (3000,)),
    ("Kvm", "DisarmHid", "", ()),
    ("Imu", "ClaimSensor", "u", (20,), "t", (IMU,)),
    ("Imu", "ReleaseSensor", "t", (IMU,)),
]


def packet(kind, flags, serial, token=19, stamp=0):
    return HEADER.pack(b"LPFW", 1, kind, 56, flags, 1, 2, 3, serial, token, stamp, 0, 0)


def send_signals(bus, sender):
    for interface, member, signature, values in [
        ("Power", "HealthdLivenessChanged", "b", (True,)),
        ("Battery", "ChargingStateChanged", "sy", ("Charging", 17)),
        ("Storage", "SnapshotChanged", "t", (4294967304,)),
        ("Fingerprint", "NavigationGesture", "sts", ("Wake", 987, "wakeup")),
        ("Nfc", "TagDetected", "sas", ("fixture", ["first", "second"])),
        ("Kvm", "StatusChanged", "bb", (True, False)),
        ("Kvm", "HidControlChanged", "sss", (":1.8", ":1.7", "preempted")),
        ("Kvm", "HidPointerMoved", "uuss", (2048, 1024, ":1.8", "Fixture")),
        ("Expander", "Expander3v3FaultChanged", "b", (True,)),
        ("Expander", "Expander5vFaultChanged", "b", (False,)),
        ("Imu", "Samples", "a(x(ddd)(ddd)(dddd))",
         ([(42, (0., -0.5, 1.), (2., 3., 4.), (1., 0., 0., 0.))],)),
    ]:
        bus.emit_signal(sender, PATH + interface, SERVICE + "." + interface, member,
                        GLib.Variant("(" + signature + ")", values))
    bus.emit_signal(sender, PATH + "Kvm", "org.freedesktop.DBus.Properties", "PropertiesChanged",
                    GLib.Variant("(sa{sv}as)", (SERVICE + ".Kvm", {"HidArmed": GLib.Variant("b", True)},
                                               ["HidArmRemainingMs"])))


class Device:
    def __init__(self):
        self.expected = deque(EXPECTED_CALLS)
        self.peer = None
        self.sender = None
        self.error = None

    def dispatch(self, bus, message, incoming, _):
        if not incoming or message.get_message_type() != Gio.DBusMessageType.METHOD_CALL:
            return message
        try:
            reply = self.reply(bus, message)
        except Exception:
            self.error = traceback.format_exc()
            reply = message.new_method_error_literal(SERVICE + ".Error.Fixture", self.error)
        bus.send_message(reply, Gio.DBusSendMessageFlags.NONE)
        return None

    def reply(self, bus, message):
        interface, member, signature, args, *result = self.expected.popleft()
        self.sender = self.sender or message.get_sender()
        body = message.get_body()
        actual = (message.get_sender(), message.get_path(), message.get_interface(),
                  message.get_member(), message.get_signature(), body.unpack() if body else ())
        expected = (self.sender, PATH + interface, SERVICE + "." + interface, member,
                    signature, args)
        if actual != expected:
            raise ValueError(f"expected {expected}, received {actual}")
        if member == "CreateWindow":
            self.peer = socket.socket(fileno=message.get_unix_fd_list().get(0))
            self.peer.settimeout(1)
            self.peer.sendall(packet(2, 0x101, 0))
            self.peer.sendall(packet(3, 0, 1, token=18))
            self.peer.sendall(packet(3, 0, 2))
        elif member == "GetPresentationState":
            frame = self.peer.recv(12057)
            header = HEADER.pack(b"LPFW", 1, 1, 56, 11, 1, 2, 3, 1, 19, 0, 12000, 0)
            if frame != header + bytes([0]) + bytes([255]) * 11999:
                raise ValueError("unexpected Cairo frame or header")
            self.peer.sendall(packet(4, 0, 1))
            self.peer.sendall(packet(8, 5, 1, stamp=987))
        elif member == "ExtendHid" and args == (3000,):
            return message.new_method_error_literal(SERVICE + ".Error.Preempted", "control changed")
        elif member == "ClaimSensor":
            send_signals(bus, self.sender)
        elif member == "ReleaseSensor":
            release = Gio.DBusMessage.new_method_call("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                                     "org.freedesktop.DBus", "ReleaseName")
            release.set_body(GLib.Variant("(s)", (SERVICE,)))
            bus.send_message(release, Gio.DBusSendMessageFlags.NONE)
        reply = message.new_method_reply()
        if result:
            signature, values = result
            reply.set_body(GLib.Variant("(" + signature + ")", values))
        return reply


def check(client, address):
    flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
    bus = Gio.DBusConnection.new_for_address_sync(address, flags, None, None)
    device = Device()
    bus.add_filter(device.dispatch, None)
    response = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                             "RequestName", GLib.Variant("(su)", (SERVICE, 4)), None, 0, 2000, None)
    if response.unpack() != (1,):
        raise RuntimeError("could not own the private test name")
    env = dict(os.environ, DBUS_SYSTEM_BUS_ADDRESS=address)
    result = subprocess.run([client], env=env, timeout=10)
    if device.error:
        raise RuntimeError(device.error)
    result.check_returncode()
    if device.expected:
        raise RuntimeError(f"missing call {device.expected[0]}")
    print(f"Passed {len(EXPECTED_CALLS)} calls on one private connection, window socket, signals, owner loss and PCM loopback")


if __name__ == "__main__":
    with subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"],
                          stdout=subprocess.PIPE, text=True) as daemon:
        try:
            address = daemon.stdout.readline().strip()
            if not address.startswith("unix:"):
                raise RuntimeError("expected a private Unix bus")
            check(sys.argv[1], address)
        finally:
            daemon.terminate()
