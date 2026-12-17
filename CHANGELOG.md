# Changelog

## Unveröffentlicht

- Lizenz: Creative Commons Namensnennung 4.0 International (CC BY 4.0), Datei `LICENSE`.
- Web-Modell: `export_gltf.py` exportiert das Basismodell als `web/jetenburg.glb` (ca. 1,3 MB,
  10 700 Dreiecke). Kacheltexturen für Klinker, Bogenklinker, Dachziegel und Schiefer, UV-Koordinaten
  wie im Shader; ohne Rasen wird das Modell an der Geländeoberkante abgeschnitten.
  Schalter `--gelaende=pflaster|ja|nein`, `--textur`, `--draco`.
- Repo ist öffentlich.
- Das Luftbild (Rechte beim Kartenanbieter) liegt nur noch lokal in `contrib/schleppgaube.png`;
  es ist zusammen mit `prompt.txt` auch aus der Git-Historie entfernt.

## 0.3 – 2026-12-16

Das Projekt heißt jetzt Haus Jetenburg. Neu sind eine Dämmerungsszene von Nordosten und eine
Übergabedatei für andere Sprachmodelle.

### Umbenennung

- Projekt heißt jetzt **Haus Jetenburg**, Repo `d3m0naz/haus-jetenburg` (vorher `schwen6`).
- Blender-Dateien: `jetenburg.blend`, `jetenburg_abend_sw.blend`, `jetenburg_abend_no.blend`,
  `jetenburg_daemmerung_no.blend`.
- Die Bezeichnung „Erker“ ist durch „Schleppgaube“ ersetzt; der Schalter heißt
  `--schleppgaube=schlank|flach|nein`.

### Dämmerungsszene

- `render_abend_sw.py --zeit=daemmerung`: späte Dämmerung mit der Sonne 5° unter dem Horizont.
- Licht von der Wandlaterne an der Haustür und von drei entfernten, nicht sichtbaren Leuchten.
- Etwa jedes zweite Fenster leuchtet warm (Emission im Glas, Helligkeit je Fenster verschieden).
- Neues Bild `renders/Daemmerung_NO.png` im README, Szene `jetenburg_daemmerung_no.blend`.

### Sonstiges

- `HANDOVER.md`: Übergabe an andere LLMs mit Arbeitsweise, Befehlen, Git-Konventionen, Koordinaten
  und offenen Punkten; im README verlinkt.
- `prompt.txt` ist aus dem Repo entfernt und wird ignoriert.
- GitHub-Beschreibung und Topics gesetzt.

## 0.2 – 2026-12-16

Süd-, Ost- und Westseite sind jetzt aus den Fotos vermessen (Pixelraster, siehe README). Neu sind die
Schleppgaube auf der Westseite des Dachs und zwei fotorealistische Abendszenen.

### Südseite

- Öffnungen per Homographie aus `südseite.jpeg`.
- Gerade Stürze auf 2,20 m, bodentiefe Elemente zweiflügelig.
- OG und Spitzboden mit Rechteckfenstern und flachem Stichbogen, Halbrund unter dem First.

### Ostseite

- Lage und Höhen aus `ostseite.jpeg`, die Plan-Achsen sind beibehalten.
- EG-Fenster niedriger als im Plan, mit Grenadierstürzen.
- Ein Sprossenfenster hat eine Klinker-Sohlbank.
- Zugemauert sind eine Tür und zwei DG-Fenster. Neu ist ein DG-Fenster bei 14 m.

### Westseite

Die Werte stammen aus `westseite.jpeg`. Mit `--west=plan` gelten wieder die Grundriss-Werte.

- **Fenster:** Küche (zweiflügelig) und vier weitere EG-Fenster haben eine gemeinsame Sturzhöhe von
  2,60 m, einen geraden Sturz aus einer Ziegelreihe und eine Fensterbank.
- **Drempel:** drei hohe Nischen dicht unter der Traufe. Das DG-Fenster ist aus dem Plan übernommen.
- **Fallrohr:** Das Fallrohr am Südende steht etwa 2,2 m vom Giebel entfernt.

### Schleppgaube (Westseite Dach)

Lage und Form stammen aus einem Luftbildausschnitt (lokal in `contrib/`). Umschalten mit
`--schleppgaube=schlank|flach|nein`.

- 6,0 m lang, Front 0,9 m hinter der Westwand, Gaubendach mit Anschluss kurz unter dem First.
- Front und Wangen mit Schiefer, Eckwinkel und Fensterbänke aus Zink, Rinne am Gaubendach.
- Drei gleiche Fenster ohne Sprossen, 0,90 × 0,90 m, gleichmäßig verteilt.
- `--schleppgaube=flach` ist die erste, längere und niedrigere Fassung (7,0 m, Fenster 1,10 m breit).

### Abendszenen

- `render_abend_sw.py` baut auf `jetenburg.blend` eine fotorealistische Abendszene auf: Kamera in
  Augenhöhe, tiefe Sonne im dunstigen Himmel, Baumkulisse, Rasen mit Struktur, warmes Licht in
  einigen Fenstern.
- Zwei Ansichten: von Südwesten (`renders/Abend_SW.png`, Sonne 258° / 3,5°) und mit `--view=no` von
  Nordosten (`renders/Abend_NO.png`, Sonne 302° / 4°). Die Szenen werden als
  `jetenburg_abend_sw.blend` bzw. `jetenburg_abend_no.blend` gespeichert.
- Die Abendszene von Nordosten ist das Titelbild im README.
- Bäume und Gras realistischer: Laubbäume als verzweigte Äste (Kurven) mit Blattbüscheln an den
  Zweigenden, fünf Prototypen als gedrehte und skalierte Instanzen, dazu Baumreihen am Horizont.
  Im Blickfeld vor der Kamera stehen Grashalme als Hair-Partikel mit Farbverlauf und Halmvariation.

### Sonstiges

- Der sichtbare Schornstein sitzt jetzt auf dem Doppelzug am Bad (Lage aus dem EG-Grundriss).
- Neue Optionen für Öffnungen:
  - `stich`, `halb`, `sturz` (Höhe), `kbank`
  - Art `blind` mit `tief`; mit `sill=True` bekommt auch eine Nische eine Fensterbank
- Das README beschreibt das Pixelraster-Verfahren.

## 0.1 – 2026-12-16

Erste Version des Modells. Die folgenden Einträge beschreiben die Überarbeitung der Nordseite
(Giebel mit Hauseingang) anhand des Fotos.

### Nordseite

**Erdgeschoss** – Lage und Maße aus dem perspektivisch entzerrten Foto, auf etwa ±10 cm genau:

- Vier Öffnungen (von links, Maße entlang der Fassade):

  | Öffnung | Lage | Breite | Ausführung |
  |---|---|---|---|
  | Fenster links | 1,55 – 2,29 m | 0,74 m | Segmentbogen, Oberlicht, unteres Feld zweiteilig |
  | Haustür | 3,72 – 4,73 m | 1,01 m | Segmentbogen mit verglastem Bogenfeld |
  | Fenster Mitte | 6,07 – 7,07 m | 1,00 m | ungeteilt |
  | Fenster rechts | 8,79 – 9,79 m | 1,00 m | ungeteilt, gleich groß wie das mittlere |

- Fenster etwa 1,20 m hoch mit Brüstung bei etwa 1,30 m. Stürze und Bogenscheitel liegen auf einer
  Linie, etwa vier Steinreihen unter dem Putzband.
- Klinker-Rollschichten über allen Öffnungen. Bei Tür und linkem Fenster folgen sie dem Bogen.
- Neu: Hausnummer 6 rechts neben dem Türbogen, weiße Ziffer auf blauem Emailleschild, 10 × 10 cm.
- Neu: schwarze Wandlaterne mittig zwischen linkem Fenster und Haustür, auf Höhe des Türbogens.

**1. Obergeschoss:**

- Vier gleich große Fenster, 0,85 × 1,30 m, symmetrisch zur Giebelachse.
- Fensterachsen: die mittleren bei ±0,80 m, die äußeren bei ±3,55 m (wie auf dem Foto).
- Alle mit Segmentbogen, Putzfasche und Oberlicht.

**2. Obergeschoss (Spitzboden):**

- Die beiden Fenster sitzen genau über den mittleren OG-Fenstern und haben damit denselben Abstand.
- Oberlicht ohne weitere Teilung.

**Giebelspitze:**

- Das kleine Fenster hat eine senkrechte Sprosse.

### Behoben

- Schwarze Flecken an den Rahmenecken aller Fenster und Türen. Ursache waren sich überlappende
  Rahmenteile mit deckungsgleichen Flächen.
