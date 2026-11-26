"""Code về giờ: Đang dùng HCM TimeZone"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from setting.config import TIMEZONE

TZ = ZoneInfo(TIMEZONE)


def now() -> datetime:
    """Giờ hiện tại theo giờ Việt Nam, có múi giờ, ví dụ 2026-11-27T00:22:05+07:00."""
    return datetime.now(TZ)


def today() -> date:
    """Ngày hôm nay theo giờ Việt Nam: dùng để tính từ nào đến hạn ôn."""
    return now().date()
