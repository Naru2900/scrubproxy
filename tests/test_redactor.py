from app.main import TokenStreamBuffer
from app.redactor import SessionRedactor


def test_masks_and_unmasks_openai_key():
    r = SessionRedactor()
    key = "sk-proj-1234567890abcdefghij"
    masked = r.mask(f"Use key {key} here")
    assert key not in masked
    assert "<OPENAI_KEY_1>" in masked
    assert r.unmask(masked) == f"Use key {key} here"
    assert r.summary() == {"OPENAI_KEY": 1}


def test_reuses_same_token_for_duplicate_secret():
    r = SessionRedactor()
    email = "dev@example.com"
    assert r.mask(f"{email} and {email}") == "<EMAIL_1> and <EMAIL_1>"
    assert r.summary() == {"EMAIL": 1}


def test_stream_buffer_handles_split_token():
    r = SessionRedactor()
    key = "sk-proj-1234567890abcdefghij"
    r.mask(key)
    buf = TokenStreamBuffer(r)
    assert buf.push("Key: <OPE") + buf.push("NAI_KEY_1> ok") + buf.flush() == f"Key: {key} ok"
