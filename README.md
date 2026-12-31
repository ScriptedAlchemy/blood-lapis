# Blood for Lapis One

A Blood library for Pamir's Lapis One. Open a native window, draw monochrome frames, handle physical input and read audio through PipeWire. No application server or account required. This is an independent project.

## Install

Use Blood 0.0.28. In your application's Blood package, run the command below. Replace REV with a full commit hash from this repository. Commit the generated package.lock with your application.

    blood pkg add github:ScriptedAlchemy/blood-lapis@REV --name lapis --caps Process --allow-ffi

The library invokes busctl to read system state. Native builds link libsystemd, Cairo, GStreamer, gstapp and GObject. Linux builders need the corresponding development packages. On older ARM64 hardware build with BLOOD_CPU=generic. A normal desktop build cannot open a Lapis window. Run the packet and bitmap tests anywhere with `blood test`.

## Draw a frame

This example opens a window with the built-in chat icon. It has no microphone access. Use a printable ASCII title up to 30 bytes. Choose an icon from the installed ListIcons result.

```blood
namespace example

pub fn main() -> u8 {
    provide { std.sys.Host, lapis.Device, lapis.Ink } {
        let window = lapis.Window.open("Hello", "chat") ?? return 1
        defer window.close()
        let page = lapis.Canvas.open()
        defer page.close()
        lapis.label(page.ctx, "Hello, Lapis", 90.0, 28.0)
        let pixels = page.frame() ?? return 2
        let dirty = true
        loop {
            let event = window.next() ?? return 3
            if event.kind == lapis.CLOSING { return 0 }
            if event.kind == lapis.VISIBLE || event.kind == lapis.DROPPED || event.kind == lapis.INPUT { dirty = true }
            if dirty && window.requested {
                if (window.submit(pixels, false) ?? return 4) { dirty = false }
            }
            if event.kind == 0 { std.time.sleep(std.time.millis(20)) }
        }
    }
}
```

The screen takes 400 by 240 one-bit pixels, most significant bit first. A set bit is white. Keep four pixels clear at each edge and leave rows 215 through 239 for the system. For a custom renderer, pass a 96,000-byte ink mask to `lapis.pack`. Values of 128 or higher produce black. Invalid lengths return an empty vector.

## Window lifecycle

Each process owns at most one window. Lapis requires the lapis-display-client group and focused input support. Window.open checks the hardware format and chrome, then passes a nonblocking Unix sequence-packet socket to the system window manager. Treat the window, canvas and mic as single-owner handles. Close each exactly once.

- Window.next returns kind zero when idle or when an event belongs to a stale visibility grant. A visible grant has a nonzero token. Discard pending interactions on visibility changes.
- Submit once per request. A false result preserves permission to retry. PRESENTED with the matching sequence means a frame reached the screen. DROPPED requests a redraw when the next credit arrives.
- Set take_back to true to receive single Back. Double Back stays with the system. Input flags 1 and 2 mean Select down and up. Flags 3 and 4 cover the sensor button. Values 5 through 8 indicate swipes up, down, left and right. Values 9 and 10 indicate tap and hold. Bit 256 cancels a release. Reset held controls on cancellation or serial gaps. Send a frame after input even when the content stays the same.
- Check Window.focused for sensitive actions. A system overlay can take focus. Treat CLOSING as final. The switcher can display the last frame, so clear private text before leaving.

## Audio

Call `lapis.route()` for the unmuted active input. An empty result means muted, unknown or unavailable. Mic.open starts the current PipeWire route immediately. Ask for consent and check the route first. Mic.pull appends available signed 16-bit little-endian mono PCM at 16 kHz to a caller-owned byte buffer. Drain it regularly. Close the mic on focus loss, mute, a route change or an error. The library never unmutes the device, stores audio or decides consent for you.

## Compatibility

This implementation targets [Pamir's version 1 window protocol](https://docs.pamir.ai/hardware/window-protocol) and [audio API](https://docs.pamir.ai/hardware/audio). Inspect the installed release with `lapis hw app-window-manager` and `lapis hw audio`. Packet tests cover stale grants and frame packing. Offscreen drawing and capability reads have run on a Lapis One. Interactive input and microphone use still need hardware verification.

## Build the example on a Mac

The [hello application](examples/hello/) pins a public revision of the library. The cross-build script needs Blood 0.0.28, LLVM Clang 22, Zig and SSH access to your own Lapis with glibc 2.41. Set CLANG to the LLVM clang executable if the default is Apple's clang. The script copies shared libraries into a local ignored directory for linking. It makes no changes on the device.

    cd examples/hello
    blood pkg fetch
    ./build.sh YOUR_LAPIS_SSH_HOST
    file .blood/hello

Copy only the resulting executable to your Lapis and run it in Lapis Terminal as the regular user. It opens a Hello window. End the app in What's open. Avoid launching over another app's recording or confirmation screen.
