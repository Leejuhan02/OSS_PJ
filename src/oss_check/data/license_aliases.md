# 라이선스 별칭 보강 근거

2026-11-06, main `700fe98`의 28개에 22개를 추가함. 원문 키 50개, 정규화 후 49개로 DR-03 필수 40종 이상을 충족함. 표본에서 관측한 이름과 공식 이름의 버전 명시 변형을 구분해 보강했으며, 전체 3,000개 변환율을 측정한 결과는 아님.

DR-06 보강에서는 확충 목록 부록 B의 C1 118종과 C2 19종을 기존 사전에 추가함. BSD 처리 방침 3.1절의 조항 명시 표기 16종은 C1에 포함됨. 기존 사전은 원문 187개, 정규화 후 186키임. C2는 독점·비오픈소스 표기를 판정 모듈이 사용하는 `LicenseRef-…`로 연결함.

## 관측한 표기

| 표기 | SPDX ID | 근거 |
|---|---|---|
| `GNU GPLv3+` | GPL-3.0-or-later | [rfc3987 PyPI](https://pypi.org/project/rfc3987/), [JSON info](https://pypi.org/pypi/rfc3987/json), 동봉 AT-1 응답 사본 |
| `Modified BSD License` | BSD-3-Clause | 동봉 jsonpointer 3.8 응답 사본, [공식 배포 소스의 3개 조항](https://github.com/stefankoegl/python-json-pointer/blob/master/LICENSE.txt) |

rfc3987의 `license_expression`은 없고 `license`는 `GNU GPLv3+`임. 기존 사전에는 이 이름이 없어 미상이 됐음. 패키지 이름에 따른 예외 처리가 아니라 라이선스 문자열을 사전에 등록함. jsonpointer도 같은 방식으로 처리함.

## 공식 classifier·버전 명시 표기

[PyPI 공식 classifier 목록](https://pypi.org/classifiers/)의 버전 있는 GNU 표기를 기존 사전에 추가함.

| 추가한 이름 묶음 | 대상 ID·기준 |
|---|---|
| GNU GPL v2 / v3의 버전과 `(GPLv2)` / `(GPLv3)`가 있는 classifier | [GPL-2.0-only](https://spdx.org/licenses/GPL-2.0-only.html), [GPL-3.0-only](https://spdx.org/licenses/GPL-3.0-only.html) |
| GNU GPL v2 / v3의 `or later`와 `+`가 있는 classifier | [GPL-2.0-or-later](https://spdx.org/licenses/GPL-2.0-or-later.html), [GPL-3.0-or-later](https://spdx.org/licenses/GPL-3.0-or-later.html) |
| GNU LGPL v2 / v3의 버전 명시 classifier, v3 이후 버전 허용 classifier | [LGPL-2.0-only](https://spdx.org/licenses/LGPL-2.0-only.html), [LGPL-3.0-only](https://spdx.org/licenses/LGPL-3.0-only.html), [LGPL-3.0-or-later](https://spdx.org/licenses/LGPL-3.0-or-later.html) |
| GNU AGPL v3 classifier와 v3 이후 버전 허용 classifier | [AGPL-3.0-only](https://spdx.org/licenses/AGPL-3.0-only.html), [AGPL-3.0-or-later](https://spdx.org/licenses/AGPL-3.0-or-later.html) |
| `GPLv3+`, `GNU GPLv2+`, `LGPLv2.1+`, `LGPLv3+`, `AGPLv3+` | 버전·계열·`+`를 보존한 해당 `-or-later` ID. 버전 없는 이름까지 일반화하지 않음 |
| `New BSD License`, `Revised BSD License`, `BSD 3-Clause License (Revised)` | [BSD-3-Clause 공식 이름과 3개 조항](https://spdx.org/licenses/BSD-3-Clause.html) |
| `BSD 2-Clause License (FreeBSD/Simplified)` | [BSD-2-Clause 공식 이름과 2개 조항](https://spdx.org/licenses/BSD-2-Clause.html) |
| `Mozilla Public License 1.1 (MPL 1.1)` | [공식 MPL-1.1](https://spdx.org/licenses/MPL-1.1.html), PyPI 버전 명시 classifier |
| `Zope Public License 2.1 (ZPL 2.1)` | [공식 ZPL-2.1](https://spdx.org/licenses/ZPL-2.1.html)의 이름·버전·식별자를 함께 쓴 표기 |

## 해석·검증 규칙

- `or later`가 등록된 이름 안에 있으면 하나의 피연산자로 먼저 인식하고, 이름 밖의 AND/OR/WITH만 해석함. 원문은 그대로 남김.
- classifier에서 식별한 결과와 추정 별칭을 사용한 결과는 「추정」으로 기록함. 그 외 `license_expression` 또는 `license`에서 식별한 결과는 「확실」임.
- 2026-11-28 합의한 [BSD 처리 방침](../../../docs/참고/02_BSD_사전처리_방침.md)과 [별칭 확충 목록](../../../docs/참고/03_별칭사전_확충목록.md)을 근거로 `BSD License`, `GPL License`, `Apache License` 등 모호한 표기 23개를 추정 사전에 등록함. 이 목록은 2026-11-28에 수집한 PyPI 상위 15,000개 중 응답 14,989건을 바탕으로 작성함.
- `BSD-like`처럼 후보 ID를 정할 수 없는 표기는 미상으로 처리함. `Public Domain`은 판정 규칙에 예외가 먼저 반영되어야 사전에 추가할 수 있음.
- 2026-11-29에 PyPI 상위 3,000개 프로젝트의 `info`를 수집해 같은 데이터로 기준 `main`(`fd95206`)과 보강 후를 비교함. 식별 성공은 2,641개(88.03%)에서 2,861개(95.37%)로 증가했으며, 보강 후 확실 2,330개·추정 531개·미상 139개를 기록함. [다운로드 순위 원본](https://hugovk.dev/top-pypi-packages/top-pypi-packages.min.json)
- 전체 별칭을 기존 FR-LIC-07 피연산자·공백/대소문자 회귀 테스트로 확인함. 추가 22개는 각 3개 필드의 버전·신뢰 수준을 고정된 기대값과 비교함.
- AT-1 3단계는 R2 회귀 테스트 `tests/test_FR_LIC_04_rfc3987.py`에서 웹·CLI·결정 ID까지 확인함. Docker 재실행과 실제 네트워크 시간 측정은 실행 환경 담당의 별도 확인 범위임.
