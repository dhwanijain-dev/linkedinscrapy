import html
import re
from pathlib import Path

import pandas as pd


INPUT_FILE = Path("text.txt")
OUTPUT_FILE = Path("linkedin_comments_cleaned.xlsx")

ARTICLE_PATTERN = re.compile(
    r"<article\s+class=\"comments-comment-entity[\s\S]*?</article>",
    re.IGNORECASE,
)

NAME_PATTERN = re.compile(
    r"comments-comment-meta__description-title\">\s*(.*?)\s*</span>",
    re.IGNORECASE | re.DOTALL,
)

SUBHEADING_PATTERN = re.compile(
    r"comments-comment-meta__description-subtitle\">\s*(.*?)\s*</div>",
    re.IGNORECASE | re.DOTALL,
)

COMMENT_PATTERNS = [
    re.compile(
        r"comments-comment-item__main-content[^\"]*\"[^>]*>\s*(.*?)\s*</span>",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"<div[^>]*class=\"update-components-text[^\"]*\"[^>]*>\s*(.*?)\s*</div>",
        re.IGNORECASE | re.DOTALL,
    ),
]


def normalize_space(value: str) -> str:
    return " ".join(value.split()).strip()


def html_fragment_to_text(fragment: str) -> str:
    without_markers = re.sub(r"<!---->", " ", fragment)
    without_tags = re.sub(r"<[^>]+>", " ", without_markers)
    decoded = html.unescape(without_tags)
    return normalize_space(decoded)


def extract_first_text(pattern: re.Pattern[str], content: str) -> str:
    match = pattern.search(content)
    if not match:
        return ""
    return html_fragment_to_text(match.group(1))


def extract_comment_text(content: str) -> str:
    for pattern in COMMENT_PATTERNS:
        match = pattern.search(content)
        if match:
            text = html_fragment_to_text(match.group(1))
            if text:
                return text
    return ""


def is_excluded_name(name: str) -> bool:
    lowered = normalize_space(name).lower()
    lowered = lowered.replace("’", " ").replace("'", " ")
    return "yashasvi" in lowered and "gupta" in lowered


def parse_comments(raw_html: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []

    for article in ARTICLE_PATTERN.findall(raw_html):
        name = extract_first_text(NAME_PATTERN, article)
        subheading = extract_first_text(SUBHEADING_PATTERN, article)
        comment = extract_comment_text(article)

        if not name:
            continue

        if is_excluded_name(name):
            continue

        if not any([subheading, comment]):
            continue

        rows.append(
            {
                "Name": name,
                "Subheading": subheading,
                "Comment": comment,
            }
        )

    return rows


def main() -> None:
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Input file not found: {INPUT_FILE}")

    raw_html = INPUT_FILE.read_text(encoding="utf-8", errors="ignore")
    rows = parse_comments(raw_html)

    data = pd.DataFrame(rows, columns=["Name", "Subheading", "Comment"])
    data = data.drop_duplicates(subset=["Name", "Comment"], keep="first").reset_index(drop=True)

    data.to_excel(OUTPUT_FILE, index=False)
    print(f"Saved {len(data)} rows to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
