# Changelog

All notable changes to Chadpole. Dates are when the build was made.

## 1.0.3 (2026-12-22)

Smaller download.

- The package is about 71 MB instead of 116 MB (281 MB unpacked became 184 MB).
  Left out: OpenCV's video-file support, Qt's software OpenGL renderer, Qt's web,
  QML and PDF parts, Qt's translations and OpenSSL copies, and some test files.
  None of them were used: Chadpole reads the camera through Windows' own
  DirectShow and draws with Qt Widgets only.
- The build now checks that no file in the package needs a file that was left
  out, and prints what takes the space.

## 1.0.2 (2026-12-22)

First public release. Earlier test versions (1.0.0 and 1.0.1) were withdrawn.

- **The app is now called Chadpole** in the window, the program file
  (`chadpole.exe`), the zip, the release page and the settings folder. Settings
  and profiles saved under the old name (`%APPDATA%\TadpoleControls`) are copied
  over the first time the new version starts. Photos now go to `Pictures\Chadpole`.
- **Splash screen:** the pixel-art drop on black, then a fade into the window
  (under 3 seconds; click or press a key to skip, or start with `--no-splash`).
- **Icon:** the drop as a vector image (`icon.svg`), traced exactly from the
  original artwork. The window, taskbar and program icon all use it.
- **Third-party notices:** `THIRD-PARTY-NOTICES.txt` in the zip lists the
  software the package contains (Qt, OpenCV and others) with their licences.
  The build fails if a bundled package has no licence file.
- Releases carry a SHA-256 checksum file.
- README: animated GIF of the splash screen, and a table of the controls
  measured on a real Opal Tadpole (firmware 8.50).

## Before the first release (2026-12-16 to 2026-12-22)

Tested on a real Opal Tadpole (firmware 8.50): every slider works and the
settings persist.

- Live preview, with the picture size the camera really delivers.
- One slider for every control the camera reports (brightness, contrast, hue,
  saturation, sharpness, white balance and focus on the Tadpole), grouped, with
  **Auto** and **Reset** where the camera supports them.
- Picture size chooser, camera chooser, photo button (saved as a file), and
  **Copy camera report**, also available as `chadpole.exe --report-file FILE`.
- Profiles: save and load named sets of settings; the last settings are restored
  when the app starts (can be switched off).
- The controls panel can be resized by dragging the divider; its width is
  remembered.
- The app has its own taskbar identity, so the taskbar shows its icon.
- Builds run on GitHub's Windows machines: tests against a fake camera, a check
  that the icon is packaged, and a start-up test of the packaged program.
