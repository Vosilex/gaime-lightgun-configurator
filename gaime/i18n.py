"""UI translations. Polish is the default; English is the second language."""

LANGUAGES = ("pl", "en")
LANGUAGE_NAMES = {"pl": "Polski", "en": "English"}
_current = "pl"

STRINGS: dict[str, dict[str, str]] = {
    # settings window
    "settings.title": {"pl": "GAIME Lightgun — ustawienia", "en": "GAIME Lightgun — settings"},
    "tab.gun": {"pl": "Pistolet", "en": "Gun"},
    "tab.gun_n": {"pl": "Pistolet {n}", "en": "Gun {n}"},
    "gun.select": {"pl": "Pistolet:", "en": "Gun:"},
    "gun.none": {"pl": "Brak", "en": "None"},
    "gun.port": {"pl": "Port USB {n} — {state}", "en": "USB port {n} — {state}"},
    "gun.output": {"pl": "Wyjście:", "en": "Output:"},
    "gun.output.cursor": {"pl": "Kursor myszy", "en": "Mouse cursor"},
    "cursor.relative": {"pl": "Mysz względna (gry DirectInput, np. ePSXe)",
                        "en": "Relative mouse (DirectInput games, e.g. ePSXe)"},
    "cursor.scale": {"pl": "Czułość:", "en": "Sensitivity:"},
    "gun.output.vjoy_n": {"pl": "vJoy Device {n}", "en": "vJoy Device {n}"},
    "gun.unassigned": {"pl": "Ta zakładka nie ma przypisanego pistoletu — wybierz go z listy powyżej.",
                       "en": "No gun is assigned to this tab — pick one in the list above."},
    "vjoy.ok": {"pl": "gotowy", "en": "ready"},
    "offscreen.vjoy_hint": {"pl": "W emulatorze przypisz ten przycisk do przeładowania (Reload).",
                            "en": "In the emulator, bind this button to Reload."},
    "vjoy.free": {"pl": "wolny (używany, gdy zakładka ma pistolet)", "en": "free (used when this tab has a gun)"},
    "vjoy.not_installed": {"pl": "nie zainstalowany — zainstaluj vJoy (github.com/jshafer817/vJoy)",
                           "en": "not installed — install vJoy (github.com/jshafer817/vJoy)"},
    "vjoy.busy": {"pl": "używany przez inny program", "en": "used by another program"},
    "vjoy.missing": {"pl": "urządzenie {n} nie istnieje — włącz je w „Configure vJoy”",
                     "en": "device {n} does not exist — enable it in “Configure vJoy”"},
    "vjoy.no_axes": {"pl": "urządzenie {n} nie ma osi X/Y lub ma mniej niż 5 przycisków — popraw w „Configure vJoy”",
                     "en": "device {n} lacks X/Y axes or has fewer than 5 buttons — fix it in “Configure vJoy”"},
    "act.joy": {"pl": "Joystick: przycisk {n}", "en": "Joystick: button {n}"},
    "state.unassigned": {"pl": "brak pistoletu", "en": "no gun"},
    "tray.slot_state": {"pl": "P{n}: {state}", "en": "G{n}: {state}"},
    "tab.camera": {"pl": "Kamera", "en": "Camera"},
    "live": {"pl": "Na żywo", "en": "Live"},
    "raw_pos": {"pl": "Surowa pozycja:", "en": "Raw position:"},
    "screen_pos": {"pl": "Na ekranie:", "en": "On screen:"},
    "calibration": {"pl": "Kalibracja", "en": "Calibration"},
    "game_monitor": {"pl": "Monitor gry:", "en": "Game monitor:"},
    "primary": {"pl": "(główny)", "en": "(primary)"},
    "calibrate": {"pl": "Kalibruj", "en": "Calibrate"},
    "mapping.save": {"pl": "Zapisz", "en": "Save"},
    "mapping.cancel": {"pl": "Anuluj", "en": "Cancel"},
    "mapping": {"pl": "Mapowanie przycisków", "en": "Button mapping"},
    "offscreen_hold": {"pl": "Strzał poza ekran — przytrzymanie:", "en": "Offscreen shot — hold:"},
    "offscreen_settle": {"pl": "Strzał poza ekran — odczekanie:", "en": "Offscreen shot — settle:"},
    "turbo": {"pl": "Turbo", "en": "Turbo"},
    "reset": {"pl": "Przywróć", "en": "Reset"},
    "reset.tip": {"pl": "Przywróć domyślne: {value}", "en": "Back to the default: {value}"},
    "turbo_hz": {"pl": "Turbo — prędkość:", "en": "Turbo — rate:"},
    "drv.winusb": {"pl": "Sterownik przycisków: <b>WinUSB</b> — do Windows trafiają tylko zmapowane klawisze. "
                         "Przy „Oddaj pistolet Windows” przyciski nie działają (to zmiana sterownika, nie HidHide).",
                   "en": "Button driver: <b>WinUSB</b> — only mapped keys reach Windows. "
                         "“Give the gun back to Windows” does not restore the buttons (driver change, not HidHide)."},
    "drv.other": {"pl": "Sterownik przycisków: <b>{name}</b> — Windows dostaje też oryginalne klawisze (Spacja, B, C, Q).<br>"
                        "Aby wysyłać tylko zmapowane klawisze, zainstaluj WinUSB programem <b>Zadig</b> (zadig.akeo.ie): "
                        "Options → List All Devices, wybierz urządzenie „<b>HID Interface</b>” z USB ID <b>2E2C 0631 00</b> (pistolet ma kilka pozycji „HID Interface” — liczy się końcówka <b>00</b>), "
                        "docelowy sterownik WinUSB → Replace Driver. Program przełączy się sam.",
                  "en": "Button driver: <b>{name}</b> — Windows also receives the original keys (Space, B, C, Q).<br>"
                        "To send only mapped keys, install WinUSB with <b>Zadig</b> (zadig.akeo.ie): "
                        "Options → List All Devices, pick the device “<b>HID Interface</b>” with USB ID <b>2E2C 0631 00</b> (the gun has several “HID Interface” entries — the <b>00</b> at the end is what matters), "
                        "target driver WinUSB → Replace Driver. The program switches automatically."},
    "drv.unknown": {"pl": "nieznany", "en": "unknown"},
    "autostart": {"pl": "Uruchamiaj z Windows", "en": "Start with Windows"},
    "notifications_off": {"pl": "Wyłącz powiadomienia Windows", "en": "Turn off Windows notifications"},
    "language": {"pl": "Język:", "en": "Language:"},
    "release": {"pl": "Oddaj pistolet Windows", "en": "Give the gun back to Windows"},
    "take": {"pl": "Przejmij pistolet", "en": "Take over the gun"},
    "note.taken": {"pl": "Pistolet przejęty. Jeśli stan to „odłącz i podłącz”, podłącz go ponownie.",
                   "en": "Gun taken over. If the state says “unplug and replug”, plug it in again."},
    "note.released": {"pl": "Pistolet oddany Windows. Odłącz i podłącz go, aby znów działał jak zwykły dotyk.",
                      "en": "Gun given back to Windows. Unplug and replug it to use it as a plain touch device."},
    "note.recalibrate_size": {"pl": "Monitor gry ma inne wymiary niż ten z kalibracji — dla najlepszej dokładności skalibruj ponownie.",
                              "en": "The game monitor has a different size than the calibrated one — calibrate again for best accuracy."},
    "serial.missing": {"pl": "Windows nie ma ustawienia „ignoruj numer seryjny” dla tego pistoletu — przy każdym podłączeniu "
                             "dostaje on nowy identyfikator i program nie może go przejąć. Kliknij „Napraw”, potem odłącz i podłącz pistolet.",
                       "en": "Windows lacks the “ignore serial number” setting for this gun — it gets a new ID on every plug-in, "
                             "so the program cannot take it over. Click “Fix”, then unplug and replug the gun."},
    "serial.fix": {"pl": "Napraw (wymaga uprawnień administratora)", "en": "Fix (needs administrator rights)"},
    "serial.fixed": {"pl": "Ustawienie dodane — odłącz i podłącz pistolet.", "en": "Setting added — unplug and replug the gun."},
    "serial.fix_failed": {"pl": "Nie udało się dodać ustawienia (anulowano okno administratora?). Możesz też uruchomić "
                                "tools\\ignore-serial.ps1 jako administrator.",
                          "en": "Could not add the setting (administrator prompt cancelled?). You can also run "
                                "tools\\ignore-serial.ps1 as administrator."},
    "no_gun": {"pl": "Nie wykryto pistoletu GAIME. Podłącz go do USB.",
               "en": "No GAIME gun detected. Plug it into USB."},
    "state": {"pl": "Stan:", "en": "State:"},
    "state.active": {"pl": "aktywny", "en": "active"},
    "state.connecting": {"pl": "łączenie…", "en": "connecting…"},
    "state.needs_replug": {"pl": "odłącz i podłącz pistolet ponownie", "en": "unplug and replug the gun"},
    "state.disconnected": {"pl": "odłączony", "en": "disconnected"},
    "state.released": {"pl": "oddany Windows (program go nie używa)", "en": "given back to Windows (not used)"},
    "cal.none": {"pl": "Brak kalibracji — pozycja liczona w przybliżeniu. Skalibruj pistolet.",
                 "en": "Not calibrated — position is approximate. Calibrate the gun."},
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
                 "en": "Gun: [B] — redo previous target · hold [Pause] — cancel      (keyboard: [Backspace], [Esc])"},
    "cal.cancelling": {"pl": "Anulowanie… puść Pauzę, aby kontynuować", "en": "Cancelling… release Pause to continue"},
    "cal.rejected": {"pl": "Trzymaj pistolet nieruchomo — spróbuj ponownie", "en": "Hold the gun still — try again"},
    "cal.repeat": {"pl": "Ten strzał nie pasuje do pozostałych — strzel jeszcze raz w cel {n}",
                   "en": "That shot does not match the others — shoot target {n} again"},
    "cal.error": {"pl": "Kalibracja nieudana ({msg}) — zaczynamy od nowa",
                  "en": "Calibration failed ({msg}) — starting over"},
    "cal.test": {"pl": "Test: strzelaj w szare cele — błąd do 3% szerokości ekranu to wynik dobry",
                 "en": "Test: shoot the grey targets — an error up to 3% of screen width is good"},
    "cal.test_keys": {"pl": "Pistolet: [A] — zapisz · [B] — kalibruj ponownie · przytrzymaj [Pauzę] — anuluj      (klawiatura: [Enter], [R], [Esc])",
                      "en": "Gun: [A] — save · [B] — calibrate again · hold [Pause] — cancel      (keyboard: [Enter], [R], [Esc])"},
    "paused_user": {"pl": "Kursor wstrzymany — pistolet nie porusza myszą ani osiami vJoy ({hotkey}, aby wznowić).",
                    "en": "Cursor paused — the gun does not move the mouse or the vJoy axes ({hotkey} to resume)."},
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
    "tray.started": {"pl": "GAIME Lightgun działa w tle. Ikona celownika jest w zasobniku przy zegarze "
                           "(może być ukryta pod strzałką ^). Dwuklik otwiera ustawienia.",
                     "en": "GAIME Lightgun is running in the background. The crosshair icon is in the tray "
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
    "about.title": {"pl": "O programie GAIME Lightgun", "en": "About GAIME Lightgun"},
    "about.version": {"pl": "Wersja {version}", "en": "Version {version}"},
    "about.body": {"pl": "Program do kalibracji i mapowania przycisków lightguna GAIME v1 na Windows: działa w tle, "
                         "steruje kursorem w emulatorach i grach, pozwala zmapować przyciski i wstrzymać pistolet skrótem.<br><br>"
                         "Program tylko czyta dane z pistoletu i niczego w nim nie zmienia.<br>"
                         "Projekt niezależny, niezwiązany z producentem pistoletu.",
                   "en": "Calibration and button-mapping tool for the GAIME v1 lightgun on Windows: runs in the background, "
                         "drives the cursor in emulators and games, lets you remap the buttons and pause the gun with a shortcut.<br><br>"
                         "The program only reads from the gun and never changes anything on it.<br>"
                         "Independent project, not affiliated with the gun's manufacturer."},
    "about.close": {"pl": "Zamknij", "en": "Close"},
    "tray.quit": {"pl": "Wyjście", "en": "Quit"},
    "tray.active": {"pl": "GAIME: aktywny", "en": "GAIME: active"},
    "tray.connecting": {"pl": "GAIME: łączenie…", "en": "GAIME: connecting…"},
    "tray.needs_replug": {"pl": "GAIME: wymaga ponownego podłączenia", "en": "GAIME: needs a replug"},
    "tray.released": {"pl": "GAIME: pistolet oddany Windows", "en": "GAIME: gun given back to Windows"},
    "tray.disconnected": {"pl": "GAIME: pistolet odłączony", "en": "GAIME: gun disconnected"},
    "tray.none": {"pl": "GAIME: brak pistoletu", "en": "GAIME: no gun"},
    # camera tab
    "cam.info": {"pl": "Podgląd kamery pistoletu (tylko odczyt). Bez komend do pistoletu kamera wysyła "
                       "obraz testowy: przesuwające się poziome pasy.",
                 "en": "Gun camera preview (read-only). Without commands to the gun the camera sends "
                       "a test pattern: scrolling horizontal bands."},
    "cam.select": {"pl": "Kamera:", "en": "Camera:"},
    "cam.port": {"pl": "Port USB {n}", "en": "USB port {n}"},
    "cam.unknown_port": {"pl": "Kamera pistoletu", "en": "Gun camera"},
    "cam.missing": {"pl": "Nie znaleziono kamery pistoletu (Dashine UVC).",
                    "en": "Gun camera not found (Dashine UVC)."},
    "cam.stream": {"pl": "Strumień", "en": "Stream"},
    "cam.s.resolution": {"pl": "Rozdzielczość:", "en": "Resolution:"},
    "cam.s.fps": {"pl": "Klatki/s:", "en": "Frames/s:"},
    "cam.s.frames": {"pl": "Odebrane klatki:", "en": "Frames received:"},
    "cam.s.rows": {"pl": "Pierwsze wiersze:", "en": "First rows:"},
    "cam.s.brightness": {"pl": "Jasność (min / śr. / maks.):", "en": "Brightness (min / avg / max):"},
    "cam.s.uniform": {"pl": "Wiersze jednolite:", "en": "Uniform rows:"},
    "cam.device": {"pl": "Informacje o kamerze", "en": "Camera information"},
    "cam.device_note": {"pl": "Z danych Windows i standardowych deskryptorów USB — nic nie jest wysyłane do pistoletu.",
                        "en": "From Windows' records and the standard USB descriptors — nothing is sent to the gun."},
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
                         "en": "unreadable (the gun does not return it)"},
    "cam.r.error": {"pl": "Błąd odczytu", "en": "Read error"},
    "cam.uniform_yes": {"pl": "tak (obraz testowy)", "en": "yes (test pattern)"},
    "cam.uniform_no": {"pl": "nie", "en": "no"},
    # startup
    "hidhide.missing": {"pl": "Nie znaleziono HidHide — zainstaluj HidHide (github.com/nefarius/HidHide).\n"
                              "Bez niego program nie może przejąć pistoletu.",
                        "en": "HidHide not found — install HidHide (github.com/nefarius/HidHide).\n"
                              "Without it the program cannot take over the gun."},
}


def set_language(code: str) -> None:
    global _current
    _current = code if code in LANGUAGES else "pl"


def current() -> str:
    return _current


def t(key: str, **kw) -> str:
    text = STRINGS[key][_current]
    return text.format(**kw) if kw else text
