"""Crawl statique async borné au domaine enregistrable (INGEST-01).

Respect robots.txt, bornage max_pages/max_depth, garde SSRF (T-2-03),
échecs partiels conservés (D-09).
"""
import ipaddress
import logging
import urllib.robotparser
import xml.etree.ElementTree as ET
from collections import deque
from urllib.parse import urljoin, urlparse

import httpx
import tldextract
from selectolax.lexbor import LexborHTMLParser

logger = logging.getLogger(__name__)

_SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"

_PRIVATE_PREFIXES = (
    "127.",
    "10.",
    "192.168.",
    "169.254.",
)
_PRIVATE_RANGES_16: tuple[tuple[int, int], ...] = tuple(
    (172 << 8 | i, 172 << 8 | i) for i in range(16, 32)
)


def _is_private_ip(host: str) -> bool:
    """Retourne True si l'host est une IP privée/loopback/link-local."""
    try:
        addr = ipaddress.ip_address(host)
        return addr.is_private or addr.is_loopback or addr.is_link_local
    except ValueError:
        return False


def _is_safe_url(url: str) -> bool:
    """Garde SSRF (T-2-03): seuls http/https, pas d'IP privées/loopback.

    Bloque localhost, 127.x, 10.x, 192.168.x, 172.16-31.x, 169.254.x, ::1.
    """
    try:
        parsed = urlparse(url)
    except Exception:
        return False

    if parsed.scheme not in ("http", "https"):
        return False

    host = parsed.hostname or ""
    if not host:
        return False

    if host in ("localhost", "::1"):
        return False

    if _is_private_ip(host):
        return False

    # String-based check for hostnames that resolve to private ranges
    for prefix in _PRIVATE_PREFIXES:
        if host.startswith(prefix):
            return False

    return True


def same_registered_domain(url1: str, url2: str) -> bool:
    """Retourne True si url1 et url2 partagent le même domaine enregistrable.

    Utilise tldextract (PSL) pour gérer correctement les ccTLD (bbc.co.uk).
    """
    ext1 = tldextract.extract(url1)
    ext2 = tldextract.extract(url2)
    # top_domain_under_public_suffix est le successeur de registered_domain (tldextract 5.x)
    return ext1.top_domain_under_public_suffix == ext2.top_domain_under_public_suffix


def _extract_page_data(url: str, html: str) -> dict:
    """Extrait title et text depuis le HTML d'une page."""
    tree = LexborHTMLParser(html)
    title_node = tree.css_first("title")
    title = title_node.text(strip=True) if title_node else ""
    body_node = tree.css_first("body")
    text = body_node.text(strip=True) if body_node else tree.text(strip=True)
    return {"url": url, "title": title, "text": text}


def _collect_links(html: str, base_url: str, start_url: str) -> list[str]:
    """Extrait les liens <a href> depuis le HTML, filtrés au même domaine enregistrable."""
    tree = LexborHTMLParser(html)
    links: list[str] = []
    for node in tree.css("a[href]"):
        href = node.attributes.get("href", "")
        if not href:
            continue
        absolute = urljoin(base_url, href)
        parsed = urlparse(absolute)
        # Normaliser en supprimant le fragment
        clean = parsed._replace(fragment="").geturl()
        if same_registered_domain(clean, start_url) and _is_safe_url(clean):
            links.append(clean)
    return links


async def _fetch_robots(client: httpx.AsyncClient, start_url: str) -> urllib.robotparser.RobotFileParser:
    """Télécharge et parse robots.txt pour le domaine de start_url."""
    parsed = urlparse(start_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)
    try:
        resp = await client.get(robots_url)
        if resp.status_code == 200:
            rp.parse(resp.text.splitlines())
        else:
            # Pas de robots.txt ou erreur → tout autorisé
            rp.parse([])
    except Exception as exc:
        logger.warning("robots.txt fetch failed for %s: %s", robots_url, exc)
        rp.parse([])
    return rp


async def _discover_sitemap_urls(
    client: httpx.AsyncClient,
    start_url: str,
    rp: urllib.robotparser.RobotFileParser,
) -> list[str]:
    """Tente de lire /sitemap.xml et retourne les URLs filtrées."""
    parsed = urlparse(start_url)
    sitemap_url = f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"
    try:
        resp = await client.get(sitemap_url)
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.text)
        urls: list[str] = []
        for loc in root.iter(f"{_SITEMAP_NS}loc"):
            url = (loc.text or "").strip()
            if url and same_registered_domain(url, start_url) and _is_safe_url(url) and rp.can_fetch("*", url):
                urls.append(url)
        return urls
    except Exception as exc:
        logger.debug("sitemap.xml unavailable for %s: %s", sitemap_url, exc)
        return []


async def crawl(
    start_url: str,
    max_pages: int,
    max_depth: int,
    use_sitemap: bool = False,
) -> list[dict]:
    """Crawl statique async borné au domaine enregistrable de start_url.

    Args:
        start_url: URL de départ — doit être http/https et pas IP privée.
        max_pages: Nombre maximum de pages à retourner.
        max_depth: Profondeur maximale de crawl (0 = page de départ uniquement).
        use_sitemap: Si True, tente de charger /sitemap.xml pour amorcer la queue.

    Returns:
        list[{"url": str, "title": str, "text": str}] — pages crawlées avec succès.
        Les échecs partiels sont loggés et ignorés (D-09).
    """
    if not _is_safe_url(start_url):
        logger.error("start_url refusé (SSRF guard): %s", start_url)
        return []

    results: list[dict] = []
    visited: set[str] = set()
    # queue: (url, depth)
    queue: deque[tuple[str, int]] = deque()

    async with httpx.AsyncClient(follow_redirects=True, timeout=10) as client:
        rp = await _fetch_robots(client, start_url)

        # Amorcer depuis sitemap si demandé
        if use_sitemap:
            sitemap_urls = await _discover_sitemap_urls(client, start_url, rp)
            for url in sitemap_urls:
                if url not in visited:
                    queue.append((url, 0))

        # Toujours inclure la page de départ
        if start_url not in visited:
            queue.appendleft((start_url, 0))

        while queue and len(results) < max_pages:
            url, depth = queue.popleft()

            if url in visited:
                continue
            visited.add(url)

            if not rp.can_fetch("*", url):
                logger.debug("robots.txt disallow: %s", url)
                continue

            try:
                resp = await client.get(url)
            except Exception as exc:
                logger.warning("Échec GET %s: %s", url, exc)
                continue

            if resp.status_code != 200:
                logger.warning("HTTP %s pour %s — ignoré", resp.status_code, url)
                continue

            page_data = _extract_page_data(url, resp.text)
            results.append(page_data)

            if depth < max_depth:
                for link in _collect_links(resp.text, url, start_url):
                    if link not in visited:
                        queue.append((link, depth + 1))

    return results
