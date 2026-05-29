#!/usr/bin/env python3
"""AI Novel Writer — CLI entry point.

Usage:
  python main.py             → interactive menu
  python main.py --batch     → batch mode (configured in config.json)
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

# Add project root to path
_project_root = Path(__file__).resolve().parent
sys.path.insert(0, str(_project_root))

from src.utils.api import call, cost_summary
from src.utils.memory import MemoryManager
from src.utils.revision import RevisionTracker
from src.outline_gen import generate as gen_outline, save as save_outline
from src.chapter_writer import ChapterWriter
from src.checker import check_chapter
from src.optimizer import optimize
from src.stats import analyze, batch_analyze_book, book_summary
from src.exporter import export_txt
from src.plot_brainstorm import BrainstormGenerator
from src.story_analyzer import StoryAnalyzer, FRAMEWORKS
from src.writing_plan import WritingPlan

# ── ensure MemoryManager is accessible ──
_MEMORY_CACHE = {}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("main")

BOOKS_DIR = Path(__file__).resolve().parent / "books"


def load_config():
    cfg_path = Path(__file__).resolve().parent / "config.json"
    if cfg_path.exists():
        return json.loads(cfg_path.read_text(encoding="utf-8"))
    return {"platform": {"name": "fanqie"}}


def list_books():
    """Return list of existing book names."""
    if not BOOKS_DIR.exists():
        return []
    return sorted(d.name for d in BOOKS_DIR.iterdir() if d.is_dir() and (d / "outline.json").exists())


def get_book_progress(book_name: str) -> tuple:
    """Return (written_chapters, total_chapters, total_words)."""
    book_dir = BOOKS_DIR / book_name
    raw_dir = book_dir / "chapters" / "raw"
    outline_path = book_dir / "outline.json"

    total = 0
    if outline_path.exists():
        outline = json.loads(outline_path.read_text(encoding="utf-8"))
        total = len(outline.get("chapters", []))

    written = 0
    total_words = 0
    if raw_dir.exists():
        files = sorted(raw_dir.glob("第*.txt"))
        written = len(files)
        for f in files:
            total_words += len(f.read_text(encoding="utf-8"))

    return written, total, total_words


def get_last_chapter(book_name: str) -> int:
    """返回已写的最新章节号，没有则返回0"""
    book_dir = BOOKS_DIR / book_name
    raw_dir = book_dir / "chapters" / "raw"
    if not raw_dir.exists():
        return 0
    files = sorted(raw_dir.glob("第*.txt"))
    if not files:
        return 0
    import re
    nums = []
    for f in files:
        m = re.search(r"(\d+)", f.stem)
        if m:
            nums.append(int(m.group(1)))
    return max(nums) if nums else 0


def delete_book(book_name: str):
    """Delete a book and all its data."""
    import shutil
    book_dir = BOOKS_DIR / book_name
    if not book_dir.exists():
        print(f"错误：找不到 {book_name}")
        return
    confirm = input(f"确定要永久删除《{book_name}》？(输入YES确认): ").strip()
    if confirm == "YES":
        shutil.rmtree(book_dir)
        print(f"✓ 已删除《{book_name}》")
    else:
        print("已取消")


def create_book():
    """Create a new book from a logline."""
    print("\n=== 创建新书 ===")
    logline = input("请输入一句话脑洞（小说核心设定）: ").strip()
    if not logline:
        print("脑洞不能为空！")
        return

    try:
        chapters = int(input("预计章节数（默认 50）: ").strip() or "50")
    except ValueError:
        chapters = 50

    print("\n→ 正在生成大纲，请稍候（约 30~60 秒）...")
    outline = gen_outline(logline, chapters)
    title = outline.get("title", "未命名")

    book_dir = BOOKS_DIR / title
    save_outline(str(book_dir), outline)

    # Init character memory
    MemoryManager(str(book_dir)).init_from_outline(outline.get("characters", []))

    print(f"✓ 大纲生成完成！书名：{title}")
    print(f"  角色：{len(outline.get('characters', []))} 个")
    print(f"  章节：{len(outline.get('chapters', []))} 章")
    print(f"  保存位置：{book_dir}")
    return title


def write_chapters(book_name: str, start: int = 1, end: int = None):
    """Write chapters for an existing book."""
    book_dir = BOOKS_DIR / book_name
    outline_path = book_dir / "outline.json"
    if not outline_path.exists():
        print(f"错误：找不到 {book_name} 的大纲文件")
        return

    outline = json.loads(outline_path.read_text(encoding="utf-8"))
    chapters = outline.get("chapters", [])
    total = len(chapters)

    if end is None or end > total:
        end = total

    print(f"\n=== 开始写《{book_name}》第 {start}~{end} 章 ===")
    print(f"共 {end - start + 1} 章，预计耗时 {(end - start + 1) * 90} 秒\n")

    writer = ChapterWriter(str(book_dir))

    for num in range(start, end + 1):
        ch_info = chapters[num - 1]
        print(f"\n[{num}/{end}] 第{num}章「{ch_info.get('title', '')}」")
        print("  → 正在写...")

        t0 = time.time()
        text = writer.write_chapter(outline, num)
        elapsed = time.time() - t0

        print(f"  ✓ 完成（{elapsed:.0f}s, {len(text)} 字）")

        # Check
        issues = check_chapter(text, num)
        if issues:
            print(f"  ⚠ 发现 {len(issues)} 个问题：")
            for issue in issues[:5]:
                print(f"    - [{issue.get('type','')}] {issue.get('desc','')[:60]}")
            retry = input("  输入 r 自动修复，r+补充要求，回车跳过: ").strip()
            if retry:
                parts = retry.split(maxsplit=1)
                if parts[0].lower() == "r":
                    extra = parts[1] if len(parts) > 1 else ""
                    print(f"  → 正在自动修复 {len(issues)} 个问题...")
                    t0 = time.time()
                    text = writer.rewrite_chapter(outline, num, issues=issues, extra_instruction=extra)
                    elapsed = time.time() - t0
                    print(f"  ✓ 重写完成（{elapsed:.0f}s, {len(text)} 字）")

                    # Secondary check: verify fixes
                    print("  → 二次检查...")
                    remaining = check_chapter(text, num)
                    if remaining:
                        print(f"  ⚠ 仍有 {len(remaining)} 个问题未修复：")
                        for issue in remaining[:3]:
                            print(f"    - [{issue.get('type','')}] {issue.get('desc','')[:60]}")
                    else:
                        print(f"  ✓ 所有问题已修复")

    print(f"\n✓ 第 {start}~{end} 章全部完成！")
    print(f"  原始文件：{book_dir / 'chapters' / 'raw'}")
    print(f"  当前 API 费用：{cost_summary()}")


def optimize_chapters(book_name: str):
    """Run optimizer on raw chapters to produce final versions."""
    cfg = load_config()
    platform = cfg.get("platform", {}).get("name", "fanqie")

    book_dir = BOOKS_DIR / book_name
    raw_dir = book_dir / "chapters" / "raw"
    final_dir = book_dir / "chapters" / "final"

    if not raw_dir.exists():
        print(f"错误：找不到原始章节目录 {raw_dir}")
        return

    raw_files = sorted(raw_dir.glob("第*.txt"))
    if not raw_files:
        print("没有找到需要优化的章节")
        return

    final_dir.mkdir(parents=True, exist_ok=True)
    print(f"\n=== 优化《{book_name}》适配 {platform} ===")
    print(f"共 {len(raw_files)} 章\n")

    for fpath in raw_files:
        name = fpath.stem
        final_path = final_dir / f"{name}.txt"
        if final_path.exists():
            print(f"  ⏭ {name} 已存在，跳过")
            continue

        print(f"  → {name} 正在优化...")
        text = fpath.read_text(encoding="utf-8")
        try:
            optimized = optimize(text, platform)
            final_path.write_text(optimized, encoding="utf-8")
            print(f"  ✓ {name} 完成")
        except Exception as e:
            logger.error("Optimize failed for %s: %s", name, e)

    print(f"\n✓ 优化完成！最终文件：{final_dir}")


def show_stats(book_name: str):
    """显示章节质量统计。"""
    book_dir = BOOKS_DIR / book_name
    if not book_dir.exists():
        print("错误：找不到该作品")
        return

    chapters = batch_analyze_book(str(book_dir))
    if not chapters:
        print("还没有已写章节")
        return

    summary = book_summary(str(book_dir))

    print(f"\n=== 质量统计：《{book_name}》===")
    print(f"  总字数：{summary['total_words']} | 平均每章：{summary['avg_words_per_chapter']}字")
    print(f"  平均对话占比：{summary['avg_dialogue_ratio']}% | 平均短段占比：{summary['avg_short_para_ratio']}%")
    print()

    for num in sorted(chapters):
        s = chapters[num]
        flag = "[WARN]" if s["dialogue_ratio"] < 40 else "[OK]"
        print(f"  第{num:02d}章  {s['total_chars']}字  对话{s['dialogue_ratio']}%  "
              f"短段{s['short_para_ratio']}%  {s['paragraphs']}段  {flag}")
    print()


def export_book(book_name: str):
    """导出章节。"""
    book_dir = BOOKS_DIR / book_name
    if not book_dir.exists():
        print("错误：找不到该作品")
        return

    print(f"\n=== 导出：《{book_name}》===")
    ch_input = input("指定章节号（回车导出全部）: ").strip()
    ch_num = int(ch_input) if ch_input.isdigit() else None

    try:
        path = export_txt(str(book_dir), chapter_num=ch_num)
        print(f"  ✓ 导出成功：{path}")
    except Exception as e:
        print(f"  ✗ 导出失败：{e}")


def show_memory(book_name: str):
    """Display all memory data for a book."""
    book_dir = BOOKS_DIR / book_name
    if not book_dir.exists():
        print("错误：找不到该作品")
        return

    mm = MemoryManager(str(book_dir))

    while True:
        print(f"\n=== 记忆查看：《{book_name}》 ===")
        print("  1. 角色状态")
        print("  2. 章节记忆（前情提要）")
        print("  3. 情节弧进展")
        print("  4. 世界观状态")
        print("  0. 返回主菜单")

        choice = input("\n请选择: ").strip()

        if choice == "0":
            break

        elif choice == "1":
            print(f"\n【角色状态】共 {len(mm.characters.cards)} 个角色")
            for name, card in mm.characters.cards.items():
                print(f"\n  {name}（{card.get('role','')}）")
                print(f"    状态：{card.get('current_status','')}")
                print(f"    性格：{card.get('personality','')[:50]}")
                if card.get("relationships"):
                    print("    关系：")
                    for other, desc in card.get("relationships", {}).items():
                        print(f"      -> {other}：{desc}")
                if card.get("recent_events"):
                    print("    最近事件：")
                    for ev in card["recent_events"][-3:]:
                        print(f"      · {ev}")

        elif choice == "2":
            memories = mm.chapters.get_recent(10)
            if not memories:
                print("\n（还没有章节记忆，写完章节后自动生成）")
            else:
                print(f"\n【章节记忆】最近 {len(memories)} 章")
                for ch in reversed(memories):
                    print(f"\n  第{ch['chapter']}章")
                    print(f"    摘要：{ch.get('summary','')}")
                    for ev in ch.get("key_events", []):
                        print(f"    · {ev}")
                    if ch.get("new_threads"):
                        print("    新线索：")
                        for t in ch["new_threads"]:
                            print(f"      ? {t}")

        elif choice == "3":
            active = mm.plot_arcs.get_active()
            resolved = mm.plot_arcs.get_resolved()
            print(f"\n【情节弧】活跃 {len(active)} 个，已完结 {len(resolved)} 个")
            if active:
                print("\n  进行中：")
                for arc in active:
                    print(f"    · {arc['name']}（涉及第{arc['start_chapter']}-{arc['last_chapter']}章）")
                    for ev in arc.get("events", [])[-3:]:
                        print(f"      - {ev}")
            if resolved:
                print("\n  已完结：")
                for arc in resolved:
                    print(f"    ? {arc['name']}")

        elif choice == "4":
            wd = mm.world.data
            print(f"\n【世界观状态】")
            print(f"\n  地点（{len(wd.get('locations',{}))} 个）：")
            for name, loc in wd.get("locations", {}).items():
                print(f"    {name}：{loc.get('status','')}")
            print(f"\n  关键物品（{len(wd.get('items',[]))} 个）：")
            for item in wd.get("items", []):
                print(f"    · {item.get('name','')} -> {item.get('owner','')}")
            print(f"\n  时间线（{len(wd.get('timeline',[]))} 条记录）：")
            for ev in wd.get("timeline", [])[-10:]:
                print(f"    第{ev['chapter']}章：{ev['event']}")

        else:
            print("无效选项")


def show_revisions(book_name: str):
    """显示创作修订历史，可导出审计报告。"""
    book_dir = BOOKS_DIR / book_name
    if not book_dir.exists():
        print("错误：找不到该作品")
        return

    tracker = RevisionTracker(str(book_dir))

    while True:
        print(f"\n=== 创作记录：《{book_name}》 ===")
        history = tracker.get_all_history()
        if not history:
            print("  （暂无创作记录，写章节后自动生成）")

            print("\n选项：")
            print("  0. 返回主菜单")
            choice = input("\n请选择: ").strip()
            if choice == "0":
                break
            continue

        # 按章节汇总
        by_ch: dict[int, list[dict]] = {}
        for r in history:
            by_ch.setdefault(r["chapter"], []).append(r)

        print(f"  总修订次数：{len(history)}")
        print(f"  涉及章节：{len(by_ch)} 章")
        print()

        for ch_num in sorted(by_ch):
            versions = by_ch[ch_num]
            latest = versions[-1]
            print(f"  第{ch_num}章 — {len(versions)} 个版本，最终版 {latest['chars']} 字")
            for v in versions:
                src = "🤖 AI" if v["source"] == "ai" else "👤 人工"
                inst = f" → {v['instruction'][:30]}" if v.get("instruction") else ""
                print(f"    v{v['version']}  {v['timestamp'][:16]}  {v['chars']}字  {src}{inst}")

        print("\n选项：")
        print("  1. 导出完整审计报告（Markdown）")
        print("  0. 返回主菜单")

        choice = input("\n请选择: ").strip()

        if choice == "0":
            break
        elif choice == "1":
            output = str(book_dir / "创作过程审计报告.md")
            md = tracker.export_audit(output)
            print(f"  ✓ 已导出到：{output}")
            print(f"  （共 {len(history)} 条修订记录，可作为著作权证明）")


def interactive():
    """Interactive menu."""
    cfg = load_config()
    print("=" * 50)
    print("  AI 网文写作工具 v2.0")
    print("  目标平台：%s" % cfg.get("platform", {}).get("name", "fanqie"))
    print("  记忆系统：角色卡 + 章节记忆 + 情节弧 + 世界观")
    print("=" * 50)

    while True:
        books = list_books()
        print("\n作品列表：")
        if books:
            for i, name in enumerate(books, 1):
                written, total, words = get_book_progress(name)
                pct = f"{written}/{total}" if total else "?"
                words_k = f"{words//1000}k" if words else ""
                icon = "[x]" if written and written >= total else ("[*]" if written else "   ")
                print(f"  {i}. {name}  [{pct}] {words_k}  {icon}")
        else:
            print("  （暂无）")

        print("\n选项：")
        print("  1. 创建新书")
        if books:
            print("  2. 续写章节")
            print("  3. 优化章节（适配平台）")
            print("  4. 查看记忆")
            print("  5. 创作记录（著作权证明）")
            print("  6. 删除作品")
            print("  7. 查看质量统计")
            print("  8. 导出章节")
            print("  9. 情节脑暴")
            print(" 10. 故事结构分析")
            print(" 11. 写作计划")
        print("  w. 启动 Web UI")
        print("  0. 退出")

        choice = input("\n请选择: ").strip()

        if choice == "0":
            print(cost_summary())
            print("再见！")
            break
        elif choice == "1":
            create_book()
        elif choice == "2" and books:
            print("\n选择要续写的作品：")
            for i, name in enumerate(books, 1):
                written, total, _ = get_book_progress(name)
                print(f"  {i}. {name} [已写{written}/{total}章]")
            try:
                idx = int(input("编号: ").strip()) - 1
                if 0 <= idx < len(books):
                    name = books[idx]
                    outline = json.loads((BOOKS_DIR / name / "outline.json").read_text(encoding="utf-8"))
                    total = len(outline.get("chapters", []))
                    last = get_last_chapter(name)
                    default_start = last + 1 if last < total else total
                    start = int(input(f"从第几章开始（1~{total}，默认{default_start}）: ").strip() or str(default_start))
                    end = int(input(f"到第几章结束（{start}~{total}）: ").strip() or str(total))
                    if start > end or start < 1 or end > total:
                        print("无效范围")
                    else:
                        write_chapters(name, start, end)
            except (ValueError, IndexError):
                print("无效输入")
        elif choice == "3" and books:
            print("\n选择要优化的作品：")
            for i, name in enumerate(books, 1):
                written, total, _ = get_book_progress(name)
                print(f"  {i}. {name} [已写{written}章]")
            try:
                idx = int(input("编号: ").strip()) - 1
                if 0 <= idx < len(books):
                    optimize_chapters(books[idx])
            except (ValueError, IndexError):
                print("无效输入")
        elif choice == "4" and books:
            print("\n选择要查看记忆的作品：")
            for i, name in enumerate(books, 1):
                print(f"  {i}. {name}")
            try:
                idx = int(input("编号: ").strip()) - 1
                if 0 <= idx < len(books):
                    show_memory(books[idx])
            except (ValueError, IndexError):
                print("无效输入")
        elif choice == "5" and books:
            print("\n选择要查看创作记录的作品：")
            for i, name in enumerate(books, 1):
                written, total, _ = get_book_progress(name)
                print(f"  {i}. {name} [已写{written}章]")
            try:
                idx = int(input("编号: ").strip()) - 1
                if 0 <= idx < len(books):
                    show_revisions(books[idx])
            except (ValueError, IndexError):
                print("无效输入")
        elif choice == "6" and books:
            print("\n选择要删除的作品：")
            for i, name in enumerate(books, 1):
                print(f"  {i}. {name}")
            try:
                idx = int(input("编号: ").strip()) - 1
                if 0 <= idx < len(books):
                    delete_book(books[idx])
            except (ValueError, IndexError):
                print("无效输入")
        elif choice == "7" and books:
            print("\n选择要查看统计的作品：")
            for i, name in enumerate(books, 1):
                written, total, _ = get_book_progress(name)
                print(f"  {i}. {name} [已写{written}章]")
            try:
                idx = int(input("编号: ").strip()) - 1
                if 0 <= idx < len(books):
                    show_stats(books[idx])
            except (ValueError, IndexError):
                print("无效输入")
        elif choice == "8" and books:
            print("\n选择要导出的作品：")
            for i, name in enumerate(books, 1):
                written, total, _ = get_book_progress(name)
                print(f"  {i}. {name} [已写{written}章]")
            try:
                idx = int(input("编号: ").strip()) - 1
                if 0 <= idx < len(books):
                    export_book(books[idx])
            except (ValueError, IndexError):
                print("无效输入")
        elif choice == "9" and books:
            print("\n选择要脑暴的作品：")
            for i, name in enumerate(books, 1):
                written, total, _ = get_book_progress(name)
                print(f"  {i}. {name} [已写{written}章]")
            try:
                idx = int(input("编号: ").strip()) - 1
                if 0 <= idx < len(books):
                    show_plot_brainstorm(books[idx])
            except (ValueError, IndexError):
                print("无效输入")
        elif choice == "10" and books:
            print("\n选择要分析的作品：")
            for i, name in enumerate(books, 1):
                written, total, _ = get_book_progress(name)
                print(f"  {i}. {name} [已写{written}章]")
            try:
                idx = int(input("编号: ").strip()) - 1
                if 0 <= idx < len(books):
                    show_story_analysis(books[idx])
            except (ValueError, IndexError):
                print("无效输入")
        elif choice == "11" and books:
            print("\n选择要查看计划的作品：")
            for i, name in enumerate(books, 1):
                written, total, _ = get_book_progress(name)
                print(f"  {i}. {name} [已写{written}章]")
            try:
                idx = int(input("编号: ").strip()) - 1
                if 0 <= idx < len(books):
                    show_writing_plan(books[idx])
            except (ValueError, IndexError):
                print("无效输入")
        elif choice.lower() == "w":
            print("\n→ 启动 Web UI（http://localhost:5566）...")
            from web import app
            app.run(host="0.0.0.0", port=5566, debug=False)
        else:
            print("无效选项")


def show_plot_brainstorm(book_name: str):
    """Interactive plot brainstorming session."""
    book_dir = BOOKS_DIR / book_name
    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    latest = get_last_chapter(book_name) or 1
    generator = BrainstormGenerator(str(book_dir))

    while True:
        print(f"\n=== 情节脑暴：《{book_name}》===")
        print("  1. 生成剧情转折方案")
        print("  2. 生成角色发展方向")
        print("  3. 生成支线情节建议")
        print("  4. 自定义提问")
        print("  5. 查看历史脑暴记录")
        print("  0. 返回主菜单")

        choice = input("\n请选择: ").strip()

        if choice == "0":
            break
        elif choice == "5":
            history = generator.get_history()
            if not history:
                print("  （暂无脑暴记录）")
            else:
                for s in reversed(history[-10:]):
                    sel = f"[已采纳#{s['selected_index']+1}]" if s.get("selected_index") is not None else ""
                    print(f"  [{s['id']}] {s['type_label']} {s['timestamp'][:16]} {sel}")
            continue
        elif choice in ("1", "2", "3"):
            btype = {"1": "plot_twist", "2": "character_arc", "3": "subplot"}[choice]
            focus = ""
            if btype == "character_arc":
                focus = input("指定角色名（回车针对所有角色）: ").strip()
            print("\n→ 正在生成创意，请稍候...")
            try:
                ideas = generator.generate(btype, outline, latest, count=5, focus=focus)
                print(f"\n✓ 生成了 {len(ideas)} 个创意方案：\n")
                for i, idea in enumerate(ideas, 1):
                    risk = idea.get("risk_level", "中")
                    risk_icon = {"高": "!!", "中": "!", "低": ""}.get(risk, "")
                    print(f"  [{i}] {idea['title']}  [{risk}风险]{risk_icon}")
                    print(f"      类型：{idea.get('type', '')}")
                    print(f"      描述：{idea.get('description', '')[:120]}")
                    print()

                sel = input("输入编号采纳创意，a 全部重新生成，回车跳过: ").strip()
                if sel.isdigit():
                    idx = int(sel) - 1
                    if 0 <= idx < len(ideas):
                        sessions = generator.get_history()
                        generator.select_idea(sessions[-1]["id"], idx, create_arc=True)
                        print(f"  ✓ 已采纳「{ideas[idx]['title']}」，已保存为情节弧")
            except Exception as e:
                print(f"  ✗ 生成失败：{e}")
        elif choice == "4":
            focus = input("请输入你想脑暴的具体问题: ").strip()
            if focus:
                print("\n→ 正在生成创意...")
                try:
                    ideas = generator.generate("custom", outline, latest, focus=focus)
                    for i, idea in enumerate(ideas, 1):
                        print(f"\n  [{i}] {idea['title']}")
                        print(f"      类型：{idea.get('type', '')}")
                        print(f"      描述：{idea.get('description', '')[:120]}")
                except Exception as e:
                    print(f"  ✗ 生成失败：{e}")


def show_story_analysis(book_name: str):
    """Interactive story structure analysis."""
    book_dir = BOOKS_DIR / book_name
    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    analyzer = StoryAnalyzer(str(book_dir))

    while True:
        print(f"\n=== 故事结构分析：《{book_name}》===")
        print("  1. 分析单章")
        print("  2. 分析全书")
        print("  3. 张力曲线分析")
        print("  0. 返回主菜单")

        choice = input("\n请选择: ").strip()

        if choice == "0":
            break
        elif choice == "1":
            max_ch = get_last_chapter(book_name)
            if max_ch == 0:
                print("  （还没有已写章节）")
                continue
            ch = int(input(f"输入章节号（1~{max_ch}）: ").strip() or "1")
            print("\n→ 正在分析...")
            try:
                analysis = analyzer.analyze_chapter(outline, ch)
                _display_chapter_analysis(analysis)
            except Exception as e:
                print(f"  ✗ 分析失败：{e}")
        elif choice == "2":
            print("\n→ 正在分析全书...")
            try:
                analysis = analyzer.analyze_book(outline)
                _display_book_analysis(analysis)
            except Exception as e:
                print(f"  ✗ 分析失败：{e}")
        elif choice == "3":
            print("\n→ 正在生成张力曲线...")
            try:
                tension = analyzer.get_tension_curve(outline)
                _display_tension_curve(tension)
            except Exception as e:
                print(f"  ✗ 分析失败：{e}")


def show_writing_plan(book_name: str):
    """Display and manage writing plan."""
    book_dir = BOOKS_DIR / book_name
    outline = json.loads((book_dir / "outline.json").read_text(encoding="utf-8"))
    plan = WritingPlan(str(book_dir))

    while True:
        print(f"\n=== 写作计划：《{book_name}》===")
        if not plan._plan:
            print("  （暂无写作计划）")
            print("\n选项：")
            print("  1. 从大纲生成写作计划")
        else:
            progress = plan.get_progress()
            p = progress
            print(f"  进度：{p.get('written_chapters', 0)}/{p.get('total_chapters', 0)} ({p.get('progress_pct', 0)}%)")
            print("\n选项：")
            print("  1. 重新生成写作计划")
            print("  2. 查看详细计划")
            print("  3. 导出计划为 Markdown")
            print("  4. 查看章节进度详情")
        print("  0. 返回主菜单")

        choice = input("\n请选择: ").strip()

        if choice == "0":
            break
        elif choice == "1":
            print("\n→ 正在从大纲生成计划...")
            try:
                plan.generate(outline)
                print("  ✓ 写作计划生成完成！")
                progress = plan.get_progress()
                p = progress
                print(f"  共 {p.get('total_chapters', 0)} 章，已写 {p.get('written_chapters', 0)} 章")
            except Exception as e:
                print(f"  ✗ 生成失败：{e}")
        elif choice == "2" and plan._plan:
            _display_plan_detail(plan._plan)
        elif choice == "3" and plan._plan:
            try:
                md = plan.export_markdown()
                md_path = book_dir / "写作计划.md"
                md_path.write_text(md, encoding="utf-8")
                print(f"  ✓ 已导出到：{md_path}")
            except Exception as e:
                print(f"  ✗ 导出失败：{e}")
        elif choice == "4" and plan._plan:
            progress = plan.get_progress()
            for d in progress.get("detailed", []):
                icon = "✓" if d["status"] == "completed" else " "
                print(f"  [{icon}] 第{d['chapter']:02d}章「{d.get('title', '')}」{d.get('difficulty', '')}")


def _display_chapter_analysis(analysis: dict):
    """Display a single chapter analysis result."""
    scores = analysis.get("overall_score", {})
    print(f"\n📊 第{analysis.get('chapter', '?')}章 分析结果：")
    print(f"  张力：{scores.get('tension', '-')}/10  "
          f"节奏：{scores.get('pacing', '-')}/10  "
          f"对话：{scores.get('dialogue_effectiveness', '-')}/10  "
          f"钩子：{scores.get('hook_strength', '-')}/10")
    print(f"  分析框架：{analysis.get('framework_used', '-')}")

    if analysis.get("strengths"):
        print("\n  ✅ 优点：")
        for s in analysis["strengths"]:
            print(f"    · {s}")
    if analysis.get("weaknesses"):
        print("\n  ⚠️ 不足：")
        for w in analysis["weaknesses"]:
            print(f"    · {w}")
    if analysis.get("suggestions"):
        print("\n  💡 改进建议：")
        for s in analysis["suggestions"]:
            print(f"    [{s.get('priority', '中')}] {s.get('action', '')}")


def _display_book_analysis(analysis: dict):
    """Display full book analysis result."""
    summary = analysis.get("summary", {})
    print(f"\n📊 全书分析：共 {summary.get('total_chapters', 0)} 章")
    print(f"  平均张力：{summary.get('avg_tension', '-')}/10  "
          f"平均节奏：{summary.get('avg_pacing', '-')}/10  "
          f"平均对话占比：{summary.get('avg_dialogue', '-')}%")

    if analysis.get("tension_curve"):
        print("\n  张力曲线：")
        for tp in analysis["tension_curve"]:
            bar = "█" * max(1, int(tp.get("tension_level", 0)))
            print(f"    第{tp['chapter']:02d}章 {bar} {tp.get('tension_level', 0)}")

    if analysis.get("suggestions"):
        print("\n  💡 改进建议（按优先级）：")
        for s in analysis["suggestions"][:10]:
            print(f"    [{s.get('priority', '中')}] 第{s.get('chapter', '?')}章：{s.get('action', '')[:80]}")

    if analysis.get("structural_issues"):
        print("\n  ⚠️ 结构问题：")
        for iss in analysis["structural_issues"][:5]:
            print(f"    [{iss.get('type', '')}] 第{iss.get('chapter', '?')}章：{iss.get('desc', '')[:80]}")


def _display_tension_curve(tension: dict):
    """Display tension curve analysis."""
    print(f"\n📈 张力曲线分析")
    print(f"  整体形态：{tension.get('overall_shape', '-')}")
    print(f"  评价：{tension.get('analysis', '')}")

    if tension.get("tension_points"):
        print("\n  逐章张力：")
        for tp in tension["tension_points"]:
            bar = "█" * max(1, int(tp.get("tension_level", 0)))
            event = tp.get("event", "")
            print(f"    第{tp['chapter']:02d}章 {bar} {tp.get('tension_level', 0)}  {event}")

    if tension.get("flat_zones"):
        print("\n  🟡 张力不足区域：")
        for z in tension["flat_zones"]:
            print(f"    第{z.get('chapters', '')}章：{z.get('reason', '')}")

    if tension.get("adjustment_suggestions"):
        print("\n  💡 调整建议：")
        for s in tension["adjustment_suggestions"]:
            print(f"    第{s.get('chapters', '')}章：{s.get('suggestion', '')}")


def _display_plan_detail(plan_data: dict):
    """Display detailed writing plan."""
    phase_summary = plan_data.get("phase_summary", [])
    print("\n📋 写作计划详情")
    for phase in phase_summary:
        print(f"\n【{phase.get('phase', '')}】")
        print(f"  目的：{phase.get('purpose', '')}")
        if phase.get("key_milestones"):
            for m in phase["key_milestones"]:
                print(f"    · {m}")

    print("\n  章节计划：")
    for pc in plan_data.get("plan", []):
        status = "✓" if pc.get("status") == "completed" else " "
        print(f"    [{status}] 第{pc['chapter']}章「{pc.get('title', '')}」"
              f" {pc.get('difficulty', '')} {pc.get('narrative_function', '')}")


def batch():
    """Batch mode: write ALL unfinished chapters for ALL books, unattended."""
    books = list_books()
    if not books:
        print("没有找到作品，无法执行批量模式。")
        return

    print(f"=== 批量模式：共 {len(books)} 部作品 ===\n")
    for name in books:
        outline_path = BOOKS_DIR / name / "outline.json"
        outline = json.loads(outline_path.read_text(encoding="utf-8"))
        total = len(outline.get("chapters", []))
        last = get_last_chapter(name)

        if last >= total:
            print(f"  ✓ 《{name}》已全部完成 ({total}/{total})")
            continue

        print(f"  → 《{name}》续写第 {last+1}~{total} 章...")
        try:
            write_chapters(name, last + 1, total)
            print(f"  ✓ 《{name}》批量完成\n")
        except Exception as e:
            logger.error("Batch write failed for %s: %s", name, e)
            print(f"  ✗ 《{name}》失败: {e}\n")

    print(cost_summary())
    print("批量模式执行完毕。")


def main():
    parser = argparse.ArgumentParser(description="AI Novel Writer")
    parser.add_argument("--batch", action="store_true", help="Batch mode (write all unfinished chapters)")
    args = parser.parse_args()

    if args.batch:
        batch()
        return

    interactive()


if __name__ == "__main__":
    main()
