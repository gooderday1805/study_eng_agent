"""Bài A3: dữ liệu chung của LLM + FakeLLM. Chạy: uv run pytest tests/test_llm.py -v"""

import dataclasses

import pytest

from agent.llm import LLM, ConfigError, FakeLLM, LLMError, LLMResponse, Message, ToolCall

CALL = ToolCall("c1", "lookup_word", {"word": "allocate"})


# ---------------------------------------------------------------- lỗi


def test_hai_loai_loi_la_exception_rieng():
    assert issubclass(ConfigError, Exception) and issubclass(LLMError, Exception)
    assert not issubclass(ConfigError, LLMError)          # bắt được riêng từng loại


# ---------------------------------------------------------------- ToolCall


def test_tool_call_bat_bien():
    with pytest.raises(dataclasses.FrozenInstanceError):
        CALL.name = "khac"


def test_tool_call_cho_phep_id_none():
    assert ToolCall(None, "x", {}).id is None


# ---------------------------------------------------------------- LLMResponse


def test_llm_response_mac_dinh_rong():
    r = LLMResponse()
    assert (r.text, r.tool_calls, r.input_tokens, r.output_tokens, r.raw) == (None, [], 0, 0, None)


def test_moi_response_co_list_rieng():
    a, b = LLMResponse(), LLMResponse()
    a.tool_calls.append(CALL)
    assert b.tool_calls == []                             # default_factory: không dùng chung list


# ---------------------------------------------------------------- Message


def test_message_user():
    m = Message.user("hi")
    assert (m.role, m.text, m.tool_calls, m.call, m.result) == ("user", "hi", [], None, None)


def test_message_model_chep_3_truong_bo_token():
    r = LLMResponse(text="t", tool_calls=[CALL], raw={"goc": 1}, input_tokens=812, output_tokens=25)
    m = Message.model(r)
    assert (m.role, m.text, m.tool_calls, m.raw) == ("model", "t", [CALL], {"goc": 1})
    assert not hasattr(m, "input_tokens")                 # token không vào history


def test_message_tool_kem_loi_goi():
    m = Message.tool(CALL, {"ok": True})
    assert (m.role, m.call, m.result, m.text) == ("tool", CALL, {"ok": True}, None)


# ---------------------------------------------------------------- FakeLLM


def test_fake_tra_lan_luot_roi_lap_cau_cuoi():
    fake = FakeLLM(LLMResponse(text="1"), LLMResponse(text="2"))
    h = [Message.user("q")]
    assert [fake.generate(h).text for _ in range(4)] == ["1", "2", "2", "2"]


def test_fake_ghi_lai_moi_lan_goi():
    fake = FakeLLM(LLMResponse(text="x"))
    fake.generate([Message.user("q")], system="S", tools=["t"], schema=None)
    call = fake.calls[0]
    assert call["system"] == "S" and call["tools"] == ["t"] and call["schema"] is None
    assert call["messages"][0].text == "q"


def test_fake_sao_chep_lich_su_luc_goi():
    fake = FakeLLM(LLMResponse(text="x"))
    history = [Message.user("q")]
    fake.generate(history)
    history.append(Message.user("sau đó"))                # loop nối tiếp vào history
    assert len(fake.calls[0]["messages"]) == 1            # nhưng lần gọi cũ vẫn thấy đúng 1 tin


def test_fake_khong_co_kich_ban_thi_bao_loi():
    with pytest.raises(IndexError):
        FakeLLM().generate([Message.user("q")])


def test_fake_dung_duoc_nhu_llm():
    llm: LLM = FakeLLM(LLMResponse(text="ok"))            # Protocol: không cần kế thừa LLM
    assert llm.model == "fake"
    assert llm.generate([Message.user("q")]).text == "ok"


# ---------------------------------------------------------------- một vòng hoàn chỉnh


def test_mot_vong_tra_tu_history_dai_dan():
    fake = FakeLLM(LLMResponse(tool_calls=[CALL]), LLMResponse(text="allocate = phân bổ"))
    history = [Message.user("Nghĩa của allocate?")]

    r = fake.generate(history)                            # lần 1: LLM xin tra từ
    history.append(Message.model(r))
    history.append(Message.tool(r.tool_calls[0], {"ok": True, "data": {"meaning": "phân bổ"}}))

    r = fake.generate(history)                            # lần 2: LLM trả lời
    history.append(Message.model(r))

    assert [m.role for m in history] == ["user", "model", "tool", "model"]
    assert [len(c["messages"]) for c in fake.calls] == [1, 3]   # lần 2 gửi lại TOÀN BỘ 3 tin
    assert history[-1].text == "allocate = phân bổ" and history[-1].tool_calls == []