<p align="center">
  <img src="gaime/assets/lightgun-config-icon-8bit.png" width="128" alt="GAIME Lightgun Configurator icon">
</p>

<h1 align="center">GAIME Lightgun Configurator</h1>

<p align="center">
  Windows calibration and button-mapping tool for the <b>GAIME v1</b> camera lightgun —<br>
  so you can play lightgun games in PC emulators.
</p>

---

The GAIME v1 lightgun works plug-and-play with its own game system, but there is no PC software for it. On Windows it shows up as a touchscreen, a keyboard and a webcam. It moves the cursor, but you can't calibrate it or remap its buttons.

GAIME Lightgun Configurator runs in the system tray, takes over the gun's aiming, calibrates it to your monitor and drives the cursor. Emulators and games see a precise mouse.

> **The program never writes anything to the gun.** It only reads from it, so the gun keeps working with its original game system.

## Features

- **Calibration** to the monitor your game runs on: 9 targets plus 4 check targets, steered entirely with the gun's buttons.
- **Cursor output:** the trigger acts as a left click (remappable).
- **Aim smoothing** (optional, per gun, strength 1–10, default 5): a One Euro filter damps hand tremor while you hold on a target and barely delays fast moves. At strength 5 it about halves the tremor. `tools/jitter_log.py` measures your own aim noise, raw and smoothed.
- **Relative mouse mode** (optional) for games that read mouse movement instead of the cursor position, such as ePSXe's GunCon, with adjustable sensitivity.
- **Button mapping** for the trigger, A, B, Coin and Pause:
  - a mouse button
  - any keyboard key
  - an **offscreen shot** (cursor output only; for reloading in Time Crisis-style games)
  - **pause / resume the cursor**
- **Turbo** for any button mapped to a mouse button, key or joystick button: tick *Turbo* next to it and the press repeats while you hold the button. The rate is adjustable per gun tab (2–30 Hz, default 15 Hz).
- **Profiles** (one file per game, for example): *Save profile* / *Load profile* under *Calibration* store a gun tab's whole configuration: mapping, turbo, offscreen timings, output kind (cursor, vJoy or Xbox pad) and aiming options (stick, velocity aiming, gestures, smoothing, relative mouse). Loading applies the profile at once. The tab keeps its own vJoy device or pad number where it can. Buttons the new output cannot do become *none*, and the tab says how many. Calibration, monitor and the chosen gun are not in the file.
- **Mapping files:** *Save to file…* / *Load from file…* in the button mapping store only the mapping (with turbo and offscreen timings). Loading shows the mapping as unsaved edits: *Save* applies it, *Cancel* undoes it. The mapping can also be taken from a profile file, and a mapping file loaded as a profile changes only the mapping. Files go to `%APPDATA%\GaimeLightgun\profiles` by default.
- **Only mapped keys reach Windows**, once the gun's keyboard interface uses the WinUSB driver (recommended, see below). The program detects the driver automatically.
- **Pause shortcut** (default `Ctrl+Shift+Q`, remappable) so the gun stops moving your cursor when you're not playing. Pause stops only the aiming (the cursor, the X/Y axes on vJoy, or the stick on an Xbox pad): the trigger and buttons keep working, so you can still bind the gun's buttons in an emulator. On vJoy and the Xbox pad the gestures keep working too, so you can bind a gesture (arrow, joystick button 6–9, d-pad or the other stick) without the aim being bound by mistake; on the cursor output the pause stops gestures as well.
- **One game monitor for both guns,** with a calibration **remembered per monitor**: switching back to a monitor restores the calibration made on it.
- **Two guns, output per gun:** each gun drives either the mouse cursor or its own **vJoy** virtual joystick, so a game can see separate players.
- Polish and English interface (follows the Windows display language until you pick one; English when Windows uses another language), tray notifications that you can turn off, start with Windows, start minimized (straight to the tray instead of opening the settings window).
- **Run as administrator** (off by default): Windows silently blocks mouse moves and keys that a normal program sends to a game running as administrator (e.g. House of the Dead Remake), so the cursor output does nothing there. With the option on, the program restarts itself with administrator rights (Windows asks for consent at every start); turning it on offers to restart at once. If consent is declined, the program runs without the rights and says so. Starting with Windows then goes through a Task Scheduler task with the highest rights instead of the registry Run entry, so there is no prompt at logon (creating or removing that task asks for consent once).
- A read-only preview of the gun's camera stream (diagnostics only, see [Limitations](#limitations)), with live stream statistics and the camera's details (USB and UVC descriptors, video formats, bandwidth, driver), read from Windows and the standard USB descriptors without sending anything to the gun. The preview resolution is selectable (default 640×360 at 30 fps; 1280×720 and 1920×1080 stream at 10 and 5 fps). It applies only to this preview: games choose their own format when they open the camera.

## Requirements

- Windows 10 or 11 (64-bit)
- A free USB port for each gun. The guns and the program also work when plugged in through a USB-C to USB-A adapter.
- [HidHide](https://github.com/nefarius/HidHide/releases): hides the gun's touch input from Windows so the program can own it
- Recommended: [Zadig](https://zadig.akeo.ie/), if you want the gun's buttons to send *only* your mapped keys
- Optional: [vJoy](https://github.com/jshafer817/vJoy/releases) or [ViGEmBus](https://github.com/nefarius/ViGEmBus/releases), only for joystick / Xbox pad output (e.g. a second gun)

**Dependencies…** at the bottom of the program window lists these programs and drivers, what each one is for, whether it is installed (the WinUSB driver is checked for each connected gun) and a link to its download page. The installers are not bundled.

## Setup

### 1. Install HidHide

Download and install HidHide from its [releases page](https://github.com/nefarius/HidHide/releases), then restart Windows.

### 2. Give the gun a stable device ID (once)

The GAIME v1 reports a different USB serial number every time it is plugged in. Windows then treats it as a new device each time, and the HidHide setting stops matching. Windows has to be told to ignore the serial for this one device model, so its ID depends only on the USB port.

The program does this for you: when you run it (step 3) and plug the gun in, the gun tab says the setting is missing and offers a **Fix** button. Click it, accept the Windows administrator (UAC) prompt, then unplug the gun and plug it back in.

**From source**, you can also do it by hand in an **administrator** PowerShell, from the repository folder:

```powershell
powershell -ExecutionPolicy Bypass -File tools\ignore-serial.ps1
```

The script changes one registry value; `tools\undo-ignore-serial.ps1` (also as administrator) removes it again.

### 3. Run GAIME Lightgun Configurator

**Prebuilt:** run `GaimeLightgun.exe` from the release folder. Keep the whole `GaimeLightgun` folder together.

**From source:**

```bat
git clone https://github.com/Vosilex/gaime-lightgun-configurator.git
cd gaime-lightgun-configurator
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python run_gaime.pyw
```

The program registers itself with HidHide on start. The **first time** you run it, the settings window may say *"unplug and replug the gun"*: Windows was already holding the device. **Unplug and replug the gun.** If the tab still says *"unplug and replug"*, do it **once more**: on the first plug-in after the serial-number change, the program is only adding the gun's new, now stable ID to HidHide. Use the same USB port each time.

The program lives in the tray (look under the `^` arrow next to the clock). Double-click the icon to open the settings.

### 4. Calibrate

1. **Stand about 2 m or more from the screen.** From closer, the gun's camera does not see the whole screen and accuracy drops a lot.
2. **Keep only the game monitor lit.** A second bright monitor next to it confuses the gun's camera.
3. Below the tabs, choose the **Game monitor**, then press **Calibrate** in the gun's tab.
4. Shoot the 9 targets. Then shoot the grey check targets: an error of up to about 3% of the screen width is normal for this gun.

You never need the keyboard during calibration:

| Gun button | Targets | Test (check targets) |
|---|---|---|
| Trigger | shoot | shoot |
| A | — | **save** |
| B | redo previous target | calibrate again |
| Pause (hold 1 s) | cancel | cancel |

The keyboard also works: Backspace (redo), Enter (save), R (calibrate again), Esc (cancel).

To check an existing calibration later, press **Calibration test** next to Calibrate. It shows only the 4 check targets, using the saved calibration, and never changes it: A or Enter turns aim smoothing on and off (it starts as set in the tab, with the tab's strength, so you can see how the smoothed crosshair follows the gun; the error % is always measured on the raw shot), B or R clears the shots, holding Pause or Esc closes. The button is active only for a calibration made on the current game monitor.

### 5. Recommended: send only the mapped keys (WinUSB)

By default the gun's buttons also arrive in Windows as their original keys (Space, B, C, Q), so a remapped button sends both. To fix that, give the gun's **keyboard interface only** the WinUSB driver:

1. Open **Zadig** → **Options → List All Devices**.
2. Pick **"HID Interface"** with USB ID **`2E2C 0631 00`**. The gun has several "HID Interface" entries; the **`00`** at the end is the one that matters.
3. Target driver **WinUSB** → **Replace Driver**.

GAIME Lightgun Configurator notices the change within a second. The settings window shows the current button driver.

To undo it: in Device Manager, uninstall that device (with "delete the driver"), then replug the gun.

## Two guns

The settings window has a tab per gun: **Gun 1** and **Gun 2**. In each tab you choose:
- **Gun:** which physical gun (USB port) the tab uses.
- **Output:** how the gun reaches the game:
  - **Mouse cursor:** works in every emulator and game, but only one tab can have it, because Windows has a single cursor.
  - **vJoy Device N:** a virtual joystick (aim → X/Y axes, buttons → joystick buttons), so games see a separate player. Every tab can use vJoy, each with its own device number.
  - **Xbox pad N** (only listed when [ViGEmBus](https://github.com/nefarius/ViGEmBus/releases) is installed): a virtual Xbox 360 pad (aim → right or left stick, chosen per tab; buttons → pad buttons). Games that only accept Xbox pads (XInput) see it, and the pad exists only while a tab with a gun uses it.

A gun and an output each belong to one tab at a time. Picking an output that the other tab uses **swaps** the two tabs' outputs. Each tab has its own calibration, game monitor and button mapping. By default, Gun 1 uses the cursor and Gun 2 uses vJoy Device 1.

| Output | Buttons by default | Offscreen shot |
|---|---|---|
| Mouse cursor | trigger → left mouse button | clicks the game monitor's top-left corner |
| vJoy Device N | trigger, A, B, Coin, Pause → joystick buttons 1–5 | none: map a gun button to a joystick button and bind that to the emulator's *Reload* input |
| Xbox pad N | trigger → A, A → B, B → X, Coin → Back, Pause → Start | none: map a gun button to a pad button (Y, for example) and bind that to the emulator's *Reload* input |

To use vJoy:
1. Install [vJoy](https://github.com/jshafer817/vJoy/releases). Its default *vJoy Device 1* already has the X/Y axes and 8 buttons it needs. To put **both guns on vJoy**, also enable **Device 2** in *Configure vJoy*.
2. In the gun's tab, choose the vJoy device under **Output**. The tab shows the vJoy status: *ready*, *not installed*, *used by another program*, or *device does not exist*.
3. In the emulator, bind that player's gun aim to the device's X/Y axes, the trigger to button 1, and *Reload* to the button you mapped for it. MAME and Flycast support lightguns on joystick axes. Emulators that only accept a mouse as a lightgun need the cursor output.

To use an Xbox pad instead (no vJoy needed): install ViGEmBus (many controller tools already did), then choose *Xbox pad 1* or *2* under **Output**. Under **Advanced…** (next to the output), choose which stick aims: **right** by default, since PC games usually aim / look with it; pick **left** where the game or emulator expects it. In the emulator, bind the gun's aim to that stick. The aim works like a lightgun only where the game or emulator maps the stick **position** to the crosshair (e.g. MAME, Flycast). PC games that move the crosshair with stick **speed** (most shooters, e.g. Blue Estate) need **Velocity aiming**: the program estimates where the game's crosshair is and deflects the stick so it catches up with the gun's aim point; movement it could not deliver at once (the gun briefly losing the screen during a fast move, the stick already at full deflection) is delivered a moment later instead of being lost, and a still gun leaves the stick centred. Set the game's own aim sensitivity high (e.g. 100 %). The game does not know where the gun points, so the crosshair drifts from it and you correct it by moving, as with a pad. **Sensitivity** (0.1–5.0, default 1.0) scales the speed; **Game deadzone** (0–40 %, default 20 %) skips the part of the stick the game ignores, so small gun moves still move the crosshair (raise it if they do not, lower it if the crosshair jumps). This lets a second player use a gun in a game that takes mouse input for player 1 only. **Gestures** (off by default) are for games that read dodges and similar moves from the other stick (Blue Estate: left stick): a fast sweep of the gun up, down, left or right flicks the stick that does not aim that way for 0.15 s, or, with **Gesture to: the d-pad**, presses the d-pad that way instead. **Sweep threshold** (10–90 %, default 40 %) is how much of the screen the aim must cross within the **Sweep time** (100–1000 ms, default 300 ms); lower the threshold or raise the time if gestures do not register, do the opposite if they trigger during normal aiming. On the **cursor** and **vJoy** outputs the same option taps an **arrow key** in the sweep's direction for 0.15 s instead (Blue Estate also takes dodges from the arrows); turn it on under **Advanced…**. On vJoy the arrows are keyboard keys, so they work even while the vJoy device is missing. On vJoy, **Gesture to: joystick buttons 6–9** presses a vJoy button instead (6 up, 7 down, 8 left, 9 right; bind them in the emulator or game); the device then needs at least 9 buttons, and the tab shows a red warning when it has fewer.

You can test vJoy with a single gun: set its tab's output to vJoy and watch `JoyMonitor.exe` (in the vJoy folder) follow your aim. The mouse cursor stays still.

## Usage tips

- **Window layout:** the window is kept small enough for a TV at 1920x1080 with 150 % scaling. The gun tabs keep it narrow; it grows sideways only while the button mapping or the camera information is unfolded, and narrows back afterwards; a width you give it yourself is kept (and a maximized window is left alone). On the camera tab, **Camera information ▸** (right of the resolution) unfolds the device information beside the preview and the stream readout under it (the choice is remembered). Each gun tab shows the gun, the output, the live view, calibration and profiles. **Advanced…** next to the output opens the aiming options of that output (relative mouse, stick, velocity aiming, gestures, smoothing), with a one-line summary of what is on beside the button (shortened with “…” when long; the full text is in its tooltip). **Button mapping ▸** (right of *Advanced…*) unfolds the mapping panel on the right (the window widens, and narrows back when folded) (in both gun tabs; the choice is remembered), and a red note under the button says when the mapping has unsaved changes. **Settings…** at the bottom holds start with Windows, start minimized, run as administrator, notifications, language and the pause shortcut.

- **Game monitor:** choose it once, below the tabs; both guns use it. Each gun tab keeps a separate calibration for every monitor you calibrated on. Switching the game monitor restores the calibration made on that monitor. If there is none yet, the newest calibration is moved over proportionally, and the tab suggests calibrating on the new monitor. Monitors are recognised by the screen itself (its model and the graphics card port it is plugged into) and its resolution, so a calibration stays with its screen even when Windows renumbers the displays after a restart (common with two monitors of the same resolution). Moving a screen to another port counts as a new monitor.

- **Pause shortcut:** press `Ctrl+Shift+Q` (or your own shortcut, set in **Settings…**) whenever the gun gets in the way of your mouse. You can also map a gun button to *Pause / resume gun*.
- **Offscreen shot** (cursor output only): map a button to it for games that reload by shooting outside the screen. It clicks the top-left corner of the game monitor, then returns.
- **Relative mouse (ePSXe and other DirectInput games):** if the in-game crosshair jumps from edge to edge, tick *Relative mouse* under the cursor output and adjust *Sensitivity* until the crosshair follows the gun. Relative mode is less exact than the normal one: after aiming outside the screen the crosshair can drift a little.
- **Give the gun back to Windows:** use *Release light gun* at the bottom of the window (or *Give the light gun back to Windows* in the tray menu), then replug the gun, if you want to use it without the program for a while.
- Settings are stored in `%APPDATA%\GaimeLightgun\config.json`.

## How it works

The gun is one USB composite device (`VID 2E2C`, `PID 0631`, made by Tassei Denki). It has four interfaces:

| Interface | What it is | How the program uses it |
|---|---|---|
| 0 | HID keyboard: A = Space, B = `B`, Coin = `C`, Pause = `Q` | Raw Input, or libusb when WinUSB is installed (read-only) |
| 1 | HID touchscreen: X/Y 0–10000, trigger bit, about 200 reports/s | hidden by HidHide, read with hidapi |
| 2 | Vendor HID channel (64-byte reports) | **never opened** |
| 3 | UVC camera "Dashine UVC" | optional read-only preview |

The program fits a perspective transform (homography) from 9 calibration shots. For each shot it takes the median position over the 100 ms *before* the trigger press, so the pull of the trigger does not skew it. It then drives the cursor with `SendInput`.

## Limitations

- **Two guns** at most, and only one of them can use the mouse cursor.
- **No rumble** and **no real camera image.** Both would need commands sent to the gun, and this project deliberately sends none. Without commands, the camera only streams a test pattern.
- The **pedal** from the gun's game system is not a USB device: Windows does not detect it at all. Using it on a PC would need a USB button encoder.
- Accuracy is about 1–3% of the screen width at 2 m, which is the limit of the gun's own tracking.

## Development

```bat
.venv\Scripts\python -m pytest -q
.venv\Scripts\pyinstaller --noconfirm GaimeLightgun.spec
```

The build lands in `dist\GaimeLightgun\`. Useful read-only tools are in `tools/`:
- `measure.py`: accuracy measurement
- `run_engine.py`: engine without the UI
- `usb_descriptors.py`: dump of the gun's USB descriptors

## Support

If you enjoy the program, consider supporting its development on [Ko-fi](https://ko-fi.com/vosilex).

## License

GAIME Lightgun Configurator is free software, licensed under the **GNU General Public License v3.0**. See [LICENSE](LICENSE).
You may use, study, share and modify it; if you distribute a modified version, it must stay under GPL-3.0 with its source code available.

## Disclaimer

This is an independent hobby project. It is not affiliated with, endorsed by, or supported by the makers of the GAIME lightgun or of any game. All trademarks belong to their owners. Use at your own risk.
