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
blood pkg add github:ScriptedAlchemy/blood-lapis@0b30bae36f17605798f72fdd675c46894ea923cc --name lapis --caps Process --allow-ffi
```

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

## Draw screens with Blood's `ui` package

The `lapis_ui` package runs ordinary [`ui`](https://github.com/anomalyco/blood/tree/v0.0.28/pkg/ui) code on the Lapis. You describe a screen with rows, columns and text. The package lays it out, draws it into the 1-bit frame, and turns the side button, Back and the sensor into your app's messages. Use it for an app with several screens or with choices. For one fixed picture, the canvas above is enough.

It is in the [`lapis-ui`](lapis-ui/) folder as a package of its own, so an app that only needs windows or audio does not fetch `ui`. Add `lapis` first, then `ui`, then this package.

```sh
blood pkg add ui --allow-ffi --allow-callback blood_ui_live_relayout_cb
blood pkg add github:ScriptedAlchemy/blood-lapis@d32845152a3477a05edbd085818671d4a7a129b1 --path lapis-ui --name lapis_ui --caps Process --allow-ffi
```

`lapis_ui` pins a revision of `lapis` in its [manifest](lapis-ui/package.blood). Your app has to pin the same one, or Blood stops with `pinned twice with different hash`. The commands on this page agree.

### A minimal app

This app turns a word on and off with the side button.

```blood
namespace example

@derive(Copy, Eq)
pub enum Msg { Flip }

@derive(Copy)
pub struct App { on: bool = false }

fn App.controls(a: App) -> lapis_ui.Controls<Msg> {
	let word = if a.on { "Turn off" } else { "Turn on" }
	lapis_ui.Controls<Msg> { side: .Some(lapis_ui.Does<Msg> { word, send: .Flip }) }
}

const BIG: lapis_ui.Type = lapis_ui.Type { size: 48.0, h: 60.0, bold: true }

impl lapis_ui.Screens<Msg> for App {
	fn name(a: App) -> str { "${a.on}" }
	fn draw(a: App, fonts: lapis_ui.Fonts, mut v: ui.View<Msg>) {
		v.col("page", ui.Box { w: lapis_ui.px(400.0), h: lapis_ui.px(240.0) }) { mut v =>
			v.col("body", ui.Box { h: lapis_ui.px(188.0), pad: ui.Insets.all(16.0), justify: .Center }) { mut v =>
				lapis_ui.line(mut v, "state", if a.on { "On" } else { "Off" }, .Fill, BIG)
			}
			lapis_ui.legend(mut v, a.controls())
		}
	}
	fn on(mut a: App, msg: Msg) { a.on = !a.on }
}

pub fn main() -> u8 {
	provide { std.sys.Host, lapis.Device, lapis_ui.Ink } {
		let bus = lapis.Bus.open() ?? return 1
		defer bus.close()
		let icons = bus.icons() ?? return 1
		if icons.is_empty() { return 1 }
		let window = bus.create_window("Switch", icons[0]) ?? return 2
		defer window.close()
		let host = lapis_ui.Host.open<Msg>([BIG.font(), ui.Font.sized(18.0, ui.FACE_BOLD)])
		defer host.close()
		let app = App {}
		let dirty = true
		loop {
			let event = window.next() ?? return 3
			if event.kind == lapis.CLOSING { return 0 }
			let _ = host.event(mut app, event)
			if event.kind != 0 && event.kind != lapis.REQUEST && event.kind != lapis.PRESENTED { dirty = true }
			if dirty && window.requested {
				let frame = host.frame(app)
				if (window.submit(frame, host.takes_back()) ?? return 4) {
					host.sent()
					dirty = false
				}
			}
			if event.kind == 0 { std.time.sleep(std.time.millis(15)) }
		}
	}
}
```

- Give `Host.open` every text size and weight that you use. The legend uses 18 px bold. Any other size is measured and drawn as the nearest one in the list.
- Pass every window event to `host.event`. Call `host.sent()` when `submit` returns true. The host learns from these two calls which screen people see.
- The system draws over the bottom 25 rows. A 188 px body followed by the 27 px legend ends just above them.

The [counter example](examples/counter/) has two screens and asks before it clears the count.

### Declare the controls once

`Controls` says what each control does on the screen as it is now. `lapis_ui.legend` prints the words and binds the controls from that one value, so a label cannot promise something else. Call `legend` once per screen.

| Field | Control |
| --- | --- |
| `side` | The side button, with a word, a message and a rule. |
| `back` | Back. Without it the legend says "Leave" and the system closes the app. |
| `click` | The sensor. `.Does` sends a message. `.Choose(word)` makes the screen a list: swipes up and down move between its buttons, and a click presses the inverted one. |
| `up`, `down`, `left`, `right` | A message for each swipe. The legend does not show these. |

### What a press guarantees

`Screens.name` tells the host which screen it is looking at. Put everything in the name that changes what a control means. Two states with the same name are one screen.

Except for `Stop` and Back, a press counts only when it goes down and comes up on the screen with that name, after the display confirmed it. Anything in between cancels it: another control, a missed event, or the window leaving the screen. The rule adds the timing.

| Rule | When it counts |
| --- | --- |
| `Tap` | On release. The screen that it opens then ignores presses for 600 ms or until a swipe, so a double click goes no further. |
| `Again` | On release, with no wait afterwards. Use it to turn pages or count. |
| `Agree` | On release, if the press began at least 600 ms after the screen appeared. Use it to confirm. Side button only. |
| `Stop` | On any release that the system did not cancel, even if the screen was never shown. Use it to stop something, never to start it. Side button only. |

Back acts at once when the current screen gives it a message. Call `host.release()` when something that a question names changes while a button may be down.

### Look at a frame on a Mac

Run `brew install cairo`. The same drawing code then runs in a test, and `lapis_ui.png` turns the frame into a file.

```blood
test "the screen fits" {
	provide { lapis_ui.Ink, std.sys.Host } {
		let host = lapis_ui.Host.open<Msg>([BIG.font(), ui.Font.sized(18.0, ui.FACE_BOLD)])
		defer host.close()
		std.sys.Fs.write("/tmp/screen.png", lapis_ui.png(host.frame(App {})))?
		assert std.text.join(host.faults(), "\n") == ""
		assert host.words() == "Off | Turn on | Leave"
	}
}
```

`Host.faults` lists parts that overlap or spill over, words wider than their box, and anything that this screen cannot draw. Run it over every screen with its longest words. The Mac uses Arial, which has the letter widths of the device's Liberation Sans. The shapes of the letters differ a little.

### Limits

- **Theme.** `ui` 0.0.28 has only its `Dark` and `Light` themes. Pass `lapis_ui.THEME` to `ui.kit` controls. Text and lines become black, dark fills become black, and pale fills become an outline.
- **Stock controls.** Controls from `ui.kit` work, but their size is fixed. Most of their text is 11 to 13 px and a progress bar is 6 px high. Draw your own for anything larger.
- **Pictures.** Images, icons, glass, glows and partly drawn strokes are not drawn. `Host.faults` reports them. Shadows are left out without a report.
- **Fitting text.** `v.measure_text` works, but settles at most four rounds of new text per frame. To shorten or wrap text, use `fonts.fit` and `fonts.wrap`.
- **App type.** Implement `lapis_ui.Screens`, not `ui.App`. Its `on` gets no `ui.Cmds`, so there are no timers or animations. Your loop keeps the time.
- **Keys.** A `ui` key has no release and no age. The press rules apply to `Controls`, not to keys that you bind with `v.key`. The sensor's `TAP` and `HOLD` events are ignored.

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
| [Build screens with `ui`](#draw-screens-with-bloods-ui-package) | `lapis_ui.Host`, `lapis_ui.Screens`, `lapis_ui.Controls`, `lapis_ui.legend()` |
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
(cd lapis-ui && blood pkg fetch && blood check && blood test && blood lint)
sh tools/check-examples.sh
sh tools/check-consumer.sh
```

The tests use local fixtures, including a shell process on private pipes for GPIO. The `lapis_ui` tests need Cairo. `check-examples.sh` tests `lapis_ui` with the `lapis` source in this checkout, which can be newer than the revision it pins. It then builds each program above as a separate consumer and emits ARM64 Linux LLVM IR. It needs no device. The last script fetches your latest commit into two new applications. One grants the library only `.Process`. The other also uses the monitor helpers.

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

On a Lapis One, the device checks covered status reads, motion samples, GPIO discovery and DisplayPort detection. The display confirmed a greeting frame. The LED service accepted a dim blue pattern and acknowledged its release. The `lapis_ui` counter example has been built for ARM64 but not run on a device. Physical input, audio capture and playback, NFC transfers, GPIO pin I/O, KVM capture and control, and fullscreen pages still need hardware verification.

## Build the example on a Mac

The [hello application](examples/hello/) pins a public revision of the library. The cross-build script needs Blood 0.0.28, LLVM Clang 22, Zig and SSH access to your own Lapis with glibc 2.41. Set CLANG to the LLVM clang executable if the default is Apple's clang. The script copies shared libraries into a local ignored directory for linking. It makes no changes on the device.

    cd examples/hello
    blood pkg fetch
    ./build.sh YOUR_LAPIS_SSH_HOST
    file .blood/hello

Copy only the resulting executable to your Lapis and run it in Lapis Terminal as the regular user. It opens a Hello window. End the app in What's open. Avoid launching over another app's recording or confirmation screen.

The [counter application](examples/counter/) builds the same way, from its own folder.
