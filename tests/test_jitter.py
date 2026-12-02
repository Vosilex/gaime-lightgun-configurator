from gaime.jitter import MedianFilter


def test_median_of_last_five_removes_single_spikes():
    f = MedianFilter(5)
    for _ in range(4):
        f.add(5000, 5000)
    assert f.add(9900, 99) == (5000, 5000)  # one garbage report does not move the aim
    assert f.add(5000, 5000) == (5000, 5000)


def test_real_move_follows_after_three_samples():
    f = MedianFilter(5)
    for _ in range(5):
        f.add(1000, 1000)
    assert f.add(3000, 3000) == (1000, 1000)
    assert f.add(3000, 3000) == (1000, 1000)
    assert f.add(3000, 3000) == (3000, 3000)


def test_first_samples_and_reset():
    f = MedianFilter(5)
    assert f.add(100, 200) == (100, 200)  # no delay at start
    assert f.add(300, 400) == (300, 400)  # even count: the upper middle value
    f.reset()
    assert f.add(7000, 7000) == (7000, 7000)
