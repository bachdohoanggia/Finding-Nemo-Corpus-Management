# BUG_FIX_LOG.md — Flask Version Only

## Project: Document Context Search — Flask Version

This document records the main bugs found during development of the **Flask version** of the Document Context Search app. It focuses only on the backend/full-stack version, not the Static / Live Server implementation.

The Flask version uses:

```text
Flask backend
PyMuPDF for PDF text extraction and PDF page rendering
python-docx for DOCX text extraction
pytesseract + Tesseract OCR for scanned PDFs
SQLite for Search Library history
uploads/ folder for uploaded files
HTML/CSS/JavaScript frontend
```

---

# 1. Search results with `0 matches` were saved to Search Library

## Original behavior

When a user searched for a word or phrase that did not exist in the uploaded document, the app still saved that search to the history database.

Example:

```text
Uploaded file: Example.pdf
Search keyword: apple
Search result: 0 matches

Search Library:
- apple
  - Example.pdf — 0 matches
```

This created empty keyword folders in the Search Library, which made the app feel messy and misleading.

## Why it happened

The backend treated every search as something worth storing. The database insert happened even when `len(results) == 0`.

## Detailed solution

The search result should still be returned to the frontend so the user sees `0 matches found`. However, the app should only save the search to SQLite if there is at least one actual match.

```python
results = search_document(
    file_path=file_path,
    keyword=keyword,
    before_count=before_count,
    after_count=after_count,
    use_ocr=use_ocr
)

if len(results) > 0:
    save_search_to_database(
        keyword=keyword,
        file_name=file_name,
        file_path=file_path,
        results=results
    )

return jsonify({
    "keyword": keyword,
    "count": len(results),
    "results": results
})
```

## Final behavior

```text
Search returns 0 matches
→ result count displays 0
→ nothing is inserted into SQLite history
→ Search Library remains clean
```

---

# 2. Search Library search bar matched file names instead of only keyword folders

## Original behavior

The Search Library search bar was meant to help users find previously searched keywords. However, it also matched file names.

## Why it happened

The frontend filter checked both the keyword and the file names inside the keyword group.

Old conceptual logic:

```javascript
const keywordMatches = keyword.toLowerCase().includes(query);

const fileNameMatches = files.some(file =>
  file.fileName.toLowerCase().includes(query)
);

return keywordMatches || fileNameMatches;
```

## Detailed solution

The Search Library is grouped by searched terms. Therefore, the search bar should only filter by keyword folder name.

```javascript
const filteredGroups = Object.entries(historyByKeyword).filter(
  ([keyword]) => keyword.toLowerCase().includes(query.toLowerCase())
);
```

The file names still appear under each keyword folder, but they are not used as search criteria.

## Final behavior

```text
Search Library search: "apple"
→ shows keyword folder "apple"

Search Library search: "Example"
→ does not show keyword folders just because a file name contains "Example"
```

---

# 3. Old results were hard to revisit after switching files

## Original behavior

The user could search a term in File A, upload File B, then later click File A’s saved result in Search Library. The table sometimes did not reload properly or the app assumed the current open file was still relevant.

## Why it happened

The app depended too much on current frontend state:

```text
current uploaded file
current page
current result list
current preview
```

But Search Library results should be independent from the currently open file.

## Detailed solution

Search results are stored as **history snapshots** in SQLite. Each saved result stores enough data to recreate the result table:

```text
keyword
file_name
file_path
match count
before context
matched text
after context
page number
bounding box / location data
created_at
```

Example saved result:

```json
{
  "keyword": "apple",
  "file_name": "Example Document.pdf",
  "file_path": "uploads/example-document.pdf",
  "results": [
    {
      "before": "the student selected the",
      "match": "apple",
      "after": "from the example list",
      "page": 2,
      "bbox": {
        "x0": 120.5,
        "y0": 240.1,
        "x1": 150.7,
        "y1": 256.8
      }
    }
  ]
}
```

When the user clicks a Search Library item, the app loads the saved snapshot from the backend and renders the table from stored result data.

```python
@app.route("/history/<int:history_id>")
def get_history_item(history_id):
    item = load_history_item_from_db(history_id)

    return jsonify({
        "keyword": item["keyword"],
        "file_name": item["file_name"],
        "results": item["results"]
    })
```

## Final behavior

```text
Search in File A
Upload File B
Click File A from Search Library
→ old table appears again
→ before/match/after context is still visible
→ if File A still exists in uploads/, preview and trace can also work
```

---

# 4. Preview status messages duplicated repeatedly

## Original behavior

Clicking back and forth between Search Library entries repeatedly added the same message to the preview.

## Why it happened

The app appended status elements every time instead of replacing the previous one.

## Detailed solution

Use one fixed status container and replace it:

```javascript
function showOneStatusOnly(message) {
  const status = document.getElementById("previewStatus");
  status.innerHTML = `<div class="status success">${message}</div>`;
}
```

## Final behavior

Repeated clicks update the status message instead of duplicating it.

---

# 5. Context before/after lost punctuation

## Original behavior

The before/after context sometimes removed punctuation.

Expected:

```text
Please note, if you enrolled in the course: Math.
```

Actual:

```text
Please note if you enrolled in the course Math
```

## Why it happened

The same cleaned token was used for both matching and displaying.

For search matching, punctuation is often removed:

```text
"apple," → "apple"
```

But for user display, punctuation should remain:

```text
"apple,"
```

## Detailed solution

Each extracted token stores two forms:

```python
{
    "raw": "apple,",
    "normalized": "apple",
    "page": 1,
    "bbox": {...}
}
```

`normalized` is used for search matching:

```python
if token["normalized"] == normalized_query:
    # match
```

`raw` is used for the result table:

```python
before = " ".join(t["raw"] for t in tokens[before_start:match_start])
after = " ".join(t["raw"] for t in tokens[match_end + 1:after_end])
```

For phrase search:

```python
matched_text = " ".join(t["raw"] for t in matched_tokens)
```

## Final behavior

Context keeps punctuation such as:

```text
, . : ; ? ! @ / ( ) [ ] -
```

while matching still works correctly.

---

# 6. PDF preview became blurry after Zoom or Fit Width

## Original behavior

In the Flask version, the PDF preview could become blurry after using Zoom or Fit Width.

## Why it happened

The backend rendered a PDF page into an image. If the frontend then stretched that image to a larger size, the browser enlarged an old PNG rather than requesting a sharper render.

## Detailed solution

The frontend should request a new rendered page image from Flask every time the zoom changes.

Backend route concept:

```python
@app.route("/pdf-page/<path:filename>/<int:page_number>")
def pdf_page(filename, page_number):
    zoom = float(request.args.get("zoom", 2.0))

    file_path = os.path.join(UPLOAD_FOLDER, filename)
    doc = fitz.open(file_path)
    page = doc[page_number - 1]

    matrix = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=matrix, alpha=False)

    image_bytes = pix.tobytes("png")

    return Response(image_bytes, mimetype="image/png")
```

Frontend concept:

```javascript
async function renderPdfPage() {
  const url = `/pdf-page/${currentFileName}/${currentPage}?zoom=${currentZoom}`;
  pdfImage.src = url;
}
```

Whenever zoom changes:

```javascript
currentZoom += 0.25;
renderPdfPage();
```

For Fit Width:

```javascript
currentZoom = calculateFitWidthZoom();
renderPdfPage();
```

## Final behavior

```text
Zoom In → backend renders a sharper/larger image
Zoom Out → backend renders correct smaller image
Fit Width → backend renders at fitted scale
Repeated zooming → no progressive blur
```

---

# 7. Highlight did not scale with zoom

## Original behavior

The red highlight looked correct at one zoom level, but became misaligned after zooming or fitting width.

## Why it happened

The result stored fixed coordinates from one render size. If the preview was rendered at a different zoom level, those pixel coordinates no longer matched the displayed page.

## Detailed solution

Use PDF source coordinates from PyMuPDF and convert them to display coordinates based on the current rendered page size.

Backend result:

```json
{
  "page": 1,
  "bbox": {
    "x0": 120.5,
    "y0": 220.3,
    "x1": 180.1,
    "y1": 240.9
  },
  "page_width": 612,
  "page_height": 792
}
```

Frontend percentage conversion:

```javascript
const leftPct = bbox.x0 / pageWidth;
const topPct = bbox.y0 / pageHeight;
const widthPct = (bbox.x1 - bbox.x0) / pageWidth;
const heightPct = (bbox.y1 - bbox.y0) / pageHeight;
```

Draw on current image size:

```javascript
const displayWidth = pdfImage.clientWidth;
const displayHeight = pdfImage.clientHeight;

highlight.style.left = `${leftPct * displayWidth}px`;
highlight.style.top = `${topPct * displayHeight}px`;
highlight.style.width = `${widthPct * displayWidth}px`;
highlight.style.height = `${heightPct * displayHeight}px`;
```

## Final behavior

Highlight follows the target text during Zoom In, Zoom Out, Fit Width, and page changes.

---

# 8. Highlight was slightly offset

## Original behavior

Even after scaling, some highlights were slightly above, below, or beside the target word.

## Why it happened

Common causes:

```text
1. PDF text extraction returns approximate word boxes.
2. OCR bounding boxes are imperfect.
3. The preview image has margins or padding.
4. The highlight overlay and PDF image do not share the same coordinate origin.
5. Page rotation or crop box is not fully accounted for.
```

## Detailed solution

The overlay must be positioned inside the same wrapper as the rendered PDF page.

```html
<div class="pdf-page-wrapper">
  <img id="pdfPageImage" />
  <div id="highlightLayer"></div>
</div>
```

```css
.pdf-page-wrapper {
  position: relative;
  display: inline-block;
}

#pdfPageImage {
  display: block;
}

#highlightLayer {
  position: absolute;
  left: 0;
  top: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
```

Highlight boxes are positioned relative to the image:

```javascript
highlight.style.left = `${left}px`;
highlight.style.top = `${top}px`;
highlight.style.width = `${width}px`;
highlight.style.height = `${height}px`;
```

Optional visual padding:

```javascript
const padding = 2;

highlight.style.left = `${left - padding}px`;
highlight.style.top = `${top - padding}px`;
highlight.style.width = `${width + padding * 2}px`;
highlight.style.height = `${height + padding * 2}px`;
```

## Final behavior

The highlight aligns much more closely with the word or phrase.

---

# 11. PDF text context appeared in the wrong reading order

## Original behavior

The before/after context sometimes jumped to text from a header, footer, or another part of the page.

## Why it happened

PDF files do not always store text in human reading order. The internal PDF content stream can be different from the visible layout.

## Detailed solution

After extracting PDF words using PyMuPDF, sort them into visual reading order before searching.

PyMuPDF extraction:

```python
words = page.get_text("words")
```

Each word contains:

```python
(x0, y0, x1, y1, text, block_no, line_no, word_no)
```

Build token objects:

```python
tokens.append({
    "raw": text,
    "normalized": normalize_text(text),
    "page": page_number,
    "x0": x0,
    "y0": y0,
    "x1": x1,
    "y1": y1,
    "center_y": (y0 + y1) / 2,
    "height": y1 - y0
})
```

Sort into visual lines:

```python
def sort_tokens_by_visual_order(tokens):
    tokens = sorted(tokens, key=lambda t: (t["page"], t["center_y"], t["x0"]))

    lines = []

    for token in tokens:
        placed = False

        for line in lines:
            if token["page"] == line["page"] and abs(token["center_y"] - line["center_y"]) <= line["tolerance"]:
                line["tokens"].append(token)
                placed = True
                break

        if not placed:
            lines.append({
                "page": token["page"],
                "center_y": token["center_y"],
                "tolerance": max(token["height"] * 0.75, 3),
                "tokens": [token]
            })

    lines.sort(key=lambda line: (line["page"], line["center_y"]))

    sorted_tokens = []

    for line in lines:
        line["tokens"].sort(key=lambda t: t["x0"])
        sorted_tokens.extend(line["tokens"])

    return sorted_tokens
```

## Final behavior

Before/after context follows the visible reading order more closely.

---

# 12. OCR context was wrong for header or two-column layouts

## Original behavior

In scanned PDFs, OCR sometimes read the right-side header before the left-side header.

Visual example:

```text
LEFT HEADER TEXT                RIGHT HEADER TEXT
```

But OCR order became:

```text
RIGHT HEADER TEXT
LEFT HEADER TEXT
```

## Why it happened

The OCR result used raw y-coordinates. If the right header was detected slightly higher by a few pixels, the sorting algorithm placed it first.

## Detailed solution

Use center-y line grouping with tolerance instead of raw top-y sorting.

For each OCR token:

```python
center_y = (y0 + y1) / 2
height = y1 - y0
```

Group tokens into the same line if their center-y values are close:

```python
line_tolerance = max(median_word_height * 0.7, 3)
```

Within each visual line, sort left to right:

```python
line_tokens.sort(key=lambda token: token["x0"])
```

Then sort lines top to bottom:

```python
lines.sort(key=lambda line: line["center_y"])
```

## Final behavior

Header-style layouts are read more naturally:

```text
left header
right header
next line
```

---

# 13. OCR Vietnamese accuracy changed when preprocessing changed

## Original behavior

One OCR preprocessing setting fixed one word but broke another.

Example:

```text
Setting A:
BỘ → correct
TRUNG HỌC PHỔ THÔNG → incorrect

Setting B:
TRUNG HỌC PHỔ THÔNG → better
BỘ → BQ
```

## Why it happened

Vietnamese OCR is sensitive to small image changes. Hard cleanup can improve text/background contrast but erase accent marks. Softer cleanup preserves marks but may leave noise.

## Detailed solution

Several OCR preprocessing modes were tested:

```text
Preserve accents
Balanced cleanup
Clean noisy scan
```

After testing on the actual target files, `Clean noisy scan` produced the best practical output. The UI mode dropdown was removed to keep the app simple.

Conceptual preprocessing:

```python
from PIL import ImageFilter, ImageOps, ImageEnhance

def preprocess_for_ocr(image):
    image = image.convert("L")
    image = ImageOps.autocontrast(image)

    contrast = ImageEnhance.Contrast(image)
    image = contrast.enhance(1.6)

    sharpness = ImageEnhance.Sharpness(image)
    image = sharpness.enhance(1.4)

    return image
```

Then OCR:

```python
text = pytesseract.image_to_string(
    image,
    lang="vie+eng",
    config="--psm 6"
)
```

## Final behavior

The user does not need to pick OCR modes. OCR uses the tested default automatically.

---

# 14. OCR installation was unclear

## Original behavior

The Flask OCR feature did not work immediately after installing Python packages.

## Why it happened

`pytesseract` is only a Python wrapper. It requires the actual Tesseract executable to be installed on the computer.

## Detailed solution

For macOS:

```bash
brew install tesseract
brew install tesseract-lang
```

Check installation:

```bash
tesseract --version
tesseract --list-langs
```

The app needs Vietnamese and English language data:

```text
vie
eng
```

If Python cannot find Tesseract, set the path in `app.py`:

```python
import pytesseract

pytesseract.pytesseract.tesseract_cmd = "/opt/homebrew/bin/tesseract"
```

or:

```python
pytesseract.pytesseract.tesseract_cmd = "/usr/local/bin/tesseract"
```

depending on:

```bash
which tesseract
```

## Final behavior

After system installation, Flask can run OCR on scanned PDFs.

---

# 15. Phrase search originally supported only one word

## Original behavior

The app could search one word:

```text
exam
```

but not a phrase:

```text
final exam
high school graduation
```

## Why it happened

The old search logic compared the query against one token at a time.

```python
for token in tokens:
    if token["normalized"] == normalized_query:
        results.append(token)
```

This cannot match multiple adjacent tokens.

## Detailed solution

Split the query into normalized query tokens.

```python
query_tokens = normalize_text(keyword).split()
```

Then scan the document tokens using a sliding window.

```python
def find_phrase_matches(tokens, query_tokens):
    results = []
    phrase_len = len(query_tokens)

    for i in range(0, len(tokens) - phrase_len + 1):
        candidate = tokens[i:i + phrase_len]
        candidate_values = [token["normalized"] for token in candidate]

        if candidate_values == query_tokens:
            results.append((i, i + phrase_len - 1))

    return results
```

When a phrase is found:

```python
matched_tokens = tokens[start:end + 1]

result = {
    "before": build_before_context(tokens, start),
    "match": " ".join(t["raw"] for t in matched_tokens),
    "after": build_after_context(tokens, end),
    "page": matched_tokens[0]["page"],
    "bbox": combine_bounding_boxes(matched_tokens)
}
```

Combined bounding box:

```python
def combine_bounding_boxes(tokens):
    return {
        "x0": min(t["x0"] for t in tokens),
        "y0": min(t["y0"] for t in tokens),
        "x1": max(t["x1"] for t in tokens),
        "y1": max(t["y1"] for t in tokens)
    }
```

## Behavior decision

The phrase search is exact adjacent phrase search.

This matches:

```text
final exam
```

only when the tokens appear next to each other in that order.

It does not match:

```text
final important exam
exam final
```

## Final behavior

```text
Search: exam
→ finds one word

Search: final exam
→ finds adjacent phrase

Search: high school graduation
→ finds adjacent phrase
```

---

# 16. Before/after context needed adjustable word counts

## Original behavior

The app always showed a fixed number of words before and after the match, usually 5 words.

## Why it happened

The context window was hard-coded.

```python
window = 5
before = tokens[max(0, start - window):start]
after = tokens[end + 1:end + 1 + window]
```

## Detailed solution

Add frontend inputs:

```html
<input id="beforeCount" type="number" value="5" min="0" />
<input id="afterCount" type="number" value="5" min="0" />
```

Send these values to Flask:

```javascript
const payload = {
  keyword,
  before_count: Number(beforeCountInput.value),
  after_count: Number(afterCountInput.value),
  use_ocr: useOcrCheckbox.checked
};
```

Backend reads them:

```python
before_count = int(data.get("before_count", 5))
after_count = int(data.get("after_count", 5))
```

Build context:

```python
before_tokens = tokens[max(0, start_index - before_count):start_index]
after_tokens = tokens[end_index + 1:end_index + 1 + after_count]
```

## Final behavior

The user can choose different context sizes, such as:

```text
3 words before / 3 words after
5 words before / 5 words after
10 words before / 20 words after
```

---

# 17. DOCX preview cannot trace exact visual coordinates

## Original behavior

For Word files, the app could show the paragraph containing the match, but could not jump to exact page coordinates like PDF.

## Why it happened

DOCX files do not contain stable visual page coordinates. Page layout depends on font, margin, screen size, Word renderer, line wrapping, and export settings.

## Detailed solution

DOCX tracing uses paragraph-level location.

```python
for index, paragraph in enumerate(document.paragraphs):
    text = paragraph.text
```

When a match is found:

```python
result = {
    "paragraph_index": paragraph_index,
    "paragraph_text": paragraph.text,
    "before": before,
    "match": match,
    "after": after
}
```

Frontend click behavior:

```javascript
scrollToParagraph(result.paragraph_index);
highlightMatchInsideParagraph(result.match);
```

## Final behavior

```text
PDF → page + coordinate highlight
DOCX → paragraph preview + text highlight
```

---

# 18. Recommended maintenance rules

## 1. Do not mix matching text with display text

Always store both:

```text
raw text → display
normalized text → search
```

## 2. Keep search and highlight separate

Changing phrase search should not require rewriting PDF preview/highlight code.

Pipeline:

```text
extract tokens
normalize tokens
search tokens
build results
render results
highlight selected result
```

## 3. Re-render PDF on zoom

Do not stretch old PNG images.

```text
new zoom
→ request new page render
→ update preview image
→ redraw highlight
```

## 4. Treat OCR as approximate

OCR output may be wrong. The app should support:

```text
Ignore accents
adjustable context
clear OCR status
re-running OCR/search
```

## 5. Use persistent storage for deployment

SQLite and local uploads are fine for local demo, but production should use:

```text
PostgreSQL
object storage
persistent disk
```