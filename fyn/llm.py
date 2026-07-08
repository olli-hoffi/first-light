"""
llm — a SWAPPABLE LLM backend.

The engine only needs one thing from a model: "given a system prompt, a user prompt, and a
JSON schema, hand me back text (which should be JSON)." We define that as an interface
(`LLMBackend`) and provide one implementation now — a local Ollama model (free). A Claude
backend can be added later with the SAME interface, so nothing else in the engine changes.

This is dependency injection again: the engine is handed a backend, rather than hard-wiring
one. It makes the engine testable (we can inject a fake backend in tests) and provider-agnostic.
"""

from typing import Protocol


class LLMBackend(Protocol):
    """The contract every backend must satisfy. (A Protocol describes the shape a class must
    have — here, a `generate` method — without requiring inheritance.)"""

    def generate(self, system: str, user: str, json_schema: dict) -> str:
        ...


class OllamaBackend:
    """Talks to a locally running Ollama model. Free, private, no API key."""

    def __init__(self, model: str = "qwen3:30b-a3b", num_ctx: int = 32768, temperature: float = 0.4,
                 timeout: float = 600.0):
        # num_ctx must exceed the prompt, or Ollama SILENTLY truncates it — and the real vault
        # makes a ~25k-token prompt even after the top-N area cap. 32k fits that with headroom.
        # qwen3:30b-a3b (MoE, ~3B active) supports up to 256k; raise this (and lower max_areas) to
        # taste. It is a REASONING model: its <think> trace lands in the response's separate
        # `thinking` field, so `content` stays clean JSON — but that reasoning makes the first token
        # noticeably slower than the old llama3.1:8b. A 32k KV cache costs RAM and slows the first
        # token too, which is why we still cap areas in the prompt.
        self.model = model
        self.num_ctx = num_ctx          # how much text the model can "see" at once
        self.temperature = temperature  # lower = more focused/consistent
        # A hung Ollama otherwise hangs the web request forever. Generous because a full-vault
        # generation on qwen3:30b-a3b legitimately takes ~7 minutes locally (see A/B note below).
        self.timeout = timeout

    def generate(self, system: str, user: str, json_schema: dict) -> str:
        # Imported lazily so the rest of the engine (and the tests) don't require the
        # ollama package unless we actually make a local call.
        import ollama

        # Defense in depth: Ollama TRUNCATES anything past num_ctx without telling us, which
        # produces silently-degenerate output (a "Namibia" one-stop circuit). build_prompt now
        # bounds the prompt, but if it ever overflows again we want a loud warning, not silence.
        est_tokens = (len(system) + len(user)) // 4   # ~4 chars/token, good enough to flag overflow
        if est_tokens > self.num_ctx:
            import warnings
            warnings.warn(
                f"Prompt is ~{est_tokens} tokens but num_ctx is {self.num_ctx}; Ollama will "
                f"silently truncate it and the itinerary may be degenerate. Reduce the prompt "
                f"(fewer lodges/areas) or raise num_ctx.",
                stacklevel=2,
            )

        # A dedicated client carries the timeout; the module-level ollama.chat() has none,
        # so a wedged server would block the calling request indefinitely.
        client = ollama.Client(timeout=self.timeout)
        response = client.chat(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            format=json_schema,   # ask Ollama to constrain the output to our Itinerary schema
            # qwen3 is a reasoning model. A/B against the real vault showed its <think> pass roughly
            # DOUBLES latency (~928s -> ~409s with it off) while passing the same evals and, if
            # anything, producing richer, more accurate cultural detail. So we disable it: the schema
            # constraint already forces well-formed output, and the deterministic post-processing
            # (geo reorder, bed-fill) does the structural reasoning that matters. Harmless on a
            # non-reasoning model like llama3.1:8b, which simply ignores the flag.
            think=False,
            options={"num_ctx": self.num_ctx, "temperature": self.temperature},
        )
        # ollama-python returns an object in recent versions, a dict in older ones — handle both.
        message = getattr(response, "message", None)
        if message is None:
            message = response["message"]
        content = getattr(message, "content", None)
        if content is None:
            content = message["content"]
        return content
