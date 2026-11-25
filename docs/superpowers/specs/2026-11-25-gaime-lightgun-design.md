# GAIME Lightgun — program kalibracji i mapowania (projekt)

Data: 2026-11-25 · Status: do akceptacji

## 1. Po co

Właściciel ma lightgun „GAIME v1” (producent w USB: Tassei Denki Co.,Ltd, VID `2E2C` / PID `0631`), sprzedawany do gier w stylu Time Crisis. Działa jak Sinden: kamera z przodu widzi ekran, pistolet sam liczy, gdzie celuje. Producent nie daje oprogramowania na Windows. Na PC pistolet przesuwa kursor, ale bez kalibracji i bez kontroli.

Cel: program na Windows, działający w tle, który pozwala grać tym pistoletem w emulatorach na PC. Ma kalibrować celowanie do monitora, mapować przyciski i obsługiwać więcej niż jeden pistolet naraz. Wzorem jest oprogramowanie Sinden.

## 2. Cele, nie-cele, anty-cele

**Zakres v1 (ustalone z właścicielem):** **jeden pistolet, tryb kursora.** Właściciel nie wybrał jeszcze emulatorów, a kursor działa wszędzie. Kilka pistoletów i tryb vJoy to **v2**. Architektura v1 ma ich nie blokować: profile per port, osobny wątek dla każdego pistoletu i wymienny moduł wyjścia zostają, ale UI i testy v1 obejmują jeden pistolet i jedno wyjście. Opisy vJoy i wielu graczy poniżej (pkt 6.2, 6.6, 6.7) dotyczą v2.

**Cele (v1)**
- Kalibracja pistoletu do wybranego monitora, liczona na komputerze w programie działającym w tle.
- Mapowanie przycisków.
- Wyjście: **kursor systemowy** (ruch, spust → LPM, strzał poza ekran).
- Program w zasobniku systemowym (tray) z oknem ustawień.

**Cele (v2)**
- Kilka pistoletów naraz, każdy z własną kalibracją, mapowaniem i numerem gracza.
- Tryb **wirtualnego joysticka vJoy**, osobne urządzenie dla każdego gracza.

**Nie-cele (v1)**
- Podgląd prawdziwego obrazu z kamery. Domyślnie kamera wysyła obraz testowy (pkt 4), a włączenie prawdziwego obrazu wymagałoby komend do pistoletu (anty-cel). W v1 będzie co najwyżej podgląd diagnostyczny tylko do odczytu.
- Wibracje (wymagałyby komend przez kanał producenta).
- Własny sterownik jądra, np. osobna wirtualna mysz dla każdego gracza.
- Blokowanie oryginalnych klawiszy pistoletu w Windows (pkt 4).

**Anty-cele — porażka, nawet jeśli wszystko działa**
- **Jakakolwiek zmiana w samym pistolecie:** zapis konfiguracji, firmware, wysyłanie czegokolwiek na kanał producenta (interfejs 2). Pistolet ma dalej działać Plug and Play we własnym systemie gier producenta. Program **tylko czyta** z pistoletu.
- Pozostawienie komputera z pistoletem „martwym” bez łatwego wyjścia. Musi istnieć przełącznik „oddaj pistolet Windows” (wyłącza ukrywanie).
- Utrudnianie używania zwykłej myszy i klawiatury.

## 3. Ograniczenia i środowisko

- Windows 11 Pro x64.
- **HidHide** (Nefarius) jest zainstalowany. CLI: `C:\Program Files\Nefarius Software Solutions\HidHide\x64\HidHideCLI.exe`. Działa bez uprawnień administratora.
- W rejestrze ustawiono `HKLM\SYSTEM\CurrentControlSet\Control\UsbFlags\IgnoreHWSerNum2E2C0631 = 01` (skrypt `spike/ignore-serial.ps1`). Bez tego pistolet przy każdym podłączeniu podaje nowy numer seryjny, a identyfikatory urządzeń w Windows się zmieniają.
- **vJoy** nie jest jeszcze zainstalowany. Potrzebny tylko dla trybu joysticka (używamy podpisanej wersji 2.1.9.x z forka jshafer817). ViGEm Bus jest zainstalowany, ale nieużywany.
- Python 3.13 jest na komputerze, .NET SDK nie ma.

## 4. Fakty o urządzeniu (zweryfikowane testem `spike/`)

Pistolet to jedno złożone urządzenie USB z czterema interfejsami:

| Interfejs | Typ | Zachowanie |
|---|---|---|
| MI_00 | klawiatura HID (boot) | 4 przyciski: **A = Spacja (VK 0x20), B = `B` (0x42), Moneta = `C` (0x43), Pauza = `Q` (0x51)** |
| MI_01 | ekran dotykowy HID (usage page 0x0D, usage 0x04) | raport ID 1, 6 bajtów: `01 FF XL XH YL YH`. Bit 0 bajtu 1 = **spust**, bit 1 = in-range. X/Y little-endian, zakres logiczny 0–10000, w praktyce przycięty do ok. 100–9900. **ok. 200 raportów/s**, gdy pistolet widzi ekran. Flaga in-range nigdy nie spadła do 0. |
| MI_02 | HID producenta (page 0xFF00) | raporty 64 B w obie strony, bez ID. Sam z siebie nic nie wysyła. **Nie wolno nic na niego pisać.** |
| MI_03 | kamera UVC „Dashine UVC” | YUY2 320x240 / 640x360 / 1280x720 / 1920x1080. Domyślnie obraz testowy: każdy bajt wiersza ma tę samą wartość, rośnie o 1 na wiersz i przesuwa się co klatkę, 30 kl./s. |

Ustalenia z testu z HidHide:
- Po ukryciu MI_01 w HidHide i ponownym podłączeniu **kursor przestaje chodzić za pistoletem**, a proces z białej listy otwiera MI_01 przez hidapi i czyta raporty z pełną szybkością.
- **MI_00 (klawiatura) ukryć się nie da.** Systemowy sterownik klawiatury i tak go trzyma, a klawisze dalej trafiają do Windows. Raw Input pozwala jednak odróżnić klawisze pistoletu od zwykłej klawiatury (po uchwycie i nazwie urządzenia, zawierającej `VID_2E2C&PID_0631`), także przy kilku pistoletach.
- Ukrycie działa dopiero po ponownym podłączeniu. Urządzenie otwarte już przez Windows pozostaje otwarte.
- Ścieżki urządzeń (instance ID) są teraz stałe **dla danego portu USB**, np. rodzic `USB\VID_2E2C&PID_0631\5&376ABA2D&0&3`. Inny port daje inne ID.

## 5. Rozważone podejścia

| | Podejście | Wady i zalety | Decyzja |
|---|---|---|---|
| A | **HidHide ukrywa celowanie przed Windows, program czyta je sam, kalibruje i oddaje jako kursor albo vJoy** | Pełna kontrola, dobra kalibracja, kilka pistoletów. Wymaga HidHide, a bez programu pistolet nie steruje kursorem. | **Wybrane przez właściciela** |
| B | Wbudowana kalibracja dotyku w Windows | Najprostsze, ale tylko liniowe, przypięte do monitora, bez mapowania i bez kilku graczy. | odrzucone |
| C | Własne śledzenie z kamery (jak Sinden, z ramką na ekranie) | Dużo pracy. Kamera i tak daje tylko obraz testowy, chyba że wyślemy komendy (anty-cel). | odrzucone |

Wyjście dla kilku graczy: właściciel wybrał **oba tryby** (kursor + vJoy). Osobne wirtualne myszy wymagałyby podpisanego sterownika jądra, co odrzucono jako zbyt kosztowne na v1.

## 6. Projekt

### 6.1 Technologia (decyzja projektanta)
- Python 3.13 i **PySide6** (okno ustawień, tray, pełnoekranowa kalibracja).
- **hidapi** do odczytu MI_01. Raw Input przez ctypes do klawiszy pistoletu, jak w `spike/diag.py`.
- **pyvjoy** (albo bezpośrednio `vJoyInterface.dll` przez ctypes) dla trybu joysticka.
- SendInput (ctypes) dla trybu kursora.
- OpenCV tylko do opcjonalnego podglądu diagnostycznego kamery.
- Dystrybucja: PyInstaller, jeden folder z `.exe`.
- Powód: test już działa w Pythonie, wszystkie potrzebne biblioteki istnieją, a SDK .NET nie ma na komputerze.

### 6.2 Rozpoznawanie pistoletów i graczy
- Pistolet identyfikujemy po **porcie USB**, czyli po ścieżce rodzica urządzenia USB. Każdy znany port ma profil (nazwa, numer gracza, tryb wyjścia, kalibracja, mapowanie).
- Nowy port pokazuje się w UI jako „nowy pistolet”. Użytkownik przypisuje mu gracza.
- Pistolety podłączane i odłączane w trakcie są wykrywane same (odpytywanie co ok. 1 s albo powiadomienia o zmianie urządzeń).

### 6.3 Zarządzanie HidHide
- Przy starcie program rejestruje swój `.exe` na białej liście HidHide (`--app-reg`) i włącza ukrywanie (`--cloak-on`).
- Dla każdego wykrytego pistoletu dodaje jego MI_01 (dotyk) do listy ukrytych (`--dev-hide`), jeśli jeszcze go tam nie ma.
- Jeśli MI_01 jest na liście, ale programowi nie udaje się go otworzyć (Windows trzyma go od podłączenia), UI pokazuje przy pistolecie komunikat: „Odłącz i podłącz pistolet ponownie”. Ten krok trzeba zrobić raz na port.
- Przełącznik „Oddaj pistolety Windows”: zdejmuje z listy ukryte pistolety (`--dev-unhide`), żeby po ponownym podłączeniu znowu działały jak zwykły dotyk. Wyjście z programu tego **nie** robi automatycznie (żeby nie kazać podłączać na nowo przy każdym uruchomieniu), ale UI jasno mówi, jak oddać pistolety.
- Program nie zmienia innych wpisów HidHide i nie wyłącza ukrywania globalnie, bo inne programy mogą z niego korzystać.

### 6.4 Odczyt
- Osobny wątek dla każdego pistoletu czyta MI_01 (hidapi, blokujący odczyt z timeoutem) i dekoduje spust oraz surowe X/Y.
- Jeden wspólny ukryty odbiornik Raw Input (klawiatura, `RIDEV_INPUTSINK`) przypisuje naciśnięcia klawiszy do pistoletu po nazwie urządzenia. Nazwa urządzenia klawiatury i dotyku dzieli ścieżkę rodzica USB, więc da się je dopasować do tego samego profilu.
- Opóźnienie: każdy raport jest przetwarzany i wysyłany od razu, bez kolejkowania i bez celowego wygładzania. Wygładzanie to opcja, domyślnie wyłączona.

### 6.5 Kalibracja
- Uruchamiana z UI dla wybranego pistoletu. Użytkownik wybiera monitor, na którym gra emulator.
- Pełnoekranowe okno na tym monitorze pokazuje kolejno **9 celów** (siatka 3x3 przy 10% / 50% / 90% szerokości i wysokości). Gracz strzela w każdy. Zapisujemy uśrednione surowe X/Y z krótkiego okna po naciśnięciu spustu (np. mediana z 50–100 ms). Ostatni punkt można powtórzyć klawiszem/przyciskiem B.
- Model: **homografia** (przekształcenie perspektywiczne) dopasowana metodą najmniejszych kwadratów do 9 par „surowe → piksele monitora”. Dodatkowo opcjonalna korekta resztkowa (interpolacja dwuliniowa błędów w siatce 3x3), żeby wyrównać nieliniowość obiektywu. Projektant implementacji może zacząć od samej homografii, jeśli korekta okaże się zbędna.
- Po kalibracji **tryb testu**: krzyżyk tam, gdzie program liczy trafienie, i ślad strzałów. Gracz akceptuje albo powtarza.
- Wynik zapisywany w profilu portu razem z identyfikatorem i geometrią monitora. Jeśli geometria monitora się zmieni, UI ostrzega, że kalibracja może być nieaktualna.
- Pozycje poza zakresem kalibracji są przycinane do krawędzi monitora.

### 6.6 Wyjście
**Tryb kursora** (najwyżej jeden pistolet naraz. UI nie pozwala włączyć go dwóm):
- Ruch: `SendInput` z `MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK | MOUSEEVENTF_MOVE`, współrzędne przeliczone na cały wirtualny pulpit.
- Spust: lewy przycisk myszy (wciśnięty i puszczony razem ze spustem).
- Przyciski pistoletu w tym trybie mogą dodatkowo wysyłać dowolną akcję z mapowania (pkt 6.7). Oryginalne klawisze (Spacja/B/C/Q) **i tak trafiają do Windows**, czego nie da się zablokować w v1.

**Tryb vJoy** (osobne urządzenie vJoy 1..N dla każdego gracza):
- Osie X/Y = skalibrowana pozycja na monitorze, przeskalowana do pełnego zakresu osi vJoy (monitor gry = cały zakres).
- Spust = przycisk 1, A/B/Moneta/Pauza = przyciski 2–5 (domyślnie, do zmiany w mapowaniu).
- Klawisze pistoletu nie są w tym trybie przekazywane jako klawisze. Oryginalne naciśnięcia i tak docierają do Windows, więc UI podpowiada, żeby w emulatorze nie przypisywać Spacji/B/C/Q.
- Gdy vJoy nie jest zainstalowany albo brakuje urządzeń vJoy, tryb jest niedostępny, a UI to wyjaśnia (ile urządzeń skonfigurować w „Configure vJoy”).

### 6.7 Mapowanie przycisków
- Dla każdego pistoletu i każdego z 5 wejść (spust, A, B, Moneta, Pauza) do wyboru akcja: przycisk myszy, klawisz klawiatury, przycisk vJoy, **strzał poza ekran** albo brak.
- **Strzał poza ekran** (decyzja projektanta): pistolet nigdy nie zgłasza „poza ekranem”, a w grach typu Time Crisis przeładowanie zwykle wymaga strzału poza ekran. Wybrany przycisk wysyła strzał w pozycji poza obszarem gry. W trybie kursora to kursor na krawędzi i klik, z powrotem pozycji. W trybie vJoy to osie na minimum i przycisk spustu.
- Domyślne mapowania: kursor = spust → LPM, pozostałe → brak dodatkowej akcji. vJoy = jak w 6.6.

### 6.8 UI
- Ikona w zasobniku: stan (ile pistoletów aktywnych), szybkie „Kalibruj gracza N”, „Oddaj pistolety Windows”, „Wyjście”.
- Okno ustawień: lista pistoletów (port, nazwa, gracz, tryb, stan: aktywny / wymaga ponownego podłączenia / odłączony), na żywo surowa i skalibrowana pozycja oraz stan przycisków, edytor mapowania, przycisk kalibracji.
- Opcja „Uruchamiaj z Windows”.
- Zakładka **Kamera (diagnostyka)**: podgląd surowego strumienia MI_03 tylko do odczytu, w skali szarości, jak w `spike/diag.py`. Niski priorytet. Zostaje, bo nic nie wysyła do pistoletu.

### 6.9 Konfiguracja
- JSON w `%APPDATA%\GaimeLightgun\config.json`: profile per port, globalne ustawienia (start z Windows, wygładzanie).

### 6.10 Doprecyzowania po recenzji (decyzje projektanta, do sprawdzenia przez właściciela)
- **Monitory:** dwa monitory 1920x1080 obok siebie, oba 96 DPI (sprawdzone). We wszystkich testach właściciel celował w pierwszy (główny), a drugi może być wyłączony podczas pomiarów. Proces ma być DPI-aware (per-monitor v2), a obliczenia robione na współrzędnych fizycznych.
- **Zakres danych:** w teście X/Y zawsze mieściły się w 99–9900, więc cele na 10%/90% są osiągalne. Nie wiadomo, czy zakres odpowiada całemu ekranowi, czy zmienia się z odległością albo przechyleniem pistoletu. **Pierwsze zadanie implementacji to pomiar** (cele w rogach i krawędziach z 2 odległości, celowanie obok ekranu). Wynik może zmienić model kalibracji.
- **Próbkowanie przy kalibracji:** przy szybkich strzałach w teście pozycja w ciągu 100 ms po naciśnięciu spustu potrafiła się przesunąć o 5–40% zakresu (ruch ręki albo szarpnięcie przy spuście, z samych danych nie da się tego rozróżnić). Kalibracja bierze więc medianę próbek z **ok. 100 ms przed** naciśnięciem i przyjmuje punkt tylko, gdy w tym oknie rozrzut jest mały. W przeciwnym razie prosi o powtórzenie. Pomiar z pierwszego zadania sprawdzi też, czy samo naciśnięcie spustu przesuwa pozycję.
- **Kliknięcia z ukrytego dotyku:** po ukryciu MI_01 Windows nie dostaje z niego żadnych zdarzeń, więc i kliknięć. Do potwierdzenia w pierwszym zadaniu (test w Notatniku i Paincie). Jeśli kliknięcia jednak przechodzą, to blokuje projekt.
- **Dopasowanie klawiatury do pistoletu:** nazwa urządzenia Raw Input → instance ID → `CM_Get_Parent` (cfgmgr32) aż do węzła `USB\VID_2E2C&PID_0631\...` (urządzenie złożone). To samo dla MI_01 z hidapi. Wspólny rodzic oznacza ten sam pistolet.
- **Profil a port:** profil należy do portu (także przez hub, bo ścieżka obejmuje hub). Po przełożeniu pistoletu do innego portu UI pozwala przypisać mu istniejący profil zamiast kalibrować od nowa.
- **Strzał poza ekran, czasy:** na czas strzału (domyślnie 50 ms przytrzymania, potem 30 ms) raporty pozycji z tego pistoletu są pomijane, po czym pozycja wraca do bieżącej. Czasy można zmienić w ustawieniach.
- **HidHide:** `--dev-hide` przyjmuje instance ID urządzenia HID (sprawdzone). Brak HidHide albo zatrzymana usługa oznacza czytelny błąd w UI, a program działa dalej bez trybów wyjścia. Biała lista zależy od ścieżki `.exe`, więc program przy każdym starcie rejestruje swoją bieżącą ścieżkę. W trybie deweloperskim na białej liście jest `python.exe` z venv i `C:\Python313\python.exe`. Dla prywatnego komputera to akceptowalne.
- **Kryteria odbioru v1:**
  - błąd po kalibracji ≤ 3% szerokości ekranu (cel 1–3%, zmienione przez właściciela 2026-11-25 po pomiarach) w 9 punktach kalibracji i w 4 punktach kontrolnych pomiędzy nimi;
  - przetwarzanie od raportu do SendInput/vJoy < 5 ms;
  - w trybie kursora gra w dowolnej aplikacji (Paint, przeglądarkowa strzelanka) trafia tam, gdzie celuje pistolet, a spust klika;
  - (v2) dwa pistolety naraz w trybie vJoy widoczne w MAME jako osobni gracze.
- **Dystrybucja:** v1 uruchamiana skrótem do skryptu z venv. Paczka PyInstaller na końcu, bez OpenCV, jeśli zakładka kamery nie będzie potrzebna.
- **Autostart:** klucz `HKCU\...\Run`, bez uprawnień administratora.

## 7. Co zostawiono implementującemu
- Struktura modułów, nazwy, zarządzanie wątkami.
- Szczegóły UI (układ, styl) w ramach pkt 6.8.
- Czy korekta resztkowa w kalibracji jest potrzebna (decyzja po testach z prawdziwym ekranem).
- Mechanizm wykrywania podłączeń (odpytywanie albo powiadomienia).
- Czy pozycja „poza ekranem” w trybie kursora to krawędź pulpitu czy monitora gry.

## 8. Ryzyka i otwarte sprawy
- **Dokładność celowania pistoletu.** Nie wiemy, czy błąd jest liniowy. Stąd homografia plus opcjonalna korekta resztkowa.
- **Emulatory i vJoy.** MAME obsługuje celowanie z osi joysticka. Inne emulatory (np. RetroArch) mogą wymagać myszy, wtedy dostępny jest tylko jeden gracz w trybie kursora. Do sprawdzenia per emulator.
- **Brak flagi „poza ekranem”.** Gdy pistolet celuje obok ekranu, prawdopodobnie zgłasza ostatnią albo przyciętą pozycję. Strzał poza ekran działa wyłącznie przez mapowany przycisk.
- **Prawdziwy obraz z kamery.** Wymagałby rozpracowania kanału producenta i wysyłania komend. To dopiero za zgodą właściciela, w osobnym projekcie.
