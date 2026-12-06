"""M7 VLM client: P(yes) from top logprobs, payload shape, cache key."""
import math

from PIL import Image

from cai_eval.vlm_client import VlmSettings, cache_key, p_yes_from_reply, payload, png_bytes


def reply(tops, text='yes'):
    return {'choices': [{'message': {'content': text}, 'logprobs': {'content': [
        {'token': text, 'logprob': 0.0,
         'top_logprobs': [{'token': t, 'logprob': math.log(p)} for t, p in tops]}]}}]}


def test_sums_case_and_space_variants():
    p, _, _ = p_yes_from_reply(reply([('yes', 0.5), (' Yes', 0.1), ('No', 0.2), ('maybe', 0.2)]))
    assert abs(p - 0.6 / 0.8) < 1e-9


def test_no_yes_no_token_is_a_fallback():
    assert p_yes_from_reply(reply([('maybe', 0.9)]))[0] is None
    assert p_yes_from_reply({'choices': [{'message': {'content': 'yes'}}]})[0] is None


def test_payload_is_one_token_with_logprobs_and_an_image():
    png = png_bytes(Image.new('RGB', (8, 8)))
    body = payload(png, VlmSettings())
    assert body['max_tokens'] == 1 and body['logprobs'] is True and body['temperature'] == 0.0
    parts = body['messages'][0]['content']
    assert parts[0]['image_url']['url'].startswith('data:image/png;base64,')


def test_cache_key_depends_on_pixels_and_model():
    a = png_bytes(Image.new('RGB', (8, 8), (0, 0, 0)))
    b = png_bytes(Image.new('RGB', (8, 8), (9, 9, 9)))
    s = VlmSettings()
    assert cache_key(a, s) != cache_key(b, s)
    assert cache_key(a, s) != cache_key(a, VlmSettings(model='other'))
