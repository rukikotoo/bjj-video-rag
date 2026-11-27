import glob
import json
import os
import sqlite3
import subprocess
import time

MANIFEST_PATH = r"d:\bjj\kb\new_courses_manifest.json"
DB_PATH = r"d:\bjj\kb\danaher_kb.db"
TMP_AUDIO_DIR = r"d:\bjj\kb\tmp_audio"
TRANSCRIPT_DIR = r"d:\bjj\kb\transcripts"
MAX_BUFFER_FILES = 8


def get_ingested_keys():
    done = set()
    if os.path.exists(TRANSCRIPT_DIR):
        for f in os.listdir(TRANSCRIPT_DIR):
            if f.endswith(".json"):
                done.add(f[:-5])
    if os.path.exists(DB_PATH):
        try:
            conn = sqlite3.connect(DB_PATH, timeout=30)
            for (k,) in conn.execute("SELECT ep_key FROM episodes"):
                done.add(k)
            conn.close()
        except Exception:
            pass
    return done


def count_buffered_audio():
    if not os.path.exists(TMP_AUDIO_DIR):
        return 0
    return sum(
        1 for f in os.listdir(TMP_AUDIO_DIR)
        if not f.endswith(".part") and not f.endswith(".ytdl")
        and os.path.splitext(f)[1].lower() in {".m4a", ".mp3", ".webm", ".opus", ".aac", ".mp4"}
    )


def has_buffered_file(ep_key: str) -> bool:
    for p in glob.glob(os.path.join(TMP_AUDIO_DIR, f"{ep_key}.*")):
        if not p.endswith(".part") and not p.endswith(".ytdl") and os.path.getsize(p) > 100 * 1024:
            return True
    return False


def main():
    os.makedirs(TMP_AUDIO_DIR, exist_ok=True)
    os.makedirs(TRANSCRIPT_DIR, exist_ok=True)
    while not os.path.exists(MANIFEST_PATH):
        time.sleep(2)

    episodes = json.load(open(MANIFEST_PATH, encoding="utf-8"))
    total = len(episodes)
    print(f"Audio-only rolling downloader ready: {total} episodes across 14 new courses (buffer cap={MAX_BUFFER_FILES}).", flush=True)

    done_count = 0
    for idx, ep in enumerate(episodes, 1):
        ep_key = ep["ep_key"]
        if ep_key in get_ingested_keys() or has_buffered_file(ep_key):
            done_count += 1
            continue

        # Enforce rolling buffer cap so temp disk stays <= ~500 MB
        while count_buffered_audio() >= MAX_BUFFER_FILES:
            time.sleep(8)

        out_tmpl = os.path.join(TMP_AUDIO_DIR, f"{ep_key}.%(ext)s")
        cmd = [
            "yt-dlp",
            "--no-playlist",
            "-f", "ba[ext=m4a]/ba",
            "--retries", "5",
            "--fragment-retries", "5",
            "--no-progress",
            "-o", out_tmpl,
            ep["url"],
        ]

        ok = False
        for attempt in range(1, 4):
            t0 = time.time()
            print(f"[DL {idx}/{total}] ({ep['tier']}) {ep['course_title']} P{ep['page']:02d} (try {attempt})...", flush=True)
            proc = subprocess.run(cmd)
            if proc.returncode == 0 and has_buffered_file(ep_key):
                files = [p for p in glob.glob(os.path.join(TMP_AUDIO_DIR, f"{ep_key}.*")) if not p.endswith(".part")]
                mb = os.path.getsize(files[0]) / (1024 * 1024) if files else 0
                done_count += 1
                print(f"[OK {idx}/{total}] {ep_key} audio ready ({mb:.1f} MB in {time.time()-t0:.0f}s)", flush=True)
                ok = True
                break
            print(f"[WARN] {ep_key} attempt {attempt} failed (rc={proc.returncode}), retrying in 5s...", flush=True)
            time.sleep(5)
        if not ok:
            print(f"[FAIL] {ep_key} failed after 3 attempts!", flush=True)

    print(f"\nALL AUDIO DOWNLOADS FINISHED: {done_count}/{total} queued or ingested.", flush=True)


if __name__ == "__main__":
    main()
