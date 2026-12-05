# Kobo-Dashboard: Kalender und Trello auf dem E-Reader

Ein alter **Kobo Forma** (8″, 1440 × 1920) zeigt den Tages- und Wochenplan aus
**Google Calendar** und **Trello** (dazu optional das Wetter). Ein **Raspberry Pi**
im Heimnetz holt die Daten und rechnet daraus ein Graustufenbild. Der Kobo wacht
alle 15 Minuten auf, lädt das Bild per WLAN und schläft wieder. Der Akku hält so
mehrere Tage bis Wochen.

| Tagesansicht | Wochenansicht | Woche quer |
|---|---|---|
| ![Tagesansicht](docs/img/today-hochkant.png) | ![Wochenansicht](docs/img/week-hochkant.png) | ![Woche quer](docs/img/week-quer.png) |

*(Beispieldaten. Der laufende Termin ist schwarz hinterlegt, vergangene werden
klein und grau. ◆ = Trello-Fälligkeit.)*

---

## So hängt alles zusammen

```mermaid
flowchart LR
    subgraph Internet
        GC["Google Calendar<br/>(geheime iCal-Adresse)"]
        TR["Trello<br/>(API oder Kalender-Feed)"]
        WX["Open-Meteo<br/>(Wetter, ohne Key)"]
        MORE["später weitere Quellen<br/>(z. B. Outlook, Aufgaben, Zitate)"]
    end

    subgraph Heimnetz
        subgraph PI["Raspberry Pi 3 B+ (oder Zero 2 W / Mini-PC)"]
            FETCH["Datenabruf<br/>alle 10 Min., mit Zwischenspeicher"]
            RENDER["Renderer<br/>Tag / Woche → PNG 1440×1920"]
            API["TRMNL-kompatible API<br/>/api/display · /api/log"]
            WEB["Vorschau im Browser<br/>http://pi:8080/"]
            FETCH --> RENDER --> API
            RENDER --> WEB
        end
        KOBO["Kobo Forma<br/>TRMNL-Kobo-Client über NickelMenu"]
        PC["Handy / PC"]
    end

    GC -- ICS --> FETCH
    TR -- REST / ICS --> FETCH
    WX -- JSON --> FETCH
    MORE -.-> FETCH
    KOBO -- "1. alle 15 Min.: Bild bitte (+ Akkustand)" --> API
    API -- "2. Bild-URL + Schlafdauer" --> KOBO
    KOBO -- "3. PNG laden, anzeigen, schlafen" --> API
    PC --> WEB
```

**Die Idee dahinter:** Auf dem Kobo läuft der fertige, quelloffene
[TRMNL-Kobo-Client](https://github.com/usetrmnl/trmnl-kobo). Er fragt einen
„TRMNL-Server“ nach einem Bild. Dieser Server ist hier der Pi. Auf dem Kobo muss
also nichts programmiert werden, und es braucht keinen Jailbreak.

### Warum ein eigener kleiner Server und nicht Larapaper?

[Larapaper](https://github.com/usetrmnl/larapaper) (der bekannteste selbst
gehostete TRMNL-Server) rendert Bildschirme mit einem unsichtbaren Chrome-Browser
und bringt PHP, Datenbank und Docker mit. Das ist auf einem Pi mit 1 GB RAM zäh,
und Trello sowie Google Calendar müsste man sich dort trotzdem als
Plugin zusammenbauen. Dieser Server ist reines Python mit Pillow, braucht etwa
60 MB RAM, kann Google Calendar und Trello direkt und spricht dieselbe API. Wer
später doch zu Larapaper wechseln will, ändert auf dem Kobo nur die Server-Adresse.

---

## Was du brauchst

| Teil | Hinweis |
|---|---|
| Kobo Forma (oder anderer Kobo) | gebraucht, mit Ladekabel |
| Raspberry Pi 3 Model B+ | Pi Zero 2 W, Pi 4/5 oder ein x86-Mini-PC (z. B. Futro S740 mit Debian) gehen genauso |
| microSD-Karte ab 8 GB + Netzteil für den Pi | |
| PC oder Mac | einmalig zum Einrichten |
| Google-Konto, Trello-Konto | |

---

## Teil 1: Raspberry Pi einrichten (ohne Bildschirm)

### 1.1 SD-Karte vorbereiten
1. [Raspberry Pi Imager](https://www.raspberrypi.com/software/) auf dem PC installieren und starten.
2. **Gerät:** Raspberry Pi 3 (bzw. Zero 2 W). **Betriebssystem:** *Raspberry Pi OS (other)* → **Raspberry Pi OS Lite (64-bit)**. **Speicher:** die SD-Karte.
3. Bei der Frage nach den Einstellungen auf **Einstellungen bearbeiten**:
   - Hostname: `dashboard`
   - Benutzername und Passwort festlegen (z. B. `armin`)
   - WLAN-Name und -Passwort, WLAN-Land `DE`
   - Zeitzone `Europe/Berlin`, Tastatur `de`
   - Reiter **Dienste:** *SSH aktivieren* (mit Passwort)
4. Schreiben, Karte in den Pi stecken, Strom anschließen. Nach 2–3 Minuten ist er im WLAN.

### 1.2 Feste IP-Adresse geben
Der Kobo braucht eine Adresse, die sich nicht ändert. Am einfachsten im Router:
bei der FRITZ!Box unter *Heimnetz → Netzwerk → dashboard → Bearbeiten →
„Diesem Netzwerkgerät immer die gleiche IPv4-Adresse zuweisen“*. Notiere die IP,
im Folgenden `192.168.178.50`.

### 1.3 Per SSH verbinden und installieren
Auf dem PC ein Terminal öffnen (Windows: *PowerShell*):

```sh
ssh armin@dashboard.local        # oder: ssh armin@192.168.178.50
```

Dann auf dem Pi:

```sh
sudo apt update && sudo apt install -y git
git clone https://github.com/armingeng/dashboard.git
cd dashboard
sudo ./deploy/install.sh
```

Das Skript installiert alles nach `/opt/kobodash`, legt die Konfiguration in
`/etc/kobodash/` an und startet den Dienst. **Am Ende zeigt es den Geräte-Token
an. Den brauchst du für den Kobo.**

Jetzt im Browser `http://192.168.178.50:8080/` öffnen. Du siehst die Vorschau
(noch ohne Daten).

> **Nur ausprobieren, ohne Zugangsdaten?** `cd ~/dashboard && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python -m kobodash serve --demo` startet den Server mit Beispieldaten.

### 1.4 Google Calendar verbinden
1. [calendar.google.com](https://calendar.google.com) am PC öffnen → Zahnrad → **Einstellungen**.
2. Links unter *Einstellungen für meine Kalender* den Kalender anklicken → **Kalender integrieren**.
3. **Geheime Adresse im iCal-Format** kopieren (endet auf `basic.ics`).
   Diese Adresse ist wie ein Passwort: nicht weitergeben, nicht ins Repo.
   *(Bei Firmen-Konten kann der Admin das abgeschaltet haben.)*
4. Auf dem Pi eintragen:
   ```sh
   sudo nano /etc/kobodash/kobodash.env
   ```
   ```
   ICS_ARBEIT=https://calendar.google.com/calendar/ical/…/basic.ics
   ```
   Für weitere Kalender je eine Zeile (`ICS_PRIVAT=…`) und in
   `/etc/kobodash/config.yaml` unter `google: calendars:` einen Eintrag ergänzen.

### 1.5 Trello verbinden
Es gibt zwei Wege, beide lassen sich kombinieren:

**A) Einfach: Kalender-Feed (nur Karten mit Fälligkeitsdatum)**
1. Im Trello-Board **Power-Ups → Kalender** hinzufügen.
2. Power-Up-Einstellungen → **iCalendar-Feed aktivieren** → Link kopieren.
3. In `kobodash.env`: `ICS_TRELLO=…` und in `config.yaml` den auskommentierten
   Trello-Block unter `google: calendars:` aktivieren (`deadlines: true`).

**B) Vollständig: Trello-API (auch Listen wie „Heute“ ohne Datum)**
1. [trello.com/power-ups/admin](https://trello.com/power-ups/admin) → **Neu** →
   Name z. B. „Kobo-Dashboard“, Arbeitsbereich wählen → anlegen.
2. Im Reiter **API-Key** → *Neuen API-Key generieren* → Key kopieren.
3. Rechts daneben auf **Token** klicken → Zugriff erlauben → Token kopieren.
   Der Token darf nur lesen.
4. In `kobodash.env`: `TRELLO_KEY=…` und `TRELLO_TOKEN=…`
5. In `config.yaml` unter `trello: boards:` die Boards eintragen. Die Board-ID
   steht in der Adresse: `trello.com/b/`**`AbCdEf12`**`/mein-board`.
   ```yaml
   trello:
     key: ${TRELLO_KEY}
     token: ${TRELLO_TOKEN}
     boards:
       - id: AbCdEf12
         lists: ["Heute", "Diese Woche"]
         due_cards: true
   ```

### 1.6 Wetter und Feinschliff
In `config.yaml` bei `weather:` deine Koordinaten eintragen (oder die Zeilen
leeren). Dort stellst du auch ein, welche Bildschirme der Kobo im Wechsel zeigt
(`screens: [today, week]` oder nur `[today]`), wie oft er aktualisiert und wann
Nachtruhe ist.

Testen und neu starten:
```sh
sudo /opt/kobodash/.venv/bin/python -m kobodash check --config /etc/kobodash/config.yaml
sudo systemctl restart kobodash
```
`check` zeigt, wie viele Termine und Aufgaben gefunden wurden, und nennt Fehler.
Die Vorschau im Browser zeigt danach die echten Daten.

**Logs ansehen:** `journalctl -u kobodash -f`
**Update:** `cd ~/dashboard && git pull && sudo ./deploy/install.sh`

---

## Teil 2: Kobo einrichten (ohne Jailbreak)

Kobo erlaubt offiziell, Zusatzpakete per USB einzuspielen. Nichts davon ist
dauerhaft gefährlich; ein Werksreset entfernt alles wieder.

### 2.1 Vorbereitung
1. Kobo einschalten, normal einrichten (WLAN, Kobo-Konto) und das
   angebotene Software-Update installieren.
2. Auf dem PC das Projekt
   [usetrmnl/trmnl-kobo](https://github.com/usetrmnl/trmnl-kobo) herunterladen:
   grüner Button **Code → Download ZIP**, entpacken. Außerdem unter
   [Releases](https://github.com/usetrmnl/trmnl-kobo/releases) die neueste
   Version herunterladen.
3. Kobo per USB anschließen und am Kobo **Verbinden** tippen.
   Versteckte Ordner sichtbar machen (Mac: `Cmd + Shift + .`, Windows: Explorer →
   *Ansicht → Ausgeblendete Elemente*).

### 2.2 NickelMenu installieren (einmalig)
1. Aus dem ZIP `doc/distrib/nickelmenu/KoboRoot.tgz` in den Ordner **`.kobo`** auf dem Kobo kopieren.
2. Kobo sicher auswerfen. Er installiert und startet neu. Danach gibt es unten rechts ein neues Menü **NickelMenu**.

### 2.3 Kobostuff installieren (einmalig)
1. Aus dem ZIP die Datei `doc/distrib/kobostuff/kobo-stuff-….tar.xz` entpacken
   (Windows: mit 7-Zip). Darin liegt wieder eine `KoboRoot.tgz`.
2. Diese `KoboRoot.tgz` nach **`.kobo`** kopieren, auswerfen, Neustart abwarten.

### 2.4 TRMNL-Client kopieren
1. Wieder per USB verbinden.
2. Aus dem Release den Ordner **`TRMNL`** nach **`.adds/`** kopieren (ergibt `.adds/TRMNL/`).
3. `src/nm/TRMNL.ini` nach **`.adds/nm/`** kopieren.
4. Die Datei `.adds/TRMNL/config.json` durch die Vorlage
   [`kobo/config.json`](kobo/config.json) aus diesem Repo ersetzen und anpassen:
   - `TrmnlId`: `kobo-forma` (wie `id` in der `config.yaml` auf dem Pi)
   - `TrmnlToken`: der Geräte-Token aus Schritt 1.3
     (nachsehen mit `sudo cat /etc/kobodash/kobodash.env` auf dem Pi)
   - `TrmnlApiUrl`: `http://<IP-des-Pi>:8080/api`
   - `ImageFormat`: `png` lassen
   - `ImageRotate`: `0` für hochkant. Für quer in der `config.yaml` `width: 1920`,
     `height: 1440` setzen und hier `90` (steht es auf dem Kopf: `270`).
5. Auswerfen.

### 2.5 Starten
**NickelMenu → TRMNL** antippen. Die LED leuchtet kurz, nach einigen Sekunden
erscheint das Dashboard. Von nun an aktualisiert sich der Kobo selbst.
Auf `http://<IP-des-Pi>:8080/` siehst du, wann er sich zuletzt gemeldet hat
und wie voll sein Akku ist. Unter 15 % steht auf dem Kobo selbst „bitte laden“.

**Beenden:** Der Forma hat keine Home-Taste. Den **Ein-Schalter ca. 1,5 Sekunden
halten**. Der Kobo kehrt nach dem laufenden Durchgang zur normalen Oberfläche
zurück. Danach eventuell WLAN in den Einstellungen einmal aus- und einschalten.

### 2.6 Tipps
- **Laden am Pi:** Hängt der Kobo per USB am Pi, kann er in den
  USB-Verbindungsmodus wechseln. Besser ein normales USB-Netzteil oder ein
  reines Ladekabel nehmen.
- **Akku sparen:** längeres Intervall (`refresh: seconds: 1800`) und Nachtruhe nutzen.
- Der Forma steht nicht auf der Liste der *getesteten* Geräte des Kobo-Clients,
  wird von TRMNL aber als unterstützt geführt. Falls die Akkuanzeige fehlt
  oder etwas hakt: in `config.json` `"LogToServer": "DEBUG"` setzen. Die Meldungen
  erscheinen dann unten auf der Vorschauseite im Browser.
- Fehlerbild „Retrieve TRMNL Display info failed“: IP, Port und Token prüfen,
  `journalctl -u kobodash -f` auf dem Pi beobachten.

---

## Für Bastler

### Lokal entwickeln
```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m kobodash render --demo --screen week --out woche.png
.venv/bin/python -m kobodash render --demo --now 2026-12-08T10:20 --width 1920 --height 1440
.venv/bin/python -m kobodash serve --demo     # http://localhost:8080/
.venv/bin/python -m pytest
```

### Aufbau
```
kobodash/
  config.py          Konfiguration (YAML + ${ENV})
  data.py            Abruf aller Quellen, Zwischenspeicher, Hintergrund-Thread
  sources/           google_ics.py · trello.py · weather.py
  render/            common.py (Schriften, Text) · today.py · week.py
  server.py          TRMNL-API + Browser-Vorschau
deploy/              install.sh · systemd-Dienst · Env-Vorlage
kobo/config.json     Vorlage für den Kobo
```

### Erweitern
- **Neue Datenquelle:** Modul in `kobodash/sources/` anlegen, das `Event`- oder
  `Task`-Objekte (`kobodash/models.py`) liefert, und in `DataStore.refresh()`
  aufrufen. Alles, was als ICS-Feed existiert (Outlook, iCloud, Nextcloud,
  Feiertage), geht ohne neuen Code über `google: calendars:`.
- **Neuer Bildschirm:** Funktion `render_xyz(canvas, data)` in `kobodash/render/`
  schreiben, in `render/__init__.py` eintragen und den Namen in `SCREENS`
  (`config.py`) ergänzen. Dann in der `config.yaml` unter `screens:` verwenden.
- **Mehrere Kobos:** unter `devices:` weitere Einträge mit eigener `id`, eigenem
  `token`, eigener Auflösung und eigenen `screens`.

### Sicherheit
- Zugangsdaten stehen nur in `/etc/kobodash/` auf dem Pi (Rechte 640), nie im Repo.
  `config.yaml` und `*.env` sind per `.gitignore` ausgeschlossen.
- Der Server ist für das Heimnetz gedacht. Nicht per Portfreigabe ins Internet stellen.
- Der Kobo muss den Geräte-Token mitschicken, sonst gibt es kein Bild.
