# 1. Tracer: ghi lại từng bước agent chạy

> Code: [agent/trace.py](../agent/trace.py) · Test: [tests/test_trace.py](../tests/test_trace.py)
> Chạy test: `uv run pytest tests/test_trace.py -v`

---

## 1. Lý thuyết

### Tracer là gì?

Agent là một vòng lặp: **đọc input → gọi LLM → (có thể) gọi tool → gọi LLM tiếp → ... → trả output**.
Mỗi vòng LLM tự quyết định làm gì, nên khi kết quả sai, bạn **không biết sai ở bước nào** nếu chỉ nhìn output cuối.

**Tracer** ghi lại *mọi* bước trong một lần chạy, theo đúng thứ tự, kèm thời gian và dữ liệu. Nó giống hộp đen máy bay: bình thường không ai đọc, nhưng khi có sự cố thì đó là thứ duy nhất cho biết chuyện gì đã xảy ra.

### Tracer khác Log thường ở đâu?

| | Log thường | Tracer |
|---|---|---|
| Ghi gì | Chủ yếu lỗi, cảnh báo | **Mọi** bước, kể cả thành công |
| Cấu trúc | Chuỗi text tự do | Dict có khoá cố định (`ts`, `run_id`, `event`, ...) |
| Mục đích | Biết *có* lỗi | Tái hiện *toàn bộ hành trình* của một lần chạy |
| Dùng để | Đọc bằng mắt | Đọc bằng mắt **và** bằng code (test, thống kê, đánh giá) |

### Vì sao agent đặc biệt cần tracer?

1. **LLM không tất định**: cùng input, lần sau có thể ra khác. Không ghi lại thì không tái hiện được lỗi.
2. **Nhiều bước nối nhau**: lỗi ở bước 2 (tool trả sai) có thể chỉ lộ ra ở bước 5.
3. **Tốn tiền và thời gian**: cần biết bước nào gọi LLM, mất bao lâu, tốn bao nhiêu token.
4. **Để test**: `tracer.names()` cho biết agent đã đi đúng đường chưa, ví dụ `["input", "tool_call", "llm_call", "output"]`.

---

## 2. Thuật ngữ

| Từ | Nghĩa |
|---|---|
| **Run** | Một lần chạy agent, từ input đến output. Mỗi run có một `run_id`. |
| **Event** | Một bước bên trong run, ví dụ một lần gọi LLM. Một run gồm nhiều event. |
| **TOOL** | Khả năng **thực thi**: làm hành động thật (đọc/ghi file, chạy lệnh, tra từ điển...). |
| **SKILL** | **Hướng dẫn chuyên môn** (file SKILL.md) nạp vào prompt. Không tự chạy lệnh hay đọc file. |

> ⚠️ `run_id` là ID của **cả lần chạy agent**, *không phải* ID của một lần gọi LLM. Một run có thể gọi LLM nhiều lần.

---

## 3. Bảy loại sự kiện

```
input ──► decision ──► skill_invocation ──► llm_call ──► tool_call ──► llm_call ──► output
                                                             │
                                                             └──► error (nếu có)
```

| Event | Khi nào ghi | Ví dụ data |
|---|---|---|
| `input` | Người dùng gửi yêu cầu | `q="allocate"` |
| `llm_call` | Mỗi lần gọi Gemini | `model=..., prompt_tokens=..., output_tokens=...` |
| `tool_call` | Mỗi lần chạy một tool | `name="lookup_word", ok=False, error="..."` |
| `skill_invocation` | Nạp một SKILL.md vào prompt | `skill="toeic_vocab"` |
| `decision` | **Code** (không phải LLM) tự rẽ nhánh | `reason="từ đã thuộc, bỏ qua LLM"` |
| `error` | Có lỗi xảy ra | `where="tool", message="..."` |
| `output` | Trả kết quả cuối, thành công | `answer="..."` |

**Phân biệt `decision` và `llm_call`:** nếu LLM chọn thì đó là `llm_call`. `decision` là khi **code của bạn** tự quyết, ví dụ: chọn từ cần ôn, bắt LLM sửa lại câu trả lời, hay bỏ qua LLM vì đã có sẵn đáp án.

---

## 4. Thiết kế hiện tại và lý do

### Cấu trúc một event

```python
{
    "ts": "2026-11-27T00:34:49.206898+07:00",   # Tracer tự điền
    "run_id": "t1",                             # Tracer tự điền
    "event": "tool_call",                       # Tracer tự điền
    "name": "lookup_word",                      # ↓ data người gọi truyền vào
    "ok": False,
    "error": "không có trong sổ",
}
```

### Các quyết định thiết kế

| Quyết định | Vì sao |
|---|---|
| **Data trải phẳng** (`event["name"]`, không phải `event["data"]["name"]`) | Đọc và lọc dễ hơn; khi ghi ra JSONL mỗi dòng gọn, tìm bằng `grep` được. |
| **Tên event phải thuộc `EVENTS`** | Gõ nhầm `"tool_cal"` thì báo lỗi **ngay**. Nếu không, trace sai một cách âm thầm và về sau lọc `tool_call` sẽ thiếu dòng mà không ai biết. |
| **Kiểm tra *trước* khi ghi** | Có lỗi thì **không để lại gì**. Trace dở dang còn nguy hiểm hơn không có trace. |
| **Khoá dành riêng `ts`, `run_id`, `event`** | `**data` được trải ra **sau** nên sẽ ghi đè lên. Truyền `run_id="gia_mao"` sẽ làm event bị gán sang run khác, nên phải chặn. |
| **`EVENTS` là `frozenset`** | Không ai sửa được danh sách lúc đang chạy; kiểm tra `in` rất nhanh. |
| **Giờ lấy qua `core.clock.now()`** | Luôn có múi giờ `+07:00`, cả project dùng chung một nguồn giờ, dễ giả lập giờ khi test. |

---

## 5. Cách dùng

```python
from agent.trace import Tracer

tracer = Tracer(run_id="run_001")

tracer.log("input", q="allocate")
tracer.log("tool_call", name="lookup_word", ok=True)
tracer.log("llm_call", model="gemini-...", prompt_tokens=120, output_tokens=45)
tracer.log("output", answer="allocate (v): phân bổ")

tracer.names()   # ["input", "tool_call", "llm_call", "output"]
tracer.events    # list đầy đủ các dict
```

Các trường hợp báo lỗi:

```python
tracer.log("tool_cal")                    # ValueError: event không hợp lệ: 'tool_cal'
tracer.log("input", run_id="gia_mao")     # ValueError: không được ghi đè khoá dành riêng: ['run_id']
```

---

## 6. Note và bẫy cần nhớ

- **`**data` trải ra sau thì sẽ ghi đè.** Trong `{"a": 1, **data}`, nếu `data` có `"a"` thì giá trị của `data` thắng. Đây là lý do cần `RESERVED_KEYS`.
- **`set & dict.keys()`** trả về các khoá trùng nhau: một dòng là ra danh sách khoá bị ghi đè.
- **`{x!r}` trong f-string** in kèm dấu nháy (`'tool_cal'`), nên dễ thấy khoảng trắng thừa hoặc chỗ gõ nhầm.
- **Hiện tại event chỉ nằm trong RAM** (`self.events`). Agent crash thì mất hết. Bước sau phải ghi ra file.
- **Đừng ghi object thô của Gemini vào data.** Response object không chuyển được thành JSON, nên chỉ lấy các trường cần (text, số token).
- **Đừng ghi API key hay dữ liệu nhạy cảm vào trace.** File trace có thể bị chia sẻ khi debug.

---

## 7. Bước tiếp theo

- [ ] **Ghi ra file JSONL**: mỗi event một dòng JSON, flush ngay sau khi ghi (crash vẫn còn log). Lưu vào `traces/` (đã có trong `.gitignore`).
- [ ] **Đo thời gian `duration_ms`**: gợi ý dùng context manager `with tracer.span("llm_call", ...):`.
- [ ] **Ghi token của Gemini**: `usage_metadata.prompt_token_count`, `candidates_token_count`.
- [ ] **Tóm tắt một run**: tổng thời gian, số lần gọi LLM, tổng token, số lỗi.

---

## 8. Tự kiểm tra

1. Vì sao không gộp 2 lần `llm_call` liên tiếp thành 1 dòng?
2. Nếu bỏ phần kiểm tra `RESERVED_KEYS` thì test nào fail, và trace sẽ sai như thế nào?
3. Khi nào ghi `decision`, khi nào ghi `llm_call`?
4. Vì sao phải kiểm tra lỗi *trước* `append` chứ không phải sau?
