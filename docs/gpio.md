# Use the Lapis One GPIO connector

Use [Pamir's wiring guide](https://docs.pamir.ai/device/gpio) before connecting a circuit. D1 through D8 use 3.3 V logic and a shared ground. Turn the port off before rewiring. Never connect a signal to 5 V or feed power into the supply pins.

## Check the connector

1. Ask the owner to enable **GPIO** on the device. Sleep, shutdown, and supply faults turn the connector off.
2. Call `bus.expansion()` or `bus.expansion_state()` for the power state. The result contains `version`, `revision`, `level`, `pending`, `suspended`, and `monitoring_available`. Levels 0 through 3 mean off, on, unknown, and unavailable. On supported images, `bus.fault_3v3()` and `bus.fault_5v()` read individual supply faults.
3. Call `lapis.discover()` in the process that will do the work. It runs `/usr/bin/lapis-gpio list` with `std.sys.Process`. A missing command reports `GpioUnavailable`. Check `discovery.connector.state` and `discovery.gpio.access`.
4. Call `discovery.available("D5")` for a digital pin. The connector must be on. The pin must be in `gpio.pins` with `direct` or `workbench` access. The Workbench relay checks permission again at execution. Use `lapis.describe_pin("D5")` for the group, owner, and stock function.

## Read or drive a pin

Call these functions inside `provide { std.sys.Host }`. Each checks discovery before requesting a line.

| Call | Behavior |
| --- | --- |
| `lapis.read_pin("D1")` | Sample and release. Optional arguments select bias and a settling delay of 0 through 100 ms. |
| `lapis.pulse("D5", output, 500)` | Drive for 500 ms and release. The range is 10 through 5,000 ms. The default is 100 ms. |
| `lapis.hold("D5", output, 5000)` | Keep one output until the session ends. |
| `lapis.watch("D1", "both", 1000)` | Watch both edges with 1,000 microseconds of debounce. Optional arguments select bias and session duration. |
| `lapis.claim(lines, 5000)` | Request one through eight pins together. Use one `lapis.Line` per pin. |

Use `lapis.Output { high: true }` only when the circuit can receive a high level. The default drive is `push-pull`. For `open-drain`, provide a suitable pull-up. Bias choices are `as-is`, `pull-up`, `pull-down`, and `disabled`.

A `Line` with `output: .None` is an input. Use `.Some(false)` for a low output. Set `edge` to `rising`, `falling`, or `both` to enable edge events. The maximum `debounce_us` is 1,000,000. Use an external resistor if the idle state after release matters.

## Run a session

A `GpioSession` owns one child process. It waits for the version 1 `ready` receipt before returning. The deadline defaults to five seconds. Set a limit of 10 through 60,000 ms.

1. Check `session.initial` for the initial values. Use `session.get()` to request another sample. To change outputs, pass a `Map<str,u8>` of claimed output pins and levels 0 or 1 to `session.set(values)`.
2. Save the returned request ID. Read `session.next(timeout_ms)` until the matching `result` arrives. The library permits one outstanding request and checks its ID. The default read timeout is five seconds. Treat a timeout or missing receipt as terminal.
3. Process intervening `edge` events using `pin`, `edge`, `timestamp_ns`, `sequence`, and `line_sequence`. After `event_loss`, treat the count as incomplete. Request a new sample as soon as the pending operation finishes.
4. Call `session.close()` on every exit path. It closes standard input, checks the `released` event, and reaps the child. A session can expire before you call close.

If a write or release is unconfirmed, stop output. Inspect the circuit before another attempt. Repeating a pulse can repeat the physical action. Discovery cannot confirm the last level or release.

## Use a native bus

Call `discovery.endpoint(group)` for `uart`, `i2c`, or `spi`. It requires connector power and an accessible endpoint. Pass its `path` or optional `bus` number to your Linux peripheral driver. Recheck power and access before each transfer.

| Group | Native pin assignment |
| --- | --- |
| `uart` | D1 receives and D2 transmits. Match the peripheral's speed and framing. |
| `i2c` | D3 carries clock and D4 carries data. Use suitable pull-ups and the peripheral's documented address. |
| `spi` | D5 selects the device, D6 carries clock, D7 receives, and D8 transmits. A missing endpoint requires board support. |

For a [profile change](https://docs.pamir.ai/device/gpio-profiles), the device administrator can call `lapis.stage_mode(group, "gpio")` or `lapis.stage_mode(group, "native")`. The call stages the next boot. Restart separately and check `discovery.modes` for the active profile. The library never elevates privileges or changes connector power.
