"""Lớp nói chuyện với LLM.

Phần còn lại của agent chỉ biết interface `LLM` (hàm `generate`), nên test truyền được LLM giả
mà không gọi mạng. Bản Gemini thật (GeminiLLM) viết ở bài D1.
"""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from agent.tool import Tool


class ConfigError(Exception):
    """Thiếu cấu hình (ví dụ API key)."""


class LLMError(Exception):
    """Gọi LLM thất bại sau khi đã retry."""


# ------------------------------------------------------------ dữ liệu chung


@dataclass(frozen=True)
class ToolCall:
    """Một lần LLM xin gọi tool."""

    id: str | None  # Gemini có thể không gửi id -> để None, không tự bịa
    name: str  # tên tool LLM muốn gọi
    args: dict  # đối số LLM gửi (CHƯA kiểm; Tool.run mới kiểm)


@dataclass
class LLMResponse:
    """LLM trả về: hoặc text, hoặc tool_calls."""

    text: str | None = None  # câu trả lời chữ hoặc JSON
    tool_calls: list[ToolCall] = field(default_factory=list)  # tool muốn gọi; rỗng = không gọi
    input_tokens: int = 0  # token gửi đi (ghi trace, tính tiền)
    output_tokens: int = 0  # token nhận về
    raw: Any = None  # nội dung gốc của provider, gửi lại ở lượt sau


@dataclass
class Message:
    """Một lượt trong hội thoại, không phụ thuộc provider."""

    role: Literal["user", "model", "tool"]
    text: str | None = None
    # lượt của model: tool muốn gọi + nội dung gốc của provider
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw: Any = None
    # lượt của tool: lời gọi được trả lời + kết quả của nó
    call: ToolCall | None = None
    result: dict | None = None

    @classmethod
    def user(cls, text: str) -> "Message":
        """Code nói thay người dùng: câu hỏi, lời nhắc chốt kết quả, lời nhắc sửa lỗi."""
        return cls(role="user", text=text)

    @classmethod
    def model(cls, response: LLMResponse) -> "Message":
        """Đưa câu trả lời của LLM vào lịch sử: giữ thứ cần gửi lại, bỏ số token (token vào trace)."""
        return cls(
            role="model",
            text=response.text,
            tool_calls=response.tool_calls,
            raw=response.raw,
        )

    @classmethod
    def tool(cls, call: ToolCall, result: dict) -> "Message":
        """Kết quả chạy tool, trả lời cho đúng lời gọi `call`."""
        return cls(role="tool", call=call, result=result)


# ------------------------------------------------------------ hợp đồng LLM


class LLM(Protocol):
    """Hợp đồng: class nào có `model` và `generate` đúng chữ ký này thì dùng được như một LLM.

    Không cần kế thừa (giống interface trong Java nhưng không cần `implements`).
    """

    model: str

    def generate(
        self,
        messages: list[Message],
        *,  # sau dấu * phải truyền theo tên: system=...
        system: str | None = None,  # lời dặn hệ thống
        tools: list[Tool] | None = None,  # tool LLM được phép xin gọi
        schema: type[BaseModel] | None = None,  # có thì LLM phải trả JSON theo khuôn này
    ) -> LLMResponse:
        """Gọi model một lần."""
        ...


# ------------------------------------------------------------ LLM giả


class FakeLLM:
    """LLM giả cho test và demo không tốn quota.

    Trả lần lượt các response soạn sẵn; hết danh sách thì lặp lại response cuối.
    Mỗi lần gọi được lưu vào `calls` để test kiểm model đã nhận gì.
    """

    model = "fake"

    def __init__(self, *responses: LLMResponse):  # FakeLLM(r1, r2) -> responses = (r1, r2)
        self.responses = list(responses)
        self.calls: list[dict] = []

    def generate(self, messages, *, system=None, tools=None, schema=None) -> LLMResponse:
        self.calls.append({
            "messages": list(messages),  # SAO CHÉP: loop sẽ append tiếp vào history gốc
            "system": system,
            "tools": tools,
            "schema": schema,
        })
        # còn nhiều câu: lấy câu đầu ra; còn đúng 1 câu: trả mãi câu đó
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]