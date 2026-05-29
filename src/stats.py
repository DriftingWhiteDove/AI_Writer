"""Chapter quality statistics — dialogue ratio, length, paragraph analysis."""

import re
from pathlib import Path


def _is_dialogue(line: str) -> bool:
    """Check if a line is dialogue (contains 「」 or 『』 or "" quotes or ——)."""
    stripped = line.strip()
    if not stripped:
        return False
    # 中文对话标记
    if stripped.startswith("「") or stripped.startswith("『"):
        return True
    if stripped.startswith('"') and stripped.endswith('"'):
        return True
    if stripped.startswith("“") and stripped.endswith("”"):
        return True
    # 动作+对话混合行也算一半
    if "「" in stripped or "『" in stripped:
        return True
    return False


def analyze(text: str) -> dict:
    """Analyze a chapter and return quality stats."""
    lines = [l for l in text.split("\n") if l.strip()]
    total_chars = len(text.replace("\n", "").replace(" ", ""))
    total_lines = len(lines)

    # 段
    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    para_count = len(paragraphs)
    avg_chars_per_para = round(total_chars / para_count) if para_count else 0

    # 对话统计
    dialogue_lines = sum(1 for l in lines if _is_dialogue(l))
    dialogue_ratio = round(dialogue_lines / total_lines * 100) if total_lines else 0

    # 句子数（以 。！？为界）
    sentences = len(re.findall(r"[。！？\?]", text))
    avg_sentence_len = round(total_chars / sentences) if sentences else 0

    # 短段占比（<=2行算短段）
    short_paras = 0
    for p in paragraphs:
        p_lines = len([l for l in p.split("\n") if l.strip()])
        if p_lines <= 2:
            short_paras += 1
    short_para_ratio = round(short_paras / para_count * 100) if para_count else 0

    return {
        "total_chars": total_chars,
        "total_lines": total_lines,
        "paragraphs": para_count,
        "avg_chars_per_para": avg_chars_per_para,
        "dialogue_lines": dialogue_lines,
        "dialogue_ratio": dialogue_ratio,
        "sentences": sentences,
        "avg_sentence_len": avg_sentence_len,
        "short_paras": short_paras,
        "short_para_ratio": short_para_ratio,
    }


def format_report(stats: dict) -> str:
    """Format stats as readable report."""
    return (
        f"  [Stats] Words: {stats['total_chars']} | Paras: {stats['paragraphs']} | "
        f"Dialogue: {stats['dialogue_ratio']}%\n"
        f"  Avg para: {stats['avg_chars_per_para']}ch | "
        f"Short para: {stats['short_para_ratio']}% | "
        f"Avg sentence: {stats['avg_sentence_len']}ch"
    )


def batch_analyze_book(book_dir: str) -> dict[int, dict]:
    """Analyze all raw chapters in a book."""
    raw_dir = Path(book_dir) / "chapters" / "raw"
    if not raw_dir.exists():
        return {}

    results = {}
    for fpath in sorted(raw_dir.glob("第*.txt")):
        import re as _re
        m = _re.search(r"(\d+)", fpath.stem)
        if not m:
            continue
        ch_num = int(m.group(1))
        text = fpath.read_text(encoding="utf-8")
        results[ch_num] = analyze(text)

    return results


def book_summary(book_dir: str) -> dict:
    """Overall book stats."""
    chapters = batch_analyze_book(book_dir)
    if not chapters:
        return {}

    total_words = sum(s["total_chars"] for s in chapters.values())
    avg_dialogue = round(sum(s["dialogue_ratio"] for s in chapters.values()) / len(chapters))
    avg_short_para = round(sum(s["short_para_ratio"] for s in chapters.values()) / len(chapters))

    return {
        "chapter_count": len(chapters),
        "total_words": total_words,
        "avg_words_per_chapter": round(total_words / len(chapters)),
        "avg_dialogue_ratio": avg_dialogue,
        "avg_short_para_ratio": avg_short_para,
    }
