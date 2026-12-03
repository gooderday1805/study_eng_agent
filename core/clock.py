"""Mọi thứ về thời gian của project. Code khác KHÔNG import datetime/time trực tiếp, chỉ gọi qua đây.

Có 2 loại thời gian, dùng cho 2 việc khác nhau:
- Giờ thực (now, today)          : "lúc mấy giờ?"  -> ghi `ts` trong trace, tính ngày ôn từ.
- Bộ đếm (start_timer, elapsed_ms): "mất bao lâu?" -> đo `duration_ms`.

Vì sao đo thời gian không dùng now()? Giờ hệ thống có thể bị chỉnh lùi/nhảy (đồng bộ NTP, đổi giờ),
khi đó end - start có thể ra số âm. perf_counter chỉ đếm tăng, không bao giờ lùi.
"""

import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

from setting.config import TIMEZONE

TZ = ZoneInfo(TIMEZONE)


# ------------------------------------------------------------ giờ thực


def now() -> datetime:
    """Giờ hiện tại theo giờ Việt Nam, có múi giờ, ví dụ 2026-11-27T00:22:05+07:00."""
    return datetime.now(TZ)


def today() -> date:
    """Ngày hôm nay theo giờ Việt Nam: dùng để tính từ nào đến hạn ôn."""
    return now().date()


# ------------------------------------------------------------ đo khoảng thời gian


def start_timer() -> float:
    """Bấm giờ. Giá trị trả về chỉ có nghĩa khi đưa vào elapsed_ms(), không phải giờ thực."""
    return time.perf_counter()


def elapsed_ms(start: float) -> int:
    """Số mili giây đã trôi qua từ lúc start_timer()."""
    return round((time.perf_counter() - start) * 1000)
