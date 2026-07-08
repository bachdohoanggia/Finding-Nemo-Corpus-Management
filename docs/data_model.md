# data_model.md

# Document Context Search — Flask Data Model

## 1. Overview

The Flask version stores two main categories of data:

1. **Documents**
   - Metadata for uploaded PDF/DOCX files.
   - The actual files are stored in the backend `uploads/` folder.

2. **Searches**
   - Saved keyword search records.
   - Each search belongs to one document.
   - Each search includes a JSON snapshot of the result table so old results can still be reviewed later.

The default local database is SQLite.

```text
document_search.db
```

---

## 2. Entity Relationship Diagram

```text
+------------------+          +------------------+
|    documents     |          |     searches     |
+------------------+          +------------------+
| id (PK)          |<---------| document_id (FK) |
| original_name    |          | id (PK)          |
| storage_path     |          | keyword          |
| file_type        |          | keyword_norm     |
| page_count       |          | document_name    |
| created_at       |          | file_type        |
+------------------+          | match_count      |
                              | results_json     |
                              | created_at       |
                              | updated_at       |
                              +------------------+
```

Relationship:

```text
One document can have many saved searches.
One saved search belongs to one document.
```

---

## 3. Table: `documents`

The `documents` table stores metadata about each uploaded file.

### Schema

```sql
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    original_name TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    file_type TEXT NOT NULL,
    page_count INTEGER,
    created_at TEXT NOT NULL
);
```

### Columns

| Column | Type | Description |
|---|---|---|
| `id` | TEXT | Unique document ID, usually generated with UUID. |
| `original_name` | TEXT | Original file name uploaded by the user. |
| `storage_path` | TEXT | Local backend path where the uploaded file is stored. |
| `file_type` | TEXT | File type, usually `pdf` or `docx`. |
| `page_count` | INTEGER | Number of pages for PDF files. Can be `NULL` for DOCX. |
| `created_at` | TEXT | UTC timestamp when the document was uploaded. |

### Example Row

```json
{
  "id": "11111111-2222-3333-4444-555555555555",
  "original_name": "Example Document.pdf",
  "storage_path": "uploads/11111111-2222-3333-4444-555555555555.pdf",
  "file_type": "pdf",
  "page_count": 3,
  "created_at": "2026-06-30T04:37:00Z"
}
```

---

## 4. Table: `searches`

The `searches` table stores successful keyword search results.

### Schema

```sql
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
```

### Columns

| Column | Type | Description |
|---|---|---|
| `id` | TEXT | Unique search ID, usually generated with UUID. |
| `keyword` | TEXT | Keyword shown to the user. |
| `keyword_norm` | TEXT | Normalized keyword used for grouping and uniqueness. |
| `document_id` | TEXT | Foreign key pointing to the uploaded document. |
| `document_name` | TEXT | File name copied into search history for display. |
| `file_type` | TEXT | File type copied from the document record. |
| `match_count` | INTEGER | Number of matches found. |
| `results_json` | TEXT | JSON string containing all saved result rows. |
| `created_at` | TEXT | UTC timestamp when the search was first saved. |
| `updated_at` | TEXT | UTC timestamp when the saved search was last updated. |

### Uniqueness Rule

```sql
UNIQUE(keyword_norm, document_id)
```

This prevents duplicate saved searches for the same keyword in the same document. If the user searches the same keyword in the same file again, the existing record is updated instead of creating another duplicate.

---

## 5. Keyword Normalization

The app groups saved searches by normalized keyword.

Common normalization steps:

- trim whitespace;
- lowercase text;
- remove surrounding punctuation;
- optionally remove Vietnamese accents;
- convert special Vietnamese characters such as `đ` to `d` when accent-insensitive grouping is used.

Example:

| User Input | Normalized Keyword |
|---|---|
| `Apple` | `apple` |
| `APPLE` | `apple` |
| `táo` | `tao` |
| `táo.` | `tao` |

---

## 6. Search Result Snapshot

The `results_json` column stores a full snapshot of the search result table. This allows old results to be viewed again even before the user reopens the original file.

### PDF Result Example

```json
{
  "match": "apple",
  "before": "The basket contains one red",
  "after": "and two oranges on the table.",
  "page": 1,
  "source": "text",
  "bbox": {
    "x0": 120.5,
    "y0": 340.2,
    "x1": 150.8,
    "y1": 354.6
  },
  "pageWidth": 612,
  "pageHeight": 792,
  "locationLabel": "Page 1"
}
```

### OCR Result Example

```json
{
  "match": "apple",
  "before": "Scanned receipt shows one",
  "after": "listed under fresh produce.",
  "page": 2,
  "source": "ocr",
  "bbox": null,
  "locationLabel": "Page 2 OCR"
}
```

### DOCX Result Example

```json
{
  "match": "apple",
  "before": "The student wrote about an",
  "after": "tree in the school garden.",
  "paragraphIndex": 4,
  "paragraphText": "The student wrote about an apple tree in the school garden.",
  "source": "docx",
  "locationLabel": "Paragraph 5"
}
```

---

## 7. Search Library Data Shape

When the frontend requests history, the backend can return records grouped by keyword.

Example response shape:

```json
[
  {
    "keyword": "apple",
    "keywordNorm": "apple",
    "totalMatches": 5,
    "items": [
      {
        "searchId": "search-001",
        "documentId": "document-001",
        "documentName": "Example Document.pdf",
        "fileType": "pdf",
        "matchCount": 3,
        "results": []
      },
      {
        "searchId": "search-002",
        "documentId": "document-002",
        "documentName": "Example Notes.docx",
        "fileType": "docx",
        "matchCount": 2,
        "results": []
      }
    ]
  }
]
```

---

## 8. Deletion Rules

### Delete One Saved Search

Deletes one row from `searches`.

```sql
DELETE FROM searches WHERE id = ?;
```

### Delete Keyword Group

Deletes all saved searches with the same normalized keyword.

```sql
DELETE FROM searches WHERE keyword_norm = ?;
```

### Clear All History

Deletes all saved search records.

```sql
DELETE FROM searches;
```

Document records and uploaded files may remain unless the app is extended to delete unused uploaded files as well.

---

## 9. Persistence Notes

For local development, SQLite and the local `uploads/` folder are enough.

For production deployment:

- use persistent disk storage if keeping local uploads;
- use PostgreSQL instead of SQLite for multi-user reliability;
- use cloud object storage for uploaded documents if the app needs durable file storage;
- avoid storing sensitive documents longer than necessary.
