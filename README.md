# Document Context Search

Document Context Search is a research-focused web app that turns collections of PDF and DOCX files into a searchable corpus. Instead of showing only whether a term exists, it returns every occurrence with its surrounding context and links each result back to the original page or paragraph.

The app supports single-word and exact-phrase searches such as `thi`, `kỳ thi`, or `trung học phổ thông`. It can search regular documents as well as scanned, image-based PDFs through OCR, with support for Vietnamese and English text.

## Why I Built This

While working with large document collections, I found that locating specific information was often slow and frustrating. The problem was especially noticeable with scanned PDFs: although they looked like normal documents, their pages were stored as images, so standard PDF search could not recognize the text inside them.

I built this app to make document research faster and more systematic. It uses OCR to recover text from scanned pages, searches the resulting corpus, and presents every match with enough context to evaluate it quickly. Researchers can then trace a finding back to its source, revisit saved searches, and spend less time manually reading through files.


## Demo

![Dashboard demo](demo-dashboard.png)


![Searching demo](demo-searching.png)



## Features

- Upload PDF or DOCX.
- Search a word and show adjustable words before and after.
- Change the context window with the `Before` and `After` number inputs.
- Save search history in SQLite.
- Keyword folders: searching `táo` groups all `táo` searches together.
- Search bar inside Search Library filters by saved keyword/folder name only.
- Inside each keyword folder, results are grouped by uploaded file name.
- Click a saved file row to reopen its saved result table even after switching active files.
- Old PDF/DOCX history can usually reopen preview because uploaded files are kept in the backend `uploads/` folder.
- Delete a whole keyword folder or a specific file search record.
- PDF preview with page controls, Fit Width, zoom in, zoom out, and highlight boxes.
- DOCX preview with paragraph scrolling and highlighting.
- Optional OCR for scanned/image PDFs with Tesseract OCR.

## Run

```bash
cd flask_version
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open:

```text
http://127.0.0.1:5000
```

## If you use Conda instead of venv

```bash
cd flask_version
conda create -n document-search python=3.11 -y
conda activate document-search
pip install -r requirements.txt
python app.py
```

## OCR setup

OCR needs the Tesseract program installed on your computer, not just Python packages.

### macOS

```bash
brew install tesseract
brew install tesseract-lang
```

### Ubuntu/Debian

```bash
sudo apt-get update
sudo apt-get install tesseract-ocr tesseract-ocr-vie
```

### Windows

Install Tesseract OCR from UB Mannheim builds, then make sure the Tesseract install folder is added to PATH.

If OCR is not installed, normal PDF text search and DOCX search will still work.

## Notes

- PDF text search works best on normal PDFs with selectable text.
- OCR is for scanned PDFs or PDFs made of images.
- DOCX files do not contain exact visual page coordinates, so the app jumps to the paragraph instead.
- Uploaded files are saved in `uploads/`.
- Search history is saved in `document_search.db`.
- 0-match searches are not inserted into SQLite history.
- Before/after context preserves punctuation/symbols where possible, especially for DOCX and text-based PDF results.


### note

The file picker now auto-uploads the selected PDF/DOCX immediately after you choose it. The old manual upload button is hidden as a fallback, so the normal flow is now: Choose PDF/DOCX → Open → preview appears.


## crisp preview fix

PDF pages are now re-rendered at the current zoom/fit width resolution instead of stretching an older low-resolution preview image. This keeps the PDF clearer when switching between Fit width and zoom controls.


## update

- Fixed PDF context order so before/after words follow the visual reading order instead of the raw PDF content-stream order.
- Improved static PDF highlight boxes with small padding and visual-order sorting for text/OCR tokens.
- Kept crisp PDF rendering from v10 for zoom and Fit width.


## update

- Improved PDF/OCR reading order by grouping tokens into visual lines using center-y coordinates and a tolerance window.
- This reduces layout issues where a right-side header or column is read before a left-side header because its OCR bounding box is a few pixels higher.
- Applied to both the Static / Live Server version and the Flask version.


## Vietnamese OCR improvements

This version improves scanned-PDF OCR for Vietnamese documents by:

- Rendering OCR pages at a higher resolution before recognition.
- Adding an OCR language selector with Vietnamese + English as the default.
- Applying light grayscale/contrast/sharpen preprocessing before OCR.
- Passing Tesseract options that preserve spaces and use the LSTM OCR engine.

OCR quality still depends heavily on scan quality. Very blurry, tilted, compressed, or low-resolution scans may still misread Vietnamese tone marks.


## OCR accuracy notes

This update improves scanned-PDF OCR quality for mixed Vietnamese/English documents:

- Flask OCR now renders PDF pages at a higher OCR scale.
- Flask OCR no longer applies a hard black/white threshold, which could remove Vietnamese diacritics.
- Flask OCR uses sparse-text page segmentation (`psm 11`) for documents with headers, columns, and exam-style layouts.
- Static OCR also uses a higher render scale and sparse-text segmentation.

OCR is still not perfect on blurry scans. If a scan has mixed English and Vietnamese, use `Vietnamese + English`; if Tesseract adds too many Vietnamese accent marks to plain English words, try `English` or enable `Ignore accents` during search.


## OCR preprocessing note

OCR now uses **Clean noisy scan** preprocessing by default. This keeps the UI simpler and works better for the current scanned exam-style PDFs. If future files need a different OCR behavior, the preprocessing function can be adjusted in the code.
