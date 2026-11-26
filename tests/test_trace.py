"""Bài A1: Tracer. Chạy: pytest tests/test_trace.py -v"""

import pytest

from agent.trace import EVENTS, Tracer


def test_co_du_7_loai_su_kien():
    assert EVENTS == {"input", "llm_call", "tool_call", "skill_invocation",
                      "decision", "error", "output"}


def test_names_dung_thu_tu_va_cho_trung():
    tracer = Tracer("t1")
    tracer.log("input", q="allocate")
    tracer.log("llm_call")
    tracer.log("llm_call")                 # gọi LLM 2 lần -> 2 dòng, không gộp
    tracer.log("output")
    assert tracer.names() == ["input", "llm_call", "llm_call", "output"]


def test_du_lieu_duoc_trai_ra():
    tracer = Tracer("t1")
    tracer.log("tool_call", name="lookup_word", ok=False, error="không có trong sổ")
    event = tracer.events[0]
    assert event["event"] == "tool_call"
    assert event["name"] == "lookup_word"      # phẳng: KHÔNG phải event["data"]["name"]
    assert event["ok"] is False
    assert event["error"] == "không có trong sổ"
    assert event["run_id"] == "t1"


def test_go_nham_ten_bao_loi_va_khong_ghi():
    tracer = Tracer("t1")
    with pytest.raises(ValueError, match="tool_cal"):
        tracer.log("tool_cal")
    assert tracer.names() == []                # lỗi thì không được để lại gì


def test_gio_la_gio_viet_nam():
    tracer = Tracer("t1")
    tracer.log("input")
    assert tracer.events[0]["ts"].endswith("+07:00")


def test_khong_duoc_ghi_de_ten_danh_rieng():
    tracer = Tracer("t1")
    with pytest.raises(ValueError, match="run_id"):
        tracer.log("input", run_id="gia_mao")
    assert tracer.names() == []