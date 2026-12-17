# HANDOVER – Übergabe an andere LLMs / Assistenten

Diese Datei ist der Einstieg für ein Sprachmodell, das an Haus Jetenburg weiterarbeitet. Sie fasst Projekt,
Arbeitsweise, Befehle, Konventionen und offene Punkte zusammen. Details zur Methode stehen im
[`README.md`](README.md), die Versionsgeschichte im [`CHANGELOG.md`](CHANGELOG.md).

## Projekt in Kürze

- Prozedurales Blender-Modell eines Klinker-Wohnhauses mit Satteldach (nur Außenhülle, keine
  Innenwände).
- Das **gesamte Modell** entsteht aus `build_house.py` (bmesh-Geometrie, Boolesche Schnitte für die
  Öffnungen, Materialien, Licht, Kameras). `jetenburg.blend` ist ein Erzeugnis dieses Skripts und wird
  nie von Hand bearbeitet.
- `render_abend_sw.py` lädt `jetenburg.blend` und baut darauf fotorealistische Abend- und
  Dämmerungsszenen auf (Himmel, Bäume, Gras, Lichter, Kamera).
- Grundlagen sind ein Hausplan (PDF) und Fassadenfotos in `contrib/`. Dieses Verzeichnis ist **nur
  lokal** vorhanden und per `.gitignore` ausgeschlossen. Ebenso lokal: `docs/fotovermessung.md`
  (Werkzeuge und Rohdaten der Fotovermessung), `CLAUDE.md` (Arbeitsnotizen), `prompt.txt`.
- Stand: Version **0.3** ist veröffentlicht (Tag `v0.3`, GitHub-Release). Neue Änderungen kommen im
  CHANGELOG unter „Unveröffentlicht“.

## Arbeitsweise mit dem Nutzer

- **Sprache:** Antworten, Doku und Commit-Messages auf **Deutsch**.
- Anweisungen kommen knapp, z. B. „commit push“, „preview Cam_West anzeigen“.
- **Vorschau:** Nur die betroffene Kamera rendern und das Bild dann öffnen
  (macOS: `open -a Preview renders/<Datei>.png`).
- **Experimente** (z. B. Vorschau der Abendszenen) in einer Kopie des Skripts außerhalb des Repos
  rendern, damit `renders/` und die `.blend`-Dateien nicht überschrieben werden: Das Skript schreibt
  immer neben sich selbst (`ROOT = Verzeichnis des Skripts`).
- **Commits und Pushes nur auf ausdrückliche Anweisung.**
- **Rückfragen**, wenn der Plan mehrdeutig ist (z. B. welcher Schornstein gemeint ist).
- Änderungen, die rückgängig gemacht werden können sollen, als **Schalter** einbauen
  (Beispiele: `--west=plan|foto`, `--schleppgaube=schlank|flach|nein`, `--zeit=abend|daemmerung`).

## Umgebung und Befehle

- Blender 5.x, headless über die Kommandozeile (`blender -b`), Cycles (auf dem Mac mit Metal-GPU).
- Das System-`python3` hat kein numpy. Skripte mit numpy in Blender ausführen:
  `blender -b -P skript.py -- args`.

```sh
# Modell bauen, jetenburg.blend speichern
blender -b -P build_house.py
# zusätzlich rendern (alle Kameras bzw. Auswahl), eine Ansicht ca. 15 s
blender -b -P build_house.py -- --render
blender -b -P build_house.py -- --render --cams=Cam_West,Cam_Ost
# Varianten
blender -b -P build_house.py -- --west=plan          # Westseite aus dem Grundriss statt Foto
blender -b -P build_house.py -- --schleppgaube=flach   # Schleppgaube: schlank (Standard) | flach | nein
blender -b -P build_house.py -- --render --preview   # wenige Samples, halbe Auflösung
blender -b -P build_house.py -- --render --eevee     # EEVEE, Dateien mit Zusatz _eevee

# Abend- und Dämmerungsszenen (je ca. 13 min, mit --preview ca. 30 s)
blender -b jetenburg.blend -P render_abend_sw.py -- --render                 # Abend von Südwesten
blender -b jetenburg.blend -P render_abend_sw.py -- --render --view=no       # Abend von Nordosten
blender -b jetenburg.blend -P render_abend_sw.py -- --render --view=no --zeit=daemmerung

# Web-Modell (glTF) nach web/jetenburg.glb, ca. 3 s
blender -b jetenburg.blend -P export_gltf.py -- [--gelaende=pflaster|ja|nein] [--draco=ja]
```

- Kameras in `jetenburg.blend`: `Cam_Nord`, `Cam_Sued`, `Cam_Ost`, `Cam_West`, `Cam_Perspektive_NO`,
  `Cam_Perspektive_SW`, `Cam_Totale_Nord`, `Cam_Totale_Sued`. Jede Kamera hat einen eigenen Sonnenstand.
- Ausgaben:
  - `build_house.py` → `jetenburg.blend`, `renders/Cam_*.png`
  - `render_abend_sw.py` → `jetenburg_<zeit>_<sw|no>.blend`, `renders/<Zeit>_<SW|NO>.png`
    (z. B. `jetenburg_abend_no.blend`, `renders/Daemmerung_NO.png`)
  - `export_gltf.py` → `web/jetenburg.glb` (Kacheltexturen statt prozeduraler Shader, Y-up, Ursprung
    Südostecke OKFF EG; ohne Rasen an der Geländeoberkante z = −0,12 abgeschnitten)
- **Reihenfolge nach Modelländerungen:** erst `build_house.py`, dann `export_gltf.py` und die Abend-/Dämmerungsszenen neu
  rendern, da sie auf `jetenburg.blend` aufbauen.

## Git

- Repo `d3m0naz/haus-jetenburg` (öffentlich, Lizenz CC BY 4.0), Branch `main`, Tags `v0.1`, `v0.2`, `v0.3` mit GitHub-Releases.
- Das Repo ist **öffentlich**. Nichts committen, was Rechte Dritter berührt (Luftbilder, Fotos, Plan)
  oder persönliche Daten enthält; solche Grundlagen gehören nach `contrib/`.
- Commit-Identität pro Befehl setzen, **niemals eine private E-Mail-Adresse** verwenden:
  `git -c user.name=d3m0naz -c user.email=11614755+d3m0naz@users.noreply.github.com commit ...`
- Push über die GitHub-CLI als Credential-Helper:
  `git -c credential.helper= -c 'credential.helper=!gh auth git-credential' push`
- Commit-Messages auf Deutsch, am Ende eine `Co-Authored-By:`-Zeile des jeweiligen Assistenten.
- Committet werden `renders/*.png` und alle erzeugten `.blend`-Dateien (`jetenburg.blend`,
  `jetenburg_abend_*.blend`, `jetenburg_daemmerung_*.blend`, je bis ca. 28 MB), nicht aber `*.blend1`.
- **Release:** Neue Änderungen im CHANGELOG unter „Unveröffentlicht“ sammeln. Für eine neue Version den
  Abschnitt umbenennen (`## 0.4 – JJJJ-MM-TT`), annotierten Tag setzen und pushen, dann
  `gh release create v0.4 --title "0.4" --notes-file <Abschnitt>`.

## Modell: Koordinaten und Konventionen

- x: 0 → L = 18,10 (Süd → Nord), y: 0 → W = 11,91 (Ost → West), z = 0 ist OKFF EG.
  `YC = W/2` ist die Firstlinie.
- Dach 45°, `roof_top(y) = Z_FIRST - |y - YC|`, `Z_FIRST = 10,78`, `ROOF_T = 0,27`, ohne Aufschiebling
  (wurde gebaut und auf Wunsch wieder entfernt).
- Fassaden in `OPENINGS`, Eintrag `(Fassade, u0, u1, z0, z1, Art, Optionen)`:
  - `'A'` = West (y = W), u entlang x
  - `'B'` = Ost (y = 0), u entlang x
  - `'S'` = Süd (x = 0), u entlang y
  - `'N'` = Nord (x = L)
  - Arten und Optionen sind im README beschrieben.
- Wände `A_EG`/`A_DG` und `B_EG`/`B_DG` sind getrennt (`wall_key`); Nischen der Art `blind` schneiden
  in beide Teile.
- Geometrie entsteht über die Hilfsklasse `MB` (Mesh-Builder mit Materialliste; `box`, `wbox`,
  `prism`, `xprism`, `cyl`, `finish`).
- Plan-PDF bei 300 dpi, EG-Grundriss: `x = (px - 567)/94.49`, `y = (1476 - py)/94.49`; oben im Plan
  liegt Seite A (West), links Süden. Der Plan hat keinen Nordpfeil; die Himmelsrichtungen sind aus dem
  Vergleich mit den Fotos abgeleitet.

### Stand der Fassaden

| Seite | Grundlage | Stand |
|---|---|---|
| Nord | Foto, perspektivisch entzerrt | v0.1 |
| Süd | Foto, Homographie | v0.2 |
| Ost | Foto, Fluchtpunkt + Schichtmaß, Achsen aus dem Plan | v0.2 |
| West | Foto wie Ost; Schalter `--west=plan` für die Grundriss-Werte | v0.2 |

Das Verfahren (Pixelraster) ist im README unter „Fotovermessung“ beschrieben.

### Schleppgaube (Westseite)

- Nach einem Luftbildausschnitt (oben = Norden), lokal in `contrib/schleppgaube.png`. Parameter `SG_*` in `build_house.py` direkt
  nach den Dachfenstern.
- Standard `schlank`: x 5,40–11,40, Front 0,90 m hinter der Wand, Gaubendach schließt bei y = 6,60 an,
  Bekleidung Schiefer (`M_SLATE`), drei gleiche Fenster 0,90 × 0,90 m ohne Sprossen, Zinkbleche.
- `flach` ist die erste, längere Fassung; `nein` lässt die Schleppgaube weg.

### Schornstein

Der sichtbare Schornstein sitzt auf dem Doppelzug am Bad (x 13,43–13,73, y 3,41–4,02).

## Abend- und Dämmerungsszenen (`render_abend_sw.py`)

- Himmel: Sky-Texture `MULTIPLE_SCATTERING`, die Sonnenlampe des Modells wird ausgeblendet.
  - Abend SW: Sonne 258° / 3,5°; Abend NO: 302° / 4°.
  - Dämmerung (`--zeit=daemmerung`): Sonne −5°, Azimut + 8°, Belichtung 2,0.
- Bäume: fünf verzweigte Prototypen (Äste als Kurven, Blattflächen in Büscheln an den Zweigenden) als
  Collection-Instanzen, gedreht und skaliert; dazu Baumreihen am Horizont (nicht in Sonnenrichtung).
- Gras: Hair-Partikel (Ribbons) im Blickkegel 5–34 m vor der Kamera, dahinter die Rasentextur.
  Achtung Blender 5: Mit `use_advanced_hair` bestimmt `normal_factor` die Halmlänge, nicht
  `hair_length`; `child_nbr` heißt `child_percent`.
- Licht in der Dämmerung: Wandlaterne an der Haustür (Punktlicht + Emission), drei entfernte Leuchten
  außerhalb des Bildes (für die Kamera unsichtbar).
- **Fensterglas ist undurchsichtig** (dunkler Spiegel, keine Transmission). Innenlichter wirken deshalb
  nicht nach außen; erleuchtete Fenster sind als warme Emission im Glas umgesetzt (Material
  `Glas_beleuchtet` auf ca. der Hälfte der `Fenster_*`/`Tuer_*`-Objekte).
- Titelbild im README ist `renders/Abend_NO.png`.

## Offene Punkte und bekannte Schwächen

- **Höhenbezug:** Ost-Höhen beziehen sich auf das Gelände, West-Höhen auf die Sockeloberkante = ±0,00.
  Die Ost-Höhen könnten 0,3–0,4 m zu tief liegen – noch nicht geprüft.
- **Traufe** verdeckt die Drempelöffnungen auf Ost- und Westseite teilweise (Unterkante außen ≈ 3,96 m);
  vom Nutzer akzeptiert.
- **Westseite:** DG-Nischen nur bis u ≈ 9 m erkannt (weiter nördlich im Traufschatten); das DG-Fenster
  bei 11,01–11,60 m stammt aus dem Plan; die vier fernen EG-Öffnungen sind auf Wunsch Fenster mit Sturz
  aus einer Ziegelreihe (0,077 m).
- **Fallrohre:** West-Süd bei x = 2,25 aus dem Foto, die übrigen bei 0,30 / L − 0,30 geschätzt.
- **Szenen:** Gelände ist eben, die Rasenkante am Horizont wird nur von Baumreihen verdeckt. Ideen:
  Weg oder Zaun im Vordergrund, Bodenwellen, Dämmerung auch von Südwesten. Eine Umbenennung von
  `render_abend_sw.py` in `render_abend.py` ist offen.
