# SYSTEM_DESIGN.md

# Document Context Search — Flask System Design

## 1. Project Overview

Document Context Search is a Flask-based web application that lets users upload PDF or DOCX files, search for keywords inside those documents, and review every match in a structured table. Each result includes the matched word, configurable context before and after the match, the source file name, and the document location.

The Flask version is the main full-stack implementation. It uses a Python backend for file upload, PDF/DOCX parsing, optional OCR, search history storage, and document preview support.

---

## 2. Core Goals

The app is designed to solve a common document review problem: normal document search can find a word, but it usually does not give a clean table of all matches with surrounding context.

Core goals:

- Upload PDF and DOCX files.
- Automatically preview the uploaded file after selection.
- Search for a keyword in the current document.
- Display all matches in a table.
- Show configurable numbers of words before and after each match.
- Preserve punctuation in the context where possible.
- Support exact-word search and accent-insensitive search.
- Avoid saving searches with 0 matches.
- Save successful searches in a Search Library grouped by keyword.
- Keep saved result snapshots so old result tables remain viewable later.
- Let users delete one saved file result, one keyword group, or all saved history.
- Let users search within the saved keyword library.
- Preview PDF pages and DOCX paragraphs.
- Click a result to jump to the matching PDF page or DOCX paragraph when the source file is available.
- Support OCR for scanned PDFs when Tesseract is installed.

---

## 3. Main User Flow

### 3.1 Upload and Preview

1. User opens the Flask web app.
2. User clicks **Choose PDF/DOCX**.
3. User selects a PDF or DOCX file.
4. The app automatically uploads the file to the Flask backend.
5. The backend stores the file in the `uploads/` folder.
6. The backend creates or updates a document record in SQLite.
7. The frontend shows the file name and loads the preview panel.

### 3.2 Keyword Search

1. User enters a keyword, such as `apple`.
2. User chooses search settings:
   - words before the match
   - words after the match
   - exact word matching
   - ignore accents
   - OCR layer search, if needed
3. User clicks **Search**.
4. The frontend sends a request to the Flask search API.
5. The backend parses the document and searches for the keyword.
6. If matches are found, the backend saves a search snapshot in SQLite.
7. The frontend renders the result table.
8. User can click a result row to jump to the location in the preview.

### 3.3 Search Library

The Search Library groups saved searches by keyword.

Example:

```text
apple
├── Example Contract.pdf — 3 matches
└── Example Notes.docx — 2 matches

policy
└── Example Handbook.pdf — 5 matches
```

The user can:

- click a saved file row to reload the saved result table;
- delete one saved file result;
- delete an entire keyword group;
- clear all saved history;
- search saved keyword groups using the library search bar.

If the saved file is still available in the backend `uploads/` folder, the app can reopen the preview and support jump/highlight behavior. If the file is unavailable, the app still shows the saved result table and context text.

---

## 4. High-Level Architecture

```text
Browser UI
   |
   | HTTP requests / JSON responses
   v
Flask Backend
   |
   |-- Upload API
   |-- Search API
   |-- History API
   |-- PDF Preview API
   |-- DOCX Preview API
   |-- OCR Status / OCR Search Logic
   |
   v
Storage Layer
   |-- uploads/ folder
   |-- SQLite database
```

---

## 5. Main Components

### 5.1 Frontend

The frontend is served by Flask and is responsible for the user interface.

Main responsibilities:

- file selection and automatic upload;
- keyword input and search options;
- results table rendering;
- Search Library rendering;
- delete actions for saved history;
- PDF page preview controls;
- DOCX paragraph preview;
- result-row click handling;
- showing user-friendly messages when a saved result cannot be traced because the original file is not open or unavailable.

Typical frontend files:

```text
templates/index.html
static/style.css
static/script.js
```

### 5.2 Flask Backend

The Flask backend handles server-side logic.

Main responsibilities:

- receiving uploaded files;
- validating supported file types;
- saving files into `uploads/`;
- creating document records;
- extracting text from PDF and DOCX files;
- rendering PDF pages as preview images;
- returning DOCX paragraphs for preview;
- building before/after context windows;
- saving search snapshots in SQLite;
- returning Search Library data;
- deleting saved history records;
- running OCR when requested and available.

Typical backend file:

```text
app.py
```

### 5.3 Storage Layer

The Flask version uses two storage locations:

```text
uploads/
```

Stores uploaded PDF/DOCX files.

```text
document_search.db
```

Stores document metadata and saved search history.

---

## 6. Flask API Design

| Route | Method | Purpose |
|---|---|---|
| `/` | GET | Render the main web page |
| `/api/upload` | POST | Upload PDF/DOCX and create a document record |
| `/api/search` | POST | Search a document for a keyword |
| `/api/history` | GET | Return saved Search Library data |
| `/api/history/search/<search_id>` | DELETE | Delete one saved search result |
| `/api/history/keyword/<keyword_norm>` | DELETE | Delete all saved searches under one keyword |
| `/api/history` | DELETE | Clear all saved history |
| `/api/document/<document_id>/pdf-page/<page_number>` | GET | Render a PDF page as an image for preview |
| `/api/document/<document_id>/docx-preview` | GET | Return DOCX paragraphs for preview |
| `/api/ocr-status` | GET | Check whether OCR is available |

---

## 7. Search Logic

### 7.1 Text Extraction

For PDF files, the backend uses PyMuPDF to extract words and page-position metadata. This allows the app to jump to a page and highlight a match.

For DOCX files, the backend uses `python-docx` to read paragraph text. DOCX files do not provide stable page coordinates, so tracing is based on paragraph position instead of exact page coordinates.

### 7.2 Context Window

For each match, the app stores:

- the matched word;
- the words before the match;
- the words after the match;
- source file name;
- location label;
- page/paragraph information;
- optional bounding box for PDF highlights.

The number of before/after words is configurable by the user.

### 7.3 Punctuation Handling

The search comparison can normalize punctuation so that searching for `apple` can still match `apple,` or `apple.`. However, the displayed context keeps punctuation where possible so the user can understand the real sentence.

### 7.4 Zero-Match Behavior

If a search returns 0 matches, the app displays the empty result state but does not save that search in the Search Library.

---

## 8. OCR Design

OCR is used for scanned PDFs or PDFs where text cannot be extracted normally.

The Flask version uses:

```text
pytesseract
Pillow
Tesseract OCR system package
```

OCR flow:

1. User enables OCR search.
2. Backend renders PDF pages as images.
3. Tesseract extracts text from the images.
4. Search runs on the OCR text layer.
5. Results are marked as OCR-based results.

OCR quality depends on image clarity, scan resolution, language settings, and Tesseract installation.

---

## 9. Preview and Trace Behavior

### PDF

PDF preview supports:

- previous page;
- next page;
- go to page;
- fit width;
- zoom in;
- zoom out;
- result-row click to jump to a page;
- highlight using bounding box coordinates when available.

### DOCX

DOCX preview supports:

- paragraph-based preview;
- scroll to matching paragraph;
- highlight keyword inside the paragraph.

Because DOCX does not store reliable visual page coordinates, paragraph-level tracing is the practical approach.

---

## 10. Deployment Notes

For local development, the app can run with:

```bash
python app.py
```

For production deployment, the app should use a WSGI server such as Gunicorn:

```bash
gunicorn app:app --bind 0.0.0.0:$PORT
```

Important deployment considerations:

- SQLite and `uploads/` are fine for local development or small demos.
- For production, use persistent storage for uploaded files.
- For production, consider PostgreSQL instead of SQLite.
- OCR requires Tesseract to be installed on the server.

---

## 11. Future Improvements

Possible future features:

- multi-keyword search;
- phrase search;
- filters by file type or date uploaded;
- export search results to CSV/Excel;
- user accounts;
- cloud file storage;
- PostgreSQL migration;
- more advanced OCR language settings;
- better DOCX layout rendering by converting DOCX to PDF.
