"""Clinic_id -> tỉnh Ibaraki (茨城県) membership, for the ad-hoc task
scripts/task_homis_ibaraki_exact_match_filter.md (yêu cầu qua chat
2026-11-19, không thuộc pipeline v1.3.1 chính thức).

Nguồn: ảnh chụp danh sách 5 phòng khám do anh Chinh gửi qua chat 2026-11-19
(tiêu đề "Tên phòng khám", đánh số #1-5):
    1. アグリホームクリニック&アグリケアガーデン つくばみらい
    2. アグリホームクリニック&アグリケアガーデン かすみがうら
    3. アグリホームクリニック いばらき
    4. アグリホームクリニック つくば
    5. アグリホームクリニック ひたち

Đối chiếu 1:1 theo tên gốc (phần địa danh sau khoảng trắng) với
clinic_master.clinic_name trong document/B/orca_snapshot.db (38 hàng) --
"&アグリケアガーデン" là phần mở rộng thương hiệu không có trong
clinic_master, không ảnh hưởng việc khớp địa danh. Không có cột tỉnh/địa chỉ
nào khác trong DB hay repo (đã rà soát lại khi làm task này, xem mục
"Còn thiếu" trong file task) -- đây là mapping tối thiểu đủ dùng cho bộ lọc
tỉnh==Ibaraki, KHÔNG phải mapping tỉnh đầy đủ cho toàn bộ 41 cơ sở.

LƯU Ý quan trọng: clinic_hitachi (アグリホームクリニック ひたち, #5 trong ảnh)
thuộc NAHT (rules/clinic_tool_mapping.NAHT_CLINIC_IDS), KHÔNG phải HOMIS --
do đó dù nằm ở Ibaraki, cơ sở này bị loại khỏi điều kiện (1) HOMIS của task.
"""
from __future__ import annotations

IBARAKI_CLINIC_IDS: frozenset[str] = frozenset({
    "clinic_cl021",   # アグリホームクリニック つくばみらい -- HOMIS
    "clinic_cl024",   # アグリホームクリニック かすみがうら -- HOMIS
    "clinic_cl074",   # アグリホームクリニック いばらき -- HOMIS
    "clinic_cl131",   # アグリホームクリニック つくば -- HOMIS
    "clinic_hitachi", # アグリホームクリニック ひたち -- NAHT (loại khỏi lọc HOMIS)
})


def is_ibaraki_clinic(clinic_id: str) -> bool:
    return clinic_id in IBARAKI_CLINIC_IDS
