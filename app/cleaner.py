"""Conservatively clean email bodies while preserving meaningful context."""

import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup


NON_CONTENT_TAGS = (
    "script",
    "style",
    "head",
    "noscript",
    "template",
    "iframe",
)

BLOCK_TAGS = (
    "address",
    "article",
    "aside",
    "div",
    "footer",
    "header",
    "main",
    "p",
    "section",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "ul",
    "ol",
    "table",
    "blockquote",
    "pre",
)

DEVICE_SIGNATURE_PATTERN = re.compile(
    r"^\s*(?:"
    r"sent from my (?:iphone|ipad|android(?: device)?)"
    r"|sent from outlook for (?:android|ios)"
    r"|get outlook for (?:android|ios)"
    r")[.!]?\s*$",
    re.IGNORECASE,
)

STRIKETHROUGH_STYLE = re.compile(
    r"(?:^|;)\s*text-decoration(?:-line)?\s*:[^;]*\bline-through\b",
    re.IGNORECASE,
)


def remove_non_content_elements(soup: BeautifulSoup) -> None:
    """Remove non-content HTML elements and explicitly hidden elements."""
    for element in soup.find_all(NON_CONTENT_TAGS):
        element.decompose()

    for element in soup.find_all(True):
        if element.attrs is None:
            continue

        style = re.sub(
            r"\s+",
            "",
            str(element.get("style", "")).lower(),
        )

        if (
            element.has_attr("hidden")
            or re.search(
                r"(?:^|;)(?:display:none|visibility:hidden)"
                r"(?:!important)?(?:;|$)",
                style,
            )
        ):
            element.decompose()


def preserve_hyperlinks(soup: BeautifulSoup) -> None:
    """Preserve visible link text and meaningful hyperlink destinations."""
    for link in soup.find_all("a"):
        href = str(link.get("href", "")).strip()
        label = link.get_text(" ", strip=True)

        try:
            scheme = urlsplit(href).scheme.lower()
        except ValueError:
            scheme = ""

        if href and scheme in {"http", "https", "mailto"}:
            if not label or label == href:
                replacement = href
            else:
                replacement = f"{label} ({href})"
        else:
            replacement = label

        link.replace_with(replacement)


def preserve_image_descriptions(soup: BeautifulSoup) -> None:
    """Preserve available image alternative text without loading images."""
    for image in soup.find_all("img"):
        description = str(image.get("alt", "")).strip()

        if description:
            image.replace_with(f"[Image: {description}]")
        else:
            image.decompose()


def preserve_lists(soup: BeautifulSoup) -> None:
    """Preserve ordered and unordered list structure."""
    for item in soup.find_all("li"):
        parent = item.parent

        if parent and parent.name == "ol":
            siblings = item.find_previous_siblings("li")

            try:
                start = int(parent.get("start", 1))
            except (TypeError, ValueError):
                start = 1

            number = start + len(siblings)
            prefix = f"{number}. "
        else:
            prefix = "- "

        item.insert_before("\n")
        item.insert(0, prefix)
        item.append("\n")


def preserve_tables(soup: BeautifulSoup) -> None:
    """Preserve table rows and separate adjacent cells."""
    for row in soup.find_all("tr"):
        cells = row.find_all(["td", "th"], recursive=False)

        for cell in cells[:-1]:
            cell.append(" | ")

        row.append("\n")


def preserve_quoted_content(soup: BeautifulSoup) -> None:
    """Mark quoted HTML content without deleting its text."""
    for quote in soup.find_all("blockquote"):
        quote.insert_before("\n[Quoted content]\n")
        quote.insert_after("\n[End quoted content]\n")


def preserve_strikethrough(soup: BeautifulSoup) -> None:
    """Retain the visual distinction of crossed-out text in HTML email."""
    marked: set[int] = set()
    for element in soup.find_all(True):
        if not (
            element.name in {"s", "strike", "del"}
            or STRIKETHROUGH_STYLE.search(str(element.get("style", "")))
        ):
            continue
        if any(id(parent) in marked for parent in element.parents):
            continue
        marked.add(id(element))
        element.insert_before(" [Struck-through content] ")
        element.insert_after(" [End struck-through content] ")


def html_to_text(body: str) -> str:
    """Convert HTML into readable text while retaining useful structure."""
    soup = BeautifulSoup(body, "html.parser")

    remove_non_content_elements(soup)
    preserve_strikethrough(soup)
    preserve_image_descriptions(soup)
    preserve_hyperlinks(soup)
    preserve_lists(soup)
    preserve_tables(soup)
    preserve_quoted_content(soup)

    for element in soup.find_all("br"):
        element.replace_with("\n")

    for element in soup.find_all("hr"):
        element.replace_with("\n---\n")

    for element in soup.find_all(BLOCK_TAGS):
        element.insert_before("\n")
        element.append("\n")

    return soup.get_text()


def remove_device_signatures(text: str) -> str:
    """Remove recognizable standalone device signature lines."""
    return "\n".join(
        line
        for line in text.splitlines()
        if not DEVICE_SIGNATURE_PATTERN.fullmatch(line)
    )


def normalize_whitespace(text: str) -> str:
    """Normalize whitespace while preserving readable line boundaries."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u00a0", " ")
    text = text.replace("\u200b", "")
    text = text.replace("\ufeff", "")

    lines = [
        re.sub(r"[^\S\n]+", " ", line).strip()
        for line in text.splitlines()
    ]

    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def clean_email_body(
    body: str | None,
    content_type: str = "text",
) -> str:
    """Return cleaned email text without truncating meaningful content."""
    normalized_type = content_type.strip().lower()

    if normalized_type not in {"html", "text"}:
        raise ValueError(
            f"Unsupported email content type: {content_type}"
        )

    if not body:
        return ""

    text = html_to_text(body) if normalized_type == "html" else body

    text = normalize_whitespace(text)
    text = remove_device_signatures(text)
    text = normalize_whitespace(text)

    return text
