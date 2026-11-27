"""Bounded offline lexical vectors for the local Codex retrieval profile."""

import hashlib
import math
import re
import unicodedata
from collections import Counter
from itertools import pairwise

from llama_index.core.embeddings import BaseEmbedding

from .ai_admission import EmbeddingSpec
from .errors import DomainError
from .knowledge import STOP, SYNONYMS

CODEX_EMBEDDING_SPEC = EmbeddingSpec('local', 'local-lexical-512-v1', 512, 'llama-token-section-v4', 'cl100k_base')
MAX_VECTOR_TEXT = 6_000
MAX_VECTOR_BATCH = 64


def _check_text(text):
    if not isinstance(text, str) or len(text) > MAX_VECTOR_TEXT or not text.strip():
        raise DomainError('EMBEDDING_INPUT', 'Use a shorter document or question.', 422)


def _lexical_vector(text):
    _check_text(text)
    normalized = unicodedata.normalize('NFKC', text).casefold().strip()
    words = [SYNONYMS.get(word, word) for word in re.findall(r'[^\W_]+', normalized) if word not in STOP]
    # Word pairs preserve short phrases. Sublinear counts limit repetition's
    # effect on nearby passages. Signed hashing avoids a shared positive bias.
    features = Counter(('word', word) for word in words)
    features.update(('pair', f'{left} {right}') for left, right in pairwise(words))
    if not features:
        features[('literal', normalized)] = 1
    dimensions = CODEX_EMBEDDING_SPEC.dimensions
    vector = [0.0] * dimensions
    for (kind, value), count in features.items():
        digest = hashlib.blake2s(f'{kind}\0{value}'.encode(), digest_size=4).digest()
        bucket, index = divmod(int.from_bytes(digest, 'big'), dimensions)
        weight = math.sqrt(count) * (0.5 if kind == 'pair' else 1.0)
        vector[index] += -weight if bucket & 1 else weight
    norm = math.sqrt(sum(weight * weight for weight in vector))
    if not norm:
        vector[0] = norm = 1.0
    return [weight / norm for weight in vector]


class LocalEmbedding(BaseEmbedding):
    """The same document and query interface, with no remote calls or model weights."""

    model_name: str = CODEX_EMBEDDING_SPEC.model

    @property
    def spec(self):
        return CODEX_EMBEDDING_SPEC

    def with_admission(self, _admission):
        # Offline processing spends no provider usage. Guest interaction and
        # document lifecycle limits remain enforced at their normal boundaries.
        return self

    def get_text_embedding_batch(self, texts, **kwargs):
        if not texts or len(texts) > MAX_VECTOR_BATCH:
            raise DomainError('EMBEDDING_INPUT', 'Use a shorter document or question.', 422)
        for text in texts:
            _check_text(text)
        return super().get_text_embedding_batch(texts, **kwargs)

    def _get_text_embedding(self, text):
        return _lexical_vector(text)

    def _get_query_embedding(self, query):
        return _lexical_vector(query)

    async def _aget_query_embedding(self, query):
        return _lexical_vector(query)
