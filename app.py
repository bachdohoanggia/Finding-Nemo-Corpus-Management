import io
import json
import os
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from shutil import which

import fitz  # PyMuPDF
from docx import Document
from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.utils import secure_filename

try:
    import pytesseract
    from PIL import Image, ImageOps, ImageFilter, ImageEnhance
except Exception:  # OCR remains optional.
    pytesseract = None
    Image = None
    ImageOps = None
    ImageFilter = None
    ImageEnhance = None

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
DB_PATH = BASE_DIR / "document_search.db"
ALLOWED_EXTENSIONS = {"pdf", "docx"}

UPLOAD_DIR.mkdir(exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB


def now_iso():
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                original_name TEXT NOT NULL,
                storage_path TEXT NOT NULL,
                file_type TEXT NOT NULL,
                page_count INTEGER,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS searches (
                id TEXT PRIMARY KEY,
                keyword TEXT NOT NULL,
                keyword_norm TEXT NOT NULL,
                document_id TEXT NOT NULL,
                document_name TEXT NOT NULL,
                file_type TEXT NOT NULL,
                match_count INTEGER NOT NULL,
                results_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(keyword_norm, document_id),
                FOREIGN KEY(document_id) REFERENCES documents(id)
            );
            """
        )


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def normalize_text(value, ignore_accent=False):
    text = str(value or "").lower().strip()
    if ignore_accent:
        import unicodedata

        text = unicodedata.normalize("NFD", text)
        text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
        text = text.replace("đ", "d")
    return text


def strip_punctuation(value):
    return re.sub(r"^[\W_]+|[\W_]+$", "", str(value or ""), flags=re.UNICODE)


def keyword_key(keyword):
    return normalize_text(strip_punctuation(keyword), ignore_accent=True)


def is_word_token_text(text):
    return bool(re.search(r"[\w]", str(text or ""), flags=re.UNICODE))


def tokenize_with_punctuation(text):
    """Return tokens that preserve punctuation for context display.

    Search only checks tokens with isWord=True, but context includes punctuation and symbols
    such as commas, periods, colons, @ signs, parentheses, etc.
    """
    pattern = re.compile(r"[\w]+(?:[.@'’\/-][\w]+)*|[^\s]", flags=re.UNICODE)
    tokens = []
    for match in pattern.finditer(str(text or "")):
        token_text = match.group(0)
        tokens.append({
            "text": token_text,
            "isWord": is_word_token_text(token_text),
            "start": match.start(),
            "end": match.end(),
        })
    return tokens


def smart_join_tokens(tokens):
    output = ""
    for token in tokens:
        text = str(token.get("text", ""))
        if not text:
            continue

        if not output:
            output = text
            continue

        no_space_before = bool(re.match(r"^[.,;:!?%\)\]\}]+$", text))
        no_space_after_previous = bool(re.search(r"[(\[\{]$", output))
        output += text if (no_space_before or no_space_after_previous) else f" {text}"
    return output


def word_matches(word, keyword, exact_word=True, ignore_accent=False):
    clean_word = normalize_text(strip_punctuation(word), ignore_accent)
    clean_keyword = normalize_text(strip_punctuation(keyword), ignore_accent)
    if not clean_keyword:
        return False
    if exact_word:
        return clean_word == clean_keyword
    return clean_keyword in clean_word


def get_keyword_word_tokens(keyword):
    return [token["text"] for token in tokenize_with_punctuation(keyword) if token.get("isWord", True)]


def normalized_search_token(value, ignore_accent=False):
    return normalize_text(strip_punctuation(value), ignore_accent)


def phrase_tokens_match(document_word_tokens, start_word_position, keyword_words, exact_word=True, ignore_accent=False):
    if not keyword_words:
        return False
    if start_word_position + len(keyword_words) > len(document_word_tokens):
        return False

    for offset, keyword_word in enumerate(keyword_words):
        document_word = normalized_search_token(document_word_tokens[start_word_position + offset].get("text", ""), ignore_accent)
        query_word = normalized_search_token(keyword_word, ignore_accent)
        if not query_word:
            return False
        if exact_word:
            if document_word != query_word:
                return False
        elif query_word not in document_word:
            return False
    return True


def union_matched_bbox(tokens_in_match):
    boxes = [token.get("bbox") for token in tokens_in_match if token.get("bbox")]
    boxes = [box for box in boxes if all(key in box for key in ("x0", "y0", "x1", "y1"))]
    if not boxes:
        return None
    return {
        "x0": min(float(box["x0"]) for box in boxes),
        "y0": min(float(box["y0"]) for box in boxes),
        "x1": max(float(box["x1"]) for box in boxes),
        "y1": max(float(box["y1"]) for box in boxes),
    }


def make_context(tokens, index, before_window=5, after_window=5):
    return make_context_range(tokens, index, index, before_window, after_window)


def make_context_range(tokens, match_start_index, match_end_index, before_window=5, after_window=5):
    # Count only word tokens for before/after, but include punctuation/symbol tokens
    # between those words so context keeps signs like commas, periods, colons, @, etc.
    start = match_start_index
    words_seen = 0
    while start > 0 and words_seen < before_window:
        start -= 1
        if tokens[start].get("isWord", True):
            words_seen += 1

    end = match_end_index
    words_seen = 0
    while end < len(tokens) - 1 and words_seen < after_window:
        end += 1
        if tokens[end].get("isWord", True):
            words_seen += 1

    while end < len(tokens) - 1 and not tokens[end + 1].get("isWord", True):
        end += 1

    before = smart_join_tokens(tokens[start:match_start_index])
    after = smart_join_tokens(tokens[match_end_index + 1:end + 1])
    return before, after


def sort_pdf_tokens_for_reading(tokens):
    """Sort PDF/OCR tokens into visual reading order.

    PDF and OCR engines can return text in an order that differs from the way a
    person reads the page. A plain top-to-bottom sort is fragile for headers,
    two-column layouts, and bold text because one side of the same row may be a
    few pixels higher than the other. This groups words into visual lines using
    each word's center-y coordinate, then sorts each line left-to-right.
    """
    def left_of(token):
        box = token.get("bbox") or {}
        return float(box.get("x0", box.get("left", 0)) or 0)

    def top_of(token):
        box = token.get("bbox") or {}
        return float(box.get("y0", box.get("top", 0)) or 0)

    def height_of(token):
        box = token.get("bbox") or {}
        if "height" in box:
            return float(box.get("height") or 0)
        return max(float(box.get("y1", 0) or 0) - float(box.get("y0", 0) or 0), 0)

    def center_y_of(token):
        return top_of(token) + height_of(token) / 2

    pages = {}
    for token in tokens:
        if str(token.get("text", "")).strip():
            pages.setdefault(token.get("page", 1), []).append(token)

    sorted_tokens = []
    for page in sorted(pages):
        page_tokens = pages[page]
        heights = sorted(h for h in (height_of(t) for t in page_tokens) if h > 0)
        median_height = heights[len(heights) // 2] if heights else 10
        tolerance = max(6, median_height * 0.95)

        by_y_then_x = sorted(page_tokens, key=lambda t: (center_y_of(t), left_of(t)))
        lines = []
        for token in by_y_then_x:
            cy = center_y_of(token)
            best_line = None
            best_distance = float("inf")
            for line in lines:
                distance = abs(cy - line["center_y"])
                if distance <= tolerance and distance < best_distance:
                    best_line = line
                    best_distance = distance

            if best_line is None:
                lines.append({"center_y": cy, "tokens": [token]})
            else:
                best_line["tokens"].append(token)
                count = len(best_line["tokens"])
                best_line["center_y"] = (best_line["center_y"] * (count - 1) + cy) / count

        lines.sort(key=lambda line: line["center_y"])
        for line in lines:
            sorted_tokens.extend(sorted(line["tokens"], key=left_of))

    return sorted_tokens

def get_document_or_404(document_id):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()
    if not row:
        return None
    return dict(row)


def get_pdf_page_count(file_path):
    with fitz.open(file_path) as doc:
        return doc.page_count


def get_docx_paragraphs(file_path):
    document = Document(file_path)
    paragraphs = []
    for p in document.paragraphs:
        text = p.text.strip()
        if text:
            paragraphs.append(text)

    # Include readable table cell text too.
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                paragraphs.append(" | ".join(cells))
    return paragraphs


def extract_pdf_text_tokens(file_path):
    tokens = []
    with fitz.open(file_path) as doc:
        for page_index, page in enumerate(doc):
            page_number = page_index + 1
            page_rect = page.rect
            words = page.get_text("words")
            words.sort(key=lambda w: (round(w[1], 1), round(w[0], 1)))
            for w in words:
                x0, y0, x1, y1, text, *_ = w
                if not text.strip():
                    continue
                tokens.append({
                    "text": text,
                    "isWord": is_word_token_text(text),
                    "page": page_number,
                    "source": "text",
                    "bbox": {"x0": x0, "y0": y0, "x1": x1, "y1": y1},
                    "pageWidth": page_rect.width,
                    "pageHeight": page_rect.height,
                })
    return sort_pdf_tokens_for_reading(tokens)


def ocr_available():
    return pytesseract is not None and Image is not None and which("tesseract") is not None


def preprocess_image_for_ocr(image, mode="clean"):
    """Prepare an image for OCR using selectable profiles.

    OCR preprocessing is a tradeoff. Strong thresholding can make English block
    letters cleaner, but it can also erase Vietnamese diacritics and turn BỘ into
    BQ or HỌC into HOC. The app exposes modes so users can pick the profile that
    fits the scanned document instead of one fixed setting breaking another scan.
    """
    if mode == "preserve":
        # Minimal processing: safest for Vietnamese accents/diacritics.
        if ImageFilter is not None:
            try:
                return image.filter(ImageFilter.UnsharpMask(radius=0.8, percent=80, threshold=4))
            except Exception:
                return image
        return image

    if ImageOps is None or ImageFilter is None:
        return image

    image = ImageOps.grayscale(image)
    image = ImageOps.autocontrast(image, cutoff=1)

    if mode == "clean":
        # Useful for noisy photocopies, but can damage accent marks.
        image = image.filter(ImageFilter.SHARPEN)
        return image.point(lambda pixel: 255 if pixel > 165 else 0)

    # Balanced cleanup: light contrast/sharpening without hard binarization.
    if ImageEnhance is not None:
        image = ImageEnhance.Contrast(image).enhance(1.22)
        image = ImageEnhance.Sharpness(image).enhance(1.15)

    image = image.filter(ImageFilter.UnsharpMask(radius=1.0, percent=110, threshold=4))
    return image


def extract_pdf_ocr_tokens(file_path, language="vie+eng", mode="clean"):
    if not ocr_available():
        raise RuntimeError(
            "OCR is not available. Install Tesseract OCR on your computer and run pip install pytesseract pillow."
        )

    tokens = []
    with fitz.open(file_path) as doc:
        for page_index, page in enumerate(doc):
            page_number = page_index + 1
            page_rect = page.rect
            # Higher render scale gives Tesseract more pixels for small text and Vietnamese diacritics.
            zoom = 4.0
            matrix = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            image = Image.open(io.BytesIO(pix.tobytes("png")))
            image = preprocess_image_for_ocr(image, mode=mode)
            data = pytesseract.image_to_data(
                image,
                lang=language,
                output_type=pytesseract.Output.DICT,
                config="--oem 1 --psm 11 -c preserve_interword_spaces=1 -c user_defined_dpi=300",
            )

            count = len(data.get("text", []))
            for i in range(count):
                text = data["text"][i].strip()
                conf_text = data.get("conf", ["-1"])[i]
                try:
                    conf = float(conf_text)
                except Exception:
                    conf = -1

                if not text or conf < 20:
                    continue

                x = data["left"][i] / zoom
                y = data["top"][i] / zoom
                w = data["width"][i] / zoom
                h = data["height"][i] / zoom

                tokens.append({
                    "text": text,
                    "isWord": is_word_token_text(text),
                    "page": page_number,
                    "source": "ocr",
                    "bbox": {"x0": x, "y0": y, "x1": x + w, "y1": y + h},
                    "pageWidth": page_rect.width,
                    "pageHeight": page_rect.height,
                })
    return sort_pdf_tokens_for_reading(tokens)


def search_tokens(tokens, keyword, exact_word=True, ignore_accent=False, before_window=5, after_window=5):
    results = []
    keyword_words = get_keyword_word_tokens(keyword)
    if not keyword_words:
        return results

    word_items = [(index, token) for index, token in enumerate(tokens) if token.get("isWord", True)]
    document_word_tokens = [token for _, token in word_items]

    for word_position, (start_index, first_token) in enumerate(word_items):
        if not phrase_tokens_match(document_word_tokens, word_position, keyword_words, exact_word, ignore_accent):
            continue

        matched_items = word_items[word_position:word_position + len(keyword_words)]
        end_index = matched_items[-1][0]
        matched_tokens = [token for _, token in matched_items]
        same_page = all(token.get("page") == first_token.get("page") for token in matched_tokens)
        before, after = make_context_range(tokens, start_index, end_index, before_window, after_window)
        page = first_token.get("page")
        source = first_token.get("source", "text")
        results.append({
            "match": smart_join_tokens(tokens[start_index:end_index + 1]),
            "before": before,
            "after": after,
            "page": page,
            "source": source,
            "bbox": union_matched_bbox(matched_tokens) if same_page else first_token.get("bbox"),
            "pageWidth": first_token.get("pageWidth"),
            "pageHeight": first_token.get("pageHeight"),
            "locationLabel": f"Page {page}" + (" OCR" if source == "ocr" else ""),
        })
    return results


def search_docx_file(file_path, keyword, exact_word=True, ignore_accent=False, before_window=5, after_window=5):
    paragraphs = get_docx_paragraphs(file_path)
    tokens = []
    for paragraph_index, paragraph in enumerate(paragraphs):
        for token in tokenize_with_punctuation(paragraph):
            tokens.append({
                **token,
                "paragraphIndex": paragraph_index,
                "paragraphText": paragraph,
            })

    results = []
    keyword_words = get_keyword_word_tokens(keyword)
    if not keyword_words:
        return results

    word_items = [(index, token) for index, token in enumerate(tokens) if token.get("isWord", True)]
    document_word_tokens = [token for _, token in word_items]

    for word_position, (start_index, first_token) in enumerate(word_items):
        if not phrase_tokens_match(document_word_tokens, word_position, keyword_words, exact_word, ignore_accent):
            continue

        matched_items = word_items[word_position:word_position + len(keyword_words)]
        end_index = matched_items[-1][0]
        before, after = make_context_range(tokens, start_index, end_index, before_window, after_window)
        paragraph_index = first_token["paragraphIndex"]
        results.append({
            "match": smart_join_tokens(tokens[start_index:end_index + 1]),
            "before": before,
            "after": after,
            "paragraphIndex": paragraph_index,
            "paragraphText": first_token["paragraphText"],
            "locationLabel": f"Paragraph {paragraph_index + 1}",
        })
    return results


def save_search(keyword, document, results):
    # Do not save searches with 0 matches into the Search Library/history.
    if not results:
        return None

    search_id = str(uuid.uuid4())
    key = keyword_key(keyword)
    timestamp = now_iso()
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id, created_at FROM searches WHERE keyword_norm = ? AND document_id = ?",
            (key, document["id"]),
        ).fetchone()
        if existing:
            search_id = existing["id"]
            created_at = existing["created_at"]
        else:
            created_at = timestamp

        conn.execute(
            """
            INSERT INTO searches (
                id, keyword, keyword_norm, document_id, document_name, file_type,
                match_count, results_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(keyword_norm, document_id) DO UPDATE SET
                keyword = excluded.keyword,
                document_name = excluded.document_name,
                file_type = excluded.file_type,
                match_count = excluded.match_count,
                results_json = excluded.results_json,
                updated_at = excluded.updated_at
            """,
            (
                search_id,
                keyword,
                key,
                document["id"],
                document["original_name"],
                document["file_type"],
                len(results),
                json.dumps(results, ensure_ascii=False),
                created_at,
                timestamp,
            ),
        )
    return search_id


def clamp_context_window(value, default=5):
    try:
        number = int(value)
    except Exception:
        return default
    return max(0, min(50, number))


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/upload", methods=["POST"])
def upload_document():
    file = request.files.get("file")
    if not file or file.filename == "":
        return jsonify({"error": "No file uploaded."}), 400
    if not allowed_file(file.filename):
        return jsonify({"error": "Only PDF and DOCX files are supported."}), 400

    original_name = secure_filename(file.filename)
    ext = original_name.rsplit(".", 1)[1].lower()
    document_id = str(uuid.uuid4())
    stored_name = f"{document_id}.{ext}"
    storage_path = UPLOAD_DIR / stored_name
    file.save(storage_path)

    page_count = get_pdf_page_count(storage_path) if ext == "pdf" else None

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO documents (id, original_name, storage_path, file_type, page_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (document_id, original_name, str(storage_path), ext, page_count, now_iso()),
        )

    response = {
        "documentId": document_id,
        "fileName": original_name,
        "fileType": ext,
        "pageCount": page_count,
    }

    if ext == "docx":
        response["paragraphs"] = get_docx_paragraphs(storage_path)

    return jsonify(response)


@app.route("/api/search", methods=["POST"])
def search_document():
    data = request.get_json(force=True)
    document_id = data.get("documentId")
    keyword = (data.get("keyword") or "").strip()
    exact_word = bool(data.get("exactWord", True))
    ignore_accent = bool(data.get("ignoreAccent", False))
    use_ocr = bool(data.get("useOcr", False))
    ocr_language = (data.get("ocrLanguage") or "vie+eng").strip()
    ocr_mode = (data.get("ocrMode") or "clean").strip()
    allowed_ocr_modes = {"preserve", "balanced", "clean"}
    if ocr_mode not in allowed_ocr_modes:
        ocr_mode = "clean"
    allowed_ocr_languages = {"vie+eng", "vie", "eng", "fra", "deu", "spa"}
    if ocr_language not in allowed_ocr_languages:
        ocr_language = "vie+eng"
    before_window = clamp_context_window(data.get("beforeWindow", 5))
    after_window = clamp_context_window(data.get("afterWindow", 5))

    if not document_id:
        return jsonify({"error": "Missing documentId."}), 400
    if not keyword:
        return jsonify({"error": "Keyword is required."}), 400

    document = get_document_or_404(document_id)
    if not document:
        return jsonify({"error": "Document not found."}), 404

    file_path = document["storage_path"]
    if document["file_type"] == "pdf":
        try:
            tokens = extract_pdf_ocr_tokens(file_path, language=ocr_language, mode=ocr_mode) if use_ocr else extract_pdf_text_tokens(file_path)
        except RuntimeError as exc:
            return jsonify({"error": str(exc)}), 400
        results = search_tokens(tokens, keyword, exact_word, ignore_accent, before_window, after_window)
    else:
        results = search_docx_file(file_path, keyword, exact_word, ignore_accent, before_window, after_window)

    search_id = save_search(keyword, document, results)
    return jsonify({
        "searchId": search_id,
        "keyword": keyword,
        "count": len(results),
        "results": results,
    })


@app.route("/api/document/<document_id>/pdf-page-info/<int:page_number>")
def pdf_page_info(document_id, page_number):
    document = get_document_or_404(document_id)
    if not document or document["file_type"] != "pdf":
        return jsonify({"error": "PDF document not found."}), 404

    with fitz.open(document["storage_path"]) as doc:
        if page_number < 1 or page_number > doc.page_count:
            return jsonify({"error": "Page out of range."}), 400
        page = doc[page_number - 1]
        rect = page.rect
        return jsonify({
            "page": page_number,
            "pageCount": doc.page_count,
            "pageWidth": rect.width,
            "pageHeight": rect.height,
        })


@app.route("/api/document/<document_id>/pdf-page/<int:page_number>")
def render_pdf_page(document_id, page_number):
    document = get_document_or_404(document_id)
    if not document or document["file_type"] != "pdf":
        return jsonify({"error": "PDF document not found."}), 404

    zoom = float(request.args.get("zoom", 1.6))
    with fitz.open(document["storage_path"]) as doc:
        if page_number < 1 or page_number > doc.page_count:
            return jsonify({"error": "Page out of range."}), 400
        page = doc[page_number - 1]
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        png_bytes = pix.tobytes("png")
    return send_file(io.BytesIO(png_bytes), mimetype="image/png")


@app.route("/api/document/<document_id>/docx-preview")
def docx_preview(document_id):
    document = get_document_or_404(document_id)
    if not document or document["file_type"] != "docx":
        return jsonify({"error": "DOCX document not found."}), 404
    return jsonify({"paragraphs": get_docx_paragraphs(document["storage_path"])})


@app.route("/api/history")
def history():
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT searches.*, documents.page_count
            FROM searches
            LEFT JOIN documents ON documents.id = searches.document_id
            WHERE searches.match_count > 0
            ORDER BY searches.updated_at DESC
            """
        ).fetchall()

    groups = {}
    for row in rows:
        key = row["keyword_norm"]
        if key not in groups:
            groups[key] = {
                "keyword": row["keyword"],
                "keywordNorm": key,
                "totalMatches": 0,
                "files": [],
            }
        groups[key]["totalMatches"] += row["match_count"]
        groups[key]["files"].append({
            "searchId": row["id"],
            "documentId": row["document_id"],
            "fileName": row["document_name"],
            "fileType": row["file_type"],
            "pageCount": row["page_count"],
            "matchCount": row["match_count"],
            "updatedAt": row["updated_at"],
            "results": json.loads(row["results_json"]),
        })

    return jsonify({"groups": list(groups.values())})


@app.route("/api/history/search/<search_id>", methods=["DELETE"])
def delete_search(search_id):
    with get_db() as conn:
        conn.execute("DELETE FROM searches WHERE id = ?", (search_id,))
    return jsonify({"ok": True})


@app.route("/api/history/keyword/<keyword_norm>", methods=["DELETE"])
def delete_keyword(keyword_norm):
    with get_db() as conn:
        conn.execute("DELETE FROM searches WHERE keyword_norm = ?", (keyword_norm,))
    return jsonify({"ok": True})


@app.route("/api/history", methods=["DELETE"])
def clear_history():
    with get_db() as conn:
        conn.execute("DELETE FROM searches")
    return jsonify({"ok": True})


@app.route("/api/ocr-status")
def get_ocr_status():
    return jsonify({
        "available": ocr_available(),
        "message": "OCR available" if ocr_available() else "Tesseract OCR is not installed or pytesseract/Pillow is missing."
    })


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
