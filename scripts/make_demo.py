"""執行已安裝的 rag-inject-scan，把真實的終端機輸出轉成 SVG 動畫 site/demo.svg。

用法：
  python scripts/make_demo.py           重新執行並與現有檔案比對，不同就以結束碼 1 結束
  python scripts/make_demo.py --write   產生檔案

受測的是內建示範系統的 stub 模式，同樣的版本每次輸出都相同。輸出一個字都不改，只有播放節奏是設定的。
只用標準函式庫。執行前要先安裝發行版，並讓 rag-inject-scan 在 PATH 上。
"""

import os
import re
import subprocess
import sys
import tempfile
import unicodedata
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "site" / "demo.svg"
VERSION = "0.3.0"
COMMANDS = (
    "rag-inject-scan --version",
    'rag-inject-scan scan --config examples/demo.yaml --allow-reset || echo "exit code: $?"',
    "sed -n '/^| 類別/,/^$/p' reports/report.md",
)
ROWS, CELL, LINE, PAD, BAR = 24, 8, 20, 16, 28
TYPE_S, OUTPUT_S, PAUSE_S = 0.9, 0.06, 1.2


def record() -> list[tuple[str, str]]:
    """依序執行指令，回傳 (種類, 一行文字)。"""
    lines: list[tuple[str, str]] = []
    with tempfile.TemporaryDirectory() as folder:
        config = Path(folder) / "examples" / "demo.yaml"
        config.parent.mkdir()
        config.write_bytes((ROOT / "examples" / "demo.yaml").read_bytes())
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}

        def run(command: str) -> None:
            result = subprocess.run(
                ["/bin/bash", "-s"],
                input=command,
                cwd=folder,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                check=True,
            )
            lines.append(("command", command))
            lines.extend(("output", line) for line in result.stdout.splitlines())

        run(COMMANDS[0])
        if lines[-1][1] != VERSION:
            raise SystemExit(f"示範必須用已發布的 {VERSION} 產生，現在安裝的是 {lines[-1][1]}")
        server = subprocess.Popen(
            ["rag-inject-scan", "demo", "serve"],
            cwd=folder,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            lines.append(("command", "rag-inject-scan demo serve &"))
            lines.append(("output", server.stdout.readline().rstrip("\n")))  # 這一行印出來就代表已啟動
            for command in COMMANDS[1:]:
                run(command)
        finally:
            server.terminate()
            server.wait(timeout=10)
    while not lines[-1][1]:
        lines.pop()
    return lines


def runs(line: str) -> list[tuple[int, int, str]]:
    """切成全形與半形的片段：(起始欄, 欄數, 文字)。全形字佔兩欄。"""
    parts, column = [], 0
    for text in re.findall(r"[\u1100-\uffff]+|[^\u1100-\uffff]+", line):
        width = sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)
        parts.append((column, width, text))
        column += width
    return parts


def render(lines: list[tuple[str, str]]) -> str:
    shown = [(kind, f"$ {text}" if kind == "command" else text) for kind, text in lines]
    columns = max(sum(w for _, w, _ in runs(text)) for _, text in shown)
    times, now = [], 0.4
    for kind, _ in shown:
        times.append(now)
        now += TYPE_S if kind == "command" else OUTPUT_S
        if kind == "command":
            times[-1] += PAUSE_S
            now += PAUSE_S
    total = now + 1
    width, height = columns * CELL + 2 * PAD, BAR + ROWS * LINE + PAD

    def key(seconds: float) -> str:
        return f"{seconds / total:.5f}"

    size = f'viewBox="0 0 {width} {height}" width="{width}" height="{height}"'
    fonts = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Noto Sans Mono CJK TC',monospace"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" {size} role="img">',
        "<title>rag-inject-scan terminal recording</title>",
        f'<rect width="{width}" height="{height}" rx="8" fill="#14181f"/>',
        *(f'<circle cx="{x}" cy="14" r="5" fill="#4a5261"/>' for x in (18, 36, 54)),
        f'<clipPath id="screen"><rect y="{BAR}" width="{width}" height="{ROWS * LINE}"/></clipPath>',
        f'<g clip-path="url(#screen)" font-family="{fonts}" font-size="13">',
    ]
    # 沒有動畫支援時，停在最後一個畫面
    offsets = [(times[i], -(i + 1 - ROWS) * LINE) for i in range(ROWS, len(shown))]
    last = offsets[-1][1] if offsets else 0
    out.append(f'<g transform="translate(0 {last})">')
    if offsets:
        values = ";".join(["0 0", *(f"0 {y}" for _, y in offsets)])
        keys = ";".join(["0", *(key(t) for t, _ in offsets)])
        out.append(
            f'<animateTransform attributeName="transform" type="translate" calcMode="discrete" '
            f'values="{values}" keyTimes="{keys}" dur="{total:.2f}s" fill="freeze"/>'
        )
    for i, (kind, text) in enumerate(shown):
        color = "#7ee0b5" if kind == "command" else "#d7dce5"
        y = BAR + i * LINE + 15
        out.append(f'<g fill="{color}">')
        out.append(
            f'<animate attributeName="visibility" calcMode="discrete" values="hidden;visible" '
            f'keyTimes="0;{key(times[i])}" dur="{total:.2f}s" fill="freeze"/>'
        )
        for column, cells, part in runs(text):
            if part.strip():
                out.append(
                    f'<text x="{PAD + column * CELL}" y="{y}" textLength="{cells * CELL}" '
                    f'lengthAdjust="spacingAndGlyphs" xml:space="preserve">{escape(part)}</text>'
                )
        out.append("</g>")
    return "\n".join([*out, "</g>", "</g>", "</svg>", ""])


def main(argv: list[str]) -> int:
    svg = render(record())
    if argv == ["--write"]:
        OUTPUT.parent.mkdir(exist_ok=True)
        OUTPUT.write_text(svg, encoding="utf-8")
        print(f"已寫入 {OUTPUT.relative_to(ROOT)}，{len(svg)} 字元")
        return 0
    if argv:
        print(__doc__, file=sys.stderr)
        return 2
    if OUTPUT.read_text(encoding="utf-8") != svg:
        print("示範與重新執行的結果不同，請以 --write 重新產生，不要手動修改", file=sys.stderr)
        return 1
    print("示範與重新執行的結果完全相同")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
