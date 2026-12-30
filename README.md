# leaper-ARC

Geschäftspartner pflegen, mit Anmeldung über [app-portal](https://github.com/LilianDK/app-portal).

Alle angemeldeten Nutzer sehen eine Tabelle mit Geschäftspartnern und pflegen sie direkt darin. Welche Attribute (Spalten)
es gibt, legen Admins in der Oberfläche fest. Aussehen und Technik folgen
[quackflow-F14](https://github.com/LilianDK/quackflow-F14).

```
Browser ──► leaper-ARC (FastAPI) ──► app-portal  /api/me   Wer ist angemeldet, welche Rolle?
                  ├── SQLite-Datei im Datenordner          Attribute, Partner, Beteiligungen
                  ├── Ordner documents/                    Bis 1.3.0 hochgeladene Dokumente
                  └── Langfuse (optional)                  ein Trace je Änderung
```

## Rollen

| Rolle in app-portal | Partner, Konzern, Dokumente, Graph, Radar und Notizen sehen, pflegen (Notizen: nur eigene ändern und löschen), Export als Excel und YAML, Release Notes lesen | Attribute verwalten, Themen des Radars verwalten, Release Notes pflegen, alle Notizen ändern und löschen |
|---|---|---|
| `admin` | ja | ja |
| `user` (z. B. der Nutzer „test“) | ja | nein |

Eigene Nutzer oder Passwörter hat leaper-ARC nicht. Es reicht das Sitzungs-Cookie `portal_session` an `/api/me` des Portals weiter
und übernimmt Name und Rolle. Ist das Portal nicht erreichbar, kommt niemand hinein.

**Voraussetzung:** Portal und leaper-ARC müssen unter **demselben Hostnamen** erreichbar sein, z. B. `https://apps.example.com/` und
`https://apps.example.com/leaper/`. Das Portal setzt sein Cookie nur für den eigenen Host. Liegt leaper-ARC auf einer eigenen
Subdomain, schickt der Browser das Cookie nicht mit, und das Portal müsste es für die gemeinsame Domain setzen.
Läuft die App unter einem Unterpfad, muss der Proxy ihn wie bei quackflow entfernen.

Geschäftspartner löschen darf nur der Nutzer mit dem Benutzernamen `admin` und der Rolle `admin`. Andere Admins können das nicht.
Dasselbe gilt für das Löschen von Personen im Reiter „Prüfen“.

## Attribute

Typen: Text, Zahl, Datum, Ja/Nein, Auswahl, Mehrfachauswahl, Links und Personen, jeweils auch als Pflichtfeld.

„Links“ nimmt je Partner beliebig viele Einträge aus Bezeichnung und Adresse auf, so wie das vorhandene Attribut **OPID**.
Fehlt die Bezeichnung, wird das Ende des Links verwendet.

„Personen“ nimmt je Partner beliebig viele Namen mit E-Mail-Adresse auf. Angelegt sind damit **Ansprechpartner** und **Interne
Kontakte**, beide lassen sich umbenennen. Zugeklappt zeigt die Tabelle den ersten Namen und die
Anzahl der weiteren, aufgeklappt alle mit Adresse. Beim Update auf 1.5.0 werden die Textfelder „Ansprechpartner“ und „E-Mail“ dazu
zusammengeführt, die alten Werte bleiben als entfernte Attribute „… (Text)“ erhalten.

Zusätzlich hat jeder Geschäftspartner eine feste **ID** wie `leaper-001`. Die App vergibt sie beim Anlegen fortlaufend. Sie lässt sich
nicht ändern und wird auch nach dem Löschen nicht erneut vergeben. Einträge aus älteren Versionen haben ihre ID nach dem Update sofort.

In der Tabelle ist jeder Eintrag einzeilig, längere Werte sind abgeschnitten und mehrere OPIDs stehen als Anzahl da. Der Pfeil vor der
ID klappt den Eintrag auf. Beim Bearbeiten macht Umschalt+Enter eine neue Zeile, Enter speichert. Weitere Zeilen lädt die Tabelle beim
Scrollen nach, Suche und Sortierung gelten immer für alle Einträge.

- **Umbenennen und Sortieren** ändert keine Werte.
- **Entfernen** blendet das Attribut aus. Die Werte bleiben gespeichert, „Wiederherstellen“ holt beides zurück.
- **Typ oder Auswahlwerte ändern** geht nur, wenn alle vorhandenen Werte passen. Sonst ändert sich nichts, und die Meldung nennt Beispiele.
- **Neues Pflichtfeld:** Vorhandene Partner bleiben gültig, bis sie das nächste Mal bearbeitet werden.

- **Ausfüllbar „nur bei … = Ja“:** Das Attribut lässt sich nur ausfüllen, wenn das gewählte Ja/Nein-Attribut auf „Ja“ steht, zum Beispiel
  KRITIS-Sektoren nur bei einer bestimmten Domäne. Wird „Ja“ zurückgenommen, warnt die App, bevor sie die Werte entfernt. Werte aus der
  Zeit vor der Regel bleiben stehen und sind in der Tabelle mit ⚠ markiert.

## Konzernstruktur

In der Spalte „Konzern“ lassen sich Geschäftspartner als Mutter und Tochter verknüpfen, jeweils mit Anteil in Prozent. Das dürfen alle
angemeldeten Nutzer.

- Eine Tochter kann mehrere Mütter haben, zusammen höchstens 100 %. Ein leerer Anteil heißt „unbekannt“.
- Mehrere Ebenen sind möglich. Für Enkel und weitere Ebenen zeigt die Ansicht den durchgerechneten Anteil je Weg (60 % von 50 % = 30 %).
- Kreise (A hält B, B hält A) sind nicht erlaubt.
- Der Excel-Export enthält die Verknüpfungen im Blatt „Beteiligungen“.

## Graph

Der Graph zeigt die Beziehungen als Hierarchie, je Stufe auf einer durchscheinenden Ebene: Industrien, KRITIS-Sektoren, Mütter und eigenständige
Unternehmen, Töchter, Enkel und weitere Stufen, OPIDs. Konzernverbindungen sind gestrichelt und tragen den Anteil.
Unternehmen mit derselben OPID-Bezeichnung hängen am selben Knoten. Ein Klick hebt die Verbindungen eines Knotens hervor. Ab 26
Konzernverbindungen stehen die Anteile nur noch am angeklickten Knoten.

Die beiden ersten Attribute vom Typ Ja/Nein, anfangs „Industrie A“ und „Industrie B“, sind gleichrangig und teilen den Graphen in zwei
Säulen. Unternehmen stehen unter ihrer Säule. Gehört eines zu beiden, steht es in der Mitte, wo sich die Säulen überschneiden.
Unternehmen ohne Industrie stehen rechts daneben.

Jedes Attribut vom Typ Auswahl, Mehrfachauswahl oder Links bekommt eine eigene Ebene, die sich ein- und ausblenden lässt, zum Beispiel
„KRITIS-Sektoren“. Angelegt ist es mit den Sektoren aus [§ 4 KRITIS-Dachgesetz](https://www.gesetze-im-internet.de/kritisdachg/__4.html).
Namen und Auswahlwerte legt der Admin unter „Attribute verwalten“ fest, sie gelten dann auch im Graphen.

**Update auf 1.4.0:** Industrie A und B waren vorher Mehrfachauswahlen mit Branchen. Wer dort etwas eingetragen hatte, steht danach auf
„Ja“. Die Branchen bleiben als entferntes Attribut „Industrie A (Branchen)“ gespeichert und lassen sich wiederherstellen.

Über dem Graphen lässt sich nach einer oder mehreren OPIDs filtern, auch per Klick auf eine OPID und „Danach filtern“. Dann bleiben nur die
Unternehmen mit einer dieser OPIDs und ihre Verbindungen stehen. „Kontakte als Excel“ liefert dazu alle Ansprechpartner und internen
Kontakte mit Unternehmen, Name und E-Mail. Die Spalte „Kontaktart“ unterscheidet beide. Unternehmen ohne Kontakt stehen
gekennzeichnet mit in der Liste. Der Filter gilt für jedes Attribut vom Typ Links.

## Leaper

Solange jemand etwas pflegt (Partner, Konzern, Dokument, Notiz, Attribute, Release Notes), hüpft ein kleiner Leaper der Maus hinterher. Er
fängt keine Klicks ab und bleibt weg, wenn im Betriebssystem „weniger Bewegung“ eingestellt ist oder das Gerät keine Maus hat.

## Release Notes

Das Info-Symbol neben der Versionsnummer öffnet die Release Notes. Admins legen dort Einträge aus Version, Datum und Text an und
ändern oder löschen sie. Alle anderen lesen sie nur. Jede Version bringt ihren Eintrag selbst mit: `app/release_notes/<Version>.txt`,
erste Zeile das Datum, danach der Text. Die App trägt ihn beim Start genau einmal ein. Änderungen und Löschungen durch Admins bleiben
bestehen, und ein eigener Eintrag mit demselben Titel hat Vorrang. Unten im Fenster steht der Stand des Images (`sha-…`).

## Export

„Excel exportieren“ und „YAML exportieren“ liefern immer alle Geschäftspartner, unabhängig von der Suche. Beide enthalten ID, Stufe, alle
Attribute, die Beteiligungen, die Dokumente mit Art, Link oder Pfad und Ablaufdatum und die Notizen mit Autor und Datum. In Excel stehen
Beteiligungen, Dokumente und Notizen auf eigenen Blättern, in YAML stehen Dokumente und Notizen beim Partner.

## Stufen

Jeder Geschäftspartner bekommt automatisch eine Stufe. Sie folgt aus seinen Dokumenten und lässt sich nicht von Hand ändern:

| Stufe | Bedingung |
|---|---|
| Platin | mindestens ein gültiger Kooperationsvertrag |
| Gold | mindestens drei gültige NDAs |
| Silber | ein oder zwei gültige NDAs |
| Stein | alles andere |

Abgelaufene Dokumente zählen nicht, solche ohne Ablaufdatum gelten als gültig. Läuft ein Vertrag ab, ändert sich die Stufe von selbst.
Die Regel steht in `app/tiers.py` (Export) und `app/static/js/tiers.js` (Oberfläche), die Farben in `theme.css`.

## Notizen

Ein Klick in der Spalte „Notizen“ öffnet ein Fenster mit den Zetteln des Geschäftspartners. Datum und Autor setzt die App aus der
Anmeldung im Portal. Das Fenster hat eine eigene Suche nach Text, Autor und Datum, auf Wunsch über alle Geschäftspartner. Auch die Suche
über der Tabelle findet Partner anhand ihrer Notizen. Lesen und schreiben dürfen alle angemeldeten Nutzer, ändern und löschen nur, wer
die Notiz geschrieben hat, und Admins.

**Update auf 1.6.0:** Textattribute mit „Notiz“ im Namen werden je Partner zum ersten Zettel, ohne Autor und Datum. Das Attribut selbst
bleibt als entferntes Attribut gespeichert und lässt sich wiederherstellen.

## Radar

Der Reiter „Radar“ zeigt, welcher Partner bei welchem Thema Kompetenzen hat. Themen sind die Sektoren, die Stufen die Ringe, innen Platin.
Die App zerlegt Notizen und alle Textattribute mit „Beschreibung“ im Namen in Sätze und ordnet jeden Satz einem Thema zu. Ein Klick auf
einen Punkt zeigt die Sätze dahinter. Gefüllt heißt: durch eine Notiz belegt, leer: steht nur in der Beschreibung, gestrichelt: ein Satz
nennt einen Vorbehalt wie „kein echtes Know-how“.

- **Themen** verwalten Admins direkt im Reiter, drei bis zwölf mit je einer Liste von Stichwörtern. Acht sind als Vorschlag angelegt.
  Abkürzungen und Fachwörter, die im Haus üblich sind, gehören in die Stichwörter.
- **Korrigieren** dürfen alle angemeldeten Nutzer, es gilt für alle. Eine Korrektur hängt am genauen Satz und verschwindet, wenn er
  geändert oder gelöscht wird. Gespeichert wird nur eine Prüfsumme des Satzes, nicht der Text und nicht, wer korrigiert hat.
- **Absprachen** wie Termine, Rechnungen und Telefonate bleiben draußen. Namen der Personen beim Partner zählen nicht mit.
- **Trefferquote:** Von 32 erfundenen Sätzen, die beim Bauen nicht bekannt waren, kamen 23 ins richtige Thema, von 12 Absprachen blieben
  11 draußen. Unsichere Zuordnungen sind gekennzeichnet. Vorbehalte erkennt die App nur an einer kurzen Wortliste.

Die Auswertung läuft in der App, ohne Sprachmodell und ohne Zugriff nach außen. Sie vergleicht Wörter mit den Stichwörtern anhand von
Wortvektoren, die als Datei beiliegen (`app/vectors`, rund 5 MB). Sie stammen aus den „Explosion fastText Vectors“ (CC0) des
spaCy-Pakets `de_core_news_lg` und wurden mit [`tools/vectors.py`](tools/vectors.py) verkleinert.

### Verlauf

Der Regler über dem Radar zeigt den Stand an einem früheren Tag, „Abspielen“ läuft vom Beginn bis heute. Auf Wunsch markiert der Radar
Veränderungen in 30 Tagen, 90 Tagen, einem Jahr oder seit Beginn. Darunter und beim Partner steht jede Veränderung mit Datum.

| Angabe | Zählt ab | Hinweis |
|---|---|---|
| Notiz | ihrem Datum | Gelöschte Notizen verschwinden auch aus dem Verlauf. In einer geänderten Notiz zählen neue Sätze ab der Änderung |
| Beschreibung | der Eintragung, seit 1.11.0 | Sätze aus der Zeit davor stehen von Anfang an da, ihr Beginn ist nicht bekannt |
| Stufe | Eintragung des Dokuments bis Ablauf | Seit 1.11.0 bleibt der Zeitraum eines gelöschten Dokuments erhalten |

Der Verlauf wird immer mit den heutigen Themen, Stichwörtern und Korrekturen gerechnet, auch rückwirkend. Sie ändern also das ganze Bild und
sehen nicht wie eine Entwicklung des Partners aus. Nur für Sätze, die jemand aus der Beschreibung genommen hat, bleibt das damalige Thema.

Dafür speichert die App je Partner: Prüfsumme und Beginn eines Satzes (`radar_since`), Thema und Zeitraum entfernter Sätze aus der
Beschreibung (`radar_past`), Art und Zeitraum gelöschter Dokumente (`documents_past`). Texte, Links und Namen stehen nicht darin. Mit dem
Geschäftspartner wird alles gelöscht.

## Personendaten prüfen

Der Reiter „Prüfen“ zeigt Ansprechpartner, interne Kontakte und alle anderen Einträge vom Typ „Personen“, deren Angaben länger
niemand bestätigt hat. Der Zähler am Reiter und ein Hinweis in der Tabelle erinnern daran, Nachrichten verschickt die App nicht.

- **Frist:** anfangs 12 Monate, Admins ändern sie direkt im Reiter. Sie zählt ab der letzten Prüfung.
- **„Noch aktuell“** setzt Datum und Nutzer neu. Das dürfen alle angemeldeten Nutzer. Wer eine Person einträgt oder ihre Angaben
  ändert, hat sie damit ebenfalls geprüft.
- **„Löschen“** entfernt die Person endgültig, auch aus den entfernten Attributen desselben Geschäftspartners. Texte dort, in denen sie
  mit vollem Namen oder E-Mail vorkommt, fallen ganz weg. Das darf nur der Nutzer `admin`. Von selbst löscht die App nichts.
- **Nicht erfasst** sind Notizen, dieselbe Person bei anderen Geschäftspartnern, frühere Exporte, Sicherungen und Traces.
- **Einträge aus der Zeit vor 1.9.0** zählen ab der letzten Änderung ihres Geschäftspartners.

Beim Bearbeiten einer Zeile kann weiterhin jeder angemeldete Nutzer Personen austauschen oder entfernen.

## Dokumente

Zu jedem Geschäftspartner lassen sich NDAs, Kooperationsverträge und Sonstiges mit Datum „Gültig bis“ hinterlegen, jeweils als Link
(`https://…`) oder als Pfad (`\\server\ordner\datei.pdf`, `P:\…`). Pfade öffnet ein Browser nicht aus einer Webseite, deshalb gibt es dort
„Pfad kopieren“. Wer ein Dokument öffnen darf, regelt das Ziel. Leer heißt unbefristet. Ab 90 Tagen vor dem Ablauf und danach sind sie in Tabelle und Dokumentenliste markiert, der Zähler am Reiter
zeigt, wie viele es sind. Benachrichtigungen verschickt die App nicht.

Alle angemeldeten Nutzer können Dokumente sehen, hinzufügen und löschen. Dateien, die bis Version 1.3.0 hochgeladen wurden, bleiben
abrufbar und liegen unverschlüsselt im Datenordner.

## Löschen und gleichzeitiges Bearbeiten

Geschäftspartner löscht nur der Nutzer `admin`. Das ist endgültig und löst auch seine Verknüpfungen und Notizen. Sind Dokumente hinterlegt, müssen sie zuerst
gelöscht werden. Bearbeiten zwei Personen denselben Eintrag, wird die zweite gewarnt, statt die
Änderung der ersten zu überschreiben.

## Lokal starten

Zuerst app-portal starten (Port 8097), dann:

```bash
docker login dhi.io      # einmalig, mit einem kostenlosen Docker-Konto
cp .env.example .env
docker compose up -d --build
```

Unter http://localhost:8097 anmelden und danach http://localhost:8766 öffnen. Läuft das Portal direkt auf dem Rechner statt als
Container, muss es für Docker erreichbar sein: `PORTAL_HOST=0.0.0.0`.

Der Container läuft nicht als root. Unter Linux ohne Docker Desktop deshalb `APP_USER` in `.env` auf den Besitzer des Ordners `data`
setzen und den Ordner vorher anlegen (`mkdir -p data`). Hat ihn noch eine frühere Version als root angelegt, einmalig
`sudo chown -R "$(id -u):$(id -g)" data`.

Ohne Docker:

```bash
pip install -r requirements-dev.txt
cd app && DATA_DIR=../data PORTAL_PUBLIC_URL=http://localhost:8097 uvicorn main:app --port 8766 --reload
```

Tests: `python -m pytest -q`

## Tracing mit Langfuse

Jede Änderung und jeder Export erzeugt einen Trace: `create-partner`, `update-partner`, `delete-partner`, `update-attributes`,
`save-share`, `delete-share`, `add-document`, `update-document`, `open-document`, `delete-document`, `create-note`, `update-note`, `delete-note`, `confirm-contact`, `delete-contact`, `update-review`, `update-radar-topics`, `correct-radar`, `undo-radar-correction`, `export-excel`, `export-yaml`, `export-contacts`, jeweils mit Nutzer, Rolle, Dauer und Fehlerstatus. Das bloße Ansehen der Tabelle wird nicht aufgezeichnet.

Aktivieren: `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` und `LANGFUSE_BASE_URL` setzen (selbst gehostetes Langfuse ab Version 3).
Ohne Keys ist das Tracing aus.

Dateiinhalte gehen nie an Langfuse. Auch die Werte der Geschäftspartner werden **nicht** übertragen, weil es Kontaktdaten sein können. Mit `LANGFUSE_LOG_CONTENT=true` gehen
sie mit. Das ist anders als bei quackflow-F14, dort ist die Übertragung voreingestellt.

## Gehärtetes Image

Das Image baut wie bei [bloodhound-F14](https://github.com/LilianDK/bloodhound-F14) auf den
[Docker Hardened Images](https://docs.docker.com/dhi/) auf (`dhi.io/python:3.12-debian13`):

- **Keine Shell, kein Debian-Paketmanager.** pip liegt dem Basis-Image bei, kann als Nutzer ohne root-Rechte aber nichts an der App ändern. `kubectl exec … sh` geht deshalb nicht, zur Fehlersuche `kubectl debug` verwenden.
- **Nicht root:** Das Image läuft als Nutzer 65532. Im Cluster gilt weiterhin 10001 aus dem Chart, die Daten im
  Datenspeicher gehören diesem Nutzer.
- **Geprüft vor dem Hochladen:** Der Workflow führt die Tests im fertigen Image aus, mit schreibgeschütztem Dateisystem und ohne
  Sonderrechte.

Zum Bauen ist eine Anmeldung bei `dhi.io` nötig. Der Workflow nimmt dafür dasselbe Token wie für Docker Hub.

## SBOM

Die SBOM (Software Bill of Materials) listet alle Pakete im Image mit Version und Lizenz: Python-Pakete und Debian-Pakete. Der
Workflow „Docker Hub“ erzeugt sie bei jedem Build neu:

- **Als Datei** (CycloneDX, JSON): in GitHub unter Actions den Lauf öffnen, unten bei Artifacts `leaper-arc-sbom.cdx.json`.
  GitHub löscht sie nach einiger Zeit, normalerweise nach 90 Tagen.
- **Am Image** (SPDX), solange es das Image gibt:

```powershell
docker buildx imagetools inspect schiggyldk/leaper-arc:latest --format '{{ json (index .SBOM "linux/amd64").SPDX }}'
```

Die Oberfläche verwendet keine fremden Bibliotheken.

## Kubernetes mit Helm und Argo CD

Aufgebaut wie quackflow-F14: Push auf `main` → Tests → Image auf Docker Hub → Tag in
[`values-prod.yaml`](charts/leaper-arc/values-prod.yaml) → Argo CD synct.

1. In GitHub unter *Settings > Secrets and variables > Actions* `DOCKERHUB_USERNAME` und `DOCKERHUB_TOKEN` anlegen (Recht „Read & Write“).
2. Anwendung in Argo CD anlegen, Werte siehe [`argocd/application.yaml`](argocd/application.yaml).
3. HTTPRoute der Plattform auf den Service `leaper-arc` (Namespace `leaper-arc`, Port 80) zeigen lassen.
4. In app-portal eine Kachel unter `apps:` in `charts/app-portal/values-prod.yaml` ergänzen:

```yaml
  - name: leaper
    area: ARC
    uses: ["03"]
    description: Geschäftspartner pflegen
    url: https://apps.example.com/leaper/
    category: Wissen
    color: "#12a594"
    tags: [ARC, geschäftspartner]
```

`portal.url` muss auf den Service von app-portal zeigen. Langfuse-Keys kommen in ein Secret, nie ins Repository:

```powershell
kubectl -n leaper-arc create secret generic leaper-arc-secrets --from-literal=LANGFUSE_PUBLIC_KEY=... --from-literal=LANGFUSE_SECRET_KEY=...
```

Die Daten liegen auf einem PVC, deshalb läuft genau ein Pod. Das PVC bleibt erhalten, wenn die App gelöscht wird. Eine Sicherung
des PVC richtet der Chart nicht ein.

## Aufbau des Codes

| Ort | Inhalt |
| --- | --- |
| `app/main.py` | Start der App, Fehler, Status; Übersicht aller Module im Kopf der Datei |
| `app/routes/` | Endpunkte der API, je Bereich ein Modul |
| `app/storage/` | SQLite, je Bereich ein Modul; `migrations.py` stellt ältere Datenstände um |
| `app/static/js/` | Oberfläche ohne Framework und ohne Build; Einstieg ist `main.js` |
| `app/static/css/` | Aussehen, je Bereich eine Datei; alle Werte kommen aus `theme.css` |
| `app/topics.py`, `app/vectors/` | Zuordnung der Sätze zu den Themen des Radars, mit Wortvektoren |
| `tests/` | Tests für die API |

## Aussehen anpassen

Schrift, Abstände, Ecken und Farben stehen in [`app/static/css/theme.css`](app/static/css/theme.css), das Hintergrundmuster in
`app/static/img/pattern-light.svg` und `pattern-dark.svg`.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
