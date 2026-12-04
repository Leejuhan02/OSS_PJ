"""PyPI info 메타데이터에서 라이선스와 괄호 없는 표현식을 식별한다.

여러 라이선스 classifier의 결합과 괄호 표현식은 지원하지 않는다.
지원하지 않는 값을 부분적으로 읽어 허용형 라이선스로 바꾸지 않는다.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
import json
from pathlib import Path
import re
from typing import Literal


Source = Literal["license_expression", "license", "classifiers"]
Confidence = Literal["확실", "추정", "미상"]


# [강의] 정규표현식: URL과 공백을 정리하되 라이선스 이름을 임의로 추측하지 않는다.
# [강의] 키워드 전용 인수
#   - `*` 뒤의 `first_line`은 이름으로만 전달할 수 있다.
#   - `first_line=False`로 전체 문자열을 처리한다는 의도를 호출부에 드러낸다.
def normalize_license_name(value: str, *, first_line: bool = True) -> str:
    """FR-LIC-03의 이름 정규화. 구조화된 표현식은 전체 문자열을 보존한다."""
    value = value.strip()
    if first_line:
        value = value.splitlines()[0] if value else ""
    value = re.sub(r"https?://[^\s<>\)\]]+", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\(\s*\)|\[\s*\]|<\s*>", "", value)
    value = " ".join(value.split()).casefold()
    return re.sub(r"(?:^|\s+)licen[cs]e$", "", value).strip()


# [강의] 객체 참조·가변성
#   - 근거와 식별 결과의 필드 재할당을 `frozen=True`로 막는다.
#   - 근거 목록은 튜플로, 각 라이선스 조합은 `frozenset`으로 반환해
#     만들어진 식별 결과의 내용이 나중에 바뀌지 않도록 한다.
@dataclass(frozen=True)
class LicenseEvidence:
    source: Source
    raw: str | tuple[str, ...]


@dataclass(frozen=True)
class LicenseResolution:
    identifier: str | None
    confidence: Confidence
    source: Source | None
    raw: str | tuple[str, ...] | None
    evidence: tuple[LicenseEvidence, ...]
    options: tuple[frozenset[str], ...] | None = None

    def __post_init__(self) -> None:
        # 내부 단일 ID 호환 결과도 공개 모델과 같은 선택지 구조를 갖는다.
        if self.identifier is not None and self.options is None:
            object.__setattr__(self, "options", (frozenset({self.identifier}),))


class LicenseResolver:
    """로컬 SPDX 목록과 별칭 사전만 사용한다. data_dir로 데이터 교체 가능."""

    def __init__(self, data_dir: Path | None = None) -> None:
        bundled = files("oss_check") / "data"
        directory = data_dir if data_dir is not None else bundled
        catalog = json.loads((directory / "spdx_licenses.json").read_text(encoding="utf-8"))
        aliases = json.loads((directory / "license_aliases.json").read_text(encoding="utf-8"))
        estimated_path = directory / "license_aliases_estimated.json"
        estimated_aliases = (
            json.loads(estimated_path.read_text(encoding="utf-8")) if estimated_path.is_file() else {}
        )
        exception_path = directory / "spdx_exceptions.json"
        # 기존 별칭 교체용 데이터 디렉터리는 라이선스·별칭 두 파일만 있어도 된다.
        if data_dir is not None and not exception_path.is_file():
            exception_path = bundled / "spdx_exceptions.json"
        exceptions = json.loads(exception_path.read_text(encoding="utf-8"))
        self._exceptions = {item["licenseExceptionId"].casefold()
                            for item in exceptions["exceptions"]}
        self._identifiers = {
            item["licenseId"].casefold(): item["licenseId"] for item in catalog["licenses"]
        }
        self._names: dict[str, str | None] = {}
        for item in catalog["licenses"]:
            # 옛 GPL-3.0과 현행 -only ID는 이름이 같으므로 이름 검색에는 현행 ID를 쓴다.
            if item.get("isDeprecatedLicenseId", False):
                continue
            name = normalize_license_name(item["name"])
            identifier = item["licenseId"]
            if name in self._names and self._names[name] != identifier:
                self._names[name] = None  # 같은 이름의 다른 라이선스는 추측하지 않는다.
            else:
                self._names[name] = identifier
        self._aliases = self._load_aliases(aliases)
        self._estimated_aliases = self._load_aliases(estimated_aliases)
        overlap = self._aliases.keys() & self._estimated_aliases.keys()
        if overlap:
            raise ValueError(f"기존 별칭과 추정 별칭에 함께 등록된 이름입니다: {', '.join(sorted(overlap))}")

    def _load_aliases(self, aliases: dict[str, str]) -> dict[str, str]:
        normalized_aliases: dict[str, str] = {}
        for name, target in aliases.items():
            identifier = self._identifiers.get(target.casefold())
            if identifier is None and re.fullmatch(r"LicenseRef-[A-Za-z0-9.-]+", target):
                identifier = target
            if identifier is None:
                raise ValueError(f"별칭의 SPDX 식별자가 유효하지 않습니다: {target}")
            normalized = normalize_license_name(name)
            if normalized in normalized_aliases and normalized_aliases[normalized] != identifier:
                raise ValueError(f"서로 다른 라이선스를 가리키는 별칭입니다: {name}")
            if normalized in self._identifiers and self._identifiers[normalized] != identifier:
                raise ValueError(f"SPDX 식별자를 다른 라이선스로 바꾸는 별칭입니다: {name}")
            normalized_aliases[normalized] = identifier
        return normalized_aliases

    def _convert(self, value: str) -> tuple[str, bool] | None:
        """식별자와 추정 별칭 사용 여부를 반환한다."""
        normalized = normalize_license_name(value, first_line=False)
        if normalized in self._identifiers:
            return self._identifiers[normalized], False
        if re.fullmatch(r"licenseref-[a-z0-9.-]+", normalized):
            # 사용자 정의 식별자는 그대로 유지해 R3에서 독점 여부를 판정하게 한다.
            reference = re.search(r"licenseref-([a-z0-9.-]+)", value, flags=re.IGNORECASE)
            return "LicenseRef-" + reference.group(1), False
        identifier = self._aliases.get(normalized) or self._names.get(normalized)
        if identifier is not None:
            return identifier, False
        identifier = self._estimated_aliases.get(normalized)
        return (identifier, True) if identifier is not None else None

    def _canonicalize_named_terms(self, text: str) -> tuple[str, bool]:
        """FR-LIC-07: 이름 속 or later 등을 실제 연산자로 나누기 전에 보호한다."""
        text = re.sub(r"https?://[^\s<>\)\]]+", "", text, flags=re.IGNORECASE)
        names = self._names | self._aliases | self._estimated_aliases
        estimated = False
        # [강의] 일급 함수 / 고차 함수
        #   - `len` 함수를 고차 함수 `sorted`의 정렬 기준으로 넘긴다.
        #   - 서로 겹치는 라이선스 이름 중 긴 이름부터 치환을 시도한다.
        for name in sorted(names, key=len, reverse=True):
            if not re.search(r"\b(?:AND|OR|WITH)\b", name, re.IGNORECASE):
                continue
            conversion = self._convert(name)
            if conversion is None:
                continue
            identifier, term_estimated = conversion
            spelling = r"\s+".join(re.escape(word) for word in name.split())
            # 이름 전체가 피연산자 경계까지 일치해야 하며 원문(raw)은 바꾸지 않는다.
            pattern = rf"(?<!\S){spelling}(?:\s+licen[cs]e)?(?=\s+(?:AND|OR|WITH)\b|\s*$)"
            text, matches = re.subn(pattern, identifier, text, flags=re.IGNORECASE)
            estimated |= term_estimated and matches > 0
        return text, estimated

    def _expression(
        self, value: str, *, first_line: bool
    ) -> tuple[tuple[frozenset[str], ...], bool] | None:
        """FR-LIC-05·06: WITH → AND → OR 우선순위로 선택지를 구성한다."""
        text = value.strip()
        if first_line:
            text = text.splitlines()[0] if text else ""
        # 공식 이름의 'or later' 등은 전체 이름이 일치하면 단일 ID로 보존한다.
        conversion = self._convert(text)
        if conversion is not None:
            identifier, estimated = conversion
            return (frozenset({identifier}),), estimated
        text, estimated = self._canonicalize_named_terms(text)
        operator = r"(?<!\S)(?:AND|OR|WITH)(?!\S)"
        if not re.search(operator, text, flags=re.IGNORECASE):
            return None
        choices: list[frozenset[str]] = []
        for alternative in re.split(r"(?<!\S)OR(?!\S)", text, flags=re.IGNORECASE):
            identifiers: set[str] = set()
            for term in re.split(r"(?<!\S)AND(?!\S)", alternative, flags=re.IGNORECASE):
                parts = re.split(r"(?<!\S)WITH(?!\S)", term, flags=re.IGNORECASE)
                if len(parts) > 2:
                    return None
                # FR-LIC-07: 등록된 이름 속 괄호만 허용하고 그룹 괄호는 해석하지 않는다.
                if "(" in parts[0] or ")" in parts[0]:
                    if re.search(r"\(\s*\)", parts[0]):
                        return None
                    name = normalize_license_name(parts[0], first_line=False)
                    if name not in self._aliases and name not in self._names and name not in self._estimated_aliases:
                        return None
                conversion = self._convert(parts[0])
                if conversion is None:
                    return None
                if len(parts) == 2 and parts[1].strip().casefold() not in self._exceptions:
                    return None
                identifier, term_estimated = conversion
                estimated |= term_estimated
                identifiers.add(identifier)
            choices.append(frozenset(identifiers))
        # [강의] dict: 삽입 순서를 유지하면서 같은 동시 적용 집합을 중복 제거한다.
        return tuple(dict.fromkeys(choices)), estimated

    # [강의] 컬렉션 ABC를 타입 어노테이션에 사용
    #   - `collections.abc.Mapping`으로 메타데이터의 읽기 인터페이스를 명시한다.
    #   - 식별기가 `get`으로만 값을 읽으므로 여러 매핑 구현을 받을 수 있다.
    def resolve(self, metadata: Mapping[str, object]) -> LicenseResolution:
        """PyPI 응답의 info 객체를 받는다. 첫 변환 성공 단계에서 반환한다."""
        evidence: list[LicenseEvidence] = []
        # [강의] 반복문·조건문: 필드 존재 여부가 아니라 변환 성공 여부로 다음 단계를 결정한다.
        for source in ("license_expression", "license"):
            raw = metadata.get(source)
            if not isinstance(raw, str) or not raw.strip():
                continue
            evidence.append(LicenseEvidence(source, raw))
            if source == "license" and len(raw) > 200:
                continue
            expression = self._expression(raw, first_line=source == "license")
            if expression is not None:
                options, estimated = expression
                identifier = next(iter(options[0])) if len(options) == 1 and len(options[0]) == 1 else None
                confidence = "추정" if estimated else "확실"
                return LicenseResolution(identifier, confidence, source, raw, tuple(evidence), options)

        raw_classifiers = metadata.get("classifiers")
        if isinstance(raw_classifiers, (list, tuple)):
            classifiers = tuple(value for value in raw_classifiers if isinstance(value, str))
            if classifiers:
                evidence.append(LicenseEvidence("classifiers", classifiers))
            identifiers: set[str] = set()
            unresolved = False
            for classifier in classifiers:
                parts = [part.strip() for part in classifier.split("::")]
                if len(parts) < 2 or parts[0].casefold() != "license":
                    continue
                # 이 범주 자체는 특정 라이선스가 아니다.
                if len(parts) == 2 and parts[1] == "OSI Approved":
                    continue
                conversion = self._convert(parts[-1])
                if conversion is None:
                    unresolved = True
                else:
                    identifier, _ = conversion
                    identifiers.add(identifier)
            # 복수 후보에서 임의로 MIT 등을 고르면 위험하므로 아직은 미상으로 남긴다.
            if len(identifiers) == 1 and not unresolved:
                return LicenseResolution(
                    identifiers.pop(), "추정", "classifiers", classifiers, tuple(evidence)
                )

        return LicenseResolution(None, "미상", None, None, tuple(evidence))


# [강의] 함수 데코레이터
#   - `@lru_cache(maxsize=1)`로 인수 없는 함수의 반환 객체를 재사용한다.
#   - 라이선스 목록과 별칭 사전을 요청마다 다시 읽는 비용을 줄인다.
@lru_cache(maxsize=1)
def _default_resolver() -> LicenseResolver:
    """목록은 첫 사용 시 한 번 읽고 프로세스 안에서 재사용한다."""
    return LicenseResolver()


def resolve_license(metadata: Mapping[str, object]) -> LicenseResolution:
    return _default_resolver().resolve(metadata)
