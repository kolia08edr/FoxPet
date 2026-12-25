from fox.core.surfaces import (
    FLOOR_ID, Monitor, Platform, Rect, WindowInfo, build_platforms, fullscreen_monitors,
)

MAIN = Monitor(Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1032))
LEFT = Monitor(Rect(-1920, 0, 0, 1080), Rect(-1920, 0, 0, 1032))


def platforms(windows, monitors=(MAIN,)):
    return build_platforms(monitors, windows, headroom=96, min_width=100)


def window(id, *rect, **kwargs):
    return WindowInfo(id, Rect(*rect), **kwargs)


def test_neighbour_floors_are_joined():
    assert platforms([], (MAIN, LEFT)) == [Platform(FLOOR_ID, -1920, 1920, 1032)]


def test_floors_at_different_heights_stay_separate():
    small = Monitor(Rect(1920, 0, 3200, 800), Rect(1920, 0, 3200, 752))
    assert len(platforms([], (MAIN, small))) == 2


def test_window_top_is_platform():
    assert Platform(7, 200, 900, 300) in platforms([window(7, 200, 300, 900, 800)])


def test_covered_part_of_edge_is_cut_out():
    top = window(1, 400, 100, 600, 700)
    bottom = window(2, 200, 300, 900, 800)
    edges = [p for p in platforms([top, bottom]) if p.id == 2]
    assert edges == [Platform(2, 200, 400, 300), Platform(2, 600, 900, 300)]


def test_short_edges_are_ignored():
    top = window(1, 250, 100, 900, 700)
    bottom = window(2, 200, 300, 900, 800)
    assert not [p for p in platforms([top, bottom]) if p.id == 2]


def test_window_without_headroom_is_ignored():
    assert [p.id for p in platforms([window(3, 0, 0, 1920, 1032)])] == [FLOOR_ID]


def test_window_across_two_monitors_has_one_edge():
    edges = [p for p in platforms([window(5, -300, 300, 400, 800)], (MAIN, LEFT)) if p.id == 5]
    assert edges == [Platform(5, -300, 400, 300)]


def test_fullscreen_is_found_on_its_own_monitor():
    video = window(1, -1920, 0, 0, 1080, has_caption=False)
    # Окно на другом мониторе выше в стопке: в него щёлкнули, а видео всё ещё идёт.
    assert fullscreen_monitors((MAIN, LEFT), [window(2, 100, 100, 900, 900), video]) == [LEFT]


def test_maximized_window_is_not_fullscreen():
    # При автоскрытии панели задач развёрнутое окно тоже закрывает весь монитор.
    assert not fullscreen_monitors((MAIN,), [window(1, -8, -8, 1928, 1088, maximized=True)])


def test_fullscreen_behind_another_window_does_not_count():
    game = window(1, 0, 0, 1920, 1080, has_caption=False)
    browser = window(2, 0, 0, 1920, 1032, maximized=True)
    assert not fullscreen_monitors((MAIN,), [browser, game])


def test_small_window_over_video_does_not_unhide():
    video = window(1, 0, 0, 1920, 1080, has_caption=False)
    assert fullscreen_monitors((MAIN,), [window(2, 100, 100, 500, 400), video])
