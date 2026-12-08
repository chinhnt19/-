"""Tests for services/pattern15_outcome_hints.py -- ad-hoc, display-only
15-pattern disease-name match + death billing-signal hint (2026-12-08 chat
request). Small synthetic fixtures only."""
import pandas as pd

from models.csv_schemas import MULTI_VALUE_SEPARATOR
from services.pattern15_outcome_hints import (
    DEATH_DIAGNOSIS_FEE_CODES, MATCH_EXACT, MATCH_NONE, MATCH_VARIANT, classify_pattern15,
    death_billing_signal_patients,
)


def test_exact_match_one_of_six_pattern_names():
    assert classify_pattern15("肺炎") == MATCH_EXACT
    assert classify_pattern15("誤嚥性肺炎") == MATCH_EXACT


def test_exact_wins_even_if_another_tagged_name_is_unrelated():
    names = MULTI_VALUE_SEPARATOR.join(["高血圧", "肺炎"])
    assert classify_pattern15(names) == MATCH_EXACT


def test_variant_when_prefix_or_suffix_around_pattern_name():
    assert classify_pattern15("両側誤嚥性肺炎") == MATCH_VARIANT
    assert classify_pattern15("誤嚥性肺炎増悪") == MATCH_VARIANT


def test_none_when_unrelated_or_empty():
    assert classify_pattern15("高血圧") == MATCH_NONE
    assert classify_pattern15("") == MATCH_NONE
    assert classify_pattern15(None) == MATCH_NONE


def test_death_billing_signal_patients_matches_only_known_codes():
    code_a, code_b = sorted(DEATH_DIAGNOSIS_FEE_CODES)
    df = pd.DataFrame({
        "clinic_id": ["c1", "c1", "c2", "c3"],
        "patient_id": ["p1", "p2", "p3", "p4"],
        "medication_code": [code_a, "999999", code_b, "888888"],
    })
    assert death_billing_signal_patients(df) == {("c1", "p1"), ("c2", "p3")}


def test_death_billing_signal_patients_empty_df():
    df = pd.DataFrame({"clinic_id": [], "patient_id": [], "medication_code": []})
    assert death_billing_signal_patients(df) == frozenset()
