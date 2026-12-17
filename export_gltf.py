"""Exportiert das Basismodell jetenburg.blend als glTF-Binärdatei für das Web.

Aufruf (nach build_house.py):
    blender -b jetenburg.blend -P export_gltf.py -- [--gelaende=pflaster|ja|nein] [--textur=1024]
                                                    [--draco=nein|ja] [--out=web/jetenburg.glb]

Die prozeduralen Mustermaterialien (Klinker, Klinker_Bogen, Dachziegel, Schiefer) lassen sich in glTF
nicht abbilden. Das Skript erzeugt für jedes davon eine nahtlose Kacheltextur (Farbe als JPEG,
Normal-Map als PNG) aus den Parametern der Ziegeltextur im Shader und setzt UV-Koordinaten in
Weltkoordinaten wie im Shader (Wand: u = x + y, v = z; Dach: u = x, v = z). Fugen und Schichten
liegen damit wie in den Renderings. Die .blend-Datei wird nicht verändert.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name, default):
    return next((a.split("=", 1)[1] for a in argv if a.startswith(f"--{name}=")), default)


GELAENDE = opt("gelaende", "pflaster")   # pflaster: nur die Betonflächen, ohne Rasen
Z_GROUND = -0.12                          # Geländeoberkante wie in build_house.py
TEX = int(opt("textur", "1024"))
DRACO = opt("draco", "nein") == "ja"
ROOT = os.path.dirname(bpy.data.filepath) or os.getcwd()
OUT = os.path.join(ROOT, opt("out", "web/jetenburg.glb"))
TEXDIR = os.path.join(os.path.dirname(OUT), "texturen_tmp")
os.makedirs(TEXDIR, exist_ok=True)

# ---------------------------------------------------------------------------
# Szene bereinigen
# ---------------------------------------------------------------------------
for o in list(bpy.data.objects):
    drop = o.type in ("CAMERA", "LIGHT") or (o.name == "Gelaende" and GELAENDE == "nein")
    if o.type == "MESH" and len(o.data.polygons) == 0:
        drop = True                      # leere Blenden-Objekte
    if drop:
        bpy.data.objects.remove(o, do_unlink=True)

if GELAENDE == "pflaster" and "Gelaende" in bpy.data.objects:
    g = bpy.data.objects["Gelaende"]
    rasen = [i for i, s in enumerate(g.material_slots) if s.material and s.material.name == "Rasen"]
    bm = bmesh.new()
    bm.from_mesh(g.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in rasen], context="FACES")
    bm.to_mesh(g.data)
    bm.free()
    g.name = "Pflaster"

if GELAENDE != "ja":
    # ohne Rasen: alles unter der Geländeoberkante abschneiden (Keller, Fundament) und schließen
    for o in list(bpy.data.objects):
        if o.type != "MESH" or o.name == "Pflaster":
            continue
        mw = o.matrix_world
        zs = [(mw @ Vector(c)).z for c in o.bound_box]
        if min(zs) >= Z_GROUND - 1e-4:
            continue
        if max(zs) <= Z_GROUND + 1e-4:
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        inv = mw.inverted()
        bm = bmesh.new()
        bm.from_mesh(o.data)
        res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                                     plane_co=inv @ Vector((0, 0, Z_GROUND)),
                                     plane_no=(mw.to_3x3().transposed() @ Vector((0, 0, 1))).normalized(),
                                     clear_inner=True)
        cut = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge) and e.is_valid and e.is_boundary]
        if cut:
            bmesh.ops.holes_fill(bm, edges=cut, sides=0)
        bm.to_mesh(o.data)
        bm.free()

deps = bpy.context.evaluated_depsgraph_get()
for o in [o for o in bpy.data.objects if o.type == "FONT"]:   # Hausnummer -> Mesh
    me = bpy.data.meshes.new_from_object(o.evaluated_get(deps))
    new = bpy.data.objects.new(o.name, me)
    new.matrix_world = o.matrix_world.copy()
    for c in o.users_collection:
        c.objects.link(new)
    bpy.data.objects.remove(o, do_unlink=True)
    new.name = new.name.split(".")[0]

# ---------------------------------------------------------------------------
# Kacheltexturen aus den Ziegel-Shadern
# ---------------------------------------------------------------------------


def lin2srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def periodic_noise(n, sigma_idx, rng):
    """Glattes, kachelbares Rauschen (Tiefpass im Frequenzraum), Mittel 0, Std 1."""
    f = np.fft.rfft2(rng.standard_normal((n, n)))
    ky = np.fft.fftfreq(n)[:, None] * n
    kx = np.fft.rfftfreq(n)[None, :] * n
    f *= np.exp(-(kx ** 2 + ky ** 2) / (2 * sigma_idx ** 2))
    r = np.fft.irfft2(f, s=(n, n))
    return (r - r.mean()) / (r.std() + 1e-9)


def save_image(name, rgb, fmt):
    n = rgb.shape[0]
    img = bpy.data.images.new(name, n, n, alpha=False)
    if fmt == "PNG":
        img.colorspace_settings.name = "Non-Color"
    rgba = np.concatenate([rgb, np.ones((n, n, 1), np.float32)], axis=2)
    img.pixels.foreach_set(rgba.astype(np.float32).ravel())
    ext = "jpg" if fmt == "JPEG" else "png"
    img.filepath_raw = os.path.join(TEXDIR, f"{name}.{ext}")
    img.file_format = fmt
    img.save(quality=90) if fmt == "JPEG" else img.save()
    return img


def pattern_params(mat):
    N = mat.node_tree.nodes
    br = next((n for n in N if n.type == "TEX_BRICK"), None)
    if br is None:
        return None
    col = lambda s: np.array(br.inputs[s].default_value[:3], np.float32)
    bump = next(n for n in N if n.type == "BUMP")
    bsdf = N["Principled BSDF"]
    return dict(
        c1=col("Color1"), c2=col("Color2"), mortar=col("Mortar"),
        bw=br.inputs["Brick Width"].default_value, rh=br.inputs["Row Height"].default_value,
        ms=br.inputs["Mortar Size"].default_value,
        mode="wall" if any(n.type == "MATH" for n in N) else "roof",
        bump=bump.inputs["Strength"].default_value,
        rough=bsdf.inputs["Roughness"].default_value)


def make_tile(name, p, seed):
    """Nahtlose Kachel: ganze Zahl Steine breit, gerade Zahl Reihen hoch (Halbversatz)."""
    nu = max(1, round(2.0 / p["bw"]))
    nv = 2 * max(1, round(1.0 / p["rh"]))
    TU, TV = nu * p["bw"], nv * p["rh"]
    ss = 2 * TEX                                    # zweifach überabgetastet
    rng = np.random.default_rng(seed)
    u = (np.arange(ss) + 0.5) / ss * TU
    v = (np.arange(ss) + 0.5) / ss * TV
    U, V = np.meshgrid(u, v)                       # Zeile j = v (unten = 0)
    row = np.floor(V / p["rh"]).astype(int)
    xx = U + np.where(row % 2 == 0, 0.5 * p["bw"], 0.0)
    colidx = np.floor(xx / p["bw"]).astype(int)
    lx = xx - colidx * p["bw"]
    ly = V - row * p["rh"]
    ms = p["ms"]
    mortar = (lx < ms) | (lx > p["bw"] - ms) | (ly < ms) | (ly > p["rh"] - ms)
    tint = rng.random((nv, nu))[row % nv, colidx % nu][..., None]
    brick = p["c1"] * (1 - tint) + p["c2"] * tint
    color = np.where(mortar[..., None], p["mortar"], brick)
    # leichte Farbvariation wie im Shader (Rauschen Scale 3, Multiply 0,25)
    sig = 3.0 * TU / 2.0
    noise = np.stack([0.5 + 0.12 * periodic_noise(ss, sig, rng) for _ in range(3)], axis=2)
    color = color * (0.75 + 0.25 * noise)
    # Höhe: Fuge liegt tiefer; weichzeichnen, dann Normalen
    h = np.where(mortar, -0.01 * p["bump"], 0.0)
    for _ in range(2):
        h = (h + np.roll(h, 1, 0) + np.roll(h, -1, 0) + np.roll(h, 1, 1) + np.roll(h, -1, 1)) / 5
    du, dv = TU / ss, TV / ss
    dhdu = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * du)
    dhdv = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * dv)
    nrm = np.stack([-dhdu, -dhdv, np.ones_like(h)], axis=2)
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    down = lambda a: a.reshape(TEX, 2, TEX, 2, -1).mean(axis=(1, 3))
    color, nrm = down(color), down(nrm)
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    img_c = save_image(f"{name}_farbe", lin2srgb(color), "JPEG")
    img_n = save_image(f"{name}_normal", 0.5 + 0.5 * nrm, "PNG")
    return img_c, img_n, TU, TV


def rebuild_material(mat, img_c, img_n, rough):
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = rough
    tc = nt.nodes.new("ShaderNodeTexImage")
    tc.image = img_c
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = img_n
    nm = nt.nodes.new("ShaderNodeNormalMap")
    L = nt.links
    L.new(tc.outputs["Color"], b.inputs["Base Color"])
    L.new(tn.outputs["Color"], nm.inputs["Color"])
    L.new(nm.outputs["Normal"], b.inputs["Normal"])
    L.new(b.outputs["BSDF"], out.inputs["Surface"])


TILES = {}       # Materialname -> (TU, TV, Modus)
for i, mat in enumerate(m for m in bpy.data.materials if m.users and m.use_nodes):
    p = pattern_params(mat)
    if p is None:
        continue
    img_c, img_n, TU, TV = make_tile(mat.name, p, seed=11 + i)
    rebuild_material(mat, img_c, img_n, p["rough"])
    TILES[mat.name] = (TU, TV, p["mode"])
    print(f"TEXTUR {mat.name}: Kachel {TU:.3f} x {TV:.3f} m, Modus {p['mode']}")

# Rasen: Rauschen -> mittlere Farbe
if "Rasen" in bpy.data.materials:
    m = bpy.data.materials["Rasen"]
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    for l in list(b.inputs["Base Color"].links) + list(b.inputs["Normal"].links):
        nt.links.remove(l)
    b.inputs["Base Color"].default_value = (0.032, 0.070, 0.015, 1)

# ---------------------------------------------------------------------------
# UV-Koordinaten in Weltkoordinaten (wie im Shader)
# ---------------------------------------------------------------------------
for o in bpy.data.objects:
    if o.type != "MESH":
        continue
    me = o.data
    names = [s.material.name if s.material else "" for s in o.material_slots]
    if not any(n in TILES for n in names):
        continue
    uvl = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
    mw = o.matrix_world
    nmat = mw.to_3x3().inverted().transposed()
    for poly in me.polygons:
        mname = names[poly.material_index] if poly.material_index < len(names) else ""
        if mname not in TILES:
            continue
        TU, TV, mode = TILES[mname]
        n = (nmat @ poly.normal).normalized()
        for li in poly.loop_indices:
            w = mw @ me.vertices[me.loops[li].vertex_index].co
            if mode == "wall" and abs(n.z) > 0.7:
                uv = (w.x / TU, w.y / TV)            # waagrechte Flächen: Draufsicht
            elif mode == "wall":
                uv = ((w.x + w.y) / TU, w.z / TV)
            else:
                uv = (w.x / TU, w.z / TV)
            uvl.data[li].uv = uv

# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------
kw = dict(filepath=OUT, export_format="GLB", use_selection=False, export_cameras=False,
          export_lights=False, export_apply=True, export_yup=True, export_tangents=True,
          export_image_format="AUTO", export_animations=False, export_extras=False)
if DRACO:
    kw.update(export_draco_mesh_compression_enable=True, export_draco_mesh_compression_level=6)
bpy.ops.export_scene.gltf(**kw)

for f in os.listdir(TEXDIR):
    os.remove(os.path.join(TEXDIR, f))
os.rmdir(TEXDIR)
tris = 0
for o in bpy.data.objects:
    if o.type == "MESH":
        o.data.calc_loop_triangles()
        tris += len(o.data.loop_triangles)
print(f"GLB {OUT}: {os.path.getsize(OUT) / 1e6:.2f} MB, {len(bpy.data.objects)} Objekte, {tris} Dreiecke")
