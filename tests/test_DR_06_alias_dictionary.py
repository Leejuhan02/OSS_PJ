"""DR-06: BSD·C1·C2 별칭의 매핑과 정규화 후 사전 규모를 검증한다."""

import json
from importlib.resources import files

import pytest

from oss_check.resolve import identify
from oss_check.resolve.metadata import normalize_license_name


# 2026-11-28 BSD 처리 방침 3.1절의 명시적 BSD 표기.
BSD_ALIASES = [
    ("BSD 3", "BSD-3-Clause"),
    ("BSD (3-clause)", "BSD-3-Clause"),
    ("BSD 3 clause", "BSD-3-Clause"),
    ("BSD3", "BSD-3-Clause"),
    ("BSD (3 clause)", "BSD-3-Clause"),
    ("NewBSD", "BSD-3-Clause"),
    ("BSD 3-clause \"New\" or \"Revised License\"", "BSD-3-Clause"),
    ("Revised BSD License (LICENSE.txt)", "BSD-3-Clause"),
    ("\" BSD-3-Clause\"", "BSD-3-Clause"),
    ("BSD2", "BSD-2-Clause"),
    ("FreeBSD", "BSD-2-Clause"),
    ("BSD 2 Clause", "BSD-2-Clause"),
    ("Two-clause BSD license", "BSD-2-Clause"),
    ("The BSD 2-Clause License", "BSD-2-Clause"),
    ("Zero-Clause BSD (0BSD)", "0BSD"),
    ("LBNL BSD", "BSD-3-Clause-LBNL"),
]

# 등급표에 있으며 상위 PyPI 표본에서 관측된 C1 표기 중 우선 15종.
PRIORITY_ALIASES = [
    ("CC0 1.0 Universal (CC0 1.0) Public Domain Dedication", "CC0-1.0"),
    ("European Union Public Licence 1.1 (EUPL 1.1)", "EUPL-1.1"),
    ("zlib/libpng", "Zlib"),
    ("LGPLv3", "LGPL-3.0-only"),
    ("GPL3", "GPL-3.0-only"),
    ("Apache2.0", "Apache-2.0"),
    ("GNU AFFERO GPL 3.0", "AGPL-3.0-only"),
    ("GPLv3", "GPL-3.0-only"),
    ("LGPL v3", "LGPL-3.0-only"),
    ("CC0 1.0 Universal", "CC0-1.0"),
    ("GPLv2", "GPL-2.0-only"),
    ("Apache2", "Apache-2.0"),
    ("Apache Software License (Apache 2.0)", "Apache-2.0"),
    ("Apache License Version 2.0", "Apache-2.0"),
    ("Apache Software License 2.0", "Apache-2.0"),
]

# 확충 목록의 나머지 C1과 C2에서 버전 및 LicenseRef 구분을 확인한다.
ADDITIONAL_ALIASES = [
    ("LGPLv2+", "LGPL-2.0-or-later"),
    ("Universal Permissive License (UPL)", "UPL-1.0"),
    ("Proprietary", "LicenseRef-Proprietary"),
    ("Free for non-commercial use", "LicenseRef-Proprietary"),
    ("NVIDIA Proprietary Software", "LicenseRef-NVIDIA-Proprietary"),
]


def test_regular_dictionary_has_at_least_80_distinct_aliases():
    path = files("oss_check") / "data" / "license_aliases.json"
    aliases = json.loads(path.read_text(encoding="utf-8"))
    assert len({normalize_license_name(name) for name in aliases}) >= 80


@pytest.mark.parametrize(("raw", "expected"), BSD_ALIASES + PRIORITY_ALIASES + ADDITIONAL_ALIASES)
@pytest.mark.parametrize("field", ["license_expression", "license", "classifiers"])
def test_expanded_alias_identifies_the_documented_license(raw, expected, field):
    value = [f"License :: OSI Approved :: {raw}"] if field == "classifiers" else raw
    result = identify("pkg", {field: value})
    assert result.options == (frozenset({expected}),)
    assert result.origin == field
    assert result.confidence == ("추정" if field == "classifiers" else "확실")
