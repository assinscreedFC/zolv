"""Tests pour src.ingestion.crawler (INGEST-01).

Bornage domaine, robots.txt, limites max_pages/max_depth.
Ces tests sont SKIPPED tant que le module n'existe pas (importorskip).
"""
import pytest

crawler = pytest.importorskip("src.ingestion.crawler")
same_registered_domain = crawler.same_registered_domain
crawl = crawler.crawl


class TestSameRegisteredDomain:
    def test_same_registered_domain_subdomains(self) -> None:
        """Deux sous-domaines du même domaine enregistré → True."""
        # Arrange
        url1 = "https://a.example.com/path/to/page"
        url2 = "https://b.example.com/other"

        # Act
        result = same_registered_domain(url1, url2)

        # Assert
        assert result is True

    def test_different_registered_domains(self) -> None:
        """Deux domaines différents → False."""
        # Arrange
        url1 = "https://example.com/page"
        url2 = "https://other.org/page"

        # Act
        result = same_registered_domain(url1, url2)

        # Assert
        assert result is False

    def test_same_registered_domain_ccTLD(self) -> None:
        """Sous-domaines sous ccTLD (bbc.co.uk) → même domaine enregistré."""
        # Arrange
        url1 = "https://news.bbc.co.uk/article"
        url2 = "https://sport.bbc.co.uk/article"

        # Act
        result = same_registered_domain(url1, url2)

        # Assert
        assert result is True

    def test_different_ccTLD_domains(self) -> None:
        """bbc.co.uk vs guardian.co.uk → False."""
        # Arrange
        url1 = "https://bbc.co.uk/"
        url2 = "https://guardian.co.uk/"

        # Act
        result = same_registered_domain(url1, url2)

        # Assert
        assert result is False


class TestRobotsTxt:
    @pytest.mark.asyncio
    async def test_robots_txt_disallow_not_visited(
        self, httpx_mock
    ) -> None:
        """Un crawl ne doit pas visiter une URL listée en Disallow dans robots.txt."""
        # Arrange — mock HTTP servant robots.txt + page d'accueil
        robots_content = "User-agent: *\nDisallow: /secret/\n"
        httpx_mock.add_response(
            url="https://example.com/robots.txt",
            text=robots_content,
        )
        httpx_mock.add_response(
            url="https://example.com/",
            html='<html><body><a href="/secret/page">secret</a></body></html>',
        )

        # Act
        results: list[dict] = await crawl(
            start_url="https://example.com/",
            max_pages=5,
            max_depth=2,
        )

        # Assert — /secret/ ne doit pas apparaître dans les URLs crawlées
        crawled_urls = [r["url"] for r in results]
        assert not any("/secret/" in url for url in crawled_urls)


class TestLimits:
    @pytest.mark.asyncio
    @pytest.mark.httpx_mock(assert_all_responses_were_requested=False)
    async def test_max_pages_respected(self, httpx_mock) -> None:
        """crawl() respecte max_pages : len(result) <= max_pages."""
        # Arrange — page avec plusieurs liens internes
        page_html = "".join(
            f'<a href="/page-{i}">link {i}</a>' for i in range(20)
        )
        httpx_mock.add_response(
            url="https://example.com/robots.txt",
            text="User-agent: *\nAllow: /\n",
        )
        httpx_mock.add_response(
            url="https://example.com/",
            html=f"<html><body>{page_html}</body></html>",
        )
        for i in range(20):
            httpx_mock.add_response(
                url=f"https://example.com/page-{i}",
                html=f"<html><body>Page {i}</body></html>",
            )

        # Act
        results: list[dict] = await crawl(
            start_url="https://example.com/",
            max_pages=3,
            max_depth=2,
        )

        # Assert
        assert len(results) <= 3

    @pytest.mark.asyncio
    @pytest.mark.httpx_mock(assert_all_responses_were_requested=False)
    async def test_max_depth_respected(self, httpx_mock) -> None:
        """crawl() respecte max_depth : les pages au-delà de la profondeur sont ignorées."""
        # Arrange — chaîne de pages depth 0 → 1 → 2 → 3
        httpx_mock.add_response(
            url="https://example.com/robots.txt",
            text="User-agent: *\nAllow: /\n",
        )
        httpx_mock.add_response(
            url="https://example.com/",
            html='<html><body><a href="/depth-1">depth 1</a></body></html>',
        )
        httpx_mock.add_response(
            url="https://example.com/depth-1",
            html='<html><body><a href="/depth-2">depth 2</a></body></html>',
        )
        httpx_mock.add_response(
            url="https://example.com/depth-2",
            html='<html><body><a href="/depth-3">depth 3</a></body></html>',
        )

        # Act
        results: list[dict] = await crawl(
            start_url="https://example.com/",
            max_pages=10,
            max_depth=1,
        )

        # Assert — depth-2 et depth-3 ne doivent pas être crawlés
        crawled_urls = [r["url"] for r in results]
        assert not any("depth-2" in url or "depth-3" in url for url in crawled_urls)
