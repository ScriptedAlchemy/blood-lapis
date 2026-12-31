# Lapis One API reference

All names are in the `lapis` namespace unless a section names another package. Run `blood map --sig 'lapis.*'` in a checkout for the Blood signatures. Pamir documents the [hardware interfaces](https://docs.pamir.ai/hardware/dbus) and the access rules for each release.

## Connection and errors

`Bus.open()` connects to `ai.pamir.Lapis1` on the system bus. Use `provide { std.sys.Host, lapis.Device }` in your program. Register `defer bus.close()` after opening the bus. Blood checks that your program consumes the bus exactly once.

Keep the same connection for signal subscriptions, motion claims, LED grants, and KVM control. Use one reader. Calls are synchronous. Avoid slow calls such as storage refresh and screen capture in a frame loop.

`lapis.Error` has a `name`, a `message`, and a numeric `code`. A D-Bus failure preserves the full remote name and message. For example, `name.ends_with(".AccessDenied")` identifies a policy refusal. The native return code is negative on transport failure. Local names include `InvalidArgument`, `InvalidReply`, and `MissingProperty`. After a timeout, read the state before deciding whether another write is safe. The first operation may have succeeded.

The window socket, canvas, microphone, and speaker use `lapis.Problem`. Close each handle once, including after errors. The original `system_query`, `window_query`, and `route` helpers run `/usr/bin/busctl` with `std.sys.Process` and return an empty string on failure. Use the typed bus methods when you need the error.

## Hardware state

Each row describes one `Bus` call. Most snapshots read the interface's properties together with `GetAll`. Treat cached values and missing readings according to the device's rules.

| Bus method | Result and interpretation |
| --- | --- |
| [`battery()`](https://docs.pamir.ai/hardware/battery) | `Battery` contains `state`, `percentage`, `voltage_uv`, signed `current_ua`, optional `temperature_deci_c`, `board_deci_c`, `empty_seconds`, `full_seconds`, `cycles`, `charging_enabled`, and `input_limit_ua`. Negative current means discharge. The gauge refreshes about every five seconds while awake. Zero can mean unknown. |
| `cell_temperature()` | Reads the thermistor directly in tenths of a degree Celsius. A failure here corresponds to a missing temperature in the snapshot. |
| [`storage()`](https://docs.pamir.ai/hardware/storage) | `Storage` holds a daemon-local `revision`, a snapshot `state`, and `volumes`. Each `Volume` has `id`, `display_name`, `kind`, `state`, `used_bytes`, `total_bytes`, `reserved_bytes`, and `available_bytes`. |
| [`thermal()`](https://docs.pamir.ai/hardware/thermal) | `Thermal` contains zone `temperatures` and nested `trip_points` in thousandths of a degree Celsius. Fan fields are `cooling_state` in raw PWM units, `rpm`, `pwm_limit`, `auto_mode`, and `fan_fault`. A PWM of −1 means unknown. A tachometer can read zero when absent. |
| [`power()`](https://docs.pamir.ai/hardware/power) | `Power` contains `wake_sources` with names and event counts, `supported_states`, `board_serial`, and `board_hw_rev`. Empty identity strings mean unavailable. |
| [`usb_pd()`](https://docs.pamir.ai/hardware/usbpd) | `UsbPd.port0` is USB 1. `port1` is USB 2. Each `Port` has `power_role`, `data_role`, `altmode`, negotiated `voltage_mv` and `current_ma`, and partner `offers`. Only USB 1 has an `orientation`. |
| [`usb_share()`](https://docs.pamir.ai/hardware/usbshare) | `UsbShare.state` describes the consent gate. `unlocked_until_unix` is the expiry in Unix seconds, zero unless unlocked. Read it at the point of use. |
| [`fingerprint()`](https://docs.pamir.ai/hardware/fingerprint) | `Fingerprint` contains `variant`, `navigation_enabled`, `uinput_enabled`, and optional `enrolled_count`. The daemon's unknown count becomes `.None`. A count of zero is valid. |
| [`expansion()`, `expansion_state()`](gpio.md) | `Expansion` reports connector power and monitoring. The calls use `GetState` and the `State` property respectively. |

Storage snapshots can be `available`, `partial`, `stale`, or `unavailable`. Check each volume separately. Use fresh capacity only for `available` volumes. A `stale` volume carries the previous reading. A `degraded` or `unavailable` volume reports zeros. A removable volume can get a new ID after reconnection.

USB power offers describe what the partner supports. The negotiated contract gives the agreed limits. Neither measures current consumption. A zero contract can mean unavailable. The `dp` alternate mode alone cannot confirm a monitor.

## Signals and reconnects

1. Call `bus.subscribe()` before the first snapshot or sensor claim.
2. Drain `bus.next_signal()` until it returns `.None`. Each call returns at most one `Signal`.
3. If you need to block, use `bus.wait(timeout_us)`. It returns false on timeout. Any bus traffic can wake the reader. Drain again after a wake.
4. On `OwnerChanged` or a connection failure, mark cached data stale. Discard all tokens and close the bus. Open a new bus, subscribe, and fetch fresh snapshots. Require a new user action before taking control again.

| Signal | Payload and behavior |
| --- | --- |
| `OwnerChanged` | Previous and current service owners. An empty owner means the service is absent. |
| `PropertiesChanged` | Full interface name and lists of changed and invalidated keys for KVM and GPIO power. Re-read the relevant snapshot. |
| `ChargingStateChanged` | State and percentage. There is no initial signal. |
| `SnapshotChanged` | Storage revision. Coalesce notifications into one refresh. Eject state can change the revision without changing capacity. |
| `HealthdLivenessChanged` | Health daemon heartbeat status. There is no initial property. |
| `NavigationGesture` | Gesture, boot-time microseconds including suspend, and source. Focused windows receive their gestures on the frame socket. Wake remains global. |
| `Samples` | A batch of motion samples ordered oldest first. |
| `TagDetected` | The local chip UID and lossy record strings after a phone write or mailbox message. Read the raw bytes for a faithful copy. |
| `StatusChanged`, `HidControlChanged`, `HidPointerMoved` | Video and HID change flags, holder transition and reason, or absolute coordinates with holder and label. |
| `Fault3v3Changed`, `Fault5vChanged` | Legacy supply fault readings on supported boards. Monitoring loss can be silent. |

## Motion

[`bus.motion()`](https://docs.pamir.ai/hardware/imu) returns `Motion`. Acceleration uses g, gyro uses degrees per second, and orientation is a quaternion in `w, x, y, z` order. Values use chip axes. `lapis.to_device(motion.mount_matrix, motion.accel)` applies the kernel's row-major mount matrix. An absent or malformed matrix fails. The optional `die_c` is in degrees Celsius. Use `bus.die_temperature()` for the direct reading and its error.

Without a claim, readings can be about a second old. For streaming, subscribe first. Call `bus.claim_sensor(interval_ms)` and retain its `u64` token. A 20 ms request typically gives 52 Hz. The fastest claim sets the rate for every listener. The daemon clamps the interval to 3 through 60,000 ms. Call `bus.release_sensor(token)` promptly to reduce load on the shared I²C bus.

Each `Sample` has an estimated `monotonic_ns` timestamp, `accel`, `gyro`, and `orientation`. The clock stops during suspend. Use timestamps for ordering. Yaw can drift.

## Screen and input

The [window protocol](https://docs.pamir.ai/hardware/window-protocol) requires membership in `lapis-display-client`. One process can own one window. `bus.capabilities()`, `chrome()`, `input_capabilities()`, and `icons()` report the installed limits. `bus.windows()` lists paths, generations, owner PIDs, titles, and icons. `bus.presentation()` returns the presentation generation, mode, and target. An object path identifies a window. Only its owning process can submit frames.

`bus.create_window(title, icon)` accepts 1 to 30 printable ASCII bytes and an exact name from `icons()`. It validates the wire version, dimensions, pixel format, and chrome. It transfers one endpoint of a nonblocking Unix sequence-packet socket to the daemon. The window survives a bus disconnect. `Window.open(title, icon)` is the convenience form with a temporary bus.

`Canvas.open()` needs `lapis.Ink`. Draw with `lapis.label(ctx, text, baseline_y, size)` or the Cairo operations on `Ink`. `page.frame()` returns 12,000 packed bytes. For a custom renderer, `lapis.pack(mask)` takes 96,000 ink values. Values of 128 or more become black. An invalid length returns an empty vector.

A packed frame has 240 rows of 50 bytes. Each byte holds eight pixels with the leftmost pixel in the high bit. A set bit is white. Keep content four pixels inside the edges and above row 215. The system draws over the bottom 25 rows.

| `window.next()` event | Action |
| --- | --- |
| `kind == 0` | Wait for more data. The reader skips stale grants. `window.fd` is available for readiness polling. |
| `VISIBLE` | Discard pending interactions. A nonzero `window.grant.token` means visible. The high byte of `flags` gives the reason. |
| `REQUEST` | `window.requested` permits one complete frame. The request remains pending until submission or a visibility change. |
| `PRESENTED` | The display showed the matching `sequence`. The window records that sequence in `presented`. |
| `DROPPED` | Redraw on the next request. `flags` identifies the reason in the installed protocol. |
| `BACK` | Handle single Back if the displayed frame requested it. Double Back stays with the system. |
| `INPUT` | Use `event.code()`, `gap`, and `canceled()`. Clear held controls on a gap or cancellation. |
| `CLOSING` | Save state and exit. The switcher can terminate the process after two seconds. Do not reopen automatically. |

`window.submit(frame, take_back)` requests supported focused input. A true result consumes one request. False preserves it for retry. Wait for a receipt before acting on the displayed content. The manager accepts up to 40 frames per second. `window.packet` and `packet_with` only encode bytes.

`window.submit_with(frame, options)` accepts `FrameOptions`. Set `back` to `.Some(true)` for app Back or `.Some(false)` for system Back. The default `.None` leaves the legacy flags clear. `takes_input` defaults to false. Check `input_caps` bit 0 for Back and bit 1 for focused input. The convenience method omits unsupported flags. Explicit unsupported flags fail.

Input codes are `SELECT_DOWN`, `SELECT_UP`, `SENSOR_DOWN`, `SENSOR_UP`, `SWIPE_UP`, `SWIPE_DOWN`, `SWIPE_LEFT`, `SWIPE_RIGHT`, `TAP`, and `HOLD`. Serial numbers restart at one per grant. `stamp` is monotonic nanoseconds. A canceled release ends a press without activating it. Choose one activation gesture because a sensor button release can also produce a tap.

Send a frame after input even if the picture stays the same. The daemon limits presses and gestures between frames. Check `bus.focused(window)` before sensitive actions. A system overlay can take focus. The switcher can show the last frame. Clear sensitive content before leaving.

## Light strip

[`bus.lights()`](https://docs.pamir.ai/hardware/led-control) reads the preset, playback state, step interval, rail state, and LED count on images with the `Led` interface. Use `LedControl` through the calls below for temporary effects.

After the first `PRESENTED` event, call `bus.acquire_led(window, ttl_ms)`. The returned token belongs to that connection. The permitted TTL is 1,000 through 60,000 ms. A covered window, Stealth, suspend, expiry, or system effects can revoke the grant.

The display can confirm a frame before the LED service registers it. If `org.freedesktop.DBus.Error.AccessDenied` starts with the message `no app window holds the screen: acquire after`, Pamir recommends retrying for up to one second while the same window remains visible. Stop on any other refusal or a visibility change. Leave the screen app running if lights are unavailable.

| Bus call | Effect |
| --- | --- |
| `renew_led(token, ttl_ms)` | Extend a valid grant. |
| `release_led(token)` | Restore system output. |
| `set_pixels(token, pixels)` | Set exactly eight `Rgb` values in strip order. Channels are bytes. |
| `start_preset(token, level, color, repeat)` | Choose `blue`, `amber`, or `red`. Levels are 0 through 8. Zero releases the grant. |
| `start_preset_hsv(token, level, hue, saturation, value, repeat)` | Hue is 0 through 359 degrees. Saturation and value are bytes. |
| `set_brightness(token, brightness)` | Scale this grant's pixels. The default is 255. |
| `set_step_interval(token, ms)` | Set the animation interval to 5 through 50 ms. |

## Audio

[PipeWire](https://docs.pamir.ai/hardware/audio) uses `unix:/run/lapis-audio/pulse` and the `audio` group. The library uses mono signed 16-bit little-endian PCM at 16 kHz for capture and playback.

`bus.audio()` returns `volume`, `muted`, `mic_muted`, saved `selected_sink` and `selected_source`, current `active_sink` and `active_source`, and the `dp0_card_index` and `xu316_card_index` card numbers. An absent card reads −1. A missing active endpoint reads as an empty string. These properties emit no change signals.

- **Capture.** Ask for consent. If muted, ask the user to enable the microphone. `bus.open_mic(source)` checks mute and route before starting capture. The older `Mic.open()` starts immediately. `lapis.route()` returns an empty string for muted or unavailable input. Drain `mic.pull(mut bytes)` into a `std.bytes.Bytes` buffer. The final samples return successfully. The next empty pull reports `Problem` after the stream ends. Close on mute, route change, focus loss, or error.
- **Playback.** Open `lapis.Speaker.open()`. Feed `speaker.push(pcm)` whole samples in nonempty chunks up to 64,000 bytes. False means the queue is full. Retry that chunk after playback advances. Call `speaker.finish(timeout_ns)` to drain and `speaker.close()` to release the pipeline.
- **Settings.** Use `bus.get_volume()` for a fresh percentage. The daemon can cache the snapshot volume. Only change settings at the user's request. `set_volume(level)`, `set_mute(muted)`, `set_mic_muted(muted)`, `select_sink(name)`, and `select_source(name)` require hardware client permission. Re-read state after a change.

Route names are `Builtin`, `Bluetooth`, `Display`, and `Auto`. Auto removes a saved preference. Display input captures the KVM computer's audio. Display output plays through the monitor.

## NFC tag

`bus.tag_available()` checks for the [passive NFC tag](https://docs.pamir.ai/hardware/nfc). An absent interface can return a D-Bus error. `bus.read_ndef()` reads the raw message. Empty bytes mean empty or malformed storage.

Save the old bytes before replacing them. `bus.write_ndef(message)` accepts up to 503 bytes of unchunked NDEF. Empty bytes clear the tag. `lapis.ndef_uri(uri)` encodes one uncompressed URI of up to 495 bytes. A write requires the `lapis-hardware-client` group and completed onboarding. The daemon verifies the stored bytes. A concurrent phone write can change the result.

## External monitor

These helpers are in the `lapis_display` package, in the [`lapis-display`](../lapis-display/) folder. An app that uses them adds that package with `caps: [.Fs, .Process]`. The `lapis` package does not read files, so an app without the helpers needs no `.Fs` grant.

[`lapis_display.monitor_connected()`](https://docs.pamir.ai/hardware/display) reads the USB 1 DisplayPort connector status with `std.sys.Fs`. When the user requests fullscreen output, `lapis_display.show_page(uri)` opens Chromium through the system Wayland compositor. Pass an HTTP, HTTPS, or absolute `file:///` URI. The function also needs `std.sys.Process`. It fails with `lapis_display.Error`, whose `name` is `InvalidArgument`, `NoWaylandDisplay`, or `MonitorDisconnected`.

Up to revision `4de4e5d` the helpers were `lapis.monitor_connected()` and `lapis.show_page()`, and `show_page` failed with `lapis.Error`. To move to this version, add the package, replace the `lapis.` prefix, and remove `.Fs` from the `lapis` dependency.

The new page covers the previous fullscreen window. The user cannot dismiss it from the device. Keep the returned `std.sys.IoChild` and call `child.abort()` when done, or `child.wait()` if the page closes itself. A disconnected monitor fails immediately.

## KVM

Use the [USB 2 KVM interface](https://docs.pamir.ai/hardware/kvm) with the computer owner's permission. Capture and control require the `lapis-kvm` group.

`bus.kvm()` returns HID availability, arm status, holder, label, remaining milliseconds, USB connection, video availability, signal presence, width, height, and frame rate in millihertz. Check `usb_connected` and `signal_present` separately.

`bus.capture_frame(max_width)` returns a `Capture` with JPEG bytes and dimensions. Zero retains the original size. Pass `true` as the second argument for a frame ID and monotonic capture time in microseconds. Use `capture.point(x, y)` on the original JPEG coordinates to get a `Point` in the HID range 0 through 4095. It rejects points outside the image.

| Bus call | Contract |
| --- | --- |
| `arm_hid_as(ttl_ms, label)` | Take control with a visible label up to 128 bytes. Returns the granted duration. Another controller can lose its arm. |
| `arm_hid(ttl_ms)` | Take control without a label on older images. |
| `extend_hid(ttl_ms)` | Renew your own live arm. Stop on `Preempted`. Never reacquire automatically. |
| `disarm_hid()` | Release held buttons and keys and end your arm. |
| `send_keyboard_report(report)` | Send eight bytes containing modifiers, a reserved byte, and six key codes. Send eight zeros to release keys. |
| `tap_key(key, modifiers, press_ms)` | Tap a US-layout key with a list of modifiers. The daemon clamps the duration to 5 through 1,000 ms. |
| `send_text(text, delay_ms)` | Type up to 1,024 printable ASCII characters, tabs, or line breaks. Returns the count. A failure can leave partial text. |
| `send_relative_mouse(buttons, dx, dy, wheel)` | Set held buttons, move, and scroll. Deltas range from −127 through 127. |
| `send_absolute_mouse(buttons, point, wheel)` | Set held buttons and use absolute coordinates. |
| `click_absolute(button, point, count, hold_ms)` | Click one to three times with a nonzero button mask. |

Mouse bits 0, 1, and 2 select left, right, and middle. A successful input call confirms delivery. Capture again to check the result. Stop on preemption or a busy capture device.
