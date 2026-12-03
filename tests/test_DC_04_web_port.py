"""DC-04: 같은 웹앱을 로컬 기본 포트와 배포 환경의 PORT로 실행함."""

import pytest
import uvicorn

from oss_check.web import main as web_main


@pytest.mark.parametrize(
    "configured,expected",
    [(None, 8000), ("", 8000), ("10000", 10000), ("18080", 18080)],
    ids=["local-default", "empty-default", "render-port", "custom-port"],
)
def test_server_uses_environment_port(monkeypatch, configured, expected):
    """DC-04: PORT만 바꿔 같은 앱을 실행하며 외부 요청을 받을 주소는 유지함."""
    if configured is None:
        monkeypatch.delenv("PORT", raising=False)
    else:
        monkeypatch.setenv("PORT", configured)
    calls = []

    def fake_run(app, *, host, port):
        calls.append((app, host, port))

    # 서버를 띄우지 않고 시작 설정만 확인한다.
    monkeypatch.setattr(uvicorn, "run", fake_run)
    web_main.run_server()

    assert calls == [(web_main.app, "0.0.0.0", expected)]
