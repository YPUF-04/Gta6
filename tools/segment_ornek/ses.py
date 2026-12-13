import asyncio, json, ssl, edge_tts, edge_tts.communicate as _ec
_ec._SSL_CTX = ssl.create_default_context(cafile="/root/.ccr/ca-bundle.crt")
SATIRLAR = [("cavus", "It's a war, son. Not a sandcastle!", "en-US-GuyNeural", "+14%", "-8Hz"),
            ("asker", "I used to set bowling pins, sir.", "en-US-ChristopherNeural", "+16%", "+2Hz")]
async def tek(ad, metin, ses, hiz, perde):
    c = edge_tts.Communicate(metin, ses, rate=hiz, pitch=perde, boundary="WordBoundary")
    kel = []
    with open(f"{ad}.mp3", "wb") as f:
        async for p in c.stream():
            if p["type"] == "audio":
                f.write(p["data"])
            elif p["type"] == "WordBoundary":
                kel.append((p["offset"] / 1e7, (p["offset"] + p["duration"]) / 1e7, p["text"]))
    return kel
async def ana():
    out = {}
    for ad, m, s, h, pr in SATIRLAR:
        out[ad] = await tek(ad, m, s, h, pr)
    json.dump(out, open("kelimeler.json", "w"), indent=1)
    print(out)
asyncio.run(ana())
