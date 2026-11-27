import sys
import requests

bvid = sys.argv[1]
resp = requests.get(
    f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=15,
).json()
data = resp["data"]
print("Title:", data["title"])
print("Owner:", data.get("owner", {}).get("name"))
print("Desc:", (data.get("desc") or "").strip()[:300])
print(f"Pages: {len(data['pages'])} | Total Duration: {data['duration']/3600:.2f} hours ({data['duration']//60} min)")
for p in data["pages"]:
    dim = p.get("dimension", {})
    print(f"P{p['page']:02d} | {p['part']} | {p['duration']//60}m{p['duration']%60:02d}s | {dim.get('width')}x{dim.get('height')}")

ugc = data.get("ugc_season")
if ugc:
    print(f"\n=== UGC SEASON: {ugc.get('title')} (id={ugc.get('id')}, ep_count={ugc.get('ep_count')}) ===")
    total_sec = 0
    idx = 0
    for sec in ugc.get("sections", []):
        if sec.get("title"):
            print(f"\n[Section] {sec.get('title')}")
        for ep in sec.get("episodes", []):
            idx += 1
            arc = ep.get("arc") or {}
            dur = arc.get("duration", 0)
            total_sec += dur
            print(f"{idx:02d}. [{ep.get('bvid')}] {ep.get('title')} | {dur/3600:.2f}h ({dur//60}m)")
    print(f"\nSeason total: {idx} videos, {total_sec/3600:.2f} hours")
