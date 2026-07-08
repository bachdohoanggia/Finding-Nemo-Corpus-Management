# knowledge_transfer.md

# Document Context Search — Flask Knowledge Transfer

## 1. Purpose

This document explains how to run, understand, maintain, and extend the Flask version of the Document Context Search project. It is intended for a future developer, teammate, or reviewer who needs to understand the project quickly.

---

## 2. Project Summary

Document Context Search is a Flask web app for searching keywords inside PDF and DOCX files. The app shows every match in a result table with configurable context before and after the keyword. It also saves successful search results in a Search Library grouped by keyword.

Main features:

- upload PDF/DOCX files;
- automatically preview a file after it is selected;
- search keywords inside documents;
- view all matches in a table;
- adjust the number of words before and after each match;
- preserve punctuation in displayed context;
- choose exact-word search or broader matching;
- optionally ignore accents;
- avoid saving searches with 0 matches;
- save search history by keyword;
- search saved keyword history;
- delete saved history items;
- preview PDF and DOCX files;
- click results to trace/highlight when the source file is available;
- use OCR for scanned PDFs when Tesseract is installed.

---

## 3. Project Structure

Typical Flask project structure:

```text
flask_version/
├── app.py
├── requirements.txt
├── document_search.db
├── uploads/
├── templates/
│   └── index.html
└── static/
    ├── style.css
    └── script.js
```

### Main Files

| File or Folder | Purpose |
|---|---|
| `app.py` | Main Flask backend application and API routes. |
| `requirements.txt` | Python dependencies. |
| `templates/index.html` | Main HTML page served by Flask. |
| `static/script.js` | Frontend JavaScript that calls Flask APIs. |
| `static/style.css` | Styling and responsive layout. |
| `uploads/` | Stores uploaded PDF/DOCX files. |
| `document_search.db` | SQLite database created at runtime. |

---

## 4. How to Run Locally

Go to the Flask project folder:

```bash
cd flask_version
```

Create a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the app:

```bash
python app.py
```

Open:

```text
http://127.0.0.1:5000
```

### Conda Alternative

```bash
cd flask_version
conda create -n document-search python=3.11 -y
conda activate document-search
pip install -r requirements.txt
python app.py
```

---

## 5. Dependencies

Common Python dependencies:

```text
Flask
PyMuPDF
python-docx
pytesseract
Pillow
gunicorn
```

| Dependency | Purpose |
|---|---|
| `Flask` | Backend web framework. |
| `PyMuPDF` | Extract PDF text and render PDF pages. |
| `python-docx` | Extract DOCX paragraphs and table text. |
| `pytesseract` | Python wrapper for OCR. |
| `Pillow` | Image processing for OCR. |
| `gunicorn` | Production WSGI server for deployment. |

### OCR System Dependency

OCR requires Tesseract to be installed on the machine.

Mac:

```bash
brew install tesseract
brew install tesseract-lang
```

Ubuntu/Debian:

```bash
sudo apt-get update
sudo apt-get install tesseract-ocr tesseract-ocr-vie
```

If Tesseract is not installed, the app can still upload, preview, and search normal text-based PDF/DOCX files. OCR search will not be available.

---

## 6. Main Backend Workflows

### 6.1 Upload Workflow

Endpoint:

```text
POST /api/upload
```

The backend:

1. validates that the file is PDF or DOCX;
2. creates a unique document ID;
3. saves the file into `uploads/`;
4. stores document metadata in SQLite;
5. returns document details to the frontend.

The frontend automatically calls this endpoint after the user selects a file.

### 6.2 Search Workflow

Endpoint:

```text
POST /api/search
```

The backend receives:

- `document_id`;
- keyword;
- number of words before;
- number of words after;
- exact-word setting;
- ignore-accents setting;
- OCR setting.

The backend:

1. loads the document record;
2. extracts text from the file;
3. searches for the keyword;
4. builds context for each match;
5. returns results to the frontend;
6. saves the search only if at least one match is found.

### 6.3 History Workflow

Endpoint:

```text
GET /api/history
```

The backend returns saved searches grouped by normalized keyword.

The frontend displays the Search Library on the left side of the page. Clicking a saved file row reloads the saved result table.

### 6.4 Preview Workflow

PDF preview endpoint:

```text
GET /api/document/<document_id>/pdf-page/<page_number>
```

DOCX preview endpoint:

```text
GET /api/document/<document_id>/docx-preview
```

PDF preview is page-based. DOCX preview is paragraph-based.

---

## 7. Frontend Behavior

The frontend handles:

- file input change event;
- automatic upload after file selection;
- current document state;
- keyword search request;
- result table rendering;
- saved history rendering;
- PDF preview controls;
- DOCX paragraph scrolling;
- user-friendly preview messages.

Important UI behavior:

- If a saved result belongs to the currently open file, clicking a result can trace/highlight the match.
- If a saved result belongs to another file, the table still appears, but the preview explains that the source file needs to be opened again to jump to the exact location.
- The preview should not stack duplicate status messages when switching between saved searches.

---

## 8. Search Result Behavior

Each result row should include:

- result number;
- before-context text;
- matched word;
- after-context text;
- location label;
- source file name.

Example table row:

| # | 5 words before | Match | 5 words after | Location |
|---|---|---|---|---|
| 1 | The basket contains one red | apple | and two oranges nearby. | Page 1 |

The app should preserve punctuation in displayed context when possible.

---

## 9. Common Issues and Fixes

### File selected but preview does not show

The frontend should auto-upload on file selection. Confirm the file input `change` event calls the upload function.

### Search with 0 matches appears in history

The backend should only save searches when `match_count > 0`.

### Saved history duplicates appear

The database should enforce:

```sql
UNIQUE(keyword_norm, document_id)
```

When a duplicate search occurs, update the existing record instead of inserting a new one.

### PDF scan has no searchable text

Use OCR search. Make sure Tesseract is installed.

### DOCX does not jump to exact visual page

This is expected. DOCX does not provide stable page coordinates. The app traces DOCX results by paragraph.

### Old saved result does not jump to preview

Make sure the source file still exists in `uploads/`. If the file was deleted, the app can still show saved context from `results_json`, but it cannot trace/highlight the original location.

---

## 10. Deployment Notes

For local development:

```bash
python app.py
```

For production-style deployment:

```bash
gunicorn app:app --bind 0.0.0.0:$PORT
```

Deployment reminders:

- Include `gunicorn` in `requirements.txt`.
- Make sure the server has persistent storage if using SQLite and local uploads.
- For a more production-ready version, migrate from SQLite to PostgreSQL.
- For durable uploaded files, use persistent disk or cloud object storage.
- OCR requires installing Tesseract on the deployment server.

---

## 11. Suggested Future Improvements

Possible improvements:

- export results to CSV or Excel;
- search multiple keywords at once;
- support phrase search;
- add filters by file name, file type, or upload date;
- add user accounts;
- migrate SQLite to PostgreSQL;
- store files in cloud storage;
- improve OCR language options;
- convert DOCX to PDF for more accurate visual tracing.
