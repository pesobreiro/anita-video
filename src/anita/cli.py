"""
Interface de Linha de Comandos (CLI) unificada Anita.
Comandos:
  - anita lecture: compila Slidev + foto em vídeo
  - anita text: sintetiza texto livre em áudio ou vídeo com avatar
  - anita dub-video: re-narra e dobra vídeos existentes
  - anita courses: lista, inspeciona e compila aulas dos cursos
  - anita subtitles: gera legendas sincronizadas com Whisper
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import click

from anita.courses import find_course_lesson, scan_slidev_courses
from anita.dubbing import dub_video
from anita.pipeline import build_lecture_pipeline
from anita.subtitles import run_whisper_subtitles
from anita.tts import generate_tts


@click.group()
@click.version_option(version="0.1.0", prog_name="anita")
def main():
    """Anita: Gerador autónomo de vídeo-aulas, narração PT-PT e apresentações com Slidev."""
    pass


# 1. Comando: anita lecture
@main.command(name="lecture")
@click.option("--md", required=True, type=click.Path(exists=True), help="Ficheiro markdown do Slidev.")
@click.option("--photo", required=True, type=click.Path(exists=True), help="Foto do professor para PiP.")
@click.option("--output", "-o", default="aula_final.mp4", help="Ficheiro de saída do vídeo.")
@click.option("--lipsync", is_flag=True, help="Ativa lip-sync via SadTalker / MuseTalk.")
@click.option("--fast-static", is_flag=True, default=True, help="Avatar circular estático leve (omissão).")
@click.option("--voice", default="pt-PT-DuarteNeural", help="Voz PT-PT (DuarteNeural ou RaquelNeural).")
@click.option("--aspect", type=click.Choice(["16:9", "9:16", "1:1"]), default="16:9", help="Rácio de aspeto.")
@click.option("--slides-dir", type=click.Path(), help="Diretório com PNGs exportados dos slides.")
@click.option("--export-slides", is_flag=True, help="Força exportação com npx slidev export.")
@click.option("--max-slides", type=int, help="Limita o número de slides compilados.")
@click.option("--no-nvenc", is_flag=True, help="Desativa aceleração NVENC.")
@click.option("--pronunciation-dict", type=click.Path(exists=True), help="Dicionário YAML/JSON extra de pronúncia PT-PT.")
def lecture_cmd(md, photo, output, lipsync, fast_static, voice, aspect, slides_dir, export_slides, max_slides, no_nvenc, pronunciation_dict):
    """Compila uma apresentação Slidev num vídeo Full HD com narração e avatar PiP."""
    mode = "lipsync" if lipsync else "fast-static"
    build_lecture_pipeline(
        md_path=md,
        photo_path=photo,
        output_path=output,
        avatar_mode=mode,
        default_voice=voice,
        aspect_ratio=aspect,
        slides_dir=slides_dir,
        export_slides=export_slides,
        max_slides=max_slides,
        use_nvenc=not no_nvenc,
        pronunciation_dict=pronunciation_dict,
    )


# 2. Comando: anita text
@main.command(name="text")
@click.option("--text", "-t", help="Texto direto a narrar.")
@click.option("--file", "-f", type=click.Path(exists=True), help="Ficheiro de texto ou markdown com o guião.")
@click.option("--output", "-o", default="narracao.mp3", help="Ficheiro de áudio ou vídeo de saída.")
@click.option("--voice", default="pt-PT-DuarteNeural", help="Voz TTS.")
@click.option("--subtitles", is_flag=True, help="Gera também ficheiro .vtt/.srt.")
@click.option("--pronunciation-dict", type=click.Path(exists=True), help="Dicionário YAML/JSON extra de pronúncia PT-PT.")
def text_cmd(text, file, output, voice, subtitles, pronunciation_dict):
    """Converte texto ou guião em áudio MP3 narrado em português com alta qualidade."""
    content = ""
    if text:
        content = text
    elif file:
        content = Path(file).read_text(encoding="utf-8")
    else:
        raise click.UsageError("Tens de fornecer --text ou --file.")

    out_p = Path(output)
    sub_p = out_p.with_suffix(".srt") if subtitles else None

    audio_file, dur = generate_tts(
        text=content,
        output_path=out_p,
        voice=voice,
        output_subtitles=sub_p,
        custom_pronunciation_dict=pronunciation_dict,
    )
    click.echo(f"Áudio gerado em {audio_file} (duração: {dur:.2f}s).")
    if sub_p and sub_p.exists():
        click.echo(f"Legendas geradas em {sub_p}.")


# 3. Comando: anita dub-video
@main.command(name="dub-video")
@click.option("--video", "-v", required=True, type=click.Path(exists=True), help="Vídeo original a dobrar.")
@click.option("--output", "-o", default="video_dobrado.mp4", help="Ficheiro de vídeo final.")
@click.option("--script", help="Texto do novo guião a narrar.")
@click.option("--script-file", type=click.Path(exists=True), help="Ficheiro de texto com novo guião.")
@click.option("--photo", type=click.Path(exists=True), help="Foto do avatar a sobrepor em PiP.")
@click.option("--voice", default="pt-PT-DuarteNeural", help="Voz PT-PT.")
@click.option("--mode", type=click.Choice(["replace", "duck"]), default="replace", help="Substituir ou ducking.")
@click.option("--no-nvenc", is_flag=True, help="Desativa NVENC.")
def dub_cmd(video, output, script, script_file, photo, voice, mode, no_nvenc):
    """Substitui ou mistura o áudio de um vídeo existente com narração gerada em PT-PT."""
    dub_video(
        video_path=video,
        output_path=output,
        script_text=script,
        script_file=script_file,
        photo_path=photo,
        voice=voice,
        mode=mode,
        use_nvenc=not no_nvenc,
    )


# 4. Grupo: anita courses
@main.group(name="courses")
def courses_grp():
    """Descobre, inspeciona e compila aulas Slidev dos cursos (pasta ANITA_COURSES_DIR, por omissão ~/cursos)."""
    pass


@courses_grp.command(name="list")
@click.option("--uc", help="Filtrar por UC específica (ex: MINHA_UC).")
@click.option("--dir", "base_dir", type=click.Path(exists=True), help="Diretório base de cursos.")
def courses_list_cmd(uc, base_dir):
    """Lista todas as aulas Slidev encontradas com estatísticas de slides e guião."""
    lessons = scan_slidev_courses(base_dir, target_uc=uc)
    if not lessons:
        click.echo("Nenhuma aula Slidev encontrada.")
        return

    click.echo(f"\nEncontradas {len(lessons)} aulas Slidev:\n")
    header = f"{'UC':<12} | {'Ano':<10} | {'Ficheiro':<26} | {'Slides':<7} | {'Com Guião':<10} | {'Palavras':<9} | {'Duração Est.'}"
    click.echo(header)
    click.echo("-" * len(header))
    for l in lessons:
        click.echo(
            f"{l.uc:<12} | {l.year:<10} | {l.filename:<26} | {l.total_slides:<7} | {l.slides_with_guiao:<10} | {l.total_words:<9} | ~{l.estimated_duration_min:.1f} min"
        )
    click.echo()


@courses_grp.command(name="compile")
@click.option("--uc", required=True, help="Nome da UC (ex: MINHA_UC).")
@click.option("--semana", "-s", required=True, type=int, help="Número da semana (ex: 1).")
@click.option("--photo", required=True, type=click.Path(exists=True), help="Foto do professor para PiP.")
@click.option("--output", "-o", help="Vídeo final (omissão: aula_{UC}_s{semana}.mp4).")
@click.option("--max-slides", type=int, help="Limitar número de slides a compilar.")
@click.option("--aspect", type=click.Choice(["16:9", "9:16", "1:1"]), default="16:9")
@click.option("--pronunciation-dict", type=click.Path(exists=True), help="Dicionário YAML/JSON extra de pronúncia PT-PT.")
def courses_compile_cmd(uc, semana, photo, output, max_slides, aspect, pronunciation_dict):
    """Compila diretamente a aula de uma dada semana de uma UC para vídeo."""
    md_file = find_course_lesson(uc, semana)
    if not md_file:
        raise click.ClickException(f"Não foi possível encontrar a aula da semana {semana} da UC {uc}.")

    out_file = output if output else f"aula_{uc}_s{semana:02d}.mp4"
    click.echo(f"A compilar aula a partir de: {md_file}")
    build_lecture_pipeline(
        md_path=md_file,
        photo_path=photo,
        output_path=out_file,
        aspect_ratio=aspect,
        max_slides=max_slides,
        pronunciation_dict=pronunciation_dict,
    )


# 5. Comando: anita subtitles
@main.command(name="subtitles")
@click.argument("media_file", type=click.Path(exists=True))
@click.option("--format", "-f", type=click.Choice(["srt", "vtt", "txt"]), default="srt", help="Formato de saída.")
@click.option("--model", "-m", default="base", help="Modelo Whisper (tiny, base, small, medium).")
@click.option("--lang", "-l", default="pt", help="Idioma da transcrição.")
def subtitles_cmd(media_file, format, model, lang):
    """Gera legendas sincronizadas para qualquer ficheiro de áudio ou vídeo via Whisper local."""
    out_file = run_whisper_subtitles(media_file, output_format=format, model=model, language=lang)
    click.echo(f"Legendas geradas em: {out_file}")


if __name__ == "__main__":
    main()
