# -*- coding: utf-8 -*-
"""测试响应分类器。"""

from core.response_classifier import ResponseCategory, classify_response


def test_classify_ok_response():
    html = "<html><body>" + ("normal content " * 30) + "</body></html>"
    signal = classify_response(html, status_code=200)
    assert signal.category == ResponseCategory.OK
    assert signal.is_success


def test_classify_rate_limited():
    signal = classify_response("Too many requests", status_code=429)
    assert signal.category == ResponseCategory.RATE_LIMITED
    assert signal.should_slow_down
    assert signal.should_rotate_proxy


def test_classify_captcha_marker():
    html = "<html><body>captcha " + ("challenge " * 30) + "</body></html>"
    signal = classify_response(html, status_code=200)
    assert signal.category == ResponseCategory.CAPTCHA
    assert signal.should_pause
