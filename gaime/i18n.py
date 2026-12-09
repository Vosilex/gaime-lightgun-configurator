"""UI translations. The language follows Windows' display language until the user picks one; English when
Windows uses a language the program does not have."""
import ctypes
import locale
import sys

LANGUAGES = ("pl", "en")
LANGUAGE_NAMES = {"pl": "Polski", "en": "English"}  # each in its own language, whatever the UI language
FALLBACK = "en"
_current = "pl"

STRINGS: dict[str, dict[str, str]] = {
    # settings window
    "settings.title": {"pl": "GAIME Lightgun Configurator", "en": "GAIME Lightgun Configurator"},
    "tab.gun": {"pl": "Pistolet", "en": "Light gun"},
    "tab.gun_n": {"pl": "Pistolet {n}", "en": "Light gun {n}"},
    "gun.select": {"pl": "Pistolet:", "en": "Light gun:"},
    "gun.none": {"pl": "Brak", "en": "None"},
    "gun.port": {"pl": "Port USB {n} — {state}", "en": "USB port {n} — {state}"},
    "gun.output": {"pl": "Wyjście:", "en": "Output:"},
    "gun.output.cursor": {"pl": "Kursor myszy", "en": "Mouse cursor"},
    "cursor.relative": {"pl": "Mysz względna (gry DirectInput, np. ePSXe)",
                        "en": "Relative mouse (DirectInput games, e.g. ePSXe)"},
    "cursor.scale": {"pl": "Czułość:", "en": "Sensitivity:"},
    "gun.output.vjoy_n": {"pl": "vJoy Device {n}", "en": "vJoy Device {n}"},
    "gun.unassigned": {"pl": "Ta zakładka nie ma przypisanego pistoletu — wybierz go z listy powyżej.",
                       "en": "No light gun is assigned to this tab — pick one in the list above."},
    "vjoy.ok": {"pl": "gotowy", "en": "ready"},
    "vjoy.free": {"pl": "wolny (używany, gdy zakładka ma pistolet)", "en": "free (used when this tab has a light gun)"},
    "vjoy.not_installed": {"pl": "nie zainstalowany — zainstaluj vJoy", "en": "not installed — install vJoy"},
    "vjoy.busy": {"pl": "używany przez inny program", "en": "used by another program"},
    "vjoy.missing": {"pl": "urządzenie {n} nie istnieje — włącz je w „Configure vJoy”",
                     "en": "device {n} does not exist — enable it in “Configure vJoy”"},
    "vjoy.no_axes": {"pl": "urządzenie {n} nie ma osi X/Y lub ma mniej niż 5 przycisków — popraw w „Configure vJoy”",
                     "en": "device {n} lacks X/Y axes or has fewer than 5 buttons — fix it in “Configure vJoy”"},
    "act.joy": {"pl": "Joystick: przycisk {n}", "en": "Joystick: button {n}"},
    "act.pad": {"pl": "Pad: {name}", "en": "Pad: {name}"},
    "pad.BACK": {"pl": "Back", "en": "Back"},
    "pad.START": {"pl": "Start", "en": "Start"},
    "pad.LT": {"pl": "LT (lewy spust)", "en": "LT (left trigger)"},
    "pad.RT": {"pl": "RT (prawy spust)", "en": "RT (right trigger)"},
    "pad.LS": {"pl": "LS (wciśnięcie lewej gałki)", "en": "LS (left stick click)"},
    "pad.RS": {"pl": "RS (wciśnięcie prawej gałki)", "en": "RS (right stick click)"},
    "pad.UP": {"pl": "krzyżak ↑", "en": "D-pad ↑"},
    "pad.DOWN": {"pl": "krzyżak ↓", "en": "D-pad ↓"},
    "pad.LEFT": {"pl": "krzyżak ←", "en": "D-pad ←"},
    "pad.RIGHT": {"pl": "krzyżak →", "en": "D-pad →"},
    "gun.output.x360_n": {"pl": "Pad Xbox {n}", "en": "Xbox pad {n}"},
    "pad.stick": {"pl": "Celowanie gałką:", "en": "Aim with stick:"},
    "pad.stick.right": {"pl": "prawa", "en": "right"},
    "pad.stick.left": {"pl": "lewa", "en": "left"},
    "pad.velocity": {"pl": "Celowanie prędkością (gry, w których gałka przesuwa celownik)",
                     "en": "Velocity aiming (games where the stick moves the crosshair)"},
    "pad.velocity.tip": {"pl": "Gałka wychyla się tym mocniej, im szybciej przesuwasz pistolet; nieruchomy pistolet = gałka w środku. "
                               "Gra nie wie, gdzie celuje pistolet, więc celownik w grze poprawiasz ruchem jak padem.",
                         "en": "The stick deflects more the faster you move the light gun; a still light gun leaves it centred. "
                               "The game does not know where the light gun points, so you correct the crosshair by moving, as with a pad."},
    "pad.velocity.scale": {"pl": "Czułość:", "en": "Sensitivity:"},
    "pad.deadzone": {"pl": "Martwa strefa gry:", "en": "Game deadzone:"},
    "pad.deadzone.tip": {"pl": "Część wychylenia, którą gra ignoruje. Zwiększ, jeśli małe ruchy pistoletu nie ruszają celownika; "
                                "zmniejsz, jeśli celownik skacze.",
                          "en": "The part of the deflection the game ignores. Raise it if small light gun moves do not move the crosshair; "
                                "lower it if the crosshair jumps."},
    "pad.gestures": {"pl": "Gesty: szybkie machnięcie wychyla drugą gałkę lub naciska krzyżak (np. uniki w Blue Estate)",
                     "en": "Gestures: a fast sweep flicks the other stick or presses the d-pad (e.g. dodges in Blue Estate)"},
    "cursor.gestures": {"pl": "Gesty: szybkie machnięcie naciska strzałkę (np. uniki w Blue Estate)",
                        "en": "Gestures: a fast sweep taps an arrow key (e.g. dodges in Blue Estate)"},
    "cursor.gestures.tip": {"pl": "Machnięcie pistoletem w górę, w dół, w lewo lub w prawo na chwilę naciska strzałkę w tę stronę. "
                                  "Włącz tylko w grach, które przyjmują gesty ze strzałek.",
                            "en": "Sweeping the light gun up, down, left or right briefly taps the arrow key that way. "
                                  "Turn on only in games that take gestures from the arrow keys."},
    "vjoy.gestures": {"pl": "Gesty: szybkie machnięcie naciska strzałkę na klawiaturze lub przycisk joysticka",
                      "en": "Gestures: a fast sweep taps an arrow key on the keyboard or a joystick button"},
    "vjoy.gestures.target.arrows": {"pl": "strzałki na klawiaturze", "en": "arrow keys on the keyboard"},
    "vjoy.gestures.target.buttons": {"pl": "przyciski joysticka 6–9 (↑ ↓ ← →)",
                                     "en": "joystick buttons 6–9 (↑ ↓ ← →)"},
    "vjoy.gestures.target.tip": {"pl": "Strzałki: naciska na chwilę strzałkę na klawiaturze w kierunku machnięcia.\n"
                                       "Przyciski "
                                       "joysticka: naciska na chwilę przycisk vJoy — 6 w górę, 7 w dół, 8 w lewo, 9 w prawo "
                                       "(przypisz je w emulatorze lub grze).",
                                 "en": "Arrow keys: briefly taps the arrow key in the sweep's direction.\n"
                                       "Joystick buttons: "
                                       "briefly presses a vJoy button — 6 up, 7 down, 8 left, 9 right (bind them in the "
                                       "emulator or game)."},
    "vjoy.gestures.buttons_missing": {"pl": "Urządzenie vJoy musi mieć co najmniej 9 przycisków („Configure vJoy”).",
                                      "en": "The vJoy device needs at least 9 buttons (“Configure vJoy”)."},
    "pad.gestures.target": {"pl": "Gest na:", "en": "Gesture to:"},
    "pad.gestures.target.stick": {"pl": "przeciwną gałkę", "en": "the other stick"},
    "pad.gestures.target.dpad": {"pl": "krzyżak (d-pad)", "en": "the d-pad"},
    "pad.gestures.target.tip": {"pl": "Przeciwna gałka: wychyla na chwilę gałkę, która nie celuje. Krzyżak: naciska na chwilę "
                                      "krzyżak w kierunku machnięcia.",
                                "en": "The other stick: briefly flicks the stick that does not aim. The d-pad: briefly presses "
                                      "the d-pad in the sweep's direction."},
    "pad.gestures.tip": {"pl": "Machnięcie pistoletem w górę, w dół, w lewo lub w prawo na chwilę wychyla w tę stronę gałkę, "
                               "która nie celuje. Włącz tylko w grach, które czytają z niej gesty.",
                         "en": "Sweeping the light gun up, down, left or right briefly flicks the stick that does not aim that way. "
                               "Turn on only in games that read gestures from it."},
    "pad.gestures.threshold": {"pl": "Próg machnięcia:", "en": "Sweep threshold:"},
    "pad.gestures.threshold.tip": {"pl": "Jaką część ekranu musi przebyć celownik w czasie machnięcia. Zmniejsz, jeśli gesty nie "
                                         "wchodzą; zwiększ, jeśli wchodzą przy zwykłym celowaniu.",
                                   "en": "How much of the screen the aim must cross within the sweep time. Lower it if gestures do "
                                         "not register; raise it if they trigger during normal aiming."},
    "pad.gestures.window": {"pl": "Czas machnięcia:", "en": "Sweep time:"},
    "pad.gestures.window.tip": {"pl": "W jakim czasie celownik musi przebyć próg. Zwiększ, jeśli wolniejsze machnięcia nie wchodzą; "
                                      "zmniejsz, jeśli gesty wchodzą przy zwykłym celowaniu.",
                                "en": "How quickly the aim must cross the threshold. Raise it if slower sweeps do not register; "
                                      "lower it if gestures trigger during normal aiming."},
    "pad.stick.tip": {"pl": "W grach na PC kamerą i celownikiem steruje zwykle prawa gałka, a ruchem postaci lewa.",
                      "en": "In PC games the right stick usually moves the camera and crosshair, the left one the character."},
    "pad.status": {"pl": "Pad Xbox: {status}", "en": "Xbox pad: {status}"},
    "pad.ok": {"pl": "gotowy", "en": "ready"},
    "pad.free": {"pl": "wolny (podłączany, gdy zakładka ma pistolet)", "en": "free (plugged in when this tab has a light gun)"},
    "pad.restart_needed": {"pl": "ViGEmBus został odinstalowany podczas pracy programu — uruchom program ponownie",
                           "en": "ViGEmBus was uninstalled while the program was running — restart the program"},
    "pad.not_installed": {"pl": "ViGEmBus nie jest zainstalowany albo nie działa", "en": "ViGEmBus is not installed or not working"},
    "state.unassigned": {"pl": "brak pistoletu", "en": "no light gun"},
    "tray.slot_state": {"pl": "P{n}: {state}", "en": "G{n}: {state}"},
    "tab.camera": {"pl": "Kamera", "en": "Camera"},
    "live": {"pl": "Na żywo", "en": "Live"},
    "raw_pos": {"pl": "Surowa pozycja:", "en": "Raw position:"},
    "screen_pos": {"pl": "Na ekranie:", "en": "On screen:"},
    "calibration": {"pl": "Kalibracja", "en": "Calibration"},
    "game_monitor": {"pl": "Monitor gry:", "en": "Game monitor:"},
    "primary": {"pl": "(główny)", "en": "(primary)"},
    "calibrate": {"pl": "Kalibruj", "en": "Calibrate"},
    "cal.check": {"pl": "Test kalibracji", "en": "Calibration test"},
    "cal.check.tip": {"pl": "Sprawdza obecną kalibrację na 4 celach testowych, bez jej zmieniania.",
                      "en": "Checks the current calibration on the 4 test targets without changing it."},
    "cal.check_keys": {"pl": "Pistolet: [A] — wygładzanie wł./wył. · [B] — wyczyść strzały · przytrzymaj [Pauzę] — zamknij      "
                             "(klawiatura: [Enter], [R], [Esc])",
                       "en": "Light gun: [A] — smoothing on/off · [B] — clear shots · hold [Pause] — close      "
                             "(keyboard: [Enter], [R], [Esc])"},
    "cal.smoothing_on": {"pl": "Wygładzanie celownika: włączone (siła {n}) — błąd liczony z surowego strzału",
                         "en": "Aim smoothing: on (strength {n}) — the error is measured on the raw shot"},
    "cal.smoothing_off": {"pl": "Wygładzanie celownika: wyłączone", "en": "Aim smoothing: off"},
    "mapping.save": {"pl": "Zapisz", "en": "Save"},
    "profile": {"pl": "Profil", "en": "Profile"},
    "profile.save": {"pl": "Zapisz profil", "en": "Save profile"},
    "profile.save.tip": {"pl": "Zapisuje całą konfigurację tej zakładki do pliku (np. jeden plik na grę): mapowanie, turbo, "
                               "czasy strzału poza ekran, rodzaj wyjścia i ustawienia celowania. Kalibracja i monitor zostają w programie.",
                         "en": "Saves this tab's whole configuration to a file (e.g. one file per game): mapping, turbo, "
                               "offscreen timings, output kind and aiming options. Calibration and monitor stay in the program."},
    "profile.load": {"pl": "Wczytaj profil", "en": "Load profile"},
    "profile.load.tip": {"pl": "Wczytuje profil z pliku do tej zakładki i od razu go stosuje.",
                         "en": "Loads a profile file into this tab and applies it at once."},
    "mapping.file_save": {"pl": "Zapisz do pliku…", "en": "Save to file…"},
    "mapping.file_save.tip": {"pl": "Zapisuje do pliku samo mapowanie przycisków (z turbo i czasami strzału poza ekran).",
                              "en": "Saves only the button mapping (with turbo and offscreen timings) to a file."},
    "mapping.file_load": {"pl": "Wczytaj z pliku…", "en": "Load from file…"},
    "mapping.file_load.tip": {"pl": "Wczytuje mapowanie z pliku mapowania lub profilu jako niezapisane zmiany: zatwierdź Zapisz "
                                    "albo cofnij Anuluj.",
                              "en": "Loads the mapping from a mapping or profile file as unsaved edits: confirm with Save "
                                    "or undo with Cancel."},
    "mapping.file_loaded": {"pl": "Wczytano mapowanie „{name}” — kliknij Zapisz, aby je zastosować.",
                            "en": "Mapping \"{name}\" loaded — click Save to apply it."},
    "mapping.file_none": {"pl": "W pliku nie ma mapowania.", "en": "The file has no mapping."},
    "profile.filter": {"pl": "Profil GAIME (*.json)", "en": "GAIME profile (*.json)"},
    "profile.saved": {"pl": "Zapisano profil „{name}”.", "en": "Profile \"{name}\" saved."},
    "profile.loaded": {"pl": "Wczytano profil „{name}”.", "en": "Profile \"{name}\" loaded."},
    "profile.error": {"pl": "Nie udało się: {error}", "en": "Failed: {error}"},
    "profile.not_profile": {"pl": "to nie jest plik profilu GAIME", "en": "not a GAIME profile file"},
    "profile.pad_missing": {"pl": "Profil jest dla pada Xbox, ale ViGEmBus nie działa — wyjście zostało bez zmian.",
                            "en": "The profile is for an Xbox pad, but ViGEmBus is not working — the output was kept."},
    "profile.dropped": {"pl": "Przycisków, których to wyjście nie obsługuje (ustawione na „brak”): {n}.",
                        "en": "Buttons this output cannot do (set to none): {n}."},
    "mapping.cancel": {"pl": "Anuluj", "en": "Cancel"},
    "mapping": {"pl": "Mapowanie przycisków", "en": "Button mapping"},
    "mapping.show": {"pl": "Mapowanie przycisków ▸", "en": "Button mapping ▸"},
    "mapping.hide": {"pl": "Mapowanie przycisków ◂", "en": "Button mapping ◂"},
    "cam.info.show": {"pl": "Informacje o kamerze ▸", "en": "Camera information ▸"},
    "cam.info.hide": {"pl": "Informacje o kamerze ◂", "en": "Camera information ◂"},
    "mapping.unsaved": {"pl": "Niezapisane zmiany w mapowaniu", "en": "Unsaved mapping changes"},
    "advanced": {"pl": "Zaawansowane…", "en": "Advanced…"},
    "advanced.tip": {"pl": "Ustawienia celowania dla wybranego wyjścia: ruch względny, gałka, celowanie prędkością, "
                           "gesty, wygładzanie.",
                     "en": "Aiming options of the chosen output: relative mouse, stick, velocity aiming, gestures, "
                           "smoothing."},
    "advanced.title": {"pl": "Zaawansowane — Pistolet {n}", "en": "Advanced — Light gun {n}"},
    "summary.none": {"pl": "bez dodatkowych opcji", "en": "no extra options"},
    "summary.relative": {"pl": "ruch względny", "en": "relative mouse"},
    "summary.stick": {"pl": "gałka: {side}", "en": "stick: {side}"},
    "summary.velocity": {"pl": "celowanie prędkością", "en": "velocity aiming"},
    "summary.gestures": {"pl": "gesty", "en": "gestures"},
    "summary.smoothing": {"pl": "wygładzanie {n}", "en": "smoothing {n}"},
    "program.open": {"pl": "Ustawienia…", "en": "Settings…"},
    "program.title": {"pl": "Ustawienia programu", "en": "Program settings"},
    "close": {"pl": "Zamknij", "en": "Close"},
    "offscreen.section": {"pl": "Strzał poza ekran", "en": "Offscreen shot"},
    "offscreen_hold": {"pl": "przytrzymanie:", "en": "hold:"},
    "offscreen_settle": {"pl": "odczekanie:", "en": "settle:"},
    "turbo": {"pl": "Turbo", "en": "Turbo"},
    "smoothing": {"pl": "Wygładzanie celownika", "en": "Aim smoothing"},
    "smoothing.strength": {"pl": "Siła:", "en": "Strength:"},
    "smoothing.tip": {"pl": "Tłumi drżenie ręki przy trzymaniu celu; przy szybkim ruchu prawie nie opóźnia celownika.",
                      "en": "Damps hand tremor while holding on a target; barely delays fast moves."},
    "reset": {"pl": "Przywróć", "en": "Reset"},
    "reset.tip": {"pl": "Przywróć domyślne: {value}", "en": "Back to the default: {value}"},
    "turbo_hz": {"pl": "Prędkość turbo:", "en": "Turbo rate:"},
    "drv.winusb": {"pl": "Sterownik przycisków: <b>WinUSB</b> — do Windows trafiają tylko zmapowane klawisze. "
                         "Przy „Oddaj pistolet Windows” przyciski nie działają.",
                   "en": "Button driver: <b>WinUSB</b> — only mapped keys reach Windows. "
                         "“Give the light gun back to Windows” does not restore the buttons."},
    "drv.other": {"pl": "Sterownik przycisków: <b>{name}</b> — Windows dostaje też oryginalne klawisze (Spacja, B, C, Q).<br>"
                        "Aby wysyłać tylko zmapowane klawisze, zainstaluj WinUSB programem <b>Zadig</b> (zadig.akeo.ie): "
                        "Options → List All Devices, wybierz urządzenie „<b>HID Interface</b>” z USB ID <b>2E2C 0631 00</b> (pistolet ma kilka pozycji „HID Interface” — liczy się końcówka <b>00</b>), "
                        "docelowy sterownik WinUSB → Replace Driver. Program przełączy się sam.",
                  "en": "Button driver: <b>{name}</b> — Windows also receives the original keys (Space, B, C, Q).<br>"
                        "To send only mapped keys, install WinUSB with <b>Zadig</b> (zadig.akeo.ie): "
                        "Options → List All Devices, pick the device “<b>HID Interface</b>” with USB ID <b>2E2C 0631 00</b> (the light gun has several “HID Interface” entries — the <b>00</b> at the end is what matters), "
                        "target driver WinUSB → Replace Driver. The program switches automatically."},
    "drv.unknown": {"pl": "nieznany", "en": "unknown"},
    "autostart": {"pl": "Uruchamiaj z Windows", "en": "Start with Windows"},
    "start_minimized": {"pl": "Uruchom zminimalizowany", "en": "Start minimized"},
    "start_minimized.tip": {"pl": "Po uruchomieniu program od razu chowa się do zasobnika (tray); okno otworzysz ikoną w zasobniku.",
                            "en": "The program starts hidden in the tray; open the window from the tray icon."},
    "run_as_admin": {"pl": "Uruchamiaj jako administrator", "en": "Run as administrator"},
    "run_as_admin.tip": {"pl": "Potrzebne dla gier uruchomionych jako administrator (np. House of the Dead Remake):\n"
                               "Windows blokuje im ruch myszy i klawisze wysyłane przez programy bez tych uprawnień.\n"
                               "Przy każdym "
                               "uruchomieniu Windows zapyta o zgodę (UAC); przy starcie z Windows program uruchamia się "
                               "przez Harmonogram zadań, bez pytania.",
                         "en": "Needed for games run as administrator (e.g. House of the Dead Remake):\n"
                               "Windows blocks mouse "
                               "moves and keys sent to them by programs without these rights.\nWindows asks for consent (UAC) "
                               "at every start; when starting with Windows the program starts through Task Scheduler, "
                               "without asking."},
    "run_as_admin.restart": {"pl": "Uruchomić program ponownie jako administrator teraz?",
                             "en": "Restart the program as administrator now?"},
    "run_as_admin.declined": {"pl": "Nie uzyskano uprawnień administratora — gry uruchomione jako administrator nie zobaczą "
                                    "pistoletu w trybie myszy i klawiatury.",
                              "en": "Administrator rights were not granted — games run as administrator will not see the "
                                    "light gun's mouse and keys."},
    "run_as_admin.task_failed": {"pl": "Nie udało się zmienić startu z Windows (brak zgody administratora).",
                                 "en": "Could not change starting with Windows (administrator consent not given)."},
    "notifications_off": {"pl": "Wyłącz powiadomienia Windows", "en": "Turn off Windows notifications"},
    "language": {"pl": "Język:", "en": "Language:"},
    "release": {"pl": "Oddaj pistolet Windows", "en": "Give the light gun back to Windows"},
    "take": {"pl": "Przejmij pistolet", "en": "Take over the light gun"},
    "release.short": {"pl": "Oddaj pistolet", "en": "Release light gun"},  # main-window button; the full text is its tooltip
    "take.short": {"pl": "Przejmij pistolet", "en": "Take over light gun"},
    "note.taken": {"pl": "Pistolet przejęty. Jeśli stan to „odłącz i podłącz”, podłącz go ponownie.",
                   "en": "Light gun taken over. If the state says “unplug and replug”, plug it in again."},
    "note.released": {"pl": "Pistolet oddany Windows. Odłącz i podłącz go, aby znów działał jak zwykły dotyk.",
                      "en": "Light gun given back to Windows. Unplug and replug it to use it as a plain touch device."},
    "note.recalibrate_size": {"pl": "Monitor gry ma inne wymiary niż ten z kalibracji — dla najlepszej dokładności skalibruj ponownie.",
                              "en": "The game monitor has a different size than the calibrated one — calibrate again for best accuracy."},
    "serial.missing": {"pl": "Windows nie ma ustawienia „ignoruj numer seryjny” dla tego pistoletu — przy każdym podłączeniu "
                             "dostaje on nowy identyfikator i program nie może go przejąć. Kliknij „Napraw”, potem odłącz i podłącz pistolet.",
                       "en": "Windows lacks the “ignore serial number” setting for this light gun — it gets a new ID on every plug-in, "
                             "so the program cannot take it over. Click “Fix”, then unplug and replug the light gun."},
    "serial.fix": {"pl": "Napraw (wymaga uprawnień administratora)", "en": "Fix (needs administrator rights)"},
    "serial.fixed": {"pl": "Ustawienie dodane — odłącz i podłącz pistolet.", "en": "Setting added — unplug and replug the light gun."},
    "serial.fix_failed": {"pl": "Nie udało się dodać ustawienia (anulowano okno administratora?). Kliknij „Napraw” ponownie.",
                          "en": "Could not add the setting (administrator prompt cancelled?). Click “Fix” again."},
    "no_gun": {"pl": "Nie wykryto pistoletu GAIME. Podłącz go do USB.",
               "en": "No GAIME light gun detected. Plug it into USB."},
    "state": {"pl": "Stan:", "en": "State:"},
    "state.active": {"pl": "aktywny", "en": "active"},
    "state.connecting": {"pl": "łączenie…", "en": "connecting…"},
    "state.needs_replug": {"pl": "odłącz i podłącz pistolet ponownie", "en": "unplug and replug the light gun"},
    "state.disconnected": {"pl": "odłączony", "en": "disconnected"},
    "state.released": {"pl": "oddany Windows (program go nie używa)", "en": "given back to Windows (not used)"},
    "cal.none": {"pl": "Brak kalibracji — pozycja liczona w przybliżeniu. Skalibruj pistolet.",
                 "en": "Not calibrated — position is approximate. Calibrate the light gun."},
    "cal.transferred": {"pl": "Kalibracja przeniesiona z innego monitora — skalibruj na tym monitorze, żeby była dokładna.",
                        "en": "Calibration moved from another monitor — calibrate on this monitor for accuracy."},
    "cal.stale": {"pl": "Monitor zmienił się od kalibracji — skalibruj ponownie.",
                  "en": "The monitor changed since calibration — calibrate again."},
    "cal.ok": {"pl": "Skalibrowany do {device} ({w}x{h}).", "en": "Calibrated to {device} ({w}x{h})."},
    "key.title": {"pl": "Wybierz klawisz", "en": "Choose a key"},
    "key.prompt": {"pl": "Naciśnij klawisz, który ma wysyłać ten przycisk.",
                   "en": "Press the key this button should send."},
    "cancel": {"pl": "Anuluj", "en": "Cancel"},
    # inputs and actions
    "in.TRIGGER": {"pl": "Spust", "en": "Trigger"},
    "in.A": {"pl": "A", "en": "A"},
    "in.B": {"pl": "B", "en": "B"},
    "in.COIN": {"pl": "Moneta", "en": "Coin"},
    "in.PAUSE": {"pl": "Pauza", "en": "Pause"},
    "act.none": {"pl": "Brak", "en": "None"},
    "act.mouse.left": {"pl": "Mysz: lewy", "en": "Mouse: left"},
    "act.mouse.right": {"pl": "Mysz: prawy", "en": "Mouse: right"},
    "act.mouse.middle": {"pl": "Mysz: środkowy", "en": "Mouse: middle"},
    "act.offscreen": {"pl": "Strzał poza ekran", "en": "Offscreen shot"},
    "act.pause": {"pl": "Wstrzymaj / wznów kursor", "en": "Pause / resume cursor"},
    "act.key_choice": {"pl": "Klawisz…", "en": "Key…"},
    "act.key": {"pl": "Klawisz: {name}", "en": "Key: {name}"},
    "key.space": {"pl": "Spacja", "en": "Space"},
    # calibration window
    "cal.target": {"pl": "Wyceluj w środek celu i naciśnij spust ({n}/{total})",
                   "en": "Aim at the centre of the target and pull the trigger ({n}/{total})"},
    "cal.keys": {"pl": "Pistolet: [B] — powtórz poprzedni cel · przytrzymaj [Pauzę] — anuluj      (klawiatura: [Backspace], [Esc])",
                 "en": "Light gun: [B] — redo previous target · hold [Pause] — cancel      (keyboard: [Backspace], [Esc])"},
    "cal.cancelling": {"pl": "Anulowanie… puść Pauzę, aby kontynuować", "en": "Cancelling… release Pause to continue"},
    "cal.rejected": {"pl": "Trzymaj pistolet nieruchomo — spróbuj ponownie", "en": "Hold the light gun still — try again"},
    "cal.repeat": {"pl": "Ten strzał nie pasuje do pozostałych — strzel jeszcze raz w cel {n}",
                   "en": "That shot does not match the others — shoot target {n} again"},
    "cal.error": {"pl": "Kalibracja nieudana ({msg}) — zaczynamy od nowa",
                  "en": "Calibration failed ({msg}) — starting over"},
    "cal.test": {"pl": "Test: strzelaj w szare cele — błąd do 3% szerokości ekranu to wynik dobry",
                 "en": "Test: shoot the grey targets — an error up to 3% of screen width is good"},
    "cal.test_keys": {"pl": "Pistolet: [A] — zapisz · [B] — kalibruj ponownie · przytrzymaj [Pauzę] — anuluj      (klawiatura: [Enter], [R], [Esc])",
                      "en": "Light gun: [A] — save · [B] — calibrate again · hold [Pause] — cancel      (keyboard: [Enter], [R], [Esc])"},
    "paused_user": {"pl": "Kursor wstrzymany — pistolet nie porusza myszą, osiami vJoy ani gałką pada ({hotkey}, aby wznowić).",
                    "en": "Cursor paused — the light gun does not move the mouse, the vJoy axes or the pad stick ({hotkey} to resume)."},
    "hotkey.hint": {"pl": "{hotkey} — wstrzymaj / wznów kursor",
                    "en": "{hotkey} — pause / resume cursor"},
    "pause.pause": {"pl": "Wstrzymaj kursor", "en": "Pause cursor"},
    "pause.resume": {"pl": "Wznów kursor", "en": "Resume cursor"},
    "hotkey.label": {"pl": "Skrót wstrzymania:", "en": "Pause shortcut:"},
    "hotkey.change": {"pl": "Zmień…", "en": "Change…"},
    "hotkey.title": {"pl": "Nowy skrót wstrzymania", "en": "New pause shortcut"},
    "hotkey.prompt": {"pl": "Naciśnij nową kombinację klawiszy.\nMusi zawierać Ctrl, Alt, Shift lub Win.",
                      "en": "Press the new key combination.\nIt must include Ctrl, Alt, Shift or Win."},
    "hotkey.reset": {"pl": "Przywróć domyślny", "en": "Restore default"},
    # tray
    "tray.started": {"pl": "GAIME Lightgun Configurator działa w tle. Ikona celownika jest w zasobniku przy zegarze "
                           "(może być ukryta pod strzałką ^). Dwuklik otwiera ustawienia.",
                     "en": "GAIME Lightgun Configurator is running in the background. The crosshair icon is in the tray "
                           "next to the clock (it may be hidden under the ^ arrow). Double-click opens settings."},
    "tray.pause": {"pl": "Wstrzymaj kursor	{hotkey}", "en": "Pause cursor	{hotkey}"},
    "tray.resume": {"pl": "Wznów kursor	{hotkey}", "en": "Resume cursor	{hotkey}"},
    "hotkey.paused": {"pl": "Kursor wstrzymany ({hotkey}, aby wznowić)", "en": "Cursor paused ({hotkey} to resume)"},
    "hotkey.resumed": {"pl": "Kursor wznowiony", "en": "Cursor resumed"},
    "hotkey.taken": {"pl": "Skrót {hotkey} jest zajęty przez inny program — wybierz inny w ustawieniach.",
                     "en": "{hotkey} is taken by another program — choose another one in settings."},
    "tray.paused": {"pl": "GAIME: kursor wstrzymany", "en": "GAIME: cursor paused"},
    "tray.settings": {"pl": "Ustawienia", "en": "Settings"},
    "tray.about": {"pl": "O programie", "en": "About"},
    "about.title": {"pl": "O programie GAIME Lightgun Configurator", "en": "About GAIME Lightgun Configurator"},
    "about.version": {"pl": "Wersja {version}", "en": "Version {version}"},
    "about.body": {"pl": "Program do kalibracji i mapowania przycisków lightguna GAIME v1 na Windows: działa w tle, "
                         "steruje kursorem w emulatorach i grach, pozwala zmapować przyciski i wstrzymać pistolet skrótem.<br><br>"
                         "Program tylko czyta dane z pistoletu i niczego w nim nie zmienia.<br>"
                         "Projekt niezależny, niezwiązany z producentem pistoletu.",
                   "en": "Calibration and button-mapping tool for the GAIME v1 lightgun on Windows: runs in the background, "
                         "drives the cursor in emulators and games, lets you remap the buttons and pause the light gun with a shortcut.<br><br>"
                         "The program only reads from the light gun and never changes anything on it.<br>"
                         "Independent project, not affiliated with the light gun's manufacturer."},
    "about.donate": {"pl": "Jeśli program Ci się przydaje, możesz wesprzeć jego rozwój:",
                     "en": "If you enjoy the program, consider supporting its development:"},
    "about.close": {"pl": "Zamknij", "en": "Close"},
    "dep.open": {"pl": "Programy i sterowniki…", "en": "Dependencies…"},
    "dep.title": {"pl": "Programy i sterowniki", "en": "Dependencies"},
    "dep.intro": {"pl": "Programy innych autorów, z których korzysta GAIME Lightgun Configurator. Instaluje się je osobno; "
                        "program tylko sprawdza, czy są zainstalowane.",
                  "en": "Programs by other authors that GAIME Lightgun Configurator uses. They are installed separately; "
                        "the program only checks whether they are installed."},
    "dep.download": {"pl": "Pobierz:", "en": "Download:"},
    "dep.required": {"pl": "wymagany", "en": "required"},
    "dep.optional": {"pl": "opcjonalny", "en": "optional"},
    "dep.recommended": {"pl": "zalecany", "en": "recommended"},
    "dep.recheck": {"pl": "Sprawdź ponownie", "en": "Check again"},
    "dep.state.ok": {"pl": "zainstalowany", "en": "installed"},
    "dep.state.missing": {"pl": "nie zainstalowany", "en": "not installed"},
    "dep.state.restart": {"pl": "odinstalowany w trakcie pracy programu — uruchom program ponownie",
                          "en": "uninstalled while the program was running — restart the program"},
    "dep.state.unknown": {"pl": "podłącz pistolet, aby sprawdzić", "en": "connect a light gun to check"},
    "dep.state.partial": {"pl": "nie na każdym pistolecie", "en": "not on every light gun"},
    "dep.vjoy.devices": {"pl": "urządzenia: {devices}", "en": "devices: {devices}"},
    "dep.vjoy.no_devices": {"pl": "brak włączonych urządzeń (włącz je w „Configure vJoy”)",
                            "en": "no device enabled (enable one in “Configure vJoy”)"},
    "dep.hidhide.name": {"pl": "<b>HidHide</b>", "en": "<b>HidHide</b>"},
    "dep.hidhide.what": {"pl": "Ukrywa mysz pistoletu przed Windows i grami, żeby kursorem sterował tylko ten program "
                               "(po kalibracji). Bez niego program się nie uruchomi.",
                         "en": "Hides the light gun's mouse from Windows and games, so only this program (calibrated) "
                               "moves the cursor. The program does not start without it."},
    "dep.vigem.name": {"pl": "<b>ViGEmBus</b>", "en": "<b>ViGEmBus</b>"},
    "dep.vigem.what": {"pl": "Wirtualny pad Xbox — potrzebny, jeśli chcesz zmapować pistolet jako pad (wyjście „Pad Xbox”). "
                              "Umożliwia grę dwóm graczom.",
                       "en": "Virtual Xbox pad — needed if you want to map the light gun as a pad (the “Xbox pad” output). "
                             "Allows two players to play."},
    "dep.vjoy.name": {"pl": "<b>vJoy</b>", "en": "<b>vJoy</b>"},
    "dep.vjoy.what": {"pl": "Wirtualny joystick — potrzebny dla wyjścia vJoy. Umożliwia grę dwóm graczom.",
                      "en": "Virtual joystick — needed for the vJoy output. Allows two players to play."},
    "dep.winusb.name": {"pl": "Sterownik <b>WinUSB</b> (instalowany programem <b>Zadig</b>)",
                        "en": "<b>WinUSB</b> driver (installed with <b>Zadig</b>)"},
    "dep.winusb.what": {"pl": "Sprawia, że do Windows trafiają tylko zmapowane "
                              "przyciski, bez oryginalnych klawiszy pistoletu (Spacja, B, C, Q). "
                              "Jak go zainstalować, opisuje mapowanie przycisków.",
                        "en": "Makes only the mapped buttons reach Windows, without the light gun's original keys "
                              "(Space, B, C, Q). The button mapping explains how to install it."},
    "tray.quit": {"pl": "Wyjście", "en": "Quit"},
    "tray.active": {"pl": "GAIME: aktywny", "en": "GAIME: active"},
    "tray.connecting": {"pl": "GAIME: łączenie…", "en": "GAIME: connecting…"},
    "tray.needs_replug": {"pl": "GAIME: wymaga ponownego podłączenia", "en": "GAIME: needs a replug"},
    "tray.released": {"pl": "GAIME: pistolet oddany Windows", "en": "GAIME: light gun given back to Windows"},
    "tray.disconnected": {"pl": "GAIME: pistolet odłączony", "en": "GAIME: light gun disconnected"},
    "tray.none": {"pl": "GAIME: brak pistoletu", "en": "GAIME: no light gun"},
    # camera tab
    "cam.info": {"pl": "Podgląd kamery pistoletu (tylko odczyt). Bez komend do pistoletu kamera wysyła "
                       "obraz testowy: przesuwające się poziome pasy.",
                 "en": "Light gun camera preview (read-only). Without commands to the light gun the camera sends "
                       "a test pattern: scrolling horizontal bands."},
    "cam.select": {"pl": "Kamera:", "en": "Camera:"},
    "cam.resolution": {"pl": "Rozdzielczość:", "en": "Resolution:"},
    "cam.resolution_item": {"pl": "{w}×{h} · do {fps} kl/s", "en": "{w}×{h} · up to {fps} fps"},
    "cam.port": {"pl": "Port USB {n}", "en": "USB port {n}"},
    "cam.unknown_port": {"pl": "Kamera pistoletu", "en": "Light gun camera"},
    "cam.missing": {"pl": "Nie znaleziono kamery pistoletu (Dashine UVC).",
                    "en": "Light gun camera not found (Dashine UVC)."},
    "cam.stream": {"pl": "Strumień", "en": "Stream"},
    "cam.s.resolution": {"pl": "Rozdzielczość:", "en": "Resolution:"},
    "cam.s.fps": {"pl": "Klatki/s:", "en": "Frames/s:"},
    "cam.s.frames": {"pl": "Odebrane klatki:", "en": "Frames received:"},
    "cam.s.rows": {"pl": "Pierwsze wiersze:", "en": "First rows:"},
    "cam.s.brightness": {"pl": "Jasność (min / śr. / maks.):", "en": "Brightness (min / avg / max):"},
    "cam.s.uniform": {"pl": "Wiersze jednolite:", "en": "Uniform rows:"},
    "cam.device": {"pl": "Informacje o kamerze", "en": "Camera information"},
    "cam.device_note": {"pl": "Z danych Windows i standardowych deskryptorów USB — nic nie jest wysyłane do pistoletu.",
                        "en": "From Windows' records and the standard USB descriptors — nothing is sent to the light gun."},
    "cam.copy": {"pl": "Kopiuj", "en": "Copy"},
    "cam.reread": {"pl": "Odczytaj ponownie", "en": "Read again"},
    "cam.r.usb": {"pl": "Urządzenie USB", "en": "USB device"},
    "cam.r.manufacturer": {"pl": "Producent", "en": "Manufacturer"},
    "cam.r.product": {"pl": "Produkt", "en": "Product"},
    "cam.r.serial": {"pl": "Numer seryjny", "en": "Serial number"},
    "cam.r.device_version": {"pl": "Wersja urządzenia", "en": "Device version"},
    "cam.r.usb_version": {"pl": "Wersja USB", "en": "USB version"},
    "cam.r.speed": {"pl": "Prędkość połączenia", "en": "Link speed"},
    "cam.r.power": {"pl": "Maks. pobór prądu", "en": "Max power"},
    "cam.r.camera": {"pl": "Kamera (UVC)", "en": "Camera (UVC)"},
    "cam.r.interface": {"pl": "Nazwa interfejsu", "en": "Interface name"},
    "cam.r.uvc": {"pl": "Wersja UVC", "en": "UVC version"},
    "cam.r.clock": {"pl": "Zegar urządzenia", "en": "Device clock"},
    "cam.r.sensor": {"pl": "Źródło obrazu", "en": "Image source"},
    "cam.r.camera_controls": {"pl": "Sterowanie kamerą", "en": "Camera controls"},
    "cam.r.image_controls": {"pl": "Regulacja obrazu", "en": "Image controls"},
    "cam.r.extension": {"pl": "Rozszerzenie producenta {n}", "en": "Vendor extension {n}"},
    "cam.r.extension_value": {"pl": "{name} — kontrolki: {n} — {guid}", "en": "{name} — controls: {n} — {guid}"},
    "cam.r.color": {"pl": "Kolorymetria", "en": "Colorimetry"},
    "cam.r.status_endpoint": {"pl": "Punkt końcowy statusu", "en": "Status endpoint"},
    "cam.r.formats": {"pl": "Formaty obrazu", "en": "Video formats"},
    "cam.r.frame_value": {"pl": "{fps} kl/s · maks. {kb} KB na klatkę", "en": "{fps} fps · max {kb} KB per frame"},
    "cam.r.fps_value": {"pl": "{fps} kl/s", "en": "{fps} fps"},
    "cam.r.bandwidth": {"pl": "Przepustowość (ustawienia alternatywne)", "en": "Bandwidth (alternate settings)"},
    "cam.r.alt": {"pl": "Ustawienie {n}", "en": "Setting {n}"},
    "cam.r.windows": {"pl": "Windows", "en": "Windows"},
    "cam.r.win.driver": {"pl": "Sterownik", "en": "Driver"},
    "cam.r.win.driver_provider": {"pl": "Dostawca sterownika", "en": "Driver provider"},
    "cam.r.win.driver_version": {"pl": "Wersja sterownika", "en": "Driver version"},
    "cam.r.win.driver_date": {"pl": "Data sterownika", "en": "Driver date"},
    "cam.r.win.service": {"pl": "Usługa", "en": "Service"},
    "cam.r.win.manufacturer": {"pl": "Producent (wg Windows)", "en": "Manufacturer (per Windows)"},
    "cam.r.win.hardware_ids": {"pl": "Identyfikatory sprzętu", "en": "Hardware IDs"},
    "cam.r.win.instance_id": {"pl": "Identyfikator instancji", "en": "Instance ID"},
    "cam.r.win.location": {"pl": "Lokalizacja", "en": "Location"},
    "cam.r.none": {"pl": "brak", "en": "none"},
    "cam.r.unknown": {"pl": "nieznana", "en": "unknown"},
    "cam.r.unreadable": {"pl": "nie do odczytania (pistolet go nie zwraca)",
                         "en": "unreadable (the light gun does not return it)"},
    "cam.r.error": {"pl": "Błąd odczytu", "en": "Read error"},
    "cam.uniform_yes": {"pl": "tak (obraz testowy)", "en": "yes (test pattern)"},
    "cam.uniform_no": {"pl": "nie", "en": "no"},
    # startup
    "hidhide.missing": {"pl": "Nie znaleziono HidHide — zainstaluj HidHide (github.com/nefarius/HidHide).\n"
                              "Bez niego program nie może przejąć pistoletu.",
                        "en": "HidHide not found — install HidHide (github.com/nefarius/HidHide).\n"
                              "Without it the program cannot take over the light gun."},
}


def set_language(code: str | None) -> None:
    global _current
    _current = code if code in LANGUAGES else FALLBACK


def system_language(langid=None) -> str:
    """Windows' display language if the program has it, else English."""
    try:
        if langid is None:
            if sys.platform != "win32":
                return FALLBACK
            langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        code = locale.windows_locale.get(langid, "")[:2].lower()
    except Exception:  # noqa: BLE001 - never let a locale query stop the program
        return FALLBACK
    return code if code in LANGUAGES else FALLBACK


def languages_sorted() -> list[str]:
    """Language codes in the alphabetical order of their own names (English, Polski, ...)."""
    return sorted(LANGUAGES, key=lambda c: LANGUAGE_NAMES[c].casefold())


def current() -> str:
    return _current


def t(key: str, **kw) -> str:
    text = STRINGS[key][_current]
    return text.format(**kw) if kw else text
