# Lý thuyết A2: Tool, tay chân của agent

> Dự án: agent ôn từ vựng TOEIC, build từ đầu.
> Khuôn bài: **Giải thích → Tóm tắt → Lý do cần → Hàm cần define → Workflow**.
> Nhánh: `feat/tool-runner` · File: `agent/tools.py`, `tests/test_tools.py`

## 1. Giải thích

Agent loop = lặp: gọi LLM → nếu nó xin gọi tool thì chạy tool, nối kết quả vào lịch sử, gọi lại → nếu không thì dừng. LLM chọn bước, code thực thi và giữ quyền dừng.

**LLM không bao giờ tự chạy tool.** Nó chỉ trả về chữ, kiểu: "tôi muốn gọi `lookup_word` với
`{"word": "allocate"}`". Code của bạn (harness) mới là bên chạy. Kỹ thuật này gọi là
**function calling / tool use**.

Một tool gồm 4 phần:

| Phần | Ai đọc | Vai trò |
|---|---|---|
| `name` | LLM và code | LLM gọi tool bằng tên |
| `description` | **LLM** | LLM đọc để quyết định **có gọi không, khi nào**. Thực chất là một prompt |
| `args_model` | LLM và code | Lớp Pydantic: tạo JSON schema gửi LLM, **và** kiểm đối số LLM gửi về |
| `fn` | Chỉ code | Hàm thật làm việc |

Kết quả luôn được đóng trong **`ToolResult(ok, data, error)`**. Thành công hay lỗi đều trả về,
**không bao giờ ném exception ra ngoài**.

## 2. Tóm tắt

> Tool = hàm LLM xin gọi, harness kiểm đối số rồi chạy hộ.
> Lỗi cũng là một kết quả (`ok=False`), gửi lại cho LLM đọc để tự sửa.

## 3. Lý do cần (giải quyết vấn đề gì?)

| Vấn đề | Tool giải quyết thế nào |
|---|---|
| LLM không biết dữ liệu riêng của bạn (sổ từ, lỗi sai) | Cho LLM một tool để **hỏi** khi cần |
| LLM gửi đối số sai: sai tên, sai kiểu, thiếu trường | `args_model.model_validate` chặn ở cửa, báo lỗi rõ |
| Tool hỏng giữa chừng làm cả agent chết | Bắt mọi exception, trả `ok=False`, agent chạy tiếp |
| LLM gọi sai nhưng không biết mình sai | `error` được gửi lại như một quan sát, LLM đọc rồi tự sửa |
| Khuôn gửi LLM và khuôn dùng để kiểm bị lệch nhau | Cùng một `args_model` cho cả hai việc |
| LLM chọn nhầm tool | `description` rõ ràng, số tool ít |

## 4. Hàm cần define

| File | Thứ cần viết | Việc |
|---|---|---|
| `agent/tools.py` | `ToolResult(BaseModel)` | `ok: bool`, `data: dict \| None = None`, `error: str \| None = None` |
| | `@dataclass(frozen=True) Tool` | `name`, `description`, `args_model: type[BaseModel]`, `fn: Callable[[BaseModel], dict]` |
| | `Tool.run(args: dict) -> ToolResult` | Kiểm đối số → gọi `fn` → đóng gói. Không ném lỗi ra ngoài |
| | `Tool.declaration() -> dict` | `{"name", "description", "parameters": args_model.model_json_schema()}` |

Hai nhánh `except` trong `run`, theo đúng thứ tự:

| Loại lỗi | Bắt bằng | `error` trả về | Ai sửa được |
|---|---|---|---|
| Đối số sai | `except ValidationError` (bắt **trước**) | `"đối số sai: ..."` | LLM, ở lượt sau |
| Tool hỏng khi chạy | `except Exception` (bắt **sau**) | `"KeyError: 'xyz'"` (`type(e).__name__`) | LLM đổi cách, hoặc bỏ qua |

Nguyên tắc thiết kế tool cho dự án từ vựng:
- **Tool chỉ đọc** (`lookup_word`, `get_mistakes`, `get_grammar_examples`). Việc ghi sổ để harness làm,
  vì LLM có thể gọi 2 lần: đọc 2 lần thì vô hại, ghi 2 lần thì một từ bị lên 2 hộp.
- **Ít tool, mô tả rõ, đối số nhỏ, kết quả gọn.**
- **Đối số LLM gửi là input của người lạ.** Có thể bị prompt injection điều khiển, nên luôn kiểm.

## 5. Workflow

```text
                       ┌─────────────────────────────── lượt 1 ───────────────────────────────┐
Code → LLM:  câu hỏi + [tool.declaration(), ...]
LLM → Code:  "gọi lookup_word, {"wrd": "allocate"}"            (chỉ là chữ)
Code:        tool.run({"wrd": "allocate"})
               ├─ model_validate  ✗ → ToolResult(ok=False, error="đối số sai: word Field required")
Code → LLM:  kết quả lỗi đó (quan sát)
                       └────────────────────────────────────────────────────────────────────────┘
                       ┌─────────────────────────────── lượt 2 ───────────────────────────────┐
LLM → Code:  "gọi lookup_word, {"word": "allocate"}"           (LLM tự sửa)
Code:        tool.run({"word": "allocate"})
               ├─ model_validate  ✓
               └─ fn(parsed)      ✓ → ToolResult(ok=True, data={"meaning": "phân bổ", ...})
Code → LLM:  kết quả đúng
                       └────────────────────────────────────────────────────────────────────────┘
LLM → Code:  không gọi tool nữa, chuyển sang trả lời
```

Mỗi lần `run` xong, vòng lặp (bài A4) ghi một sự kiện `tool_call` vào trace,
gồm `name`, `args`, `ok`, `error`. Đó là chỗ A1 và A2 gặp nhau.

---

## Câu hỏi vấn đáp

1. LLM có tự chạy tool không? Nó thực sự trả về cái gì?
2. Tool hỏng thì trả `ok=False` hay ném exception? Vì sao?
3. Vì sao bắt `ValidationError` trước `Exception`?
4. Vì sao một `args_model` dùng cho cả gửi LLM lẫn kiểm đối số?
5. `description` viết kém thì chuyện gì xảy ra?
6. Vì sao agent từ vựng không có tool `update_box`?