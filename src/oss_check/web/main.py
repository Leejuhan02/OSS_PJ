import os
from pathlib import Path

import uvicorn

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from oss_check.web.routers.pages import router as pages_router


app = FastAPI(
    title="OSS Dependency License Checker"
)

BASE_DIR = Path(__file__).resolve().parent


app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static"
)


app.include_router(pages_router)


# [강의] L08 함수 어노테이션: 서버를 시작하는 함수는 반환값이 없다.
def run_server() -> None:
    """DC-04: 배포 환경의 PORT를 쓰고, 없으면 로컬 기본값으로 실행한다."""
    port = int(os.environ.get("PORT") or "8000")
    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    run_server()
