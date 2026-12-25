"""Жесты мыши: лисёнка гладят или трясут. Без Qt и Windows."""


class Zigzag:
    """Узнаёт движение туда-сюда. Один пролёт курсора, даже с возвратом, им не считается.

    turns — сколько раз надо сменить направление за window секунд, step — какой путь между
    поворотами не считается дрожанием руки (в размерах лисёнка), least — самая короткая
    длительность жеста.
    """

    PAUSE = 0.6  # после такой остановки жест начинается заново

    def __init__(self, turns, step, window, least=0.0):
        self._needed = turns
        self._step = step
        self._window = window
        self._least = least
        self.reset()

    def reset(self):
        self._time = None

    def move(self, seconds, point, size):
        """seconds — любые часы, идущие вперёд. True, пока жест продолжается."""
        if self._time is None or seconds - self._time > self.PAUSE:
            self._begun = seconds
            self._edge = list(point)
            self._way = [0, 0]
            self._turns = [[], []]
        self._time = seconds
        for axis in (0, 1):
            path = point[axis] - self._edge[axis]
            if path * self._way[axis] > 0:
                self._edge[axis] = point[axis]
            elif abs(path) >= self._step * size:
                if self._way[axis]:
                    self._turns[axis].append(seconds)
                self._way[axis] = 1 if path > 0 else -1
                self._edge[axis] = point[axis]
            self._turns[axis] = [t for t in self._turns[axis] if seconds - t <= self._window]
        if seconds - self._begun < self._least:
            return False
        return max(map(len, self._turns)) >= self._needed


def stroking():
    return Zigzag(turns=2, step=0.15, window=2.0, least=0.35)


def shaking():
    return Zigzag(turns=4, step=0.35, window=1.3)
