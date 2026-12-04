from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from oss_check.app.sample import sample_report
from oss_check.app.service import ComponentMissing, analyze
from oss_check.adapters.pypi_adapter import PyPIPackageSource
from oss_check.collect.parser import get_project_license
from oss_check.domain.models import Report
from starlette.datastructures import FormData, UploadFile
from starlette.formparsers import MultiPartException

from oss_check.web.forms import InputTooLarge, MAX_INPUT_BYTES, read_form
from oss_check.web.limits import AnalysisLimit


router = APIRouter()
MAX_CONCURRENT_ANALYSES = 10
analysis_limit = AnalysisLimit(MAX_CONCURRENT_ANALYSES)

# 실행 폴더가 달라도 web 안의 템플릿을 찾도록 파일 위치를 기준으로 함.
WEB_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))


# [강의] L08 함수 어노테이션
#   - 웹 함수가 받는 요청과 돌려주는 응답의 타입을 적었다.
#   - Request와 HTMLResponse처럼 입출력이 무엇인지 함수 선언에서 확인할 수 있다.
@router.get("/", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="index.html"
    )


@router.post("/analyze", response_class=HTMLResponse)
async def receive_input(request: Request) -> HTMLResponse:
    """CR-02 보조·QR-U-03: 웹 분석은 최대 10개만 접수하고 초과 요청은 안내함."""
    response = await analysis_limit.run(lambda: receive_admitted_input(request))
    if response is not None:
        return response
    response = input_response(
        request, "현재 분석 요청이 많습니다. 잠시 후 다시 시도해 주세요.", 503,
    )
    response.headers["Retry-After"] = "5"
    return response


async def receive_admitted_input(request: Request) -> HTMLResponse:
    """FR-IN-01: 폼 입력을 검증하고 R0 분석 서비스에 전달함."""
    try:
        form = await read_form(request)
    except InputTooLarge:
        return input_response(request, "입력 크기는 1MB 이하여야 합니다.", 413)
    except MultiPartException:
        return input_response(request, "입력 형식을 확인해 주세요.", 400)
    try:
        return await receive_form(request, form)
    finally:
        await form.close()


async def receive_form(request: Request, form: FormData) -> HTMLResponse:
    """원본 바이트 크기를 검사한 뒤 파일 또는 텍스트를 접수함."""
    dependency_file = form.get("dependency_file")
    dependency_text = form.get("dependency_text", "")
    project_license = form.get("project_license", "MIT")
    if not isinstance(dependency_text, str) or not isinstance(project_license, str):
        return input_response(request, "입력 형식을 확인해 주세요.", 400)
    if len(dependency_text.encode("utf-8")) > MAX_INPUT_BYTES:
        return input_response(request, "입력 크기는 1MB 이하여야 합니다.", 413)
    text = dependency_text
    has_file = isinstance(dependency_file, UploadFile) and bool(dependency_file.filename)
    error = None
    try:
        if has_file and text.strip():
            error = "파일과 직접 입력 중 하나만 사용해 주세요."
        elif has_file:
            try:
                content = await dependency_file.read(MAX_INPUT_BYTES + 1)
                if len(content) > MAX_INPUT_BYTES:
                    return input_response(request, "입력 크기는 1MB 이하여야 합니다.", 413)
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError:
                error = "UTF-8 텍스트 파일을 선택해 주세요."
        if not error and not text.strip():
            error = "파일을 선택하거나 의존성 목록을 입력해 주세요."
    finally:
        if isinstance(dependency_file, UploadFile):
            await dependency_file.close()

    if error:
        return input_response(request, error, 400, project_license, dependency_text)
    return await analyze_response(request, text, project_license, dependency_text)


async def analyze_response(request: Request, text: str, project_license: str,
                           dependency_text: str) -> HTMLResponse:
    """FR-IN-01: 동기 분석을 별도 스레드에서 실행하고 공통 Report를 표시함."""
    try:
        report = await run_in_threadpool(
            analyze, text, project=get_project_license(project_license),
            source=PyPIPackageSource(),
        )
    except UnicodeEncodeError:
        return input_response(request,
                              "패키지 조회 설정 오류로 분석할 수 없습니다. 담당자 확인이 필요합니다.",
                              503, project_license, dependency_text)
    except ComponentMissing:
        return input_response(request, "분석 기능이 아직 준비되지 않았습니다.",
                              503, project_license, dependency_text)
    except ValueError:
        return input_response(request, "입력을 분석할 수 없습니다. 입력 내용을 확인해 주세요.",
                              400, project_license, dependency_text)
    return report_response(request, report)


def input_response(request: Request, error: str | None, status: int,
                   project_license: str = "MIT", dependency_text: str = "") -> HTMLResponse:
    """접수 결과와 오류를 같은 입력 화면에서 안내함."""
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "input_error": error,
            "received_license": project_license.strip() or "MIT",
            "dependency_text": dependency_text,
        },
        status_code=status,
    )


@router.get("/preview", response_class=HTMLResponse)
async def preview(request: Request) -> HTMLResponse:
    """FR-OUT-01: R0가 제공한 Report로 예시 결과 화면을 표시함."""
    return report_response(request, sample_report(), is_preview=True)


def report_response(request: Request, report: Report,
                    is_preview: bool = False) -> HTMLResponse:
    """예시와 실제 결과를 구분하되 통계·정렬·HTML은 공통으로 사용함."""
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"report": report, "counts": report.counts(),
                 "rows": report.sorted_rows(), "is_preview": is_preview},
    )
