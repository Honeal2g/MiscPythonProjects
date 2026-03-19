"""
Family tree importer — uses the Claude API (Files API + vision) to extract
family members and relationships from a PDF or photo (JPEG, PNG, WEBP, GIF).

Requirements:
    pip install anthropic>=0.49.0

Usage:
    from pdf_importer import PDFImporter
    importer = PDFImporter(api_key="sk-ant-...")   # or set ANTHROPIC_API_KEY env var
    result = importer.extract("family_tree.pdf", progress_cb=print)
    result = importer.extract("photo.jpg", progress_cb=print)
    # result.members, result.parent_child, result.spouses
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import anthropic


# ---------------------------------------------------------------------------
# Data structures returned by the importer
# ---------------------------------------------------------------------------

@dataclass
class MemberData:
    name: str
    birth_date: str = ""
    death_date: str = ""
    gender: str = "Unknown"
    notes: str = ""


@dataclass
class ExtractedFamilyTree:
    members: list = field(default_factory=list)          # list[MemberData]
    parent_child: list = field(default_factory=list)     # list[tuple[str, str]]
    spouses: list = field(default_factory=list)          # list[tuple[str, str]]


# ---------------------------------------------------------------------------
# Extraction prompt
# ---------------------------------------------------------------------------

_EXTRACTION_PROMPT = """\
Carefully examine this family tree document and extract every person and \
relationship you can find.

Return your answer as a single JSON object — no markdown, no explanation, \
just the JSON — matching this exact structure:

{
  "members": [
    {
      "name": "Full Name As Shown",
      "birth_date": "YYYY or YYYY-MM-DD or empty string",
      "death_date": "YYYY or YYYY-MM-DD or empty string (empty if still living)",
      "gender": "Male | Female | Other | Unknown",
      "notes": "occupation, location, or any other text attached to this person"
    }
  ],
  "parent_child_relationships": [
    {"parent_name": "Exact Name", "child_name": "Exact Name"}
  ],
  "spouse_relationships": [
    {"person1_name": "Exact Name", "person2_name": "Exact Name"}
  ]
}

Rules:
- Include EVERY person visible, even if information is partial.
- Use names exactly as they appear in the document.
- In relationship entries, use names that match exactly the "name" field in members.
- If a date is a range (e.g. "b. 1890?") keep it as-is in birth_date/death_date.
- Return ONLY the raw JSON object.
"""


# ---------------------------------------------------------------------------
# Importer
# ---------------------------------------------------------------------------

# Supported file extensions → MIME types
_MIME_TYPES: dict[str, str] = {
    ".pdf":  "application/pdf",
    ".jpg":  "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png":  "image/png",
    ".webp": "image/webp",
    ".gif":  "image/gif",
}

SUPPORTED_EXTENSIONS = list(_MIME_TYPES.keys())


class PDFImporter:
    """Extract a family tree from a PDF or image using Claude claude-opus-4-6 vision."""

    def __init__(self, api_key: str | None = None):
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise ValueError(
                "Anthropic API key required. Pass api_key= or set ANTHROPIC_API_KEY."
            )
        self._client = anthropic.Anthropic(api_key=key)

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def extract(self, file_path: str, progress_cb=None) -> ExtractedFamilyTree:
        """Upload a PDF or image to the Files API and ask Claude to extract the tree.

        Args:
            file_path: Path to a PDF, JPEG, PNG, WEBP, or GIF file.
            progress_cb: Optional callable(message: str) for status updates.

        Returns:
            ExtractedFamilyTree with .members, .parent_child, .spouses.
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        ext = path.suffix.lower()
        if ext not in _MIME_TYPES:
            raise ValueError(
                f"Unsupported file type '{ext}'. "
                f"Supported: {', '.join(SUPPORTED_EXTENSIONS)}"
            )

        mime = _MIME_TYPES[ext]
        file_id = self._upload(path, mime, progress_cb)
        try:
            return self._analyze(file_id, mime, progress_cb)
        finally:
            self._delete(file_id)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _upload(self, path: Path, mime: str, progress_cb) -> str:
        if progress_cb:
            progress_cb(f"Uploading {path.name} to Claude…")
        with open(path, "rb") as f:
            uploaded = self._client.beta.files.upload(
                file=(path.name, f, mime),
            )
        return uploaded.id

    def _analyze(self, file_id: str, mime: str, progress_cb) -> ExtractedFamilyTree:
        if progress_cb:
            progress_cb("Claude is reading the family tree…")

        # PDFs use the "document" block; images use the "image" block
        if mime == "application/pdf":
            file_block = {"type": "document", "source": {"type": "file", "file_id": file_id}}
        else:
            file_block = {"type": "image", "source": {"type": "file", "file_id": file_id}}

        response = self._client.beta.messages.create(
            model="claude-opus-4-6",
            max_tokens=16000,
            thinking={"type": "adaptive"},
            betas=["files-api-2025-04-14"],
            messages=[{
                "role": "user",
                "content": [
                    file_block,
                    {"type": "text", "text": _EXTRACTION_PROMPT},
                ],
            }],
        )

        if progress_cb:
            progress_cb("Parsing extracted data…")

        # Find the first text block (skip thinking blocks)
        text = next(
            (b.text for b in response.content if b.type == "text"),
            None,
        )
        if not text:
            raise RuntimeError("Claude returned no text response.")

        return self._parse_response(text)

    def _delete(self, file_id: str):
        try:
            self._client.beta.files.delete(file_id)
        except Exception:
            pass  # Best-effort cleanup

    @staticmethod
    def _parse_response(text: str) -> ExtractedFamilyTree:
        # Claude might wrap JSON in a code fence — strip it if present
        stripped = text.strip()
        if stripped.startswith("```"):
            lines = stripped.splitlines()
            # Remove first and last fence lines
            inner = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
            stripped = inner.strip()

        try:
            data = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Could not parse Claude's response as JSON: {exc}\n\nRaw response:\n{text[:500]}"
            ) from exc

        members = [
            MemberData(
                name=m.get("name", "").strip(),
                birth_date=m.get("birth_date", "").strip(),
                death_date=m.get("death_date", "").strip(),
                gender=m.get("gender", "Unknown").strip(),
                notes=m.get("notes", "").strip(),
            )
            for m in data.get("members", [])
            if m.get("name", "").strip()
        ]

        parent_child = [
            (r["parent_name"].strip(), r["child_name"].strip())
            for r in data.get("parent_child_relationships", [])
            if r.get("parent_name") and r.get("child_name")
        ]

        spouses = [
            (r["person1_name"].strip(), r["person2_name"].strip())
            for r in data.get("spouse_relationships", [])
            if r.get("person1_name") and r.get("person2_name")
        ]

        return ExtractedFamilyTree(
            members=members,
            parent_child=parent_child,
            spouses=spouses,
        )
