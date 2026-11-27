import json
import os
import time
import requests

# Priority-ordered 14 new courses from mid=454404707 sid=7223430 (S-tier -> A-tier -> B-tier)
NEW_COURSES = [
    # S-Tier (44h) - Essential missing pillars
    ("S", "Solo", "No-Gi/Gi", "BV1Wm4y167Vj", "Solo BJJ Training Drills (单人居家训练)",
     "Brazilian Jiu-Jitsu solo training drills by John Danaher: shrimping, hip escape, bridging, granby roll, inversion, leg pummeling, framing, sit-up."),
    ("S", "Escapes", "Gi/No-Gi", "BV1XY4y1U7uN", "Pin Escapes & Turtle Escapes (压制与龟防逃脱)",
     "Brazilian Jiu-Jitsu Pin Escapes and Turtle Escapes by John Danaher: side control escape, mount escape, elbow escape, kipping escape, bridge, frames, knee-elbow escape, north-south, kesa-gatame, turtle."),
    ("S", "Retention", "Gi/No-Gi", "BV1wL411y7uF", "Guard Retention (防守保持)",
     "Brazilian Jiu-Jitsu Guard Retention by John Danaher: frames, hip escape, leg pummeling, inversion, high leg, torso angle, guard recovery, inside space, knee shield."),
    ("S", "Pinning", "No-Gi", "BV1Qe411Y7ok", "Mounted Pin Attacks: The 4x4 Mount System (骑乘位4x4统治体系)",
     "Brazilian Jiu-Jitsu New Wave 4x4 Mount System by John Danaher: mount, underhook, elbow separation, chest wrap, cross face, kata-gatame, arm triangle, mounted triangle, armbar, juji-gatame, back take."),
    ("S", "Passing", "No-Gi", "BV1aa4y137G9", "New Wave: No-Gi Guard Passing (无道服过腿)",
     "Brazilian Jiu-Jitsu New Wave No-Gi Guard Passing by John Danaher: torreando, body lock pass, knee cut, leg drag, headquarters, camping, outside passing, inside passing, chest-to-chest, half guard."),

    # A-Tier (51h) - Submission escapes & No-Gi/Closed guard foundations
    ("A", "Escapes", "No-Gi", "BV1dT411Y7zc", "New Wave: Submission Escapes (降服逃脱)",
     "Brazilian Jiu-Jitsu New Wave Submission Escapes by John Danaher: rear naked choke escape, armbar escape, hitchhiker, triangle escape, kimura escape, guillotine escape, heel hook escape, ashi garami."),
    ("A", "Guard", "No-Gi", "BV1um4y1W7aV", "New Wave: No-Gi Half Guard (无道服半防守)",
     "Brazilian Jiu-Jitsu New Wave No-Gi Half Guard by John Danaher: knee shield, underhook, coyote guard, john wayne sweep, knee lever, deep half, octopus guard, dog fight, leg lock entry."),
    ("A", "Guard", "Gi", "BV17P411f7fb", "GFF: Closed Guard (封闭式防守)",
     "Brazilian Jiu-Jitsu Closed Guard by John Danaher: posture breaking, kuzushi, cross collar choke, armbar, triangle, kimura, hip bump sweep, scissor sweep, pendulum sweep, flower sweep."),
    ("A", "Guard", "No-Gi", "BV1j24y1b7cp", "New Wave: Open Guard Vol 1 - Two Foundations (无道服开放式防守地基)",
     "Brazilian Jiu-Jitsu New Wave Open Guard by John Danaher: seated guard, supine guard, inside position, shin-to-shin, butterfly guard, de la riva, k-guard, distance management, hand fighting."),
    ("A", "Guard", "No-Gi", "BV1fj411D7Jd", "New Wave: Open Guard Vol 2 - Sweeps & Reversals (开放式防守扫技与反转)",
     "Brazilian Jiu-Jitsu New Wave Open Guard Sweeps and Reversals by John Danaher: butterfly sweep, sumi gaeshi, x-guard, single leg x, ashi garami, tripod sweep, overhead sweep, wrestle up."),

    # B-Tier (43h) - Gi specialized extensions
    ("B", "Submissions", "Gi", "BV1dM4y1h75V", "GFF: Strangles & Turtle Breakdowns (道服绞杀与破龟防)",
     "Brazilian Jiu-Jitsu Strangles and Turtle Breakdowns by John Danaher: cross collar choke, bow and arrow choke, clock choke, loop choke, baseball bat choke, ezekiel, lapel, turtle breakdown."),
    ("B", "Guard", "Gi", "BV1jv4y187oQ", "GFF: Half Guard (道服半防守)",
     "Brazilian Jiu-Jitsu Gi Half Guard by John Danaher: knee shield, underhook, lapel, dog fight, knee lever, old school sweep, plan B sweep, kimura."),
    ("B", "Passing", "Gi", "BV1LT411a7Bp", "GFF: Half Guard Passing & Dynamic Pins (道服过半防守与动态压制)",
     "Brazilian Jiu-Jitsu Half Guard Passing and Dynamic Pins by John Danaher: crossface, underhook, knee cut, tripod pass, smash pass, chest-to-chest, dynamic pinning, mount transition."),
    ("B", "Passing", "Gi", "BV15L411f7QR", "GFF: Passing the Guard (道服过腿大全)",
     "Brazilian Jiu-Jitsu Passing the Guard by John Danaher: torreando pass, knee cut pass, leg drag, stack pass, over-under pass, lapel grip, closed guard opening, pressure passing."),
]

os.makedirs(r"d:\bjj\kb", exist_ok=True)
manifest = []
headers = {"User-Agent": "Mozilla/5.0"}

for idx, (tier, cat, gi_nogi, bvid, title, prompt) in enumerate(NEW_COURSES, 1):
    for attempt in range(3):
        try:
            r = requests.get(
                f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}",
                headers=headers,
                timeout=15,
            ).json()
            pages = r["data"]["pages"]
            break
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(2)
    print(f"[{idx:02d}/14] ({tier}) {title}: {len(pages)} pages, {r['data']['duration']/3600:.2f}h", flush=True)
    for p in pages:
        manifest.append({
            "tier": tier,
            "category": cat,
            "gi_nogi": gi_nogi,
            "bvid": bvid,
            "page": p["page"],
            "ep_key": f"{bvid}_p{p['page']:02d}",
            "course_title": title,
            "part_title": p["part"].strip() or f"Vol {p['page']}",
            "duration": p["duration"],
            "url": f"https://www.bilibili.com/video/{bvid}/?p={p['page']}",
            "prompt": prompt,
        })
    time.sleep(0.3)

out_path = r"d:\bjj\kb\new_courses_manifest.json"
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2)
print(f"\nSaved {len(manifest)} episodes ({sum(x['duration'] for x in manifest)/3600:.2f}h) to {out_path}")
