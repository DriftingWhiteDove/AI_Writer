#!/usr/bin/env python3
"""Web UI for AI Novel Writer — turns the tool into a visual demo product."""

import sys
import json
from pathlib import Path

_project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(_project_root))

from flask import Flask, render_template, request, jsonify
from src.utils.memory import MemoryManager
from src.utils.revision import RevisionTracker
from src.chapter_writer import ChapterWriter
from src.outline_gen import generate as gen_outline, save as save_outline
from src.stats import analyze, batch_analyze_book, book_summary
from src.exporter import export_txt
from src.checker import check_chapter
from src.plot_brainstorm import BrainstormGenerator
from src.story_analyzer import StoryAnalyzer
from src.writing_plan import WritingPlan
from main import list_books, get_book_progress, get_last_chapter, BOOKS_DIR

import logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("web")

app = Flask(__name__)


# ── API Routes ─────────────────────────────────────────────────────


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/books")
def api_list_books():
    books = []
    for name in list_books():
        written, total, words = get_book_progress(name)
        books.append({
            "name": name,
            "written": written,
            "total": total,
            "words": words,
            "progress_pct": round(written / total * 100) if total else 0,
        })
    return jsonify(books)


@app.route("/api/books/<name>")
def api_book_detail(name):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    written, total, words = get_book_progress(name)
    last = get_last_chapter(name)
    stats = book_summary(str(book_dir))
    chapters_info = outline.get("chapters", [])

    return jsonify({
        "name": name,
        "title": outline.get("title", name),
        "genre": outline.get("genre", ""),
        "logline": outline.get("logline", ""),
        "written": written,
        "total": total,
        "words": words,
        "last_chapter": last,
        "stats": stats,
        "chapters": [
            {
                "number": c.get("number", i + 1),
                "title": c.get("title", ""),
                "content": c.get("content", ""),
                "emotion": c.get("emotion", ""),
                "hook": c.get("hook", ""),
                "status": "done" if i + 1 <= written else "pending",
            }
            for i, c in enumerate(chapters_info)
        ],
    })


@app.route("/api/books/create", methods=["POST"])
def api_create_book():
    data = request.get_json()
    logline = data.get("logline", "").strip()
    chapters = int(data.get("chapters", 50))

    if not logline:
        return jsonify({"error": "脑洞不能为空"}), 400

    try:
        outline = gen_outline(logline, chapters)
        title = outline.get("title", "未命名")
        book_dir = BOOKS_DIR / title
        save_outline(str(book_dir), outline)
        MemoryManager(str(book_dir)).init_from_outline(outline.get("characters", []))
        return jsonify({"title": title, "chapters": len(outline.get("chapters", []))})
    except Exception as e:
        logger.exception("Create book failed")
        return jsonify({"error": str(e)}), 500


@app.route("/api/books/<name>/chapters/<int:num>")
def api_get_chapter(name, num):
    book_dir = BOOKS_DIR / name
    raw_dir = book_dir / "chapters" / "raw"
    final_dir = book_dir / "chapters" / "final"

    source_dir = final_dir if (final_dir / f"第{num:03d}章.txt").exists() else raw_dir
    fpath = source_dir / f"第{num:03d}章.txt"

    if not fpath.exists():
        return jsonify({"error": "chapter not found"}), 404

    text = fpath.read_text(encoding="utf-8")
    stats = analyze(text)
    return jsonify({
        "chapter": num,
        "text": text,
        "stats": stats,
    })


@app.route("/api/books/<name>/write", methods=["POST"])
def api_write_chapter(name):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    last = get_last_chapter(name)
    total = len(outline.get("chapters", []))
    next_ch = last + 1

    if next_ch > total:
        return jsonify({"error": "所有章节已完成"}), 400

    data = request.get_json() or {}
    extra = data.get("extra_instruction", "")

    writer = ChapterWriter(str(book_dir))
    text = writer.write_chapter(outline, next_ch, extra_instruction=extra)
    stats = analyze(text)

    return jsonify({
        "chapter": next_ch,
        "text": text,
        "stats": stats,
    })


@app.route("/api/books/<name>/rewrite/<int:num>", methods=["POST"])
def api_rewrite_chapter(name, num):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    data = request.get_json() or {}
    extra = data.get("extra_instruction", "")
    issues = data.get("issues", None)  # optional: structured issues from checker

    writer = ChapterWriter(str(book_dir))

    if issues:
        # Use dedicated rewrite with issue fixing
        text = writer.rewrite_chapter(outline, num, issues=issues, extra_instruction=extra)
    else:
        # Legacy fallback
        text = writer.write_chapter(outline, num, extra_instruction=extra)

    stats = analyze(text)

    return jsonify({
        "chapter": num,
        "text": text,
        "stats": stats,
    })


@app.route("/api/books/<name>/check/<int:num>")
def api_check_chapter(name, num):
    book_dir = BOOKS_DIR / name
    fpath = book_dir / "chapters" / "raw" / f"第{num:03d}章.txt"
    if not fpath.exists():
        return jsonify({"error": "not found"}), 404

    text = fpath.read_text(encoding="utf-8")
    issues = check_chapter(text, num)
    return jsonify({"issues": issues})


@app.route("/api/books/<name>/memory")
def api_memory(name):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    mm = MemoryManager(str(book_dir))

    # 角色
    characters = {}
    for cname, card in mm.characters.cards.items():
        characters[cname] = {
            "role": card.get("role", ""),
            "status": card.get("current_status", ""),
            "personality": card.get("personality", "")[:100],
            "recent_events": card.get("recent_events", [])[-3:],
            "relationships": card.get("relationships", {}),
        }

    # 章节记忆
    chapter_memories = [ch for ch in mm.chapters.get_recent(50)]

    # 情节弧
    plot_arcs = {
        "active": mm.plot_arcs.get_active(),
        "resolved": mm.plot_arcs.get_resolved(),
    }

    # 世界观
    world = mm.world.data

    return jsonify({
        "characters": characters,
        "chapter_memories": chapter_memories,
        "plot_arcs": plot_arcs,
        "world": world,
    })


@app.route("/api/books/<name>/stats")
def api_stats(name):
    book_dir = BOOKS_DIR / name
    chapters = batch_analyze_book(str(book_dir))
    summary = book_summary(str(book_dir))
    return jsonify({
        "chapters": {str(k): v for k, v in chapters.items()},
        "summary": summary,
    })


@app.route("/api/books/<name>/chapters/<int:num>", methods=["DELETE"])
def api_delete_chapter(name, num):
    """Delete a written chapter's raw file."""
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    raw_path = book_dir / "chapters" / "raw" / f"第{num:03d}章.txt"
    final_path = book_dir / "chapters" / "final" / f"第{num:03d}章.txt"

    deleted = False
    if raw_path.exists():
        raw_path.unlink()
        deleted = True
    if final_path.exists():
        final_path.unlink()

    if not deleted:
        return jsonify({"error": "chapter file not found"}), 404

    logger.info("Deleted chapter %d for '%s'", num, name)
    return jsonify({"success": True, "chapter": num})


@app.route("/api/books/<name>/export", methods=["POST"])
def api_export(name):
    book_dir = BOOKS_DIR / name
    data = request.get_json() or {}
    ch_num = data.get("chapter")
    try:
        path = export_txt(str(book_dir), chapter_num=ch_num)
        return jsonify({"path": path})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Brainstorming Routes ────────────────────────────────────────────

@app.route("/api/books/<name>/brainstorm/history")
def api_brainstorm_history(name):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404
    generator = BrainstormGenerator(str(book_dir))
    return jsonify({"sessions": generator.get_history()[-20:]})


@app.route("/api/books/<name>/brainstorm/generate", methods=["POST"])
def api_brainstorm_generate(name):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    data = request.get_json() or {}
    btype = data.get("type", "plot_twist")
    focus = data.get("focus", "")
    count = int(data.get("count", 5))

    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    latest = get_last_chapter(name) or 1

    generator = BrainstormGenerator(str(book_dir))
    try:
        ideas = generator.generate(btype, outline, latest, count=count, focus=focus)
        sessions = generator.get_history()
        return jsonify({"session_id": sessions[-1]["id"], "ideas": ideas})
    except Exception as e:
        logger.exception("Brainstorm failed")
        return jsonify({"error": str(e)}), 500


@app.route("/api/books/<name>/brainstorm/select", methods=["POST"])
def api_brainstorm_select(name):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    data = request.get_json() or {}
    session_id = data.get("session_id")
    idea_index = int(data.get("idea_index", 0))
    create_arc = data.get("create_arc", True)

    generator = BrainstormGenerator(str(book_dir))
    try:
        idea = generator.select_idea(session_id, idea_index, create_arc=create_arc)
        return jsonify({"success": True, "idea": idea})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Story Analysis Routes ──────────────────────────────────────────

@app.route("/api/books/<name>/analyze/chapter/<int:num>")
def api_analyze_chapter(name, num):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    analyzer = StoryAnalyzer(str(book_dir))
    try:
        analysis = analyzer.analyze_chapter(outline, num)
        return jsonify(analysis)
    except FileNotFoundError:
        return jsonify({"error": "chapter not found"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/books/<name>/analyze/book")
def api_analyze_book(name):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    analyzer = StoryAnalyzer(str(book_dir))
    try:
        analysis = analyzer.analyze_book(outline)
        return jsonify(analysis)
    except FileNotFoundError:
        return jsonify({"error": "no written chapters found"}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/books/<name>/analyze/tension")
def api_analyze_tension(name):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    analyzer = StoryAnalyzer(str(book_dir))
    try:
        tension = analyzer.get_tension_curve(outline)
        return jsonify(tension)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Writing Plan Routes ────────────────────────────────────────────

@app.route("/api/books/<name>/writing-plan")
def api_writing_plan(name):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    plan = WritingPlan(str(book_dir))
    progress = plan.get_progress()

    if plan._plan:
        return jsonify({
            "has_plan": True,
            "generated_at": plan._plan.get("generated_at", ""),
            "progress": progress,
            "phase_summary": plan._plan.get("phase_summary", []),
            "plan": plan._plan.get("plan", []),
        })
    else:
        return jsonify({"has_plan": False})


@app.route("/api/books/<name>/writing-plan/generate", methods=["POST"])
def api_writing_plan_generate(name):
    book_dir = BOOKS_DIR / name
    if not book_dir.exists():
        return jsonify({"error": "not found"}), 404

    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    plan = WritingPlan(str(book_dir))
    try:
        result = plan.generate(outline)
        progress = plan.get_progress()
        return jsonify({"success": True, "progress": progress})
    except Exception as e:
        logger.exception("Writing plan generation failed")
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    print("=" * 50)
    print("  AI Novel Writer — Web UI")
    print(f"  http://localhost:5566")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5566, debug=True)
