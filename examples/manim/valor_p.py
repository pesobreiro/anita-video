"""
Clip Manim para a diretiva [clip:...] do Anita — Estatística Aplicada ao Desporto (S4–S5).

Mostra, sem LaTeX (só texto Pango, para correr em qualquer máquina):
  1. a distribuição normal padrão sob H0;
  2. as regiões críticas de um teste bilateral com alfa = 0,05 (|z| > 1,96);
  3. uma estatística observada z = 2,3 e o valor-p como área nas duas caudas;
  4. a decisão: valor-p < 0,05 -> rejeitar H0.

Render (Full HD, 25 fps, igual aos segmentos do Anita):
    manim -r 1920,1080 --fps 25 valor_p.py ValorP -o valor_p.mp4

Uso no slide Slidev (caminho relativo ao .md):
    <!-- GUIÃO: [clip:animacoes/valor_p.mp4] [sem-avatar] O valor-p é ... -->
"""

from manim import (
    BLUE_D,
    DOWN,
    GREY_B,
    LEFT,
    ORANGE,
    RED_D,
    RIGHT,
    UP,
    WHITE,
    Axes,
    Create,
    DashedLine,
    FadeIn,
    FadeOut,
    Scene,
    Text,
    ValueTracker,
    VGroup,
    Write,
    always_redraw,
    config,
)
import math

config.background_color = "#0f172a"

FONT = "DejaVu Sans"


def phi(x: float) -> float:
    """Densidade da normal padrão."""
    return math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)


def tail_two_sided(z: float) -> float:
    """Valor-p bilateral para a estatística z."""
    return math.erfc(abs(z) / math.sqrt(2))


class ValorP(Scene):
    def construct(self):
        z_crit = 1.96
        z_obs = 2.3

        titulo = Text("O que é o valor-p?", font=FONT, font_size=44, color=WHITE).to_edge(UP)
        self.play(Write(titulo), run_time=1.2)

        axes = Axes(
            x_range=[-4, 4, 1],
            y_range=[0, 0.45, 0.1],
            x_length=11,
            y_length=3.2,
            axis_config={"color": GREY_B, "include_numbers": False, "include_tip": False},
        ).shift(DOWN * 0.25)
        curva = axes.plot(phi, x_range=[-4, 4], color=BLUE_D, stroke_width=5)
        rotulos = VGroup(
            *[
                Text(str(v).replace("-", "−"), font=FONT, font_size=22, color=GREY_B).next_to(
                    axes.c2p(v, 0), DOWN, buff=0.15
                )
                for v in range(-3, 4)
            ]
        )
        h0 = Text("Distribuição da estatística z se H0 for verdadeira", font=FONT, font_size=26, color=BLUE_D)
        h0.next_to(titulo, DOWN, buff=0.3)
        self.play(Create(axes), FadeIn(rotulos), run_time=1.0)
        self.play(Create(curva), FadeIn(h0), run_time=1.6)
        self.wait(0.6)

        # Regiões críticas (alfa = 0,05 bilateral)
        crit_esq = axes.get_area(curva, x_range=[-4, -z_crit], color=RED_D, opacity=0.55)
        crit_dir = axes.get_area(curva, x_range=[z_crit, 4], color=RED_D, opacity=0.55)
        lc_esq = DashedLine(axes.c2p(-z_crit, 0), axes.c2p(-z_crit, 0.3), color=RED_D)
        lc_dir = DashedLine(axes.c2p(z_crit, 0), axes.c2p(z_crit, 0.3), color=RED_D)
        txt_alfa = Text("α = 0,05  →  2,5% em cada cauda (|z| > 1,96)", font=FONT, font_size=26, color=RED_D)
        txt_alfa.next_to(h0, DOWN, buff=0.2)
        self.play(FadeIn(crit_esq), FadeIn(crit_dir), Create(lc_esq), Create(lc_dir), run_time=1.2)
        self.play(Write(txt_alfa), run_time=1.2)
        self.wait(0.8)

        # Estatística observada a deslizar até z = 2,3
        z = ValueTracker(0.0)
        marcador = always_redraw(
            lambda: DashedLine(
                axes.c2p(z.get_value(), 0), axes.c2p(z.get_value(), 0.42), color=ORANGE, stroke_width=4
            )
        )
        txt_z = always_redraw(
            lambda: Text(
                f"z observado = {z.get_value():.2f}".replace(".", ","), font=FONT, font_size=26, color=ORANGE
            ).next_to(axes.c2p(z.get_value(), 0.42), UP, buff=0.1)
        )
        self.play(FadeIn(marcador), FadeIn(txt_z), run_time=0.6)
        self.play(z.animate.set_value(z_obs), run_time=2.0)
        self.wait(0.4)

        # Valor-p = área para lá de |z_obs| nas duas caudas
        p_esq = axes.get_area(curva, x_range=[-4, -z_obs], color=ORANGE, opacity=0.95)
        p_dir = axes.get_area(curva, x_range=[z_obs, 4], color=ORANGE, opacity=0.95)
        p = tail_two_sided(z_obs)
        txt_p = Text(
            f"valor-p = área laranja nas duas caudas ≈ {p:.3f}".replace(".", ","),
            font=FONT, font_size=30, color=ORANGE,
        ).to_edge(DOWN, buff=0.3)
        self.play(FadeIn(p_esq), FadeIn(p_dir), run_time=1.0)
        self.play(Write(txt_p), run_time=1.4)
        self.wait(0.8)

        decisao = Text(
            "0,021 < 0,05  →  rejeitamos H0 (resultado estatisticamente significativo)",
            font=FONT, font_size=24, color=WHITE,
        ).next_to(txt_p, UP, buff=0.18)
        self.play(FadeIn(decisao, shift=UP * 0.2), run_time=1.0)

        aviso = Text(
            "O valor-p NÃO é a probabilidade de H0 ser verdadeira.",
            font=FONT, font_size=24, color=GREY_B,
        ).move_to(h0)
        self.play(FadeOut(h0), FadeIn(aviso), run_time=0.8)
        self.wait(2.0)
