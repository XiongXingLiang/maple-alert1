# Map shutdown Implementation Plan

> Execute the user-approved plan in this session. Tests inject a fake command runner; never execute real shutdown in tests or build self-test.

**Goal:** Recognize the supplied 林中之城 minimap, then silently schedule a forced Windows shutdown after 60 seconds, with a cancel button.
**Architecture:** Independent two-anchor map detector and elapsed-time confirmation. A controller owns pending shutdown state; UI explicitly arms the feature per session and invokes schedule/cancel only for confirmed events. Original reminders and recording remain intact.
**Tech Stack:** Existing Python 3.12 / OpenCV / Tk / Windows shutdown.exe.
**Spec:** User's screenshot and explicit forced-shutdown, no audio, 60-second countdown requirements in this chat.

## Global Constraints
- Local screenshots only; no game memory, injection, input simulation or network runtime.
- Map shutdown disabled at launch; opt-in switch and independent map-area selection.
- At least 2 seconds of consecutive observations with both name and minimap layout at confidence >=0.94; gaps >1.5 s reset confirmation.
- OS-owned 60-second countdown with /s /f /t 60; visible cancel button calls /a only if this controller has scheduled a shutdown.
- Cancel disables feature; stopping/closing cancels pending shutdown. Failed cancellation keeps app visible and pending state.

## Review Focus
- Other maps with similar colors must not trigger: require independent title and layout at consistent scale/location.
- Single frame, slow/gapped capture and queued detections must not trigger: monotonic confirmation and armed checks.
- Repeated detections during countdown must not reset/reissue it: controller pending guard.
- Failure to schedule/cancel must be visible and preserve truthful state: mocked nonzero results and exceptions.
- Tests/build must never issue real shutdown: fake runner, no feature arming in self-test.

### Task 1: Detection and countdown ownership
Files: map_shutdown.py, assets/map-forest-title.png, assets/map-forest-layout.png, test_map_shutdown.py.
Interfaces: load_map_variants(); map_score(frame, variants); MapConfirmation.update(matched, now); ShutdownController.schedule/cancel/remaining.
- [x] Extract only fixed minimap anchors, test original and scaled frames, blanks, title-only, wrong layout and shifted anchors.
- [x] Test 2-second confirmation, reset on mismatch/gap and no repeat.
- [x] Implement explicit command argument lists and mocked schedule/cancel failure tests. No real commands.

### Task 2: UI integration and Windows delivery
Files: app.py, workflow, test_ui_state.py, MAP_SHUTDOWN_README.txt.
- [x] Add session-only enable checkbox, required minimap-area selector, confidence and countdown status/cancel control.
- [x] Run map detection at <=2 Hz independently of ordinary match threshold; require explicit selection of the minimap including its name, to avoid guessing its location.
- [x] Cancel on stop/close and disable on manual cancellation; stop recorder to allow saving during countdown.
- [x] Test integration via fake capture/runner including Windows widgets; update Windows packaged self-test and workflow artifact name to distinct MapShutdown edition.
- [ ] Run all tests, commit reviewed changes without overwriting concurrent changes, build on GitHub and download verified artifact.

Local result: 99 tests passed (21 Windows-only widget tests skipped locally); Windows build/self-test and artifact download remain pending.
