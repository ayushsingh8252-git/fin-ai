"""
End-to-end smoke test exercising the real FastAPI endpoints (with the
sentence-transformer model actually loaded) against the generated sample
resumes.

Run: pytest tests/test_end_to_end.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "..", "sample_resumes")


def test_end_to_end_pipeline():
    if not os.path.exists(os.path.join(SAMPLE_DIR, "john_doe.docx")):
        return

    with TestClient(app) as client:  # triggers lifespan -> model preload
        health = client.get("/health").json()
        assert health.get("status") == "ok"

        # --- /extract on DOCX ---
        with open(os.path.join(SAMPLE_DIR, "john_doe.docx"), "rb") as f:
            resp = client.post(
                "/extract",
                files={"file": ("john_doe.docx", f, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            )
        assert resp.status_code == 200, resp.json()
        data = resp.json()
        info = data["info"]
        assert info["name"]
        assert info["email"]
        assert "skills" in info

        # --- /extract on PDF ---
        with open(os.path.join(SAMPLE_DIR, "john_doe.pdf"), "rb") as f:
            resp = client.post("/extract", files={"file": ("john_doe.pdf", f, "application/pdf")})
        assert resp.status_code == 200, resp.json()

        # --- /extract on thin/likely-bad PDF ---
        with open(os.path.join(SAMPLE_DIR, "thin_scanned_like.pdf"), "rb") as f:
            resp = client.post("/extract", files={"file": ("thin_scanned_like.pdf", f, "application/pdf")})
        data = resp.json()
        assert data["meta"]["likely_bad_extraction"] is True

        # --- /score ---
        with open(os.path.join(SAMPLE_DIR, "sample_jd.txt"), "r", encoding="utf-8") as f:
            jd_text = f.read()

        with open(os.path.join(SAMPLE_DIR, "john_doe.docx"), "rb") as f:
            resp = client.post(
                "/score",
                files={"file": ("john_doe.docx", f, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                data={"job_description": jd_text},
            )
        assert resp.status_code == 200, resp.json()
        score = resp.json()["score"]
        assert "final_score" in score
        assert "keyword_match" in score


if __name__ == "__main__":
    test_end_to_end_pipeline()
    print("All end-to-end checks passed.")
