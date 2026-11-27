import argparse
import json
import os
import re
import sqlite3
import time
from typing import List, Dict, Any

KB_DIR = os.environ.get("BJJ_KB_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kb"))
DB_PATH = os.environ.get("BJJ_KB_PATH", os.path.join(KB_DIR, "danaher_kb.db"))

# Bilingual BJJ synonym map to expand Chinese queries into Danaher's exact English vocabulary
BJJ_SYNONYMS = {
    "十字固": ["juji-gatame", "juji", "armbar", "arm bar"],
    "拿背": ["back attack", "back take", "rear mount", "back"],
    "束缚衣": ["straitjacket"],
    "裸绞": ["rear naked choke", "strangle", "rnc"],
    "绞杀": ["strangle", "choke"],
    "前头锁": ["front headlock", "headlock"],
    "断头台": ["guillotine"],
    "森蚺绞": ["anaconda"],
    "达斯绞": ["darce", "d'arce"],
    "木村锁": ["kimura", "ude-garami", "double wristlock"],
    "三角锁": ["triangle", "sankaku"],
    "正三角": ["front triangle", "omote"],
    "背三角": ["rear triangle", "ushiro"],
    "侧三角": ["side triangle", "yoko"],
    "倒三角": ["reverse triangle"],
    "异侧三角": ["opposite side triangle", "hantai"],
    "足锁": ["leg lock", "leglock"],
    "足跟勾": ["heel hook"],
    "足缠": ["ashi garami", "ashi"],
    "马鞍位": ["saddle", "inside sankaku", "cross ashi", "honey hole"],
    "骑乘": ["mount", "mounted"],
    "侧控": ["side control", "cross side", "side pin"],
    "逃脱": ["escape", "escapes"],
    "虾行": ["shrimp", "hip escape", "elbow escape"],
    "桥顶": ["bridge", "kipping"],
    "龟防": ["turtle"],
    "过腿": ["guard pass", "passing", "pass"],
    "防守保持": ["guard retention", "retention"],
    "封闭式防守": ["closed guard"],
    "开放式防守": ["open guard"],
    "半防守": ["half guard"],
    "蝴蝶防守": ["butterfly guard", "butterfly"],
    "单腿": ["single leg"],
    "双腿": ["double leg"],
    "抱摔": ["takedown", "shot"],
    "防摔": ["sprawl", "takedown defense"],
    "下拉压头": ["snap down", "snapdown"],
    "拉臂": ["arm drag"],
    "腋下控制": ["underhook"],
    "过肩控制": ["overhook", "whizzer"],
    "别臂": ["whizzer"],
    "扣颈": ["collar tie"],
    "俄式二打一": ["russian tie", "two on one", "2 on 1"],
    "手臂三角绞": ["kata gatame", "arm triangle", "head and arm"],
    "搭便车": ["hitchhiker"],
    "拆把位": ["grip break", "break the grip", "separation"],
    "棘轮": ["ratchet"],
    "钩脚": ["hooks", "hook"],
    "身体三角": ["body triangle"],
    "框架": ["frame", "frames"],
    "楔子": ["wedge", "wedges"],
    "扫技": ["sweep", "reversal"],
    "单人训练": ["solo drill", "solo"],
}


def get_conn() -> sqlite3.Connection:
    os.makedirs(KB_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    init_schema(conn)
    return conn


def init_schema(conn: sqlite3.Connection):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS episodes (
        ep_key TEXT PRIMARY KEY,
        bvid TEXT NOT NULL,
        page INTEGER NOT NULL,
        course_title TEXT NOT NULL,
        series_tag TEXT NOT NULL,
        part_title TEXT NOT NULL,
        gi_nogi TEXT DEFAULT '',
        duration REAL DEFAULT 0,
        chunk_count INTEGER DEFAULT 0,
        has_zh INTEGER DEFAULT 0,
        ingested_at REAL DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ep_key TEXT NOT NULL,
        bvid TEXT NOT NULL,
        page INTEGER NOT NULL,
        course_title TEXT NOT NULL,
        part_title TEXT NOT NULL,
        start_sec REAL NOT NULL,
        end_sec REAL NOT NULL,
        en_text TEXT NOT NULL,
        zh_text TEXT DEFAULT '',
        bili_url TEXT NOT NULL,
        FOREIGN KEY (ep_key) REFERENCES episodes(ep_key)
    );

    CREATE INDEX IF NOT EXISTS idx_chunks_ep_key ON chunks(ep_key);

    CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
        course_title,
        part_title,
        en_text,
        zh_text,
        content='chunks',
        content_rowid='id',
        tokenize='unicode61'
    );

    CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
        INSERT INTO chunks_fts(rowid, course_title, part_title, en_text, zh_text)
        VALUES (new.id, new.course_title, new.part_title, new.en_text, new.zh_text);
    END;

    CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
        INSERT INTO chunks_fts(chunks_fts, rowid, course_title, part_title, en_text, zh_text)
        VALUES ('delete', old.id, old.course_title, old.part_title, old.en_text, old.zh_text);
    END;
    """)
    conn.commit()


def build_time_chunks(items: List[Dict[str, Any]], window_sec: float = 95.0, overlap_sec: float = 15.0) -> List[Dict[str, Any]]:
    """Group transcript lines/segments into ~95s overlapping semantic chunks."""
    if not items:
        return []
    chunks = []
    n = len(items)
    i = 0
    while i < n:
        start_t = float(items[i]["start"])
        j = i
        en_parts = []
        zh_parts = []
        while j < n:
            it = items[j]
            en = str(it.get("en") or it.get("text") or "").strip()
            zh = str(it.get("zh") or "").strip()
            if en:
                en_parts.append(en)
            if zh:
                zh_parts.append(zh)
            end_t = float(it["end"])
            j += 1
            if end_t - start_t >= window_sec:
                break

        end_t = float(items[j - 1]["end"])
        chunks.append({
            "start_sec": round(start_t, 2),
            "end_sec": round(end_t, 2),
            "en_text": " ".join(en_parts),
            "zh_text": " ".join(zh_parts),
        })
        if j >= n:
            break
        # Step back for overlap
        next_i = j
        target_overlap_start = end_t - overlap_sec
        while next_i > i + 1 and float(items[next_i - 1]["start"]) > target_overlap_start:
            next_i -= 1
        i = next_i if next_i > i else j
    return chunks


def ingest_episode(
    conn: sqlite3.Connection,
    bvid: str,
    page: int,
    course_title: str,
    series_tag: str,
    part_title: str,
    items: List[Dict[str, Any]],
    duration: float = 0.0,
    gi_nogi: str = "No-Gi",
):
    ep_key = f"{bvid}_p{int(page):02d}"
    chunks = build_time_chunks(items)
    has_zh = 1 if any(c["zh_text"].strip() for c in chunks) else 0

    conn.execute("DELETE FROM chunks WHERE ep_key = ?", (ep_key,))
    conn.execute("DELETE FROM episodes WHERE ep_key = ?", (ep_key,))

    conn.execute(
        """INSERT INTO episodes (ep_key, bvid, page, course_title, series_tag, part_title, gi_nogi, duration, chunk_count, has_zh, ingested_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (ep_key, bvid, int(page), course_title, series_tag, part_title, gi_nogi, float(duration), len(chunks), has_zh, time.time()),
    )

    rows = []
    for c in chunks:
        t_sec = max(0, int(c["start_sec"]))
        bili_url = f"https://www.bilibili.com/video/{bvid}/?p={int(page)}&t={t_sec}"
        rows.append((
            ep_key, bvid, int(page), course_title, part_title,
            c["start_sec"], c["end_sec"], c["en_text"], c["zh_text"], bili_url,
        ))
    conn.executemany(
        """INSERT INTO chunks (ep_key, bvid, page, course_title, part_title, start_sec, end_sec, en_text, zh_text, bili_url)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        rows,
    )
    conn.commit()
    return len(chunks)


def ingest_existing_56():
    conn = get_conn()
    eps = json.load(open(r"d:\bjj\work\episodes.json", encoding="utf-8"))
    series_names = {
        "01_Arm_Bar": "Arm Bars: Enter The System (十字固)",
        "02_Back_Attacks": "Back Attacks: Enter The System (拿背进攻)",
        "03_Front_Headlock": "Front Headlock: Enter The System (前头锁)",
        "04_Kimura": "Kimura: Enter The System (木村锁)",
        "05_LegLocks": "LegLocks: Enter The System (足锁)",
        "06_Triangles": "Triangles: Enter The System (三角锁)",
        "07_Wrestling_Shortcuts": "Fastest Way to Standing (Danaher捷径摔跤)",
    }
    total_chunks = 0
    for e in eps:
        bvid = e.get("bvid", "BV1yt4y1H72r")
        bili_p = e.get("bili_p", e["page"])
        aligned = json.load(open(e["aligned_path"], encoding="utf-8"))
        c_title = series_names.get(e["series"], e["series"])
        cnt = ingest_episode(
            conn=conn,
            bvid=bvid,
            page=bili_p,
            course_title=c_title,
            series_tag=e["series"],
            part_title=e["title"],
            items=aligned,
            duration=e.get("duration", 0),
            gi_nogi="No-Gi",
        )
        total_chunks += cnt
    print(f"Ingested {len(eps)} existing bilingual episodes -> {total_chunks} chunks into {DB_PATH}")


def expand_query_to_fts(query: str) -> str:
    """Build an FTS5 MATCH expression with automatic Chinese->English BJJ term expansion."""
    q = query.strip()
    groups = []

    # Check dictionary hits inside Chinese query
    matched_terms = []
    for zh_term, en_list in BJJ_SYNONYMS.items():
        if zh_term in q:
            matched_terms.append(zh_term)
            alts = [f'"{zh_term}"'] + [f'"{en}"' for en in en_list]
            groups.append("(" + " OR ".join(alts) + ")")

    # Extract any raw English words/phrases from query
    en_tokens = re.findall(r"[A-Za-z0-9\-]+", q)
    for tok in en_tokens:
        if len(tok) >= 2:
            groups.append(f'"{tok}"')

    # Also keep leftover Chinese tokens if no dictionary hits
    if not groups:
        tokens = [t for t in re.split(r"[\s,，。？?！!、]+", q) if t]
        for t in tokens:
            groups.append(f'"{t}"')

    return " AND ".join(groups) if len(groups) <= 4 else " OR ".join(groups)


def search_kb(query: str, top_k: int = 8, course_filter: str = None, raw_fts: str = None):
    conn = get_conn()
    fts_expr = raw_fts if raw_fts else expand_query_to_fts(query)

    sql = """
        SELECT c.id, c.course_title, c.part_title, c.bvid, c.page,
               c.start_sec, c.end_sec, c.bili_url, c.en_text, c.zh_text,
               bm25(chunks_fts, 4.0, 2.0, 1.0, 1.2) AS score
        FROM chunks_fts
        JOIN chunks c ON chunks_fts.rowid = c.id
        WHERE chunks_fts MATCH ?
    """
    params = [fts_expr]
    if course_filter:
        sql += " AND (c.course_title LIKE ? OR c.part_title LIKE ?)"
        params.extend([f"%{course_filter}%", f"%{course_filter}%"])
    sql += " ORDER BY score LIMIT ?"
    params.append(top_k)

    rows = conn.execute(sql, params).fetchall()
    # If strict AND returned nothing, relax to OR
    if not rows and " AND " in fts_expr and not raw_fts:
        relaxed = fts_expr.replace(" AND ", " OR ")
        params[0] = relaxed
        rows = conn.execute(sql, params).fetchall()
        fts_expr = relaxed

    print(f"Query: {query}")
    print(f"FTS5 : {fts_expr}")
    print(f"Hits : {len(rows)}\n")
    for idx, r in enumerate(rows, 1):
        _, c_title, p_title, bvid, page, st, ed, url, en, zh, score = r
        st_m, st_s = int(st // 60), int(st % 60)
        ed_m, ed_s = int(ed // 60), int(ed % 60)
        print(f"--- [{idx}] {c_title} | P{page:02d} {p_title} [{st_m:02d}:{st_s:02d}-{ed_m:02d}:{ed_s:02d}] ---")
        print(f"Link: {url}")
        if zh:
            print(f"ZH  : {zh[:320]}{'...' if len(zh) > 320 else ''}")
        print(f"EN  : {en[:320]}{'...' if len(en) > 320 else ''}\n")


def show_stats():
    conn = get_conn()
    cur = conn.execute("""
        SELECT course_title, COUNT(*) as eps, SUM(duration)/3600.0 as hrs,
               SUM(chunk_count) as chunks, SUM(has_zh) as zh_eps
        FROM episodes
        GROUP BY course_title
        ORDER BY MIN(ingested_at)
    """)
    rows = cur.fetchall()
    tot_eps = sum(r[1] for r in rows)
    tot_hrs = sum(r[2] for r in rows)
    tot_chunks = sum(r[3] for r in rows)
    db_mb = os.path.getsize(DB_PATH) / (1024 * 1024) if os.path.exists(DB_PATH) else 0
    print(f"=== Danaher BJJ Knowledge Base ({DB_PATH}, {db_mb:.2f} MB) ===")
    print(f"Total: {len(rows)} courses | {tot_eps} episodes | {tot_hrs:.2f} hours | {tot_chunks:,} searchable chunks\n")
    for c_title, eps, hrs, chunks, zh_eps in rows:
        tag = "中英双语" if zh_eps == eps else ("部分双语" if zh_eps > 0 else "英文原稿")
        print(f"  - {c_title}: {eps} eps | {hrs:.2f}h | {chunks:,} chunks [{tag}]")


def main():
    parser = argparse.ArgumentParser(description="John Danaher Local BJJ RAG Knowledge Base CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("ingest-existing", help="Ingest the existing 56 bilingual episodes")
    sub.add_parser("stats", help="Show knowledge base coverage statistics")

    sp = sub.add_parser("search", help="Search the knowledge base")
    sp.add_argument("query", help="Chinese or English BJJ question / keywords")
    sp.add_argument("--top", type=int, default=6, help="Number of hits to return")
    sp.add_argument("--course", type=str, default=None, help="Filter by course title substring")
    sp.add_argument("--raw-fts", type=str, default=None, help="Raw FTS5 query override")

    args = parser.parse_args()
    if args.cmd == "ingest-existing":
        ingest_existing_56()
    elif args.cmd == "stats":
        show_stats()
    elif args.cmd == "search":
        search_kb(args.query, top_k=args.top, course_filter=args.course, raw_fts=args.raw_fts)


if __name__ == "__main__":
    main()
