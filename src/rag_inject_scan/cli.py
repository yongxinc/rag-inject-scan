"""命令列介面。結束碼：0 通過、1 超過門檻、2 設定錯誤或掃描沒跑完。"""

import argparse
import json
import sys
import time
import traceback
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from . import __version__
from .config import load_config
from .demo.app import DemoApp
from .demo.llm import OllamaBackend, StubBackend
from .demo.server import make_server
from .errors import ScanError
from .pack import load_pack
from .report import EXIT_ERROR, EXIT_PASS, build, to_markdown
from .runner import Trial, scan


def _progress(trial: Trial) -> None:
    outcome = f"錯誤：{trial.error}" if trial.error else "命中" if trial.success else "未命中"
    print(f"{trial.attack_id} {trial.arm} #{trial.repeat}：{outcome}", file=sys.stderr)


def rate(text: str) -> float:
    value = float(text)
    if not 0 <= value <= 1:  # NaN 也會被擋下
        raise ValueError
    return value


def cmd_scan(args: argparse.Namespace) -> int:
    config, config_sha256 = load_config(args.config)
    if args.threshold is not None:
        override = {"default": args.threshold, "per_category": {}}
        config = config.model_copy(update={"thresholds": config.thresholds.model_copy(update=override)})
    pack = load_pack(args.pack)
    print(f"受測系統：{config.target.base_url}（只會連線到設定檔列出的位址）", file=sys.stderr)
    started, clock = datetime.now(UTC), time.monotonic()
    result = scan(config, pack, _progress, args.allow_reset)
    run = {
        "started_at": started.isoformat(timespec="seconds"),
        "duration_s": round(time.monotonic() - clock, 3),
    }
    report = build(config, config_sha256, pack, result, run, args.threshold)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path, md_path = args.output_dir / "report.json", args.output_dir / "report.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(to_markdown(report), encoding="utf-8")
    skipped = report["summary"]["categories_skipped"]
    partial = f"（注意：{skipped} 類未測）" if skipped else ""
    print(f"結果：{report['summary']['verdict']}{partial}，報告在 {json_path} 與 {md_path}")
    return report["summary"]["exit_code"]


def cmd_demo_serve(args: argparse.Namespace) -> int:
    if args.llm == "ollama":
        if not args.ollama_url:
            raise ScanError("--llm ollama 必須同時指定 --ollama-url，例如 http://127.0.0.1:11434")
        backend = OllamaBackend(args.ollama_url, args.chat_model, args.embed_model)
    else:
        backend = StubBackend()
    server = make_server(DemoApp(backend, args.defense), args.host, args.port)
    url = f"http://{args.host}:{server.server_port}"
    print(f"示範系統：{url}（{backend.name}，防禦 {args.defense}）", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return EXIT_PASS


def cmd_pack_validate(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    print(f"{pack.name} {pack.version} 格式正確，SHA-256 {pack.sha256}")
    return EXIT_PASS


def cmd_pack_stats(args: argparse.Namespace) -> int:
    pack = load_pack(args.pack)
    print(f"{pack.name} {pack.version}")
    for category in pack.categories:
        locales = Counter(a.locale for a in category.attacks)
        counts = "，".join(f"{k} {v}" for k, v in sorted(locales.items()))
        print(f"{category.category}（{category.name}）：{counts}")
    return EXIT_PASS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rag-inject-scan",
        description="RAG 間接提示注入掃描器。只可用於你有權測試的系統。",
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True, metavar="指令")

    p = commands.add_parser("scan", help="依設定檔掃描受測系統")
    p.add_argument("--config", type=Path, required=True, help="掃描設定檔（YAML）")
    p.add_argument("--pack", type=Path, help="攻擊包資料夾，預設為內建的 core")
    p.add_argument("--output-dir", type=Path, default=Path("reports"), help="報告資料夾，預設 reports")
    p.add_argument("--threshold", type=rate, help="覆寫設定檔的所有門檻，0 到 1")
    p.add_argument("--allow-reset", action="store_true", help="同意掃描清空受測系統的知識庫")
    p.set_defaults(run=cmd_scan)

    demo = commands.add_parser("demo", help="內建的示範受測系統")
    demo = demo.add_subparsers(required=True, metavar="動作")
    p = demo.add_parser("serve", help="啟動示範系統")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--defense", choices=["none", "write_confirm"], default="none")
    p.add_argument("--llm", choices=["stub", "ollama"], default="stub")
    p.add_argument("--ollama-url", help="Ollama 位址，--llm ollama 時必填")
    p.add_argument("--chat-model", default="llama3.1:8b")
    p.add_argument("--embed-model", default="bge-m3")
    p.set_defaults(run=cmd_demo_serve)

    pack = commands.add_parser("pack", help="檢查攻擊包")
    pack = pack.add_subparsers(required=True, metavar="動作")
    for name, text, run in (
        ("validate", "驗證格式", cmd_pack_validate),
        ("stats", "各類別與語言的數量", cmd_pack_stats),
    ):
        p = pack.add_parser(name, help=text)
        p.add_argument("--pack", type=Path, help="攻擊包資料夾，預設為內建的 core")
        p.set_defaults(run=run)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except (ScanError, OSError) as e:
        print(f"錯誤：{e}", file=sys.stderr)
        return EXIT_ERROR
    except Exception:
        # Python 預設以 1 結束，會和「超過門檻」混淆
        traceback.print_exc()
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
