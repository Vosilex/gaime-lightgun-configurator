"""Optional smoothing of the gun's touch coordinates.

The gun sometimes sends garbage reports (with "in range" still set) between good ones. A median of the
last few samples drops such isolated spikes and keeps real moves, at the cost of a short delay:
with 5 samples a real move shows up after 3 reports (about 10 ms at the usual ~200 Hz).
"""
from collections import deque


class MedianFilter:
    def __init__(self, size: int = 5):
        self._xs: deque[int] = deque(maxlen=size)
        self._ys: deque[int] = deque(maxlen=size)

    def add(self, x: int, y: int) -> tuple[int, int]:
        self._xs.append(x)
        self._ys.append(y)
        return sorted(self._xs)[len(self._xs) // 2], sorted(self._ys)[len(self._ys) // 2]

    def reset(self) -> None:
        self._xs.clear()
        self._ys.clear()
