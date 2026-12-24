# -*- coding: utf-8 -*-
"""下载 Esri World Imagery z19 瓦片（仅覆盖杭州校区 OSM 边界外扩范围，仅作核对底图）。
缓存到 data/raw/esri_z19_tiles/{z}/{y}_{x}.jpg，并写 data/raw/esri_z19_tiles_meta.json。
访问日期：2026-12-24。"""
import concurrent.futures as cf
import hashlib
import json
import math
import time
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path

RAW = Path(__file__).resolve().parent
LON0, LAT0 = 120.15196745, 30.3209689
C = math.cos(math.radians(LAT0))
EXT = (-390.0, 390.0, -400.0, 400.0)   # local m: xmin,xmax,ymin,ymax (留出边界外扩的环境余量)
Z = 19
SERVICE = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"
URL_TMPL = SERVICE + "/tile/{z}/{y}/{x}"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HangzhouCampusMapVerification/1.0"


def unproject(x, y):
    return LON0 + x / (111320.0 * C), LAT0 + y / 110540.0


def deg2num(lat, lon, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), dict(r.headers)


def main():
    xmin, xmax, ymin, ymax = EXT
    lon_min, lat_min = unproject(xmin, ymin)
    lon_max, lat_max = unproject(xmax, ymax)
    fx0, fy1 = deg2num(lat_min, lon_min, Z)
    fx1, fy0 = deg2num(lat_max, lon_max, Z)
    tx0, tx1, ty0, ty1 = math.floor(fx0), math.floor(fx1), math.floor(fy0), math.floor(fy1)
    cache = RAW / "esri_z19_tiles" / str(Z)
    cache.mkdir(parents=True, exist_ok=True)
    tiles = [(x, y) for y in range(ty0, ty1 + 1) for x in range(tx0, tx1 + 1)]
    t0 = time.time()
    results = []

    def one(xy):
        x, y = xy
        path = cache / f"{y}_{x}.jpg"
        url = URL_TMPL.format(z=Z, x=x, y=y)
        if path.exists() and path.stat().st_size > 2000 and path.read_bytes()[:2] == b"\xff\xd8":
            data = path.read_bytes()
            return x, y, "cached", len(data), hashlib.sha256(data).hexdigest()[:16]
        last = None
        for attempt in range(5):
            try:
                data, headers = fetch(url)
                if len(data) > 500 and data[:2] == b"\xff\xd8":
                    path.write_bytes(data)
                    return x, y, "downloaded", len(data), hashlib.sha256(data).hexdigest()[:16]
                last = f"bad payload {len(data)} bytes ctype={headers.get('Content-Type')}"
            except Exception as e:  # noqa
                last = repr(e)
            time.sleep(1.0 + attempt * 1.5)
        raise RuntimeError(f"tile {Z}/{y}/{x} failed: {last}")

    errors = []
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(one, t): t for t in tiles}
        for fut in cf.as_completed(futs):
            try:
                results.append(fut.result())
            except Exception as e:
                errors.append(str(e))
    ok = [r for r in results if r[2] in ("cached", "downloaded")]
    meta = {
        "service": SERVICE,
        "layer": "World_Imagery",
        "access_date": "2026-12-24",
        "access_timestamp_local": datetime.now().astimezone().isoformat(timespec="seconds"),
        "zoom": Z,
        "tile_x_range": [tx0, tx1],
        "tile_y_range": [ty0, ty1],
        "tile_count": len(tiles),
        "tiles_ok": len(ok),
        "tiles_cached_before": sum(1 for r in ok if r[2] == "cached"),
        "tiles_downloaded": sum(1 for r in ok if r[2] == "downloaded"),
        "tile_size_px": 256,
        "tile_format": "JPEG",
        "local_extent_m": {"xmin": xmin, "xmax": xmax, "ymin": ymin, "ymax": ymax},
        "wgs84_extent": {"min_lon": lon_min, "max_lon": lon_max, "min_lat": lat_min, "max_lat": lat_max},
        "tile_url_template": URL_TMPL,
        "copyright_text_from_service_metadata": "Source: Esri, Vantor, Earthstar Geographics, and the GIS User Community",
        "purpose": "仅用于 research/maps/02_satellite_overlay.jpg 核对 OSM 边界/建筑位置；不从影像提取几何。",
        "elapsed_s": round(time.time() - t0, 1),
        "errors": errors,
    }
    with open(RAW / "esri_z19_tiles_meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: meta[k] for k in ("zoom", "tile_x_range", "tile_y_range", "tile_count", "tiles_ok", "tiles_downloaded", "tiles_cached_before", "elapsed_s")}, ensure_ascii=False))
    if errors:
        print("ERRORS:", len(errors), errors[:3])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
