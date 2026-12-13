"""后台任务：单站抓取（15–40 秒）和 Claude 分类在线程里运行，网页轮询进度。"""
from __future__ import annotations

import threading
import traceback
import uuid
from dataclasses import asdict, dataclass, field

from ai_signals import collect, llm, pipeline, storage


@dataclass
class Job:
    id: str
    kind: str          # lookup | claude
    domain: str
    steps: list[dict] = field(default_factory=list)   # [{"key": "step_live", "state": "running|done|failed", "detail": ""}]
    status: str = "running"                           # running | done | failed
    error: str = ""

    def step(self, key: str, detail: str = ""):
        for s in self.steps:
            if s["state"] == "running":
                s["state"] = "done"
        self.steps.append({"key": key, "state": "running", "detail": detail})

    def to_dict(self) -> dict:
        return asdict(self)


_jobs: dict[str, Job] = {}
_lock = threading.Lock()


def get(job_id: str) -> Job | None:
    with _lock:
        return _jobs.get(job_id)


def _finish(job: Job, ok: bool, error: str = ""):
    for s in job.steps:
        if s["state"] == "running":
            s["state"] = "done" if ok else "failed"
    job.status = "done" if ok else "failed"
    job.error = error


def _run(job: Job, fn):
    try:
        fn(job)
        job.step("step_done")
        _finish(job, True)
    except Exception as e:  # 任务失败要在页面上显示，而不是静默
        traceback.print_exc()
        _finish(job, False, f"{type(e).__name__}: {e}")


def start(kind: str, domain: str, fn) -> Job:
    job = Job(id=uuid.uuid4().hex[:12], kind=kind, domain=domain)
    with _lock:
        _jobs[job.id] = job
    threading.Thread(target=_run, args=(job, fn), daemon=True).start()
    return job


# ------------------------------------------------------------------ 具体任务

def lookup_job(domain: str, *, wayback: bool, refresh: bool) -> Job:
    def fn(job: Job):
        with storage.connect() as con:
            have_live = con.execute("SELECT 1 FROM raw_files WHERE domain=? AND source='live' AND kind='robots'",
                                    (domain,)).fetchone()
            have_wb = con.execute("SELECT 1 FROM raw_files WHERE domain=? AND source='wayback' AND kind='cdx'",
                                  (domain,)).fetchone()
            if refresh or not have_live:
                job.step("step_live")
                collect.collect_live(con, domain)
                con.commit()
            if wayback and (refresh or not have_wb):
                job.step("step_wayback")
                try:
                    collect.collect_wayback(con, domain)
                except Exception as e:  # Wayback 失败不影响当前结果
                    job.steps[-1]["detail"] = str(e)[:200]
                con.commit()
            job.step("step_analyze")
            pipeline.analyze_site(con, domain)
    return start("lookup", domain, fn)


def claude_job(domain: str) -> Job:
    def fn(job: Job):
        job.step("step_claude")
        with storage.connect() as con:
            def progress(period, i, n):
                job.steps[-1]["detail"] = f"{period} ({i}/{n})"
            pipeline.claude_classify_site(con, domain, progress=progress)
    if not llm.available():
        raise llm.ClaudeUnavailable("no credentials")
    return start("claude", domain, fn)
