"""Vòng lặp agent (Buổi 3): model chọn bước tiếp theo, code chạy tool và quyết định khi nào dừng.

Điều kiện dừng:
- model thôi gọi tool            -> act trả số vòng đã chạy
- chạy hết `max_iterations` vòng -> AgentStopped("max_iterations")
- cùng tool, cùng đối số 3 lần   -> AgentStopped("loop_detected")
"""

import json

from agent.llm import LLM, LLMResponse, Message, ToolCall
from agent.tool import Tool, ToolResult
from agent.trace import Tracer
from core.clock import elapsed_ms, start_timer

# Gọi cùng một tool với cùng đối số tới lần thứ 3 thì coi là agent bị kẹt
LOOP_REPEAT_LIMIT = 3


class AgentStopped(Exception):
    """Agent phải dừng giữa chừng. `reason` cho biết lý do: max_iterations hoặc loop_detected."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


class AgentRun:
    """Một lần chạy agent: giữ LLM, lời dặn, nhật ký và đoạn chat (history)."""

    def __init__(self, llm: LLM, system: str, task: str, tracer: Tracer):
        self.llm = llm                  # LLM: Gemini or LLM
        self.system = system            # System
        self.tracer = tracer
        first_message = Message.user(task)
        self.history = [first_message]
    # ================================================================ PHA ACT

    def act(self, tools: list[Tool], max_iterations: int) -> int:
        """Lặp: gọi LLM -> chạy tool LLM xin -> gọi lại, cho tới khi LLM không xin tool nữa.

        Trả về số vòng đã chạy.
        """

        if len(tools) == 0:
            return 0

        # Bảng tra: tên tool -> object Tool
        tools_by_name = {}
        for tool in tools:
            tools_by_name[tool.name] = tool

        # Bảng đếm: mỗi lời gọi (tên tool, đối số) đã xuất hiện mấy lần
        call_counts = {}

        for iteration in range(1, max_iterations + 1):
            # Bước 1: gọi LLM, gửi kèm danh sách tool nó được dùng
            response = self.call_llm(tools=tools)

            # Bước 2: LLM không xin tool nữa -> pha act xong
            if len(response.tool_calls) == 0:
                return iteration

            # Bước 3: chạy lần lượt từng tool LLM xin
            for call in response.tool_calls:
                # 3a. Đếm lời gọi này
                key = self.make_call_key(call)
                if key in call_counts:
                    call_counts[key] = call_counts[key] + 1
                else:
                    call_counts[key] = 1

                # 3b. Trùng tới lần thứ 3 -> agent bị kẹt, dừng lại (KHÔNG chạy tool lần này)
                if call_counts[key] >= LOOP_REPEAT_LIMIT:
                    message = f"Agent gọi {call.name} với cùng đối số {LOOP_REPEAT_LIMIT} lần"
                    self.stop("loop_detected", message)

                # 3c. Chạy tool rồi dán kết quả vào đoạn chat
                result = self.run_tool(tools_by_name, call)
                result_as_dict = result.model_dump()
                tool_message = Message.tool(call, result_as_dict)
                self.history.append(tool_message)

        # Chạy hết số vòng mà LLM vẫn chưa chịu dừng
        self.stop("max_iterations", f"Agent chưa xong sau {max_iterations} vòng")

    def make_call_key(self, call: ToolCall) -> tuple:
        """Khoá để nhận ra hai lời gọi giống nhau: (tên tool, đối số dạng chuỗi).

        sort_keys=True: {"a": 1, "b": 2} và {"b": 2, "a": 1} cho ra cùng một chuỗi.
        """
        args_as_text = json.dumps(call.args, sort_keys=True, ensure_ascii=False)
        return (call.name, args_as_text)

    def run_tool(self, tools_by_name: dict, call: ToolCall) -> ToolResult:
        """Chạy tool LLM xin. Mọi lỗi (kể cả tool không tồn tại) đều thành ToolResult(ok=False)."""
        start = start_timer()

        # Tìm tool theo tên LLM gửi
        if call.name in tools_by_name:
            tool = tools_by_name[call.name]
            result = tool.run(call.args)        # Tool.run tự kiểm đối số và bắt lỗi
        else:
            tool_names = sorted(tools_by_name.keys())
            error = f"không có tool {call.name}, chỉ có {tool_names}"
            result = ToolResult(ok=False, error=error)

        # Ghi nhật ký
        duration_ms = elapsed_ms(start)
        self.tracer.log(
            "tool_call",
            name=call.name,
            args=call.args,
            ok=result.ok,
            data=result.data,
            error=result.error,
            duration_ms=duration_ms,
        )
        return result

    # ================================================================ DÙNG CHUNG

    def call_llm(self, tools: list[Tool] | None = None, schema=None) -> LLMResponse:
        """Gọi LLM một lần: gửi toàn bộ đoạn chat, dán câu trả lời vào, ghi nhật ký."""
        # Bước 1: gửi TOÀN BỘ đoạn chat cho LLM
        start = start_timer()
        response = self.llm.generate(self.history, system=self.system, tools=tools, schema=schema)

        # Bước 2: dán câu trả lời của LLM vào đoạn chat
        model_message = Message.model(response)
        self.history.append(model_message)

        # Bước 3: ghi nhật ký (số token vào đây, không vào đoạn chat)
        tool_names = []
        for tool_call in response.tool_calls:
            tool_names.append(tool_call.name)

        self.tracer.log(
            "llm_call",
            model=self.llm.model,
            structured=schema is not None,
            tool_calls=tool_names,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            duration_ms=elapsed_ms(start),
        )
        return response

    def stop(self, reason: str, message: str):
        """Dừng giữa chừng: ghi nhật ký TRƯỚC, rồi mới báo lỗi. Hàm này không bao giờ trả về."""
        self.tracer.log("error", reason=reason, message=message)
        raise AgentStopped(reason, message)