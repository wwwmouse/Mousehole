# 模块职责：网页 URL 抓取、SSRF 防护与 HTML 正文提取为干净 Markdown。

from __future__ import annotations

import ipaddress
import re
import socket
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

import httpx
from lxml import etree, html as lxml_html

from app.core.version import APP_VERSION
from app.shared.exceptions import PayloadTooLargeError, UnprocessableError

DEFAULT_TIMEOUT_SECONDS = 15.0
MAX_HTML_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5

USER_AGENT = f"mousehole/{APP_VERSION} (+https://github.com/wwwmouse/Mousehole)"

NOISE_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "svg",
        "iframe",
        "nav",
        "footer",
        "aside",
        "form",
        "button",
    }
)


def _is_forbidden_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_url(url: str) -> str:
    """校验 URL 协议为 http/https 且解析结果不指向本地或内网地址。"""
    cleaned = url.strip()
    parsed = urlsplit(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise UnprocessableError(
            "请输入有效的 http 或 https 网页链接",
            details={"url": cleaned},
        )
    if parsed.username or parsed.password:
        raise UnprocessableError("出于安全限制，不支持携带用户名或密码的链接")

    hostname = parsed.hostname.strip().lower()
    if hostname in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}:
        raise UnprocessableError("出于安全限制，不允许抓取本地或内网地址")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_forbidden_ip(ip_literal):
            raise UnprocessableError("出于安全限制，不允许抓取本地或内网地址")
        return cleaned

    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnprocessableError(
            f"无法解析目标域名：{hostname}",
            details={"host": hostname},
        ) from exc

    resolved_any = False
    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        raw_ip = str(sockaddr[0]).split("%", 1)[0]
        try:
            addr = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        resolved_any = True
        if _is_forbidden_ip(addr):
            raise UnprocessableError("出于安全限制，不允许抓取本地或内网地址")

    if not resolved_any:
        raise UnprocessableError(
            f"未能解析目标域名地址：{hostname}",
            details={"host": hostname},
        )
    return cleaned


def fetch_url_content(
    url: str,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = MAX_HTML_BYTES,
    max_redirects: int = MAX_REDIRECTS,
    transport: httpx.BaseTransport | None = None,
) -> tuple[str, str, str]:
    """抓取公网网页内容（手动校验重定向，限制大小与 MIME），返回 (最终URL, content_type, 文本)。"""
    current = validate_public_url(url)
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,text/markdown,text/plain;q=0.9,*/*;q=0.1",
    }

    with httpx.Client(
        follow_redirects=False,
        timeout=timeout,
        headers=headers,
        transport=transport,
    ) as client:
        for _ in range(max_redirects + 1):
            try:
                with client.stream("GET", current) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            raise UnprocessableError("网页重定向响应缺少目标地址")
                        current = validate_public_url(urljoin(current, location))
                        continue

                    if response.status_code >= 400:
                        raise UnprocessableError(
                            f"网页抓取失败（HTTP {response.status_code}）",
                            details={"url": current, "status_code": response.status_code},
                        )

                    content_type = (
                        response.headers.get("content-type", "")
                        .split(";", 1)[0]
                        .strip()
                        .lower()
                    )
                    if content_type and content_type not in {
                        "text/html",
                        "application/xhtml+xml",
                        "text/plain",
                        "text/markdown",
                    }:
                        raise UnprocessableError(
                            f"不支持的网页内容类型：{content_type}",
                            details={"content_type": content_type},
                        )

                    chunks: list[bytes] = []
                    total = 0
                    for chunk in response.iter_bytes():
                        total += len(chunk)
                        if total > max_bytes:
                            raise PayloadTooLargeError(
                                "网页内容体积超过 5 MB 上限",
                                details={"max_bytes": max_bytes},
                            )
                        chunks.append(chunk)

                    raw_bytes = b"".join(chunks)
                    encoding = response.encoding or "utf-8"
                    text = raw_bytes.decode(encoding, errors="replace")
                    return current, content_type or "text/html", text
            except httpx.HTTPError as exc:
                raise UnprocessableError(
                    f"无法连接目标网页：{exc.__class__.__name__}",
                    details={"url": current},
                ) from exc

    raise UnprocessableError("网页重定向次数过多，已中止抓取", details={"url": current})


def _collapse_inline(text: str) -> str:
    return re.sub(r"[ \t\r\n]+", " ", text)


def _inline_to_md(node: lxml_html.HtmlElement, base_url: str) -> str:
    parts: list[str] = []
    if node.text:
        parts.append(_collapse_inline(node.text))
    for child in node:
        tag = str(child.tag).lower() if isinstance(child.tag, str) else ""
        if tag in NOISE_TAGS:
            if child.tail:
                parts.append(_collapse_inline(child.tail))
            continue
        if tag == "br":
            parts.append("\n")
        elif tag == "code":
            code_txt = "".join(child.itertext()).strip()
            if code_txt:
                parts.append(f"`{code_txt}`")
        elif tag in ("strong", "b"):
            inner = _inline_to_md(child, base_url).strip()
            if inner:
                parts.append(f"**{inner}**")
        elif tag in ("em", "i"):
            inner = _inline_to_md(child, base_url).strip()
            if inner:
                parts.append(f"*{inner}*")
        elif tag == "a":
            inner = _inline_to_md(child, base_url).strip()
            href = (child.get("href") or "").strip()
            if inner and href and not href.startswith("#") and not href.startswith("javascript:"):
                resolved = urljoin(base_url, href)
                parts.append(f"[{inner}]({resolved})")
            elif inner:
                parts.append(inner)
        else:
            parts.append(_inline_to_md(child, base_url))
        if child.tail:
            parts.append(_collapse_inline(child.tail))
    return "".join(parts)


def _table_to_md(table: lxml_html.HtmlElement, base_url: str) -> str:
    rows: list[list[str]] = []
    for tr in table.xpath(".//tr"):
        cells = [
            _inline_to_md(cell, base_url).strip().replace("|", "\\|")
            for cell in tr.xpath("./th|./td")
        ]
        if cells:
            rows.append(cells)
    if not rows:
        return ""
    col_count = max(len(r) for r in rows)
    normalized = [r + [""] * (col_count - len(r)) for r in rows]
    lines = [
        "| " + " | ".join(normalized[0]) + " |",
        "| " + " | ".join(["---"] * col_count) + " |",
    ]
    for row in normalized[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _blocks_to_md(
    node: lxml_html.HtmlElement, base_url: str, out: list[str], *, list_depth: int = 0
) -> None:
    for child in node:
        if not isinstance(child.tag, str):
            continue
        tag = child.tag.lower()
        if tag in NOISE_TAGS:
            continue
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            level = int(tag[1])
            text = _inline_to_md(child, base_url).strip()
            if text:
                out.append(f"{'#' * level} {text}")
        elif tag == "p":
            text = _inline_to_md(child, base_url).strip()
            if text:
                out.append(text)
        elif tag == "blockquote":
            inner_blocks: list[str] = []
            _blocks_to_md(child, base_url, inner_blocks, list_depth=list_depth)
            text = "\n".join(inner_blocks) if inner_blocks else _inline_to_md(child, base_url).strip()
            if text:
                quoted = "\n".join(f"> {line}" for line in text.splitlines() if line.strip())
                if quoted:
                    out.append(quoted)
        elif tag == "pre":
            code_el = child.find(".//code")
            lang = ""
            if code_el is not None:
                cls = code_el.get("class") or ""
                m = re.search(r"language-([\w.+-]+)", cls)
                if m:
                    lang = m.group(1)
                raw = "".join(code_el.itertext())
            else:
                raw = "".join(child.itertext())
            cleaned_code = raw.strip("\r\n")
            if cleaned_code:
                out.append(f"```{lang}\n{cleaned_code}\n```")
        elif tag in {"ul", "ol"}:
            list_lines: list[str] = []
            indent = "  " * list_depth
            for idx, li in enumerate(child.xpath("./li"), start=1):
                prefix = f"{idx}. " if tag == "ol" else "- "
                text = _inline_to_md(li, base_url).strip()
                if text:
                    list_lines.append(f"{indent}{prefix}{text}")
            if list_lines:
                out.append("\n".join(list_lines))
        elif tag == "table":
            tbl = _table_to_md(child, base_url)
            if tbl:
                out.append(tbl)
        elif tag == "hr":
            out.append("---")
        else:
            # Generic container (div/section/article/main/header...)
            has_block_child = any(
                isinstance(grand.tag, str)
                and grand.tag.lower()
                in {
                    "h1",
                    "h2",
                    "h3",
                    "h4",
                    "h5",
                    "h6",
                    "p",
                    "ul",
                    "ol",
                    "blockquote",
                    "pre",
                    "table",
                    "div",
                    "section",
                    "article",
                    "main",
                    "hr",
                }
                for grand in child
            )
            if has_block_child:
                _blocks_to_md(child, base_url, out, list_depth=list_depth)
            else:
                text = _inline_to_md(child, base_url).strip()
                if text:
                    out.append(text)


def _sanitize_filename(title: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", title).strip(" ._")
    cleaned = cleaned[:120].strip(" ._") or "webpage"
    if not cleaned.lower().endswith(".md"):
        cleaned = f"{cleaned}.md"
    return cleaned


def html_to_markdown(
    raw_text: str,
    *,
    source_url: str,
    title_override: str | None = None,
    content_type: str = "text/html",
) -> tuple[str, str]:
    """将网页 HTML（或纯文本/Markdown 响应）清洗并转换为带来源头的 Markdown。"""
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    fallback_host = urlsplit(source_url).hostname or "webpage"

    if content_type in {"text/plain", "text/markdown"}:
        body = raw_text.strip()
        if len(re.sub(r"\s+", "", body)) < 10:
            raise UnprocessableError("目标网页返回的内容过短或为空")
        title = (title_override or "").strip() or fallback_host
        markdown = (
            f"# {title}\n\n"
            f"> 来源：{source_url}\n"
            f"> 抓取时间：{fetched_at}\n\n"
            f"---\n\n"
            f"{body}\n"
        )
        return _sanitize_filename(title), markdown

    try:
        doc = lxml_html.fromstring(raw_text)
    except (etree.ParserError, etree.XMLSyntaxError, ValueError) as exc:
        raise UnprocessableError("网页 HTML 解析失败", details={"url": source_url}) from exc

    # 先提取标题，再剥离噪声标签
    og_titles = doc.xpath('//meta[@property="og:title"]/@content')
    title_els = doc.xpath("//title/text()")
    h1_els = doc.xpath("//h1")
    h1_text = _inline_to_md(h1_els[0], source_url).strip() if h1_els else ""
    title = (
        (title_override or "").strip()
        or (og_titles[0].strip() if og_titles else "")
        or (title_els[0].strip() if title_els else "")
        or h1_text
        or fallback_host
    )

    body_container = None
    for xpath in ("//article", "//main", "//body"):
        matches = doc.xpath(xpath)
        if matches:
            text_len = len(re.sub(r"\s+", "", "".join(matches[0].itertext())))
            if xpath != "//body" and text_len < 120:
                continue
            body_container = matches[0]
            break
    if body_container is None:
        body_container = doc

    # 从选定容器剥离页眉（非 article 顶层除外）/导航/脚本等噪声
    for el in list(body_container.iter()):
        if isinstance(el.tag, str) and el.tag.lower() in (NOISE_TAGS | {"header"}):
            parent = el.getparent()
            if parent is not None and el is not body_container:
                parent.remove(el)

    blocks: list[str] = []
    _blocks_to_md(body_container, source_url, blocks)
    body_md = "\n\n".join(blocks).strip()

    if len(re.sub(r"\s+", "", body_md)) < 20:
        raise UnprocessableError(
            "未能从该网页提取到有效正文内容（可能需要登录或依赖前端动态渲染）",
            details={"url": source_url},
        )

    markdown = (
        f"# {title}\n\n"
        f"> 来源：{source_url}\n"
        f"> 抓取时间：{fetched_at}\n\n"
        f"---\n\n"
        f"{body_md}\n"
    )
    return _sanitize_filename(title), markdown
