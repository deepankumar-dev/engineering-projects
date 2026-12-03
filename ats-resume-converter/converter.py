"""
ATS Resume Converter
Takes an existing resume (.docx) and produces an ATS-friendly version:
- Single column, no tables/text boxes/graphics
- Standard section headers
- Plain bullet characters (no arrows/icons)
- Contact info in the body (not header/footer)
- Standard font (Calibri), consistent sizing

Usage:
    python converter.py "path/to/old_resume.docx" ["path/to/output.docx"]
"""

import sys
import re
from pathlib import Path

from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

SECTION_ALIASES = {
    "SUMMARY": ["SUMMARY", "OBJECTIVE", "PROFILE", "ABOUT"],
    "EDUCATION": ["EDUCATION", "ACADEMIC BACKGROUND"],
    "EXPERIENCE": ["WORK EXPERIENCE", "EXPERIENCE", "EMPLOYMENT HISTORY", "PROFESSIONAL EXPERIENCE"],
    "SKILLS": ["TECHNICAL SKILLS", "SKILLS", "CORE COMPETENCIES"],
    "PROJECTS": ["PROJECTS", "PERSONAL PROJECTS", "KEY PROJECTS"],
    "CERTIFICATIONS": ["CERTIFICATIONS", "CERTIFICATES", "LICENSES"],
    "LEADERSHIP": ["LEADERSHIP & ACTIVITIES", "LEADERSHIP AND ACTIVITIES", "LEADERSHIP", "ACTIVITIES",
                   "EXTRACURRICULAR", "VOLUNTEER EXPERIENCE"],
    "AWARDS": ["AWARDS", "HONORS", "ACHIEVEMENTS"],
}

SECTION_ORDER = ["SUMMARY", "EDUCATION", "EXPERIENCE", "SKILLS", "PROJECTS",
                  "CERTIFICATIONS", "AWARDS", "LEADERSHIP"]

# characters that commonly trip up ATS parsers or just look unprofessional in plain text
CHAR_REPLACEMENTS = {
    "→": "->",   # →
    "–": "-",    # –
    "—": "-",    # —
    "‘": "'", "’": "'",
    "“": '"', "”": '"',
    "•": "-",    # •
    " ": " ",
}


def clean_text(text: str) -> str:
    for bad, good in CHAR_REPLACEMENTS.items():
        text = text.replace(bad, good)
    text = text.strip()
    text = re.sub(r"\s*\|\s*$", "", text)  # drop trailing separator from empty tab stops
    return text.strip()


W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def is_bullet_paragraph(p) -> bool:
    if p.style and p.style.name and "List" in p.style.name:
        return True
    return p._p.find(f".//{W_NS}numPr") is not None


def extract_paragraphs(docx_path: str):
    """Extract (text, is_bullet) pairs from a .docx, preserving order, including text in tables."""
    doc = Document(docx_path)
    paras = []

    def walk_body(body):
        for element in body.element.body:
            tag = element.tag.split("}")[-1]
            if tag == "p":
                from docx.text.paragraph import Paragraph
                p = Paragraph(element, body)
                text = clean_text(p.text.replace("\t", " | "))
                if text:
                    paras.append((text, is_bullet_paragraph(p)))
            elif tag == "tbl":
                from docx.table import Table
                t = Table(element, body)
                for row in t.rows:
                    for cell in row.cells:
                        for p in cell.paragraphs:
                            text = clean_text(p.text.replace("\t", " | "))
                            if text:
                                paras.append((text, is_bullet_paragraph(p)))

    walk_body(doc)
    return paras


def looks_like_header(line: str) -> str:
    """Return canonical section name if line matches a known section header, else None."""
    upper = line.strip().upper().rstrip(":")
    for canonical, aliases in SECTION_ALIASES.items():
        if upper in aliases:
            return canonical
    return None


def strip_bullet_marker(line: str) -> str:
    return re.sub(r"^\s*[-••*▪◦]\s+", "", line).strip()


def parse_resume(paragraphs):
    """
    Split (text, is_bullet) paragraphs into: header block (name/contact, before
    first section header) and a dict of section -> list of (text, is_bullet).
    """
    sections = {key: [] for key in SECTION_ALIASES}
    header_lines = []
    current = None

    for line, is_bullet in paragraphs:
        section = looks_like_header(line)
        if section:
            current = section
            continue
        if current is None:
            header_lines.append(line)
        else:
            sections[current].append((line, is_bullet))

    return header_lines, sections


def build_ats_docx(header_lines, sections, output_path):
    doc = Document()

    # base style
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    for section in doc.sections:
        section.top_margin = Pt(36)
        section.bottom_margin = Pt(36)
        section.left_margin = Pt(54)
        section.right_margin = Pt(54)

    # --- Header block: name (line 1), then contact/other lines ---
    if header_lines:
        name_p = doc.add_paragraph()
        name_run = name_p.add_run(header_lines[0])
        name_run.bold = True
        name_run.font.size = Pt(18)
        name_p.alignment = WD_ALIGN_PARAGRAPH.LEFT

        for line in header_lines[1:]:
            p = doc.add_paragraph(line)
            p.paragraph_format.space_after = Pt(2)

    # --- Sections, in a fixed, ATS-conventional order ---
    for section in SECTION_ORDER:
        lines = sections.get(section, [])
        if not lines:
            continue

        doc.add_paragraph()  # spacer
        heading = doc.add_paragraph()
        run = heading.add_run(section)
        run.bold = True
        run.font.size = Pt(13)
        heading.paragraph_format.space_after = Pt(4)
        # simple bottom border effect via underline (ATS-safe, not a graphic)
        run.underline = True

        for line, is_bullet in lines:
            if not line.strip():
                continue
            if is_bullet or re.match(r"^\s*[-••*▪◦]\s+", line):
                text = strip_bullet_marker(line)
                p = doc.add_paragraph(text, style="List Bullet")
            else:
                p = doc.add_paragraph(line)
            p.paragraph_format.space_after = Pt(2)

    doc.save(output_path)


def main():
    if len(sys.argv) < 2:
        print("Usage: python converter.py <input.docx> [output.docx]")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    if not input_path.exists():
        print(f"File not found: {input_path}")
        sys.exit(1)

    if len(sys.argv) >= 3:
        output_path = Path(sys.argv[2])
    else:
        output_path = input_path.with_name(input_path.stem + "_ATS.docx")

    paragraphs = extract_paragraphs(str(input_path))
    header_lines, sections = parse_resume(paragraphs)
    build_ats_docx(header_lines, sections, str(output_path))

    print(f"ATS-friendly resume written to: {output_path}")

    found = [s for s in SECTION_ORDER if sections.get(s)]
    missing_from_order = [s for s in sections if sections[s] and s not in found]
    print(f"Sections detected: {', '.join(found) if found else 'none'}")
    if not header_lines:
        print("Warning: no header/contact block detected before the first section.")


if __name__ == "__main__":
    main()
