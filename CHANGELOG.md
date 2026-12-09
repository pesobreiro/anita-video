# Changelog

## 0.1.0 — 2026-12-09

Primeira versão pública.

- Pipeline Slidev → vídeo Full HD com narração neural PT-PT (Edge-TTS) e legendas sincronizadas.
- Avatar PiP circular (`--fast-static`) e lip-sync com SadTalker (`--lipsync`), com processamento em lote na GPU.
- Diretivas por slide: `[sem-avatar]`, `[avatar-esq]`, `[voz:...]`, `[clip:...]`.
- Rácios 16:9, 9:16 e 1:1; codificação NVENC com fallback para CPU.
- Comandos `anita lecture`, `text`, `dub-video`, `courses` e `subtitles`.
- Dicionário fonético PT-PT para termos técnicos em inglês.
- Caminhos configuráveis por variáveis de ambiente (`ANITA_COURSES_DIR`, `ANITA_WHISPER_BIN`, `ANITA_LIPSYNC_PYTHON`, `SADTALKER_ROOT`).
