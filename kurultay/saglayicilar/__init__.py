# SPDX-License-Identifier: AGPL-3.0-or-later
"""Model sağlayıcıları: arayüz, mock, Grok, Ollama."""
from .arayuz import SISTEM_ISTEMI, Saglayici, SaglayiciHatasi
from .mock import MockSaglayici
from .yuvalar import GrokSaglayici, OllamaSaglayici, sec
from .qwen_yerel import QwenYerel
