"""Zerlegt den EUR-Lex-HTML-Text des AI Act in zitierfähige Passagen.

Eine Passage ist:
  - ein Absatz eines Artikels          -> "Art. 50 Abs. 1"
  - eine Nummer in Artikeln ohne Absätze (z. B. Begriffe in Art. 3)
                                       -> "Art. 3 Nr. 1"
  - ein Artikel ohne Absätze/Nummern   -> "Art. 5"  (lange Texte in Teilen)
  - eine Nummer eines Anhangs          -> "Anhang III Nr. 1"
  - ein Erwägungsgrund                 -> "ErwG 132"

Der Parser arbeitet auf dem Text des Dokuments (Zeile für Zeile) und nicht auf
bestimmten CSS-Klassen. Dadurch funktioniert er mit der Amtsblatt-Fassung
(CELEX 32024R1689) und mit konsolidierten Fassungen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup


MAX_CHARS = 2500          # längere Passagen werden in Teile zerlegt

ARTICLE_RE = re.compile(r"^Artikel\s+(\d+[a-z]?)$")
ANNEX_RE = re.compile(r"^ANHANG\s+([IVXLC]+)$")
CHAPTER_RE = re.compile(r"^KAPITEL\s+([IVXLC]+)$")
SECTION_RE = re.compile(r"^ABSCHNITT\s+(\d+)$")
# Abschnitte in Anhängen: "Abschnitt A — ..." (Anhang I, VIII), "Abschnitt 1" (XI)
ANNEX_SECTION_RE = re.compile(r"^Abschnitt\s+([A-Z]|\d+)(?:\s|$)")
# Trennlinie für gestrichene Nummern in konsolidierten Fassungen
SEPARATOR_RE = re.compile(r"^[—–\-_]{3,}$")
PARAGRAPH_RE = re.compile(r"^\((\d+[a-z]?)\)\s+\S")
NUMBER_RE = re.compile(r"^(\d+[a-z]?)\.\s+\S")
LONE_MARKER_RE = re.compile(
    r"^(\(?\d+[a-z]?[.)]|\(?[a-z]{1,2}\)|\(?[ivxlc]+\)|[-–—•])$"
)
RECITAL_MARKER_RE = re.compile(r"^\((\d+)\)$")
CONSOLIDATION_RE = re.compile(r"[▼►◄]\s*[A-Z]?\d*")
BLOCK_TAGS = ["p", "div", "td", "th", "tr", "li", "table",
              "h1", "h2", "h3", "h4", "h5", "h6"]
END_OF_PREAMBLE = "HABEN FOLGENDE VERORDNUNG ERLASSEN"
END_OF_TEXT_RE = re.compile(r"^Geschehen zu \w+ am ")


@dataclass
class Passage:
    citation_label: str
    kind: str                     # article | annex | recital
    article: str                  # 'Art. 50' | 'Anhang III' | 'ErwG 12'
    heading: str
    chapter: str
    text: str
    order: int = 0

    def embedding_text(self) -> str:
        """Text, der eingebettet wird: Fundstelle + Überschrift + Inhalt."""
        head = f"KI-Verordnung (EU) 2024/1689, {self.citation_label}"
        if self.heading:
            head += f" – {self.heading}"
        if self.chapter:
            head += f" ({self.chapter})"
        return f"{head}\n{self.text}"


@dataclass
class _Block:
    kind: str
    article: str
    heading: str
    chapter: str
    lines: list[str] = field(default_factory=list)


# HTML -> Zeilen ---------------------------------------------------------------

def html_to_lines(html: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")

    for tag in soup(["script", "style", "head", "noscript"]):
        tag.decompose()

    # Fußnoten (Verweise im Text und Fußnotentexte) entfernen
    for tag in soup.select('[class*="oj-note"], [class*="note-tag"], .note'):
        tag.decompose()

    # Zeilenumbruch nur nach Block-Elementen, nicht nach <span>/<a> im Satz
    for tag in soup.find_all(BLOCK_TAGS):
        tag.append("\n")
    for br in soup.find_all("br"):
        br.replace_with("\n")

    return text_to_lines(soup.get_text(""))


def text_to_lines(text: str) -> list[str]:
    raw = []
    for line in text.splitlines():
        line = CONSOLIDATION_RE.sub("", line)
        line = re.sub(r"\s+", " ", line.replace("\xa0", " ")).strip()
        if line and not SEPARATOR_RE.match(line):
            raw.append(line)

    # Aufzählungszeichen, die in eigener Tabellenzelle stehen ("a)", "1."),
    # mit der folgenden Zeile verbinden. Ein allein stehendes "(1)" ist vor
    # "HABEN FOLGENDE VERORDNUNG ERLASSEN" ein Erwägungsgrund und bleibt
    # allein; danach (und in konsolidierten Fassungen ohne Erwägungsgründe)
    # ist es die Nummer eines Absatzes.
    preamble_end = next(
        (n for n, l in enumerate(raw) if END_OF_PREAMBLE in l), -1
    )
    lines: list[str] = []
    i = 0
    while i < len(raw):
        line = raw[i]
        in_preamble = i < preamble_end
        if (LONE_MARKER_RE.match(line)
                and not (in_preamble and RECITAL_MARKER_RE.match(line))
                and i + 1 < len(raw)):
            lines.append(f"{line} {raw[i + 1]}")
            i += 2
            continue
        lines.append(line)
        i += 1
    return lines


# Zeilen -> Blöcke (Erwägungsgründe, Artikel, Anhänge) -------------------------

def _split_blocks(lines: list[str]) -> list[_Block]:
    blocks: list[_Block] = []

    # Erwägungsgründe: zwischen Anfang und "HABEN FOLGENDE VERORDNUNG ERLASSEN"
    end = next((i for i, l in enumerate(lines) if END_OF_PREAMBLE in l), None)
    if end is not None:
        i = 0
        while i < end:
            m = RECITAL_MARKER_RE.match(lines[i])
            if m and i + 1 < end:
                number = m.group(1)
                block = _Block("recital", f"ErwG {number}", "", "")
                i += 1
                while i < end and not RECITAL_MARKER_RE.match(lines[i]):
                    block.lines.append(lines[i])
                    i += 1
                blocks.append(block)
                continue
            i += 1
        body = lines[end + 1:]
    else:
        body = lines

    chapter = ""
    section = ""
    current: _Block | None = None
    i = 0
    while i < len(body):
        line = body[i]
        nxt = body[i + 1] if i + 1 < len(body) else ""

        if END_OF_TEXT_RE.match(line):
            current = None
            i += 1
            continue

        m = CHAPTER_RE.match(line)
        if m and nxt:
            chapter = f"Kapitel {m.group(1)} – {nxt}"
            section = ""
            current = None
            i += 2
            continue

        m = SECTION_RE.match(line)
        if m and nxt:
            section = f"Abschnitt {m.group(1)} – {nxt}"
            i += 2
            continue

        m = ARTICLE_RE.match(line)
        if m and nxt:
            ctx = chapter + (f", {section}" if section else "")
            current = _Block("article", f"Art. {m.group(1)}", nxt, ctx)
            blocks.append(current)
            i += 2
            continue

        m = ANNEX_RE.match(line)
        if m:
            chapter = ""
            section = ""
            current = _Block("annex", f"Anhang {m.group(1)}", nxt, "")
            blocks.append(current)
            i += 2
            continue

        if current is not None:
            current.lines.append(line)
        i += 1

    return blocks


# Blöcke -> Passagen -----------------------------------------------------------

def _group(lines: list[str], pattern: re.Pattern) -> list[tuple[str | None, list[str]]]:
    """Gruppiert Zeilen an Zeilen, die mit `pattern` beginnen."""
    groups: list[tuple[str | None, list[str]]] = []
    for line in lines:
        m = pattern.match(line)
        if m:
            groups.append((m.group(1), [line]))
        elif groups:
            groups[-1][1].append(line)
        else:
            groups.append((None, [line]))
    return groups


def _chunk(text: str, limit: int = MAX_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    current = ""
    for line in text.split("\n"):
        while len(line) > limit:                     # sehr lange Zeile
            cut = line.rfind(". ", 0, limit)
            cut = cut + 1 if cut > limit // 2 else limit
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:cut].strip())
            line = line[cut:].strip()
        if current and len(current) + 1 + len(line) > limit:
            parts.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        parts.append(current)
    return parts


def _emit(block: _Block, label: str, lines: list[str], out: list[Passage]):
    text = "\n".join(lines).strip()
    if not text:
        return
    chunks = _chunk(text)
    for n, chunk in enumerate(chunks, start=1):
        suffix = f" (Teil {n}/{len(chunks)})" if len(chunks) > 1 else ""
        out.append(Passage(label + suffix, block.kind, block.article,
                           block.heading, block.chapter, chunk))


def _sections(block: _Block) -> list[tuple[str, list[str]]]:
    """Teilt einen Anhang mit Abschnitten (z. B. Anhang VIII Abschnitt A/B/C)
    in (Fundstellen-Präfix, Zeilen). Die Abschnittsüberschrift bleibt als
    Einleitung am Anfang der Zeilen."""
    if block.kind != "annex" or not any(ANNEX_SECTION_RE.match(l)
                                        for l in block.lines):
        return [(block.article, block.lines)]
    parts: list[tuple[str, list[str]]] = []
    for line in block.lines:
        m = ANNEX_SECTION_RE.match(line)
        if m:
            parts.append((f"{block.article} Abschnitt {m.group(1)}", [line]))
        elif parts:
            parts[-1][1].append(line)
        else:
            parts.append((block.article, [line]))
    return parts


def blocks_to_passages(blocks: list[_Block]) -> list[Passage]:
    passages: list[Passage] = []
    for block in blocks:
        if block.kind == "recital":
            _emit(block, block.article, block.lines, passages)
            continue

        for base, block_lines in _sections(block):
            unit = "Abs." if block.kind == "article" else "Nr."
            pattern = PARAGRAPH_RE if block.kind == "article" else NUMBER_RE
            groups = _group(block_lines, pattern)

            if block.kind == "article" and all(k is None for k, _ in groups):
                # Artikel ohne Absätze, z. B. Art. 3 (Begriffsbestimmungen)
                groups = _group(block_lines, NUMBER_RE)
                unit = "Nr."

            if all(k is None for k, _ in groups):
                _emit(block, base, block_lines, passages)
                continue

            intro = ""
            for key, lines in groups:
                if key is None:
                    # Text vor dem ersten Absatz / der ersten Nummer
                    # (z. B. "Für die Zwecke dieser Verordnung bezeichnet ...").
                    # Kurze Einleitungen werden jeder Nummer vorangestellt,
                    # damit die Passage für sich verständlich ist.
                    intro = "\n".join(lines)
                    if unit == "Abs." or len(intro) > 400:
                        _emit(block, base, lines, passages)
                        intro = ""
                    continue
                if unit == "Nr." and intro:
                    lines = [intro] + lines
                _emit(block, f"{base} {unit} {key}", lines, passages)

    for order, passage in enumerate(passages, start=1):
        passage.order = order
    return passages


def parse_html(html: str, include_recitals: bool = True) -> list[Passage]:
    passages = blocks_to_passages(_split_blocks(html_to_lines(html)))
    if not include_recitals:
        passages = [p for p in passages if p.kind != "recital"]
        for order, passage in enumerate(passages, start=1):
            passage.order = order
    return passages


def summary(passages: list[Passage]) -> dict:
    return {
        "passagen": len(passages),
        "artikel": len({p.article for p in passages if p.kind == "article"}),
        "anhaenge": len({p.article for p in passages if p.kind == "annex"}),
        "erwaegungsgruende": len({p.article for p in passages if p.kind == "recital"}),
    }
