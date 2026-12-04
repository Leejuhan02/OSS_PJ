"""CR-02 보조·QR-U-03: 웹 분석을 10개로 제한하고 초과 요청을 한국어로 안내함.

팀의 Render 배포 요청에 따른 웹 입구 제한이다. CLI나 여러 서버의 전체 제한 검사는 아니다.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import threading

from fastapi.testclient import TestClient
import pytest
from starlette.requests import Request
from web_fakes import install_web_source

from oss_check.domain.models import Report
from oss_check.web.main import app
from oss_check.web.routers import pages


class BlockingAnalysis:
    """외부 조회 대신 이벤트로 분석 10개를 진행 중인 상태에 둔다."""

    def __init__(self):
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.release = threading.Event()
        self.active = 0
        self.peak = 0

    def __call__(self, text, **kwargs):
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)
            if self.active == 10:
                self.ready.set()
        try:
            if text == "held" and not self.release.wait(timeout=15):
                raise RuntimeError("분석 대역 종료 신호를 받지 못함")
            return Report("MIT")
        finally:
            with self.lock:
                self.active -= 1


@pytest.fixture
def blocked(monkeypatch):
    install_web_source(monkeypatch)
    analysis = BlockingAnalysis()
    monkeypatch.setattr(pages, "analyze", analysis)
    yield analysis
    analysis.release.set()


def test_eleventh_request_is_rejected_before_form_read(monkeypatch, blocked):
    """CR-02 보조: 10개가 실행 중이면 폼을 읽기 전에 거절하고 일반 화면은 유지함."""
    reads = []
    original_read = pages.read_form

    async def record_read(request):
        reads.append(request)
        return await original_read(request)

    monkeypatch.setattr(pages, "read_form", record_read)
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(client.post, "/analyze", data={"dependency_text": "held"})
                   for _ in range(10)]
        try:
            assert blocked.ready.wait(timeout=5)
            response = client.post("/analyze", data={"dependency_text": "probe"})
            assert response.status_code == 503
            assert "잠시 후 다시 시도해 주세요" in response.text
            assert response.headers["Retry-After"] == "5"
            assert len(reads) == 10
            for path in ("/", "/preview", "/static/style.css"):
                assert client.get(path).status_code == 200
        finally:
            blocked.release.set()
        assert all(f.result(timeout=5).status_code == 200 for f in futures)
        assert client.post("/analyze", data={"dependency_text": "probe"}).status_code == 200
    assert blocked.peak == 10


@pytest.mark.parametrize("error,status", [(ValueError("bad"), 400), (RuntimeError("bad"), 500)])
def test_analysis_failure_does_not_leak_capacity(monkeypatch, error, status):
    """QR-U-03: 처리한 오류와 예상 밖 예외 모두 분석 자리를 돌려준다."""
    install_web_source(monkeypatch)

    def fail_or_return(text, **kwargs):
        if text == "fail":
            raise error
        return Report("MIT")

    monkeypatch.setattr(pages, "analyze", fail_or_return)
    with TestClient(app, raise_server_exceptions=False) as client:
        for _ in range(11):
            assert client.post("/analyze", data={"dependency_text": "fail"}).status_code == status
        assert client.post("/analyze", data={"dependency_text": "probe"}).status_code == 200


def make_request(text):
    body = f"dependency_text={text}".encode()

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    return Request({"type": "http", "method": "POST", "path": "/analyze",
                    "headers": [(b"content-type", b"application/x-www-form-urlencoded")],
                    "scheme": "http", "server": ("testserver", 80), "query_string": b""}, receive)


def test_cancellation_keeps_slot_until_analysis_finishes(blocked):
    """CR-02 보조: 요청이 취소돼도 실행 중인 스레드의 자리를 먼저 풀지 않는다."""
    async def scenario():
        tasks = [asyncio.create_task(pages.receive_input(make_request("held"))) for _ in range(10)]
        try:
            assert await asyncio.to_thread(blocked.ready.wait, 5)
            tasks[0].cancel()
            with pytest.raises(asyncio.CancelledError):
                await tasks[0]
            response = await pages.receive_input(make_request("probe"))
            assert response.status_code == 503
        finally:
            blocked.release.set()
            await asyncio.gather(*tasks, return_exceptions=True)
        assert (await pages.receive_input(make_request("probe"))).status_code == 200

    asyncio.run(scenario())
    assert blocked.peak == 10
