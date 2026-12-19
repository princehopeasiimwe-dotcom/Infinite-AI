import io
import re
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.models import User
from django.core import mail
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
        for name, slug in (("Modern", "modern"), ("Corporate", "corporate-classic"), ("Graduate", "graduate-starter"),
                           ("Academic", "academic"), ("ATS", "simple-ats")):
            CVTemplate.objects.create(name=name, slug=slug)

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
        self.assertIn("INFINITE AI", pdf_text(self.client.get(f"/api/cvs/{self.cv}/export/?format=pdf")))
        self.go_premium(self.user)
        self.assertNotIn("INFINITE AI", pdf_text(self.client.get(f"/api/cvs/{self.cv}/export/?format=pdf")))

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


def link_params(message):
    """Query parameters of the first link in an email body."""
    url = re.search(r"https?://\S+", message.body).group(0)
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


class EmailVerificationTests(Base):
    def register(self, name="sam", email="sam@example.com"):
        r = self.client.post("/api/auth/register/", {"username": name, "email": email, "password": PASSWORD},
                             format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return User.objects.get(username=name)

    def test_signup_sends_a_link_that_verifies_the_account(self):
        user = self.register()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["sam@example.com"])
        self.assertFalse(Profile.objects.get(user=user).email_verified)
        r = self.client.post("/api/auth/verify-email/", {"token": link_params(mail.outbox[0])["token"]}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(Profile.objects.get(user=user).email_verified)

    def test_garbage_and_stale_tokens_rejected(self):
        user = self.register()
        token = link_params(mail.outbox[0])["token"]
        self.assertEqual(self.client.post("/api/auth/verify-email/", {"token": "junk"}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/auth/verify-email/", {}, format="json").status_code, 400)
        user.email = "changed@example.com"  # a link for the old address must stop working
        user.save()
        self.assertEqual(self.client.post("/api/auth/verify-email/", {"token": token}, format="json").status_code, 400)

    def test_signup_survives_a_mail_server_outage(self):
        with patch("core.emails.send_mail", side_effect=OSError("smtp down")):
            self.register()
        self.assertTrue(User.objects.filter(username="sam").exists())

    def test_user_cannot_verify_themselves_through_the_profile(self):
        user = self.make_user()
        self.login(user)
        self.client.patch("/api/profile/", {"email_verified": True, "terms_accepted_at": "2020-01-01T00:00:00Z"},
                          format="json")
        profile = Profile.objects.get(user=user)
        self.assertFalse(profile.email_verified)
        self.assertIsNone(profile.terms_accepted_at)

    @override_settings(REQUIRE_VERIFIED_EMAIL=True, AI_API_KEY="k")
    def test_unverified_users_cannot_spend_ai_credits(self):
        user = self.make_user()
        self.login(user)
        self.full_profile()
        fake = {"professional_summary": "S", "skills": [], "experience": [], "education": [], "certifications": [],
                "projects": [], "languages": []}
        with patch("core.ai._call_model", return_value=fake):
            r = self.client.post("/api/ai/generate-cv/", {"target_role": "Analyst"}, format="json")
            self.assertEqual((r.status_code, r.data["code"]), (403, "email_not_verified"))
            self.assertEqual(AIUsage.objects.count(), 0)
            Profile.objects.filter(user=user).update(email_verified=True)
            self.assertEqual(self.client.post("/api/ai/generate-cv/", {"target_role": "Analyst"},
                                              format="json").status_code, 201)

    @override_settings(REQUIRE_VERIFIED_EMAIL=True)
    def test_demo_mode_costs_nothing_so_it_is_not_gated(self):
        self.login(self.make_user())
        self.full_profile()
        self.assertEqual(self.client.post("/api/ai/generate-cv/", {"target_role": "Analyst"},
                                          format="json").status_code, 201)

    def test_resend(self):
        user = self.make_user()
        self.login(user)
        self.assertEqual(self.client.post("/api/auth/resend-verification/").status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        Profile.objects.filter(user=user).update(email_verified=True)
        self.client.post("/api/auth/resend-verification/")
        self.assertEqual(len(mail.outbox), 1)  # already verified: nothing sent


class PasswordTests(Base):
    NEW = "An0ther-long-passw0rd"

    def test_reset_flow_end_to_end(self):
        self.make_user("amy", "amy@example.com")
        r = self.client.post("/api/auth/password-reset/", {"email": "AMY@example.com"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        params = link_params(mail.outbox[0])
        weak = self.client.post("/api/auth/password-reset/confirm/", {**params, "password": "12345678"}, format="json")
        self.assertEqual(weak.status_code, 400)
        ok = self.client.post("/api/auth/password-reset/confirm/", {**params, "password": self.NEW}, format="json")
        self.assertEqual(ok.status_code, 200, ok.content)
        self.assertEqual(self.client.post("/api/auth/token/", {"username": "amy", "password": PASSWORD},
                                          format="json").status_code, 401)
        self.assertEqual(self.client.post("/api/auth/token/", {"username": "amy", "password": self.NEW},
                                          format="json").status_code, 200)
        again = self.client.post("/api/auth/password-reset/confirm/", {**params, "password": "Yet-an0ther-pass1"},
                                 format="json")
        self.assertEqual(again.status_code, 400)  # the link works only once

    def test_reset_request_does_not_reveal_whether_an_email_has_an_account(self):
        self.make_user("amy", "amy@example.com")
        known = self.client.post("/api/auth/password-reset/", {"email": "amy@example.com"}, format="json")
        unknown = self.client.post("/api/auth/password-reset/", {"email": "nobody@example.com"}, format="json")
        self.assertEqual((known.status_code, known.data), (unknown.status_code, unknown.data))
        self.assertEqual(len(mail.outbox), 1)

    def test_bad_reset_links_rejected(self):
        for payload in ({"uid": "zz", "token": "x", "password": self.NEW}, {"uid": "", "token": "", "password": self.NEW}):
            self.assertEqual(self.client.post("/api/auth/password-reset/confirm/", payload, format="json").status_code, 400)

    def test_change_password_requires_old_password_and_signs_out_other_sessions(self):
        self.make_user("amy")
        tokens = self.client.post("/api/auth/token/", {"username": "amy", "password": PASSWORD}, format="json").data
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + tokens["access"])
        bad = self.client.post("/api/account/change-password/", {"old_password": "nope", "new_password": self.NEW},
                               format="json")
        self.assertEqual(bad.status_code, 400)
        weak = self.client.post("/api/account/change-password/", {"old_password": PASSWORD, "new_password": "12345678"},
                                format="json")
        self.assertEqual(weak.status_code, 400)
        ok = self.client.post("/api/account/change-password/", {"old_password": PASSWORD, "new_password": self.NEW},
                              format="json")
        self.assertEqual(ok.status_code, 200)
        self.client.credentials()
        refresh = self.client.post("/api/auth/token/refresh/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(refresh.status_code, 401)


class TokenTests(Base):
    def tokens(self):
        self.make_user("amy")
        return self.client.post("/api/auth/token/", {"username": "amy", "password": PASSWORD}, format="json").data

    def test_logout_revokes_the_refresh_token(self):
        t = self.tokens()
        self.assertEqual(self.client.post("/api/auth/token/refresh/", {"refresh": t["refresh"]}, format="json").status_code, 200)
        t = self.client.post("/api/auth/token/", {"username": "amy", "password": PASSWORD}, format="json").data
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh": t["refresh"]}, format="json").status_code, 200)
        self.assertEqual(self.client.post("/api/auth/token/refresh/", {"refresh": t["refresh"]}, format="json").status_code, 401)

    def test_logout_with_junk_is_harmless(self):
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh": "junk"}, format="json").status_code, 200)
        self.assertEqual(self.client.post("/api/auth/logout/", {}, format="json").status_code, 200)

    def test_refresh_tokens_rotate_and_the_old_one_dies(self):
        t = self.tokens()
        first = self.client.post("/api/auth/token/refresh/", {"refresh": t["refresh"]}, format="json")
        self.assertEqual(first.status_code, 200)
        self.assertIn("refresh", first.data)
        self.assertNotEqual(first.data["refresh"], t["refresh"])
        self.assertEqual(self.client.post("/api/auth/token/refresh/", {"refresh": t["refresh"]}, format="json").status_code, 401)


class ConsentAndExportTests(Base):
    @override_settings(REQUIRE_TERMS_ACCEPTANCE=True)
    def test_terms_acceptance_is_enforced_and_timestamped(self):
        body = {"username": "sam", "email": "sam@example.com", "password": PASSWORD}
        self.assertEqual(self.client.post("/api/auth/register/", body, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/auth/register/", {**body, "accept_terms": True}, format="json").status_code, 201)
        self.assertIsNotNone(Profile.objects.get(user__username="sam").terms_accepted_at)

    def test_terms_not_required_by_default_so_the_current_frontend_still_works(self):
        r = self.client.post("/api/auth/register/", {"username": "sam", "email": "sam@example.com", "password": PASSWORD},
                             format="json")
        self.assertEqual(r.status_code, 201)

    def test_user_can_download_all_their_data(self):
        user = self.make_user()
        self.login(user)
        self.full_profile()
        self.make_cv()
        r = self.client.get("/api/account/export/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertEqual(set(r.data), {"account", "profile", "cvs", "letters", "subscription", "ai_usage"})
        self.assertEqual(r.data["profile"]["references"][0]["name"], "Dr Okello")
        self.assertEqual(len(r.data["cvs"]), 1)

    def test_export_contains_only_the_callers_data(self):
        self.login(self.make_user("amy"))
        self.full_profile()
        self.make_cv()
        self.client.credentials()
        self.login(self.make_user("bob"))
        self.assertEqual(self.client.get("/api/account/export/").data["cvs"], [])


class TemplateLayoutTests(Base):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()
        self.login(self.user)
        self.full_profile(projects=[{"title": "Survey Dashboard", "description": "Built a dashboard."}])

    def cv_with(self, slug):
        r = self.client.post("/api/ai/generate-cv/", {"target_role": "Analyst", "template_slug": slug}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.data["id"]

    def text_of(self, slug):
        r = self.client.get(f"/api/cvs/{self.cv_with(slug)}/export/")
        self.assertEqual(r.status_code, 200)
        return r, pdf_text(r)

    def test_every_template_exports_in_pdf_and_docx(self):
        self.go_premium(self.user)
        for slug in ("modern", "corporate-classic", "graduate-starter", "academic", "simple-ats"):
            cv = self.cv_with(slug)
            self.assertEqual(self.client.get(f"/api/cvs/{cv}/export/?format=pdf").status_code, 200, slug)
            self.assertEqual(self.client.get(f"/api/cvs/{cv}/export/?format=docx").status_code, 200, slug)

    def test_templates_really_look_different(self):
        classic, _ = self.text_of("corporate-classic")
        modern, _ = self.text_of("modern")
        self.assertIn(b"Times-Roman", classic.content)
        self.assertNotIn(b"Times-Roman", modern.content)
        self.assertIn(b"Helvetica", modern.content)

    def test_section_order_follows_the_template(self):
        _, graduate = self.text_of("graduate-starter")
        _, modern = self.text_of("modern")
        self.assertLess(graduate.index("EDUCATION"), graduate.index("WORK EXPERIENCE"))
        self.assertLess(modern.index("WORK EXPERIENCE"), modern.index("EDUCATION"))

    def test_academic_template_renames_sections_and_keeps_case(self):
        _, text = self.text_of("academic")
        self.assertIn("Research & Projects", text)
        self.assertIn("Survey Dashboard", text)

    def test_unknown_or_missing_template_falls_back_to_modern(self):
        cv = CVDocument.objects.create(user=self.user, title="x", template=None, content={})
        self.assertEqual(self.client.get(f"/api/cvs/{cv.pk}/export/").status_code, 200)


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def upload(content, name="advert.png"):
    f = io.BytesIO(content)
    f.name = name
    return {"image": f}


class AdvertAndBannerTests(Base):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()
        self.login(self.user)

    def test_requires_login(self):
        self.client.credentials()
        self.assertEqual(self.client.post("/api/ai/read-advert/", upload(PNG), format="multipart").status_code, 401)

    def test_demo_mode_returns_a_placeholder_without_calling_ai(self):
        r = self.client.post("/api/ai/read-advert/", upload(PNG), format="multipart")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn("ai_notice", r.data)

    def test_rejects_missing_wrong_and_oversized_files(self):
        self.assertEqual(self.client.post("/api/ai/read-advert/", {}, format="multipart").status_code, 400)
        r = self.client.post("/api/ai/read-advert/", upload(b"%PDF-1.4 hello", "x.png"), format="multipart")
        self.assertEqual(r.status_code, 400)  # content is checked, not the file name
        with override_settings(MAX_ADVERT_IMAGE_BYTES=10):
            self.assertEqual(self.client.post("/api/ai/read-advert/", upload(PNG), format="multipart").status_code, 400)

    @override_settings(AI_API_KEY="k", AI_VISION_MODEL="vision-model")
    def test_reads_advert_and_does_not_use_a_generation(self):
        fake = type("R", (), {"choices": [type("C", (), {"message": type("M", (), {
            "content": '{"job_title": "Accountant", "company": "Acme", "description": "Prepare accounts."}'})()})()]})()
        with patch("core.ai.OpenAI") as client:
            client.return_value.chat.completions.create.return_value = fake
            r = self.client.post("/api/ai/read-advert/", upload(JPG, "a.jpg"), format="multipart")
            kwargs = client.return_value.chat.completions.create.call_args.kwargs
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.data["job_title"], r.data["company"]), ("Accountant", "Acme"))
        self.assertEqual(kwargs["model"], "vision-model")
        self.assertTrue(kwargs["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(AIUsage.objects.count(), 0)

    @override_settings(AI_API_KEY="k")
    def test_ai_failure_is_a_clean_502(self):
        with patch("core.ai.OpenAI") as client:
            client.return_value.chat.completions.create.side_effect = RuntimeError("boom")
            r = self.client.post("/api/ai/read-advert/", upload(PNG), format="multipart")
        self.assertEqual(r.status_code, 502)

    @override_settings(AI_API_KEY="k", REQUIRE_VERIFIED_EMAIL=True)
    def test_unverified_user_is_told_to_verify_when_required(self):
        r = self.client.post("/api/ai/read-advert/", upload(PNG), format="multipart")
        self.assertEqual((r.status_code, r.data["code"]), (403, "email_not_verified"))

    @override_settings(AI_API_KEY="k", REQUIRE_VERIFIED_EMAIL=False)
    def test_banner_flag_is_off_when_verification_is_not_required(self):
        self.assertFalse(self.client.get("/api/account/").data["verification_required"])

    @override_settings(AI_API_KEY="k", REQUIRE_VERIFIED_EMAIL=True)
    def test_banner_flag_is_on_when_required_with_real_ai(self):
        self.assertTrue(self.client.get("/api/account/").data["verification_required"])

    @override_settings(AI_API_KEY="", REQUIRE_VERIFIED_EMAIL=True)
    def test_banner_flag_is_off_in_demo_mode(self):
        self.assertFalse(self.client.get("/api/account/").data["verification_required"])


class LetterDateTests(Base):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()
        self.login(self.user)
        self.full_profile()

    def make_letter(self):
        r = self.client.post("/api/ai/generate-letter/", {"target_role": "Analyst", "company": "Acme"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.data

    def test_letter_is_stamped_with_todays_date_by_the_server(self):
        from django.utils import timezone
        today = timezone.localdate()
        letter = self.make_letter()
        self.assertEqual(letter["content"]["date"], f"{today.day} {today:%B %Y}")

    def test_date_and_address_survive_editing_and_reach_the_pdf(self):
        letter = self.make_letter()
        content = dict(letter["content"], date="2 January 2027", recipient_address="P.O. Box 7, Kampala")
        r = self.client.patch(f"/api/letters/{letter['id']}/", {"content": content}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["content"]["date"], "2 January 2027")
        self.assertEqual(r.data["content"]["recipient_address"], "P.O. Box 7, Kampala")
        text = pdf_text(self.client.get(f"/api/letters/{letter['id']}/export/?format=pdf"))
        self.assertIn("2 January 2027", text)
        self.assertIn("P.O. Box 7, Kampala", text)

    @override_settings(AI_API_KEY="k")
    def test_ai_date_is_ignored_and_address_comes_only_from_the_ai_output(self):
        fake = {"recipient": "Acme Ltd", "recipient_address": "Plot 1, Kampala Road", "subject": "S",
                "greeting": "Dear Hiring Manager,", "paragraphs": ["P"], "closing": "Yours faithfully,",
                "date": "1 January 1999"}
        with patch("core.ai._call_model", return_value=fake):
            r = self.client.post("/api/ai/generate-letter/", {"target_role": "Analyst", "company": "Acme"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertNotEqual(r.data["content"]["date"], "1 January 1999")
        self.assertEqual(r.data["content"]["recipient_address"], "Plot 1, Kampala Road")


# --- Job feeds ----------------------------------------------------------------------------------
from datetime import timedelta  # noqa: E402

from django.utils import timezone  # noqa: E402

from .jobs import refresh_jobs  # noqa: E402
from .matching import profile_terms, score_job  # noqa: E402
from .models import Job  # noqa: E402

RELIEFWEB_REPLY = {"data": [
    {"id": "4501", "fields": {
        "title": "Data Analyst - Kampala", "url": "https://reliefweb.int/job/4501/data-analyst",
        "body": "We need a data analyst with Python and Microsoft Excel skills.",
        "date": {"created": "2026-12-10T08:00:00+00:00", "closing": "2099-01-31T00:00:00+00:00"},
        "source": [{"name": "Acme Relief"}], "city": [{"name": "Kampala"}], "country": [{"name": "Uganda"}]}},
    {"id": "4502", "fields": {"title": "No url here"}},  # unusable: skipped
]}
JOOBLE_REPLY = {"totalCount": 2, "jobs": [
    {"title": "Registered Nurse", "location": "Kampala", "snippet": "Nursing role in a busy hospital.",
     "salary": "", "source": "x.com", "type": "Full-time", "link": "https://jooble.org/desc/111",
     "company": "Mulago Clinic", "updated": "2026-12-12T00:00:00.0000000", "id": 111},
    {"title": "", "link": "https://jooble.org/desc/112"},  # unusable: skipped
]}


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def fake_post(url, **kwargs):
    return FakeResponse(RELIEFWEB_REPLY if "reliefweb" in url else JOOBLE_REPLY)


@override_settings(RELIEFWEB_APPNAME="infinite-ai-test", JOOBLE_API_KEY="secret-key", JOOBLE_KEYWORDS=["nurse"])
class JobFeedTests(Base):
    def test_refresh_stores_normalised_jobs_and_skips_unusable_ones(self):
        with patch("core.job_sources.httpx.post", side_effect=fake_post):
            summary = refresh_jobs()
        self.assertEqual(summary["reliefweb"]["fetched"], 1)
        self.assertEqual(summary["jooble"]["fetched"], 1)
        rw = Job.objects.get(source="reliefweb")
        self.assertEqual((rw.title, rw.company, rw.location), ("Data Analyst - Kampala", "Acme Relief", "Kampala, Uganda"))
        self.assertIsNotNone(rw.posted_at)
        self.assertEqual(Job.objects.get(source="jooble").external_id, "111")

    def test_refresh_twice_does_not_duplicate(self):
        with patch("core.job_sources.httpx.post", side_effect=fake_post):
            refresh_jobs()
            summary = refresh_jobs()
        self.assertEqual(Job.objects.count(), 2)
        self.assertEqual(summary["reliefweb"]["new"], 0)

    def test_one_feed_failing_does_not_stop_the_other(self):
        def flaky(url, **kwargs):
            if "reliefweb" in url:
                raise RuntimeError("down")
            return fake_post(url)
        with patch("core.job_sources.httpx.post", side_effect=flaky):
            summary = refresh_jobs()
        self.assertTrue(summary["reliefweb"]["error"])
        self.assertEqual(summary["jooble"]["fetched"], 1)
        self.assertEqual(Job.objects.count(), 1)

    def test_api_key_never_appears_in_error_messages(self):
        with patch("core.job_sources.httpx.post", side_effect=RuntimeError("https://jooble.org/api/secret-key")):
            summary = refresh_jobs("jooble")
        self.assertNotIn("secret-key", str(summary))

    @override_settings(RELIEFWEB_APPNAME="", JOOBLE_API_KEY="")
    def test_without_keys_nothing_happens_and_nothing_crashes(self):
        summary = refresh_jobs()
        self.assertEqual((summary["reliefweb"]["fetched"], summary["jooble"]["fetched"]), (0, 0))
        self.assertIn("not set", summary["reliefweb"]["error"])

    def test_expired_jobs_are_retired(self):
        Job.objects.create(source="x", external_id="1", title="Old", url="https://e.com/1",
                           closing_at=timezone.now() - timedelta(days=1))
        Job.objects.create(source="x", external_id="2", title="Open", url="https://e.com/2",
                           closing_at=timezone.now() + timedelta(days=5))
        with patch("core.job_sources.httpx.post", side_effect=fake_post):
            refresh_jobs("jooble")
        self.assertEqual(sorted(Job.objects.filter(is_active=True).values_list("title", flat=True)), ["Open", "Registered Nurse"])
        self.assertFalse(Job.objects.get(title="Old").is_active)

    def test_jooble_query_count_is_capped(self):
        with override_settings(JOOBLE_KEYWORDS=["a", "b", "c", "d"], JOOBLE_MAX_QUERIES=2), \
                patch("core.job_sources.httpx.post", side_effect=fake_post) as post:
            refresh_jobs("jooble")
        self.assertEqual(post.call_count, 2)


class JobMatchingTests(Base):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()
        self.login(self.user)
        self.client.patch("/api/profile/", {"full_name": "Amy", "headline": "Data Analyst", "location": "Kampala, Uganda",
                                            "skills": ["Python", "Microsoft Excel", "Java"],
                                            "experience": [{"role": "Data Intern", "company": "Acme"}]}, format="json")
        self.analyst = Job.objects.create(source="s", external_id="1", title="Data Analyst", location="Kampala, Uganda",
                                          description="Python and Microsoft Excel required.", url="https://e.com/1")
        self.nurse = Job.objects.create(source="s", external_id="2", title="Registered Nurse", location="Gulu",
                                        description="Ward duties.", url="https://e.com/2")
        self.js = Job.objects.create(source="s", external_id="3", title="Web developer", location="Gulu",
                                     description="JavaScript and React.", url="https://e.com/3")

    def terms(self):
        from .models import Profile
        return profile_terms(Profile.objects.get(user=self.user))

    def test_relevant_job_scores_high_and_irrelevant_low(self):
        good, matched = score_job(self.terms(), self.analyst)
        bad, _ = score_job(self.terms(), self.nurse)
        self.assertGreaterEqual(good, 80)
        self.assertEqual(bad, 0)
        self.assertEqual(set(matched), {"Python", "Microsoft Excel"})

    def test_java_does_not_match_javascript(self):
        _, matched = score_job(self.terms(), self.js)
        self.assertNotIn("Java", matched)

    def test_list_endpoint_ranks_and_hides_weak_matches(self):
        r = self.client.get("/api/jobs/")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.data["profile_ready"])
        self.assertEqual([j["title"] for j in r.data["results"]], ["Data Analyst"])
        self.assertIn("excerpt", r.data["results"][0])
        self.assertNotIn("description", r.data["results"][0])

    def test_empty_profile_is_told_to_fill_it_in(self):
        self.client.credentials()
        other = self.make_user("bob")
        self.login(other)
        r = self.client.get("/api/jobs/")
        self.assertEqual((r.status_code, r.data["profile_ready"], r.data["results"]), (200, False, []))

    def test_detail_returns_full_text_and_hides_inactive(self):
        self.assertIn("Python", self.client.get(f"/api/jobs/{self.analyst.id}/").data["description"])
        Job.objects.filter(pk=self.analyst.id).update(is_active=False)
        self.assertEqual(self.client.get(f"/api/jobs/{self.analyst.id}/").status_code, 404)

    def test_requires_login(self):
        self.client.credentials()
        self.assertEqual(self.client.get("/api/jobs/").status_code, 401)
        self.assertEqual(self.client.get(f"/api/jobs/{self.analyst.id}/").status_code, 401)


class JobRefreshEndpointTests(Base):
    @override_settings(JOBS_REFRESH_TOKEN="")
    def test_disabled_when_no_token_is_configured(self):
        self.assertEqual(self.client.post("/api/jobs/refresh/", HTTP_X_REFRESH_TOKEN="anything").status_code, 404)

    @override_settings(JOBS_REFRESH_TOKEN="s3cret")
    def test_wrong_or_missing_token_is_rejected(self):
        self.assertEqual(self.client.post("/api/jobs/refresh/").status_code, 404)
        self.assertEqual(self.client.post("/api/jobs/refresh/", HTTP_X_REFRESH_TOKEN="nope").status_code, 404)

    @override_settings(JOBS_REFRESH_TOKEN="s3cret", RELIEFWEB_APPNAME="a", JOOBLE_API_KEY="k", JOOBLE_KEYWORDS=["x"])
    def test_correct_token_runs_the_refresh(self):
        with patch("core.job_sources.httpx.post", side_effect=fake_post):
            r = self.client.post("/api/jobs/refresh/?source=reliefweb", HTTP_X_REFRESH_TOKEN="s3cret")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["reliefweb"]["fetched"], 1)
        self.assertNotIn("jooble", r.data)
        self.assertEqual(self.client.post("/api/jobs/refresh/?source=bogus", HTTP_X_REFRESH_TOKEN="s3cret").status_code, 400)