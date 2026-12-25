"""Поверхности, по которым ходит питомец: пол мониторов и верхние края окон.

Координаты — физические пиксели экрана, ось y направлена вниз.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self):
        return self.right - self.left

    @property
    def height(self):
        return self.bottom - self.top

    def contains(self, other):
        return (
            self.left <= other.left and self.top <= other.top
            and self.right >= other.right and self.bottom >= other.bottom
        )

    def overlap_area(self, other):
        width = min(self.right, other.right) - max(self.left, other.left)
        height = min(self.bottom, other.bottom) - max(self.top, other.top)
        return max(width, 0) * max(height, 0)


@dataclass(frozen=True)
class Monitor:
    bounds: Rect
    work: Rect  # без панели задач
    id: str = ""  # имя в Windows: не меняется, когда игра меняет разрешение
    scale: float = 1.0

    @property
    def key(self):
        return self.id or self.bounds


@dataclass(frozen=True)
class WindowInfo:
    id: int
    rect: Rect
    has_caption: bool = True  # обычное окно с заголовком или рамкой, а не полноэкранное
    maximized: bool = False


@dataclass(frozen=True)
class Platform:
    id: int  # 0 — пол, иначе номер окна
    left: int
    right: int
    y: int

    def holds(self, x):
        return self.left <= x <= self.right


FLOOR_ID = 0


def _subtract(segments, left, right):
    """Вырезает отрезок [left, right] из списка отрезков."""
    result = []
    for start, end in segments:
        if right <= start or left >= end:
            result.append((start, end))
            continue
        if start < left:
            result.append((start, left))
        if right < end:
            result.append((right, end))
    return result


def _floors(monitors):
    """Пол мониторов; соседние полы на одной высоте склеиваются."""
    floors = []
    for monitor in sorted(monitors, key=lambda m: (m.work.bottom, m.work.left)):
        work = monitor.work
        last = floors[-1] if floors else None
        if last and last.y == work.bottom and last.right >= work.left:
            floors[-1] = Platform(FLOOR_ID, last.left, max(last.right, work.right), last.y)
        else:
            floors.append(Platform(FLOOR_ID, work.left, work.right, work.bottom))
    return floors


def build_platforms(monitors, windows, headroom, min_width):
    """windows идут от верхнего к нижнему. Видимая часть верхнего края — платформа.

    headroom — место над краем, нужное питомцу; min_width — самый короткий край.
    """
    platforms = _floors(monitors)
    for index, window in enumerate(windows):
        y = window.rect.top
        segments = []
        for monitor in monitors:
            work = monitor.work
            if work.top + headroom <= y < work.bottom:
                left, right = max(window.rect.left, work.left), min(window.rect.right, work.right)
                if left < right:
                    segments.append((left, right))
        for upper in windows[:index]:
            if upper.rect.top <= y < upper.rect.bottom:
                segments = _subtract(segments, upper.rect.left, upper.rect.right)
        merged = []
        for start, end in sorted(segments):
            if merged and merged[-1][1] >= start:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        platforms.extend(
            Platform(window.id, start, end, y) for start, end in merged if end - start >= min_width
        )
    return platforms


def fullscreen_monitors(monitors, windows):
    """Мониторы, на которых видна полноэкранная игра или видео."""
    return [monitor for monitor in monitors if _is_fullscreen(monitor.bounds, windows)]


def _is_fullscreen(bounds, windows):
    for window in windows:
        covers = window.rect.contains(bounds)
        if covers and not (window.has_caption and window.maximized):
            return True
        # Окно выше закрывает большую часть монитора: полный экран под ним не виден.
        if window.rect.overlap_area(bounds) * 2 > bounds.width * bounds.height:
            return False
    return False
