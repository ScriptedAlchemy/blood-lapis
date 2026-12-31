# Blood for Lapis One

Use Blood to build a screen app, read sensors, stream audio, or work with the ports on a [Pamir Lapis One](https://docs.pamir.ai/hardware). This independent library talks to the device locally.

## Install

Use Blood 0.0.28. On a Linux builder, install the development libraries for systemd, Cairo, GStreamer, GStreamer App, and GObject. On Debian, run the following command.

```sh
sudo apt install libsystemd-dev libcairo2-dev libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev libglib2.0-dev
```

Create a package with the same library revision as the [Hello example](examples/hello/). Commit the generated `package.lock` with your application.

```sh
blood new example
cd example
blood pkg add github:ScriptedAlchemy/blood-lapis@68d0f86ec06324ebf8d4e87704d38bab8f91ccce --name lapis --caps Process --allow-ffi
```

For the Process-only example, use `blood check example.main`. Blood 0.0.28's
untargeted `blood check` also checks unused [monitor helpers](docs/api.md#external-monitor)
and reports a missing `.Fs` grant. The example does not need that grant.

Build for Linux ARM64 with `BLOOD_CPU=generic`. Blood's default ARM64 build enables instructions that can cause an illegal instruction on Lapis One. The target needs the matching shared libraries. Audio also needs the GStreamer PulseAudio plugins.

## Read the battery

Replace `main.blood` with this program. It prints the charge percentage and gauge state on your Lapis. A single `Bus` keeps the system D-Bus connection open until the function exits.

```blood
namespace example

pub fn main() fails { lapis.Error, std.sys.IoError } {
	provide { std.sys.Host, lapis.Device } {
		let bus = lapis.Bus.open()?
		defer bus.close()
		let battery = bus.battery()?
		std.sys.Stdio.write_out("${battery.percentage}% ${battery.state}\n")?
	}
}
```

On a Lapis with the build tools installed, run `BLOOD_CPU=generic blood run`. On a Linux ARM64 builder, build the executable and copy it to your device.

```sh
BLOOD_CPU=generic blood build example.main -o example-app
```

## Draw a frame

Use a login in the `lapis-display-client` group. Check with `id -nG`. Replace `main.blood` with the program below. It displays a greeting until you close the app in **What's open**.

```blood
namespace example

pub fn main() -> u8 {
	provide { std.sys.Host, lapis.Device, lapis.Ink } {
		let bus = lapis.Bus.open() ?? return 1
		defer bus.close()
		let icons = bus.icons() ?? return 1
		if icons.is_empty() { return 1 }
		let window = bus.create_window("Hello", icons[0]) ?? return 2
		defer window.close()
		let page = lapis.Canvas.open()
		defer page.close()
		lapis.label(page.ctx, "Hello, Lapis", 90.0, 28.0)
		let pixels = page.frame() ?? return 3
		let options = lapis.FrameOptions {
			back: if window.input_caps & 1 != 0 { .Some(false) } else { .None }
		}
		let dirty = true
		loop {
			let event = window.next() ?? return 4
			if event.kind == lapis.CLOSING { return 0 }
			if event.kind == lapis.VISIBLE || event.kind == lapis.DROPPED {
				dirty = true
			}
			if dirty && window.requested {
				if (window.submit_with(pixels, options) ?? return 5) { dirty = false }
			}
			if event.kind == 0 { std.time.sleep(std.time.millis(20)) }
		}
	}
}
```

The app submits a frame only when the window manager requests one. It leaves focused input off and lets the system handle Back on releases that support it. See [screen and input](docs/api.md#screen-and-input) to build an interactive app.

## Check an external monitor

The display helpers read the connector status from a file, so they are in their own package, `lapis_display`. Only an app that uses them grants file access. Add the package at the same revision as `lapis`.

```sh
blood pkg add github:ScriptedAlchemy/blood-lapis@REVISION --path lapis-display --name lapis_display --caps Fs,Process
```

This query does not open a window.

```blood
namespace example

pub fn main() fails { std.sys.IoError, std.Malformed } {
    provide { std.sys.Host } {
        let connected = lapis_display.monitor_connected()?
        std.sys.Stdio.eprintln("USB 1 monitor connected: $connected")
    }
}
```

## Find an API

| Task | Entry points |
| --- | --- |
| [Read hardware state](docs/api.md#hardware-state) | `bus.battery()`, `storage()`, `thermal()`, `power()`, `usb_pd()`, `usb_share()`, `fingerprint()` |
| [Listen for changes](docs/api.md#signals-and-reconnects) | `bus.subscribe()`, `next_signal()`, `wait()` |
| [Read motion](docs/api.md#motion) | `bus.motion()`, `claim_sensor()`, `release_sensor()`, `lapis.to_device()` |
| [Draw and handle controls](docs/api.md#screen-and-input) | `bus.create_window()`, `lapis.Window`, `lapis.Canvas`, `lapis.pack()` |
| [Light the strip](docs/api.md#light-strip) | `bus.acquire_led()`, `set_pixels()`, `start_preset()`, `release_led()` |
| [Record, play, or route audio](docs/api.md#audio) | `bus.audio()`, `open_mic()`, `lapis.Speaker` |
| [Read or replace the NFC tag](docs/api.md#nfc-tag) | `bus.read_ndef()`, `write_ndef()`, `lapis.ndef_uri()` |
| [Show a page on USB 1](docs/api.md#external-monitor) | `lapis_display.monitor_connected()`, `lapis_display.show_page()` |
| [Use KVM on USB 2](docs/api.md#kvm) | `bus.kvm()`, `capture_frame()`, `arm_hid_as()`, `disarm_hid()` |
| [Work with GPIO or native buses](docs/gpio.md) | `bus.expansion()`, `lapis.discover()`, `read_pin()`, `pulse()`, `hold()`, `watch()`, `claim()` |

Run `lapis hw` and `lapis hw <name>` in the Lapis app's Terminal to check your release. Some SSH shells lack the command. The daemon also ships interface descriptions under `/usr/share/lapis-hwserviced/hardware`. The [API reference](docs/api.md) covers access, units, errors, and resource lifetimes.

The library covers interfaces Pamir offers to applications. The system handles fingerprint enrollment, USB sharing consent, fan control, shutdown, and GPIO power. The companion app handles pairing and accounts.

## Verify a checkout

```sh
blood pkg fetch
blood test --engine native
blood check
blood lint
(cd lapis-display && blood check && blood test && blood lint)
sh tools/check-examples.sh
sh tools/check-consumer.sh
```

The tests use local fixtures, including a shell process on private pipes for GPIO. `check-examples.sh` builds each program above as a separate consumer and emits ARM64 Linux LLVM IR. It needs no device. The last script fetches your latest commit into two new applications. One grants the library only `.Process`. The other also uses the monitor helpers.

### Check the Window protocol model

Run `blood test --engine native -k "window grant model"` for just the offline
[grant lifecycle checks](docs/window-verification.md). They use the test-only
Blood `verify` package and do not open a socket or call a device service.

### Run the Linux integration test

On a Linux builder with the native libraries, install `dbus-daemon` and the Python bindings for GIO. Debian packages them as `dbus-daemon` and `python3-gi`. Run the following commands from the checkout.

```sh
sh tools/linux/build.sh
python3 tools/linux/check.py .blood/linux-client
```

The test starts a private bus and a simulated Lapis service. It checks method signatures and arguments, descriptor transfer, a Cairo frame, signals, service loss, and a remote error. Silent PCM travels through an in-memory GStreamer pipeline. The test needs no Lapis hardware or device permissions.

On a cross-builder, pass `--target linux-arm64` to the build script with a configured Linux toolchain. Copy `.blood/linux-client` and `tools/linux/check.py` to the Linux target. Run `python3 check.py ./linux-client` there.

## Compatibility

The library targets [Pamir's version 1 window protocol](https://docs.pamir.ai/hardware/window-protocol) and [audio API](https://docs.pamir.ai/hardware/audio). Inspect the installed release with `lapis hw app-window-manager` and `lapis hw audio`.

On a Lapis One, the device checks covered status reads, motion samples, GPIO discovery and DisplayPort detection. The display confirmed a greeting frame. The LED service accepted a dim blue pattern and acknowledged its release. Physical input, audio capture and playback, NFC transfers, GPIO pin I/O, KVM capture and control, and fullscreen pages still need hardware verification.

## Build the example on a Mac

The [hello application](examples/hello/) pins a public revision of the library. The cross-build script needs Blood 0.0.28, LLVM Clang 22, Zig and SSH access to your own Lapis with glibc 2.41. Set CLANG to the LLVM clang executable if the default is Apple's clang. The script copies shared libraries into a local ignored directory for linking. It makes no changes on the device.

    cd examples/hello
    blood pkg fetch
    ./build.sh YOUR_LAPIS_SSH_HOST
    file .blood/hello

Copy only the resulting executable to your Lapis and run it in Lapis Terminal as the regular user. It opens a Hello window. End the app in What's open. Avoid launching over another app's recording or confirmation screen.
