import os
import sqlite3
import sys
import time
from collections import defaultdict
from flask import Flask, jsonify, render_template, request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))
import kb_tool

app = Flask(__name__)

# Path to local/private SQLite knowledge base
DEFAULT_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kb", "danaher_kb.db")
if not os.path.exists(DEFAULT_DB) and os.path.exists(r"d:\bjj\kb\danaher_kb.db"):
    DEFAULT_DB = r"d:\bjj\kb\danaher_kb.db"
DB_PATH = os.environ.get("BJJ_KB_PATH", DEFAULT_DB)
MAX_SNIPPET_CHARS = int(os.environ.get("BJJ_MAX_SNIPPET_CHARS", "240"))
RATE_LIMIT_PER_MIN = int(os.environ.get("BJJ_RATE_LIMIT_PER_MIN", "20"))
MAX_TOP_K = 10

_req_log = defaultdict(list)


def check_rate_limit(ip: str) -> bool:
    now = time.time()
    window_start = now - 60.0
    hits = [t for t in _req_log[ip] if t >= window_start]
    if len(hits) >= RATE_LIMIT_PER_MIN:
        _req_log[ip] = hits
        return False
    hits.append(now)
    _req_log[ip] = hits
    return True


def open_ro_db() -> sqlite3.Connection:
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(f"Knowledge base not found at {DB_PATH}")
    uri = f"file:{DB_PATH}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=15)


def truncate_snippet(text: str, limit: int = MAX_SNIPPET_CHARS) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "..."


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/stats")
def api_stats():
    try:
        conn = open_ro_db()
        rows = conn.execute(
            """SELECT course_title, COUNT(*) as eps, ROUND(SUM(duration)/3600.0, 2) as hrs,
                      SUM(chunk_count) as chunks, SUM(has_zh) as zh_eps
               FROM episodes
               GROUP BY course_title
               ORDER BY MIN(ingested_at)"""
        ).fetchall()
        conn.close()
        courses = [
            {
                "title": r[0],
                "episodes": r[1],
                "hours": r[2],
                "chunks": r[3],
                "bilingual": r[4] == r[1],
            }
            for r in rows
        ]
        return jsonify({
            "total_courses": len(courses),
            "total_episodes": sum(c["episodes"] for c in courses),
            "total_hours": round(sum(c["hours"] for c in courses), 2),
            "total_chunks": sum(c["chunks"] for c in courses),
            "courses": courses,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/search")
def api_search():
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "local").split(",")[0].strip()
    if not check_rate_limit(ip):
        return jsonify({"error": "Rate limit exceeded. Please wait a minute and retry."}), 429

    query = (request.args.get("q") or "").strip()
    course = (request.args.get("course") or "").strip() or None
    top_k = min(MAX_TOP_K, max(1, int(request.args.get("top", 6))))

    if not query or len(query) > 120:
        return jsonify({"error": "Please enter a query between 1 and 120 characters."}), 400

    fts_expr = kb_tool.expand_query_to_fts(query)
    try:
        conn = open_ro_db()
        sql = """
            SELECT c.course_title, c.part_title, c.page, c.start_sec, c.end_sec,
                   c.bili_url, c.zh_text, c.en_text,
                   bm25(chunks_fts, 4.0, 2.0, 1.0, 1.2) AS score
            FROM chunks_fts
            JOIN chunks c ON chunks_fts.rowid = c.id
            WHERE chunks_fts MATCH ?
        """
        params = [fts_expr]
        if course:
            sql += " AND c.course_title = ?"
            params.append(course)
        sql += " ORDER BY score LIMIT ?"
        params.append(top_k)

        rows = conn.execute(sql, params).fetchall()
        if not rows and " AND " in fts_expr:
            relaxed = fts_expr.replace(" AND ", " OR ")
            params[0] = relaxed
            rows = conn.execute(sql, params).fetchall()
            fts_expr = relaxed
        conn.close()

        results = []
        for r in rows:
            c_title, p_title, page, st, ed, url, zh, en, _ = r
            st_m, st_s = int(st // 60), int(st % 60)
            ed_m, ed_s = int(ed // 60), int(ed % 60)
            results.append({
                "course": c_title,
                "part": p_title,
                "page": page,
                "time_range": f"{st_m:02d}:{st_s:02d} – {ed_m:02d}:{ed_s:02d}",
                "bili_url": url,
                "snippet_zh": truncate_snippet(zh),
                "snippet_en": truncate_snippet(en),
            })

        return jsonify({
            "query": query,
            "expanded_fts": fts_expr,
            "count": len(results),
            "results": results,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5050"))
    print(f"Starting BJJ RAG Read-Only Web UI on http://127.0.0.1:{port} (DB={DB_PATH})")
    app.run(host="127.0.0.1", port=port, debug=False)
