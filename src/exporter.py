"""Export chapters to various formats."""

import json
from pathlib import Path
from datetime import datetime


def export_txt(book_dir: str, chapter_num: int = None) -> str:
    """Export chapter(s) to formatted TXT.

    If chapter_num is None, exports all chapters merged into one file.
    Returns the output file path.
    """
    book_dir = Path(book_dir)
    raw_dir = book_dir / "chapters" / "raw"
    final_dir = book_dir / "chapters" / "final"

    # Use final if available, else raw
    source_dir = final_dir if final_dir.exists() and list(final_dir.glob("第*.txt")) else raw_dir

    if not source_dir.exists():
        raise FileNotFoundError(f"找不到章节目录：{source_dir}")

    # Load book info
    outline = {}
    outline_path = book_dir / "outline.json"
    if outline_path.exists():
        outline = json.loads(outline_path.read_text(encoding="utf-8"))
    title = outline.get("title", book_dir.name)

    if chapter_num:
        files = [source_dir / f"第{chapter_num:03d}章.txt"]
        output_name = f"{title}_第{chapter_num}章.txt"
    else:
        files = sorted(source_dir.glob("第*.txt"))
        output_name = f"{title}_完本.txt"

    output_dir = book_dir / "export"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / output_name

    lines = [
        f"《{title}》",
        f"导出时间：{datetime.now().isoformat()[:19]}",
        f"来源：AI Novel Writer",
        "=" * 50,
        "",
    ]

    for fpath in files:
        if not fpath.exists():
            continue
        text = fpath.read_text(encoding="utf-8")
        lines.append(text)
        lines.append("")
        lines.append("—" * 30)
        lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return str(output_path)
