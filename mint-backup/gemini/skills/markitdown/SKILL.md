---
name: markitdown
description: >-
  Converts PDF, Word, PowerPoint, Excel, and other binary or layout-heavy
  documents into token-efficient Markdown using Microsoft MarkItDown. Use this
  skill whenever opening, reading, extracting, or summarizing a PDF or Office
  document to minimize token consumption.
---

# Microsoft MarkItDown (Token-Efficient Document Reader)

Use Microsoft's `markitdown` utility instead of ingesting raw PDFs or verbose
Office files directly into context. Converting to Markdown strips binary
objects, font tables, and layout noise while preserving headings, lists, and
tables.

## Workflow

1. **Convert the document to Markdown** (prefer local `markitdown`, fall back
   to `uvx` if an optional dependency is missing):

   ```powershell
   # Local CLI (stdout)
   markitdown "path/to/document.pdf"

   # Save to a scratch file for large documents
   markitdown "path/to/document.pdf" -o "output.md"
   ```

   If `markitdown` reports a missing format converter (e.g. `docx`, `xlsx`,
   `pptx`):

   ```powershell
   uvx "markitdown[all]" "path/to/document.docx" -o "output.md"
   ```

2. **Read economically**:
   - For short documents, read stdout directly.
   - For large PDFs, write to a temporary `.md` file in the session scratch
     directory, search it (`rg` / `Select-String`) for the needed sections, and
     read only those line ranges with `read_file` (`StartLine` / `EndLine`).

3. **Fallback for scanned PDFs**:
   - If `markitdown` returns empty or near-empty output on a non-empty PDF,
     the file is likely image-based/scanned. In that case, fall back to visual
     inspection (`read_file` on the PDF) or OCR.

