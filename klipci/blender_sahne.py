"""Blender içinde çalışan 3D sahne çizici (hikaye videoları için).

Kullanım (bot kendisi çağırır):
    blender -b --factory-startup --python klipci/blender_sahne.py -- plan.json cikti_klasoru

plan.json'u klipci/hikaye3d.py hazırlar: sahneler (mekân, kişiler, ifadeler), çekimler (kamera), ağız aralıkları.
Her kare cikti_klasoru/00000.jpg ... olarak yazılır. Yazılar, ses ve soru kartı sonradan Python tarafında eklenir.

Tarz: yuvarlak beyaz kafalı, ince siyah çerçeveli 3D karakterler; parlak renkli, düşük poligonlu 3D mekânlar;
yumuşak güneş ışığı ve arka planı bulanıklaştıran sinematik kamera.
"""
import json
import math
import os
import sys
import time

import bpy  # noqa: I001  (bpy önce yüklenmeli; bmesh onunla gelir)
import bmesh
from mathutils import Euler, Vector

SIS = [True]          # uzak plan pus (derinlik hissi); plan "sis": false ile kapanır
SINEMA = [False]      # plan["gorunum"] == "sinema": sinematik karakter, kamera, ışık
_TUR = ["dis"]        # o an çizilen sahnenin türü (ic / dis)
_MOD = ["genis"]      # o anki çekim modu (yakın planda baş üstü kara bulut kadraja sığmaz)
ARALIK = 60.0          # her sahne dünyada kendi yerine kurulur (x = sahne_no * ARALIK)
KAFA_R = 0.5
KAFA_Z = 1.42


# ----------------------------------------------------------------------------------------------- yardımcılar
def _lin(c):
    """0-255 sRGB -> doğrusal renk."""
    def f(v):
        v = max(0.0, min(1.0, v / 255.0))
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (f(c[0]), f(c[1]), f(c[2]), 1.0)


_MAT = {}


_TOON = [False]      # karakter kurulurken True: düz, çizgi film gölgelemesi
_TOON_ACIK = [False]  # kafa/ten: gölgesi çok hafif, neredeyse düz beyaz (örnek videolardaki gibi)
# kafa biçimi: tam top değil, hafif dikey yumurta + önü biraz basık (yüz daha düz, çizgi film gibi durur)
KAFA_OLCEK = (0.95, 0.88, 1.05)


def _toon_mat(renk, isik=0.0, acik=False):
    """Çizgi film gölgelemesi: ışık iki-üç kademe (aydınlık / gölge), üstüne hafif parlaklık.
    acik: ten/kafa için gölge çok yumuşak (yüz neredeyse düz beyaz kalır, sadece kenarda hafif gölge)."""
    m = bpy.data.materials.new("toon")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    dif = nt.nodes.new("ShaderNodeBsdfDiffuse")
    dif.inputs["Color"].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    rmp = nt.nodes.new("ShaderNodeValToRGB")
    rmp.color_ramp.interpolation = "CONSTANT"
    e = rmp.color_ramp.elements
    e[0].position, e[0].color = 0.0, ((0.74, 0.72, 0.78, 1) if acik else (0.52, 0.5, 0.58, 1))
    e[1].position, e[1].color = (0.3, (0.93, 0.92, 0.95, 1)) if acik else (0.5, (0.8, 0.79, 0.84, 1))
    e3 = e.new(1.6)
    e3.color = (1.0, 1.0, 1.0, 1)
    e3.position = 0.95
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mx.inputs[0].default_value = 1.0
    renkli = [i for i in mx.inputs if i.type == "RGBA"]
    renkli[0].default_value = _lin(renk)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = (1.5 if acik else 1.2) + isik   # yüz bembeyaz dursun
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(geo.outputs["Normal"], vt.inputs[0])
    nt.links.new(vt.outputs[0], dot.inputs[0])
    nt.links.new(dot.outputs["Value"], rmp.inputs[0])
    nt.links.new(rmp.outputs[0], renkli[1])
    nt.links.new([o for o in mx.outputs if o.type == "RGBA"][0], em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


def mat(renk, puruz=0.55, metal=0.0, isik=0.0, doku=0.0, olcek=6.0):
    """doku > 0: yüzeyde hafif renk dalgalanması (asfalt, duvar, tahta gibi dursun diye)."""
    if _TOON[0] and not metal:
        anahtar = ("toon", tuple(int(x) for x in renk), isik, _TOON_ACIK[0])
        if anahtar not in _MAT:
            try:
                _MAT[anahtar] = _toon_mat(renk, isik if isik >= 1 else 0.0, _TOON_ACIK[0])
            except Exception:  # noqa: BLE001
                _TOON[0] = False
                return mat(renk, puruz, metal, isik, doku, olcek)
        return _MAT[anahtar]
    anahtar = (tuple(int(x) for x in renk), round(puruz, 2), metal, isik, doku, olcek)
    if anahtar in _MAT:
        return _MAT[anahtar]
    m = bpy.data.materials.new(f"m{len(_MAT)}")
    m.use_nodes = True
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = _lin(renk)
    if doku:
        try:
            nt = m.node_tree
            tc = nt.nodes.new("ShaderNodeTexCoord")
            nz = nt.nodes.new("ShaderNodeTexNoise")
            nz.inputs["Scale"].default_value = olcek
            nz.inputs["Detail"].default_value = 6.0
            nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
            mx = nt.nodes.new("ShaderNodeMix")
            mx.data_type = "RGBA"
            renkli = [i for i in mx.inputs if i.type == "RGBA"]
            koyu = tuple(max(0, c * (1 - doku)) for c in renk)
            renkli[0].default_value = _lin(koyu)
            renkli[1].default_value = _lin(tuple(min(255, c * (1 + doku * 0.4)) for c in renk))
            nt.links.new(nz.outputs["Fac"], mx.inputs[0])
            cikis = [o for o in mx.outputs if o.type == "RGBA"][0]
            nt.links.new(cikis, p.inputs["Base Color"])
        except Exception:  # noqa: BLE001
            pass
    p.inputs["Roughness"].default_value = puruz
    p.inputs["Metallic"].default_value = metal
    if isik:
        for ad in ("Emission Color", "Emission"):
            if ad in p.inputs:
                p.inputs[ad].default_value = _lin(renk)
                break
        if "Emission Strength" in p.inputs:
            p.inputs["Emission Strength"].default_value = isik
    _MAT[anahtar] = m
    return m


_CIZGI = None


def cizgi_mat():
    """Ters kabuk yöntemiyle siyah dış çizgi (karakterlerde)."""
    global _CIZGI
    if _CIZGI is None:
        m = bpy.data.materials.new("cizgi")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Color"].default_value = (0.01, 0.01, 0.012, 1)
        o = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(e.outputs[0], o.inputs[0])
        m.use_backface_culling = True
        _CIZGI = m
    return _CIZGI


def _boya(ob, m):
    """Malzemeyi nesneye bağla (şekil verisi paylaşılıyor; 2. yuva dış çizgi için)."""
    me = ob.data
    while len(me.materials) < 2:
        me.materials.append(None)
    for sl in ob.material_slots:
        sl.link = "OBJECT"
    ob.material_slots[0].material = m
    ob.material_slots[1].material = cizgi_mat()
    return ob


def _nesne(ad, me, konum, ebeveyn=None, don=None, olcek=None, malz=None, yumusak=True):
    ob = bpy.data.objects.new(ad, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = konum
    if don:
        ob.rotation_euler = Euler(don)
    if olcek:
        ob.scale = olcek
    if ebeveyn is not None:
        ob.parent = ebeveyn
    if yumusak and not me.get("yum"):
        for p in me.polygons:
            p.use_smooth = True
        me["yum"] = 1
    return ob


_ME = {}


def _kure_me(seg=32):
    if ("k", seg) not in _ME:
        me = bpy.data.meshes.new(f"kure{seg}")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0)
        bm.to_mesh(me)
        bm.free()
        _ME[("k", seg)] = me
    return _ME[("k", seg)]


def _kabuk_me(tur):
    """Kafayı saran kabuk: 'sac' (alın çizgisinden yukarı + ense), 'esarp' (yüz açıklığı hariç her yer)."""
    if ("s", tur) not in _ME:
        me = bpy.data.meshes.new(f"kabuk_{tur}")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1.0)
        if tur == "sac":     # alın çizgisi: öne doğru yükselen düz kesim
            no = Vector((0, 0.6, 1.0)).normalized()
            co = Vector((0, 0, 0.03)) * no.z
            co = no * 0.03 / 1.0
        else:                # yüz açıklığı: önden yuvarlak kesim (hafif aşağıda)
            no = Vector((0, 1.0, 0.18)).normalized()
            co = no * -0.72
        geo = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geo, plane_co=co, plane_no=no, clear_inner=True)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        me["yum"] = 1
        _ME[("s", tur)] = me
    return _ME[("s", tur)]


def kabuk(ad, tur, renk, ebeveyn, r, olcek=(1, 1, 1), kalin=0.03):
    ob = _nesne(ad, _kabuk_me(tur), (0, 0, 0), ebeveyn, None, (r * olcek[0], r * olcek[1], r * olcek[2]))
    _boya(ob, mat(renk, 0.6))
    md = ob.modifiers.new("kalinlik", "SOLIDIFY")
    md.thickness = kalin / r
    md.offset = -1.0
    return ob


def _yarimdisk_me():
    """Üstü düz, altı yuvarlak 'D' ağız şekli (XZ düzleminde, -Y'ye bakar)."""
    if ("d",) not in _ME:
        me = bpy.data.meshes.new("dagiz")
        bm = bmesh.new()
        bmesh.ops.create_circle(bm, cap_ends=True, segments=32, radius=1.0)
        for v in bm.verts:
            v.co.y, v.co.z = 0.0, v.co.y
        geo = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geo, plane_co=(0, 0, 0), plane_no=(0, 0, 1), clear_outer=True)
        bm.to_mesh(me)
        bm.free()
        _ME[("d",)] = me
    return _ME[("d",)]


def _yarimkure_me():
    if ("yk",) not in _ME:
        me = bpy.data.meshes.new("yarimkure")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
        geo = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(bm, geom=geo, plane_co=(0, 0, 0), plane_no=(0, 0, 1), clear_outer=True)
        bm.to_mesh(me)
        bm.free()
        for p_ in me.polygons:
            p_.use_smooth = True
        me["yum"] = 1
        _ME[("yk",)] = me
    return _ME[("yk",)]


def d_agiz(ad, kafa, konum, gen, derin):
    """Kocaman açık gülen ağız: koyu kırmızı iç + pembe dil; konum kafa yüzeyinde."""
    n = Vector(konum).normalized()
    ob = _nesne(ad, _yarimdisk_me(), konum, kafa, None, (gen, 1.0, derin), yumusak=False)
    ob.rotation_euler = n.to_track_quat("-Y", "Z").to_euler()
    _boya(ob, mat((95, 18, 30), 0.5))
    dil = _nesne(ad + "_dil", _yarimdisk_me(), (0, -0.002, -0.55), ob, None, (0.6, 1.0, 0.42), yumusak=False)
    dil.rotation_euler = Euler((math.pi, 0, 0))
    _boya(dil, mat((225, 95, 105), 0.5))
    cerceve(ob, 0.012)
    return ob


def _kutu_me(x, y, z, pah):
    k = ("b", round(x, 3), round(y, 3), round(z, 3), round(pah, 3))
    if k not in _ME:
        me = bpy.data.meshes.new("kutu")
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x *= x
            v.co.y *= y
            v.co.z *= z
        if pah > 0:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(pah, min(x, y, z) * 0.45), segments=2,
                            affect="EDGES", profile=0.5)
        bm.to_mesh(me)
        bm.free()
        _ME[k] = me
    return _ME[k]


def _sil_me(r1, r2, h, seg):
    k = ("c", round(r1, 3), round(r2, 3), round(h, 3), seg)
    if k not in _ME:
        me = bpy.data.meshes.new("sil")
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=h)
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:      # kapaklar düz, yanlar yumuşak
            p.use_smooth = abs(p.normal.z) < 0.9
        _ME[k] = me
    return _ME[k]


def kure(ad, konum, r, renk, ebeveyn=None, olcek=(1, 1, 1), don=None, puruz=0.5, isik=0.0, seg=32, malz=None, doku=0.0):
    if isinstance(ebeveyn, tuple):      # ebeveynsiz çağrıda 5. değer ölçektir
        ebeveyn, olcek = None, ebeveyn
    ob = _nesne(ad, _kure_me(seg), konum, ebeveyn, don, (r * olcek[0], r * olcek[1], r * olcek[2]))
    return _boya(ob, malz or mat(renk, puruz, isik=isik, doku=doku, olcek=40.0 if doku else 6.0))


def kutu(ad, konum, boyut, renk, ebeveyn=None, don=None, pah=0.03, puruz=0.6, isik=0.0, metal=0.0, malz=None, doku=0.0):
    ob = _nesne(ad, _kutu_me(*boyut, pah), konum, ebeveyn, don, yumusak=False)
    return _boya(ob, malz or mat(renk, puruz, metal, isik, doku))


def silindir(ad, konum, r, h, renk, ebeveyn=None, don=None, r2=None, seg=24, puruz=0.55, isik=0.0, metal=0.0, doku=0.0):
    me = _sil_me(r, r if r2 is None else r2, h, seg)
    ob = bpy.data.objects.new(ad, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = konum
    if don:
        ob.rotation_euler = Euler(don)
    if ebeveyn is not None:
        ob.parent = ebeveyn
    return _boya(ob, mat(renk, puruz, metal, isik, doku, 40.0 if doku else 6.0))


def _duz_mat(renk):
    """Işıktan etkilenmeyen düz renk (çizgi film gözü: hep bembeyaz / kapkara kalır, yüzle karışmaz)."""
    anahtar = ("duz", tuple(int(x) for x in renk))
    if anahtar not in _MAT:
        m = bpy.data.materials.new("duz")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Color"].default_value = _lin(renk)
        # sahnede pozlama -0.5: beyaz göz gri kalmasın diye biraz daha güçlü
        e.inputs["Strength"].default_value = 1.45 if min(renk) > 200 else 1.0
        o = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(e.outputs[0], o.inputs[0])
        _MAT[anahtar] = m
    return _MAT[anahtar]


def _kirp(cokgen, uzaklik):
    """Dışbükey çokgeni bir yarım düzlemle kes (uzaklik(p) >= 0 olan taraf kalır)."""
    out = []
    n = len(cokgen)
    for i in range(n):
        a, b = cokgen[i], cokgen[(i + 1) % n]
        da, db = uzaklik(a), uzaklik(b)
        if da >= 0:
            out.append(a)
        if (da >= 0) != (db >= 0):
            u = da / (da - db)
            out.append((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u))
    return out


def _icine_kirp(cokgen, kalip, pay=0.0):
    """cokgen ∩ (kalıp çokgeni, kenarlardan 'pay' kadar içeri) — ikisi de dışbükey, saat yönü tersine."""
    for i in range(len(kalip)):
        a, b = kalip[i], kalip[(i + 1) % len(kalip)]
        ex, ez = b[0] - a[0], b[1] - a[1]
        L = math.hypot(ex, ez) or 1e-9
        cokgen = _kirp(cokgen, lambda p, a=a, ex=ex, ez=ez, L=L: (ex * (p[1] - a[1]) - ez * (p[0] - a[0])) / L - pay)
        if len(cokgen) < 3:
            return []
    return cokgen


def _elips(rx, rz, cx=0.0, cz=0.0, n=40):
    return [(cx + rx * math.cos(2 * math.pi * i / n), cz + rz * math.sin(2 * math.pi * i / n)) for i in range(n)]


def yuz_cikartma(ad, merkez, cokgen, ileri, renk, ebeveyn, olcek=1.0, yuzf=None):
    """Kafa yüzeyine yapışık düz şekil (göz beyazı, göz bebeği...). merkez=(x, z) yüzeydeki yer, cokgen merkeze göre.
    Nesnenin kökü merkezde: scale.z küçülünce göz kırpar. olcek: ebeveyn ölçekliyse köşeler ona bölünür."""
    yuzf = yuzf or _yuz
    cx, cz = merkez
    o = Vector(yuzf(cx, cz, ileri))
    cm = (sum(p[0] for p in cokgen) / len(cokgen), sum(p[1] for p in cokgen) / len(cokgen))
    kose = [(Vector(yuzf(cx + px, cz + pz, ileri)) - o) / olcek for px, pz in [cm] + list(cokgen)]
    n = len(cokgen)
    me = bpy.data.meshes.new(ad)
    me.from_pydata([tuple(k) for k in kose], [], [(0, 1 + i, 1 + (i + 1) % n) for i in range(n)])
    me.update()
    me.materials.append(_duz_mat(renk))
    ob = bpy.data.objects.new(ad, me)
    bpy.context.scene.collection.objects.link(ob)
    if ebeveyn is not None:
        ob.parent = ebeveyn
    ob.location = o / olcek if olcek != 1.0 else o
    return ob


def yay(ad, noktalar, kalin, renk, ebeveyn=None, kapali=False):
    """Noktalardan geçen yuvarlak kesitli tüp (ağız, kaş çizgisi, kulp...)."""
    cu = bpy.data.curves.new(ad, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = kalin
    cu.bevel_resolution = 4
    cu.use_fill_caps = True
    cu.resolution_u = 12
    # yumuşak eğri (NURBS): kaş, ağız, göz kapağı köşeli değil düzgün kavisli görünsün
    sp = cu.splines.new("NURBS" if len(noktalar) >= 3 else "POLY")
    sp.points.add(len(noktalar) - 1)
    for p, n in zip(sp.points, noktalar):
        p.co = (n[0], n[1], n[2], 1)
    if len(noktalar) >= 3:
        sp.order_u = 3
        sp.use_endpoint_u = not kapali
        sp.use_cyclic_u = kapali
    ob = bpy.data.objects.new(ad, cu)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat(renk, 0.4))
    if ebeveyn is not None:
        ob.parent = ebeveyn
    return ob


def bos(ad, konum, ebeveyn=None):
    ob = bpy.data.objects.new(ad, None)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = konum
    if ebeveyn is not None:
        ob.parent = ebeveyn
    return ob


def cerceve(ob, kalin=0.012):
    """Dış siyah çizgi (ters kabuk)."""
    if ob.type != "MESH":
        return
    sx = max(abs(s) for s in ob.scale) or 1.0
    md = ob.modifiers.new("cizgi", "SOLIDIFY")
    md.thickness = kalin / sx
    md.offset = 1.0
    md.use_flip_normals = True
    md.use_rim = False
    md.material_offset = 1


# ----------------------------------------------------------------------------------------------- karakter
ESKI_IFADE = {"aglama": "uzgun", "utangac": "mutlu", "kahkaha": "mutlu", "uyku": "normal", "asik": "mutlu"}   # eski yüzlerde olmayan ifadeler
IFADE = {  # kaş (iç uç yükseklik, dış uç yükseklik), göz ölçeği, ağız eğriliği (+ gülüş, - surat), ağız genişliği
    "normal": ((0.0, 0.0), 1.0, 0.25, 0.10),
    "saskin": ((0.07, 0.05), 1.35, None, 0.08),
    "uzgun": ((0.06, -0.04), 0.95, -0.6, 0.10),
    "mutlu": ((0.03, 0.03), 1.0, 1.0, 0.14),
    "sinsi": ((-0.05, 0.03), 0.65, 0.55, 0.12),
    "dusunceli": ((0.06, -0.01), 0.9, -0.1, 0.07),
    "ciddi": ((-0.02, 0.0), 0.9, 0.0, 0.10),
    "kizgin": ((-0.07, 0.03), 0.95, -0.5, 0.11),
    "korku": ((0.08, 0.0), 1.3, -0.4, 0.10),
}


GOZ_KAPAK = {"normal": (0.22, 0.0, 0.5), "sinsi": (0.5, 0.14, 0.5), "kizgin": (0.34, 0.6, 0.44),
             "uzgun": (0.3, -0.55, 0.5), "dusunceli": (0.36, -0.15, 0.45), "ciddi": (0.3, 0.22, 0.45),
             "saskin": (0.0, 0.0, 0.34), "korku": (0.0, 0.0, 0.24), "mutlu": (0.0, 0.0, 0.5)}


def _karistir(a, b, u):
    return tuple(int(x * (1 - u) + y * u) for x, y in zip(a, b))


def _damla(ad, konum, ebeveyn, boy=0.05):
    """Mavi damla (gözyaşı / ter): yuvarlak alt + sivri üst."""
    d = kure(ad, konum, boy, (120, 190, 245), ebeveyn, (0.75, 0.5, 1.0), puruz=0.1, isik=0.4)
    kure(ad + "_uc", (0, 0, 0.85), 0.6, (120, 190, 245), d, (0.55, 0.9, 1.0), puruz=0.1, isik=0.4)
    kure(ad + "_parilti", (-0.3, -0.7, 0.25), 0.25, (255, 255, 255), d, isik=2.0, seg=10)
    cerceve(d, 0.008)
    return d


def _yuz(x, z, ileri=0.0):
    """Kafa yüzeyindeki nokta (kafa merkezine göre; karakter -Y yönüne bakar)."""
    r = KAFA_R + ileri
    y = -math.sqrt(max(1e-6, r * r - x * x - z * z))
    return (x, y, z)


def karakter(ad, tarif, ifade, konum, ebeveyn_sahne, olcek=1.0, don_z=0.0):
    """Tarzlar (tarif["stil"]): kafa (beyaz yuvarlak kafa), sevimli (ten rengi kafa, kocaman renkli gözler),
    cubuk (siyah top kafa, çubuk gövde), blok (köşeli oyuncak karakter)."""
    _TOON[0] = tarif.get("golge", "toon") == "toon"
    try:
        return _karakter(ad, tarif, ifade, konum, ebeveyn_sahne, olcek, don_z)
    finally:
        _TOON[0] = False


def _karakter(ad, tarif, ifade, konum, ebeveyn_sahne, olcek=1.0, don_z=0.0):
    stil = tarif.get("stil", "kafa")
    if stil == "sinema" or SINEMA[0]:
        return karakter_sinema(ad, tarif, ifade, konum, ebeveyn_sahne, olcek, don_z)
    if stil == "blok":
        return karakter_blok(ad, tarif, ifade, konum, ebeveyn_sahne, olcek, don_z)
    if stil == "cubuk":
        return karakter_cubuk(ad, tarif, ifade, konum, ebeveyn_sahne, olcek, don_z)
    kok_ana = bos(ad, konum, ebeveyn_sahne)
    kok_ana.rotation_euler = Euler((0, 0, don_z))
    kok_ana.scale = (olcek, olcek, olcek)
    uz = 1.0 if tarif.get("boy") == "kisa" else 1.45     # uzun, ince gövde (kafanın altında boylu poslu)
    kok = bos(f"{ad}_govdekok", (0, 0, 0), kok_ana)
    kok.scale = (0.84 if uz > 1 else 1.0, 0.84 if uz > 1 else 1.0, uz)
    kz = 0.98 * uz + 0.44
    govde = tuple(tarif.get("govde", [40, 40, 48]))
    koyu = tuple(int(c * 0.62) for c in govde)
    yaka = tarif.get("yaka", "takim")
    kalin = 1.18 if tarif.get("kas") == "kalin" else 1.0
    pantolon = govde if yaka == "takim" else tuple(tarif.get("pantolon", [52, 58, 78]))
    cerceveler = []
    # bacaklar + ayakkabılar
    bacaklar = []
    for s in (-1, 1):
        kalca = bos(f"{ad}_kalca", (s * 0.12, 0, 0.46), kok)
        bacaklar.append((kalca, s))
        cerceveler.append(silindir(f"{ad}_bacak", (0, 0, -0.22), 0.095, 0.44, pantolon, kalca, puruz=0.8, doku=0.18))
        cerceveler.append(kure(f"{ad}_ayak", (0, -0.06, -0.41), 0.11, (30, 28, 30), kalca, (1, 1.45, 0.55)))
    # gövde (aşağı doğru genişleyen)
    alt = 0.62 if yaka == "palto" else 0.42
    boy = 0.98 - alt
    g = silindir(f"{ad}_govde", (0, 0, alt + boy / 2), 0.31 * kalin, boy, govde, kok, r2=0.25 * kalin, seg=32,
                 puruz=0.8, doku=0.18)
    cerceveler.append(g)
    cerceveler.append(kure(f"{ad}_omuz", (0, 0, 0.96), 0.25 * kalin, govde, kok, (1.1, 0.95, 0.35), puruz=0.8, doku=0.18))
    if yaka not in ("palto",):      # kemer + toka
        silindir(f"{ad}_kemer", (0, 0, alt + 0.03), 0.312 * kalin, 0.06, (35, 28, 24), kok, seg=32, puruz=0.4)
        kutu(f"{ad}_toka", (0, -0.31 * kalin, alt + 0.03), (0.07, 0.02, 0.05), (210, 180, 90), kok, pah=0.008,
             puruz=0.3, metal=0.8)
    if yaka == "palto":
        cerceveler.append(silindir(f"{ad}_etek", (0, 0, 0.42), 0.34 * kalin, 0.42, govde, kok, r2=0.31 * kalin, seg=32))
        for zz in (0.85, 0.72, 0.59, 0.46):
            kure(f"{ad}_dugme", (0, -0.31 * kalin + 0.02 - (0.85 - zz) * 0.05, zz), 0.022, (30, 25, 20), kok)
        cerceveler.append(silindir(f"{ad}_yaka", (0, 0, 0.98), 0.2, 0.08, koyu, kok, r2=0.17))
    elif yaka == "takim":
        on = -0.27 * kalin
        kutu(f"{ad}_gomlek", (0, on - 0.02, 0.86), (0.13, 0.03, 0.18), (245, 245, 245), kok, (math.radians(-8), 0, 0), 0.01)
        kr = tuple(tarif.get("kravat", [200, 30, 40]))
        kutu(f"{ad}_kravat", (0, on - 0.045, 0.82), (0.055, 0.02, 0.22), kr, kok, (math.radians(-8), 0, 0), 0.008)
        kure(f"{ad}_dugum", (0, on - 0.05, 0.94), 0.035, kr, kok)
        for s in (-1, 1):
            kutu(f"{ad}_klapa", (s * 0.1, on - 0.03, 0.83), (0.06, 0.02, 0.24), koyu, kok,
                 (math.radians(-8), 0, s * math.radians(-12)), 0.008)
    elif yaka == "kapusonlu":
        acik = tuple(min(255, int(c * 1.3 + 15)) for c in govde)
        cerceveler.append(kure(f"{ad}_kapuson", (0, 0.1, 0.98), 0.27, acik, kok, (1.0, 0.8, 0.42)))
        for s in (-1, 1):
            silindir(f"{ad}_ip", (s * 0.06, -0.29, 0.84), 0.012, 0.18, (240, 240, 240), kok, (math.radians(-10), 0, 0))
        kutu(f"{ad}_cep", (0, -0.3 * kalin, 0.56), (0.26, 0.03, 0.12), koyu, kok, (math.radians(-6), 0, 0), 0.02)
    else:
        kure(f"{ad}_yaka", (0, -0.2, 0.96), 0.08, (245, 245, 245), kok, (1.4, 0.6, 0.5))
    if tarif.get("atki"):           # boyuna dolanan, önden sarkan atkı
        at = tuple(tarif["atki"])
        cerceveler.append(silindir(f"{ad}_atki", (0, 0, 0.99), 0.27 * kalin, 0.12, at, kok, r2=0.24 * kalin, seg=32,
                                   puruz=0.9, doku=0.2))
        u = kutu(f"{ad}_atkiuc", (0.12, -0.27 * kalin, 0.7), (0.13, 0.04, 0.5), at, kok,
                 (math.radians(-10), 0, math.radians(-6)), pah=0.03, doku=0.2)
        cerceveler.append(u)
        for i in range(3):
            kutu(f"{ad}_atkicizgi", (0.12, -0.3 * kalin, 0.85 - i * 0.14), (0.135, 0.01, 0.03),
                 tuple(int(c * 0.7) for c in at), kok, (math.radians(-10), 0, math.radians(-6)), pah=0)
    if tarif.get("onluk"):
        kutu(f"{ad}_onluk", (0, -0.29, 0.62), (0.34, 0.02, 0.42), tuple(tarif["onluk"]), kok, (math.radians(-7), 0, 0), 0.02)
    # kollar: omuzdan dönen eklem (konuşurken el-kol hareketi, şaşırınca kalkar...) + beyaz eller.
    # Eklem ölçeksiz ana köke bağlı (kol kalkınca gövdenin uzatma ölçeği kolu bozmasın)
    kollar = []
    sx = kok.scale.x
    for s in (-1, 1):
        pv = bos(f"{ad}_omuz", Vector((s * 0.3 * kalin * sx, 0, 0.9 * uz)), kok_ana)
        el = Vector((s * 0.1 * kalin * sx, -0.05, -0.4 * uz))
        kol = silindir(f"{ad}_kol", el / 2, 0.066 * kalin, el.length, govde, pv, puruz=0.8, doku=0.18)
        kol.rotation_euler = el.to_track_quat("Z", "Y").to_euler()
        cerceveler.append(kol)
        cerceveler.append(kure(f"{ad}_el", el, 0.08, (250, 248, 244), pv))
        kollar.append((pv, s))
    # kafa
    kafa = bos(f"{ad}_kafa", (0, 0, kz), kok_ana)
    kafa.scale = KAFA_OLCEK
    sevimli = stil == "sevimli"
    ten = tuple(tarif.get("ten", [240, 198, 165] if sevimli else [248, 244, 238]))
    if ifade == "kizgin":                 # öfkeden kızaran yüz
        ten = _karistir(ten, (235, 120, 105), 0.3)
    elif ifade == "korku":                # korkudan solgun, hafif mavimsi
        ten = _karistir(ten, (200, 215, 235), 0.25)
    bebekler, kas_nesne, damlalar = [], [], []
    _TOON_ACIK[0] = True
    try:
        cerceveler.append(kure(f"{ad}_bas", (0, 0, 0), KAFA_R, ten, kafa, (1, 1, 0.97), puruz=0.45, seg=48,
                               isik=0.05 if sevimli else 0.12))
    finally:
        _TOON_ACIK[0] = False
    kaslar, goz_r, egri, gen = IFADE.get(ESKI_IFADE.get(ifade, ifade), IFADE["normal"])
    gozler = []
    if sevimli:       # yanaklar + küçük burun
        kure(f"{ad}_burun", _yuz(0.0, -0.05, -0.015), 0.045, tuple(int(c * 0.93) for c in ten), kafa, (1.0, 0.8, 0.8))
        for s in (-1, 1):
            kure(f"{ad}_yanak", _yuz(s * 0.25, -0.1, -0.03), 0.07, (240, 140, 130), kafa, (1.0, 0.3, 0.6), puruz=0.7)
    for s in (-1, 1):
        gx = s * (0.18 if sevimli else 0.16)
        dusun = 0.04 if ifade == "dusunceli" else 0.0
        if sevimli:       # beyaz göz + renkli iris + bebek + parıltı
            gz = kure(f"{ad}_goz", _yuz(gx + dusun, 0.05, -0.05), 0.11, (252, 252, 250), kafa,
                      (1.0, 0.5, 1.15 * goz_r), puruz=0.2)
            gozler.append((gz, gz.scale.z))
            iris = kure(f"{ad}_iris", (0.05 * s * 0 + (0.08 if dusun else 0), -0.72, 0), 0.62,
                        tuple(tarif.get("goz_renk", [70, 130, 90])), gz, (1.0, 0.5, 1.0), puruz=0.2)
            kure(f"{ad}_bebek", (0, -0.4, 0), 0.55, (10, 10, 12), iris, (1.0, 0.5, 1.0), puruz=0.1)
            kure(f"{ad}_parilti", (0.35, -0.9, 0.35), 0.28, (255, 255, 255), iris, isik=2.0, seg=12)
            cerceve(gz, 0.01)
        elif ifade == "mutlu":       # mutlu: kapalı, yukarı kıvrık gözler  ^ ^
            yay(f"{ad}_goz", [_yuz(gx + dx, 0.04 + 0.06 * (1 - (dx / 0.08) ** 2), 0.012)
                              for dx in [(-0.08 + i * 0.02) for i in range(9)]], 0.022, (15, 15, 18), kafa)
        else:
            kapanma, egim, bebek_r = GOZ_KAPAK.get(ifade, GOZ_KAPAK["normal"])
            # Gözler kafaya yapışık DÜZ çizgi film şekilleri: bembeyaz göz + kara bebek + parıltı, üstü duyguya göre
            # eğik kesik (göz kapağı). Eskiden göz kapağı ten rengi bir küre idi: ışığı yüzden farklı alıp kaşın
            # altında beyaz leke gibi görünüyordu; göz beyazı da yüzle aynı renge karışıyordu.
            ex, ez = gx + dusun, 0.05
            rx, rz = 0.072, 0.072 * 1.12 * goz_r
            beyaz = _elips(rx, rz)
            if kapanma > 0:
                kenar = rz - kapanma * 2 * rz
                eg = egim * s
                beyaz = _kirp(beyaz, lambda p, k=kenar, e=eg: (k + e * p[0]) - p[1])
            gz = yuz_cikartma(f"{ad}_goz", (ex, ez), beyaz, 0.004, (255, 255, 255), kafa)
            gozler.append((gz, gz.scale.z))
            gz_cizgi = yay(f"{ad}_gozcizgi", [_yuz(ex + px, ez + pz, 0.009) for px, pz in beyaz], 0.0105,
                           (15, 15, 18), gz, kapali=True)
            gz_cizgi.location = Vector(gz_cizgi.location) - Vector(gz.location)   # çizgi göze bağlı: kırpınca o da kapanır
            # göz bebeği: gözün içinde kalacak şekilde kırpılır; bakış için küçük ölçekli bir kökte kayar
            K = 0.05
            bkok = bos(f"{ad}_bebekkok", (0, 0, 0), gz)
            bkok.scale = (K, K, K)
            br = 0.072 * bebek_r
            bz = -0.004
            bebek = _icine_kirp(_elips(br, br * min(1.0, 1.05), 0.0, bz, 28), beyaz, 0.006)
            if len(bebek) >= 3:
                bb = yuz_cikartma(f"{ad}_bebek", (ex, ez), bebek, 0.016, (14, 14, 16), bkok, K)
                bb.location = Vector(bb.location) - Vector(gz.location) / K
                bebekler.append((bb, tuple(bb.location)))
                pr = br * 0.36
                pc = (br * 0.38, bz + br * 0.38)
                parilti = _icine_kirp(_elips(pr, pr, pc[0], pc[1], 16), bebek, 0.0)
                if len(parilti) >= 3:
                    pp = yuz_cikartma(f"{ad}_parilti", (ex, ez), parilti, 0.021, (255, 255, 255), bb, K)
                    pp.location = Vector(pp.location) - Vector(gz.location) / K - Vector(bb.location)
            if kapanma > 0:     # göz kapağı çizgisi (eğik): duyguyu bu verir
                yay(f"{ad}_kapakcizgi", [_yuz(ex + dx, ez + kenar + eg * dx, 0.02)
                                         for dx in [(-0.088 + i * 0.022) for i in range(9)]],
                    0.017, (15, 15, 18), kafa)
        # kaş: iç uç / dış uç yüksekliği ifadeye göre
        ic, dis = kaslar
        if ifade == "dusunceli" and s > 0:
            ic, dis = 0.09, 0.07
        ic, dis = ic * 1.4, dis * 1.4
        kemer = 0.025 if ifade in ("saskin", "korku", "mutlu", "normal") else 0.012
        nk = []
        for i in range(7):
            u = i / 6
            nk.append(_yuz(s * (0.065 + 0.18 * u), min(0.3, 0.225 + ic + (dis - ic) * u + kemer * math.sin(math.pi * u)),
                           0.014))
        kas = yay(f"{ad}_kas", nk, 0.026 * (1.2 if tarif.get("kalin_kas") or tarif.get("biyik") else 1.0),
                  tuple(tarif.get("kas_renk", [25, 22, 22])), kafa)
        kas_nesne.append((kas, tuple(kas.location)))
    # ağız (kapalı hâli ifadeye göre; açık hâli ayrı nesne, konuşurken büyür)
    kapali = None
    if not sevimli and ifade in ("normal", "mutlu", "sinsi", "saskin"):
        olc = {"normal": (0.12, 0.1), "mutlu": (0.16, 0.15), "sinsi": (0.11, 0.08), "saskin": (0.08, 0.13)}[ifade]
        kapali = d_agiz(f"{ad}_agiz", kafa, _yuz(0.0, -0.16, 0.004), olc[0], olc[1])
        acik = d_agiz(f"{ad}_agizacik", kafa, _yuz(0.0, -0.16, 0.006), olc[0], olc[1] * 1.45)
    else:
        if egri is None:
            kapali = kure(f"{ad}_agiz", _yuz(0.0, -0.2, -0.02), 0.05, (60, 20, 25), kafa, (1.0, 0.5, 1.25), puruz=0.4)
        else:
            n = []
            for i in range(13):
                u = i / 12 * 2 - 1
                zz = -0.19 - egri * 0.05 * (1 - u * u) + (0.012 * u if ifade == "sinsi" else 0)
                if ifade == "korku":                 # korkudan titreyen zikzak ağız
                    zz = -0.2 + (0.018 if i % 2 else -0.018)
                if ifade == "dusunceli":             # yana kaymış ağız
                    zz += 0.02 * u
                n.append(_yuz(u * gen + (0.03 if ifade == "dusunceli" else 0), zz, 0.008))
            kapali = yay(f"{ad}_agiz", n, 0.021 if ifade in ("kizgin", "uzgun") else 0.017, (40, 18, 22), kafa)
        acik = d_agiz(f"{ad}_agizacik", kafa, _yuz(0.0, -0.17, 0.006), 0.1, 0.12)
    # duyguya özel işaretler (çizgi film dili): pembe yanak, gözyaşı, ter, öfke damarı, korku çizgileri
    if ifade == "mutlu":
        for s in (-1, 1):
            kure(f"{ad}_yanak", _yuz(s * 0.25, -0.07, -0.02), 0.07, (245, 150, 150), kafa, (1.0, 0.3, 0.6), puruz=0.8)
    if ifade == "uzgun":
        d = _damla(f"{ad}_yas", _yuz(0.17, -0.02, 0.02), kafa, 0.035)
        damlalar.append((d, tuple(d.location), "yas"))
    if ifade in ("korku", "dusunceli"):
        d = _damla(f"{ad}_ter", _yuz(0.34, 0.2, 0.02), kafa, 0.045)
        damlalar.append((d, tuple(d.location), "ter"))
    if ifade == "korku":                # alında mavi korku çizgileri
        for i in range(4):
            x = -0.15 + i * 0.1
            yay(f"{ad}_korkucizgi", [_yuz(x, 0.42, 0.01), _yuz(x, 0.3, 0.01)], 0.011, (90, 120, 200), kafa)
    if ifade == "kizgin":               # alında kırmızı öfke damarı (çizgi film işareti)
        for aci in range(4):
            a_ = aci * math.pi / 2 + math.pi / 4
            c0 = Vector((0.27, 0, 0.36))
            p0 = c0 + Vector((math.cos(a_) * 0.025, 0, math.sin(a_) * 0.025))
            p1 = c0 + Vector((math.cos(a_) * 0.075, 0, math.sin(a_) * 0.075))
            m_ = c0 + Vector((math.cos(a_ + 0.35) * 0.05, 0, math.sin(a_ + 0.35) * 0.05))
            yay(f"{ad}_damar", [_yuz(p.x, p.z, 0.016) for p in (p0, m_, p1)], 0.014, (215, 35, 35), kafa)
    acik_olcek = tuple(acik.scale)
    acik.scale = (0.0, 0.0, 0.0)
    if tarif.get("biyik"):
        renk = (150, 150, 150) if tarif.get("sac") == "beyaz" else tuple(tarif.get("sac_renk", [45, 32, 25]))
        for s in (-1, 1):
            kure(f"{ad}_biyik", _yuz(s * 0.075, -0.115, 0.01), 0.075, renk, kafa, (1.0, 0.45, 0.42),
                 don=(0, s * math.radians(14), 0))
    if tarif.get("yarali"):
        kostum_yara(ad, kafa, KAFA_R)
    gz = tarif.get("gozluk")
    if gz:
        for s in (-1, 1):
            c = _yuz(s * 0.16, 0.06, 0.03)
            cer = silindir(f"{ad}_cam", c, 0.1, 0.02, (20, 20, 22), kafa, (math.radians(90), 0, 0), seg=32)
            if gz == "gunes":
                _boya(cer, mat((14, 14, 18), 0.08, 0.3))
            else:
                silindir(f"{ad}_camic", (c[0], c[1] - 0.012, c[2]), 0.085, 0.02, (200, 225, 240), kafa,
                         (math.radians(90), 0, 0), seg=32)
        yay(f"{ad}_kopru", [_yuz(-0.06, 0.08, 0.04), _yuz(0, 0.09, 0.05), _yuz(0.06, 0.08, 0.04)], 0.012, (20, 20, 22), kafa)
    sac = tarif.get("sac")
    sac_tip = tarif.get("sac_tip", "kisa")
    if tarif.get("esarp"):
        e = tuple(tarif["esarp"])
        cerceveler.append(kabuk(f"{ad}_esarp", "esarp", e, kafa, KAFA_R * 1.06, (1.0, 1.0, 1.02), 0.04))
        cerceveler.append(kure(f"{ad}_esarpalt", (0, 0.02, -0.46), 0.32, e, kafa, (1.1, 0.95, 0.45)))
    elif sac == "beyaz":     # yaşlı: yanlarda beyaz tutamlar
        for s in (-1, 1):
            kure(f"{ad}_sac", (s * 0.42, 0.08, 0.08), 0.16, (236, 236, 236), kafa, (0.6, 1.0, 1.0))
    elif sac:
        renkler = {"siyah": (30, 26, 24), "kahve": (90, 58, 35), "sari": (225, 185, 90), "kizil": (175, 70, 35)}
        sr = renkler.get(sac, tuple(sac) if isinstance(sac, list) else (40, 32, 28))
        cerceveler.append(kabuk(f"{ad}_sac", "sac", sr, kafa, KAFA_R * 1.05, (1.0, 1.0, 1.0), 0.05))
        if sac_tip == "uzun":
            cerceveler.append(kure(f"{ad}_uzun", (0, 0.2, -0.3), 0.45, sr, kafa, (1.05, 0.6, 1.0)))
        if sac_tip == "topuz":
            kure(f"{ad}_topuz", (0, 0.32, 0.4), 0.16, sr, kafa)
    sp = tarif.get("sapka")
    if sp:
        sr = tuple(tarif.get("sapka_renk", [40, 60, 90]))
        if sp in ("kask", "baret"):
            cerceveler.append(kure(f"{ad}_kask", (0, 0, 0.12), KAFA_R * 1.08, sr, kafa, (1.0, 1.0, 0.75)))
            silindir(f"{ad}_siper", (0, 0, 0.12), KAFA_R * 1.25, 0.03, sr, kafa)
        elif sp == "kep":
            cerceveler.append(kure(f"{ad}_kep", (0, 0.02, 0.22), KAFA_R * 1.02, sr, kafa, (1.0, 1.0, 0.6)))
            kutu(f"{ad}_kepsiper", (0, -0.5, 0.25), (0.42, 0.3, 0.03), sr, kafa, (math.radians(-8), 0, 0), 0.02)
        elif sp == "pilot":        # deri pilot başlığı + kulaklık + alında pilot gözlüğü
            deri = tuple(tarif.get("sapka_renk", [120, 75, 40]))
            cerceveler.append(kabuk(f"{ad}_pilot", "sac", deri, kafa, KAFA_R * 1.07, (1.0, 1.0, 1.0), 0.05))
            for s_ in (-1, 1):
                cerceveler.append(kure(f"{ad}_kulak", (s_ * 0.5, 0.02, -0.02), 0.13, deri, kafa, (0.45, 1.0, 1.2)))
            yay(f"{ad}_gbant", [_yuz(-0.48 + i * 0.12, 0.3 + 0.03 * math.sin(i * 0.4), 0.06) for i in range(9)],
                0.022, (60, 45, 35), kafa)
            for s_ in (-1, 1):
                c_ = _yuz(s_ * 0.13, 0.3, 0.1)
                cer_ = silindir(f"{ad}_gcer", c_, 0.1, 0.07, (190, 150, 70), kafa, (math.radians(75), 0, 0), seg=24,
                                metal=0.7, puruz=0.3)
                silindir(f"{ad}_gcam", (c_[0], c_[1] - 0.035, c_[2] + 0.01), 0.075, 0.02, (90, 160, 150), kafa,
                         (math.radians(75), 0, 0), seg=24, puruz=0.05)
                cerceveler.append(cer_)
        elif sp == "brodie":       # 1. Dünya Savaşı İngiliz miğferi: yayvan kenar, basık kubbe
            sr = tuple(tarif.get("sapka_renk", [105, 100, 60]))
            cerceveler.append(kure(f"{ad}_kubbe", (0, 0, 0.3), KAFA_R * 0.9, sr, kafa, (1.0, 1.0, 0.55)))
            cerceveler.append(silindir(f"{ad}_kenar", (0, 0, 0.3), KAFA_R * 1.45, 0.035, sr, kafa, seg=40))
        elif sp == "silindir":     # yüksek silindir şapka
            silindir(f"{ad}_skenar", (0, 0, 0.4), 0.5, 0.04, sr, kafa)
            cerceveler.append(silindir(f"{ad}_sust", (0, 0, 0.72), 0.3, 0.62, sr, kafa))
            silindir(f"{ad}_sbant", (0, 0, 0.47), 0.305, 0.09, tuple(tarif.get("bant", [150, 30, 40])), kafa)
        elif sp == "fotr":
            silindir(f"{ad}_fkenar", (0, 0, 0.36), 0.62, 0.04, sr, kafa)
            cerceveler.append(silindir(f"{ad}_fust", (0, 0, 0.5), 0.36, 0.28, sr, kafa, r2=0.32))
    for ob in cerceveler:      # kalın siyah dış çizgi (örneklerdeki gibi belirgin)
        cerceve(ob, 0.034 if ob.name.startswith(f"{ad}_bas") else 0.028)
    return {"kok": kok_ana, "kafa": kafa, "gozler": gozler, "kapali": kapali, "acik": acik, "goz_olcek": goz_r,
            "kafa_z": kz, "acik_olcek": tuple(acik_olcek), "kollar": kollar, "bebekler": bebekler, "bacaklar": bacaklar,
            "kaslar": kas_nesne, "damlalar": damlalar}


def _yuz_ozellikleri(ad, kafa, ifade, yuzf, renk, goz_tip, goz_r_carp=1.0, ten=(248, 244, 238)):
    """Kaş, göz, ağız: yuzf(x, z, ileri) yüzey noktasını verir. goz_tip: 'nokta' ya da 'buyuk' (beyaz + bebek)."""
    kaslar, goz_r, egri, gen = IFADE.get(ESKI_IFADE.get(ifade, ifade), IFADE["normal"])
    gozler = []
    for s in (-1, 1):
        if goz_tip == "buyuk":
            gz = kure(f"{ad}_goz", yuzf(s * 0.15, 0.06, -0.05), 0.12 * goz_r_carp, (252, 252, 250), kafa,
                      (1.0, 0.45, 1.1 * goz_r), puruz=0.2)
            kure(f"{ad}_bebek", (0.1 * s * -1, -0.75, -0.05), 0.45, (10, 10, 12), gz, (1.0, 0.5, 1.0), puruz=0.1)
        else:
            gz = kure(f"{ad}_goz", yuzf(s * 0.13, 0.05, -0.02), 0.05 * goz_r_carp, renk, kafa,
                      (1.0, 0.45, 1.3 * goz_r), puruz=0.15)
        gozler.append((gz, gz.scale.z))
        ic, dis = kaslar
        yay(f"{ad}_kas", [yuzf(s * 0.06, 0.22 + ic, 0.012), yuzf(s * 0.22, 0.22 + dis, 0.012)], 0.022, renk, kafa)
    if egri is None:
        kapali = kure(f"{ad}_agiz", yuzf(0.0, -0.17, -0.01), 0.045, (60, 20, 25), kafa, (1.0, 0.4, 1.2), puruz=0.4)
    else:
        n = [yuzf(u * gen, -0.16 - egri * 0.04 * (1 - u * u), 0.008) for u in [i / 8 * 2 - 1 for i in range(9)]]
        kapali = yay(f"{ad}_agiz", n, 0.016, renk, kafa)
    acik = kure(f"{ad}_agizacik", yuzf(0.0, -0.18, -0.02), 0.07, (70, 18, 26), kafa, (1.0, 0.4, 0.8), puruz=0.4)
    olc = tuple(acik.scale)
    acik.scale = (0, 0, 0)
    return gozler, kapali, acik, olc, goz_r


def karakter_cubuk(ad, tarif, ifade, konum, ebeveyn_sahne, olcek=1.0, don_z=0.0):
    """'What if' tarzı: siyah parlak top kafa, kocaman beyaz gözler, çubuk gibi ince renkli gövde."""
    kok = bos(ad, konum, ebeveyn_sahne)
    kok.rotation_euler = Euler((0, 0, don_z))
    kok.scale = (olcek, olcek, olcek)
    govde = tuple(tarif.get("govde", [210, 40, 40]))
    ten = tuple(tarif.get("ten", [26, 26, 30]))
    cer = []
    for s in (-1, 1):
        cer.append(silindir(f"{ad}_bacak", (s * 0.09, 0, 0.3), 0.045, 0.6, govde, kok, puruz=0.5))
        cer.append(kure(f"{ad}_ayak", (s * 0.09, -0.05, 0.03), 0.06, govde, kok, (1, 1.6, 0.6)))
    cer.append(silindir(f"{ad}_govde", (0, 0, 0.8), 0.07, 0.42, govde, kok, puruz=0.5))
    cer.append(kure(f"{ad}_kalca", (0, 0, 0.6), 0.1, govde, kok, (1.0, 0.8, 0.6)))
    for s in (-1, 1):
        omuz = Vector((s * 0.08, 0, 0.98))
        el = Vector((s * 0.36, -0.05, 0.62))
        yon = el - omuz
        kol = silindir(f"{ad}_kol", (omuz + el) / 2, 0.04, yon.length, govde, kok)
        kol.rotation_euler = yon.to_track_quat("Z", "Y").to_euler()
        cer.append(kol)
        cer.append(kure(f"{ad}_el", el, 0.055, govde, kok))
    kz = 1.38
    kafa = bos(f"{ad}_kafa", (0, 0, kz), kok)
    R = 0.42
    cer.append(kure(f"{ad}_bas", (0, 0, 0), R, ten, kafa, puruz=0.18, seg=48))

    def yuzf(x, z, ileri=0.0):
        r = R + ileri
        return (x, -math.sqrt(max(1e-6, r * r - x * x - z * z)), z)
    gozler, kapali, acik, olc, gr = _yuz_ozellikleri(ad, kafa, ifade, yuzf, (235, 235, 235), "buyuk", 1.0, ten)
    for ob in cer:
        cerceve(ob, 0.02)
    return {"kok": kok, "kafa": kafa, "gozler": gozler, "kapali": kapali, "acik": acik, "goz_olcek": gr,
            "kafa_z": kz, "acik_olcek": olc, "kollar": []}


def karakter_blok(ad, tarif, ifade, konum, ebeveyn_sahne, olcek=1.0, don_z=0.0):
    """Köşeli oyuncak karakter: kare kafa, kutu gövde, kutu kol ve bacaklar; yüz düz ön yüzeye çizilir."""
    kok = bos(ad, konum, ebeveyn_sahne)
    kok.rotation_euler = Euler((0, 0, don_z))
    kok.scale = (olcek, olcek, olcek)
    govde = tuple(tarif.get("govde", [240, 200, 40]))
    ten = tuple(tarif.get("ten", [150, 100, 65]))
    pantolon = tuple(tarif.get("pantolon", [40, 60, 120]))
    cer = []
    for s in (-1, 1):
        cer.append(kutu(f"{ad}_bacak", (s * 0.12, 0, 0.25), (0.22, 0.24, 0.5), pantolon, kok, pah=0.03, doku=0.12))
        kutu(f"{ad}_ayak", (s * 0.12, -0.02, 0.03), (0.23, 0.27, 0.07), (240, 240, 240), kok, pah=0.02)
    cer.append(kutu(f"{ad}_govde", (0, 0, 0.78), (0.52, 0.28, 0.56), govde, kok, pah=0.04, doku=0.12))
    if tarif.get("yaka") == "kapusonlu":
        for s in (-1, 1):
            kutu(f"{ad}_ip", (s * 0.06, -0.15, 0.9), (0.02, 0.02, 0.18), (240, 240, 240), kok, pah=0)
    kollar = []
    for s in (-1, 1):
        k = bos(f"{ad}_kolk", (s * 0.37, 0, 1.03), kok)
        k.rotation_euler = Euler((0, s * math.radians(-6), 0))
        kollar.append((k, s))
        cer.append(kutu(f"{ad}_kol", (0, 0, -0.22), (0.2, 0.24, 0.44), govde, k, pah=0.03, doku=0.12))
        kutu(f"{ad}_el", (0, 0, -0.5), (0.18, 0.2, 0.12), ten, k, pah=0.03)
    kz = 1.31
    kafa = bos(f"{ad}_kafa", (0, 0, kz), kok)
    cer.append(kutu(f"{ad}_bas", (0, 0, 0), (0.46, 0.44, 0.46), ten, kafa, pah=0.07, puruz=0.5))

    def yuzf(x, z, ileri=0.0):
        return (x * 0.9, -0.222 - max(0.0, ileri) - (0.004 if ileri < 0 else 0), z * 0.9)
    gozler, kapali, acik, olc, gr = _yuz_ozellikleri(ad, kafa, ifade, yuzf, (18, 18, 20), "nokta", 1.2, ten)
    sac = tarif.get("sac")
    if sac:
        renkler = {"siyah": (30, 26, 24), "kahve": (90, 58, 35), "sari": (225, 185, 90), "kizil": (175, 70, 35)}
        sr = renkler.get(sac, tuple(sac) if isinstance(sac, list) else (40, 32, 28))
        cer.append(kutu(f"{ad}_sac", (0, 0.03, 0.2), (0.5, 0.5, 0.14), sr, kafa, pah=0.05))
        kutu(f"{ad}_sacarka", (0, 0.2, 0.0), (0.5, 0.1, 0.4), sr, kafa, pah=0.03)
    if tarif.get("sapka") == "kep":
        sr = tuple(tarif.get("sapka_renk", [40, 60, 90]))
        cer.append(kutu(f"{ad}_kep", (0, 0.02, 0.27), (0.5, 0.48, 0.12), sr, kafa, pah=0.04))
        kutu(f"{ad}_siper", (0, -0.3, 0.23), (0.44, 0.22, 0.03), sr, kafa, pah=0.01)
    for ob in cer:
        cerceve(ob, 0.012)
    return {"kok": kok, "kafa": kafa, "gozler": gozler, "kapali": kapali, "acik": acik, "goz_olcek": gr,
            "kafa_z": kz, "acik_olcek": olc, "kollar": kollar}


# ----------------------------------------------------------------------------------------------- SİNEMA karakteri
# Kili / Cyanide tarzı: kocaman yuvarlak kafa (sahnenin ışığıyla belirgin iki tonlu gölge), küçük yüz (nokta göz,
# kalın kaş, ince ağız çizgisi), sivri uçlu saç kabuğu, ceket gövde, çubuk gibi ince siyah kol ve bacaklar.
# Duygu yüzden okunur; beden dili sakin.
IFADE_S = {  # kaş iç, kaş dış, göz tipi, göz ölçeği, ağız eğriliği (None: 'o' ağız), ağız genişliği
    "normal": (0.0, 0.0, "nokta", 1.0, 0.25, 0.06),
    "saskin": (0.07, 0.05, "yuvarlak", 1.0, None, 0.04),
    "korku": (0.06, -0.02, "yuvarlak", 1.1, -0.35, 0.06),
    "mutlu": (0.03, 0.03, "gulen", 1.0, 1.0, 0.08),
    "sinsi": (-0.04, 0.03, "yarim", 1.0, 0.6, 0.07),
    "kizgin": (-0.06, 0.03, "nokta", 0.9, -0.45, 0.055),
    "uzgun": (0.05, -0.035, "nokta", 0.9, -0.6, 0.055),
    "dusunceli": (0.04, -0.01, "yarim", 1.0, -0.15, 0.045),
    "ciddi": (-0.03, 0.0, "yarim", 1.0, 0.0, 0.055),
}
_TOON2 = {}
KENAR = [0.5]      # sinema karakterlerinde kenar ışığı gücü (0: kapalı)
TOON_YON = [(-0.68, 0.42, -0.6)]   # iki ton gölgenin ışık yönü (kamera uzayı): kafanın sağında belirgin hilal gölge
TOON_GOLGE = [0.85]  # gölge tonu çarpanı (biraz koyu: hacim)
if os.environ.get("DENE_TOON_YON"):
    TOON_YON[0] = tuple(float(v) for v in os.environ["DENE_TOON_YON"].split(","))
if os.environ.get("DENE_TOON_GOLGE"):
    TOON_GOLGE[0] = float(os.environ["DENE_TOON_GOLGE"])


# Sahnenin duygusuna göre karakterlere düşen ışığın rengi (örnek videolarda sinsi sahnede yeşilimsi, korkuda
# camgöbeği-mavi, öfkede sıcak kırmızımsı): (aydınlık yan çarpanı, gölge yan çarpanı). Tüm karakter malzemeleri
# tek bir düğüm grubunu okur; her karede bu grup güncellenir.
KARAKTER_TON = {
    "normal": ((1.0, 0.98, 0.95), (0.82, 0.86, 1.0)),
    "mutlu": ((1.03, 0.99, 0.9), (0.88, 0.84, 0.96)),
    "merak": ((0.98, 0.97, 1.0), (0.76, 0.82, 1.0)),
    "heyecan": ((1.04, 0.95, 0.86), (0.92, 0.78, 0.82)),
    "ofke": ((1.06, 0.9, 0.82), (0.95, 0.62, 0.62)),
    "sok": ((1.0, 0.98, 1.0), (0.74, 0.78, 1.0)),
    "uzgun": ((0.86, 0.92, 1.0), (0.6, 0.68, 0.9)),
    "korku": ((0.8, 0.93, 0.95), (0.42, 0.54, 0.74)),
    "sinsi": ((0.9, 0.98, 0.9), (0.5, 0.57, 0.72)),
    "fisilti": ((0.9, 0.9, 1.0), (0.6, 0.62, 0.86)),
}
_TON_GRUP = [None]


def _ton_grubu():
    """Karakter ışık rengi düğüm grubu (iki çıkış: Aydin, Golge)."""
    if _TON_GRUP[0] is not None:
        return _TON_GRUP[0]
    ng = bpy.data.node_groups.new("kisi_ton", "ShaderNodeTree")
    for ad in ("Aydin", "Golge"):
        ng.interface.new_socket(ad, in_out="OUTPUT", socket_type="NodeSocketColor")
    cik = ng.nodes.new("NodeGroupOutput")
    for k, ad in enumerate(("Aydin", "Golge")):
        rgb = ng.nodes.new("ShaderNodeRGB")
        rgb.name = ad
        rgb.outputs[0].default_value = (*KARAKTER_TON["normal"][k], 1.0)
        ng.links.new(rgb.outputs[0], cik.inputs[k])
    _TON_GRUP[0] = ng
    return ng


# Bütün kareye duygu renk tonu (örnek videolarda sahnenin tamamı duyguya bürünür): (lift, gain, doygunluk çarpanı)
SAHNE_TON = {
    "normal": ((0.97, 1.0, 1.03), (1.04, 1.0, 0.94), 1.0),
    "mutlu": ((0.98, 0.99, 1.0), (1.07, 1.01, 0.9), 1.06),
    "merak": ((0.96, 0.99, 1.04), (1.02, 1.0, 0.97), 1.0),
    "heyecan": ((0.99, 0.98, 1.0), (1.08, 0.99, 0.88), 1.08),
    "ofke": ((1.02, 0.97, 0.97), (1.1, 0.95, 0.86), 1.08),
    "sok": ((0.96, 0.99, 1.05), (1.02, 1.0, 1.0), 0.95),
    "uzgun": ((0.95, 0.98, 1.06), (0.94, 0.98, 1.04), 0.8),
    "korku": ((0.93, 0.99, 1.08), (0.9, 0.98, 1.04), 0.85),
    "sinsi": ((0.94, 1.01, 1.04), (0.95, 1.03, 0.95), 0.92),
    "fisilti": ((0.95, 0.98, 1.06), (0.97, 0.98, 1.02), 0.9),
}


def sahne_ton(sc, onceki, simdiki, u):
    """Kompozitördeki renk tonunu iki duygu arasında yumuşakça geçir (u: 0 -> 1)."""
    try:
        nt = sc.node_tree
        cb, hs = nt.nodes.get("duygu_cb"), nt.nodes.get("duygu_hs")
    except Exception:  # noqa: BLE001
        return
    a, b = SAHNE_TON.get(onceki, SAHNE_TON["normal"]), SAHNE_TON.get(simdiki, SAHNE_TON["normal"])
    u = _yumusak(max(0.0, min(1.0, u)))

    def ara(x, y):
        return tuple(x[i] + (y[i] - x[i]) * u for i in range(3))
    if cb is not None:
        cb.lift, cb.gain = ara(a[0], b[0]), ara(a[1], b[1])
    if hs is not None and "Saturation" in hs.inputs:
        hs.inputs["Saturation"].default_value = 1.14 * (a[2] + (b[2] - a[2]) * u)


def karakter_ton(onceki, simdiki, u):
    """Karakterlerin ışık rengini iki duygu arasında yumuşakça geçir (u: 0 -> 1)."""
    ng = _TON_GRUP[0]
    if ng is None:
        return
    a, b = KARAKTER_TON.get(onceki, KARAKTER_TON["normal"]), KARAKTER_TON.get(simdiki, KARAKTER_TON["normal"])
    u = _yumusak(max(0.0, min(1.0, u)))
    for k, ad in enumerate(("Aydin", "Golge")):
        ng.nodes[ad].outputs[0].default_value = (*(a[k][i] + (b[k][i] - a[k][i]) * u for i in range(3)), 1.0)


def _toon2(renk, golge=0.6, sinir=0.42, isik=0.0):
    """İki tonlu çizgi film gölgesi: aydınlık taraf kendi rengi, gölge tarafı koyu ve hafif mavimsi (keskin sınır)."""
    if TOON_GOLGE[0] is not None:
        golge = golge * TOON_GOLGE[0]
    anahtar = (tuple(int(x) for x in renk), golge, sinir, isik)
    if anahtar in _TOON2:
        return _TOON2[anahtar]
    m = bpy.data.materials.new("toon2")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    # Işık sahne ışıklarından değil, kameraya göre sabit bir yönden hesaplanır: gürültüsüz, her
    # çekimde aynı temiz iki ton (yüz hep aydınlık, kafanın bir yanında hilal gölge).
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    vt = nt.nodes.new("ShaderNodeVectorTransform")
    vt.vector_type, vt.convert_from, vt.convert_to = "NORMAL", "WORLD", "CAMERA"
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = Vector(TOON_YON[0]).normalized()  # kamera uzayında +Z ileri: sol-üst-ön
    s2r = None
    rmp = nt.nodes.new("ShaderNodeValToRGB")
    rmp.color_ramp.interpolation = "EASE"
    e = rmp.color_ramp.elements
    e[0].position, e[0].color = sinir - 0.03, (golge * 0.86, golge * 0.9, golge, 1)
    e[1].position, e[1].color = sinir + 0.03, (1.0, 1.0, 1.0, 1)
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    mx.blend_type = "MULTIPLY"
    mx.inputs[0].default_value = 1.0
    renkli = [i for i in mx.inputs if i.type == "RGBA"]
    renkli[0].default_value = _lin(renk)
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.4 + isik       # pozlama -0.5'i dengeler: açık taraf kendi renginde
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(geo.outputs["Normal"], vt.inputs[0])
    nt.links.new(vt.outputs[0], dot.inputs[0])
    nt.links.new(dot.outputs["Value"], rmp.inputs[0])
    try:      # sahne duygusunun ışık rengi: aydınlık ve gölge yana ayrı renk
        tg = nt.nodes.new("ShaderNodeGroup")
        tg.node_tree = _ton_grubu()
        fac = nt.nodes.new("ShaderNodeValToRGB")
        fac.color_ramp.interpolation = "EASE"
        fe = fac.color_ramp.elements
        fe[0].position, fe[0].color = sinir - 0.03, (0, 0, 0, 1)
        fe[1].position, fe[1].color = sinir + 0.03, (1, 1, 1, 1)
        nt.links.new(dot.outputs["Value"], fac.inputs[0])
        tm = nt.nodes.new("ShaderNodeMix")
        tm.data_type = "RGBA"
        nt.links.new(fac.outputs[0], tm.inputs[0])
        tr = [i for i in tm.inputs if i.type == "RGBA"]
        nt.links.new(tg.outputs["Golge"], tr[0])
        nt.links.new(tg.outputs["Aydin"], tr[1])
        tc = nt.nodes.new("ShaderNodeMix")
        tc.data_type = "RGBA"
        tc.blend_type = "MULTIPLY"
        tc.inputs[0].default_value = 1.0
        tcr = [i for i in tc.inputs if i.type == "RGBA"]
        nt.links.new(rmp.outputs[0], tcr[0])
        nt.links.new([o for o in tm.outputs if o.type == "RGBA"][0], tcr[1])
        nt.links.new([o for o in tc.outputs if o.type == "RGBA"][0], renkli[1])
    except Exception as e:  # noqa: BLE001
        print("TON YOK", e, flush=True)
        nt.links.new(rmp.outputs[0], renkli[1])
    taban = [o for o in mx.outputs if o.type == "RGBA"][0]
    lum = sum(c * w for c, w in zip(renk, (0.3, 0.59, 0.11))) / 255
    guc = KENAR[0] * (1 - 0.72 * lum)       # koyu kıyafette belirgin, açık tende hafif
    if guc > 0.01:
        # Kenar ışığı (rim): karakterin silüetinde, anahtar ışığın tersi (sağ) tarafta ince sıcak çizgi.
        # Koyu takım elbise arka plandan ayrılır, kafa/omuz hacimli görünür (sahne ışığına bağlı değil).
        ayir = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(vt.outputs[0], ayir.inputs[0])
        mut = nt.nodes.new("ShaderNodeMath")
        mut.operation = "ABSOLUTE"
        nt.links.new(ayir.outputs["Z"], mut.inputs[0])
        kr = nt.nodes.new("ShaderNodeMapRange")
        kr.inputs["From Min"].default_value, kr.inputs["From Max"].default_value = 0.62, 0.2
        kr.interpolation_type = "SMOOTHSTEP"
        nt.links.new(mut.outputs[0], kr.inputs["Value"])
        yan = nt.nodes.new("ShaderNodeMapRange")
        yan.inputs["From Min"].default_value, yan.inputs["From Max"].default_value = -0.3, 0.5
        yan.inputs["To Min"].default_value = 0.3
        yan.interpolation_type = "SMOOTHSTEP"
        nt.links.new(ayir.outputs["X"], yan.inputs["Value"])
        car = nt.nodes.new("ShaderNodeMath")
        car.operation = "MULTIPLY"
        nt.links.new(kr.outputs["Result"], car.inputs[0])
        nt.links.new(yan.outputs["Result"], car.inputs[1])
        car2 = nt.nodes.new("ShaderNodeMath")
        car2.operation = "MULTIPLY"
        car2.inputs[1].default_value = guc
        nt.links.new(car.outputs[0], car2.inputs[0])
        ek = nt.nodes.new("ShaderNodeMix")
        ek.data_type = "RGBA"
        ek.blend_type = "ADD"
        er = [i for i in ek.inputs if i.type == "RGBA"]
        er[1].default_value = (1.0, 0.86, 0.66, 1)
        nt.links.new(car2.outputs[0], ek.inputs[0])
        nt.links.new(taban, er[0])
        taban = [o for o in ek.outputs if o.type == "RGBA"][0]
    nt.links.new(taban, em.inputs["Color"])
    nt.links.new(em.outputs[0], out.inputs[0])
    _TOON2[anahtar] = m
    return m


def _sac_esik(tip, x, y):
    dis = abs(((x * 4.5 + 0.25) % 1.0) - 0.5) * 2       # 0..1 zikzak (sivri perçem uçları; ağdan iri olsun)
    if tip == "yan":       # yana taranmış: alının bir tarafını kapatan çapraz perçem
        on = 0.56 - 0.26 * x + 0.1 * dis
    elif tip == "kisa":
        on = 0.5 + 0.06 * dis
    else:                  # dağınık: tepeden sarkan sivri uçlar
        on = 0.38 + 0.14 * dis
    u = max(0.0, min(1.0, (y + 0.15) / 0.55))      # y>0 arka (karakter -Y'ye bakar)
    return on * (1 - u) - 0.35 * u


def _sac_me(tip):
    """Saç kabuğu: tepe + ense + yanlar; alında çapraz, sivri uçlu kesim. Kesim kenarı eğriye oturtulur."""
    if ("sac2", tip) not in _ME:
        me = bpy.data.meshes.new(f"sac2_{tip}")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=192, v_segments=96, radius=1.0)
        sil = [f for f in bm.faces if f.calc_center_median().z < _sac_esik(tip, *f.calc_center_median().xy)]
        bmesh.ops.delete(bm, geom=sil, context="FACES")
        for v in bm.verts:
            if v.is_boundary:
                for _ in range(3):
                    z = _sac_esik(tip, v.co.x, v.co.y)
                    rxy = math.sqrt(max(1e-6, 1 - z * z))
                    xy = Vector((v.co.x, v.co.y))
                    if xy.length > 1e-6:
                        xy = xy.normalized() * rxy
                    v.co = Vector((xy.x, xy.y, z))
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        me["yum"] = 1
        _ME[("sac2", tip)] = me
    return _ME[("sac2", tip)]


def _govde_me():
    """Uzun ceket gövde (döner yüzey): yuvarlak alt, hafif daralan düz yanlar, yuvarlak omuz. Yükseklik 1."""
    if ("govde2",) not in _ME:
        me = bpy.data.meshes.new("govde2")
        bm = bmesh.new()
        n_u, n_v = 48, 40

        def r_(t):
            alt, ust = 0.16, 0.2
            gov = 0.3 - 0.06 * t                        # alttan üste hafif daralma
            if t < alt:
                return gov * math.sqrt(max(0.0, 1 - ((alt - t) / alt) ** 2))
            if t > 1 - ust:
                return gov * math.sqrt(max(0.0, 1 - ((t - (1 - ust)) / ust) ** 2))
            return gov
        halkalar = []
        for j in range(n_v + 1):
            t = j / n_v
            t = 0.5 - 0.5 * math.cos(math.pi * t)       # uçlarda sık halka (yuvarlak kapanış)
            r = r_(t)
            halkalar.append([bm.verts.new((r * math.cos(2 * math.pi * i / n_u), r * math.sin(2 * math.pi * i / n_u), t))
                             for i in range(n_u)])
        for j in range(n_v):
            a, b = halkalar[j], halkalar[j + 1]
            for i in range(n_u):
                bm.faces.new((b[i], b[(i + 1) % n_u], a[(i + 1) % n_u], a[i]))
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        for p_ in me.polygons:
            p_.use_smooth = True
        me["yum"] = 1
        _ME[("govde2",)] = me
    return _ME[("govde2",)]


def _esarp_me():
    """Başörtüsü kabuğu: kafayı saran küre, önde yumuşak oval yüz açıklığı (kenar eğriye oturtulur, diken yok)."""
    if ("esarp2",) not in _ME:
        me = bpy.data.meshes.new("esarp2")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=1.0)

        def ic(c):          # yüz açıklığı içinde mi (önden bakınca oval)
            return c.y < -0.2 and (c.x / 0.66) ** 2 + ((c.z + 0.02) / 0.78) ** 2 < 1.0
        sil = [f for f in bm.faces if ic(f.calc_center_median())]
        bmesh.ops.delete(bm, geom=sil, context="FACES")
        for v in bm.verts:
            if v.is_boundary:
                a = math.atan2(v.co.z + 0.02, v.co.x / 0.66 * 0.78)
                x, z = 0.66 * math.cos(a), 0.78 * math.sin(a) - 0.02
                y = -math.sqrt(max(1e-6, 1 - x * x - z * z))
                v.co = Vector((x, y, z))
        bm.to_mesh(me)
        bm.free()
        for p_ in me.polygons:
            p_.use_smooth = True
        me["yum"] = 1
        _ME[("esarp2",)] = me
    return _ME[("esarp2",)]


# ---- sinema yüzü: kafa küresine yapışık düz 2B şekiller (örnek videolardaki çizgi film yüzü)
YUZ_S = {  # kaş iç, kaş dış, göz tipi, göz kapağı (0 açık .. 0.6 yarı kapalı), kapak eğimi, ağız tipi, ağız eğrisi, ağız yarı genişliği
    "normal": (0.0, 0.0, "badem", 0.12, 0.0, "cizgi", 0.25, 0.05),
    "saskin": (0.06, 0.04, "yuvarlak", 0.0, 0.0, "o", 0.0, 0.035),
    "korku": (0.05, -0.03, "yuvarlak", 0.0, 0.0, "titrek", 0.0, 0.06),
    "mutlu": (0.03, 0.02, "gulen", 0.0, 0.0, "acik", 1.0, 0.085),
    "sinsi": (-0.035, 0.03, "badem", 0.48, 0.0, "smirk", 0.6, 0.06),
    "kizgin": (-0.055, 0.035, "badem", 0.3, 0.25, "cizgi", -0.4, 0.05),
    "uzgun": (0.05, -0.04, "badem", 0.38, -0.35, "cizgi", -0.8, 0.055),
    "dusunceli": (0.04, -0.01, "badem", 0.3, 0.0, "cizgi", -0.1, 0.035),
    "ciddi": (-0.02, 0.0, "badem", 0.28, 0.0, "cizgi", 0.0, 0.05),
    "aglama": (0.075, -0.05, "sikik", 0.0, 0.0, "hickira", 0.0, 0.07),
    "utangac": (0.035, -0.015, "badem", 0.34, -0.1, "cizgi", 0.55, 0.035),
    "kahkaha": (0.05, 0.03, "gulen", 0.0, 0.0, "kahkaha", 1.0, 0.1),
    "uyku": (0.03, -0.02, "uyku", 0.0, 0.0, "o", 0.0, 0.016),
    "asik": (0.05, 0.03, "kalp", 0.0, 0.0, "acik", 0.9, 0.06),
}


def _kalp(boy, cx=0.0, cz=0.0, n=36):
    """Kalp çokgeni (x, z): genişliği yaklaşık boy."""
    k = boy / 32.0
    return [(cx + k * 16 * math.sin(a) ** 3, cz + k * (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a)
                                                       - math.cos(4 * a)))
            for a in (2 * math.pi * i / n for i in range(n))]


def _yuz_sekil(ad, noktalar, ileri, renk, ebeveyn, R, koken):
    """2B çokgeni (x, z) kafa küresinin önüne (−Y) yansıtır; köşeleri koken'e göre yazar (koken ebeveynin yeri)."""
    r = R + ileri
    bm = bmesh.new()
    vs = [bm.verts.new((x, 0.0, z)) for x, z in noktalar]
    try:
        f = bm.faces.new(vs)
    except ValueError:
        bm.free()
        return None
    bmesh.ops.triangulate(bm, faces=[f], quad_method="BEAUTY", ngon_method="EAR_CLIP")
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=2, use_grid_fill=True)
    for v in bm.verts:
        x, z = v.co.x, v.co.z
        v.co = Vector((x, -math.sqrt(max(1e-6, r * r - x * x - z * z)), z)) - Vector(koken)
    me = bpy.data.meshes.new(ad)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(_duz_mat(renk))
    ob = bpy.data.objects.new(ad, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = ebeveyn
    return ob


def _serit(merkez_cizgi, kalinliklar):
    """Kalınlığı değişen fırça darbesi: orta çizgi + her noktadaki kalınlık -> kapalı çokgen."""
    sol, sag = [], []
    n = len(merkez_cizgi)
    for i, (p, w) in enumerate(zip(merkez_cizgi, kalinliklar)):
        a = merkez_cizgi[max(0, i - 1)]
        b = merkez_cizgi[min(n - 1, i + 1)]
        tx, tz = b[0] - a[0], b[1] - a[1]
        L = math.hypot(tx, tz) or 1.0
        nx, nz = -tz / L, tx / L
        sol.append((p[0] + nx * w / 2, p[1] + nz * w / 2))
        sag.append((p[0] - nx * w / 2, p[1] - nz * w / 2))
    return sol + sag[::-1]


def _egri(f, a, b, n=16):
    return [f(a + (b - a) * i / (n - 1)) for i in range(n)]


def _badem(cx, cz, rx, rz, kes, egim, s, pay=0.0, n=40):
    """Elips göz; üstü kes çizgisinden (göz kapağı) kırpılmış. egim: kapağın dışa doğru eğimi."""
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x = (rx + pay) * math.cos(a)
        z = (rz + pay) * math.sin(a)
        ust = kes + egim * x * s + pay
        pts.append((cx + x, cz + min(z, ust)))
    return pts


def sinema_yuz(ad, kafa, R, ifade, ten, kadin=False, damlalar=None):
    """Örnek videolardaki gibi: kalın fırça kaşlar, kalın kapak çizgili badem göz + küçük siyah bebek, büyük ağız.
    damlalar: verilirse ağlama/kahkaha gözyaşı damlaları (canlandır onları aşağı süzer) bu listeye eklenir."""
    SY, BY, AG, DL = (16, 16, 18), (252, 252, 250), (120, 24, 38), (232, 110, 120)
    kiv, kdis, gtip, kapak, egim, atip, egri, gen = YUZ_S.get(ifade, YUZ_S["normal"])
    gozler = []
    GZ, GX, RX, RZ = 0.05, 0.125, 0.068, 0.052
    for s in (-1, 1):
        cx = s * GX
        o_ = (cx, -math.sqrt(R * R - cx * cx - GZ * GZ), GZ)
        g = bos(f"{ad}_goz", o_, kafa)
        if gtip == "sikik":       # hıçkıra hıçkıra ağlama: sımsıkı kapalı, aşağı kıvrık göz (U) + üstte kırışık
            c = _egri(lambda u: (cx + u * 0.062, GZ + 0.012 - 0.036 * (1 - u * u)), -1, 1)
            w = [0.012 + 0.013 * (1 - abs(2 * i / 15 - 1)) for i in range(16)]
            _yuz_sekil(f"{ad}_gozc", _serit(c, w), 0.006, SY, g, R, o_)
            c = _egri(lambda u: (cx + s * 0.035 + u * 0.03, GZ + 0.045 + 0.008 * u), -1, 1, 8)
            _yuz_sekil(f"{ad}_kirisik", _serit(c, [0.007] * 8), 0.007, SY, g, R, o_)
        elif gtip == "uyku":      # uyuyan: huzurla kapalı, hafif aşağı kıvrık göz + iki kısa kirpik
            c = _egri(lambda u: (cx + u * 0.058, GZ - 0.004 - 0.016 * (1 - u * u)), -1, 1)
            w = [0.009 + 0.008 * (1 - abs(2 * i / 15 - 1)) for i in range(16)]
            _yuz_sekil(f"{ad}_gozc", _serit(c, w), 0.006, SY, g, R, o_)
            for kk in (0.25, 0.65):
                c = _egri(lambda u, kk=kk: (cx + s * kk * 0.058 + s * u * 0.012, GZ - 0.016 - 0.012 * (1 - kk * kk)
                                            - 0.02 * (u + 1) / 2), -1, 1, 4)
                _yuz_sekil(f"{ad}_kirpik", _serit(c, [0.005] * 4), 0.007, SY, g, R, o_)
        elif gtip == "kalp":      # aşık: kocaman kırmızı kalp gözler, üstünde parlak benek
            _yuz_sekil(f"{ad}_gozcer", _kalp(0.19, cx, GZ + 0.012), 0.003, SY, g, R, o_)
            _yuz_sekil(f"{ad}_gozkalp", _kalp(0.165, cx, GZ + 0.012), 0.006, (232, 48, 82), g, R, o_)
            _yuz_sekil(f"{ad}_gozpar", _elips(0.013, 0.018, cx - 0.03, GZ + 0.035), 0.009, (255, 235, 240), g, R, o_)
        elif gtip == "gulen":     # mutlu kapalı göz: kalın ters U
            c = _egri(lambda u: (cx + u * 0.06, GZ - 0.01 + 0.04 * (1 - u * u)), -1, 1)
            w = [0.012 + 0.012 * (1 - abs(2 * i / 15 - 1)) for i in range(16)]
            _yuz_sekil(f"{ad}_gozc", _serit(c, w), 0.006, SY, g, R, o_)
        elif gtip == "yuvarlak":  # şok: kocaman beyaz daire, kalın çerçeve, minicik bebek
            rr = 0.075
            _yuz_sekil(f"{ad}_gozcer", _elips(rr + 0.014, rr + 0.014, cx, GZ + 0.01), 0.003, SY, g, R, o_)
            _yuz_sekil(f"{ad}_gozb", _elips(rr, rr, cx, GZ + 0.01), 0.006, BY, g, R, o_)
            pr = 0.016 if ifade == "korku" else 0.021
            _yuz_sekil(f"{ad}_bebek", _elips(pr, pr * 1.1, cx - s * 0.008, GZ + 0.005), 0.009, SY, g, R, o_)
        else:                     # badem göz: üst kapak çizgisi + beyaz + bebek
            kes = GZ + RZ * (1 - 2 * kapak)
            _yuz_sekil(f"{ad}_gozcer", _badem(cx, GZ, RX, RZ, kes, egim, s, 0.009), 0.003, SY, g, R, o_)
            _yuz_sekil(f"{ad}_gozb", _badem(cx, GZ, RX, RZ, kes, egim, s), 0.006, BY, g, R, o_)
            pr = 0.022
            pz = min(GZ - 0.006, kes - 0.004)       # bebek kapağın hemen altında, beyazın içinde
            if ifade == "utangac":                  # utangaç: gözler yere bakar
                pz = GZ - 0.022
            bx = cx - s * 0.006 + (0.02 if ifade == "dusunceli" else 0.0)
            pts = [(x, min(z, kes + egim * (x - cx) * s - 0.002)) for x, z in _elips(pr, pr * 1.15, bx, pz)]
            _yuz_sekil(f"{ad}_bebek", pts, 0.009, SY, g, R, o_)
            # kalın üst kapak çizgisi; dış ucu hafif kalkık (kirpik)
            def kl(u, cx=cx, kes=kes, s=s):
                x = u * (RX + 0.012)
                zk = kes + egim * x * s
                if kapak < 0.05:          # tam açık: kapak elipsin üst kavsini izler
                    zk = GZ + (RZ + 0.002) * math.sqrt(max(0.0, 1 - (x / (RX + 0.014)) ** 2))
                return (cx + x, zk + (0.012 * max(0.0, u * s) ** 3))
            c = _egri(kl, -1, 1, 20)
            w = [0.022 * (0.45 + 0.55 * math.sin(math.pi * (i / 19))) for i in range(20)]
            _yuz_sekil(f"{ad}_kapak", _serit(c, w), 0.012, SY, g, R, o_)
        if kadin:                 # kadın: göz dış köşesinde üç kalkık kirpik
            if gtip in ("gulen", "sikik"):
                zb, xb = GZ + 0.03, cx + s * 0.05
            elif gtip == "yuvarlak":
                zb, xb = GZ + 0.07, cx + s * 0.06
            else:
                zb, xb = GZ + RZ * (1 - 2 * kapak) + 0.004, cx + s * (RX - 0.004)
            for j in range(3):
                x0 = xb - s * 0.022 * (2 - j)
                c = _egri(lambda u, x0=x0, j=j: (x0 + s * (0.012 + 0.008 * j) * u, zb + (0.024 + 0.004 * j) * u), 0, 1, 6)
                _yuz_sekil(f"{ad}_kirpik{j}", _serit(c, [0.011 * (1 - 0.7 * i / 5) for i in range(6)]), 0.013, SY, g, R, o_)
        gozler.append((g, 1.0))
        # kalın fırça kaş: içte kalın, dışa doğru incelir, hafif kavisli
        KZ = 0.2

        def kc(u, s=s):
            x = s * (0.035 + 0.17 * u)
            z = KZ + kiv + (kdis - kiv) * u + 0.022 * math.sin(math.pi * u)
            return (x, z)
        c = _egri(kc, 0, 1, 18)
        w = [0.05 * (1.0 - 0.75 * (i / 17) ** 1.4) * (0.75 + 0.25 * min(1.0, i / 3)) for i in range(18)]
        if kadin:                 # ince, kavisli kaş
            w = [v * 0.55 for v in w]
        k0 = kc(0.5)
        ko = (k0[0], -math.sqrt(R * R - k0[0] ** 2 - k0[1] ** 2), k0[1])
        kb = bos(f"{ad}_kas", ko, kafa)
        _yuz_sekil(f"{ad}_kas", _serit(c, w), 0.01, SY, kb, R, ko)
        if ifade == "aglama":     # yanaklardan süzülen iki gözyaşı şeridi + düşen damla
            yo = (cx, -math.sqrt(R * R - cx * cx), 0.0)
            yb = bos(f"{ad}_yasserit", yo, kafa)
            c = _egri(lambda u: (cx + s * (0.012 * u + 0.012 * math.sin(u * 5.0)), GZ - 0.03 - 0.25 * u), 0, 1, 14)
            _yuz_sekil(f"{ad}_yasserit", _serit(c, [0.028 + 0.012 * i / 13 for i in range(14)]), 0.007,
                       (140, 200, 250), yb, R, yo)
            if damlalar is not None:
                dx, dz = cx + s * 0.03, GZ - 0.3
                d = _damla(f"{ad}_yas", (dx, -math.sqrt(max(1e-6, R * R - dx * dx - dz * dz)) - 0.015, dz), kafa, 0.04)
                damlalar.append((d, tuple(d.location), "yas"))
        if ifade == "uyku" and damlalar is not None and s > 0:       # uyuyanın başının üstünden süzülen "Z z z"
            for zi in range(3):
                zk = bos(f"{ad}_z", (0.32 + 0.02 * zi, -0.12, R + 0.08), kafa)
                boy = 0.11
                for p0, p1 in (((-boy, 0, boy), (boy, 0, boy)), ((boy, 0, boy), (-boy, 0, -boy)),
                               ((-boy, 0, -boy), (boy, 0, -boy))):
                    yay(f"{ad}_zc", [p0, p1], 0.022, (120, 150, 245), zk)     # açık mavi: gece de seçilsin
                zk.scale = (0, 0, 0)
                damlalar.append((zk, tuple(zk.location), f"z{zi}"))
        if ifade == "kizgin" and damlalar is not None and s > 0:       # çizgi film öfke damarı (dört kırmızı köşe), zonklar
            vx, vz = 0.29, R * 0.5
            vk = bos(f"{ad}_damar", (vx, -math.sqrt(max(1e-6, R * R - vx * vx - vz * vz)) - 0.04, vz), kafa)
            for qx, qz in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                yay(f"{ad}_damarc", [(qx * 0.04, 0, qz * 0.15), (qx * 0.06, 0, qz * 0.06), (qx * 0.15, 0, qz * 0.04)],
                    0.022, (215, 38, 42), vk)
            damlalar.append((vk, tuple(vk.location), "damar"))
        if ifade == "utangac" and damlalar is not None and s > 0:      # utanınca şakakta kocaman çizgi film ter damlası
            tx, tz = 0.36, R * 0.3
            tk = bos(f"{ad}_utanter", (tx, -math.sqrt(max(1e-6, R * R - tx * tx - tz * tz)) - 0.03, tz), kafa)
            _damla(f"{ad}_utanterd", (0, 0, 0), tk, 0.1)
            tk.scale = (0, 0, 0)
            damlalar.append((tk, tuple(tk.location), "utanter"))
        if ifade == "kizgin" and damlalar is not None:                 # öfkeden kulaklarından fışkıran buhar bulutçukları
            for bi in range(5):
                bk = bos(f"{ad}_buhar", (s * (R + 0.02), 0.02, 0.02), kafa)
                kure(f"{ad}_buhark", Vector((0, 0, 0)), 1.0, (240, 242, 246), ebeveyn=bk, seg=12, puruz=0.9, isik=0.7)
                bk.scale = (0, 0, 0)
                damlalar.append((bk, tuple(bk.location), f"buhar{bi}"))
        if ifade == "sinsi" and damlalar is not None and s > 0:        # sinsi bakışta göz kenarında "çiling" diye parlayan yıldız
            px, pz = GX + 0.08, GZ + 0.04
            pk = bos(f"{ad}_sinsipar", (px, -math.sqrt(max(1e-6, R * R - px * px - pz * pz)) - 0.06, pz), kafa)
            for w_, h_, dn_ in ((0.2, 0.022, None), (0.022, 0.2, None), (0.09, 0.014, (0, 0.785, 0)), (0.09, 0.014, (0, -0.785, 0))):
                kutu(f"{ad}_sinsiparc", (0, -0.005 if dn_ else 0, 0), (w_, 0.008, h_), (255, 252, 230), ebeveyn=pk, don=dn_, pah=0.004, isik=5.0)
            pk.scale = (0, 0, 0)
            damlalar.append((pk, tuple(pk.location), "sinsipar"))
        if ifade == "kahkaha" and damlalar is not None and s > 0:      # kahkahada başın iki yanında zıplayan "HA HA"
            for hi, (hx, hz, hd) in enumerate(((0.62, R * 0.35, -0.3), (-0.64, R * 0.6, 0.28))):
                hk = bos(f"{ad}_haha", (hx, -0.3, hz), kafa)
                turuncu = (255, 168, 36)
                for cizgi in ([(-0.1, 0, -0.08), (-0.1, 0, 0.08)], [(-0.02, 0, -0.08), (-0.02, 0, 0.08)],
                              [(-0.1, 0, 0.0), (-0.02, 0, 0.0)], [(0.02, 0, -0.08), (0.065, 0, 0.08), (0.11, 0, -0.08)],
                              [(0.037, 0, -0.025), (0.093, 0, -0.025)]):
                    yay(f"{ad}_hahac", cizgi, 0.03, turuncu, hk)
                for ob_ in hk.children:
                    if ob_.type == "CURVE" and len(ob_.data.materials):
                        ob_.data.materials[0] = mat(turuncu, 0.5, isik=0.9)
                hk.rotation_euler = (0, hd, 0)
                hk.scale = (0, 0, 0)
                damlalar.append((hk, tuple(hk.location), f"haha{hi}"))
        if ifade == "saskin" and damlalar is not None and s > 0:       # şaşırınca başın üstünde "!" belirir, zıplar, kaybolur
            uk = bos(f"{ad}_unlem", (0.1, 0.0, R + 0.14), kafa)       # tam tepede: kişi yana dönükken de görünür
            kirmizi = (238, 52, 44)
            silindir(f"{ad}_unlemc", Vector((0, 0, 0.38)), 0.032, 0.38, kirmizi, ebeveyn=uk, r2=0.078, seg=16, isik=0.6)
            kure(f"{ad}_unlemu", Vector((0, 0, 0.57)), 0.078, kirmizi, ebeveyn=uk, olcek=(1, 1, 0.5), seg=16, isik=0.6)
            kure(f"{ad}_unlema", Vector((0, 0, 0.19)), 0.032, kirmizi, ebeveyn=uk, seg=12, isik=0.6)
            kure(f"{ad}_unlemn", Vector((0, 0, 0.05)), 0.06, kirmizi, ebeveyn=uk, seg=12, isik=0.6)
            for ob_ in uk.children:
                if ob_.data is not None and hasattr(ob_.data, "materials") and len(ob_.data.materials):
                    ob_.data.materials[0] = mat((255, 200, 40), 0.5, isik=0.8)
            uk.rotation_euler = (0, math.radians(-12), 0)
            uk.scale = (0, 0, 0)
            damlalar.append((uk, tuple(uk.location), "unlem"))
        if ifade == "dusunceli" and damlalar is not None and s > 0:    # kafası karışık / düşünceli: tepede sallanan "?"
            sk = bos(f"{ad}_soru", (0.12, 0.0, R + 0.14), kafa)
            mavi = (70, 140, 235)
            kanca = [(-0.1, 0, 0.47), (-0.07, 0, 0.55), (0.0, 0, 0.58), (0.08, 0, 0.55), (0.11, 0, 0.47), (0.07, 0, 0.39),
                     (0.01, 0, 0.33), (0.0, 0, 0.24)]
            yay(f"{ad}_soruc", kanca, 0.042, mavi, sk)
            kure(f"{ad}_sorun", Vector((0, 0, 0.1)), 0.055, mavi, ebeveyn=sk, seg=12, isik=0.6)
            for ob_ in sk.children:
                if ob_.type == "CURVE":
                    ob_.data.materials[0] = mat(mavi, 0.5, isik=0.6) if len(ob_.data.materials) else None
            sk.scale = (0, 0, 0)
            damlalar.append((sk, tuple(sk.location), "soru"))
        if ifade == "korku" and s > 0:                                   # korkudan alında mavi "dehşet" çizgileri
            for i in range(5):
                x = -0.16 + i * 0.08
                ust = 0.39 - 0.025 * abs(i - 2)
                yay(f"{ad}_dehset", [(x, -math.sqrt(max(1e-6, R * R - x * x - z * z)) - 0.02, z)
                                     for z in (ust, (ust + 0.27) / 2, 0.27)], 0.013, (70, 100, 210), kafa)
        if ifade == "asik" and damlalar is not None and s > 0:         # aşık: başının üstünden süzülen pembe kalpler
            for ki in range(3):
                kk = bos(f"{ad}_kalpb", (0.22 - 0.2 * ki, -0.1, R + 0.05), kafa)
                _yuz_sekil(f"{ad}_kalpu", _kalp(0.16 - 0.025 * ki), 0.0, (240, 80, 130), kk, 50.0, (0.0, -50.0, 0.0))
                kk.scale = (0, 0, 0)
                damlalar.append((kk, tuple(kk.location), f"kalp{ki}"))
        if ifade == "uzgun" and damlalar is not None and s > 0:        # üzgün: başının üstünde minik kara bulut, çiseler
            bk = bos(f"{ad}_karabulut", (0.05, 0.0, R + 0.42), kafa)
            for bx_, bz_, br_ in ((-0.13, 0.0, 0.1), (0.0, 0.05, 0.13), (0.13, 0.0, 0.1), (0.05, -0.03, 0.1),
                                  (-0.06, -0.03, 0.1)):
                kure(f"{ad}_bulutk", Vector((bx_, 0, bz_)), br_, (96, 102, 116), ebeveyn=bk, olcek=(1, 0.8, 0.85),
                     seg=14, puruz=0.9, isik=1.2)      # hafif kendi ışığı: gece lacivert gökte kaybolmasın
            bk.scale = (0, 0, 0)
            damlalar.append((bk, tuple(bk.location), "karabulut"))
            for di in range(3):
                dk = bos(f"{ad}_ciseb", (0.05 - 0.1 + 0.1 * di, 0.0, R + 0.32), kafa)
                kure(f"{ad}_cise", Vector((0, 0, 0)), 0.018, (120, 170, 235), ebeveyn=dk, olcek=(0.7, 0.7, 1.4), seg=8,
                     isik=0.25)
                dk.scale = (0, 0, 0)
                damlalar.append((dk, tuple(dk.location), f"cise{di}"))
        if ifade == "kahkaha" and damlalar is not None and s > 0:      # gülmekten tek damla sevinç gözyaşı
            dx, dz = cx + 0.075, GZ - 0.02
            d = _damla(f"{ad}_yas", (dx, -math.sqrt(max(1e-6, R * R - dx * dx - dz * dz)) - 0.012, dz), kafa, 0.03)
            damlalar.append((d, tuple(d.location), "yas"))
        if ifade in ("utangac", "kahkaha"):   # utanınca/kahkahada yanaklar kızarır: büyük pembe leke + çizgiler
            yx, yz = s * 0.23, -0.07
            yo = (yx, -math.sqrt(R * R - yx * yx - yz * yz), yz)
            yb = bos(f"{ad}_kizar", yo, kafa)
            _yuz_sekil(f"{ad}_kizar", _elips(0.07, 0.042, yx, yz, 28), 0.005,
                       tuple(int(t * 0.35 + p_ * 0.65) for t, p_ in zip(ten, (235, 95, 110))), yb, R, yo)
            if ifade == "utangac":
                for i in range(3):
                    x0 = yx - 0.035 + i * 0.03
                    c = _egri(lambda u, x0=x0: (x0 + 0.014 * u, yz - 0.018 + 0.036 * u), 0, 1, 5)
                    _yuz_sekil(f"{ad}_kizarc{i}", _serit(c, [0.007] * 5), 0.008, (200, 60, 80), yb, R, yo)
        elif kadin:               # hafif pembe yanak
            yx, yz = s * 0.215, -0.075
            yo = (yx, -math.sqrt(R * R - yx * yx - yz * yz), yz)
            yb = bos(f"{ad}_yanak", yo, kafa)
            _yuz_sekil(f"{ad}_yanak", _elips(0.048, 0.03, yx, yz, 24), 0.004,
                       tuple(int(t * 0.55 + p_ * 0.45) for t, p_ in zip(ten, (240, 120, 130))), yb, R, yo)
    # ağız
    MZ = -0.15
    mo = (0.0, -math.sqrt(R * R - MZ * MZ), MZ)

    def d_agiz(nm, yg, dr, ust_kavis):
        """Büyük açık ağız: düz üst, yuvarlak alt; siyah çerçeve, koyu kırmızı iç, altta pembe dil."""
        k = bos(nm, mo, kafa)
        def sekil(yg_, dr_, ust_):
            ust = [(x, ust_ + ust_kavis * 0.02 * (x / yg_) ** 2) for x in [yg_ * (2 * i / 20 - 1) for i in range(21)]]
            alt = [(yg_ * math.cos(a), ust_ - dr_ * math.sin(a)) for a in [math.pi * i / 24 for i in range(1, 24)]]
            return ust + alt
        ust0 = MZ + 0.012
        _yuz_sekil(nm + "_c", sekil(yg + 0.012, dr + 0.013, ust0 + 0.009), 0.004, SY, k, R, mo)
        _yuz_sekil(nm + "_i", sekil(yg, dr, ust0), 0.008, AG, k, R, mo)
        a0 = math.acos(0.62)
        yay_ = [((yg - 0.004) * math.cos(a), ust0 - (dr - 0.004) * math.sin(a))
                for a in [a0 + (math.pi - 2 * a0) * i / 16 for i in range(17)]]
        zu = ust0 - 0.8 * (dr - 0.004)
        tep = [(x, zu + 0.3 * dr * (1 - (x / (0.62 * yg)) ** 2)) for x in [0.62 * yg * (2 * i / 14 - 1) for i in range(1, 14)]]
        _yuz_sekil(nm + "_dil", yay_ + tep, 0.011, DL, k, R, mo)
        return k

    def cizgi_agiz(nm, yg, eg, kayik=0.0):
        k = bos(nm, mo, kafa)
        c = _egri(lambda u: (u * yg, MZ - eg * 0.03 * (1 - u * u) + kayik * u), -1, 1, 18)
        w = [0.016 * (0.35 + 0.65 * math.sin(math.pi * i / 17)) for i in range(18)]
        if kadin:
            w = [v * 1.3 for v in w]
        _yuz_sekil(nm + "_c", _serit(c, w), 0.008, (150, 30, 55) if kadin else SY, k, R, mo)
        return k

    def o_agiz(nm, rx, rz, titrek=False):
        k = bos(nm, mo, kafa)
        def el(rx_, rz_):
            return [(rx_ * math.cos(a) * (1 + (0.07 * math.sin(6 * a) if titrek else 0.0)),
                     MZ - 0.01 + rz_ * math.sin(a)) for a in [2 * math.pi * i / 40 for i in range(40)]]
        _yuz_sekil(nm + "_c", el(rx + 0.012, rz + 0.012), 0.004, SY, k, R, mo)
        _yuz_sekil(nm + "_i", el(rx, rz), 0.008, AG, k, R, mo)
        return k

    if atip == "acik":
        kapali = d_agiz(f"{ad}_agiz", gen, 0.085, 0.6)
    elif atip == "kahkaha":                  # kocaman açık gülen ağız
        kapali = d_agiz(f"{ad}_agiz", gen, 0.13, 0.8)
    elif atip == "hickira":                  # ağlarken ters yay gibi açık, titrek ağız
        k = bos(f"{ad}_agiz", mo, kafa)
        def ters(yg_, dr_):
            alt = [(x, MZ - 0.035 + 0.012 * (x / yg_) ** 2) for x in [yg_ * (2 * i / 20 - 1) for i in range(21)]][::-1]
            ust = [(yg_ * math.cos(a) * (1 + 0.05 * math.sin(7 * a)), MZ - 0.035 + dr_ * math.sin(a))
                   for a in [math.pi * i / 24 for i in range(1, 24)]]
            return alt + ust
        _yuz_sekil(f"{ad}_agiz_c", ters(gen + 0.012, 0.062), 0.004, SY, k, R, mo)
        _yuz_sekil(f"{ad}_agiz_i", ters(gen, 0.05), 0.008, AG, k, R, mo)
        kapali = k
    elif atip == "o":
        kapali = o_agiz(f"{ad}_agiz", gen * 0.85, gen * 1.15)
    elif atip == "titrek":
        kapali = o_agiz(f"{ad}_agiz", gen, 0.035, True)
    elif atip == "smirk":
        kapali = cizgi_agiz(f"{ad}_agiz", gen, egri * 0.6, 0.018)
    else:
        kapali = cizgi_agiz(f"{ad}_agiz", gen, egri)
    acik = d_agiz(f"{ad}_agizacik", 0.07, 0.075, 0.3)
    acik_olc = tuple(acik.scale)
    acik.scale = (0, 0, 0)
    return gozler, kapali, acik, acik_olc


# ---- sinema kıyafetleri: gövde önüne yapışık düz paneller (yaka, yelek, kravat...), şapkalar, gözlük, bıyık, kıvırcık saç
def _govde_r(t):
    """_govde_me'nin t (0..1) yüksekliğindeki yarıçapı."""
    t = min(1.0, max(0.0, t))
    alt, ust = 0.16, 0.2
    gov = 0.3 - 0.06 * t
    if t < alt:
        return gov * math.sqrt(max(0.0, 1 - ((alt - t) / alt) ** 2))
    if t > 1 - ust:
        return gov * math.sqrt(max(0.0, 1 - ((t - (1 - ust)) / ust) ** 2))
    return gov


GOVDE_OLC = (1.05, 0.9, 1.04)


def _govde_on(x, z, ileri=0.006):
    """Gövdenin (kök uzayında, z0=0.7) önündeki yüzey noktası (−Y)."""
    r = _govde_r((z - 0.7) / GOVDE_OLC[2])
    a, b = max(1e-4, r * GOVDE_OLC[0]), max(1e-4, r * GOVDE_OLC[1])
    if abs(x) > 0.9 * a:        # yanlara taşan kumaş, gövdenin görünen önünde kalsın (kenarda gömülmesin)
        x = math.copysign(0.9 * a, x)
    u = abs(x) / a
    il = ileri + 0.025 * max(0.0, u - 0.6) / 0.3       # kenara doğru kumaşı biraz kabart: gövdeyle titreşmesin
    return Vector((x * (1 + il / a), -(b + il) * math.sqrt(1 - u * u), z))


def _buyut(pts, d):
    """Kapalı çokgeni d kadar dışa genişletir (köşe açıortayı boyunca)."""
    n = len(pts)
    alan = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    yon = 1.0 if alan > 0 else -1.0
    out = []
    for i in range(n):
        a, p, b = pts[i - 1], pts[i], pts[(i + 1) % n]
        e1 = Vector((p[0] - a[0], p[1] - a[1]))
        e2 = Vector((b[0] - p[0], b[1] - p[1]))
        n1 = Vector((e1.y, -e1.x)).normalized() * yon if e1.length > 1e-9 else Vector((0, 0))
        n2 = Vector((e2.y, -e2.x)).normalized() * yon if e2.length > 1e-9 else Vector((0, 0))
        m = n1 + n2
        if m.length < 1e-6:
            m = n1
        m.normalize()
        c = max(0.35, m.dot(n1) if n1.length else 1.0)
        out.append((p[0] + m.x * d / c, p[1] + m.y * d / c))
    return out


def _govde_panel(ad, noktalar, renk, kok, ileri=0.008, cizgi=0.0, golge=0.6):
    """Gövdenin önüne yapışık düz kumaş parçası; cizgi>0 ise arkasında siyah kenar."""
    def yap(nm, pts, rnk, il, m):
        bm = bmesh.new()
        vs = [bm.verts.new((x, 0.0, z)) for x, z in pts]
        try:
            f = bm.faces.new(vs)
        except ValueError:
            bm.free()
            return None
        bmesh.ops.triangulate(bm, faces=[f], quad_method="BEAUTY", ngon_method="EAR_CLIP")
        for _ in range(6):      # uzun kenarları böl: düz üçgenler gövdenin içine gömülmesin
            uzun = [e for e in bm.edges if e.calc_length() > 0.03]
            if not uzun:
                break
            bmesh.ops.subdivide_edges(bm, edges=uzun, cuts=1)
            bmesh.ops.triangulate(bm, faces=list(bm.faces))
        for v in bm.verts:
            v.co = _govde_on(v.co.x, v.co.z, il)
        bm.normal_update()
        if sum(fc.normal.y for fc in bm.faces) > 0:        # yüzler kameraya (−Y) baksın
            bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
        me = bpy.data.meshes.new(nm)
        bm.to_mesh(me)
        bm.free()
        for p_ in me.polygons:
            p_.use_smooth = True
        me.materials.append(m)
        ob = bpy.data.objects.new(nm, me)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = kok
        return ob
    if cizgi > 0:
        yap(ad + "_cz", _buyut(noktalar, cizgi), (22, 22, 26), ileri - 0.002, _toon2((22, 22, 26), 0.7))
    return yap(ad, noktalar, renk, ileri, _toon2(tuple(renk), golge))


def _ayna(pts):
    return [(-x, z) for x, z in pts][::-1]


def _koyu(c, k=0.72):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def _dugmeler(ad, kok, x, zler, renk, ileri=0.014, r=0.017):
    for i, z in enumerate(zler):
        p = _govde_on(x, z, ileri)
        kure(f"{ad}_dugme{i}", tuple(p), r, renk, kok, (1, 0.4, 1), malz=_toon2(tuple(renk), 0.7))


def _boyun(ad, tip, renk, kok, z0=1.64):
    """Kravat / papyon / fular (boyun altı)."""
    if tip == "kravat":
        _govde_panel(f"{ad}_kravatdugum", [(-0.022, z0), (0.022, z0), (0.015, z0 - 0.045), (-0.015, z0 - 0.045)],
                     renk, kok, 0.016, 0.006)
        _govde_panel(f"{ad}_kravat", [(-0.015, z0 - 0.045), (0.015, z0 - 0.045), (0.034, z0 - 0.27),
                                      (0.0, z0 - 0.31), (-0.034, z0 - 0.27)], renk, kok, 0.014, 0.006)
    elif tip == "papyon":
        zc = z0 - 0.03
        for s in (-1, 1):
            _govde_panel(f"{ad}_papyon", [(s * 0.012, zc + 0.012), (s * 0.075, zc + 0.04), (s * 0.08, zc - 0.04),
                                         (s * 0.012, zc - 0.012)], renk, kok, 0.016, 0.007)
        _govde_panel(f"{ad}_papyondugum", _elips(0.02, 0.022, 0, zc, 16), renk, kok, 0.02, 0.006)
    elif tip == "fular":
        _govde_panel(f"{ad}_fular", [(-0.13, z0 + 0.01), (0.13, z0 + 0.01), (0.0, z0 - 0.2)], renk, kok, 0.016, 0.007)


def kostum_govde(ad, tarif, govde, kok):
    """Üst kıyafet: takım (yakalı ceket), yelek, tulum, işçi yeleği; gömlek V'si ve boyun aksesuarı."""
    yaka = tarif.get("yaka", "takim")
    gomlek = tuple(tarif.get("gomlek", [240, 240, 234]))
    boyun = tarif.get("boyun")
    if boyun is None and tarif.get("kravat"):
        boyun = "kravat"
    boyun_renk = tuple(tarif.get("kravat") or tarif.get("boyun_renk") or [150, 30, 40])
    Z = 1.66
    if yaka in ("takim", "palto"):
        _govde_panel(f"{ad}_gomlek", [(-0.1, Z + 0.02), (0.1, Z + 0.02), (0.0, 1.27)], gomlek, kok, 0.006)
        if boyun:
            _boyun(ad, boyun, boyun_renk, kok, Z - 0.01)
        yk = _koyu(govde, 0.8)
        sol = [(-0.1, Z + 0.02), (-0.185, Z - 0.01), (-0.165, 1.52), (-0.19, 1.49), (-0.03, 1.2), (0.0, 1.265)]
        for p in (sol, _ayna(sol)):
            _govde_panel(f"{ad}_yaka", p, yk, kok, 0.012, 0.007)
        _dugmeler(ad, kok, 0.0, (1.13, 1.0), _koyu(govde, 0.45))
        _govde_panel(f"{ad}_mendil", [(0.105, 1.39), (0.12, 1.44), (0.14, 1.41), (0.16, 1.445), (0.18, 1.39)],
                     (245, 245, 240), kok, 0.013)
        _govde_panel(f"{ad}_cepcizgi", [(0.095, 1.4), (0.195, 1.4), (0.195, 1.385), (0.095, 1.385)],
                     _koyu(govde, 0.55), kok, 0.016)
    elif yaka == "yelek":
        # gövde gömlek renginde boyanır; yelek önde iki parça, ortada düğmeli, altta sivri uçlu
        sol = [(-0.075, Z), (-0.2, Z - 0.02), (-0.25, 1.52), (-0.32, 1.42), (-0.32, 0.9), (-0.13, 0.8), (-0.06, 0.72),
               (-0.012, 0.82), (-0.012, 1.3)]
        for p in (sol, _ayna(sol)):
            _govde_panel(f"{ad}_yelek", p, govde, kok, 0.012, 0.007)
        if boyun:
            _boyun(ad, boyun, boyun_renk, kok, Z - 0.01)
        _dugmeler(ad, kok, 0.0, (1.27, 1.14, 1.01, 0.89), _koyu(govde, 0.45))
        _govde_panel(f"{ad}_cepcizgi", [(0.1, 1.12), (0.19, 1.12), (0.19, 1.105), (0.1, 1.105)], _koyu(govde, 0.55), kok, 0.014)
        _govde_panel(f"{ad}_cepcizgi2", [(-0.19, 1.12), (-0.1, 1.12), (-0.1, 1.105), (-0.19, 1.105)], _koyu(govde, 0.55), kok, 0.014)
    elif yaka in ("tulum", "isci"):
        # gövde gömlek renginde boyanır (karakter_sinema), önde askılı tulum ya da turuncu işçi yeleği
        tr = tuple(tarif.get("tulum_renk", [55, 85, 135] if yaka == "tulum" else [240, 120, 30]))
        if yaka == "tulum":
            _govde_panel(f"{ad}_tulum", [(-0.15, 1.36), (0.15, 1.36), (0.21, 1.02), (0.29, 0.78), (-0.29, 0.78),
                                        (-0.21, 1.02)], tr, kok, 0.01, 0.007)
            for s in (-1, 1):
                _govde_panel(f"{ad}_aski", [(s * 0.1, 1.36), (s * 0.15, 1.36), (s * 0.17, Z + 0.03), (s * 0.12, Z + 0.03)],
                             tr, kok, 0.012, 0.006)
                _dugmeler(ad, kok, s * 0.125, (1.34,), (235, 200, 80), 0.02, 0.02)
            _govde_panel(f"{ad}_tulumcep", [(-0.08, 1.27), (0.08, 1.27), (0.07, 1.14), (-0.07, 1.14)], _koyu(tr, 0.82), kok, 0.014, 0.005)
            if boyun:
                _boyun(ad, boyun, boyun_renk, kok, Z - 0.01)
        else:
            for s in (-1, 1):
                p = [(s * 0.04, Z + 0.02), (s * 0.3, Z), (s * 0.3, 0.8), (s * 0.04, 0.8), (s * 0.04, 1.3)]
                _govde_panel(f"{ad}_isci", p, tr, kok, 0.012, 0.007)
                for z in (1.2, 1.0):
                    _govde_panel(f"{ad}_serit", [(s * 0.045, z + 0.03), (s * 0.3, z + 0.03), (s * 0.3, z - 0.03),
                                                (s * 0.045, z - 0.03)], (225, 230, 120), kok, 0.016)
    elif yaka == "duz":
        _govde_panel(f"{ad}_gomlek", [(-0.09, Z + 0.02), (0.09, Z + 0.02), (0.0, 1.4)], gomlek, kok, 0.006)
        if boyun:
            _boyun(ad, boyun, boyun_renk, kok, Z - 0.01)
    elif yaka == "doktor":
        # beyaz önlük (gövde beyaz boyanır): içte renkli forma V'si, beyaz yakalar, cepler, boyunda steteskop
        ic = tuple(tarif.get("forma", [70, 140, 160]))
        _govde_panel(f"{ad}_forma", [(-0.11, Z + 0.02), (0.11, Z + 0.02), (0.0, 1.3)], ic, kok, 0.006)
        if boyun:
            _boyun(ad, boyun, boyun_renk, kok, Z - 0.01)
        yk = _koyu(govde, 0.9)
        sol = [(-0.11, Z + 0.02), (-0.2, Z - 0.01), (-0.18, 1.5), (-0.2, 1.47), (-0.02, 1.16), (0.0, 1.3)]
        for p in (sol, _ayna(sol)):
            _govde_panel(f"{ad}_yaka", p, yk, kok, 0.012, 0.007)
        _govde_panel(f"{ad}_onkesik", [(-0.008, 1.16), (0.008, 1.16), (0.008, 0.76), (-0.008, 0.76)], _koyu(govde, 0.6), kok, 0.012)
        _dugmeler(ad, kok, -0.04, (1.06, 0.92), _koyu(govde, 0.7), 0.016, 0.015)
        for s_ in (-1, 1):
            _govde_panel(f"{ad}_cep{s_}", [(s_ * 0.08, 1.0), (s_ * 0.22, 1.0), (s_ * 0.22, 0.86), (s_ * 0.08, 0.86)],
                         _koyu(govde, 0.88), kok, 0.014, 0.004)
        _govde_panel(f"{ad}_kalemcep", [(0.1, 1.4), (0.2, 1.4), (0.2, 1.33), (0.1, 1.33)], _koyu(govde, 0.88), kok, 0.014, 0.004)
        _govde_panel(f"{ad}_kalem", [(0.125, 1.45), (0.14, 1.45), (0.14, 1.38), (0.125, 1.38)], (40, 70, 160), kok, 0.017)
        st = (55, 58, 66)
        for s_ in (-1, 1):       # steteskop: boyundan inen iki hortum, altta gümüş kulak
            _govde_panel(f"{ad}_stet{s_}", [(s_ * 0.12, Z - 0.02), (s_ * 0.15, Z - 0.02), (s_ * 0.075, 1.36),
                                           (s_ * 0.05, 1.36)], st, kok, 0.02, 0.004)
        _govde_panel(f"{ad}_stetalt", [(-0.075, 1.375), (0.075, 1.375), (0.02, 1.3), (-0.02, 1.3)], st, kok, 0.02, 0.004)
        _govde_panel(f"{ad}_stetkulak", _elips(0.035, 0.035, 0.0, 1.27, 18), (200, 205, 212), kok, 0.024, 0.006)
        _govde_panel(f"{ad}_rozet", [(-0.21, 1.44), (-0.1, 1.44), (-0.1, 1.39), (-0.21, 1.39)], (60, 120, 200), kok, 0.016)
    elif yaka == "asci":
        # beyaz aşçı ceketi: kruvaze iki sıra düğme, yan kapanan ön kanat, boyunda fular
        _govde_panel(f"{ad}_kanat", [(-0.2, Z - 0.02), (0.07, Z), (0.1, 1.0), (0.06, 0.8), (-0.24, 0.8), (-0.24, 1.5)],
                     _koyu(govde, 0.95), kok, 0.012, 0.006)
        for x_ in (-0.1, 0.03):
            _dugmeler(ad, kok, x_, (1.4, 1.22, 1.04), (70, 70, 78), 0.018, 0.017)
        _govde_panel(f"{ad}_fular", [(-0.12, Z + 0.03), (0.12, Z + 0.03), (0.05, Z - 0.09), (-0.05, Z - 0.09)],
                     boyun_renk if boyun else (190, 40, 45), kok, 0.016, 0.006)
    elif yaka == "polis":
        # üniforma: düğme sırası, göğüs cepleri, sol göğüste altın rozet, kemer ve toka
        _govde_panel(f"{ad}_gomlek", [(-0.09, Z + 0.02), (0.09, Z + 0.02), (0.0, 1.5)], gomlek, kok, 0.006)
        _boyun(ad, "kravat", tuple(tarif.get("kravat") or _koyu(govde, 0.6)), kok, Z - 0.01)
        _dugmeler(ad, kok, 0.0, (1.36, 1.2, 1.04), (210, 175, 70))
        for s_ in (-1, 1):
            _govde_panel(f"{ad}_cep{s_}", [(s_ * 0.06, 1.42), (s_ * 0.2, 1.42), (s_ * 0.2, 1.3), (s_ * 0.13, 1.27),
                                          (s_ * 0.06, 1.3)], _koyu(govde, 0.8), kok, 0.014, 0.004)
            _dugmeler(ad, kok, s_ * 0.13, (1.33,), (210, 175, 70), 0.02, 0.012)
        rz = 1.49
        _govde_panel(f"{ad}_rozet", [(-0.16, rz + 0.05), (-0.13, rz + 0.06), (-0.1, rz + 0.05), (-0.1, rz - 0.01),
                                    (-0.13, rz - 0.05), (-0.16, rz - 0.01)], (225, 185, 60), kok, 0.02, 0.006)
        _govde_panel(f"{ad}_kemer", [(-0.32, 0.93), (0.32, 0.93), (0.32, 0.86), (-0.32, 0.86)], (25, 25, 30), kok, 0.014)
        _govde_panel(f"{ad}_toka", [(-0.04, 0.94), (0.04, 0.94), (0.04, 0.85), (-0.04, 0.85)], (200, 200, 205), kok, 0.02, 0.004)
    elif yaka == "elbise":
        # elbise: beyaz yuvarlak yaka, belde ince kemer; etek karakter_sinema'da
        for s_ in (-1, 1):
            _govde_panel(f"{ad}_yaka{s_}", [(0.0, Z + 0.02), (s_ * 0.17, Z), (s_ * 0.16, Z - 0.08), (s_ * 0.06, Z - 0.1),
                                           (0.0, Z - 0.05)][:: s_], tuple(tarif.get("gomlek", [245, 245, 240])), kok, 0.012, 0.006)
        _govde_panel(f"{ad}_kemer", [(-0.32, 1.06), (0.32, 1.06), (0.32, 1.01), (-0.32, 1.01)], _koyu(govde, 0.6), kok, 0.014)
        _dugmeler(ad, kok, 0.0, (1.48, 1.34, 1.2), (245, 240, 230), 0.016, 0.014)


def kostum_sapka(ad, tip, renk, kafa, R=0.5, egim=0.0):
    """Şapkalar kafa uzayında (R=0.5, tepe z=0.5). Parçalar dış çizgili."""
    sp = bos(f"{ad}_sapka", (0, 0, 0), kafa)
    sp.rotation_euler = Euler((-0.06, egim, 0))
    m = _toon2(tuple(renk), 0.6)
    koyu = _koyu(renk, 0.45)
    mk = _toon2(koyu, 0.6)
    cer = []

    def sil(nm, z, r, h, r2=None, mm=None):
        ob = silindir(f"{ad}_{nm}", (0, 0, z), r, h, renk, sp, r2=r2, seg=40)
        ob.material_slots[0].material = mm or m
        cer.append(ob)
        return ob
    if tip == "silindir":
        sil("kenar", 0.37, 0.52, 0.035)
        sil("tac", 0.68, 0.37, 0.6, 0.39)
        sil("bant", 0.44, 0.378, 0.1, 0.381, _toon2(tuple(tarif_bant(renk)), 0.6))
    elif tip == "hasir":
        sil("kenar", 0.34, 0.62, 0.035)
        sil("tac", 0.47, 0.4, 0.24)
        sil("bant", 0.4, 0.405, 0.09, None, _toon2((40, 40, 60), 0.6))
    elif tip == "melon":
        cer.append(kure(f"{ad}_kenar", (0, 0, 0.32), 0.56, renk, sp, (1.0, 1.04, 0.07), malz=m))
        cer.append(kure(f"{ad}_tac", (0, 0, 0.33), 0.41, renk, sp, (1.0, 1.02, 0.78), malz=m, seg=40))
        sil("bant", 0.36, 0.405, 0.07, 0.4, mk)
    elif tip == "fotr":
        cer.append(kure(f"{ad}_kenar", (0, 0, 0.33), 0.6, renk, sp, (1.0, 1.04, 0.06), malz=m))
        sil("tac", 0.5, 0.4, 0.34, 0.33)
        cer.append(kure(f"{ad}_tepe", (0, 0, 0.66), 0.33, renk, sp, (1.0, 1.0, 0.18), malz=m))
        sil("bant", 0.38, 0.402, 0.08, 0.39, mk)
    elif tip == "kasket":
        cer.append(kure(f"{ad}_tac", (0, -0.02, 0.24), R * 1.08, renk, sp, (1.04, 1.1, 0.58), malz=m, seg=40))
        cer.append(kure(f"{ad}_siper", (0, -0.47, 0.22), 0.3, renk, sp, (1.0, 0.7, 0.08), don=(0.3, 0, 0), malz=mk))
        kure(f"{ad}_dugme", (0, -0.02, 0.555), 0.035, koyu, sp, (1, 1, 0.5), malz=mk)
    elif tip == "baret":
        cer.append(kure(f"{ad}_tac", (0, 0.02, 0.27), R * 1.04, renk, sp, (1.0, 1.06, 0.66), malz=m, seg=40))
        cer.append(kure(f"{ad}_kenar", (0, 0.02, 0.3), R * 1.16, renk, sp, (1.0, 1.06, 0.05), malz=m))
        cer.append(kure(f"{ad}_sirt", (0, 0.02, 0.6), 0.08, renk, sp, (0.7, 4.0, 0.6), malz=m))
    elif tip == "bere":
        cer.append(kure(f"{ad}_tac", (0, 0.03, 0.28), R * 1.04, renk, sp, (1.0, 1.0, 0.72), malz=m, seg=40))
        sil("kivrim", 0.35, 0.565, 0.12, 0.555, mk)    # taç kabuğunun DIŞINDA: çizgisi taca girip çentik yapmasın
        cer.append(kure(f"{ad}_ponpon", (0, 0.03, 0.66), 0.09, koyu, sp, malz=mk))
    elif tip == "asci":
        sil("bant", 0.42, 0.43, 0.16, 0.44)
        for i, (x, y) in enumerate([(0, 0), (-0.18, 0.02), (0.18, 0.02), (0, -0.16), (0, 0.18)]):
            cer.append(kure(f"{ad}_puf{i}", (x, y, 0.68), 0.27, renk, sp, (1.0, 1.0, 0.85), malz=m, seg=32))
    elif tip in ("polis", "pilot"):
        # siperli kep: düz geniş tepe, koyu bant, parlak siyah siper, önde altın arma
        sil("tac", 0.47, 0.43, 0.2, 0.52)
        sil("tepe", 0.58, 0.52, 0.03, 0.5)
        sil("bant", 0.42, 0.44, 0.1, 0.44, _toon2((25, 25, 30), 0.6))
        cer.append(kure(f"{ad}_siper", (0, -0.44, 0.33), 0.27, (20, 20, 24), sp, (1.0, 0.62, 0.07),
                        don=(0.25, 0, 0), malz=_toon2((20, 20, 24), 0.75)))
        if tip == "pilot":
            altin = (225, 185, 60)
            cer.append(kure(f"{ad}_orgu", (0, -0.43, 0.43), 0.2, altin, sp, (1.0, 0.12, 0.06), malz=_toon2(altin, 0.7)))
        kure(f"{ad}_arma", (0, -0.45, 0.52), 0.06, (225, 185, 60), sp, (1.0, 0.3, 1.1), malz=_toon2((225, 185, 60), 0.7))
    elif tip == "kask":
        # açık yüzlü kask: kafayı saran kabuk, yüz açık; üstte koyu vizör, yanda şerit
        k_ = _nesne(f"{ad}_kask", _esarp_me(), (0, 0.01, 0.02), sp, None, (R * 1.14, R * 1.12, R * 1.12))
        _boya(k_, m)
        cer.append(k_)
        cer.append(kure(f"{ad}_vizor", (0, -0.4, 0.34), 0.34, (35, 40, 55), sp, (1.0, 0.5, 0.22),
                        don=(0.35, 0, 0), malz=_toon2((35, 40, 55), 0.8)))
        cer.append(kure(f"{ad}_serit", (0, 0.05, 0.56), 0.1, (240, 240, 240), sp, (0.5, 4.6, 0.25), malz=_toon2((240, 240, 240), 0.6)))
    else:
        return None, []
    return sp, cer


# şapkaların kafa uzayındaki tepe yüksekliği (kafa tepesi R=0.5); başın üstündeki simgeler bunun üstüne çıkar
SAPKA_TEPE = {"silindir": 0.98, "hasir": 0.6, "melon": 0.66, "fotr": 0.73, "kasket": 0.57, "baret": 0.64,
              "bere": 0.76, "asci": 0.92, "polis": 0.62, "pilot": 0.62, "kask": 0.62, "kep": 0.52}
UST_IKON_TURLERI = ("unlem", "soru", "karabulut")


YAKIN_MODLAR = ("yakin", "cok_yakin", "yakin_kayik")


def _bulut_kay():
    """Yakın planda başın üstü kadraj dışında: kara bulut (ve çisentisi) şapkanın sol üst köşesine iner."""
    if _MOD[0] in YAKIN_MODLAR:
        return (-0.36, -0.28, -0.46)
    return (0.0, 0.0, 0.0)


def sapka_ust_payi(sapka, R=0.5) -> float:
    """Şapka varsa baş üstü simgelerinin ne kadar yukarı alınacağı (kafa uzayında)."""
    tepe = SAPKA_TEPE.get(sapka) if isinstance(sapka, str) else None
    if not tepe:
        return 0.0
    return max(0.0, tepe * (R / 0.5) + 0.06 - (R + 0.14))


def tarif_bant(renk):
    return (150, 25, 35) if sum(renk) < 200 else (30, 30, 34)


def _bant_cokgen(cx, cz, uz, gen, aci, n=10):
    """Yuvarlak uçlu, döndürülmüş yara bandı şekli (yüzey koordinatlarında x, z)."""
    pts = []
    r = gen / 2
    for uc, a0 in ((uz / 2 - r, -math.pi / 2), (-(uz / 2 - r), math.pi / 2)):
        for i in range(n + 1):
            a = a0 + math.pi * i / n
            pts.append((uc + r * math.cos(a), r * math.sin(a)))
    ca, sa = math.cos(aci), math.sin(aci)
    return [(cx + x * ca - z * sa, cz + x * sa + z * ca) for x, z in pts]


def kostum_yara(ad, kafa, R):
    """Kaza / kavga / düşme sonrası: yanakta çapraz yara bandı, alında çarpı bantlar (çizgi film dili)."""
    ten_bant, ped = (232, 188, 146), (246, 226, 200)
    for i, (cx, cz, uz, gen, aci) in enumerate(((-0.23, -0.1, 0.2, 0.07, math.radians(28)),
                                                 (0.3, 0.2, 0.15, 0.048, math.radians(40)),
                                                 (0.3, 0.2, 0.15, 0.048, math.radians(-40)))):
        o_ = (cx, -math.sqrt(max(1e-6, R * R - cx * cx - cz * cz)), cz)
        g = bos(f"{ad}_yarabant{i}", o_, kafa)
        _yuz_sekil(f"{ad}_yarabant{i}", _bant_cokgen(cx, cz, uz, gen, aci), 0.012 + 0.002 * i, ten_bant, g, R, o_)
        if i == 0:
            _yuz_sekil(f"{ad}_yaraped", _bant_cokgen(cx, cz, uz * 0.34, gen * 0.72, aci, 6), 0.016, ped, g, R, o_)
    kz = (0.13, -0.03)                                       # morarmış göz altı: mor halka, ortası açık
    o_ = (kz[0], -math.sqrt(max(1e-6, R * R - kz[0] ** 2 - kz[1] ** 2)), kz[1])
    g = bos(f"{ad}_morluk", o_, kafa)
    _yuz_sekil(f"{ad}_morluk", _elips(0.085, 0.045, kz[0], kz[1] - 0.005, 24), 0.0085, (120, 92, 165), g, R, o_)


def kostum_gozluk(ad, kafa, R, tip="normal", renk=(30, 26, 26)):
    """Yuvarlak (normal) ya da köşeli gözlük çerçevesi, gözlerin etrafında."""
    GZ, GX = 0.05, 0.125
    rr = 0.092
    w = 0.017 if tip != "gunes" else 0.02
    for s in (-1, 1):
        cx = s * GX
        o_ = (cx, -math.sqrt(R * R - cx * cx - GZ * GZ), GZ)
        g = bos(f"{ad}_gozluk", o_, kafa)
        if tip == "gunes":
            _yuz_sekil(f"{ad}_cam", _elips(rr, rr * 0.82, cx, GZ - 0.005, 32), 0.016, (25, 25, 32), g, R, o_)
        for a0 in (0.0, math.pi):
            if tip == "koseli":
                f_ = lambda u, a0=a0: (cx + rr * 1.05 * max(-1, min(1, 1.6 * math.cos(a0 + math.pi * u))),
                                       GZ + rr * 0.8 * max(-1, min(1, 1.6 * math.sin(a0 + math.pi * u))))
            else:
                f_ = lambda u, a0=a0: (cx + rr * math.cos(a0 + math.pi * u), GZ + rr * 0.92 * math.sin(a0 + math.pi * u))
            c = _egri(f_, -0.04, 1.04, 22)
            _yuz_sekil(f"{ad}_gerceve", _serit(c, [w] * 22), 0.018, renk, g, R, o_)
    k = bos(f"{ad}_kopru", (0, -R, GZ + 0.02), kafa)
    c = _egri(lambda u: (u * (GX - rr), GZ + 0.025 + 0.01 * (1 - u * u)), -1.1, 1.1, 8)
    _yuz_sekil(f"{ad}_kopru", _serit(c, [w * 0.8] * 8), 0.018, renk, k, R, (0, -R, GZ + 0.02))


def kostum_biyik(ad, kafa, R, tip, renk):
    """Düz fırça bıyık ('kalin'), uçları kıvrık bıyık ('burma') ya da ince bıyık."""
    z0 = -0.095
    o_ = (0.0, -math.sqrt(R * R - z0 * z0), z0)
    k = bos(f"{ad}_biyik", o_, kafa)
    if tip == "burma":
        for s in (-1, 1):
            c = _egri(lambda u, s=s: (s * (0.005 + 0.15 * u), z0 - 0.01 * math.sin(math.pi * u * 0.8) + 0.05 * max(0, u - 0.7) ** 1.5 * 4), 0, 1, 18)
            w = [0.045 * (1 - 0.8 * (i / 17)) for i in range(18)]
            _yuz_sekil(f"{ad}_biyik_{s}", _serit(c, w), 0.012, renk, k, R, o_)
    elif tip == "ince":
        c = _egri(lambda u: (u * 0.075, z0 - 0.008 * u * u), -1, 1, 14)
        _yuz_sekil(f"{ad}_biyik", _serit(c, [0.016] * 14), 0.012, renk, k, R, o_)
    else:
        c = _egri(lambda u: (u * 0.1, z0 - 0.022 * u * u), -1, 1, 18)
        w = [0.05 * (0.55 + 0.45 * math.cos(math.pi * (i / 17 - 0.5))) for i in range(18)]
        _yuz_sekil(f"{ad}_biyik", _serit(c, w), 0.012, renk, k, R, o_)


def kostum_sakal(ad, kafa, R, tip, renk):
    """Sakal: 'dolu' = favoriden çeneye kalın sakal (ağız açık kalır), 'keci' = sadece çenede küçük keçi sakal."""
    z0 = -0.3
    o_ = (0.0, -math.sqrt(R * R - z0 * z0), z0)
    k = bos(f"{ad}_sakal", o_, kafa)
    if tip == "keci":
        dis = [(0.11 * math.cos(a), -0.31 + 0.13 * math.sin(a)) for a in
               [math.pi + math.pi * i / 16 for i in range(17)]]                   # alt yarım elips
        ic = [(x * 0.55, -0.285 - 0.01 * (1 - (x / 0.06) ** 2)) for x in [0.06 - 0.12 * i / 8 for i in range(9)]]
        nok = dis + ic
    else:
        n = 28
        dis, ic = [], []
        for i in range(n + 1):                    # dış kenar: kulak hizasından çenenin altına, öbür kulağa
            a = math.pi * 0.97 + (math.pi * 1.06) * i / n
            dis.append((0.47 * math.cos(a), -0.02 + 0.45 * math.sin(a)))
        for i in range(n + 1):                    # iç kenar: ağzın hemen altından geçer (ağız açık kalır)
            a = math.pi * 2.03 - (math.pi * 1.06) * i / n
            ic.append((0.4 * math.cos(a), -0.02 + 0.215 * math.sin(a)))
        nok = dis + ic
    _yuz_sekil(f"{ad}_sakal", nok, 0.022, renk, k, R, o_)


def kostum_kivircik(ad, kafa, R, renk, afro=False, sapkali=False, tohum=0):
    """Kıvırcık/afro saç: kafanın üstü, arkası ve yanlarında yumru öbekleri (yüz açık)."""
    import random
    r_ = random.Random(tohum)
    m = _toon2(tuple(renk), 0.6)
    cer = []
    n = 110 if afro else 80
    rb = R * (1.06 if afro else 0.97)
    for i in range(n):
        z = 1 - 2 * (i + 0.5) / n
        a = math.pi * (3 - math.sqrt(5)) * i
        rr = math.sqrt(max(0.0, 1 - z * z))
        x, y = rr * math.cos(a), rr * math.sin(a)
        if z < -0.3 or (y < -0.3 and z < 0.5) or (y < -0.1 and z < 0.05):     # yüz ve çene açık
            continue
        if sapkali and z > 0.45:
            continue
        p = Vector((x, y, z)) * rb
        b = (0.17 if afro else 0.12) * r_.uniform(0.85, 1.15)
        cer.append(kure(f"{ad}_kivir", tuple(p), b, renk, kafa, malz=m, seg=16))
    return cer


SAPKA_RENK = {"silindir": [28, 28, 32], "melon": [40, 32, 28], "fotr": [95, 80, 60], "kasket": [95, 100, 110],
              "hasir": [226, 196, 120], "baret": [245, 190, 30], "bere": [170, 50, 50], "kep": [40, 90, 110],
              "asci": [246, 246, 242], "polis": [35, 45, 75], "pilot": [30, 36, 60], "kask": [200, 40, 40]}


def kimlik(ad):
    """Nesne adındaki sahne önekini (s3_HASAN -> HASAN) atar: aynı karakter her sahnede aynı giyinsin."""
    import re
    return re.sub(r"^s\d+_", "", str(ad))


def kostum_sec(ad, tarif):
    """Tarifte belirtilmeyen kıyafet ayrıntılarını karakter adına göre sabit (her sahnede aynı) seçer."""
    import random
    import zlib
    t = dict(tarif)
    r = random.Random(zlib.crc32(kimlik(ad).encode("utf-8")))
    kadin = t.get("cinsiyet") == "kadin" or (t.get("cinsiyet") != "erkek" and (
        t.get("sac_tip") in ("uzun", "topuz", "atkuyrugu") or bool(t.get("esarp"))))
    if t.get("cinsiyet") == "kadin" and not t.get("sac_tip") and not t.get("esarp"):
        t["sac_tip"] = ("topuz" if t.get("yas") == "yasli"           # nine: beyaz topuz
                        else r.choice(["uzun", "uzun", "topuz", "atkuyrugu"]))   # kadın olduğu bir bakışta anlaşılsın
    yas = t.get("yas")
    if yas == "cocuk":            # çocuk: şapkasız, bıyıksız, kravatsız; kapüşonlu ya da düz giysi
        t.setdefault("sapka", None)
        t.setdefault("biyik", None)
        t["sakal"] = None
        t.setdefault("boyun", None)
        if t.get("yaka") in (None, "takim", "palto"):
            t["yaka"] = r.choice(["kapusonlu", "duz", "tulum"]) if not kadin else "elbise"
    elif yas == "yasli":          # yaşlı: beyaz/kır saç, çoğu gözlüklü
        t.setdefault("sac", "beyaz")
        if "gozluk" not in t and r.random() < 0.6:
            t["gozluk"] = "normal"
        if "biyik" not in t and not kadin and r.random() < 0.6:
            t["biyik"] = r.choice(["kalin", "burma"])
    if t.get("yaka") == "duz" and yas != "cocuk" and not t.get("onluk") and not t.get("esarp") and r.random() < 0.8:
        t["yaka"] = r.choice(["takim", "yelek", "yelek", "tulum"])     # düz gömlek yerine dönem kıyafeti
    if kadin and t.get("yaka") in (None, "duz", "takim") and not t.get("esarp") and r.random() < 0.45:
        t["yaka"] = "elbise"
    meslek_sapka = {"asci": "asci", "polis": "polis"}
    if t.get("yaka") in meslek_sapka and "sapka" not in t and r.random() < 0.85:
        t["sapka"] = meslek_sapka[t["yaka"]]
    if t.get("yaka") in ("doktor", "asci", "polis", "elbise"):
        t.setdefault("boyun", None)
    if t.get("yaka") == "doktor":
        t.setdefault("sapka", None)
    if "boyun" not in t and not t.get("kravat"):
        if t.get("yaka", "takim") in ("takim", "palto"):
            t["boyun"] = r.choice(["kravat", "kravat", "papyon", None]) if not kadin else r.choice([None, "fular"])
        elif t.get("yaka") == "yelek":
            t["boyun"] = r.choice(["fular", "papyon", "kravat", None])
        if t.get("boyun"):
            t["boyun_renk"] = r.choice([[160, 30, 40], [30, 50, 110], [200, 150, 40], [40, 100, 60], [120, 40, 110]])
    if t.get("sac_tip") == "kel" and "sapka" not in t:     # kel kafa görünsün diye kendiliğinden şapka takılmaz
        t["sapka"] = None
    if "sapka" not in t and not t.get("esarp"):
        secenek = ["kasket", "melon", "silindir", "hasir", "fotr", "bere", None, None]
        if kadin:
            secenek = ["hasir", "bere", None, None, None]
        t["sapka"] = r.choice(secenek)
    if t.get("sapka") and "sapka_renk" not in t:
        t["sapka_renk"] = list(SAPKA_RENK.get(t["sapka"], [60, 60, 70]))
        if t["sapka"] in ("kasket", "bere", "fotr") and r.random() < 0.6:
            t["sapka_renk"] = r.choice([[90, 110, 140], [120, 95, 70], [70, 75, 80], [150, 60, 50], [60, 90, 70]])
    if "gozluk" not in t and r.random() < 0.25:
        t["gozluk"] = r.choice(["normal", "koseli"])
    if "biyik" not in t and not kadin and r.random() < 0.3:
        t["biyik"] = r.choice(["kalin", "burma", "ince"])
    if "sac_tip" not in t and not t.get("esarp") and r.random() < 0.3:
        t["sac_tip"] = r.choice(["kivircik", "afro"])
    return t


def karakter_sinema(ad, tarif, ifade, konum, ebeveyn_sahne, olcek=1.0, don_z=0.0):
    tarif = kostum_sec(ad, tarif)
    kok = bos(ad, konum, ebeveyn_sahne)
    kok.rotation_euler = Euler((0, 0, don_z))
    kok.scale = (olcek, olcek, olcek)
    SIYAH = (22, 22, 26)

    def koyu_ac(r, alt):      # simsiyah giysi karanlık odada kayboluyordu: en koyu kumaş bile biraz seçilsin
        m = max(r)
        return tuple(r) if m >= alt else tuple(int(c + (alt - m)) for c in r)
    govde = koyu_ac(tarif.get("govde", [40, 110, 70]), 80)
    ten = tuple(tarif.get("ten", [236, 232, 222]))
    cer = []
    siyah_m = _toon2(SIYAH, 0.7)
    # bacaklar: kumaş pantolon (çubuk değil) + yuvarlak burunlu ayakkabı; örneklerdeki gibi giyinik
    bacaklar = []
    pant = koyu_ac(tarif.get("pantolon") or ((78, 62, 72) if tarif.get("yaka") == "elbise" else (46, 50, 62)), 62)
    pant_m = _toon2(pant, 0.62)
    ayk = tuple(tarif.get("ayakkabi") or ((70, 44, 30) if sum(pant) > 260 else (30, 28, 30)))
    ayk_m = _toon2(ayk, 0.45)
    for s in (-1, 1):
        kalca = bos(f"{ad}_kalca", (s * 0.1, 0, 0.84), kok)
        bacaklar.append((kalca, s))
        b = silindir(f"{ad}_bacak", (0, 0, -0.38), 0.05, 0.76, pant, kalca, r2=0.062)
        b.material_slots[0].material = pant_m
        cer.append(b)
        pc = silindir(f"{ad}_paca", (0, 0, -0.74), 0.056, 0.05, pant, kalca)
        pc.material_slots[0].material = _toon2(tuple(int(c * 0.8) for c in pant), 0.6)
        cer.append(kure(f"{ad}_ayak", (0, -0.07, -0.79), 0.085, ayk, kalca, (0.95, 1.55, 0.6), malz=ayk_m))
    # gövde: boyunsuz, alta doğru genişleyen yumurta/lobut ceket (kafa doğrudan üstüne oturur)
    if tarif.get("esarp"):          # başörtüsüyle aynı tonda gövde tek parça 'sosis' gibi görünür: ayır
        e_ = tarif["esarp"]
        if sum(abs(a - b) for a, b in zip(govde, e_)) < 200:
            govde = tuple(int(c * 0.62) for c in govde)
    yaka = tarif.get("yaka", "takim")
    if yaka in ("doktor", "asci"):          # beyaz önlük / aşçı ceketi; yazarın rengi içteki formaya
        if yaka == "doktor" and "forma" not in tarif and sum(govde) < 600:
            tarif["forma"] = list(govde)
        govde = tuple(tarif.get("onluk_renk", [244, 244, 240]))
    govde_kumas = govde
    if yaka in ("tulum", "isci", "yelek"):       # gövde gömlek; tulum/yelek önde panel
        govde = tuple(tarif.get("gomlek", {"tulum": [200, 75, 65], "isci": [90, 110, 140]}.get(yaka, [228, 222, 205])))
    gm = _toon2(govde, 0.58)
    g = _nesne(f"{ad}_govde", _govde_me(), (0, 0, 0.7), kok, None, GOVDE_OLC)
    _boya(g, gm)
    cer.append(g)
    if tarif.get("hamile") and tarif.get("cinsiyet") == "kadin":   # hamile: elbisenin altında yuvarlak karın
        km_ = _toon2(tuple(govde_kumas), 0.58)
        cer.append(kure(f"{ad}_karin", (0, -0.13, 1.0), 0.26, tuple(govde_kumas), kok, (0.95, 0.9, 1.0), malz=km_))
    if tarif.get("sirt_cantasi"):          # öğrenci sırt çantası: sırtta yuvarlak köşeli çanta, omuzda iki askı
        cr = tuple(tarif["sirt_cantasi"]) if isinstance(tarif["sirt_cantasi"], list) else (200, 60, 55)
        cer.append(kutu(f"{ad}_canta", (0, 0.27, 1.22), (0.44, 0.2, 0.52), cr, kok, pah=0.08, puruz=0.7))
        kutu(f"{ad}_cantacep", (0, 0.38, 1.1), (0.3, 0.05, 0.22), tuple(int(c * 0.8) for c in cr), kok, pah=0.04)
        for s_ in (-1, 1):
            yay(f"{ad}_aski", [(s_ * 0.16, 0.2, 1.45), (s_ * 0.17, 0.02, 1.58), (s_ * 0.17, -0.22, 1.45),
                               (s_ * 0.16, -0.27, 1.2)], 0.025, tuple(int(c * 0.7) for c in cr), kok)
    if not (tarif.get("esarp") and yaka in ("takim", "duz", "palto")):
        kostum_govde(ad, tarif, govde_kumas, kok)
    if tarif.get("atki") and not tarif.get("esarp"):     # kışın boyuna dolanan atkı, önden bir ucu sarkar
        at = tuple(tarif["atki"])
        if sum(abs(p_ - q_) for p_, q_ in zip(at, govde_kumas)) < 180:      # ceketle aynı renkte kaybolmasın
            at = max([(160, 35, 45), (40, 70, 140), (230, 180, 40), (245, 245, 240)],
                     key=lambda c_: sum(abs(p_ - q_) for p_, q_ in zip(c_, govde_kumas)))
        am = _toon2(at, 0.62)
        cer.append(kure(f"{ad}_atki", (0, 0.0, 1.67), 0.28, at, kok, (1.0, 0.92, 0.4), malz=am, puruz=0.95))
        u = kutu(f"{ad}_atkiuc", (0.1, -0.215, 1.36), (0.12, 0.04, 0.42), at, kok, (math.radians(-6), 0, 0.05), 0.02)
        cer.append(u)
        for i_ in range(3):                       # uçta çizgili desen
            kutu(f"{ad}_atkicizgi", (0.1, -0.238, 1.26 - i_ * 0.06), (0.125, 0.008, 0.02),
                 tuple(255 - c // 3 for c in at), kok, (math.radians(-6), 0, 0.05), 0.0)
    if yaka == "kapusonlu" and not tarif.get("esarp"):   # kapüşonlu: boyunda kıvrık kapüşon, beyaz ipler, kanguru cep
        koyu = tuple(int(c * 0.78) for c in govde)
        km_ = _toon2(koyu, 0.58)
        cer.append(kure(f"{ad}_kapuson", (0, 0.04, 1.63), 1.0, koyu, kok, (0.27, 0.25, 0.1), malz=km_))
        cer.append(kure(f"{ad}_kapuson_arka", (0, 0.17, 1.72), 1.0, koyu, kok, (0.24, 0.1, 0.2), malz=km_))
        ip_m = _toon2((240, 240, 236), 0.7)
        for s in (-1, 1):
            ip = silindir(f"{ad}_ip", (s * 0.065, -0.262, 1.43), 0.011, 0.2, (240, 240, 236), kok)
            ip.material_slots[0].material = ip_m
            kure(f"{ad}_ipucu", (s * 0.065, -0.262, 1.32), 0.017, (240, 240, 236), kok, malz=ip_m)
        # kanguru cep: gövdeye yapışık yamuk panel (oval cep "delik" gibi duruyordu)
        _govde_panel(f"{ad}_cep", [(-0.16, 1.07), (0.16, 1.07), (0.2, 0.9), (-0.2, 0.9)],
                     tuple(min(255, int(c * 1.1 + 6)) for c in govde), kok, 0.012, 0.004)
    if yaka in ("elbise", "doktor"):       # etek / önlük eteği: belden dizlere genişleyen kumaş
        alt_r = 0.43 if yaka == "elbise" else 0.33
        boy_ = 0.6 if yaka == "elbise" else 0.42
        et = silindir(f"{ad}_etek", (0, 0, 1.02 - boy_ / 2), alt_r, boy_, govde, kok, r2=0.29, seg=40)
        et.material_slots[0].material = gm
        cer.append(et)
        if yaka == "elbise":
            ek = silindir(f"{ad}_etekucu", (0, 0, 1.02 - boy_ + 0.025), alt_r + 0.006, 0.05, govde, kok, r2=alt_r - 0.004, seg=40)
            ek.material_slots[0].material = _toon2(_koyu(govde, 0.72), 0.6)
    if tarif.get("onluk"):          # önlük: gövdenin önünde biraz daha açık tonda geniş panel (beyaz şerit gibi durmasın)
        acik_ton = tuple(min(255, int(c * 0.55 + o * 0.45)) for c, o in zip(govde, tarif["onluk"]))
        on_ = _nesne(f"{ad}_onluk", _govde_me(), (0, -0.03, 0.72), kok, None, (0.9, 0.92, 0.66))
        _boya(on_, _toon2(acik_ton, 0.6))
    # kollar: omuzdan dönen eklem; ceket/gömlek renginde kumaş kol (omuzda kalın, bilekte ince), koyu manşet,
    # dolgun el. Çubuk kol örneklerin yanında "çöp adam" gibi duruyordu.
    kollar = []
    kol_r = govde
    kol_m = gm
    mans_m = _toon2(tuple(int(c * 0.72) for c in kol_r), 0.6)
    for s in (-1, 1):
        cer.append(kure(f"{ad}_omuz", (s * 0.27, 0, 1.47), 0.075, kol_r, kok, malz=kol_m))
        pv = bos(f"{ad}_kolk", (s * 0.28, 0, 1.5), kok)
        kollar.append((pv, s))
        # üst kol omuzdan, ön kol dirsekten döner: jestler bükülerek (eller yukarı, çenede, göğüste) daha canlı
        k = silindir(f"{ad}_kol", (0, 0, -0.13), 0.052, 0.26, kol_r, pv, r2=0.062)
        k.material_slots[0].material = kol_m
        cer.append(k)
        dv = bos(f"{ad}_dirsek", (0, 0, -0.26), pv)
        _DIRSEK[pv.name] = dv
        cer.append(kure(f"{ad}_dirsekk", (0, 0, 0), 0.052, kol_r, dv, malz=kol_m))
        k2 = silindir(f"{ad}_onkol", (0, 0, -0.12), 0.043, 0.24, kol_r, dv, r2=0.052)
        k2.material_slots[0].material = kol_m
        cer.append(k2)
        m_ = silindir(f"{ad}_manset", (0, 0, -0.24), 0.05, 0.05, kol_r, dv)
        m_.material_slots[0].material = mans_m
        el = kure(f"{ad}_el", (0, 0, -0.305), 0.062, ten, dv, (1.0, 0.9, 1.05), malz=_toon2(ten, 0.65))
        cer.append(el)
        if s == 1 and tarif.get("baston"):      # yaşlı bastonu: sağ elde, ucu yere değer; el kalkınca o da kalkar
            ag = (92, 62, 40)
            cer.append(silindir(f"{ad}_baston", (0, -0.03, -0.76), 0.018, 0.9, ag, dv, puruz=0.5, seg=12))
            yay(f"{ad}_bastonsap", [(0, -0.03, -0.31), (0, -0.04, -0.24), (0, -0.11, -0.23), (0, -0.15, -0.28)],
                0.02, ag, dv)
            silindir(f"{ad}_bastonuc", (0, -0.03, -1.21), 0.022, 0.03, (30, 30, 30), dv, seg=10)
    # kafa
    kz = 2.0
    R = 0.5
    kafa = bos(f"{ad}_kafa", (0, 0, kz), kok)
    kafa.scale = (0.86, 0.86, 0.86)        # kafa çapı ~ gövde genişliğinin 1.3 katı (örnek oran)
    if tarif.get("yas") == "cocuk":        # çocukta kafa gövdeye göre iri (sevimli oran)
        kafa.scale = (0.98, 0.98, 0.98)
    km = _toon2(ten, 0.66, 0.12, 0.3)
    bas = kure(f"{ad}_bas", (0, 0, 0), R, ten, kafa, (1.0, 1.0, 1.0), seg=64, malz=km)
    cer.append(bas)

    def yuzf(x, z, ileri=0.0):
        r = R + ileri
        return (x, -math.sqrt(max(1e-6, r * r - x * x - z * z)), z)
    kadin = (tarif.get("sac_tip") in ("uzun", "topuz", "atkuyrugu") or bool(tarif.get("esarp")) or yaka == "elbise"
             or tarif.get("cinsiyet") in ("kadin", "k", "female")) and tarif.get("cinsiyet") != "erkek"
    damlalar = []
    gozler, kapali, acik, acik_olc = sinema_yuz(ad, kafa, R, ifade, ten, kadin, damlalar)
    gol = 1.0
    # saç / şapka / eşarp
    renkler = {"siyah": (24, 22, 24), "kahve": (70, 45, 30), "sari": (220, 180, 90), "kizil": (160, 65, 35),
               "beyaz": (225, 225, 228)}
    sac = tarif.get("sac", "siyah")
    sr = renkler.get(sac, tuple(sac) if isinstance(sac, list) else (24, 22, 24))
    if tarif.get("esarp"):
        e = tuple(tarif["esarp"])
        es = _nesne(f"{ad}_esarp", _esarp_me(), (0, 0, -0.02), kafa, None, (R * 1.07, R * 1.05, R * 1.08))
        _boya(es, _toon2(e, 0.58))
        md = es.modifiers.new("kalin", "SOLIDIFY")
        md.thickness = 0.035 / R
        md.offset = 1.0
        cer.append(es)
        # çene altında toplanan kumaş: başörtüsü boyuna iner
        cer.append(kure(f"{ad}_esarp_alt", (0, 0.02, -0.9 * R), 0.7 * R, e, kafa, (1.0, 0.9, 0.5), malz=_toon2(e, 0.58)))
    elif sac != "yok" and tarif.get("sac_tip") in ("kivircik", "afro"):
        cer.extend(kostum_kivircik(ad, kafa, R, sr, tarif.get("sac_tip") == "afro",
                                   tarif.get("sapka") not in (None, "yok"), len(kimlik(ad))))
    elif sac != "yok" and tarif.get("sapka") == "kask":
        pass
    elif sac != "yok" and tarif.get("sapka") not in (None, "yok", "kep"):
        for s in (-1, 1):       # şapka altında: yanlarda ve ensede saç tutamı
            cer.append(kure(f"{ad}_sac", (s * 0.4, 0.1, 0.12), 0.15, sr, kafa, (0.6, 1.1, 0.9), malz=_toon2(sr, 0.6)))
        cer.append(kure(f"{ad}_ense", (0, 0.36, 0.1), 0.2, sr, kafa, (1.6, 0.6, 0.8), malz=_toon2(sr, 0.6)))
    elif sac != "yok" and tarif.get("sac_tip") == "kel":     # tepesi kel: yalnız kulak üstünde ve ensede saç halkası
        kr = (135, 135, 142) if sum(sr) > 600 else sr           # beyaz saç beyaz kafada kaybolmasın: koyu gümüş
        sm_ = _toon2(kr, 0.6)
        for s_ in (-1, 1):                      # kulakların üstünde kabarık tutam (yandan ve önden görünür)
            cer.append(kure(f"{ad}_kelyan", (s_ * 0.49, 0.0, -0.02), 0.2, kr, kafa, (0.6, 1.25, 1.0), malz=sm_))
        cer.append(kure(f"{ad}_kelense", (0, 0.42, -0.04), 0.24, kr, kafa, (1.75, 0.55, 0.85), malz=sm_))
    elif sac != "yok":
        tip = tarif.get("sac_tip", "yan" if sac in ("siyah", "kahve") else "dagik")
        sapkali = tarif.get("sapka") not in (None, "yok")
        sm_ = _toon2(sr, 0.6)
        if tip == "uzun":           # omuzlara inen uzun saç: arkada dökülen kütle + yüzün iki yanında perçem
            cer.append(kure(f"{ad}_uzunsac", (0, 0.2, -0.22), R, sr, kafa, (1.02, 0.62, 1.2), malz=sm_))
            for s_ in (-1, 1):
                cer.append(kure(f"{ad}_percem", (s_ * 0.43, -0.06, -0.2), 0.16, sr, kafa, (0.48, 0.8, 1.9), malz=sm_))
        elif tip == "atkuyrugu":    # at kuyruğu: ensede lastik, arkadan sarkan kalın tutam
            cer.append(kure(f"{ad}_lastik", (0, 0.47, 0.12), 0.07, (200, 60, 90), kafa, malz=_toon2((200, 60, 90), 0.5)))
            cer.append(kure(f"{ad}_kuyruk", (0, 0.58, -0.12), 0.16, sr, kafa, (0.8, 0.75, 1.8), malz=sm_))
            cer.append(kure(f"{ad}_kuyrukuc", (0, 0.6, -0.38), 0.1, sr, kafa, (0.8, 0.8, 1.3), malz=sm_))
        elif tip == "topuz" and not sapkali:      # tepede/ensede topuz
            cer.append(kure(f"{ad}_topuz", (0, 0.16, 0.53), 0.17, sr, kafa, (1.0, 0.95, 0.9), malz=sm_))
        tip = {"uzun": "yan", "topuz": "kisa", "atkuyrugu": "kisa"}.get(tip, tip)
        tip = tip if tip in ("yan", "kisa", "dagik") else "yan"
        if tarif.get("sapka") not in (None, "yok") and tip == "dagik":   # şapka altında diken saç taşmasın
            tip = "kisa"
        sc_ = _nesne(f"{ad}_sac", _sac_me(tip), (0, 0, 0), kafa, None, (R * 1.025, R * 1.025, R * 1.025))
        _boya(sc_, _toon2(sr, 0.6))
        md = sc_.modifiers.new("kalin", "SOLIDIFY")
        md.thickness = 0.03 / R
        md.offset = 1.0
        if sum(sr) > 200:          # açık renk saçta dış çizgi; siyah saçta gerekmez (kenarda diken yapar)
            cer.append(sc_)
    if tarif.get("sapka") == "kep":
        spr = tuple(tarif.get("sapka_renk", [40, 90, 110]))
        sm = _toon2(spr, 0.6)
        cer.append(kure(f"{ad}_kep", (0, 0.03, 0.2), R * 1.04, spr, kafa, (1.0, 1.0, 0.62), malz=sm))
        cer.append(kure(f"{ad}_siper", (0, -0.42, 0.22), 0.28, spr, kafa, (1.0, 0.75, 0.08), malz=sm))
    elif tarif.get("sapka"):
        sp_tip = tarif["sapka"]
        spr = tuple(tarif.get("sapka_renk", SAPKA_RENK.get(sp_tip, [60, 60, 70])))
        _, sc = kostum_sapka(ad, sp_tip, spr, kafa, R, 0.05 * math.sin(len(ad)))
        cer.extend(sc)
    if tarif.get("duvak"):          # gelin duvağı: başın arkasından omuzlara inen tül + önde minik taç
        tul = (250, 250, 252)
        tm_ = _toon2(tul, 0.75)
        cer.append(kure(f"{ad}_duvak", (0, 0.3, -0.15), 1.0, tul, kafa, (0.5, 0.22, 0.78), malz=tm_))
        cer.append(kure(f"{ad}_duvakust", (0, 0.12, 0.38), 1.0, tul, kafa, (0.36, 0.3, 0.14), malz=tm_))
        for i in range(5):
            a_ = (i - 2) * 0.32
            kure(f"{ad}_tac", (math.sin(a_) * 0.33, -math.cos(a_) * 0.33 + 0.12, 0.43), 0.035, (240, 225, 170), kafa,
                 seg=10, isik=0.6)
    if tarif.get("biyik"):
        bt = tarif["biyik"] if isinstance(tarif["biyik"], str) else "kalin"
        kostum_biyik(ad, kafa, R, bt, sr if sum(sr) < 600 else (150, 150, 150))
    if tarif.get("sakal") in ("dolu", "keci"):
        kostum_sakal(ad, kafa, R, tarif["sakal"], sr if sum(sr) < 600 else (165, 165, 165))
    if tarif.get("gozluk"):
        kostum_gozluk(ad, kafa, R, tarif["gozluk"] if isinstance(tarif["gozluk"], str) else "normal")
    if tarif.get("yarali"):
        kostum_yara(ad, kafa, R)
    for ob in cer:
        cerceve(ob, 0.022)
    ek = sapka_ust_payi(tarif.get("sapka"), R)
    for i, (d, yer, tur) in enumerate(damlalar):
        if tur in ("unlem", "soru"):
            # "!" ve "?" başın yanında: tepede olunca yakın çekimde kadrajın üstünden taşıyor, şapkalıda şapkanın
            # arkasında kalıyordu. Biraz önde: yan saçın arkasında da kalmasın
            yer = (0.5 * R / 0.5 if tur == "unlem" else -0.5 * R / 0.5, -0.32 * R / 0.5, 0.2 * R / 0.5)
            d.rotation_euler = (0, math.radians(-14 if tur == "unlem" else 10), 0)
        elif ek > 0 and (tur == "karabulut" or tur.startswith(("kalp", "cise", "z"))):
            yer = (yer[0], yer[1], yer[2] + ek)      # şapkalıda bulut/kalp/Z şapkanın üstüne
        else:
            continue
        d.location = yer
        damlalar[i] = (d, yer, tur)
    return {"kok": kok, "kafa": kafa, "gozler": gozler, "kapali": kapali, "acik": acik, "goz_olcek": gol,
            "kafa_z": kz, "acik_olcek": acik_olc, "kollar": kollar, "bacaklar": bacaklar, "sakin": True,
            "damlalar": damlalar, "sapka_ek": ek,
            "ust": max(R + 0.06, (SAPKA_TEPE.get(tarif.get("sapka")) or 0) * R / 0.5) if isinstance(
                tarif.get("sapka"), str) else R + 0.06}


# ----------------------------------------------------------------------------------------------- mekânlar
def _zemin(O, renk, boyut=(40, 40), puruz=0.8, doku=0.25):
    return kutu("zemin", O + Vector((0, 6, -0.05)), (boyut[0], boyut[1], 0.1), renk, puruz=puruz, pah=0, doku=doku)


def _dokuntu(O, alan=(-7, 7, -1.5, 3.5), adet=70, tohum=3, cimen=True):
    """Yerde taş, çakıl, çimen öbekleri: sahneyi 'yaşanmış' gösterir."""
    import random
    r = random.Random(tohum)
    for _ in range(adet):
        x, y = r.uniform(alan[0], alan[1]), r.uniform(alan[2], alan[3])
        if abs(x) < 1.6 and -0.6 < y < 0.6:      # karakterlerin ayak dibi boş kalsın
            continue
        if cimen and r.random() < 0.45:
            for k in range(3):
                kure("cimen", O + Vector((x + r.uniform(-0.08, 0.08), y + r.uniform(-0.08, 0.08), 0.06)),
                     r.uniform(0.04, 0.07), (90, 150, 60), olcek=(0.5, 0.5, 2.2), seg=8, puruz=0.9,
                     don=(r.uniform(-0.4, 0.4), r.uniform(-0.4, 0.4), 0))
        else:
            g = r.randint(115, 175)
            kure("tas", O + Vector((x, y, 0.02)), r.uniform(0.04, 0.13), (g, g - 5, g - 15),
                 olcek=(1.0, r.uniform(0.7, 1.2), 0.55), seg=8, puruz=0.9, don=(0, 0, r.uniform(0, 3)))


def _gelincikler(O, alan, adet=40, tohum=4):
    import random
    r = random.Random(tohum)
    for _ in range(adet):
        x, y = r.uniform(alan[0], alan[1]), r.uniform(alan[2], alan[3])
        if abs(x) < 1.6 and -0.6 < y < 0.6:
            continue
        h = r.uniform(0.25, 0.55)
        silindir("sap", O + Vector((x, y, h / 2)), 0.012, h, (70, 120, 50), seg=6)
        kure("gelincik", O + Vector((x, y, h)), r.uniform(0.07, 0.1), (215, 35, 30), olcek=(1, 1, 0.45), seg=10,
             puruz=0.6)
        kure("gobek", O + Vector((x, y, h + 0.03)), 0.025, (25, 20, 20), seg=8)


def _bayrak(O, x, y, z, renkler=((200, 30, 40), (245, 245, 245), (200, 30, 40))):
    silindir("bdirek", O + Vector((x, y, z / 2)), 0.04, z, (90, 70, 50))
    for i, c in enumerate(renkler):
        ob = kutu("bez", O + Vector((x + 0.65, y, z - 0.15 - i * 0.22)), (1.2, 0.02, 0.22), c, pah=0,
                  don=(0, 0, math.radians(8 * math.sin(i))), doku=0.15)
        if ob is not None:
            _CANLI["bez"].append((ob, math.radians(8 * math.sin(i))))


def _bulutlar(O):
    for i, (x, z, r) in enumerate(((-9, 15, 2.2), (-2, 17, 1.6), (6, 14.5, 2.5), (13, 16.5, 1.8), (-15, 13, 1.9))):
        for dx, dz, k in ((0, 0, 1.0), (r * 0.8, -0.2, 0.75), (-r * 0.8, -0.25, 0.7), (r * 0.3, r * 0.4, 0.8)):
            ob = kure("bulut", O + Vector((x + dx, 30, z + dz)), r * k, (255, 255, 255), olcek=(1.2, 0.6, 0.8), seg=16,
                      puruz=1.0, isik=0.35)
            if ob is not None:
                _CANLI["bulut"].append(ob)


def _cop(O, x, y):
    silindir("cop", O + Vector((x, y, 0.45)), 0.3, 0.9, (60, 120, 80), r2=0.26, puruz=0.5)
    silindir("copkapak", O + Vector((x, y, 0.93)), 0.32, 0.08, (45, 95, 60))


def _yangin_muslugu(O, x, y):
    silindir("musluk", O + Vector((x, y, 0.35)), 0.12, 0.7, (210, 40, 35), puruz=0.35)
    kure("musluktepe", O + Vector((x, y, 0.72)), 0.13, (210, 40, 35), puruz=0.35)
    silindir("muslukyan", O + Vector((x, y, 0.45)), 0.05, 0.4, (190, 190, 190), don=(0, math.radians(90), 0), metal=0.6)


def _tabela(O, x, y, renk):
    silindir("tdirek", O + Vector((x, y, 1.2)), 0.035, 2.4, (120, 125, 130), metal=0.6)
    kutu("tabela", O + Vector((x, y - 0.04, 2.25)), (0.55, 0.04, 0.55), renk, pah=0.04, puruz=0.4)
    kutu("tabelaic", O + Vector((x, y - 0.07, 2.25)), (0.3, 0.02, 0.08), (250, 250, 250), pah=0)


def _kitaplik(O, x, y, gen=1.6, yuk=2.2):
    kutu("kitaplik", O + Vector((x, y, yuk / 2)), (gen, 0.4, yuk), (120, 80, 50), pah=0.03, doku=0.15)
    renkler = [(190, 60, 50), (50, 100, 170), (230, 190, 70), (70, 140, 90), (230, 230, 220), (120, 70, 130)]
    for r in range(4):
        z = 0.25 + r * yuk / 4.3
        kutu("raf", O + Vector((x, y - 0.02, z - 0.04)), (gen - 0.1, 0.36, 0.04), (95, 60, 38), pah=0)
        xx = x - gen / 2 + 0.12
        k = 0
        while xx < x + gen / 2 - 0.15:
            gn = 0.07 + (k * 37 % 5) * 0.012
            yk = 0.3 + (k * 53 % 4) * 0.04
            kutu("kitap", O + Vector((xx + gn / 2, y - 0.08, z + yk / 2)), (gn, 0.26, yk), renkler[(k + r * 2) % 6], pah=0.005)
            xx += gn + 0.01
            k += 1


def _cerceve_resim(O, x, z, gen, yuk, renk):
    kutu("rcer", O + Vector((x, 2.87, z)), (gen, 0.05, yuk), (60, 40, 28), pah=0.015)
    kutu("rimg", O + Vector((x, 2.84, z)), (gen * 0.84, 0.02, yuk * 0.84), renk, pah=0, doku=0.4, )


def _parke(O, gen=14, renk=(0, 0, 0)):
    koyu = tuple(int(c * 0.86) for c in renk)
    for i in range(int(gen / 0.6) + 8):
        kutu("parke", O + Vector((-gen / 2 - 2 + i * 0.6, 0.5, 0.002)), (0.01, 7, 0.004), koyu, pah=0, puruz=1.0)


def _agac(O, x, y, olcek=1.0):
    silindir("govde", O + Vector((x, y, 0.8 * olcek)), 0.12 * olcek, 1.6 * olcek, (110, 75, 45))
    for dx, dz, r in ((0, 2.0, 0.9), (-0.5, 1.6, 0.65), (0.55, 1.7, 0.7), (0.1, 2.5, 0.6)):
        kure("yaprak", O + Vector((x + dx * olcek, y, dz * olcek)), r * olcek, (70, 150, 70), seg=16, puruz=0.9)


_AGAC_TIP = {}


def _agac_tipi(ad):
    """Ağaç örneğini bir kez kur (sahneye bağlı olmayan koleksiyon); kopyaları _orman koyar."""
    if ad in _AGAC_TIP:
        return _AGAC_TIP[ad]
    onceki = set(bpy.data.objects)
    S = Vector((0, 0, 0))
    if ad.startswith("cam"):            # çam: gövde + üst üste koniler (koyu yeşil, tonlar farklı)
        ton = {"cam": (38, 78, 52), "cam2": (30, 66, 46), "cam3": (52, 92, 58)}[ad]
        silindir("cgovde", S + Vector((0, 0, 1.2)), 0.16, 2.4, (85, 60, 42))
        for i, (z, r) in enumerate(((1.6, 1.9), (2.8, 1.55), (3.9, 1.2), (4.9, 0.85), (5.7, 0.5))):
            renk = tuple(int(c * (0.9 + 0.06 * (i % 2))) for c in ton)
            silindir("cyaprak", S + Vector((0, 0, z)), r, 1.7, renk, r2=0.02, seg=10, puruz=0.95)
    elif ad == "kayin":                 # huş: ince beyaz gövde, dağınık yaprak öbekleri
        silindir("kgovde", S + Vector((0, 0, 2.4)), 0.11, 4.8, (225, 222, 210))
        for i in range(6):
            silindir("kleke", S + Vector((0, 0, 0.6 + i * 0.7)), 0.113, 0.06, (40, 38, 36))
        for dx, dy, dz, r in ((0, 0, 4.6, 1.0), (-0.7, 0.2, 3.9, 0.75), (0.75, -0.2, 4.1, 0.8), (0.2, 0.5, 5.3, 0.7),
                              (-0.3, -0.5, 4.9, 0.65)):
            kure("kyaprak", S + Vector((dx, dy, dz)), r, (72, 128, 58), seg=10, puruz=0.95)
    else:                               # meşe: kalın gövde, iri tepe
        silindir("mgovde", S + Vector((0, 0, 1.3)), 0.28, 2.6, (95, 68, 45))
        for dx, dy, dz, r in ((0, 0, 3.4, 1.6), (-1.1, 0.3, 2.9, 1.1), (1.2, -0.2, 3.0, 1.2), (0.3, 0.6, 4.3, 1.1),
                              (-0.4, -0.6, 4.0, 1.0)):
            kure("myaprak", S + Vector((dx, dy, dz)), r, (58, 112, 50), seg=12, puruz=0.95)
    yeni = [o for o in bpy.data.objects if o not in onceki]
    coll = bpy.data.collections.new(f"_agac_{ad}")
    for o in yeni:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
    _AGAC_TIP[ad] = coll
    return coll


def _agac_koy(konum, ad, olcek, don):
    ob = bpy.data.objects.new(f"agac_{ad}", None)
    ob.instance_type = "COLLECTION"
    ob.instance_collection = _agac_tipi(ad)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = konum
    ob.scale = (olcek, olcek, olcek * 1.1)
    ob.rotation_euler = Euler((0, 0, don))
    return ob


def _orman(O, alan=(-22, 22, 4, 34), adet=70, tohum=5, tipler=("cam", "cam2", "cam3", "kayin", "mese"), bos_alan=4.5):
    """Sık orman: arkada ve yanlarda rastgele ağaçlar; oyuncuların durduğu yer (|x| < bos_alan, y < 3.5) boş kalır."""
    import random
    r = random.Random(tohum)
    for _ in range(adet):
        x, y = r.uniform(alan[0], alan[1]), r.uniform(alan[2], alan[3])
        if abs(x) < bos_alan and y < 3.5:
            continue
        _agac_koy(O + Vector((x, y, 0)), r.choice(tipler), r.uniform(0.75, 1.35), r.uniform(0, 6.28))


def m_orman(O):
    """Orman: sık çam / huş / meşe, toprak patika, çalılar, taşlar."""
    _zemin(O, (82, 128, 62), doku=0.45)
    _dokuntu(O, (-9, 9, -3, 8), 160, 11, cimen=True)
    kutu("patika", O + Vector((0.4, 4, 0.01)), (2.4, 34, 0.02), (150, 120, 85), pah=0, doku=0.4)
    _orman(O, (-24, 24, 3, 38), 95, 13)
    _orman(O, (-16, -6, -8, 4), 14, 17, bos_alan=0)      # sol yan (kamera kadrajının kenarı)
    _orman(O, (6, 16, -8, 4), 14, 19, bos_alan=0)        # sağ yan
    _bulutlar(O)
    _kamp_atesi(O, 0.0, 1.7)


def _kamp_atesi(O, x, y):
    """Kamp yeri: taş halka içinde çapraz odunlar ve titreyen alevler (sıcak ışık), yanında kütük oturaklar, çadır.
    Gece ormanda yüzler ateşin turuncu ışığıyla aydınlanır; alevler hayat_oynat ile titrer."""
    import random
    r = random.Random(77)
    P = O + Vector((x, y, 0))
    for i in range(11):                                          # taş halka
        a_ = i / 11 * math.tau
        kure("kamptasi", P + Vector((math.cos(a_) * 0.48, math.sin(a_) * 0.36, 0.06)), 0.11,
             r.choice(((120, 118, 112), (98, 96, 92), (140, 136, 128))), olcek=(1, 0.8, 0.6), seg=10, puruz=0.95)
    for a_ in (0.4, -0.5, 1.6, 2.6):                             # çapraz odunlar (kömürleşmiş uçlar)
        silindir("odun", P + Vector((0, 0, 0.1)), 0.05, 0.7, (92, 62, 40), don=(math.radians(78), 0, a_), puruz=0.9)
    kure("kor", P + Vector((0, 0, 0.05)), 0.26, (255, 110, 30), olcek=(1, 0.8, 0.25), seg=12, isik=6.0)
    alevler = []
    for i, (dx, dy, h_, rr, renk, gu) in enumerate(((0, 0, 0.62, 0.17, (255, 150, 40), 9.0),
                                                     (0.1, 0.05, 0.42, 0.12, (255, 205, 80), 11.0),
                                                     (-0.11, -0.03, 0.46, 0.12, (255, 120, 30), 8.0),
                                                     (0.02, -0.02, 0.3, 0.09, (255, 240, 170), 14.0))):
        ob = silindir("alev", P + Vector((dx, dy, 0.1 + h_ / 2)), rr, h_, renk, r2=0.005, seg=12, isik=gu)
        alevler.append((ob, ob.scale.copy(), ob.location.copy(), i * 1.37))
    nk = bpy.data.lights.new("atesisik", "POINT")
    nk.energy = 380
    nk.color = (1.0, 0.55, 0.22)
    nk.shadow_soft_size = 0.4
    isik_ob = bpy.data.objects.new("atesisik", nk)
    bpy.context.scene.collection.objects.link(isik_ob)
    isik_ob.location = P + Vector((0, -0.2, 0.55))
    dolgu = bpy.data.lights.new("atesdolgu", "POINT")             # ateşin yüzlere vuran turuncu ışığı (önden, yumuşak)
    dolgu.energy = 300
    dolgu.color = (1.0, 0.6, 0.3)
    dolgu.shadow_soft_size = 1.5
    d_ob = bpy.data.objects.new("atesdolgu", dolgu)
    bpy.context.scene.collection.objects.link(d_ob)
    d_ob.location = O + Vector((x, y - 2.4, 1.7))
    _CANLI["alev"].append({"alev": alevler, "isik": [(nk, nk.energy), (dolgu, dolgu.energy)]})
    for kx, ky, aci in ((-2.1, 0.2, 0.35), (2.2, 0.5, -0.4)):    # kütük oturaklar
        silindir("kutuk", O + Vector((kx, y + ky, 0.2)), 0.2, 1.3, (110, 78, 50), don=(0, math.radians(90), aci),
                 puruz=0.95, doku=0.3)
    c = O + Vector((3.4, y + 4.2, 0))                            # üçgen çadır
    for s_ in (-1, 1):
        kutu("cadir", c + Vector((s_ * 0.55, 0, 0.62)), (1.3, 1.9, 0.05), (214, 120, 48), pah=0.01,
             don=(0, s_ * math.radians(-48), 0.25), puruz=0.8)
    kutu("cadirkapi", c + Vector((0.05, -0.98, 0.45)), (0.5, 0.02, 0.85), (60, 40, 30), don=(0, 0, 0.25))


def _bina(O, x, y, gen, yuk, renk, kat_y=1.4, cati=True):
    kutu("bina", O + Vector((x, y + 2, yuk / 2)), (gen, 4, yuk), renk, pah=0.05, puruz=0.85)
    koyu = tuple(int(c * 0.7) for c in renk)
    kutu("korniş", O + Vector((x, y - 0.02, yuk - 0.12)), (gen + 0.2, 0.25, 0.24), koyu, pah=0.03)
    pencere = (150, 200, 230)
    n = max(1, int(gen / 1.3))
    for kat in range(1, int(yuk / kat_y)):
        z = kat * kat_y + 0.55
        if z > yuk - 0.6:
            break
        for i in range(n):
            px = x - gen / 2 + (i + 0.5) * gen / n
            kutu("pc", O + Vector((px, y - 0.03, z)), (0.62, 0.08, 0.85), (245, 240, 230), pah=0.02)
            kutu("pcam", O + Vector((px, y - 0.07, z)), (0.5, 0.04, 0.72), pencere, pah=0.0, puruz=0.1, metal=0.2)
    # zemin kat: kapı + tente
    kutu("kapi", O + Vector((x - gen * 0.2, y - 0.04, 1.05)), (0.9, 0.1, 2.1), (110, 70, 45), pah=0.03)
    kutu("vitrin", O + Vector((x + gen * 0.18, y - 0.05, 1.2)), (min(1.8, gen * 0.4), 0.06, 1.3), pencere, pah=0.0, puruz=0.1)
    tente = [(220, 60, 60), (60, 120, 200), (240, 170, 40), (60, 160, 110)][int(abs(x * 7 + y)) % 4]
    t_ = kutu("tente", O + Vector((x + gen * 0.18, y - 0.45, 2.15)), (min(2.1, gen * 0.45), 0.9, 0.08), tente,
              don=(math.radians(-18), 0, 0), pah=0.02)
    if SINEMA[0] and t_ is not None:      # çizgili tente + saçak (eski dönem dükkân önü)
        _boya(t_, desen_mat("serit", tente, (245, 240, 228), 0.22))
        for k in range(int(min(2.1, gen * 0.45) / 0.18)):
            kure("tentesacak", O + Vector((x + gen * 0.18 - min(2.1, gen * 0.45) / 2 + 0.09 + k * 0.18, y - 0.9, 2.0)),
                 0.075, tente, olcek=(1, 0.4, 1.3), seg=10)


def _araba(O, x, y, renk, don=0.0):
    k = bos("araba", O + Vector((x, y, 0)))
    k.rotation_euler = Euler((0, 0, don))
    kutu("kasa", (0, 0, 0.55), (2.0, 4.0, 0.6), renk, k, pah=0.15, puruz=0.3, metal=0.2)
    kutu("kabin", (0, 0.2, 1.05), (1.7, 2.1, 0.55), renk, k, pah=0.18, puruz=0.3, metal=0.2)
    kutu("cam", (0, 0.2, 1.06), (1.72, 1.9, 0.42), (40, 55, 70), k, pah=0.12, puruz=0.05)
    for sx in (-1, 1):
        for sy in (-1.25, 1.3):
            silindir("teker", (sx * 0.95, sy, 0.35), 0.35, 0.25, (25, 25, 28), k, (0, math.radians(90), 0))


def _lamba(O, x, y):
    silindir("direk", O + Vector((x, y, 1.9)), 0.05, 3.8, (50, 55, 60), metal=0.6, puruz=0.4)
    kure("lamba", O + Vector((x, y, 3.85)), 0.16, (255, 235, 180), isik=4.0)


def m_sokak(O, agac=True):
    _zemin(O, (120, 120, 125))
    kutu("kaldirim", O + Vector((0, 2.2, 0.06)), (40, 6, 0.14), (200, 192, 178), pah=0.02, puruz=0.9, doku=0.2)
    for i in range(-20, 21):
        kutu("kderz", O + Vector((i * 1.0, 2.2, 0.135)), (0.02, 6, 0.01), (150, 145, 135), pah=0)
    kutu("bordur", O + Vector((0, -0.8, 0.08)), (40, 0.25, 0.18), (170, 170, 170), pah=0.03)
    kutu("yol", O + Vector((0, -6, 0.0)), (40, 10, 0.04), (65, 65, 70), pah=0, doku=0.3)
    _bulutlar(O)
    for i, (x, h_) in enumerate(((-18, 16), (-10, 20), (-3, 14), (5, 22), (12, 17), (19, 19))):
        kutu("uzak", O + Vector((x, 24, h_ / 2)), (6, 4, h_), (175 + i * 8, 190, 205), pah=0, puruz=1.0)
    _cop(O, -6.2, 1.2)
    _dokuntu(O, (-8, 8, -0.6, 4.8), 60, 5, cimen=True)
    _yangin_muslugu(O, 3.9, 0.0)
    _tabela(O, -4.6, -0.5, (40, 90, 180))  # kenarda: yakın çekimde yüzü kapatmasın
    _bitki(O, 6.4, 2.6, 1.1)
    if agac:
        _bitki(O, -3.2, 2.7, 0.9)
    for i in range(-8, 9):
        kutu("serit", O + Vector((i * 3.0, -6, 0.03)), (1.4, 0.18, 0.02), (240, 240, 235), pah=0)
    renkler = [(230, 170, 120), (180, 210, 230), (240, 220, 150), (210, 140, 130), (170, 200, 160), (235, 200, 190)]
    x = -14.0
    i = 0
    while x < 14:
        gen = [3.6, 4.2, 3.2, 4.8][i % 4]
        _bina(O, x + gen / 2, 5.2, gen, [6.5, 8.5, 5.5, 10.0, 7.5][i % 5], renkler[i % len(renkler)])
        x += gen
        i += 1
    for xx in ((-4.5, 4.8) if agac else ()):
        _agac(O, xx, 3.4, 1.0)
    for xx in (-7.5, 1.8, 9):
        _lamba(O, xx, 0.6)
    ay = -10.0 if SINEMA[0] else 0.0       # sinema kamerası yola kadar geriler: arabalar mercekle çakışmasın
    _araba(O, -2.6, -4.5 + ay, (200, 60, 50), math.radians(90))
    _araba(O, 6.5, -7.5 + ay, (60, 110, 190), math.radians(90))
    if agac:
        kutu("bank", O + Vector((2.8, 1.8, 0.45)), (1.6, 0.5, 0.1), (140, 95, 60), pah=0.03)


def desen_mat(tur, renk1, renk2, boy=0.5, puruz=0.8):
    """Desenli yüzey: 'dama' (satranç zemin), 'serit' (dikey çizgili duvar kâğıdı), 'hali' (baklava halı)."""
    anahtar = ("desen", tur, tuple(renk1), tuple(renk2), boy, puruz)
    if anahtar in _MAT:
        return _MAT[anahtar]
    m = bpy.data.materials.new("desen")
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes.get("Principled BSDF")
    p.inputs["Roughness"].default_value = puruz
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ayr = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], ayr.inputs[0])

    def islem(op, a, b=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    def kare(eksen):       # floor(x / boy) mod 2
        return islem("FLOORED_MODULO", islem("FLOOR", islem("DIVIDE", ayr.outputs[eksen], boy)), 2.0)
    if tur == "dama":
        fac = islem("FLOORED_MODULO", islem("ADD", kare("X"), kare("Y")), 2.0)
    elif tur == "hali":     # 45° döndürülmüş dama: baklava
        u = islem("ADD", ayr.outputs["X"], ayr.outputs["Y"])
        v = islem("SUBTRACT", ayr.outputs["X"], ayr.outputs["Y"])
        ku = islem("FLOORED_MODULO", islem("FLOOR", islem("DIVIDE", u, boy)), 2.0)
        kv = islem("FLOORED_MODULO", islem("FLOOR", islem("DIVIDE", v, boy)), 2.0)
        fac = islem("FLOORED_MODULO", islem("ADD", ku, kv), 2.0)
    else:                   # serit: x boyunca, şerit genişliği boy, ince ayraç çizgisiyle
        fr = islem("FRACT", islem("DIVIDE", ayr.outputs["X"], boy))
        fac = islem("GREATER_THAN", fr, 0.5)
    mx = nt.nodes.new("ShaderNodeMix")
    mx.data_type = "RGBA"
    renkli = [i for i in mx.inputs if i.type == "RGBA"]
    renkli[0].default_value = _lin(renk1)
    renkli[1].default_value = _lin(renk2)
    nt.links.new(fac, mx.inputs[0])
    nt.links.new([o for o in mx.outputs if o.type == "RGBA"][0], p.inputs["Base Color"])
    _MAT[anahtar] = m
    return m


def _oda(O, duvar, zemin, yuk=6.5, gen=14, tema=None):
    """tema (yalnız sinema görünümünde): {"zemin": (tür, r1, r2, boy), "duvar": (tür, r1, r2, boy),
    "lambri": (renk, yükseklik), "pervaz": renk}."""
    tema = tema if SINEMA[0] else None
    tema = tema or {}
    z_ = _zemin(O, zemin, (gen + 6, 40), 0.88, 0.22)       # mat zemin: ışığı yansıtıp beyaz görünmesin
    if tema.get("zemin") and z_ is not None:
        _boya(z_, desen_mat(*tema["zemin"]))
    d_ = kutu("duvar", O + Vector((0, 3.0, yuk / 2)), (gen, 0.2, yuk), duvar, pah=0, puruz=0.9, doku=0.08)
    if tema.get("duvar") and d_ is not None:
        _boya(d_, desen_mat(*tema["duvar"]))
    if not tema.get("zemin"):
        _parke(O, gen, zemin)
    if tema.get("lambri"):        # duvarın altında ahşap lambri + üstünde parlak pervaz
        lr, lh = tema["lambri"]
        kutu("lambri", O + Vector((0, 2.885, lh / 2)), (gen, 0.03, lh), lr, pah=0, puruz=0.6, doku=0.12)
        for i in range(int(gen / 0.9)):
            kutu("lambripanel", O + Vector((-gen / 2 + 0.45 + i * 0.9, 2.865, lh * 0.5)), (0.7, 0.012, lh * 0.62),
                 tuple(int(c * 0.82) for c in lr), pah=0)
        kutu("pervaz", O + Vector((0, 2.86, lh + 0.03)), (gen, 0.06, 0.07), tema.get("pervaz", (205, 160, 60)),
             pah=0.01, puruz=0.35, metal=0.4)
    kutu("supurgelik", O + Vector((0, 2.88, 0.08)), (gen, 0.06, 0.16), tuple(int(c * 0.6) for c in duvar), pah=0.01)
    for s in (-1, 1):
        kutu("yan", O + Vector((s * gen / 2, -5, yuk / 2)), (0.2, 16, yuk), tuple(int(c * 0.92) for c in duvar), pah=0)
    # tavan: uzaktan çekimde odanın üstü boş (gökyüzü) görünmesin
    t = kutu("tavan", O + Vector((0, -5, yuk + 0.1)), (gen + 0.4, 16.4, 0.2), tuple(int(c * 0.8) for c in duvar), pah=0)
    if t is not None:
        t.visible_shadow = False      # güneş ışığını kesmesin


def _pencere(O, x, z, gen, yuk, manzara="sehir"):
    kutu("pcer", O + Vector((x, 2.9, z)), (gen + 0.2, 0.12, yuk + 0.2), (245, 245, 240), pah=0.03)
    kutu("pcam", O + Vector((x, 2.85, z)), (gen, 0.06, yuk), (175, 215, 245), pah=0, isik=0.8, puruz=0.1)
    kutu("porta", O + Vector((x, 2.82, z)), (0.06, 0.05, yuk), (245, 245, 240), pah=0)
    if manzara == "sehir":
        for i in range(6):
            bx = x - gen / 2 + (i + 0.5) * gen / 6
            kutu("uzakbina", O + Vector((bx, 6 + i % 3, z - yuk / 2 + 0.5 + (i * 37 % 5) * 0.35)),
                 (gen / 6 * 0.9, 1, 1.0 + (i * 37 % 5) * 0.7), (120 + i * 12, 150 + i * 8, 185), pah=0, isik=0.3)


def _masa(O, x, y, gen=2.2, renk=(150, 105, 70)):
    kutu("masa", O + Vector((x, y, 0.75)), (gen, 0.9, 0.07), renk, pah=0.02)
    for sx in (-1, 1):
        for sy in (-1, 1):
            kutu("ayak", O + Vector((x + sx * (gen / 2 - 0.1), y + sy * 0.35, 0.37)), (0.06, 0.06, 0.74), (60, 60, 65), pah=0.01)


def _bitki(O, x, y, olcek=1.0):
    silindir("saksi", O + Vector((x, y, 0.25 * olcek)), 0.22 * olcek, 0.5 * olcek, (200, 110, 70), r2=0.17 * olcek)
    for i in range(6):
        a = i * 1.05
        kure("yaprak", O + Vector((x + math.cos(a) * 0.18 * olcek, y + math.sin(a) * 0.12, (0.75 + (i % 3) * 0.15) * olcek)),
             0.2 * olcek, (70, 150, 80), (0.6, 0.6, 1.4), don=(math.cos(a) * 0.5, math.sin(a) * 0.5, 0), seg=12)


def _s_raf(O, x, z, gen, r):
    """Duvar rafı + üstünde kitap, kavanoz, küçük saksı, kutu (örneklerdeki dolu, yaşanmış duvarlar)."""
    kutu("duvarraf", O + Vector((x, 2.78, z)), (gen, 0.3, 0.05), (115, 80, 55), pah=0.01)
    renkler = [(190, 60, 50), (50, 100, 170), (230, 190, 70), (70, 140, 90), (235, 230, 215), (120, 70, 130),
               (220, 120, 60)]
    px = x - gen / 2 + 0.08
    while px < x + gen / 2 - 0.1:
        t = r.random()
        if t < 0.55:                      # kitap öbeği
            for _ in range(r.randint(2, 5)):
                h = r.uniform(0.18, 0.3)
                kutu("rkitap", O + Vector((px, 2.76, z + 0.025 + h / 2)), (0.045, 0.2, h), r.choice(renkler), pah=0.004)
                px += 0.05
        elif t < 0.75:                    # kavanoz / fincan
            silindir("kavanoz", O + Vector((px + 0.06, 2.76, z + 0.1)), 0.06, 0.18, r.choice(renkler), puruz=0.25)
            px += 0.14
        elif t < 0.88:                    # küçük saksı
            silindir("ksaksi", O + Vector((px + 0.07, 2.76, z + 0.08)), 0.07, 0.14, (200, 110, 70), r2=0.055)
            for k in range(3):
                kure("kyaprak", O + Vector((px + 0.07 + 0.05 * (k - 1), 2.74, z + 0.2 + 0.03 * (k % 2))), 0.06,
                     (80, 150, 70), olcek=(0.8, 0.8, 1.1), seg=10)
            px += 0.16
        else:                             # kutu
            kutu("rkutu", O + Vector((px + 0.08, 2.76, z + 0.09)), (0.16, 0.2, 0.14), r.choice(renkler), pah=0.01)
            px += 0.18
        px += r.uniform(0.02, 0.1)


def _duvar_saati(O, x, z):
    silindir("saat", O + Vector((x, 2.86, z)), 0.3, 0.05, (250, 250, 248), don=(math.radians(90), 0, 0))
    silindir("saatcer", O + Vector((x, 2.875, z)), 0.34, 0.04, (40, 40, 45), don=(math.radians(90), 0, 0))
    kutu("akrep", O + Vector((x + 0.05, 2.82, z + 0.04)), (0.14, 0.01, 0.025), (30, 30, 30), pah=0,
         don=(0, math.radians(-30), 0))
    kutu("yelkovan", O + Vector((x, 2.82, z + 0.1)), (0.02, 0.01, 0.22), (30, 30, 30), pah=0)


def _aplik(O, x, z, renk=(255, 205, 140)):
    kutu("aplikkol", O + Vector((x, 2.8, z)), (0.06, 0.2, 0.06), (40, 35, 30), pah=0.01)
    silindir("aplik", O + Vector((x, 2.68, z + 0.08)), 0.14, 0.2, renk, r2=0.09, isik=3.0)


def _s_afis(O, x, z, gen, yuk, r):
    zemin = r.choice([(235, 225, 200), (200, 70, 60), (60, 110, 160), (240, 190, 70)])
    kutu("afis", O + Vector((x, 2.87, z)), (gen, 0.02, yuk), zemin, pah=0, doku=0.3)
    yazi = tuple(255 - c // 2 for c in zemin) if sum(zemin) < 400 else (60, 50, 45)
    for i in range(3):
        kutu("afisyazi", O + Vector((x, 2.855, z + yuk * (0.25 - 0.18 * i))), (gen * (0.7 - 0.15 * i), 0.01, yuk * 0.07),
             yazi, pah=0)


def _sandalye(O, x, y, don, renk=(60, 60, 65)):
    k = bos("sandalye", O + Vector((x, y, 0)))
    k.rotation_euler = Euler((0, 0, don))
    kutu("oturak", (0, 0, 0.47), (0.45, 0.45, 0.06), renk, k, pah=0.02)
    kutu("sirt", (0, 0.2, 0.8), (0.45, 0.05, 0.6), renk, k, pah=0.02)
    for sx in (-1, 1):
        for sy in (-1, 1):
            silindir("sayak", (sx * 0.19, sy * 0.19, 0.23), 0.02, 0.46, (40, 40, 45), k)


def _susle(O, tema, tohum):
    """Mekâna özgü duvar ve zemin ayrıntısı: sinematik yakın planda bulanık arka plan dolu ve renkli görünsün."""
    import random
    r = random.Random(tohum)
    if tema == "ofis":
        _s_raf(O, -3.4, 2.0, 1.4, r)
        _s_raf(O, 4.2, 2.3, 1.6, r)
        kutu("beyaztahta", O + Vector((0.2, 2.86, 2.1)), (2.2, 0.03, 1.2), (248, 248, 248), pah=0.01)
        kutu("tahtacer", O + Vector((0.2, 2.88, 2.1)), (2.3, 0.02, 1.3), (150, 155, 160), pah=0.01)
        for i in range(9):          # yapışkan notlar
            kutu("not", O + Vector((-0.6 + (i % 5) * 0.38, 2.84, 2.4 - (i // 5) * 0.4)), (0.2, 0.01, 0.2),
                 r.choice([(250, 220, 90), (250, 150, 170), (140, 210, 240), (160, 230, 140)]), pah=0,
                 don=(0, math.radians(r.uniform(-8, 8)), 0))
        _duvar_saati(O, 3.0, 3.6)
        for x in (-1.7, 2.4):
            _sandalye(O, x, 2.25, math.pi, (40, 45, 55))
            silindir("kupa", O + Vector((x + 0.6, 1.5, 0.85)), 0.05, 0.12, r.choice([(240, 240, 240), (200, 70, 60)]))
            kutu("klavye", O + Vector((x, 1.35, 0.8)), (0.5, 0.16, 0.02), (40, 40, 45), pah=0.005)
            for k in range(3):
                kutu("kagit", O + Vector((x - 0.6, 1.4, 0.8 + k * 0.006)), (0.25, 0.32, 0.005), (250, 250, 245), pah=0,
                     don=(0, 0, r.uniform(-0.3, 0.3)))
        for i in range(2):
            kutu("dosyadolap", O + Vector((-6.2 + i * 0.6, 2.5, 0.65)), (0.55, 0.6, 1.3), (110, 120, 135), pah=0.02,
                 metal=0.3, puruz=0.4)
    elif tema == "kafe":
        kutu("menu", O + Vector((-2.5, 2.86, 2.75)), (2.4, 0.04, 1.1), (35, 40, 38), pah=0.02)
        for i in range(6):
            kutu("menuyazi", O + Vector((-2.9 + (i % 2) * 0.9, 2.83, 3.1 - (i // 2) * 0.28)), (0.7, 0.01, 0.06),
                 (235, 230, 215), pah=0)
        kutu("kahvemak", O + Vector((-3.6, 1.95, 1.4)), (0.55, 0.45, 0.5), (170, 175, 180), pah=0.04, metal=0.7, puruz=0.3)
        _s_raf(O, 3.4, 2.1, 2.0, r)
        _s_raf(O, 3.4, 2.7, 2.0, r)
        for x in (-4.3, -3.4, -2.5, -1.6, -0.7):
            silindir("tabure", O + Vector((x, 1.35, 0.4)), 0.18, 0.06, (150, 60, 45))
            silindir("tabureayak", O + Vector((x, 1.35, 0.2)), 0.03, 0.4, (40, 40, 40))
        for x in (2.2, 4.6):
            for s in (-1, 1):
                _sandalye(O, x + s * 0.65, 1.2, s * math.pi / 2, (120, 75, 45))
            silindir("fincan", O + Vector((x + 0.1, 1.15, 0.8)), 0.06, 0.1, (245, 245, 240))
        for x in (-5.2, 0.9, 5.8):
            _aplik(O, x, 2.3)
        _s_afis(O, 1.2, 2.4, 0.8, 1.1, r)
        _bitki(O, 0.4, 2.4, 1.0)
    elif tema == "hastane":
        kutu("dolap", O + Vector((-2.4, 2.65, 0.55)), (1.6, 0.45, 1.1), (235, 238, 240), pah=0.03)
        for i in range(3):
            kutu("cekmece", O + Vector((-2.4, 2.42, 0.25 + i * 0.32)), (1.4, 0.02, 0.24), (200, 215, 225), pah=0.01)
        kutu("raybasi", O + Vector((-2.6, 1.5, 3.25)), (0.05, 2.2, 0.04), (180, 185, 190), pah=0)  # perdenin rayı
        _s_afis(O, -4.5, 2.4, 0.7, 0.9, r)
        _duvar_saati(O, 0.0, 3.3)
        _s_raf(O, -2.4, 2.0, 1.4, r)
        kutu("lavabo", O + Vector((5.2, 2.6, 0.9)), (0.6, 0.45, 0.15), (245, 245, 245), pah=0.04)
        _sandalye(O, 4.2, 1.6, -0.6, (90, 140, 170))
        kutu("seritzemin", O + Vector((0, 2.2, 0.012)), (14, 0.15, 0.01), (90, 170, 190), pah=0)
    elif tema == "okul":
        harf = [(220, 70, 60), (240, 180, 50), (80, 160, 90), (70, 120, 200), (170, 90, 180)]
        for i in range(10):          # alfabe şeridi
            kutu("harfkart", O + Vector((-4.6 + i * 1.02, 2.84, 3.55)), (0.62, 0.02, 0.5), (250, 246, 232), pah=0.01)
            kutu("harf", O + Vector((-4.6 + i * 1.02, 2.82, 3.55)), (0.22, 0.01, 0.3), harf[i % 5], pah=0)
        for x in (-4.3, 3.9):
            _s_afis(O, x, 2.3, 0.75, 0.95, r)
        _duvar_saati(O, 4.5, 3.3)
        for x in (-4.4, 4.2):   # sıralar
            kutu("sira", O + Vector((x, 2.25, 0.72)), (1.1, 0.5, 0.05), (190, 145, 95), pah=0.02)
            for s_ in (-1, 1):
                silindir("siraayak", O + Vector((x + s_ * 0.45, 2.25, 0.36)), 0.025, 0.72, (60, 60, 65), metal=0.4)
            _sandalye(O, x, 2.7, math.pi, r.choice([(200, 80, 60), (70, 120, 180), (230, 170, 50)]))
            for k in range(2):
                kutu("kitap", O + Vector((x - 0.2 + k * 0.3, 2.25, 0.77)), (0.22, 0.3, 0.04),
                     r.choice([(200, 60, 50), (60, 110, 180), (90, 150, 80)]), pah=0.005,
                     don=(0, 0, r.uniform(-0.4, 0.4)))
        silindir("kure_ayak", O + Vector((5.4, 2.4, 1.0)), 0.04, 0.4, (90, 70, 50))
        kure("dunya", O + Vector((5.4, 2.4, 1.38)), 0.26, (70, 130, 190), puruz=0.4)
    elif tema == "banka":
        _direk_ip(O, [-4.2, -2.9, -1.6], 1.3)
        _direk_ip(O, [1.6, 2.9, 4.2], 1.3)
        for x in (-3.75, 3.75):
            _cerceve_tablo(O, x, 2.6, 1.1, 0.8, r)
        _duvar_saati(O, 0.0, 4.2)
        silindir("avize", O + Vector((0, 0.8, 5.4)), 0.02, 1.4, (210, 170, 70), metal=0.6)
        for i in range(8):
            a = i * math.pi / 4
            kure("avizelamba", O + Vector((0.55 * math.cos(a), 0.8 + 0.55 * math.sin(a), 4.7)), 0.08, (255, 225, 160),
                 isik=4.0)
        silindir("avizehalka", O + Vector((0, 0.8, 4.65)), 0.6, 0.05, (210, 170, 70), metal=0.6, puruz=0.3)
        for x in (-6.2, 6.2):
            _bitki(O, x, 2.2, 1.2)
        for x in (-6.4, 6.4):
            _kadife_perde(O, x, 1.0, 4.6)
        kutu("bankohali", O + Vector((0, 0.6, 0.012)), (4.0, 2.6, 0.012), (150, 35, 40), pah=0)
        kutu("bankohalikenar", O + Vector((0, 0.6, 0.008)), (4.3, 2.9, 0.008), (205, 160, 60), pah=0)


def m_ofis(O):
    _oda(O, (225, 230, 235), (165, 160, 155), tema={"zemin": ("hali", (120, 128, 150), (104, 112, 135), 0.45),
                                                   "duvar": ("serit", (214, 222, 214), (200, 210, 202), 0.4),
                                                   "lambri": ((120, 95, 70), 0.9), "pervaz": (200, 170, 110)})
    for x in (-3.2, 0.0, 3.2):
        _pencere(O, x, 2.2, 2.6, 2.4, "sehir")
    _masa(O, -1.7, 1.6, 2.2, (235, 235, 235))
    kutu("ekran", O + Vector((-1.7, 1.75, 1.15)), (0.9, 0.06, 0.55), (25, 25, 30), pah=0.02)
    kutu("ekranic", O + Vector((-1.7, 1.71, 1.15)), (0.82, 0.02, 0.47), (90, 160, 230), pah=0, isik=1.2)
    _masa(O, 2.4, 1.8, 2.2, (235, 235, 235))
    kutu("ekran", O + Vector((2.4, 1.95, 1.15)), (0.9, 0.06, 0.55), (25, 25, 30), pah=0.02)
    for x in (-5.5, 5.5):
        _bitki(O, x, 2.2, 1.4)
    kutu("dolap", O + Vector((5.5, 2.5, 0.9)), (1.2, 0.5, 1.8), (120, 125, 135), pah=0.03)
    _kitaplik(O, -5.2, 2.6, 1.4, 2.4)
    silindir("sebil", O + Vector((4.2, 2.5, 0.55)), 0.2, 1.1, (230, 230, 235))
    silindir("sebilsu", O + Vector((4.2, 2.5, 1.35)), 0.17, 0.5, (130, 190, 240), puruz=0.1)
    _cerceve_resim(O, 1.6, 3.6, 1.0, 0.6, (230, 150, 70))
    for i in range(3):
        kutu("lamba", O + Vector((-4 + i * 4, 1, 4.1)), (2.4, 0.4, 0.06), (255, 250, 240), isik=3.0, pah=0)
    _susle(O, "ofis", 11)


def m_ev(O):
    _oda(O, (235, 205, 170), (175, 125, 85), tema={"duvar": ("serit", (232, 205, 165), (218, 188, 150), 0.28),
                                                  "lambri": ((130, 90, 60), 0.9), "pervaz": (240, 225, 200)})
    _pencere(O, -2.6, 2.2, 1.8, 1.9, "sehir")
    kutu("koltuk", O + Vector((1.8, 2.3, 0.45)), (2.6, 0.9, 0.5), (90, 120, 170), pah=0.15)
    kutu("koltuksirt", O + Vector((1.8, 2.7, 0.95)), (2.6, 0.35, 0.8), (90, 120, 170), pah=0.15)
    for s in (-1, 1):
        kutu("kolcak", O + Vector((1.8 + s * 1.25, 2.3, 0.7)), (0.3, 0.9, 0.5), (80, 105, 150), pah=0.12)
    kure("yastik", O + Vector((1.1, 2.45, 0.95)), 0.28, (240, 190, 80), olcek=(1, 0.5, 1))
    silindir("hali", O + Vector((0.5, 0.6, 0.01)), 2.6, 0.02, (190, 70, 60), seg=48)
    silindir("lambaayak", O + Vector((-4.8, 2.3, 0.8)), 0.04, 1.6, (40, 40, 40))
    silindir("abajur", O + Vector((-4.8, 2.3, 1.75)), 0.35, 0.45, (250, 235, 200), r2=0.22, isik=1.5)
    kutu("tablo", O + Vector((1.8, 2.86, 2.4)), (1.4, 0.05, 1.0), (60, 40, 25), pah=0.02)
    kutu("tabloic", O + Vector((1.8, 2.83, 2.4)), (1.25, 0.03, 0.85), (120, 170, 200), pah=0)
    kutu("kapi", O + Vector((5.4, 2.86, 1.1)), (1.1, 0.1, 2.2), (150, 100, 60), pah=0.03, doku=0.15)
    _kitaplik(O, -0.6, 2.65, 1.2, 2.0)
    _cerceve_resim(O, -4.0, 3.2, 0.8, 0.6, (90, 150, 110))
    for s_ in (-1, 1):
        kutu("perde", O + Vector((-2.6 + s_ * 1.15, 2.75, 2.3)), (0.45, 0.08, 2.6), (200, 80, 70), pah=0.06, doku=0.2)
    kutu("sehpa", O + Vector((1.8, 1.2, 0.35)), (1.2, 0.6, 0.06), (110, 70, 45), pah=0.02)
    silindir("bardak", O + Vector((1.6, 1.2, 0.45)), 0.06, 0.14, (240, 240, 240))
    kure("kol", O + Vector((5.0, 2.78, 1.05)), 0.05, (220, 190, 90), puruz=0.3)
    _bitki(O, -5.8, 2.2, 1.2)


def m_kafe(O):
    _oda(O, (196, 132, 96), (122, 82, 60), tema={"zemin": ("dama", (225, 212, 185), (125, 38, 36), 0.6),
                                                 "duvar": ("serit", (150, 46, 44), (128, 36, 38), 0.32),
                                                 "lambri": ((92, 56, 36), 1.0), "pervaz": (210, 165, 65)})
    for i in range(14):
        kutu("tugla", O + Vector((-7 + i, 2.88, 3.6)), (0.48, 0.04, 0.22), (150, 90, 65), pah=0.01)
    kutu("tezgah", O + Vector((-2.5, 2.0, 0.55)), (4.0, 0.8, 1.1), (70, 45, 30), pah=0.04)
    kutu("tezgahust", O + Vector((-2.5, 1.95, 1.12)), (4.2, 0.9, 0.06), (210, 200, 190), pah=0.02)
    for i in range(5):
        kutu("raf", O + Vector((-2.5, 2.85, 1.7 + i * 0.0)), (3.8, 0.25, 0.05), (110, 75, 50), pah=0.01) if i == 0 else None
        silindir("fincan", O + Vector((-4 + i * 0.7, 2.8, 1.82)), 0.08, 0.16, [(240, 240, 240), (200, 80, 60)][i % 2])
    for x in (2.2, 4.6):
        silindir("masa", O + Vector((x, 1.2, 0.72)), 0.45, 0.05, (230, 225, 215))
        silindir("ayak", O + Vector((x, 1.2, 0.36)), 0.05, 0.72, (40, 40, 40))
    for x in (-4, -1.5, 1, 3.5):
        a_ = silindir("sarkit", O + Vector((x, 1.5, 3.4)), 0.01, 1.2, (30, 30, 30))
        b_ = kure("ampul", O + Vector((x, 1.5, 2.75)), 0.12, (255, 210, 130), isik=6.0)
        if SINEMA[0]:
            _sarkac_yap(O + Vector((x, 1.5, 4.0)), (a_, b_), x)
    _bitki(O, 6.0, 2.2, 1.3)
    _susle(O, "kafe", 12)


def _kadife_perde(O, x, gen, yuk=3.6, renk=(170, 35, 40), y=2.7, sacak=(215, 170, 60)):
    """Kıvrımlı kadife perde + üstte saçaklı kornişli bant (sinema/tiyatro havası)."""
    n = max(4, int(gen / 0.16))
    for i in range(n):
        xx = x - gen / 2 + (i + 0.5) * gen / n
        ton = 0.82 + 0.18 * (0.5 + 0.5 * math.cos(i * 1.9))
        pk = silindir("perdekivrim", O + Vector((xx, y + 0.04 * math.sin(i * 1.9), yuk / 2)), gen / n * 0.62, yuk,
                      tuple(int(c * ton) for c in renk), puruz=0.75, seg=10)
        if pk is not None:
            _CANLI["perde"].append((pk, pk.scale.copy(), pk.location.copy(), xx * 2.1))
    kutu("perdebant", O + Vector((x, y - 0.1, yuk - 0.15)), (gen + 0.2, 0.14, 0.42), renk, pah=0.04, puruz=0.7)
    kutu("perdesacak", O + Vector((x, y - 0.18, yuk - 0.38)), (gen + 0.2, 0.03, 0.08), sacak, pah=0.01, metal=0.4, puruz=0.35)


def _cerceve_tablo(O, x, z, gen, yuk, r, cer=(205, 160, 60)):
    kutu("tablocer", O + Vector((x, 2.86, z)), (gen + 0.14, 0.04, yuk + 0.14), cer, pah=0.02, metal=0.45, puruz=0.35)
    kutu("tablo", O + Vector((x, 2.84, z)), (gen, 0.02, yuk), r.choice([(90, 120, 90), (70, 90, 130), (150, 110, 70)]), pah=0)
    kure("tablogunes", O + Vector((x + gen * 0.2, 2.82, z + yuk * 0.18)), min(gen, yuk) * 0.16, (240, 205, 110),
         olcek=(1, 0.2, 1))
    kutu("tablotepe", O + Vector((x - gen * 0.1, 2.82, z - yuk * 0.25)), (gen * 0.8, 0.01, yuk * 0.3),
         r.choice([(60, 85, 60), (110, 80, 55)]), pah=0, don=(0, math.radians(r.uniform(-8, 8)), 0))


def _direk_ip(O, xs, y, renk=(170, 35, 40)):
    """Banka/sinema kuyruk direkleri ve sarkan kadife ip."""
    for x in xs:
        silindir("direk", O + Vector((x, y, 0.5)), 0.035, 1.0, (210, 170, 70), metal=0.7, puruz=0.3)
        silindir("direkayak", O + Vector((x, y, 0.03)), 0.16, 0.05, (210, 170, 70), metal=0.7, puruz=0.3)
        kure("direktepe", O + Vector((x, y, 1.02)), 0.05, (210, 170, 70), puruz=0.3)
    for a, b in zip(xs, xs[1:]):
        yay("kadifeip", [O + Vector((a + (b - a) * t / 8, y, 0.95 - 0.18 * math.sin(math.pi * t / 8))) for t in range(9)],
            0.03, renk)


def m_okul(O):
    _oda(O, (226, 214, 176), (185, 160, 120), tema={"zemin": ("dama", (218, 205, 175), (140, 92, 70), 0.55),
                                                   "duvar": ("serit", (228, 216, 178), (214, 200, 160), 0.35),
                                                   "lambri": ((120, 80, 52), 1.1), "pervaz": (180, 140, 80)})
    kutu("tahta", O + Vector((0, 2.85, 2.0)), (5.0, 0.06, 2.0), (40, 75, 55), pah=0.02)
    kutu("tahtacer", O + Vector((0, 2.88, 2.0)), (5.2, 0.04, 2.2), (150, 110, 70), pah=0.02)
    yay("yazi", [O + Vector((-1.5, 2.8, 2.3)), O + Vector((-0.6, 2.8, 2.6)), O + Vector((0.3, 2.8, 2.2)),
                 O + Vector((1.2, 2.8, 2.5))], 0.02, (240, 240, 240))
    for x in (-3.2, 3.2):
        _masa(O, x, 1.4, 1.4, (200, 160, 110))
    _pencere(O, -5.6, 2.2, 1.4, 2.0, "agac")
    silindir("saat", O + Vector((4.5, 2.85, 3.3)), 0.35, 0.05, (250, 250, 250), don=(math.radians(90), 0, 0))
    if SINEMA[0]:
        _susle(O, "okul", 14)


def m_banka(O):
    _oda(O, (70, 128, 102), (230, 225, 215), tema={"zemin": ("dama", (236, 232, 222), (38, 40, 44), 0.7),
                                               "duvar": ("serit", (70, 128, 102), (56, 108, 86), 0.3),
                                               "lambri": ((110, 70, 45), 1.2), "pervaz": (215, 170, 60)})
    for x in (-5, -2.5, 2.5, 5):
        silindir("sutun", O + Vector((x, 2.6, 2.1)), 0.3, 4.2, (240, 235, 225), puruz=0.3)
        if SINEMA[0]:
            for zz in (0.15, 4.1):
                kutu("sutunbaslik", O + Vector((x, 2.6, zz)), (0.8, 0.8, 0.3), (232, 226, 212), pah=0.04)
    kutu("gise", O + Vector((0, 2.0, 0.6)), (4.5, 0.8, 1.2), (120, 80, 55), pah=0.04)
    kutu("cam", O + Vector((0, 2.0, 1.75)), (4.5, 0.05, 1.1), (200, 230, 245), pah=0, puruz=0.05)
    kutu("tabela", O + Vector((0, 2.85, 3.4)), (3, 0.05, 0.6), (30, 60, 110), pah=0.02)
    kutu("kasa", O + Vector((5.8, 2.4, 1.1)), (1.2, 0.8, 2.2), (150, 155, 165), pah=0.05, metal=0.7, puruz=0.3)
    silindir("kasakapak", O + Vector((5.8, 1.98, 1.2)), 0.4, 0.06, (190, 195, 205), don=(math.radians(90), 0, 0), metal=0.8)
    if SINEMA[0]:
        _susle(O, "banka", 15)


def _seyirci(O, x, y, z, r, ifade_sec):
    """Koltukta oturan ucuz seyirci: yüzlü kafa + omuz + bazen şapka/saç (dolu salon için onlarca tane)."""
    k = bos("seyirci", O + Vector((x, y, z)))
    k.rotation_euler = Euler((0, 0, r.uniform(-0.25, 0.25)))
    govde = r.choice(_KAL_GOVDE)
    om = kure("syomuz", (0, 0, -0.24), 0.3, govde, k, (1.0, 0.75, 0.6), seg=16, malz=_toon2(tuple(govde), 0.58))
    kutu("syyaka", (0, -0.2, -0.13), (0.1, 0.02, 0.14), (240, 238, 230), k, pah=0.01)
    kf = bos("sykafa", (0, 0, 0.2), k)
    kf.scale = (0.56, 0.56, 0.56)
    bas = kure("sybas", (0, 0, 0), 0.5, (236, 232, 222), kf, seg=24, malz=_toon2((236, 232, 222), 0.66, 0.12, 0.3))
    cer = [bas, om]
    ifade = ifade_sec
    for s_ in (-1, 1):
        if ifade == "gulen":
            yay("syg", [Vector((s_ * 0.15 + u * 0.08, -0.49, 0.05 + 0.04 * (1 - u * u))) for u in (-1, -0.5, 0, 0.5, 1)],
                0.02, (20, 20, 24), kf)
        else:
            kure("sygb", (s_ * 0.15, -0.44, 0.06), 0.085 if ifade != "sok" else 0.11, (250, 250, 248), kf, (1.0, 0.45, 1.2),
                 seg=12, puruz=0.4)
            kure("syg", (s_ * 0.15, -0.5, 0.05), 0.04, (20, 20, 24), kf, (1.0, 0.5, 1.15), seg=8, puruz=0.4)
        kutu("sykas", (s_ * 0.15, -0.47, 0.22), (0.13, 0.03, 0.025), (25, 22, 22), kf,
             don=(0, s_ * math.radians(r.uniform(-15, 20)), 0), pah=0.008)
    _CANLI["seyirci"].append({"k": k, "kf": kf, "p0": k.location.copy(), "r0": k.rotation_euler.z,
                              "faz": r.uniform(0, 6.28), "hiz": r.uniform(0.8, 1.25)})
    if ifade in ("gulen", "sok"):
        kure("syagiz", (0, -0.47, -0.17), 0.1 if ifade == "gulen" else 0.07, (70, 20, 28), kf, (1.2, 0.3, 0.8 if ifade == "gulen" else 1.1),
             seg=12)
    else:
        yay("syagiz", [Vector((u * 0.09, -0.48, -0.17 - 0.03 * (1 - u * u))) for u in (-1, 0, 1)], 0.014, (40, 18, 22), kf)
    tip = r.choice(["kasket", "melon", "fotr", "hasir", "bere", "silindir", None, None, None])
    if tip:
        spr = SAPKA_RENK[tip] if r.random() < 0.6 else r.choice([[90, 110, 140], [120, 95, 70], [70, 75, 80]])
        cer.extend(kostum_sapka("sy", tip, tuple(spr), kf, 0.5, r.uniform(-0.12, 0.12))[1])
    else:
        sac = _nesne("sysac", _sac_me(r.choice(["kisa", "kisa", "dagik"])), (0, 0, 0), kf, None, (0.515, 0.515, 0.515))
        _boya(sac, _toon2(r.choice([(22, 22, 26), (90, 55, 30), (200, 150, 60), (150, 60, 30)]), 0.7))
    for ob in cer:
        cerceve(ob, 0.03)
    return k


def m_sinema(O):
    """Eski usul sinema/tiyatro salonu: kırmızı çizgili duvar, kadife sahne perdesi, altın süs, kırmızı koltuklarda
    kameraya dönük onlarca seyirci, ortada mavi halı koridor (örnek videolardaki salon)."""
    import random
    r = random.Random(21)
    _oda(O, (150, 32, 38), (60, 70, 130), yuk=7.0, tema={"zemin": ("hali", (60, 72, 140), (46, 56, 115), 0.4),
                                                         "duvar": ("serit", (165, 36, 42), (135, 26, 32), 0.3),
                                                         "lambri": ((95, 30, 30), 1.0), "pervaz": (220, 175, 65)})
    if not SINEMA[0]:
        _kadife_perde(O, 0, 6.0, 5.0)
        return
    # arka duvarda sahne: perde + altın çerçeve + ışık
    kutu("sahnezemin", O + Vector((0, 2.75, 0.45)), (9.0, 0.5, 0.9), (110, 70, 45), pah=0.02)
    _kadife_perde(O, -2.25, 4.3, 5.4, y=2.85)
    _kadife_perde(O, 2.25, 4.3, 5.4, y=2.85)
    for x in (-4.7, 4.7):
        kutu("sahnecer", O + Vector((x, 2.7, 3.0)), (0.35, 0.3, 6.0), (215, 170, 60), pah=0.04, metal=0.45, puruz=0.35)
    kutu("sahneust", O + Vector((0, 2.7, 5.85)), (9.8, 0.3, 0.5), (215, 170, 60), pah=0.04, metal=0.45, puruz=0.35)
    for i in range(13):           # sahne ağzında ampul dizisi
        kure("ampul", O + Vector((-4.2 + i * 0.7, 2.5, 5.85)), 0.07, (255, 230, 170), isik=6.0, seg=10)
    for x in (-6.3, 6.3):
        _aplik(O, x, 3.4)
    # koltuk sıraları: kameraya dönük, ortada koridor
    renk_k = (175, 28, 34)
    ifadeler = ["normal", "normal", "gulen", "gulen", "sok", "normal"]
    for x0 in (-6.2, -5.55, -4.9, -4.25, -3.6, -2.95, 2.95, 3.6, 4.25, 4.9, 5.55, 6.2):   # yanlarda önde iki blok
        for y in (-0.55, 0.0, 0.5):
            kutu("koltuksirt", O + Vector((x0, y + 0.2, 0.6)), (0.54, 0.1, 0.85), renk_k, pah=0.06, puruz=0.8)
            kutu("koltukoturak", O + Vector((x0, y, 0.3)), (0.52, 0.42, 0.12), renk_k, pah=0.04, puruz=0.8)
            if r.random() < 0.9:
                _seyirci(O, x0, y + 0.02, 0.72, r, r.choice(ifadeler))
    for sira, y in enumerate((1.05, 1.55, 2.05)):
        z0 = 0.12 * sira                       # arka sıralar basamakla hafif yüksek
        if sira:
            kutu("basamak", O + Vector((0, y, z0 / 2)), (14, 0.5, z0), (70, 40, 40), pah=0.01)
        for i in range(-6, 7):
            x = i * 0.62 + (0.31 if sira % 2 else 0)
            if abs(x) < 0.75 or abs(x) > 6.6:
                continue
            kutu("koltuksirt", O + Vector((x, y + 0.2, z0 + 0.6)), (0.54, 0.1, 0.85), renk_k, pah=0.06, puruz=0.8)
            kutu("koltukoturak", O + Vector((x, y, z0 + 0.3)), (0.52, 0.42, 0.12), renk_k, pah=0.04, puruz=0.8)
            kure("koltukbas", O + Vector((x, y + 0.2, z0 + 0.95)), 0.04, (215, 170, 60), seg=8)
            if r.random() < 0.92:
                _seyirci(O, x, y + 0.02, z0 + 0.72, r, r.choice(ifadeler))
        for s_ in (-1, 1):                     # koridor kenarı altın direkçik
            silindir("koridorisik", O + Vector((s_ * 0.72, y - 0.2, z0 + 0.25)), 0.035, 0.5, (215, 170, 60), metal=0.6)
            kure("koridorlamba", O + Vector((s_ * 0.72, y - 0.2, z0 + 0.52)), 0.05, (255, 220, 150), isik=3.0, seg=8)
    kutu("koridorhali", O + Vector((0, 0.6, 0.015)), (1.3, 6, 0.015), (40, 50, 120), pah=0)
    for s_ in (-1, 1):
        kutu("koridorkenar", O + Vector((s_ * 0.66, 0.6, 0.02)), (0.05, 6, 0.012), (215, 170, 60), pah=0)


def m_park(O):
    _zemin(O, (110, 170, 85), doku=0.35)
    _dokuntu(O, (-8, 8, -2, 6), 140, 7, cimen=True)
    _gelincikler(O, (-8, 8, 1, 7), 30, 2)
    kutu("patika", O + Vector((0, -1, 0.01)), (3.0, 30, 0.02), (215, 195, 160), pah=0)
    for x, y, s in ((-4, 3, 1.3), (4.5, 4, 1.5), (-7, 6, 1.7), (8, 7, 1.6), (0.5, 9, 1.8), (-2, 6, 1.1)):
        _agac(O, x, y, s)
    _orman(O, (-26, 26, 12, 36), 45, 23, tipler=("mese", "kayin", "cam3"))
    kutu("bank", O + Vector((3, 1.6, 0.45)), (1.8, 0.5, 0.08), (150, 95, 55), pah=0.03)
    kutu("banksirt", O + Vector((3, 1.85, 0.75)), (1.8, 0.06, 0.4), (150, 95, 55), pah=0.02)
    _lamba(O, -2.2, 1.6)


def m_mezarlik(O):
    """Mezarlık: soluk çimen, sıra sıra yuvarlak başlı mezar taşları ve kenar taşları, uzun koyu servi ağaçları,
    arkada alçak taş duvar. Veda, miras, pişmanlık, yıllar sonra ziyaret sahneleri için (sis/gün batımıyla güzel)."""
    import random
    rnd = random.Random(41)
    _zemin(O, (96, 132, 82), doku=0.35)
    _dokuntu(O, (-8, 8, -2, 6), 110, 11, cimen=True)
    kutu("patika", O + Vector((0, -1, 0.01)), (2.2, 30, 0.02), (190, 182, 165), pah=0, doku=0.3)
    for sira, y in enumerate((2.8, 4.6, 6.6, 8.8)):
        for i in range(7):
            x = -7.2 + i * 2.4 + (1.2 if sira % 2 else 0) + rnd.uniform(-0.25, 0.25)
            if abs(x) < 1.3 and sira == 0:
                continue
            ton = rnd.choice(((205, 205, 200), (185, 188, 190), (170, 165, 158), (215, 210, 196)))
            yuk = rnd.uniform(0.95, 1.3)
            don = (0, 0, rnd.uniform(-0.05, 0.05))
            kutu("mezartasi", O + Vector((x, y, yuk / 2)), (0.76, 0.16, yuk), ton, pah=0.03, puruz=0.85, doku=0.3, don=don)
            silindir("mezarbas", O + Vector((x, y, yuk)), 0.38, 0.16, ton, don=(math.radians(90), 0, don[2]),
                     puruz=0.85, seg=24)
            kutu("mezarcerceve", O + Vector((x, y - 0.8, 0.08)), (0.8, 1.5, 0.16), (175, 172, 165), pah=0.02,
                 puruz=0.9, doku=0.3)
            kutu("mezartopragi", O + Vector((x, y - 0.8, 0.12)), (0.62, 1.32, 0.1), (95, 120, 70), pah=0.01)
            if rnd.random() < 0.35:
                for j in range(3):
                    kure("mezarcicek", O + Vector((x - 0.12 + j * 0.12, y - 0.2, 0.22)), 0.05,
                         rnd.choice(((220, 60, 80), (245, 240, 240), (250, 190, 60))), seg=8)
    for x, y, s in ((-4.6, 3.6, 1.0), (4.8, 3.9, 1.1), (-8.5, 7.5, 1.25), (8.2, 7.2, 1.2), (-2.4, 10.5, 1.3),
                    (2.9, 10.8, 1.35), (0.2, 12.5, 1.4)):
        silindir("servigovde", O + Vector((x, y, 0.4 * s)), 0.1 * s, 0.8 * s, (85, 62, 45))
        kure("servi", O + Vector((x, y, 2.4 * s)), 0.62 * s, (34, 70, 46), olcek=(1, 1, 3.0), seg=16, puruz=0.95,
             doku=0.3)
    kutu("tasduvar", O + Vector((0, 11.5, 0.6)), (24, 0.5, 1.2), (150, 145, 135), pah=0.05, puruz=0.95, doku=0.4)
    _orman(O, (-26, 26, 14, 36), 30, 31, tipler=("cam", "cam2", "cam3"))


def m_hastane(O):
    _oda(O, (215, 235, 240), (200, 210, 215), tema={"zemin": ("dama", (228, 232, 226), (160, 196, 190), 0.5),
                                                   "lambri": ((150, 190, 195), 1.0), "pervaz": (235, 240, 240)})
    BX = 1.5                               # hasta yatağı (YATAK_YERI["hastane"] ile aynı yer): "yatakta" hasta burada oturur
    metal = (190, 196, 202)
    kutu("yatak", O + Vector((BX, 1.8, 0.55)), (1.2, 2.2, 0.3), (245, 245, 245), pah=0.1)
    kutu("yatakbas", O + Vector((BX, 2.85, 0.9)), (1.3, 0.08, 1.0), (150, 170, 180), pah=0.03)
    kure("hyastik", O + Vector((BX, 2.55, 0.8)), 0.34, (250, 250, 248), olcek=(1.0, 0.45, 0.35), seg=16, puruz=0.9)
    for s_ in (-1, 1):                     # yan korkuluklar ve tekerlekli ayaklar
        kutu("korkuluk", O + Vector((BX + s_ * 0.62, 2.1, 0.88)), (0.03, 0.9, 0.03), metal, pah=0, metal=0.6, puruz=0.3)
        for yy in (1.75, 2.45):
            silindir("korkulukayak", O + Vector((BX + s_ * 0.62, yy, 0.78)), 0.015, 0.2, metal, metal=0.6)
        for yy in (0.85, 2.75):
            silindir("yatakayak", O + Vector((BX + s_ * 0.52, yy, 0.22)), 0.03, 0.44, metal, metal=0.6)
            kure("teker", O + Vector((BX + s_ * 0.52, yy, 0.06)), 0.06, (40, 40, 44), seg=10)
    # serum askısı: yatağın başında, asılı serum torbası ve hortum
    SX = BX - 1.0
    silindir("serumdirek", O + Vector((SX, 2.45, 1.0)), 0.02, 2.0, metal, metal=0.6)
    silindir("serumayak", O + Vector((SX, 2.45, 0.03)), 0.25, 0.04, metal, metal=0.6, seg=5)
    kutu("serumcengel", O + Vector((SX, 2.45, 2.0)), (0.3, 0.02, 0.02), metal, pah=0, metal=0.6)
    kure("serum", O + Vector((SX + 0.12, 2.45, 1.78)), 0.11, (215, 235, 245), olcek=(0.8, 0.45, 1.25), seg=14,
         puruz=0.15, isik=0.3)
    yay("serumhortum", [O + Vector((SX + 0.12, 2.43, 1.62)), O + Vector((SX + 0.2, 2.4, 1.2)),
                        O + Vector((BX - 0.45, 2.3, 0.95))], 0.008, (230, 240, 245))
    kutu("monitor", O + Vector((BX + 1.05, 2.6, 1.6)), (0.7, 0.1, 0.55), (30, 30, 35), pah=0.03)
    silindir("monitordirek", O + Vector((BX + 1.05, 2.62, 0.66)), 0.025, 1.32, metal, metal=0.6)
    yay("nabiz", [O + Vector((BX + 0.75 + i * 0.05, 2.54, 1.6 + (0.16 if i % 5 == 2 else -0.09 if i % 5 == 3 else 0)))
                  for i in range(12)], 0.012, (90, 240, 120))
    _pencere(O, -4.5, 2.2, 1.8, 2.0)
    kutu("perde", O + Vector((-2.6, 1.5, 1.6)), (0.05, 2, 3.2), (170, 210, 220), pah=0)
    _susle(O, "hastane", 13)


def _kum_torbasi(O, x, y, z, don=0.0):
    kure("torba", O + Vector((x, y, z)), 0.3, (175, 155, 110), olcek=(1.0, 0.55, 0.42), seg=16, puruz=0.95,
         don=(0, 0, don), doku=0.25)


def m_siper(O):
    """Birinci Dünya Savaşı siperi: toprak duvarlar, kum torbaları, tahta zemin, dikenli tel; zikzak dönüşler."""
    toprak = (120, 90, 60)
    _zemin(O, (105, 80, 55), doku=0.45)
    for s in (-1, 1):       # arka duvar + dönüş (traverse) çıkıntısı
        pass
    kutu("arkaduvar", O + Vector((0, 2.2, 1.0)), (16, 1.2, 2.0), toprak, pah=0.2, puruz=1.0, doku=0.45)
    kutu("traverse_sol", O + Vector((-3.6, 0.6, 1.0)), (1.4, 3.6, 2.0), toprak, pah=0.25, puruz=1.0, doku=0.45)
    kutu("traverse_sag", O + Vector((3.8, 0.9, 1.0)), (1.4, 3.0, 2.0), toprak, pah=0.25, puruz=1.0, doku=0.45)
    for i in range(-12, 13):       # tahta zemin (duckboard)
        kutu("tahta", O + Vector((i * 0.32, 0.2, 0.03)), (0.26, 1.4, 0.05), (140, 105, 70), pah=0.01, doku=0.2)
    for i in range(14):            # kum torbaları üstte iki sıra
        _kum_torbasi(O, -6.5 + i * 0.55, 1.75, 2.1, (i % 3) * 0.1)
        _kum_torbasi(O, -6.2 + i * 0.55, 1.85, 2.4, (i % 2) * 0.15)
    for i in range(6):             # ön duvar desteği: kalaslar
        kutu("kalas", O + Vector((-2.6 + i * 1.05, 1.6, 0.9)), (0.12, 0.08, 1.8), (110, 80, 50), pah=0.01)
    for i in range(8):             # dikenli tel kazıkları ve tel
        x = -6 + i * 1.7
        silindir("kazik", O + Vector((x, 4.0, 2.4)), 0.04, 1.0, (90, 70, 50))
    yay("tel", [O + Vector((-6 + i * 0.4, 4.0, 2.55 + 0.08 * math.sin(i * 2.1))) for i in range(31)], 0.012, (70, 70, 72))
    yay("tel2", [O + Vector((-6 + i * 0.4, 4.0, 2.75 + 0.06 * math.cos(i * 1.7))) for i in range(31)], 0.012, (70, 70, 72))
    kutu("sandik", O + Vector((2.4, 1.2, 0.3)), (0.8, 0.5, 0.5), (130, 100, 60), pah=0.03, doku=0.2)
    silindir("kova", O + Vector((-2.2, 1.3, 0.2)), 0.18, 0.4, (110, 115, 105), r2=0.15, metal=0.5)
    _dokuntu(O, (-6, 6, 2.6, 6), 50, 9, cimen=False)
    _gelincikler(O, (-8, 8, 2.6, 7), 60, 4)
    _gelincikler(O, (-6, 6, -1.5, 1.4), 18, 8)
    _bayrak(O, -2.5, 3.2, 4.2)
    _orman(O, (-28, 28, 16, 34), 26, 31, tipler=("cam2", "kayin"))
    for i in range(5):            # uzakta kırık ağaç gövdeleri
        silindir("kutuk", O + Vector((-8 + i * 4.2, 10 + (i % 2) * 3, 1.6)), 0.15, 3.2, (80, 65, 50),
                 don=(0, math.radians(8 * (i - 2)), 0))
    _bulutlar(O)


def _ucak(O, x, y, z, olcek=1.0, renk=(245, 245, 248)):
    k = bos("ucak", O + Vector((x, y, z)))
    k.scale = (olcek, olcek, olcek)
    silindir("gövde", (0, 0, 0), 1.0, 14, renk, k, don=(0, math.radians(90), 0), seg=32, puruz=0.3)
    kure("burun", (7, 0, 0), 1.0, renk, k, (1.6, 1.0, 1.0), puruz=0.3)
    kure("kuyruk", (-7, 0, 0.2), 1.0, renk, k, (1.8, 0.7, 0.8), puruz=0.3)
    kutu("kanat", (0.5, 0, -0.3), (3.0, 16, 0.18), renk, k, pah=0.06, puruz=0.3)
    kutu("dikey", (-7.6, 0, 1.6), (1.8, 0.18, 2.6), (200, 40, 50), k, pah=0.06, puruz=0.3)
    kutu("yatay", (-7.6, 0, 0.6), (1.4, 5.2, 0.14), renk, k, pah=0.05)
    for sy in (-3.2, 3.2):
        silindir("motor", (0.9, sy, -0.95), 0.55, 2.0, (200, 205, 210), k, don=(0, math.radians(90), 0), metal=0.6, puruz=0.3)
    for i in range(16):
        kutu("pencere", (5 - i * 0.7, -0.98, 0.25), (0.25, 0.05, 0.3), (40, 55, 75), k, pah=0.05, puruz=0.1)
    kutu("serit", (0, -0.99, -0.15), (13, 0.03, 0.12), (40, 90, 180), k, pah=0)
    return k


def m_havaalani(O):
    _zemin(O, (95, 95, 100), doku=0.25)
    kutu("pist", O + Vector((0, 8, 0.0)), (60, 9, 0.03), (70, 70, 75), pah=0, doku=0.3)
    for i in range(-10, 11):
        kutu("pistserit", O + Vector((i * 4.0, 8, 0.03)), (2.0, 0.3, 0.02), (245, 245, 240), pah=0)
    _ucak(O, 2.5, 7.5, 2.0, 0.55)
    kutu("terminal", O + Vector((-10, 16, 3)), (16, 6, 6), (200, 210, 220), pah=0.1)
    kutu("terminalcam", O + Vector((-10, 12.95, 3)), (15, 0.1, 3.5), (120, 170, 210), pah=0, puruz=0.1)
    silindir("kule", O + Vector((12, 18, 5)), 0.9, 10, (230, 230, 230))
    kutu("kulecam", O + Vector((12, 18, 10.5)), (2.6, 2.6, 1.2), (120, 170, 210), pah=0.1, puruz=0.1)
    for i, x in enumerate((-4, -2.5, 4.5)):
        kure("koni", O + Vector((x, 1.5, 0.25)), 0.22, (240, 110, 30), olcek=(1, 1, 1.5), seg=12)
    kutu("merdiven", O + Vector((-1.2, 4.5, 0.9)), (1.0, 3.0, 0.15), (230, 230, 235), don=(math.radians(28), 0, 0), pah=0.03)
    _bulutlar(O)


def m_ameliyathane(O):
    _oda(O, (150, 200, 180), (190, 205, 200))
    kutu("masa", O + Vector((1.8, 1.6, 0.85)), (2.2, 0.8, 0.12), (220, 225, 230), pah=0.04, metal=0.4)
    silindir("masaayak", O + Vector((1.8, 1.6, 0.4)), 0.12, 0.8, (170, 175, 180), metal=0.6)
    kutu("ortu", O + Vector((1.8, 1.6, 0.93)), (2.0, 0.75, 0.04), (90, 160, 140), pah=0.01)
    silindir("lambakol", O + Vector((1.8, 1.6, 3.5)), 0.05, 1.4, (200, 200, 205), metal=0.6)
    silindir("lamba", O + Vector((1.8, 1.6, 2.8)), 0.7, 0.25, (235, 235, 240), r2=0.45, metal=0.3)
    silindir("lambaisik", O + Vector((1.8, 1.6, 2.66)), 0.55, 0.03, (255, 255, 245), isik=12.0)
    kutu("tepsi", O + Vector((-1.6, 1.8, 0.95)), (0.9, 0.5, 0.04), (200, 205, 210), pah=0.01, metal=0.7, puruz=0.25)
    for i in range(4):
        kutu("alet", O + Vector((-1.9 + i * 0.2, 1.8, 0.99)), (0.04, 0.35, 0.02), (215, 215, 220), metal=0.9, puruz=0.2, pah=0)
    silindir("tepsiayak", O + Vector((-1.6, 1.8, 0.47)), 0.04, 0.94, (170, 175, 180), metal=0.6)
    kutu("monitor", O + Vector((-4, 2.6, 1.7)), (1.0, 0.12, 0.7), (30, 30, 35), pah=0.03)
    yay("nabiz", [O + Vector((-4.4 + i * 0.07, 2.53, 1.7 + (0.2 if i % 6 == 3 else -0.1 if i % 6 == 4 else 0))) for i in range(12)],
        0.013, (90, 240, 120))


def m_otobus(O):
    """Okul otobüsü durağı: sokak + sarı okul otobüsü."""
    m_sokak(O, agac=False)
    k = bos("otobus", O + Vector((-1.0, 3.1, 0.12)))
    sari = (245, 175, 20)
    kutu("kasa", (0, 0, 1.45), (9.5, 2.5, 2.3), sari, k, pah=0.2, puruz=0.35)
    kutu("motor", (5.3, 0, 0.95), (1.6, 2.3, 1.3), sari, k, pah=0.25, puruz=0.35)
    kutu("tampon", (6.1, 0, 0.45), (0.2, 2.5, 0.3), (30, 30, 30), k, pah=0.05)
    for i in range(8):
        kutu("cam", (3.6 - i * 1.05, -1.26, 1.95), (0.85, 0.04, 0.75), (60, 80, 100), k, pah=0.05, puruz=0.1)
    for zz in (1.25, 1.55):
        kutu("siyahserit", (0, -1.27, zz), (9.4, 0.03, 0.08), (25, 25, 25), k, pah=0)
    kutu("yazilevha", (0, -1.28, 2.45), (3.4, 0.03, 0.35), (25, 25, 25), k, pah=0)
    for sx in (-3.3, 4.6):
        for sy in (-1.2, 1.2):
            silindir("teker", (sx, sy, 0.5), 0.5, 0.35, (25, 25, 28), k, (math.radians(90), 0, 0))
    kutu("dur", (1.0, -1.35, 1.5), (0.5, 0.05, 0.5), (200, 30, 30), k, pah=0.15)


def m_mutfak(O):
    """Mutfak (lokanta ya da ev): fayans duvar, çelik tezgah, ocakta tencereler, asılı tavalar, buzdolabı."""
    _oda(O, (236, 236, 230), (200, 200, 195), yuk=5.0, tema={"zemin": ("dama", (232, 230, 222), (70, 72, 82), 0.45),
                                                            "duvar": ("dama", (244, 244, 240), (214, 226, 232), 0.28),
                                                            "pervaz": (200, 205, 210)})
    celik = (190, 195, 200)
    kutu("tezgah", O + Vector((-0.5, 2.35, 0.45)), (9.0, 0.9, 0.9), (205, 210, 215), pah=0.02, metal=0.5, puruz=0.35)
    kutu("tezgahust", O + Vector((-0.5, 2.3, 0.93)), (9.2, 1.0, 0.05), celik, pah=0.01, metal=0.7, puruz=0.25)
    for i in range(6):
        kutu("kapak", O + Vector((-4.3 + i * 1.5, 1.87, 0.45)), (1.3, 0.02, 0.7), (180, 186, 192), pah=0.01, metal=0.5)
        kutu("kulp", O + Vector((-4.3 + i * 1.5, 1.85, 0.72)), (0.4, 0.03, 0.03), (90, 95, 100), pah=0, metal=0.8)
    # ocak + davlumbaz
    kutu("ocak", O + Vector((-1.2, 2.3, 0.97)), (1.6, 0.8, 0.04), (35, 35, 40), pah=0.01)
    for j, (dx, dy) in enumerate([(-0.4, -0.18), (0.4, -0.18), (-0.4, 0.18), (0.4, 0.18)]):
        silindir("goz", O + Vector((-1.2 + dx, 2.3 + dy, 1.0)), 0.15, 0.02, (60, 60, 65))
    silindir("tencere", O + Vector((-1.6, 2.12, 1.18)), 0.26, 0.34, (200, 60, 50), puruz=0.35)
    silindir("tencerekapak", O + Vector((-1.6, 2.12, 1.36)), 0.27, 0.03, (215, 75, 60), r2=0.12)
    silindir("tava", O + Vector((-0.8, 2.12, 1.05)), 0.24, 0.06, (40, 40, 45), puruz=0.4)
    kutu("tavasap", O + Vector((-0.4, 1.9, 1.06)), (0.35, 0.05, 0.03), (40, 40, 45), pah=0, don=(0, 0, 0.5))
    kutu("davlumbaz", O + Vector((-1.2, 2.45, 3.0)), (2.0, 0.9, 0.5), celik, pah=0.06, metal=0.7, puruz=0.3)
    kutu("baca", O + Vector((-1.2, 2.7, 3.9)), (0.6, 0.4, 1.4), celik, pah=0.02, metal=0.7, puruz=0.3)
    # asılı tavalar
    silindir("ray", O + Vector((2.6, 2.7, 2.5)), 0.025, 3.0, (120, 125, 130), don=(0, math.radians(90), 0), metal=0.8)
    for i, x in enumerate((1.5, 2.2, 2.9, 3.6)):
        r_ = 0.17 + 0.04 * (i % 2)
        silindir("asilitava", O + Vector((x, 2.72, 2.2 - r_)), r_, 0.04, [(45, 45, 50), (200, 120, 60)][i % 2],
                 don=(math.radians(90), 0, 0), metal=0.4, puruz=0.35)
        silindir("tavakulp", O + Vector((x, 2.72, 2.42 - 0.04)), 0.02, 0.2, (45, 45, 50))
    # tezgahta kesme tahtası, sebzeler
    kutu("tahta", O + Vector((1.6, 2.2, 0.98)), (0.8, 0.5, 0.04), (190, 140, 90), pah=0.01)
    for j, (c, x) in enumerate([((210, 40, 35), 1.4), ((210, 40, 35), 1.62), ((90, 160, 60), 1.85), ((240, 170, 40), 2.4)]):
        kure("sebze", O + Vector((x, 2.2, 1.08)), 0.09, c, olcek=(1, 1, 0.9), seg=16)
    silindir("kavanoz", O + Vector((3.2, 2.5, 1.08)), 0.1, 0.26, (230, 200, 120), puruz=0.2)
    silindir("kavanoz", O + Vector((3.5, 2.5, 1.06)), 0.09, 0.22, (170, 90, 50), puruz=0.2)
    # buzdolabı
    kutu("buzdolabi", O + Vector((5.6, 2.3, 1.15)), (1.3, 0.9, 2.3), (232, 234, 236), pah=0.06, metal=0.3, puruz=0.3)
    kutu("buzkapi", O + Vector((5.6, 1.84, 1.62)), (1.24, 0.02, 0.02), (150, 155, 160), pah=0)
    for z in (0.9, 1.9):
        kutu("buzkulp", O + Vector((5.1, 1.82, z)), (0.04, 0.05, 0.5), (120, 125, 130), pah=0.01, metal=0.8)
    _s_raf(O, -4.6, 2.3, 1.8, __import__("random").Random(17))
    _s_raf(O, 2.6, 3.3, 2.2, __import__("random").Random(18))
    for x in (-5.5, 0.9, 4.0):
        _aplik(O, x, 3.4, (255, 225, 170))


def m_karakol(O):
    """Karakol: masa ve bilgisayar, aranan ilanları panosu, nezarethane parmaklıkları, dosya dolapları."""
    import random
    r = random.Random(23)
    _oda(O, (175, 195, 210), (160, 165, 170), yuk=5.5, tema={"zemin": ("dama", (205, 205, 200), (150, 156, 164), 0.55),
                                                            "duvar": ("serit", (178, 198, 214), (162, 184, 202), 0.4),
                                                            "lambri": ((80, 92, 115), 1.1), "pervaz": (200, 200, 205)})
    _masa(O, -2.2, 1.7, 2.4, (120, 85, 55))
    kutu("ekran", O + Vector((-2.6, 1.95, 1.15)), (0.7, 0.06, 0.45), (30, 30, 35), pah=0.02)
    kutu("ekranic", O + Vector((-2.6, 1.91, 1.15)), (0.62, 0.01, 0.37), (70, 130, 190), pah=0, isik=1.2)
    kutu("ekranayak", O + Vector((-2.6, 1.97, 0.86)), (0.08, 0.08, 0.15), (30, 30, 35), pah=0)
    kutu("klavye", O + Vector((-2.6, 1.55, 0.8)), (0.5, 0.16, 0.02), (40, 40, 45), pah=0.005)
    silindir("kupa", O + Vector((-1.7, 1.6, 0.85)), 0.05, 0.12, (240, 240, 240))
    for k in range(4):
        kutu("dosya", O + Vector((-1.4, 1.75, 0.8 + k * 0.03)), (0.35, 0.45, 0.025),
             [(200, 170, 90), (80, 120, 170), (200, 80, 70)][k % 3], pah=0, don=(0, 0, r.uniform(-0.2, 0.2)))
    _sandalye(O, -2.2, 2.4, math.pi, (35, 40, 55))
    # aranan ilanları panosu: mantar pano, fotoğraflı kâğıtlar, kırmızı iplerle bağlı
    kutu("pano", O + Vector((1.8, 2.87, 2.3)), (2.6, 0.04, 1.6), (180, 135, 85), pah=0.02, doku=0.3)
    kutu("panocer", O + Vector((1.8, 2.89, 2.3)), (2.75, 0.03, 1.75), (110, 75, 45), pah=0.02)
    noktalar = []
    for i in range(6):
        x = 0.9 + (i % 3) * 0.85 + r.uniform(-0.1, 0.1)
        z = 2.65 - (i // 3) * 0.7 + r.uniform(-0.08, 0.08)
        kutu("ilan", O + Vector((x, 2.84, z)), (0.42, 0.01, 0.52), (245, 240, 225), pah=0,
             don=(0, math.radians(r.uniform(-6, 6)), 0))
        kutu("ilanfoto", O + Vector((x, 2.83, z + 0.07)), (0.26, 0.01, 0.26), (70, 70, 80), pah=0)
        kure("ilankafa", O + Vector((x, 2.825, z + 0.08)), 0.07, (225, 220, 210), olcek=(1, 0.2, 1), seg=12)
        kure("raptiye", O + Vector((x, 2.82, z + 0.24)), 0.025, (210, 40, 40), seg=8)
        noktalar.append(O + Vector((x, 2.815, z + 0.24)))
    for a, b in [(0, 4), (4, 2), (1, 3), (3, 5)]:
        yay("ip", [noktalar[a], noktalar[b]], 0.008, (210, 40, 40))
    # nezarethane: sağda parmaklıklar
    for i in range(11):
        silindir("parmak", O + Vector((4.6 + i * 0.22, 2.0, 1.6)), 0.03, 3.2, (95, 100, 108), metal=0.8, puruz=0.3)
    for z in (0.15, 1.6, 3.15):
        kutu("parmakyatay", O + Vector((5.7, 2.0, z)), (2.5, 0.08, 0.08), (85, 90, 98), pah=0.01, metal=0.8, puruz=0.3)
    kutu("hucreduvar", O + Vector((5.7, 2.75, 1.6)), (2.6, 0.1, 3.2), (130, 135, 140), pah=0, doku=0.2)
    kutu("ranza", O + Vector((5.7, 2.5, 0.45)), (1.8, 0.4, 0.08), (110, 80, 55), pah=0.01)
    # dosya dolapları, saat, amblem
    for i in range(2):
        kutu("dosyadolap", O + Vector((-5.8 + i * 0.6, 2.5, 0.75)), (0.55, 0.6, 1.5), (100, 110, 125), pah=0.02, metal=0.3)
    _duvar_saati(O, -0.4, 3.6)
    kure("amblem", O + Vector((-4.2, 2.86, 3.1)), 0.42, (40, 60, 120), olcek=(1, 0.08, 1), seg=24)
    kure("amblemic", O + Vector((-4.2, 2.83, 3.1)), 0.3, (225, 185, 60), olcek=(1, 0.08, 1), seg=24)
    kure("amblemorta", O + Vector((-4.2, 2.81, 3.1)), 0.16, (40, 60, 120), olcek=(1, 0.08, 1), seg=16)
    kutu("tavanlamba", O + Vector((-1.5, 1.0, 5.3)), (2.4, 0.4, 0.06), (250, 250, 245), pah=0.01, isik=4.0)
    kutu("tavanlamba", O + Vector((3.0, 1.0, 5.3)), (2.4, 0.4, 0.06), (250, 250, 245), pah=0.01, isik=4.0)


def m_ucak(O):
    """Uçak içi: oval pencereler, üstte bagaj dolapları, sıra sıra koltuklar, mavi halı."""
    _oda(O, (232, 228, 216), (70, 80, 120), yuk=3.7, tema={"zemin": ("hali", (60, 72, 118), (82, 94, 145), 0.4),
                                                          "duvar": ("serit", (236, 232, 220), (228, 224, 212), 0.5)})
    for i in range(11):
        x = -6.0 + i * 1.2
        kure("pencerecer", O + Vector((x, 2.86, 1.85)), 0.3, (205, 205, 200), olcek=(0.75, 0.1, 1.0), seg=24)
        kure("pencere", O + Vector((x, 2.82, 1.85)), 0.24, (150, 200, 240), olcek=(0.72, 0.1, 1.0), seg=24, isik=1.0)
        kure("bulut", O + Vector((x + 0.05, 2.8, 1.8)), 0.08, (250, 250, 252), olcek=(1.6, 0.05, 0.7), seg=12, isik=1.0)
    kutu("bagaj", O + Vector((0, 2.35, 3.1)), (14, 1.0, 0.7), (238, 236, 228), pah=0.08, puruz=0.4)
    for i in range(7):
        kutu("bagajcizgi", O + Vector((-6 + i * 2.0, 1.84, 3.1)), (0.02, 0.02, 0.6), (190, 188, 180), pah=0)
        kutu("bagajkulp", O + Vector((-5.0 + i * 2.0, 1.83, 2.88)), (0.3, 0.03, 0.04), (160, 160, 165), pah=0, metal=0.6)
    kutu("isikserit", O + Vector((0, 1.82, 2.73)), (14, 0.04, 0.05), (255, 236, 200), pah=0, isik=4.0)
    mavi, beyaz = (40, 62, 125), (240, 240, 236)
    for i in range(10):          # pencere sırasında, kameraya bakan koltuk arkalıkları
        x = -5.4 + i * 1.2
        if abs(x) < 0.8:
            continue
        kutu("koltukoturak", O + Vector((x, 2.35, 0.5)), (0.6, 0.6, 0.14), mavi, pah=0.06)
        kutu("koltuksirt", O + Vector((x, 2.6, 1.0)), (0.6, 0.16, 0.95), mavi, pah=0.08)
        kutu("koltukbas", O + Vector((x, 2.5, 1.38)), (0.46, 0.04, 0.2), beyaz, pah=0.03)
        for s_ in (-1, 1):
            kutu("kolcak", O + Vector((x + s_ * 0.32, 2.4, 0.68)), (0.06, 0.5, 0.06), (90, 95, 105), pah=0.02)
    kutu("koridorserit", O + Vector((0, 1.2, 0.012)), (14, 0.08, 0.01), (220, 200, 120), pah=0, isik=0.6)
    for x in (-4.8, 0.0, 4.8):
        kutu("kemerisik", O + Vector((x, 2.2, 3.52)), (0.3, 0.02, 0.12), (40, 40, 45), pah=0.01)


def m_mahkeme(O):
    """Mahkeme salonu: yükseltilmiş hâkim kürsüsü, tokmak, terazi amblemi, tanık kürsüsü, izleyici sıraları."""
    ahsap, koyu = (125, 82, 50), (85, 55, 35)
    _oda(O, (214, 200, 176), (120, 85, 60), yuk=6.0, tema={"zemin": ("serit", (130, 92, 62), (118, 82, 55), 0.35),
                                                           "duvar": ("serit", (220, 206, 182), (210, 196, 170), 0.6),
                                                           "lambri": (ahsap, 1.9), "pervaz": (200, 165, 90)})
    # hâkim kürsüsü (arka ortada, yüksek)
    kutu("kursukaide", O + Vector((0, 2.35, 0.25)), (4.6, 1.0, 0.5), koyu, pah=0.03)
    kutu("kursu", O + Vector((0, 2.15, 1.05)), (4.2, 0.5, 1.2), ahsap, pah=0.04, doku=0.15)
    for i in range(5):
        kutu("kursupanel", O + Vector((-1.68 + i * 0.84, 1.89, 1.05)), (0.62, 0.02, 0.85), koyu, pah=0.01)
    kutu("kursutepe", O + Vector((0, 2.15, 1.68)), (4.4, 0.62, 0.06), koyu, pah=0.02)
    kutu("hakimkoltuk", O + Vector((0, 2.65, 2.1)), (0.9, 0.2, 1.4), (120, 30, 35), pah=0.08)
    silindir("tokmak", O + Vector((1.2, 2.1, 1.76)), 0.05, 0.22, koyu, don=(0, math.radians(90), 0))
    silindir("tokmaksap", O + Vector((1.45, 2.1, 1.76)), 0.018, 0.3, koyu, don=(0, math.radians(90), 0))
    silindir("tokmakaltlik", O + Vector((1.2, 2.1, 1.72)), 0.1, 0.03, koyu)
    kutu("dosyayigin", O + Vector((-1.2, 2.1, 1.75)), (0.5, 0.35, 0.08), (240, 235, 220), pah=0.005)
    # terazi amblemi
    kure("ambzemin", O + Vector((0, 2.86, 3.7)), 0.7, (200, 165, 90), olcek=(1, 0.06, 1), seg=32)
    kure("ambic", O + Vector((0, 2.83, 3.7)), 0.58, (150, 40, 40), olcek=(1, 0.06, 1), seg=32)
    kutu("terazidik", O + Vector((0, 2.8, 3.7)), (0.05, 0.02, 0.7), (235, 200, 110), pah=0)
    kutu("terazikol", O + Vector((0, 2.8, 3.95)), (0.8, 0.02, 0.04), (235, 200, 110), pah=0)
    for s_ in (-1, 1):
        kutu("teraziip", O + Vector((s_ * 0.38, 2.8, 3.8)), (0.015, 0.01, 0.25), (235, 200, 110), pah=0)
        kure("terazikefe", O + Vector((s_ * 0.38, 2.8, 3.66)), 0.14, (235, 200, 110), olcek=(1, 0.1, 0.4), seg=16)
    # yüksek pencereler ve perde
    for x in (-4.6, 4.6):
        kutu("ypcer", O + Vector((x, 2.9, 3.9)), (1.3, 0.1, 2.0), (230, 220, 200), pah=0.03)
        kutu("ypcam", O + Vector((x, 2.86, 3.9)), (1.1, 0.05, 1.8), (190, 215, 235), pah=0, isik=1.0)
        for s_ in (-1, 1):
            kutu("perde", O + Vector((x + s_ * 0.75, 2.82, 3.8)), (0.35, 0.06, 2.4), (120, 30, 35), pah=0.03, doku=0.2)
    # tanık kürsüsü (sağda) ve sanık masası (solda)
    kutu("tanik", O + Vector((3.4, 1.9, 0.6)), (1.2, 0.8, 1.2), ahsap, pah=0.04, doku=0.15)
    kutu("taniktepe", O + Vector((3.4, 1.9, 1.22)), (1.3, 0.9, 0.06), koyu, pah=0.02)
    silindir("mikrofon", O + Vector((3.4, 1.65, 1.4)), 0.012, 0.35, (40, 40, 45), don=(math.radians(20), 0, 0))
    _masa(O, -3.6, 1.6, 2.0, ahsap)
    kutu("sanikdosya", O + Vector((-3.4, 1.55, 0.81)), (0.4, 0.3, 0.04), (200, 170, 90), pah=0.005)
    # izleyici sıraları (yanlarda, kameraya sırtı dönük)
    for s_ in (-1, 1):
        for j in range(2):
            x = s_ * 5.9
            y = 0.3 - j * 1.4
            kutu("sira", O + Vector((x, y, 0.48)), (2.2, 0.45, 0.07), ahsap, pah=0.02)
            kutu("sirasirt", O + Vector((x, y - 0.22, 0.85)), (2.2, 0.06, 0.7), koyu, pah=0.02)
    # bayrak direkleri ve tavan avizesi
    for x in (-2.6, 2.6):
        silindir("direk", O + Vector((x, 2.6, 1.4)), 0.03, 2.8, (200, 165, 90), metal=0.6, puruz=0.3)
        kure("diretepe", O + Vector((x, 2.6, 2.85)), 0.06, (220, 185, 90), seg=12, puruz=0.3)
        kutu("bayrak", O + Vector((x + 0.33, 2.6, 2.45)), (0.62, 0.02, 0.5), (200, 40, 45), pah=0)
    for x in (-3.0, 3.0):
        kutu("avizecubuk", O + Vector((x, 1.0, 5.5)), (0.03, 0.03, 0.9), (60, 50, 40), pah=0)
        silindir("avize", O + Vector((x, 1.0, 4.95)), 0.45, 0.25, (255, 225, 170), r2=0.25, isik=3.5)


def m_dugun(O):
    """Düğün salonu: çiçek kemeri, ışık zincirleri, katlı pasta, beyaz örtülü masalar, balonlar."""
    import random
    r = random.Random(31)
    _oda(O, (246, 232, 230), (225, 205, 200), yuk=5.5, tema={"zemin": ("dama", (240, 228, 220), (215, 200, 195), 0.8),
                                                            "duvar": ("serit", (248, 236, 234), (240, 226, 226), 0.5),
                                                            "lambri": ((235, 215, 210), 1.0), "pervaz": (215, 180, 110)})
    # çiçek kemeri (arka orta)
    cicek = [(240, 150, 170), (255, 255, 250), (250, 200, 210), (220, 90, 120), (255, 230, 150)]
    for i in range(29):
        a = math.pi * i / 28
        x, z = math.cos(a) * 1.7, 0.2 + math.sin(a) * 3.0
        kure("kemercicek", O + Vector((x, 2.6, z)), r.uniform(0.15, 0.22), r.choice(cicek), seg=12)
        kure("kemeryaprak", O + Vector((x + r.uniform(-0.15, 0.15), 2.66, z + r.uniform(-0.1, 0.1))), 0.13,
             (110, 165, 100), olcek=(1.3, 0.6, 0.7), seg=10)
    kutu("kemerperde", O + Vector((0, 2.82, 1.7)), (3.0, 0.04, 3.4), (255, 250, 248), pah=0, isik=0.4)
    # ışık zincirleri (duvarda sarkan)
    for k in range(3):
        y0 = 2.75
        pts = [O + Vector((-7 + t * 0.5, y0, 4.9 - k * 0.15 - 0.45 * math.sin(math.pi * ((t % 7) / 7)))) for t in range(29)]
        yay("zincir", pts, 0.008, (80, 70, 60))
        for t, pt in enumerate(pts):
            if t % 2 == 0:
                kure("ampul", pt + Vector((0, -0.02, -0.06)), 0.045, (255, 225, 150), seg=8, isik=4.0)
    # pasta (sol önde, masada)
    _masa(O, -3.4, 1.7, 1.6, (250, 250, 248))
    kutu("masaortu", O + Vector((-3.4, 1.7, 0.6)), (1.7, 1.0, 0.32), (255, 255, 252), pah=0.04)
    for i, (rr, hh) in enumerate([(0.5, 0.35), (0.38, 0.3), (0.26, 0.28)]):
        z = 0.79 + sum(h for _, h in [(0.5, 0.35), (0.38, 0.3), (0.26, 0.28)][:i])
        silindir("pastakat", O + Vector((-3.4, 1.7, z + hh / 2)), rr, hh, (252, 246, 236), seg=32)
        silindir("pastaserit", O + Vector((-3.4, 1.7, z + 0.04)), rr + 0.01, 0.04, (240, 160, 180), seg=32)
    for s_ in (-1, 1):
        kure("pastaciçek", O + Vector((-3.4 + s_ * 0.08, 1.7, 1.78)), 0.07, (230, 90, 120), seg=10)
    # yuvarlak masalar (sağda) ve sandalyeler
    for x, y in ((3.6, 1.8), (5.8, 0.9)):
        silindir("yuvarlakmasa", O + Vector((x, y, 0.38)), 0.75, 0.76, (255, 255, 252), r2=0.72, seg=32)
        silindir("masavazo", O + Vector((x, y, 0.88)), 0.07, 0.2, (200, 220, 235), puruz=0.2)
        for k in range(4):
            kure("vazocicek", O + Vector((x + 0.06 * math.cos(k * 1.6), y + 0.06 * math.sin(k * 1.6), 1.02)), 0.07,
                 r.choice(cicek), seg=10)
        kutu("sandalyekilif", O + Vector((x, y + 0.95, 0.75)), (0.5, 0.12, 0.9), (255, 250, 245), pah=0.06)
        kutu("kurdele", O + Vector((x, y + 0.88, 0.85)), (0.52, 0.03, 0.1), (230, 170, 185), pah=0)
    # balon öbekleri
    for x in (-5.8, 5.9):
        for k in range(6):
            kure("balon", O + Vector((x + r.uniform(-0.4, 0.4), 2.5, 3.6 + r.uniform(-0.4, 0.5))), 0.28,
                 r.choice([(250, 250, 250), (240, 170, 190), (230, 200, 120)]), olcek=(1, 1, 1.15), seg=16, puruz=0.25)
        yay("balonip", [O + Vector((x, 2.5, 3.2)), O + Vector((x + 0.1, 2.5, 1.2))], 0.006, (220, 220, 220))
    kutu("tavanisik", O + Vector((0, 0.8, 5.3)), (3.0, 0.4, 0.05), (255, 235, 210), pah=0.01, isik=3.5)


def m_market(O):
    """Mahalle marketi: dolu raflar, içecek dolabı, kasa ve yazar kasa, meyve kasaları, fiyat etiketleri."""
    import random
    r = random.Random(41)
    _oda(O, (232, 236, 226), (200, 200, 195), yuk=4.6, tema={"zemin": ("dama", (225, 228, 224), (190, 195, 192), 0.6),
                                                            "duvar": ("serit", (236, 240, 230), (226, 232, 220), 0.5)})
    urun = [(220, 60, 50), (240, 190, 60), (60, 120, 190), (80, 160, 90), (245, 240, 230), (230, 120, 50),
            (150, 80, 140), (200, 40, 70)]
    # duvar rafları (arka), 4 kat, dolu
    for blok in (-4.2, 0.0):
        kutu("rafarka", O + Vector((blok, 2.82, 1.4)), (3.4, 0.05, 2.8), (210, 212, 208), pah=0)
        for kat in range(4):
            z = 0.3 + kat * 0.68
            kutu("rafkat", O + Vector((blok, 2.6, z)), (3.4, 0.45, 0.04), (180, 182, 178), pah=0.005, metal=0.3)
            kutu("etiketserit", O + Vector((blok, 2.37, z - 0.02)), (3.4, 0.01, 0.06), (250, 220, 80), pah=0)
            px = blok - 1.6
            while px < blok + 1.6:
                renk = r.choice(urun)
                if r.random() < 0.5:
                    gen_, yuk_ = r.uniform(0.18, 0.3), r.uniform(0.25, 0.45)
                    for k in range(r.randint(2, 4)):
                        kutu("urunkutu", O + Vector((px + gen_ / 2, 2.6 - k * 0.04, z + 0.02 + yuk_ / 2)),
                             (gen_, 0.2, yuk_), renk, pah=0.01)
                    px += gen_ + 0.03
                else:
                    for k in range(r.randint(2, 4)):
                        silindir("urunsise", O + Vector((px + 0.06, 2.6, z + 0.15)), 0.055, 0.28, renk, puruz=0.25)
                        kure("sisekapak", O + Vector((px + 0.06, 2.6, z + 0.31)), 0.03, (245, 245, 245), seg=8)
                        px += 0.13
                px += 0.02
    # içecek dolabı (sağ arka), ışıklı
    kutu("dolap", O + Vector((3.6, 2.5, 1.2)), (2.0, 0.7, 2.4), (220, 225, 230), pah=0.04, metal=0.3)
    kutu("dolapcam", O + Vector((3.6, 2.13, 1.2)), (1.8, 0.03, 2.1), (200, 230, 250), pah=0, isik=1.2, puruz=0.1)
    for kat in range(4):
        for k in range(8):
            silindir("icecek", O + Vector((2.85 + k * 0.21, 2.3, 0.35 + kat * 0.52)), 0.06, 0.3, r.choice(urun),
                     puruz=0.25, isik=0.3)
    kutu("dolapust", O + Vector((3.6, 2.15, 2.5)), (2.0, 0.05, 0.25), (210, 40, 45), pah=0.01, isik=0.6)
    # kasa (sol önde)
    kutu("kasabanko", O + Vector((-4.3, 1.3, 0.5)), (2.2, 0.8, 1.0), (200, 60, 55), pah=0.04)
    kutu("kasaust", O + Vector((-4.3, 1.3, 1.02)), (2.3, 0.9, 0.05), (235, 235, 230), pah=0.02)
    kutu("yazarkasa", O + Vector((-4.8, 1.35, 1.2)), (0.5, 0.4, 0.3), (50, 52, 58), pah=0.03)
    kutu("yazarkasaekran", O + Vector((-4.8, 1.14, 1.35)), (0.3, 0.02, 0.15), (120, 220, 160), pah=0, isik=1.5)
    for k in range(3):
        kutu("sakiz", O + Vector((-3.7 + k * 0.18, 1.0, 1.1)), (0.14, 0.08, 0.12), r.choice(urun), pah=0.01)
    # meyve kasaları (sağ önde)
    for i, renk in enumerate([(230, 60, 50), (250, 170, 40), (240, 220, 80)]):
        x = 5.0 + (i - 1) * 0.8
        kutu("meyvekasa", O + Vector((x, 0.6, 0.3)), (0.7, 0.5, 0.25), (170, 130, 85), pah=0.02, doku=0.3)
        for k in range(6):
            kure("meyve", O + Vector((x - 0.2 + (k % 3) * 0.2, 0.5 + (k // 3) * 0.2, 0.5)), 0.09, renk, seg=10)
    # tabelalar ve tavan lambaları
    for x, renk in ((-4.2, (220, 60, 50)), (0.0, (60, 120, 190))):
        kutu("reyon", O + Vector((x, 2.7, 3.45)), (1.6, 0.04, 0.35), renk, pah=0.02)
        kutu("reyonyazi", O + Vector((x, 2.67, 3.45)), (1.1, 0.01, 0.08), (250, 250, 250), pah=0)
    for x in (-3.5, 0.5, 4.0):
        kutu("tavanlamba", O + Vector((x, 1.0, 4.45)), (2.2, 0.35, 0.05), (250, 252, 248), pah=0.01, isik=4.0)


def m_malikane(O):
    """Zengin evi / malikâne salonu: mermer dama zemin, altın pervazlı yüksek duvar, kristal avize, şömine,
    kadife perdeli uzun pencereler, altın çerçeveli portreler, kırmızı halı, kaideli vazolar, kadife koltuk."""
    import random
    r = random.Random(51)
    altin = (215, 175, 80)
    _oda(O, (238, 228, 205), (235, 232, 225), yuk=7.0, tema={"zemin": ("dama", (240, 238, 232), (60, 58, 62), 1.0),
                                                            "duvar": ("serit", (240, 230, 208), (232, 220, 196), 0.7),
                                                            "lambri": ((205, 190, 160), 1.4), "pervaz": altin})
    # şömine (arka orta): mermer çerçeve, koyu ağız, içinde turuncu ateş
    kutu("somine", O + Vector((0, 2.75, 0.85)), (2.4, 0.4, 1.7), (232, 228, 220), pah=0.05, puruz=0.3)
    kutu("sominerafi", O + Vector((0, 2.65, 1.75)), (2.7, 0.55, 0.12), (225, 220, 212), pah=0.03, puruz=0.3)
    kutu("sominegiz", O + Vector((0, 2.54, 0.6)), (1.3, 0.05, 1.0), (30, 26, 28), pah=0.02)
    for k in range(3):                       # kütükler
        silindir("kutuk", O + Vector((-0.25 + k * 0.25, 2.5, 0.16)), 0.07, 0.5, (90, 55, 35),
                 don=(0, math.radians(90), math.radians(20 * (k - 1))))
    for k in range(7):                       # alevler: dipte turuncu, uçta sarı sivri diller
        x = -0.36 + k * 0.12
        h_ = 0.35 + 0.22 * math.sin(k * 2.1 + 0.5) ** 2
        silindir("ates", O + Vector((x, 2.5, 0.22 + h_ / 2)), 0.09, h_, (255, 110 + 15 * (k % 3), 30), r2=0.0,
                 seg=10, isik=7.0)
        silindir("atesic", O + Vector((x, 2.46, 0.2 + h_ * 0.35)), 0.05, h_ * 0.6, (255, 220, 110), r2=0.0,
                 seg=8, isik=9.0)
    for x in (-0.9, 0.9):                    # şamdanlar
        silindir("samdan", O + Vector((x, 2.6, 1.95)), 0.05, 0.3, altin, metal=0.7, puruz=0.3)
        kure("mum", O + Vector((x, 2.6, 2.16)), 0.035, (255, 220, 140), seg=8, isik=5.0)
    # şöminenin üstünde büyük portre
    kutu("portrecer", O + Vector((0, 2.86, 3.3)), (1.6, 0.06, 2.0), altin, pah=0.05, metal=0.6, puruz=0.3)
    kutu("portre", O + Vector((0, 2.83, 3.3)), (1.3, 0.02, 1.7), (70, 55, 50), pah=0)
    kure("portrekafa", O + Vector((0, 2.81, 3.55)), 0.3, (225, 200, 175), olcek=(1, 0.15, 1.15), seg=16)
    kutu("portregovde", O + Vector((0, 2.81, 2.85)), (0.8, 0.01, 0.7), (40, 45, 70), pah=0.1)
    # uzun pencereler + kadife perdeler (sağ ve sol)
    for x in (-4.6, 4.6):
        _pencere(O, x, 3.0, 1.6, 3.6)
        for s_ in (-1, 1):
            kutu("perde", O + Vector((x + s_ * 1.05, 2.7, 3.1)), (0.45, 0.12, 4.6), (140, 25, 40), pah=0.08, doku=0.2)
        kutu("perdeust", O + Vector((x, 2.68, 5.35)), (2.7, 0.15, 0.4), (125, 20, 35), pah=0.05)
        kutu("perdekorniş", O + Vector((x, 2.6, 5.6)), (2.9, 0.08, 0.08), altin, pah=0.02, metal=0.6)
    # yan duvar portreleri
    for x in (-2.5, 2.5):
        kutu("kcer", O + Vector((x, 2.86, 3.2)), (0.9, 0.05, 1.1), altin, pah=0.04, metal=0.6, puruz=0.3)
        kutu("kresim", O + Vector((x, 2.84, 3.2)), (0.7, 0.02, 0.9), r.choice([(70, 100, 80), (90, 80, 120),
                                                                               (120, 90, 60)]), pah=0)
    # kristal avize (ortada, tavandan)
    av = O + Vector((0, 0.6, 5.6))
    silindir("avizezincir", av + Vector((0, 0, 0.8)), 0.02, 1.6, altin, metal=0.7)
    silindir("avizegovde", av, 0.18, 0.4, altin, r2=0.06, metal=0.7, puruz=0.3)
    for kat, (rr, z) in enumerate(((0.9, -0.15), (0.6, 0.25))):
        for k in range(10 - kat * 3):
            a = 2 * math.pi * k / (10 - kat * 3)
            p = av + Vector((math.cos(a) * rr, math.sin(a) * rr, z))
            kure("aviZemum", p + Vector((0, 0, 0.12)), 0.05, (255, 235, 180), seg=8, isik=6.0)
            kure("kristal", p - Vector((0, 0, 0.12)), 0.045, (235, 245, 255), olcek=(1, 1, 1.8), seg=8, puruz=0.05,
                 isik=0.8)
    # kırmızı halı (önde) ve kaideli vazolar
    kutu("halikenar", O + Vector((0, 0.2, 0.012)), (4.5, 3.5, 0.016), altin, pah=0)
    kutu("hali", O + Vector((0, 0.2, 0.02)), (4.2, 3.2, 0.016), (150, 30, 40), pah=0)
    for x in (-3.3, 3.3):
        silindir("kaide", O + Vector((x, 2.3, 0.55)), 0.22, 1.1, (240, 238, 232), puruz=0.3)
        silindir("vazo", O + Vector((x, 2.3, 1.35)), 0.2, 0.5, (40, 70, 140), r2=0.12, puruz=0.2)
        for k in range(5):
            kure("vazocicek", O + Vector((x + 0.1 * math.cos(k * 1.3), 2.3 + 0.08 * math.sin(k * 1.3), 1.7 + 0.05 * k % 2)),
                 0.09, r.choice([(250, 250, 250), (235, 120, 140), (250, 210, 120)]), seg=10)
    # kadife koltuk (sağ önde)
    kutu("koltuk", O + Vector((5.4, 1.2, 0.45)), (2.2, 0.9, 0.5), (130, 25, 40), pah=0.12, doku=0.15)
    kutu("koltuksirt", O + Vector((5.4, 1.6, 1.0)), (2.2, 0.25, 0.9), (130, 25, 40), pah=0.12, doku=0.15)
    for s_ in (-1, 1):
        kutu("koltukkol", O + Vector((5.4 + s_ * 1.05, 1.25, 0.8)), (0.25, 0.85, 0.5), (120, 22, 36), pah=0.1)
    _aplik(O, -1.6, 3.0)
    _aplik(O, 1.6, 3.0)


def m_restoran(O):
    """Şık restoran: koyu ahşap lambri, sıcak aplikler, beyaz örtülü masalar, mumlar, kadehler, tabaklar,
    arka duvarda şişe rafı, sarkan lambalar, gece şehir manzaralı pencere."""
    import random
    r = random.Random(61)
    ahsap = (110, 70, 45)
    _oda(O, (120, 40, 45), (90, 60, 42), yuk=5.0, tema={"zemin": ("serit", (100, 68, 46), (88, 58, 40), 0.3),
                                                       "duvar": ("serit", (125, 42, 48), (112, 36, 42), 0.45),
                                                       "lambri": (ahsap, 1.3), "pervaz": (200, 160, 80)})
    # arka duvar: şişe rafı (orta)
    kutu("rafarka", O + Vector((0, 2.84, 2.4)), (3.2, 0.05, 2.2), (70, 45, 30), pah=0)
    for kat in range(3):
        z = 1.55 + kat * 0.7
        kutu("raf", O + Vector((0, 2.7, z)), (3.2, 0.3, 0.04), (150, 110, 70), pah=0.005)
        for k in range(13):
            renk = r.choice([(40, 80, 50), (90, 30, 40), (180, 150, 80), (40, 40, 60)])
            silindir("sise", O + Vector((-1.45 + k * 0.24, 2.7, z + 0.17)), 0.045, 0.3, renk, puruz=0.15, isik=0.15)
            silindir("siseboyun", O + Vector((-1.45 + k * 0.24, 2.7, z + 0.38)), 0.018, 0.12, renk, puruz=0.15)
    kutu("rafisik", O + Vector((0, 2.6, 3.65)), (3.2, 0.1, 0.04), (255, 210, 140), pah=0, isik=4.0)
    # gece manzaralı pencereler (yanlarda)
    for x in (-4.3, 4.3):
        _pencere(O, x, 2.6, 1.8, 2.2)
        kutu("pgece", O + Vector((x, 2.83, 2.6)), (1.8, 0.02, 2.2), (25, 35, 70), pah=0, isik=0.3)
        for k in range(9):
            kure("sehirisik", O + Vector((x - 0.75 + k * 0.19, 2.81, 1.7 + (k * 7 % 5) * 0.2)), 0.025,
                 (255, 215, 140), seg=6, isik=5.0)
    for x in (-2.2, 2.2, -6.2, 6.2):
        _aplik(O, x, 2.7)
    # masalar: beyaz örtü, mum, tabaklar, kadehler
    for x, y in ((-3.3, 1.6), (3.3, 1.6), (-5.6, 0.4), (5.6, 0.4)):
        silindir("masa", O + Vector((x, y, 0.38)), 0.7, 0.76, (250, 250, 248), r2=0.68, seg=32)
        silindir("mum", O + Vector((x, y, 0.86)), 0.03, 0.18, (250, 245, 230))
        kure("alev", O + Vector((x, y, 0.99)), 0.025, (255, 200, 110), olcek=(1, 1, 1.8), seg=8, isik=8.0)
        for s_ in (-1, 1):
            silindir("tabak", O + Vector((x + s_ * 0.38, y, 0.775)), 0.17, 0.015, (255, 255, 255), puruz=0.2)
            silindir("kadeh", O + Vector((x + s_ * 0.3, y - 0.22, 0.88)), 0.035, 0.12, (220, 230, 240), r2=0.05,
                     puruz=0.05)
            silindir("kadehsap", O + Vector((x + s_ * 0.3, y - 0.22, 0.8)), 0.008, 0.08, (220, 230, 240), puruz=0.05)
            _sandalye(O, x + s_ * 0.95, y + 0.1, s_ * math.radians(80), (90, 55, 40))
    # sarkan lambalar
    for x in (-3.3, 0.0, 3.3):
        silindir("lambakablo", O + Vector((x, 1.2, 4.3)), 0.01, 1.4, (30, 30, 30))
        silindir("lamba", O + Vector((x, 1.2, 3.5)), 0.25, 0.25, (40, 35, 30), r2=0.06, metal=0.4)
        kure("lambaampul", O + Vector((x, 1.2, 3.38)), 0.09, (255, 215, 150), seg=10, isik=6.0)
    _bitki(O, -6.6, 2.3, 1.3)
    _bitki(O, 6.6, 2.3, 1.3)


def _koy_evi(O, x, y, gen, renk, cati=(175, 70, 50), tohum=0):
    """Köy evi: badanalı duvar, kırmızı kiremit beşik çatı, ahşap kapı, mavi çerçeveli pencereler, saksılı sundurma."""
    yuk = 2.6
    kutu("koyev", O + Vector((x, y + 1.6, yuk / 2)), (gen, 3.2, yuk), renk, pah=0.06, puruz=0.9, doku=0.2)
    for s_ in (-1, 1):                       # beşik çatı: iki eğik kiremit levha
        kutu("cati", O + Vector((x, y + 1.6 + s_ * 0.95, yuk + 0.62)), (gen + 0.6, 2.25, 0.14), cati,
             don=(s_ * math.radians(33), 0, 0), pah=0.03, doku=0.3)
    kutu("catiust", O + Vector((x, y + 1.6, yuk + 1.25)), (gen + 0.65, 0.2, 0.12), tuple(int(c * 0.8) for c in cati),
         pah=0.03)
    kutu("baca", O + Vector((x + gen * 0.3, y + 2.3, yuk + 1.3)), (0.4, 0.4, 0.9), (190, 180, 170), pah=0.03)
    kutu("koykapi", O + Vector((x - gen * 0.2, y - 0.02, 1.0)), (0.95, 0.08, 2.0), (125, 80, 45), pah=0.03, doku=0.3)
    kure("kapikolu", O + Vector((x - gen * 0.2 + 0.3, y - 0.08, 1.0)), 0.04, (210, 180, 90), seg=8)
    for px in (x + gen * 0.15, x + gen * 0.36):
        if px + 0.4 > x + gen / 2:
            continue
        kutu("pcerceve", O + Vector((px, y - 0.03, 1.55)), (0.8, 0.06, 0.9), (60, 110, 170), pah=0.02)
        kutu("pcam", O + Vector((px, y - 0.06, 1.55)), (0.6, 0.02, 0.7), (180, 215, 240), pah=0, isik=0.5, puruz=0.1)
        kutu("pkanat", O + Vector((px, y - 0.07, 1.55)), (0.04, 0.02, 0.7), (60, 110, 170), pah=0)
        kutu("saksilik", O + Vector((px, y - 0.18, 1.05)), (0.85, 0.22, 0.1), (125, 80, 45), pah=0.01)
        for k in range(3):
            silindir("pencsaksi", O + Vector((px - 0.25 + k * 0.25, y - 0.18, 1.18)), 0.07, 0.14, (200, 110, 70),
                     r2=0.055)
            kure("sardunya", O + Vector((px - 0.25 + k * 0.25, y - 0.18, 1.33)), 0.1,
                 [(220, 50, 60), (240, 120, 150), (230, 60, 70)][(k + tohum) % 3], seg=10)


def m_koy(O):
    """Anadolu köyü: çimen ve toprak yol, badanalı kiremit çatılı evler, ahşap çit, saman balyası, kuyu, tavuklar,
    arkada tepeler ve ağaçlar."""
    import random
    r = random.Random(71)
    _zemin(O, (120, 165, 80), doku=0.4)
    _dokuntu(O, (-9, 9, -3, 7), 120, 21, cimen=True)
    kutu("koyyolu", O + Vector((0, 1.5, 0.012)), (30, 2.6, 0.02), (175, 145, 105), pah=0, doku=0.45)
    _koy_evi(O, -4.2, 5.0, 4.2, (246, 242, 232), tohum=0)
    _koy_evi(O, 3.4, 6.2, 4.6, (238, 226, 200), cati=(165, 80, 55), tohum=1)
    _koy_evi(O, 10.5, 7.0, 4.0, (246, 242, 232), tohum=2)
    _koy_evi(O, -11.0, 6.5, 4.0, (235, 220, 195), cati=(160, 75, 50), tohum=3)
    # ahşap çit (yolun arkası)
    for i in range(-14, 15):
        x = i * 0.55
        if -0.8 < x - 0.3 < 0.8:              # bahçe kapısı boşluğu
            continue
        kutu("citdirek", O + Vector((x, 3.4, 0.5)), (0.09, 0.09, 1.0), (140, 100, 60), pah=0.02, doku=0.3)
    for z in (0.45, 0.8):
        kutu("citlata", O + Vector((-4.3, 3.4, z)), (8.8, 0.05, 0.08), (150, 108, 65), pah=0.01)
        kutu("citlata", O + Vector((4.9, 3.4, z)), (8.6, 0.05, 0.08), (150, 108, 65), pah=0.01)
    # saman balyaları (sağ önde)
    for x, y, z in ((5.6, 2.4, 0.4), (6.6, 2.5, 0.4), (6.1, 2.45, 1.05)):
        kutu("saman", O + Vector((x, y, z)), (0.95, 0.75, 0.65), (225, 190, 95), pah=0.12, doku=0.5)
        for s_ in (-1, 1):
            kutu("samanip", O + Vector((x + s_ * 0.22, y - 0.38, z)), (0.04, 0.01, 0.66), (150, 110, 60), pah=0)
    # taş kuyu (sol önde)
    silindir("kuyu", O + Vector((-6.0, 2.2, 0.45)), 0.65, 0.9, (165, 160, 150), seg=20, doku=0.4)
    silindir("kuyusu", O + Vector((-6.0, 2.2, 0.88)), 0.5, 0.04, (40, 60, 70), seg=20)
    for s_ in (-1, 1):
        kutu("kuyudirek", O + Vector((-6.0 + s_ * 0.6, 2.2, 1.35)), (0.08, 0.08, 1.3), (120, 85, 50), pah=0.01)
        kutu("kuyucati", O + Vector((-6.0, 2.2 + s_ * 0.35, 2.15)), (1.5, 0.8, 0.07), (170, 75, 50),
             don=(s_ * math.radians(30), 0, 0), pah=0.02)
    silindir("kuyumil", O + Vector((-6.0, 2.2, 1.75)), 0.05, 1.2, (110, 80, 50), don=(0, math.radians(90), 0))
    silindir("kova", O + Vector((-5.2, 1.9, 0.18)), 0.15, 0.32, (150, 155, 165), r2=0.12, metal=0.5)
    # tavuklar (yolda, gelişigüzel)
    for i in range(5):
        x, y = r.uniform(-3.5, 4.5), r.uniform(0.6, 2.6)
        if abs(x) < 1.6 and y < 1.5:
            x += 2.5
        don = r.uniform(0, 2 * math.pi)
        k = bos("tavuk", O + Vector((x, y, 0)))
        k.rotation_euler = (0, 0, don)
        renk = r.choice([(245, 242, 235), (175, 95, 45), (200, 140, 70)])
        kure("tgovde", (0, 0, 0.22), 0.15, renk, k, (1.3, 0.9, 0.9), seg=14)
        kure("tkuyruk", (-0.2, 0, 0.32), 0.08, renk, k, (0.8, 0.5, 1.2), seg=10)
        kure("tbas", (0.17, 0, 0.4), 0.08, renk, k, seg=12)
        kure("tibik", (0.27, 0, 0.39), 0.025, (240, 170, 40), k, (1.5, 0.8, 0.8), seg=8)
        kure("tibik2", (0.17, 0, 0.49), 0.035, (210, 40, 40), k, (1.2, 0.5, 1.0), seg=8)
        for s_ in (-1, 1):
            silindir("tbacak", (0, s_ * 0.05, 0.05), 0.012, 0.12, (240, 170, 40), k)
    # arkada ağaçlar ve tepeler
    for x, y, s in ((-7.5, 8.5, 1.6), (0.0, 10.5, 1.8), (7.0, 10.0, 1.5), (-1.5, 7.8, 1.2), (13.5, 9.5, 1.7)):
        _agac(O, x, y, s)
    for x, y, rr, renk in ((-18, 32, 14, (110, 150, 95)), (6, 38, 17, (100, 140, 90)), (26, 33, 13, (115, 155, 100))):
        kure("tepe", O + Vector((x, y, -rr * 0.55)), rr, renk, olcek=(1.6, 1.0, 1.0), seg=32, puruz=0.95)
    _orman(O, (-24, 24, 13, 30), 30, 29, tipler=("mese", "kayin", "cam3"))
    _bulutlar(O)


def _semsiye(O, x, y, renk1, renk2, aci=0.0):
    """Çizgili plaj şemsiyesi: direk + 8 dilimli koni."""
    silindir("sdirek", O + Vector((x, y, 1.15)), 0.035, 2.3, (235, 235, 230), don=(0, aci, 0))
    k = bos("semsiye", O + Vector((x + math.sin(aci) * 1.1, y, 2.25)))
    k.rotation_euler = (0, aci, 0)
    ob = silindir("skoni", (0, 0, 0.0), 1.15, 0.38, renk1, k, r2=0.04, seg=16, puruz=0.6)
    for i in range(8):
        a = i * math.pi / 4
        kutu("sserit", (math.cos(a) * 0.55, math.sin(a) * 0.55, 0.02), (1.0, 0.3, 0.02), renk2, k,
             don=(0, -math.radians(18), a), pah=0)
    kure("stepe", (0, 0, 0.22), 0.06, (235, 235, 230), k, seg=10)
    return ob


def _sezlong(O, x, y, renk, don_z=0.0):
    k = bos("sezlong", O + Vector((x, y, 0)))
    k.rotation_euler = (0, 0, don_z)
    kutu("sz_oturak", (0, 0, 0.32), (0.6, 1.3, 0.05), renk, k, pah=0.02)
    kutu("sz_sirt", (0, 0.78, 0.55), (0.6, 0.55, 0.05), renk, k, don=(math.radians(-55), 0, 0), pah=0.02)
    for sx in (-0.27, 0.27):
        for sy in (-0.55, 0.45):
            silindir("sz_ayak", (sx, sy, 0.16), 0.025, 0.32, (240, 240, 240), k)


def _palmiye(O, x, y, olcek=1.0, egim=0.18):
    k = bos("palmiye", O + Vector((x, y, 0)))
    k.scale = (olcek, olcek, olcek)
    z, dx = 0.0, 0.0
    for i in range(9):                    # hafif eğik, boğumlu gövde
        silindir("pgovde", (dx, 0, z + 0.25), 0.16 - i * 0.008, 0.52, (150, 112, 70) if i % 2 else (135, 98, 60), k,
                 don=(0, egim, 0), seg=10)
        z += 0.48
        dx += math.sin(egim) * 0.5
    kure("phindistan", (dx, -0.1, z - 0.1), 0.12, (95, 70, 40), k, seg=10)
    for j in range(7):                    # sarkık yapraklar
        a = j * 2 * math.pi / 7
        for t_ in range(4):
            u = (t_ + 1) / 4
            kure("pyaprak", (dx + math.cos(a) * 1.1 * u, math.sin(a) * 1.1 * u, z + 0.15 - 0.9 * u * u),
                 0.32 - 0.05 * t_, (60 + 10 * (j % 2), 145, 70), k, (1.5, 0.45, 0.12), seg=10,
                 don=(0, 0.5 * u, a))


def m_plaj(O):
    """Yazlık plaj: kum, köpüklü kıyı, masmavi deniz, çizgili şemsiyeler, şezlonglar, havlular, palmiyeler, güneş."""
    import random
    r = random.Random(37)
    _zemin(O, (236, 214, 165), doku=0.45)
    for _ in range(60):                   # kumda küçük tümsekler ve deniz kabukları
        x, y = r.uniform(-9, 9), r.uniform(-2, 5.5)
        if abs(x) < 1.6 and -0.6 < y < 0.6:
            continue
        if r.random() < 0.7:
            kure("kum", O + Vector((x, y, 0.0)), r.uniform(0.1, 0.3), (226, 202, 152), olcek=(1.6, 1.0, 0.18), seg=10,
                 puruz=1.0)
        else:
            kure("kabuk", O + Vector((x, y, 0.02)), 0.05, r.choice([(250, 235, 225), (240, 180, 150)]),
                 olcek=(1.0, 0.8, 0.4), seg=8)
    # deniz: kıyıda açık turkuaz, açıkta koyu mavi; kıyıda köpük şeridi
    kutu("deniz", O + Vector((0, 34, -0.02)), (120, 56, 0.06), (40, 120, 185), pah=0, puruz=0.15)
    kutu("sig", O + Vector((0, 8.6, -0.01)), (120, 3.2, 0.05), (80, 190, 205), pah=0, puruz=0.15)
    for i, yy in enumerate((7.05, 7.3, 9.6, 12.5)):
        for k_ in range(14):
            kure("kopuk", O + Vector((-24 + k_ * 3.6 + r.uniform(-0.8, 0.8) + i, yy + r.uniform(-0.1, 0.1), 0.02)),
                 r.uniform(0.6, 1.1) if i < 2 else 0.5, (248, 250, 250), olcek=(2.6, 0.12, 0.04), seg=10)
    # şemsiyeler, şezlonglar, havlular
    renkler = [((230, 70, 60), (250, 248, 240)), ((40, 120, 200), (250, 248, 240)), ((245, 190, 50), (240, 90, 60))]
    for (x, y), (r1, r2) in zip(((-4.6, 3.6), (4.4, 3.8), (-9.0, 5.0), (9.5, 5.2)), renkler + [renkler[0]]):
        _semsiye(O, x, y, r1, r2, r.uniform(-0.12, 0.12))
        _sezlong(O, x + 0.9, y - 0.3, (245, 245, 240) if r1[0] > 200 else (60, 140, 200), r.uniform(-0.3, 0.3))
    for x, y, c1, c2 in ((-2.8, 2.6, (230, 70, 110), (250, 220, 90)), (2.6, 2.4, (70, 160, 220), (250, 250, 245))):
        for j in range(5):
            kutu("havlu", O + Vector((x, y - 0.7 + j * 0.3, 0.012)), (1.0, 0.3, 0.012), c1 if j % 2 else c2, pah=0,
                 don=(0, 0, 0.15))
    # plaj topu, kova ve kürek, kumdan kale
    top = bos("plajtopu", O + Vector((-1.9, 1.3, 0.22)))
    for i in range(6):
        kure("tdilim", (0, 0, 0), 0.22, [(230, 50, 50), (250, 250, 250), (40, 110, 220), (250, 250, 250),
                                         (250, 200, 40), (250, 250, 250)][i], top, (1.0, 0.18 + 0.0 * i, 1.0), seg=16,
             don=(0, 0, i * math.pi / 6))
    kure("ttop", (0, 0, 0), 0.215, (250, 250, 250), top, seg=16)
    silindir("kova", O + Vector((3.4, 1.4, 0.16)), 0.15, 0.3, (40, 150, 220), r2=0.12)
    for i, (dx, h) in enumerate(((0, 0.5), (0.35, 0.35), (-0.35, 0.35))):
        silindir("kale", O + Vector((5.3 + dx, 2.0, h / 2)), 0.17, h, (220, 190, 135), r2=0.15, seg=12, puruz=1.0)
    # palmiyeler, güneş, martılar, ufukta yelkenli
    for x, y, sc, eg in ((-7.2, 6.6, 1.25, 0.22), (7.8, 6.8, 1.15, -0.2), (-12.5, 7.5, 1.4, 0.15)):
        _palmiye(O, x, y, sc, eg)
    kure("gunes", O + Vector((7.5, 60, 22)), 3.2, (255, 240, 170), seg=24, isik=3.0)
    for x, z in ((-3.0, 7.5), (-1.8, 8.1), (4.5, 7.0)):
        for s_ in (-1, 1):
            kutu("marti", O + Vector((x + s_ * 0.22, 14, z + 0.06)), (0.45, 0.02, 0.05), (250, 250, 250),
                 don=(0, s_ * math.radians(20), 0), pah=0)
    kutu("tekne", O + Vector((-14, 40, 0.3)), (2.4, 0.8, 0.5), (250, 250, 250), pah=0.2)
    silindir("yelkendirek", O + Vector((-14, 40, 2.0)), 0.05, 3.2, (230, 230, 230))
    kutu("yelken", O + Vector((-13.4, 40, 2.1)), (1.1, 0.03, 2.6), (252, 252, 250), don=(0, math.radians(-8), 0), pah=0)
    _bulutlar(O)


def m_insaat(O):
    """Şantiye: toprak zemin, arkada kolon ve döşemeleriyle yarım beton bina, iskele, kule vinç, tuğla paletleri,
    çimento torbaları, el arabası, kum yığını, turuncu dubalar ve kırmızı-beyaz bariyer."""
    import random
    r = random.Random(53)
    _zemin(O, (168, 140, 105), doku=0.5)
    for _ in range(40):                    # toprakta taşlar
        x, y = r.uniform(-9, 9), r.uniform(-2, 4)
        if abs(x) < 1.6 and -0.6 < y < 0.6:
            continue
        kure("tas", O + Vector((x, y, 0.03)), r.uniform(0.05, 0.16), r.choice([(175, 165, 150), (160, 148, 130)]),
             olcek=(1.3, 1.0, 0.5), seg=8, puruz=1.0)
    # yarım bina: 3 kat, kolonlar, döşemeler, bir kısmı tuğla duvarla örülmüş
    gri = (178, 176, 170)
    for kat in range(3):
        z = kat * 3.0
        kutu("doseme", O + Vector((0, 9.5, z + 3.0)), (14.4, 5.4, 0.28), gri, pah=0.02, doku=0.35)
        for x in (-6.8, -3.4, 0, 3.4, 6.8):
            for y in (7.0, 12.0):
                kutu("kolon", O + Vector((x, y, z + 1.5)), (0.45, 0.45, 3.0), gri, pah=0.02, doku=0.35)
    for x0, x1, kat in ((-6.8, -3.4, 0), (-3.4, 0, 0), (3.4, 6.8, 0), (-6.8, -3.4, 1)):
        for zz in range(10):
            kutu("tugladuvar", O + Vector(((x0 + x1) / 2, 7.05, kat * 3.0 + 0.15 + zz * 0.29)),
                 (x1 - x0 - 0.45, 0.25, 0.26), (190, 95, 65) if zz % 2 else (178, 88, 60), pah=0.01, doku=0.5)
    for x in (-6.8, -3.4, 0, 3.4, 6.8):    # en üstte çıkan inşaat demirleri
        for dx in (-0.12, 0.12):
            silindir("demir", O + Vector((x + dx, 7.0, 9.55)), 0.02, 1.1, (120, 75, 55), metal=0.4)
    # iskele (binanın önü): borular + tahtalar
    for x in (-7.5, -5.0, -2.5, 0.0, 2.5, 5.0, 7.5):
        silindir("iskboru", O + Vector((x, 6.2, 4.5)), 0.045, 9.0, (110, 115, 125), metal=0.6)
    for z in (1.5, 4.5, 7.5):
        silindir("iskyatay", O + Vector((0, 6.2, z + 0.9)), 0.035, 15.0, (110, 115, 125),
                 don=(0, math.radians(90), 0), metal=0.6)
        kutu("isktahta", O + Vector((0, 6.4, z)), (15.0, 0.55, 0.06), (190, 150, 90), pah=0.01, doku=0.4)
    # kule vinç (sağ arkada)
    sari = (245, 190, 30)
    kutu("vinckule", O + Vector((11.5, 14.0, 9.0)), (0.9, 0.9, 18.0), sari, pah=0.02)
    for z in range(1, 18, 2):              # kule kafes çaprazları
        for s_ in (-1, 1):
            kutu("vinccapraz", O + Vector((11.5, 13.53, z)), (1.25, 0.05, 0.08), (60, 60, 60),
                 don=(0, s_ * math.radians(45), 0), pah=0)
    kutu("vinckol", O + Vector((7.0, 14.0, 18.3)), (16.0, 0.8, 0.7), sari, pah=0.02)
    kutu("vinckarsi", O + Vector((15.0, 14.0, 18.0)), (2.4, 1.2, 1.2), (150, 150, 155), pah=0.05)
    kutu("vinckabin", O + Vector((11.5, 13.0, 17.4)), (1.1, 0.9, 1.0), (240, 240, 240), pah=0.05)
    silindir("vinchalat", O + Vector((2.0, 14.0, 13.0)), 0.025, 10.0, (40, 40, 40))
    kutu("vincyuk", O + Vector((2.0, 14.0, 7.6)), (2.2, 0.6, 0.5), (150, 90, 60), pah=0.03)
    # tuğla paletleri, çimento torbaları, kum yığını, el arabası
    for x, y in ((-5.2, 3.0), (-6.6, 3.2)):
        kutu("palet", O + Vector((x, y, 0.07)), (1.2, 1.0, 0.14), (175, 140, 90), pah=0.01, doku=0.4)
        for zz in range(4):
            kutu("tuglayigin", O + Vector((x, y, 0.27 + zz * 0.2)), (1.05, 0.9, 0.19),
                 (195, 98, 66) if zz % 2 else (185, 92, 62), pah=0.015, doku=0.6)
    for i in range(6):
        x = 4.0 + (i % 3) * 0.62
        z = 0.14 + (i // 3) * 0.26
        kutu("cimento", O + Vector((x, 2.6, z)), (0.58, 0.9, 0.26), (225, 222, 210), pah=0.09, doku=0.3)
        kutu("cimentoyazi", O + Vector((x, 2.14, z + 0.02)), (0.36, 0.01, 0.1), (200, 60, 50), pah=0)
    kure("kum", O + Vector((7.0, 4.0, -0.3)), 1.6, (205, 180, 130), olcek=(1.3, 1.0, 0.75), seg=24, puruz=1.0,
         doku=0.5)
    ea = bos("elarabasi", O + Vector((-3.2, 1.6, 0)))
    ea.rotation_euler = (0, 0, math.radians(25))
    kutu("eakasa", (0, 0, 0.55), (0.9, 0.65, 0.35), (60, 120, 70), ea, pah=0.06, metal=0.3)
    silindir("eateker", (0.52, 0, 0.22), 0.2, 0.1, (40, 40, 40), ea, don=(math.radians(90), 0, 0))
    for s_ in (-1, 1):
        silindir("eakol", (-0.55, s_ * 0.27, 0.55), 0.025, 0.8, (90, 90, 95), ea, don=(0, math.radians(80), 0),
                 metal=0.5)
        silindir("eaayak", (-0.25, s_ * 0.25, 0.2), 0.022, 0.4, (90, 90, 95), ea, metal=0.5)
    # dubalar, bariyer, uyarı tabelası
    for x, y in ((-2.0, -1.2), (2.2, -1.0), (5.5, 0.8), (-6.0, 0.6)):
        silindir("duba", O + Vector((x, y, 0.3)), 0.2, 0.6, (245, 110, 30), r2=0.04)
        silindir("dubaserit", O + Vector((x, y, 0.33)), 0.125, 0.1, (250, 250, 250), r2=0.11)
        kutu("dubataban", O + Vector((x, y, 0.02)), (0.45, 0.45, 0.04), (40, 40, 40), pah=0.01)
    for i in range(10):
        x = -9.5 + i * 2.1
        kutu("bariyer", O + Vector((x, 5.2, 0.55)), (2.0, 0.08, 0.3), (220, 45, 40) if i % 2 else (245, 245, 240),
             pah=0.02)
        silindir("bariyerayak", O + Vector((x - 0.9, 5.2, 0.35)), 0.03, 0.7, (80, 80, 80))
    kutu("tabela", O + Vector((-8.5, 5.15, 1.6)), (1.6, 0.05, 1.1), (245, 200, 40), pah=0.02)
    kutu("tabelaserit", O + Vector((-8.5, 5.12, 1.6)), (1.3, 0.01, 0.18), (30, 30, 30), pah=0)
    _bulutlar(O)



def _luks_araba(O, x, y, renk, don=0.0):
    """Parlak spor araba: alçak gövde, cam tavan, krom jantlar, yanan farlar (galeri vitrini için)."""
    k = bos("luksaraba", O + Vector((x, y, 0)))
    k.rotation_euler = Euler((0, 0, don))
    kutu("govde", (0, 0, 0.55), (1.95, 4.5, 0.55), renk, k, pah=0.22, puruz=0.12, metal=0.55)
    kutu("burun", (0, 1.75, 0.5), (1.9, 1.0, 0.4), renk, k, pah=0.2, puruz=0.12, metal=0.55)
    kutu("kabin", (0, -0.25, 1.0), (1.6, 2.0, 0.5), renk, k, pah=0.24, puruz=0.12, metal=0.55)
    kutu("cam", (0, -0.25, 1.02), (1.63, 1.85, 0.4), (25, 32, 42), k, pah=0.2, puruz=0.04, metal=0.3)
    kutu("izgara", (0, 2.25, 0.45), (1.2, 0.04, 0.16), (25, 25, 28), k, pah=0.02)
    for sx in (-0.65, 0.65):
        kure("far", (sx, 2.22, 0.62), 0.12, (255, 250, 235), k, olcek=(1.4, 0.4, 0.6), seg=12, isik=6.0)
        kure("stop", (sx, -2.25, 0.66), 0.1, (230, 30, 30), k, olcek=(1.6, 0.4, 0.5), seg=10, isik=3.0)
    for sx in (-1, 1):
        for sy in (-1.4, 1.45):
            silindir("lastik", (sx * 0.92, sy, 0.38), 0.38, 0.27, (22, 22, 25), k, (0, math.radians(90), 0), puruz=0.8)
            silindir("jant", (sx * 1.06, sy, 0.38), 0.24, 0.02, (210, 212, 218), k, (0, math.radians(90), 0),
                     metal=0.95, puruz=0.15)
    return k


def m_galeri(O):
    """Araba galerisi (showroom): parlak koyu zemin, ışıklı podyumlarda iki lüks araba, fiyat standı,
    satış masası, tavanda spot ışıklar, arkada büyük logo panosu."""
    _oda(O, (226, 228, 232), (70, 72, 78), yuk=6.0, tema={"zemin": ("dama", (58, 60, 66), (46, 48, 54), 1.2),
                                                         "duvar": ("serit", (232, 234, 238), (220, 223, 228), 1.1),
                                                         "pervaz": (190, 195, 205)})
    for x, y, renk in ((-2.5, 1.7, (200, 25, 30)), (2.7, 1.9, (25, 28, 34))):   # dar dikey kadraja girsin
        silindir("podyum", O + Vector((x, y, 0.06)), 2.4, 0.12, (235, 236, 240), puruz=0.25, metal=0.2)
        silindir("podyumisik", O + Vector((x, y, 0.125)), 2.42, 0.02, (205, 225, 255), isik=1.2)
        _luks_araba(O, x, y, renk, don=math.radians(90 + (-15 if x < 0 else 15)))
        kutu("fiyatstand", O + Vector((x + (-2.0 if x < 0 else 2.0), 0.4, 0.6)), (0.05, 0.05, 1.2), (60, 62, 68),
             pah=0, metal=0.6)
        kutu("fiyatpano", O + Vector((x + (-2.0 if x < 0 else 2.0), 0.4, 1.25)), (0.55, 0.04, 0.38),
             (250, 250, 250), pah=0.02)
        kutu("fiyatserit", O + Vector((x + (-2.0 if x < 0 else 2.0), 0.38, 1.36)), (0.5, 0.01, 0.08),
             (200, 25, 30), pah=0)
    # arka duvarda büyük logo panosu
    kutu("logopano", O + Vector((0, 2.86, 3.6)), (5.0, 0.06, 1.2), (28, 30, 36), pah=0.04, puruz=0.3)
    kutu("logoserit", O + Vector((0, 2.82, 3.25)), (4.6, 0.02, 0.06), (215, 175, 80), pah=0, metal=0.6, isik=1.2)
    kure("amblem", O + Vector((-1.7, 2.8, 3.62)), 0.36, (235, 235, 240), olcek=(1, 0.08, 1), seg=24, isik=1.3)
    kure("amblemic", O + Vector((-1.7, 2.77, 3.62)), 0.24, (28, 30, 36), olcek=(1, 0.08, 1), seg=24)
    for i, gw in enumerate((0.24, 0.2, 0.26, 0.2, 0.24, 0.22, 0.2)):      # yazı gibi dar harfler
        kutu("logoharf", O + Vector((-1.05 + i * 0.36, 2.82, 3.66)), (gw, 0.02, 0.36), (235, 235, 240), pah=0.03,
             isik=1.5)
    # satış masası + ekran (arka orta, yüzü kapatmayacak kadar geride)
    kutu("satismasa", O + Vector((5.6, 2.35, 0.5)), (2.4, 0.8, 1.0), (245, 245, 248), pah=0.06, puruz=0.3)
    kutu("masaust", O + Vector((5.6, 2.35, 1.02)), (2.5, 0.85, 0.05), (30, 32, 38), pah=0.01, puruz=0.2)
    kutu("ekran", O + Vector((6.1, 2.5, 1.32)), (0.6, 0.03, 0.4), (25, 25, 30), pah=0.01)
    kutu("ekranisik", O + Vector((6.1, 2.48, 1.32)), (0.54, 0.01, 0.34), (120, 170, 230), pah=0, isik=1.5)
    _bitki(O, -6.3, 2.4, 1.2)
    _bitki(O, 6.3, 2.4, 1.2)
    for x in (-4.5, -1.5, 1.5, 4.5):          # tavan spotları
        for y in (-1.0, 1.6):
            silindir("spot", O + Vector((x, y, 5.92)), 0.16, 0.08, (255, 248, 230), isik=6.0)


def m_otel(O):
    """Otel lobisi: mermer zemin, ahşap ve altın resepsiyon bankosu, zil, anahtar dolabı, avize, koltuklar,
    bavul arabası, büyük saksılar, arkada ışıklı otel tabelası."""
    altin = (215, 175, 80)
    _oda(O, (226, 214, 190), (232, 228, 220), yuk=6.5, tema={"zemin": ("dama", (236, 232, 224), (150, 130, 110), 1.0),
                                                            "duvar": ("serit", (214, 196, 168), (204, 186, 158), 0.6),
                                                            "lambri": ((120, 80, 55), 1.2), "pervaz": altin})
    # resepsiyon bankosu (arka orta)
    kutu("banko", O + Vector((0, 2.1, 0.6)), (4.2, 0.9, 1.2), (110, 70, 48), pah=0.05, puruz=0.4, doku=0.1)
    kutu("bankoust", O + Vector((0, 2.05, 1.23)), (4.4, 1.05, 0.07), (235, 230, 222), pah=0.02, puruz=0.2)
    kutu("bankoserit", O + Vector((0, 1.64, 0.95)), (4.2, 0.02, 0.06), altin, pah=0, metal=0.7)
    silindir("zil", O + Vector((1.2, 1.85, 1.3)), 0.09, 0.07, altin, r2=0.03, metal=0.85, puruz=0.2)
    kure("zilbas", O + Vector((1.2, 1.85, 1.36)), 0.02, altin, seg=8, puruz=0.2)
    kutu("defter", O + Vector((-1.0, 1.9, 1.28)), (0.5, 0.35, 0.03), (130, 30, 40), pah=0.01)
    kutu("lamba_ayak", O + Vector((-1.7, 2.2, 1.45)), (0.05, 0.05, 0.4), altin, pah=0, metal=0.7)
    silindir("abajur", O + Vector((-1.7, 2.2, 1.72)), 0.2, 0.22, (250, 235, 200), r2=0.13, isik=2.5)
    # arkada anahtar dolabı ve tabela
    kutu("dolap", O + Vector((0, 2.86, 2.6)), (2.6, 0.06, 1.3), (95, 60, 40), pah=0.03)
    for i in range(4):
        for j in range(8):
            kutu("goz", O + Vector((-1.12 + j * 0.32, 2.82, 2.15 + i * 0.3)), (0.26, 0.02, 0.24), (70, 42, 28), pah=0)
            if (i * 8 + j) % 3:
                kutu("anahtar", O + Vector((-1.12 + j * 0.32, 2.8, 2.12 + i * 0.3)), (0.03, 0.01, 0.1), altin,
                     pah=0, metal=0.8)
    kutu("tabela", O + Vector((0, 2.86, 4.2)), (3.2, 0.06, 0.7), (30, 26, 24), pah=0.03)
    for i, gw in enumerate((0.2, 0.22, 0.18, 0.22, 0.2)):        # yazı gibi dar harfler
        kutu("tabelaharf", O + Vector((-0.6 + i * 0.3, 2.82, 4.2)), (gw, 0.02, 0.34), altin, pah=0.03, isik=1.6)
    for x in (-1.2, 1.2):
        kutu("yildiz", O + Vector((x, 2.82, 4.2)), (0.14, 0.02, 0.14), altin, don=(0, math.radians(45), 0), pah=0,
             isik=1.4)
    # avize
    av = O + Vector((0, 0.6, 5.1))
    silindir("avizezincir", av + Vector((0, 0, 0.75)), 0.02, 1.5, altin, metal=0.7)
    silindir("avizegovde", av, 0.16, 0.35, altin, r2=0.05, metal=0.7, puruz=0.3)
    for k in range(8):
        a = k * math.pi / 4
        kure("avizelamba", av + Vector((0.6 * math.cos(a), 0.6 * math.sin(a), -0.15)), 0.08, (255, 228, 170),
             seg=10, isik=5.0)
    silindir("avizehalka", av + Vector((0, 0, -0.2)), 0.6, 0.04, altin, metal=0.7, puruz=0.3)
    # yanlarda koltuklar, bavul arabası, saksılar
    for x in (-5.0, 5.0):
        kutu("koltuk", O + Vector((x, 1.5, 0.38)), (1.8, 0.85, 0.5), (130, 28, 40), pah=0.12, puruz=0.7, doku=0.15)
        kutu("koltuksirt", O + Vector((x, 1.9, 0.8)), (1.8, 0.2, 0.7), (130, 28, 40), pah=0.1, puruz=0.7)
    b = bos("bavularaba", O + Vector((3.2, 1.1, 0)))
    kutu("taban", (0, 0, 0.12), (1.0, 0.6, 0.04), altin, b, pah=0.01, metal=0.8)
    for sx in (-0.48, 0.48):
        silindir("dikme", (sx, 0, 0.95), 0.025, 1.65, altin, b, metal=0.8)
    silindir("ust", (0, 0, 1.78), 0.025, 1.0, altin, b, (0, math.radians(90), 0), metal=0.8)
    kutu("bavul1", (-0.15, 0, 0.45), (0.5, 0.3, 0.62), (40, 60, 110), b, pah=0.06)
    kutu("bavul2", (0.25, 0, 0.36), (0.36, 0.26, 0.44), (150, 95, 55), b, pah=0.05)
    _bitki(O, -6.3, 2.4, 1.3)
    _bitki(O, 6.3, 2.4, 1.3)


def m_kuyumcu(O):
    """Kuyumcu / mücevher mağazası: ışıklı cam vitrin tezgâhları, kadife tepsilerde yüzük ve kolyeler,
    kolye büstleri, arkada aynalı raflar, kasa, parlak spotlar, altın tabela."""
    altin = (225, 182, 70)
    kadife = (40, 22, 48)
    _oda(O, (236, 230, 222), (228, 224, 218), yuk=5.2, tema={"zemin": ("dama", (240, 238, 234), (205, 198, 188), 0.8),
                                                            "duvar": ("serit", (40, 34, 44), (52, 44, 56), 0.5),
                                                            "pervaz": altin})
    # arka duvar: aynalı ışıklı raflar, kolye büstleri
    kutu("arkapano", O + Vector((0, 2.86, 2.2)), (5.6, 0.05, 2.6), (30, 26, 34), pah=0.02)
    for j in range(3):
        z = 1.2 + j * 0.8
        kutu("raf", O + Vector((0, 2.72, z)), (5.2, 0.3, 0.04), (240, 240, 245), pah=0.005, puruz=0.1)
        kutu("rafisik", O + Vector((0, 2.84, z + 0.38)), (5.2, 0.01, 0.03), (255, 240, 210), pah=0, isik=2.5)
        for i in range(7):
            x = -2.25 + i * 0.75
            if (i + j) % 2:
                kure("bust", O + Vector((x, 2.7, z + 0.22)), 0.15, (236, 226, 210), olcek=(1, 0.6, 1.4), seg=16)
                silindir("kolye", O + Vector((x, 2.6, z + 0.14)), 0.13, 0.03, altin,
                         don=(math.radians(70), 0, 0), metal=0.9, puruz=0.15, seg=20, isik=0.4)
                kure("tas", O + Vector((x, 2.54, z + 0.05)), 0.04, (60, 140, 230), seg=10, isik=2.0)
            else:
                kutu("kutu", O + Vector((x, 2.7, z + 0.07)), (0.22, 0.18, 0.12), kadife, pah=0.02)
                kure("yuzuk", O + Vector((x, 2.66, z + 0.2)), 0.06, altin, olcek=(1, 0.3, 1), seg=12, puruz=0.15,
                     isik=0.5)
                kure("pirilti", O + Vector((x, 2.63, z + 0.27)), 0.025, (255, 255, 255), seg=8, isik=4.0)
    kutu("tabela", O + Vector((0, 2.84, 4.15)), (3.0, 0.05, 0.6), (20, 18, 24), pah=0.03)
    kure("tabelaelmas", O + Vector((-1.05, 2.8, 4.15)), 0.18, (190, 225, 255), olcek=(1, 0.2, 1.25), seg=4,
         isik=2.0)
    for i, gw in enumerate((0.2, 0.22, 0.18, 0.22, 0.2, 0.18)):
        kutu("tabelaharf", O + Vector((-0.6 + i * 0.3, 2.8, 4.15)), (gw, 0.02, 0.32), altin, pah=0.03, isik=1.6)
    # vitrin tezgâhları: arkada orta, yanlarda (yüzü kapatmasın diye geride ve kenarda)
    for x, y, gen in ((0, 1.85, 3.2), (-4.2, 1.2, 2.4), (4.2, 1.2, 2.4)):
        kutu("tezgah", O + Vector((x, y, 0.45)), (gen, 0.75, 0.9), (245, 243, 240), pah=0.03, puruz=0.25)
        kutu("tezgahserit", O + Vector((x, y - 0.38, 0.85)), (gen, 0.02, 0.05), altin, pah=0, metal=0.8)
        kutu("tepsi", O + Vector((x, y, 0.93)), (gen - 0.25, 0.6, 0.03), kadife, pah=0.01, puruz=0.9)
        for i in range(int(gen / 0.4)):
            px = x - gen / 2 + 0.3 + i * 0.4
            if i % 3 == 0:
                silindir("tkolye", O + Vector((px, y, 0.96)), 0.11, 0.012, altin, metal=0.9, puruz=0.15, seg=20)
            else:
                kure("tyuzuk", O + Vector((px, y - 0.05, 0.99)), 0.04, altin, olcek=(1, 0.3, 1), seg=12, puruz=0.15)
                kure("ttas", O + Vector((px, y - 0.05, 1.04)), 0.02, [(230, 40, 60), (60, 140, 230), (240, 245, 255)][i % 3],
                     seg=8, isik=1.0)
        kutu("cam", O + Vector((x, y, 1.3)), (gen, 0.72, 0.02), (215, 232, 242), pah=0.005, puruz=0.05, metal=0.3)
        for sx in (-1, 1):                         # camın köşe dikmeleri (içi açık görünsün)
            kutu("camdikme", O + Vector((x + sx * (gen / 2 - 0.02), y, 1.12)), (0.03, 0.72, 0.36), (200, 205, 210),
                 pah=0, metal=0.7, puruz=0.2)
        kutu("vitrinisik", O + Vector((x, y, 1.285)), (gen - 0.1, 0.6, 0.01), (255, 245, 225), pah=0, isik=2.5)
    # kasa ve terazi (sağda)
    kutu("kasa", O + Vector((5.8, 2.4, 0.6)), (0.9, 0.8, 1.2), (70, 74, 80), pah=0.04, metal=0.6, puruz=0.3)
    silindir("kasakol", O + Vector((5.8, 1.98, 0.7)), 0.12, 0.05, (190, 195, 200), don=(math.radians(90), 0, 0),
             metal=0.9)
    _bitki(O, -6.3, 2.4, 1.1)
    for x in (-3.0, -1.0, 1.0, 3.0):
        silindir("spot", O + Vector((x, 0.8, 5.12)), 0.12, 0.08, (255, 248, 230), isik=6.0)

def _dambil(O, x, y, z, r, renk=(40, 40, 46)):
    """Yatay dambıl: iki yuvarlak ağırlık + krom sap."""
    silindir("dambilsap", O + Vector((x, y, z)), 0.025, r * 3.2, (200, 205, 210), don=(0, math.radians(90), 0),
             metal=0.9, puruz=0.2, seg=10)
    for sx in (-1, 1):
        silindir("dambilagirlik", O + Vector((x + sx * r * 1.2, y, z)), r, r * 0.7, renk,
                 don=(0, math.radians(90), 0), puruz=0.6, seg=16)


def m_spor(O):
    """Spor salonu: koyu kauçuk zemin, arkada boydan ayna, dambıl rafı, koşu bantları, sehpa ve halter,
    neon şerit ışıklar, büyük harfli tabela."""
    neon = (255, 70, 90)
    _oda(O, (96, 100, 112), (70, 72, 80), yuk=5.4, tema={"zemin": ("dama", (78, 80, 88), (62, 64, 72), 1.0),
                                                       "duvar": ("serit", (104, 108, 120), (92, 96, 108), 0.6),
                                                     "pervaz": neon})
    # arka duvar: boydan ayna, üstünde neon şerit ve tabela
    kutu("ayna", O + Vector((0, 2.86, 1.6)), (6.6, 0.03, 2.2), (190, 202, 215), pah=0, metal=0.6, puruz=0.08)
    kutu("aynacerceve", O + Vector((0, 2.88, 1.6)), (6.8, 0.02, 2.36), (25, 25, 28), pah=0)
    for z in (0.35, 3.05):
        kutu("neonserit", O + Vector((0, 2.84, z)), (6.8, 0.02, 0.04), neon, pah=0, isik=3.0)
    kutu("tabela", O + Vector((0, 2.84, 4.0)), (3.2, 0.05, 0.7), (22, 22, 26), pah=0.03)
    for i, gw in enumerate((0.24, 0.24, 0.3, 0.12, 0.24, 0.24, 0.24)):
        kutu("tabelaharf", O + Vector((-0.95 + i * 0.32, 2.8, 4.0)), (gw, 0.02, 0.36), (250, 250, 250) if i < 3 else neon,
             pah=0.02, isik=1.8)
    # dambıl rafı (arkada orta, yüzleri kapatmayacak alçaklıkta)
    kutu("dambilraf", O + Vector((0, 2.45, 0.42)), (3.6, 0.55, 0.06), (30, 30, 34), pah=0.01, metal=0.5)
    kutu("dambilraf2", O + Vector((0, 2.55, 0.72)), (3.6, 0.45, 0.06), (30, 30, 34), pah=0.01, metal=0.5)
    for sx in (-1.75, 1.75):
        kutu("rafayak", O + Vector((sx, 2.5, 0.38)), (0.06, 0.55, 0.76), (30, 30, 34), pah=0, metal=0.5)
    for i in range(6):
        _dambil(O, -1.4 + i * 0.56, 2.35, 0.55, 0.08 + i * 0.008, (60, 62, 70))
        _dambil(O, -1.4 + i * 0.56, 2.5, 0.86, 0.07 + i * 0.006, (210, 50, 65))
    # koşu bantları (yanlarda, karakterlerin arkasında kenarda)
    for x in (-3.7, -2.6, 2.7, 3.8):
        kutu("bant", O + Vector((x, 1.9, 0.14)), (0.8, 1.9, 0.18), (35, 35, 40), pah=0.04, puruz=0.6)
        kutu("bantyuzey", O + Vector((x, 1.9, 0.235)), (0.62, 1.75, 0.01), (20, 20, 22), pah=0)
        for sx in (-0.36, 0.36):
            kutu("bantkol", O + Vector((x + sx, 1.2, 0.75)), (0.05, 0.08, 1.1), (190, 195, 200), pah=0, metal=0.8)
        kutu("bantekran", O + Vector((x, 1.18, 1.35)), (0.72, 0.18, 0.3), (30, 30, 36), pah=0.04,
             don=(math.radians(-25), 0, 0))
        kutu("bantekranisik", O + Vector((x, 1.08, 1.36)), (0.5, 0.01, 0.16), (90, 200, 255), pah=0, isik=1.6,
             don=(math.radians(-25), 0, 0))
    # sehpa + halter (sağ önde, kenarda)
    kutu("sehpa", O + Vector((5.6, 0.6, 0.45)), (0.45, 1.4, 0.12), (170, 40, 55), pah=0.05, puruz=0.7)
    kutu("sehpaayak", O + Vector((5.6, 0.6, 0.2)), (0.1, 1.1, 0.4), (40, 40, 44), pah=0, metal=0.6)
    for sx in (-0.5, 0.5):
        kutu("halterdikme", O + Vector((5.6 + sx, 0.05, 0.6)), (0.06, 0.06, 1.2), (40, 40, 44), pah=0, metal=0.6)
    silindir("halterbar", O + Vector((5.6, 0.0, 1.12)), 0.022, 2.2, (205, 210, 215), don=(0, math.radians(90), 0),
             metal=0.9, puruz=0.2)
    for sx in (-0.95, 0.95):
        silindir("halterplaka", O + Vector((5.6 + sx, 0.0, 1.12)), 0.26, 0.08, (30, 30, 34),
                 don=(0, math.radians(90), 0), puruz=0.6, seg=20)
    # sol önde: yoga topu ve mat
    kure("pilatestopu", O + Vector((-5.6, 0.9, 0.38)), 0.38, (80, 170, 230), seg=20, puruz=0.4)
    kutu("mat", O + Vector((-5.2, 0.0, 0.02)), (0.7, 1.8, 0.02), (120, 70, 160), pah=0.005)
    for x in (-3.0, -1.0, 1.0, 3.0):
        kutu("tavanneon", O + Vector((x, 0.6, 5.25)), (1.4, 0.08, 0.04), (235, 240, 255), pah=0, isik=5.0)


def m_kuafor(O):
    """Kuaför / güzellik salonu: arkada ampullü aynalar, önlerinde krom ayaklı deri koltuklar, ürün rafları,
    yanda kask fön makinesi, pembe-krem duvar, tabela."""
    pembe = (232, 170, 185)
    _oda(O, (246, 228, 226), (226, 214, 206), yuk=5.0, tema={"zemin": ("dama", (244, 240, 236), (60, 58, 64), 0.6),
                                                            "duvar": ("serit", (246, 226, 226), (238, 214, 218), 0.35),
                                                            "pervaz": (210, 175, 110)})
    for x in (-1.9, 0.0, 1.9):
        # ampullü ayna
        kutu("aynacerceve", O + Vector((x, 2.87, 1.85)), (1.2, 0.04, 1.5), (240, 236, 230), pah=0.03)
        kutu("ayna", O + Vector((x, 2.84, 1.85)), (1.0, 0.02, 1.3), (200, 212, 224), pah=0, metal=0.6, puruz=0.08)
        for k in range(5):
            for sx in (-0.55, 0.55):
                kure("ampul", O + Vector((x + sx, 2.82, 1.3 + k * 0.28)), 0.045, (255, 236, 200), seg=8, isik=3.0)
        kutu("aynarafi", O + Vector((x, 2.72, 1.0)), (1.2, 0.3, 0.05), (240, 236, 230), pah=0.01)
        for k in range(3):
            silindir("sise", O + Vector((x - 0.35 + k * 0.35, 2.72, 1.12)), 0.04, 0.2,
                     [(240, 120, 150), (120, 190, 220), (250, 250, 250)][k], puruz=0.2, seg=10)
        # koltuk: krom ayak, siyah deri oturak + sırt
        silindir("koltukayak", O + Vector((x, 2.2, 0.08)), 0.28, 0.06, (200, 205, 210), metal=0.9, puruz=0.2)
        silindir("koltukdirek", O + Vector((x, 2.2, 0.3)), 0.05, 0.4, (200, 205, 210), metal=0.9, puruz=0.2)
        kutu("koltukoturak", O + Vector((x, 2.2, 0.55)), (0.62, 0.58, 0.14), (30, 28, 32), pah=0.06, puruz=0.4)
        kutu("koltuksirt", O + Vector((x, 2.48, 0.98)), (0.58, 0.12, 0.72), (30, 28, 32), pah=0.06, puruz=0.4)
        for sx in (-1, 1):
            kutu("koltukkol", O + Vector((x + sx * 0.33, 2.2, 0.72)), (0.07, 0.5, 0.06), (200, 205, 210), pah=0.02,
                 metal=0.9, puruz=0.2)
    kutu("tabela", O + Vector((0, 2.84, 3.6)), (3.0, 0.05, 0.62), pembe, pah=0.04, puruz=0.5)
    for i, gw in enumerate((0.22, 0.22, 0.2, 0.22, 0.24, 0.22)):
        kutu("tabelaharf", O + Vector((-0.8 + i * 0.32, 2.8, 3.6)), (gw, 0.02, 0.34), (255, 255, 255), pah=0.03, isik=1.2)
    # sol: kask fön makinesi + bekleme koltuğu
    silindir("fonayak", O + Vector((-4.0, 2.0, 0.6)), 0.04, 1.2, (200, 205, 210), metal=0.9)
    kure("fonkask", O + Vector((-4.0, 1.85, 1.35)), 0.38, (240, 150, 175), olcek=(1, 1, 0.75), seg=20, puruz=0.3)
    kutu("bekleme", O + Vector((-5.2, 2.2, 0.4)), (1.6, 0.6, 0.4), pembe, pah=0.08, puruz=0.6)
    kutu("beklemesirt", O + Vector((-5.2, 2.5, 0.75)), (1.6, 0.15, 0.6), pembe, pah=0.06, puruz=0.6)
    # sağ: ürün rafı + bitki
    kutu("urunraf", O + Vector((4.2, 2.7, 1.3)), (1.6, 0.35, 2.6), (240, 236, 230), pah=0.02)
    for j in range(4):
        for i in range(5):
            silindir("urun", O + Vector((3.6 + i * 0.3, 2.55, 0.35 + j * 0.62)), 0.06, 0.24,
                     [(240, 120, 150), (120, 190, 220), (250, 210, 120), (180, 140, 220)][(i + j) % 4], puruz=0.2, seg=10)
    _bitki(O, 5.6, 2.2, 1.0)
    for x in (-3.0, -1.0, 1.0, 3.0):
        silindir("spot", O + Vector((x, 0.8, 4.92)), 0.12, 0.08, (255, 248, 236), isik=5.0)


def m_asansor(O):
    """Asansör kabini: dar fırçalı çelik kabin, arkada ayna ve krom tutamak, yan duvarda düğme paneli ve kat
    göstergesi, tavanda ışık paneli. Sıkışma, gergin sessizlik, beklenmedik karşılaşma sahneleri için."""
    celik = (178, 184, 192)
    krom = (215, 220, 226)
    _oda(O, celik, (64, 64, 70), yuk=3.0, gen=5.6, tema={"zemin": ("dama", (70, 70, 76), (54, 54, 60), 0.5),
                                                       "duvar": ("serit", (184, 190, 198), (170, 176, 184), 0.12),
                                                       "pervaz": krom})
    kutu("ayna", O + Vector((0, 2.87, 1.85)), (4.4, 0.02, 1.5), (150, 162, 176), pah=0, metal=0.5, puruz=0.3)
    kutu("aynacerceve", O + Vector((0, 2.89, 1.85)), (4.56, 0.02, 1.62), (120, 124, 130), pah=0, metal=0.7)
    kutu("altpanel", O + Vector((0, 2.87, 0.52)), (5.4, 0.02, 0.9), (110, 80, 60), pah=0, puruz=0.5, doku=0.12)
    silindir("tutamak", O + Vector((0, 2.72, 0.98)), 0.025, 5.2, krom, don=(0, math.radians(90), 0), metal=0.9,
             puruz=0.15)
    for x in (-2.4, 0.0, 2.4):
        silindir("tutamakdirsek", O + Vector((x, 2.8, 0.98)), 0.02, 0.16, krom, don=(math.radians(90), 0, 0),
                 metal=0.9, puruz=0.15)
    for sx in (-1, 1):                     # yan duvarlarda tutamak
        silindir("yantutamak", O + Vector((sx * 2.66, 0.4, 0.98)), 0.025, 4.6, krom, don=(math.radians(90), 0, 0),
                 metal=0.9, puruz=0.15)
    # sağ duvarda düğme paneli ve kat göstergesi
    kutu("dugmepanel", O + Vector((2.68, 1.6, 1.3)), (0.03, 0.42, 0.95), (140, 146, 154), pah=0.01, metal=0.7)
    for j in range(6):
        for i in range(2):
            kure("dugme", O + Vector((2.66, 1.5 + i * 0.2, 1.0 + j * 0.12)), 0.032,
                 (255, 170, 60) if (i, j) == (1, 3) else (235, 238, 242), seg=10,
                 isik=2.5 if (i, j) == (1, 3) else 0.3)
    kutu("katgosterge", O + Vector((2.68, 1.6, 2.2)), (0.03, 0.42, 0.22), (20, 20, 24), pah=0.01)
    for k, gw in enumerate((0.06, 0.09)):
        kutu("katrakam", O + Vector((2.66, 1.53 + k * 0.13, 2.2)), (0.01, gw, 0.13), (255, 60, 50), pah=0, isik=2.5)
    kure("katok", O + Vector((2.66, 1.78, 2.2)), 0.03, (255, 60, 50), olcek=(1, 1, 1.4), seg=6, isik=2.5)
    # tavan: eskiden çok parlaktı (kadrajın üstü bembeyaz patlıyor, aynada dev bir parlama yapıyordu)
    kutu("tavankaplama", O + Vector((0, -2.0, 2.985)), (5.6, 10.0, 0.02), (180, 184, 192), pah=0, isik=0.1)
    kutu("tavanisik", O + Vector((0, 0.8, 2.97)), (3.6, 3.0, 0.02), (240, 246, 255), pah=0, isik=0.6)
    for x in (-1.2, 1.2):
        silindir("tavanspot", O + Vector((x, -1.0, 2.97)), 0.08, 0.03, (255, 250, 240), isik=3.0)
    for x, y in ((-1.0, 0.6), (1.0, 0.6), (0.0, -2.2)):     # kabin içi soğuk beyaz ışık
        nk = bpy.data.lights.new("kabinisik", "POINT")
        nk.energy = 120             # 180'de tavana yakın duvarlar bembeyaz patlıyordu
        nk.color = (0.92, 0.96, 1.0)
        nk.shadow_soft_size = 0.8
        ob = bpy.data.objects.new("kabinisik", nk)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = O + Vector((x, y, 2.7))


def m_cezaevi(O):
    """Cezaevi hücresi: arkada boydan boya demir parmaklıklar ve kapı, ardında loş koridor; solda beton duvar
    parçasında çentik çizgileri, ranza, sağda çelik klozet ve lavabo, tavanda kafesli tek ampul.
    Hapse düşme, haksız yere suçlanma, pişmanlık ve görüş sahneleri için."""
    beton = (150, 152, 146)
    demir = (58, 60, 64)
    _oda(O, (118, 112, 96), (82, 82, 80), yuk=3.2, gen=5.6, tema={"zemin": ("dama", (88, 88, 86), (76, 76, 74), 0.6),
                                                             "duvar": ("serit", (124, 118, 100), (112, 106, 90), 0.5),
                                                             "lambri": ((96, 84, 64), 1.1), "pervaz": (70, 66, 58)})
    # koridor duvarında sarı ışıklı kafesli lamba ve kapı
    kutu("koridorkapi", O + Vector((1.4, 2.88, 1.05)), (0.95, 0.04, 2.1), (90, 96, 92), pah=0.02, metal=0.4, puruz=0.5)
    kutu("koridorkapipencere", O + Vector((1.4, 2.86, 1.6)), (0.3, 0.02, 0.22), (230, 220, 170), pah=0, isik=1.2)
    kure("koridorlamba", O + Vector((-0.6, 2.82, 2.6)), 0.09, (255, 214, 140), olcek=(1, 0.6, 1), isik=8.0)
    # parmaklıklar: y = 2.3 hattında boydan boya; x = 0.4..1.2 arası kapı (biraz aralık)
    PY = 2.3
    kutu("parmakust", O + Vector((0.6, PY, 3.05)), (4.4, 0.1, 0.1), demir, pah=0.01, metal=0.7, puruz=0.4)
    kutu("parmakalt", O + Vector((0.6, PY, 0.04)), (4.4, 0.1, 0.08), demir, pah=0.01, metal=0.7, puruz=0.4)
    for z in (1.05, 2.15):
        kutu("parmakyatay", O + Vector((0.6, PY, z)), (4.4, 0.06, 0.06), demir, pah=0.005, metal=0.7, puruz=0.4)
    x = -1.6
    while x < 2.8:
        silindir("parmak", O + Vector((x, PY, 1.55)), 0.022, 3.0, demir, metal=0.75, puruz=0.35)
        x += 0.17
    kutu("kilit", O + Vector((1.25, PY - 0.07, 1.1)), (0.14, 0.08, 0.22), (40, 42, 46), pah=0.01, metal=0.8)
    # sol: beton duvar parçası, çentik çizgileri (gün sayılmış)
    kutu("betonduvar", O + Vector((-2.2, PY, 1.6)), (1.2, 0.2, 3.2), beton, pah=0, puruz=0.95, doku=0.25)
    for g in range(4):
        for k in range(5):
            gx = -2.6 + g * 0.22 + k * 0.035
            if k < 4:
                kutu("centik", O + Vector((gx, PY - 0.105, 1.75 - (g // 2) * 0.32 + (g % 2) * 0.0)), (0.008, 0.004, 0.2),
                     (60, 58, 54), pah=0)
        kutu("centikcapraz", O + Vector((-2.6 + g * 0.22 + 0.055, PY - 0.106, 1.75 - (g // 2) * 0.32)),
             (0.17, 0.004, 0.008), (60, 58, 54), pah=0, don=(0, math.radians(-50), 0))
    # ranza: solda, uzun kenarı derinliğe dönük
    for yy in (0.4, 2.0):
        for xx in (-2.55, -1.85):
            silindir("ranzadirek", O + Vector((xx, yy, 1.0)), 0.025, 2.0, (70, 74, 70), metal=0.6, puruz=0.4)
    for z, ad in ((0.45, "alt"), (1.45, "ust")):
        kutu(f"ranza{ad}", O + Vector((-2.2, 1.2, z)), (0.72, 1.7, 0.06), (70, 74, 70), pah=0.01, metal=0.5)
        kutu(f"yatak{ad}", O + Vector((-2.2, 1.2, z + 0.08)), (0.66, 1.62, 0.1), (150, 146, 128), pah=0.04, puruz=0.9)
        kutu(f"battaniye{ad}", O + Vector((-2.2, 1.45, z + 0.14)), (0.68, 1.0, 0.04), (90, 96, 104), pah=0.02,
             puruz=0.95, doku=0.2)
    kutu("yastik", O + Vector((-2.2, 1.85, 0.6)), (0.5, 0.25, 0.08), (210, 206, 192), pah=0.04, puruz=0.9)
    # sağ: çelik klozet ve küçük lavabo
    celik = (170, 176, 182)
    silindir("klozet", O + Vector((2.35, 1.6, 0.22)), 0.2, 0.44, celik, r2=0.16, metal=0.8, puruz=0.25)
    silindir("klozetkenar", O + Vector((2.35, 1.55, 0.45)), 0.21, 0.04, celik, metal=0.8, puruz=0.25)
    kutu("lavabo", O + Vector((2.45, 2.05, 0.85)), (0.4, 0.3, 0.12), celik, pah=0.04, metal=0.8, puruz=0.25)
    # tavan: kafesli tek ampul, soğuk ve loş
    kure("ampul", O + Vector((0, 0.6, 2.95)), 0.07, (255, 246, 220), isik=10.0)
    for a in range(4):
        silindir("ampulkafes", O + Vector((0.09 * math.cos(a * math.pi / 2), 0.6 + 0.09 * math.sin(a * math.pi / 2), 2.95)),
                 0.006, 0.2, demir, metal=0.6)
    for (x_, y_, e, c) in ((0.0, 0.6, 170, (1.0, 0.95, 0.85)), (0.0, -2.0, 110, (0.82, 0.9, 1.0)),
                           (-0.6, 2.7, 70, (1.0, 0.8, 0.5))):
        nk = bpy.data.lights.new("hucreisik", "POINT")
        nk.energy = e
        nk.color = c
        nk.shadow_soft_size = 0.25 if y_ > 2 else 0.6      # koridor ışığı parmaklık gölgesi düşürsün
        ob = bpy.data.objects.new("hucreisik", nk)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = O + Vector((x_, y_, 2.75))


def m_cati(O):
    """Bina çatısı: katranlı gri zemin, arkada alçak korkuluk duvarı, ötesinde aşağıda kalan şehir silueti
    (gece camları yanar), su deposu, klima kutuları, merdiven çıkışı, iki direk arasında ampul dizisi.
    Gece buluşmaları, itiraflar, yüzleşmeler ve 'her şeyi bırakıp gitme' anları için."""
    import random
    r = random.Random(71)
    kutu("catizemin", O + Vector((0, -6.0, -0.1)), (17, 18.4, 0.2), (120, 118, 122), pah=0, puruz=0.95, doku=0.3)
    for i in range(7):                     # zemin derz çizgileri
        kutu("catiderz", O + Vector((-7.5 + i * 2.5, -4.0, 0.002)), (0.03, 14, 0.004), (70, 70, 74), pah=0)
    # korkuluk duvarı ve üst kapak
    kutu("korkuluk", O + Vector((0, 3.0, 0.52)), (17, 0.3, 1.05), (150, 146, 140), pah=0.01, puruz=0.9, doku=0.25)
    kutu("korkulukkapak", O + Vector((0, 3.0, 1.08)), (17.2, 0.42, 0.07), (175, 172, 166), pah=0.01)
    for s_ in (-1, 1):
        kutu("yankorkuluk", O + Vector((s_ * 8.5, -4.5, 0.52)), (0.3, 15, 1.05), (150, 146, 140), pah=0.01, puruz=0.9)
    # şehir: korkuluğun ötesinde, tabanı aşağıda kalan binalar (çatının yüksekte olduğu hissi)
    renkler = [(120, 128, 140), (150, 140, 128), (98, 106, 118), (170, 160, 150), (110, 100, 96), (135, 145, 150)]
    for k in range(22):
        x = -26 + k * 2.45 + r.uniform(-0.6, 0.6)
        y = r.uniform(16, 52)
        gen = r.uniform(3.0, 6.5)
        ust = r.uniform(-3.0, 4.0) + (y - 16) * 0.35       # uzaktakiler daha yüksek: ufukta görünsün
        alt = -40.0
        kutu("sehirbina", O + Vector((x, y + 2, (ust + alt) / 2)), (gen, 4, ust - alt), r.choice(renkler),
             pah=0.05, puruz=0.85)
        n = max(1, int(gen / 1.1))
        z = ust - 1.2
        satir = 0
        while z > -2.5 and satir < 6:
            for i in range(n):
                px = x - gen / 2 + (i + 0.5) * gen / n
                kutu("pcam", O + Vector((px, y - 0.03, z)), (0.5, 0.06, 0.7), (140, 175, 205), pah=0.0, puruz=0.15,
                     metal=0.2)
            z -= 1.4
            satir += 1
        if r.random() < 0.3:               # bazı çatılarda kırmızı ışıklı anten
            silindir("sehiranten", O + Vector((x, y + 2, ust + 1.2)), 0.04, 2.4, (90, 90, 96), metal=0.5)
            kure("antenisik", O + Vector((x, y + 2, ust + 2.45)), 0.12, (255, 60, 50), isik=6.0, seg=10)
    kutu("asagisi", O + Vector((0, 30, -40)), (90, 60, 0.2), (40, 42, 48), pah=0)
    # su deposu (ayaklı silindir)
    silindir("sudeposu", O + Vector((-5.6, 1.4, 2.3)), 0.95, 1.7, (165, 120, 80), puruz=0.7, doku=0.3)
    silindir("depokapak", O + Vector((-5.6, 1.4, 3.25)), 1.0, 0.22, (120, 85, 60), r2=0.15, puruz=0.7)
    for dx, dy in ((-0.6, -0.6), (0.6, -0.6), (-0.6, 0.6), (0.6, 0.6)):
        silindir("depoayak", O + Vector((-5.6 + dx, 1.4 + dy, 0.72)), 0.05, 1.45, (70, 70, 74), metal=0.5)
    # klima kutuları
    for x, y in ((4.3, 1.8), (5.6, 1.8), (5.0, 0.2)):
        kutu("klima", O + Vector((x, y, 0.42)), (1.0, 0.75, 0.84), (205, 206, 200), pah=0.04, puruz=0.5)
        silindir("klimafan", O + Vector((x, y - 0.38, 0.45)), 0.3, 0.02, (70, 72, 76), don=(math.radians(90), 0, 0))
        silindir("klimafanmerkez", O + Vector((x, y - 0.4, 0.45)), 0.06, 0.02, (150, 150, 155), don=(math.radians(90), 0, 0))
    # merdiven çıkışı (kapılı küçük yapı)
    kutu("cikis", O + Vector((-6.6, -2.4, 1.3)), (2.2, 2.4, 2.6), (175, 168, 158), pah=0.02, puruz=0.9, doku=0.2)
    kutu("cikiskapi", O + Vector((-5.48, -2.4, 1.05)), (0.04, 0.95, 2.05), (90, 72, 58), pah=0.02)
    kure("cikislamba", O + Vector((-5.45, -2.4, 2.35)), 0.08, (255, 220, 160), isik=6.0, seg=10)
    # çanak anten
    silindir("canakayak", O + Vector((2.9, 2.4, 0.6)), 0.03, 1.2, (110, 110, 116), metal=0.5)
    kure("canak", O + Vector((2.9, 2.3, 1.3)), 0.38, (225, 226, 228), olcek=(1, 0.3, 1), don=(math.radians(-25), 0, 0))
    # iki direk arasında ampul dizisi
    for x in (-4.4, 4.4):
        silindir("direk", O + Vector((x, 2.6, 1.4)), 0.04, 2.8, (60, 60, 64), metal=0.5)
    _isik_dizisi(O, -4.4, 4.4, 2.6, 2.75, r, adet=18)
    for x in (-2.2, 2.2):                  # ampul dizisinin sıcak ışığı (gece çatıda yüzler karanlıkta kalmasın)
        nk = bpy.data.lights.new("catiisik", "POINT")
        nk.energy = 260
        nk.color = (1.0, 0.82, 0.6)
        nk.shadow_soft_size = 1.0
        ob = bpy.data.objects.new("catiisik", nk)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = O + Vector((x, 1.2, 2.6))


def m_metro(O):
    """Metro vagonu içi: arkada uzun pencereler (karanlık tünel, akan ışık çizgileri), altlarında oturma bankları,
    tavanda tutunma borusu ve sarkan halkalar, kenarlarda dikey direkler, hat haritası, tavan ışık şeritleri."""
    krom = (205, 210, 216)
    _oda(O, (226, 228, 226), (92, 96, 104), yuk=3.1, gen=6.6, tema={"zemin": ("dama", (96, 100, 108), (86, 90, 98), 0.3),
                                                                  "duvar": ("serit", (230, 232, 230), (220, 222, 222), 0.5),
                                                                  "pervaz": (40, 120, 200)})
    for x in (-2.0, 0.0, 2.0):                                     # pencereler + akan tünel ışıkları
        kutu("pencerecer", O + Vector((x, 2.88, 1.75)), (1.8, 0.03, 0.9), (60, 64, 72), pah=0.06)
        kutu("pencerecam", O + Vector((x, 2.86, 1.75)), (1.64, 0.02, 0.76), (30, 34, 44), pah=0.04, puruz=0.1)
        for k in range(2):
            kutu("tunelisik", O + Vector((x - 0.4 + k * 0.7, 2.845, 1.55 + k * 0.32)), (0.5, 0.005, 0.025),
                 (255, 190, 110), pah=0, isik=3.0)
    kutu("hatharitasi", O + Vector((0, 2.86, 2.55)), (5.6, 0.02, 0.22), (245, 245, 240), pah=0.01)
    kutu("hatcizgi", O + Vector((0, 2.845, 2.55)), (5.2, 0.01, 0.035), (40, 120, 200), pah=0, isik=0.6)
    for i in range(9):
        kure("durak", O + Vector((-2.6 + i * 0.65, 2.84, 2.55)), 0.04, (255, 255, 255) if i != 4 else (255, 90, 60),
             olcek=(1, 0.4, 1), seg=10, isik=0.4 if i != 4 else 2.5)
    kutu("bank", O + Vector((0, 2.6, 0.45)), (6.2, 0.5, 0.12), (40, 110, 190), pah=0.04, puruz=0.6)
    kutu("banksirt", O + Vector((0, 2.84, 0.85)), (6.2, 0.08, 0.6), (40, 110, 190), pah=0.04, puruz=0.6)
    kutu("bankalt", O + Vector((0, 2.65, 0.2)), (6.2, 0.4, 0.38), (70, 74, 82), pah=0.02, metal=0.5)
    for x in (-2.7, 2.7):                                            # dikey direkler
        silindir("direk", O + Vector((x, 1.7, 1.55)), 0.03, 3.1, krom, metal=0.9, puruz=0.15)
    silindir("tavanboru", O + Vector((0, 1.3, 2.25)), 0.025, 6.4, krom, don=(0, math.radians(90), 0), metal=0.9,
             puruz=0.15)
    for i in range(9):                                               # sarkan tutunma halkaları
        x = -2.8 + i * 0.7
        kutu("halkakayis", O + Vector((x, 1.3, 2.08)), (0.03, 0.02, 0.3), (60, 60, 66), pah=0)
        silindir("halka", O + Vector((x, 1.3, 1.86)), 0.075, 0.02, (250, 200, 40), don=(math.radians(90), 0, 0),
                 puruz=0.4, seg=16)
    for y in (1.8, -0.6):                                            # tavan ışık şeritleri
        kutu("tavanisik", O + Vector((0, y, 3.07)), (6.0, 0.3, 0.02), (245, 250, 255), pah=0, isik=3.0)
    kutu("tavankaplama", O + Vector((0, -2.0, 3.085)), (6.6, 10.0, 0.02), (215, 218, 222), pah=0, isik=0.35)
    for x, y in ((-1.2, 0.8), (1.2, 0.8), (0.0, -2.0)):
        nk = bpy.data.lights.new("vagonisik", "POINT")
        nk.energy = 160
        nk.color = (0.95, 0.98, 1.0)
        nk.shadow_soft_size = 0.8
        ob = bpy.data.objects.new("vagonisik", nk)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = O + Vector((x, y, 2.8))



def m_istasyon(O):
    """Gece tren peronu: beton peron, sarı güvenlik çizgisi, arkada ışıklı pencereli bekleyen tren, raylar ve
    traversler, tepede saçak ve direkler, asılı istasyon saati, turuncu yazılı kalkış tablosu, banklar.
    Vedalaşma, kavuşma, son tren, gitme/kalma kararı, kaçış için."""
    kutu("peron", O + Vector((0, -3.0, -0.25)), (44, 11.0, 0.5), (168, 164, 156), pah=0, puruz=0.9, doku=0.3)
    kutu("peronkenar", O + Vector((0, 2.49, -0.25)), (44, 0.04, 0.5), (130, 126, 120), pah=0)
    kutu("guvenlikcizgi", O + Vector((0, 1.95, 0.005)), (44, 0.2, 0.012), (245, 200, 40), pah=0, isik=0.3)
    for i in range(-44, 45):                                     # kabartmalı hissedilebilir yüzey çizgileri
        kutu("hissedilir", O + Vector((i * 0.5, 2.22, 0.006)), (0.06, 0.34, 0.012), (225, 190, 60), pah=0)
    kutu("cakil", O + Vector((0, 14.0, -0.5)), (44, 23.0, 0.1), (92, 86, 80), pah=0, puruz=1.0, doku=0.45)
    for i in range(-27, 28):                                     # traversler
        kutu("travers", O + Vector((i * 0.8, 4.1, -0.42)), (0.24, 1.7, 0.07), (88, 70, 56), pah=0.01, puruz=0.9)
    for y in (3.55, 4.65):
        kutu("ray", O + Vector((0, y, -0.34)), (44, 0.07, 0.1), (150, 150, 156), pah=0.01, metal=0.8, puruz=0.3)
    # bekleyen tren: beyaz gövde, kırmızı şerit, sıcak ışıklı pencereler, kapılar
    tb = bos("tren", O)                                          # tren tek parça: el sallanan sahnede peron dan ayrılır
    _CANLI["tren"].append(tb)
    kutu("trengovde", Vector((0, 4.1, 1.12)), (22, 2.7, 2.9), (228, 230, 234), ebeveyn=tb, pah=0.25, puruz=0.35, metal=0.2)
    kutu("trencati", Vector((0, 4.1, 2.62)), (22, 2.3, 0.18), (150, 154, 160), ebeveyn=tb, pah=0.08, metal=0.4)
    kutu("trenalt", Vector((0, 4.1, -0.18)), (21.6, 2.3, 0.3), (50, 52, 58), ebeveyn=tb, pah=0.04)
    kutu("trenserit", Vector((0, 2.74, 0.45)), (22, 0.02, 0.2), (200, 40, 50), ebeveyn=tb, pah=0)
    kutu("trenserit2", Vector((0, 2.74, 2.2)), (22, 0.02, 0.07), (200, 40, 50), ebeveyn=tb, pah=0)
    for i in range(-5, 6):
        x = i * 2.0
        if abs(abs(x) - 5.0) < 0.6:
            kutu("trenkapi", Vector((x, 2.735, 0.98)), (1.15, 0.03, 2.0), (185, 190, 198), ebeveyn=tb, pah=0.04, metal=0.3)
            for dx in (-0.27, 0.27):
                kutu("kapicam", Vector((x + dx, 2.72, 1.45)), (0.4, 0.02, 0.75), (214, 168, 112), ebeveyn=tb, pah=0.05,
                     isik=0.9)
            continue
        kutu("trencam", Vector((x, 2.735, 1.45)), (1.35, 0.02, 0.8), (214, 168, 112), ebeveyn=tb, pah=0.08, isik=0.9)
        kutu("trencerceve", Vector((x, 2.745, 1.45)), (1.45, 0.015, 0.9), (60, 62, 70), ebeveyn=tb, pah=0.08)
        if (i * 7) % 3:                                          # camın ardında oturan yolcu siluetleri
            px = x + 0.25 * ((i * 5) % 3 - 1)
            kure("yolcu", Vector((px, 2.722, 1.5)), 0.15, (120, 86, 60), ebeveyn=tb, olcek=(1, 0.05, 1.1), seg=16, puruz=0.9)
            kure("yolcuomuz", Vector((px, 2.722, 1.1)), 0.3, (120, 86, 60), ebeveyn=tb, olcek=(1, 0.05, 0.45), seg=16, puruz=0.9)
    # saçak, direkler, ışık şeritleri
    kutu("sacak", O + Vector((0, 1.9, 4.3)), (44, 3.4, 0.14), (84, 90, 100), pah=0.02, metal=0.3)
    kutu("sacakon", O + Vector((0, 0.22, 4.18)), (44, 0.1, 0.36), (60, 66, 76), pah=0.02, metal=0.4)
    for x in (-10.5, -4.5, 4.5, 10.5):
        silindir("direk", O + Vector((x, 1.4, 2.15)), 0.09, 4.3, (64, 86, 108), metal=0.5, puruz=0.4)
    for x in (-8, -2.6, 2.6, 8):
        kutu("sacakisik", O + Vector((x, 1.6, 4.21)), (2.4, 0.22, 0.03), (255, 244, 215), pah=0, isik=5.0)
    # asılı istasyon saati
    kutu("saatkol", O + Vector((-1.4, 1.3, 3.75)), (0.04, 0.04, 1.1), (50, 54, 60), pah=0)
    silindir("saatkasa", O + Vector((-1.4, 1.3, 3.0)), 0.36, 0.14, (40, 44, 50), don=(math.radians(90), 0, 0), metal=0.5)
    silindir("saatyuz", O + Vector((-1.4, 1.22, 3.0)), 0.31, 0.02, (250, 250, 244), don=(math.radians(90), 0, 0),
             isik=0.8)
    for k in range(12):
        a = k * math.pi / 6
        kutu("saatcentik", O + Vector((-1.4 + 0.26 * math.sin(a), 1.205, 3.0 + 0.26 * math.cos(a))), (0.02, 0.01, 0.06),
             (30, 30, 34), pah=0, don=(0, -a, 0))
    kutu("saatakrep", O + Vector((-1.4 + 0.06, 1.2, 3.03)), (0.025, 0.01, 0.17), (20, 20, 24), pah=0, don=(0, -0.9, 0))
    kutu("saatyelkovan", O + Vector((-1.4 - 0.02, 1.2, 3.1)), (0.018, 0.01, 0.24), (20, 20, 24), pah=0, don=(0, 0.25, 0))
    # kalkış tablosu
    for dx in (-0.9, 0.9):
        kutu("tabloip", O + Vector((2.4 + dx, 1.3, 3.75)), (0.03, 0.03, 1.1), (50, 54, 60), pah=0)
    kutu("tablo", O + Vector((2.4, 1.3, 2.95)), (2.3, 0.1, 0.75), (24, 26, 32), pah=0.03)
    import random
    r = random.Random(5)
    for k in range(4):
        z = 3.2 - k * 0.17
        kutu("tablosaat", O + Vector((1.55, 1.24, z)), (0.38, 0.01, 0.07), (255, 176, 40), pah=0, isik=2.6)
        kutu("tablosehir", O + Vector((2.15 + r.uniform(-0.1, 0.1), 1.24, z)), (r.uniform(0.55, 0.85), 0.01, 0.07),
             (255, 176, 40), pah=0, isik=2.6)
        kutu("tabloperon", O + Vector((3.3, 1.24, z)), (0.18, 0.01, 0.07), (120, 220, 120) if k == 0 else (255, 176, 40),
             pah=0, isik=2.6)
    # banklar
    for x in (-6.3, 6.3):
        kutu("bankoturak", O + Vector((x, 0.95, 0.46)), (1.9, 0.48, 0.07), (52, 104, 156), pah=0.02, puruz=0.5)
        kutu("banksirt", O + Vector((x, 1.18, 0.78)), (1.9, 0.05, 0.42), (52, 104, 156), pah=0.02, puruz=0.5)
        for dx in (-0.8, 0.8):
            kutu("bankayak", O + Vector((x + dx, 1.0, 0.22)), (0.06, 0.45, 0.44), (60, 62, 68), pah=0.01, metal=0.6)
    # arkada uzak şehir siluetleri
    for i in range(14):
        h_ = r.uniform(3, 9)
        x = -26 + i * 4.0 + r.uniform(-0.8, 0.8)
        kutu("uzakbina", O + Vector((x, 18 + r.uniform(0, 3), h_ / 2 - 0.5)), (r.uniform(2.4, 3.6), 2.0, h_), (44, 50, 64),
             pah=0)
        for _ in range(int(h_ * 1.5)):
            kutu("uzakpencere", O + Vector((x + r.uniform(-1, 1), 16.95, r.uniform(0.5, h_ - 1))), (0.22, 0.02, 0.3),
                 r.choice([(255, 220, 150), (255, 240, 210)]), pah=0, isik=4.0)
    for x, y in ((-4.0, 1.0), (4.0, 1.0), (0.0, 0.6)):
        nk = bpy.data.lights.new("peronisik", "POINT")
        nk.energy = 260
        nk.color = (1.0, 0.92, 0.78)
        nk.shadow_soft_size = 1.0
        ob = bpy.data.objects.new("peronisik", nk)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = O + Vector((x, y, 3.9))


def m_yatak_odasi(O):
    """Yatak odası: arkada kapitone başlıklı çift kişilik yatak (yastıklar, katlanmış yorgan), iki yanında komodin ve
    sıcak ışıklı abajur, yatağın üstünde çerçeveli fotoğraflar, sağda perdeli pencere ve gardırop, yerde halı ve terlik.
    Gece konuşmaları, hasta yatağı, sabah uyanışı, çocukla iyi geceler ve aile içi itiraflar için."""
    _oda(O, (214, 196, 214), (150, 110, 80), yuk=3.4, gen=11,
         tema={"duvar": ("serit", (210, 192, 212), (198, 180, 202), 0.35), "pervaz": (236, 226, 236)})
    ahsap = (120, 82, 58)
    BX, BY = -1.5, 1.72                    # yatak merkezi: başlık arka duvarda, ayak ucu kameraya doğru
    kutu("yatakcerceve", O + Vector((BX, BY, 0.22)), (2.1, 2.3, 0.3), ahsap, pah=0.04, doku=0.12)
    kutu("baslik", O + Vector((BX, 2.86, 0.95)), (2.3, 0.14, 1.25), (150, 120, 150), pah=0.08, puruz=0.85, doku=0.15)
    for i in range(4):                     # kapitone düğmeler
        for j in range(2):
            kure("kapitone", O + Vector((BX - 0.8 + i * 0.53, 2.78, 0.95 + j * 0.38)), 0.03, (120, 92, 120), seg=8)
    kutu("silte", O + Vector((BX, BY, 0.5)), (2.0, 2.2, 0.26), (246, 244, 240), pah=0.08, puruz=0.9)
    kutu("yorgan", O + Vector((BX, BY - 0.25, 0.66)), (2.06, 1.72, 0.1), (90, 120, 170), pah=0.05, puruz=0.9,
         doku=0.18)
    kutu("yorgankivrim", O + Vector((BX, BY + 0.62, 0.7)), (2.06, 0.3, 0.12), (240, 238, 232), pah=0.05, puruz=0.9)
    kutu("yorganucu", O + Vector((BX, BY - 1.1, 0.42)), (2.06, 0.06, 0.42), (80, 108, 155), pah=0.03, puruz=0.9)
    for dx in (-0.48, 0.48):
        kure("yastik", O + Vector((BX + dx, 2.5, 0.8)), 0.36, (250, 248, 244), olcek=(1.0, 0.5, 0.36), seg=16, puruz=0.9)
    kure("kirlent", O + Vector((BX + 0.1, 2.35, 0.85)), 0.2, (230, 170, 90), olcek=(1.0, 0.45, 0.9), seg=14)
    # komodinler + abajurlar (gece sahnelerinde odayı sıcak ışık doldursun)
    for kx in (BX - 1.5, BX + 1.5):
        kutu("komodin", O + Vector((kx, 2.6, 0.3)), (0.55, 0.45, 0.6), ahsap, pah=0.03, doku=0.12)
        kutu("cekmece", O + Vector((kx, 2.37, 0.4)), (0.46, 0.01, 0.18), tuple(int(c * 0.8) for c in ahsap), pah=0)
        kure("cekmecekol", O + Vector((kx, 2.36, 0.4)), 0.022, (210, 180, 100), seg=8, puruz=0.3)
        silindir("abajurayak", O + Vector((kx, 2.6, 0.75)), 0.07, 0.3, (240, 236, 228), r2=0.04)
        silindir("abajur", O + Vector((kx, 2.6, 1.05)), 0.2, 0.28, (255, 236, 196), r2=0.14, isik=2.2)
        nk = bpy.data.lights.new("abajurisik", "POINT")
        nk.energy = 70
        nk.color = (1.0, 0.82, 0.6)
        nk.shadow_soft_size = 0.4
        ob = bpy.data.objects.new("abajurisik", nk)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = O + Vector((kx, 2.35, 1.1))
    kutu("kitap", O + Vector((BX + 1.55, 2.55, 0.64)), (0.22, 0.3, 0.05), (180, 60, 60), pah=0.01)
    silindir("bardaksu", O + Vector((BX - 1.4, 2.5, 0.67)), 0.04, 0.12, (210, 230, 240), puruz=0.15)
    # yatağın üstünde fotoğraflar
    _cerceve_resim(O, BX - 0.55, 2.1, 0.55, 0.42, (230, 190, 150))
    _cerceve_resim(O, BX + 0.5, 2.15, 0.7, 0.5, (140, 180, 210))
    # sağda perdeli pencere
    _pencere(O, 2.3, 1.85, 1.4, 1.5, "sehir")
    for s_ in (-1, 1):
        kutu("perde", O + Vector((2.3 + s_ * 1.0, 2.74, 1.75)), (0.42, 0.08, 2.6), (120, 70, 110), pah=0.06, doku=0.2)
    kutu("korniz", O + Vector((2.3, 2.72, 3.08)), (2.8, 0.05, 0.05), (90, 80, 70), pah=0.01, metal=0.3)
    # gardırop
    kutu("gardirop", O + Vector((4.5, 2.5, 1.2)), (1.6, 0.65, 2.4), (236, 228, 214), pah=0.03, puruz=0.6)
    kutu("gardirophat", O + Vector((4.5, 2.17, 1.2)), (0.015, 0.01, 2.3), (170, 160, 150), pah=0)
    for dx in (-0.08, 0.08):
        silindir("gardiropkol", O + Vector((4.5 + dx, 2.15, 1.25)), 0.012, 0.3, (190, 160, 90), metal=0.6, puruz=0.3)
    # zemin: halı, terlikler
    kutu("hali", O + Vector((BX + 0.4, 0.25, 0.01)), (3.2, 1.7, 0.02), (196, 150, 120), pah=0.01, puruz=1.0, doku=0.3)
    kutu("halisinir", O + Vector((BX + 0.4, 0.25, 0.006)), (3.4, 1.9, 0.01), (130, 80, 70), pah=0.01, puruz=1.0)
    for dx in (0.0, 0.16):
        kutu("terlik", O + Vector((BX + 1.25 + dx, 0.48, 0.04)), (0.12, 0.28, 0.07), (230, 150, 170), pah=0.03)
    # oda genel sıcak dolgu ışığı
    nk = bpy.data.lights.new("odaisik", "POINT")
    nk.energy = 160
    nk.color = (1.0, 0.9, 0.78)
    nk.shadow_soft_size = 1.0
    ob = bpy.data.objects.new("odaisik", nk)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = O + Vector((0.0, -0.8, 3.0))


def _bozuk_araba(O, x, y, renk):
    """Yolda kalmış araba (yan görünüş): kaputu açık, motordan ince duman, dörtlüleri yanıp söner, farlar yanar."""
    k = bos("bozukaraba", O + Vector((x, y, 0)))
    k.rotation_euler = Euler((0, 0, math.radians(90)))       # burnu -x'e değil +x'e: yerel +y dünyada -x
    kutu("kasa", (0, 0, 0.6), (1.9, 4.2, 0.62), renk, k, pah=0.2, puruz=0.3, metal=0.3)
    kutu("kabin", (0, 0.35, 1.18), (1.7, 2.1, 0.6), renk, k, pah=0.22, puruz=0.3, metal=0.3)
    kutu("cam", (0, 0.35, 1.2), (1.74, 1.9, 0.46), (40, 55, 72), k, pah=0.14, puruz=0.05, metal=0.2)
    kutu("tampon", (0, -2.12, 0.42), (1.95, 0.12, 0.22), (60, 60, 64), k, pah=0.05)
    kutu("tamponarka", (0, 2.12, 0.42), (1.95, 0.12, 0.22), (60, 60, 64), k, pah=0.05)
    kutu("motor", (0, -1.45, 0.95), (1.5, 0.9, 0.16), (70, 70, 76), k, pah=0.04, metal=0.6, puruz=0.4)
    kap = bos("kaputmentese", (0, -0.98, 0.92), k)
    kap.rotation_euler = Euler((math.radians(-62), 0, 0))     # kaput havada
    kutu("kaput", (0, -0.6, 0.0), (1.86, 1.2, 0.05), renk, kap, pah=0.03, puruz=0.3, metal=0.3)
    for sx in (-1, 1):
        for sy in (-1.35, 1.4):
            silindir("teker", (sx * 0.95, sy, 0.36), 0.36, 0.26, (25, 25, 28), k, (0, math.radians(90), 0))
            silindir("jant", (sx * 1.09, sy, 0.36), 0.2, 0.03, (190, 192, 198), k, (0, math.radians(90), 0), metal=0.8)
        kure("far", (sx * 0.65, -2.12, 0.66), 0.13, (255, 248, 220), k, olcek=(1, 0.4, 0.8), isik=2.5)
        kutu("stop", (sx * 0.72, 2.13, 0.7), (0.32, 0.04, 0.16), (220, 30, 30), k, pah=0.02, isik=3.0)
    flasorler = []
    for sx in (-1, 1):
        for sy in (-2.1, 2.1):
            f = kure("dortlu", (sx * 0.9, sy, 0.62), 0.06, (255, 150, 30), k, isik=2.5)
            if f is not None:
                flasorler.append((f, f.scale.copy()))
    nk = bpy.data.lights.new("dortluisik", "POINT")
    nk.energy = 260
    nk.color = (1.0, 0.55, 0.12)
    nk.shadow_soft_size = 0.5
    ob = bpy.data.objects.new("dortluisik", nk)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = O + Vector((x, y - 1.6, 0.9))
    _CANLI["flasor"].append({"ob": flasorler, "isik": (nk, nk.energy)})
    return k


def m_yol(O):
    """Gece yol kenarı: asfalt, şerit çizgileri, bariyer, arkada kaputu açık yolda kalmış araba (dörtlüler yanıp
    söner), sokak lambası, uzakta şehir ışıkları ve tepeler. Yolda kalma, otostop, kaza sonrası, yol kavgası için."""
    _zemin(O, (92, 96, 82))
    kutu("asfalt", O + Vector((0, 3.6, 0.01)), (60, 4.6, 0.04), (58, 58, 62), pah=0, puruz=0.95, doku=0.3)
    kutu("banket", O + Vector((0, 0.6, 0.02)), (60, 1.6, 0.04), (120, 112, 96), pah=0, puruz=1.0, doku=0.35)
    kutu("kenarcizgi", O + Vector((0, 1.42, 0.035)), (60, 0.12, 0.01), (240, 238, 228), pah=0)
    for i in range(-10, 11):
        kutu("serit", O + Vector((i * 3.0, 4.0, 0.035)), (1.5, 0.14, 0.01), (245, 210, 80), pah=0)
    for i in range(-14, 15):              # karşı taraftaki bariyer ve dikmeleri
        kutu("bariyer", O + Vector((i * 2.0, 6.1, 0.62)), (2.0, 0.06, 0.28), (190, 194, 200), pah=0.02, metal=0.6,
             puruz=0.35)
        silindir("bariyerdikme", O + Vector((i * 2.0, 6.15, 0.36)), 0.05, 0.72, (120, 122, 126), metal=0.5)
        kutu("reflektor", O + Vector((i * 2.0, 6.06, 0.66)), (0.08, 0.02, 0.06), (255, 180, 60), pah=0, isik=4.0)
    _bozuk_araba(O, 1.6, 2.9, (196, 54, 48))
    # sokak lambası (yol tarafına uzanan kol)
    silindir("direk", O + Vector((-3.6, 2.0, 2.4)), 0.06, 4.8, (60, 64, 70), metal=0.6, puruz=0.4)
    kutu("lambakol", O + Vector((-3.6, 2.6, 4.75)), (0.08, 1.2, 0.08), (60, 64, 70), pah=0.02, metal=0.6)
    kutu("lambabas", O + Vector((-3.6, 3.15, 4.68)), (0.3, 0.5, 0.12), (255, 226, 160), pah=0.03, isik=7.0)
    nk = bpy.data.lights.new("yollamba", "SPOT")
    nk.energy = 900
    nk.color = (1.0, 0.86, 0.62)
    nk.spot_size = math.radians(80)
    nk.spot_blend = 0.6
    ob = bpy.data.objects.new("yollamba", nk)
    bpy.context.scene.collection.objects.link(ob)
    ob.location = O + Vector((-3.6, 2.9, 4.6))
    # uyarı üçgeni
    for a in range(3):
        aci = a * 2 * math.pi / 3
        kutu("ucgen", O + Vector((-1.4 + 0.13 * math.sin(aci), 2.1, 0.2 + 0.13 * math.cos(aci))), (0.3, 0.02, 0.04),
             (235, 40, 30), pah=0, don=(0, -aci + math.pi / 2, 0), isik=1.5)
    # uzakta tepeler ve şehir ışıkları
    for i, (x, h_) in enumerate(((-20, 5), (-9, 7), (3, 6), (15, 8), (26, 5))):
        kure("tepe", O + Vector((x, 34, -1.0)), 9.0, (52, 66, 60), olcek=(1.4, 0.6, h_ / 9.0), seg=20, puruz=1.0)
    import random
    r = random.Random(11)
    for _ in range(70):
        kure("sehirisik", O + Vector((r.uniform(-28, 28), r.uniform(26, 30), r.uniform(0.4, 3.2))), r.uniform(0.05, 0.12),
             r.choice([(255, 220, 150), (255, 240, 210), (200, 220, 255)]), seg=6, isik=6.0)
    _bulutlar(O)


MEKANLAR = {"sokak": m_sokak, "ofis": m_ofis, "ev": m_ev, "kafe": m_kafe, "bar": m_kafe, "okul": m_okul,
            "sinif": m_okul, "banka": m_banka, "park": m_park, "hastane": m_hastane,
            "siper": m_siper, "havaalani": m_havaalani, "ameliyathane": m_ameliyathane, "otobus": m_otobus,
            "orman": m_orman, "sinema": m_sinema, "tiyatro": m_sinema, "mutfak": m_mutfak, "karakol": m_karakol,
            "ucak": m_ucak, "mahkeme": m_mahkeme, "dugun": m_dugun, "market": m_market,
            "malikane": m_malikane, "restoran": m_restoran, "koy": m_koy, "plaj": m_plaj, "insaat": m_insaat,
            "galeri": m_galeri, "otel": m_otel, "kuyumcu": m_kuyumcu, "spor": m_spor, "kuafor": m_kuafor, "asansor": m_asansor, "metro": m_metro, "mezarlik": m_mezarlik, "cezaevi": m_cezaevi, "cati": m_cati, "yatak_odasi": m_yatak_odasi, "yol": m_yol, "istasyon": m_istasyon}
BENZER = {"istasyon": "istasyon", "gar": "istasyon", "peron": "istasyon", "tren_istasyonu": "istasyon", "station": "istasyon", "train_station": "istasyon", "yol": "yol", "otoyol": "yol", "yol_kenari": "yol", "otoban": "yol", "highway": "yol", "road": "yol", "araba": "yol", "otostop": "yol", "yatak_odasi": "yatak_odasi", "yatakodasi": "yatak_odasi", "yatak": "yatak_odasi", "bedroom": "yatak_odasi", "cocuk_odasi": "yatak_odasi", "uyku": "yatak_odasi", "cati": "cati", "çatı": "cati", "rooftop": "cati", "teras": "cati", "roof": "cati", "mezar": "mezarlik", "kabir": "mezarlik", "cemetery": "mezarlik", "graveyard": "mezarlik",
          "metro": "metro", "tren": "metro", "subway": "metro", "vagon": "metro", "marmaray": "metro",
          "tramvay": "metro", "asansor": "asansor", "elevator": "asansor", "lift": "asansor", "kuafor": "kuafor", "berber": "kuafor", "guzellik": "kuafor", "salon_guzellik": "kuafor",
          "barber": "kuafor", "hair": "kuafor", "spor": "spor", "gym": "spor", "fitness": "spor", "antrenman": "spor", "idman": "spor",
          "kuyumcu": "kuyumcu", "mucevher": "kuyumcu", "jewelry": "kuyumcu", "jeweler": "kuyumcu",
          "altin": "kuyumcu", "galeri": "galeri", "showroom": "galeri", "bayi": "galeri", "oto": "galeri",
          "otel": "otel", "hotel": "otel", "resepsiyon": "otel", "lobi": "otel", "pansiyon": "otel",
          "insaat": "insaat", "santiye": "insaat", "construction": "insaat",
          "plaj": "plaj", "sahil": "plaj", "deniz": "plaj", "beach": "plaj", "tatil": "plaj", "kumsal": "plaj",
          "malikane": "malikane", "villa": "malikane", "konak": "malikane", "saray": "malikane", "mansion": "malikane",
          "zengin": "malikane", "yali": "malikane", "koy": "koy", "village": "koy", "ciftlik": "koy", "tarla": "koy",
          "farm": "koy", "kasaba": "koy", "restoran": "restoran", "lokanta": "restoran",
          "restaurant": "restoran", "dugun": "dugun", "nikah": "dugun", "mahkeme": "mahkeme", "market": "market", "cadde": "sokak", "dis": "sokak", "mahalle": "sokak", "pazar": "sokak", "sirket": "ofis", "patron": "ofis",
          "toplanti": "ofis", "salon": "ev", "oda": "ev", "kitchen": "mutfak",
          "kahve": "kafe", "kantin": "kafe", "koridor": "okul", "universite": "okul", "bahce": "park",
          "kir": "orman", "kamp": "orman", "dag": "orman", "nehir": "orman", "kopru": "orman",
          "agac": "orman", "doktor": "hastane", "klinik": "hastane",
          "savas": "siper", "cephe": "siper", "kabin": "ucak", "ucak": "ucak", "polis": "karakol", "emniyet": "karakol", "nezaret": "karakol", "hucre": "cezaevi", "cezaevi": "cezaevi", "hapis": "cezaevi", "hapishane": "cezaevi", "prison": "cezaevi", "jail": "cezaevi", "cell": "cezaevi", "zindan": "cezaevi",
          "adliye": "mahkeme", "durusma": "mahkeme", "hakim": "mahkeme", "court": "mahkeme",
          "wedding": "dugun", "nisan": "dugun", "dugun_salonu": "dugun",
          "bakkal": "market", "magaza": "market", "supermarket": "market", "dukkan": "market", "shop": "market",
          "havalimani": "havaalani", "pist": "havaalani",
          "ameliyat": "ameliyathane", "durak": "otobus",
          "konser": "sinema", "seyirci": "sinema", "gala": "sinema", "film": "sinema", "opera": "sinema"}


_VARLIK = {}
_SON_MEKAN = ["sokak"]


def _varlik_yukle(mid, yol):
    """glTF modelini bir kez içeri al, sahneye bağlı olmayan bir koleksiyonda sakla. Döner: (koleksiyon, yükseklik)."""
    try:
        onceki = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=yol)
        yeni = [o for o in bpy.data.objects if o not in onceki]
    except Exception as e:  # noqa: BLE001
        print("ESYA YUKLENEMEDI", mid, e, flush=True)
        return None
    if not yeni:
        return None
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in yeni if o.type == "MESH" for c in o.bound_box]
    if not pts:
        return None
    mn = Vector((min(q.x for q in pts), min(q.y for q in pts), min(q.z for q in pts)))
    mx = Vector((max(q.x for q in pts), max(q.y for q in pts), max(q.z for q in pts)))
    coll = bpy.data.collections.new(f"_esya_{mid}")
    for o in yeni:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
    coll.instance_offset = ((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z)
    return coll, max(1e-3, mx.z - mn.z)


def esya_koy(mid, yol, konum, yukseklik, don_z=0.0):
    if mid not in _VARLIK:
        _VARLIK[mid] = _varlik_yukle(mid, yol)
    v = _VARLIK[mid]
    if not v:
        return None
    coll, h0 = v
    ob = bpy.data.objects.new(f"esya_{mid}", None)
    ob.instance_type = "COLLECTION"
    ob.instance_collection = coll
    bpy.context.scene.collection.objects.link(ob)
    k = yukseklik / h0
    ob.scale = (k, k, k)
    ob.location = konum
    ob.rotation_euler = Euler((0, 0, don_z))
    return ob


def mekan_esyalari(O, yerlesim, varliklar):
    for mid, x, y, z, h, rz in yerlesim.get(_SON_MEKAN[0], []):
        if mid in varliklar:
            esya_koy(mid, varliklar[mid], O + Vector((x, y, z)), h, rz)


def mekan_kur(yer, O):
    yer = (yer or "sokak").lower()
    f = MEKANLAR.get(yer)
    if f is None:
        f = next((MEKANLAR[v] for k, v in BENZER.items() if k in yer), m_ev)
    _SON_MEKAN[0] = next((k for k, v in MEKANLAR.items() if v is f), "ev")
    if _SON_MEKAN[0] == "bar":
        _SON_MEKAN[0] = "kafe"
    f(O)
    return "dis" if f in (m_sokak, m_park, m_siper, m_havaalani, m_otobus, m_orman, m_koy, m_plaj, m_insaat, m_mezarlik, m_cati, m_yol, m_istasyon) else "ic"


# ----------------------------------------------------------------------------------------------- eşyalar
def esya(tur, kok):
    k = bos("esya", (0.42, -0.2, 0.8), kok)
    if tur == "para":
        for i in range(3):
            kutu("deste", (0, 0, i * 0.045), (0.34, 0.16, 0.04), (110, 175, 100), k, pah=0.008)
        kutu("bant", (0, 0, 0.05), (0.06, 0.17, 0.13), (240, 225, 160), k, pah=0.005)
    elif tur == "sozlesme":
        kutu("kagit", (0, 0, 0.1), (0.3, 0.02, 0.4), (250, 250, 245), k, pah=0.003, don=(0, 0.2, 0))
        for i in range(5):
            kutu("satir", (0, -0.015, 0.22 - i * 0.05), (0.2, 0.005, 0.012), (60, 60, 70), k, pah=0)
    elif tur == "canta":
        kutu("canta", (0, 0, 0), (0.5, 0.16, 0.36), (95, 60, 35), k, pah=0.03)
        yay("kulp", [(-0.1, 0, 0.18), (-0.08, 0, 0.26), (0.08, 0, 0.26), (0.1, 0, 0.18)], 0.018, (60, 40, 25), k)
    elif tur == "kalem":         # altıgen kurşun kalem
        silindir("kalem", (0, 0, 0.12), 0.035, 0.42, (245, 190, 40), k, (0, math.radians(20), 0), seg=6, puruz=0.4)
        silindir("uc", (0.075, 0, 0.32), 0.035, 0.08, (230, 200, 160), k, (0, math.radians(20), 0), r2=0.004, seg=6)
        silindir("silgi", (-0.075, 0, -0.08), 0.036, 0.06, (230, 120, 140), k, (0, math.radians(20), 0), seg=12)
    elif tur == "telefon":
        kutu("tel", (0, 0, 0.1), (0.13, 0.02, 0.26), (25, 25, 30), k, pah=0.02)
        kutu("telekran", (0, -0.012, 0.1), (0.11, 0.005, 0.22), (90, 170, 240), k, pah=0, isik=1.5)
    elif tur in ("zarf", "mektup"):   # kapalı zarf: kâğıt, kapak üçgeni, kırmızı mühür
        kutu("zarf", (0, 0, 0.1), (0.36, 0.02, 0.24), (245, 238, 220), k, pah=0.004, don=(0, 0.15, 0))
        yay("zarfkapak", [(-0.17, -0.013, 0.21), (0, -0.013, 0.08), (0.17, -0.013, 0.21)], 0.006, (190, 180, 160), k)
        silindir("muhur", (0, -0.016, 0.1), 0.035, 0.012, (180, 30, 35), k, (math.radians(90), 0, 0))
    elif tur == "anahtar":
        silindir("anahtarbas", (-0.1, 0, 0.12), 0.06, 0.02, (225, 185, 70), k, (math.radians(90), 0, 0), metal=0.7, puruz=0.3)
        kutu("anahtargovde", (0.04, 0, 0.12), (0.22, 0.02, 0.03), (225, 185, 70), k, pah=0.005, metal=0.7, puruz=0.3)
        for i in range(2):
            kutu("anahtardis", (0.1 + i * 0.05, 0, 0.09), (0.025, 0.02, 0.05), (225, 185, 70), k, pah=0, metal=0.7)
    elif tur == "yuzuk":           # açık kadife kutu, içinde parlak yüzük
        kutu("yuzukkutu", (0, 0, 0.09), (0.26, 0.22, 0.16), (150, 25, 40), k, pah=0.03, puruz=0.8)
        kutu("yuzukkapak", (0, 0.11, 0.24), (0.26, 0.04, 0.19), (150, 25, 40), k, pah=0.03, don=(math.radians(-20), 0, 0))
        kutu("yuzukic", (0, -0.005, 0.175), (0.22, 0.18, 0.012), (240, 235, 225), k, pah=0)
        silindir("yuzuk", (0, -0.03, 0.24), 0.065, 0.02, (235, 200, 90), k, (math.radians(90), 0, 0), metal=0.9, puruz=0.2)
        kure("tas", (0, -0.03, 0.32), 0.035, (220, 240, 255), k, seg=12, isik=2.0)
    elif tur == "hediye":
        kutu("hediye", (0, 0, 0.12), (0.3, 0.26, 0.24), (220, 60, 80), k, pah=0.01)
        kutu("serit1", (0, 0, 0.12), (0.05, 0.27, 0.25), (250, 215, 90), k, pah=0)
        kutu("serit2", (0, 0, 0.12), (0.31, 0.05, 0.25), (250, 215, 90), k, pah=0)
        for s_ in (-1, 1):
            kure("fiyonk", (s_ * 0.05, 0, 0.27), 0.05, (250, 215, 90), k, olcek=(1.2, 0.6, 0.7), seg=10)
    elif tur == "fotograf":        # beyaz çerçeveli fotoğraf, içinde iki kişi
        kutu("foto", (0, 0, 0.12), (0.26, 0.015, 0.3), (250, 250, 248), k, pah=0.003, don=(0, -0.12, 0))
        kutu("fotoic", (0, -0.009, 0.14), (0.21, 0.004, 0.21), (150, 190, 220), k, pah=0, don=(0, -0.12, 0))
        for s_ in (-1, 1):
            kure("fotokisi", (s_ * 0.05, -0.012, 0.13), 0.035, (240, 215, 190), k, olcek=(1, 0.2, 1), seg=10)
    elif tur == "bilet":
        kutu("bilet", (0, 0, 0.1), (0.32, 0.01, 0.14), (250, 215, 90), k, pah=0.003, don=(0, 0.25, 0))
        kutu("biletcizgi", (0.08, -0.007, 0.1), (0.005, 0.004, 0.13), (180, 140, 50), k, pah=0, don=(0, 0.25, 0))
        kutu("biletyazi", (-0.04, -0.007, 0.12), (0.16, 0.004, 0.025), (120, 60, 40), k, pah=0, don=(0, 0.25, 0))
    elif tur == "ilac":
        silindir("ilac", (0, 0, 0.1), 0.06, 0.18, (230, 140, 50), k, puruz=0.2)
        silindir("ilackapak", (0, 0, 0.21), 0.065, 0.05, (250, 250, 250), k)
        kutu("ilacetiket", (0, -0.058, 0.1), (0.09, 0.006, 0.09), (250, 250, 245), k, pah=0)
    elif tur == "cicek":           # buket: kâğıt huni + renkli çiçek başları
        silindir("buketkagit", (0, 0, 0.1), 0.03, 0.3, (240, 225, 235), k, r2=0.14, don=(0, math.radians(15), 0))
        for i in range(7):
            a = i * 0.9
            kure("buketcicek", (0.04 + math.cos(a) * 0.08, math.sin(a) * 0.06, 0.3 + (i % 3) * 0.03), 0.055,
                 [(230, 60, 90), (250, 240, 240), (250, 170, 60)][i % 3], k, seg=10)
    elif tur == "pasta":           # doğum günü pastası: iki kat, krema damlaları, yanan mumlar
        silindir("pastaalt", (0, 0, 0.07), 0.17, 0.14, (245, 215, 225), k, puruz=0.6, seg=24)
        silindir("pastaust", (0, 0, 0.19), 0.12, 0.1, (250, 235, 240), k, puruz=0.6, seg=24)
        silindir("tabak", (0, 0, -0.005), 0.21, 0.012, (250, 250, 250), k, seg=24)
        for i in range(10):
            a = i * math.tau / 10
            kure("krema", (math.cos(a) * 0.165, math.sin(a) * 0.165, 0.13), 0.03, (230, 90, 120), k, seg=8)
        for i in range(3):
            x_ = (i - 1) * 0.06
            silindir("mum", (x_, 0, 0.29), 0.009, 0.1, [(90, 160, 240), (250, 200, 60), (120, 210, 140)][i], k, seg=8)
            kure("alev", (x_, 0, 0.36), 0.016, (255, 190, 80), k, olcek=(1, 1, 1.7), seg=8, isik=4.0)
    elif tur == "gunluk":          # kilitli günlük: deri kapak, altın kilit, sayfa kenarı
        kutu("gunlukkapak", (0, 0, 0.12), (0.24, 0.05, 0.32), (120, 40, 60), k, pah=0.012, puruz=0.8)
        kutu("gunluksayfa", (0.008, 0, 0.12), (0.225, 0.04, 0.3), (245, 238, 215), k, pah=0.002)
        kutu("gunlukkayis", (0.115, -0.006, 0.12), (0.03, 0.055, 0.06), (225, 185, 70), k, pah=0.004, metal=0.8, puruz=0.3)
        kure("gunlukkalp", (0, -0.027, 0.16), 0.03, (225, 185, 70), k, olcek=(1, 0.3, 1), seg=10, isik=0.4)
    elif tur == "kolye":           # dik açık kutu: lacivert kapak, krem saten, asılı altın kolye ve kırmızı taş
        kutu("kolyetaban", (0, -0.03, 0.04), (0.3, 0.12, 0.08), (25, 35, 80), k, pah=0.015, puruz=0.8)
        kutu("kolyekapak", (0, 0.03, 0.22), (0.3, 0.05, 0.3), (25, 35, 80), k, pah=0.02, puruz=0.8)
        kutu("kolyeic", (0, 0.002, 0.22), (0.26, 0.01, 0.26), (245, 238, 225), k, pah=0, puruz=0.9)
        for i in range(13):
            a = math.pi * (0.08 + 0.84 * i / 12)
            kure("kolyezincir", (math.cos(a) * 0.085, -0.006, 0.3 - math.sin(a) * 0.1), 0.012, (240, 200, 80), k,
                 seg=8, isik=1.0)
        kure("kolyetas", (0, -0.01, 0.17), 0.03, (235, 50, 85), k, olcek=(1, 0.6, 1.25), seg=12, isik=2.2)
    elif tur == "balon":           # elde tutulan üç uçan balon: parlak, hafif yukarı uzamış, ince iplerle ele iner
        for i, (bx, bz, renk) in enumerate(((-0.13, 0.82, (235, 60, 80)), (0.0, 0.95, (250, 200, 50)),
                                             (0.14, 0.8, (70, 150, 235)))):
            kure("balon", (bx, 0, bz), 0.15, renk, k, olcek=(1, 1, 1.2), puruz=0.18, seg=24, isik=0.25)
            kure("balondugum", (bx * 0.95, 0, bz - 0.19), 0.02, renk, k, seg=8)
            yay("balonip", [(bx * 0.95, 0, bz - 0.2), (bx * 0.5, 0, bz * 0.5), (0, 0, 0.05)], 0.004,
                (240, 240, 240), k)
    elif tur == "semsiye":         # açık şemsiye: elden başın üstüne uzanan sap, kubbe, uçlarda kaburga ucu
        sr = (150, 30, 45)
        yay("semsiyesap", [(0, 0, -0.05), (-0.12, 0, 0.9), (-0.3, 0, 1.9)], 0.018, (40, 40, 44), k)
        yay("semsiyekulp", [(0, 0, -0.05), (0.02, 0, -0.14), (0.09, 0, -0.13)], 0.022, (60, 40, 30), k)
        kure("semsiye", (-0.32, 0, 1.92), 0.78, sr, k, olcek=(1.0, 1.0, 0.42), puruz=0.5, seg=10)
        kure("semsiyeic", (-0.32, 0, 1.88), 0.76, tuple(int(c * 0.6) for c in sr), k, olcek=(1.0, 1.0, 0.36), seg=10)
        kure("semsiyetepe", (-0.32, 0, 2.27), 0.035, (40, 40, 44), k, seg=8)
    elif tur == "valiz":           # tekerlekli valiz: elde teleskop sap, gövde yere kadar iner, altta iki teker
        vr = (40, 95, 110)
        kutu("valiz", (0, 0.06, -0.47), (0.42, 0.24, 0.6), vr, k, pah=0.05, puruz=0.45)
        for x_ in (-0.12, 0.12):                                  # ön yüzde dikey kabartma çizgiler
            kutu("valizcizgi", (x_, -0.065, -0.47), (0.03, 0.01, 0.54), tuple(int(c * 0.75) for c in vr), k, pah=0.005)
        kutu("valizfermuar", (0, 0.06, -0.165), (0.43, 0.25, 0.012), (30, 30, 34), k, pah=0)
        for x_ in (-0.09, 0.09):
            silindir("valizsap", (x_, 0.14, -0.08), 0.012, 0.17, (170, 175, 180), k, metal=0.6, seg=8)
            kure("valizteker", (x_ * 1.8, 0.14, -0.78), 0.035, (25, 25, 28), k, seg=10)
        kutu("valiztutamak", (0, 0.14, 0.01), (0.24, 0.04, 0.035), (30, 30, 34), k, pah=0.012)
        kutu("valizetiket", (0.22, 0.06, -0.3), (0.01, 0.08, 0.1), (240, 200, 60), k, pah=0.004)
    elif tur == "bebek":           # kundaktaki bebek: yumuşak battaniye, dışarıda yalnız uykulu yüzü ve minik bere
        battaniye = (175, 205, 238)
        kure("kundak", (0, 0, 0.12), 0.16, battaniye, k, olcek=(1.55, 0.85, 0.82), puruz=0.95, seg=24)
        kure("kundakkat", (0.05, -0.02, 0.15), 0.12, (240, 240, 245), k, olcek=(1.2, 0.7, 0.55), puruz=0.95, seg=18)
        kure("bebekyuz", (-0.2, -0.05, 0.2), 0.1, (246, 214, 190), k, seg=24, puruz=0.6)
        kure("bebekbere", (-0.24, -0.02, 0.24), 0.085, battaniye, k, olcek=(1.0, 1.0, 0.8), puruz=0.95, seg=18)
        for s_ in (-1, 1):
            yay("bebekgoz", [(-0.2 + s_ * 0.035 - 0.015, -0.145, 0.205), (-0.2 + s_ * 0.035, -0.152, 0.198),
                             (-0.2 + s_ * 0.035 + 0.015, -0.145, 0.205)], 0.004, (60, 40, 35), k)
            kure("bebekyanak", (-0.2 + s_ * 0.055, -0.135, 0.175), 0.018, (240, 160, 160), k, seg=8)
    elif tur == "koli":            # karton koli (kovulma / taşınma): üstü açık, içinden bitki, kupa, çerçeve taşar
        karton, koyu = (196, 150, 96), (160, 118, 72)
        kutu("koliyan", (0, 0, 0.17), (0.56, 0.38, 0.34), karton, k, pah=0.012, puruz=0.9, doku=0.3)
        kutu("kolibant", (0, -0.192, 0.17), (0.56, 0.006, 0.05), (215, 195, 150), k, pah=0)
        kutu("koliic", (0, 0, 0.335), (0.52, 0.34, 0.01), (90, 66, 40), k, pah=0)
        for s_ in (-1, 1):                                       # açık kapaklar
            kutu("kolikapak", (s_ * 0.36, 0, 0.36), (0.18, 0.37, 0.01), koyu, k, pah=0.004,
                 don=(0, s_ * math.radians(-35), 0))
        silindir("saksi", (-0.14, 0.05, 0.38), 0.07, 0.12, (200, 110, 60), k, r2=0.055, seg=16)
        for i in range(5):
            a_ = i * 1.26
            kure("yaprak", (-0.14 + math.cos(a_) * 0.05, 0.05 + math.sin(a_) * 0.04, 0.5 + (i % 2) * 0.05), 0.06,
                 (70, 160, 80), k, olcek=(1, 0.6, 1.4), seg=10, don=(0, math.cos(a_) * 0.5, a_))
        silindir("kupa", (0.06, -0.04, 0.38), 0.05, 0.11, (230, 80, 70), k, seg=16, puruz=0.3)
        kutu("cerceve", (0.17, 0.06, 0.44), (0.16, 0.02, 0.2), (40, 40, 46), k, pah=0.005, don=(math.radians(-12), 0, 0))
        kutu("cerceveic", (0.17, 0.049, 0.44), (0.12, 0.004, 0.15), (150, 190, 220), k, pah=0,
             don=(math.radians(-12), 0, 0))
    else:
        kure("top", (0, 0, 0.1), 0.12, (230, 200, 60), k)
    k.scale = (0, 0, 0)
    return k


# ----------------------------------------------------------------------------------------------- sahne + kamera
def ortam_isik(sc):
    w = bpy.data.worlds.new("dunya")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes.get("Background")
    bg.inputs[1].default_value = 1.35
    try:     # gökyüzü: ufukta açık, yukarıda koyu mavi
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        rmp = nt.nodes.new("ShaderNodeValToRGB")
        nt.links.new(tc.outputs["Generated"], sep.inputs[0])
        ters = nt.nodes.new("ShaderNodeMath")       # 1 - z: rampanın başı (el[0]) gökyüzünün TEPESİ, sonu ufuk
        ters.operation = "SUBTRACT"
        ters.inputs[0].default_value = 1.0
        nt.links.new(sep.outputs["Z"], ters.inputs[1])
        nt.links.new(ters.outputs[0], rmp.inputs[0])
        rmp.color_ramp.elements[0].position = 0.55     # kadrajda görünen gök ufka yakın (z 0..0.4): mavi oraya
        rmp.color_ramp.elements[0].color = (0.1, 0.33, 0.9, 1)       # tepe: canlı mavi
        rmp.color_ramp.elements[1].position = 0.98
        rmp.color_ramp.elements[1].color = (0.45, 0.65, 0.95, 1)     # ufuk: açık mavi (kenar karartmada gri kalmasın)
        nt.links.new(rmp.outputs[0], bg.inputs[0])
    except Exception:  # noqa: BLE001
        bg.inputs[0].default_value = (0.62, 0.75, 0.95, 1)
    try:     # kameranın gördüğü gökyüzü ayrı: sahneyi aydınlatan ortam ışığı kısık kalsa da gök canlı mavi görünsün
        cikis = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputWorld")
        gk = nt.nodes.new("ShaderNodeBackground")
        gk.name = "GokKamera"
        if bg.inputs[0].is_linked:
            nt.links.new(bg.inputs[0].links[0].from_socket, gk.inputs[0])
        else:
            gk.inputs[0].default_value = bg.inputs[0].default_value
        gk.inputs[1].default_value = 1.35
        lp = nt.nodes.new("ShaderNodeLightPath")
        mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0])
        nt.links.new(bg.outputs[0], mx.inputs[1])
        nt.links.new(gk.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], cikis.inputs["Surface"])
    except Exception as e:  # noqa: BLE001
        print("GOK KAMERA KURULAMADI", e, flush=True)
    gunes = bpy.data.lights.new("gunes", "SUN")
    gunes.energy = 5.0
    gunes.color = (1.0, 0.86, 0.68)          # altın saat sıcaklığı
    gunes.angle = math.radians(4)
    g = bpy.data.objects.new("gunes", gunes)
    sc.collection.objects.link(g)
    g.rotation_euler = Euler((math.radians(58), math.radians(6), math.radians(-38)))
    dolgu = bpy.data.lights.new("dolgu", "SUN")      # karşıdan soğuk, zayıf dolgu
    dolgu.energy = 0.8
    dolgu.color = (0.7, 0.8, 1.0)
    try:
        dolgu.use_shadow = False
    except Exception:  # noqa: BLE001
        pass
    d = bpy.data.objects.new("dolgu", dolgu)
    sc.collection.objects.link(d)
    d.rotation_euler = Euler((math.radians(70), 0, math.radians(150)))


def sinema_son_islem(sc):
    """Sinematik görünüm (örnek videolardaki gibi): parlak yerlerde hafif ışık hâlesi, biraz daha canlı renk ve
    kontrast, kenarlarda yumuşak karartma. Blender sürümü desteklemezse sessizce atlanır."""
    try:
        sc.use_nodes = True
        nt = sc.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new("CompositorNodeRLayers")
        son = rl.outputs["Image"]
        if SIS[0]:
            son = derinlik_sisi(sc, nt, son, rl)
        gl = nt.nodes.new("CompositorNodeGlare")
        for ad, d in (("glare_type", "BLOOM"), ("glare_type", "FOG_GLOW")):
            try:
                setattr(gl, ad, d)
                break
            except Exception:  # noqa: BLE001
                continue
        for ad, d in (("threshold", 0.85), ("mix", -0.75), ("size", 7), ("quality", "MEDIUM")):
            try:
                setattr(gl, ad, d)
            except Exception:  # noqa: BLE001
                pass
        for ad, d in (("Threshold", 0.85), ("Strength", 0.25), ("Size", 0.6)):
            if ad in gl.inputs:
                try:
                    gl.inputs[ad].default_value = d
                except Exception:  # noqa: BLE001
                    pass
        nt.links.new(son, gl.inputs["Image"])
        son = gl.outputs["Image"]
        hs = nt.nodes.new("CompositorNodeHueSat")
        hs.name = "duygu_hs"
        for ad, d in (("Saturation", 1.14 if SINEMA[0] else 1.07), ("Value", 1.0)):     # örnekler gibi canlı renk
            if ad in hs.inputs:
                hs.inputs[ad].default_value = d
        nt.links.new(son, hs.inputs["Image"])
        son = hs.outputs["Image"]
        bc = nt.nodes.new("CompositorNodeBrightContrast")
        if "Contrast" in bc.inputs:
            bc.inputs["Contrast"].default_value = 12.0 if SINEMA[0] else 2.0
        nt.links.new(son, bc.inputs["Image"])
        son = bc.outputs["Image"]
        # kenar karartma: bulanık elips maske ile çarp
        try:
            el = nt.nodes.new("CompositorNodeEllipseMask")
            if "Size" in el.inputs:     # Blender 4.5+: boyut girişte; el.width ise düğümün EKRAN genişliği (hata
                el.inputs["Size"].default_value = (1.05, 0.95)     # vermez, maske 0.2x0.1 kalır, kare kararırdı)
            else:
                el.width, el.height = 1.1, 1.0
            bl = nt.nodes.new("CompositorNodeBlur")
            try:
                bl.size_x, bl.size_y = 260, 260
                bl.use_relative = False
            except Exception:  # noqa: BLE001
                if "Size" in bl.inputs:
                    bl.inputs["Size"].default_value = (260, 260)
            nt.links.new(el.outputs[0], bl.inputs[0])
            mr = nt.nodes.new("CompositorNodeMapRange")
            mr.inputs[3].default_value, mr.inputs[4].default_value = (0.62, 1.04) if SINEMA[0] else (0.86, 1.03)
            nt.links.new(bl.outputs[0], mr.inputs[0])
            mx = nt.nodes.new("CompositorNodeMixRGB")
            mx.blend_type = "MULTIPLY"
            mx.inputs[0].default_value = 1.0
            nt.links.new(son, mx.inputs[1])
            nt.links.new(mr.outputs[0], mx.inputs[2])
            son = mx.outputs[0]
        except Exception as e:  # noqa: BLE001
            print("KARARTMA YOK", e, flush=True)
        if SINEMA[0]:      # sinema renk tonu: gölgeler hafif camgöbeği, açıklar sıcak (film havası)
            try:
                cb = nt.nodes.new("CompositorNodeColorBalance")
                cb.correction_method = "LIFT_GAMMA_GAIN"
                cb.name = "duygu_cb"
                cb.lift = (0.97, 1.0, 1.03)
                cb.gamma = (1.0, 1.0, 1.0)
                cb.gain = (1.04, 1.0, 0.94)
                nt.links.new(son, cb.inputs["Image"])
                son = cb.outputs["Image"]
            except Exception as e:  # noqa: BLE001
                print("RENK TONU YOK", e, flush=True)
        cp = nt.nodes.new("CompositorNodeComposite")
        nt.links.new(son, cp.inputs["Image"])
    except Exception as e:  # noqa: BLE001
        print("SON ISLEM YOK", e, flush=True)
        try:
            sc.use_nodes = False
        except Exception:  # noqa: BLE001
            pass


def _motor(sc, ornek):
    for ad in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            sc.render.engine = ad
            break
        except TypeError:
            continue
    ee = sc.eevee
    for ozellik, deger in (("taa_render_samples", ornek), ("use_gtao", True), ("use_soft_shadows", True),
                           ("shadow_ray_count", 1), ("use_shadows", True), ("gtao_distance", 0.6),
                           ("use_raytracing", False), ("fast_gi_distance", 2.0)):
        # ışın izleme + 2 gölge ışını: mat çizgi film sahnelerinde görüntü neredeyse aynı (ortalama fark <%1),
        # ama kare başına ~%15-20 (ekran kartında daha fazla) yavaşlatıyordu: günde 6 bölüm yetişsin
        try:
            setattr(ee, ozellik, deger)
        except Exception:  # noqa: BLE001
            pass
    try:
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.exposure = -0.5
    except Exception:  # noqa: BLE001
        pass


def _bak(cam, hedef):
    cam.rotation_euler = (hedef - cam.location).to_track_quat("-Z", "Y").to_euler()


def _yumusak(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def _sicra(u):
    """Çizgi film girişi: hedefi biraz aşıp geri oturur (ease-out-back), hareket 'kasık' değil canlı görünür."""
    u = max(0.0, min(1.0, u)) - 1
    return 1 + 2.70158 * u ** 3 + 1.70158 * u ** 2


def _jest_guc(u, gir, cik):
    """Jestin gücü: hızlı ve hafif taşarak girer, yumuşak çıkar."""
    a, b = u / gir, (1 - u) / cik
    return _sicra(a) if a < 1 and a <= b else _yumusak(min(b, 1.0))


_DIRSEK = {}      # omuz eklemi adı -> dirsek eklemi (sinema karakteri)


def _kol(pv, s, ileri, yana, dirsek=None):
    """ileri: kolu öne (kameraya) kaldır (radyan), yana: dışa aç (radyan), dirsek: ön kolu öne bük (radyan).
    dirsek verilmezse kol kalktıkça doğal olarak bükülür (dümdüz çubuk kol gibi durmasın)."""
    pv.rotation_euler = Euler((-ileri, -s * yana, 0))
    dv = _DIRSEK.get(pv.name)
    if dv is not None:
        if dirsek is None:
            dirsek = 0.14 + 0.45 * min(1.0, max(0.0, ileri))
        dv.rotation_euler = Euler((-dirsek, 0, 0))


KAVUS_BUKUM = 0.7     # kol kavuşturmada üst kolun içe burkulması (ön kollar göğüste çaprazlansın)
HAREKETLER = ("sarilma", "el_sikisma", "kosma", "kutlama", "el_sallama", "omuz_silkme", "diz_cokme",
              "isaret_etme", "kol_kavusturma", "yuz_kapama", "telefon_konusma", "tokat",
              "evet", "hayir", "gitme", "teklif", "bayilma", "kafa_kasima", "alkis", "fikir", "el_ovusturma", "dans", "selfie", "saat_bakma", "kalp_kirilmasi", "sus")
ALKIS_KOL = (1.25, 0.32, 0.95)     # alkışlarken kol: ileri, yana (eller açık), dirsek; eller göğüs önünde birleşir
KASIMA_KOL = (0.3, 2.9, 1.8, 0.0, 1.5)   # başını kaşırken kol: ileri, yana, dirsek, burkulma, uzama
BAYILAN_IFADE = ("sok", "saskin", "korku", "aglama", "uzgun")
BAYILMA_AN = 1.2    # bayılanın yere düştüğü an (hikaye_kafa "dusme" sesini buna göre koyar)
SELFIE_AN = 1.3     # selfie flaşının patladığı an (sn); hikaye_kafa deklanşör sesini buna göre koyar
KALP_KIRIK_AN = 1.15  # kalbin çatlayıp ikiye ayrıldığı an (sn); hikaye_kafa kırılma sesini buna göre koyar
FIKIR_AN = 0.7      # fikir ampulünün yandığı an (sn); hikaye_kafa "ding" sesini buna göre koyar
TOKAT_AN = 1.4      # tokadın yüze değdiği an (sahne başından sn); hikaye_kafa sesi ve sarsıntıyı buna göre koyar
TEL_KOL = (1.7, 0.0, 1.6, 1.2, 1.15)   # telefonu kulağa tutan kol: ileri, yana, dirsek, dışa dönüş, uzama
TEL_YER = (0.43, -0.2, 1.74)         # telefonun yeri (karakter kökünde): kulaktan ağza doğru, ekranı dışa dönük
YUZ_KOL = (1.55, -0.02, 1.3, 0.35, 1.5)   # yüzünü kapatırken kol: ileri, yana, dirsek, içe burkulma, uzama (çizgi film)


HAYVANLAR = ("kopek", "kedi")
HAYVAN_RENK = {"kopek": ((205, 145, 72), (245, 222, 182), (140, 90, 45)),     # gövde, ağız/göğüs, kulak
               "kedi": ((232, 142, 62), (250, 236, 214), (190, 100, 40))}


def hayvan(tur, konum, kok, yon=1.0):
    """Çizgi film evcil hayvan (karakterlerle aynı dil: yuvarlak hatlar, iki tonlu gölge, siyah dış çizgi).
    köpek: ayakta, kuyruk sallar; kedi: oturur, kuyruğu süzülür. Baş kameraya ve sahibine yarı dönük."""
    if tur not in HAYVANLAR:
        return None
    ana, acik, kulak = HAYVAN_RENK[tur]
    m_ana, m_acik, m_kulak = _toon2(ana, 0.6), _toon2(acik, 0.66), _toon2(kulak, 0.58)
    siyah = _toon2((22, 22, 26), 0.7)
    k = bos("hayvan", konum, kok)
    cer, goz = [], []
    s = 1.0 if yon >= 0 else -1.0
    if tur == "kopek":
        govde = bos("hgovde", (0, 0, 0), k)
        cer.append(kure("hg", (0, 0, 0.56), 0.3, ana, govde, (1.45, 0.88, 0.82), seg=24, malz=m_ana))
        cer.append(kure("hgogus", (s * 0.27, -0.1, 0.52), 0.2, acik, govde, (0.8, 0.7, 1.0), seg=18, malz=m_acik))
        for dx in (-0.27, 0.27):
            for dy in (-0.13, 0.13):
                b = silindir("hbacak", (dx, dy, 0.2), 0.07, 0.4, ana, govde, seg=10)
                b.material_slots[0].material = m_ana
                cer.append(b)
                cer.append(kure("hpati", (dx + s * 0.03, dy - 0.02, 0.03), 0.075, acik, govde, (1.2, 1.1, 0.6),
                                seg=10, malz=m_acik))
        bas = bos("hbas", (s * 0.42, 0, 0.86), govde)
        bas.rotation_euler = (0, 0, s * 0.55)
        cer.append(kure("hkafa", (0, 0, 0), 0.25, ana, bas, (1.0, 0.95, 0.92), seg=24, malz=m_ana))
        cer.append(kure("hburun", (0, -0.22, -0.07), 0.13, acik, bas, (1.0, 1.15, 0.78), seg=18, malz=m_acik))
        kure("hburunuc", (0, -0.36, -0.03), 0.045, (25, 22, 24), bas, (1.25, 0.8, 0.9), seg=10, malz=siyah)
        dil = kure("hdil", (0, -0.31, -0.15), 0.045, (230, 110, 120), bas, (1.0, 0.7, 1.4), seg=10,
                   malz=_toon2((230, 110, 120), 0.65))
        kulaklar = []
        for x_ in (-1, 1):
            kp = bos("hkulakpv", (x_ * 0.2, 0, 0.12), bas)
            kp.rotation_euler = (0, x_ * 0.25, 0)
            cer.append(kure("hkulak", (x_ * 0.04, 0, -0.14), 0.11, kulak, kp, (0.45, 0.85, 1.5), seg=14, malz=m_kulak))
            kulaklar.append(kp)
        kuyruk = bos("hkuyrukpv", (-s * 0.42, 0, 0.66), govde)
        ky = silindir("hkuyruk", (0, 0, 0.17), 0.04, 0.34, ana, kuyruk, r2=0.025, seg=8)
        ky.material_slots[0].material = m_ana
        cer.append(ky)
        kuyruk.rotation_euler = (0, -s * 0.6, 0)
        goz_z, goz_y, goz_r = 0.07, -0.21, 0.05
    else:
        govde = bos("hgovde", (0, 0, 0), k)
        cer.append(kure("hg", (0, 0, 0.27), 0.23, ana, govde, (0.95, 0.85, 1.2), seg=24, malz=m_ana))
        cer.append(kure("hgogus", (0, -0.12, 0.3), 0.15, acik, govde, (0.9, 0.6, 1.2), seg=16, malz=m_acik))
        for dx in (-0.09, 0.09):
            b = silindir("hbacak", (dx, -0.13, 0.13), 0.045, 0.26, ana, govde, seg=10)
            b.material_slots[0].material = m_ana
            cer.append(b)
            cer.append(kure("hpati", (dx, -0.16, 0.02), 0.05, acik, govde, (1.0, 1.3, 0.6), seg=10, malz=m_acik))
        for dx in (-0.17, 0.17):            # oturan arka bacaklar
            cer.append(kure("harka", (dx, 0.02, 0.12), 0.11, ana, govde, (0.7, 1.2, 0.8), seg=14, malz=m_ana))
        bas = bos("hbas", (0, -0.02, 0.62), govde)
        bas.rotation_euler = (0, 0, s * 0.25)
        cer.append(kure("hkafa", (0, 0, 0), 0.2, ana, bas, (1.1, 0.95, 0.9), seg=24, malz=m_ana))
        cer.append(kure("hburun", (0, -0.15, -0.06), 0.08, acik, bas, (1.3, 0.8, 0.75), seg=14, malz=m_acik))
        kure("hburunuc", (0, -0.21, -0.03), 0.025, (220, 120, 130), bas, (1.3, 0.8, 0.8), seg=8,
             malz=_toon2((220, 120, 130), 0.65))
        dil = None
        kulaklar = []
        for x_ in (-1, 1):
            kp = bos("hkulakpv", (x_ * 0.13, 0, 0.13), bas)
            kp.rotation_euler = (0, x_ * 0.35, 0)
            kl = silindir("hkulak", (0, 0, 0.07), 0.075, 0.16, ana, kp, r2=0.005, seg=4)
            kl.material_slots[0].material = m_ana
            cer.append(kl)
            kure("hkulakic", (0, -0.03, 0.05), 0.04, (240, 160, 165), kp, (0.8, 0.3, 1.3), seg=8,
                 malz=_toon2((240, 160, 165), 0.65))
            kulaklar.append(kp)
            for z_, a_ in ((-0.04, 0.12), (-0.07, -0.05)):     # bıyıklar
                yay("hbiyik", [Vector((x_ * 0.07, -0.19, z_)), Vector((x_ * 0.2, -0.2, z_ + a_ * 0.4)),
                               Vector((x_ * 0.3, -0.18, z_ + a_))], 0.004, (40, 34, 34), bas)
        kuyruk = bos("hkuyrukpv", (0.0, 0.2, 0.08), govde)
        noktalar = [Vector((s * 0.12 * math.sin(u * 2.2), 0.06 * u, 0.02 + 0.42 * u * u)) for u in
                    (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)]
        yay("hkuyruk", noktalar, 0.035, ana, kuyruk)
        goz_z, goz_y, goz_r = 0.04, -0.165, 0.045
    for x_ in (-1, 1):                     # gözler: büyük siyah, parlak benekli (sevimli)
        g = kure("hgoz", (x_ * (0.1 if tur == "kopek" else 0.085), goz_y, goz_z), goz_r, (20, 20, 24), bas,
                 (1.0, 0.6, 1.15), seg=12, malz=siyah)
        kure("hgozisik", (x_ * 0.09 + 0.015, goz_y - 0.035, goz_z + 0.025), goz_r * 0.32, (255, 255, 255), bas,
             seg=8, isik=1.0)
        g["z0"] = g.scale.z
        goz.append(g)
    for ob in cer:
        cerceve(ob, 0.018)
    return {"tur": tur, "kok": k, "govde": govde, "bas": bas, "kuyruk": kuyruk, "kulak": kulaklar, "goz": goz,
            "dil": dil, "yon": s, "bas_don": bas.rotation_euler[2], "z0": k.location.z,
            "dunya": (kok.location if kok is not None else Vector((0, 0, 0))) + Vector(konum) + bas.location}


def hayvan_konum(ks):
    """Hayvanın yeri: tek kişide yanında, iki kişide aralarının önünde (yüzleri kapatmayacak kadar alçak)."""
    if not ks:
        return Vector((0.9, -0.35, 0)), 1.0
    if len(ks) == 1:
        x = ks[0]["x"] + (1.05 if ks[0]["x"] <= 0.3 else -1.05)      # yanında, biraz geride: yakın çekimde öne taşmasın
        return Vector((x, 0.2, 0)), (1.0 if ks[0]["x"] > x else -1.0)
    return Vector((0.0, -0.75, 0)), (1.0 if (sum(c["x"] for c in ks) % 2) >= 0 else -1.0)


def hayvan_oynat(hy, t, dt, duygu, kam=None):
    """Kuyruk, nefes, baş eğme, göz kırpma; duyguya göre: mutlu/heyecan zıplar ve hızlı sallar, üzgün başı ve kuyruğu düşük."""
    if not hy:
        return
    s = hy["yon"]
    uzgun = duygu in ("uzgun", "korku")
    neseli = duygu in ("mutlu", "heyecan")
    nefes = 1.0 + 0.025 * math.sin(t * (5.0 if neseli else 3.0))
    hy["govde"].scale = (1.0, 1.0, nefes)
    egim = math.sin(t * 1.3 + 0.7) * 0.12 + (0.22 if math.sin(t * 0.37) > 0.6 else 0.0)     # ara ara merakla baş eğer
    bas_x = -0.28 if uzgun else 0.0
    yon_z = hy["bas_don"]
    if kam is not None:                    # baş kameraya döner (yüz hep görünsün); gövdeye göre sınırlı
        d = kam.location - hy["dunya"]
        yon_z = max(-1.35, min(1.35, math.atan2(d.x, -d.y)))
        try:                               # yakın çekimde kadrajın altından yarım taşan hayvan görünmesin
            from bpy_extras.object_utils import world_to_camera_view
            sc = bpy.context.scene
            bpy.context.view_layer.update()
            p = world_to_camera_view(sc, kam, hy["dunya"])
            gorunur = p.z > 0 and p.y > 0.12 and -0.05 < p.x < 1.05
            hy["kok"].scale = (1, 1, 1) if gorunur else (0, 0, 0)
        except Exception:  # noqa: BLE001
            pass
    hy["bas"].rotation_euler = (bas_x, egim * s, yon_z + 0.08 * math.sin(t * 0.9))
    if hy["tur"] == "kopek":
        hiz, gen = (14.0, 0.75) if neseli else ((2.5, 0.15) if uzgun else (8.0, 0.45))
        hy["kuyruk"].rotation_euler = (math.sin(t * hiz) * gen, -s * (0.15 if uzgun else 0.75), 0)
        hy["kok"].location.z = hy["z0"] + (0.07 * abs(math.sin(t * 6.5)) if neseli else 0.0)
        for i, kp in enumerate(hy["kulak"]):
            kp.rotation_euler = (0, (i * 2 - 1) * (0.1 if uzgun else 0.25 + 0.08 * math.sin(t * 6.5)), 0)
        if hy["dil"] is not None:
            hy["dil"].hide_render = uzgun
    else:
        hy["kuyruk"].rotation_euler = (0, 0, math.sin(t * (1.8 if not neseli else 3.2)) * 0.35)
        for i, kp in enumerate(hy["kulak"]):
            kp.rotation_euler = (-0.35 if uzgun else 0.0, (i * 2 - 1) * (0.6 if uzgun else 0.35), 0)
    faz = (t + (0.6 if hy["tur"] == "kedi" else 0.0)) % 3.4
    kirp = 0.12 if faz < 0.12 else 1.0
    if hy["tur"] == "kedi" and neseli:           # mutlu kedi: gözler yarı kapalı (keyifli)
        kirp = min(kirp, 0.45)
    for g in hy["goz"]:
        g.scale.z = g["z0"] * kirp


def telefon_kulakta(es, ks, t, dt):
    """telefon_konusma: telefonu tutan kişi kolunu kaldırıp telefonu kulağına götürür, konuşurken hafif sallanır."""
    c = next((x for x in ks if x["kok"] == es.parent), None)
    if c is None:
        return
    u = _yumusak(max(0.0, min(1.0, (dt - 0.25) / 0.4)))
    if u <= 0:
        return
    ile, yan, dir_, don_, uza = TEL_KOL
    for pv, s_ in c.get("kollar", []):
        if s_ == 1:                                    # dirsek yana açılır, el kulağa çıkar
            _kol(pv, s_, ile * u, yan * u, dir_ * u)
            pv.rotation_euler.z = don_ * u
            pv.scale = (1 + (uza - 1) * u,) * 3
    tx, ty, tz = TEL_YER
    es.location = Vector((0.42 + (tx - 0.42) * u, -0.2 + (ty + 0.2) * u, 0.8 + (tz - 0.8) * u))
    es.rotation_euler = Euler((0.0, 0.6 * u, math.radians(40) * u))      # ekran yarı kameraya: telefon seçilsin
    c["kok"].rotation_euler.y += 0.035 * math.sin(t * 1.7) * u          # telefonla konuşurken hafif yana yatar


def koli_tasi(es, ks, t, dt):
    """Koliyi tutan kişi iki koluyla önünde, göğüs hizasında taşır (eşya elde değil, gövdenin önünde durur)."""
    c = next((x for x in ks if x["kok"] == es.parent), None)
    if c is None:
        return
    u = _yumusak(max(0.0, min(1.0, (dt - 0.2) / 0.35)))
    for pv, s_ in c.get("kollar", []):
        _kol(pv, s_, 1.05 * u, -0.12 * u, 0.55 * u)
    es.location = Vector((0.42 * (1 - u), -0.2 - 0.32 * u, 0.8 + 0.2 * u + 0.006 * math.sin(t * 5.2) * u))
    es.rotation_euler = Euler((0.0, 0.0, 0.0))


def bebek_tasi(es, ks, t, dt):
    """Bebeği tutan kişi iki koluyla göğsünde beşik gibi tutar ve hafifçe sallar."""
    c = next((x for x in ks if x["kok"] == es.parent), None)
    if c is None:
        return
    u = _yumusak(max(0.0, min(1.0, (dt - 0.2) / 0.35)))
    for pv, s_ in c.get("kollar", []):
        _kol(pv, s_, 0.8 * u, -0.22 * u, 0.95 * u)
    sal = math.sin(t * 2.4) * u
    es.location = Vector((0.42 * (1 - u), -0.2 - 0.22 * u, 0.8 + 0.3 * u))
    es.rotation_euler = Euler((0.0, 0.08 * sal, 0.05 * sal))


def selfie_cek(es, ks, t, dt):
    """selfie: telefon çekenin sağ eline bağlı; kolunu yana-yukarı kaldırır, telefon başının üstünde kendine dönük,
    SELFIE_AN'da flaş patlar."""
    c = next((x for x in ks if x.get("selfieci")), None)
    if c is None:
        return
    u = _yumusak(max(0.0, min(1.0, (dt - 0.2) / 0.45)))
    for pv, s_ in c.get("kollar", []):
        if s_ == c.get("selfie_kol", 1):
            _kol(pv, s_, 0.45 * u, 2.55 * u, 0.3 * u)
    es.location = Vector((0.0, -0.01, -0.33))
    es.rotation_euler = Euler((math.pi - 0.25 * u, 0.0, math.pi * u))
    g_ = dt - SELFIE_AN
    p_ = max(0.0, 1.0 - abs(g_) / 0.09) if -0.09 < g_ < 0.16 else 0.0
    for ob in es.children:
        if ob.name.startswith("selfieflas"):
            if ob.type == "LIGHT":
                ob.data.energy = 600 * p_
            else:
                ob.scale = (0.1 * p_,) * 3


TEKLIF_YER = (0.28, -0.6, 1.24)     # yüzük kutusunun yeri (diz çöken kişinin kökünde): öne uzanan elin üstü


def teklif_yuzuk(es, ks, t, dt):
    """teklif: diz çöken kişinin öne uzattığı elinde açık yüzük kutusu, karşıdakine doğru."""
    c = next((x for x in ks if x["kok"] == es.parent), None)
    if c is None:
        return
    u = _yumusak(max(0.0, min(1.0, (dt - 0.55) / 0.45)))
    tx, ty, tz = TEKLIF_YER
    diger = [x for x in ks if x is not c]
    yon = (1 if diger[0]["x"] > c["x"] else -1) if diger else 1
    tx = -yon * tx                                          # kameraya yakın elin tarafı
    es.location = Vector((0.42 + (tx - 0.42) * u, -0.2 + (ty + 0.2) * u, 0.8 + (tz - 0.8) * u))
    es.rotation_euler = Euler((0.0, 0.0, 0.0))


def hareket_uygula(hareket, ks, t, dt, sure):
    """Yazarın sahne hareketi, canlandir'ın duruşunun üstüne: sarılma, el sıkışma, koşma, kutlama."""
    if hareket not in HAREKETLER or not ks:
        return
    sure = min(sure, 3.2)          # son sahne soru kartına kadar uzar: hareket konuşma sırasında olsun
    if hareket in ("sarilma", "el_sikisma") and len(ks) == 2:
        bas = max(0.6, sure * 0.3)
        u = _yumusak(max(0.0, min(1.0, (dt - bas) / 0.9)))
        if u <= 0:
            return
        a, b = sorted(ks, key=lambda c: c["x"])
        bosluk = b["x"] - a["x"]
        hedef = (0.78 if hareket == "sarilma" else 1.15) * max(a["olcek"], b["olcek"])
        kay = max(0.0, bosluk - hedef) / 2 * u
        for c, yon in ((a, 1), (b, -1)):
            k = c["kok"]
            k.location.x += yon * kay
            # yürüyerek yaklaşır: yaklaşırken bacaklar adım atar
            adim = 0.45 * math.sin(dt * 10) * (u * (1 - u) * 4)
            for pv, s_ in c.get("bacaklar", []):
                pv.rotation_euler = Euler((-adim * s_, 0, 0))
            if hareket == "sarilma":
                k.rotation_euler.z = k.rotation_euler.z * (1 - u) + yon * 0.9 * u
                k.rotation_euler.x += 0.06 * u
                k.location.z += 0.01 * math.sin(t * 2.5) * u                      # sarılırken hafif sallanır
                for pv, s_ in c.get("kollar", []):
                    _kol(pv, s_, 1.25 * u, -0.25 * u, 0.15 + 1.0 * u)                # iki kol öne, sarar
            else:
                k.rotation_euler.z = k.rotation_euler.z * (1 - u) + yon * 0.85 * u
                for pv, s_ in c.get("kollar", []):
                    if s_ == yon:                                               # içteki el uzanır, sallanır
                        _kol(pv, s_, (1.1 + 0.15 * math.sin(t * 14) * u) * u, 0.05 * u, 0.35)
                    else:
                        _kol(pv, s_, 0.05, 0.08, 0.15)
    elif hareket == "kosma":
        bit = max(0.8, sure * 0.55)
        u = max(0.0, min(1.0, dt / bit))
        if u >= 1:
            return
        f = dt * 15.0
        for c in ks:
            k = c["kok"]
            yon = c.get("giris_yon", 1)
            k.location.x += -yon * 2.6 * (1 - _yumusak(u))
            k.location.z += 0.06 * abs(math.sin(f))
            k.rotation_euler.x += 0.18 * (1 - u)
            k.rotation_euler.z += yon * 0.9 * (1 - _yumusak(min(1.0, u * 1.3)))
            for pv, s_ in c.get("bacaklar", []):
                pv.rotation_euler = Euler((-0.85 * math.sin(f + (0 if s_ < 0 else math.pi)) * (1 - u ** 4), 0, 0))
            for pv, s_ in c.get("kollar", []):
                _kol(pv, s_, 0.9 * math.sin(f + (math.pi if s_ < 0 else 0)) * (1 - u ** 4), 0.12, 1.3)
    elif hareket == "el_sallama":           # vedalaşma / selam: ilk kişi el sallar, karşısındaki biraz sonra karşılık verir
        for j, c in enumerate(ks[:2]):
            bas = 0.35 + 0.45 * j
            u = _yumusak(max(0.0, min(1.0, (dt - bas) / 0.35)))
            if u <= 0:
                continue
            ort = sum(x["x"] for x in ks) / max(1, len(ks))
            s_el = -1 if c["x"] <= ort else 1          # dış kol: kalkan el karşıdakinin yüzünü kapatmasın
            for pv, s_ in c.get("kollar", []):
                if s_ == s_el:
                    _kol(pv, s_, 0.25 * u, 2.7 * u, (0.35 + 0.55 * math.sin((dt - bas) * 11.0)) * u)
            c["kok"].rotation_euler.y += 0.04 * math.sin((dt - bas) * 5.5) * u
            c["kok"].rotation_euler.z *= 1 - 0.6 * u            # el sallarken kameraya biraz döner: hareket okunsun
    elif hareket == "omuz_silkme":          # "bilmiyorum / ne yapayım": iki kol yana açılır, omuzlar kalkar
        for j, c in enumerate(ks[:1] if len(ks) > 1 else ks):
            bas = 0.4
            v = dt - bas
            if v <= 0:
                continue
            u = _yumusak(min(1.0, v / 0.25)) * (1 - _yumusak(max(0.0, min(1.0, (v - 1.3) / 0.4))))
            if u <= 0:
                continue
            k = c["kok"]
            k.location.z += 0.07 * c["olcek"] * u
            k.rotation_euler.y += 0.08 * u * (1 if j % 2 == 0 else -1)
            k.rotation_euler.z *= 1 - 0.75 * u                   # omuz silkerken kameraya döner
            for pv, s_ in c.get("kollar", []):
                _kol(pv, s_, 0.4 * u, 1.15 * u, 1.75 * u)                        # avuçlar yukarı, dirsek bükük
    elif hareket == "isaret_etme":          # suçlama / "SEN!": öfkeli ya da şoktaki kişi karşısındakini parmağıyla gösterir
        if len(ks) < 2:
            return
        sec = [c for c in ks if c.get("ifade") in ("kizgin", "sok", "ofke")] or ks[:1]
        a = sec[0]
        b = min((c for c in ks if c is not a), key=lambda c: abs(c["x"] - a["x"]))
        yon = 1 if b["x"] > a["x"] else -1
        u = _yumusak(max(0.0, min(1.0, (dt - 0.35) / 0.3)))
        if u <= 0:
            return
        vur = max(0.0, math.sin((dt - 0.35) * 7.0)) * u                      # parmakla üç kez dürter gibi
        k = a["kok"]
        k.rotation_euler.z = k.rotation_euler.z * (1 - u) + yon * 0.75 * u
        k.rotation_euler.x += 0.07 * u + 0.03 * vur
        k.location.x += yon * 0.08 * u
        for pv, s_ in a.get("kollar", []):
            if s_ == yon:
                _kol(pv, s_, (1.5 + 0.08 * vur) * u, 0.05 * u, 0.04)             # dümdüz uzanan kol
            else:
                _kol(pv, s_, 0.1 * u, 0.12 * u, 0.9 * u)                         # öbür el beline
        kb = b["kok"]                                                             # gösterilen biraz geri çekilir
        kb.rotation_euler.x -= 0.06 * u
        kb.location.x += yon * 0.06 * u
    elif hareket == "kol_kavusturma":       # küsme / inat / "inanmıyorum": kollar göğüste kavuşur, başını hafif çevirir
        sec = [c for c in ks if c.get("ifade") in ("kizgin", "ofke", "dusunceli", "sinsi")] or ks[:1]
        for c in sec[:1]:
            u = _yumusak(max(0.0, min(1.0, (dt - 0.3) / 0.35)))
            if u <= 0:
                continue
            k = c["kok"]
            diger = [x for x in ks if x is not c]
            yon = (1 if diger[0]["x"] > c["x"] else -1) if diger else 1
            k.rotation_euler.z = k.rotation_euler.z * (1 - 0.6 * u) - yon * 0.35 * u     # karşısındakinden döner
            k.rotation_euler.x -= 0.04 * u                                            # hafif geriye: burnu havada
            k.location.z += 0.004 * math.sin(t * 2.2) * u
            for pv, s_ in c.get("kollar", []):
                _kol(pv, s_, 0.62 * u, -0.2 * u, 1.25 * u)                              # ön kollar göğüste çapraz
                pv.rotation_euler.z = -s_ * KAVUS_BUKUM * u                             # ön kol içe döner, kollar üst üste
    elif hareket == "yuz_kapama":           # utanç / çaresizlik / ağlama: elleriyle yüzünü kapatır, başı eğik, hıçkırır
        sec = [c for c in ks if c.get("ifade") in ("aglama", "uzgun", "utangac", "korku")] or ks[:1]
        for c in sec[:1]:
            u = _yumusak(max(0.0, min(1.0, (dt - 0.4) / 0.4)))
            if u <= 0:
                continue
            k = c["kok"]
            k.rotation_euler.z *= 1 - 0.5 * u                                       # kameraya yarı dönük: hareket okunsun
            k.rotation_euler.x += 0.13 * u                                          # başı öne düşer
            hic = max(0.0, math.sin(t * 8.5)) ** 2 * u                              # hıçkırık: omuzlar sarsılır
            k.location.z += 0.012 * c["olcek"] * hic
            ile, yan, dir_, bur, uza = YUZ_KOL
            for pv, s_ in c.get("kollar", []):
                _kol(pv, s_, ile * u + 0.03 * hic, yan * u, dir_ * u)
                pv.rotation_euler.z = -s_ * bur * u
                pv.scale = (1 + (uza - 1) * u,) * 3                                   # büyük kafaya eller yetişsin
    elif hareket == "alkis":                # alkış: başarıya, kabul edilen teklife, iyiliğe; alkışlanan (utangaç/duygulu) alkışlamaz
        sec = [c for c in ks if c.get("ifade") not in ("utangac", "aglama", "uzgun")] or ks
        ile, yan, dir_ = ALKIS_KOL
        for j, c in enumerate(sec):
            v = dt - 0.25 - 0.12 * j                                # herkes aynı anda başlamasın
            if v <= 0:
                continue
            u = _yumusak(min(1.0, v / 0.3)) * (1 - _yumusak(max(0.0, min(1.0, (v - max(1.2, sure - 0.8)) / 0.4))))
            if u <= 0:
                continue
            cirp = abs(math.sin(v * (8.0 + 0.7 * j)))                 # 0: eller birleşik, 1: açık
            k = c["kok"]
            k.rotation_euler.z *= 1 - 0.35 * u
            k.location.z += 0.012 * c["olcek"] * cirp * u               # coşkuyla hafif zıplar
            c["kafa"].rotation_euler.x -= 0.05 * u                      # başı hafif yukarı, gülerek
            for pv, s_ in c.get("kollar", []):
                _kol(pv, s_, ile * u, (yan * cirp - 0.12 * (1 - cirp)) * u, dir_ * u)
    elif hareket == "el_ovusturma":         # sinsi plan: elleri göğüs önünde ovuşturur, başı öne eğik, alttan bakar
        sec = [c for c in ks if c.get("ifade") in ("sinsi", "mutlu", "kizgin")] or ks[:1]
        c = min(sec, key=lambda x: abs(x.get("don", 0.0)))
        v = dt - 0.3
        if v <= 0:
            return
        bit = max(1.3, sure - 0.6)
        u = _yumusak(min(1.0, v / 0.35)) * (1 - _yumusak(max(0.0, min(1.0, (v - bit) / 0.4))))
        if u <= 0:
            return
        ov = math.sin(v * 9.0)
        k, kafa = c["kok"], c["kafa"]
        k.rotation_euler.z *= 1 - 0.4 * u
        kafa.rotation_euler.x += 0.1 * u                            # başı öne: kaşların altından bakar
        k.location.z -= 0.012 * c["olcek"] * u                        # omuzlar hafif toplanır
        ile, yan, dir_ = ALKIS_KOL
        for pv, s_ in c.get("kollar", []):
            _kol(pv, s_, (ile - 0.1 + 0.13 * ov * s_) * u, -0.12 * u, (dir_ + 0.08 * ov * s_) * u)
    elif hareket == "sus":                  # "şşşt!": işaret parmağı dudaklarda, öne eğilir, gözucuyla etrafa bakar
        sec = [c for c in ks if c.get("ifade") in ("sinsi", "korku", "ciddi", "normal", "saskin")] or ks[:1]
        c = min(sec, key=lambda x: abs(x.get("don", 0.0)))
        v = dt - 0.25
        if v <= 0:
            return
        u = _yumusak(min(1.0, v / 0.3)) * (1 - _yumusak(max(0.0, min(1.0, (v - max(1.6, sure - 0.6)) / 0.4))))
        if u <= 0:
            return
        k, kafa = c["kok"], c["kafa"]
        k.rotation_euler.z *= 1 - 0.55 * u
        k.rotation_euler.x += 0.07 * u                               # gizlice öne eğilir
        kafa.rotation_euler.z += 0.18 * math.sin(max(0.0, v - 0.4) * 2.2) * u   # sağa sola kaçamak bakış
        ile, yan, dir_, bur, uza = YUZ_KOL
        for pv, s_ in c.get("kollar", []):
            if s_ == 1:                                              # tek el ağza: parmak dudakta
                _kol(pv, s_, (ile - 0.3) * u, (yan - 0.2) * u, (dir_ + 0.15) * u)
                pv.rotation_euler.z = -s_ * (bur + 0.45) * u
                pv.scale = (1 + (uza - 1) * u,) * 3
    elif hareket == "kalp_kirilmasi":       # kalp kırıklığı: eli göğsünde, kalp kırılınca başı düşer, omuzları çöker
        c = _kalp_kisi(ks)
        v = dt - 0.3
        if v <= 0:
            return
        u = _yumusak(min(1.0, v / 0.4)) * (1 - _yumusak(max(0.0, min(1.0, (v - max(1.8, sure - 0.6)) / 0.4))))
        if u <= 0:
            return
        dus = _yumusak(max(0.0, min(1.0, (dt - KALP_KIRIK_AN) / 0.35))) * u
        k, kafa = c["kok"], c["kafa"]
        k.rotation_euler.z *= 1 - 0.5 * u
        kafa.rotation_euler.x += 0.06 * u + 0.28 * dus                # kırılınca başı öne düşer
        k.location.z -= 0.03 * c["olcek"] * dus                        # omuzlar çöker
        ile, yan, dir_ = ALKIS_KOL
        for pv, s_ in c.get("kollar", []):
            if s_ == 1:
                _kol(pv, s_, (ile - 0.15) * u, (yan - 0.45) * u, (dir_ + 0.3) * u)   # eli göğsünde
    elif hareket == "saat_bakma":           # sabırsızlık: bileğini kaldırıp saatine bakar, ayağını yere vurur, etrafa bakınır
        c = _saat_kisi(ks)
        v = dt - 0.25
        if v <= 0:
            return
        bit = max(1.5, sure - 0.6)
        u = _yumusak(min(1.0, v / 0.35)) * (1 - _yumusak(max(0.0, min(1.0, (v - bit) / 0.4))))
        if u <= 0:
            return
        bak = _yumusak(min(1.0, v / 0.35)) * (1 - _yumusak(max(0.0, min(1.0, (v - 1.2) / 0.3))))   # önce saate
        k, kafa = c["kok"], c["kafa"]
        k.rotation_euler.z *= 1 - 0.5 * u
        kafa.rotation_euler.x += 0.35 * bak                        # başı bileğine eğik
        kafa.rotation_euler.z += (-0.25 * bak + 0.3 * math.sin(max(0.0, v - 1.2) * 2.6) * (u - bak))  # sonra etrafa
        for pv, s_ in c.get("kollar", []):
            if s_ == -1:
                _kol(pv, s_, (0.55 + 0.1 * bak) * u, -0.35 * u, 1.7 * u)   # bilek göğüs önünde, kadran yukarı
        vur = max(0.0, math.sin(v * 9.0)) * u                     # ayak ucu tık tık yere vurur
        for pv, s_ in c.get("bacaklar", []):
            if s_ == 1:
                pv.rotation_euler = Euler((-0.12 * vur, 0, 0))
    elif hareket == "selfie":               # selfie: diğerleri çekene doğru sokulur, başlarını ona yaslar, poz verir
        cek = next((c for c in ks if c.get("selfieci")), ks[0])
        for j, c in enumerate(ks):
            v = dt - 0.3 - 0.1 * j
            if v <= 0:
                continue
            u = _yumusak(min(1.0, v / 0.4)) * (1 - _yumusak(max(0.0, min(1.0, (v - max(1.6, sure - 0.6)) / 0.4))))
            poz = max(0.0, 1.0 - abs(dt - SELFIE_AN) / 0.35)            # flaşta herkes hafifçe zıplar, gülümser
            k = c["kok"]
            k.rotation_euler.z *= 1 - 0.55 * u
            k.location.z += 0.03 * poz * c["olcek"] * u
            if c is cek:
                c["kafa"].rotation_euler.x -= 0.12 * u                  # telefona doğru hafif yukarı bakar
                continue
            yon = 1 if cek["x"] > c["x"] else -1
            k.rotation_euler.y += 0.17 * yon * u                         # çekene doğru eğilir, kadraja girsin
            c["kafa"].rotation_euler.y += 0.2 * yon * u
            for pv, s_ in c.get("kollar", []):
                if s_ == -yon:                                           # dışarıdaki el zafer işareti gibi havada
                    _kol(pv, s_, 1.5 * u, 0.5 * u, 1.3 * u)
    elif hareket == "dans":                 # sevinç dansı: ritimle (yarım saniyede bir vuruş) sallanır, kollar sırayla havaya
        sec = [c for c in ks if c.get("ifade") in ("mutlu", "kahkaha", "gulen", "asik")] or ks
        for j, c in enumerate(sec):
            v = dt - 0.05
            if v <= 0:
                continue
            u = _yumusak(min(1.0, v / 0.25)) * (1 - _yumusak(max(0.0, min(1.0, (v - max(1.4, sure - 0.6)) / 0.4))))
            if u <= 0:
                continue
            vur = v / 0.5 + j * 0.5                                     # vuruş sayacı (davul ile aynı tempo)
            yon = 1 if int(vur) % 2 == 0 else -1                        # her vuruşta öbür yana
            faz = vur % 1.0
            sek = abs(math.sin(math.pi * faz))                          # vuruşta diz kırıp yaylanır
            k = c["kok"]
            k.rotation_euler.z *= 1 - 0.45 * u
            k.rotation_euler.y += 0.16 * yon * u * (0.5 + 0.5 * sek)    # kalçadan yana yatar
            k.location.z += (0.05 * sek - 0.02) * c["olcek"] * u
            c["kafa"].rotation_euler.y -= 0.14 * yon * u                # başı ters yana, ritme kapılmış
            for pv, s_ in c.get("kollar", []):
                if s_ == yon:                                           # disko: bir kol havada işaret eder
                    _kol(pv, s_, (0.25 + 0.15 * sek) * u, (2.6 + 0.15 * sek) * u, 0.1 * u)
                else:                                                   # öbürü bel hizasında sallanır
                    _kol(pv, s_, (0.2 + 0.2 * sek) * u, 0.75 * u, 1.5 * u)
            for pv, s_ in c.get("bacaklar", []):
                pv.rotation_euler = Euler((-0.32 * sek * u if s_ == yon else 0.0, 0, 0))
    elif hareket == "fikir":                # aklına bir fikir gelir: parmağını havaya kaldırır, başı kalkar, hafifçe zıplar
        c = _fikir_kisi(ks)
        v = dt - (FIKIR_AN - 0.3)
        if v <= 0:
            return
        bit = max(1.3, sure - 0.6)
        u = _yumusak(min(1.0, v / 0.3)) * (1 - _yumusak(max(0.0, min(1.0, (v - bit) / 0.4))))
        if u <= 0:
            return
        diger = [x for x in ks if x is not c]
        yon = (1 if diger[0]["x"] > c["x"] else -1) if diger else 1
        k, kafa = c["kok"], c["kafa"]
        k.rotation_euler.z *= 1 - 0.3 * u
        kafa.rotation_euler.x -= 0.1 * u
        w = dt - FIKIR_AN
        if 0 < w < 0.35:
            k.location.z += 0.05 * c["olcek"] * math.sin(math.pi * w / 0.35)
        for pv, s_ in c.get("kollar", []):
            if s_ == -yon:                                           # dış kol: dirsek önde, ön kol dikey, işaret parmağı yukarı
                _kol(pv, s_, 1.55 * u, 0.3 * u, 1.45 * u)
    elif hareket == "kafa_kasima":          # kafası karışık / ne diyeceğini bilemiyor: bir eliyle başını kaşır, başı yana eğik
        sec = [c for c in ks if c.get("ifade") in ("dusunceli", "saskin", "utangac", "normal")] or ks[:1]
        c = min(sec, key=lambda x: abs(x.get("don", 0.0)))
        v = dt - 0.3
        if v <= 0:
            return
        bit = max(1.2, sure - 0.75)                                 # sahne boyunca kaşır, sonda kolu iner
        u = _yumusak(min(1.0, v / 0.35)) * (1 - _yumusak(max(0.0, min(1.0, (v - bit) / 0.4))))
        if u <= 0:
            return
        diger = [x for x in ks if x is not c]
        yon = (1 if diger[0]["x"] > c["x"] else -1) if diger else 1
        s_el = yon                                                  # karşıdakinden uzak taraf değil: kameraya açık kalsın diye dış el
        k, kafa = c["kok"], c["kafa"]
        k.rotation_euler.z *= 1 - 0.4 * u
        kas = math.sin(v * 17.0) * u                                # hızlı kaşıma
        kafa.rotation_euler.y += -s_el * 0.2 * u                    # başı kaşıdığı elin tersine eğik
        kafa.rotation_euler.x += 0.04 * u
        ile, yan, dir_, bur, uza = KASIMA_KOL
        for pv, s_ in c.get("kollar", []):
            if s_ == -s_el:
                _kol(pv, s_, ile * u, yan * u + 0.05 * kas, dir_ * u + 0.14 * kas)
                pv.rotation_euler.z = -s_ * bur * u
                pv.scale = (1 + (uza - 1) * u,) * 3
    elif hareket == "tokat":                # öfkeyle tokat: kol geriden savrulur, karşıdakinin başı yana döner
        if len(ks) < 2:
            return
        sec = [c for c in ks if c.get("ifade") in ("kizgin", "ofke")] or ks[:1]
        a = sec[0]
        b = min((c for c in ks if c is not a), key=lambda c: abs(c["x"] - a["x"]))
        yon = 1 if b["x"] > a["x"] else -1
        v = dt - (TOKAT_AN - 0.32)
        if v <= 0:
            return
        hazir = _yumusak(min(1.0, v / 0.22))                         # kol geriye ve yukarı kalkar
        vur = _yumusak(max(0.0, min(1.0, (dt - TOKAT_AN + 0.08) / 0.08)))   # hızlı savuruş
        in_ = _yumusak(max(0.0, min(1.0, (dt - TOKAT_AN - 0.5) / 0.5)))     # kol iner
        ka = a["kok"]
        ka.rotation_euler.z = ka.rotation_euler.z * (1 - hazir) + yon * 0.8 * hazir
        ka.location.x += yon * 0.3 * hazir                          # yaklaşır: el yüze yetişsin
        ka.rotation_euler.y += -yon * 0.08 * hazir * (1 - vur) + yon * 0.1 * vur * (1 - in_)
        for pv, s_ in a.get("kollar", []):
            if s_ == -yon:                                           # kameraya yakın kol: başın yanından yüz hizasına savrulur
                ile = (0.6 * (1 - vur) + 1.95 * vur) * hazir * (1 - in_)
                yan = (2.2 * (1 - vur) + 0.15 * vur) * hazir * (1 - in_)
                _kol(pv, s_, ile, yan, (1.2 * (1 - vur) + 0.15 * vur) * hazir * (1 - in_))
        w = max(0.0, dt - TOKAT_AN)
        if w > 0:                                                    # tokadı yiyen: başı ve gövdesi yana savrulur
            sar = math.exp(-w * 6.0)
            kb = b["kok"]
            don = 0.75 * (1 - math.exp(-w * 40)) * (0.45 + 0.55 * sar)
            kb.rotation_euler.z += yon * don
            kb.rotation_euler.y += yon * 0.16 * sar
            kb.location.x += yon * 0.1 * (1 - math.exp(-w * 30))
    elif hareket in ("evet", "hayir"):    # başıyla onay ("evet, tamam") ya da ret ("asla / hayır"), karşısındakine bakarak
        if hareket == "evet":
            sec = [c for c in ks if c.get("ifade") in ("mutlu", "normal", "dusunceli", "utangac", "aglama")] or ks[:1]
        else:
            sec = [c for c in ks if c.get("ifade") in ("kizgin", "ofke", "ciddi", "uzgun", "sinsi")] or ks[:1]
        c = min(sec, key=lambda x: abs(x.get("don", 0.0)))         # en çok kameraya bakan: baş hareketi seçilsin
        v = dt - 0.35
        if v <= 0:
            return
        u = _yumusak(min(1.0, v / 0.2)) * (1 - _yumusak(max(0.0, min(1.0, (v - 1.6) / 0.35))))
        if u <= 0:
            return
        kafa, k = c["kafa"], c["kok"]
        diger = [x for x in ks if x is not c]
        yon = (1 if diger[0]["x"] > c["x"] else -1) if diger else 0
        k.rotation_euler.z *= 1 - 0.45 * u                                         # kameraya yarı dönük: baş okunsun
        if hareket == "evet":                                       # iki üç kez belirgin baş sallama, gövde de eşlik eder
            sal = math.sin(v * 9.5) * u
            kafa.rotation_euler.x += 0.05 * u + 0.32 * max(0.0, sal) - 0.08 * max(0.0, -sal)
            k.rotation_euler.x += 0.03 * max(0.0, sal)
        else:                                                       # başını iki yana sallar, eliyle "dur, olmaz" der
            sal = math.sin(v * 12.0) * u
            kafa.rotation_euler.z += 0.42 * sal
            kafa.rotation_euler.x -= 0.05 * u                        # burnu hafif havada
            s_el = -yon if yon else 1                                # kameraya yakın el
            for pv, s_ in c.get("kollar", []):
                if s_ == s_el:
                    _kol(pv, s_, 1.4 * u, 0.2 * u + 0.1 * math.sin(v * 12.0 + 0.6) * u, 0.3 * u)
    elif hareket == "gitme":                # arkasını dönüp gider: küslük, veda, kapıyı çarpıp çıkma
        sec = [c for c in ks if c.get("ifade") in ("kizgin", "ofke", "uzgun", "aglama", "ciddi")] or ks[:1]
        c = sec[0]
        v = dt - max(0.5, sure * 0.35)
        if v <= 0:
            return
        k = c["kok"]
        diger = [x for x in ks if x is not c]
        yon = (1 if c["x"] >= diger[0]["x"] else -1) if diger else (1 if c["x"] >= 0 else -1)   # dış tarafa yürür
        don_u = _yumusak(min(1.0, v / 0.3))
        yurume = max(0.0, v - 0.2)
        k.rotation_euler.z = k.rotation_euler.z * (1 - don_u) + yon * 1.45 * don_u   # yan döner, sırtı karşıdakine
        k.location.x += yon * (0.0 if yurume <= 0 else (1.55 * yurume + 0.25 * yurume ** 2) * c["olcek"])
        f = yurume * 11.0
        k.location.z += 0.03 * abs(math.sin(f)) * min(1.0, yurume * 4)
        for pv, s_ in c.get("bacaklar", []):
            pv.rotation_euler = Euler((-0.55 * math.sin(f + (0 if s_ < 0 else math.pi)) * min(1.0, yurume * 4), 0, 0))
        for pv, s_ in c.get("kollar", []):
            _kol(pv, s_, 0.4 * math.sin(f + (math.pi if s_ < 0 else 0)) * min(1.0, yurume * 4), 0.08, 0.3)
    elif hareket == "teklif":               # evlilik teklifi: tek dizinin üstüne çöker, yüzük kutusunu uzatır
        if len(ks) < 2:
            return
        a = next((c for c in ks if c.get("teklif_eden")), None) or ks[0]
        b = min((c for c in ks if c is not a), key=lambda c: abs(c["x"] - a["x"]))
        yon = 1 if b["x"] > a["x"] else -1
        u = _yumusak(max(0.0, min(1.0, (dt - 0.35) / 0.5)))
        if u <= 0:
            return
        ka = a["kok"]
        ka.rotation_euler.z = ka.rotation_euler.z * (1 - u) + yon * 0.7 * u          # karşıdakine döner, yarı kameraya
        ka.location.z -= 0.2 * a["olcek"] * u
        ka.rotation_euler.x += 0.05 * u
        for pv, s_ in a.get("bacaklar", []):
            if s_ == yon:                                                         # öndeki bacak: diz kırık, ayak yerde
                pv.rotation_euler = Euler((-0.55 * u, 0, 0))
            else:                                                                 # arkadaki bacak: diz yerde
                pv.rotation_euler = Euler((1.0 * u, 0, 0))
        for pv, s_ in a.get("kollar", []):
            if s_ == -yon:                                                        # kameraya yakın el kutuyu uzatır
                _kol(pv, s_, 1.45 * u, 0.0, 0.25 * u)
            else:
                _kol(pv, s_, 0.5 * u, -0.2 * u, 1.3 * u)                          # öbür eli göğsünde
        w = max(0.0, dt - 0.9)                                                    # karşıdaki: şaşkın, elleri ağzında
        v = _yumusak(min(1.0, w / 0.35))
        if v > 0:
            kb = b["kok"]
            kb.rotation_euler.x -= 0.08 * v
            kb.location.z += 0.05 * b["olcek"] * math.exp(-w * 4) * v
            ile, yan, dir_, bur, uza = YUZ_KOL
            for pv, s_ in b.get("kollar", []):
                _kol(pv, s_, (ile - 0.15) * v, yan * v, dir_ * v)
                pv.rotation_euler.z = -s_ * bur * v
                pv.scale = (1 + (uza - 1) * v,) * 3
    elif hareket == "bayilma":              # kötü haberi duyunca bayılır: sendeler, gözleri kayar, yana yığılır
        sec = [c for c in ks if c.get("ifade") in BAYILAN_IFADE] or ks[:1]
        a = sec[0]
        diger = [x for x in ks if x is not a]
        yon = (1 if a["x"] < diger[0]["x"] else -1) if diger else (1 if a["x"] < 0 else -1)   # kadrajın ortasına düşer
        ka = a["kok"]
        w = dt - (BAYILMA_AN - 0.75)
        if w > 0:
            sendele = _yumusak(min(1.0, w / 0.35))
            dus = max(0.0, min(1.0, (dt - (BAYILMA_AN - 0.4)) / 0.4)) ** 2           # yerçekimiyle hızlanarak
            sek = max(0.0, dt - BAYILMA_AN)
            sekme = 0.06 * math.exp(-sek * 9) * abs(math.sin(sek * 22)) if sek > 0 else 0.0
            aci = yon * (0.12 * math.sin(w * 9) * sendele * (1 - dus) + 0.8 * dus)
            ka.rotation_euler.z *= 1 - sendele                                   # sendelerken kameraya döner: yüzü görünsün
            ka.rotation_euler.y += aci                                           # çapraz geriye yığılır: kadrajda kalır
            ka.rotation_euler.x -= 0.06 * sendele * (1 - dus) + 1.15 * dus
            ka.location.z += (0.2 * dus + sekme) * a["olcek"]                   # gövde yere gömülmesin
            if a.get("kafa") is not None:
                a["kafa"].rotation_euler.x -= 0.35 * sendele
            for pv, s_ in a.get("bacaklar", []):
                pv.rotation_euler = Euler(((0.35 if s_ == yon else -0.15) * sendele * (1 - dus) + 0.25 * dus, 0, 0))
            for pv, s_ in a.get("kollar", []):
                if dus > 0:                                                    # kollar savrulur, yere serilir
                    _kol(pv, s_, (0.7 if s_ == yon else 0.25) * dus, 0.35 * dus, 0.3)
                else:
                    _kol(pv, s_, 0.3 * sendele, 0.25 * sendele, 0.9 * sendele)   # el başına gider
        v = max(0.0, dt - BAYILMA_AN + 0.15)                                    # yanındaki: korkuyla elleri ağzında
        u = _yumusak(min(1.0, v / 0.3))
        if u > 0:
            for b_ in diger[:1]:
                kb = b_["kok"]
                kb.rotation_euler.x -= 0.1 * u
                kb.location.z += 0.06 * b_["olcek"] * math.exp(-v * 5) * u
                kb.rotation_euler.z = kb.rotation_euler.z * (1 - u) + yon * 0.25 * u
                ile, yan, dir_, bur, uza = YUZ_KOL
                for pv, s_ in b_.get("kollar", []):
                    _kol(pv, s_, (ile - 0.15) * u, yan * u, dir_ * u)
                    pv.rotation_euler.z = -s_ * bur * u
                    pv.scale = (1 + (uza - 1) * u,) * 3
    elif hareket == "diz_cokme":            # yıkılış / yalvarma: dizlerinin üstüne çöker, öne eğilir
        hedefler = [c for c in ks if c.get("ifade") in ("aglama", "uzgun", "korku")] or ks[:1]
        for c in hedefler[:1]:
            u = _yumusak(max(0.0, min(1.0, (dt - 0.5) / 0.45)))
            if u <= 0:
                continue
            k = c["kok"]
            k.location.z -= 0.36 * c["olcek"] * u
            k.rotation_euler.x += 0.22 * u
            k.location.z += 0.008 * math.sin(t * 9) * u                          # hıçkırıkla sarsılır
            for pv, s_ in c.get("bacaklar", []):
                pv.rotation_euler = Euler((1.25 * u, 0, 0))                     # baldırlar geriye, dizler yerde
            for pv, s_ in c.get("kollar", []):
                _kol(pv, s_, 1.0 * u, 0.15, 1.6 * u)                              # eller yüze
    elif hareket == "kutlama":
        bas = min(0.5, sure * 0.2)
        if dt < bas:
            return
        for j, c in enumerate(ks):
            v = ((dt - bas) * 1.7 + j * 0.3) % 1.0
            k = c["kok"]
            k.location.z += 0.32 * math.sin(math.pi * v) * c["olcek"]
            for pv, s_ in c.get("kollar", []):
                _kol(pv, s_, 0.55, 2.3 + 0.25 * math.sin(math.pi * v), 0.25)       # kollar havada
            for pv, s_ in c.get("bacaklar", []):
                pv.rotation_euler = Euler((-0.35 * math.sin(math.pi * v) * s_, 0, 0))


def _saat_kisi(ks):
    """Saatine bakan sabırsız kişi: kızgın / ciddi / düşünceli / normal yüzlülerden en çok kameraya bakanı."""
    sec = [c for c in ks if c.get("ifade") in ("kizgin", "ciddi", "dusunceli", "normal", "uzgun")] or ks[:1]
    kon = [c for c in sec if c.get("konusan_mi")]       # konuşan kişi uygunsa hareketi o yapar (söz ile hareket aynı kişide)
    if kon:
        return kon[0]
    return min(sec, key=lambda x: abs(x.get("don", 0.0)))


def kol_saati_kur(c):
    """Saatine bakacak kişinin sol bileğine kol saati: koyu kayış, metal kasa, beyaz kadran, iki ibre."""
    for pv, s_ in c.get("kollar", []):
        dv = _DIRSEK.get(pv.name)
        if s_ != -1 or dv is None:
            continue
        silindir("saatkayis", (0, 0, -0.205), 0.052, 0.045, (120, 72, 40), dv, seg=20, puruz=0.8)
        sk = bos("saatkasa", (0, -0.055, -0.205), dv)
        sk.rotation_euler = (math.radians(90), 0, 0)
        silindir("saatkasag", (0, 0, 0), 0.06, 0.026, (205, 205, 210), sk, seg=24, metal=0.8, puruz=0.3)
        silindir("saatkadran", (0, 0, -0.014), 0.05, 0.004, (250, 248, 240), sk, seg=24, isik=0.6)
        kutu("saatibre", (0, -0.018, -0.017), (0.006, 0.036, 0.003), (30, 30, 35), sk, pah=0)
        kutu("saatibre2", (0.012, -0.004, -0.017), (0.026, 0.006, 0.003), (30, 30, 35), sk, pah=0)
        return sk
    return None


def _fikir_kisi(ks):
    """Fikri bulan kişi: mutlu / şaşkın / düşünceli yüzlülerden en çok kameraya bakanı."""
    sec = [c for c in ks if c.get("ifade") in ("mutlu", "saskin", "dusunceli", "sinsi", "normal")] or ks[:1]
    kon = [c for c in sec if c.get("konusan_mi")]       # konuşan kişi uygunsa hareketi o yapar (söz ile hareket aynı kişide)
    if kon:
        return kon[0]
    return min(sec, key=lambda x: abs(x.get("don", 0.0)))


def _ust_ikonlari_gizle(c):
    """Başın tepesine büyük bir simge (ampul, çalar saat) gelecekse aynı yerdeki "!", "?" ve kara bulut gizlenir:
    üst üste binip karışık görünmesin."""
    for ob_ in list(c["kafa"].children):
        if ob_.name.endswith(("_unlem", "_soru", "_karabulut")):
            for x in [ob_] + list(ob_.children_recursive):
                x.hide_render = True
                x.hide_viewport = True


def fikir_ampul_kur(c):
    """Kafanın üstünde yanacak çizgi film fikir ampulü: parlayan cam, vida dişli duy, etrafında ışık çizgileri."""
    ad = "fikir"
    _ust_ikonlari_gizle(c)
    b = bos(f"{ad}_ampul", (0.05, 0.0, 0.77 + c.get("sapka_ek", 0.0)), c["kafa"])
    cam_ = kure(f"{ad}_cam", Vector((0, 0, 0.03)), 0.12, (255, 232, 120), ebeveyn=b, olcek=(1, 1, 1.12), seg=24,
                puruz=0.2, isik=3.5)
    cerceve(cam_, 0.01)
    kure(f"{ad}_parilti", Vector((-0.045, -0.1, 0.08)), 0.028, (255, 255, 255), ebeveyn=b, seg=10, isik=3.0)
    silindir(f"{ad}_boyun", Vector((0, 0, -0.1)), 0.06, 0.06, (170, 172, 180), ebeveyn=b, r2=0.07, metal=0.6, puruz=0.35)
    for i in range(3):
        silindir(f"{ad}_dis", Vector((0, 0, -0.14 - i * 0.03)), 0.058, 0.018, (140, 142, 150), ebeveyn=b, metal=0.6,
                 puruz=0.35)
    isin = bos(f"{ad}_isinlar", (0, 0, 0.03), b)
    for a in (-1.9, -0.95, 0.0, 0.95, 1.9):
        kutu(f"{ad}_isin", Vector((0.22 * math.sin(a), 0, 0.22 * math.cos(a))), (0.028, 0.012, 0.1), (255, 214, 60),
             ebeveyn=isin, don=(0, a, 0), pah=0, isik=3.0)
    b.scale = (0, 0, 0)
    return {"ob": b, "yer": tuple(b.location), "isin": isin, "kisi": c}


def _kalp_kisi(ks):
    """Kalbi kırılan: üzgün / ağlayan / şaşkın yüzlülerden en çok kameraya bakanı."""
    sec = [c for c in ks if c.get("ifade") in ("uzgun", "aglama", "saskin", "normal")] or ks[:1]
    kon = [c for c in sec if c.get("konusan_mi")]       # konuşan kişi uygunsa hareketi o yapar (söz ile hareket aynı kişide)
    if kon:
        return kon[0]
    return min(sec, key=lambda x: abs(x.get("don", 0.0)))


TEK_OYUNCU = {"fikir": _fikir_kisi, "saat_bakma": _saat_kisi, "kalp_kirilmasi": _kalp_kisi}


def _duz_cokgen(ad, noktalar, kal, renk, ebeveyn, isik=0.0):
    """(x, z) çokgeninden kalınlığı kal olan düz parça (ön yüzü −Y'ye bakar): çizgi film ikonları için."""
    me = bpy.data.meshes.new(ad)
    n = len(noktalar)
    vs = [(x, -kal / 2, z) for x, z in noktalar] + [(x, kal / 2, z) for x, z in noktalar]
    fs = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    fs += [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    me.from_pydata(vs, [], fs)
    me.update()
    ob = bpy.data.objects.new(ad, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = ebeveyn
    return _boya(ob, mat(renk, 0.35, 0.0, isik))


def kalp_ikon_kur(c):
    """Başın yanında kırmızı kalp: zikzak çizgiden ikiye ayrılacak iki düz yarım, üstünde parlama."""
    ad = "kalpikon"
    _ust_ikonlari_gizle(c)          # başın yanındaki "!"/"?" kalple üst üste binmesin
    b = bos(ad, (0.66, -0.14, 0.46), c["kafa"])
    k = 0.46 / 32.0
    zz = [(0.0, 5 * k), (-0.032, 0.0), (0.026, -5 * k), (-0.028, -10 * k), (0.016, -14 * k), (0.0, -17 * k)]
    def nk(a):
        return (k * 16 * math.sin(a) ** 3, k * (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)))
    sag = [nk(math.pi * i / 18) for i in range(19)] + zz[-2:0:-1]
    sol = [nk(math.pi + math.pi * i / 18) for i in range(19)] + zz[1:-1]
    yarimlar = []
    for s_, pts in ((1, sag), (-1, sol)):
        y_ = bos(f"{ad}_yarim", (0, 0, 0), b)
        _duz_cokgen(f"{ad}_parca", [(x, z + 0.06) for x, z in pts], 0.07, (226, 40, 64), y_, isik=0.6)
        yarimlar.append((y_, s_))
    kure(f"{ad}_parla", Vector((-0.08, -0.04, 0.12)), 0.025, (255, 220, 228), ebeveyn=yarimlar[1][0], seg=10, isik=2.0)
    catlak = bos(f"{ad}_catlak", (0, -0.04, 0.06), b)
    catlak.scale = (0, 0, 0)
    b.scale = (0, 0, 0)
    return {"ob": b, "yer": tuple(b.location), "yarimlar": yarimlar, "catlak": catlak, "kisi": c, "tur": "kalp"}


def kalp_oynat(f, dt, t):
    b = f["ob"]
    g_ = dt - 0.4
    if g_ <= 0:
        b.scale = (0, 0, 0)
        return
    ac = min(1.0, g_ / 0.18)
    k_ = dt - KALP_KIRIK_AN
    atis = 1 + 0.08 * max(0.0, math.sin(t * 9.0)) ** 4 if k_ < 0 else 1.0   # kırılmadan önce "küt küt" atar
    b.scale = (ac * (1 + 0.25 * math.sin(ac * math.pi)) * atis,) * 3
    b.location = (f["yer"][0], f["yer"][1], f["yer"][2] + 0.02 * math.sin(t * 3.0))
    f["catlak"].scale = (1.0,) * 3 if k_ > -0.25 else (0, 0, 0)          # önce çatlak belirir
    for y_, s_ in f["yarimlar"]:
        if k_ <= 0:
            y_.location = (0, 0, 0)
            y_.rotation_euler = (0, 0, 0)
            y_.scale = (1, 1, 1)
            continue
        a_ = min(1.0, k_ / 0.9)
        y_.location = (s_ * (0.06 + 0.12 * a_), 0, -0.55 * a_ * a_)          # ikiye ayrılır, düşer
        y_.rotation_euler = (0, s_ * 0.9 * a_, 0)
        y_.scale = (max(0.0, 1 - max(0.0, a_ - 0.6) / 0.4),) * 3
    if k_ > 0:
        f["catlak"].scale = (0, 0, 0)


def saat_ikon_kur(c):
    """Sabırsızın başının üstünde çizgi film çalar saati: kırmızı kasa, iki zil, beyaz kadran, hızla dönen ibreler."""
    ad = "saatikon"
    _ust_ikonlari_gizle(c)
    b = bos(ad, (0.05, 0, 0.8 + c.get("sapka_ek", 0.0)), c["kafa"])
    rx = (math.radians(90), 0, 0)
    silindir(f"{ad}_kasa", Vector((0, 0.01, 0)), 0.2, 0.08, (220, 50, 50), ebeveyn=b, don=rx, seg=32, puruz=0.4)
    silindir(f"{ad}_kadran", Vector((0, -0.032, 0)), 0.165, 0.01, (252, 250, 244), ebeveyn=b, don=rx, seg=32, isik=0.5)
    for s_ in (-1, 1):
        kure(f"{ad}_zil", Vector((s_ * 0.13, 0.01, 0.19)), 0.07, (220, 50, 50), ebeveyn=b, seg=16, puruz=0.35)
        kutu(f"{ad}_ayak", Vector((s_ * 0.12, 0.01, -0.2)), (0.03, 0.03, 0.06), (60, 60, 66), ebeveyn=b, pah=0.01)
    kure(f"{ad}_tokmak", Vector((0, 0.01, 0.23)), 0.03, (60, 60, 66), ebeveyn=b, seg=12)
    for k in range(12):
        a = k * math.pi / 6
        kutu(f"{ad}_cizgi", Vector((0.135 * math.sin(a), -0.04, 0.135 * math.cos(a))),
             (0.012, 0.006, 0.03 if k % 3 == 0 else 0.018), (40, 40, 46), ebeveyn=b, don=(0, a, 0), pah=0)
    akrep = bos(f"{ad}_akrep", (0, -0.045, 0), b)
    kutu(f"{ad}_akrepc", Vector((0, 0, 0.045)), (0.02, 0.006, 0.09), (30, 30, 35), ebeveyn=akrep, pah=0)
    yelk = bos(f"{ad}_yelkovan", (0, -0.05, 0), b)
    kutu(f"{ad}_yelkovanc", Vector((0, 0, 0.06)), (0.014, 0.006, 0.12), (30, 30, 35), ebeveyn=yelk, pah=0)
    kure(f"{ad}_merkez", Vector((0, -0.055, 0)), 0.016, (200, 40, 40), ebeveyn=b, seg=10)
    b.scale = (0, 0, 0)
    return {"ob": b, "yer": tuple(b.location), "akrep": akrep, "yelkovan": yelk, "kisi": c, "tur": "saat"}


def saat_oynat(f, dt, t):
    g_ = dt - 0.45
    b = f["ob"]
    if g_ <= 0:
        b.scale = (0, 0, 0)
        return
    ac = min(1.0, g_ / 0.16)
    b.scale = (ac * (1 + 0.3 * math.sin(ac * math.pi)),) * 3
    b.location = (f["yer"][0], f["yer"][1], f["yer"][2] + 0.02 * math.sin(t * 3.0))
    b.rotation_euler = (0, 0.06 * math.sin(t * 9.0), 0)                 # tik-tak ile hafif sallanır
    f["yelkovan"].rotation_euler = (0, g_ * 7.0, 0)                     # zaman akıp gidiyor: ibreler hızla döner
    f["akrep"].rotation_euler = (0, 0.6 + g_ * 0.6, 0)


def fikir_oynat(f, dt, t):
    if f.get("tur") == "saat":
        saat_oynat(f, dt, t)
        return
    if f.get("tur") == "kalp":
        kalp_oynat(f, dt, t)
        return
    g_ = dt - FIKIR_AN
    b = f["ob"]
    if g_ <= 0:
        b.scale = (0, 0, 0)
        return
    ac = min(1.0, g_ / 0.16)
    b.scale = (ac * (1 + 0.3 * math.sin(ac * math.pi)),) * 3
    b.location = (f["yer"][0], f["yer"][1], f["yer"][2] + 0.02 * math.sin(t * 3.0))
    yan = 1.0 if g_ > 0.3 or 0.08 < g_ < 0.15 else 0.0               # cızırdayıp yanar: önce bir çakar, sonra sürekli
    f["isin"].scale = (yan * (0.85 + 0.25 * math.sin(t * 10.0)),) * 3


KONFETI_HAREKET = {"kutlama": 0.5, "alkis": 0.3}      # bu hareketlerde tepeden renkli konfeti yağar (başlama sn)


TREN_KALKIS = ("el_sallama",)     # peronda el sallanırken bekleyen tren yavaşça kalkıp gider
TREN_KALKIS_AN = 0.8


def tren_oynat(trenler, dt):
    """Tren kalkışı: önce hafif sarsılır, sonra hızlanarak sola çekilir."""
    g_ = dt - TREN_KALKIS_AN
    for ob, yer in trenler:
        if g_ <= 0:
            ob.location = yer
            continue
        x = -0.55 * g_ * g_ - 0.1 * g_
        ob.location = yer + Vector((x, 0, 0.006 * math.sin(g_ * 31) * min(1.0, g_ * 3)))


def konfeti_kur(O, ks, tohum):
    """Kutlama/alkış sahnesi için karakterlerin üstünden süzülecek renkli kâğıt parçaları."""
    import random
    rnd = random.Random(tohum)
    cx = sum(c["x"] for c in ks) / len(ks) if ks else 0.0
    out = []
    for i in range(150):
        ob = kutu("konfeti", O + Vector((0, 0, -5)), (0.085, 0.005, 0.05), _CANLI_RENK[i % len(_CANLI_RENK)], pah=0,
                  puruz=0.4, isik=0.25)
        out.append({"ob": ob, "O": O, "x": cx + rnd.uniform(-2.8, 2.8), "y": rnd.uniform(-1.6, 1.4),
                    "z": rnd.uniform(3.6, 5.6), "v": rnd.uniform(0.75, 1.25), "gec": rnd.uniform(0.0, 1.4),
                    "f": rnd.uniform(0, 6.3), "w": (rnd.uniform(3, 8), rnd.uniform(2, 6), rnd.uniform(1, 4))})
    return out


def konfeti_oynat(lst, dt, bas):
    for p_ in lst:
        g_ = dt - bas - p_["gec"]
        ob = p_["ob"]
        if g_ <= 0:
            ob.location = p_["O"] + Vector((0, 0, -5))
            continue
        z = p_["z"] - p_["v"] * g_ * (1 + 0.3 * min(1.0, g_))
        yerde = z <= 0.01
        z = max(0.01, z)
        sal = 0.0 if yerde else 0.12 * math.sin(g_ * 3.1 + p_["f"])
        ob.location = p_["O"] + Vector((p_["x"] + sal, p_["y"] + 0.05 * math.cos(g_ * 2.3 + p_["f"]), z))
        if yerde:
            ob.rotation_euler = Euler((math.pi / 2, 0, p_["f"]))
        else:
            ob.rotation_euler = Euler((p_["w"][0] * g_ + p_["f"], p_["w"][1] * g_, p_["w"][2] * g_))


def canlandir(c, j, t, dt, konusuyor, konusanlar, araliklar, anlatiyor=False, jestler=()):
    """Bir karakterin o karedeki beden dili: ifadeye göre duruş + konuşurken jest + sahneye giriş zıplaması."""
    kafa, kok, ifade = c["kafa"], c["kok"], c.get("ifade", "normal")
    olc = c["olcek"]
    faz = j * 1.7
    zip_ = 0.0
    egil_x = math.sin(t * 1.3 + faz) * 0.025                    # öne/arkaya salınım (durağan kalmasın)
    egil_y = math.sin(t * 0.8 + faz) * 0.04                     # sağa/sola ağırlık aktarma
    don = c.get("don", 0.0)
    kx, ky, kzr = math.sin(t * 1.7 + faz) * 0.03, math.sin(t * 1.1 + faz * 2) * 0.04, math.sin(t * 0.9 + faz) * 0.05
    kollar = {s: [0.08 + 0.03 * math.sin(t * 1.4 + s + faz), 0.1 + 0.03 * math.sin(t * 1.1 + faz)] for s in (-1, 1)}
    # dinleyen konuşana döner, başını ona çevirir
    if konusanlar and not konusuyor:
        yon = 1 if konusanlar[0]["x"] > c["x"] else -1
        don += yon * (0.08 if c.get("sakin") else 0.3)
        kzr += yon * (0.08 if c.get("sakin") else 0.18)
        ky += yon * 0.06
    # ifadeye göre duruş
    if ifade in ("saskin", "korku"):
        u = dt / 0.45
        zip_ += 0.16 * (math.sin(math.pi * max(0.0, u)) if u < 1 else 0.0)     # yerinden sıçrar
        egil_x += -0.12 * _yumusak(dt / 0.3)                                   # geriye kaykılır
        kalk = 1.25 * (1 - _yumusak((dt - 0.5) / 1.2)) + 0.45
        for s in (-1, 1):
            kollar[s] = [0.35, kalk + 0.08 * math.sin(t * 6 + s), 0.7]         # eller havaya, dirsek bükük
        if ifade == "korku":
            egil_y += math.sin(t * 38) * 0.012                                  # titreme
            for s in (-1, 1):
                kollar[s] = [0.5, 2.3 + 0.1 * math.sin(t * 30 + s), 1.1]        # eller başın yanında, titrer
    elif ifade == "mutlu":
        zip_ += 0.06 * abs(math.sin(t * 4.2 + faz))                             # sevinçle zıplar
        for s in (-1, 1):
            kollar[s] = [0.25, 0.55 + 0.45 * abs(math.sin(t * 4.2 + faz + (0 if s < 0 else 1.2))),
                         0.5 + 0.3 * abs(math.sin(t * 4.2 + faz))]
    elif ifade == "kizgin":
        egil_x += 0.09
        zip_ += 0.02 * abs(math.sin(t * 7))
        for s in (-1, 1):
            kollar[s] = [0.55, 0.75 + 0.2 * math.sin(t * 12 + s * 2), 0.8]     # yumruklar yanlarda, sallanır
    elif ifade == "uzgun":
        egil_x += 0.07                                                          # çöker
        kx += 0.16
        for s in (-1, 1):
            kollar[s] = [0.02, 0.04, 0.05]
    elif ifade == "dusunceli":
        kzr += 0.12
        kx -= 0.06
        kollar[1] = [0.75, -0.32 + 0.03 * math.sin(t * 2), 2.05]                # eli çenesinde
        kollar[-1] = [0.5, -0.45, 1.5]                                          # öbür kol göğüste
    elif ifade == "sinsi":
        egil_x += 0.04
        for s in (-1, 1):
            kollar[s] = [0.55 + 0.06 * math.sin(t * 9 + s * math.pi), -0.42, 1.25]  # ellerini ovuşturur
    if ifade in ("aglama", "utangac"):       # ağlayan/utanan yüzünü kameradan kaçırmasın: konuşana az döner
        don, kzr = don * 0.35, kzr * 0.35
    if ifade == "aglama":
        hic = max(0.0, math.sin(t * 9 + faz)) ** 3                           # hıçkırık: omuzlar kesik kesik sarsılır
        egil_x += 0.1
        kx += 0.12 + 0.04 * hic
        zip_ += 0.025 * hic
        for s in (-1, 1):                                                       # elleriyle gözlerini siler
            kollar[s] = [0.95 + 0.08 * math.sin(t * 3 + s), -0.3, 2.25 + 0.08 * math.sin(t * 5 + s * 1.5)]
    elif ifade == "utangac":
        kx += 0.14                                                              # başı öne eğik
        kzr += 0.1 * math.sin(t * 1.6 + faz)                                    # utanarak sağa sola salınır
        egil_y += 0.05 * math.sin(t * 1.6 + faz)
        for s in (-1, 1):
            kollar[s] = [0.45 + 0.05 * math.sin(t * 5 + s * math.pi), -0.48, 1.0]   # parmaklarıyla oynar
    elif ifade == "asik":                     # aşık: hayran hayran bakar, başı hafif yana eğik, rüyadaymış gibi salınır
        kzr = 0.12 + 0.07 * math.sin(t * 1.3 + faz)
        egil_y += 0.04 * math.sin(t * 1.3 + faz)
        for s in (-1, 1):
            kollar[s] = [0.55, -0.3, 1.2]                                        # elleri göğsünde birleşik
    elif ifade == "uyku":                     # uyuyor: başı yana düşmüş, derin ve yavaş nefes, kollar gevşek
        nefes = math.sin(t * 1.4 + faz)
        kzr = 0.22 + 0.03 * nefes
        kx += 0.1
        ky = 0.0
        egil_x = 0.02 * nefes
        egil_y = 0.0
        don *= 0.2
        for s in (-1, 1):
            kollar[s] = [0.05, 0.06, 0.1]
    elif ifade == "kahkaha":
        sars = abs(math.sin(t * 13 + faz))
        egil_x -= 0.1 + 0.03 * sars                                             # geriye kaykılıp gülmekten sarsılır
        kx -= 0.1
        zip_ += 0.035 * sars
        kollar[-1] = [0.4, -0.5, 1.35]                                          # bir eli karnında
        kollar[1] = [0.3 + 0.25 * sars, 0.35, 0.5]                              # öbürü dizine vurur
    bacak = {-1: 0.0, 1: 0.0}
    hareketli = konusuyor or anlatiyor
    # konuşurken jest: her ~2 sn'de farklı bir hareket (anlatma, omuz silkme, işaret, el göğüste, kollar açık, sayma)
    if hareketli:
        bas = max((a for a, b in araliklar if a <= t), default=t)
        dilim = int((t - bas) / 1.7)
        u_j = ((t - bas) % 1.7) / 1.7
        guc = _jest_guc(u_j, 0.14, 0.12) if dilim > 0 else _sicra((t - bas) / 0.3)
        vurus = abs(math.sin(t * 5.5 + faz))
        jest = (dilim * 7 + j * 3 + int(bas * 10)) % 6
        hedef_yon = 0
        if c.get("karsi_x") is not None:
            hedef_yon = 1 if c["karsi_x"] > c["x"] else -1
        ip = max((x for x in jestler if x[0] <= t < x[0] + 1.4), key=lambda x: x[0], default=None)
        if ip is not None:
            u_i = (t - ip[0]) / 1.4
            guc = _jest_guc(u_i, 0.15, 0.2)
            jest = {"anlat": 0, "omuz": 1, "isaret": 2, "gogus": 3, "vurgu": 4, "sayma": 5}.get(ip[1], -1)
            if ip[1] == "hayir":                     # başını iki yana sallar, eliyle "yok" der
                kzr += 0.22 * math.sin(t * 13) * guc
                kollar[1] = [0.7 * guc, 0.2 + 0.35 * math.sin(t * 11) * guc, 0.15 + 0.9 * guc]
            elif ip[1] == "evet":                    # başını sallar
                kx += 0.12 * math.sin(t * 10) * guc
        if ifade not in ("korku", "dusunceli", "sinsi") and jest >= 0:
            s_j = 1 if (dilim + j) % 2 == 0 else -1
            if jest == 0:            # anlatır: bir el önde, vuruşla iner kalkar
                kollar[s_j] = [guc * (0.55 + 0.35 * vurus), 0.25 + 0.3 * guc + 0.2 * math.sin(t * 3.3),
                               0.15 + guc * (0.75 + 0.35 * vurus)]
            elif jest == 1:          # omuz silker: iki kol yana açılır, avuçlar yukarı
                for s_ in (-1, 1):
                    kollar[s_] = [0.25 * guc, 0.25 + 0.6 * guc, 0.15 + 1.0 * guc]     # ön kol öne, avuç yukarı
                kx -= 0.05 * guc
                zip_ += 0.03 * guc * max(0.0, math.sin(u_j * math.pi * 2))
            elif jest == 2 and hedef_yon:   # karşısındakini işaret eder
                kollar[hedef_yon] = [1.35 * guc, 0.55 * guc, 0.15 * (1 - guc)]     # kol dümdüz uzanır
                don += hedef_yon * 0.25 * guc
            elif jest == 3:          # eli göğsünde ("ben mi?")
                kollar[s_j] = [0.45 * guc, -0.4 * guc, 0.15 + 1.45 * guc]
                egil_x -= 0.04 * guc
            elif jest == 4:          # iki kol önde açık, vurgulu anlatma
                for s_ in (-1, 1):
                    kollar[s_] = [guc * (0.6 + 0.2 * vurus), 0.35 * guc, 0.15 + guc * (0.55 + 0.3 * vurus)]
                egil_x += 0.05 * guc
            else:                    # parmakla sayar / havaya kaldırır
                kollar[s_j] = [0.55 * guc, 0.15 + 0.1 * guc, 0.15 + 1.25 * guc]     # el yüz hizasında, sallar
                kollar[s_j][2] += 0.25 * guc * abs(math.sin(t * 6))
        zip_ += 0.015 * vurus
        egil_x += 0.03 * math.sin(t * 5.5)
        if konusuyor:
            kx += math.sin(t * 9) * 0.04
    elif konusanlar:
        # dinleyen: ara ara başını sallar, bazen kollarını kavuşturur
        if int(t / 3.1 + j) % 3 == 0:
            kx += 0.09 * math.sin(t * 7.5) * (0.5 + 0.5 * math.sin(t * 0.9))
        if ifade in ("normal", "kizgin") and (j + int(t / 6)) % 3 == 1:
            for s_ in (-1, 1):
                kollar[s_] = [0.35, -0.55, 1.65]                              # kollar kavuşmuş
    # ara sıra yerinde adım/ağırlık değiştirme
    adim_u = ((t + faz * 2.3) % 4.6) / 0.5
    if adim_u < 1:
        s_a = 1 if int((t + faz * 2.3) / 4.6) % 2 else -1
        bacak[s_a] = 0.35 * math.sin(math.pi * adim_u)
        zip_ += 0.02 * math.sin(math.pi * adim_u)
        egil_y += s_a * 0.03 * math.sin(math.pi * adim_u)
    # sahneye giriş: yandan YÜRÜYEREK gelir (bacaklar adım atar, gövde iner kalkar), yerine gelince durur
    gz, ezil, kay = 0.0, 1.0, Vector((0, 0, 0))
    yuru = 1.15
    if dt < yuru and c.get("giris", True):
        u = dt / yuru
        yon = c.get("giris_yon", 1)
        kay = Vector((-yon * 1.7 * (1 - _yumusak(u)), 0.25 * (1 - _yumusak(u)), 0))
        don += yon * 0.75 * (1 - _yumusak(min(1.0, u * 1.25)))
        faz_y = dt * 11.0
        for s_ in (-1, 1):
            bacak[s_] = 0.55 * math.sin(faz_y + (0 if s_ < 0 else math.pi)) * (1 - u ** 3)
            if ifade not in ("korku", "saskin", "dusunceli"):
                kollar[s_] = [-0.45 * math.sin(faz_y + (0 if s_ < 0 else math.pi)) * (1 - u ** 3), kollar[s_][1], 0.3]
        zip_ += 0.04 * abs(math.sin(faz_y)) * (1 - u)
        egil_x += 0.06 * (1 - u)
    elif dt < yuru + 0.25 and c.get("giris", True):
        ezil = 1 - 0.05 * math.sin(math.pi * (dt - yuru) / 0.25)            # durunca hafif çöküp toparlanır
    if konusuyor or anlatiyor:   # konuşurken canlı baş + gövde her vurguda yaylanır (zıplayıp hafif ezilir/uzar)
        kx += 0.05 * math.sin(t * 5.3 + faz) + 0.02 * math.sin(t * 11.7 + faz)
        ky += 0.04 * math.sin(t * 2.1 + faz)
        yay_ = abs(math.sin(t * 3.95 + faz))
        zip_ += 0.035 * yay_
        ezil *= 1 + 0.04 * (yay_ - 0.5)
    if c.get("sakin"):       # sinema karakteri: duygu yüzde ama beden de canlı (örnekler gibi jestli)
        zip_ *= 0.9
        egil_x *= 0.95
        egil_y *= 0.95
        ezil = 1 + (ezil - 1) * 0.9
    kok.location = c["yer0"] + kay + Vector((0, 0, zip_ + gz))
    kok.rotation_euler = Euler((egil_x, egil_y, don))
    nefes = 1 + 0.012 * math.sin(t * 2.6 + j)
    yan = olc / ezil ** 0.5
    kok.scale = (yan, yan, olc * nefes * ezil)
    kafa.rotation_euler = Euler((kx, ky, kzr))
    for pv, s in c.get("kollar", []):
        _kol(pv, s, *kollar[s])
    for pv, s in c.get("bacaklar", []):
        pv.rotation_euler = Euler((-bacak[s], 0, 0))
    # göz bebekleri: konuşana bakar (konuşan kameraya / karşısındakine)
    bak = 0.0
    if konusanlar and not konusuyor:
        bak = 0.28 if konusanlar[0]["x"] > c["x"] else -0.28
    bak += 0.06 * math.sin(t * 0.7 + faz)
    for bb, yer in c.get("bebekler", []):
        bb.location = (yer[0] + bak, yer[1], yer[2] + 0.04 * math.sin(t * 0.5 + faz))
    # kaşlar: konuşurken vurgu için kalkar, şaşkınlıkta havada
    kalk = 0.0
    if konusuyor:
        kalk = 0.03 * max(0.0, math.sin(t * 4.1 + faz))
    if ifade in ("saskin", "korku"):
        kalk += 0.02 * (1 - _yumusak((dt - 0.2) / 0.8))
    for ko, yer in c.get("kaslar", []):
        ko.location = (yer[0], yer[1], yer[2] + kalk)
    # gözyaşı aşağı süzülür, ter damlası titrer
    for d, yer, tur in c.get("damlalar", []):
        if tur.startswith("kalp"):        # aşık: kalpler sırayla yükselir, sallanır, büyüyüp solar
            u = ((t * 0.45 + int(tur[4]) / 3) % 1.0)
            if _MOD[0] in YAKIN_MODLAR:   # yakın planda başın üstü kadraj dışı: kalpler başın yanından, alçaktan yükselir
                d.location = (-0.36 + 0.25 * (yer[0] - 0.02) + 0.05 * math.sin(u * 9 + faz), yer[1] - 0.25,
                              yer[2] - 0.32 + 0.3 * u)
            else:
                d.location = (yer[0] + 0.06 * math.sin(u * 9 + faz), yer[1], yer[2] + 0.5 * u)
            d.scale = ((0.6 + 0.6 * u) * math.sin(math.pi * u) * (1 + 0.12 * math.sin(t * 9)),) * 3
        elif tur.startswith("z"):           # uyku: Z'ler sırayla yükselip büyür, solar
            u = ((t * 0.5 + int(tur[1]) / 3) % 1.0)
            if _MOD[0] in YAKIN_MODLAR:   # yakın planda Z'ler başın yanında, alçakta kalsın (kadrajdan çıkmasın)
                d.location = (yer[0] + 0.04 + 0.06 * u + 0.03 * math.sin(u * 7), yer[1] - 0.25, yer[2] - 0.3 + 0.28 * u)
            else:
                d.location = (yer[0] + 0.14 * u + 0.03 * math.sin(u * 7), yer[1], yer[2] + 0.42 * u)
            d.scale = ((0.45 + 0.75 * u) * math.sin(math.pi * u),) * 3
        elif tur == "unlem":              # "!": fırlayıp yerine oturur, biraz kalır, küçülüp kaybolur
            g_ = dt - 0.55
            if g_ <= 0 or g_ > 1.9:
                d.scale = (0, 0, 0)
            else:
                ac = min(1.0, g_ / 0.22)
                buyu = ac * (1 + 0.35 * math.sin(ac * math.pi)) * (1 - _yumusak(max(0.0, (g_ - 1.6) / 0.3)))
                d.scale = (buyu,) * 3
                d.location = (yer[0], yer[1], yer[2] + 0.04 * math.sin(min(1.0, g_ / 0.3) * math.pi))
        elif tur == "soru":               # "?": yavaşça belirir, iki yana sallanır, süzülür
            g_ = dt - 0.5
            a_ = 0.0 if g_ <= 0 else _yumusak(min(1.0, g_ / 0.35)) * (1 - _yumusak(max(0.0, min(1.0, (g_ - 2.4) / 0.4))))
            d.scale = (a_,) * 3
            d.rotation_euler = (0, 0.22 * math.sin(t * 2.6 + faz), 0)
            d.location = (yer[0], yer[1], yer[2] + 0.03 * math.sin(t * 1.9 + faz))
        elif tur == "karabulut":          # kara bulut yavaşça belirir, hafifçe yüzer
            a_ = _yumusak(max(0.0, min(1.0, (dt - 0.7) / 0.5)))
            bx, by, bz = _bulut_kay()
            d.scale = (a_ * (0.75 if bx else 1.0),) * 3
            d.location = (yer[0] + bx + 0.03 * math.sin(t * 0.9 + faz), yer[1] + by,
                          yer[2] + bz + 0.015 * math.sin(t * 1.4 + faz))
        elif tur.startswith("cise"):      # buluttan başına düşen çisenti
            if dt < 1.1:
                d.scale = (0, 0, 0)
            else:
                u = ((t * 1.6 + int(tur[4]) / 3) % 1.0)
                bx, by, bz = _bulut_kay()
                d.scale = (1.0 if u < 0.9 else 0.0,) * 3
                d.location = (yer[0] + bx * 1.0 + 0.03 * math.sin(t * 0.9 + faz), yer[1] + by,
                              yer[2] + bz - (0.16 if bx else 0.22) * u)
        elif tur == "utanter":            # utanç teri: "pıt" diye belirir, yavaşça şakaktan aşağı kayar
            g_ = dt - 0.45
            if g_ <= 0:
                d.scale = (0, 0, 0)
            else:
                ac = min(1.0, g_ / 0.18)
                d.scale = (ac * (1 + 0.25 * math.sin(ac * math.pi)),) * 3
                d.location = (yer[0], yer[1], yer[2] - 0.07 * _yumusak(min(1.0, max(0.0, g_ - 0.3) / 2.2)))
        elif tur == "sinsipar":           # sinsi parıltı: göz kenarında dönerek bir kez parlar, söner
            g_ = dt - 0.5
            if g_ <= 0 or g_ >= 0.7:
                d.scale = (0, 0, 0)
            else:
                ac = math.sin(math.pi * g_ / 0.7) ** 0.7
                d.scale = (ac,) * 3
                d.rotation_euler = (0, g_ * 2.4, 0)
        elif tur.startswith("haha"):      # "HA HA": sırayla zıplayarak belirir, sallanır
            if dt < 0.3:
                d.scale = (0, 0, 0)
            else:
                u = ((t * 1.25 + int(tur[4]) * 0.5) % 1.0)
                d.scale = ((1.1 + 0.25 * math.sin(u * math.pi)) * min(1.0, u / 0.12) * (1 - _yumusak(max(0.0, (u - 0.8) / 0.2))),) * 3
                ic = 0.72 if _MOD[0] in YAKIN_MODLAR else 1.0     # yakın planda yanlardan taşmasın: içe çek
                d.location = (yer[0] * ic, yer[1], yer[2] + 0.06 * math.sin(u * math.pi))
        elif tur.startswith("buhar"):     # öfke buharı: kulaktan dışa-yukarı püfler, büyüyüp dağılır
            if dt < 0.6:
                d.scale = (0, 0, 0)
            else:
                u = ((t * 2.0 + int(tur[5]) / 5) % 1.0)
                yon_ = 1 if yer[0] > 0 else -1
                d.location = (yer[0] + yon_ * 0.36 * u, yer[1] - 0.04 * u, yer[2] + 0.3 * u + 0.03 * math.sin(u * 9))
                d.scale = ((0.035 + 0.085 * u) * math.sin(math.pi * min(1.0, u * 1.15)) ** 0.6,) * 3
        elif tur == "damar":              # öfke damarı: kalp atışı gibi çift zonklar
            v_ = (t + faz) % 0.9
            nab = max(0.0, math.sin(min(1.0, v_ / 0.14) * math.pi)) + 0.6 * max(0.0, math.sin(min(1.0, max(0.0, v_ - 0.2) / 0.14) * math.pi))
            d.scale = ((0.9 + 0.3 * nab) * min(1.0, max(0.0, dt - 0.15) / 0.25),) * 3
        elif tur == "yas":
            u = ((t + faz) % 1.8) / 1.8
            d.location = (yer[0], yer[1] - 0.01 * u, yer[2] - 0.17 * u)
            d.scale = tuple(v * (1.0 if u < 0.85 else (1 - u) / 0.15) for v in (0.035 * 0.75, 0.035 * 0.5, 0.035))
        else:
            d.location = (yer[0] + 0.004 * math.sin(t * 25), yer[1], yer[2] - 0.03 * ((t * 0.6) % 1))
    # göz kırpma + ağız
    # göz kırpma: yumuşak kapanıp açılır, ara ara çift kırpar (canlı dursun)
    dongu = 3.1 + 0.9 * ((j * 7) % 3)
    p_ = (t + j * 1.3) % dongu
    kapan = 0.0
    for bas_ in ((0.0, 0.42) if int((t + j * 1.3) / dongu) % 3 == 1 else (0.0,)):
        if bas_ <= p_ < bas_ + 0.16:
            kapan = math.sin(math.pi * (p_ - bas_) / 0.16)
    for g, taban in c["gozler"]:
        g.scale.z = taban * (1.0 - 0.92 * kapan)
    if konusuyor:
        ac = 0.45 + 0.55 * abs(math.sin(t * 17 + j))
        ax, ay, az = c["acik_olcek"]
        c["acik"].scale = (ax, ay, az * ac)
        c["kapali"].hide_render = True
    else:
        c["acik"].scale = (0, 0, 0)
        c["kapali"].hide_render = False


def kamera_duygu(duygu, cdt, t, mod):
    """Sahnenin duygusuna göre kamera: (lens çarpanı, konum sarsıntısı, yatma açısı).
    şok/korku: çekim başında hızlı yakınlaşma (crash zoom) + kısa sarsıntı; heyecan: elde kamera;
    üzgün: yavaş içeri süzülme; merak/sinsi: hafif yan yatık (dutch) ve yavaş yakınlaşma; mutlu: hafif zıplama."""
    lens, kon, don = 1.0, Vector((0, 0, 0)), 0.0
    if duygu in ("sok", "korku"):
        u = min(1.0, cdt / 0.35)
        lens = 0.78 + 0.22 * (1 - (1 - u) ** 3) + 0.04 * _yumusak(min(1.0, cdt / 3.0))
        s_ = max(0.0, 1 - cdt / 0.6)
        kon = Vector((math.sin(t * 47) * 0.05 * s_, 0, math.sin(t * 39 + 1) * 0.04 * s_))
        if duygu == "korku":
            kon += Vector((math.sin(t * 13) * 0.008, 0, math.sin(t * 11) * 0.008))
    elif duygu in ("heyecan", "ofke"):
        kon = Vector((math.sin(t * 6.3) * 0.03 + math.sin(t * 15.1) * 0.01, 0,
                      math.sin(t * 5.1 + 2) * 0.025 + math.sin(t * 13.7) * 0.008))
        lens = 1.0 + 0.05 * _yumusak(min(1.0, cdt / 2.0))
    elif duygu == "uzgun":
        lens = 1.0 + 0.12 * _yumusak(min(1.0, cdt / 6.0))
        kon = Vector((0, 0, -0.08))
    elif duygu in ("merak", "sinsi", "fisilti"):
        lens = 1.0 + 0.08 * _yumusak(min(1.0, cdt / 5.0))
        don = math.radians(5 if duygu == "sinsi" else 2.5)
    elif duygu == "mutlu":
        kon = Vector((0, 0, 0.015 * abs(math.sin(t * 3.2))))
    if mod == "uzak":            # uzak çekimde sarsıntı daha az belli olsun
        kon *= 0.5
    return lens, kon, don


# ----------------------------------------------------------------------------------------------- CANLI DÜNYA
# Örnek videolardaki "canlı" his: arka planda yürüyen insanlar, uçan kuşlar, tüten duman, havada uçuşan toz,
# dalgalanan bayrak, kayan bulut; her çekimde kamera belirgin hareket eder (itme, yay, vinç, alçak açı, kaydırma).
_CANLI = {"bez": [], "bulut": [], "sarkac": [], "perde": [], "seyirci": [], "alev": [], "flasor": [], "tren": []}       # mekân kurulurken oluşan, sonra oynatılacak nesneler
_FIG_RENK = [(200, 70, 60), (60, 110, 190), (235, 180, 60), (90, 160, 110), (150, 90, 170), (230, 130, 160),
             (70, 70, 80), (240, 240, 235), (120, 85, 60)]
_ASKER_RENK = [(110, 105, 70), (95, 90, 60), (125, 115, 80)]
# mekâna göre figüranların yürüdüğü şeritler: (y, yarım uzunluk)
_SERIT = {"sokak": [(3.3, 13), (4.4, 13)], "otobus": [(4.8, 13), (1.9, 13)], "park": [(4.6, 12), (7.8, 14)],
          "havaalani": [(4.0, 12), (11.5, 16)], "siper": [], "orman": [(6.0, 12)], "asansor": [], "metro": [], "cezaevi": [], "yol": [], "istasyon": [(1.55, 12)]}


def figuran(ad, konum, renk, olcek=1.0, sapka=None):
    """Arka plan insanı: basit gövde + kafa + sallanan bacaklar (yüzsüz, uzakta durur)."""
    if SINEMA[0]:
        return _figuran_sinema(ad, konum, renk, olcek, sapka)
    k = bos(ad, konum)
    kure("fkafa", (0, 0, 1.58), 0.19, (248, 244, 238), k, seg=14)
    if sapka:
        kure("fsapka", (0, 0, 1.7), 0.21, sapka, k, olcek=(1.15, 1.15, 0.45), seg=12)
    silindir("fgovde", (0, 0, 1.06), 0.21, 0.72, renk, k, r2=0.17, seg=12)
    bacak = []
    for s in (-1, 1):
        pv = bos("fkalca", (s * 0.09, 0, 0.72), k)
        silindir("fbacak", (0, 0, -0.35), 0.065, 0.7, (50, 55, 70), pv, seg=8)
        bacak.append(pv)
    kol = []
    for s in (-1, 1):
        pv = bos("fomuz", (s * 0.24, 0, 1.35), k)
        silindir("fkol", (0, 0, -0.28), 0.05, 0.56, renk, pv, seg=8)
        kol.append(pv)
    k.scale = (olcek, olcek, olcek)
    return {"kok": k, "bacak": bacak, "kol": kol}


def _figuran_sinema(ad, konum, renk, olcek=1.0, sapka=None):
    """Sinema görünümünde arka plan insanı: ana karakterlerle aynı çizgi film dili (yuvarlak kafa, ceket, çubuk)."""
    k = bos(ad, konum)
    siyah = _toon2((22, 22, 26), 0.7)
    g = _nesne("fgovde", _govde_me(), (0, 0, 0.7), k, None, (1.0, 0.9, 1.0))
    _boya(g, _toon2(tuple(renk), 0.58))
    kf = bos("fkafa", (0, 0, 1.98), k)
    kf.scale = (0.86, 0.86, 0.86)
    bas = kure("fbas", (0, 0, 0), 0.5, (236, 232, 222), kf, seg=32, malz=_toon2((236, 232, 222), 0.66, 0.12, 0.3))
    sac = _nesne("fsac", _sac_me("kisa"), (0, 0, 0), kf, None, (0.515, 0.515, 0.515))
    _boya(sac, siyah)
    import random
    import zlib
    rr = random.Random(zlib.crc32(repr((tuple(round(c, 2) for c in konum), tuple(renk))).encode()))
    cer = [g, bas]
    # yüz: boş beyaz kafa yerine iki göz, kaş ve ağız (yürürken profilden de yüz okunsun)
    for s_ in (-1, 1):
        kure("fgozb", (s_ * 0.15, -0.44, 0.06), 0.085, (250, 250, 248), kf, (1.0, 0.45, 1.2), seg=14, puruz=0.4)
        kure("fgoz", (s_ * 0.15, -0.5, 0.05), 0.04, (20, 20, 24), kf, (1.0, 0.5, 1.15), seg=10, puruz=0.4)
        kutu("fkas", (s_ * 0.15, -0.47, 0.2), (0.13, 0.03, 0.025), (25, 22, 22), kf,
             don=(0, s_ * math.radians(rr.uniform(-12, 18)), 0), pah=0.008)
    yay("fagiz", [Vector((x_ * 0.09, -0.47 - 0.02 * (1 - x_ * x_), -0.17 - 0.035 * (1 - x_ * x_) * rr.choice([1, 1, -0.5])))
                  for x_ in (-1, -0.5, 0, 0.5, 1)], 0.014, (40, 18, 22), kf)
    if sapka:
        kure("fsapka", (0, 0, 0.3), 0.54, sapka, kf, olcek=(1.0, 1.0, 0.5), seg=24, malz=_toon2(tuple(sapka), 0.6))
    else:                       # figüranlar da kostümlü: şapka + yakalı ceket / yelek
        tip = rr.choice(["kasket", "melon", "fotr", "hasir", "bere", "silindir", None, None])
        if tip:
            spr = SAPKA_RENK[tip] if rr.random() < 0.5 else rr.choice([[90, 110, 140], [120, 95, 70], [70, 75, 80]])
            cer.extend(kostum_sapka(ad, tip, tuple(spr), kf, 0.5, rr.uniform(-0.1, 0.1))[1])
    yk = rr.choice(["takim", "takim", "yelek", "duz"])
    kostum_govde(ad, {"yaka": yk, "boyun": rr.choice(["kravat", "papyon", None]),
                      "boyun_renk": rr.choice([[160, 30, 40], [30, 50, 110], [200, 150, 40]])}, tuple(renk), k)
    # yürüyenler de giyinik: pantolon + ayakkabı, ceket renginde kol + el (ana karakterlerle aynı dil)
    pant = rr.choice([(46, 50, 62), (60, 52, 44), (38, 40, 44), (70, 74, 86)])
    pm_, rm_ = _toon2(pant, 0.62), _toon2(tuple(renk), 0.58)
    bacak = []
    for s in (-1, 1):
        pv = bos("fkalca", (s * 0.1, 0, 0.84), k)
        b = silindir("fbacak", (0, 0, -0.38), 0.05, 0.76, pant, pv, r2=0.06, seg=10)
        b.material_slots[0].material = pm_
        cer.append(b)
        cer.append(kure("fayak", (0, -0.07, -0.79), 0.08, (30, 28, 30), pv, (0.95, 1.5, 0.6), seg=12, malz=siyah))
        bacak.append(pv)
    kol = []
    for s in (-1, 1):
        pv = bos("fomuz", (s * 0.28, 0, 1.5), k)
        c = silindir("fkol", (0, 0, -0.25), 0.043, 0.5, tuple(renk), pv, r2=0.058, seg=10)
        c.material_slots[0].material = rm_
        cer.append(c)
        cer.append(kure("fel", (0, 0, -0.56), 0.058, (236, 232, 222), pv, seg=12, malz=_toon2((236, 232, 222), 0.65)))
        kol.append(pv)
    for ob in cer:
        cerceve(ob, 0.022)
    k.scale = (olcek, olcek, olcek)
    return {"kok": k, "bacak": bacak, "kol": kol}


def _kus(ad, konum):
    k = bos(ad, konum)
    kanat = []
    for s in (-1, 1):
        pv = bos("kpv", (0, 0, 0), k)
        kutu("kanat", (s * 0.22, 0, 0), (0.44, 0.13, 0.025), (35, 35, 40), pv, pah=0)
        kanat.append(pv)
    kure("kgovde", (0, 0, 0), 0.07, (35, 35, 40), k, olcek=(1.0, 2.0, 0.8), seg=8)
    return {"kok": k, "kanat": kanat}



KALABALIK = {"kafe": 7, "bar": 7, "ofis": 6, "hastane": 4, "okul": 8, "sinif": 8, "banka": 6, "havaalani": 8,
             "sokak": 7, "park": 6, "ameliyathane": 2, "ev": 4, "otobus": 5,
             "mutfak": 2, "karakol": 3, "ucak": 3, "mahkeme": 5, "dugun": 8, "market": 3,
             "malikane": 2, "restoran": 5, "koy": 3, "insaat": 4, "cezaevi": 3, "spor": 4, "istasyon": 6}
_KAL_GOVDE = [(150, 50, 45), (55, 80, 130), (200, 150, 60), (60, 110, 80), (110, 70, 130), (190, 110, 130),
              (120, 95, 70), (70, 75, 85), (40, 120, 130), (170, 90, 40), (90, 60, 50), (200, 190, 170)]


def _kal_kiyafet(mekan, rnd, tarif, kadin):
    """Kalabalık mekâna uygun giyinsin: okulda üniformalı öğrenci, hastanede doktor/hemşire, karakolda polis...
    Dönen sayı boy çarpanıdır (öğrenciler daha kısa)."""
    if mekan in ("okul", "sinif"):
        tarif.update(yaka="takim", govde=[40, 55, 95], gomlek=[245, 245, 245], boyun="kravat",
                     boyun_renk=[170, 35, 45], sapka="yok")
        if kadin:
            tarif["sac_tip"] = rnd.choice(["uzun", "topuz", "atkuyrugu"])
        if rnd.random() < 0.6:
            tarif["sirt_cantasi"] = list(rnd.choice([[200, 60, 55], [50, 110, 190], [240, 180, 40], [60, 150, 90]]))
        return 0.8
    if mekan in ("hastane", "ameliyathane"):
        if rnd.random() < 0.6:
            tarif.update(yaka="doktor", govde=[245, 245, 248] if rnd.random() < 0.5 else [150, 200, 225],
                         sapka="yok")
    elif mekan == "karakol" and rnd.random() < 0.6:
        tarif.update(yaka="duz", govde=[35, 50, 95], gomlek=[35, 50, 95], sapka="kep", sapka_renk=[25, 35, 70])
    elif mekan == "mahkeme" and rnd.random() < 0.5:
        tarif.update(yaka="palto", govde=[25, 25, 30], sapka="yok")
    elif mekan == "restoran" and rnd.random() < 0.35:
        tarif.update(yaka="yelek", govde=[30, 30, 34], gomlek=[245, 245, 245], boyun="papyon",
                     boyun_renk=[20, 20, 22], sapka="yok")
    elif mekan == "insaat":
        tarif.update(yaka="isci", govde=rnd.choice([[230, 130, 40], [220, 200, 60], [60, 90, 150]]),
                     gomlek=[60, 60, 66], sapka="baret", sapka_renk=rnd.choice([[240, 200, 40], [245, 245, 245]]))
    elif mekan == "cezaevi":
        if rnd.random() < 0.75:
            tarif.update(yaka="tulum", tulum_renk=[230, 110, 35], govde=[230, 110, 35], gomlek=[230, 110, 35],
                         sapka="yok")
        else:
            tarif.update(yaka="duz", govde=[70, 80, 95], gomlek=[70, 80, 95], sapka="kep", sapka_renk=[40, 45, 55])
    elif mekan in ("kafe", "market") and rnd.random() < 0.3:     # barista / kasiyer: önlüklü çalışan
        tarif.update(yaka="duz", govde=[35, 35, 40], gomlek=[35, 35, 40], onluk=[120, 80, 50] if mekan == "kafe"
                     else [60, 130, 70], sapka="kasket" if mekan == "kafe" else "yok", sapka_renk=[35, 35, 40])
    elif mekan == "spor":
        r = rnd.choice([[220, 50, 60], [40, 110, 200], [30, 30, 34], [250, 190, 40], [60, 170, 110]])
        tarif.update(yaka=rnd.choice(["duz", "duz", "kapusonlu"]), govde=r, gomlek=r, sapka="yok")
    elif mekan == "dugun":
        if kadin:
            tarif.update(yaka="elbise", sapka="yok")
        else:
            tarif.update(yaka="takim", boyun=rnd.choice(["kravat", "papyon"]), sapka="yok")
    return 1.0


def _engeller(O, yaricap=6.5):
    """Sahnedeki eşyaların yerdeki 2B kutuları (kalabalık bunların içine konmasın)."""
    bpy.context.view_layer.update()
    kut = []
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH":
            continue
        cs = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        xs, ys, zs = [c.x for c in cs], [c.y for c in cs], [c.z for c in cs]
        if min(zs) > 1.3 or max(zs) < 0.25:
            continue
        if max(xs) - min(xs) > 4.0 or max(ys) - min(ys) > 4.0:      # duvar, zemin
            continue
        if abs((min(xs) + max(xs)) / 2 - O.x) > yaricap + 2:
            continue
        kut.append((min(xs) - O.x, max(xs) - O.x, min(ys) - O.y, max(ys) - O.y))
    return kut


def kalabalik_kur(O, mekan, tur, tohum, adet=None):
    """Arka planda duran, kostümlü, yüzlü insanlar (örnek videolardaki dolu salon hissi)."""
    import random
    rnd = random.Random(tohum)
    n = KALABALIK.get(mekan, 0) if adet is None else int(adet)
    if n <= 0:
        return []
    kut = _engeller(O)
    dis = tur == "dis"
    y0, y1 = (2.2, 5.0) if dis else (1.15, 2.45)
    x0, x1 = (-7.5, 7.5) if dis else (-5.8, 5.8)
    yerler = []
    for _ in range(400):
        if len(yerler) >= n:
            break
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        if any(a - 0.32 < x < b + 0.32 and c - 0.32 < y < d + 0.32 for a, b, c, d in kut):
            continue
        if any((x - px) ** 2 + (y - py) ** 2 < 0.72 ** 2 for px, py in yerler):
            continue
        yerler.append((x, y))
    ifadeler = ["normal", "mutlu", "mutlu", "saskin", "dusunceli", "sinsi", "ciddi", "normal"]
    out = []
    for i, (x, y) in enumerate(yerler):
        ad = f"KAL{tohum}_{i}"
        kadin = rnd.random() < 0.35
        tarif = {"govde": list(rnd.choice(_KAL_GOVDE)),
                 "yaka": rnd.choice(["takim", "takim", "yelek", "tulum", "duz", "kapusonlu"]),
                 "sac": rnd.choice(["siyah", "kahve", "kahve", "sari", "kizil", "beyaz"])}
        if kadin:
            tarif["sac_tip"] = rnd.choice(["uzun", "topuz", "kivircik"])
            if rnd.random() < 0.2:
                tarif["esarp"] = list(rnd.choice(_KAL_GOVDE))
        boy = _kal_kiyafet(mekan, rnd, tarif, kadin)
        don = math.atan2(-x, y + 2.0) * 0.8 + rnd.uniform(-0.25, 0.25)    # yüzü sahnenin önüne/olaya dönük
        k = karakter_sinema(ad, tarif, rnd.choice(ifadeler), O + Vector((x, y, 0)), None,
                            rnd.uniform(0.9, 1.04) * boy, don)
        if mekan in ("havaalani", "istasyon") and rnd.random() < 0.6:   # yolcuların yanında valiz
            try:
                v = esya("valiz", k["kok"])
                v.scale = (1, 1, 1)
            except Exception as e:  # noqa: BLE001
                print("VALIZ HATASI", e, flush=True)
        k.update(don=don, faz=rnd.uniform(0, 6.28), hiz=rnd.uniform(0.7, 1.3), kirp=rnd.uniform(0, 4),
                 yer0=k["kok"].location.copy(), yon=1 if x < 0 else -1)
        out.append(k)
    return out


def hayat_kur(O, mekan, tur, tohum, kalabalik=None):
    """Sahnenin arka plan hayatını kur. Dönen sözlük her karede hayat_oynat ile oynatılır."""
    import random
    rnd = random.Random(tohum)
    dis = tur == "dis"
    h = {"O": O, "yuruyen": [], "kus": [], "duman": [], "toz": [], "patlama": [],
         "bez": _CANLI["bez"][:], "bulut": [(o, o.location.copy()) for o in _CANLI["bulut"]], "dis": dis,
         "sarkac": _CANLI["sarkac"][:], "perde": _CANLI["perde"][:], "seyirci": _CANLI["seyirci"][:],
         "alev": _CANLI["alev"][:], "flasor": _CANLI["flasor"][:],
         "tren": [(o, o.location.copy()) for o in _CANLI["tren"]]}
    for k_ in ("bez", "sarkac", "perde", "seyirci", "alev", "flasor", "tren"):
        _CANLI[k_].clear()
    _CANLI["bulut"].clear()
    seritler = _SERIT.get(mekan, [(2.35, 5.5)] if not dis else [(4.0, 12)])
    asker = mekan == "siper"
    for i in range((6 if dis else 2) if seritler else 0):
        y, L = seritler[i % len(seritler)]
        renk = rnd.choice(_ASKER_RENK if asker else _FIG_RENK)
        f = figuran("fig", O + Vector((0, y, 0)), renk, rnd.uniform(0.85, 1.05),
                    sapka=(95, 90, 60) if asker else None)
        f.update(y=y, L=L, yon=rnd.choice((1, -1)), hiz=rnd.uniform(0.9, 1.5), x0=rnd.uniform(-L, L),
                 faz=rnd.uniform(0, 6.28))
        h["yuruyen"].append(f)
    if dis:
        for i in range(7):                                           # kuş sürüsü
            b = _kus("kus", O)
            b.update(dx=rnd.uniform(-2.5, 2.5), dy=rnd.uniform(-1.5, 1.5), dz=rnd.uniform(-0.8, 0.8),
                     faz=rnd.uniform(0, 6.28))
            h["kus"].append(b)
        h["kus_y"], h["kus_z"], h["kus_hiz"] = rnd.uniform(12, 18), rnd.uniform(8, 11), rnd.uniform(3.0, 4.5)
        h["kus_faz"] = rnd.uniform(0, 40)
        n_duman = 3 if asker else 1
        for d in range(n_duman):                                     # uzakta tüten duman
            dx, dy, dz = rnd.uniform(-12, 12), rnd.uniform(12, 22), (0.0 if asker else rnd.uniform(5, 9))
            parca = [kure("duman", O + Vector((dx, dy, dz)), 1.0, (150, 146, 140) if asker else (225, 225, 228),
                          seg=10, puruz=1.0, isik=0.25) for _p in range(9)]
            h["duman"].append({"x": dx, "y": dy, "z": dz, "parca": parca, "buyuk": 1.6 if asker else 1.0,
                               "sap": [(rnd.uniform(-1, 1), rnd.uniform(-1, 1)) for _p in range(9)],
                               "hiz": rnd.uniform(0.16, 0.26)})
        if asker:                                                    # ufukta patlama parlamaları
            for p in range(2):
                ob = kure("patlama", O + Vector((rnd.uniform(-14, 14), rnd.uniform(18, 26), 1.0)), 1.0,
                          (255, 170, 70), seg=12, isik=8.0)
                h["patlama"].append({"ob": ob, "faz": rnd.uniform(0, 5), "per": rnd.uniform(3.5, 6.0)})
    h["kalabalik"] = []
    if SINEMA[0]:
        try:
            h["kalabalik"] = kalabalik_kur(O, mekan, tur, tohum, kalabalik)
        except Exception as e:  # noqa: BLE001
            print("KALABALIK HATASI", e, flush=True)
    for i in range(22):                                              # havada uçuşan toz / polen (bokeh olur)
        ob = kure("toz", O + Vector((0, 0, 0)), 0.011, (255, 240, 210), seg=6, isik=1.2)
        h["toz"].append({"ob": ob, "x": rnd.uniform(-3.5, 3.5), "y": rnd.uniform(-0.6, 2.6),
                         "z": rnd.uniform(0.4, 2.6), "faz": rnd.uniform(0, 6.28), "hiz": rnd.uniform(0.15, 0.4)})
    return h


def hayat_oynat(h, t):
    """O karedeki arka plan hayatı."""
    O = h["O"]
    for k in h.get("kalabalik", []):        # duran kalabalık: tezahürat, gülme, el sallama, alkış, yanındakiyle konuşma
        a = t * k["hiz"] + k["faz"]
        per = 3.6 / k["hiz"]
        tt_ = t + k["kirp"] * 1.9
        u_ = tt_ % per
        olay = int(tt_ / per + k["faz"] * 3) % 6
        W_ = 1.7
        g = _yumusak(min(u_ / 0.22, (W_ - u_) / 0.3, 1.0)) if u_ < W_ else 0.0
        zip_, don = 0.0, k["don"] + 0.09 * math.sin(a * 0.6)
        kx, ky, kz = 0.07 * math.sin(a * 0.9), 0.1 * math.sin(a * 0.7 + 1), 0.0
        egx, egy = 0.025 * math.sin(a * 1.3), 0.03 * math.sin(a * 0.8)
        bos_ = {s_: [0.1 + 0.06 * math.sin(a * 1.1 + s_), 0.14 + 0.06 * math.sin(a * 1.7 + s_), 0.2] for s_ in (-1, 1)}
        hed = {s_: list(bos_[s_]) for s_ in (-1, 1)}
        agiz = 0.0
        if olay == 0:              # tezahürat: iki kol havada, zıplar
            for s_ in (-1, 1):
                hed[s_] = [0.3, 2.2 + 0.18 * math.sin(t * 13 + s_)]
            zip_ = 0.09 * abs(math.sin(t * 8.5)) * g
            agiz = 1.0
        elif olay == 1:            # kahkaha: geriye kaykılır, sarsılır, elleri karnında
            kx -= 0.2 * g
            egx -= 0.08 * g
            egy += 0.05 * math.sin(t * 22) * g
            for s_ in (-1, 1):
                hed[s_] = [0.5, -0.5, 1.1]                                      # elleri karnında
            agiz = 0.6 + 0.4 * abs(math.sin(t * 16))
        elif olay == 2:            # el sallar
            hed[k["yon"]] = [0.35, 2.3 + 0.4 * math.sin(t * 11)]
            agiz = 0.5
        elif olay == 3:            # yanındakine döner, eliyle anlatır
            don += 0.65 * k["yon"] * g
            kz += 0.25 * k["yon"] * g
            hed[k["yon"]] = [1.0, 0.35 + 0.25 * math.sin(t * 7)]
            agiz = 0.6 * abs(math.sin(t * 11))
        elif olay == 4:            # alkışlar
            for s_ in (-1, 1):
                hed[s_] = [0.55, -0.15 + 0.3 * abs(math.sin(t * 15)), 1.2]     # ön kollar göğüs önünde, çırpar
            zip_ = 0.02 * abs(math.sin(t * 15)) * g
            agiz = 0.5
        # olay 5: sakin bekler (herkes aynı anda oynamasın)
        if k.get("yer0") is not None:
            k["kok"].location = k["yer0"] + Vector((0, 0, zip_))
        k["kok"].rotation_euler = Euler((egx, egy, don))
        k["kafa"].location.z = k["kafa_z"] + 0.025 * abs(math.sin(a * 2.0))
        k["kafa"].rotation_euler = Euler((kx, ky, kz))
        for pv, sg in k["kollar"]:
            b0, h0 = bos_[sg], hed[sg]
            d0, d1 = b0[2], (h0[2] if len(h0) > 2 else 0.14 + 0.45 * min(1.0, max(0.0, h0[0])))
            _kol(pv, sg, b0[0] + (h0[0] - b0[0]) * g, b0[1] + (h0[1] - b0[1]) * g, d0 + (d1 - d0) * g)
        try:
            ac = agiz * g
            if k.get("acik") is not None and k.get("kapali") is not None:
                if ac > 0.08:
                    ax, ay, az = k["acik_olcek"]
                    k["acik"].scale = (ax, ay, az * max(0.35, ac))
                    k["kapali"].hide_render = True
                else:
                    k["acik"].scale = (0, 0, 0)
                    k["kapali"].hide_render = False
        except Exception:  # noqa: BLE001
            pass
        kirp = ((t + k["kirp"]) % 4.0) < 0.12
        for g_, olc in k["gozler"]:
            g_.scale = (1.0, 1.0, 0.1 if kirp else 1.0)
    for sy in h.get("seyirci", []):       # oturan seyirci: kıpırdanır, arada kahkahayla sarsılır
        a = t * sy["hiz"] + sy["faz"]
        u_ = (a * 0.5) % 3.4
        g = _yumusak(min(u_ / 0.2, (1.1 - u_) / 0.25, 1.0)) if u_ < 1.1 else 0.0
        sy["k"].location = sy["p0"] + Vector((0, 0, 0.012 * math.sin(a * 2.1) + 0.05 * abs(math.sin(t * 14)) * g))
        sy["k"].rotation_euler = Euler((0, 0.04 * math.sin(a * 1.3), sy["r0"] + 0.12 * math.sin(a * 0.7)))
        sy["kf"].rotation_euler = Euler((-0.2 * g + 0.05 * math.sin(a * 1.7), 0.08 * math.sin(a * 0.9), 0.1 * math.sin(a * 0.5)))
    for at in h.get("alev", []):          # kamp ateşi: alevler titrer, boyları oynar, ışık kırpışır
        for ob, sc0, p0, f_ in at["alev"]:
            w_ = 0.5 * math.sin(t * 13 + f_) + 0.3 * math.sin(t * 23.7 + f_ * 2.1) + 0.2 * math.sin(t * 7.1 + f_)
            ob.scale = (sc0.x * (1 - 0.12 * w_), sc0.y * (1 - 0.12 * w_), sc0.z * (1 + 0.28 * w_))
            ob.location = p0 + Vector((0.02 * math.sin(t * 9 + f_), 0.0, 0.0))
            ob.rotation_euler = Euler((0.0, 0.12 * math.sin(t * 5.3 + f_), 0.0))
        for li, e0 in at["isik"]:
            li.energy = e0 * (0.85 + 0.12 * math.sin(t * 17) + 0.08 * math.sin(t * 29.3))
    for fl in h.get("flasor", []):        # dörtlüler: tik-tak yanıp söner
        yan = 1.0 if (t % 0.8) < 0.42 else 0.0
        for ob, sc0 in fl["ob"]:
            ob.scale = sc0 * (0.35 + 0.65 * yan)
        fl["isik"][0].energy = fl["isik"][1] * (0.05 + 0.95 * yan)
    for pv, f_ in h.get("sarkac", []):    # tavandan sarkan lambalar hafifçe salınır
        pv.rotation_euler = Euler((0.05 * math.sin(t * 1.6 + f_), 0.07 * math.sin(t * 1.3 + f_ * 1.7), 0))
    for ob, sc0, p0, f_ in h.get("perde", []):   # kadife perde kıvrımları dalgalanır
        w_ = math.sin(t * 1.4 + f_)
        ob.scale = (sc0.x * (1 + 0.18 * w_), sc0.y * (1 - 0.1 * w_), sc0.z)
        ob.location = p0 + Vector((0.02 * math.sin(t * 1.1 + f_), 0.03 * w_, 0))
    for f in h["yuruyen"]:
        L = f["L"]
        x = (f["x0"] + f["yon"] * f["hiz"] * t + L) % (2 * L) - L
        adim = t * f["hiz"] * 5.2 + f["faz"]
        f["kok"].location = O + Vector((x, f["y"], 0.035 * abs(math.sin(adim))))
        for j, pv in enumerate(f["bacak"]):
            pv.rotation_euler = Euler((0, f["yon"] * 0.45 * math.sin(adim + j * math.pi), 0))
        for j, pv in enumerate(f["kol"]):
            pv.rotation_euler = Euler((0, -f["yon"] * 0.35 * math.sin(adim + j * math.pi), 0))
    if h["kus"]:
        bx = ((t * h["kus_hiz"] + h["kus_faz"]) % 60) - 30
        for b in h["kus"]:
            b["kok"].location = O + Vector((bx + b["dx"], h["kus_y"] + b["dy"],
                                            h["kus_z"] + b["dz"] + 0.3 * math.sin(t * 1.3 + b["faz"])))
            ac = 0.75 * math.sin(t * 13 + b["faz"])
            b["kanat"][0].rotation_euler = Euler((0, ac, 0))
            b["kanat"][1].rotation_euler = Euler((0, -ac, 0))
    for d in h["duman"]:
        n = len(d["parca"])
        for p, ob in enumerate(d["parca"]):
            yas = (t * d["hiz"] + p / n) % 1.0
            r = (0.35 + 1.5 * yas) * d["buyuk"]
            sx, sz = d["sap"][p]
            ob.location = O + Vector((d["x"] + (3.5 * yas ** 1.5 + 0.8 * sx * yas) * d["buyuk"] + 0.3 * math.sin(t + p),
                                      d["y"] + sz, d["z"] + (5.0 * yas + 0.6 * sz) * d["buyuk"]))
            s = r * (1 - max(0.0, yas - 0.8) / 0.2)                  # tepede söner
            ob.scale = (s, s, s * 0.85)
    for p in h["patlama"]:
        u = ((t + p["faz"]) % p["per"]) / 0.5
        s = 0.0 if u > 1 else (math.sin(math.pi * u) * 2.6)
        p["ob"].scale = (s, s, s * 0.7)
    for z in h["toz"]:
        a = t * z["hiz"] + z["faz"]
        z["ob"].location = O + Vector((z["x"] + 0.35 * math.sin(a), z["y"] + 0.2 * math.cos(a * 0.7),
                                       z["z"] + 0.25 * math.sin(a * 1.3)))
    for i, (ob, r0) in enumerate(h["bez"]):
        ob.rotation_euler = Euler((0.08 * math.sin(t * 5 + i), 0.05 * math.sin(t * 3.7 + i * 2),
                                   r0 + 0.35 * math.sin(t * 3.1 + i * 0.9)))
    for ob, p0 in h["bulut"]:
        ob.location = p0 + Vector((0.45 * t, 0, 0))


# ışık: sahnenin duygusuna göre günün saati (gerilimde akşam mavisi, üzüntüde bulutlu, heyecanda sıcak)
ISIK = {"normal": (5.0, (1.0, 0.86, 0.68), 1.35), "mutlu": (5.4, (1.0, 0.88, 0.66), 1.45),
        "merak": (4.4, (1.0, 0.8, 0.62), 1.2), "heyecan": (6.0, (1.0, 0.76, 0.52), 1.3),
        "ofke": (6.0, (1.0, 0.68, 0.48), 1.2), "sok": (5.6, (1.0, 0.8, 0.62), 1.25),
        "uzgun": (2.6, (0.82, 0.88, 1.0), 1.0), "korku": (2.2, (0.62, 0.72, 1.0), 0.7),
        "sinsi": (2.8, (0.75, 0.75, 1.0), 0.85), "fisilti": (3.0, (0.85, 0.82, 1.0), 0.9)}


def isik_ayarla(sc, onceki, simdiki, u):
    """İki duygunun ışığı arasında yumuşak geçiş (u: 0 -> 1)."""
    a, b = ISIK.get(onceki, ISIK["normal"]), ISIK.get(simdiki, ISIK["normal"])
    u = _yumusak(max(0.0, min(1.0, u)))
    g = bpy.data.objects.get("gunes")
    ec, wc = (0.9, 0.45) if SINEMA[0] else (1.0, 1.0)      # sinema dış: güneşli, sıcak; belirgin gölge için ortam kısık
    if SINEMA[0] and _TUR[0] == "ic":     # iç mekân loş + sıcak pratik ışıklar; karakter (toon) yine parlak kalır
        ec, wc = 0.2, 0.12
    if SINEMA[0] and g is not None:
        try:
            g.data.use_shadow = _TUR[0] != "ic"       # iç mekânda duvar/tavan güneşi kesmesin
        except Exception:  # noqa: BLE001
            pass
    if g is not None:
        g.data.energy = (a[0] + (b[0] - a[0]) * u) * ec
        g.data.color = tuple(a[1][k] + (b[1][k] - a[1][k]) * u for k in range(3))
    try:
        sc.world.node_tree.nodes["Background"].inputs[1].default_value = (a[2] + (b[2] - a[2]) * u) * wc
    except Exception:  # noqa: BLE001
        pass


# hava / gün saati (yazarın sahne "hava"sı, sadece dış mekânda): duygu ışığının üstüne çarpan olarak biner.
# gunes: güneş gücü çarpanı, renk: güneş rengi, dunya: gökyüzü/ortam çarpanı, kisi: karakter (aydın, gölge) çarpanı,
# gain: tüm kare renk kazancı çarpanı
HAVA = {
    "gece": {"gunes": 0.2, "renk": (0.55, 0.66, 1.0), "dunya": 0.16,
             "kisi": ((0.66, 0.72, 0.95), (0.42, 0.48, 0.75)), "gain": (0.8, 0.88, 1.08),
             "gok": ((0.03, 0.06, 0.2, 1), (0.16, 0.22, 0.48, 1)),       # koyu lacivert tepe, ufukta mavi
             "pus": (7.0, 55.0, 0.0, 0.45, (0.08, 0.1, 0.22, 1.0))},     # gece pusu koyu: uzak ağaç/gök sütlü kalmasın
    "yagmur": {"gunes": 0.28, "renk": (0.78, 0.84, 0.95), "dunya": 0.42,
               "kisi": ((0.8, 0.84, 0.92), (0.62, 0.67, 0.82)), "gain": (0.84, 0.9, 0.98),
               "gok": ((0.3, 0.35, 0.45, 1), (0.56, 0.6, 0.68, 1))},       # bulutlu kurşuni gök
    "kar": {"gunes": 0.75, "renk": (0.9, 0.95, 1.0), "dunya": 0.95,
            "kisi": ((0.96, 0.98, 1.03), (0.84, 0.9, 1.02)), "gain": (0.97, 1.0, 1.07)},
    "sis": {"gunes": 0.35, "renk": (0.86, 0.89, 0.94), "dunya": 0.62,
            "kisi": ((0.9, 0.92, 0.96), (0.74, 0.79, 0.86)), "gain": (0.94, 0.97, 1.0),
            "gok": ((0.6, 0.63, 0.68, 1), (0.8, 0.82, 0.85, 1)),
            "pus": (3.0, 18.0, 0.0, 0.85, (0.76, 0.79, 0.83, 1.0))},       # karakterlerin hemen arkasında yoğunlaşan gri sis
    "gun_batimi": {"gunes": 0.9, "renk": (1.0, 0.52, 0.26), "dunya": 0.8,
                   "kisi": ((1.06, 0.9, 0.8), (0.86, 0.66, 0.72)), "gain": (1.08, 0.95, 0.86),
                   "gok": ((0.42, 0.26, 0.58, 1), (1.0, 0.56, 0.3, 1))},     # mor-lacivert tepe, turuncu ufuk
}
_GOK_ASIL = {}     # gökyüzü rampasının asıl renkleri (gün batımından sonra geri dönmek için)


def _gok_rengi(sc, renkler):
    """Gökyüzü rampasını verilen iki renge çeker; None ise asıl (gündüz) renklerine döndürür."""
    try:
        rmp = next(n for n in sc.world.node_tree.nodes if n.bl_idname == "ShaderNodeValToRGB")
    except Exception:  # noqa: BLE001
        return
    el = rmp.color_ramp.elements
    if "renk" not in _GOK_ASIL:
        _GOK_ASIL["renk"] = (tuple(el[0].color), tuple(el[1].color))
    hedef = tuple(tuple(r) for r in (renkler or _GOK_ASIL["renk"]))
    anahtar = (rmp.as_pointer() if hasattr(rmp, "as_pointer") else id(rmp), hedef)
    if _GOK_ASIL.get("son") == anahtar:    # renk değişmediyse dokunma: her karede yazmak gölgelendiriciyi
        return                             # baştan derletir, çizimi çok yavaşlatır
    _GOK_ASIL["son"] = anahtar
    for k in range(2):
        el[k].color = hedef[k]


# iç mekânda gece: pencereler lacivert, ışık sıcak lamba sarısı, oda loş (yazar "ev, gece" dediğinde)
IC_GECE = {"gunes": 0.18, "renk": (1.0, 0.76, 0.52), "dunya": 0.36,
           "kisi": ((1.0, 0.93, 0.84), (0.72, 0.68, 0.74)), "gain": (0.98, 0.88, 0.76)}
# iç mekânda yağmur: camlar gri-mavi, ışık soğuk ve kasvetli (dışarıda yağmur yağan odada konuşma)
IC_YAGMUR = {"gunes": 0.42, "renk": (0.74, 0.82, 0.96), "dunya": 0.6,
             "kisi": ((0.92, 0.95, 1.0), (0.8, 0.84, 0.92)), "gain": (0.93, 0.97, 1.04)}
IC_HAVA = {"gece": IC_GECE, "yagmur": IC_YAGMUR}
_PENCERE_ASIL = {}
_PENCERE_SON = [None]


_PENCERE_RENK = {"gece": ((22, 32, 66), 0.6, (34, 40, 66), 0.12),
                 "yagmur": ((96, 112, 132), 0.45, (88, 96, 110), 0.1)}


def _pencere_gece(gece):
    """Pencere camlarını gece laciverdine / yağmurlu griye çevirir, gündüze döndürür (değişmediyse dokunmaz).
    gece: None/False (gündüz), True ya da "gece", "yagmur"."""
    gece = "gece" if gece is True else (gece or None)
    if _PENCERE_SON[0] == gece:
        return
    _PENCERE_SON[0] = gece
    if gece:
        cr, ci, br, bi = _PENCERE_RENK[gece]
        cam_m, bina_m = mat(cr, 0.1, 0.0, ci), mat(br, 0.6, 0.0, bi)
    else:
        cam_m = bina_m = None
    for ob in bpy.data.objects:
        if not ob.name.startswith(("pcam", "uzakbina")) or not ob.material_slots:
            continue
        sl = ob.material_slots[0]
        if ob.name not in _PENCERE_ASIL:
            _PENCERE_ASIL[ob.name] = sl.material
        yeni = (cam_m if ob.name.startswith("pcam") else bina_m) if gece else _PENCERE_ASIL[ob.name]
        sl.material = yeni


_PUS_ASIL = (7.0, 55.0, 0.0, 0.5, (0.8, 0.84, 0.92, 1.0))
_PUS_SON = [None]


def _pus(sc, deger):
    """Derinlik sisinin uzaklığını/yoğunluğunu ayarlar (sis havası); None: her zamanki hafif pus. Değişince yazar."""
    deger = deger or _PUS_ASIL
    try:
        nt = sc.node_tree
        mr, mx = nt.nodes.get("sis_mr"), nt.nodes.get("sis_mx")
    except Exception:  # noqa: BLE001
        return
    if mr is None or mx is None:
        return
    anahtar = (mr.as_pointer() if hasattr(mr, "as_pointer") else id(mr), deger)
    if _PUS_SON[0] == anahtar:
        return
    _PUS_SON[0] = anahtar
    for k, v in enumerate(deger[:4]):
        mr.inputs[k + 1].default_value = v
    mx.inputs[2].default_value = deger[4]


def _gok_kamera_esitle(sc, tur):
    """Kameranın gördüğü gökyüzünün parlaklığı ortam ışığını izler (gece karanlık, üzüntüde soluk) ama dışarıda
    sinema ayarının kıstığı kadar sönük kalmaz: gök gri değil mavi görünür."""
    try:
        nodes = sc.world.node_tree.nodes
        gk, bg = nodes.get("GokKamera"), nodes.get("Background")
        if gk is None or bg is None:
            return
        gk.inputs[1].default_value = bg.inputs[1].default_value * (1.9 if SINEMA[0] and tur != "ic" else 1.0)
    except Exception:  # noqa: BLE001
        pass


def hava_uygula(sc, hava, tur):
    """Duygu ışığı kurulduktan sonra çağrılır (her karede): geceyi karartır, yağmurda bulutlu gri, karda soğuk beyaz."""
    try:
        _hava_uygula(sc, hava, tur)
    finally:
        _gok_kamera_esitle(sc, tur)


def _hava_uygula(sc, hava, tur):
    hv = HAVA.get(hava)
    _gok_rengi(sc, hv.get("gok") if hv is not None and tur != "ic" else None)
    _pus(sc, hv.get("pus") if hv is not None and tur != "ic" else None)
    ic_hv = IC_HAVA.get(hava) if tur == "ic" else None
    _pencere_gece(hava if ic_hv is not None else None)
    if tur == "ic":
        hv = ic_hv
    if hv is None:
        return
    g = bpy.data.objects.get("gunes")
    if g is not None:
        g.data.energy *= hv["gunes"]
        g.data.color = tuple(g.data.color[k] * 0.35 + hv["renk"][k] * 0.65 for k in range(3))
    try:
        bg = sc.world.node_tree.nodes["Background"].inputs[1]
        bg.default_value *= hv["dunya"]
    except Exception:  # noqa: BLE001
        pass
    ng = _TON_GRUP[0]
    if ng is not None:
        for k, ad in enumerate(("Aydin", "Golge")):
            v = ng.nodes[ad].outputs[0].default_value
            ng.nodes[ad].outputs[0].default_value = (*(v[i] * hv["kisi"][k][i] for i in range(3)), 1.0)
    try:
        cb = sc.node_tree.nodes.get("duygu_cb")
        if cb is not None:
            cb.gain = tuple(cb.gain[i] * hv["gain"][i] for i in range(3))
    except Exception:  # noqa: BLE001
        pass


def gece_pencereleri(O, tohum=0):
    """Gece sahnesi: bu sahnedeki binaların camlarının bir kısmı sarı yanar, vitrinler aydınlanır (şehir gecesi)."""
    import random as _r
    rng = _r.Random(tohum)
    sari = [mat((255, 205, 120), 0.3, 0.0, 1.6), mat((255, 225, 160), 0.3, 0.0, 1.3)]
    for ob in list(bpy.context.scene.objects):
        if not ob.name.startswith(("pcam", "vitrin")) or abs(ob.location.x - O.x) > ARALIK / 2:
            continue
        if ob.name.startswith("vitrin") or rng.random() < 0.55:
            _boya(ob, sari[rng.randrange(2)])


def hava_kur(cam, havalar):
    """Kameraya bağlı yağmur çizgileri / kar taneleri (gerekirse). Döner: {tür: [(nesne, x, y0, z, hız, faz)]}."""
    import random as _r
    out = {}
    rng = _r.Random(11)
    if "yagmur" in havalar:
        grp = bos("yagmur", (0, 0, 0), cam)
        ilk = silindir("damla_cizgi", (0, 0, -3), 0.006, 0.34, (205, 220, 240), grp,
                       don=(math.radians(90), 0, math.radians(8)), seg=6, isik=1.2)
        ps = []
        for i in range(380):
            ob = ilk if i == 0 else ilk.copy()
            if i:
                bpy.context.scene.collection.objects.link(ob)
            ps.append((ob, rng.uniform(-2.6, 2.6), rng.uniform(-4.5, 4.5), -rng.uniform(1.2, 8.0),
                       rng.uniform(8.0, 11.0), 0.0))
        out["yagmur"] = ps
    if "kar" in havalar:
        grp = bos("kar", (0, 0, 0), cam)
        ilk = kure("kar_tane", (0, 0, -3), 0.026, (252, 252, 255), grp, seg=8, isik=1.5)
        ps = []
        for i in range(280):
            ob = ilk if i == 0 else ilk.copy()
            if i:
                bpy.context.scene.collection.objects.link(ob)
            ob.scale = tuple(v * rng.uniform(0.6, 1.6) for v in ilk.scale) if i else ob.scale
            ps.append((ob, rng.uniform(-2.6, 2.6), rng.uniform(-4.5, 4.5), -rng.uniform(1.2, 8.0),
                       rng.uniform(0.45, 0.8), rng.uniform(0, 6.28)))
        out["kar"] = ps
    return out


def hava_oynat(hp, hava, tur, t):
    """Bu sahnenin havasındaki parçacıklar görünür ve düşer, ötekiler gizlenir (iç mekânda hiçbiri görünmez)."""
    for ad, ps in hp.items():
        gor = ad == hava and tur != "ic"
        for ob, x, y0, z, hiz, faz in ps:
            ob.hide_render = not gor
            if not gor:
                continue
            y = (y0 - hiz * t + 4.5) % 9.0 - 4.5
            if ad == "kar":
                x = x + 0.18 * math.sin(t * 0.9 + faz)
            else:
                x = x + 0.05 * y
            ob.location = (x, y, z)


# kamera stilleri: (sapma açısı başı, sonu [derece], uzaklık çarpanı başı, sonu, yükseklik başı, sonu, yana kayma başı, sonu)
STIL = {
    "itme":   (12, 4, 1.25, 0.82, 0.0, -0.1, 0.0, 0.0),
    "cekil":  (-8, -16, 0.85, 1.25, 0.1, 0.35, 0.0, 0.0),
    "yay_sag": (-28, 22, 1.0, 0.95, 0.05, 0.1, 0.0, 0.0),
    "yay_sol": (28, -22, 1.0, 0.95, 0.05, 0.1, 0.0, 0.0),
    "vinc":   (18, 8, 1.05, 1.15, -0.5, 1.3, 0.0, 0.0),
    "alcak":  (-22, -12, 1.0, 0.9, -0.85, -0.7, 0.0, 0.0),
    "kayma":  (30, 30, 1.0, 1.0, 0.0, 0.0, -0.9, 0.9),
    "kus":    (15, -12, 1.25, 1.1, 2.6, 2.1, 0.0, 0.0),
}
STIL_YAKIN = ["itme", "yay_sag", "alcak", "kayma", "yay_sol", "itme", "vinc"]
STIL_GENIS = ["yay_sol", "vinc", "kus", "kayma", "cekil", "yay_sag", "alcak"]


def kamera_stil(cam, hedef, mod, sira, u, ic):
    """Çekimin kamera hareketi: hedefin etrafında döner, yaklaşır/uzaklaşır, yükselir/alçalır, yana kayar."""
    liste = STIL_GENIS if mod in ("genis", "uzak") else STIL_YAKIN
    ad = liste[sira % len(liste)]
    if ic and ad == "kus" and mod == "uzak":
        ad = "vinc"
    a0, a1, d0, d1, z0, z1, k0, k1 = STIL[ad]
    u = _yumusak(max(0.0, min(1.0, u)))
    sinir = 22 if (ic and mod == "uzak") else 45       # iç mekânda uzak çekim duvarın dışına çıkmasın
    aci = math.radians(max(-sinir, min(sinir, a0 + (a1 - a0) * u)))
    gor = cam.location - hedef
    gor = Vector((gor.x * math.cos(aci) - gor.y * math.sin(aci), gor.x * math.sin(aci) + gor.y * math.cos(aci), gor.z))
    gor *= d0 + (d1 - d0) * u
    olc = 0.55 if mod in ("cok_yakin", "yakin_kayik") else 1.0
    gor.z += (z0 + (z1 - z0) * u) * olc
    kay = Vector(((k0 + (k1 - k0) * u) * olc, 0, 0))
    cam.location = hedef + gor + kay
    return hedef + kay * 0.6


def derinlik_sisi(sc, nt, son, rl):
    """Uzaktaki her şey hafif sise karışır: derinlik hissi (örnek videolardaki pus)."""
    try:
        bpy.context.view_layer.use_pass_z = True
    except Exception:  # noqa: BLE001
        pass
    try:
        z = rl.outputs.get("Depth") or rl.outputs.get("Z")
        mr = nt.nodes.new("CompositorNodeMapRange")
        mr.name = "sis_mr"
        mr.use_clamp = True
        for k, v in enumerate((None, 7.0, 55.0, 0.0, 0.5)):
            if v is not None:
                mr.inputs[k].default_value = v
        nt.links.new(z, mr.inputs[0])
        mx = nt.nodes.new("CompositorNodeMixRGB")
        mx.name = "sis_mx"
        mx.blend_type = "MIX"
        mx.inputs[2].default_value = (0.8, 0.84, 0.92, 1.0)
        nt.links.new(mr.outputs[0], mx.inputs[0])
        nt.links.new(son, mx.inputs[1])
        return mx.outputs[0]
    except Exception as e:  # noqa: BLE001
        print("SIS YOK", e, flush=True)
        return son


# ----------------------------------------------------------------------------------------------- SİNEMA mekân dolgusu
# Örnek videolarda arka plan dolu dolu (raf raf renkli eşya, afiş, sıcak lambalar) ama çok bulanık: göz
# karakterde kalır, sahne yine de zengin ve sıcak görünür. Buradaki eşyalar ucuz kutulardır; bulanıklık
# onları "detay" gibi gösterir. Küçük parlak lambalar bulanıklaşınca yuvarlak ışık topları (bokeh) olur.
_CANLI_RENK = [(214, 72, 60), (236, 176, 52), (64, 132, 196), (92, 168, 104), (226, 120, 150), (150, 96, 184),
               (240, 220, 190), (60, 180, 170), (230, 130, 60), (200, 50, 80)]


def _raf_dolu(O, x, y, gen, yuk, don_z, rnd, govde=(110, 78, 52), palet=None, kitap=False):
    """Renkli eşyayla tıka basa dolu raf (market rafı, kitaplık, kiler). palet: eşya renkleri (resmi yerlerde sade);
    kitap=True: kavanoz yok, ince uzun kitap / klasör sırtları."""
    kok = bos("raf", O + Vector((x, y, 0)))
    kok.rotation_euler = Euler((0, 0, don_z))
    kat = max(3, int(yuk / 0.48))
    kutu("rafarka", (0, 0.2, yuk / 2), (gen, 0.04, yuk), tuple(int(c * 0.7) for c in govde), kok, pah=0)
    for s in (-1, 1):
        kutu("rafyan", (s * gen / 2, 0, yuk / 2), (0.05, 0.45, yuk), govde, kok, pah=0.01)
    for i in range(kat):
        z = 0.12 + i * (yuk - 0.2) / kat
        kutu("rafkat", (0, 0, z), (gen, 0.45, 0.04), govde, kok, pah=0.01)
        xx = -gen / 2 + 0.06
        while xx < gen / 2 - 0.12:
            w = rnd.uniform(0.05, 0.09) if kitap else rnd.uniform(0.07, 0.2)
            h = rnd.uniform(0.24, 0.36) if kitap else rnd.uniform(0.15, 0.36)
            r = rnd.choice(palet or _CANLI_RENK)
            if not kitap and rnd.random() < 0.3:
                silindir("kavanoz", (xx + w / 2, -0.02, z + 0.02 + h / 2), w / 2, h, r, kok, seg=10)
            else:
                kutu("urun", (xx + w / 2, -0.02, z + 0.02 + h / 2), (w * 0.92, 0.3, h), r, kok, pah=0.01)
            xx += w + rnd.uniform(0.0, 0.03)
    return kok


def _isik_dizisi(O, x0, x1, y, z, rnd, renk=(255, 196, 120), adet=14):
    """Duvar boyunca sarkan küçük sıcak ampuller (bulanıkta ışık topları)."""
    for i in range(adet):
        u = i / (adet - 1)
        x = x0 + (x1 - x0) * u
        zz = z - 0.25 * math.sin(math.pi * ((u * 3) % 1.0))
        kure("ampul", O + Vector((x, y, zz)), 0.05, renk, isik=9.0, seg=10)


def _afis(O, x, y, z, gen, yuk, rnd, don_z=0.0):
    kok = bos("afis", O + Vector((x, y, z)))
    kok.rotation_euler = Euler((0, 0, don_z))
    kutu("afiszemin", (0, 0, 0), (gen, 0.03, yuk), rnd.choice(_CANLI_RENK), kok, pah=0)
    kutu("afisbant", (0, -0.02, yuk * 0.18), (gen * 0.8, 0.02, yuk * 0.14), (245, 240, 225), kok, pah=0)
    kure("afisdaire", (gen * 0.1, -0.02, -yuk * 0.12), min(gen, yuk) * 0.22, rnd.choice(_CANLI_RENK), kok, (1, 0.1, 1), seg=16)


def _sarkac_yap(ust, nesneler, faz=0.0):
    """Tavandan sarkan nesneleri üstteki bir mafsala bağla: her karede hafifçe salınsın."""
    pv = bos("sarkac", ust)
    bpy.context.view_layer.update()
    for ob in nesneler:
        if ob is None:
            continue
        mw = ob.matrix_world.copy()
        ob.parent = pv
        ob.matrix_parent_inverse = pv.matrix_world.inverted()
        ob.matrix_world = mw
    _CANLI["sarkac"].append((pv, faz))
    return pv


# yatakta oturan kişi: (x, y, yatak üstü z) ve bacaklarını örten yorganın rengi
YATAK_YERI = {"yatak_odasi": ((-1.5, 2.15, 0.7), (90, 120, 170)), "hastane": ((1.5, 2.2, 0.7), (160, 200, 222))}
YATAK_KALCA = 0.84          # karakter_sinema kalça yüksekliği: oturunca bacaklar yatay, gövde yatağa iner


def yatakta_pozu(c, t):
    """Yatakta doğrulmuş oturan kişi: bacaklar yorganın altında öne uzanır, sırtı hafif geride, başlığa yaslanır."""
    for pv, s_ in c.get("bacaklar", []):
        pv.rotation_euler = Euler((-1.42, 0, 0.04 * s_))
    k = c["kok"]
    k.rotation_euler.x -= 0.08
    k.location.z = c["yer0"].z + 0.006 * math.sin(t * 1.6)             # nefes alır gibi, ama yataktan kalkmaz


# arka plan dolgusu mekâna göre: hastanede market rafı ve ampul dizisi olmaz, okulda pano ve kitaplık olur...
DOLGU_STIL = {"ev": "sicak", "kafe": "sicak", "bar": "sicak", "sinema": "sicak", "tiyatro": "sicak",
              "hastane": "hastane", "ameliyathane": "hastane", "okul": "okul", "sinif": "okul",
              "ofis": "ofis", "banka": "ofis", "karakol": "ofis", "mutfak": "mutfak"}
_SADE_RENK = [(70, 90, 130), (150, 60, 55), (60, 110, 90), (190, 170, 120), (110, 100, 140), (90, 90, 95),
              (200, 195, 180), (130, 90, 60)]
_KLASOR_RENK = [(60, 90, 150), (200, 60, 55), (70, 140, 100), (230, 190, 70), (240, 240, 235), (90, 90, 100)]


def _pano(O, x, z, gen, yuk, rnd, y=2.86):
    """Mantar pano: üstünde iğnelenmiş kâğıtlar, notlar (okul, karakol, ofis duvarı)."""
    kutu("panocer", O + Vector((x, y, z)), (gen + 0.1, 0.04, yuk + 0.1), (120, 85, 55), pah=0.02)
    kutu("pano", O + Vector((x, y - 0.02, z)), (gen, 0.02, yuk), (190, 140, 90), pah=0, puruz=0.95)
    for _ in range(int(gen * yuk * 9)):
        w_, h_ = rnd.uniform(0.18, 0.34), rnd.uniform(0.2, 0.36)
        px, pz = rnd.uniform(x - gen / 2 + w_ / 2, x + gen / 2 - w_ / 2), rnd.uniform(z - yuk / 2 + h_ / 2, z + yuk / 2 - h_ / 2)
        c = rnd.choice([(250, 250, 245), (250, 250, 245), (250, 225, 110), (160, 210, 240), (250, 170, 180)])
        kutu("panokagit", O + Vector((px, y - 0.035, pz)), (w_, 0.006, h_), c, pah=0,
             don=(0, math.radians(rnd.uniform(-7, 7)), 0))
        kure("raptiye", O + Vector((px, y - 0.045, pz + h_ / 2 - 0.03)), 0.018, rnd.choice(_CANLI_RENK), seg=6)


def _ilac_dolabi(O, x, y, gen, yuk, don_z, rnd):
    """Beyaz, camlı dolap: içinde ilaç kutuları ve şişeler (hastane)."""
    kok = bos("ilacdolap", O + Vector((x, y, 0)))
    kok.rotation_euler = Euler((0, 0, don_z))
    kutu("dolapgovde", (0, 0.05, yuk / 2), (gen, 0.45, yuk), (238, 240, 240), kok, pah=0.02)
    kat = 4
    for i in range(kat):
        z = 0.5 + i * (yuk - 0.7) / kat
        kutu("dolaprafi", (0, -0.05, z), (gen - 0.1, 0.35, 0.03), (215, 220, 222), kok, pah=0)
        xx = -gen / 2 + 0.12
        while xx < gen / 2 - 0.15:
            w = rnd.uniform(0.08, 0.16)
            c = rnd.choice([(250, 250, 250), (120, 180, 220), (240, 240, 235), (230, 120, 110), (140, 200, 160)])
            if rnd.random() < 0.4:
                silindir("sise", (xx + w / 2, -0.08, z + 0.1), w / 2.6, 0.2, c, kok, seg=10, puruz=0.2)
            else:
                kutu("ilac", (xx + w / 2, -0.08, z + 0.08), (w * 0.9, 0.12, 0.15), c, kok, pah=0.005)
            xx += w + 0.02
    kutu("dolapcam", (0, -0.2, yuk / 2 + 0.15), (gen - 0.08, 0.02, yuk - 0.4), (200, 228, 240), kok, pah=0, puruz=0.05)
    return kok


def _haci_tabela(O, x, z, y=2.86):
    """Hastane duvarında beyaz üstüne kırmızı artı tabelası."""
    kutu("tabelazemin", O + Vector((x, y, z)), (0.7, 0.03, 0.7), (248, 248, 248), pah=0.03)
    kutu("arti1", O + Vector((x, y - 0.02, z)), (0.46, 0.01, 0.14), (210, 50, 50), pah=0)
    kutu("arti2", O + Vector((x, y - 0.02, z)), (0.14, 0.01, 0.46), (210, 50, 50), pah=0)


def _cerceve_belge(O, x, z, rnd, y=2.86):
    """İnce çerçeveli diploma / belge (ofis, banka, karakol)."""
    kutu("belgecer", O + Vector((x, y, z)), (0.62, 0.03, 0.46), rnd.choice([(40, 40, 45), (150, 110, 60)]), pah=0.01)
    kutu("belge", O + Vector((x, y - 0.02, z)), (0.52, 0.01, 0.36), (248, 244, 232), pah=0)
    kutu("belgemuhur", O + Vector((x + 0.15, y - 0.03, z - 0.09)), (0.08, 0.005, 0.08), (200, 160, 60), pah=0)


DOLU_MEKAN = {"yatak_odasi", "malikane", "restoran", "mahkeme", "dugun", "market", "kuyumcu", "galeri", "otel", "spor", "kuafor"}
SADE_MEKAN = {"asansor", "metro", "cezaevi"}          # dar kabin: raf, afiş, sarkan lamba eklenmez


def sinema_dolgu(O, mekan, tur, tohum=1):
    """İç mekânın arka ve yan duvarlarını doldurur; sıcak pratik ışıklar ekler."""
    import random
    rnd = random.Random(tohum)
    if tur != "ic":
        if mekan in ("orman", "koy", "plaj", "insaat", "mezarlik", "cati", "yol", "istasyon"):     # doğada / çatıda (kendi dizisi var) ampul dizisi olmaz
            return
        for i in range(3):     # dışarıda: sokak boyunca asılı ampul dizileri
            _isik_dizisi(O, -7, 7, 6 + i * 3.5, 3.6 + i * 0.3, rnd, adet=18)
        return
    if mekan in SADE_MEKAN:
        return
    stil = DOLGU_STIL.get(mekan, "notr")
    # arka duvar (y≈2.6): mekâna uygun dolgu (kendi arka duvarı dolu olan mekânlarda atlanır: üst üste binmesin)
    if mekan not in DOLU_MEKAN:
        if stil in ("sicak", "mutfak"):          # ev, kafe, sinema: renkli raflar, afiş, sıcak ampul dizisi
            for x in (-4.6, 4.4):
                _raf_dolu(O, x + rnd.uniform(-0.3, 0.3), 2.55, 2.2, 2.6, 0.0, rnd, kitap=(mekan == "ev"))
            for x in (-2.2, 2.6):
                _afis(O, x, 2.86, 3.3, 0.8, 1.1, rnd)
            if stil == "sicak":
                _isik_dizisi(O, -6.5, 6.5, 2.75, 4.4, rnd, adet=22)
        elif stil == "hastane":                  # beyaz camlı ilaç dolapları, artı tabelası, bilgi panosu
            for x in (-4.6, 4.4):
                _ilac_dolabi(O, x + rnd.uniform(-0.2, 0.2), 2.5, 1.8, 2.3, 0.0, rnd)
            _haci_tabela(O, -2.2, 3.4)
            _pano(O, 2.6, 2.6, 1.2, 0.9, rnd)
        elif stil == "okul":                     # kitaplık, mantar pano, renkli harf şeridi
            _raf_dolu(O, -4.6, 2.55, 2.2, 2.4, 0.0, rnd, govde=(150, 110, 70), palet=_SADE_RENK, kitap=True)
            _pano(O, 4.4, 2.3, 1.9, 1.2, rnd)
            for i in range(16):
                kutu("harf", O + Vector((-3.4 + i * 0.45, 2.86, 4.1)), (0.34, 0.02, 0.34),
                     _CANLI_RENK[i % len(_CANLI_RENK)], pah=0.02)
        else:                                    # ofis, banka, karakol ve diğerleri: klasör rafı, belgeler
            for x in (-4.6, 4.4):
                _raf_dolu(O, x + rnd.uniform(-0.3, 0.3), 2.55, 2.2, 2.6, 0.0, rnd, govde=(95, 100, 110),
                          palet=_KLASOR_RENK if stil == "ofis" else _SADE_RENK, kitap=True)
            for x in (-2.2, 2.6):
                if stil == "ofis":
                    _cerceve_belge(O, x, 3.3, rnd)
                else:
                    _afis(O, x, 2.86, 3.3, 0.8, 1.1, rnd)
            if mekan == "karakol":
                _pano(O, 0.2, 3.6, 1.6, 0.8, rnd)
    # yan duvarlar: kameranın 3/4 açıda gördüğü yerler
    for s in (-1, 1):
        if mekan == "malikane":           # malikânede raf yerine altın çerçeveli tablolar
            for y in (1.0, -1.6):
                k_ = bos("yantablo", O + Vector((s * 6.85, y, 3.0)))
                k_.rotation_euler = (0, 0, -s * math.pi / 2)
                kutu("ytcer", (0, 0, 0), (1.2, 0.06, 1.5), (215, 175, 80), k_, pah=0.05, metal=0.6, puruz=0.3)
                kutu("ytresim", (0, -0.03, 0), (0.95, 0.02, 1.25), rnd.choice([(70, 100, 80), (90, 80, 120),
                                                                              (130, 95, 60)]), k_, pah=0)
            continue
        for i, y in enumerate((1.0, -1.6)):
            if stil == "hastane":
                _ilac_dolabi(O, s * 6.55, y, 1.8, 2.2, -s * math.pi / 2, rnd)
            elif stil in ("sicak", "mutfak"):
                _raf_dolu(O, s * 6.55, y, 2.4, 2.4 - 0.3 * i, -s * math.pi / 2, rnd)
            else:
                _raf_dolu(O, s * 6.55, y, 2.4, 2.4 - 0.3 * i, -s * math.pi / 2, rnd, govde=(95, 100, 110),
                          palet=_KLASOR_RENK if stil == "ofis" else _SADE_RENK, kitap=True)
        if stil in ("sicak", "mutfak"):
            _afis(O, s * 6.85, -3.8, 2.4, 1.0, 1.3, rnd, -s * math.pi / 2)
    resmi = stil in ("hastane", "okul", "ofis")
    # tavandan sarkan sıcak lambalar + ışık havuzları (resmi yerlerde sarkan lamba yok, ışık beyaz)
    for x, y in (() if mekan in ("malikane", "restoran") or resmi else ((-2.5, 0.8), (2.5, 0.2), (0.0, -2.5))):
        a_ = silindir("lambakablo", O + Vector((x, y, 5.4)), 0.01, 2.2, (30, 30, 30))
        b_ = silindir("lambasapka", O + Vector((x, y, 4.25)), 0.32, 0.3, (40, 50, 45), r2=0.06)
        c_ = kure("lambaampul", O + Vector((x, y, 4.08)), 0.11, (255, 210, 150), isik=12.0, seg=12)
        _sarkac_yap(O + Vector((x, y, 6.5)), (a_, b_, c_), x * 1.3 + y)
    for x, y, z, e in ((-3.5, 1.8, 3.2, 260), (3.8, 1.6, 3.0, 220), (0, -3.0, 3.6, 160)):
        nk = bpy.data.lights.new("pratik", "POINT")
        nk.energy = e * (0.8 if resmi else 1.0)
        nk.color = (1.0, 0.93, 0.85) if resmi else (1.0, 0.7, 0.42)
        nk.shadow_soft_size = 0.6
        ob = bpy.data.objects.new("pratik", nk)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = O + Vector((x, y, z))


# ----------------------------------------------------------------------------------------------- SİNEMA kamerası
def kadraj_bas_payi(cam, odak, mod):
    """Yakın planda kafanın (ve şapkanın) tepesi kadrajın üstünden taşmasın: taşıyorsa kamerayı biraz yukarı
    kaldırır (en çok ~8 derece; çok yakın planda ~6). Şapka kesilince aynı kişi başka biri gibi görünüyordu."""
    if odak is None or mod in ("uzak", "genis") or odak.get("kafa") is None:
        return
    sinir = math.radians(6 if mod == "cok_yakin" else 8)
    try:
        from bpy_extras.object_utils import world_to_camera_view
        sc = bpy.context.scene
        tepe = Vector((0, 0, float(odak.get("ust", KAFA_R + 0.06))))
        toplam = 0.0
        for _ in range(6):      # sürekli (eşiksiz) düzeltme: kamera kayarken kadraj zıplamasın
            bpy.context.view_layer.update()
            v = world_to_camera_view(sc, cam, odak["kafa"].matrix_world @ tepe)
            if v.z <= 0 or v.y <= 0.93 or not (-0.05 < v.x < 1.05) or toplam >= sinir - 1e-6:
                return
            adim = min(sinir - toplam, (v.y - 0.93) * 0.6)
            cam.rotation_euler.rotate_axis("X", adim)      # yerel X: kamera yukarı bakar
            toplam += adim
    except Exception as e:  # noqa: BLE001
        print("KADRAJ HATASI", e, flush=True)


def kamera_sinema(cam, cam_d, sh, cek, ks, odak, t, cdt, c_sure):
    """Sinematik çekim: yakın planda yüz kadrajın üst üçte birinde, 3/4 açı, çok sığ alan derinliği (arka plan
    bulanık); karşıda biri varsa omuz üstü (önde bulanık kafa). Kamera çekim boyunca yavaşça içeri kayar."""
    O = sh["O"]
    mod = cek.get("mod", "genis")
    u = _yumusak(min(1.0, cdt / max(1.5, c_sure)))
    sira = int(cek.get("bas", 0) * 7 + cek.get("sahne", 0) * 3)
    yan = 1 if sira % 2 else -1
    el = Vector((math.sin(t * 0.61) * 0.012 + math.sin(t * 1.37) * 0.005, 0,
                 math.sin(t * 0.83 + 1) * 0.01 + math.sin(t * 1.9) * 0.004))
    if odak is None or not ks:
        hedef = O + Vector((0, 0, 1.2))
        cam.location = hedef + Vector((0, -7, 0.3))
        cam_d.lens, cam_d.dof.aperture_fstop = 24, 4.0
        _bak(cam, hedef)
        return hedef

    def kafa(c):     # karakterin o anki yeri (giriş yürüyüşünde de kadrajda kalsın)
        kl = c["kok"].location if c.get("kok") is not None else Vector((c["x"], 0, 0))
        return O + Vector((kl.x, kl.y, c["kafa_z"] * c["olcek"]))
    k = kafa(odak)
    diger = [c for c in ks if c is not odak]
    if mod in ("uzak", "genis"):
        cx = sum(c["x"] for c in ks) / len(ks)
        hedef = O + Vector((cx, 0.6, 1.5))
        if mod == "uzak":
            lens, d, z, f = 20, 7.5 - 0.6 * u, 1.2, 5.6
        else:       # göz hizasının altından, duvar ve eşyalar kadrajı doldursun (boş zemin az görünsün)
            lens, d, z, f = 24, 4.7 - 0.45 * u, -0.35, 1.4
            if sh.get("mekan") == "sinema":
                d, z, hedef = d + 1.6, 1.9, hedef + Vector((0, 0.4, -0.35))   # salonda yukarıdan: koltuk sıraları görünsün
        aci = math.radians(yan * (24 - 10 * u))
        cam.location = hedef + Vector((math.sin(aci) * d, -math.cos(aci) * d, z)) + el
        cam_d.lens, cam_d.dof.aperture_fstop = lens, f
        _bak(cam, hedef)
        cam_d.dof.focus_distance = (k - cam.location).length
        return k
    if mod == "yakin_kayik" and diger:     # omuz üstü: dinleyenin arkasından konuşana
        o = kafa(diger[0])
        yon = (k - o)
        yon.z = 0
        yon.normalize()
        sag = Vector((-yon.y, yon.x, 0))
        if sag.y > 0:            # kamera hep karakterlerin önünde (yüzlerin gördüğü tarafta) kalsın
            sag = -sag
        cam.location = o - yon * (1.5 + 0.15 * (1 - u)) + sag * 1.05 + Vector((0, 0, 0.1)) + el
        hedef = k + Vector((0, 0, -0.45)) + sag * 0.35
        cam_d.lens, cam_d.dof.aperture_fstop = 30, 0.6
        _bak(cam, hedef)
        cam_d.dof.focus_distance = (k - cam.location).length
        return k
    # yakın / çok yakın: 3/4 açı, yüz kadrajın üstünde, karşıdaki tarafa bakar
    if diger:
        yan = 1 if diger[0]["x"] > odak["x"] else -1
    if mod == "cok_yakin":       # H: kadrajın kafa hizasındaki dünya yüksekliği (küçüldükçe yüz büyür)
        lens, H, aci_d, alc, f = 28, 1.8 - 0.15 * u, 14, -0.04, 0.45
    else:
        lens, H, aci_d, alc, f = 32, 2.6 - 0.2 * u, 26, -0.12, 0.6
    ust = 0.0
    if sh.get("fikir") and sh["fikir"].get("kisi") is odak:   # kafanın üstündeki fikir ampulü kadraja sığsın
        H, ust = H + 0.5, 0.3
    d = H * lens / 24.0
    # açı çeşidi: aynı göz hizası çekim üst üste gelmesin (biri alttan, biri hafif üstten bakar)
    alc += (0.0, -0.34, 0.22)[sira % 3] * H / 2.4
    # karakterin o an baktığı yön (kok dönüşü): kamera yüzün gördüğü tarafta, bakış ile tam ön arasında
    bakis = odak["kok"].rotation_euler.z if odak.get("kok") is not None else 0.0
    aci = bakis * 0.55 + math.radians(yan * (aci_d - 16) + yan * 5 * (u - 0.5))
    goz = k + Vector((math.sin(aci) * d, -math.cos(aci) * d, alc))
    cam.location = goz + el
    hedef = k + Vector((0, 0, -0.2 * H + ust))  # kafa üst üçte birde kalsın
    cam_d.lens, cam_d.dof.aperture_fstop = lens, f
    _bak(cam, hedef)
    cam_d.dof.focus_distance = (k - cam.location).length - 0.35
    return k


def ic_anahtar_isik(O):
    """İç mekân: oyuncuların üstünde sıcak, yumuşak bir 'stüdyo' ışığı (soldan-önden-yukarıdan) + sağ arkadan
    sıcak vuruş. Loş oda kalır ama yüzler ve kıyafetler örneklerdeki gibi parlak, gölgeler yumuşak olur."""
    def alan(ad, yer, hedef, guc, boy, renk):
        L = bpy.data.lights.new(ad, "AREA")
        L.energy, L.size, L.color = guc, boy, renk
        try:
            L.shape = "DISK"
        except Exception:  # noqa: BLE001
            pass
        ob = bpy.data.objects.new(ad, L)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = O + Vector(yer)
        ob.rotation_euler = (O + Vector(hedef) - ob.location).to_track_quat("-Z", "Y").to_euler()
        return ob
    alan("anahtar", (-2.6, -3.4, 3.9), (0.2, 0.0, 1.5), 420.0, 3.2, (1.0, 0.84, 0.66))
    alan("vurus", (2.8, 2.2, 3.2), (0.0, 0.0, 1.6), 160.0, 1.6, (1.0, 0.72, 0.45))


def isik_sinema(sc, tur):
    """Belirgin ana ışık (yüzün bir yanı aydınlık, öbür yanı gölgeli) + arkadan soğuk kenar ışığı + kısık ortam."""
    for ob in list(sc.collection.objects):
        if ob.type == "LIGHT" and ob.name.startswith(("gunes", "dolgu")):
            if ob.name.startswith("gunes"):
                if tur == "ic":           # iç mekânda duvar/tavan güneşi kesmesin: karakter yüzü net iki tonlu kalsın
                    try:
                        ob.data.use_shadow = False
                    except Exception:  # noqa: BLE001
                        pass
                ob.data.energy = 1.6 if tur == "ic" else 4.2
                ob.data.color = (1.0, 0.88, 0.72)
                # ışık kameranın olduğu önden, hafif yandan ve yukarıdan: birbirine dönük iki kişinin de yüzü aydınlık,
                # kafanın arka yanında hilal gölge kalır
                ob.rotation_euler = Euler((math.radians(57), 0, math.radians(-18)))
            else:
                ob.data.energy = 0.0
    kenar = bpy.data.lights.new("kenar", "SUN")
    kenar.energy = 2.0
    kenar.color = (0.65, 0.8, 1.0)
    try:
        kenar.use_shadow = False
    except Exception:  # noqa: BLE001
        pass
    k = bpy.data.objects.new("kenar", kenar)
    sc.collection.objects.link(k)
    k.rotation_euler = Euler((math.radians(-60), 0, math.radians(20)))
    try:
        sc.world.node_tree.nodes.get("Background").inputs[1].default_value = 0.3 if tur == "ic" else 0.8
    except Exception:  # noqa: BLE001
        pass


def calistir(plan, cikti):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    W, H = int(plan.get("w", 540)), int(plan.get("h", 960))
    sc.render.resolution_x, sc.render.resolution_y = W, H
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.quality = 93
    sc.render.film_transparent = False
    _motor(sc, int(plan.get("ornek", 16)))
    ortam_isik(sc)
    SIS[0] = bool(plan.get("sis", True))
    SINEMA[0] = plan.get("gorunum") == "sinema"
    canli = plan.get("canli", True)
    if plan.get("sinema", True):
        sinema_son_islem(sc)
    fps = float(plan.get("fps", 30))
    tarifler = plan["karakterler"]
    sahneler = []
    for i, sh in enumerate(plan["sahneler"]):
        O = Vector((i * ARALIK, 0, 0))
        kok = bos(f"sahne{i}", O)
        tur = mekan_kur(sh.get("yer", "sokak"), O)
        try:
            mekan_esyalari(O, plan.get("yerlesim") or {}, plan.get("varliklar") or {})
        except Exception as e:  # noqa: BLE001
            print("ESYA HATASI", e, flush=True)
        if SINEMA[0]:
            try:
                sinema_dolgu(O, _SON_MEKAN[0], tur, i * 17 + 3)
            except Exception as e:  # noqa: BLE001
                print("DOLGU HATASI", e, flush=True)
            try:
                if tur == "ic":
                    ic_anahtar_isik(O)
            except Exception as e:  # noqa: BLE001
                print("ISIK HATASI", e, flush=True)
        if sh.get("hava") == "gece" and tur != "ic":
            try:
                gece_pencereleri(O, i * 13 + 5)
            except Exception as e:  # noqa: BLE001
                print("GECE HATASI", e, flush=True)
        hayat = None
        if canli:
            try:
                hayat = hayat_kur(O, _SON_MEKAN[0], tur, i * 31 + 7, sh.get("kalabalik"))
            except Exception as e:  # noqa: BLE001
                print("HAYAT HATASI", e, flush=True)
        _CANLI["bez"].clear()
        _CANLI["bulut"].clear()
        kisiler = sh.get("kisiler", [])
        n = len(kisiler)
        ks = []
        yatak = YATAK_YERI.get(_SON_MEKAN[0])
        yatan = None
        for j, k in enumerate(kisiler):
            x = (k.get("x", 0.5 if n == 1 else (0.3 if j == 0 else 0.7)) - 0.5) * 3.3
            don = 0.0 if n == 1 else (-0.32 if x < 0 else 0.32)
            if SINEMA[0] and n > 1:       # sinema: iki kişi birbirine dönük (omuz üstü çekim yüzü görsün)
                don = 0.7 if x < 0 else -0.7
            olc = float(k.get("olcek", 1.0))
            if tarifler.get(k["id"], {}).get("yas") == "cocuk":     # çocuk: yetişkinin yaklaşık 3/4 boyu
                olc *= 0.74
            tarif_k = tarifler.get(k["id"], {})
            if sh.get("hava") == "kar" and tur != "ic" and SINEMA[0] and not tarif_k.get("atki"):
                import zlib as _z                       # karda dışarıda herkes atkılı (kişiye özgü renk)
                tarif_k = dict(tarif_k, atki=[(160, 35, 45), (40, 70, 140), (230, 180, 40), (50, 120, 80),
                                              (120, 50, 120)][_z.crc32(k["id"].encode()) % 5])
                if "sapka" not in tarif_k and not tarif_k.get("esarp") and tarif_k.get("sac_tip") != "afro":
                    tarif_k = dict(tarif_k, sapka="bere", sapka_renk=list(tarif_k["atki"]))   # atkıyla takım bere
            if k.get("yarali"):                         # bu sahnede yaralı: yara bandı + morluk (yalnız bu sahne)
                tarif_k = dict(tarif_k, yarali=True)
            yatakta = bool(k.get("yatakta")) and yatak is not None and yatan is None and SINEMA[0]
            if yatakta:
                x, don = yatak[0][0], 0.0
                if tarif_k.get("baston"):               # yatakta baston battaniyeden dışarı çıkmasın
                    tarif_k = dict(tarif_k, baston=False)
            c = karakter(f"s{i}_{k['id']}", tarif_k, k.get("ifade", "normal"),
                         (x, 0, 0), kok, olc, don)
            c.setdefault("kafa_z", KAFA_Z)
            if yatakta:                                 # yatakta doğrulmuş oturur: kalça yatak üstünde
                bx, by, bz = yatak[0]
                c["kok"].location = Vector((bx, by, bz - YATAK_KALCA * olc))
                c["kafa_z"] += (bz - YATAK_KALCA * olc) / olc
                c["yatakta"] = True
                yatan = c
            c["id"] = k["id"]
            c["x"] = x
            c["olcek"] = olc
            c["ifade"] = k.get("ifade", "normal")
            c["don"] = don
            c["yer0"] = c["kok"].location.copy()
            c["giris_yon"] = 1 if x <= 0 else -1
            onceki = plan["sahneler"][i - 1] if i > 0 else None
            c["giris"] = (onceki is None or onceki.get("yer") != sh.get("yer")
                          or all(kk.get("id") != k["id"] for kk in onceki.get("kisiler", [])))
            ks.append(c)
        if yatan is not None:                           # ayaktakiler yatağın odaya bakan yanında durur, yatana döner
            bx, by, bz = yatak[0]
            taraf = 1 if bx <= 0 else -1
            for m, c in enumerate(d for d in ks if d is not yatan):
                nx = bx + taraf * (1.45 + 1.1 * m)
                c["kok"].location.x, c["kok"].location.y = nx, 0.55
                c["x"] = nx
                c["don"] = -taraf * 0.75
                c["kok"].rotation_euler.z = c["don"]
                c["yer0"] = c["kok"].location.copy()
                c["giris_yon"] = taraf
            yatan["giris"] = False
            yatan["yer0"] = yatan["kok"].location.copy()
            kutu("yatakyorgan", O + Vector((bx, by - 0.68, bz + 0.06)), (1.02, 1.42, 0.24), yatak[1], pah=0.09,
                 puruz=0.9, doku=0.15)
        for c in ks:
            diger = [d for d in ks if d is not c]
            c["karsi_x"] = diger[0]["x"] if diger else None
            c["konusan_mi"] = sh.get("konusan") is not None and c["id"] == sh.get("konusan")
        hy = None
        if sh.get("hayvan") in HAYVANLAR:
            try:
                yer_h, yon_h = hayvan_konum(ks)
                hy = hayvan(sh["hayvan"], yer_h, kok, yon_h)
            except Exception as e:  # noqa: BLE001
                print("HAYVAN HATASI", e, flush=True)
        es = None
        if sh.get("hareket") == "telefon_konusma":
            sh["nesne"] = "telefon"                     # telefonla konuşan kişinin elinde telefon olsun
        if sh.get("hareket") == "saat_bakma" and ks:     # sabırsızın sol bileğinde kol saati
            try:
                kol_saati_kur(_saat_kisi(ks))
            except Exception as e:  # noqa: BLE001
                print("SAAT HATASI", e, flush=True)
        if sh.get("hareket") == "selfie" and ks:
            sh["nesne"] = "telefon"                     # selfie çeken telefonu kaldırır
            ks[0]["selfieci"] = True
        if sh.get("hareket") == "teklif" and len(ks) >= 2:
            sh["nesne"] = "yuzuk"                       # teklif eden yüzük kutusunu uzatır
            ks[0]["teklif_eden"] = True
        if sh.get("nesne") and ks:
            hedef = next((c for c in ks if c["id"] == sh.get("konusan")), ks[0])
            if sh.get("hareket") == "teklif" and len(ks) >= 2:
                hedef = ks[0]
            if sh.get("hareket") == "selfie":
                hedef = ks[0]
            es = esya(sh["nesne"], hedef["kok"])
            if sh.get("hareket") == "selfie":           # telefon çekenin sağ elinde dursun (kolla birlikte kalksın)
                digx = [x["x"] for x in ks if x is not hedef]
                hedef["selfie_kol"] = -1 if digx and sum(digx) / len(digx) > hedef["x"] else 1   # dış koluyla çeker
                for pv_, s_ in hedef.get("kollar", []):
                    if s_ == hedef["selfie_kol"] and _DIRSEK.get(pv_.name) is not None:
                        es.parent = _DIRSEK[pv_.name]
                        es.location = (0.0, -0.01, -0.33)
            if sh.get("hareket") == "selfie":           # selfie flaşı: telefonun ekranında beyaz parlama + yüzlere ışık
                kure("selfieflasp", Vector((0, 0.03, 0.12)), 0.05, (255, 255, 255), ebeveyn=es, seg=16, isik=6.0)
                fl = bpy.data.lights.new("selfieflas", "POINT")
                fl.energy = 0
                fl.color = (1.0, 0.98, 0.95)
                fl.shadow_soft_size = 0.3
                fo = bpy.data.objects.new("selfieflas", fl)
                bpy.context.scene.collection.objects.link(fo)
                fo.parent = es
                fo.location = (0, 0.25, 0.12)
                for ob in es.children:
                    if ob.name.startswith("selfieflasp"):
                        ob.scale = (0, 0, 0)
        konf = []
        if sh.get("hareket") in KONFETI_HAREKET and ks:
            try:
                konf = konfeti_kur(O, ks, i * 7 + 1)
            except Exception as e:  # noqa: BLE001
                print("KONFETI HATASI", e, flush=True)
        fk = None
        if sh.get("hareket") == "fikir" and ks:
            try:
                fk = fikir_ampul_kur(_fikir_kisi(ks))
            except Exception as e:  # noqa: BLE001
                print("FIKIR HATASI", e, flush=True)
        if sh.get("hareket") == "kalp_kirilmasi" and ks:   # kalbi kırılanın başı üstünde çatlayıp ikiye ayrılan kalp
            try:
                fk = kalp_ikon_kur(_kalp_kisi(ks))
            except Exception as e:  # noqa: BLE001
                print("KALP HATASI", e, flush=True)
        if sh.get("hareket") == "saat_bakma" and ks:    # sabırsızın başı üstünde dönen ibreli çalar saat
            try:
                fk = saat_ikon_kur(_saat_kisi(ks))
            except Exception as e:  # noqa: BLE001
                print("SAAT HATASI", e, flush=True)
        sahneler.append({"O": O, "kisiler": ks, "tur": tur, "esya": es, "mekan": _SON_MEKAN[0], "konfeti": konf,
                         "fikir": fk,
                         "bas": sh["bas"], "bit": sh["bit"], "agiz": sh.get("agiz", {}),
                         "anlatim": sh.get("anlatim", {}), "jestler": sh.get("jestler", {}), "esya_t": sh.get("esya_t", 0.5),
                         "duygu": sh.get("duygu", "normal"), "hayat": hayat, "hareket": sh.get("hareket"),
                         "hava": sh.get("hava"), "hayvan": hy, "nesne": sh.get("nesne")})
    if SINEMA[0]:
        isik_sinema(sc, sahneler[0]["tur"] if sahneler else "dis")
    cam_d = bpy.data.cameras.new("kamera")
    cam = bpy.data.objects.new("kamera", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam_d.sensor_fit = "VERTICAL"
    cam_d.sensor_height = 24
    cam_d.dof.use_dof = True
    cam_d.clip_end = 200

    on_plan = bos("on_plan", (0, 0, 0))
    on_plan.parent = cam
    for i, (x, y, r) in enumerate(((0.0, 0.0, 0.16), (0.12, 0.1, 0.12), (-0.05, 0.16, 0.11), (0.18, -0.08, 0.1),
                                   (0.06, -0.15, 0.09))):
        kure("onyaprak", Vector((x, y, 0)), r, (34 + i * 4, 62 + i * 5, 40), on_plan, olcek=(1.0, 0.7, 0.35), seg=10)
    silindir("ondal", Vector((-0.1, 0.0, 0)), 0.012, 0.5, (60, 45, 32), on_plan, don=(0, math.radians(80), math.radians(20)))
    try:
        hava_p = hava_kur(cam, {sh.get("hava") for sh in sahneler})
    except Exception as e:  # noqa: BLE001
        print("HAVA HATASI", e, flush=True)
        hava_p = {}
    cekimler = sorted(plan["cekimler"], key=lambda c: c["bas"])
    kareler = plan.get("kareler") or list(range(int(plan["kare_sayisi"])))
    os.makedirs(cikti, exist_ok=True)
    bas_zaman = time.time()
    devam = bool(plan.get("devam"))
    kart_yazildi = False
    def _kare(sayac, f):          # f. karenin sahnesini kur (kişiler, ışık, kamera); çizmez
            t = f / fps
            cek = max((c for c in cekimler if c["bas"] <= t + 1e-6), key=lambda c: c["bas"], default=cekimler[0])
            _MOD[0] = cek.get("mod", "genis")
            sh = sahneler[min(cek["sahne"], len(sahneler) - 1)]
            cdt = t - cek["bas"]
            ci = cekimler.index(cek)
            c_sure = max(0.6, (cekimler[ci + 1]["bas"] if ci + 1 < len(cekimler) else sh["bit"]) - cek["bas"])
            si = sahneler.index(sh)
            if canli:
                if sh["hayat"] is not None:
                    try:
                        hayat_oynat(sh["hayat"], t)
                    except Exception as e:  # noqa: BLE001
                        print("HAYAT HATASI", e, flush=True)
                _TUR[0] = sh["tur"]
                onceki = sahneler[si - 1]["duygu"] if si > 0 else sh["duygu"]
                isik_ayarla(sc, onceki, sh["duygu"], (t - sh["bas"]) / 0.6)
                karakter_ton(onceki, sh["duygu"], (t - sh["bas"]) / 0.6)
                if SINEMA[0]:
                    sahne_ton(sc, onceki, sh["duygu"], (t - sh["bas"]) / 0.6)
                hava_uygula(sc, sh["hava"], sh["tur"])
            if hava_p:
                hava_oynat(hava_p, sh["hava"], sh["tur"], t)
            dt = t - sh["bas"]
            ks = sh["kisiler"]
            O = sh["O"]
            # --- karakter canlılığı + BEDEN DİLİ (kollar, zıplama, dönme, göz kırpma, ağız)
            konusan = [c for c in ks if any(a <= t <= b for a, b in sh["agiz"].get(c["id"], []))]
            for j, c in enumerate(ks):
                anl = sh["anlatim"].get(c["id"], [])
                canlandir(c, j, t, dt, c in konusan, konusan, sh["agiz"].get(c["id"], []) or anl,
                          anlatiyor=any(a <= t <= b + 0.3 for a, b in anl), jestler=sh["jestler"].get(c["id"], []))
            if sh.get("hareket"):
                hareket_uygula(sh["hareket"], ks, t, dt, sh["bit"] - sh["bas"])
            if sh.get("konfeti"):
                konfeti_oynat(sh["konfeti"], dt, KONFETI_HAREKET.get(sh.get("hareket"), 0.5))
            if sh.get("fikir"):
                fikir_oynat(sh["fikir"], dt, t)
            if sh.get("hareket") in TREN_KALKIS and sh.get("hayat") and sh["hayat"].get("tren"):
                tren_oynat(sh["hayat"]["tren"], dt)
            for c in ks:
                if c.get("yatakta"):
                    yatakta_pozu(c, t)
            if sh.get("hareket") == "telefon_konusma" and sh["esya"] is not None:
                telefon_kulakta(sh["esya"], ks, t, dt)
            if sh.get("hareket") == "selfie" and sh["esya"] is not None:
                selfie_cek(sh["esya"], ks, t, dt)
            if sh.get("hareket") == "teklif" and sh["esya"] is not None:
                teklif_yuzuk(sh["esya"], ks, t, dt)
            if sh.get("nesne") == "koli" and sh["esya"] is not None and sh.get("hareket") != "telefon_konusma":
                koli_tasi(sh["esya"], ks, t, dt)
            if sh.get("nesne") == "bebek" and sh["esya"] is not None and sh.get("hareket") != "telefon_konusma":
                bebek_tasi(sh["esya"], ks, t, dt)
            if sh["esya"] is not None:
                u = max(0.0, min(1.0, (dt - sh["esya_t"]) / 0.25))
                s = 0.0 if u <= 0 else (1 - (1 - u) ** 3) * (1 + 0.15 * math.sin(u * math.pi))
                sh["esya"].scale = (s, s, s)
            # --- kamera
            if SINEMA[0]:
                odak = ks[min(cek.get("odak", 0), len(ks) - 1)] if ks else None
                if cek.get("konusan") is not None:
                    odak = next((c for c in ks if c["id"] == cek["konusan"]), odak)
                elif ks and sh.get("hareket") in TEK_OYUNCU:     # anlatımda kamera hareketi yapanı (ampul, saat, kalp) gösterir
                    odak = TEK_OYUNCU[sh["hareket"]](ks)
                kamera_sinema(cam, cam_d, sh, cek, ks, odak, t, cdt, c_sure)
                kadraj_bas_payi(cam, odak, cek.get("mod", "genis"))
                on_plan.hide_render = True
                for o in on_plan.children:
                    o.hide_render = True
            else:
                mod = cek.get("mod", "genis")
                odak = ks[min(cek.get("odak", 0), len(ks) - 1)] if ks else None
                hareket = _yumusak(min(1.0, cdt / 4.0))           # çekim boyunca yavaş, yumuşak kayma (dolly)
                el = Vector((math.sin(t * 0.7) * 0.015, 0, math.sin(t * 0.9 + 1) * 0.012))
                duygu = sh.get("duygu", "normal")
                try:
                    lens_c, ek_konum, ek_don = kamera_duygu(duygu, cdt, t, mod)
                except Exception:  # noqa: BLE001
                    lens_c, ek_konum, ek_don = 1.0, Vector((0, 0, 0)), 0.0
                el += ek_konum
                if mod == "uzak":
                    cx = sum(c["x"] for c in ks) / len(ks) if ks else 0.0
                    hedef = O + Vector((cx, 0.8, 1.1))
                    cam.location = hedef + Vector((-0.8 + 0.6 * hareket, -10.5 + 1.5 * hareket, 1.3 - 0.2 * hareket)) + el
                    cam_d.lens = 17
                    cam_d.dof.aperture_fstop = 8.0
                elif odak is None or mod == "genis":
                    cx = sum(c["x"] for c in ks) / len(ks) if ks else 0.0
                    hedef = O + Vector((cx, 0, 1.15))
                    uz = (4.7 if len(ks) > 1 else 4.0) - 0.5 * hareket
                    cam.location = hedef + Vector((0.3 + 0.25 * hareket, -uz, 0.05)) + el
                    cam_d.lens = 22
                    cam_d.dof.aperture_fstop = 4.0
                else:
                    kafa_m = O + Vector((odak["x"], 0, odak["kafa_z"] * odak["olcek"]))
                    if mod == "cok_yakin":
                        hedef = kafa_m + Vector((0, 0, 0.02))
                        cam.location = kafa_m + Vector((0.12, -2.4 + 0.15 * hareket, -0.05)) + el
                        cam_d.lens = 40
                    elif mod == "yakin_kayik":
                        hedef = kafa_m + Vector((0, 0, -0.18))
                        yan = -1 if odak["x"] >= 0 else 1
                        cam.location = kafa_m + Vector((yan * (1.6 - 0.1 * hareket), -2.4 + 0.1 * hareket, 0.2)) + el
                        cam_d.lens = 36
                    else:
                        hedef = kafa_m + Vector((0, 0, -0.32))
                        cam.location = kafa_m + Vector((0.3, -3.4 + 0.25 * hareket, -0.12)) + el
                        cam_d.lens = 36
                    cam_d.dof.aperture_fstop = 1.8
                _bak(cam, hedef)
                # ön plan: dış mekânda, geniş/uzak çekimlerde ve bazı yakın çekimlerde kadrajın köşesinden yaprak
                dis = sh.get("mekan") in ("park", "orman")
                goster = dis and mod in ("uzak", "genis")
                on_plan.hide_render = not goster
                for o in on_plan.children:
                    o.hide_render = not goster
                if goster:
                    yan = 1 if (cek.get("sahne", 0) + int(cek["bas"])) % 2 else -1
                    yx, yy = 0.85 * 6.75 / cam_d.lens, 0.85 * 12 / cam_d.lens      # kadrajın yarı genişliği/yüksekliği
                    on_plan.location = Vector((yan * yx * (1.12 - 0.08 * hareket), yy * (0.62 + 0.04 * math.sin(t * 0.8)), -0.85))
                    on_plan.scale = (0.55 * yx / 0.34,) * 3
                if mod in ("genis", "uzak") and ks:       # geniş çekimde karakterlerin etrafında çok yavaş yay çizer
                    yay_a = math.radians(7) * (hareket - 0.5) * (1 if (cek.get("sahne", 0) % 2) else -1)
                    gor = cam.location - hedef
                    cam.location = hedef + Vector((gor.x * math.cos(yay_a) - gor.y * math.sin(yay_a),
                                                   gor.x * math.sin(yay_a) + gor.y * math.cos(yay_a), gor.z))
                    _bak(cam, hedef)
                if canli:     # çekim boyunca belirgin kamera hareketi (yay, itme, vinç, alçak açı, kayma)
                    hedef = kamera_stil(cam, hedef, mod, ci + si, cdt / c_sure, sh["tur"] == "ic")
                    _bak(cam, hedef)
                cam_d.lens = cam_d.lens * lens_c
                if mod == "yakin_kayik":
                    cam.rotation_euler.rotate_axis("Z", math.radians(4))
                if ek_don:
                    cam.rotation_euler.rotate_axis("Z", ek_don)
                cam_d.dof.focus_distance = (hedef - cam.location).length
            if sh.get("hayvan") is not None:      # kamera yerleştikten sonra: hayvan kameraya bakar
                try:
                    hayvan_oynat(sh["hayvan"], t, dt, sh["duygu"], cam)
                except Exception as e:  # noqa: BLE001
                    print("HAYVAN HATASI", e, flush=True)

    def _kart_yaz():
        try:
            import gpu
            print("EKRAN_KARTI", gpu.platform.renderer_get(), "|", gpu.platform.vendor_get(), flush=True)
        except Exception as e:  # noqa: BLE001
            print("EKRAN_KARTI bilinmiyor", e, flush=True)

    adim_k = kareler[1] - kareler[0] if len(kareler) > 1 else 1
    duzenli = len(kareler) > 1 and adim_k > 0 and kareler == list(range(kareler[0], kareler[-1] + 1, adim_k))
    if duzenli and plan.get("animasyon", True) and not os.environ.get("KLIPCI_KARE_KARE"):
        # Tek seferde çizim: Blender sahneyi her kare için baştan hazırlamaz (aynı görüntü, daha hızlı).
        # Her karenin kurulumu kare değişince (frame_change_pre) yapılır; hazır kareler atlanır (üstüne yazmaz).
        idx = {f: i for i, f in enumerate(kareler)}
        durum = {"n": 0, "kart": False}

        def _kur(scene, *a):
            f = scene.frame_current
            if f in idx:
                _kare(idx[f], f)

        def _bitti(scene, *a):
            durum["n"] += 1
            if not durum["kart"]:
                durum["kart"] = True
                _kart_yaz()
            f = scene.frame_current
            if f in idx and idx[f] % 20 == 0:
                print(f"ILERLEME {idx[f] + 1}/{len(kareler)} {time.time() - bas_zaman:.0f}s", flush=True)

        sc.frame_start, sc.frame_end, sc.frame_step = kareler[0], kareler[-1], adim_k
        sc.render.filepath = os.path.join(cikti, "#####")
        sc.render.use_file_extension = True
        sc.render.use_overwrite = False          # yarıda kalan çizim: hazır kareler yeniden çizilmez
        sc.render.use_placeholder = False
        sc.frame_current = kareler[0]
        _kare(0, kareler[0])                     # ilk kare de doğru ışıkla başlasın
        bpy.app.handlers.frame_change_pre.append(_kur)
        bpy.app.handlers.render_post.append(_bitti)
        try:
            bpy.ops.render.render(animation=True)
            eksik = [f for f in kareler if not os.path.exists(os.path.join(cikti, f"{f:05d}.jpg"))]
            if not eksik:
                print("BITTI", flush=True)
                return
            print(f"TEK SEFERDE CIZIM {len(eksik)} KARE EKSIK, KARE KARE DEVAM", flush=True)
        except Exception as e:  # noqa: BLE001
            print("TEK SEFERDE CIZIM OLMADI, KARE KARE DEVAM:", e, flush=True)
        finally:
            for lst, fn in ((bpy.app.handlers.frame_change_pre, _kur), (bpy.app.handlers.render_post, _bitti)):
                if fn in lst:
                    lst.remove(fn)
        devam = True
        kart_yazildi = kart_yazildi or durum["kart"]
    for sayac, f in enumerate(kareler):
        _kare(sayac, f)
        sc.frame_current = f
        sc.render.filepath = os.path.join(cikti, f"{f:05d}.jpg")
        if not (devam and os.path.exists(sc.render.filepath)):   # yarıda kalan çizim: hazır kare yeniden çizilmez
            bpy.ops.render.render(write_still=True)
            if not kart_yazildi:          # hangi ekran kartında çizildiği (tümleşik grafik çok yavaştır)
                kart_yazildi = True
                _kart_yaz()
        if sayac % 20 == 0:
            gecen = time.time() - bas_zaman
            print(f"ILERLEME {sayac + 1}/{len(kareler)} {gecen:.0f}s", flush=True)
    print("BITTI", flush=True)


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    with open(a[0], encoding="utf-8") as fh:
        calistir(json.load(fh), a[1])
