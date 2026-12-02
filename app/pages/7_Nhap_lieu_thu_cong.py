"""Nhập liệu thủ công -- không cần database gốc.

Dùng khi orca_snapshot.db không có sẵn (CLAUDE.md mục 4 "Use read-only
access to the original database" vẫn đúng ở các trang 1-4; trang này chỉ
là lối thay thế khi DB không tồn tại, không phải lối tắt bỏ qua DB khi DB
có sẵn). Input là file CSV review 41 cột (A+B+C) do trang Xuất dữ liệu
(page 5) xuất ra, hoặc file đã tải về từ chính trang này ở vòng sửa trước
(41 cột + edited_at).

Chỉ cột B (rà soát, 22 cột) và C (QC, 2 cột) được sửa trên web -- cột A
(17 cột, tool trích xuất từ DB) luôn khoá, vì A là "search evidence" cần
giữ nguyên để tái lập kết quả (CLAUDE.md mục 3 "Preserve original database
values", "Preserve search evidence... for reproducibility"). Audit trail
chỉ ở mức dòng (episode_id/candidate_id) + timestamp -- không lưu giá trị
cũ, không có "edited_by" (quyết định 2026-11-16, xem services/review_audit.py).
"""
import sys
from pathlib import Path
from datetime import datetime

_APP_DIR = Path(__file__).resolve().parent.parent
_ROOT_DIR = _APP_DIR.parent
for _p in (_APP_DIR, _ROOT_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pandas as pd
import streamlit as st

import services.review_audit as audit
from exports.qc_checks import check_all
from models.csv_schemas import (
    ADMISSION_TYPE, CANDIDATE_COLUMNS, CASE_STATUS, DEATH_PLACE, FOLLOWUP_STATUS,
    FOLLOWUP_UNKNOWN_REASON, PRESENT_ABSENT_UNKNOWN, QC_STATUS, RESIDENCE_TYPE,
    UNIFIED_CSV_COLUMNS, YES_NO_UNKNOWN,
)
from review_import import parse_review_csv
from services.column_glossary import describe as describe_column
from services.i18n import language_selector, t

st.set_page_config(page_title="Nhập liệu thủ công — AGRI CARE", layout="wide")
language_selector()
st.title(t("manual_entry.title"))
st.caption(t("manual_entry.caption"))
st.warning(t("manual_entry.session_warning"))

# Cột B/C bị giới hạn 1 giá trị duy nhất theo từ điển -> SelectboxColumn.
# qc_issue (C02) KHÔNG nằm ở đây: nó là enum đa giá trị nối "|", data_editor
# không có widget multi-select phù hợp -- để text tự do, dựa vào check_all()
# (V07) báo lỗi nếu gõ token ngoài danh sách, giống cách page 5 đang làm.
_SELECTBOX_ENUMS: dict[str, tuple[str, ...]] = {
    "case_status": CASE_STATUS,
    "home_completed": YES_NO_UNKNOWN,
    "residence_type": RESIDENCE_TYPE,
    "admission_30d": PRESENT_ABSENT_UNKNOWN,
    "admission_type": ADMISSION_TYPE,
    "transport_30d": PRESENT_ABSENT_UNKNOWN,
    "death_30d": PRESENT_ABSENT_UNKNOWN,
    "death_place": DEATH_PLACE,
    "followup_status": FOLLOWUP_STATUS,
    "followup_unknown_reason": FOLLOWUP_UNKNOWN_REASON,
    "qc_status": QC_STATUS,
}


def _build_column_config(columns: list[str]) -> dict:
    config = {}
    for col in columns:
        help_text = describe_column(col)
        if col in CANDIDATE_COLUMNS:
            config[col] = st.column_config.TextColumn(disabled=True, help=help_text)
        elif col in _SELECTBOX_ENUMS:
            config[col] = st.column_config.SelectboxColumn(options=[""] + list(_SELECTBOX_ENUMS[col]), help=help_text)
        elif help_text:
            config[col] = st.column_config.TextColumn(help=help_text)
    return config


uploaded = st.file_uploader(t("manual_entry.upload_label"), type="csv", key="manual_entry_upload")
st.caption(t("manual_entry.upload_caption"))

if uploaded is not None and st.session_state.get("manual_entry_upload_id") != uploaded.file_id:
    df = parse_review_csv(uploaded)
    try:
        audit.validate_header(list(df.columns))
    except audit.HeaderMismatchError:
        st.error(t("manual_entry.header_error"))
        st.code(", ".join(df.columns))
        st.stop()
    st.session_state.manual_entry_upload_id = uploaded.file_id
    st.session_state.manual_entry_baseline_rows = df.to_dict("records")
    st.session_state.manual_entry_df = df[list(UNIFIED_CSV_COLUMNS)].reset_index(drop=True)
    st.session_state.manual_entry_first_changed_at = {}
    st.success(t("manual_entry.loaded_msg", n=len(df)))

if "manual_entry_df" not in st.session_state:
    st.stop()

st.divider()
st.subheader(t("manual_entry.editor_header"))
st.caption(t("manual_entry.editor_caption"))

column_order = list(UNIFIED_CSV_COLUMNS)
edited_df = st.data_editor(
    st.session_state.manual_entry_df,
    column_order=column_order,
    column_config=_build_column_config(column_order),
    num_rows="fixed",  # không cho thêm/xoá dòng -- mọi dòng phải từ tool trích xuất
    hide_index=True,
    width="stretch",
    height=420,
    key="manual_entry_editor",
)
# column_config disabled=True chỉ là gợi ý phía UI (glide-data-grid) -- nó
# không ràng buộc được giá trị data_editor trả về nếu client gửi state khác
# đi. A là "search evidence" phải giữ nguyên tuyệt đối (CLAUDE.md mục 3) nên
# luôn ghi đè bằng giá trị gốc đã nạp lúc upload, bất kể data_editor trả gì.
for _col in CANDIDATE_COLUMNS:
    edited_df[_col] = st.session_state.manual_entry_df[_col].values

# Gõ rồi xoá trắng 1 ô trong data_editor trả về NaN/None cho ô đó (khác với
# "" của mọi nơi khác trong app -- review_import.parse_review_csv, QC_checks,
# csv_schemas đều coi "chưa điền" là "" thuần tuý). bool(nan) == True trong
# Python nên exports/qc_checks.py::_parse_date gọi thẳng date.fromisoformat
# (nan) -> TypeError không bắt được (chỉ bắt ValueError). fillna("") ngay
# sau editor để toàn bộ phần dưới luôn làm việc với "" như quy ước chung.
edited_df = edited_df.fillna("")

current_rows = edited_df.to_dict("records")
baseline_rows = st.session_state.manual_entry_baseline_rows
try:
    changed_idx = audit.changed_row_indices(current_rows, baseline_rows)
except audit.DuplicateRowKeyError as e:
    st.error(t("manual_entry.duplicate_key_error", key=e.key))
    st.stop()

first_changed_at = st.session_state.setdefault("manual_entry_first_changed_at", {})
_now_iso = datetime.now().isoformat(timespec="seconds")
for i in changed_idx:
    first_changed_at.setdefault(audit.row_key(current_rows[i], i), _now_iso)

findings_by_row = check_all(current_rows)
error_idx = audit.error_row_indices(findings_by_row)

st.divider()
st.subheader(t("manual_entry.preview_header"))
st.caption(f"{t('manual_entry.legend_error')}  \n{t('manual_entry.legend_changed')}  \n{t('manual_entry.legend_normal')}")
preview_df = edited_df.reset_index(drop=True)
st.dataframe(
    audit.style_preview(preview_df, changed_idx, error_idx),
    column_config=_build_column_config(column_order),
    width="stretch", height=420,
)

export_rows = audit.merge_edited_at(current_rows, baseline_rows, first_changed_at)
export_df = audit.to_export_df(export_rows)
st.download_button(
    t("manual_entry.download_button"),
    export_df.to_csv(index=False).encode("utf-8-sig"),
    file_name=f"review_edited_{datetime.now():%Y%m%d-%H%M%S}.csv",
    mime="text/csv",
)

st.divider()
st.subheader(t("manual_entry.qc_header"))
if not findings_by_row:
    st.success(t("export.qc_no_issues"))
else:
    n_error = sum(1 for fs in findings_by_row.values() for f in fs if f.severity == "エラー")
    n_warn = sum(1 for fs in findings_by_row.values() for f in fs if f.severity == "警告")
    st.warning(t("export.qc_issues_warning", n=len(findings_by_row), n_error=n_error, n_warn=n_warn))
    col_level, col_content = t("export.qc_col_level"), t("export.qc_col_content")
    out = []
    for i, fs in findings_by_row.items():
        for f in fs:
            out.append({
                "episode_id": current_rows[i].get("episode_id", ""),
                "check": f.check_id, col_level: f.severity, col_content: f.message,
            })
    st.dataframe(pd.DataFrame(out), hide_index=True, width="stretch")
