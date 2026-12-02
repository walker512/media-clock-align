# Media Clock Align

**Same clock face, different moments.** Align explicitly timestamped, hypothetical offline clip ranges to one relative editing timeline. No video/metadata readers, geolocation, navigation, device or telemetry integration. Python 3.10+ standard library only.

```sh
python align.py example.json --strict
python -m unittest -v
```

In the synthetic example two records read 01:30 locally, but one is labeled UTC−04:00 and the other UTC−05:00. The clock-face-only comparator treats them as equal; their normalized starts are 0 and 3,600,000 ms. Another source's paired observations show it two seconds ahead; subtracting the documented offset preserves clip duration. This does not claim timestamp quality for an actual device.

## Input
One UTF-8 JSON object with `reference_start`, `sources`, `clips`. Timestamps are `YYYY-MM-DDTHH:MM:SS[.mmm]Z` or include explicit `±HH:MM` (up to ±14:00). Fractional precision is up to milliseconds; local-only timestamps, `-00:00` (unknown offset) and leap-second strings are rejected. Do not infer whether a timestamp lives in the first or second side of a repeated civil hour.

- Sources: unique opaque `id`, `mode` and `anchors`. `timestamp-only` requires no anchors; it records the caller's choice to trust the explicit timestamp. `calibrated` requires at least one paired `{observed,reference}` sample of the same instant. All supplied pairs must give the exact same offset. Inconsistent or missing calibration withholds times; it is not averaged or extrapolated as a drifting clock model. A single pair cannot prove stability.
- Clips: unique opaque `id`, a known `source`, integer-millisecond-format timestamps `start` and `end` or null for missing. Positive half-open interval required when both exist. Alignment uses exact integer arithmetic. Any range starting before reference is sent to review instead of trimmed.

IDs use ASCII letters/digits with dot/underscore/hyphen, up to 60. Up to 32 anchors per source, 10,000 rows per top-level list and 3 MB input. Output omits absolute timestamps but is a **local** editing report: relative offsets and clip IDs may still be sensitive. It is not a publication privacy filter. Caller must independently establish source time provenance, paired anchor accuracy and adequate clock/scope coverage. [ffprobe](https://ffmpeg.org/ffprobe.html) reads media information; this checker consumes already annotated inputs and does not replace extraction. [Frame Veil](https://github.com/walker512/frame-veil) addresses different privacy work, not clock alignment.

`align(payload)` returns clip results in input order. `ALIGNED` records `start_ms` and `end_ms`; `REVIEW` only reports a reason. CLI writes valid JSON and exits 0 normally; `--strict` exits 1 for any review and 2 for invalid/I/O errors (no report). Use `-` for stdin. MIT · walker512.
