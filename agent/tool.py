"""Tool Agent"""
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

#  BaseModel : Contructor + Validate data
class ToolResult(BaseModel):
    ok: bool
    data: dict | None = None
    error: str | None = None

#  Viet Contructor khong validate
#  frozen=True: tạo xong không sửa được -> tool không bị đổi ngầm khi đang chạy
@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[BaseModel]     # Truyên khuôn Validate dựa trên kế thừa BaseModel
    fn: Callable[[BaseModel], dict] # Return ham tool nao

    def run(self, args: dict) -> ToolResult:
        """Kiểm đối số rồi gọi fn. Mọi lỗi gói vào ToolResult(ok=False), không ném ra ngoài."""
        # Khối 1: kiểm đối số LLM gửi bằng khuôn
        try:
            parsed = self.args_model.model_validate(args)
        except ValidationError as e:
            # LLM gửi sai (thiếu trường, sai kiểu) -> LLM đọc lỗi này rồi tự sửa ở lượt sau
            return ToolResult(ok=False, error=f"đối số sai: {e}")

        # Khối 2: chạy hàm thật
        try:
            return ToolResult(ok=True, data=self.fn(parsed))
        except Exception as e:
            return ToolResult(ok=False, error=f"{type(e).__name__}: {e}")

    def declaration(self) -> dict:
        """Mô tả tool gửi cho LLM: tên, mô tả, JSON schema của đối số."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.args_model.model_json_schema(),   # cùng khuôn với lúc kiểm
        }
