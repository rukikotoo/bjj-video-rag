import glob
import json
import os
import sys
import time
from faster_whisper import WhisperModel

sys.path.insert(0, r"d:\bjj\scripts")
import kb_tool

MANIFEST_PATH = r"d:\bjj\kb\new_courses_manifest.json"
TMP_AUDIO_DIR = r"d:\bjj\kb\tmp_audio"
TRANSCRIPT_DIR = r"d:\bjj\kb\transcripts"


def find_ready_audio(ep_key: str):
    if not os.path.exists(TMP_AUDIO_DIR):
        return None
    matches = glob.glob(os.path.join(TMP_AUDIO_DIR, f"{ep_key}.*"))
    if any(m.endswith(".part") or m.endswith(".ytdl") for m in matches):
        return None
    audio_files = [
        m for m in matches
        if os.path.splitext(m)[1].lower() in {".m4a", ".mp3", ".webm", ".opus", ".aac", ".mp4"}
        and os.path.getsize(m) > 100 * 1024
    ]
    if not audio_files:
        return None
    path = audio_files[0]
    s1 = os.path.getsize(path)
    time.sleep(1.0)
    if not os.path.exists(path) or os.path.getsize(path) != s1:
        return None
    return path


def main():
    os.makedirs(TMP_AUDIO_DIR, exist_ok=True)
    os.makedirs(TRANSCRIPT_DIR, exist_ok=True)
    while not os.path.exists(MANIFEST_PATH):
        time.sleep(2)

    episodes = json.load(open(MANIFEST_PATH, encoding="utf-8"))
    total = len(episodes)

    print("Loading faster-whisper small on RTX 4060 (CUDA float16) for KB ingestion...", flush=True)
    model = WhisperModel("small", device="cuda", compute_type="float16", local_files_only=True)
    conn = kb_tool.get_conn()
    print(f"Model loaded! Watching {total} episodes for audio -> transcribe -> SQLite FTS5 -> delete audio.", flush=True)

    while True:
        ingested = {k for (k,) in conn.execute("SELECT ep_key FROM episodes")}
        remaining = [ep for ep in episodes if ep["ep_key"] not in ingested]
        if not remaining:
            print(f"\nALL {total}/{total} NEW EPISODES TRANSCRIBED AND INGESTED INTO KNOWLEDGE BASE!", flush=True)
            break

        processed_any = False
        for ep in remaining:
            ep_key = ep["ep_key"]
            tr_path = os.path.join(TRANSCRIPT_DIR, f"{ep_key}.json")

            # If transcript already saved on disk, just ingest it without re-transcribing
            if os.path.exists(tr_path):
                data = json.load(open(tr_path, encoding="utf-8"))
                cnt = kb_tool.ingest_episode(
                    conn=conn,
                    bvid=ep["bvid"],
                    page=ep["page"],
                    course_title=ep["course_title"],
                    series_tag=ep["category"],
                    part_title=ep["part_title"],
                    items=data["segments"],
                    duration=data.get("duration", ep["duration"]),
                    gi_nogi=ep["gi_nogi"],
                )
                print(f"[INGEST-CACHE] {ep_key} -> {cnt} chunks", flush=True)
                processed_any = True
                continue

            audio_path = find_ready_audio(ep_key)
            if not audio_path:
                continue

            processed_any = True
            done_cnt = total - len(remaining)
            print(f"[ASR {done_cnt+1}/{total}] ({ep['tier']}) {ep['course_title']} P{ep['page']:02d}...", flush=True)
            t0 = time.time()
            try:
                segments, info = model.transcribe(
                    audio_path,
                    language="en",
                    beam_size=5,
                    vad_filter=True,
                    word_timestamps=False,
                    initial_prompt=ep.get("prompt", "Brazilian Jiu-Jitsu instructional by John Danaher."),
                )
                seg_list = [
                    {
                        "id": s.id,
                        "start": round(float(s.start), 2),
                        "end": round(float(s.end), 2),
                        "text": s.text.strip(),
                    }
                    for s in segments
                    if s.text.strip()
                ]
                tmp_tr = tr_path + ".tmp"
                with open(tmp_tr, "w", encoding="utf-8") as f:
                    json.dump({
                        "ep_key": ep_key,
                        "bvid": ep["bvid"],
                        "page": ep["page"],
                        "course_title": ep["course_title"],
                        "part_title": ep["part_title"],
                        "duration": info.duration,
                        "segments": seg_list,
                    }, f, ensure_ascii=False)
                os.replace(tmp_tr, tr_path)

                cnt = kb_tool.ingest_episode(
                    conn=conn,
                    bvid=ep["bvid"],
                    page=ep["page"],
                    course_title=ep["course_title"],
                    series_tag=ep["category"],
                    part_title=ep["part_title"],
                    items=seg_list,
                    duration=info.duration,
                    gi_nogi=ep["gi_nogi"],
                )

                # Immediately delete temp audio file to keep disk usage near zero!
                try:
                    os.remove(audio_path)
                    del_msg = "audio deleted"
                except OSError as e:
                    del_msg = f"delete warn: {e}"

                elapsed = time.time() - t0
                print(f"[OK  {done_cnt+1}/{total}] {ep_key}: {len(seg_list)} segs -> {cnt} KB chunks in {elapsed:.1f}s ({info.duration/elapsed:.1f}x RT, {del_msg})", flush=True)
            except Exception as e:
                print(f"[ERR] {ep_key} failed: {e}", flush=True)

        if not processed_any:
            time.sleep(8)


if __name__ == "__main__":
    main()
