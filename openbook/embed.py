"""Turns text into vectors on this machine. No key, no service, no text leaves the computer."""

import os

import numpy
import onnxruntime
from tokenizers import Tokenizer, Truncation

from openbook import sources

onnxruntime.disable_telemetry_events()  # the library's own usage reports stay off


class Embedder:
    """multilingual-e5-small. It wants to know whether a text is a question or a passage."""

    def __init__(self) -> None:
        tokenizer = Tokenizer.from_file(str(sources.TOKENIZER.path))
        tokenizer.truncation = Truncation(max_length=512)
        self.tokenizer = tokenizer.compile()
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = min(4, os.cpu_count() or 1)
        self.session = onnxruntime.InferenceSession(
            sources.MODEL.path, options, providers=["CPUExecutionProvider"]
        )

    def queries(self, texts: list[str]) -> numpy.ndarray:
        return numpy.array([self._vector(f"query: {text}") for text in texts])

    def passages(self, texts: list[str]) -> numpy.ndarray:
        return numpy.array([self._vector(f"passage: {text}") for text in texts])

    def _vector(self, text: str) -> numpy.ndarray:
        """One text at a time. In a batch the quantized model rounds each text by what its neighbours are."""
        ids = numpy.array([self.tokenizer.encode(text).ids], dtype=numpy.int64)
        feed = {
            "input_ids": ids,
            "attention_mask": numpy.ones_like(ids),
            "token_type_ids": numpy.zeros_like(ids),
        }
        vector = self.session.run(None, feed)[0][0].mean(axis=0)
        return vector / numpy.linalg.norm(vector)
