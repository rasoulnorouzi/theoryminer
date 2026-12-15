"""fetch — the network part of the downloader: one GET, robots.txt, the wait per site, the PDF check.

Every request of the downloader goes through _get(). It waits WAIT seconds between two requests to
the same site, keeps the cookies of the run (some sites set a cookie on a redirect), and gives the
reason of a failure as a short note ("HTTP 403", "timeout").
"""

import html
import http.client
import http.cookiejar
import json
import re
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser
from urllib.parse import urljoin, urlsplit

USER_AGENT = "theoryminer (https://github.com/rasoulnorouzi/theoryminer)"
ACCEPT = "application/pdf, text/html;q=0.9, */*;q=0.8"     # a PDF first, else the landing page
WAIT = 1.0              # seconds between two requests to the same site, as tmsr-doi-downloader waits
TIMEOUT = 60            # seconds before a request gives up (a large PDF on a slow link needs time)
PDF_START = b"%PDF-"    # the first bytes of every PDF file
PDF_START_WINDOW = 1024     # some servers put a few bytes before "%PDF-"; the PDF standard permits 1024

# A <meta> tag. Matches '<meta name="citation_pdf_url" content="/a.pdf">'; not '<link rel="alternate">'.
META_TAG = re.compile(r"<meta\s[^>]*>", re.IGNORECASE)
# The name that Google Scholar reads for the PDF link of a paper.
# Matches 'name="citation_pdf_url"'; not 'name="citation_title"'.
PDF_META_NAME = re.compile(r"""name\s*=\s*["']citation_pdf_url["']""", re.IGNORECASE)
# The value of a meta tag. Matches 'content="https://a.org/a.pdf"'; not 'name="a"'.
META_CONTENT = re.compile(r"""content\s*=\s*["']([^"']+)["']""", re.IGNORECASE)

API_TIMEOUT = 20        # seconds before a request to an API (JSON) gives up; a healthy API answers in < 2 s.
                        # Europe PMC sometimes takes 30-60 s per answer (measured 2026-12-15): give up sooner
SLOW_API = 10           # seconds; an API answer that takes longer counts as slow (a healthy API answers in < 2 s)
MAX_SLOW = 2            # after this many slow answers or timeouts from one site, the run skips the site

_OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
_ROBOTS = {}            # {site: robots.txt parser}, read once per site and run
_LAST_REQUEST = {}      # {site: the time of the last request}, for the wait per site
# The workers of download_papers() share the dicts below. _LOCK guards them.
_LOCK = threading.Lock()
_SITE_LOCKS = {}        # {site: lock}; one request at a time per site, as with one worker
_JSON = {}              # {url: (data, note)}, every API answer of the run; a second source reads it here
_SLOW = {}              # {site: the number of slow answers and timeouts in this run}


def start_run():
    """Forget the API answers and the slow-answer counts of an earlier run.

    download_papers() calls this at the start of each run. So a site that was slow in an earlier
    run gets a new chance, and a new run asks the APIs again.
    """
    with _LOCK:
        _JSON.clear()
        _SLOW.clear()


def _site_lock(site):
    """Return the lock of the site. Make it at the first request to the site."""
    with _LOCK:
        if site not in _SITE_LOCKS:
            _SITE_LOCKS[site] = threading.Lock()
        return _SITE_LOCKS[site]


def _too_slow(site):
    """Return True when the site gave MAX_SLOW slow answers or timeouts in this run."""
    with _LOCK:
        return _SLOW.get(site, 0) >= MAX_SLOW


def _count_slow(site):
    """Add one slow answer or timeout to the count of the site."""
    with _LOCK:
        _SLOW[site] = _SLOW.get(site, 0) + 1


def _site(url):
    """Return the scheme and the host of a url.

    Example:
        >>> _site("https://www.frontiersin.org/articles/10.3389/x/pdf")
        'https://www.frontiersin.org'
    """
    return "{0.scheme}://{0.netloc}".format(urlsplit(url))


def _wait_for(site):
    """Sleep until WAIT seconds have passed since the last request to the site."""
    last = _LAST_REQUEST.get(site)
    if last is None:
        return
    pause = WAIT - (time.time() - last)
    if pause > 0:
        time.sleep(pause)


def _request(url, timeout):
    """Return (body, final_url, note) of one GET request. The note is "" on success, else the reason."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": ACCEPT})
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.read(), response.geturl(), ""
    except urllib.error.HTTPError as error:
        return b"", url, f"HTTP {error.code}"
    except TimeoutError:
        return b"", url, "timeout"
    except urllib.error.URLError as error:
        # A timeout while the connection opens comes as a URLError with a TimeoutError inside.
        if isinstance(error.reason, TimeoutError):
            return b"", url, "timeout"
        return b"", url, "URLError"
    except (http.client.HTTPException, OSError) as error:
        return b"", url, type(error).__name__


def _get(url, timeout=TIMEOUT):
    """Return (body, final_url, note) of a GET request. The note is "" on success, else the reason.

    The final url is the url after the redirects. The step waits WAIT seconds between two
    requests to the same site, and it sends one request at a time to a site, also with several
    workers. It does not wait between two different sites. A timeout counts as a slow answer, and
    so does an API answer (timeout=API_TIMEOUT) that takes more than SLOW_API seconds; a PDF can
    take longer. After MAX_SLOW slow answers from a site, the step skips the site for the rest
    of the run.
    """
    site = _site(url)
    if _too_slow(site):
        return b"", url, f"skipped: {urlsplit(url).netloc} was slow {MAX_SLOW} times in this run"
    with _site_lock(site):
        _wait_for(site)
        start = time.time()
        body, final_url, note = _request(url, timeout)
        _LAST_REQUEST[site] = time.time()
    slow_api = timeout == API_TIMEOUT and time.time() - start > SLOW_API
    if note == "timeout" or slow_api:
        _count_slow(site)
    return body, final_url, note


def _get_json(url):
    """Return (data, note) of a GET request that gives JSON. data is None when the request fails.

    The step asks each url once per run. Two sources that need the same answer (PMC and
    Europe PMC; Crossref and the preprint source) share it. It gives up after API_TIMEOUT seconds.
    """
    with _LOCK:
        if url in _JSON:
            return _JSON[url]
    body, _, note = _get(url, API_TIMEOUT)
    result = (None, note)
    if not note:
        try:
            result = (json.loads(body), "")
        except ValueError:
            result = (None, "not JSON")
    with _LOCK:
        _JSON[url] = result
    return result


def _robots_allow(url):
    """Return True when the robots.txt of the site allows a robot to read the url.

    A site without a robots.txt allows every url.
    """
    site = _site(url)
    if site not in _ROBOTS:
        body, _, _ = _get(site + "/robots.txt")
        parser = urllib.robotparser.RobotFileParser()
        parser.parse(body.decode("utf-8", "replace").splitlines())
        _ROBOTS[site] = parser
    return _ROBOTS[site].can_fetch("*", url)


def _is_pdf(body):
    """Return True when the bytes are a PDF file.

    Example:
        >>> _is_pdf(b"%PDF-1.7 ..."), _is_pdf(b"<html>")
        (True, False)
    """
    return PDF_START in body[:PDF_START_WINDOW]


def _pdf_link_in_page(body, page_url):
    """Return the PDF link of an HTML page (its citation_pdf_url meta tag), or "" when it has none.

    Most publishers and repositories put this tag on the landing page of a paper for Google
    Scholar. A relative link is made absolute with the url of the page.

    Example:
        >>> _pdf_link_in_page(b'<meta name="citation_pdf_url" content="/x.pdf?a=1&amp;b=2">', "https://a.org/p")
        'https://a.org/x.pdf?a=1&b=2'
    """
    text = body[:500_000].decode("utf-8", "replace")    # the meta tags are in the head of the page
    for tag in META_TAG.findall(text):
        if not PDF_META_NAME.search(tag):
            continue
        content = META_CONTENT.search(tag)
        if content:
            return urljoin(page_url, html.unescape(content.group(1)))
    return ""


def _fetch(url, respect_robots):
    """Return (body, final_url, note) of a GET request that robots.txt allows."""
    if respect_robots and not _robots_allow(url):
        return b"", url, "robots.txt blocks it"
    return _get(url)


def _try_url(url, path, respect_robots):
    """Save the PDF of one url into path. Return "" when the PDF is saved, else why not.

    A url can give the PDF itself, or an HTML page (a landing page or a repository page).
    For a page, the step follows its citation_pdf_url meta tag once.
    """
    body, page_url, note = _fetch(url, respect_robots)
    if note:
        return note
    if not _is_pdf(body):
        pdf_url = _pdf_link_in_page(body, page_url)
        if not pdf_url or pdf_url == url:
            return "not a PDF"
        body, _, note = _fetch(pdf_url, respect_robots)
        if note:
            return f"{note} (the PDF link of the page)"
    if not _is_pdf(body):
        return "not a PDF"
    with open(path, "wb") as fh:
        fh.write(body)
    return ""


def _fetch_pdf(urls, path, respect_robots, tried):
    """Try the urls in turn until one gives a PDF. Return "" when the PDF is saved, else the notes.

    Args:
        urls: The links of one source.
        path: Where to save the PDF.
        respect_robots: True: skip a url that robots.txt does not allow.
        tried: The urls that an earlier source tried for this DOI. The step skips them and adds
            the new ones. The step changes this set in place.
    """
    notes = []
    for url in urls:
        if url in tried:
            continue
        tried.add(url)
        note = _try_url(url, path, respect_robots)
        if not note:
            return ""
        notes.append(f"{urlsplit(url).netloc} {note}")
    if not notes:
        return "no new link"
    return ", ".join(notes)
