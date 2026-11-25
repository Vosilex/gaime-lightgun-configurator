from dataclasses import dataclass


@dataclass(frozen=True)
class TouchSample:
    trigger: bool
    in_range: bool
    x: int
    y: int


def parse_touch(report: bytes | list[int]) -> TouchSample | None:
    if len(report) < 6 or report[0] != 1:
        return None
    flags = report[1]
    return TouchSample(
        trigger=bool(flags & 1),
        in_range=bool(flags & 2),
        x=report[2] | report[3] << 8,
        y=report[4] | report[5] << 8,
    )
