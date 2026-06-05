# -*- coding: utf-8 -*-
"""测试目标站点画像。"""

from site_profiles import get_site_profile, list_site_profiles, match_site_profile


def test_list_site_profiles_contains_business_targets():
    profiles = list_site_profiles()
    assert "amazon_us" in profiles
    assert "amazon_de" in profiles
    assert "cnn" in profiles
    assert "bild" in profiles
    assert "sharkninja_de" in profiles


def test_amazon_us_defaults():
    profile = get_site_profile("amazon_us")
    assert profile is not None
    assert profile.max_items_per_run == 200
    assert profile.default_concurrency == 1
    assert "asin" in profile.report_fields


def test_match_site_profile_by_url():
    assert match_site_profile("https://edition.cnn.com/world").name == "cnn"
    assert match_site_profile("https://www.bild.de/").name == "bild"
    assert match_site_profile("https://www.sharkninja.de/products/DZ400EU.html").name == "sharkninja_de"
