"""
Shared pytest configuration.

Provide a placeholder Gemini API key so the suite can import and validate
application settings on a clean checkout without a local .env file, and point
Chroma at an isolated temporary directory so tests never write into real data.
"""

import atexit
import os
import shutil
import tempfile

# Override an inherited empty value as well as an absent one; `setdefault` would
# keep `GEMINI_API_KEY=""` and settings validation would still fail.
os.environ["GEMINI_API_KEY"] = os.environ.get("GEMINI_API_KEY") or "test-gemini-api-key"
os.environ["JWT_SECRET"] = os.environ.get("JWT_SECRET") or "test-jwt-secret"
os.environ["ANSWER_CACHE_INVALIDATE_TOKEN"] = ""

_test_chroma_path = tempfile.mkdtemp(prefix="vectra-test-chroma-")
os.environ["CHROMA_PATH"] = _test_chroma_path
_test_audit_path = os.path.join(_test_chroma_path, "admin_actions.log")
os.environ["ADMIN_AUDIT_LOG_PATH"] = _test_audit_path
os.environ["IMAGE_UPLOAD_DIR"] = os.path.join(_test_chroma_path, "images")
atexit.register(shutil.rmtree, _test_chroma_path, ignore_errors=True)
