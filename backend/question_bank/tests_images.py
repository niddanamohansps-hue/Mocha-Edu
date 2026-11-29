"""Pictures in questions: safe uploads, markers that must belong to the question, and who may see a picture.

Creates tenant schemas, so it needs a disposable PostgreSQL database. Files go to a temporary media folder.
"""
import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django_tenants.utils import tenant_context
from PIL import Image
from rest_framework.test import APIClient

from .models import QuestionImage
from .tests import BASE, mcq, written
from .tests_papers import PAPERS, PaperFixture

MEDIA = tempfile.mkdtemp(prefix="qb-images-")


def png(width=40, height=30, color=(10, 120, 200)):
    out = io.BytesIO()
    Image.new("RGB", (width, height), color).save(out, format="PNG")
    return out.getvalue()


def jpeg_with_gps():
    picture = Image.new("RGB", (40, 30), (200, 50, 50))
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (12.0, 58.0, 0.0)}  # GPSInfo: a location
    exif[0x010F] = "PhoneMaker"
    out = io.BytesIO()
    picture.save(out, format="JPEG", exif=exif)
    return out.getvalue()


@override_settings(MEDIA_ROOT=MEDIA)
class ImageFixture(PaperFixture):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def upload(self, user, qid, content, name="picture.png", ctype="image/png", host=None):
        client = APIClient()
        client.force_authenticate(user=user)
        return client.post(f"{BASE}/questions/{qid}/images/", {"file": SimpleUploadedFile(name, content, content_type=ctype)},
                           format="multipart", HTTP_HOST=host or self.DOMAIN_A)

    def view(self, user, image_id, host=None):
        client = APIClient()
        if user is not None:
            client.force_authenticate(user=user)
        return client.get(f"{BASE}/images/{image_id}/", HTTP_HOST=host or self.DOMAIN_A)

    def draft_with_image(self):
        qid = self.create(self.teacher, written(self.maths, body="Find the area of the shape."))
        resp = self.upload(self.teacher, qid, png())
        self.assertEqual(resp.status_code, 201, resp.data)
        return qid, resp.data


class UploadTests(ImageFixture):
    def test_a_png_is_kept_under_the_school_and_marked_for_the_text(self):
        qid, data = self.draft_with_image()
        self.assertEqual((data["width"], data["height"], data["token"]), (40, 30, f"[[img:{data['id']}]]"))
        with tenant_context(self.school):
            image = QuestionImage.objects.get(pk=data["id"])
            self.assertTrue(image.file.name.startswith(f"question_bank/{self.SCHEMA_A}/"))
            self.assertNotIn("picture", image.file.name, "the uploaded file name is never used")

    def test_a_jpeg_loses_its_location_and_camera_data(self):
        qid = self.create(self.teacher, written(self.maths, body="Look at the photo."))
        resp = self.upload(self.teacher, qid, jpeg_with_gps(), name="photo.jpg", ctype="image/jpeg")
        self.assertEqual(resp.status_code, 201, resp.data)
        with tenant_context(self.school):
            image = QuestionImage.objects.get(pk=resp.data["id"])
            with image.file.open("rb") as stored, Image.open(stored) as picture:
                exif = picture.getexif()
                self.assertNotIn(0x8825, exif)
                self.assertNotIn(0x010F, exif)

    def test_a_phone_photo_is_stored_upright(self):
        # 40 wide x 30 high in pixels, tagged "rotate 90" (EXIF Orientation 6) as phones do in portrait.
        picture = Image.new("RGB", (40, 30), (20, 160, 60))
        exif = Image.Exif()
        exif[0x0112] = 6
        out = io.BytesIO()
        picture.save(out, format="JPEG", exif=exif)
        qid = self.create(self.teacher, written(self.maths, body="A portrait photo."))
        resp = self.upload(self.teacher, qid, out.getvalue(), name="photo.jpg", ctype="image/jpeg")
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual((resp.data["width"], resp.data["height"]), (30, 40))
        with tenant_context(self.school):
            image = QuestionImage.objects.get(pk=resp.data["id"])
            with image.file.open("rb") as stored, Image.open(stored) as saved:
                self.assertEqual(saved.size, (30, 40))
                self.assertNotIn(0x0112, saved.getexif())

    def test_the_question_bank_leaves_pillows_global_size_limit_alone(self):
        from . import images  # noqa: F401  (importing it must not change the process-wide setting)

        self.assertGreater(Image.MAX_IMAGE_PIXELS or 0, images.MAX_SIDE * images.MAX_SIDE * 4)

    def test_only_real_png_and_jpeg_within_the_limits(self):
        qid = self.create(self.teacher, written(self.maths, body="Refusals."))
        cases = [
            (b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "x.svg", "image/svg+xml", "Only PNG and JPEG"),
            (b"\x89PNG\r\n\x1a\n" + b"not really a picture" * 10, "fake.png", "image/png", "not a readable"),
            (b"%PDF-1.7 hello", "x.png", "image/png", "Only PNG and JPEG"),
            (png(4001, 2), "wide.png", "image/png", "4000 pixels"),
            (b"\x89PNG\r\n\x1a\n" + b"0" * (2 * 1024 * 1024 + 1), "huge.png", "image/png", "larger than 2 MB"),
        ]
        for content, name, ctype, message in cases:
            resp = self.upload(self.teacher, qid, content, name=name, ctype=ctype)
            self.assertEqual(resp.status_code, 400, name)
            self.assertIn(message, str(resp.data), name)
        with tenant_context(self.school):
            self.assertEqual(QuestionImage.objects.count(), 0)

    def test_only_the_author_adds_pictures_and_only_while_editable(self):
        qid = self.create(self.teacher, written(self.maths, body="Mine."))
        self.assertEqual(self.upload(self.reviewer, qid, png()).status_code, 404, "another teacher's draft is not even visible")
        self._call(self.teacher, "post", f"questions/{qid}/submit/")
        resp = self.upload(self.teacher, qid, png())
        self.assertEqual(resp.status_code, 400)
        self.assertIn("cannot get new pictures", str(resp.data))

    def test_a_picture_never_changes_after_upload(self):
        _, data = self.draft_with_image()
        with tenant_context(self.school):
            image = QuestionImage.objects.get(pk=data["id"])
            image.width = 1
            with self.assertRaises(ValueError):
                image.save()


class MarkerTests(ImageFixture):
    def test_markers_go_in_the_text_options_and_parts(self):
        qid, data = self.draft_with_image()
        token = data["token"]
        resp = self._call(self.teacher, "patch", f"questions/{qid}/", {"body": f"Find the area. {token}", "answer": f"12 cm² {token}"})
        self.assertEqual(resp.status_code, 200, resp.data)
        q2 = self.create(self.teacher, mcq(self.maths, body="Which shape is shown?"))
        img2 = self.upload(self.teacher, q2, png(color=(1, 2, 3))).data["token"]
        options = [{"text": f"This one {img2}", "is_correct": True}, {"text": "A circle", "is_correct": False}]
        self.assertEqual(self._call(self.teacher, "patch", f"questions/{q2}/", {"options": options}).status_code, 200)

    def test_a_new_question_cannot_carry_a_marker_and_markers_stay_with_their_question(self):
        _, data = self.draft_with_image()
        resp = self._call(self.teacher, "post", "questions/", written(self.maths, body=f"Copied {data['token']}"))
        self.assertEqual(resp.status_code, 400)
        self.assertIn("Save the question first", str(resp.data))
        other = self.create(self.teacher, written(self.maths, body="Another question."))
        resp = self._call(self.teacher, "patch", f"questions/{other}/", {"body": f"Borrowed {data['token']}"})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("does not belong to this question", str(resp.data))


class ViewingTests(ImageFixture):
    def test_the_author_sees_it_and_others_do_not(self):
        _, data = self.draft_with_image()
        resp = self.view(self.teacher, data["id"])
        self.assertEqual((resp.status_code, resp["Content-Type"]), (200, "image/png"))
        self.assertEqual(resp["Cache-Control"], "private, max-age=3600")
        self.assertEqual(self.view(self.reviewer, data["id"]).status_code, 404, "a draft is the author's alone")
        self.assertIn(self.view(None, data["id"]).status_code, (401, 403))

    def test_another_school_cannot_reach_it(self):
        _, data = self.draft_with_image()
        self.assertEqual(self.view(self.owner, data["id"], host=self.DOMAIN_B).status_code, 404)

    def test_the_media_folder_refuses_question_pictures(self):
        _, data = self.draft_with_image()
        with tenant_context(self.school):
            path = QuestionImage.objects.get(pk=data["id"]).file.name
        resp = APIClient().get(f"/media/{path}", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 403)

    def test_a_subject_teacher_sees_it_once_the_paper_is_released(self):
        qid = self.create(self.teacher, written(self.maths, body="Measure the angle shown.", marks="10"))
        image = self.upload(self.teacher, qid, png()).data
        self._call(self.teacher, "patch", f"questions/{qid}/", {"body": f"Measure the angle shown. {image['token']}"})
        self._call(self.teacher, "post", f"questions/{qid}/submit/")
        self.assertEqual(self._call(self.reviewer, "post", f"questions/{qid}/review/", {"decision": "approved"}).status_code, 200)
        marker = self._user("marker", self.school, codenames=["view_examinations"], teacher=True)
        self.assign(marker, self.maths, section=self.section_b)
        pid = self.paper(total="10")
        self.assertEqual(self.add(pid, qid).status_code, 200)
        self._call(self.controller, "post", f"{PAPERS}{pid}/submit/")
        self._call(self.principal, "post", f"{PAPERS}{pid}/approve/")
        self.assertEqual(self.view(self.controller, image["id"]).status_code, 200, "the exam office sees it while building")
        self.assertEqual(self.view(marker, image["id"]).status_code, 404, "not before release")
        self._call(self.principal, "post", f"{PAPERS}{pid}/release/")
        self.assertEqual(self.view(marker, image["id"]).status_code, 200)
        printed = self._call(marker, "get", f"{PAPERS}{pid}/printable/").data
        self.assertIn(image["token"], printed["sections"][0]["questions"][0]["body"])
