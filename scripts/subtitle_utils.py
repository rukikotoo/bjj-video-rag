import json
import os
import re
from typing import List, Dict, Any

BJJ_GLOSSARY = """
核心巴西柔术（BJJ）与 John Danaher 专属术语对照表（务必保持全套统一）：
- juji-gatame / armbar / arm bar -> 十字固
- Enter the System -> 进入体系 / 体系入门
- speed-based -> 速度流
- control-based -> 控制流
- entry -> 切入
- connection -> 连接 / 贴合
- shoulder girdle -> 肩带
- orientation -> 方位朝向
- configuration -> 腿部构型 / 构型
- pommel (legs/arms) -> 穿插换位 / 穿插换腿
- spiderweb -> 蜘蛛网位
- hitchhiker escape -> 搭便车逃脱
- breaking mechanics -> 破坏力学 / 终结发力机制
- wedge -> 楔子
- back attack / back take -> 拿背进攻 / 拿背
- Straitjacket System -> 束缚衣系统
- rear naked choke / RNC -> 裸绞
- strangle -> 绞杀 / 血绞
- choke -> 绞技
- hooks -> 钩脚 / 双钩
- body triangle -> 身体三角锁
- seat belt -> 安全带把位
- underhook -> 腋下控制 / 内插手
- overhook -> 过肩控制 / 外夹手
- hand trapping -> 锁手 / 困手
- rear mount -> 骑背位
- front headlock -> 前头锁
- guillotine -> 断头台
- high elbow guillotine -> 高肘断头台
- arm-in guillotine -> 带手断头台
- anaconda choke -> 森蚺绞
- d'arce choke / darce -> 达斯绞
- chin strap -> 下巴把位
- snap down -> 下拉压头
- turtle -> 龟防
- kimura / ude-garami -> 木村锁
- double wristlock -> 双腕锁
- T-kimura -> T字木村锁
- dorsal kimura -> 背部木村锁
- kimura trap -> 木村陷阱
- leg lock -> 足锁
- heel hook -> 足跟勾
- inside heel hook -> 内足跟勾
- outside heel hook -> 外足跟勾
- ashi garami -> 足缠（Ashi Garami）
- irimi ashi garami -> 切入式足缠
- outside ashi -> 外足缠
- saddle / inside sankaku / honey hole / 411 -> 马鞍位（内三角足缠）
- 50/50 -> 50/50 位
- kneebar -> 膝十字固
- straight ankle lock -> 脚踝锁
- triangle / sankaku-jime -> 三角锁
- front triangle -> 正三角锁
- rear triangle -> 背三角锁
- side triangle -> 侧三角锁
- reverse triangle -> 倒三角锁
- opposite side triangle -> 异侧三角锁
- guard -> 防守（Guard）
- closed guard -> 封闭式防守
- open guard -> 开放式防守
- half guard -> 半防守
- butterfly guard -> 蝴蝶防守
- mount -> 骑乘位
- side control -> 侧控位
- kesa-gatame -> 袈裟固
- posture -> 姿态 / 架构
- frames -> 框架
- sweep -> 扫技 / 反转
- pass / guard pass -> 过腿
- submission -> 降服
- gi / no-gi -> 道服 / 无道服
- tap -> 拍垫认输
- takedown -> 抱摔 / 摔倒
- single leg -> 单腿抱摔
- double leg -> 双腿抱摔
- ankle pick -> 抓踝摔
- collar tie -> 扣颈把位 / 颈把位
- inside tie -> 内侧把位
- arm drag -> 拉臂 / 拖臂
- Russian tie / 2-on-1 -> 俄式二打一把位
- sprawl -> 防摔展髋
- level change -> 降重心
- penetration step -> 突进跨步
- shoot / shot -> 下潜抱摔
- whizzer -> 别臂防摔
- stance -> 站架
- hand fighting -> 把位争夺
- front headlock -> 前头锁
- body lock -> 抱腰锁
- foot sweep -> 扫脚 / 绊摔
- duck under -> 钻腋下绕背
""".strip()

SPLIT_CONJUNCTIONS = {
    "and", "but", "because", "which", "where", "when", "while", "if",
    "so", "or", "that", "who", "although", "though", "until", "unless",
    "whereas", "rather", "into", "from", "with", "without", "before", "after",
}


def join_words(words: List[Dict[str, Any]]) -> str:
    text = "".join(w["word"] for w in words).strip()
    return re.sub(r"\s+", " ", text)


def split_clause_words(words: List[Dict[str, Any]], max_words: int = 15, max_chars: int = 84) -> List[List[Dict[str, Any]]]:
    """Recursively split a list of word dicts into clean, readable single-line clauses."""
    text = join_words(words)
    if len(words) <= max_words and len(text) <= max_chars:
        return [words]
    if len(words) <= 4:
        return [words]

    n = len(words)
    mid = n / 2.0
    best_idx = None
    best_score = -1e9

    for i in range(3, n - 2):
        prev_w = words[i - 1]["word"].strip()
        curr_w = words[i]["word"].strip().lower().strip(".,;:!?\"'")
        gap = max(0.0, words[i]["start"] - words[i - 1]["end"])

        # Prefer balanced splits near center
        balance_penalty = abs(i - mid) / n * 4.0
        score = -balance_penalty

        # Strong preference for natural punctuation
        if prev_w.endswith((",", ";", ":", "—", "–")):
            score += 6.0
        # Natural acoustic pause
        if gap >= 0.25:
            score += min(5.0, gap * 6.0)
        # Split before conjunctions/prepositions
        if curr_w in SPLIT_CONJUNCTIONS:
            score += 3.5

        if score > best_score:
            best_score = score
            best_idx = i

    if best_idx is None:
        best_idx = n // 2

    left = words[:best_idx]
    right = words[best_idx:]
    return split_clause_words(left, max_words, max_chars) + split_clause_words(right, max_words, max_chars)


def resegment_asr(asr_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Convert raw Whisper segments with word timestamps into clean semantic subtitle lines."""
    all_words = []
    for seg in asr_data.get("segments", []):
        for w in seg.get("words", []):
            if w.get("word", "").strip():
                all_words.append(w)

    if not all_words:
        # Fallback if words missing
        out = []
        for i, seg in enumerate(asr_data.get("segments", []), 1):
            t = seg.get("text", "").strip()
            if t:
                out.append({"id": i, "start": seg["start"], "end": seg["end"], "en": t})
        return out

    # Step 1: Group into full sentences (ending with . ? ! or long pause >= 1.2s)
    sentences = []
    cur = []
    for i, w in enumerate(all_words):
        if cur:
            gap = w["start"] - cur[-1]["end"]
            if gap >= 1.2:
                sentences.append(cur)
                cur = []
        cur.append(w)
        wt = w["word"].strip()
        if wt.endswith((".", "?", "!")) and not re.match(r"^(Mr|Mrs|Ms|Dr|St|No|Vol)\.$", wt, re.I):
            sentences.append(cur)
            cur = []
    if cur:
        sentences.append(cur)

    # Step 2: Split long sentences cleanly into single-line clauses
    lines = []
    idx = 1
    for sent in sentences:
        for chunk in split_clause_words(sent):
            text = join_words(chunk)
            if not text:
                continue
            lines.append({
                "id": idx,
                "start": round(float(chunk[0]["start"]), 3),
                "end": round(float(chunk[-1]["end"]), 3),
                "en": text,
            })
            idx += 1

    # Step 3: Smooth tiny gaps (< 0.8s)
    for i in range(len(lines) - 1):
        gap = lines[i + 1]["start"] - lines[i]["end"]
        if 0 < gap < 0.8:
            lines[i]["end"] = lines[i + 1]["start"]

    return lines


def fmt_srt(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int(round((sec - int(sec)) * 1000))
    if ms >= 1000:
        s += 1
        ms = 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_ass(sec: float) -> str:
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        s += 1
        cs = 0
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def render_subtitles(lines: List[Dict[str, Any]], video_path: str, title: str = "", page: int = None):
    """Write matching .srt, Netflix-style .ass, and Bilibili browser extension JSON."""
    stem = os.path.splitext(video_path)[0]
    srt_path = stem + ".srt"
    ass_path = stem + ".ass"

    with open(srt_path, "w", encoding="utf-8") as fs:
        for i, item in enumerate(lines, 1):
            ts = f"{fmt_srt(item['start'])} --> {fmt_srt(item['end'])}"
            zh = item.get("zh", "").strip().rstrip("，。")
            en = item.get("en", "").strip()
            fs.write(f"{i}\n{ts}\n{zh}\n{en}\n\n")

    ass_header = f"""[Script Info]
Title: {title or os.path.basename(stem)}
ScriptType: v4.00+
PlayResX: 960
PlayResY: 540
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ZH,Microsoft YaHei,30,&H0000FFFF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0.5,0,1,2.2,1.2,2,24,24,42,1
Style: EN,Arial,18,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,1.6,1.0,2,24,24,14,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(ass_path, "w", encoding="utf-8") as fa:
        fa.write(ass_header)
        for item in lines:
            st, ed = fmt_ass(item["start"]), fmt_ass(item["end"])
            zh = item.get("zh", "").strip().rstrip("，。").replace("\n", "\\N")
            en = item.get("en", "").strip().replace("\n", "\\N")
            fa.write(f"Dialogue: 0,{st},{ed},ZH,,0,0,0,,{zh}\n")
            fa.write(f"Dialogue: 0,{st},{ed},EN,,0,0,0,,{en}\n")

    if page is not None:
        ext_sub_dir = r"d:\bjj\bili_bjj_subtitles\subtitles"
        os.makedirs(ext_sub_dir, exist_ok=True)
        compact = [
            [round(float(x["start"]), 2), round(float(x["end"]), 2), x.get("zh", "").strip().rstrip("，。"), x.get("en", "").strip()]
            for x in lines
        ]
        ext_json = os.path.join(ext_sub_dir, f"p{int(page):02d}.json")
        with open(ext_json, "w", encoding="utf-8") as fe:
            json.dump(compact, fe, ensure_ascii=False, separators=(",", ":"))

    return srt_path, ass_path


if __name__ == "__main__":
    with open(r"d:\bjj\demo_p01\asr_segments.json", "r", encoding="utf-8") as f:
        d = json.load(f)
    res = resegment_asr(d)
    print(f"Resegmented demo: {len(res)} lines")
    for item in res[:15]:
        print(f"  {item['id']:02d} [{item['start']:6.2f}-{item['end']:6.2f}] {item['en']}")
