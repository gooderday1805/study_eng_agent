"""Bài A2: Tool và ToolResult. Chạy: uv run pytest tests/test_tools.py -v"""

import dataclasses

import pytest
from pydantic import BaseModel, Field

from agent.tool import Tool, ToolResult


# ---------------------------------------------------------------- tool giả để test


class DoubleArgs(BaseModel):
    n: int = Field(description="Số cần nhân đôi")


def double(args: DoubleArgs) -> dict:
    return {"result": args.n * 2}


DOUBLE = Tool("double", "Nhân đôi một số nguyên", DoubleArgs, double)


# ---------------------------------------------------------------- ToolResult


def test_tool_result_mac_dinh_data_va_error_la_none():
    assert ToolResult(ok=True) == ToolResult(ok=True, data=None, error=None)


def test_tool_result_doi_thanh_dict_de_gui_llm():
    # loop gửi kết quả cho LLM bằng model_dump()
    assert ToolResult(ok=False, error="hỏng").model_dump() == {"ok": False, "data": None, "error": "hỏng"}


# ---------------------------------------------------------------- run: chạy đúng


def test_chay_dung():
    assert DOUBLE.run({"n": 3}) == ToolResult(ok=True, data={"result": 6})


def test_doi_kieu_chuoi_so_thanh_int():
    assert DOUBLE.run({"n": "4"}).data == {"result": 8}   # Pydantic đổi "4" -> 4


def test_fn_nhan_object_da_kiem_khong_phai_dict():
    seen = []
    Tool("spy", "d", DoubleArgs, lambda a: seen.append(a) or {}).run({"n": 5})
    assert seen == [DoubleArgs(n=5)]


# ---------------------------------------------------------------- run: LLM gửi đối số sai


@pytest.mark.parametrize("args", [
    {"x": 3},            # sai tên trường
    {},                  # thiếu trường
    {"n": "ba"},         # sai kiểu, không đổi được
    {"n": None},         # None cho trường bắt buộc
])
def test_doi_so_sai_thanh_ket_qua_loi(args):
    result = DOUBLE.run(args)
    assert result.ok is False
    assert result.error.startswith("đối số sai")
    assert result.data is None


def test_doi_so_sai_thi_khong_goi_fn():
    called = []
    Tool("spy", "d", DoubleArgs, lambda a: called.append(1) or {}).run({"x": 1})
    assert called == []


def test_loi_doi_so_neu_ten_truong_de_llm_tu_sua():
    assert "n" in DOUBLE.run({"x": 3}).error


# ---------------------------------------------------------------- run: tool hỏng


@pytest.mark.parametrize("exc, expected", [
    (RuntimeError("hết chỗ"), "RuntimeError: hết chỗ"),
    (KeyError("xyz"), "KeyError: 'xyz'"),
    (ZeroDivisionError("division by zero"), "ZeroDivisionError: division by zero"),
])
def test_tool_hong_van_khong_crash(exc, expected):
    def hong(args):
        raise exc
    assert Tool("t", "d", DoubleArgs, hong).run({"n": 1}) == ToolResult(ok=False, error=expected)


# ---------------------------------------------------------------- cấu hình và declaration


def test_tool_bat_bien():
    with pytest.raises(dataclasses.FrozenInstanceError):
        DOUBLE.name = "khac"


def test_khuon_doi_so_dung_cho_llm_doc():
    schema = DOUBLE.args_model.model_json_schema()
    assert schema["properties"]["n"]["type"] == "integer"
    assert schema["properties"]["n"]["description"] == "Số cần nhân đôi"
    assert schema["required"] == ["n"]


def test_declaration_cho_llm():
    assert DOUBLE.declaration() == {
        "name": "double",
        "description": "Nhân đôi một số nguyên",
        "parameters": DOUBLE.args_model.model_json_schema(),
    }