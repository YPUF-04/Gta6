

def test_denge_herkes_herkesle(tmp_path, monkeypatch):
    import json
    from klipci import arena as ar
    yol = tmp_path / "d.json"
    monkeypatch.setattr(ar, "DENGE_YOL", yol)
    goren = []

    def sahte(is_):
        goren.append((is_[1], is_[2]))
        return 0 if is_[1] == "sword" else 1          # sword hep kazanır
    monkeypatch.setattr(ar, "_denge_mac", sahte)
    d = ar.denge_ayarla("top", tur=1, mac=0, paralel=False)
    n = len(ar.kadro("top"))
    assert len(goren) == n * (n - 1) // 2
    assert d["sword"] < 1.0 and json.loads(yol.read_text())["sword"] == round(d["sword"], 3)


def test_yakin_tohum_sureye_kalani_secmez(monkeypatch):
    from klipci import arena as ar
    cagri = []

    def sahte(a, b, t, kayit, ca, cb, en_uzun):
        cagri.append(t)
        n = len(cagri)
        if n < 30:                                      # ilk 29 tohum hep süreye kalır
            return None, [], 0, en_uzun + 6.0, [5.0, 40.0]
        return None, [], 0, 50.0, [60.0, 0.0]          # sonra nakavtla biten maç
    monkeypatch.setattr(ar, "dovus", sahte)
    t = ar.yakin_tohum({}, {}, 1, deneme=24)
    assert t == 1 + 29 * 7919 and len(cagri) <= 72


def test_kalabalik_tohum_sureye_kalani_secmez(monkeypatch):
    from klipci import arena as ar, arena_ciz as ac
    cagri = []

    def sahte(a, b, t, kayit, en_uzun=60.0, ekler=()):
        cagri.append(t)
        if len(cagri) < 20:
            return None, [], 0, en_uzun + 6.0, [5.0, 40.0, 0.0]
        return None, [(14.0, "elendi", 0, 2), (30.0, "elendi", 0, 1)], 0, 45.0, [3.0, 0.0, 0.0]
    monkeypatch.setattr(ar, "dovus", sahte)
    ks = [{"can": 100}, {"can": 100}, {"can": 100}]
    assert ac.kalabalik_tohum(ks, 1) == 1 + 19 * 7919


def test_yari_saydam_kutu_ve_koy_ayni_sonuc():
    import numpy as np, cv2
    from klipci import arena_ciz as ac
    rng = np.random.default_rng(2)
    img = rng.integers(0, 255, (1920, 1080, 3)).astype(np.uint8)
    yeni = img.copy()
    ac._yuvarlak_kutu_ciz(yeni, 100, 1600, 500, 1700, 30, (40, 200, 90), -1, 0.4)
    eski = img.copy()
    kat = eski.copy()
    ac._yuvarlak_kutu_ciz(kat, 100, 1600, 500, 1700, 30, (40, 200, 90), -1, 1.0)
    eski = cv2.addWeighted(kat, 0.4, eski, 0.6, 0)
    assert np.abs(yeni.astype(int) - eski.astype(int)).max() <= 1
    y = ac.yazi("TEST", 50)
    a = img.copy()
    ac.koy(a, y, 540, 300, 1.0, 0.8)
    b = img.copy()
    h, w = y.shape[:2]
    x0, y0 = int(540 - w / 2), int(300 - h / 2)
    al = y[:, :, 3:4].astype(np.float32) / 255 * 0.8
    b[y0:y0 + h, x0:x0 + w] = (b[y0:y0 + h, x0:x0 + w] * (1 - al) + y[:, :, :3] * al).astype(np.uint8)
    assert np.abs(a.astype(int) - b.astype(int)).max() <= 1


def test_kart_ve_can_bari_onbellekle_ayni():
    import numpy as np
    from klipci import arena_ciz as ac
    pts = np.array([[20, 30], [500, 30], [470, 160], [20, 160]], np.int32)
    img = np.full((400, 600, 3), 90, np.uint8)
    a = img.copy()
    ac._kart_ciz(a, pts, (40, 60, 200), (30, 20, 20), True)
    b = img.copy()
    ac._kart_ciz(b, pts, (40, 60, 200), (30, 20, 20), True)
    assert (a == b).all() and np.abs(a.astype(int) - 90).mean() > 5
    c = img.copy()
    ac._hap_bar(c, 50, 200, 400, 230, 0.6, 0.8, (90, 210, 120), True)
    d = img.copy()
    ac._hap_bar(d, 50, 200, 400, 230, 0.6, 0.8, (90, 210, 120), True)
    assert (c == d).all() and np.abs(c.astype(int) - 90)[200:230].mean() > 10


def test_parilti_eski_sonuca_yakin():
    import numpy as np, cv2
    from klipci import arena_ciz as ac
    img = np.full((600, 600, 3), 60, np.uint8)
    a, b = np.array([100.0, 300.0]), np.array([500.0, 320.0])
    yeni = img.copy()
    ac._parilti(yeni, a, b, (40, 200, 250), 40)
    bl = ac._bolge([a, b], 40 * 2 + 20)
    x0, y0, x1, y1 = bl
    m = np.zeros((y1 - y0, x1 - x0), np.uint8)
    cv2.line(m, (int(a[0]) - x0, int(a[1]) - y0), (int(b[0]) - x0, int(b[1]) - y0), 255, 40, cv2.LINE_AA)
    m = cv2.GaussianBlur(m, (0, 0), 40 * 0.45).astype(np.float32)[..., None] / 255 * 0.6
    eski = img.copy()
    bol = eski[y0:y1, x0:x1].astype(np.float32)
    eski[y0:y1, x0:x1] = np.clip(bol * (1 - m) + np.array(ac._acik((40, 200, 250), 0.4), np.float32) * m, 0, 255)
    assert np.abs(yeni.astype(int) - eski.astype(int)).max() <= 6
    assert np.abs(yeni.astype(int) - 60).mean() > 3


def test_spiker_ayni_cumleyi_tekrarlamaz_ve_mac_anlarini_anlatir():
    from klipci import arena_ciz as ac
    ol = [(1.0, "yunus", 0, 0), (9.0, "yunus", 0, 0), (17.0, "yunus", 0, 0)]
    plan = ac._spiker_plani(ol, ("A", "B"), None, 30.0, "A")
    assert sum(1 for _t, c in plan if "olphin" in c or "Yunus" in c) == 1
    kareler = []
    for n in range(0, 30 * 30):
        t = n / 30
        cb = 100 if t < 12 else 20                   # B 12. saniyede çok düşer
        kareler.append({"f": [{"can": 90, "maxcan": 100}, {"can": cb, "maxcan": 100}]})
    ek = ac._mac_anlari(kareler, [], 29.0)
    assert any(tur == "_dusuk" and i == 1 for _t, tur, _d, i in ek)


def test_gunluk_meslekler_turkce():
    from klipci import arena as ar, arena_ciz as ac
    eski = ac.DIL
    ac.DIL = "tr"
    try:
        bos = [v["ad"] for v in ar.kadro("gunluk").values() if ac.ad_cevir(v["ad"]) == v["ad"] and v["ad"] != "DJ"]
        assert bos == []
        assert ac.ad_cevir("SPIDER-MAN") == "SPIDER-MAN" and ac.ad_cevir("HERCULES") == "HERKÜL"
    finally:
        ac.DIL = eski


def test_siradaki_bandi_ayni_gorunur():
    import numpy as np, cv2
    from klipci import arena_ciz as ac
    rng = np.random.default_rng(5)
    img = rng.integers(0, 255, (1920, 1080, 3)).astype(np.uint8)
    yeni = img.copy()
    ac._siradaki_bandi(yeni, 0.3)
    assert (yeni[:1400] == img[:1400]).all()               # bant dışı hiç değişmez
    assert np.abs(yeni[1480:1630].astype(int) - img[1480:1630].astype(int)).mean() > 20


def test_leke_izi_soluyor_ve_onbellekli():
    import numpy as np
    from klipci import arena_ciz as ac
    img = np.full((1920, 1080, 3), 150, np.uint8)
    for tur in ("catlak", "yanik"):
        lk = {"t": 0.0, "p": (ac.AX0 + 300, ac.AY0 + 400), "r": 90, "tur": tur, "tohum": 7}
        yeni = ac._leke_ciz(img.copy(), lk, 0.5)
        eski = ac._leke_ciz(img.copy(), lk, 8.0)
        fark_yeni = np.abs(yeni.astype(int) - 150).sum()
        fark_eski = np.abs(eski.astype(int) - 150).sum()
        assert fark_yeni > fark_eski > 0                      # iz önce belirgin, sonra solar
        assert (ac._leke_ciz(img.copy(), lk, 0.5) == yeni).all()


def test_turkce_super_kahraman_istekleri_taninir():
    from klipci.arena import istek_bul
    assert istek_bul(["örümcek adam vs batman"], "ozel")[0][:2] == ("batman", "spiderman")
    assert istek_bul(["süpermen ile demir adam"], "ozel")[0][:2] == ("ironman", "superman")
    assert istek_bul(["yarasa vs arı"], "top")[0][:2] == ("bats", "bee")


def test_kalabalik_spiker_turkce_ad_okur():
    import inspect
    from klipci import arena_ciz as ac
    kaynak = inspect.getsource(ac)
    assert "baslik_tr(adlar[" not in kaynak                 # İngilizce ad Türkçe cümlede okunmasın
    eski = ac.DIL
    ac.DIL = "tr"
    try:
        assert ac.baslik("MAILMAN") == "Postacı"
    finally:
        ac.DIL = eski


def test_mitoloji_turkce_adlar():
    from klipci import arena as ar, arena_ciz as ac
    assert ac.baslik_tr("GILGAMIŞ") == "Gılgamış"
    assert ar.yorum_isimleri("drakula vs poseydon yapın", "ozel") == ["dracula", "poseidon"] or \
        len(ar.yorum_isimleri("drakula vs poseydon yapın", "ozel")) == 2


def test_yilbasi_mekani():
    from klipci import arena_mekan as am
    assert "yilbasi" in am.MEKANLAR and "yilbasi" in am._YAP
    im = am.arka_plan("yilbasi")
    assert im.mean() > 150                       # karlı, açık renkli


def test_yilbasi_sadece_doneminde():
    import datetime as dt
    from klipci import arena_mekan as am
    yaz = dt.date(2027, 7, 1)
    kis = dt.date(2026, 12, 28)
    assert all(am.sec(t, yaz) != "yilbasi" for t in range(200))
    assert sum(am.sec(t, kis) == "yilbasi" for t in range(300)) == 100


def test_spiker_mekani_anar():
    from klipci import arena_ciz as ac
    eski, dil = ac.ARKA, ac.DIL
    try:
        ac.ARKA, ac.DIL = "yilbasi", "tr"
        p = ac._spiker_plani([], ("SWORD", "ICE"), None, 30.0, "SWORD")
        assert p[0] == (0.8, "Buz pistinde yılbaşı kapışması!")
        ac.ARKA = "ring"
        assert not any("yılbaşı" in c for _t, c in ac._spiker_plani([], ("SWORD", "ICE"), None, 30.0, "SWORD"))
    finally:
        ac.ARKA, ac.DIL = eski, dil


def test_yeni_gunluk_karakterler():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    for i in ("baker", "nurse", "taxi", "simit", "tea"):
        assert i in k
    assert ar.yorum_isimleri("fırıncı vs çaycı yapın", "gunluk") == ["baker", "tea"]
    assert ar.yorum_isimleri("simitçi ile taksi kapışsın", "gunluk") == ["simit", "taxi"]


def test_kartopu():
    from klipci import arena as ar
    assert "snowball" in ar.kadro("top")
    assert ar.yorum_isimleri("kar topu vs kılıç", "top") == ["snowball", "sword"]


def test_sadece_ates_edenlere_farkli_yetenek():
    from klipci import arena_kadro as k
    for h in k.tum_kadro():
        if h["seri"] in ("top", "gunluk"):
            assert {s["t"] for s in h["saldiri"]} != {"mermi"}, h["id"]
    taksi = [h for h in k.tum_kadro() if h["id"] == "taxi"][0]
    assert any(s.get("arac") == "taksi" for s in taksi["saldiri"])
    simit = [h for h in k.tum_kadro() if h["id"] == "simit"][0]
    assert any(s.get("sekil") == "marti" for s in simit["saldiri"])


def test_vulkar_ve_zincir_bekcisi():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    assert "vulkar" in k and "chainwarden" in k
    turler = {s["t"] for s in k["vulkar"]["saldiri"]}
    assert {"zincir_bicak", "balta_at", "ofke_formu"} <= turler
    assert k["vulkar"].get("gor2")
    kar, ol, z, bit, c = ar.dovus(k["vulkar"], k["sukuna"], ar.yakin_tohum(k["vulkar"], k["sukuna"], 5, en_uzun=66.0, en_kisa=30.0), True)
    gorler = {st["gor"]["tur"] for s in kar for st in s["f"][0]["durum"] if st.get("gor")}
    assert {"zincir", "balta"} <= gorler
    kar, ol, z, bit, c = ar.dovus(k["chainwarden"], k["sukuna"], 3, True)
    assert any(st.get("gor") and st["gor"]["tur"] == "kanca" for s in kar for st in s["f"][0]["durum"])


def test_goktasi_ve_ozel_cesitlilik():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    for h in ("golem", "merlin"):
        assert any(s["t"] == "alan" and s.get("sekil") == "meteor" for s in k[h]["saldiri"])
    for h in ("foresthunter", "tesla", "kraken", "achilles", "mikasa"):
        assert len(k[h]["saldiri"]) >= 2


def test_yakin_dovus_toplarina_imza_hareket():
    from klipci import arena as ar
    k = ar.kadro("top")
    for h in ("sword", "dagger", "spear", "scythe", "axe", "katana", "spinner", "flail", "club", "rapier", "whip"):
        assert len(k[h]["saldiri"]) >= 2, h


def test_tek_yetenekli_toplara_imza_hareket():
    from klipci import arena as ar
    k = ar.kadro("top")
    for h in ("hammer", "laser", "lightning", "bomb", "poison", "acid", "blackhole", "giant", "speed", "vampire",
              "thorns", "titan", "comet", "storm"):
        assert len(k[h]["saldiri"]) >= 2, h


def test_tek_yetenekli_mesleklere_ikinci_hareket():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    for h in ("boxer", "electrician", "skater", "barber", "mailman", "scientist", "lumberjack", "gamer",
              "bodybuilder", "karate", "sumo", "beekeeper"):
        assert len(k[h]["saldiri"]) >= 2, h


def test_kalan_tek_yeteneklilere_ikinci_hareket():
    from klipci import arena as ar
    t, o = ar.kadro("top"), ar.kadro("ozel")
    for h in ("mine", "clone", "bee", "spikes", "conductor", "teleport", "bats"):
        assert len(t[h]["saldiri"]) >= 2, h
    for h in ("stormwitch", "raijin", "gilgamesh", "mandalorian"):
        assert len({s["t"] for s in o[h]["saldiri"]}) >= 2, h
    assert any(s.get("arac") == "kargo" for s in ar.kadro("gunluk")["mailman"]["saldiri"])


def test_yeni_yetenek_adlari_turkce():
    from klipci import arena_ciz as ac
    for ad in ("EMBER BLADES", "FROST AXE", "EMBER FORM", "CHAIN HOOK", "TAXI RUSH", "SEAGULLS", "WHIP GRAB"):
        assert ac.TR_CEVIRI.get(ad), ad
    assert ac.YETENEK_OZEL["vulkar"]["atis:balta"] == "FROST AXE"


def test_yildiz_yagdiran():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    assert sum(1 for s in k["starfall"]["saldiri"] if s.get("sekil") == "meteor") == 2


def test_iki_tutan_birbirini_kilitlemez():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    _k, ol, z, bit, c = ar.dovus(k["scarletwitch"], k["harrypotter"], 5, False, en_uzun=66.0)
    assert bit < 71.9


def test_ikinci_hareket_adlari():
    from klipci import arena_ciz as ac
    assert ac.YETENEK_OZEL["police"]["zaman"] == "HANDCUFFS"
    assert ac.TR_CEVIRI["HANDCUFFS"] == "KELEPÇE"


def test_kum_firtinasi():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    assert {s["t"] for s in k["sandstorm"]["saldiri"]} >= {"bicak", "iz", "cekim"}


def test_cekim_alani_karaktere_gore():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    _k, ol, z, bit, c = ar.dovus(k["sandstorm"], k["naruto"], 5, True)
    assert any(x["sekil"] == "girdap_kum" for s in _k for x in s["alan"])
    assert any(o[1] == "cekim" for o in ol)


def test_zincir_bekcisi_ikinci_hal():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    of = [s for s in k["chainwarden"]["saldiri"] if s["t"] == "ofke_formu"]
    assert of and of[0]["stil"] == "zincir"


def test_sozluklerde_tekrar_anahtar_yok():
    import ast
    from collections import Counter
    from pathlib import Path
    s = Path(__file__).resolve().parent.parent.joinpath("klipci", "arena_ciz.py").read_text(encoding="utf-8")
    for n in ast.parse(s).body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("YETENEK_OZEL", "TR_CEVIRI", "ETIKET", "YETENEK_GENEL"):
            ks = [k.value for k in n.value.keys if isinstance(k, ast.Constant)]
            assert not [k for k, c in Counter(ks).items() if c > 1], n.targets[0].id


def test_yildiz_ve_kum_alan_genisletme():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    for h in ("starfall", "sandstorm"):
        assert any(s["t"] == "alan_genis" for s in k[h]["saldiri"])


def test_magma_tutusturur():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["magma"], k["sword"], 5, True)
    assert any(s["f"][1].get("yanma", 0) > 0 for s in kar)


def test_kanca_ve_capa_toplari():
    from klipci import arena as ar
    k = ar.kadro("top")
    assert any(s["t"] == "kanca_cek" for s in k["hook"]["saldiri"])
    assert any(s.get("sekil") == "capa" for s in k["anchor"]["saldiri"])


def test_seken_top_duvarda_hizlanir():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["ricochet"], k["sword"], 5, True)
    assert k["ricochet"]["pasif"]["sekme_hiz"] > 0


def test_hayalet_duvardan_gecer():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["ghost"], k["sword"], 5, True)
    assert any(x["tur"] == "isinlan" for s in kar for x in s.get("fx", []))


def test_bolunen_top_yari_canda_bolunur():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["splitter"], k["axe"], 5, True)
    ilk = next((s for s in kar if sum(1 for m in s["minyon"] if m[2] == 0) >= 1), None)
    assert ilk is not None and ilk["f"][0]["can"] <= 0.5 * ilk["f"][0]["maxcan"]


def test_yeni_karakterler_yorumdan_taninir():
    from klipci import arena as ar
    assert ar.yorum_isimleri("dönerci vs simitçi yapın", "gunluk") == ["doner", "simit"]
    assert ar.yorum_isimleri("vulkar ile zincir bekçisi", "ozel") == ["vulkar", "chainwarden"]
    assert ar.yorum_isimleri("hayalet vs çapa", "top") == ["ghost", "anchor"]


def test_dondurmaci():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    assert {s["t"] for s in k["icecream"]["saldiri"]} == {"mermi", "dil"}
    assert ar.yorum_isimleri("dondurmacı vs dönerci", "gunluk") == ["icecream", "doner"]


def test_baloncu():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    assert any(s.get("sekil") == "balon" for s in k["balloon"]["saldiri"])


def test_manav_muz_kabugu():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["greengrocer"], k["doner"], 5, True)
    assert any(x["sekil"] == "muz" for s in kar for x in s["alan"])
    assert ar.yorum_isimleri("manav vs dönerci", "gunluk") == ["greengrocer", "doner"]


def test_yer_degistiren_rakiple_yer_degistirir():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["swapper"], k["sword"], 7, True)
    assert any(o[1] == "isinlan" and o[3] == 0 for o in ol)
    assert ar.yorum_isimleri("balçık vs yer değiştiren", "top") == ["slime", "swapper"]


def test_terzi_igne_ve_iplik():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["tailor"], k["chef"], 5, True)
    assert any(m[2] == "dikis" for s in kar for m in s["mermi"])
    assert ar.yorum_isimleri("terzi vs aşçı", "gunluk")[0] == "tailor"


def test_zincirli_top_rakibi_baglar():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["tether"], k["sword"], 5, True)
    assert any((st.get("gor") or {}).get("tur") == "tasma" for s in kar for st in s["f"][0]["durum"])


def test_mekan_sozleri_gecerli_mekan():
    from klipci import arena_ciz as ac, arena_mekan as am
    assert set(ac.MEKAN_SOZ) <= set(am.MEKANLAR)
    assert all(len(v) == 2 and all(v) for v in ac.MEKAN_SOZ.values())


def test_fotografci_flasi_sersemletir():
    from klipci import arena as ar, arena_ses as se
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["photographer"], k["tailor"], 5, True)
    assert any(o[1] == "flas" for o in ol)
    assert len(se.sfx("flas")) > 0
    assert ar.yorum_isimleri("fotoğrafçı vs terzi", "gunluk") == ["photographer", "tailor"]


def test_sirk_muduru_ozgun_ve_jonglor():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    assert k["ringmaster"].get("ozgun")
    kar, ol, z, bit, c = ar.dovus(k["ringmaster"], k["vulkar"], 5, True)
    assert any(m[2] == "jonglor" for s in kar for m in s["mermi"])
    assert ar.yorum_isimleri("sirk müdürü vs vulkar", "ozel") == ["ringmaster", "vulkar"]


def test_langirt_tamponlari_seker():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["pinball"], k["hammer"], 5, True)
    assert any(x["tur"] == "tampon" for s in kar for x in s["alan"])
    assert any(x["tur"] == "tampon" and x["vur_t"] > 0 for s in kar for x in s["alan"])


def test_ev_mekani_gecerli_ve_secilir():
    from klipci import arena_ciz as ac, arena_mekan as am, arena as ar
    assert set(ac.EV_MEKAN.values()) <= set(am.MEKANLAR)
    tum = set(ar.kadro("top")) | set(ar.kadro("gunluk")) | set(ar.kadro("ozel"))
    assert set(ac.EV_MEKAN) <= tum
    gor = set()
    for t in range(60):
        ac._mekan_kur(t, ("ringmaster", "vulkar"))
        gor.add(ac.ARKA)
    assert "sirk" in gor and len(gor) > 3
    ac._mekan_kur(0)


def test_coban_koyun_surusu():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["shepherd"], k["farmer"], 5, True)
    assert any(m[3] == "koyun" for s in kar for m in s["minyon"])
    assert ar.yorum_isimleri("çoban vs çiftçi", "gunluk")[0] == "shepherd"


def test_kartal_savasci_tuy_atar():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    assert k["eaglewarrior"].get("ozgun")
    kar, ol, z, bit, c = ar.dovus(k["eaglewarrior"], k["ringmaster"], 5, True)
    assert any(m[2] == "tuy" for s in kar for m in s["mermi"])


def test_kopuk_rakibi_hapseder():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["bubble"], k["sword"], 5, True)
    assert any(s["f"][1]["kabarcik"] > 0 for s in kar)


def test_bekci_duduk():
    from klipci import arena as ar, arena_ses as se
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["watchman"], k["police"], 5, True)
    assert any(o[1] == "duduk" for o in ol) and len(se.sfx("duduk")) > 0
    assert ar.yorum_isimleri("bekçi vs polis", "gunluk")[0] == "watchman"


def test_sarmasik_baglar():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["ivy"], k["sword"], 5, True)
    assert any(x["sekil"] == "sarmasik" and x["tur"] == "sureli" for s in kar for x in s["alan"])


def test_mantar_cadisi():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    assert k["sporewitch"].get("ozgun")
    kar, ol, z, bit, c = ar.dovus(k["sporewitch"], k["eaglewarrior"], 5, True)
    assert any(x["sekil"] == "mantar" for s in kar for x in s["alan"])
    assert any(x["sekil"] == "spor" for s in kar for x in s["alan"])


def test_cam_top_kirik_sacar():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["glass"], k["sword"], 5, True)
    assert any(m[2] == "cam" for s in kar for m in s["mermi"])


def test_cam_kirilma_sesi():
    from klipci import arena as ar, arena_ses as se
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["glass"], k["sword"], 5, True)
    assert any(o[1] == "kirilma" for o in ol) and len(se.sfx("kirilma")) > 0


def test_cicekci_saksi_ve_gul():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["florist"], k["watchman"], 5, True)
    assert any(x["sekil"] == "saksi" for s in kar for x in s["alan"])
    assert any(m[2] == "gul" for s in kar for m in s["mermi"])


def test_kostebek_yeraltindan_cikar():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["mole"], k["sword"], 5, True)
    assert any(s["f"][0].get("kazi_a") is not None for s in kar)
    assert any(o[1] == "kazi" for o in ol)


def test_marangoz_testere_ve_civi():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["carpenter"], k["florist"], 5, True)
    assert any(m[2] == "testere" for s in kar for m in s["mermi"])
    assert any(m[2] == "civi" for s in kar for m in s["mermi"])


def test_robot_muhafiz():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    assert k["mechaguard"].get("ozgun") and k["mechaguard"]["gor"].get("kafa") == "robot"
    kar, ol, z, bit, c = ar.dovus(k["mechaguard"], k["vulkar"], 5, True)
    assert any(m[2] == "roket" for s in kar for m in s["mermi"])


def test_yanki_topu_yankilanir():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["echo"], k["sword"], 5, True)
    assert any(x["sekil"] == "yanki" for s in kar for x in s["alan"])


def test_pilot_hava_saldirisi():
    from klipci import arena as ar, arena_ses as se
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["pilotguy"], k["carpenter"], 5, True)
    assert any(o[1] == "ucak" for o in ol) and len(se.sfx("ucak")) > 0
    assert any(m[2] == "ucak_kagit" for s in kar for m in s["mermi"])


def test_yagmur_bulutu_takip_eder():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["raincloud"], k["sword"], 5, True)
    assert any(x["tur"] == "takip" for s in kar for x in s["alan"])


def test_bulut_sesi():
    from klipci import arena_ses as se
    assert len(se.sfx("bulut")) > 0 and se._OLAY_SES.get("bulut") == "bulut"


def test_savas_davulcusu():
    from klipci import arena as ar, arena_ses as se
    k = ar.kadro("ozel")
    assert k["wardrummer"].get("ozgun")
    kar, ol, z, bit, c = ar.dovus(k["wardrummer"], k["mechaguard"], 5, True)
    assert any(o[1] == "davul" for o in ol) and len(se.sfx("davul")) > 0


def test_bowlingci_top_ve_lobut():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["bowler"], k["pilotguy"], 5, True)
    assert any(m[2] == "bowling" for s in kar for m in s["mermi"])
    assert any(x["sekil"] == "lobut" for s in kar for x in s["alan"])


def test_sicak_patates():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["hotpotato"], k["sword"], 5, True)
    assert any((st.get("gor") or {}).get("tur") == "patates" for s in kar for st in s["f"][0]["durum"])


def test_patates_tiktak_sesi():
    from klipci import arena as ar, arena_ses as se
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["hotpotato"], k["sword"], 5, True)
    assert any(o[1] == "tiktak" for o in ol) and len(se.sfx("tiktak")) > 0


def test_tas_kiran_yarik():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    assert k["stonebreaker"].get("ozgun")
    kar, ol, z, bit, c = ar.dovus(k["stonebreaker"], k["wardrummer"], 5, True)
    assert any(x["sekil"] == "yarik" for s in kar for x in s["alan"])


def test_kutuphaneci_susturur():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["librarian"], k["pilotguy"], 5, True)
    assert any(s["f"][1]["sus"] > 0 for s in kar)
    assert ar.yorum_isimleri("kütüphaneci vs pilot", "gunluk") == ["librarian", "pilotguy"]


def test_sustur_sesi():
    from klipci import arena_ses as se
    assert len(se.sfx("sustur")) > 0 and se._OLAY_SES.get("sustur") == "sustur"


def test_lazer_cit():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["lasergrid"], k["sword"], 5, True)
    assert any(x["tur"] == "cit" and x["b"] is not None for s in kar for x in s["alan"])


def test_disci_matkap():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    assert any(s["sekil"] == "matkap" for s in k["dentist"]["saldiri"] if s["t"] == "bicak")
    kar, ol, z, bit, c = ar.dovus(k["dentist"], k["librarian"], 5, True)
    assert ar.yorum_isimleri("dişçi vs kütüphaneci", "gunluk") == ["dentist", "librarian"]


def test_disko_topu_isiklari():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["discoball"], k["slime"], 5, True)
    assert any(o[1] == "disko" for o in ol)
    assert ar.yorum_isimleri("disko topu vs balçık", "top")[0] == "discoball"


def test_kuklaci_ipleri():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["puppeteer"], k["vulkar"], 5, True)
    assert any(o[1] == "kukla" for o in ol)


def test_sisen_top_patlar():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["puffball"], k["glass"], 5, True)
    assert any(o[1] == "pat" for o in ol)


def test_yoga_hocasi_meditasyon():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["yogi"], k["dentist"], 5, True)
    assert any(o[1] == "meditasyon" for o in ol)
    assert ar.yorum_isimleri("yoga hocası vs dişçi", "gunluk") == ["yogi", "dentist"]


def test_can_ustasi_cani():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["bellringer"], k["puppeteer"], 5, True)
    assert any(o[1] == "can_cal" for o in ol)


def test_kabuk_top():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["shellball"], k["puffball"], 5, True)
    assert any(o[1] == "kabuk" for o in ol)


def test_gitarist_akor():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    assert any(s.get("sekil") == "gitar" for s in k["guitarist"]["saldiri"])
    kar, ol, z, bit, c = ar.dovus(k["guitarist"], k["yogi"], 5, True)
    assert any(o[1] == "akor" for o in ol)


def test_akrobat_trambolin():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["acrobat"], k["bellringer"], 5, True)
    assert any(o[1] == "trambolin_kur" for o in ol)


def test_karanlik_top():
    from klipci import arena as ar, arena_ciz as ac
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["darkball"], k["discoball"], 5, True)
    t0 = [o[0] for o in ol if o[1] == "karanlik"][0]
    acik = ac._sahne(kar[max(0, int(t0 * 30) - 5)], ["darkball", "discoball"], "top")
    koyu = ac._sahne(kar[int(t0 * 30) + 30], ["darkball", "discoball"], "top")
    assert koyu[700:1400].mean() < acik[700:1400].mean() * 0.7


def test_hakem_kart():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["referee"], k["guitarist"], 5, True)
    assert sum(1 for o in ol if o[1] == "kart") >= 3
    assert ar.yorum_isimleri("hakem vs gitarist", "gunluk") == ["referee", "guitarist"]


def test_geri_sarma_topu():
    from klipci import arena as ar
    k = ar.kadro("top")
    var = False
    for sd in range(5, 30):
        kar, ol, z, bit, c = ar.dovus(k["rewind"], k["darkball"], sd, True)
        if any(o[1] == "geri_sar" for o in ol):
            var = True
            break
    assert var


def test_yercekimi_ustasi():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["gravitymaster"], k["acrobat"], 5, True)
    assert any(o[1] == "yercekimi" for o in ol)


def test_kestaneci():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    assert any(s.get("sekil") == "tava" for s in k["chestnut"]["saldiri"])
    kar, ol, z, bit, c = ar.dovus(k["chestnut"], k["referee"], 5, True)
    assert any(o[1] == "atis" and o[2] == "kestane" for o in ol)


def test_kurbaga_top():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["frog"], k["rewind"], 5, True)
    assert any(o[1] == "dil" for o in ol) and any(o[1] == "sicra" for o in ol)


def test_ruzgar_devi():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["windgiant"], k["gravitymaster"], 5, True)
    assert any(o[1] == "ufle" for o in ol)


def test_copcu():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    assert any(s.get("gorsel") == "cop_kapak" for s in k["garbageman"]["saldiri"])
    kar, ol, z, bit, c = ar.dovus(k["garbageman"], k["chestnut"], 5, True)
    assert any(o[1] == "atis" and o[2] == "cop_torbasi" for o in ol)


def test_topac():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["spintop"], k["frog"], 5, True)
    assert any(st.get("gor") and st["gor"].get("tur") == "topac" for st in kar[60]["f"][0]["durum"])


def test_kadroda_ayni_id_iki_kez_yok():
    import re
    from pathlib import Path
    kaynak = (Path(__file__).resolve().parents[1] / "klipci" / "arena_kadro.py").read_text(encoding="utf-8")
    ids = re.findall(r'K\("[a-z]+", "([a-z_]+)"', kaynak)
    from collections import Counter
    assert not [i for i, n in Counter(ids).items() if n > 1]


def test_mum_ustasi():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["candlekeeper"], k["windgiant"], 5, True)
    assert any(o[1] == "mum" for o in ol)


def test_madenci():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    assert any(s.get("sekil") == "dinamit" for s in k["miner"]["saldiri"])
    kar, ol, z, bit, c = ar.dovus(k["miner"], k["garbageman"], 5, True)
    assert any(o[1] == "patlama" for o in ol)


def test_yoyo_ipli():
    from klipci import arena as ar
    k = ar.kadro("top")
    assert k["yoyo"]["saldiri"][0]["t"] == "yoyo"
    kar, ol, z, bit, c = ar.dovus(k["yoyo"], k["frog"], 5, True)
    assert any(o[1] == "yoyo" for o in ol)


def test_hamal_dolap():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["porter"], k["miner"], 5, True)
    assert any(o[1] == "dolap" for o in ol)


def test_domino_ustasi():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["dominomaster"], k["candlekeeper"], 5, True)
    assert any(o[1] == "dizi" for o in ol) and any(o[1] == "domino" for o in ol)


def test_sakiz_top():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["gum"], k["yoyo"], 5, True)
    assert any(a["tur"] == "sakiz" for a in kar[90]["alan"])


def test_balerin_piruet():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["ballerina"], k["porter"], 5, True)
    assert any(o[1] == "piruet" for o in ol)


def test_ag_kralicesi():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["weaverqueen"], k["dominomaster"], 5, True)
    assert any(a["sekil"] == "agtuzak" for a in kar[200]["alan"])


def test_buz_pisti_top():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["rink"], k["gum"], 5, True)
    assert any(a["sekil"] == "buz_iz" for a in kar[90]["alan"])


def test_cankurtaran():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    assert "lifeguard" in k
    tur = {s["t"] for s in k["lifeguard"]["saldiri"]}
    assert {"kanca_cek", "flas"} <= tur


def test_ruh_baglayici_hasar_paylasir():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["soulbinder"], k["windgiant"], 5, True)
    assert any(o[1] == "ruh_bag" for o in ol)


def test_boya_topu():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["paintball"], k["rink"], 5, True)
    assert any(a["sekil"] == "boya" and a["renk"] is not None for a in kar[120]["alan"])


def test_kopek_gezdirici():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["dogwalker"], k["boxer"], 5, True)
    assert any(m[3] == "kopek" for s in kar for m in s["minyon"])


def test_zindanci_kafes():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["jailer"], k["windgiant"], 5, True)
    assert any(o[1] == "kafes" for o in ol)


def test_buyutec_isinir():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["lens"], k["rink"], 5, True)
    yanma = [o[2] for o in ol if o[1] == "yanma" and o[3] == 1]
    assert yanma and max(yanma) > min(yanma)


def test_ucurtmaci():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["kiteflyer"], k["boxer"], 5, True)
    assert any(o[1] == "ucurtma" for o in ol)


def test_run_kahini_muhur_patlar():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["runeseer"], k["windgiant"], 5, True)
    assert any(o[1] == "rune" for o in ol) and any(o[1] == "rune_pat" for o in ol)


def test_origami_turnalar_mermi_yakalar():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["origami"], k["pistol"], 5, True)
    assert any(o[1] == "turna_kalkan" for o in ol) and any(o[1] == "turna" for o in ol)


def test_hokkabaz_lobut_kavisli():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["juggler"], k["boxer"], 5, True)
    lob = [x for s in kar for x in s["alan"] if x["sekil"] == "lobut" and x["tur"] == "gecikmeli"]
    assert lob and lob[0]["b"] is not None


def test_tuzakci_sarkac_ve_kapan():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["trapmaster"], k["windgiant"], 5, True)
    assert any(o[1] == "sarkac" for o in ol)
    assert any(x["sekil"] == "kapan" for s in kar for x in s["alan"])


def test_kumbara_para_toplar_ve_patlar():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["piggy"], k["rink"], 5, True)
    assert any(o[1] == "para_al" for o in ol) and any(o[1] == "kumbara" for o in ol)


def test_havai_fisekci():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["fireworker"], k["boxer"], 5, True)
    assert any(o[1] == "fisek" for o in ol)


def test_gelgit_dalgasi():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["tidecaller"], k["windgiant"], 5, True)
    assert any(o[1] == "gelgit" for o in ol)


def test_aycicegi_kuleleri():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["sunflower"], k["rink"], 5, True)
    assert any(o[1] == "atis" and o[2] == "cekirdek" for o in ol)


def test_hava_durumu_sirayla_degisir():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["weatherman"], k["boxer"], 5, True)
    turler = {o[1] for o in ol if str(o[1]).startswith("hava_")}
    assert {"hava_yagmur", "hava_gunes"} <= turler


def test_kilic_danscisi():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["bladedancer"], k["windgiant"], 5, True)
    assert any(o[1] == "bicak_dans" for o in ol)


def test_sunger_emer_ve_sikar():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["sponge"], k["pistol"], 5, True)
    assert any(o[1] == "sik" for o in ol)


def test_barista_kahve_ve_kafein():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["barista"], k["boxer"], 5, True)
    assert any(o[1] == "kafein" for o in ol)
    assert any(x["sekil"] == "kahve" for s in kar for x in s["alan"])


def test_toprak_muhafizi_sutun_firlatir():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["earthwarden"], k["windgiant"], 5, True)
    assert any(o[1] == "sutun" for o in ol)
    assert any(f["hava"] > 0 for s in kar for f in s["f"][1:2])


def test_yun_yumagi_dolar():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["yarn"], k["rink"], 5, True)
    assert any(o[1] == "dolan" for o in ol)


def test_pandomimci_gorunmez_kutu():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["mime"], k["boxer"], 5, True)
    assert any(o[1] == "kutu_cat" for o in ol)


def test_yildiz_dokuyucu_ucgen():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["starweaver"], k["windgiant"], 5, True)
    assert sum(1 for o in ol if o[1] == "yildiz_cak") >= 3 and any(o[1] == "takimyildiz" for o in ol)


def test_golge_top_izi():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["shadowball"], k["rink"], 5, True)
    assert any("'tur': 'golge_iz'" in repr(s["f"][0]) for s in kar[60:90])


def test_arkeolog_kazar():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["archaeologist"], k["boxer"], 5, True)
    assert sum(1 for o in ol if o[1] == "kazi") >= 2


def test_kapi_buyucusu_isinlar():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["portalmage"], k["windgiant"], 5, True)
    assert any(o[1] == "portal_gec" for o in ol)


def test_kamp_atesi_topu():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["campfire"], k["rink"], 5, True)
    assert any(o[1] == "ocak" for o in ol)


def test_comlekci_parcalari():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["potter"], k["boxer"], 5, True)
    assert any(m[2] == "kirik" for s in kar for m in s["mermi"])


def test_kum_sultani_hortum():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["sandking"], k["bladedancer"], 5, True)
    assert any(o[1] == "hortum" for o in ol)


def test_muzik_kutusu_notalari():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["musicbox"], k["rink"], 5, True)
    assert any("nota" in repr(f.get("minyon", "")) for f in kar)


def test_saatci_saat_kurar():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["clockmaker"], k["potter"], 5, True)
    assert any(o[1] == "saat" for o in ol)


def test_miknatis_lordu_kutup():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["magnetlord"], k["sandking"], 5, True)
    assert any(o[1] == "kutup" for o in ol) and any(o[1] in ("kutup_cek", "kutup_it") for o in ol)


def test_kar_kuresi_kardan_adam():
    from klipci import arena as ar
    k = ar.kadro("top")
    ol = [o for s in range(5, 12) for o in ar.dovus(k["snowglobe"], k["musicbox"], s, True)[1]]
    assert any(o[1] == "kure" for o in ol) and any(o[1] == "kardan_adam" for o in ol)


def test_postaci_paketler():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["postman"], k["clockmaker"], 5, True)
    assert any(o[1] == "damga" for o in ol) and any(o[1] == "paketle" for o in ol)


def test_at_sovalyesi_l_sicrar():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["chessknight"], k["magnetlord"], 5, True)
    assert sum(1 for o in ol if o[1] == "l_atla") >= 3


def test_yapboz_kenetlenir():
    from klipci import arena as ar
    k = ar.kadro("top")
    ol = [o for b in ("snowglobe", "musicbox", "campfire") for s in (5, 6) for o in ar.dovus(k["puzzle"], k[b], s, True)[1]]
    assert any(o[1] == "yapboz" for o in ol) and any(o[1] == "yapboz_tam" for o in ol)


def test_camci_fanus_kirilir():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["glassblower"], k["postman"], 5, True)
    assert any(o[1] == "fanus_hazir" for o in ol) and any(o[1] == "fanus_kir" for o in ol)


def test_balon_soytarisi_ucurur():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["balloonjester"], k["chessknight"], 5, True)
    assert any(o[1] == "balon_bag" for o in ol) and any(o[1] == "balon_uc" for o in ol)


def test_bilardo_topu_isteka():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["cueball"], k["puzzle"], 5, True)
    assert any(o[1] == "isteka_vur" for o in ol) and any(o[1] == "bilardo_carp" for o in ol)


def test_sorfcu_dalga():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["surfer"], k["glassblower"], 5, True)
    assert any(o[1] == "sorf" for o in ol) and any(o[1] == "sorf_kap" for o in ol)


def test_fener_muhafizi_isik():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    ol = [o for s in (5, 6) for o in ar.dovus(k["beacon"], k["balloonjester"], s, True)[1]]
    assert any(o[1] == "fener_kur" for o in ol) and any(o[1] == "fener_kamas" for o in ol)


def test_surpriz_kutusu_acilir():
    from klipci import arena as ar
    k = ar.kadro("top")
    ol = [o for s in (5, 6) for o in ar.dovus(k["giftbox"], k["cueball"], s, True)[1]]
    assert any(o[1] == "surpriz_birak" for o in ol) and any(o[1].startswith("surpriz_") and o[1] != "surpriz_birak" for o in ol)


def test_hakim_kursu():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    ol = [o for s in (5, 6) for o in ar.dovus(k["judge"], k["surfer"], s, True)[1]]
    assert any(o[1] == "tokmak" for o in ol) and any(o[1] == "tokmak_ceza" for o in ol)


def test_kok_druidi_sarar():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    ol = [o for s in (5, 6) for o in ar.dovus(k["rootdruid"], k["beacon"], s, True)[1]]
    assert any(o[1] == "kok" for o in ol) and any(o[1] == "kok_sar" for o in ol)


def test_ay_topu_evreler():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["moonball"], k["giftbox"], 5, True)
    adlar = {o[1] for o in ol}
    assert {"ay_yeni", "ay_yarim", "ay_dolun"} <= adlar


def test_eczaci_haplar():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["pharmacist"], k["judge"], 5, True)
    adlar = {o[1] for o in ol}
    assert {"hap_kirmizi", "hap_mavi", "hap_yesil"} <= adlar


def test_kum_saati_geri_ceker():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["hourglass"], k["rootdruid"], 5, True)
    assert any(o[1] == "kum_saati" for o in ol) and any(o[1] == "kum_geri" for o in ol)


def test_kaleydoskop_bas_dondurur():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["kaleidoscope"], k["moonball"], 5, True)
    assert any(o[1] == "kaleydo" for o in ol)


def test_hipnozcu_ceker():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    ol = [o for s in (5, 6) for o in ar.dovus(k["hypnotist"], k["pharmacist"], s, True)[1]]
    assert any(o[1] == "hipnoz" for o in ol) and any(o[1] == "hipnoz_uyan" for o in ol)


def test_kaya_devi_yuvarlar():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    ol = [o for s in (5, 6) for o in ar.dovus(k["bouldertitan"], k["hourglass"], s, True)[1]]
    assert any(o[1] == "kaya_it" for o in ol) and any(o[1] == "kaya_ez" for o in ol)


def test_matruska_kabuk_acar():
    from klipci import arena as ar
    k = ar.kadro("top")
    ol = [o for s in (5, 6) for o in ar.dovus(k["matryoshka"], k["kaleidoscope"], s, True)[1]]
    assert any(o[1] == "matrus_ac" for o in ol)


def test_trafik_polisi_kirmizi_isik():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    ol = [o for s in (5, 6) for o in ar.dovus(k["trafficcop"], k["hypnotist"], s, True)[1]]
    assert any(o[1] == "isik_kirmizi" for o in ol) and any(o[1] == "isik_ceza" for o in ol)


def test_ip_cambazi_tokezletir():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["tightrope"], k["bouldertitan"], 5, True)
    assert any(o[1] == "cambaz" for o in ol) and any(o[1] == "cambaz_takil" for o in ol)


def test_patlamis_misir():
    from klipci import arena as ar
    k = ar.kadro("top")
    ol = [o for s in (5, 6) for o in ar.dovus(k["popcorn"], k["matryoshka"], s, True)[1]]
    assert any(o[1] == "misir_sac" for o in ol) and any(o[1] == "misir_pat" for o in ol)


def test_eskrimci_karsilar():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    ol = [o for s in (5, 6) for o in ar.dovus(k["fencer"], k["trafficcop"], s, True)[1]]
    assert any(o[1] == "eskrim_durus" for o in ol) and any(o[1] == "eskrim_parry" for o in ol)


def test_hiz_hirsizi_calar_ve_geri_verir():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["speedthief"], k["tightrope"], 5, True)
    assert any(o[1] == "hiz_cal" for o in ol)


def test_kurmali_top_firlar():
    from klipci import arena as ar
    k = ar.kadro("top")
    ol = [o for s in (5, 6) for o in ar.dovus(k["windup"], k["popcorn"], s, True)[1]]
    assert any(o[1] == "kurma_bosal" for o in ol) and any(o[1] == "kurma_carp" for o in ol)


def test_halterci_carpar():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["weightlifter"], k["fencer"], 5, True)
    assert any(o[1] == "halter_kaldir" for o in ol) and any(o[1] == "halter_carp" for o in ol)


def test_sancaktar_sancak_diker():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["bannerknight"], k["speedthief"], 5, True)
    assert any(o[1] == "sancak" for o in ol)


def test_supurge_supurur():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["broom"], k["popcorn"], 5, True)
    assert any(o[1] == "supur" for o in ol)


def test_muhasebeci_vergi():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["accountant"], k["weightlifter"], 5, True)
    assert any(o[1] == "vergi" for o in ol)


def test_kaleci_plonjon():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["goalkeeper"], k["accountant"], 5, True)
    assert any(o[1] == "kaleci" for o in ol)


def test_yay_topu_sekiyor():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["spring"], k["broom"], 5, True)
    assert sum(1 for o in ol if o[1] == "yay") >= 2


def test_bukalemun_renk_degistirir():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["chameleon"], k["bannerknight"], 5, True)
    assert len({o[2] for o in ol if o[1] == "bukalemun"}) >= 2


def test_dedektif_ipucu_toplar():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["detective"], k["goalkeeper"], 5, True)
    assert any(o[1] == "ipucu" for o in ol)


def test_terazi_tartar():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["scales"], k["spring"], 5, True)
    assert any(o[1] == "terazi" for o in ol)


def test_haritaci_katlar():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["cartographer"], k["chameleon"], 5, True)
    assert any(o[1] == "harita" for o in ol)


def test_minigolf_delige_savurur():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["minigolf"], k["scales"], 5, True)
    assert any(o[1] == "golf_vur" for o in ol)


def test_camasirci_carsaf_atar():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["laundry"], k["detective"], 5, True)
    assert any(o[1] == "carsaf" for o in ol)


def test_ters_buyucu():
    from klipci import arena as ar
    k = ar.kadro("ozel")
    kar, ol, z, bit, c = ar.dovus(k["invertmage"], k["cartographer"], 5, True)
    assert any(o[1] == "ters" for o in ol)


def test_kirpi_yuvarlanir():
    from klipci import arena as ar
    k = ar.kadro("top")
    kar, ol, z, bit, c = ar.dovus(k["hedgehog"], k["minigolf"], 5, True)
    assert any(o[1] == "kirpi" for o in ol)


def test_pinpon_rallisi():
    from klipci import arena as ar
    k = ar.kadro("gunluk")
    kar, ol, z, bit, c = ar.dovus(k["pingpong"], k["laundry"], 5, True)
    assert any(o[1] == "pinpon" for o in ol)
