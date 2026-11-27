# Lý thuyết A3: LLM nhìn từ phía code

> Dự án: agent ôn từ vựng TOEIC, build từ đầu, bám sát `agent/llm.py` của PR #14.
> Khuôn bài: **Giải thích → Tóm tắt → Lý do cần → Hàm cần define → Workflow**.
> Nhánh: `feat/step-3-llm` · File: `agent/llm.py`, `tests/test_llm.py`
> Bài này viết **nửa đầu** `llm.py` của PR (dữ liệu chung + LLM giả).
> Nửa sau (`GeminiLLM`, retry, `to_contents`) để bài D1.

## 1. Giải thích

Nhìn từ phía code, LLM chỉ là **một hàm**:

```text
generate( lịch sử hội thoại, [lời dặn hệ thống], [danh sách tool], [khuôn JSON] )  →  câu trả lời
```

Câu trả lời có đúng **2 dạng**:

```text
(a) "Tôi muốn gọi tool"   → tool_calls = [ToolCall(name="lookup_word", args={"word": "allocate"})]
(b) "Đây là câu trả lời"  → text = "allocate nghĩa là phân bổ"   (hoặc một chuỗi JSON)
```

**Lịch sử hội thoại** là danh sách `Message`. Mỗi tin nhắn có một **vai (role)**:

| role | Ai nói | Chứa gì | Ví dụ |
|---|---|---|---|
| `user` | Code (thay người dùng) | `text` | "Tạo đề từ các từ: ..." , "Sửa lỗi: ..." |
| `model` | LLM | `text` **hoặc** `tool_calls` | "gọi lookup_word(allocate)" |
| `tool` | Code (trả kết quả tool) | `call` + `result` | `{"ok": true, "data": {"meaning": "phân bổ"}}` |

LLM **không có trí nhớ**. Mỗi lần gọi, code gửi lại **toàn bộ** lịch sử. Lượt sau LLM "biết" kết quả
tool chỉ vì code đã nối tin nhắn `tool` vào lịch sử.

Có 4 khuôn dữ liệu, cộng 1 "hợp đồng" và 1 LLM giả:

| Thứ | Là gì |
|---|---|
| `ToolCall(id, name, args)` | Một lần LLM xin gọi tool |
| `LLMResponse(text, tool_calls, input_tokens, output_tokens, raw)` | Thứ LLM trả về sau **một** lần gọi |
| `Message(role, text, tool_calls, raw, call, result)` | **Một** tin nhắn trong lịch sử |
| `LLM` (Protocol) | **Hợp đồng**: class nào có `model` + `generate(...)` đúng chữ ký thì dùng được |
| `FakeLLM` | LLM giả: trả lần lượt các câu **soạn sẵn**, không gọi mạng |
| `LLMError`, `ConfigError` | Lỗi khi gọi LLM thất bại / thiếu API key |

## 2. Tóm tắt

> LLM = một hàm nhận **lịch sử tin nhắn**, trả về **text hoặc tool_calls**.
> Định nghĩa các khuôn đó **không phụ thuộc Gemini hay OpenAI**,
> rồi dùng `FakeLLM` để test toàn bộ agent mà không cần mạng, không tốn tiền.

## 3. Lý do cần (giải quyết vấn đề gì?)

| Vấn đề | A3 giải quyết thế nào |
|---|---|
| Mỗi nhà cung cấp (Gemini, OpenAI) có định dạng tin nhắn khác nhau | Định nghĩa `Message`, `ToolCall`, `LLMResponse` **trung lập**. Chỉ `GeminiLLM` (bài D1) biết dịch sang Gemini |
| Muốn đổi model mà không sửa loop | Loop chỉ biết `LLM` (Protocol), không biết `GeminiLLM` |
| Test loop mà gọi API thật thì chậm, tốn quota, mỗi lần một kết quả khác | `FakeLLM(câu1, câu2, ...)` trả **đúng kịch bản**, chạy trong mili giây |
| Không biết loop đã gửi gì cho LLM | `FakeLLM.calls` ghi lại **mỗi lần gọi**: messages, tools, schema |
| Gemini cần nhận lại đúng nội dung gốc của lượt trước | Trường `raw` giữ nguyên nội dung gốc, gửi lại ở lượt sau |
| Gemini không phải lúc nào cũng gửi `id` cho tool call | `ToolCall.id: str \| None`, giữ `None`, không tự bịa id |
| Thiếu API key thì lỗi khó hiểu ở tận sâu bên trong | `ConfigError` báo một dòng rõ ràng ngay từ đầu |

**Protocol khác class cha thế nào?**

```text
Class cha (Java: abstract class) : class con phải VIẾT "extends LLM"
Protocol  (Java: interface ~)    : KHÔNG cần khai báo gì; có đúng method là dùng được ("duck typing")
```

`FakeLLM` và `GeminiLLM` không kế thừa `LLM`, nhưng đều có `model` và `generate(...)`, nên
type checker coi cả hai là `LLM`. Đây gọi là **structural typing**.

## 4. Hàm cần define

| Thứ | Kiểu | Trường / method | Ghi chú |
|---|---|---|---|
| `ConfigError`, `LLMError` | `Exception` | (rỗng, chỉ docstring) | |
| `ToolCall` | `@dataclass(frozen=True)` | `id: str \| None`, `name: str`, `args: dict` | Bất biến: lời gọi đã xin thì không đổi |
| `LLMResponse` | `@dataclass` | `text: str \| None = None`, `tool_calls: list[ToolCall] = field(default_factory=list)`, `input_tokens: int = 0`, `output_tokens: int = 0`, `raw: Any = None` | |
| `Message` | `@dataclass` | `role: Literal["user","model","tool"]`, `text`, `tool_calls`, `raw`, `call: ToolCall \| None`, `result: dict \| None` | Một class cho cả 3 vai |
| | `@classmethod user(text)` | → `Message(role="user", text=text)` | |
| | `@classmethod model(response)` | → `Message(role="model", text=..., tool_calls=..., raw=...)` | Copy từ `LLMResponse` |
| | `@classmethod tool(call, result)` | → `Message(role="tool", call=call, result=result)` | |
| `LLM` | `Protocol` | `model: str`, `generate(messages, *, system=None, tools=None, schema=None) -> LLMResponse` | Chỉ chữ ký, thân là `...` |
| `FakeLLM` | class thường | `model = "fake"`, `__init__(*responses)`, `generate(...)` | Ghi `calls`; hết kịch bản thì lặp câu cuối |

Kiến thức Python mới trong bài:
- `@classmethod`: method gọi trên **class**, không cần object (`Message.user("hi")`), giống `static` factory trong Java.
- `Literal["user", "model", "tool"]`: kiểu "chỉ được là một trong các chuỗi này" (giống `enum` nhẹ).
- `Protocol` (từ `typing`): hợp đồng kiểu interface, không cần kế thừa.
- `*responses`: gom **nhiều tham số không tên** thành tuple (`FakeLLM(r1, r2, r3)`), anh em của `**data`.
- Dấu `*` đứng riêng trong chữ ký `generate(self, messages, *, system=None, ...)`: các tham số **sau** nó
  **bắt buộc** truyền theo tên (`system=...`), tránh truyền nhầm thứ tự.

## 5. Workflow

**Một lần chạy agent có tra từ, dùng FakeLLM:**

```text
fake = FakeLLM(
    LLMResponse(tool_calls=[ToolCall("c1", "lookup_word", {"word": "allocate"})]),   # kịch bản lượt 1
    LLMResponse(text="allocate = phân bổ"),                                           # kịch bản lượt 2
)

history = [Message.user("Nghĩa của allocate?")]

lượt 1: r = fake.generate(history, tools=[...])          → r.tool_calls = [lookup_word(allocate)]
        history.append(Message.model(r))                 # LLM xin gọi tool
        result = tool.run(r.tool_calls[0].args)          # bài A2
        history.append(Message.tool(r.tool_calls[0], result.model_dump()))

lượt 2: r = fake.generate(history, tools=[...])          → r.text = "allocate = phân bổ", tool_calls = []
        history.append(Message.model(r))                 → hết tool_calls → dừng

fake.calls[1]["messages"]  →  [user, model, tool]        # lượt 2 LLM nhận đủ 3 tin nhắn
```

**Vị trí của A3 trong cả agent:**

```text
              ┌─────────── loop.py (A4, A5) ───────────┐
              │  history: list[Message]                 │
   Tracer ◄───┤  llm.generate(...) → LLMResponse        ├───► Tool.run(...) → ToolResult
   (A1)       │  Message.model / Message.tool           │        (A2)
              └────────────────────┬────────────────────┘
                                   │ chỉ biết Protocol LLM
                     ┌─────────────┴─────────────┐
                 FakeLLM (A3, test)        GeminiLLM (D1, chạy thật)
```

## Câu hỏi vấn đáp

1. Vì sao mỗi lần gọi phải gửi lại **toàn bộ** lịch sử?
2. Một `Message` role `model` có thể vừa có `text` vừa có `tool_calls` không? Khi nào?
3. Protocol khác abstract class ở đâu? Vì sao `FakeLLM` không cần `class FakeLLM(LLM)`?
4. `FakeLLM` hết câu soạn sẵn thì làm gì? Vì sao chọn cách đó?
5. Vì sao `ToolCall.id` được phép là `None`, và không nên tự bịa `"call_0"`?
6. Loop import `LLM` hay `GeminiLLM`? Vì sao?