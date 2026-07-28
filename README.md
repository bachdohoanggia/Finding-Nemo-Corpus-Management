# Document Search App v18

This folder is based on the stable v16 preview/highlight behavior, with phrase search added.

You can search one word or consecutive phrases such as:

- `thi`
- `kỳ thi`
- `trung học phổ thông`

Phrase search requires the words to be next to each other in the same order.


# Demo
Screenshot:

![Dashboard demo](demo-dashboard.png)


![Searching demo](demo-searching.png)



# Flask + SQLite Version v5

This version is a backend app with Flask and SQLite.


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
