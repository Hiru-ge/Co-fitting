"""
サイトマップ生成モジュール

Django Sitemap Frameworkを使用して、検索エンジン向けのサイトマップを生成する。
"""
from django.contrib.sitemaps import Sitemap
from django.urls import reverse


class StaticViewSitemap(Sitemap):
    """静的ページ用のサイトマップ"""
    priority = 0.8
    changefreq = 'monthly'
    protocol = 'https'

    def items(self):
        return [
            'home',
            'landing_page',
            'articles:how-to-use',
            'articles:privacy-policy',
        ]

    def location(self, item):
        return reverse(item)


# 共有レシピは載せない。URLを知っている人だけが見られる前提で共有されるため
sitemaps = {
    'static': StaticViewSitemap,
}
