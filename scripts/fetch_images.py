# -*- coding: utf-8 -*-
"""Search Bing Images and download candidate photos for the snack-shelf PoC.

Usage:
    python scripts/fetch_images.py search <key> "<query>" [more queries...]
    python scripts/fetch_images.py download <key> <index> [<index>...]

Candidates are recorded in data/raw/<key>/manifest.json (incremental).
Downloaded files keep the source URL so the log/report can cite them.
"""
import sys, os, re, json, html, time, ssl, urllib.request, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
CTX = ssl._create_unverified_context()


def http_get(url, timeout=25, referer=None):
    headers = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        return r.read()


def bing_image_search(query, count=35):
    url = "https://www.bing.com/images/search?" + urllib.parse.urlencode(
        {"q": query, "first": 1, "count": count, "qft": "+filterui:photo-photo", "form": "HDRSC2"})
    raw = http_get(url).decode("utf-8", "ignore")
    out = []
    for m in re.finditer(r'<a[^>]+class="iusc"[^>]+m="([^"]+)"', raw):
        try:
            meta = json.loads(html.unescape(m.group(1)))
        except Exception:
            continue
        if meta.get("murl"):
            out.append({"murl": meta["murl"], "turl": meta.get("turl", ""), "title": meta.get("t", ""),
                        "purl": meta.get("purl", ""), "w": meta.get("mw"), "h": meta.get("mh")})
    # de-dup by murl
    seen, uniq = set(), []
    for it in out:
        if it["murl"] not in seen:
            seen.add(it["murl"]); uniq.append(it)
    return uniq


def baidu_image_search(query, rn=30, pn=0):
    params = dict(tn="resultjson_com", ipn="rj", ct="201326592", is_="", fp="result",
                  queryWord=query, cl="2", lm="-1", ie="utf-8", oe="utf-8", word=query,
                  pn=str(pn), rn=str(rn))
    url = "https://image.baidu.com/search/acjson?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://image.baidu.com/",
                                               "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=25, context=CTX) as r:
        raw = r.read().decode("utf-8", "ignore")
    j = json.loads(raw, strict=False)
    out = []
    for it in j.get("data") or []:
        if not it:
            continue
        murl = it.get("middleURL") or it.get("thumbURL")
        if not murl:
            continue
        ru = it.get("replaceUrl") or [{}]
        out.append({"murl": murl, "turl": it.get("thumbURL") or murl,
                    "objurl": ru[0].get("ObjURL", ""), "purl": ru[0].get("FromURL", ""),
                    "title": it.get("fromPageTitleEnc", ""), "w": it.get("width"), "h": it.get("height"),
                    "source": "baidu"})
    seen, uniq = set(), []
    for it in out:
        if it["murl"] not in seen:
            seen.add(it["murl"]); uniq.append(it)
    return uniq


def cmd_baidu(key, queries):
    d = os.path.join(RAW, key); os.makedirs(d, exist_ok=True)
    mf = os.path.join(d, "manifest.json")
    manifest = json.load(open(mf, encoding="utf-8")) if os.path.exists(mf) else []
    known = {c["murl"] for c in manifest}
    for q in queries:
        try:
            res = baidu_image_search(q)
        except Exception as e:
            print("baidu search failed:", q, repr(e)); continue
        print(f"[{key}] '{q}' -> {len(res)} results")
        for it in res:
            if it["murl"] in known: continue
            known.add(it["murl"]); it["query"] = q; it["index"] = len(manifest)
            manifest.append(it)
    json.dump(manifest, open(mf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for it in manifest:
        print(it["index"], it.get("w"), it.get("h"), it.get("title", "")[:40], it["murl"][:100])
    print("total", len(manifest))


def cmd_search(key, queries):
    d = os.path.join(RAW, key); os.makedirs(d, exist_ok=True)
    mf = os.path.join(d, "manifest.json")
    manifest = json.load(open(mf, encoding="utf-8")) if os.path.exists(mf) else []
    known = {c["murl"] for c in manifest}
    added = 0
    for q in queries:
        try:
            res = bing_image_search(q)
        except Exception as e:
            print("search failed:", q, repr(e)); continue
        print(f"[{key}] '{q}' -> {len(res)} results")
        for it in res:
            if it["murl"] in known: continue
            known.add(it["murl"])
            it["query"] = q
            it["index"] = len(manifest)
            manifest.append(it); added += 1
    json.dump(manifest, open(mf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for it in manifest:
        print(it["index"], it.get("w"), it.get("h"), it["murl"][:140])
    print("total", len(manifest), "added", added)


def cmd_download(key, idxs):
    d = os.path.join(RAW, key); mf = os.path.join(d, "manifest.json")
    manifest = json.load(open(mf, encoding="utf-8"))
    for i in idxs:
        it = manifest[int(i)]
        ext = os.path.splitext(urllib.parse.urlparse(it["murl"]).path)[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
            ext = ".jpg"
        fp = os.path.join(d, f"{int(i):03d}{ext}")
        try:
            data = http_get(it["murl"], referer=it.get("purl") or None)
            open(fp, "wb").write(data)
            it["file"] = os.path.relpath(fp, ROOT).replace("\\", "/")
            print("OK", i, len(data)//1024, "KB", fp)
        except Exception as e:
            print("FAIL", i, repr(e), it["murl"][:120])
    json.dump(manifest, open(mf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "search":
        cmd_search(sys.argv[2], sys.argv[3:])
    elif cmd == "download":
        cmd_download(sys.argv[2], sys.argv[3:])
    elif cmd == "baidu":
        cmd_baidu(sys.argv[2], sys.argv[3:])
