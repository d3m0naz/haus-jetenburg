"""
Haus Jetenburg – fotorealistische Abendszene von Südwesten

Lädt das von build_house.py erzeugte Modell, richtet Abendlicht, Kamera und Umgebung ein,
speichert die Szene als jetenburg_abend_sw.blend und rendert optional nach renders/Abend_SW.png.

Aufruf:
    blender -b -P build_house.py                                   # Modell aktualisieren (falls nötig)
    blender -b jetenburg.blend -P render_abend_sw.py                 # nur Szene speichern
    blender -b jetenburg.blend -P render_abend_sw.py -- --render     # zusätzlich rendern
    blender -b jetenburg.blend -P render_abend_sw.py -- --render --view=no   # von Nordost (Sommerabend, Sonne aus WNW)
    Optionen: --preview (wenige Samples, halbe Auflösung)
              --zeit=abend|daemmerung (Standard abend; daemmerung: Sonne 5° unter dem Horizont,
              Wandlaterne an, Licht von entfernten Leuchten außerhalb des Bildes)
    Ausgabe je Blick: jetenburg_abend_<sw|no>.blend, renders/Abend_<SW|NO>.png
              bei --zeit=daemmerung: jetenburg_daemmerung_<sw|no>.blend, renders/Daemmerung_<SW|NO>.png
"""
import bpy
import bmesh
import math
import os
import random
import sys
from mathutils import Euler, Matrix, Vector

ROOT = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
scene = bpy.context.scene
L, W = 18.10, 11.91
YC = W / 2
Z_GROUND = -0.12
random.seed(6)

VIEW = next((a.split("=", 1)[1] for a in argv if a.startswith("--view=")), "sw").lower()
if VIEW == "no":
    SUN_AZ, SUN_EL = 302.0, 4.0      # Sommerabend: Sonne aus WNW streift die Nordseite
    CAM_LOC = Vector((L + 15.5, -14.0, 1.65))
    CAM_TGT = Vector((L / 2 + 2.0, W / 2 - 1.0, 4.9))
else:
    SUN_AZ, SUN_EL = 258.0, 3.5      # Abendsonne aus WSW, knapp über dem Horizont
    CAM_LOC = Vector((-14.0, W + 15.5, 1.65))
    CAM_TGT = Vector((L / 2 - 2.0, W / 2 + 1.0, 4.9))
ZEIT = next((a.split("=", 1)[1] for a in argv if a.startswith("--zeit=")), "abend").lower()
DUSK = ZEIT == "daemmerung"
if DUSK:
    SUN_EL = -5.0                     # späte (bürgerliche) Dämmerung: Sonne unter dem Horizont
    SUN_AZ += 8.0                     # eine halbe Stunde später weiter nördlich


def coll(name):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in scene.collection.children:
        scene.collection.children.link(c)
    return c


C_ENV = coll("Abend_Umgebung")

# ---------------------------------------------------------------------------
# Himmel und Sonne
# ---------------------------------------------------------------------------
world = scene.world
nt = world.node_tree
sky = next(n for n in nt.nodes if n.type == 'TEX_SKY')
bg = next(n for n in nt.nodes if n.type == 'BACKGROUND')
A, e = math.radians(SUN_AZ), math.radians(SUN_EL)
sky.sun_elevation = e
sky.sun_rotation = (A + math.pi / 2) % (2 * math.pi)     # gleiche Konvention wie set_sun in build_house.py
sky.sun_size = math.radians(0.8)
for attr, val in (("air_density", 1.4), ("aerosol_density", 2.2), ("dust_density", 2.2), ("ozone_density", 1.0)):
    if hasattr(sky, attr):
        setattr(sky, attr, val)       # etwas dunstiger -> wärmeres, weicheres Abendlicht
bg.inputs["Strength"].default_value = 0.30
for ob in bpy.data.objects:
    if ob.type == 'LIGHT' and ob.data.type == 'SUN':
        ob.hide_render = True         # Sonne kommt aus dem Himmelsmodell

# ---------------------------------------------------------------------------
# Rasen: Farbvariation und Struktur statt Einheitsgrün
# ---------------------------------------------------------------------------
m = bpy.data.materials.get("Rasen")
if m:
    t = m.node_tree
    bsdf = t.nodes["Principled BSDF"]
    tc = t.nodes.new("ShaderNodeTexCoord")
    n1 = t.nodes.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 0.35; n1.inputs["Detail"].default_value = 6
    n2 = t.nodes.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 60.0; n2.inputs["Detail"].default_value = 2
    t.links.new(tc.outputs["Object"], n1.inputs["Vector"])
    t.links.new(tc.outputs["Object"], n2.inputs["Vector"])
    ramp = t.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.035, 0.075, 0.018, 1)
    ramp.color_ramp.elements[1].color = (0.13, 0.17, 0.045, 1)
    el = ramp.color_ramp.elements.new(0.55); el.color = (0.07, 0.13, 0.03, 1)
    mix = t.nodes.new("ShaderNodeMix"); mix.data_type = 'FLOAT'
    mix.inputs[0].default_value = 0.35
    t.links.new(n1.outputs["Fac"], mix.inputs[2])
    t.links.new(n2.outputs["Fac"], mix.inputs[3])
    t.links.new(mix.outputs[0], ramp.inputs["Fac"])
    t.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bump = t.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.02
    t.links.new(n2.outputs["Fac"], bump.inputs["Height"])
    t.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.95


# ---------------------------------------------------------------------------
# Gras: Halme als Hair-Partikel im Blickfeld vor der Kamera (5–34 m), dahinter trägt die Rasentextur
# ---------------------------------------------------------------------------
def grass_material():
    mm = bpy.data.materials.new("Gras_Halm")
    mm.use_nodes = True
    t = mm.node_tree
    b = t.nodes["Principled BSDF"]
    hi = t.nodes.new("ShaderNodeHairInfo")
    ramp = t.nodes.new("ShaderNodeValToRGB")                 # Wurzel dunkel -> Spitze heller, gelblich
    ramp.color_ramp.elements[0].color = (0.020, 0.040, 0.010, 1)
    ramp.color_ramp.elements[1].color = (0.150, 0.180, 0.050, 1)
    ramp.color_ramp.elements.new(0.55).color = (0.070, 0.120, 0.028, 1)
    t.links.new(hi.outputs["Intercept"], ramp.inputs["Fac"])
    var = t.nodes.new("ShaderNodeValToRGB")                  # Halm-zu-Halm-Variation
    var.color_ramp.elements[0].color = (0.75, 0.80, 0.70, 1)
    var.color_ramp.elements[1].color = (1.25, 1.15, 0.90, 1)
    t.links.new(hi.outputs["Random"], var.inputs["Fac"])
    mul = t.nodes.new("ShaderNodeMix"); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'
    mul.inputs[0].default_value = 1.0
    t.links.new(ramp.outputs["Color"], mul.inputs[6]); t.links.new(var.outputs["Color"], mul.inputs[7])
    t.links.new(mul.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.6
    tr = t.nodes.new("ShaderNodeBsdfTranslucent"); tr.inputs["Color"].default_value = (0.16, 0.24, 0.04, 1)
    mx = t.nodes.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.25
    out = t.nodes["Material Output"]
    t.links.new(b.outputs[0], mx.inputs[1]); t.links.new(tr.outputs[0], mx.inputs[2])
    t.links.new(mx.outputs[0], out.inputs["Surface"])
    return mm


def grass_patch():
    f = CAM_TGT - CAM_LOC
    f = Vector((f.x, f.y)).normalized()
    c = Vector((CAM_LOC.x, CAM_LOC.y))
    R0, R1, HALF, step = 5.0, 34.0, math.radians(42), 0.5

    def angle_dist(p):
        v = p - c
        return (v.angle(f) if v.length > 1e-6 else 0.0), v.length

    def weight(p):
        if -0.45 <= p.x <= L + 0.45 and -0.45 <= p.y <= W + 0.45:   # Haus und Traufstreifen
            return 0.0
        ang, d = angle_dist(p)
        if d < R0 or ang > HALF + 0.08:
            return 0.0
        return 1.0 if d < 12 else max(0.0, 1.0 - 0.85 * (d - 12) / (R1 - 12))

    bm = bmesh.new()
    n = int(2 * R1 / step) + 1
    grid = {}

    def vert(i, j):
        if (i, j) not in grid:
            grid[i, j] = bm.verts.new((c.x - R1 + i * step, c.y - R1 + j * step, Z_GROUND + 0.002))
        return grid[i, j]

    for i in range(n - 1):
        for j in range(n - 1):
            pc = Vector((c.x - R1 + (i + 0.5) * step, c.y - R1 + (j + 0.5) * step))
            ang, d = angle_dist(pc)
            if R0 - 1 <= d <= R1 + 1 and ang <= HALF + 0.12:
                bm.faces.new([vert(i, j), vert(i + 1, j), vert(i + 1, j + 1), vert(i, j + 1)])
    me = bpy.data.meshes.new("Gras_Flaeche")
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("Gras_Flaeche", me)
    C_ENV.objects.link(ob)
    vg = ob.vertex_groups.new(name="Dichte")
    for v in me.vertices:
        vg.add([v.index], weight(Vector((v.co.x, v.co.y))), 'REPLACE')
    me.materials.append(grass_material())
    ob.modifiers.new("Gras", 'PARTICLE_SYSTEM')
    psys = ob.particle_systems[0]
    psys.vertex_group_density = "Dichte"
    psys.seed = 6
    ps = psys.settings
    ps.type = 'HAIR'
    ps.count = 160000
    ps.hair_length = 0.075
    ps.emit_from = 'FACE'
    ps.use_advanced_hair = True
    ps.normal_factor = 0.08                    # bei advanced hair bestimmt die Geschwindigkeit die Halmlänge (m)
    ps.factor_random = 0.035                   # Halme leicht schräg in alle Richtungen
    ps.child_type = 'SIMPLE'
    ps.rendered_child_count = 7
    ps.child_percent = 1
    ps.child_radius = 0.05
    ps.child_length_threshold = 0.45           # ein Teil der Halme kürzer
    ps.roughness_1 = 0.012; ps.roughness_1_size = 0.4
    ps.roughness_endpoint = 0.02; ps.roughness_end_shape = 1.2
    ps.render_step = 3; ps.display_step = 2
    ps.radius_scale = 0.0013; ps.root_radius = 1.0; ps.tip_radius = 0.0
    ps.material = 1
    ob.show_instancer_for_render = False
    ob.show_instancer_for_viewport = False


grass_patch()
scene.cycles_curves.shape = 'RIBBONS'


# ---------------------------------------------------------------------------
# Baumkulisse: verzweigte Laubbäume (Äste als Kurven, Blätter als Einzelflächen in Büscheln an den
# Zweigenden). Fünf Prototypen werden als Collection-Instanzen gedreht und skaliert verteilt.
# ---------------------------------------------------------------------------
def mat(name, color, rough=0.9, noise=None):
    mm = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mm.use_nodes = True
    b = mm.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if noise:
        t = mm.node_tree
        tc = t.nodes.new("ShaderNodeTexCoord")
        nz = t.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = noise; nz.inputs["Detail"].default_value = 8
        t.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        r = t.nodes.new("ShaderNodeValToRGB")
        r.color_ramp.elements[0].color = (color[0] * 0.55, color[1] * 0.55, color[2] * 0.55, 1)
        r.color_ramp.elements[1].color = (color[0] * 1.4, color[1] * 1.3, color[2] * 1.2, 1)
        t.links.new(nz.outputs["Fac"], r.inputs["Fac"])
        t.links.new(r.outputs["Color"], b.inputs["Base Color"])
        bp = t.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.6
        t.links.new(nz.outputs["Fac"], bp.inputs["Height"]); t.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return mm


def leaf_material():
    """Blatt: Farbe je Blatt (Random Per Island) und je Baum (Object Info), durchscheinend."""
    mm = bpy.data.materials.new("Laub_Blatt")
    mm.use_nodes = True
    t = mm.node_tree
    b = t.nodes["Principled BSDF"]
    geo = t.nodes.new("ShaderNodeNewGeometry")
    oi = t.nodes.new("ShaderNodeObjectInfo")
    mixf = t.nodes.new("ShaderNodeMix"); mixf.data_type = 'FLOAT'; mixf.inputs[0].default_value = 0.35
    t.links.new(geo.outputs["Random Per Island"], mixf.inputs[2]); t.links.new(oi.outputs["Random"], mixf.inputs[3])
    ramp = t.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.022, 0.045, 0.012, 1)
    ramp.color_ramp.elements[1].color = (0.115, 0.125, 0.030, 1)
    ramp.color_ramp.elements.new(0.6).color = (0.055, 0.095, 0.022, 1)
    t.links.new(mixf.outputs[0], ramp.inputs["Fac"])
    t.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.5
    tr = t.nodes.new("ShaderNodeBsdfTranslucent"); tr.inputs["Color"].default_value = (0.20, 0.28, 0.05, 1)
    mx = t.nodes.new("ShaderNodeMixShader"); mx.inputs[0].default_value = 0.3
    out = t.nodes["Material Output"]
    t.links.new(b.outputs[0], mx.inputs[1]); t.links.new(tr.outputs[0], mx.inputs[2])
    t.links.new(mx.outputs[0], out.inputs["Surface"])
    return mm


M_BARK = mat("Rinde", (0.075, 0.062, 0.050), 0.95, noise=25.0)
M_LEAF = leaf_material()
LEAF = [(0.0, 0.0), (0.30, 0.30), (0.24, 0.72), (0.0, 1.0), (-0.24, 0.72), (-0.30, 0.30)]   # Blattumriss


def rot_dir(d, angle, rnd):
    """d um angle neigen, Richtung der Neigung zufällig."""
    ax = d.orthogonal().normalized()
    ax.rotate(Matrix.Rotation(rnd.uniform(0, 2 * math.pi), 3, d))
    return (Matrix.Rotation(angle, 3, ax) @ d).normalized()


def tree_proto(idx, seed, h=12.0, spread=1.0, n_leaves=50000):
    """Baum-Prototyp der Höhe ≈ h mit Fuß im Ursprung: Collection mit Ästen (Kurve) und Laub (Mesh)."""
    rnd = random.Random(seed)
    cu = bpy.data.curves.new(f"Aeste_{idx}", 'CURVE')
    cu.dimensions = '3D'; cu.bevel_depth = 1.0; cu.bevel_resolution = 1; cu.resolution_u = 2
    cu.use_fill_caps = True
    cu.materials.append(M_BARK)
    tips = []
    LEN = {3: 0.50 * h, 2: 0.30 * h * spread, 1: 0.17 * h * spread, 0: 0.09 * h}
    NCH = {3: (5, 7), 2: (3, 5), 1: (3, 4)}
    ANG = {3: (35, 65), 2: (25, 50), 1: (25, 50)}

    def branch(p, d, length, r0, depth):
        n = 5
        pts, cur, dd = [p.copy()], p.copy(), d.copy()
        up = 0.10 if depth >= 2 else -0.02
        for _ in range(n):
            dd = (dd + Vector((rnd.uniform(-0.18, 0.18), rnd.uniform(-0.18, 0.18), rnd.uniform(-0.18, 0.18) + up))).normalized()
            cur = cur + dd * (length / n)
            pts.append(cur.copy())
        sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
        for i, q in enumerate(pts):
            sp.points[i].co = (q.x, q.y, q.z, 1.0)
            sp.points[i].radius = r0 * (1.0 - 0.6 * i / n)
        if depth == 0:
            tips.extend(pts[2:])
            return
        lo, hi = NCH[depth]
        kids = rnd.randint(lo, hi)
        for k in range(kids):
            t = rnd.uniform(0.45 if depth == 3 else 0.3, 1.0)
            i = min(int(t * n), n - 1)
            base = pts[i].lerp(pts[i + 1], t * n - i)
            nd = rot_dir(dd if i == n - 1 else (pts[i + 1] - pts[i]).normalized(),
                         math.radians(rnd.uniform(*ANG[depth])), rnd)
            branch(base, nd, LEN[depth - 1] * rnd.uniform(0.75, 1.15), r0 * (1.0 - 0.6 * t) * 0.62, depth - 1)
        if depth == 3:                                            # Leittrieb
            branch(pts[-1], rot_dir(dd, math.radians(rnd.uniform(3, 12)), rnd), LEN[2] * 1.1, r0 * 0.4 * 0.8, 2)

    branch(Vector((0, 0, -0.3)), Vector((rnd.uniform(-0.05, 0.05), rnd.uniform(-0.05, 0.05), 1)).normalized(),
           LEN[3], 0.022 * h, 3)
    # Laub: Blattflächen zufällig orientiert in Kugeln um die Zweigpunkte
    bm = bmesh.new()
    rc, size = 0.065 * h, 0.017 * h
    per = max(4, n_leaves // max(1, len(tips)))
    for tp in tips:
        for _ in range(per):
            while True:
                v = Vector((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)))
                if v.length <= 1:
                    break
            pos = tp + v * rc
            rot = Euler((rnd.uniform(0, 6.283), rnd.uniform(0, 6.283), rnd.uniform(0, 6.283))).to_matrix()
            sz = size * rnd.uniform(0.7, 1.3)
            bm.faces.new([bm.verts.new(pos + rot @ Vector((u * sz, w * sz, 0))) for (u, w) in LEAF])
    me = bpy.data.meshes.new(f"Laub_{idx}")
    bm.to_mesh(me); bm.free()
    me.materials.append(M_LEAF)
    c = bpy.data.collections.new(f"Baum_{idx}")
    C_PROTO.children.link(c)
    c.objects.link(bpy.data.objects.new(f"Aeste_{idx}", cu))
    c.objects.link(bpy.data.objects.new(f"Laub_{idx}", me))
    top = max(q.z for q in tips) + rc
    return c, top


C_PROTO = bpy.data.collections.new("Baum_Prototypen")
scene.collection.children.link(C_PROTO)
bpy.context.view_layer.layer_collection.children[C_PROTO.name].exclude = True
PROTOS = [tree_proto(i, 100 + i, spread=sp) for i, sp in enumerate((1.0, 0.85, 1.15, 0.9, 1.05))]
rnd_place = random.Random(66)


def tree(x, y, h):
    c, top = rnd_place.choice(PROTOS)
    e = bpy.data.objects.new("Baum", None)
    e.instance_type = 'COLLECTION'
    e.instance_collection = c
    e.location = (x, y, Z_GROUND)
    k = h / top
    e.scale = (k * rnd_place.uniform(0.9, 1.1), k * rnd_place.uniform(0.9, 1.1), k)
    e.rotation_euler = (0, 0, rnd_place.uniform(0, 2 * math.pi))
    C_ENV.objects.link(e)


# Bäume hinter dem Haus (vom Betrachter aus: Norden und Osten), dazu einzelne seitlich
spots = []
rot = math.pi if VIEW == "no" else 0.0      # Kulisse liegt immer hinter dem Haus (vom Betrachter aus)
for i in range(70):
    a = random.uniform(-0.6, 2.3) + rot      # Bogen hinter dem Haus
    rad = random.uniform(38, 95)
    x = L / 2 + rad * math.cos(a)
    y = YC - rad * math.sin(a) * 0.9
    spots.append((x, y, random.uniform(8, 16)))
for i in range(18):                          # seitliche Kulisse
    if VIEW == "no":
        spots.append((random.uniform(-40, L + 10), -random.uniform(45, 90), random.uniform(9, 17)))   # gespiegelt
    else:
        spots.append((random.uniform(-10, L + 40), W + random.uniform(45, 90), random.uniform(9, 17)))
spots += [(L + 32, -30, 13), (-8, -8, 10.5)] if VIEW == "no" else [(-42, W + 30, 13), (L + 10, W + 16, 10.5)]
spots = [q for q in spots if (Vector((q[0], q[1], CAM_LOC.z)) - CAM_LOC).length > 14]
# Baumreihen am Horizont (gegen die gerade Rasenkante), nicht in Richtung der Sonne
sun_dir = Vector((math.cos(A), -math.sin(A)))
for i in range(320):
    a = random.uniform(0, 2 * math.pi)
    v = Vector((math.cos(a), math.sin(a)))
    if v.angle(sun_dir) < math.radians(35):
        continue
    rad = random.uniform(100, 220)
    spots.append((L / 2 + rad * v.x, YC + rad * v.y, random.uniform(10, 19)))
for x, y, h in spots:
    tree(x, y, h)

# ---------------------------------------------------------------------------
# Warmes Licht hinter einigen Fenstern (Abendstimmung)
# ---------------------------------------------------------------------------
for name, loc, power in (("Licht_Kueche", (5.3, W - 2.0, 2.0), 350),
                         ("Licht_Wohnen", (2.0, 6.0, 1.9), 450),
                         ("Licht_Bad", (9.7, W - 1.6, 2.0), 150),
                         ("Licht_Flur_Nord", (L - 2.0, W / 2, 2.0), 300),
                         ("Licht_Ost", (6.0, 1.6, 2.0), 250),
                         ("Licht_OG_Nord", (L - 1.6, W / 2 - 2.5, 5.0), 200)):
    ld = bpy.data.lights.new(name, 'POINT')
    ld.energy = power
    ld.color = (1.0, 0.66, 0.36)       # ca. 2700 K
    ld.shadow_soft_size = 0.3
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    C_ENV.objects.link(lo)

# ---------------------------------------------------------------------------
# Dämmerung: Wandlaterne an der Haustür (Nord) und entfernte Leuchten außerhalb des Bildes
# ---------------------------------------------------------------------------
def point_light(name, loc, power, color, radius, cam_visible=False):
    ld = bpy.data.lights.new(name, 'POINT')
    ld.energy = power
    ld.color = color
    ld.shadow_soft_size = radius
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    lo.visible_camera = cam_visible
    C_ENV.objects.link(lo)
    return lo


if DUSK:
    lat = bpy.data.objects.get("Wandlaterne")
    if lat:
        bb = [lat.matrix_world @ Vector(c) for c in lat.bound_box]
        lc = Vector([sum(v[i] for v in bb) / 8 for i in range(3)])
        lz = min(v.z for v in bb) + 0.42                    # Höhe Leuchtmittel im Glaskörper
        point_light("Licht_Laterne", (lc.x, lc.y, lz), 45, (1.0, 0.62, 0.30), 0.03)
    bulb = bpy.data.materials.get("Leuchtmittel")
    if bulb:
        bulb.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 60.0
    # Straßenlaternen bzw. Hoflampen in 25–60 m Abstand, alle außerhalb des Bildausschnitts
    fwd = (CAM_TGT - CAM_LOC); fwd.z = 0; fwd.normalize()
    right = Vector((fwd.y, -fwd.x, 0))
    for name, f, r, z, pw, col in (
            ("Ferne_Leuchte_hinten", -10.0, 12.0, 5.5, 2500, (1.0, 0.70, 0.40)),   # hinter der Kamera rechts
            ("Ferne_Leuchte_links", 22.0, -40.0, 6.0, 6000, (1.0, 0.66, 0.36)),    # links außerhalb
            ("Ferne_Leuchte_rechts", 48.0, 42.0, 6.0, 7000, (1.0, 0.74, 0.48))):   # rechts hinter den Bäumen
        q = CAM_LOC + fwd * f + right * r
        point_light(name, (q.x, q.y, z), pw, col, 0.4)
    # Erleuchtete Räume: das Fensterglas ist undurchsichtig (Spiegel), deshalb leuchtet hinter etwa jedem
    # zweiten Fenster eine warme "Gardine" als Emission im Glas, Helligkeit je Fenster verschieden.
    glas = bpy.data.materials.get("Glas")
    if glas:
        lit = glas.copy(); lit.name = "Glas_beleuchtet"
        t = lit.node_tree
        b = t.nodes["Principled BSDF"]
        oi = t.nodes.new("ShaderNodeObjectInfo")
        tc = t.nodes.new("ShaderNodeTexCoord")
        nz = t.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 4.0; nz.inputs["Detail"].default_value = 3
        t.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        ramp = t.nodes.new("ShaderNodeMapRange")              # Grundhelligkeit je Fenster 0,5–1,5
        ramp.inputs["To Min"].default_value = 0.5; ramp.inputs["To Max"].default_value = 1.5
        t.links.new(oi.outputs["Random"], ramp.inputs["Value"])
        nm = t.nodes.new("ShaderNodeMapRange")                # Faltenwurf der Gardine
        nm.inputs["To Min"].default_value = 0.6; nm.inputs["To Max"].default_value = 1.2
        t.links.new(nz.outputs["Fac"], nm.inputs["Value"])
        mul = t.nodes.new("ShaderNodeMath"); mul.operation = 'MULTIPLY'
        t.links.new(ramp.outputs[0], mul.inputs[0]); t.links.new(nm.outputs[0], mul.inputs[1])
        mul2 = t.nodes.new("ShaderNodeMath"); mul2.operation = 'MULTIPLY'; mul2.inputs[1].default_value = 0.7
        t.links.new(mul.outputs[0], mul2.inputs[0])
        b.inputs["Emission Color"].default_value = (1.0, 0.52, 0.22, 1)
        t.links.new(mul2.outputs[0], b.inputs["Emission Strength"])
        rl = random.Random(27)
        for ob in bpy.data.objects:
            if ob.type == 'MESH' and ob.name.startswith(("Fenster_", "Tuer_")) and rl.random() < 0.5:
                for sl in ob.material_slots:
                    if sl.material == glas:
                        sl.link = 'OBJECT'
                        sl.material = lit

# ---------------------------------------------------------------------------
# Kamera: Augenhöhe von Südwesten
# ---------------------------------------------------------------------------
CAM_NAME = "Cam_Abend_" + VIEW.upper()
cd = bpy.data.cameras.new(CAM_NAME)
cd.lens = 30
cd.clip_end = 1000
cd.sensor_width = 36
cam = bpy.data.objects.new(CAM_NAME, cd)
cam.location = CAM_LOC
tgt = CAM_TGT
cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
cd.dof.use_dof = True
cd.dof.focus_distance = (Vector((L, 0, 3) if VIEW == "no" else (0, W, 3)) - cam.location).length
cd.dof.aperture_fstop = 8.0
C_ENV.objects.link(cam)
scene.camera = cam

# ---------------------------------------------------------------------------
# Render-Einstellungen
# ---------------------------------------------------------------------------
scene.render.engine = 'CYCLES'
scene.cycles.samples = 512
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.008
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 10
scene.render.resolution_x, scene.render.resolution_y = 1920, 1200
scene.render.resolution_percentage = 100
scene.view_settings.exposure = 2.0 if DUSK else 0.2
for look in ('AgX - Medium High Contrast', 'Medium High Contrast'):
    try:
        scene.view_settings.look = look
        break
    except TypeError:
        continue
if "--preview" in argv:
    scene.cycles.samples = 64
    scene.render.resolution_percentage = 50

out_blend = os.path.join(ROOT, f"jetenburg_{ZEIT}_{VIEW}.blend")
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
print("Gespeichert:", out_blend)

if "--render" in argv:
    scene.render.filepath = os.path.join(ROOT, "renders", f"{ZEIT.capitalize()}_{VIEW.upper()}.png")
    bpy.ops.render.render(write_still=True)
    print("Render:", scene.render.filepath)
