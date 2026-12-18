"""Parse a single report in memory. Never cache, log or transmit document contents."""

import re
import threading
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO

import numpy as np
import pdfplumber
import pypdfium2 as pdfium
from PIL import Image, ImageOps

from src.flags import make_row
from src.models import ALIASES

MAX_MB = 15
MAX_PAGES = 12
MAX_PIXELS = 24_000_000
# PDFium is process-global and not thread-safe. Serialize page rendering across sessions.
_RENDER_LOCK = threading.Lock()
_OCR_LOCK = threading.Lock()


class UploadError(ValueError):
    """A safe, user-facing message without filenames or extracted text."""


@dataclass
class Draft:
    records: list[dict]
    methods: list[str]
    image_size: tuple[int, int] | None = None


def compact(text):
    return re.sub(r"[^a-z0-9]", "", text.casefold())


NAMES = {compact(term): name for name, terms in ALIASES.items() for term in (name, *terms)}
NAMES.update(
    {
        "cholesterol": "Total cholesterol",
        "cholesterolldl": "LDL cholesterol",
        "cholesterolhdl": "HDL cholesterol",
        "cholesterolvldl": "VLDL cholesterol",
        "cholesterolnonhdl": "Non-HDL cholesterol",
        "totalwbccount": "White blood cells",
        "totalplateletcount": "Platelets",
        "rbcscount": "Red blood cells",
    }
)


def identify(label):
    # Parentheses sometimes distinguish cholesterol fractions or absolute counts.
    key = compact(label)
    if key in NAMES:
        return NAMES[key]
    label = re.sub(r"\([^)]*\)", " ", label)
    label = re.sub(
        r"\b(?:calculated|direct|serum|automated|blood|calc)\s*$", "", label, flags=re.IGNORECASE
    )
    key = compact(label)
    # OCR can double the final letter of a long label beside a table rule.
    # Restrict this repair to known names. Never repair numeric characters.
    if len(key) > 8 and key[-1] == key[-2] and key not in NAMES:
        key = key[:-1]
    return NAMES.get(key)


# Keep numerals verbatim. Ambiguous values are reviewed, never silently corrected.
VALUE = re.compile(r"(?P<name>.*?)(?P<value>[<>≤≥]=?\s*)?(?P<number>[.,]?\d[\d.,]*)\s*(?P<tail>.*)")
NUM = r"\d[\d,.]*"
BOUNDS = re.compile(rf"(?:[<>≤≥]=?\s*{NUM}|{NUM}\s*(?:[-–—−]|\bto\b)\s*{NUM})", re.IGNORECASE)
FLAG = re.compile(r"(?i)(?:^|\s)(?:H|L|High|Low|Normal|HH|LL|\*|↑|↓)(?=\s|$)")
NOTE = re.compile(r"(?i)\bsee\s*note\b[.]?")
UNIT = re.compile(
    r"(?i)(?:%|(?:x\s*)?10(?:\^|\*\*)?\s*\d+\s*/\s*[a-zµμ]+|[a-zµμ]+(?:\s*[./]\s*[a-zµμ0-9]+)*|(?:cells|million|lakh|thou|thousand|k|m)?\s*/\s*(?:u[lL]|µl|μl|cumm|mm3|mm\^3|cu\.?mm))"
)


def parse_line(line, page):
    line = " ".join(line.replace("|", " ").split())
    m = VALUE.fullmatch(line)
    if not m:
        return None
    name = identify(m["name"])
    if not name or m["name"].rstrip().endswith(("-", "−", "+", "~", "±")):
        return None
    value = (m["value"] or "") + m["number"]
    tail = FLAG.sub(" ", m["tail"]).strip(" *↑↓")
    ranges = list(BOUNDS.finditer(tail))
    unit = bounds = ""
    if len(ranges) == 1:
        found = ranges[0]
        remainder = (tail[: found.start()] + " " + tail[found.end() :]).strip(" ()[]")
        if not remainder or UNIT.fullmatch(remainder):
            unit = remainder
            bounds = found[0].replace("—", "-")
    elif not ranges:
        # OCR can join words in the reference cell. Preserve the annotation
        # and extract the adjacent unit independently of the column order.
        if NOTE.search(tail):
            tail = NOTE.sub(" ", tail).strip(" ()[]")
            bounds = "See note"
        unit = tail if UNIT.fullmatch(tail) else ""
    return {"Page": page, "Marker": name, "Value": value.strip(), "Unit": unit, "Range": bounds}


def parse_lines(lines, page):
    return [row for line in lines if (row := parse_line(line, page)) is not None]


@lru_cache(maxsize=1)
def _engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)


def ocr_lines(image):
    # Enlarge small photos before both detection and recognition. RapidOCR's
    # internal detector resize alone leaves the recognizer with tiny crops.
    scale = min(4.0, 1500 / max(image.size)) if max(image.size) < 1100 else 1.0
    if scale > 1:
        size = tuple(round(n * scale) for n in image.size)
        image = ImageOps.autocontrast(image.convert("L")).resize(size, Image.Resampling.LANCZOS)
    # Only model weights persist. Recognition results stay in the request.
    with _OCR_LOCK:
        results, _ = _engine()(np.asarray(image.convert("RGB"))[:, :, ::-1].copy(), use_cls=False)
    boxes = []
    for quad, text, score in results or []:
        y = [p[1] for p in quad]
        height = max(y) - min(y)
        uncertain = scale > 1 and (height / scale < 7 or score < 0.80)
        boxes.append((sum(y) / 4, min(p[0] for p in quad), height, text, uncertain))
    # Align cells by vertical centers before sorting left-to-right within each row.
    lines = []
    for box in sorted(boxes):
        if not lines or box[0] - lines[-1][0][0] > 0.55 * max(box[2], lines[-1][0][2]):
            lines.append([])
        lines[-1].append(box)
    # Reject a suspect line as a whole. Dropping just the value could shift
    # a reference limit into the measurement column.
    return [
        " ".join(b[3] for b in sorted(line, key=lambda x: x[1]))
        for line in lines
        if not any(b[4] for b in line)
    ]


def render_page(raw, page):
    if raw.startswith(b"%PDF-"):
        with _RENDER_LOCK, pdfium.PdfDocument(raw) as doc:
            p = doc[page - 1]
            width, height = p.get_size()
            scale = min(3, 2400 / max(width, height))
            return p.render(scale=scale).to_pil().convert("RGB").copy()
    with Image.open(BytesIO(raw)) as img:
        if img.format not in ("JPEG", "PNG"):
            raise UploadError("Choose a PDF, PNG or JPEG.")
        if img.width * img.height > MAX_PIXELS:
            raise UploadError("Please use an image under 24 megapixels.")
        upright = ImageOps.exif_transpose(img)
        upright.thumbnail((2400, 2400))
        if "A" in upright.getbands():
            bg = Image.new("RGB", upright.size, "white")
            bg.paste(upright, mask=upright.getchannel("A"))
            return bg
        return upright.convert("RGB")


def read_upload(raw, force_ocr=False, progress=None):
    if not raw or len(raw) > MAX_MB * 1024 * 1024:
        raise UploadError(f"Choose a nonempty file up to {MAX_MB} MB.")
    draft = Draft([], [])
    try:
        if raw.startswith(b"%PDF-"):
            with pdfplumber.open(BytesIO(raw)) as doc:
                count = len(doc.pages)
                if not 1 <= count <= MAX_PAGES:
                    raise UploadError(f"Choose a report with 1 to {MAX_PAGES} pages.")
                for i, page in enumerate(doc.pages, 1):
                    if progress:
                        progress(i, count, "Reading")
                    text = "" if force_ocr else page.extract_text(x_tolerance=2, y_tolerance=3)
                    items = parse_lines(text.splitlines(), i)
                    # A scan can also contain a typed letterhead or footer.
                    if force_ocr or not items:
                        if progress:
                            progress(i, count, "Running local OCR on")
                        items = parse_lines(ocr_lines(render_page(raw, i)), i)
                        method = "OCR"
                    else:
                        method = "Digital text"
                    draft.records.extend(items)
                    draft.methods.append(method)
        else:
            if progress:
                progress(1, 1, "Running local OCR on")
            image = render_page(raw, 1)
            draft.image_size = image.size
            draft.records = parse_lines(ocr_lines(image), 1)
            draft.methods.append("OCR")
    except UploadError:
        raise
    except Exception:  # noqa: BLE001 - PDF and OCR backend errors can contain document text.
        raise UploadError(
            "Could not read the file. Try an unlocked PDF or a clear upright PNG or JPEG."
        ) from None
    return draft


def reviewed_rows(records, page_count):
    if not records:
        raise UploadError("Add at least one result before continuing.")
    seen = set()
    rows = []
    for i, record in enumerate(records, 1):
        marker = record.get("Marker")
        if marker not in ALIASES:
            raise UploadError(f"Select a supported marker on row {i}.")
        if marker in seen:
            raise UploadError(
                f"{marker} occurs more than once. Keep one result for the date you want to review."
            )
        seen.add(marker)
        page = record.get("Page") or 1
        if not isinstance(page, (int, float)) or not 1 <= page <= page_count or int(page) != page:
            raise UploadError(f"Check the page number on row {i}.")
        value, unit, bounds = (str(record.get(k) or "").strip() for k in ("Value", "Unit", "Range"))
        if not re.fullmatch(r"(?:[<>≤≥]=?\s*)?[.,]?\d[\d.,]{0,24}", value):
            raise UploadError(
                f"Check the numeric result on row {i}. Delete the row if the value is unreadable."
            )
        if len(unit) > 36 or len(bounds) > 80:
            raise UploadError(f"Check the unit and range on row {i}.")
        rows.append(make_row(int(page), marker, value, unit, bounds))
    return rows
