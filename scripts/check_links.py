"""檢查 README、介紹頁、SECURITY.md 與 docs/ 裡主要文件沒有失效連結。只用標準函式庫與 curl，不需要登入。

指向本 repo main 分支的檔案與介紹頁的網址，會對應到本地檔案檢查，這樣 PR 合併前就能驗。
其他網址實際連線。

`--local` 只檢查本地的部分，不連網，PR 的 docs job 使用。
`--external` 只檢查外部網址，每日排程的 links-external 使用。不加參數就兩者都檢查。
"""

import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parent.parent
FILES = (
    "README.md",
    "README.zh-TW.md",
    "SECURITY.md",
    "docs/CLAIMS.md",
    "docs/THREAT_MODEL.md",
    "docs/BACKLOG.md",
    "docs/interviews/GUIDE.md",
    "site/index.html",
    "site/zh-TW/index.html",
)
REPO = re.compile(r"https://github\.com/yongxinc/rag-inject-scan/(?:blob|tree)/main/(.*)")
SITE = re.compile(r"https://yongxinc\.github\.io/rag-inject-scan/(.*)")


class Page(HTMLParser):
    """收集連結與 id。"""

    def __init__(self, text: str):
        super().__init__()
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("href", "src") and value:
                self.links.append(value)
            elif name == "id" and value:
                self.ids.add(value)


def without_code(text: str) -> str:
    return re.sub(r"`[^`\n]*`", "", re.sub(r"(?ms)^```.*?^```$", "", text))


def links(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".html":
        return Page(text).links
    text = without_code(text)
    return re.findall(r"\]\(([^)\s]+)\)", text) + Page(text).links


def anchors(path: Path) -> set[str]:
    """Markdown 標題在 GitHub 上的錨點：轉小寫、去標點、空白換成連字號。"""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".html":
        return Page(text).ids
    text = re.sub(r"(?ms)^```.*?^```$", "", text)
    titles = re.findall(r"(?m)^#{1,6} +(.+?) *$", text)
    return {re.sub(r"[^\w\- ]", "", t.lower()).replace(" ", "-") for t in titles}


def check_local(target: Path, anchor: str) -> str | None:
    if target.is_dir() and (target / "index.html").exists():
        target /= "index.html"
    if not target.resolve().is_relative_to(ROOT) or not target.exists():
        return "檔案不存在"
    if anchor and unquote(anchor) not in anchors(target):
        return f"沒有 #{unquote(anchor)} 這個段落"
    return None


def check_remote(url: str) -> str | None:
    """用 curl 連線：只走 https（轉址後也一樣），逾時、429 與 5xx 會重試。網址從 stdin 傳入。"""
    if re.search(r'["\\\s]', url):
        return "網址含有不合法的字元"
    result = subprocess.run(
        [
            "/usr/bin/curl",
            "--disable",
            "--silent",
            "--show-error",
            "--globoff",
            "--location",
            "--max-redirs",
            "5",
            "--proto",
            "=https",
            "--max-time",
            "30",
            "--retry",
            "3",
            "--retry-delay",
            "10",
            "--output",
            "/dev/null",
            "--write-out",
            "%{http_code}",
            "--config",
            "-",
        ],
        input=f'url = "{quote(url, safe=":/?&=%@+,;~!$()*[]")}"\n',
        capture_output=True,
        text=True,
    )
    if result.returncode:
        return result.stderr.strip() or f"curl 結束碼 {result.returncode}"
    return None if result.stdout == "200" else f"HTTP {result.stdout}"


def resolve(source: Path, link: str) -> tuple[Path, str] | str:
    """本地檔案回傳 (路徑, 錨點)，其他回傳網址。"""
    if found := REPO.fullmatch(link):
        path, _, anchor = found[1].partition("#")
        return ROOT / unquote(path), anchor
    if found := SITE.fullmatch(link):
        path, _, anchor = found[1].partition("#")
        return ROOT / "site" / unquote(path), anchor
    if re.match(r"[a-z]+:", link):
        return link.partition("#")[0]
    path, _, anchor = link.partition("#")
    return (source.parent / unquote(path) if path else source), anchor


def main(argv: list[str]) -> int:
    if argv not in ([], ["--local"], ["--external"]):
        print("用法：check_links.py [--local | --external]", file=sys.stderr)
        return 2
    local, external = argv != ["--external"], argv != ["--local"]
    failures, remote = [], {}
    count = 0
    for name in FILES:
        source = ROOT / name
        for link in links(source):
            target = resolve(source, link)
            if isinstance(target, str) and target.startswith("https://"):
                remote.setdefault(target, name)
            elif local:
                count += 1
                problem = "只允許 https 連結" if isinstance(target, str) else check_local(*target)
                if problem:
                    failures.append(f"{name}：{link}：{problem}")
    if local:
        print(f"檢查 {count} 個內部連結")
    if external:
        for url, name in remote.items():
            if problem := check_remote(url):
                failures.append(f"{name}：{url}：{problem}")
        print(f"實際連線 {len(remote)} 個外部網址")
    print("\n".join(failures) if failures else "連結都有效")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
