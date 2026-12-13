import pendulum


def format_ms_to_time(timestamp_ms: int) -> str:
    dt = pendulum.from_timestamp(timestamp_ms / 1000, tz="Asia/Shanghai")
    return dt.format("YYYY-MM-DDTHH:mm:ss.SSSZ")


def calc_ms_time_diff(start_ms: int, end_ms: int) -> str:
    duration = pendulum.duration(milliseconds=end_ms - start_ms)
    return (
        f"{duration.in_hours():02d}:"
        f"{duration.minutes:02d}:"
        f"{duration.remaining_seconds:02d}."
        f"{duration.microseconds // 1000:03d}"
    )
