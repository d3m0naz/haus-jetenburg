# Haus Jetenburg – 3D-Modell des Wohnhauses

Prozedural erzeugtes Blender-Modell eines Klinker-Wohnhauses mit Satteldach. Modelliert ist nur die
Außenhülle, ohne Innenwände. Die Geometrie entsteht vollständig im Skript `build_house.py`. Grundlage
sind der Hausplan und die Fassadenfotos. Sie liegen lokal in `contrib/` und sind nicht Teil des Repos.

![Abend von Nordosten](renders/Abend_NO.png)
*Abendszene von Nordosten: Sommerabend, Sonne aus WNW auf dem Nordgiebel (siehe [Abendszenen](#abendszenen))*

## Inhalt

| Pfad | Beschreibung |
|---|---|
| `build_house.py` | Baut das Modell (bmesh, Boolesche Öffnungen), setzt Licht/Kameras und rendert auf Wunsch |
| `jetenburg.blend` | Vom Skript erzeugte Blender-Datei |
| `render_abend_sw.py` | Fotorealistische Abendszene auf Basis von `jetenburg.blend` (Blick von SW oder NO) |
| `jetenburg_abend_sw.blend`, `jetenburg_abend_no.blend` | Von `render_abend_sw.py` gespeicherte Abendszenen |
| `jetenburg_daemmerung_no.blend` | Dämmerungsszene von Nordosten (`--zeit=daemmerung`) |
| `export_gltf.py` | Exportiert das Basismodell als glTF-Binärdatei für Websites |
| `web/jetenburg.glb` | Von `export_gltf.py` erzeugtes Web-Modell (ca. 1,3 MB) |
| `contrib/` | Grundlagen: Hausplan (PDF), Fotos der vier Fassaden und Luftbildausschnitt – nur lokal, per `.gitignore` ausgeschlossen |
| `renders/` | Cycles-Renderings aller Kameraansichten |
| `CHANGELOG.md` | Änderungen je Version |
| `HANDOVER.md` | Übergabe an andere LLMs: Arbeitsweise, Befehle, Konventionen, offene Punkte |
| `LICENSE` | Lizenz: Creative Commons Namensnennung 4.0 International (CC BY 4.0) |

## Voraussetzungen

- Blender 5.x (getestet mit 5.3.1), `blender` im `PATH`
- Für Cycles auf dem Mac: GPU über Metal (wird automatisch genutzt)

## Aufruf

```sh
# Modell bauen und jetenburg.blend speichern
blender -b -P build_house.py

# zusätzlich alle Ansichten mit Cycles nach renders/ rendern
blender -b -P build_house.py -- --render

# nur ausgewählte Kameras
blender -b -P build_house.py -- --render --cams=Cam_Nord,Cam_Totale_Nord

# schnelle Vorschau: Cycles mit wenigen Samples und halber Auflösung
blender -b -P build_house.py -- --render --preview

# EEVEE statt Cycles (Dateien erhalten den Zusatz _eevee)
blender -b -P build_house.py -- --render --eevee

# Westseite mit den Grundriss-Werten statt der Foto-Vermessung (Standard: --west=foto)
blender -b -P build_house.py -- --render --cams=Cam_West --west=plan

# Schleppgaube auf der Westseite des Dachs: schlank (Standard), flach (erste Fassung) oder nein
blender -b -P build_house.py -- --render --cams=Cam_West --schleppgaube=flach
```

Ein kompletter Cycles-Durchlauf aller acht Ansichten dauert auf einem Apple-Silicon-Mac gut zwei Minuten.

### Web-Modell (glTF)

```sh
# nach build_house.py: web/jetenburg.glb erzeugen (ca. 3 s)
blender -b jetenburg.blend -P export_gltf.py

# Optionen
#   --gelaende=pflaster|ja|nein   pflaster (Standard): nur Betonflächen; ja: mit Rasenfläche; nein: ohne Gelände
#   --textur=1024                 Kantenlänge der Kacheltexturen in Pixeln
#   --draco=ja                    Geometrie mit Draco komprimieren (braucht im Viewer einen Draco-Decoder)
#   --out=web/jetenburg.glb       Ausgabedatei
```

- glTF kennt keine prozeduralen Shader. Klinker, Bogenklinker, Dachziegel und Schiefer werden deshalb
  als nahtlose Kacheltexturen (ca. 2 × 2 m, Farbe JPEG, Normal-Map PNG) aus den Parametern der Ziegeltextur
  erzeugt. Die UV-Koordinaten folgen den Weltkoordinaten wie im Shader, Fugen und Schichten liegen also wie
  in den Renderings.
- Ohne Rasenfläche wird alles unter der Geländeoberkante (z = −0,12 m) abgeschnitten und geschlossen
  (Keller, Fundament).
- Kameras und Lichter sind nicht enthalten; die Wandlaterne leuchtet über ein emittierendes Material.
- Maßstab 1 Einheit = 1 m. glTF ist Y-up: Blender-x (Süd → Nord) bleibt x, Blender-z wird y,
  Blender-y (Ost → West) wird −z. Der Ursprung liegt an der Südostecke auf OKFF EG.

Einbinden zum Beispiel mit [`<model-viewer>`](https://modelviewer.dev/):

```html
<script type="module" src="https://ajax.googleapis.com/ajax/libs/model-viewer/4.0.0/model-viewer.min.js"></script>
<model-viewer src="jetenburg.glb" alt="Haus Jetenburg" camera-controls auto-rotate
              shadow-intensity="1" style="width: 100%; height: 600px"></model-viewer>
```

## Ansichten

| Kamera | Ansicht | Sonnenstand (Azimut / Höhe) |
|---|---|---|
| `Cam_Totale_Nord` | Totale Nordgiebel (Hauseingang), schräg | 65° / 14° |
| `Cam_Nord` | Nordgiebel frontal | 60° / 16° |
| `Cam_Perspektive_NO` | Perspektive von Nordost | 50° / 22° |
| `Cam_Ost` | Traufseite Ost frontal | 105° / 28° |
| `Cam_Totale_Sued` | Totale Südgiebel, schräg | 230° / 32° |
| `Cam_Sued` | Südgiebel frontal | 200° / 40° |
| `Cam_Perspektive_SW` | Perspektive von Südwest | 230° / 32° |
| `Cam_West` | Traufseite West frontal | 255° / 26° |

Jede Kamera bekommt einen eigenen Sonnenstand, damit die gezeigte Fassade im Licht liegt.

### Abendszenen

`render_abend_sw.py` lädt `jetenburg.blend` und richtet eine Abendszene ein. Die Kamera steht in
Augenhöhe, die Sonne knapp über dem Horizont in einem dunstigen Himmel. Dazu kommen Rasen mit
Struktur, Grashalme als Hair-Partikel im Vordergrund, eine Baumkulisse und warmes Licht hinter
einigen Fenstern. Die Laubbäume entstehen aus fünf verzweigten Prototypen (Äste als Kurven,
Blattbüschel an den Zweigenden), die gedreht und skaliert als Instanzen verteilt werden. Das Skript speichert die Szene
als eigene `.blend`-Datei.

```sh
blender -b jetenburg.blend -P render_abend_sw.py -- --render             # von Südwesten
blender -b jetenburg.blend -P render_abend_sw.py -- --render --view=no   # von Nordosten
blender -b jetenburg.blend -P render_abend_sw.py -- --render --view=no --zeit=daemmerung   # späte Dämmerung
```

Mit `--preview` wird mit wenigen Samples und halber Auflösung gerendert. Ein Bild in voller Qualität
braucht etwa 13 Minuten.

Mit `--zeit=daemmerung` steht die Sonne 5° unter dem Horizont (blaue Stunde). Licht spenden dann die
Wandlaterne an der Haustür und drei entfernte Leuchten außerhalb des Bildes. Hinter etwa jedem zweiten
Fenster leuchtet ein erleuchteter Raum; weil das Fensterglas im Modell undurchsichtig ist, ist das als
warme Emission im Glas umgesetzt. Ausgabe: `renders/Daemmerung_NO.png` und `jetenburg_daemmerung_no.blend`.

Die Ansicht von Nordosten steht oben am Anfang dieses README.

![Abend von Südwesten](renders/Abend_SW.png)
*Von Südwesten: Sonne aus WSW (258° / 3,5°), Streiflicht auf West- und Südseite, lange Baumschatten*

![Dämmerung von Nordosten](renders/Daemmerung_NO.png)
*Späte Dämmerung von Nordosten: Wandlaterne an der Haustür, erleuchtete Fenster, Streulicht entfernter Leuchten*

## Modell

### Koordinaten (Meter)

- **x**: Hauslänge 0 … 18,10. x = 0 ist der Südgiebel, x = 18,10 der Nordgiebel.
- **y**: Haustiefe 0 … 11,91. y = 0 ist die Traufseite Ost, y = 11,91 die Traufseite West.
- **z**: Höhe, ±0,00 = Oberkante Fertigfußboden EG. Das Gelände liegt bei −0,12, der First bei 10,78.

Der Plan hat keinen Nordpfeil. Die Himmelsrichtungen sind aus dem Vergleich mit den Fotos abgeleitet.

### Öffnungen

Alle Fenster und Türen stehen in der Liste `OPENINGS` in `build_house.py`, je Eintrag:

```python
(Fassade, u0, u1, z0, z1, Art, Optionen)
```

- **Fassade**: `'N'`, `'S'` (Giebel), `'A'` (West) oder `'B'` (Ost)
- **u0, u1**: Lage entlang der Fassade, von außen gesehen von links nach rechts
- **z0, z1**: Brüstung bzw. Unterkante und Sturz bzw. Kämpfer
- **Art**: `win` (Fenster), `door` (Haustür), `patio` (zweiflügelige Terrassentür), `vent` (Ochsenauge), `blind` (zugemauerte Öffnung)
- **Optionen** (Auswahl):

  | Option | Wirkung |
  |---|---|
  | `arch` | Klinker-Stichbogen (Rollschicht) über der Öffnung |
  | `rund` | Segmentbogen als oberer Abschluss der Öffnung |
  | `surround` | Putzfasche um die Öffnung (Nordgiebel ab OG) |
  | `stich` | Stichhöhe des Klinkerbogens in m (Standard 0,08 + 0,05 × Breite) |
  | `halb` | Halbrund statt Kreis (nur `vent`), Unterkante auf z0 |
  | `sturz` | gerader Klinkersturz; `True` = 10 cm hoch, eine Zahl gibt die Höhe in m an (Ost-EG: Grenadiersturz 0,24) |
  | `kbank` | Sohlbank aus Klinker-Rollschicht |
  | `tief` | Nischentiefe bei `blind` in m (Standard 0,04; 0 = bündig, nur Bogen bzw. Sohlbank) |
  | `mull` | senkrechter Mittelpfosten |
  | `trans` | Kämpfer mit Oberlicht |
  | `grid=(Spalten, Zeilen)` | Sprossen im unteren Glasfeld |
  | `tgrid=n` | n Felder im Oberlicht |
  | `vbars=n` | durchgehende senkrechte Sprossen, n Felder |

Die Mauerwerksöffnungen werden mit exakten Booleschen Schnitten aus den Wänden geschnitten.

### Fotovermessung (Pixelraster)

Der Plan zeigt nur Grundrisse und einen Schnitt, keine Ansichten. Lage, Höhe und Art der Öffnungen
auf Süd-, Ost- und Westseite sind deshalb aus den Fassadenfotos vermessen. Als Maßstab dient das
Ziegelmauerwerk selbst:

| Maß | Wert |
|---|---|
| Schicht (Stein + Fuge, senkrecht) | 0,077 m |
| Kopf (Binder, waagerecht) | 0,125 m |
| Läufer (waagerecht) | 0,25 m |

Ablauf für eine schräg fotografierte Fassade:

1. **Schichtmaß messen.** In mehreren senkrechten Bildstreifen wird der Abstand der Lagerfugen per
   Autokorrelation des Helligkeitsprofils bestimmt (Pixel pro Schicht).
2. **Fluchtpunkt.** Bei einer ebenen Wand ist das Schichtmaß linear in der Bildspalte x
   (Maßstab ∝ 1/Tiefe ∝ x − xv). Die Nullstelle der Ausgleichsgeraden liefert die Spalte xv des
   waagerechten Fluchtpunkts. Die Höhe des Horizonts ergibt sich aus dem Schnittpunkt zweier
   Fassadenlinien, etwa Sockeloberkante und Fensterbank.
3. **Längen.** Entlang der Wand gilt die projektive Abbildung u = a + g / (x − xv). Die zwei
   Konstanten werden über zwei Kanten bestimmt, deren Lage im Grundriss bemaßt ist, z. B. die Laibungen
   eines Fensters.
   - Kontrolle 1: das Kopfraster (0,125 m) muss an der Wand wiedergefunden werden.
   - Kontrolle 2: g · k = 0,077 · f / cos φ. Dabei ist k das Schichtmaß pro Pixel Abstand zu xv,
     f die Brennweite in Pixeln (iPhone-Hauptkamera 26 mm KB ≈ 770 px bei 1024 px Bildhöhe) und
     φ der Gierwinkel der Kamera.
4. **Höhen.** Höhen werden in Schichten gezählt, jeweils mit dem örtlich gemessenen Schichtmaß, weil
   eine geneigte Kamera das Schichtmaß auch von oben nach unten ändert. Bezugshöhe ist eine sichere
   Kante: Sockeloberkante = OKFF ±0,00, oder eine bemaßte Höhe aus dem Schnitt. Zur Kontrolle muss der
   Wandkopf an der Dachunterseite des Modells herauskommen.
5. **Giebelseite (Süd).** Die Südseite ist nahezu frontal fotografiert. Dort wird eine volle
   Homographie Fassade → Bild aus dem waagerechten und dem senkrechten Fluchtpunkt aufgestellt. Ihr
   Maßstab wird über das Schichtmaß an mehreren Stellen geeicht.

Genauigkeit und Umgang mit dem Plan:
- Nahe Öffnungen sind auf wenige Zentimeter genau.
- Höhen sind auf etwa ±0,15 m genau.
- Ferne Öffnungen auf stark schrägen Fotos sind oft nur 10 px breit. Dort hängt die Länge empfindlich
  an xv (±0,3–0,5 m).
- Liegt das Foto innerhalb dieser Genauigkeit auf den Plan-Achsen, werden die Plan-Achsen beibehalten.
  Aus dem Foto kommen dann Höhen, Art und Detail: Sturz, Bogen, Fensterbank, zugemauert, Teilung.

Für die Westseite lassen sich beide Varianten wählen: `--west=foto` (Standard) oder `--west=plan`.

### Schleppgaube

Die Schleppgaube auf der westlichen Dachfläche ist weder im Plan noch auf den Fassadenfotos zu sehen.
Lage und Form stammen aus einem Luftbildausschnitt (oben = Norden; Kontrolle über Schornstein und
Dachfenster auf der Ostseite). Das Luftbild unterliegt den Rechten des Kartenanbieters und liegt deshalb
nur lokal in `contrib/schleppgaube.png`.

- Mittig bei x ≈ 8,4, Front 0,9 m hinter der Westwand.
- Das Gaubendach läuft kurz unter dem First (y = 6,60) in die Dachfläche. Die Nordwange erscheint im
  Luftbild als dunkler Keil.
- Front und Wangen sind mit Schiefer bekleidet, Eckwinkel und Fensterbänke aus Zink.
- Drei gleiche Fenster ohne Sprossen, 0,90 × 0,90 m, gleichmäßig verteilt. Die Fronthöhe ergibt sich
  aus Brüstung, Fenster und Gaubendach (1,46 m über der Dachhaut).

| Variante | Länge | Fenster (B × H) | Front hinter der Wand |
|---|---|---|---|
| `--schleppgaube=schlank` (Standard) | 6,0 m (x 5,40–11,40) | 0,90 × 0,90 m | 0,90 m |
| `--schleppgaube=flach` (erste Fassung) | 7,0 m (x 4,90–11,90) | 1,10 × 0,90 m | 1,20 m |
| `--schleppgaube=nein` | ohne Schleppgaube | | |

Die Parameter stehen in `build_house.py` als `SG_*` (Fensterhöhe `SG_WH`, Anzahl `SG_N`, Anschluss `SG_YT`).

### Materialien und Licht

- Klinker mit dunkelgrauen Fugen (prozedurale Ziegeltextur), roter Dachziegel, weiße Kunststofffenster,
  Putzband und -faschen am Nordgiebel, Schiefer an der Schleppgaube
- Details am Hauseingang: Hausnummer 6 (weiß auf blauem Emailleschild, 10 × 10 cm) und eine schwarze Wandlaterne
- Licht kommt aus der physikalischen Himmelstextur von Blender. Gerendert wird mit Cycles
  (384 Samples, OpenImageDenoise, AgX „Medium High Contrast").

## Hinweise

- `jetenburg.blend` und die Bilder in `renders/` werden bei jedem Lauf überschrieben. Änderungen gehören
  ins Skript, nicht in die `.blend`-Datei.
- Maße, die weder im Plan noch auf den Fotos eindeutig sind (z. B. Brüstungshöhen), sind geschätzt
  und im Skript kommentiert.

## Lizenz

Dieses Werk (Skripte, Blender-Dateien, Renderings und Dokumentation) steht unter der
[Creative Commons Namensnennung 4.0 International](https://creativecommons.org/licenses/by/4.0/deed.de)
(CC BY 4.0), siehe [`LICENSE`](LICENSE). Namensnennung: „Haus Jetenburg“ von d3m0naz,
https://github.com/d3m0naz/haus-jetenburg.

Nicht enthalten und nicht lizenziert sind die Grundlagen in `contrib/` (Hausplan, Fotos, Luftbild).
