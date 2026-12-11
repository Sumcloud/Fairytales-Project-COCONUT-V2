from __future__ import annotations

from .base import ProviderBundle


def get_providers(name: str, **mock_options) -> ProviderBundle:
    if name == "mock":
        from .mock_provider import MockImage, MockModeration, MockState, MockText

        st = MockState(**mock_options)
        b = ProviderBundle("mock", MockText(st), MockImage(st), MockModeration())
        b.state = st  # type: ignore[attr-defined]
        return b
    if name == "openai":
        from .openai_provider import OpenAIImage, OpenAIModeration, OpenAIText

        return ProviderBundle("openai", OpenAIText(), OpenAIImage(), OpenAIModeration())
    raise ValueError(f"Unknown provider '{name}' (use openai or mock)")
