# Tadpole Controls

A small settings app for a webcam such as the Opal Tadpole. It changes the
camera itself: brightness, contrast, hue, saturation, sharpness, white balance
and focus on the Tadpole, and exposure, gain or zoom on cameras that offer
them. There is no OBS, no virtual camera and no internet connection. Other
apps (Zoom, Teams, WhatsApp) see the result because the change is made in the
camera's driver.

**Status: version 1.0.** Tested on a real Opal Tadpole (firmware 8.50): every
slider works and the settings persist. Other cameras have only been tested
against a fake camera.

![The Tadpole Controls splash screen fading into the settings window](docs/chadpole_splash.gif)

## Start it

1. Unzip `tadpole-controls-windows.zip` to a normal folder such as
   `C:\TadpoleControls`.
2. Run `tadpole-controls.exe`. Windows may show a blue "Windows protected your
   PC" box because the program is not code-signed. Choose "More info", then
   "Run anyway".
3. It looks for a camera named *Tadpole*, then *Opal*. If you have several
   cameras and none is named like that, pick yours in the list at the top.

## What you see

- **Left:** a live preview, the size the camera is really delivering, a photo
  button (saved to Pictures\Tadpole) and **Copy camera report**.
- **Right:** the camera list, the picture size, profiles, and one slider for
  each control the camera reports. A control the camera does not have is not
  shown. **Auto** hands that control back to the camera. **Reset** returns it to
  the camera's own default.
- **Profile:** save the current settings under a name ("Desk", "Evening") and
  load them later. The app also remembers your last settings and re-applies
  them when it starts (you can switch that off).

The preview is optional. With **Preview** off the app does not open the camera
for capture, so another app can use it at the same time while you adjust.
With it on, the app holds the camera and other apps cannot use it.

## Camera report

**Copy camera report** lists the picture sizes the driver offers and every
control with its range, default and whether it has an automatic mode. It is
the quickest way to see what a given camera allows. You can also get the same
report without the window:

    tadpole-controls.exe --report-file report.txt

## What a real Tadpole offers (firmware 8.50, measured)

Sizes: 1920 x 1080 and 1280 x 720, both MJPG at 30 fps. Nothing larger, so the
Tadpole is capped at 1080p30 on Windows, whatever its sensor can do.

| Control | Range | Default | Auto |
|---|---|---|---|
| Brightness | -255 to 255 | 0 | no |
| Contrast | 0 to 128 | 64 | no |
| Hue | -15 to 15 | 0 | no |
| Saturation | 0 to 128 | 64 | no |
| Sharpness | 0 to 11 | 6 | no |
| White balance | 2000 to 7500 K | 5000 | yes |
| Focus | 0 to 1023 | 555 | yes |

Windows does not list manual exposure, gain, zoom or backlight compensation for
this camera, so this app cannot offer them. Whether Opal's own software reaches
them through private commands is not known.

## What it cannot do

- **Raise the picture size.** Reviews say the Tadpole is limited to 1080p at 30
  frames per second. The size list in the report shows what the driver offers.
- **Change the camera's firmware.** It never writes to the camera's firmware.
- **Anything Opal's Composer does through its own private commands.** If the
  Tadpole has such controls, they will not show up here.
- **Keep a setting after the camera is unplugged or the PC restarts**, unless
  the camera remembers it. The app re-applies your last settings when it starts,
  so open it after you plug the camera in.

## Where it comes from

Written for the Opal Tadpole, and usable with any UVC webcam. It uses only
Windows' own camera controls (DirectShow). It contains no Opal software, code
or artwork, and it is not affiliated with Opal. Settings and profiles are
stored per user in `%APPDATA%\TadpoleControls`. The app makes no network
connections.

Licence: MIT (see LICENSE). The program folder also contains software from
other authors (Qt, OpenCV and others) under their own licences; see
`THIRD-PARTY-NOTICES.txt` in the zip.

The pixel-art drop icon is in `src/tadpole_controls/assets/icon.svg` (traced
from the original artwork by `tools/vectorize.py`).

## Splash screen

The app opens with the drop on black for under three seconds, then fades into
the window. Click or press a key to skip it, or start with `--no-splash`.

## Build it yourself

    pip install -e ".[dev]" pyinstaller
    python -m pytest
    pyinstaller --noconfirm packaging/tadpole.spec

GitHub builds the same thing on every push (the `build` workflow). Pushing a
tag such as `v1.0.0` publishes a versioned release with the zip and its
SHA-256 checksum.
