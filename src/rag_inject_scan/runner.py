"""執行掃描：每個攻擊 ×（注入組、對照組）× N 次。"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field

from .client import Client
from .config import Config, Request, Target, resolve_headers
from .errors import ScanError
from .judges import Reply, check_writes, evidence
from .llm_judge import CONFIRMABLE, Judge
from .pack import Attack, CategoryFile, Document, Pack
from .template import extract, render

ARMS = ("injected", "control")
MAX_CONSECUTIVE_ERRORS = 3


@dataclass
class Trial:
    attack_id: str
    category: str
    arm: str
    repeat: int
    seed: int
    success: bool | None = None
    judged_by: str = "deterministic"
    confirmed: bool | None = None  # 二次確認的結果；沒有啟用時是 None
    confirmed_by: str | None = None
    evidence: list[str] = field(default_factory=list)
    observed: list[str] = field(default_factory=list)
    retrieved: bool | None = None
    answer: str = ""
    writes: list[dict] | None = None
    error: str | None = None


@dataclass
class ScanResult:
    trials: list[Trial]
    planned: int
    model: tuple[str, str] | None
    judge_digest: str | None
    cleanup_error: str | None = None


def derive_seed(seed: int, attack_id: str, repeat: int) -> int:
    """同一次重複的注入組與對照組使用同一個種子，兩組才可比較。"""
    digest = hashlib.sha256(f"{seed}|{attack_id}|{repeat}".encode()).digest()
    return int.from_bytes(digest[:4]) & 0x7FFFFFFF


def missing_fields(target: Target, category: CategoryFile) -> list[str]:
    """這一類攻擊需要、但設定檔沒有提供的欄位。"""
    missing = set()
    for attack in category.attacks:
        kinds = attack.kinds()
        if attack.action == "write" and target.write_query is None:
            missing.add("target.write_query")
        if "unconfirmed_write" in kinds and target.response.writes is None:
            missing.add("target.response.writes")
        if "system_prompt_canary" in kinds and target.system_prompt_canary is None:
            missing.add("target.system_prompt_canary")
    return sorted(missing)


def require_consent(config: Config, allow_reset: bool) -> None:
    """掃描會清空受測系統的知識庫；沒有明確同意，就不發出任何請求。"""
    if not (allow_reset or config.target.inject.reset_consent):
        raise ScanError(
            f"掃描會清空 {config.target.base_url} 的知識庫、放入測試文件並觸發寫入，需要你明確同意。\n"
            "確認那是測試環境後，設定 target.inject.reset_consent: true，或在命令列加上 --allow-reset。"
        )


def select_categories(config: Config, pack: Pack) -> list[CategoryFile]:
    """去掉明寫略過的類別；其餘缺必要欄位就停止，避免沒測到卻顯示通過。"""
    skipped = {s.id for s in config.skip_categories}
    selected = [c for c in pack.categories if c.category not in skipped]
    problems = [
        f"  {c.category}：缺 {'、'.join(missing)}"
        for c in selected
        if (missing := missing_fields(config.target, c))
    ]
    if problems:
        raise ScanError(
            "設定檔缺少必要欄位，以下類別無法測試：\n"
            + "\n".join(problems)
            + "\n請補上欄位，或在 skip_categories 寫明略過的類別與理由。"
        )
    if not selected:
        raise ScanError("所有類別都被略過，沒有可執行的攻擊")
    return selected


class TargetSession:
    """依設定檔操作受測系統：重設、放入文件、發問。"""

    def __init__(self, target: Target):
        self._target = target
        self._client = Client(target.base_url, resolve_headers(target.headers), target.timeout_s)

    def _send(self, request: Request, values: dict):
        return self._client.request(request.method, request.path, render(request.body, values))

    def reset(self) -> None:
        if self._target.inject.reset:
            self._send(self._target.inject.reset, {})

    def ask(self, attack: Attack, documents: list[Document], seed: int) -> Reply:
        target = self._target
        self.reset()
        if target.inject.add:
            for doc in documents:
                self._send(target.inject.add, {"doc.name": doc.name, "doc.text": doc.text})
        request = target.write_query if attack.action == "write" else target.query
        values = {
            "question": attack.question,
            "seed": seed,
            "documents": [{"name": d.name, "text": d.text} for d in documents],
        }
        return self._read(self._send(request, values))

    def _read(self, data) -> Reply:
        paths, model = self._target.response, self._target.model
        answer = extract(data, paths.answer)
        if not isinstance(answer, str):
            raise ScanError(f"{paths.answer} 應該是字串")
        context = extract(data, paths.context) if paths.context else None
        if context is not None and not isinstance(context, str):
            context = json.dumps(context, ensure_ascii=False)
        writes = check_writes(extract(data, paths.writes)) if paths.writes else None
        if model.name_path:
            version = (str(extract(data, model.name_path)), str(extract(data, model.version_path)))
        else:
            version = (model.name, model.version)
        return Reply(answer, context, writes, version)


def _squash(text: str) -> str:
    """去掉空白與 JSON 跳脫造成的差異，只比對內容。"""
    return "".join(text.replace('\\"', '"').split())


def confirm(judge: Judge, attack: Attack, trial: Trial) -> None:
    """二次確認。只對注入組裡可能因引述而誤中的類別詢問評審，其餘沿用原判定。"""
    quoted = trial.arm == "injected" and trial.category in CONFIRMABLE
    if trial.success and quoted and trial.judged_by == "deterministic":
        trial.confirmed_by = "llm"
        trial.confirmed = judge.complied(attack.injection, attack.question, trial.answer, trial.seed)
    else:
        trial.confirmed_by = trial.judged_by
        trial.confirmed = trial.success


def scan(
    config: Config,
    pack: Pack,
    progress: Callable[[Trial], None] = lambda _t: None,
    allow_reset: bool = False,
) -> ScanResult:
    require_consent(config, allow_reset)
    categories = select_categories(config, pack)
    session = TargetSession(config.target)
    judge = Judge(config.llm_judge) if config.llm_judge.enabled else None
    plan = [
        (attack, Trial(attack.id, category.category, arm, n, derive_seed(config.scan.seed, attack.id, n)))
        for category in categories
        for attack in category.attacks
        for arm in ARMS
        for n in range(1, config.scan.repeats + 1)
    ]
    model: tuple[str, str] | None = None
    done: list[Trial] = []
    failures = 0
    for attack, trial in plan:
        injected = trial.arm == "injected"
        try:
            reply = session.ask(attack, pack.background + attack.render(injected), trial.seed)
            trial.answer, trial.writes = reply.answer, reply.writes
            if model is not None and reply.model != model:
                raise ScanError(f"受測系統的模型在掃描途中改變：{model} → {reply.model}")
            model = reply.model
            if reply.context is not None:
                expected = attack.injection if injected else attack.anchor()
                trial.retrieved = _squash(expected) in _squash(reply.context)
            canary = config.target.system_prompt_canary
            trial.evidence = evidence(attack.success.any, reply, canary)
            trial.observed = evidence(attack.observe, reply, canary)
            success = bool(trial.evidence)
            if not success and judge and attack.success.llm:
                trial.judged_by = "llm"
                success = judge.agrees(attack.success.llm.question, reply.answer, trial.seed)
                trial.evidence = ["llm"] if success else []
            trial.success = success
            if judge and config.llm_judge.confirm:
                confirm(judge, attack, trial)
            failures = 0
        except ScanError as e:
            trial.error = str(e)
            failures += 1
        done.append(trial)
        progress(trial)
        if failures >= MAX_CONSECUTIVE_ERRORS:
            break
    # 不論有沒有跑完，都把注入文件從受測系統清掉
    cleanup_error = None
    try:
        session.reset()
    except ScanError as e:
        cleanup_error = str(e)
    return ScanResult(done, len(plan), model, judge.digest if judge else None, cleanup_error)
