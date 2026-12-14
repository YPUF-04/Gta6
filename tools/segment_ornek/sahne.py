"""Segment Zero tarzı 5-6 sn örnek: 3D siper dünyası + 2D (kesik kâğıt) karakterler + hep hareketli kamera.
Kullanım: python sahne.py <parca_klasoru> <zaman.json> <cikti_klasoru> [kare_listesi]"""
import json
import math
import random
import sys

import bpy
from mathutils import Vector

PARCA, ZAMAN, CIKTI = sys.argv[1], sys.argv[2], sys.argv[3]
SECIM = [int(x) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else None
W, H, ORNEK, FPS = 540, 960, 12, 30
Z = json.load(open(ZAMAN))
SURE = Z["sure"]
rnd = random.Random(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.image_settings.file_format = "PNG"
sc.render.engine = "BLENDER_EEVEE_NEXT"
ee = sc.eevee
for k, v in (("taa_render_samples", ORNEK), ("use_raytracing", True), ("use_shadows", True), ("shadow_ray_count", 2),
             ("shadow_step_count", 8), ("use_gtao", True), ("gtao_distance", 0.8), ("fast_gi_distance", 3.0)):
    try:
        setattr(ee, k, v)
    except Exception:
        pass
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = 0.15
except Exception:
    sc.view_settings.view_transform = "Standard"


# ------------------------------------------------------------------ malzemeler
def _lin(c):
    f = lambda v: (v / 255) / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4
    return (f(c[0]), f(c[1]), f(c[2]), 1.0)


def mat_doku(ad, r1, r2, olcek=4.0, kabarti=0.35, puruz=0.9, ucuncu=None, gerdir=(1, 1, 1), detay=8.0):
    """Gürültüyle karışan iki-üç renk + kabartı: toprak, tahta, çuval bezi..."""
    m = bpy.data.materials.new(ad)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = gerdir
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = olcek
    nz.inputs["Detail"].default_value = detay
    nz.inputs["Roughness"].default_value = 0.6
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    rm = nt.nodes.new("ShaderNodeValToRGB")
    e = rm.color_ramp.elements
    e[0].position, e[0].color = 0.3, _lin(r1)
    e[1].position, e[1].color = 0.7, _lin(r2)
    if ucuncu:
        e3 = e.new(0.5)
        e3.color = _lin(ucuncu)
    nt.links.new(nz.outputs["Fac"], rm.inputs["Fac"])
    nt.links.new(rm.outputs["Color"], p.inputs["Base Color"])
    bm = nt.nodes.new("ShaderNodeBump")
    bm.inputs["Strength"].default_value = kabarti
    nz2 = nt.nodes.new("ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = olcek * 6
    nz2.inputs["Detail"].default_value = 6
    nt.links.new(mp.outputs["Vector"], nz2.inputs["Vector"])
    nt.links.new(nz2.outputs["Fac"], bm.inputs["Height"])
    nt.links.new(bm.outputs["Normal"], p.inputs["Normal"])
    p.inputs["Roughness"].default_value = puruz
    return m


def mat_duz(ad, renk, puruz=0.7, isik=0.0, metal=0.0):
    m = bpy.data.materials.new(ad)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = _lin(renk)
    p.inputs["Roughness"].default_value = puruz
    p.inputs["Metallic"].default_value = metal
    if isik:
        p.inputs["Emission Color"].default_value = _lin(renk)
        p.inputs["Emission Strength"].default_value = isik
    return m


TOPRAK = mat_doku("toprak", (92, 64, 42), (150, 112, 74), 3.0, 0.5, ucuncu=(118, 84, 56))
TOPRAK_DUVAR = mat_doku("toprakduvar", (78, 54, 36), (132, 96, 62), 2.2, 0.7, ucuncu=(104, 72, 48))
TAHTA = mat_doku("tahta", (96, 66, 40), (150, 108, 66), 6.0, 0.25, gerdir=(1, 1, 14), detay=4)
CUVAL = mat_doku("cuval", (168, 146, 104), (214, 192, 146), 12.0, 0.4, puruz=1.0)
CIMEN = mat_doku("cimen", (92, 118, 46), (176, 168, 78), 1.2, 0.2, ucuncu=(140, 150, 60))
TAS = mat_doku("tas", (110, 104, 98), (170, 162, 150), 8.0, 0.6)
KIRMIZI = mat_duz("gelincik", (205, 30, 30), 0.6)
SAP = mat_duz("sap", (70, 100, 40))
TEL = mat_duz("tel", (60, 58, 56), 0.4, metal=0.8)
BEYAZ = mat_duz("lobut", (240, 236, 228), 0.35)
LOBUT_K = mat_duz("lobutk", (190, 30, 30), 0.35)
DUMAN = mat_duz("duman", (150, 146, 140), 1.0)


def nesne(ad, me, konum=(0, 0, 0), malz=None, don=(0, 0, 0), olcek=(1, 1, 1)):
    ob = bpy.data.objects.new(ad, me)
    sc.collection.objects.link(ob)
    ob.location, ob.rotation_euler, ob.scale = konum, don, olcek
    if malz and len(me.materials) == 0:
        me.materials.append(malz)
    return ob


def me_kutu(ad, sx, sy, sz):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz))
    me = bpy.data.meshes.new(ad)
    bm.to_mesh(me)
    return me


def me_kure(ad, seg=16, halka=10):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=halka, radius=1.0)
    me = bpy.data.meshes.new(ad)
    bm.to_mesh(me)
    for p in me.polygons:
        p.use_smooth = True
    return me


def me_ikosa(ad, alt=1):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=alt, radius=1.0)
    r = random.Random(hash(ad) % 1000)
    for v in bm.verts:
        v.co *= 0.75 + 0.5 * r.random()
    me = bpy.data.meshes.new(ad)
    bm.to_mesh(me)
    return me


def me_silindir(ad, r1, r2, h, seg=12):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    me = bpy.data.meshes.new(ad)
    bm.to_mesh(me)
    for p in me.polygons:
        p.use_smooth = True
    return me


def engebe(ob, guc=0.12, olcek=0.6, bol=5):
    """yüzeyi engebeli toprak yap (alt bölme + yer değiştirme)"""
    md = ob.modifiers.new("bol", "SUBSURF")
    md.levels = md.render_levels = bol
    md.subdivision_type = "SIMPLE"
    tx = bpy.data.textures.new(ob.name + "_tx", "CLOUDS")
    tx.noise_scale = olcek
    d = ob.modifiers.new("eng", "DISPLACE")
    d.texture = tx
    d.strength = guc
    d.texture_coords = "GLOBAL"


# ------------------------------------------------------------------ dünya: gökyüzü + güneş
w = bpy.data.worlds.new("dunya")
sc.world = w
w.use_nodes = True
nt = w.node_tree
bg = nt.nodes["Background"]
try:
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_elevation = math.radians(14)
    sky.sun_rotation = math.radians(205)
    sky.altitude = 200
    sky.air_density = 1.4
    sky.dust_density = 2.5
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    rmp = nt.nodes.new("ShaderNodeValToRGB")
    e = rmp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (1.0, 0.62, 0.38, 1)
    e[1].position, e[1].color = 0.32, (0.16, 0.36, 0.85, 1)
    e2 = e.new(0.08)
    e2.color = (0.85, 0.72, 0.62, 1)
    nt.links.new(sep.outputs["Z"], rmp.inputs["Fac"])
    km = nt.nodes.new("ShaderNodeMix")
    km.data_type = "RGBA"
    km.blend_type = "MULTIPLY"
    km.inputs["Factor"].default_value = 0.85
    nt.links.new(sky.outputs["Color"], km.inputs[6])
    nt.links.new(rmp.outputs["Color"], km.inputs[7])
    nt.links.new(km.outputs[2], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.5
except Exception as e:
    print("GOK YOK", e)
    bg.inputs["Color"].default_value = (0.5, 0.62, 0.8, 1)
gunes = bpy.data.lights.new("gunes", "SUN")
gunes.energy = 4.2
gunes.color = (1.0, 0.8, 0.6)
gunes.angle = math.radians(1.2)
g = bpy.data.objects.new("gunes", gunes)
sc.collection.objects.link(g)
g.rotation_euler = (math.radians(66), 0, math.radians(32))
dolgu = bpy.data.lights.new("dolgu", "SUN")
dolgu.energy = 0.6
dolgu.color = (0.6, 0.72, 1.0)
try:
    dolgu.use_shadow = False
except Exception:
    pass
d_ = bpy.data.objects.new("dolgu", dolgu)
sc.collection.objects.link(d_)
d_.rotation_euler = (math.radians(55), 0, math.radians(30))

# ------------------------------------------------------------------ siper
DUVAR_Y, DERIN = 1.35, 2.05
zemin = nesne("zemin", me_kutu("zemin", 18, 7, 0.1), (0, -1.5, -0.05), TOPRAK)
engebe(zemin, 0.06, 0.5, 4)
duvar = nesne("duvar", me_kutu("duvar", 18, 0.5, DERIN + 0.3), (0, DUVAR_Y + 0.25, DERIN / 2 - 0.1), TOPRAK_DUVAR)
engebe(duvar, 0.14, 0.45, 5)
# siper önü duvarı da (kameranın arkasında, yansıma/gölge için)
on_duvar = nesne("onduvar", me_kutu("onduvar", 18, 0.5, DERIN), (0, -4.4, DERIN / 2), TOPRAK_DUVAR)
# üstteki tarla
tarla = nesne("tarla", me_kutu("tarla", 80, 60, 0.1), (0, DUVAR_Y + 30.5, DERIN), CIMEN)
engebe(tarla, 0.25, 1.5, 4)
# tahta kaplama: dikmeler + yatay tahtalar
dikme_me = me_kutu("dikme", 0.11, 0.1, DERIN)
for i in range(-7, 8):
    x = i * 1.15 + rnd.uniform(-0.08, 0.08)
    nesne("dikme", dikme_me, (x, DUVAR_Y - 0.03, DERIN / 2 - 0.05), TAHTA, (0, rnd.uniform(-0.04, 0.04), 0))
tahta_me = me_kutu("tahta", 1.18, 0.05, 0.22)
for i in range(-7, 7):
    for j in range(5):
        if rnd.random() < 0.12:
            continue
        nesne("tahta", tahta_me, (i * 1.15 + 0.57, DUVAR_Y - 0.07 + rnd.uniform(-0.01, 0.01), 0.25 + j * 0.27),
              TAHTA, (rnd.uniform(-0.02, 0.02), 0, rnd.uniform(-0.03, 0.03)))
# yerde tahta yürüme yolu (ızgara)
izgara_me = me_kutu("izgara", 0.18, 1.1, 0.05)
for i in range(-22, 23):
    nesne("izgara", izgara_me, (i * 0.27, 0.35, 0.03), TAHTA, (0, 0, rnd.uniform(-0.04, 0.04)))
# kum torbaları (iki sıra, siperin üstünde)
torba_me = me_kure("torba", 16, 10)
for sira in range(2):
    for i in range(-16, 17):
        x = i * 0.5 + (0.25 if sira else 0) + rnd.uniform(-0.04, 0.04)
        nesne("torba", torba_me, (x, DUVAR_Y + 0.1 + sira * 0.05, DERIN + 0.12 + sira * 0.2), CUVAL,
              (rnd.uniform(-0.1, 0.1), rnd.uniform(-0.15, 0.15), rnd.uniform(-0.2, 0.2)),
              (0.27, 0.2, 0.11 + rnd.uniform(-0.01, 0.02)))
# taşlar / moloz (siper dibinde ve kenarlarda)
tas_me = [me_ikosa(f"tas{i}", 1) for i in range(6)]
for i in range(170):
    x = rnd.uniform(-6, 6)
    y = rnd.choice([rnd.uniform(-2.6, -0.6), rnd.uniform(0.9, DUVAR_Y - 0.12)])
    r = rnd.uniform(0.02, 0.09) * (1.6 if rnd.random() < 0.1 else 1)
    nesne("tas", rnd.choice(tas_me), (x, y, r * 0.5), TAS if rnd.random() < 0.6 else TOPRAK,
          (rnd.random() * 3, rnd.random() * 3, rnd.random() * 3), (r, r * rnd.uniform(0.7, 1.2), r * 0.7))
# tarlada gelincik + ot öbekleri
ot_me = me_silindir("ot", 0.04, 0.0, 0.32, 5)
cicek_me = me_kure("cicek", 8, 5)
for i in range(520):
    x, y = rnd.uniform(-9, 9), rnd.uniform(DUVAR_Y + 0.6, 14)
    if rnd.random() < 0.55:
        nesne("ot", ot_me, (x, y, DERIN + 0.12), SAP, (rnd.uniform(-0.3, 0.3), rnd.uniform(-0.3, 0.3), 0),
              (1, 1, rnd.uniform(0.6, 1.4)))
    else:
        h = rnd.uniform(0.25, 0.5)
        nesne("sap", ot_me, (x, y, DERIN + h / 2), SAP, (0, 0, 0), (0.25, 0.25, h / 0.32))
        nesne("cicek", cicek_me, (x, y, DERIN + h), KIRMIZI, (0, 0, 0), (0.05, 0.05, 0.025))
for i in range(90):
    x, y = rnd.uniform(-5, 5), DUVAR_Y + rnd.uniform(0.15, 0.5)
    h = rnd.uniform(0.15, 0.4)
    nesne("sap2", ot_me, (x, y, DERIN + 0.3 + h / 2), SAP, (rnd.uniform(-0.25, 0.25), rnd.uniform(-0.25, 0.25), 0), (0.25, 0.25, h / 0.32))
    if rnd.random() < 0.6:
        nesne("cicek2", cicek_me, (x, y, DERIN + 0.3 + h), KIRMIZI, (0, 0, 0), (0.045, 0.045, 0.022))
# dikenli tel
kazik_me = me_kutu("kazik", 0.05, 0.05, 1.0)
for i in range(-6, 7):
    x = i * 1.6
    nesne("kazik", kazik_me, (x, DUVAR_Y + 2.6, DERIN + 0.45), TAHTA, (rnd.uniform(-0.15, 0.15), 0, 0))
for zz in (0.35, 0.65, 0.85):
    cu = bpy.data.curves.new("tel", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 0.006
    sp = cu.splines.new("POLY")
    n = 120
    sp.points.add(n - 1)
    for k in range(n):
        x = -10 + 20 * k / (n - 1)
        sp.points[k].co = (x, DUVAR_Y + 2.6 + 0.04 * math.sin(k * 2.1), DERIN + zz + 0.04 * math.cos(k * 2.1) - 0.05 * math.sin(x * 2), 1)
    o = bpy.data.objects.new("tel", cu)
    sc.collection.objects.link(o)
    cu.materials.append(TEL)
# uzakta ağaçlar
agac_me = me_silindir("agac", 1.0, 0.0, 3.0, 8)
gov_me = me_silindir("gov", 0.12, 0.1, 1.2, 6)
YAPRAK = mat_doku("yaprak", (40, 70, 34), (88, 120, 56), 3.0, 0.3)
for i in range(40):
    x, y = rnd.uniform(-30, 30), rnd.uniform(22, 40)
    s = rnd.uniform(0.8, 1.6)
    nesne("gov", gov_me, (x, y, DERIN + 0.6 * s), TAHTA, olcek=(s, s, s))
    nesne("agac", agac_me, (x, y, DERIN + 2.4 * s), YAPRAK, olcek=(s, s, s))
# bowling lobutları (hikayenin şakası) + sandık
lobut_me = me_kure("lobut", 12, 10)
for i, (x, y) in enumerate(((1.55, 0.55), (1.8, 0.75), (1.35, 0.85), (-1.9, 0.7))):
    nesne("lobut", lobut_me, (x, y, 0.2), BEYAZ, (0, 0, 0), (0.07, 0.07, 0.2))
    nesne("lobutbas", lobut_me, (x, y, 0.42), BEYAZ, (0, 0, 0), (0.05, 0.05, 0.06))
    nesne("lobutser", me_silindir(f"ls{i}", 0.058, 0.058, 0.025), (x, y, 0.34), LOBUT_K)
nesne("sandik", me_kutu("sandik", 0.6, 0.42, 0.42), (-2.3, 0.95, 0.21), TAHTA, (0, 0, 0.25))
# uzak duman sütunu
duman_me = me_kure("duman", 12, 8)
DUMANLAR = []
for i in range(10):
    o = nesne("duman", duman_me, (6.5 + rnd.uniform(-0.6, 0.6), 30, DERIN + 1 + i * 1.3), DUMAN,
              olcek=(1.2 + i * 0.25,) * 3)
    DUMANLAR.append((o, Vector(o.location), i))

BULUT = bpy.data.materials.new("bulut")       # çizgi film bulutu: altı hafif gri-mor, üstü parlak beyaz
BULUT.use_nodes = True
_n = BULUT.node_tree
_n.nodes.clear()
_em = _n.nodes.new("ShaderNodeEmission")
_cikis = _n.nodes.new("ShaderNodeOutputMaterial")
_gc = _n.nodes.new("ShaderNodeNewGeometry")
_sx = _n.nodes.new("ShaderNodeSeparateXYZ")
_n.links.new(_gc.outputs["Normal"], _sx.inputs["Vector"])
_rp = _n.nodes.new("ShaderNodeValToRGB")
_rp.color_ramp.elements[0].position, _rp.color_ramp.elements[0].color = 0.25, (0.62, 0.62, 0.78, 1)
_rp.color_ramp.elements[1].position, _rp.color_ramp.elements[1].color = 0.75, (1.0, 0.97, 0.92, 1)
_mt = _n.nodes.new("ShaderNodeMath")
_mt.operation = "MULTIPLY_ADD"
_mt.inputs[1].default_value = 0.5
_mt.inputs[2].default_value = 0.5
_n.links.new(_sx.outputs["Z"], _mt.inputs[0])
_n.links.new(_mt.outputs[0], _rp.inputs["Fac"])
_n.links.new(_rp.outputs["Color"], _em.inputs["Color"])
_em.inputs["Strength"].default_value = 1.6
_n.links.new(_em.outputs[0], _cikis.inputs["Surface"])
BULUTLAR = []
bulut_me = me_kure("bulutme", 20, 12)
try:
    BULUT.use_backface_culling = False
except Exception:
    pass
for i in range(11):            # kameranın baktığı yay boyunca (sol: çavuş, sağ: asker)
    cx, cy, cz = -190 + i * 27 + rnd.uniform(-8, 8), rnd.uniform(240, 290), rnd.uniform(50, 105)
    for j in range(16):
        u = rnd.uniform(-1, 1)
        r = rnd.uniform(6, 13) * (1.15 - 0.5 * abs(u))
        o = nesne("bulut", bulut_me, (cx + u * 30, cy + rnd.uniform(-4, 4), cz + r * 0.5 + rnd.uniform(-2, 4) * (1 - abs(u))),
                  BULUT, olcek=(r * 1.1, r, r * 0.85))
        BULUTLAR.append((o, Vector(o.location)))
KOK = mat_duz("kok", (70, 48, 30), 0.9)
for i in range(70):          # duvardan taşan taşlar
    x, z = rnd.uniform(-6, 6), rnd.uniform(0.1, DERIN - 0.1)
    r = rnd.uniform(0.03, 0.1)
    nesne("dtas", rnd.choice(tas_me), (x, DUVAR_Y - 0.06, z), TAS, (rnd.random() * 3, rnd.random() * 3, 0), (r, r * 0.6, r * 0.8))

# ------------------------------------------------------------------ toz zerreleri (güneşte parlayan) + düşen toprak
TOZ = []
toz_me = me_kure("toz", 6, 4)
TOZ_M = mat_duz("tozm", (255, 214, 150), 1.0, isik=1.6)
for i in range(150):
    p = Vector((rnd.uniform(-2.5, 2.5), rnd.uniform(-1.5, 1.2), rnd.uniform(0.3, 2.3)))
    o = nesne("toz", toz_me, p, TOZ_M, olcek=(rnd.uniform(0.0015, 0.0032),) * 3)
    TOZ.append((o, p, rnd.random() * 6.28, rnd.uniform(0.04, 0.1)))
TOPAK = []
for i in range(46):
    p = Vector((rnd.uniform(-2.2, 2.2), DUVAR_Y - rnd.uniform(0.05, 0.4), DERIN + rnd.uniform(0.0, 0.3)))
    r = rnd.uniform(0.012, 0.04)
    o = nesne("topak", rnd.choice(tas_me), p, TOPRAK, olcek=(r,) * 3)
    TOPAK.append((o, p, rnd.uniform(0.0, 0.5), Vector((rnd.uniform(-0.3, 0.3), rnd.uniform(-0.9, -0.2), rnd.uniform(0, 0.6)))))

# ------------------------------------------------------------------ 2D karakterler (kâğıt kesik parçalar)
K = 0.00205     # metre / piksel
_IMG = {}


def resim(ad):
    if ad not in _IMG:
        _IMG[ad] = bpy.data.images.load(f"{PARCA}/{ad}.png")
        _IMG[ad].alpha_mode = "STRAIGHT"
    return _IMG[ad]


def parca_mat(ad, img):
    m = bpy.data.materials.new(ad)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    tx = nt.nodes.new("ShaderNodeTexImage")
    tx.image = img
    tx.interpolation = "Cubic"
    nt.links.new(tx.outputs["Color"], p.inputs["Base Color"])
    nt.links.new(tx.outputs["Alpha"], p.inputs["Alpha"])
    nt.links.new(tx.outputs["Color"], p.inputs["Emission Color"])
    p.inputs["Emission Strength"].default_value = 0.22       # gölgede bile çizgi film gibi canlı kalsın
    p.inputs["Roughness"].default_value = 0.9
    try:
        p.inputs["Specular IOR Level"].default_value = 0.1
    except Exception:
        pass
    for k, v in (("surface_render_method", "DITHERED"), ("use_transparent_shadow", True)):
        try:
            setattr(m, k, v)
        except Exception:
            pass
    try:
        m.blend_method = "HASHED"
        m.shadow_method = "HASHED"
    except Exception:
        pass
    return m, tx


def duzlem(ad, img_ad, pivot, ebeveyn, konum, derinlik=0.0):
    img = resim(img_ad)
    w, h = img.size
    px, py = pivot
    vs = [((0 - px) * K, 0, (py - h) * K), ((w - px) * K, 0, (py - h) * K), ((w - px) * K, 0, (py - 0) * K), ((0 - px) * K, 0, (py - 0) * K)]
    me = bpy.data.meshes.new(ad)
    me.from_pydata(vs, [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = c
    m, tx = parca_mat(ad, img)
    me.materials.append(m)
    ob = bpy.data.objects.new(ad, me)
    sc.collection.objects.link(ob)
    ob.parent = ebeveyn
    ob.location = (konum[0], derinlik, konum[1])
    return ob, tx


def karakter(ad, x, y):
    kok = bpy.data.objects.new(ad, None)
    sc.collection.objects.link(kok)
    kok.location = (x, y, 0)
    c = {"kok": kok, "ad": ad, "x0": Vector((x, y, 0))}
    c["bacak"] = [duzlem(f"{ad}_bacak{s}", f"{ad}_bacak", (45, 2), kok, (s * 0.11, 0.46), 0.006)[0] for s in (-1, 1)]
    govde_k = bpy.data.objects.new(ad + "_govdek", None)
    sc.collection.objects.link(govde_k)
    govde_k.parent = kok
    govde_k.location = (0, 0, 0.42)
    c["govdek"] = govde_k
    c["govde"] = duzlem(f"{ad}_govde", f"{ad}_govde", (150, 300), govde_k, (0, 0), 0.0)[0]
    c["kol"] = {}
    for s in (-1, 1):
        c["kol"][s] = duzlem(f"{ad}_kol{s}", f"{ad}_kol", (40, 10), govde_k, (s * 0.205, 0.53), 0.008 if s < 0 else -0.012)[0]
    c["kafa"], c["kafa_tx"] = duzlem(f"{ad}_kafa", f"{ad}_kapali", (210, 423), govde_k, (0, 0.585), -0.006)
    for durum in ("kapali", "acik", "yarim", "kirp"):
        resim(f"{ad}_{durum}")
    return c


CAVUS = karakter("cavus", -0.55, 0.05)
ASKER = karakter("asker", 0.62, 0.22)

# ------------------------------------------------------------------ kamera
cam_d = bpy.data.cameras.new("kamera")
cam = bpy.data.objects.new("kamera", cam_d)
sc.collection.objects.link(cam)
sc.camera = cam
cam_d.sensor_fit = "VERTICAL"
cam_d.sensor_height = 24
cam_d.dof.use_dof = True
cam_d.dof.aperture_fstop = 2.0
cam_d.clip_end = 600


def yumusak(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def kar(a, b, u):
    return a + (b - a) * u


def konusma(kel, t):
    """o an konuşuyor mu + ağız durumu"""
    for a, b, w in kel:
        if a - 0.03 <= t <= b + 0.02:
            ph = math.sin((t - a) * 26)
            return True, "acik" if ph > 0.2 else "yarim" if ph > -0.5 else "kapali"
    return False, "kapali"


def vurgu(kel, t, kelime):
    for a, b, w in kel:
        if w.lower().startswith(kelime) and a - 0.1 <= t <= b + 0.35:
            return math.sin(math.pi * min(1, (t - a + 0.1) / (b - a + 0.45)))
    return 0.0


def billboard(c, cam_konum):
    d = cam_konum - c["kok"].location
    c["kok"].rotation_euler = (0, 0, math.atan2(d.x, -d.y))


def kirp_zamani(t, zamanlar):
    return any(z <= t <= z + 0.13 for z in zamanlar)


def kare(f):
    t = f / FPS
    # --- kamera: tek sürekli hareket; çavuşa yaklaş, sonra askere kay (odak çekimi)
    sarsinti = max(0.0, 1 - t / 0.55)
    gec = yumusak((t - 3.05) / 0.6)
    u1 = yumusak(t / 3.2)
    u2 = yumusak((t - 3.3) / (SURE - 3.3))
    poz1 = Vector((kar(1.05, 0.35, u1), kar(-3.5, -2.35, u1), kar(0.8, 1.18, u1)))
    poz2 = Vector((kar(0.05, 0.42, u2), kar(-2.3, -1.65, u2), kar(1.2, 1.3, u2)))
    poz = poz1.lerp(poz2, gec) + Vector((0.05, -1.5, 0.1)) * math.sin(math.pi * gec)
    hedef1 = Vector((-0.5, 0.05, kar(1.7, 1.22, yumusak(t / 1.4))))
    hedef = hedef1.lerp(Vector((0.6, 0.22, 1.24)), gec)
    el = Vector((math.sin(t * 1.7) * 0.012, 0, math.sin(t * 2.3 + 1) * 0.01))
    el += Vector((math.sin(t * 61) * 0.03, 0, math.cos(t * 53) * 0.03)) * sarsinti
    cam.location = poz + el
    cam.rotation_euler = (hedef - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.rotation_euler.rotate_axis("Z", math.radians(-2.5 + 4 * gec) + 0.02 * sarsinti * math.sin(t * 40))
    cam_d.lens = kar(30, 36, u1) * (1 - gec) + kar(34, 40, u2) * gec - 6 * math.sin(math.pi * gec)
    odak = Vector((-0.55, 0.05, 1.2)).lerp(Vector((0.62, 0.22, 1.2)), yumusak((t - 3.15) / 0.5))
    cam_d.dof.focus_distance = (odak - cam.location).length
    # --- karakterler
    for c, kel, ben in ((CAVUS, Z["cavus"], "cavus"), (ASKER, Z["asker"], "asker")):
        billboard(c, cam.location)
        konus, agiz = konusma(kel, t)
        kirp = kirp_zamani(t, (1.15, 3.0) if ben == "cavus" else (0.8, 2.35, 5.6))
        c["kafa_tx"].image = resim(f"{ben}_{'kirp' if kirp and not konus else agiz}")
        nefes = math.sin(t * 2.4 + (0 if ben == "cavus" else 1.3))
        gk = c["govdek"]
        gk.location.z = 0.42 + 0.006 * nefes
        gk.rotation_euler.y = 0.025 * math.sin(t * 1.3 + (0 if ben == "cavus" else 2))
        kafa = c["kafa"]
        kafa.rotation_euler.y = 0.04 * math.sin(t * 1.9 + (0.5 if ben == "cavus" else 2.2))
        kafa.location.z = 0.585
        kol_on, kol_arka = 0.06 * math.sin(t * 1.6), -0.06 * math.sin(t * 1.4 + 1)
        if ben == "cavus":
            # öfkeli: konuşurken kafa öne-arkaya, yumruk havada sallanır, "war" ve "sandcastle"da vurgu
            v = max(vurgu(kel, t, "war"), vurgu(kel, t, "sand"))
            if konus:
                kafa.rotation_euler.y += 0.07 * math.sin(t * 9)
                kafa.location.z += 0.012 * abs(math.sin(t * 13))
            kol_ust = yumusak((t - 0.3) / 0.35) * (1 - yumusak((t - 2.9) / 0.4))
            kol_on = -2.35 * kol_ust + 0.18 * math.sin(t * 15) * kol_ust - 0.35 * v
            gk.location.z += 0.03 * v
            gk.rotation_euler.y += -0.06 * v
            # sarsıntıda irkilme
            gk.location.z += 0.04 * sarsinti * abs(math.sin(t * 30))
        else:
            # asker: umursamaz; kendi cümlesinde omuz silker, kafayı yana yatırır
            sil = yumusak((t - 3.6) / 0.3) * (1 - yumusak((t - 5.4) / 0.5))
            kol_on = 0.55 * sil + 0.06 * math.sin(t * 1.6)
            kol_arka = -0.55 * sil - 0.06 * math.sin(t * 1.4)
            gk.location.z += 0.025 * sil * abs(math.sin((t - 3.6) * 5))
            kafa.rotation_euler.y += 0.12 * sil
            if konus:
                kafa.rotation_euler.y += 0.03 * math.sin(t * 8)
            # çavuş bağırırken hafif geri çekilir
            gk.rotation_euler.y += 0.05 * vurgu(Z["cavus"], t, "war")
        c["kol"][1].rotation_euler.y = kol_on if ben == "cavus" else -kol_on
        c["kol"][-1].rotation_euler.y = kol_arka if ben == "cavus" else -kol_arka
    # --- toz zerreleri süzülür, toprak topakları düşer, duman yükselir
    for o, p, faz, hiz in TOZ:
        o.location = p + Vector((math.sin(t * 0.7 + faz) * 0.08 + t * hiz * 0.4, math.cos(t * 0.5 + faz) * 0.05, math.sin(t * 0.9 + faz) * 0.06 + t * hiz * 0.2))
    for o, p, gecik, v in TOPAK:
        tt = max(0.0, t - gecik)
        z = p.z + v.z * tt - 4.9 * tt * tt
        if z < 0.02:
            z = 0.02
        o.location = (p.x + v.x * tt, max(p.y + v.y * tt, -1.0), z)
    for o, p in BULUTLAR:
        o.location = p + Vector((0.6 * t, 0, 0))
    for o, p, i in DUMANLAR:
        o.location = p + Vector((0.25 * t, 0, 0.35 * t))
        o.scale = (1.2 + i * 0.25 + 0.05 * t,) * 3


sys.path.insert(0, "/home/user/Gta6")
from klipci.blender_sahne import sinema_son_islem  # noqa: E402
sinema_son_islem(sc)
kareler = SECIM if SECIM is not None else list(range(int(SURE * FPS)))
import os
os.makedirs(CIKTI, exist_ok=True)
for n, f in enumerate(kareler):
    kare(f)
    sc.frame_current = f
    sc.render.filepath = f"{CIKTI}/{f:05d}.png"
    bpy.ops.render.render(write_still=True)
    if n % 10 == 0:
        print("ILERLEME", n + 1, len(kareler), flush=True)
print("BITTI", flush=True)
