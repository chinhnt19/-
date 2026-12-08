"""Ad-hoc, display-only hints for the Danh sách ứng viên page — requested in
chat 2026-12-08. **NOT part of the official v1.3.1 candidate-extraction
pipeline**: never written into `candidate_id` rows going to CSV export,
never used to exclude a candidate from `services/build_candidates.py`'s
output. CLAUDE.md mục 3: "Never invent missing medical terms... classification
rules" / "Clearly distinguish unavailable data from negative results" — so
every value here is sourced from an already-written decision, not invented
in this module, and every "no data" case says so instead of a fake "0/なし".

Two independent hints:

1. Pattern-15 disease-name match (`classify_pattern15`): reuses the exact
   disease-name list and EXACT-match rule already established in
   `scripts/report_15patterns_scope.py` (document/B's 15 病名×抗菌薬 patterns,
   6 distinct disease names) — not re-derived here. Adds one extra bucket,
   "変異形" (prefix/suffix variant, i.e. contains but != one of the 6 names),
   requested in chat 2026-12-08 so a reviewer can see near-misses next to
   exact hits. This is disease-name only — it does NOT also require the
   specific drug ingredient pairing each PDF pattern row specifies; that
   stricter definition stays in the ad-hoc scripts, untouched.

2. Outcome billing-signal hint (`death_billing_signal`, `TRANSPORT_NOTE`,
   `PLANNED_ADMISSION_NOTE`): locked to the simplest version already run and
   reported for the "448 bệnh nhân" (Population A) session
   (`scripts/report_outcome_billing_signals.py`), per explicit instruction
   in chat 2026-12-08 to use that version and NOT the expanded 8-code/A-B-C
   priority model proposed (but still unconfirmed by the clinical reviewer)
   in `deliverables/session00/17_phuong_an_loc_bo_sung_ket_cuc_billing_
   2026-11-27.md` mục 5.
     - 死亡 (death): billing signal only, 2 codes. Never overwrites or
       substitutes for B14 (death_30d) in `services/outcome_rates.py`,
       which stays the only officially confirmed death outcome (reviewer-
       filled).
     - 救急搬送 (emergency transport): no DB field exists for this at all
       (home clinics don't bill it — the receiving hospital does) — always
       shown as a fixed "unavailable" note, never a per-patient flag.
     - 計画入院 (planned admission): no confirmed billing rule exists yet
       (same open question as B12 admission_type in outcome_rates.py) —
       always shown as a fixed "undefined" note, never a per-patient flag.
"""
from __future__ import annotations

import pandas as pd

from models.csv_schemas import MULTI_VALUE_SEPARATOR
from services.normalize import nfkc

# Verbatim from document/B's 15-pattern table (scripts/report_15patterns_scope.py
# PATTERNS), 6 distinct disease names across the 15 rows.
PATTERN15_DISEASE_NAMES: frozenset[str] = frozenset(
    nfkc(name) for name in (
        "肺炎", "誤嚥性肺炎", "細菌性肺炎", "非定型肺炎", "医療・介護関連肺炎", "気管支肺炎",
    )
)

MATCH_EXACT = "khớp chuẩn"
MATCH_VARIANT = "không khớp chuẩn (biến thể)"
MATCH_NONE = ""


def classify_pattern15(diagnosis_names: str) -> str:
    """diagnosis_names: a candidate's own MULTI_VALUE_SEPARATOR-joined
    `diagnosis_names` field (original disease names, build_candidates.py).
    Exact match wins over variant if both occur among the candidate's
    tagged disease names."""
    names = [n for n in (diagnosis_names or "").split(MULTI_VALUE_SEPARATOR) if n]
    normalized = [nfkc(n) or "" for n in names]
    if any(n in PATTERN15_DISEASE_NAMES for n in normalized):
        return MATCH_EXACT
    for n in normalized:
        if any(pattern in n for pattern in PATTERN15_DISEASE_NAMES):
            return MATCH_VARIANT
    return MATCH_NONE


# 死亡診断加算 -- locked to the same 2 codes as the "448 bệnh nhân" session
# (scripts/report_outcome_billing_signals.py DEATH_DIAGNOSIS_FEE_CODES).
# Deliberately NOT the 8-code expansion proposed in addendum 17 mục 4
# (còn provisional, chưa được bác xác nhận -- addendum 17 mục 5/8/9).
DEATH_DIAGNOSIS_FEE_CODES: frozenset[str] = frozenset({
    "114007270",  # 死亡診断加算（往診料）
    "114018670",  # 死亡診断加算（在宅患者訪問診療料（１）１・（２）イ）
})
# 救急搬送 (no DB field at all) and 計画入院 (no confirmed billing rule) have no
# corresponding function here on purpose -- the UI shows a fixed translated
# note (services/i18n.py candidates.transport_note_text /
# candidates.planned_admission_note_text) instead of a computed per-patient
# value, so there is nothing to invent or compute.


def death_billing_signal_patients(medical_df: pd.DataFrame) -> frozenset[tuple[str, str]]:
    """(clinic_id, patient_id) pairs with >=1 row whose medication_code is
    one of DEATH_DIAGNOSIS_FEE_CODES, over whatever clinic/month scope the
    caller already loaded medical_df with. A pair absent from the result is
    "không thấy mã tử vong trong phạm vi dữ liệu đã tải", not a confirmed
    negative -- callers must label it that way, not as "なし" alone."""
    hits = medical_df[medical_df["medication_code"].isin(DEATH_DIAGNOSIS_FEE_CODES)]
    return frozenset(zip(hits["clinic_id"], hits["patient_id"]))
