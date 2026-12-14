# Title
fix(calling): screen share stops after ~3s on Windows 10 ("the shared source is gone")

# Body

## Environment
- **App version:** `0.9.0 (25e5d9f-20261213T224840Z)` (`windows x86_64`)
- **OS:** Windows 10 Enterprise LTSC 64-bit (Build `19044`)
- **GPU:** Intel(R) HD Graphics 520 (single GPU, driver `31.0.101.2125`)

## Problem
Starting screen sharing during a meeting on Windows 10 succeeds initially and encodes/sends frames for ~3 seconds, then automatically stops with the notice:
`calls.notice.screen_share_stopped the shared source is gone`

## Steps to reproduce
1. Join a Teams meeting on Windows 10 Build 19044.
2. Click Share -> Entire screen.
3. Wait ~3 seconds without closing or minimizing anything.

## Observed behavior (from local call report)
- `12.9 s`: `share | start screen | ok`
- `13.8 s`: `MFH264` initialized (`1280x720 @7fps 638 kbps`), `out packets=18 encoded=3`
- `14.8 s`: `out packets=50 encoded=9`
- `16.1 s`: `calls.notice.screen_share_stopped the shared source is gone` (`Share out, packets: 344`, `Video out, frames encoded: 17`)

Relevant `diagnostics.log` entries:
```text
webrtc: (mf_h264_encoder_impl.cpp:248): MFH264: initialized 1280x720 @15fps 1383 kbps (async=true)
webrtc: (mf_h264_encoder_impl.cpp:248): MFH264: initialized 1164x654 @7fps 638 kbps (async=true)
webrtc: (mf_h264_encoder_impl.cpp:248): MFH264: initialized 1280x720 @7fps 638 kbps (async=true)
```

## Expected behavior
Screen sharing continues until stopped by the user, or falls back cleanly if `DesktopCapturer` reports a transient/permanent error on Intel HD 520 / Windows 10 19044.

