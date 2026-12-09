"""
Testes unitários offline para o dicionário fonético PT-PT (anita.pronunciation).
"""

from __future__ import annotations

from pathlib import Path

from anita.pronunciation import normalize_for_tts


def test_multiword_and_technical_phrases():
    src = (
        "Na aula usamos Hugging Face, prompt injection, zero-shot, few-shot, "
        "fine-tuning, gold standard, POS tagging, Pull Request e Transparency Statement. "
        "Feedback contínuo: Feed Up / Feed Back / Feed Forward."
    )
    out = normalize_for_tts(src, voice="pt-PT-RaquelNeural")
    assert "Ráguingue Feice" in out
    assert "prômpte injécchone" in out
    assert "ziro-chóte" in out
    assert "fiu-chóte" in out
    assert "faine-tiúningue" in out
    assert "gôlde istândarde" in out
    assert "Pê Ó Ésse táguingue" in out
    assert "pule riquêste" in out
    assert "declaração de transparência" in out
    assert "fide âpe, fide béque e fide fóruarde" in out


def test_case_sensitive_acronyms_without_portuguese_false_positives():
    # Palavras PT normais que contêm sequências como pr/ri/ie/ud/qa/oo/ia NÃO podem ser corrompidas
    pt_sentence = (
        "Vou pôr o ficheiro para o frio ou ir ao rio, porque ia ler a lei "
        "sobre dados próprios, caso base, normal, local e real."
    )
    out_pt = normalize_for_tts(pt_sentence, voice="pt-PT-RaquelNeural")
    assert out_pt == pt_sentence

    # Siglas em maiúsculas são expandidas com precisão
    acr_sentence = "UML, DFD, PLN, LLM, RAG, NER, CFG, CKY, SVO, UD, RGPD, CTeSP, FCSI, PR, OO, IE, RI, QA, IA."
    out_acr = normalize_for_tts(acr_sentence, voice="pt-PT-RaquelNeural")
    assert "U Éme Éle" in out_acr
    assert "Dê Éfe Dê" in out_acr
    assert "Pê Éle Éne" in out_acr
    assert "Éle Éle Éme" in out_acr
    assert "Érre Á Gê" in out_acr
    assert "Éne É Érre" in out_acr
    assert "Cê Éfe Gê" in out_acr
    assert "Cê Cápa Ípsilone" in out_acr
    assert "Ésse Vê Ó" in out_acr
    assert "U Dê" in out_acr
    assert "Érre Gê Pê Dê" in out_acr
    assert "Cê Tê Ésse Pê" in out_acr
    assert "Éfe Cê Ésse Í" in out_acr
    assert "pule riquêste" in out_acr
    assert "orientação a objetos" in out_acr
    assert "Í É" in out_acr
    assert "Érre Í" in out_acr
    assert "Quê Á" in out_acr
    assert "Í Á" in out_acr


def test_markdown_paths_and_uml_symbols_cleanup():
    src = (
        "No diagrama temos `<<include>>` e «extend», o modelo `pt_core_news_sm`, "
        "o ficheiro `diagrams/classes.puml`, `docs/relatorio.md`, `guardrail_entrada` e `diagramaClasses`."
    )
    out = normalize_for_tts(src, voice="pt-PT-RaquelNeural")
    assert "`" not in out
    assert "<<" not in out
    assert "«" not in out
    assert "inclúde" in out
    assert "ecstênde" in out
    assert "pê tê córe niús ésse éme" in out
    assert "dáiagrames classes ponto pê u éme éle" in out
    assert "docs relatorio ponto éme dê" in out
    assert "gárde-rêile entrada" in out
    assert "diagrama Classes" in out


def test_voice_gating_only_applies_to_pt_pt():
    src = "Use pipeline and Hugging Face for NER and RAG."
    assert normalize_for_tts(src, voice="en-US-AriaNeural") == src
    assert normalize_for_tts(src, voice="pt-BR-FranciscaNeural") == src
    assert normalize_for_tts(src, voice="pt-BR-FranciscaNeural", lang="pt-PT") != src


def test_custom_map_and_custom_dict_path(tmp_path: Path):
    custom_yaml = tmp_path / "uc_pron.yaml"
    custom_yaml.write_text(
        'single_words_case_insensitive:\n  "PhonePizza": "Fône Piza Especial"\n',
        encoding="utf-8",
    )
    out1 = normalize_for_tts("Caso PhonePizza e TermoX", voice="pt-PT-RaquelNeural", custom_map={"TermoX": "Têrmo Xis"})
    assert "Têrmo Xis" in out1

    out2 = normalize_for_tts("Caso PhonePizza", voice="pt-PT-RaquelNeural", custom_dict_path=custom_yaml)
    assert "Fône Piza Especial" in out2
