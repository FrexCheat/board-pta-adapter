import pendulum

# The contest's zone: config.yaml times without an offset are in it, and the CDP writes its times in it.
CONTEST_TIMEZONE = pendulum.timezone("Asia/Shanghai")


def format_ms_to_time(timestamp_ms: int) -> str:
    dt = pendulum.from_timestamp(timestamp_ms / 1000, tz=CONTEST_TIMEZONE)
    return dt.format("YYYY-MM-DDTHH:mm:ss.SSSZ")


def calc_ms_time_diff(start_ms: int, end_ms: int) -> str:
    if end_ms < start_ms:
        raise ValueError(f"negative duration: {end_ms} is before {start_ms}")
    duration = pendulum.duration(milliseconds=end_ms - start_ms)
    return (
        f"{duration.in_hours():02d}:"
        f"{duration.minutes:02d}:"
        f"{duration.remaining_seconds:02d}."
        f"{duration.microseconds // 1000:03d}"
    )
