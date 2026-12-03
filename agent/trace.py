"""Tracer: ghi lại MỌI bước agent chạy (không chỉ lỗi) để xem lại và debug.

Thuật ngữ:
- TOOL : khả năng thực thi, làm hành động thật (đọc/ghi file, chạy lệnh...).
- SKILL: hướng dẫn chuyên môn / pipeline nạp vào prompt, không tự gọi lệnh hay đọc file.
"""

from core.clock import now

EVENTS = frozenset({
    "input",
    "llm_call",
    "tool_call",
    "skill_invocation",  # nạp một SKILL.md vào prompt
    "decision",          # code tự rẽ nhánh: chọn từ, bắt sửa, bỏ qua LLM...
    "error",
    "output",            # kết quả cuối, thành công
})

# Khoá do Tracer tự điền: data truyền vào không được ghi đè.
RESERVED_KEYS = frozenset({"ts", "run_id", "event"})


class Tracer:
    def __init__(self, run_id: str):
        self.run_id = run_id        # ID của một lần chạy agent, không phải ID một lần gọi LLM
        self.events: list[dict] = []

    def log(self, event: str, **data) -> None:
        """Ghi một sự kiện. Tên sự kiện sai hoặc data trùng khoá dành riêng thì báo lỗi, không ghi gì."""
        # Kiểm tra TRƯỚC khi ghi: gõ nhầm thì nổ ngay, không để trace sai âm thầm.
        if event not in EVENTS:
            raise ValueError(f"event không hợp lệ: {event!r}, phải thuộc {sorted(EVENTS)}")

        clashes = []
        for key in data:
            if key in RESERVED_KEYS:
                clashes.append(key)
        if clashes:
            raise    ValueError(f"không được ghi đè khoá dành riêng: {sorted(clashes)}")

        self.events.append({
            "ts": now().isoformat(),
            "run_id": self.run_id,
            "event": event,
            **data,
        })

    def names(self) -> list[str]:
        """Tên các sự kiện theo thứ tự, ví dụ ["input", "llm_call", "output"]. Tiện cho test."""
        return [e["event"] for e in self.events]
