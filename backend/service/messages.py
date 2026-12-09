"""
Shared user-facing fallback messages for uncertain answers.

Keeping the wording in one module lets the retrieval and language-model
fallbacks stay consistent as the copy evolves.
"""

UNSURE_NO_DOCUMENTS = (
    "Maaf, saya tidak menemukan informasi yang cukup tentang hal itu "
    "di perpustakaan."
)

UNSURE_LLM_FAILURE = "Maaf, saya belum bisa menjawab pertanyaan itu saat ini."
