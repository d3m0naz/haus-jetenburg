"""
Haus Jetenburg – 3D-Modell des Wohnhauses (Außenhülle, ohne Innenwände)

Grundlage: contrib/Hausplan_Fehlrekonstruktion_A3.pdf (EG, DG, Schnitt A-B, M 1:125)
           + Fotos contrib/*.jpeg (Fassadendetails, Giebelfenster, Spitzboden)

Aufruf:
    blender -b -P build_house.py                 # baut Modell, speichert jetenburg.blend
    blender -b -P build_house.py -- --render     # zusätzlich Vorschau-Renderings in renders/
    blender -b -P build_house.py -- --render --cams=Cam_Totale_Nord,Cam_Totale_Sued   # nur ausgewählte Kameras
    --west=plan stellt die Westseite auf die Grundriss-Werte zurück (Standard --west=foto, aus westseite.jpeg)
    --schleppgaube=schlank|flach|nein: Schleppgaube auf der Westseite des Dachs (Standard schlank)
    Weitere Optionen: --eevee (schnelle Vorschau statt Cycles), --preview (Cycles, wenige Samples, halbe Auflösung)
    EEVEE-Bilder bekommen den Zusatz _eevee im Dateinamen.

Koordinaten (Meter):
    x = Hauslänge 0 … 18.10  (x=0: linker Giebel im Plan = Süden, x=18.10: rechter Giebel = Norden)
    y = Haustiefe 0 … 11.91  (y=0: Traufseite B (unten im Plan) = Osten, y=11.91: Traufseite A = Westen)
    z = Höhe, ±0.00 = OKFF EG
Die Himmelsrichtungen sind aus dem Vergleich Fotos/Plan abgeleitet (Plan hat keinen Nordpfeil).
"""
import bpy
import bmesh
import math
import os
import sys
from mathutils import Vector

# ---------------------------------------------------------------------------
# Maße aus der Zeichnung
# ---------------------------------------------------------------------------
L = 18.10            # Länge
W = 11.91            # Tiefe
T_EG = 0.41          # Außenwand EG / Giebel
T_DG = 0.25          # Drempelwand (Traufseiten DG)
YC = W / 2           # Firstlinie

Z_KG = -1.93         # OKF KG
Z_EG = 0.00          # OKFF EG
Z_DG = 3.30          # OKFF DG
Z_DREMPEL = 4.40     # OK Drempel
Z_SB = 6.12          # OKF Spitzboden
Z_FIRST = 10.78      # First (Oberkante Dachhaut)
ROOF_T = 0.27        # Dachpaket, vertikal gemessen (≈0.19 m rechtwinklig bei 45°)
OVH_EAVE = 0.60      # Dachüberstand Traufe (horizontal)
OVH_VERGE = 0.30     # Dachüberstand Ortgang
Z_GROUND = -0.12     # Gelände (aus Schnitt abgegriffen)
Z_FOUND = Z_KG - 0.20

ROOT = os.path.dirname(os.path.abspath(__file__))


def roof_top(y):
    return Z_FIRST - abs(y - YC)


def roof_under(y):
    return Z_FIRST - ROOF_T - abs(y - YC)


# ---------------------------------------------------------------------------
# Szene leeren
# ---------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.length_unit = 'METERS'


def collection(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or scene.collection).children.link(c)
    return c


C_WALLS = collection("Aussenwaende")
C_OPEN = collection("Fenster_Tueren")
C_DETAIL = collection("Fassadendetails")
C_ROOF = collection("Dach")
C_SLABS = collection("Decken")
C_DRAIN = collection("Entwaesserung")
C_SITE = collection("Gelaende")
C_CAM = collection("Kameras_Licht")
C_CUT = collection("_Schnittkoerper")

# ---------------------------------------------------------------------------
# Materialien
# ---------------------------------------------------------------------------


def _bsdf(mat):
    nt = mat.node_tree
    return nt, nt.nodes["Principled BSDF"]


def mat_plain(name, color, rough=0.6, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt, b = _bsdf(m)
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    m.diffuse_color = (*color, 1)
    return m


def mat_pattern(name, c1, c2, mortar, brick_w, row_h, mortar_size, uv_mode, rough=0.85, bump=0.4):
    """Prozedurales Mauerwerk/Ziegel über Weltkoordinaten.
    uv_mode 'wall': u = x + y, v = z  (funktioniert für Wände in x- und y-Richtung)
    uv_mode 'roof': u = x, v = z      (Ziegelreihen horizontal auf der Dachfläche)"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt, b = _bsdf(m)
    N, Lk = nt.nodes, nt.links
    geo = N.new("ShaderNodeNewGeometry")
    sep = N.new("ShaderNodeSeparateXYZ")
    Lk.new(geo.outputs["Position"], sep.inputs[0])
    comb = N.new("ShaderNodeCombineXYZ")
    if uv_mode == 'wall':
        add = N.new("ShaderNodeMath")
        add.operation = 'ADD'
        Lk.new(sep.outputs[0], add.inputs[0])
        Lk.new(sep.outputs[1], add.inputs[1])
        Lk.new(add.outputs[0], comb.inputs[0])
    else:
        Lk.new(sep.outputs[0], comb.inputs[0])
    Lk.new(sep.outputs[2], comb.inputs[1])
    br = N.new("ShaderNodeTexBrick")
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = brick_w
    br.inputs["Row Height"].default_value = row_h
    br.inputs["Mortar Size"].default_value = mortar_size
    br.inputs["Color1"].default_value = (*c1, 1)
    br.inputs["Color2"].default_value = (*c2, 1)
    br.inputs["Mortar"].default_value = (*mortar, 1)
    br.offset = 0.5
    Lk.new(comb.outputs[0], br.inputs["Vector"])
    # leichte Farbvariation
    noise = N.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    Lk.new(comb.outputs[0], noise.inputs["Vector"])
    mix = N.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mix.inputs["Factor"].default_value = 0.25
    Lk.new(br.outputs["Color"], mix.inputs["A"])
    Lk.new(noise.outputs["Color"], mix.inputs["B"])
    Lk.new(mix.outputs["Result"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = bump
    bp.inputs["Distance"].default_value = 0.01
    bp.invert = True          # Fac = 1 in der Fuge -> Fuge liegt tiefer
    Lk.new(br.outputs["Fac"], bp.inputs["Height"])
    Lk.new(bp.outputs["Normal"], b.inputs["Normal"])
    m.diffuse_color = (*c1, 1)
    return m


MORTAR = (0.07, 0.07, 0.07)     # Fugen dunkelgrau
M_BRICK = mat_pattern("Klinker", (0.21, 0.058, 0.038), (0.13, 0.042, 0.032), MORTAR,
                      0.25, 0.077, 0.012, 'wall')
M_ARCH = mat_pattern("Klinker_Bogen", (0.40, 0.13, 0.07), (0.33, 0.10, 0.06), MORTAR,
                     0.08, 0.25, 0.010, 'wall')
M_ROOF = mat_pattern("Dachziegel", (0.15, 0.042, 0.028), (0.11, 0.032, 0.022), (0.08, 0.03, 0.02),
                     0.24, 0.235, 0.008, 'roof', rough=0.7, bump=0.6)
M_SLATE = mat_pattern("Schiefer", (0.050, 0.055, 0.065), (0.035, 0.040, 0.048), (0.015, 0.016, 0.018),
                      0.25, 0.10, 0.004, 'wall', rough=0.45, bump=0.5)   # Bekleidung der Schleppgaube
M_PLASTER = mat_plain("Putz_Gesims", (0.52, 0.50, 0.44), 0.8)
M_WHITE = mat_plain("Rahmen_weiss", (0.85, 0.85, 0.84), 0.4)
M_GLASS = mat_plain("Glas", (0.015, 0.018, 0.02), 0.02)
M_GLASS.node_tree.nodes["Principled BSDF"].inputs["IOR"].default_value = 1.52
M_GLASS.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 1.0
M_SILL = mat_plain("Fensterbank", (0.38, 0.37, 0.35), 0.7)
M_WOOD_DOOR = mat_plain("Haustuer_Holz", (0.20, 0.10, 0.05), 0.5)
M_WOOD = mat_plain("Holz_Dachuntersicht", (0.18, 0.11, 0.07), 0.8)
M_VERGE = mat_plain("Ortgangbrett", (0.42, 0.42, 0.41), 0.6)
M_ZINC = mat_plain("Zink", (0.55, 0.57, 0.58), 0.35, 0.8)
M_VELUX = mat_plain("Dachfenster_Rahmen", (0.10, 0.10, 0.11), 0.5)
M_CONCRETE = mat_plain("Beton", (0.45, 0.45, 0.44), 0.9)
M_SLAB = mat_plain("Decke", (0.6, 0.6, 0.6), 0.9)
M_GRASS = mat_plain("Rasen", (0.08, 0.16, 0.05), 0.9)


def _grass_detail(m):
    nt = m.node_tree
    N, Lk = nt.nodes, nt.links
    b = N["Principled BSDF"]
    big = N.new("ShaderNodeTexNoise")
    big.inputs["Scale"].default_value = 0.15
    big.inputs["Detail"].default_value = 6
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.018, 0.045, 0.010, 1)
    ramp.color_ramp.elements[1].color = (0.050, 0.100, 0.020, 1)
    Lk.new(big.outputs["Fac"], ramp.inputs["Fac"])
    Lk.new(ramp.outputs["Color"], b.inputs["Base Color"])
    fine = N.new("ShaderNodeTexNoise")
    fine.inputs["Scale"].default_value = 60
    fine.inputs["Detail"].default_value = 4
    bp = N.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.6
    Lk.new(fine.outputs["Fac"], bp.inputs["Height"])
    Lk.new(bp.outputs["Normal"], b.inputs["Normal"])


_grass_detail(M_GRASS)
M_CUT = mat_plain("Schnittkoerper", (1, 0, 0), 0.5)

# ---------------------------------------------------------------------------
# Geometrie-Helfer
# ---------------------------------------------------------------------------


def P(face, u, d, z):
    """Fassaden-Lokalkoordinaten -> Welt.
    u = Position entlang der Fassade, d = Tiefe ab Außenfläche (positiv = nach innen), z = Höhe."""
    if face == 'B':      # y = 0, Traufseite B (Ost)
        return Vector((u, d, z))
    if face == 'A':      # y = W, Traufseite A (West)
        return Vector((u, W - d, z))
    if face == 'S':      # x = 0, linker Giebel (Süd)
        return Vector((d, u, z))
    if face == 'N':      # x = L, rechter Giebel (Nord)
        return Vector((L - d, u, z))
    raise ValueError(face)


class MB:
    """Mesh-Builder: sammelt Geometrie in einem bmesh, Material per Slot-Index."""

    def __init__(self, name, mats):
        self.name = name
        self.mats = mats
        self.bm = bmesh.new()

    def prism(self, face, prof, d0, d1, mi=0):
        """Profil (u, z) auf Fassade, extrudiert über Tiefe d0..d1."""
        bm = self.bm
        a = [bm.verts.new(P(face, u, d0, z)) for (u, z) in prof]
        b = [bm.verts.new(P(face, u, d1, z)) for (u, z) in prof]
        n = len(prof)
        fs = [bm.faces.new(list(reversed(a))), bm.faces.new(b)]
        for i in range(n):
            j = (i + 1) % n
            fs.append(bm.faces.new([a[i], a[j], b[j], b[i]]))
        for f in fs:
            f.material_index = mi
        return fs

    def box(self, face, u0, u1, d0, d1, z0, z1, mi=0):
        return self.prism(face, [(u0, z0), (u1, z0), (u1, z1), (u0, z1)], d0, d1, mi)

    def wbox(self, x0, x1, y0, y1, z0, z1, mi=0):
        return self.box('B', x0, x1, y0, y1, z0, z1, mi)

    def xprism(self, prof_yz, x0, x1, mi=0):
        """Profil (y, z), extrudiert entlang x."""
        return self.prism('S', prof_yz, x0, x1, mi)

    def cyl(self, p1, p2, r, seg=12, mi=0):
        p1, p2 = Vector(p1), Vector(p2)
        axis = (p2 - p1).normalized()
        ref = Vector((0, 0, 1)) if abs(axis.z) < 0.9 else Vector((1, 0, 0))
        e1 = axis.cross(ref).normalized()
        e2 = axis.cross(e1).normalized()
        bm = self.bm
        ring = []
        for p in (p1, p2):
            ring.append([bm.verts.new(p + r * (math.cos(t) * e1 + math.sin(t) * e2))
                         for t in (2 * math.pi * i / seg for i in range(seg))])
        a, b = ring
        fs = [bm.faces.new(list(reversed(a))), bm.faces.new(b)]
        for i in range(seg):
            j = (i + 1) % seg
            fs.append(bm.faces.new([a[i], a[j], b[j], b[i]]))
        for f in fs:
            f.material_index = mi

    def finish(self, coll, smooth=False):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        coll.objects.link(ob)
        return ob


def arc_profile(u0, u1, z_base, rise, thick, n=14):
    """Segmentbogen (Stichbogen) als Profil: innerer Bogen von u0..u1 auf z_base, Stich rise."""
    c = u1 - u0
    R = (c * c / 4 + rise * rise) / (2 * rise)
    um = (u0 + u1) / 2
    zc = z_base + rise - R
    a0 = math.atan2(z_base - zc, u0 - um)
    a1 = math.atan2(z_base - zc, u1 - um)
    if a0 < 0:                                 # Halbkreis: Rundung auf -pi würde den Bogen nach unten klappen
        a0 += 2 * math.pi
    inner = [(um + R * math.cos(a0 + (a1 - a0) * i / n), zc + R * math.sin(a0 + (a1 - a0) * i / n))
             for i in range(n + 1)]
    outer = [(um + (R + thick) * math.cos(a0 + (a1 - a0) * i / n),
              zc + (R + thick) * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]
    return inner + list(reversed(outer))


def seg_arc(u0, u1, zb, rise, n=16):
    """Punkte eines Segmentbogens von (u0, zb) über den Scheitel nach (u1, zb)."""
    c = u1 - u0
    R = (c * c / 4 + rise * rise) / (2 * rise)
    um, zc = (u0 + u1) / 2, zb + rise - R
    a0 = math.atan2(zb - zc, u0 - um)
    a1 = math.atan2(zb - zc, u1 - um)
    if a0 < 0:
        a0 += 2 * math.pi
    return [(um + R * math.cos(a0 + (a1 - a0) * i / n), zc + R * math.sin(a0 + (a1 - a0) * i / n))
            for i in range(n + 1)]


def arch_ring(u0, u1, zb, rise, t):
    """Bogenband der Stärke t: außen (u0..u1, Stich rise), innen um t eingerückt."""
    return seg_arc(u0, u1, zb, rise) + list(reversed(seg_arc(u0 + t, u1 - t, zb, rise - t)))


def arched_opening(u0, u1, z0, z1, rise):
    """Öffnung mit geradem Sturz ersetzt durch Segmentbogen (Kämpferlinie z1)."""
    return [(u0, z0), (u1, z0)] + list(reversed(seg_arc(u0, u1, z1, rise)))


def circle_profile(uc, zc, r, n=24):
    return [(uc + r * math.cos(2 * math.pi * i / n), zc + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


# ---------------------------------------------------------------------------
# Außenwände
# ---------------------------------------------------------------------------
walls = {}

mb = MB("Wand_A_EG", [M_BRICK])           # Traufseite A (West), EG + KG
mb.wbox(T_EG, L - T_EG, W - T_EG, W, Z_FOUND, Z_DG)
walls['A_EG'] = (mb.finish(C_WALLS), T_EG)

mb = MB("Wand_B_EG", [M_BRICK])           # Traufseite B (Ost), EG + KG
mb.wbox(T_EG, L - T_EG, 0, T_EG, Z_FOUND, Z_DG)
walls['B_EG'] = (mb.finish(C_WALLS), T_EG)

# Drempelwände (25 cm, außenbündig), Oberkante folgt Dachunterseite (inkl. Fußpfette)
mb = MB("Wand_A_Drempel", [M_BRICK])
mb.xprism([(W - T_DG, Z_DG), (W, Z_DG), (W, roof_under(W)), (W - T_DG, roof_under(W - T_DG))], T_EG, L - T_EG)
walls['A_DG'] = (mb.finish(C_WALLS), T_DG)

mb = MB("Wand_B_Drempel", [M_BRICK])
mb.xprism([(0, Z_DG), (T_DG, Z_DG), (T_DG, roof_under(T_DG)), (0, roof_under(0))], T_EG, L - T_EG)
walls['B_DG'] = (mb.finish(C_WALLS), T_DG)

gable_prof = [(0, Z_FOUND), (W, Z_FOUND), (W, roof_under(W)), (YC, roof_under(YC)), (0, roof_under(0))]
mb = MB("Giebel_Sued", [M_BRICK])
mb.prism('S', gable_prof, 0, T_EG)
walls['S'] = (mb.finish(C_WALLS), T_EG)

mb = MB("Giebel_Nord", [M_BRICK])
mb.prism('N', gable_prof, 0, T_EG)
walls['N'] = (mb.finish(C_WALLS), T_EG)

cutters = {k: MB("Cut_" + k, [M_CUT]) for k in walls}


def wall_key(face, z1):
    if face in 'AB':
        return face + ('_EG' if z1 <= Z_DG + 0.01 else '_DG')
    return face


# ---------------------------------------------------------------------------
# Öffnungen (Fenster / Türen)
# ---------------------------------------------------------------------------
# Eintrag: (Fassade, u0, u1, z0, z1, Art, Optionen)
#   Art: 'win' Fenster, 'door' Tür (Holz, Glasausschnitt oben), 'gdoor' Glastür weiß,
#        'patio' zweiflügelige Terrassentür, 'vent' runde Lüftungsöffnung (halb=True: Halbrund),
#        'blind' zugemauerte Öffnung (Nische, tief = Nischentiefe, 0 = bündig)
#   Optionen: arch = Stichbogen aus Klinker, surround = Putzfasche, sill = Fensterbank
#             stich = Stichhöhe des Klinkerbogens, sturz = gerader Klinkersturz (Zahl = Höhe),
#             kbank = Sohlbank aus Klinker-Rollschicht
EGW = (0.90, 2.40)        # EG-Fenster Brüstung / Sturz (nicht bemaßt -> geschätzt)
DRW = (3.40, 4.05)        # kleine Drempelfenster Traufseite
BR3 = 3 * 0.077           # drei Steinreihen
EGW_T = (EGW[0] - BR3, EGW[1] - BR3)   # EG-Fenster, drei Schichten tiefer
ND = dict(mull=False, trans=False)
NEG = (1.30, 2.50)        # Nordgiebel EG-Fenster (Foto)
SEG_TOP = 2.20            # Sturzhöhe Süd-EG (Foto)
NEG_TOP = 2.52            # Scheitel der Bogenöffnungen Nord-EG     # ohne jede Teilung
# --- Traufseite A (West): zwei Varianten, Umschalten mit --west=plan / --west=foto (Standard: foto)
WEST = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--west=")), "foto")
WEST_PLAN = [                 # Grundriss-Werte (Stand v0.1)
    ('A', 4.50, 6.19, *EGW, 'win', dict(arch=True, mull=True, trans=False)),     # Küche, zweiteilig
    ('A', 7.50, 8.10, 1.30, 2.40, 'win', dict(arch=True, **ND)),     # Speisekammer
    ('A', 9.09, 10.30, 1.20, 2.40, 'win', dict(arch=True, **ND)),    # Bad
    ('A', 11.29, 12.39, *EGW_T, 'win', dict(arch=True, **ND)),       # Schlafzimmer
    ('A', 14.20, 15.40, *EGW_T, 'win', dict(arch=True, **ND)),       # Schneiderei
    ('A', 11.01, 11.60, *DRW, 'win', dict(**ND)),                    # DG Abstellraum
]
# westseite.jpeg (Blick vom Südende nach Norden): Fluchtpunkt aus Schichtgefälle (Schichtmaß ∝ x - xv),
# Längen projektiv über die Küche (Plan 4,50-6,19; Kontrolle: Brennweite iPhone 26 mm -> g·k passt auf 8 %),
# die fernen Öffnungen liegen im Rahmen der Messgenauigkeit auf den Plan-Achsen -> Plan-Achsen beibehalten.
# Höhen über Schichtzählung (0,077 m), Bezug Sockeloberkante = ±0,00 (Kontrolle: Wandkopf ≈ 4,5 m)
WK = (1.35, 2.60)             # Küche Brüstung / Sturz; alle EG-Stürze auf einer Höhe
ZN = dict(sturz=0.077, **ND)  # Fenster mit Sturz aus einer Ziegelreihe und Fensterbank
WEST_FOTO = [
    ('A', 4.50, 6.19, *WK, 'win', dict(sturz=0.077, mull=True, trans=False)),   # Küche, zweiteilig
    ('A', 7.50, 8.10, 1.55, WK[1], 'win', ZN),     # Speisekammer
    ('A', 9.09, 10.30, WK[0], WK[1], 'win', ZN),   # Bad
    ('A', 11.29, 12.39, 1.20, WK[1], 'win', ZN),   # Schlafzimmer
    ('A', 14.20, 15.40, 1.20, WK[1], 'win', ZN),   # Schneiderei
    # Drempel: Reihe hoher Nischen dicht unter der Traufe (weiter nördlich im Traufschatten nicht erkennbar)
    ('A', 4.33, 5.25, 3.55, 4.30, 'blind', dict(tief=0.10)),
    ('A', 6.69, 7.29, 3.55, 4.30, 'blind', dict(tief=0.10)),
    ('A', 8.46, 9.15, 3.55, 4.30, 'blind', dict(tief=0.10)),
    ('A', 11.01, 11.60, 3.55, 4.30, 'win', dict(**ND)),   # DG Abstellraum: dunkel, vermutlich verglast
]
XP_WEST_SUED = 2.25 if WEST == "foto" else 0.30    # Fallrohr West, Südende (Foto: ca. 2,2 m vom Giebel)
OPENINGS = (WEST_FOTO if WEST == "foto" else WEST_PLAN) + [
    # --- Traufseite B (Ost)
    # Lage und Größe aus ostseite.jpeg: Fluchtpunkt aus Rohr/Traufe, Höhen über Ziegelschicht 0,077 m
    # (Bezug Gelände), Längen projektiv über die Plan-Achsen (Kontrolle: Kopfraster 0,12–0,13 m)
    ('B', 4.76, 6.76, 1.15, 2.20, 'win', dict(sturz=0.24, mull=True, trans=False)),   # zweiteilig, Grenadiersturz
    ('B', 8.33, 9.05, 1.25, 2.28, 'win', dict(sturz=0.24, **ND)),     # (im Plan Tür)
    ('B', 10.27, 11.07, 1.05, 2.09, 'win', dict(arch=True, stich=0.10, **ND)),        # Küche, drei Schichten tiefer
    ('B', 15.03, 15.86, 1.25, 2.28, 'win',
     dict(arch=True, stich=0.14, sill=False, kbank=True, mull=False, trans=False, grid=(2, 3))),  # 6 Sprossenfelder
    ('B', 13.54, 14.72, 0.0, 1.80, 'blind', dict(tief=0, arch=True, stich=0.10)),     # zugemauerte Tür, Bogen sichtbar
    ('B', 4.69, 5.74, 3.05, 3.80, 'blind', dict(kbank=True)),        # zugemauerte DG-Fenster (Nischen)
    ('B', 7.20, 8.37, 3.05, 3.80, 'blind', dict(kbank=True)),
    ('B', 10.80, 11.47, 3.40, 4.10, 'win', dict(mull=True, trans=False, sill=False, kbank=True)),  # DG, zweiteilig
    ('B', 13.94, 14.50, 3.42, 4.24, 'win', dict(**ND)),              # DG
    # --- Giebel Süd (x = 0)
    # Lage und Größe aus südseite.jpeg (Homographie aus Fluchtpunkten, Maßstab über Ziegelschicht 0,077 m)
    # EG: gerade Stürze auf 2,20 m, bodentiefe Elemente zweiflügelig
    ('S', 8.51, 10.15, 0.0, SEG_TOP, 'patio', dict(sturz=True)),   # zweiflügelig
    ('S', 5.08, 7.22, 0.55, SEG_TOP, 'win', dict(sturz=True, **ND)),           # einteilig, tiefe Brüstung
    ('S', 2.18, 3.79, 0.0, SEG_TOP, 'patio', dict(sturz=True)),     # zweiflügelig
    # OG: vier gleich große Rechteckfenster mit flachem Zierbogen, symmetrisch zur Giebelachse (±0,675 / ±2,715 m)
    ('S', YC + 2.715 - 0.375, YC + 2.715 + 0.375, 4.05, 5.45, 'win', dict(arch=True, stich=0.08, **ND)),
    ('S', YC + 0.675 - 0.375, YC + 0.675 + 0.375, 4.05, 5.45, 'win', dict(arch=True, stich=0.08, **ND)),
    ('S', YC - 0.675 - 0.375, YC - 0.675 + 0.375, 4.05, 5.45, 'win', dict(arch=True, stich=0.08, **ND)),
    ('S', YC - 2.715 - 0.375, YC - 2.715 + 0.375, 4.05, 5.45, 'win', dict(arch=True, stich=0.08, **ND)),
    # Spitzboden: Achsen ±0,60 m, Rechteckfenster mit flachem Zierbogen
    ('S', YC - 0.90, YC - 0.30, 6.75, 7.75, 'win', dict(arch=True, stich=0.08, **ND)),
    ('S', YC + 0.30, YC + 0.90, 6.75, 7.75, 'win', dict(arch=True, stich=0.08, **ND)),
    ('S', YC - 0.22, YC + 0.22, 9.20, 9.42, 'vent', dict(halb=True)),  # Halbrund unter dem First (Foto)
    # --- Giebel Nord (x = 18.10)
    # EG nach Foto (perspektivisch entzerrt): Stürze/Scheitel ca. 4 Schichten unter dem Putzband,
    # Brüstung ca. 1,30 m; linkes Fenster und Haustür mit Segmentbogen
    ('N', 1.55, 2.29, NEG[0], NEG_TOP - 0.25 * 0.74, 'win', dict(arch=True, rund=True, mull=False, trans=True, grid=(2, 1))),
    ('N', 3.72, 4.73, 0.0, NEG_TOP - 0.25 * 1.01, 'door', dict(arch=True, rund=True)),   # Hauseingang
    ('N', 6.065, 7.065, *NEG, 'win', dict(arch=True, **ND)),         # gleich groß wie das rechte
    ('N', 8.785, 9.785, *NEG, 'win', dict(arch=True, **ND)),
    # OG: vier gleich große Fenster, symmetrisch zur Giebelachse (äußere Achsen ±3,55 m lt. Foto), Stichbogen
    ('N', YC - 3.55 - 0.425, YC - 3.55 + 0.425, 4.00, 5.30, 'win', dict(surround=True, rund=True, mull=False, trans=True)),
    ('N', W - 7.175, W - 6.325, 4.00, 5.30, 'win', dict(surround=True, rund=True, mull=False, trans=True)),
    ('N', W - 5.575, W - 4.725, 4.00, 5.30, 'win', dict(surround=True, rund=True, mull=False, trans=True)),
    ('N', YC + 3.55 - 0.425, YC + 3.55 + 0.425, 4.00, 5.30, 'win', dict(surround=True, rund=True, mull=False, trans=True)),
    ('N', 4.835, 5.485, 6.70, 7.75, 'win', dict(surround=True, rund=True, trans=True)),  # Spitzboden: Achsen
    ('N', 6.435, 7.085, 6.70, 7.75, 'win', dict(surround=True, rund=True, trans=True)),  # über den mittleren OG-F.
    ('N', 5.73, 6.18, 8.85, 9.30, 'win', dict(surround=True, rund=True, vbars=2)),
]

FW = 0.065          # Rahmenbreite
FD0, FD1 = 0.09, 0.16   # Rahmen-Tiefenlage (ab Außenfläche)
GD0, GD1 = 0.12, 0.13   # Glasebene

counter = {}
for (face, u0, u1, z0, z1, kind, opt) in OPENINGS:
    key = wall_key(face, z1)
    wall_ob, t = walls[key]
    cut = cutters[key]
    w, h = u1 - u0, z1 - z0
    counter[face] = counter.get(face, 0) + 1
    name = {"win": "Fenster", "door": "Tuer", "gdoor": "Tuer", "patio": "Terrassentuer", "vent": "Lueftung", "blind": "Blende"}[kind]
    mb = MB(f"{name}_{face}_{counter[face]:02d}", [M_WHITE, M_GLASS, M_SILL, M_WOOD_DOOR, M_ARCH, M_PLASTER])

    if kind == 'vent' and opt.get('halb'):     # Halbrund: Unterkante z0 = Kämpfer des Zierbogens
        r = w / 2
        prof = seg_arc(u0, u1, z0, r, 24)
        cut.prism(face, prof, -0.2, t + 0.2)
        mb.prism(face, prof, 0.15, 0.17, mi=3)
        mb.prism(face, arc_profile(u0 - 0.06, u1 + 0.06, z0, r + 0.06, 0.12), -0.015, 0.0, mi=4)
        mb.finish(C_OPEN)
        continue
    if kind == 'vent':
        r = w / 2
        cut.prism(face, circle_profile((u0 + u1) / 2, (z0 + z1) / 2, r), -0.2, t + 0.2)
        mb.prism(face, circle_profile((u0 + u1) / 2, (z0 + z1) / 2, r), 0.15, 0.17, mi=3)
        mb.prism(face, arc_profile(u0 - 0.06, u1 + 0.06, (z0 + z1) / 2, r + 0.06, 0.12), -0.015, 0.0, mi=4)
        mb.finish(C_OPEN)
        continue

    rund = opt.get('rund', False)
    rise = 0.25 * w if rund else 0.0
    if kind == 'blind':                        # flache Nische, ggf. über EG- und DG-Wand
        d = opt.get('tief', 0.04)
        if d > 0:
            for k in ((face + '_EG', face + '_DG') if face in 'AB' else (face,)):
                cutters[k].box(face, u0, u1, -0.2, d, z0, z1)
    elif rund:
        cut.prism(face, arched_opening(u0, u1, z0, z1, rise), -0.2, t + 0.2)
    else:
        cut.box(face, u0, u1, -0.2, t + 0.2, z0, z1)

    if kind == 'win':
        # Blendrahmen
        mb.box(face, u0, u1, FD0, FD1, z0, z0 + FW)
        if rund:
            mb.prism(face, arch_ring(u0, u1, z1, rise, FW), FD0, FD1)
        else:
            mb.box(face, u0, u1, FD0, FD1, z1 - FW, z1)
        zp1 = z1 if rund else z1 - FW
        mb.box(face, u0, u0 + FW, FD0, FD1, z0 + FW, zp1)
        mb.box(face, u1 - FW, u1, FD0, FD1, z0 + FW, zp1)
        if opt.get('mull', w > 1.0):          # Mittelpfosten
            um = (u0 + u1) / 2
            mb.box(face, um - 0.04, um + 0.04, FD0 + 0.004, FD1 - 0.004, z0 + FW, z1 + rise - 0.02)
        zg1 = z1 - FW                          # Oberkante des unteren Glasfelds
        if opt.get('trans', h > 1.3):         # Kämpfer (Oberlicht)
            zk = z1 - (0.15 if rund else 0.42)
            mb.box(face, u0 + FW, u1 - FW, FD0 + 0.002, FD1 - 0.002, zk - 0.035, zk + 0.035)
            zg1 = zk - 0.035
        if opt.get('grid'):                    # Sprossen im (unteren) Glasfeld
            cols, rows = opt['grid']
            ga, gb, za = u0 + FW, u1 - FW, z0 + FW
            for i in range(1, cols):
                uc = ga + (gb - ga) * i / cols
                mb.box(face, uc - 0.016, uc + 0.016, FD0 + 0.01, GD0, za, zg1)
            for j in range(1, rows):
                zc = za + (zg1 - za) * j / rows
                mb.box(face, ga, gb, FD0 + 0.012, GD0 - 0.002, zc - 0.016, zc + 0.016)
        def z_top(u):                          # Oberkante der Öffnung an Stelle u (Bogen oder Sturz)
            if not rund:
                return z1 - FW
            R = (w * w / 4 + rise * rise) / (2 * rise)
            return z1 + rise - R + math.sqrt(max(R * R - (u - (u0 + u1) / 2) ** 2, 0.0)) - 0.01
        def vbars(n, za, top=None):            # senkrechte Sprossen, n Felder, von za bis Oberkante
            ga, gb = u0 + FW, u1 - FW
            for i in range(1, n):
                uc = ga + (gb - ga) * i / n
                mb.box(face, uc - 0.016, uc + 0.016, FD0 + 0.012, GD0 - 0.002, za,
                       z_top(uc) if top is None else top)
        if opt.get('tgrid') and opt.get('trans', h > 1.3):   # Sprossen im Oberlicht
            vbars(opt['tgrid'], zk + 0.035)
        if opt.get('vbars'):                   # durchgehende senkrechte Sprossen
            vbars(opt['vbars'], z0 + FW)
        if rund:
            mb.prism(face, arched_opening(u0, u1, z0, z1, rise), GD0, GD1, mi=1)
        else:
            mb.box(face, u0, u1, GD0, GD1, z0, z1, mi=1)
        # Fensterbank außen
        if opt.get('sill', True):
            mb.box(face, u0 - 0.04, u1 + 0.04, -0.06, FD0, z0 - 0.06, z0, mi=2)

    elif kind in ('door', 'gdoor'):
        mb.box(face, u0, u0 + FW, FD0, FD1, z0, z1 - FW)
        mb.box(face, u1 - FW, u1, FD0, FD1, z0, z1 - FW)
        mb.box(face, u0, u1, FD0, FD1, z1 - FW, z1)
        if rund:                               # Bogenfeld über dem Kämpfer: Rahmen + Glas
            mb.prism(face, arch_ring(u0, u1, z1, rise, FW), FD0, FD1, mi=3 if kind == 'door' else 0)
            mb.prism(face, seg_arc(u0, u1, z1, rise), GD0, GD1, mi=1)
        leaf = 3 if kind == 'door' else 0
        a0, a1, b1 = u0 + FW, u1 - FW, z1 - FW
        # Blatt: unten geschlossen, oben Glas mit Friesen
        mb.box(face, a0, a1, 0.11, 0.15, z0, z0 + 1.0, mi=leaf)
        mb.box(face, a0, a0 + 0.11, 0.11, 0.15, z0 + 1.0, b1 - 0.11, mi=leaf)
        mb.box(face, a1 - 0.11, a1, 0.11, 0.15, z0 + 1.0, b1 - 0.11, mi=leaf)
        mb.box(face, a0, a1, 0.11, 0.15, b1 - 0.11, b1, mi=leaf)
        mb.box(face, a0 + 0.11, a1 - 0.11, 0.125, 0.135, z0 + 1.0, b1 - 0.11, mi=1)
        # Stufe
        mb.box(face, u0 - 0.15, u1 + 0.15, -0.40, 0.0, Z_GROUND - 0.05, z0, mi=2)

    elif kind == 'patio':
        um = (u0 + u1) / 2
        mb.box(face, u0, u1, FD0, FD1, z0, z0 + 0.10)
        mb.box(face, u0, u1, FD0, FD1, z1 - FW, z1)
        mb.box(face, u0, u0 + FW, FD0, FD1, z0 + 0.10, z1 - FW)
        mb.box(face, u1 - FW, u1, FD0, FD1, z0 + 0.10, z1 - FW)
        # zwei Flügel mit eigenem Flügelrahmen, Stulp in der Mitte
        SW, za, zb = 0.075, z0 + 0.10, z1 - FW
        for a, b in ((u0 + FW, um - 0.003), (um + 0.003, u1 - FW)):
            mb.box(face, a, b, FD0 - 0.01, FD1 - 0.02, za, za + SW)
            mb.box(face, a, b, FD0 - 0.01, FD1 - 0.02, zb - SW, zb)
            mb.box(face, a, a + SW, FD0 - 0.01, FD1 - 0.02, za + SW, zb - SW)
            mb.box(face, b - SW, b, FD0 - 0.01, FD1 - 0.02, za + SW, zb - SW)
        zg = z0 + 1.05                         # Griff am rechten Flügel
        mb.box(face, um + 0.02, um + 0.05, FD0 - 0.04, FD0 - 0.01, zg - 0.08, zg + 0.04, mi=2)
        mb.box(face, u0, u1, GD0, GD1, z0, z1, mi=1)
        mb.box(face, u0 - 0.15, u1 + 0.15, -0.40, 0.0, Z_GROUND - 0.05, z0, mi=2)

    # Stichbogen aus Klinker über der Öffnung
    if opt.get('arch'):
        if rund:                               # Rollschicht konzentrisch zur Bogenöffnung
            mb.prism(face, arc_profile(u0, u1, z1, rise, 0.20), -0.015, 0.0, mi=4)
        else:
            ra = opt.get('stich', 0.08 + 0.05 * w)
            mb.prism(face, arc_profile(u0 - 0.06, u1 + 0.06, z1, ra, 0.20), -0.015, 0.0, mi=4)
    # gerader Sturz: helle Klinker-Rollschicht (Süd-EG)
    if opt.get('sturz'):
        hs = 0.10 if opt['sturz'] is True else opt['sturz']
        mb.box(face, u0 - 0.10, u1 + 0.10, -0.015, 0.0, z1, z1 + hs, mi=4)
    # Sohlbank aus Klinker-Rollschicht (Ost)
    if opt.get('kbank'):
        mb.box(face, u0 - 0.06, u1 + 0.06, -0.08, 0.0 if kind == 'blind' else FD0, z0 - 0.16, z0, mi=4)
    # Fensterbank in einer Nische (zugemauertes Fenster, West)
    if kind == 'blind' and opt.get('sill'):
        mb.box(face, u0 - 0.04, u1 + 0.04, -0.06, opt.get('tief', 0.04), z0 - 0.06, z0, mi=2)
    # Putzfasche (Nordgiebel OG/Spitzboden)
    if opt.get('surround'):
        s = 0.13
        zb = z0 - 0.06 if kind == 'win' else z0
        if rund:
            mb.box(face, u0 - s, u0, -0.02, 0.0, zb, z1, mi=5)
            mb.box(face, u1, u1 + s, -0.02, 0.0, zb, z1, mi=5)
            mb.prism(face, arch_ring(u0 - s, u1 + s, z1, rise + s, s), -0.02, 0.0, mi=5)
        else:
            mb.box(face, u0 - s, u0, -0.02, 0.0, zb, z1 + s, mi=5)
            mb.box(face, u1, u1 + s, -0.02, 0.0, zb, z1 + s, mi=5)
            mb.box(face, u0, u1, -0.02, 0.0, z1, z1 + s, mi=5)
    mb.finish(C_OPEN)

# Schnittkörper anwenden (Boolean, exakt)
deps = bpy.context.evaluated_depsgraph_get()
for key, (wall_ob, t) in walls.items():
    cmb = cutters[key]
    if not cmb.bm.faces:
        cmb.bm.free()
        continue
    cut_ob = cmb.finish(C_CUT)
    mod = wall_ob.modifiers.new("Oeffnungen", 'BOOLEAN')
    mod.operation = 'DIFFERENCE'
    mod.solver = 'EXACT'
    mod.object = cut_ob
    deps = bpy.context.evaluated_depsgraph_get()
    deps.update()
    ev = wall_ob.evaluated_get(deps)
    new_me = bpy.data.meshes.new_from_object(ev)
    old = wall_ob.data
    wall_ob.modifiers.remove(mod)
    wall_ob.data = new_me
    new_me.name = wall_ob.name
    bpy.data.meshes.remove(old)
    bpy.data.objects.remove(cut_ob)
bpy.data.collections.remove(C_CUT)

# ---------------------------------------------------------------------------
# Fassadendetails
# ---------------------------------------------------------------------------
# Putzband am Nordgiebel in Höhe der DG-Decke (Foto nordseite.jpeg)
mb = MB("Gesimsband_Nord", [M_PLASTER])
mb.box('N', -0.03, W + 0.03, -0.03, 0.0, 2.85, 3.35)
mb.finish(C_DETAIL)

# Hausnummer 6 rechts neben der Haustür (Nord): weiße Ziffer auf blauem Emailleschild, 10 x 10 cm
M_ENAMEL = mat_plain("Emaille_blau", (0.01, 0.05, 0.28), 0.25)
M_NUMWHITE = mat_plain("Emaille_weiss", (0.88, 0.88, 0.86), 0.25)
un, zn = 4.73 + 0.27, 2.40          # rechts neben dem Türbogen, auf Scheitelhöhe (Foto)
mb = MB("Hausnummer_Schild", [M_ENAMEL, M_NUMWHITE])
mb.box('N', un - 0.05, un + 0.05, -0.012, 0.0, zn - 0.05, zn + 0.05)
e, k = 0.006, 0.004      # weißer Rand (Breite, Abstand zum Schildrand)
for (a, b, c, d) in ((-0.05 + k, 0.05 - k, -0.05 + k, -0.05 + k + e), (-0.05 + k, 0.05 - k, 0.05 - k - e, 0.05 - k),
                     (-0.05 + k, -0.05 + k + e, -0.05 + k, 0.05 - k), (0.05 - k - e, 0.05 - k, -0.05 + k, 0.05 - k)):
    mb.box('N', un + a, un + b, -0.0125, -0.012, zn + c, zn + d, mi=1)
mb.finish(C_DETAIL)
cu = bpy.data.curves.new("Hausnummer_6", 'FONT')
cu.body = "6"
cu.size = 0.085
cu.align_x, cu.align_y = 'CENTER', 'CENTER'
cu.extrude = 0.0008
cu.materials.append(M_NUMWHITE)
ob = bpy.data.objects.new("Hausnummer_6", cu)
ob.location = P('N', un, -0.0132, zn)
ob.rotation_euler = (math.pi / 2, 0, math.pi / 2)      # Schriftebene auf Nordfassade, liest von außen
C_DETAIL.objects.link(ob)

# Klassische Wandlaterne links neben der Haustür (Nord)
M_IRON = mat_plain("Eisen_schwarz", (0.015, 0.015, 0.015), 0.45, 0.7)
M_LGLASS = mat_plain("Laternenglas", (0.95, 0.92, 0.85), 0.15)
_lb = M_LGLASS.node_tree.nodes["Principled BSDF"]
_lb.inputs["Transmission Weight"].default_value = 1.0
M_BULB = mat_plain("Leuchtmittel", (1.0, 0.8, 0.5), 0.5)
_bb = M_BULB.node_tree.nodes["Principled BSDF"]
_bb.inputs["Emission Color"].default_value = (1.0, 0.62, 0.28, 1)
_bb.inputs["Emission Strength"].default_value = 12.0
ul, zl = (2.29 + 3.72) / 2, 2.25    # Laternenachse mittig zwischen Fenster und Tür, hoch (Foto) / Unterkante Körper
dl = -0.22                          # Abstand Achse vor der Wand
mb = MB("Wandlaterne", [M_IRON, M_LGLASS, M_BULB])
mb.box('N', ul - 0.05, ul + 0.05, -0.02, 0.0, zl - 0.30, zl + 0.02)        # Wandplatte
mb.box('N', ul - 0.012, ul + 0.012, dl - 0.02, -0.02, zl - 0.04, zl - 0.015)  # Ausleger
mb.cyl(P('N', ul, -0.02, zl - 0.26), P('N', ul, dl + 0.02, zl - 0.035), 0.008, 8)   # Strebe
mb.box('N', ul - 0.085, ul + 0.085, dl - 0.085, dl + 0.085, zl - 0.015, zl + 0.015)  # Bodenplatte
hb = 0.26
for su in (-1, 1):
    for sd in (-1, 1):
        cu_, cd_ = ul + su * 0.07, dl + sd * 0.07
        mb.box('N', cu_ - 0.008, cu_ + 0.008, cd_ - 0.008, cd_ + 0.008, zl + 0.015, zl + hb)
mb.box('N', ul - 0.066, ul + 0.066, dl - 0.066, dl + 0.066, zl + 0.015, zl + hb, mi=1)   # Glas
mb.box('N', ul - 0.09, ul + 0.09, dl - 0.09, dl + 0.09, zl + hb, zl + hb + 0.02)        # Kranz
bm_ = mb.bm
base = [bm_.verts.new(P('N', ul + a, dl + b, zl + hb + 0.02))
        for (a, b) in ((-0.10, -0.10), (0.10, -0.10), (0.10, 0.10), (-0.10, 0.10))]
apex = bm_.verts.new(P('N', ul, dl, zl + hb + 0.15))
bm_.faces.new(list(reversed(base)))
for i in range(4):
    bm_.faces.new([base[i], base[(i + 1) % 4], apex])
mb.cyl(P('N', ul, dl, zl + hb + 0.14), P('N', ul, dl, zl + hb + 0.20), 0.012, 8)        # Spitze
mb.box('N', ul - 0.022, ul + 0.022, dl - 0.022, dl + 0.022, zl + 0.08, zl + 0.17, mi=2)  # Leuchtmittel
mb.finish(C_DETAIL)

# Gestufte Zierfriese am Südgiebel (Foto südseite.jpeg): zwei Klinker-Rollschichten
mb = MB("Zierfries_Sued", [M_ARCH])
for z in (3.42, 5.95):                                 # untere Höhe nach Foto
    hb = min(YC, Z_FIRST - ROOF_T - z - 0.05)          # an Giebelkontur gekürzt
    ht = min(YC, Z_FIRST - ROOF_T - z - 0.17)
    mb.prism('S', [(YC - hb, z), (YC + hb, z), (YC + ht, z + 0.12), (YC - ht, z + 0.12)], -0.04, 0.0)
mb.finish(C_DETAIL)

# ---------------------------------------------------------------------------
# Decken (innen, vereinfacht)
# ---------------------------------------------------------------------------
mb = MB("Bodenplatte_KG", [M_SLAB])
mb.wbox(T_EG, L - T_EG, T_EG, W - T_EG, Z_KG - 0.20, Z_KG)
mb.finish(C_SLABS)
mb = MB("Decke_ueber_KG", [M_SLAB])
mb.wbox(T_EG, L - T_EG, T_EG, W - T_EG, Z_EG - 0.20, Z_EG)
mb.finish(C_SLABS)
mb = MB("Decke_ueber_EG", [M_SLAB])
mb.wbox(T_EG, L - T_EG, T_EG, W - T_EG, Z_DG - 0.25, Z_DG)
mb.finish(C_SLABS)
# Kehlbalkenlage / Spitzbodenboden: zwischen den Dachflächen
y_sb = abs(YC - (Z_FIRST - ROOF_T - (Z_SB - 0.18)))
mb = MB("Decke_Spitzboden", [M_SLAB])
mb.xprism([(YC - y_sb, Z_SB - 0.18), (YC + y_sb, Z_SB - 0.18),
           (YC + y_sb - 0.18, Z_SB), (YC - y_sb + 0.18, Z_SB)], T_EG, L - T_EG)
mb.finish(C_SLABS)

# ---------------------------------------------------------------------------
# Dach (Satteldach ≈45°)
# ---------------------------------------------------------------------------
X0, X1 = -OVH_VERGE, L + OVH_VERGE
ye_a, ye_b = W + OVH_EAVE, -OVH_EAVE

for side, ye in (('A', ye_a), ('B', ye_b)):
    mb = MB(f"Dachflaeche_{side}", [M_ROOF, M_WOOD])
    fs = mb.xprism([(YC, Z_FIRST), (ye, roof_top(ye)), (ye, roof_top(ye) - ROOF_T), (YC, Z_FIRST - ROOF_T)], X0, X1)
    ob = mb.finish(C_ROOF)
    for p in ob.data.polygons:   # Oberseite Ziegel, Rest Holz
        p.material_index = 0 if p.normal.z > 0.5 else 1

# Firstabdeckung
mb = MB("First", [M_ROOF])
mb.xprism([(YC - 0.17, roof_top(YC - 0.17) + 0.01), (YC, Z_FIRST + 0.13),
           (YC + 0.17, roof_top(YC + 0.17) + 0.01)], X0, X1)
mb.finish(C_ROOF)

# Ortgangbretter (Foto: breites graues Brett am Giebelrand)
for name, xa, xb in (("Ortgang_Sued", X0 - 0.03, X0), ("Ortgang_Nord", X1, X1 + 0.03)):
    mb = MB(name, [M_VERGE])
    for ye in (ye_a, ye_b):
        mb.xprism([(YC, Z_FIRST + 0.05), (ye, roof_top(ye) + 0.05),
                   (ye, roof_top(ye) - 0.32), (YC, Z_FIRST - 0.32)], xa, xb)
    mb.finish(C_ROOF)

# Traufbretter
mb = MB("Traufbretter", [M_VERGE])
for ye, s in ((ye_a, 1), (ye_b, -1)):
    y0, y1 = (ye, ye + 0.03) if s > 0 else (ye - 0.03, ye)
    mb.wbox(X0, X1, y0, y1, roof_top(ye) - ROOF_T - 0.02, roof_top(ye) + 0.02)
mb.finish(C_ROOF)

# Dachflächenfenster: Dachseite B (Ost), nebeneinander
n = Vector((0, -1, 1)).normalized()
for i, (x0, x1) in enumerate(((7.10, 7.89), (8.10, 8.89)), 1):
    ya, yb = 1.40, 0.40                  # Grundrissprojektion
    p1 = Vector((0, ya, roof_top(ya)))
    p2 = Vector((0, yb, roof_top(yb)))
    mb = MB(f"Dachfenster_{i:02d}", [M_VELUX, M_GLASS])
    q = [p1, p2, p2 + 0.08 * n, p1 + 0.08 * n]
    mb.xprism([(v.y, v.z) for v in q], x0, x1, mi=0)
    t = (p2 - p1).normalized()
    g1, g2 = p1 + 0.06 * t, p2 - 0.06 * t
    q = [g1, g2, g2 + 0.09 * n, g1 + 0.09 * n]
    mb.xprism([(v.y, v.z) for v in q], x0 + 0.06, x1 - 0.06, mi=1)
    mb.finish(C_ROOF)

# Schleppgaube auf Dachseite A (West), nach dem Luftbild contrib/schleppgaube.png (nur lokal):
#   Front ca. 1,2 m hinter der Wand, Länge x ≈ 4,9–11,9 (aus der Lage zum Schornstein und den Giebeln),
#   flaches Gaubendach, das kurz unter dem First in die Dachfläche läuft (Nordwange als dunkler Keil).
#   Front und Wangen mit Schiefer bekleidet, drei gleiche Fenster (0,90 m hoch, ohne Sprossen),
#   gleichmäßig verteilt; die Fronthöhe ergibt sich aus den Fenstern.
#   Varianten: --schleppgaube=schlank (Standard: kürzer, höhere Front mit Brüstung, schmalere Fenster),
#              --schleppgaube=flach (erste Fassung, 7 m lang), --schleppgaube=nein (ohne Schleppgaube)
SG_VAR = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--schleppgaube=")), "schlank")
SCHLEPPGAUBE = SG_VAR != "nein"
_SG = {   # Länge (x0, x1), Front hinter der Wand, Fensterbreite, Brüstung, Dicke Gaubendach
    "flach":   dict(x=(4.90, 11.90), back=1.20, wb=1.10, br=0.10, t=0.12, trim=False),
    "schlank": dict(x=(5.40, 11.40), back=0.90, wb=0.90, br=0.30, t=0.10, trim=True),
}[SG_VAR if SG_VAR in ("flach",) else "schlank"]
SG_X0, SG_X1 = _SG["x"]             # Wangen (Außenflächen)
SG_YF = W - _SG["back"]             # Front (Außenfläche der Bekleidung)
SG_YT = 6.60                        # Anschluss OK Gaubendach an die Dachfläche (horizontal)
SG_T = _SG["t"]                     # Dicke Gaubendach
SG_OV, SG_OS = 0.15, 0.10           # Überstand Front / Seiten
SG_WH, SG_WB = 0.90, _SG["wb"]      # Fensterhöhe / -breite
SG_BR, SG_ST = _SG["br"], 0.16      # Bekleidung unter / über den Fenstern (oben: Überstand + Rinne)
SG_H = SG_BR + SG_WH + SG_ST + SG_T  # Dachhaut bis OK Gaubendach an der Front (1,28 / 1,46 m)
SG_N = 3                            # Anzahl Fenster, gleiche Abstände
_gap = (SG_X1 - SG_X0 - SG_N * SG_WB) / (SG_N + 1)
SG_WIN = [(SG_X0 + _gap + i * (SG_WB + _gap), SG_X0 + (i + 1) * (SG_WB + _gap)) for i in range(SG_N)]
if SCHLEPPGAUBE:
    zr = roof_top(SG_YF)                     # Dachhaut an der Front
    zt = zr + SG_H                           # OK Gaubendach an der Front
    s = (Z_FIRST + YC - zt - SG_YT) / (SG_YF - SG_YT)   # Neigung Gaubendach (tan)

    def ek_top(y):                           # OK Gaubendach
        return zt + s * (SG_YF - y)

    def ek_meet(dz):                         # Schnitt der um dz abgesenkten Gaubendach-Linie mit der Dachhaut
        return (Z_FIRST + YC - (zt - dz) - s * SG_YF) / (1 - s)

    yi = ek_meet(SG_T)                       # Unterseite Gaubendach trifft die Dachfläche
    zu = zt - SG_T                           # UK Gaubendach an der Front
    rec = 0.06                               # Bekleidungsdicke = Fensterlaibung
    # Gaubenkörper (Wangen) und Front, Schieferbekleidung
    mb = MB("Schleppgaube_West", [M_SLATE, M_WHITE, M_GLASS, M_ZINC])
    mb.xprism([(SG_YF - rec, zr - 0.20), (SG_YF - rec, zu), (yi, roof_top(yi))], SG_X0, SG_X1)
    # Frontbekleidung mit Fensteröffnungen
    wz0, wz1 = zr + SG_BR, zu - SG_ST
    mb.wbox(SG_X0, SG_X1, SG_YF - rec, SG_YF, zr - 0.20, wz0)
    mb.wbox(SG_X0, SG_X1, SG_YF - rec, SG_YF, wz1, zu)
    xs = [SG_X0] + [v for w_ in SG_WIN for v in w_] + [SG_X1]
    for xa, xb in zip(xs[0::2], xs[1::2]):
        mb.wbox(xa, xb, SG_YF - rec, SG_YF, wz0, wz1)
    fw = 0.05
    for (xa, xb) in SG_WIN:                  # Blendrahmen weiß, Glas
        y0, y1 = SG_YF - rec, SG_YF - 0.015
        mb.wbox(xa, xb, y0, y1, wz0, wz0 + fw, mi=1)
        mb.wbox(xa, xb, y0, y1, wz1 - fw, wz1, mi=1)
        mb.wbox(xa, xa + fw, y0, y1, wz0 + fw, wz1 - fw, mi=1)
        mb.wbox(xb - fw, xb, y0, y1, wz0 + fw, wz1 - fw, mi=1)
        mb.wbox(xa + fw, xb - fw, SG_YF - 0.045, SG_YF - 0.040, wz0 + fw, wz1 - fw, mi=2)
        if _SG["trim"]:                      # Fensterbank Zink
            mb.wbox(xa - 0.03, xb + 0.03, SG_YF - rec, SG_YF + 0.05, wz0 - 0.03, wz0, mi=3)
    if _SG["trim"]:                          # Eckwinkel Zink an den Frontkanten
        for xa, xb in ((SG_X0 - 0.01, SG_X0 + 0.05), (SG_X1 - 0.05, SG_X1 + 0.01)):
            mb.wbox(xa, xb, SG_YF - 0.05, SG_YF + 0.01, zr - 0.05, zu, mi=3)
    mb.finish(C_ROOF)
    # Gaubendach mit Überstand, Ziegel oben, Holz unten
    yfe = SG_YF + SG_OV
    mb = MB("Schleppgaube_West_Dach", [M_ROOF, M_WOOD])
    mb.xprism([(yfe, ek_top(yfe)), (SG_YT, ek_top(SG_YT)), (yi, roof_top(yi)), (yfe, ek_top(yfe) - SG_T)],
              SG_X0 - SG_OS, SG_X1 + SG_OS)
    ob = mb.finish(C_ROOF)
    for p in ob.data.polygons:
        p.material_index = 0 if p.normal.z > 0.5 else 1
    # Traufbrett und Rinne am Gaubendach
    mb = MB("Schleppgaube_West_Traufe", [M_VERGE, M_ZINC])
    mb.wbox(SG_X0 - SG_OS, SG_X1 + SG_OS, yfe, yfe + 0.025, ek_top(yfe) - SG_T - 0.02, ek_top(yfe) + 0.01)
    mb.cyl((SG_X0 - SG_OS, yfe + 0.08, ek_top(yfe) - SG_T + 0.01),
           (SG_X1 + SG_OS, yfe + 0.08, ek_top(yfe) - SG_T + 0.01), 0.05, 10, mi=1)
    mb.finish(C_ROOF)

# Schornsteine (Schnitt A-B; Lage aus den Schornstein-Symbolen im EG-Grundriss)
#   2: Doppelzug an der Flurwand neben dem Bad (EG und DG), 0,30 x 0,61 m
for i, (x0, x1, y0, y1) in enumerate(((3.50, 3.90, 7.73, 8.13), (13.43, 13.73, 3.41, 4.02)), 1):
    mb = MB(f"Schornstein_{i}", [M_BRICK, M_CONCRETE])
    mb.wbox(x0, x1, y0, y1, Z_SB, 11.08)
    mb.wbox(x0 - 0.05, x1 + 0.05, y0 - 0.05, y1 + 0.05, 11.08, 11.14, mi=1)
    mb.finish(C_ROOF)

# ---------------------------------------------------------------------------
# Dachentwässerung
# ---------------------------------------------------------------------------
mb = MB("Dachrinnen_Fallrohre", [M_ZINC])
zg = roof_top(ye_b) - ROOF_T + 0.10
for yg, yw in ((ye_b - 0.08, -0.10), (ye_a + 0.08, W + 0.10)):
    mb.cyl((X0, yg, zg), (X1, yg, zg), 0.075, 12)
    for xp in ((XP_WEST_SUED if yw > W / 2 else 0.30), L - 0.30):
        mb.cyl((xp, yw, Z_GROUND), (xp, yw, zg - 0.45), 0.05, 10)
        mb.cyl((xp, yw, zg - 0.45), (xp, yg, zg - 0.05), 0.05, 10)
mb.finish(C_DRAIN)

# ---------------------------------------------------------------------------
# Gelände
# ---------------------------------------------------------------------------
mb = MB("Gelaende", [M_GRASS, M_CONCRETE])
# Rasen mit Aussparung für das Haus (damit der Keller nicht durchschneidet)
g = 400.0       # bis zum Horizont
# eine durchgehende Rasenfläche (keine Nahtkanten), liegt im Haus unter dem EG-Boden
mb.wbox(-g, L + g, -g, W + g, Z_GROUND - 0.05, Z_GROUND)
# Traufstreifen (Kies/Beton) ums Haus, knapp über dem Rasen
for (x0, x1, y0, y1) in ((-0.40, L + 0.40, -0.40, 0), (-0.40, L + 0.40, W, W + 0.40), (-0.40, 0, 0, W), (L, L + 0.40, 0, W)):
    mb.wbox(x0, x1, y0, y1, Z_GROUND - 0.01, Z_GROUND + 0.01, mi=1)
mb.finish(C_SITE)

# ---------------------------------------------------------------------------
# Licht, Welt, Kameras
# ---------------------------------------------------------------------------
world = bpy.data.worlds.new("Himmel")
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
sky = world.node_tree.nodes.new("ShaderNodeTexSky")
sky.sky_type = 'MULTIPLE_SCATTERING'
sky.sun_disc = True
sky.sun_size = math.radians(0.6)
world.node_tree.links.new(sky.outputs["Color"], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.11
scene.world = world


def set_sun(azimuth_deg, elevation_deg):
    """Sonnenstand: Azimut im Kompasssinn (N=0, O=90, S=180, W=270), Höhe über Horizont.
    Modell-Achsen: Nord = +x, West = +y.  Himmel und Sonnenlampe werden gemeinsam gesetzt."""
    A, e = math.radians(azimuth_deg), math.radians(elevation_deg)
    sky.sun_elevation = e
    sky.sun_rotation = (A + math.pi / 2) % (2 * math.pi)    # Sky: 0° = +y (West), 90° = +x (Nord), 180° = -y (Ost)
    d = Vector((math.cos(e) * math.cos(A), -math.cos(e) * math.sin(A), math.sin(e)))
    sun.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()

sun_d = bpy.data.lights.new("Sonne", 'SUN')
sun_d.energy = 3.5          # nur für EEVEE-Vorschau; in Cycles liefert der Himmel die Sonne
sun_d.angle = math.radians(2)
sun = bpy.data.objects.new("Sonne", sun_d)
sun.rotation_euler = (math.radians(50), 0, math.radians(-125))
C_CAM.objects.link(sun)
set_sun(65, 14)

target = Vector((L / 2, W / 2, 4.0))


def camera(name, loc, tgt, lens=35):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_end = 500
    ob = bpy.data.objects.new(name, cd)
    ob.location = Vector(loc)
    ob.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    C_CAM.objects.link(ob)
    return ob


cams = [
    camera("Cam_Perspektive_NO", (L + 17, -15, 13), (L / 2 + 1, W / 2, 3.5)),
    camera("Cam_Perspektive_SW", (-16, W + 15, 11), (L / 2 - 1, W / 2, 3.5)),
    camera("Cam_Nord", (L + 26, W / 2 - 4, 3.5), (L, W / 2, 4.5)),
    camera("Cam_Sued", (-26, W / 2 + 4, 3.5), (0, W / 2, 4.5)),
    camera("Cam_Ost", (L / 2 + 4, -30, 3.5), (L / 2, 0, 4.5)),
    camera("Cam_West", (L / 2 - 4, W + 30, 3.5), (L / 2, W, 4.5)),
]
# Totale in Augenhöhe: Nordseite schräg von Nordost, dazu die am Hausmittelpunkt
# gespiegelte (diametrale) Position auf der Südseite
_c = Vector((L / 2, W / 2, 0))
_n = Vector((L + 24, -6, 1.7))
_s = Vector((2 * _c.x - _n.x, 2 * _c.y - _n.y, _n.z))
cams += [
    camera("Cam_Totale_Nord", _n, (L / 2, W / 2, 4.6), lens=32),
    camera("Cam_Totale_Sued", _s, (L / 2, W / 2, 4.6), lens=32),
]
# Sonnenstand (Azimut, Höhe) je Kamera, so dass die gezeigte Fassade Licht bekommt
SUN_FOR_CAM = {
    "Cam_Totale_Nord": (65, 14),        # Sommermorgen aus ONO
    "Cam_Nord": (60, 16),
    "Cam_Perspektive_NO": (50, 22),
    "Cam_Ost": (105, 28),               # Vormittag
    "Cam_Totale_Sued": (230, 32),       # Nachmittag aus SW
    "Cam_Sued": (200, 40),
    "Cam_Perspektive_SW": (230, 32),
    "Cam_West": (255, 26),              # später Nachmittag
}
cams += [
]
scene.camera = cams[0]

# Render-Einstellungen
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
USE_EEVEE = "--eevee" in argv
scene.render.engine = 'CYCLES'
scene.cycles.samples = 384
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.01
scene.cycles.use_denoising = True
try:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'METAL'
    prefs.get_devices()
    for dev in prefs.devices:
        dev.use = dev.type == 'METAL'
    scene.cycles.device = 'GPU'
except Exception as e:
    print("GPU nicht verfügbar, rendere auf CPU:", e)
sun.hide_render = True        # Cycles: Sonne aus dem Himmelsmodell
if "--preview" in argv:
    scene.cycles.samples = 48
    scene.render.resolution_percentage = 50
if USE_EEVEE:
    for eng in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        try:
            scene.render.engine = eng
            break
        except TypeError:
            continue
    sun.hide_render = False
    bg.inputs["Strength"].default_value = 0.0
    world.node_tree.links.remove(bg.inputs["Color"].links[0])
    bg.inputs["Color"].default_value = (0.62, 0.68, 0.76, 1)
    bg.inputs["Strength"].default_value = 0.9
scene.render.resolution_x = 1600
scene.render.resolution_y = 1000
scene.render.film_transparent = False
try:
    scene.view_settings.view_transform = 'AgX'
except TypeError:
    pass
for look in ('AgX - Medium High Contrast', 'Medium High Contrast'):
    try:
        scene.view_settings.look = look
        break
    except TypeError:
        continue

out_blend = os.path.join(ROOT, "jetenburg.blend")
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
print("Gespeichert:", out_blend)

# ---------------------------------------------------------------------------
# Optional: Vorschau rendern
# ---------------------------------------------------------------------------
if "--render" in argv:
    rdir = os.path.join(ROOT, "renders")
    os.makedirs(rdir, exist_ok=True)
    sel = [a.split("=", 1)[1].split(",") for a in argv if a.startswith("--cams=")]
    for cam in cams:
        if sel and cam.name not in sel[0]:
            continue
        full_hd = "Totale" in cam.name
        scene.render.resolution_x, scene.render.resolution_y = (1920, 1080) if full_hd else (1600, 1000)
        scene.camera = cam
        set_sun(*SUN_FOR_CAM.get(cam.name, (230, 32)))
        suffix = "_eevee" if USE_EEVEE else ""
        scene.render.filepath = os.path.join(rdir, cam.name + suffix + ".png")
        bpy.ops.render.render(write_still=True)
        print("Render:", scene.render.filepath)
    scene.camera = cams[0]
    set_sun(65, 14)
