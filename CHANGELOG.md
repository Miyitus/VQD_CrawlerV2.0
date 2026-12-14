# Changelog

## 2.0 (first public release)

- Window: added Imgur and Naver; STOP now stops; fixed thumbnail and log updates from background threads; gallery buttons work inside the .exe.
- Provenance: metadata keeps the full image URL, source page and SHA-256; Google images now keep their real URL and are no longer overwritten on the next run.
- Extension taken from image data; duplicate URLs within a run are skipped.
- Gallery and inspector read `metadata.txt`; gallery is written inside the archive, served on 127.0.0.1 only, reshuffles on reload.
- Configuration editor: five engines, the 74 default jobs, imports `sources.json`; unused Google key and Tor controls removed.
- Added `--check`; errors are logged instead of silently ignored.
- Build: pinned `setuptools<81`; declared imports of run-time-loaded modules.
