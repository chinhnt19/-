"""Tests for services/review_audit.py -- row-level edit tracking for the
manual-entry page (app/pages/7_Nhap_lieu_thu_cong.py)."""
import pandas as pd
import pytest

from exports.qc_checks import check_all
from models.csv_schemas import UNIFIED_CSV_COLUMNS
from services.review_audit import (
    DuplicateRowKeyError, EDITED_AT_COLUMN, HeaderMismatchError, changed_row_indices,
    error_row_indices, merge_edited_at, row_key, style_preview, to_export_df, validate_header,
)


def _full_row(**overrides) -> dict:
    row = {col: "" for col in UNIFIED_CSV_COLUMNS}
    row.update(overrides)
    return row


def test_validate_header_accepts_41_columns():
    validate_header(list(UNIFIED_CSV_COLUMNS))  # no raise


def test_validate_header_accepts_41_plus_edited_at():
    validate_header(list(UNIFIED_CSV_COLUMNS) + [EDITED_AT_COLUMN])  # no raise


def test_validate_header_rejects_reordered_columns():
    bad = list(UNIFIED_CSV_COLUMNS)
    bad[0], bad[1] = bad[1], bad[0]
    try:
        validate_header(bad)
        assert False, "expected HeaderMismatchError"
    except HeaderMismatchError:
        pass


def test_validate_header_rejects_missing_column():
    bad = list(UNIFIED_CSV_COLUMNS)[:-1]
    try:
        validate_header(bad)
        assert False, "expected HeaderMismatchError"
    except HeaderMismatchError:
        pass


def test_row_key_prefers_episode_id():
    row = {"episode_id": "EP1", "candidate_id": "C1"}
    assert row_key(row, 0) == "EP1"


def test_row_key_falls_back_to_candidate_id():
    row = {"episode_id": "", "candidate_id": "C1"}
    assert row_key(row, 0) == "C1"


def test_row_key_falls_back_to_index_when_both_blank():
    row = {"episode_id": "", "candidate_id": ""}
    assert row_key(row, 3) == "__row3"


def test_changed_row_indices_ignores_a_column_changes():
    baseline = [_full_row(episode_id="EP1", drug_names="旧")]
    current = [_full_row(episode_id="EP1", drug_names="新")]  # A column (tool-filled) changed
    assert changed_row_indices(current, baseline) == set()


def test_changed_row_indices_detects_bc_column_change():
    baseline = [_full_row(episode_id="EP1", case_status="")]
    current = [_full_row(episode_id="EP1", case_status="対象")]  # B column changed
    assert changed_row_indices(current, baseline) == {0}


def test_changed_row_indices_raises_on_duplicate_baseline_key():
    baseline = [_full_row(episode_id="EP1"), _full_row(episode_id="EP1")]  # same episode_id twice
    current = [_full_row(episode_id="EP1"), _full_row(episode_id="EP1")]
    with pytest.raises(DuplicateRowKeyError):
        changed_row_indices(current, baseline)


def test_error_row_indices_only_counts_error_severity():
    class _Finding:
        def __init__(self, severity):
            self.severity = severity

    findings_by_row = {0: [_Finding("警告")], 1: [_Finding("エラー")]}
    assert error_row_indices(findings_by_row) == {1}


def test_merge_edited_at_keeps_baseline_stamp_for_unchanged_row():
    baseline = [_full_row(episode_id="EP1", case_status="対象", edited_at="2026-01-01T00:00:00")]
    current = [_full_row(episode_id="EP1", case_status="対象", edited_at="2026-01-01T00:00:00")]
    out = merge_edited_at(current, baseline, first_changed_at={})
    assert out[0][EDITED_AT_COLUMN] == "2026-01-01T00:00:00"


def test_merge_edited_at_uses_first_changed_at_for_changed_row():
    baseline = [_full_row(episode_id="EP1", case_status="")]
    current = [_full_row(episode_id="EP1", case_status="対象")]
    out = merge_edited_at(current, baseline, first_changed_at={"EP1": "2026-02-02T09:00:00"})
    assert out[0][EDITED_AT_COLUMN] == "2026-02-02T09:00:00"


def test_to_export_df_appends_edited_at_after_41_columns():
    rows = [_full_row(episode_id="EP1", edited_at="2026-01-01T00:00:00")]
    df = to_export_df(rows)
    assert list(df.columns) == list(UNIFIED_CSV_COLUMNS) + [EDITED_AT_COLUMN]


def test_style_preview_returns_styler_without_error():
    df = pd.DataFrame([_full_row(episode_id="EP1"), _full_row(episode_id="EP2")])
    styled = style_preview(df, changed_idx={0}, error_idx={1})
    assert hasattr(styled, "to_html")  # pandas Styler


def test_cleared_data_editor_cell_becomes_nan_not_empty_string():
    """Regression for the 2026-11-16 crash report: typing into a B/C text
    cell in st.data_editor and then clearing it back out can leave that
    cell as NaN rather than "" in the DataFrame st.data_editor returns --
    unlike every other source of rows in this app (review_import.
    parse_review_csv does .fillna("") at parse time), so this is a quirk
    specific to the live editor widget. This test documents the shape of
    that quirk (NaN in an object-dtype column) that the page must guard
    against -- it does not drive a real browser widget."""
    df = pd.DataFrame([_full_row(episode_id="EP1", case_status="対象")])
    df.loc[0, "day0_date"] = float("nan")  # simulates a cleared data_editor cell
    assert df.loc[0, "day0_date"] != df.loc[0, "day0_date"]  # NaN != NaN


def test_qc_check_all_crashes_on_nan_cell_without_fillna():
    """bool(float('nan')) is True in Python, so exports.qc_checks._parse_date's
    `date.fromisoformat(s) if s else None` calls fromisoformat(nan) instead of
    short-circuiting to None, raising TypeError (not the ValueError the
    function already catches) -- this is the exact traceback the user hit
    (app/Home.py -> page 7 -> qc_checks.check_all -> check_row -> _parse_date).
    Documents why app/pages/7_Nhap_lieu_thu_cong.py must call
    `edited_df.fillna("")` on st.data_editor's return value before anything
    touches it, same as every other row source in this app."""
    df = pd.DataFrame([_full_row(episode_id="EP1", case_status="対象")])
    df.loc[0, "day0_date"] = float("nan")
    with pytest.raises(TypeError):
        check_all(df.to_dict("records"))


def test_qc_check_all_survives_nan_cell_after_fillna():
    df = pd.DataFrame([_full_row(episode_id="EP1", case_status="対象")])
    df.loc[0, "day0_date"] = float("nan")
    df = df.fillna("")  # the fix applied in app/pages/7_Nhap_lieu_thu_cong.py
    check_all(df.to_dict("records"))  # must not raise
