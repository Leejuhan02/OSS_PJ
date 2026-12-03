import pytest
import requests
from requests.exceptions import Timeout
from oss_check.adapters import pypi_adapter
from oss_check.adapters.pypi_adapter import PyPIPackageSource

# 새로 추가: 모든 테스트가 실행되기 직전에 자동으로 캐시를 비워주는 장치 (순서 의존성 완벽 해결)
@pytest.fixture(autouse=True)
def clear_cache_before_each_test():
    if hasattr(PyPIPackageSource.fetch, "cache_clear"):
        PyPIPackageSource.fetch.cache_clear()

# [강의] 테스트 패턴 — 가짜 객체
#   - monkeypatch 로 time.sleep 을 「기다린 초를 목록에 적기만 하는 함수」로 바꿈
#   - 재시도 간격·횟수는 그대로 확인하면서, 테스트가 실제로 1초씩 기다리지 않게 하려는 것임
@pytest.fixture
def waits(monkeypatch):
    recorded: list[float] = []
    monkeypatch.setattr(pypi_adapter.time, "sleep", recorded.append)
    return recorded

class MockResponse:
    def __init__(self, json_data, status_code):
        self._json_data = json_data
        self.status_code = status_code

    def json(self):
        return self._json_data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(response=self)

def test_fetch_200_ok(monkeypatch):
    """정상 응답 시 info 딕셔너리 반환 및 timeout/헤더 확인"""
    def mock_get(url, **kwargs):
        assert kwargs.get("timeout") == 20
        assert kwargs.get("headers", {}).get("User-Agent") == pypi_adapter.USER_AGENT
        return MockResponse({"info": {"name": "requests", "version": "2.31.0"}}, 200)

    monkeypatch.setattr(requests, "get", mock_get)
    adapter = PyPIPackageSource()
    result = adapter.fetch("requests")
    assert result == {"name": "requests", "version": "2.31.0"}

# [강의] 테스트 패턴 — 가짜 객체
#   - requests.get 을 「받은 헤더를 기록하고 200 을 돌려주는 함수」로 바꿔, 실제로 보낼 헤더를 꺼내 봄
#   - 네트워크 없이(DC-05) 헤더 문자 문제를 잡으려는 것임. 기존 가짜 응답은 헤더를 인코딩하지 않아 이 오류를 놓쳤음
def test_user_agent_is_sendable_header(monkeypatch):
    """CR-03: User-Agent 는 프로젝트 이름과 연락처를 담고, HTTP 헤더로 보낼 수 있는 문자만 씀

    한글이 들어가면 requests 가 헤더를 latin-1 로 바꾸다 UnicodeEncodeError 가 나서 모든 조회가 실패함 (10/31 실측)
    """
    sent: dict[str, str] = {}

    def mock_get(url, **kwargs):
        sent.update(kwargs["headers"])
        return MockResponse({"info": {}}, 200)

    monkeypatch.setattr(requests, "get", mock_get)

    # (이 자리에 있던 구형 캐시 삭제 코드인 PyPIPackageSource._cache.clear()는 제거되었습니다)
    
    PyPIPackageSource().fetch("requests")
    user_agent = sent["User-Agent"]
    user_agent.encode("ascii")                         # 한글이 있으면 여기서 UnicodeEncodeError
    assert user_agent.startswith("oss-check/")         # 프로젝트 이름
    assert "https://github.com/Leejuhan02/OSS_PJ" in user_agent   # 연락처


def test_fetch_404_not_found(monkeypatch, waits):
    """404 발생 시 재시도 없이 즉시 None 반환"""
    call_count = 0
    def mock_get(url, **kwargs):
        nonlocal call_count
        call_count += 1
        return MockResponse(None, 404)

    monkeypatch.setattr(requests, "get", mock_get)
    adapter = PyPIPackageSource()
    assert adapter.fetch("unknown_pkg") is None
    assert call_count == 1
    assert waits == []                                 # 404 는 재시도하지 않으므로 기다리지도 않음

def test_fetch_500_server_error(monkeypatch, waits):
    """500 에러 발생 시 2회 재시도(총 3회 호출) 후 None 반환"""
    call_count = 0
    def mock_get(url, **kwargs):
        nonlocal call_count
        call_count += 1
        return MockResponse(None, 500)

    monkeypatch.setattr(requests, "get", mock_get)
    adapter = PyPIPackageSource()
    assert adapter.fetch("error_pkg") is None
    assert call_count == 3
    assert waits == [1, 1]                             # 재시도 2회 전에만 1초씩, 마지막 실패 뒤에는 기다리지 않음

def test_fetch_timeout(monkeypatch, waits):
    """Timeout 발생 시 2회 재시도(총 3회 호출) 후 None 반환"""
    call_count = 0
    def mock_get(url, **kwargs):
        nonlocal call_count
        call_count += 1
        raise Timeout("Connection timed out")

    monkeypatch.setattr(requests, "get", mock_get)
    adapter = PyPIPackageSource()
    assert adapter.fetch("timeout_pkg") is None
    assert call_count == 3
    assert waits == [1, 1]

def test_fetch_invalid_json(monkeypatch):
    """2번 요구사항: JSON이 아닌 응답 시 ValueError를 잡고 None 반환"""
    class InvalidJsonResponse(MockResponse):
        def json(self):
            raise ValueError("Invalid JSON")

    def mock_get(url, **kwargs):
        return InvalidJsonResponse(None, 200)

    monkeypatch.setattr(requests, "get", mock_get)
    adapter = PyPIPackageSource()
    assert adapter.fetch("invalid_json_pkg") is None

def test_fetch_cache_24_hours(monkeypatch):
    """4번 요구사항: 한 번 호출된 패키지는 24시간 이내 재호출 시 네트워크 요청 없이 캐시 반환"""
    call_count = 0
    def mock_get(url, **kwargs):
        nonlocal call_count
        call_count += 1
        return MockResponse({"info": {"name": "cached_pkg", "version": "1.0.0"}}, 200)

    monkeypatch.setattr(requests, "get", mock_get)
    adapter = PyPIPackageSource()
    
    # 첫 번째 호출: 네트워크 통신 발생 (call_count 1)
    adapter.fetch("cached_pkg")
    assert call_count == 1
    
    # 두 번째 호출: 캐시에서 반환되므로 mock_get이 호출되지 않음 (call_count 유지)
    result = adapter.fetch("cached_pkg")
    assert result == {"name": "cached_pkg", "version": "1.0.0"}
    assert call_count == 1

def test_cache_24_hours_respects_maxsize(monkeypatch):
    """캐시 상한(maxsize) 초과 시 가장 오래된 항목이 퇴출되고 상한을 유지하는지 확인"""
    from oss_check.adapters.cache import cache_24_hours

    call_count = 0

    class DummyClient:
        @cache_24_hours(maxsize=2)
        def fetch(self, package_name):
            nonlocal call_count
            call_count += 1
            return {"name": package_name, "seq": call_count}

    client = DummyClient()

    assert client.fetch("pkg_a") == {"name": "pkg_a", "seq": 1}
    assert client.fetch("pkg_b") == {"name": "pkg_b", "seq": 2}
    # pkg_a를 한 번 더 조회해 최근 사용으로 갱신하면 pkg_b가 가장 오래된 항목이 됨
    assert client.fetch("pkg_a") == {"name": "pkg_a", "seq": 1}
    assert call_count == 2

    # 상한(2)을 넘는 3번째 패키지 조회 시 가장 오래된 pkg_b가 밀려남
    assert client.fetch("pkg_c") == {"name": "pkg_c", "seq": 3}
    assert call_count == 3

    # pkg_a는 아직 캐시에 남아 있어 재호출 시 네트워크(fetch) 미발생
    assert client.fetch("pkg_a") == {"name": "pkg_a", "seq": 1}
    assert call_count == 3

    # 퇴출된 pkg_b는 다시 조회 시 새로 호출됨
    assert client.fetch("pkg_b") == {"name": "pkg_b", "seq": 4}
    assert call_count == 4