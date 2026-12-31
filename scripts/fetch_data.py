#!/usr/bin/env python3
"""八丈島釣りダッシュボード用データ取得。

気象庁の潮位表テキスト（神湊=QQ / 八重根=D4）と Open-Meteo（天気・風・波・日の出入り）
を取得し、docs/data.json を生成する。釣果は docs/catch.json を手動更新する運用
（自動取得が難しいため）。取得に失敗した項目は前回値を保持し、stale フラグを立てる。
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

JST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data.json"
DAYS = 16
LAT, LON = 33.11, 139.79  # 八丈島中心付近
STATIONS = {"kaminato": "QQ", "yaene": "D4"}  # 底土・藍ヶ江は神湊で代用


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "hachijo-fishing-dashboard/1.0"})
    # 環境変数のプロキシを明示的に使う（ローカル実行環境向け。Actions では通常不要）
    proxies = {scheme: os.environ[f"{scheme}_proxy"] for scheme in ("https", "http")
               if os.environ.get(f"{scheme}_proxy")}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler(proxies)) if proxies else urllib.request.build_opener()
    last = None
    for attempt, wait in enumerate((0, 10, 30, 60)):
        if wait:
            time.sleep(wait)
        try:
            with opener.open(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            last = e
            # 429以外は従来どおり最大3回で打ち切る
            if "429" not in str(e) and attempt >= 2:
                break
    raise last


def parse_jma_tide(text, start, days):
    """気象庁潮位表テキストを解析。1行=1日、固定長136カラム。"""
    want = {(start + timedelta(days=i)).strftime("%y%m%d") for i in range(days)}
    result = {}
    for line in text.splitlines():
        if len(line) < 136:
            continue
        ymd = line[72:78].replace(" ", "0")
        # 年2桁・月日は空白埋めの場合があるため正規化
        yy, mm, dd = line[72:74].strip(), line[74:76].strip(), line[76:78].strip()
        if not (yy.isdigit() and mm.isdigit() and dd.isdigit()):
            continue
        key = f"{int(yy):02d}{int(mm):02d}{int(dd):02d}"
        if key not in want:
            continue
        hourly = []
        for h in range(24):
            v = line[h * 3:(h + 1) * 3].strip()
            hourly.append(int(v) if v.lstrip("-").isdigit() else None)

        def events(offset):
            ev = []
            for i in range(4):
                seg = line[offset + i * 7: offset + (i + 1) * 7]
                t, lvl = seg[:4].strip(), seg[4:7].strip()
                if t and t != "9999" and lvl.lstrip("-").isdigit():
                    ev.append({"time": f"{int(t[:-2]):02d}:{int(t[-2:]):02d}", "level_cm": int(lvl)})
            return ev

        date = f"20{int(yy):02d}-{int(mm):02d}-{int(dd):02d}"
        result[date] = {"hourly_cm": hourly, "high": events(80), "low": events(108)}
    return result


def fetch_tides(start):
    tides = {}
    years = sorted({(start + timedelta(days=i)).year for i in range(DAYS)})
    for port, code in STATIONS.items():
        merged = {}
        for y in years:
            url = f"https://www.data.jma.go.jp/kaiyou/data/db/tide/suisan/txt/{y}/{code}.txt"
            merged.update(parse_jma_tide(fetch(url), start, DAYS))
        tides[port] = merged
    # 底土・藍ヶ江は検潮所がないため神湊で代用（表示側で明記）
    tides["sokodo"] = tides["kaminato"]
    tides["aigae"] = tides["kaminato"]
    return tides


def fetch_weather():
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
        "&daily=sunrise,sunset,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
        "weather_code,wind_speed_10m_max,wind_gusts_10m_max,wind_direction_10m_dominant"
        "&hourly=temperature_2m,precipitation_probability,weather_code,wind_speed_10m,wind_direction_10m,wind_gusts_10m"
        f"&forecast_days={DAYS}&timezone=Asia%2FTokyo"
    )
    j = json.loads(fetch(url)); d = j["daily"]; h = j.get("hourly", {})
    hourly = {}
    for i, t in enumerate(h.get("time", [])):
        date, hh = t[:10], int(t[11:13])
        def hv(k, div=1):
            v = h.get(k, [None]*len(h["time"]))[i]
            return round(v/div, 2) if v is not None else None
        hourly.setdefault(date, []).append({
            "hour": hh, "temp": hv("temperature_2m"),
            "precip_prob": hv("precipitation_probability"),
            "weather_code": h.get("weather_code", [None]*len(h["time"]))[i],
            "wind_ms": hv("wind_speed_10m", 3.6), "wind_dir_deg": hv("wind_direction_10m"),
            "gust_ms": hv("wind_gusts_10m", 3.6)})
    out = {}
    for i, date in enumerate(d["time"]):
        out[date] = {
            "sunrise": d["sunrise"][i][-5:], "sunset": d["sunset"][i][-5:],
            "temp_max": d["temperature_2m_max"][i], "temp_min": d["temperature_2m_min"][i],
            "precip_prob": d["precipitation_probability_max"][i],
            "weather_code": d["weather_code"][i],
            "wind_max_ms": round(d["wind_speed_10m_max"][i] / 3.6, 1) if d["wind_speed_10m_max"][i] is not None else None,
            "wind_gust_ms": round(d["wind_gusts_10m_max"][i] / 3.6, 1) if d.get("wind_gusts_10m_max") and d["wind_gusts_10m_max"][i] is not None else None,
            "wind_dir_deg": d["wind_direction_10m_dominant"][i],
            "hourly": hourly.get(date, []),
        }
    return out


def fetch_waves():
    url = (
        f"https://marine-api.open-meteo.com/v1/marine?latitude={LAT}&longitude={LON}"
        "&daily=wave_height_max,wave_direction_dominant,wave_period_max"
        "&hourly=sea_surface_temperature"
        f"&forecast_days={min(DAYS, 16)}&timezone=Asia%2FTokyo"
    )
    j = json.loads(fetch(url)); d = j["daily"]; h = j.get("hourly", {})
    sea = {}
    for i, t in enumerate(h.get("time", [])):
        v = h.get("sea_surface_temperature", [None]*len(h["time"]))[i]
        if v is not None:
            sea.setdefault(t[:10], []).append(v)
    out = {}
    for i, date in enumerate(d["time"]):
        def dv(k):
            a = d.get(k) or [None]*len(d["time"]); return a[i]
        vals = sea.get(date, [])
        out[date] = {"wave_max_m": dv("wave_height_max"),
                     "wave_dir_deg": dv("wave_direction_dominant"),
                     "wave_period_s": dv("wave_period_max"),
                     "sea_temp_c": round(sum(vals)/len(vals), 1) if vals else None}
    return out


def write_icons():
    """ホーム画面用アイコン（八丈島シルエット）をPNGで生成する。標準ライブラリのみ。"""
    import struct, zlib
    pts=[(0.38,0.08),(0.52,0.10),(0.60,0.20),(0.58,0.32),(0.64,0.42),(0.78,0.44),(0.90,0.55),(0.92,0.70),(0.82,0.84),(0.66,0.90),(0.52,0.84),(0.46,0.70),(0.38,0.58),(0.26,0.50),(0.14,0.42),(0.12,0.26),(0.22,0.13)]
    def inside(x,y):
        c=False; j=len(pts)-1
        for i in range(len(pts)):
            xi,yi=pts[i]; xj,yj=pts[j]
            if ((yi>y)!=(yj>y)) and (x < (xj-xi)*(y-yi)/(yj-yi)+xi): c=not c
            j=i
        return c
    for size in (512,192):
        rows=[]
        for yy in range(size):
            row=bytearray([0])
            for xx in range(size):
                x,y=(xx+0.5)/size,(yy+0.5)/size
                col=(7,24,43)
                if inside(x,y): col=(47,224,200)
                for cx,cy in ((0.36,0.28),(0.70,0.66)):
                    d=((x-cx)**2+(y-cy)**2)**0.5
                    if d<0.08: col=(7,24,43)
                    if d<0.03: col=(255,138,61)
                row+=bytes(col)
            rows.append(bytes(row))
        def chunk(t,data):
            c=struct.pack(">I",len(data))+t+data
            return c+struct.pack(">I",zlib.crc32(t+data)&0xffffffff)
        png=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",size,size,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"".join(rows)))+chunk(b"IEND",b"")
        (ROOT/"docs"/f"icon-{size}.png").write_bytes(png)


def main():
    now = datetime.now(JST)
    start = now.date()
    prev = {}
    if OUT.exists():
        try:
            prev = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    errors = []
    tides = weather = waves = None
    for name, fn in (("tide", lambda: fetch_tides(start)), ("weather", fetch_weather), ("wave", fetch_waves)):
        try:
            val = fn()
            if name == "tide":
                tides = val
            elif name == "weather":
                weather = val
            else:
                waves = val
        except Exception as e:  # 失敗項目は前回保持
            errors.append(f"{name}: {e}")
            print(f"WARN {name} fetch failed: {e}", file=sys.stderr)

    prev_days = {d["date"]: d for d in prev.get("days", [])}
    days = []
    for i in range(DAYS):
        date = (start + timedelta(days=i)).isoformat()
        old = prev_days.get(date, {})
        day = {"date": date}
        day["tide"] = {p: (tides[p].get(date) if tides else old.get("tide", {}).get(p)) for p in
                       ("kaminato", "sokodo", "aigae", "yaene")}
        day["weather"] = (weather or {}).get(date) or old.get("weather")
        wv = (waves or {}).get(date)
        if isinstance(wv, dict):
            day.update(wv)
            for k in ("wave_max_m", "wave_dir_deg", "wave_period_s", "sea_temp_c"):
                if day.get(k) is None:
                    day[k] = old.get(k)
        else:
            for k in ("wave_max_m", "wave_dir_deg", "wave_period_s", "sea_temp_c"):
                day[k] = old.get(k)
        days.append(day)

    data = {
        "generated_at": now.isoformat(timespec="seconds"),
        "stale": bool(errors),
        "errors": errors,
        "sources": {
            "tide": "気象庁 潮位表（神湊・八重根。底土・藍ヶ江は神湊で代用）",
            "weather": "Open-Meteo",
            "wave": "Open-Meteo Marine",
            "catch": "catch.json（手動更新）",
        },
        "days": days,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    write_icons()
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {OUT} days={len(days)} stale={data['stale']} errors={errors}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
