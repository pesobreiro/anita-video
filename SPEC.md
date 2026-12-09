# SPEC — Anita: Especificação Técnica e Arquitetura

## 1. Visão Geral e Mandato

O **Anita** (*Autonomous Neural Instruction & Tele-Avatar*) é uma solução modular e de alto desempenho para a produção automatizada de vídeo-aulas, módulos e-learning, materiais de apoio curricular e conteúdos multimédia para redes sociais a partir de ficheiros Slidev (`.md`) ou guiões livres em Português de Portugal.

O sistema foi concebido com os seguintes princípios:
1. **Zero Fricção de Entrada**: Compatível com comandos diretos via `uv` sem necessidade de gerir ambientes virtuais complexos.
2. **Qualidade Sonora e Fonética PT-PT**: Uso nativo de vozes neurais europeias de alta inteligibilidade (`pt-PT-DuarteNeural`, `pt-PT-RaquelNeural`) com suporte para clonagem vocal local com F5-TTS.
3. **Composição Visual Profissional**: Imagens nítidas 1920x1080 (ou formatos verticais 9:16 e quadrados 1:1), avatar circular em Picture-in-Picture com aro branco e máscara antialiased, e legendas sincronizadas.
4. **Eficiência de Hardware**: Renderização acelerada por GPU NVIDIA RTX 5060 (8 GB VRAM) através de `h264_nvenc`, com fallback automático para CPU (`libx264`).
5. **Integração com Cursos Reais**: Mapeamento e compatibilidade direta com a estrutura de aulas Slidev do docente em `<pasta de cursos>/<UC>/<ano>/slidev/` (pasta definida por `ANITA_COURSES_DIR`).

---

## 2. Arquitetura Modular

```mermaid
flowchart TD
    MD["Slidev Markdown (.md)"] --> Parser["Parser Inteligente (SlideNotes)"]
    Photo["Foto do Professor (PNG)"] --> AvatarMod["Módulo de Avatar (Fast-Static / Lip-Sync)"]
    
    Parser -->|Texto do Guião Limpo| TTS["Síntese TTS (Edge-TTS PT-PT / F5-TTS)"]
    Parser -->|Diretivas: [sem-avatar], [pos:left]| Composer["Compositor FFmpeg (NVENC)"]
    
    TTS -->|Áudio MP3 + Duração exata| Composer
    AvatarMod -->|Badge PNG / Clipa Lip-Sync| Composer
    
    Composer -->|Segmentos de Slide .mp4| Concat["Concatenação Lossless FFmpeg"]
    Concat --> FinalVideo["Vídeo Final .mp4 (Full HD / 9:16 / 1:1)"]
    TTS -->|Timestamps Cumulativos| SRT["Legendas Sincronizadas .srt"]
```

### Módulos Principais

1. **`anita.parser`**:
   - Divide o markdown do Slidev por `---`, ignorando separadores dentro de blocos de código (```...```).
   - Suporta frontmatter global e por slide (ex: `layout: two-cols`).
   - Extrai o comentário HTML do orador (`<!-- GUIÃO ... -->`), limpa prefixos de tempo (`GUIÃO (0–3 min):`) e extrai diretivas de apresentação:
     - `[sem-avatar]`: Oculta o orador no slide atual.
     - `[avatar-esq]` / `[pos:left]`: Reposiciona no canto inferior esquerdo (`44:H-h-44`).
     - `[avatar-dir]` / `[pos:right]`: Reposiciona no canto inferior direito (`W-w-44:H-h-44`, padrão).
     - `[voz:raquel]` / `[voz:duarte]`: Altera a voz neural para o slide em causa.
     - `[clip:caminho/video.mp4]`: Clip animado (Manim, HyperFrames) que substitui a imagem do slide; caminho relativo ao `.md`; nunca é lido pelo TTS.

2. **`anita.tts`**:
   - Utiliza a biblioteca `edge-tts` em Python assíncrono para gerar áudio MP3 de alta fidelidade.
   - Trata slides silenciosos com geração de áudio mudo de 2.5s via `anullsrc`.
   - Mede durações exatas em milissegundos via `ffprobe`.
   - Suporta integração com F5-TTS CLI para clonagem de voz local.

3. **`anita.avatar`**:
   - **Fast-Static**: Recorta a foto ao centro, aplica supersampling (4x), mascara em círculo perfeito de 260px com aro branco de 4px antialiased (tamanho final 268x268px com canal alfa RGBA).
   - **Lip-Sync**: Interface com SadTalker / MuseTalk através de ambiente Conda `avatar`. Se o motor de inferência não estiver disponível, faz fallback transparente para Fast-Static com aviso claro.

4. **`anita.composer`**:
   - Aplica filtros de sobreposição FFmpeg com cálculo de coordenadas de margem.
   - Suporte a rácios:
     - `16:9`: 1920x1080 Full HD (formato clássico para Moodle e YouTube).
     - `9:16`: 1080x1920 (slide centrado com fundo desfocado em tempo real via `boxblur=25:5`).
     - `1:1`: 1080x1080 (formato quadrado para redes sociais).
   - Codificação via `h264_nvenc` com fallback automático para `libx264`.
   - Concatenação lossless com demuxer `concat`.
   - Slides com `[clip:...]`: o clip é normalizado para 25 fps (`fps=25,setsar=1`), a última imagem é prolongada com `tpad=stop_mode=clone` e a narração é completada com `apad`; o segmento é cortado em `max(duração da fala, duração do clip)` com `-t` (em vez de `-shortest`).
   - Geração e embutimento de legendas `.srt` sincronizadas por slide.

5. **`anita.courses`**:
   - Inspeciona autonomamente a pasta de cursos (`ANITA_COURSES_DIR`).
   - Analisa metadados, contagem de slides, cobertura de notas de orador e tempos estimados.
   - Permite compilação direta via `anita courses compile --uc MINHA_UC --semana 1 --photo ...`.

6. **`anita.dubbing` & `anita.subtitles`**:
   - Re-narração de vídeos com novo áudio ou com transcrição automática por Whisper local (`ANITA_WHISPER_BIN` ou `whisper` no PATH).
   - Modos de substituição de áudio (`replace`) ou atenuação de fundo (`duck`).

---

## 3. Especificação da CLI Unificada

| Comando | Função | Exemplo |
|---|---|---|
| `anita lecture` / `build_lecture.py` | Compilar apresentação Slidev em vídeo | `anita lecture --md slides.md --photo prof.png` |
| `anita text` | Sintetizar texto livre em áudio ou vídeo | `anita text -t "Olá turma" -o audio.mp3` |
| `anita dub-video` | Re-narrar vídeo existente com nova voz | `anita dub-video -v demo.mp4 --script guiao.txt` |
| `anita courses list` | Listar cursos e aulas detetadas | `anita courses list` |
| `anita courses compile` | Compilar aula diretamente de curso | `anita courses compile --uc MINHA_UC --semana 1 --photo prof.png` |
| `anita subtitles` | Gerar legendas SRT via Whisper | `anita subtitles video.mp4 --model base` |

---

## 4. Governança e Testes

- Testes unitários cobrem:
  - Divisão de slides com blocos de código protegidos.
  - Limpeza de comentários com prefixos de minutagem e tags de controlo.
  - Medição de áudio e geração de silêncio.
  - Validação de comandos FFmpeg com aceleração NVENC.
  - Varredura de diretórios de cursos reais.
