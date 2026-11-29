"""FR-LIC-08: 방식 C로 식별한 모호한 별칭의 신뢰 수준을 확인한다."""

import json

import pytest

from oss_check.resolve import LicenseResolver, identify


@pytest.mark.parametrize(("field", "raw", "expected_raw"), [
    ("license_expression", "BSD", "BSD"),
    ("license", "'BSD'", "'BSD'"),
    ("license", "  BSD Licence\nCopyright example", "  BSD Licence\nCopyright example"),
    ("classifiers", ["License :: OSI Approved :: BSD License"],
     "License :: OSI Approved :: BSD License"),
])
def test_bsd_alias_preserves_origin_and_raw(field, raw, expected_raw):
    result = identify("pkg", {field: raw})
    assert result.options == (frozenset({"BSD-3-Clause"}),)
    assert (result.origin, result.raw, result.confidence) == (field, expected_raw, "추정")


@pytest.mark.parametrize(("raw", "choices"), [
    ("BSD License OR MIT", ({"BSD-3-Clause"}, {"MIT"})),
    ("MIT AND GNU General Public License (GPL)", ({"MIT", "GPL-2.0-or-later"},)),
    ("MIT OR GNU Library or Lesser General Public License (LGPL)",
     ({"MIT"}, {"LGPL-2.1-or-later"})),
    ("LGPL-2.1-or-later OR GNU Library or Lesser General Public License (LGPL)",
     ({"LGPL-2.1-or-later"},)),
    ("BSD WITH LLVM-exception AND MIT", ({"BSD-3-Clause", "MIT"},)),
])
@pytest.mark.parametrize("field", ["license_expression", "license"])
def test_estimated_operand_marks_whole_expression_as_estimated(raw, choices, field):
    result = identify("pkg", {field: raw})
    assert result.options == tuple(frozenset(choice) for choice in choices)
    assert (result.origin, result.raw, result.confidence) == (field, raw, "추정")


def test_failed_estimated_expression_does_not_affect_fallback():
    result = identify("pkg", {"license_expression": "BSD OR Unrecognized Terms", "license": "MIT"})
    assert result.options == (frozenset({"MIT"}),)
    assert (result.origin, result.raw, result.confidence) == ("license", "MIT", "확실")


@pytest.mark.parametrize("raw", ["BSD-3-Clause", "New BSD License"])
def test_explicit_bsd_stays_certain(raw):
    result = identify("pkg", {"license": raw})
    assert result.options == (frozenset({"BSD-3-Clause"}),)
    assert result.confidence == "확실"


@pytest.mark.parametrize("raw", ["BSD-like", "BSD-style", "Public Domain", "MIT OR (BSD)"])
def test_unsupported_terms_stay_unknown(raw):
    result = identify("pkg", {"license": raw})
    assert result.options is None
    assert result.confidence == "미상"


@pytest.fixture
def alternate_data(tmp_path):
    catalog = {"licenses": [
        {"licenseId": "MIT", "name": "Open or Universal Terms"},
        {"licenseId": "BSD-3-Clause", "name": "BSD 3-Clause"},
    ]}
    (tmp_path / "spdx_licenses.json").write_text(json.dumps(catalog), encoding="utf-8")
    (tmp_path / "license_aliases.json").write_text('{"Team Terms": "MIT"}', encoding="utf-8")
    return tmp_path / "license_aliases_estimated.json"


def test_official_name_precedes_estimated_alias_even_inside_expression(alternate_data):
    alternate_data.write_text('{"Open or Universal Terms": "BSD-3-Clause"}', encoding="utf-8")
    result = LicenseResolver(alternate_data.parent).resolve({"license": "BSD-3-Clause OR Open or Universal Terms"})
    assert result.options == (frozenset({"BSD-3-Clause"}), frozenset({"MIT"}))
    assert result.confidence == "확실"


@pytest.mark.parametrize(("aliases", "error"), [
    ({"team terms license": "MIT"}, "추정 별칭"),
    ({"BSD": "BSD-3-Clause", "BSD License": "MIT"}, "서로 다른"),
    ({"Generic": "not-an-identifier"}, "유효하지"),
    ({"MIT": "BSD-3-Clause"}, "SPDX 식별자를"),
])
def test_estimated_dictionary_validates_aliases(alternate_data, aliases, error):
    alternate_data.write_text(json.dumps(aliases), encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        LicenseResolver(alternate_data.parent)


def test_custom_directory_without_estimated_dictionary_does_not_use_bundled_aliases(alternate_data):
    result = LicenseResolver(alternate_data.parent).resolve({"license": "BSD"})
    assert result.confidence == "미상"
