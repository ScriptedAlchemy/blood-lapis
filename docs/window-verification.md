# Window grant verification

Run with Blood 0.0.28 and the native link dependencies from `package.blood`:

```sh
blood test --engine native -k "window grant model"
```

[The tests](../window_model_tests.blood) use the test-only `verify` dependency.
The first run may fetch packages. After caching, add `--offline`. Neither test
provides `Device`, opens a window, or executes a socket or bus operation.

## What passes mean

`GrantModel` describes a single request credit, an outstanding submission, and
an independently remembered displayed frame. It does not call the decoder or
encoder. Exact breadth-first exploration checks the model's invariants and
that each state has at least one action. Attempts that should be ignored,
refused or fatal are actions too. The terminal state still permits attempts;
they cannot reopen the window. This is a safety check, not progress.

`verify.Sut` starts a real [Window](../window.blood) with fd −1 and replays
a shortest prefix to each state, then each offered edge. It feeds 56-byte
control packets to `Window.decode`, checks event/error outcomes, and compares
the grant identity, serials, pending/in-flight/closed phase, frame counters
and input flags with the model. For writes it calls `Window.packet_with`,
checks acceptance and key header fields, then passes a synthetic send result
to `complete_submission`, the same private transition used by `submit_with`.
No test code simulates the successful write by setting Window fields.

Both exploration and conformance must return `Proved`. The pinned graph has
**250 states and 6,156 edges**, maximum shortest path 10. There is no search
depth cutoff. Within this graph:

- One successful write consumes a request and advances the frame sequence.
  EAGAIN and EINTR preserve credit; a short write or EIO closes the window.
- Only a matching presentation advances the displayed sequence and publishes
  the sent input choice. A drop preserves the previous display. Mismatched
  current-grant receipts and replayed serials fail closed.
- Hiding clears requests, in-flight state, displayed state and grant-local
  serials, but preserves the client frame sequence. Stale traffic cannot
  grant, acknowledge or deliver input. A wrong window ID or generation after
  binding is fatal, unlike a stale visibility generation or token.
- Back does not consume a frame request or input serial. A canceled Select
  release advances the input serial like any other input, including across a
  gap. Matching input, Back and presentation packets preserve a timestamp
  above 32 bits. Ignored packets must return empty event fields.

`ReachTracker` requires witnesses including revocation with pending, in-flight
and displayed frames, retry, a drop preserving input, a late receipt after
regrant, serial restart and frame continuity. A separate negative control
intentionally restores a pending credit on hide. Conformance must return
state drift with the witness **show → request → hide**.

Separately, [the decoder test](../window_tests.blood) enumerates all 65,536
input flag words for an otherwise valid first input. Exactly twelve are
accepted: codes 1–10 and canceled releases 258 and 260. All others must
close the window and clear the grant. This is a finite enumeration, not an
additional 65,536 states in the lifecycle model.

## Scope and assumptions

The alphabet uses LPFW v1, one fixed window and generation, two alternating
visible/hidden pairs, two distinct grant tokens, request serials 1 and 2,
input serials 1 and 3 (including a gap), and at most two successful writes
across both grants. It uses valid full frames with input on or off, default
capabilities and representative malformed/stale packets. Input is injected
independently of focus to check grant and serial handling, not authorization
of user actions. The model assumes a single owner and no external mutation.

This is not an unbounded proof or a test of every packet, visibility order,
serial overflow, capability combination, pixel payload or input history.
It does not exercise the syscall wrappers, EOF, polling, daemon, compositor,
D-Bus focus/LED decisions, timing or eventual presentation.
