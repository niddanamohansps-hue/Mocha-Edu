"""Pictures in questions.

A picture is uploaded to one question and placed in its text (question, options, parts, answers) as
``[[img:<id>]]``. Uploads are PNG or JPEG only, checked by content and re-saved, which drops hidden data such as a
phone's GPS position. Pictures never change after upload and are served only through the API, to people who may see
the question or open a paper that uses it; the media folder refuses them (see ``config/urls.py``).
"""
import hashlib
import io
import re
from uuid import UUID

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers

from .models import PaperQuestion, Question, QuestionImage

MAX_BYTES = 2 * 1024 * 1024
MAX_SIDE = 4000
MAX_PER_QUESTION = 10
TOKEN = re.compile(r"\[\[img:([0-9a-fA-F-]{36})\]\]")
SIGNATURES = {"png": b"\x89PNG\r\n\x1a\n", "jpg": b"\xff\xd8\xff"}

# Decompression bombs: the side check in store() runs on the header, before any pixels are decoded, so nothing
# larger than MAX_SIDE x MAX_SIDE is ever expanded. Pillow's process-wide limit is left alone: other uploads (profile
# photos, logos, certificates) rely on its default.


def _texts(data):
    """Every piece of text in a question's content that may hold a picture."""
    for key in ("body", "answer", "explanation", "marking_scheme"):
        yield data.get(key) or ""
    for option in data.get("options") or []:
        yield option.get("text") or ""
    for part in data.get("parts") or []:
        for key in ("body", "answer", "marking_scheme"):
            yield part.get(key) or ""
        for option in part.get("options") or []:
            yield option.get("text") or ""


def referenced_ids(data):
    found = set()
    for text in _texts(data):
        for raw in TOKEN.findall(str(text)):
            try:
                found.add(UUID(raw))
            except ValueError:
                raise serializers.ValidationError({"body": "A picture marker in the text is damaged. Remove it and insert the picture again."})
    return found


def check_references(question, data):
    """Every picture marker must point at a picture uploaded to this question; a new question has none yet."""
    ids = referenced_ids(data)
    if not ids:
        return
    if question is None:
        raise serializers.ValidationError({"body": "Save the question first, then add pictures to it."})
    if len(ids) > MAX_PER_QUESTION:
        raise serializers.ValidationError({"body": f"A question can show at most {MAX_PER_QUESTION} pictures."})
    known = set(question.images.values_list("id", flat=True))
    if ids - known:
        raise serializers.ValidationError({"body": "A picture in the text does not belong to this question. Insert it again from this question."})


def store(*, question, upload, user_id):
    """Check, re-save and keep one uploaded picture."""
    if question.images.count() >= MAX_PER_QUESTION * 2:
        raise serializers.ValidationError({"file": "This question already has too many pictures uploaded."})
    if upload.size > MAX_BYTES:
        raise serializers.ValidationError({"file": "The picture is larger than 2 MB. Make it smaller and try again."})
    head = upload.read(8)
    upload.seek(0)
    kind = next((ext for ext, sig in SIGNATURES.items() if head.startswith(sig)), None)
    if kind is None:
        raise serializers.ValidationError({"file": "Only PNG and JPEG pictures can be added."})
    try:
        with Image.open(upload) as probe:
            probe.verify()
        upload.seek(0)
        with Image.open(upload) as picture:
            if (picture.format or "").upper() not in ("PNG", "JPEG"):
                raise serializers.ValidationError({"file": "Only PNG and JPEG pictures can be added."})
            width, height = picture.size
            if width > MAX_SIDE or height > MAX_SIDE:
                raise serializers.ValidationError({"file": f"The picture is larger than {MAX_SIDE} pixels on a side."})
            # Phones store pixels unrotated plus an orientation tag; re-saving drops the tag, so turn the pixels first.
            upright = ImageOps.exif_transpose(picture) or picture
            width, height = upright.size
            out = io.BytesIO()
            if kind == "png":
                clean = upright.convert("RGBA") if upright.mode not in ("RGB", "RGBA", "L", "LA", "P") else upright
                clean.save(out, format="PNG", optimize=True)
            else:
                upright.convert("RGB").save(out, format="JPEG", quality=90)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError):
        raise serializers.ValidationError({"file": "This file is not a readable PNG or JPEG picture."})
    data = out.getvalue()
    image = QuestionImage(
        question=question, extension=kind, content_type="image/png" if kind == "png" else "image/jpeg",
        sha256=hashlib.sha256(data).hexdigest(), width=width, height=height, size_bytes=len(data), uploaded_by_user_id=user_id,
    )
    image.file.save(f"{image.id}.{kind}", ContentFile(data), save=False)
    image.save()
    return image


def may_view(request, image):
    """Whoever may see the question; the exam office for approved questions and questions in papers; a subject
    teacher once a paper using the question is open to them."""
    from . import paper_services
    from .services import visible_questions

    if visible_questions(request).filter(pk=image.question_id).exists():
        return True
    if paper_services.can_prepare(request) or paper_services.can_approve(request):
        return image.question.status == Question.Status.APPROVED or PaperQuestion.objects.filter(question_id=image.question_id).exists()
    papers = paper_services.visible_papers(request).filter(items__question_id=image.question_id).distinct()
    return any(paper_services.may_open_content(request, paper) for paper in papers)
