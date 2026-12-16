"""
Schwen6 – fotorealistische Abendszene von Südwesten

Lädt das von build_house.py erzeugte Modell, richtet Abendlicht, Kamera und Umgebung ein,
speichert die Szene als schwen6_abend_sw.blend und rendert optional nach renders/Abend_SW.png.

Aufruf:
    blender -b -P build_house.py                                   # Modell aktualisieren (falls nötig)
    blender -b schwen6.blend -P render_abend_sw.py                 # nur Szene speichern
    blender -b schwen6.blend -P render_abend_sw.py -- --render     # zusätzlich rendern
    blender -b schwen6.blend -P render_abend_sw.py -- --render --view=no   # von Nordost (Sommerabend, Sonne aus WNW)
    Optionen: --preview (wenige Samples, halbe Auflösung)
    Ausgabe je Blick: schwen6_abend_<sw|no>.blend, renders/Abend_<SW|NO>.png
"""
import bpy
import math
import os
import random
import sys
from mathutils import Vector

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
# Baumkulisse (Laubbäume als unregelmäßige Kronen) und Hecke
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
        r.color_ramp.elements[0].color = (color[0] * 0.45, color[1] * 0.45, color[2] * 0.45, 1)
        r.color_ramp.elements[1].color = (color[0] * 1.5, color[1] * 1.4, color[2] * 1.2, 1)
        t.links.new(nz.outputs["Fac"], r.inputs["Fac"])
        t.links.new(r.outputs["Color"], b.inputs["Base Color"])
        bp = t.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.8
        t.links.new(nz.outputs["Fac"], bp.inputs["Height"]); t.links.new(bp.outputs["Normal"], b.inputs["Normal"])
        b.inputs["Subsurface Weight"].default_value = 0.15
    return mm


M_LEAF = mat("Laub", (0.045, 0.085, 0.025), 0.8, noise=3.0)
M_BARK = mat("Rinde", (0.07, 0.055, 0.04), 0.95)

tex = bpy.data.textures.get("Kronen") or bpy.data.textures.new("Kronen", 'CLOUDS')
tex.noise_scale = 0.28
tex.noise_depth = 3


def tree(x, y, h):
    """Laubbaum: konischer, leicht schiefer Stamm + Krone aus 10–16 verformten Laubballen."""
    r = h * 0.30
    zc = Z_GROUND + h * 0.62                     # Kronenmitte
    bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=h * 0.03, radius2=h * 0.012, depth=h * 0.7,
                                    location=(x, y, Z_GROUND + h * 0.35))
    st = bpy.context.object; st.data.materials.append(M_BARK)
    st.rotation_euler = (random.uniform(-0.04, 0.04), random.uniform(-0.04, 0.04), 0)
    parts = [st]
    for _ in range(random.randint(10, 16)):
        while True:                              # Punkt im Kronen-Ellipsoid
            v = Vector((random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(-1, 1)))
            if v.length <= 1:
                break
        rr = r * random.uniform(0.32, 0.5)
        loc = (x + v.x * r * 0.8, y + v.y * r * 0.8, zc + v.z * r * 0.75)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=4, radius=rr, location=loc)
        k = bpy.context.object
        k.scale = (random.uniform(0.85, 1.15), random.uniform(0.85, 1.15), random.uniform(0.7, 0.95))
        d = k.modifiers.new("Blattwerk", 'DISPLACE'); d.texture = tex; d.strength = rr * 0.55
        d.texture_coords = 'GLOBAL'
        k.data.materials.append(M_LEAF)
        bpy.ops.object.shade_smooth()
        parts.append(k)
    for p in parts:
        for c in p.users_collection:
            c.objects.unlink(p)
        C_ENV.objects.link(p)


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
scene.view_settings.exposure = 0.2
for look in ('AgX - Medium High Contrast', 'Medium High Contrast'):
    try:
        scene.view_settings.look = look
        break
    except TypeError:
        continue
if "--preview" in argv:
    scene.cycles.samples = 64
    scene.render.resolution_percentage = 50

out_blend = os.path.join(ROOT, f"schwen6_abend_{VIEW}.blend")
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
print("Gespeichert:", out_blend)

if "--render" in argv:
    scene.render.filepath = os.path.join(ROOT, "renders", f"Abend_{VIEW.upper()}.png")
    bpy.ops.render.render(write_still=True)
    print("Render:", scene.render.filepath)
