"""M7 haze model: deterministic, and worse visibility means less contrast."""
import numpy as np
from PIL import Image, ImageDraw

from cai_eval.degrade import focused_frame, survey_frame


def scene():
    img = Image.new('RGB', (640, 480), (128, 128, 128))
    ImageDraw.Draw(img).rectangle([300, 140, 323, 340], fill=(89, 51, 25))
    return img


def contrast(img):
    a = np.asarray(img, dtype=float).mean(axis=2)
    return a[140:340, 300:323].mean() - a[:, :200].mean()


def test_same_inputs_same_pixels():
    a = np.asarray(survey_frame(scene(), 5, 'route_a', 1, 0.4))
    b = np.asarray(survey_frame(scene(), 5, 'route_a', 1, 0.4))
    assert (a == b).all()
    c = np.asarray(survey_frame(scene(), 5, 'route_a', 2, 0.4))
    assert not (a == c).all()


def test_low_visibility_hides_the_debris_more():
    clean = abs(contrast(scene()))
    good = np.mean([abs(contrast(survey_frame(scene(), s, 'route_a', 0, 1.0))) for s in range(10)])
    bad = np.mean([abs(contrast(survey_frame(scene(), s, 'route_a', 0, 0.2))) for s in range(10)])
    assert good > 0.85 * clean and bad < 0.5 * good


def test_focused_look_is_nearly_clean():
    assert abs(contrast(focused_frame(scene(), 3, 'route_b'))) > 0.85 * abs(contrast(scene()))
