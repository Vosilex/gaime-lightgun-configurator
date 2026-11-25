# Przyciski pistoletu przez WinUSB (krótki projekt)

Data: 2026-11-25 · Status: zaakceptowany przez właściciela (w rozmowie)

## Po co
Przyciski pistoletu (A, B, Moneta, Pauza) idą przez jego interfejs klawiatury (MI_00). Windows obsługuje go sterownikiem HidUsb, więc oryginalne klawisze (Spacja, B, C, Q) zawsze docierają do systemu obok zmapowanych akcji. Właściciel chce, żeby docierały **tylko zmapowane**.

## Decyzje właściciela
- Bez pola wyboru. Program **sam rozpoznaje** sterownik interfejsu przycisków.
- W oknie ustawień widać, jaki sterownik jest teraz przypisany. Jeśli to nie WinUSB, pokazuje się informacja, jak zainstalować WinUSB przez Zadig.

## Podejścia (rozważone wcześniej w rozmowie)
- **A. WinUSB na MI_00 (Zadig) + odczyt przez libusb — wybrane.** Dotyczy tylko pistoletu i tylko tego komputera, da się cofnąć w Menedżerze urządzeń.
- B. Sterownik Interception (filtr wszystkich klawiatur): odrzucone, bo dotyka całego systemu i wymaga restartu.
- C. Hak klawiatury bez sterownika: odrzucone, bo nie wie, z której klawiatury przyszedł klawisz.

## Projekt
- **Rozpoznanie sterownika.** Dla portu pistoletu znajdujemy węzeł interfejsu `USB\VID_2E2C&PID_0631&MI_00\...` i odczytujemy jego usługę (`CM_DRP_SERVICE`): `HidUsb`, `WinUSB` albo inną. Odpytujemy co sekundę razem z wykrywaniem pistoletów.
- **Odczyt przy WinUSB.** libusb (pakiet `libusb1`, z dołączonym `libusb-1.0.dll`). Kroki: otwarcie urządzenia, zajęcie interfejsu 0, odczyt przerwań z punktu końcowego 0x81 (8-bajtowy raport klawiatury: modyfikatory, zarezerwowany bajt, 6 kodów). **Nic nie jest wysyłane do pistoletu**: bez SET_CONFIGURATION, bez SET_REPORT i bez zapisu do EP 0x01.
- **Kody HID → przyciski:** Spacja `0x2C` → A, B `0x05` → B, C `0x06` → COIN, Q `0x14` → PAUSE. Różnica względem poprzedniego raportu daje zdarzenia naciśnięcia i puszczenia, które trafiają do `Engine.on_key` jak dotychczas.
- **Bez przełączania trybów.** Podsłuch Raw Input działa zawsze; przy WinUSB po prostu nic z pistoletu nie dostaje. Czytnik WinUSB działa tylko wtedy, gdy sterownik to WinUSB.
- **UI.** W grupie mapowania:
  - „Sterownik przycisków: HidUsb — Windows dostaje też oryginalne klawisze (Spacja, B, C, Q).” plus podpowiedź: „Aby wysyłać tylko zmapowane klawisze, zainstaluj WinUSB w Zadig dla urządzenia z USB ID 2E2C 0631 00 (Options → List All Devices).”
  - „Sterownik przycisków: WinUSB — wysyłane są tylko zmapowane klawisze.”
  - Przy WinUSB „Oddaj pistolet Windows” nie przywraca przycisków. Mówi o tym notka.

## Nie-cele
- Instalowanie sterownika z poziomu programu (robi to właściciel w Zadig).
- Rezygnacja z HidHide dla celowania.

## Zostawione implementującemu
- Mapowanie urządzenia libusb na port: numer portu (`port_numbers[-1]`) porównany z `CM_DRP_ADDRESS` węzła złożonego. W v1 jest jeden pistolet.
- Ponowne próby otwarcia po błędzie, jak w czytniku celowania.
