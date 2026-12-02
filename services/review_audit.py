"""Row-level edit tracking for the manual-entry page (app/pages/7_Nhap_
lieu_thu_cong.py), which lets a reviewer open an already-exported unified
review CSV and edit it in the browser when the original orca_snapshot.db
is unavailable.

Scope, per explicit user decision during planning: track only WHEN a row
(episode_id/candidate_id) last had a B/C cell changed in the current
session -- no per-cell diff, no before/after value, no "edited_by" yet.
This module never fills in a B/C value itself and never decides which
value is "correct" (CLAUDE.md mục 3) -- it only timestamps rows a human
already changed on the editor widget.

Pure functions only (no Streamlit, no I/O) -- `st.session_state` handling
(the running "first changed at" dict, upload state) stays in the page
script, per CLAUDE.md mục 4's "separate dashboard UI" from logic.
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from models.csv_schemas import MANUAL_REVIEW_COLUMNS, QC_COLUMNS, UNIFIED_CSV_COLUMNS

EDITED_AT_COLUMN = "edited_at"

# The only columns a human may edit on this page (B + C). A (tool-filled)
# columns are rendered disabled in the editor and are never part of the
# changed/unchanged comparison below.
EDITABLE_COLUMNS: tuple[str, ...] = MANUAL_REVIEW_COLUMNS + QC_COLUMNS

# A freshly-exported file (page 5) has exactly the 41 spec columns; a file
# downloaded from THIS page carries EDITED_AT_COLUMN appended -- nothing
# else is accepted (CSV設計説明書v1.3.1 §4 fixes the 41 names/order; a file
# reordered/trimmed by hand in Excel must be rejected loudly, not silently
# re-mapped).
_EXPECTED_HEADERS: tuple[list[str], ...] = (
    list(UNIFIED_CSV_COLUMNS),
    list(UNIFIED_CSV_COLUMNS) + [EDITED_AT_COLUMN],
)


class HeaderMismatchError(ValueError):
    def __init__(self, found: list[str]):
        self.found = found
        super().__init__(f"Header không khớp 41 cột chuẩn (+ {EDITED_AT_COLUMN} tuỳ chọn): {found}")


class DuplicateRowKeyError(ValueError):
    """episode_id/candidate_id trùng giữa >=2 dòng trong cùng 1 file -- không
    thể quy mỗi dòng về đúng baseline của nó, nên audit trail (changed/
    first_changed_at) có thể gán nhầm cho sai dòng nếu lặng lẽ cho qua. Raise
    lỗi để trang 7 báo rõ cho người dùng sửa file nguồn, thay vì âm thầm ghi
    đè 1 trong 2 dòng trùng khi build dict theo key (CLAUDE.md mục 3 "Preserve
    search evidence...for reproducibility")."""
    def __init__(self, key: str):
        self.key = key
        super().__init__(f"episode_id/candidate_id bị trùng giữa nhiều dòng: {key!r}")


def validate_header(columns: list[str]) -> None:
    if list(columns) not in _EXPECTED_HEADERS:
        raise HeaderMismatchError(list(columns))


def row_key(row: dict, fallback_index: int) -> str:
    """episode_id (B01) once the reviewer has split episodes, else
    candidate_id (A02) as fallback, else the row's own position so two
    rows with both blank never collide."""
    return row.get("episode_id") or row.get("candidate_id") or f"__row{fallback_index}"


def _index_by_key(rows: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for i, row in enumerate(rows):
        key = row_key(row, i)
        if key in out:
            raise DuplicateRowKeyError(key)
        out[key] = row
    return out


def _row_differs(row: dict, baseline: dict) -> bool:
    return any(row.get(c, "") != baseline.get(c, "") for c in EDITABLE_COLUMNS)


def changed_row_indices(current_rows: list[dict], baseline_rows: list[dict]) -> set[int]:
    """0-based indices (matching `current_rows`' own order) whose B/C
    cells differ from the session's upload-time baseline."""
    baseline_by_key = _index_by_key(baseline_rows)
    return {
        i for i, row in enumerate(current_rows)
        if _row_differs(row, baseline_by_key.get(row_key(row, i), {}))
    }


def error_row_indices(findings_by_row: dict[int, list]) -> set[int]:
    """Indices with at least one QC finding of severity "エラー" (from
    exports.qc_checks.check_all's result) -- used to prioritize the red
    highlight over the plain "changed" highlight."""
    return {i for i, findings in findings_by_row.items() if any(f.severity == "エラー" for f in findings)}


def merge_edited_at(
    current_rows: list[dict],
    baseline_rows: list[dict],
    first_changed_at: dict[str, str],
    now: datetime | None = None,
) -> list[dict]:
    """Returns a copy of `current_rows` with EDITED_AT_COLUMN set per row:
    - unchanged from baseline -> keep the baseline's own stamp (so a row
      edited in an earlier round, then re-uploaded and left untouched,
      keeps its original timestamp).
    - changed from baseline -> `first_changed_at[key]` if present (the UI
      caches the first moment a row was observed as changed this session,
      so repeated reruns/downloads don't keep bumping the time), else
      `now` as a fallback.
    """
    now_str = (now or datetime.now()).isoformat(timespec="seconds")
    baseline_by_key = _index_by_key(baseline_rows)
    out = []
    for i, row in enumerate(current_rows):
        key = row_key(row, i)
        baseline = baseline_by_key.get(key, {})
        new_row = dict(row)
        if _row_differs(row, baseline):
            new_row[EDITED_AT_COLUMN] = first_changed_at.get(key) or now_str
        else:
            new_row[EDITED_AT_COLUMN] = baseline.get(EDITED_AT_COLUMN, "")
        out.append(new_row)
    return out


def to_export_df(rows: list[dict]) -> pd.DataFrame:
    """41 spec columns + EDITED_AT_COLUMN appended at the end -- never
    inserted in the middle, so the first 41 columns stay exactly as
    CSV設計説明書v1.3.1 §4 defines them."""
    cols = list(UNIFIED_CSV_COLUMNS) + [EDITED_AT_COLUMN]
    if not rows:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame(rows)[cols]


def style_preview(df: pd.DataFrame, changed_idx: set[int], error_idx: set[int]):
    """pandas Styler for the read-only preview table only -- st.data_editor
    itself cannot render per-row style (Streamlit limitation), so this is
    never passed to the editor, only to a separate st.dataframe() below
    it. Priority: QC error (bold red) over "changed this session" (bold +
    light background) over no style, per 2026-xx-xx user decision."""
    def _row_style(row: pd.Series) -> list[str]:
        i = row.name
        if i in error_idx:
            return ["font-weight: bold; color: #c0392b"] * len(row)
        if i in changed_idx:
            return ["font-weight: bold; background-color: #fff3cd"] * len(row)
        return [""] * len(row)

    return df.style.apply(_row_style, axis=1)
