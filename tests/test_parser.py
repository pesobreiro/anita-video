"""
Testes unitários para o parser de Slidev e notas de orador.
"""

import pytest
from anita.parser import parse_speaker_notes


def test_parse_simple_slides():
    md = """---
theme: default
---

# Slide 1

Conteúdo do slide 1.

<!-- GUIÃO (0–2 min): Olá a todos, bem-vindos à aula. -->

---

# Slide 2

```python
# Bloco de código com separador falso
---
x = 10
```

<!-- GUIÃO: [sem-avatar] Segundo slide sem avatar. -->
"""
    slides = parse_speaker_notes(md)
    assert len(slides) == 2
    assert slides[0].title == "Slide 1"
    assert slides[0].speech_text == "Olá a todos, bem-vindos à aula."
    assert slides[0].has_avatar is True
    assert slides[0].avatar_pos == "right"

    assert slides[1].title == "Slide 2"
    assert slides[1].speech_text == "Segundo slide sem avatar."
    assert slides[1].has_avatar is False


def test_parse_directives_and_voices():
    md = """---
# Slide com voz e posição
<!-- GUIÃO: [avatar-esq] [voz:raquel] Este slide é falado pela Raquel e orador à esquerda. -->
"""
    slides = parse_speaker_notes(md)
    assert len(slides) == 1
    assert slides[0].avatar_pos == "left"
    assert slides[0].voice == "pt-PT-RaquelNeural"
    assert "avatar-esq" not in slides[0].speech_text
    assert "voz:raquel" not in slides[0].speech_text
    assert slides[0].speech_text == "Este slide é falado pela Raquel e orador à esquerda."


def test_parse_per_slide_frontmatter_does_not_swallow_previous_slide():
    md = """---
theme: default
---

# Slide 1

<!-- Notas do orador: Intro. -->

---

<!-- SLIDE 2 -->
# Slide 2 sem frontmatter

Conteúdo normal sem bloco de código.

<!-- Notas do orador: Corpo do slide 2. -->

---
layout: section
---

# Parte I — Secção

---

# Slide 4

<!-- Notas do orador: Quarto slide. -->
"""
    slides = parse_speaker_notes(md)
    assert len(slides) == 4
    assert slides[0].speech_text == "Intro."
    assert slides[1].speech_text == "Corpo do slide 2."
    assert slides[2].title == "Parte I — Secção"
    assert slides[3].speech_text == "Quarto slide."
