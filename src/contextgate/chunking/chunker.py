"""Split parsed pages into small chunks (plain Python)."""

from dataclasses import dataclass

MAX_CHARS = 900  # a chunk body is never longer than this
OVERLAP_CHARS = 100  # the end of one part is repeated at the start of the next

@dataclass
class TextChunk:
    index: int  # position in the document: 0, 1, 2 ...
    text: str  # heading path + body, this is what we search
    heading: str  # for example "Leave Policy > Annual Leave"
    page_number: int


def read_heading(line):
    """'## Pay' gives (2, 'Pay'). A normal line gives (0, '')."""
    line = line.strip()
    level = len(line) - len(line.lstrip("#"))
    if level == 0 or level > 6 or line[level : level + 1] != " ":
        return 0, ""
    return level, line[level:].strip()


def cut_without_overlap(text, limit):
    """Cut text into parts of at most `limit` characters."""
    parts = []
    while len(text) > limit:
        cut = text.rfind(". ", 0, limit)  # try to cut after a sentence
        if cut > 0:
            cut = cut + 1
        else:
            cut = text.rfind(" ", 0, limit)  # else cut at a space
        if cut <= 0:
            cut = limit
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    if text:
        parts.append(text)
    return parts


def cut_long_text(text):
    """Cut text longer than MAX_CHARS. Each part starts with the end of the part before."""
    if len(text) <= MAX_CHARS:
        return [text]

    # leave room for the overlap, so a part never goes over MAX_CHARS
    parts = cut_without_overlap(text, MAX_CHARS - OVERLAP_CHARS)

    result = [parts[0]]
    for i in range(1, len(parts)):
        tail = parts[i - 1][-OVERLAP_CHARS:]
        # start the tail at a clean place: after a full stop, or after a space
        if ". " in tail:
            tail = tail.split(". ", 1)[1]
        elif " " in tail:
            tail = tail.split(" ", 1)[1]
        result.append(tail + " " + parts[i])
    return result


def split_page(page_text):
    """Return a list of (heading_path, body) for one page."""
    headings = []  # for example ["Leave Policy", "Annual Leave"]
    pieces = []
    lines = []

    def save_piece():
        body = "\n".join(lines).strip()
        lines.clear()
        if body:
            pieces.append((" > ".join(headings), body))

    for line in page_text.splitlines():
        level, title = read_heading(line)
        if level == 0:
            lines.append(line)
        else:
            save_piece()
            headings[:] = headings[: level - 1] + [title]
    save_piece()
    return pieces


def chunk_pages(pages):
    """pages looks like [{"number": 1, "text": "..."}]. Returns TextChunk list."""
    chunks = []
    for page in pages:
        for heading, body in split_page(page["text"]):
            for part in cut_long_text(body):
                text = heading + "\n" + part if heading else part
                chunks.append(TextChunk(len(chunks), text, heading, page["number"]))
    return chunks