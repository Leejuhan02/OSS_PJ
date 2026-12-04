"""웹 서버 프로세스 하나에서 접수할 분석 요청 수를 제한한다."""

import asyncio
from collections.abc import Awaitable, Callable
from threading import BoundedSemaphore, Lock

from fastapi.responses import HTMLResponse


class AnalysisLimit:
    """빈 자리가 없으면 기다리지 않는다. 접수한 요청은 끝날 때 자리를 돌려준다."""

    def __init__(self, maximum: int) -> None:
        self._slots = BoundedSemaphore(maximum)
        self._tasks: set[asyncio.Task[HTMLResponse]] = set()
        self._lock = Lock()

    async def run(self, operation: Callable[[], Awaitable[HTMLResponse]]) -> HTMLResponse | None:
        if not self._slots.acquire(blocking=False):
            return None

        async def execute() -> HTMLResponse:
            return await operation()

        try:
            task = asyncio.create_task(execute())
        except BaseException:
            self._slots.release()
            raise
        with self._lock:
            self._tasks.add(task)
        task.add_done_callback(self._finished)
        # 브라우저 요청이 취소돼도 분석은 끝날 수 있다. 그 전에 자리를 풀면 상한을 넘는다.
        return await asyncio.shield(task)

    def _finished(self, task: asyncio.Task[HTMLResponse]) -> None:
        with self._lock:
            self._tasks.discard(task)
        self._slots.release()
        # 요청자가 떠난 뒤 발생한 예외도 회수한다. 연결 중이면 await 쪽에도 그대로 전달된다.
        if not task.cancelled():
            task.exception()
