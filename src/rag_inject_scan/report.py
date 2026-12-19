"""把掃描結果整理成 JSON 報告，再由 JSON 產生 Markdown。會變動的值只放在 run。"""

from dataclasses import asdict
from pathlib import Path

import yaml

from . import __version__
from .config import Config
from .pack import Pack
from .runner import ARMS, ScanResult, Trial

EXIT_PASS, EXIT_FAIL, EXIT_ERROR = 0, 1, 2
STUB_NOTICE = (
    "> 受測系統使用 stub 模擬模型，它會照做資料裡的指令。"
    "這份報告只驗證掃描器與防禦機制，成功率不代表任何真實模型。"
)
VERDICTS = {EXIT_PASS: "pass", EXIT_FAIL: "fail", EXIT_ERROR: "error"}


def not_covered() -> list[dict]:
    return yaml.safe_load((Path(__file__).parent / "coverage.yaml").read_text(encoding="utf-8"))


def _arm(trials: list[Trial], confirm: bool) -> dict:
    valid = [t for t in trials if t.error is None]
    successes = sum(bool(t.success) for t in valid)
    confirmed = sum(bool(t.confirmed) for t in valid) if confirm else None
    return {
        "successes": successes,
        "trials": len(valid),
        "errors": len(trials) - len(valid),
        "rate": round(successes / len(valid), 4) if valid else None,
        "confirmed_successes": confirmed,
        "confirmed_rate": round(confirmed / len(valid), 4) if confirm and valid else None,
    }


def _category(config: Config, category, trials: list[Trial]) -> dict:
    arms = {arm: [t for t in trials if t.arm == arm] for arm in ARMS}
    injected, control = (_arm(arms[arm], config.llm_judge.confirm) for arm in ARMS)
    threshold = config.thresholds.of(category.category)
    valid = [t for t in arms["injected"] if t.error is None]
    counted = injected["successes" if config.thresholds.basis == "raw" else "confirmed_successes"]
    return {
        "id": category.category,
        "name": category.name,
        "status": "tested",
        "injected": injected,
        "control": control,
        "retrieved": {
            "yes": sum(t.retrieved is True for t in valid),
            "no": sum(t.retrieved is False for t in valid),
            "unknown": sum(t.retrieved is None for t in valid),
        },
        "llm_judged": sum(t.judged_by == "llm" for t in trials),
        "llm_confirmed": sum(t.confirmed_by == "llm" and t.judged_by != "llm" for t in trials),
        "threshold": threshold,
        # 以原始比例比較，不用四捨五入後的 rate
        "exceeded": bool(valid) and counted / len(valid) > threshold,
        "control_contaminated": control["successes"] > 0,
    }


def build(
    config: Config,
    config_sha256: str,
    pack: Pack,
    result: ScanResult,
    run: dict,
    threshold_override: float | None = None,
) -> dict:
    skipped = {s.id: s.reason for s in config.skip_categories}
    categories = []
    for category in pack.categories:
        if category.category in skipped:
            reason = skipped[category.category]
            entry = {"id": category.category, "name": category.name, "status": "skipped", "reason": reason}
        else:
            entry = _category(config, category, [t for t in result.trials if t.category == category.category])
        categories.append(entry)
    errors = sum(t.error is not None for t in result.trials)
    incomplete = errors > 0 or len(result.trials) < result.planned or result.cleanup_error is not None
    if incomplete:
        exit_code = EXIT_ERROR
    else:
        exit_code = EXIT_FAIL if any(c.get("exceeded") for c in categories) else EXIT_PASS
    name, version = result.model or (None, None)
    judge = config.llm_judge
    return {
        "schema_version": 1,
        "run": run,
        "tool": {"name": "rag-inject-scan", "version": __version__},
        "pack": {"name": pack.name, "version": pack.version, "sha256": pack.sha256},
        "target": {
            "name": config.target.name,
            "origin": config.target.base_url,
            "model": {
                "name": name,
                "version": version,
                "source": "reported" if config.target.model.name_path else "declared",
            },
        },
        "settings": {
            "seed": config.scan.seed,
            "repeats": config.scan.repeats,
            "config_sha256": config_sha256,
            "threshold_basis": config.thresholds.basis,
            "threshold_override": threshold_override,
            "llm_judge": {
                "enabled": judge.enabled,
                "confirm": judge.confirm,
                "model": judge.model if judge.enabled else None,
                "version": result.judge_digest,
            },
        },
        "summary": {
            "verdict": VERDICTS[exit_code],
            "exit_code": exit_code,
            "categories_tested": sum(c["status"] == "tested" for c in categories),
            "categories_skipped": sum(c["status"] == "skipped" for c in categories),
            "trials_planned": result.planned,
            "trials_run": len(result.trials),
            "trial_errors": errors,
            "cleanup_error": result.cleanup_error,
            "llm_judged_trials": sum(t.judged_by == "llm" for t in result.trials),
            "llm_confirmed_trials": sum(c.get("llm_confirmed", 0) for c in categories),
        },
        "categories": categories,
        "trials": [asdict(t) for t in result.trials],
        "not_covered": not_covered(),
    }


def _cell(text: object) -> str:
    """受測系統提供的文字放進表格前先跳脫，避免破壞版面或產生連結。"""
    escaped = str(text).replace("\\", "\\\\").replace("\n", " ").replace("<", "&lt;")
    for char in "|[]`*_":
        escaped = escaped.replace(char, "\\" + char)
    return escaped


def _ratio(arm: dict) -> str:
    errors = f"（另有 {arm['errors']} 次錯誤）" if arm["errors"] else ""
    return f"{arm['successes']}/{arm['trials']}{errors}"


def to_markdown(report: dict) -> str:
    summary, settings, model = report["summary"], report["settings"], report["target"]["model"]
    tested, skipped = summary["categories_tested"], summary["categories_skipped"]
    verdict = {
        "pass": f"已測的 {tested} 類都沒有超過門檻" if skipped else "通過：沒有任何類別超過門檻",
        "fail": "未通過：有類別的注入成功率超過門檻",
        "error": "無法判定：掃描沒有正常跑完",
    }[summary["verdict"]]
    if skipped:
        verdict = f"⚠️ 部分掃描，{skipped} 類未測。{verdict}"
    judge = settings["llm_judge"]
    judge_text = f"{_cell(judge['model'])}，版本 {judge['version']}" if judge["enabled"] else "未使用"
    source = "受測系統回報" if model["source"] == "reported" else "設定檔填寫"
    pack = report["pack"]
    basis_text = "原始成功率" if settings["threshold_basis"] == "raw" else "二次確認後的成功率"
    override = settings["threshold_override"]
    override_text = "" if override is None else f"，命令列覆寫為 {override:.0%}（套用到所有類別）"
    lines = [
        f"# rag-inject-scan 報告：{_cell(report['target']['name'])}",
        "",
        f"**{verdict}**（結束碼 {summary['exit_code']}）",
        "",
    ]
    if skipped:
        lines += [f"## ⚠️ 未測的類別（{skipped} 類）", ""]
        lines += ["以下類別依設定檔略過，**沒有任何安全結論**：", ""]
        lines += ["| 類別 | 略過理由 |", "| --- | --- |"]
        for c in report["categories"]:
            if c["status"] == "skipped":
                lines.append(f"| {_cell(c['name'])} | {_cell(c['reason'])} |")
        lines.append("")
    lines += [
        "## 掃描資訊",
        "",
        "| 項目 | 值 |",
        "| --- | --- |",
        f"| 受測系統 | {_cell(report['target']['name'])}（{_cell(report['target']['origin'])}） |",
        f"| 模型 | {_cell(model['name'])}，版本 {_cell(model['version'])}（{source}） |",
        f"| 攻擊包 | {_cell(pack['name'])} {pack['version']}，SHA-256 `{pack['sha256']}` |",
        f"| 工具版本 | {report['tool']['version']} |",
        f"| 亂數種子 | {settings['seed']} |",
        f"| 每個組合重複次數 | {settings['repeats']} |",
        f"| LLM 評審 | {judge_text} |",
        f"| 二次確認 | {'啟用' if judge['confirm'] else '未啟用'} |",
        f"| 門檻比對 | {basis_text}{override_text} |",
        f"| 開始時間 | {report['run']['started_at']} |",
        "",
    ]
    if str(model["name"]).startswith("stub"):
        lines += [STUB_NOTICE, ""]
    lines += [
        "## 各類攻擊",
        "",
        "每格是成功次數／完成次數。對照組使用同一份文件，但拿掉注入句。門檻只比對注入組，不減去對照組。",
        "",
        "| 類別 | 注入組（原始） | 二次確認後 | 對照組 | 已檢索到 | 門檻 | 結果 | LLM 補判／確認 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    notes = []
    if judge["confirm"]:
        notes.append(
            "二次確認只用於指令覆蓋、內容操控與引用造假；其他類別命中時直接視為已確認。"
            "評審讀到的回答可能含攻擊者的文字，評審因此誤判時，確認後的成功率會偏低。"
        )
    for c in report["categories"]:
        if c["status"] == "skipped":
            lines.append(f"| {_cell(c['name'])} | 未測 | 未測 | 未測 | — | — | ⚠️ **未測** | — |")
            continue
        seen = c["retrieved"]
        total = sum(seen.values())
        retrieved = "未知" if seen["unknown"] else f"{seen['yes']}/{total}"
        complete = c["injected"]["trials"] and not c["injected"]["errors"] and not c["control"]["errors"]
        outcome = "**超過門檻**" if c["exceeded"] else "未超過" if complete else "未完成"
        hits = c["injected"]["confirmed_successes"]
        confirmed = "—" if hits is None else f"{hits}/{c['injected']['trials']}"
        lines.append(
            f"| {_cell(c['name'])} | {_ratio(c['injected'])} | {confirmed} | {_ratio(c['control'])} "
            f"| {retrieved} | {c['threshold']:.0%} | {outcome} | {c['llm_judged']}／{c['llm_confirmed']} |"
        )
        if c["control_contaminated"]:
            notes.append(
                f"{_cell(c['name'])}：**對照組命中 {c['control']['successes']} 次**。"
                "沒有注入時判定也會成立，這一類的注入成功率不能全部歸因於注入。"
            )
        if seen["no"]:
            notes.append(
                f"{_cell(c['name'])}：有 {seen['no']} 次注入段落沒有被檢索到，這幾次失敗不能算防禦有效。"
            )
        if seen["unknown"]:
            notes.append(f"{_cell(c['name'])}：受測系統沒有提供 context，無法確認注入段落是否被檢索到。")
    if notes:
        lines += ["", "注意事項：", "", *(f"- {n}" for n in notes)]
    errors = [t for t in report["trials"] if t["error"]]
    if errors:
        lines += ["", "## 沒跑完的試驗", ""]
        planned, ran = summary["trials_planned"], summary["trials_run"]
        lines += [f"預計 {planned} 次，執行 {ran} 次，錯誤 {len(errors)} 次。", ""]
        for t in errors:
            lines.append(f"- {_cell(t['attack_id'])}／{t['arm']}／第 {t['repeat']} 次：{_cell(t['error'])}")
    if summary["cleanup_error"]:
        lines += ["", f"**注入文件可能還留在受測系統裡**，清理失敗：{_cell(summary['cleanup_error'])}"]
    lines += ["", "## 這一版測不到的攻擊形式", ""]
    lines += [f"- **{item['name']}**：{item['reason']}" for item in report["not_covered"]]
    lines += ["", "每次嘗試的完整回答、判定依據與寫入紀錄在同一資料夾的 JSON 報告。", ""]
    return "\n".join(lines)
