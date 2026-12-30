# R16: deviations and notes

The plan file is left as it was at the start, so that its SHA-256 still matches `metadata_a.json` and `metadata_b.json`.

- No run was invalid under the pacing rule, so none was repeated. 100 runs (part a) and 390 (part b).
- The first download of the traces stopped at the first CloudPhysics file (a wrong file name, corrected before the plan was fixed, but the
  downloader had already started with the old code). It was run again after part a. All 39 traces match the recorded SHA-256.
- The laptop was on battery for part of part b (seen at 21:56 on 2026-12-27; when it was plugged in again was not recorded).
- The laptop was not reserved for the experiment: an editor was open and in light use.
