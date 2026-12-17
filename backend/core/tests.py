import io
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import override_settings
from pypdf import PdfReader
from rest_framework.test import APITestCase

from . import ai
from .models import AIUsage, CVDocument, CVTemplate, Profile, Subscription

PASSWORD = "Tr1cky-horse-staple"


def pdf_text(response):
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(response.content)).pages)


class Base(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters live in the cache
        CVTemplate.objects.create(name="Modern", slug="modern")

    def make_user(self, name="amy", email=None):
        user = User.objects.create_user(name, email or f"{name}@example.com", PASSWORD)
        return user

    def login(self, user):
        token = self.client.post("/api/auth/token/", {"username": user.username, "password": PASSWORD}, format="json")
        self.assertEqual(token.status_code, 200, token.content)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + token.data["access"])

    def full_profile(self, **extra):
        data = {
            "full_name": "Amy Nakato", "phone": "+256700000000", "location": "Kampala, Uganda",
            "professional_summary": "Graduate in statistics.",
            "education": [{"degree": "BSc Statistics", "institution": "Makerere University",
                           "start_date": "2020", "end_date": "2023", "details": "First Class Honours"}],
            "experience": [{"role": "Data Intern", "company": "Acme Ltd", "start_date": "2023",
                            "end_date": "2024", "description": "Cleaned survey data."}],
            "skills": ["Python", "Microsoft Excel"], "certifications": ["Google Data Analytics"],
            "languages": ["English", "Luganda"],
            "references": [{"name": "Dr Okello", "position": "Dean", "contact": "okello@example.com"}],
        }
        data.update(extra)
        r = self.client.patch("/api/profile/", data, format="json")
        self.assertEqual(r.status_code, 200, r.content)

    def make_cv(self):
        r = self.client.post("/api/ai/generate-cv/", {"target_role": "Analyst", "target_company": "Acme"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.data["id"]

    def go_premium(self, user):
        Subscription.objects.filter(user=user).update(status="active", plan="premium")


class AuthTests(Base):
    def test_register_creates_profile_and_subscription(self):
        r = self.client.post("/api/auth/register/", {"username": "sam", "email": "Sam@Example.com",
                                                     "password": PASSWORD, "full_name": "Sam Okot"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertNotIn("password", r.data)
        user = User.objects.get(username="sam")
        self.assertEqual(user.email, "sam@example.com")
        self.assertEqual(user.profile.full_name, "Sam Okot")
        self.assertEqual(user.subscription.status, "free")

    def test_weak_and_numeric_passwords_rejected(self):
        for pw in ("12345678", "password", "short"):
            r = self.client.post("/api/auth/register/", {"username": "sam", "email": "s@example.com", "password": pw},
                                 format="json")
            self.assertEqual(r.status_code, 400, pw)
            self.assertIn("password", r.data)

    def test_duplicate_email_and_username_rejected_case_insensitively(self):
        self.make_user("amy", "amy@example.com")
        r = self.client.post("/api/auth/register/", {"username": "AMY", "email": "new@example.com",
                                                     "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/auth/register/", {"username": "other", "email": "AMY@example.com",
                                                     "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_createsuperuser_style_user_gets_records(self):
        admin = User.objects.create_superuser("boss", "boss@example.com", PASSWORD)
        self.assertTrue(hasattr(admin, "profile") and hasattr(admin, "subscription"))

    def test_registration_is_throttled_per_scope_not_globally(self):
        with patch("rest_framework.throttling.ScopedRateThrottle.THROTTLE_RATES",
                   {"register": "2/hour", "login": "100/hour", "ai": "100/hour", "user": "1000/day"}):
            codes = [self.client.post("/api/auth/register/", {"username": f"u{i}", "email": f"u{i}@e.com",
                                                              "password": PASSWORD}, format="json").status_code
                     for i in range(3)]
        self.assertEqual(codes, [201, 201, 429])

    def test_account_delete_requires_password_and_removes_data(self):
        user = self.make_user()
        self.login(user)
        self.full_profile()
        self.make_cv()
        self.assertEqual(self.client.delete("/api/account/", {"password": "wrong"}, format="json").status_code, 400)
        self.assertEqual(self.client.delete("/api/account/", {"password": PASSWORD}, format="json").status_code, 204)
        self.assertFalse(User.objects.filter(pk=user.pk).exists())
        self.assertEqual(CVDocument.objects.count(), 0)

    def test_health(self):
        self.assertEqual(self.client.get("/api/health/").data, {"status": "ok"})


class ProfileValidationTests(Base):
    def setUp(self):
        super().setUp()
        self.login(self.make_user())

    def test_roundtrip_keeps_reference_and_details_fields(self):
        self.full_profile()
        data = self.client.get("/api/profile/").data
        self.assertEqual(data["references"][0]["contact"], "okello@example.com")
        self.assertEqual(data["education"][0]["details"], "First Class Honours")

    def test_blank_rows_and_unknown_keys_are_dropped(self):
        r = self.client.patch("/api/profile/", {"education": [{"degree": "", "institution": ""},
                                                              {"degree": "BA", "evil": "x"}]}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["education"], [{"degree": "BA"}])

    def test_wrong_shapes_rejected(self):
        for payload in ({"skills": "python"}, {"experience": ["x"]}, {"education": {"a": 1}},
                        {"skills": [["nested"]]}, {"experience": [{"role": {"a": 1}}]}):
            self.assertEqual(self.client.patch("/api/profile/", payload, format="json").status_code, 400, payload)


class ContentValidationTests(Base):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()
        self.login(self.user)
        self.full_profile()

    def test_garbage_cv_content_rejected_so_export_cannot_crash(self):
        cv = self.make_cv()
        self.assertEqual(self.client.patch(f"/api/cvs/{cv}/", {"content": ["x"]}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(f"/api/cvs/{cv}/", {"content": {"skills": 5}}, format="json").status_code, 400)
        self.assertEqual(self.client.get(f"/api/cvs/{cv}/export/").status_code, 200)

    def test_user_can_edit_cv_content(self):
        cv = self.make_cv()
        r = self.client.patch(f"/api/cvs/{cv}/", {"content": {"professional_summary": "Edited."}}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Edited.", pdf_text(self.client.get(f"/api/cvs/{cv}/export/")))

    def test_long_job_description_rejected_on_manual_create(self):
        r = self.client.post("/api/cvs/", {"title": "x", "job_description": "a" * 12001}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_letter_cannot_link_another_users_cv(self):
        cv = self.make_cv()
        self.client.credentials()
        self.login(self.make_user("bob"))
        r = self.client.post("/api/letters/", {"title": "L", "cv": cv, "content": {}}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/ai/generate-letter/", {"target_role": "X", "cv_id": cv}, format="json")
        self.assertEqual(r.status_code, 400)


class IsolationTests(Base):
    def test_users_cannot_see_or_export_each_others_documents(self):
        amy = self.make_user("amy")
        self.login(amy)
        self.full_profile()
        cv = self.make_cv()
        self.client.credentials()
        self.login(self.make_user("bob"))
        self.assertEqual(self.client.get(f"/api/cvs/{cv}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/cvs/{cv}/export/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/cvs/{cv}/").status_code, 404)
        self.assertEqual(self.client.get("/api/cvs/").data, [])

    def test_endpoints_require_login(self):
        for url in ("/api/profile/", "/api/cvs/", "/api/dashboard/", "/api/subscription/"):
            self.assertEqual(self.client.get(url).status_code, 401, url)


class ExportTests(Base):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()
        self.login(self.user)
        self.full_profile()
        self.cv = self.make_cv()

    def test_pdf_export_works_with_format_query_and_contains_everything(self):
        r = self.client.get(f"/api/cvs/{self.cv}/export/?format=pdf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        text = pdf_text(r)
        for expected in ("Amy Nakato", "amy@example.com", "BSc Statistics", "Makerere University",
                         "First Class Honours", "Data Intern", "Acme Ltd", "Cleaned survey data",
                         "Dr Okello", "Dean", "okello@example.com", "Google Data Analytics", "Luganda"):
            self.assertIn(expected, text)

    def test_free_pdf_is_watermarked_and_premium_is_clean(self):
        self.assertIn("CAREERFORGE AI", pdf_text(self.client.get(f"/api/cvs/{self.cv}/export/?format=pdf")))
        self.go_premium(self.user)
        self.assertNotIn("CAREERFORGE AI", pdf_text(self.client.get(f"/api/cvs/{self.cv}/export/?format=pdf")))

    def test_docx_is_premium_only_and_complete(self):
        self.assertEqual(self.client.get(f"/api/cvs/{self.cv}/export/?format=docx").status_code, 403)
        self.go_premium(self.user)
        r = self.client.get(f"/api/cvs/{self.cv}/export/?format=docx")
        self.assertEqual(r.status_code, 200)
        from docx import Document
        doc = Document(io.BytesIO(r.content))
        text = "\n".join(p.text for p in doc.paragraphs)
        for expected in ("2023 – 2024", "Dr Okello", "First Class Honours", "Acme Ltd"):
            self.assertIn(expected, text)

    def test_bad_format_and_special_characters(self):
        self.assertEqual(self.client.get(f"/api/cvs/{self.cv}/export/?format=exe").status_code, 400)
        self.client.patch("/api/profile/", {"full_name": "Amy <b>&</b> Co", "skills": ["C++ & <script>"]}, format="json")
        self.assertEqual(self.client.get(f"/api/cvs/{self.cv}/export/").status_code, 200)

    def test_letter_export(self):
        r = self.client.post("/api/ai/generate-letter/", {"target_role": "Analyst", "company": "Acme",
                                                          "cv_id": self.cv}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        out = self.client.get(f"/api/letters/{r.data['id']}/export/?format=pdf")
        self.assertEqual(out.status_code, 200)
        self.assertIn("Dear Hiring Manager", pdf_text(out))


class SubscriptionTests(Base):
    def setUp(self):
        super().setUp()
        self.login(self.make_user())

    def test_dev_activate_is_hidden_when_debug_is_off(self):
        self.assertEqual(self.client.post("/api/subscription/dev-activate/").status_code, 404)
        self.assertFalse(self.client.get("/api/subscription/").data["is_active"])

    @override_settings(DEBUG=True)
    def test_dev_activate_works_only_in_debug(self):
        r = self.client.post("/api/subscription/dev-activate/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["is_active"])


class GenerationTests(Base):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()
        self.login(self.user)
        self.full_profile()

    def test_demo_mode_is_labelled_and_not_counted(self):
        r = self.client.post("/api/ai/generate-cv/", {"target_role": "Analyst"}, format="json")
        self.assertIn("Demo draft", r.data["content"]["ai_notice"])
        self.assertEqual(AIUsage.objects.count(), 0)

    def test_validation(self):
        self.assertEqual(self.client.post("/api/ai/generate-cv/", {}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/ai/generate-cv/", {"target_role": ["x"]}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/ai/generate-cv/", {"target_role": "x" * 151}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/ai/generate-cv/", {"target_role": "A", "job_description": "j" * 12001},
                                          format="json").status_code, 400)

    @override_settings(AI_MONTHLY_LIMIT_FREE=2, AI_API_KEY="k")
    def test_monthly_quota_enforced_and_premium_gets_more(self):
        fake = {"professional_summary": "S", "skills": [], "experience": [], "education": [], "certifications": [],
                "projects": [], "languages": []}
        with patch("core.ai._call_model", return_value=fake):
            codes = [self.client.post("/api/ai/generate-cv/", {"target_role": "Analyst"}, format="json").status_code
                     for _ in range(3)]
            self.assertEqual(codes, [201, 201, 429])
            self.assertEqual(self.client.get("/api/dashboard/").data["ai_usage"],
                             {"used": 2, "limit": 2, "remaining": 0})
            self.go_premium(self.user)
            self.assertEqual(self.client.post("/api/ai/generate-cv/", {"target_role": "Analyst"}, format="json").status_code, 201)

    @override_settings(AI_API_KEY="k")
    def test_provider_failure_returns_502_and_is_not_counted(self):
        with patch("core.ai.OpenAI", side_effect=RuntimeError("boom")):
            r = self.client.post("/api/ai/generate-cv/", {"target_role": "Analyst"}, format="json")
        self.assertEqual(r.status_code, 502)
        self.assertEqual(AIUsage.objects.count(), 0)
        self.assertEqual(CVDocument.objects.count(), 0)

    @override_settings(AI_API_KEY="k")
    def test_model_request_excludes_private_referee_and_contact_details(self):
        sent = {}

        def fake(system, payload, name, schema):
            sent.update(payload)
            return {}
        with patch("core.ai._call_model", side_effect=fake):
            self.client.post("/api/ai/generate-cv/", {"target_role": "Analyst"}, format="json")
        blob = str(sent)
        for secret in ("okello@example.com", "Dr Okello", "+256700000000"):
            self.assertNotIn(secret, blob)


class AIOutputSafetyTests(Base):
    """The model's output is never trusted."""

    def setUp(self):
        super().setUp()
        user = self.make_user()
        self.login(user)
        self.full_profile()
        self.profile = Profile.objects.get(user=user)  # fetched after the PATCH, not cached before it

    def test_invented_facts_are_removed_and_real_facts_locked(self):
        result = {
            "professional_summary": "Great.",
            "skills": ["Python", "Quantum Physics"],
            "experience": [
                {"role": "Data Intern", "company": "ACME LTD", "location": "", "start_date": "1999", "end_date": "2030",
                 "description": "Cleaned data.", "bullets": ["Did things"]},
                {"role": "CEO", "company": "Google", "location": "", "start_date": "2020", "end_date": "2024",
                 "description": "Invented.", "bullets": []},
            ],
            "education": [{"degree": "PhD", "institution": "Oxford", "location": "", "start_date": "", "end_date": "", "details": ""}],
            "certifications": ["Google Data Analytics", "CISSP"],
            "projects": [], "languages": ["English", "French"],
        }
        cv = ai.clean_ai_cv(result, self.profile, "Analyst", "Acme")
        self.assertEqual(cv["skills"], ["Python"])
        self.assertEqual([e["company"] for e in cv["experience"]], ["Acme Ltd"])
        self.assertEqual(cv["experience"][0]["start_date"], "2023")  # dates restored from the profile
        self.assertEqual(cv["experience"][0]["end_date"], "2024")
        self.assertEqual(cv["experience"][0]["description"], "Cleaned data.")  # rewording kept
        self.assertEqual(cv["education"][0]["institution"], "Makerere University")  # fell back to the real entry
        self.assertEqual(cv["certifications"], ["Google Data Analytics"])
        self.assertEqual(cv["languages"], ["English"])
        self.assertEqual(cv["references"][0]["name"], "Dr Okello")  # re-attached locally

    def test_letter_signature_is_always_the_real_name(self):
        letter = ai.clean_ai_letter({"signature": "Elon", "paragraphs": ["A", "", "B"]}, self.profile, "Analyst", "Acme")
        self.assertEqual(letter["signature"], "Amy Nakato")
        self.assertEqual(letter["paragraphs"], ["A", "B"])


class SchemaTests(Base):
    def test_schemas_satisfy_openai_strict_mode(self):
        def check(node):
            if node.get("type") == "object":
                self.assertIs(node["additionalProperties"], False)
                self.assertEqual(sorted(node["required"]), sorted(node["properties"]))
                for child in node["properties"].values():
                    check(child)
            elif node.get("type") == "array":
                check(node["items"])
        check(ai.CV_SCHEMA)
        check(ai.LETTER_SCHEMA)