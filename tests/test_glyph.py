import numpy as np
from assistant.glyph import STATES, Renderer


def test_only_active_stages_animate_at_both_sizes():
    assert set(STATES) == {"listening", "interpreting", "running"}
    for large, shape in [(False, (168, 280)), (True, (210, 420))]:
        frames = set()
        for mode in STATES.values():
            renderer = Renderer()
            first = renderer.frame(mode, 0, 1, large=large)
            assert first.shape == shape and first.dtype == np.uint8
            assert first.max() and not np.array_equal(first, renderer.frame(mode, .5, 1, large=large))
            frames.add(first.tobytes())
        assert len(frames) == 3


def test_input_changes_listening_eye_only():
    for mode in STATES.values():
        quiet = Renderer().frame(mode, 1, 1, level=0)
        loud = Renderer().frame(mode, 1, 1, level=1)
        assert np.array_equal(quiet, loud) == (mode != 0)
