"""Restricted math expressions rendered in the existing offline subprocess."""

import subprocess, shutil, re

ALLOWED = set(
    """frac dfrac tfrac sqrt sum prod int iint oint infty lim sin cos tan log ln exp min max arg sup inf left right big Big langle rangle lvert rvert vert Vert mid cdot dots ldots cdots times div pm mp le leq ge geq neq approx sim equiv propto to mapsto rightarrow leftarrow implies in notin subset subseteq cup cap forall exists partial nabla grad alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi rho sigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega mathbb mathbf mathrm mathcal mathsf text operatorname hat bar vec dot ddot tilde overline underline widehat widetilde binom displaystyle quad qquad perp circ degree bigg Bigg""".split()
)


def render(folder, formula):
    import pypdfium2 as pdf

    expr = formula.strip().strip("$")
    if (
        not expr
        or len(expr) > 600
        or "^^" in expr
        or not re.fullmatch(r"[a-zA-Z0-9_ +.,=()\[\]{}^<>|:/!\\'*-]+", expr)
    ):
        raise ValueError(
            "Enter a single math expression without TeX document commands."
        )
    for cmd in re.findall(r"\\([A-Za-z]+|.)", expr):
        if cmd not in ALLOWED and cmd not in (" ", "!", ",", "{", "}", ":"):
            raise ValueError("Unsupported math command: " + cmd)
    if not shutil.which("pdflatex"):
        raise ValueError(
            "Install texlive-latex-base or use the built-in MathText editor."
        )
    tex = (
        r"""\documentclass{article}
\usepackage{amsmath,amssymb}
\pagestyle{empty}
\begin{document}
\setbox0=\hbox{$\displaystyle """
        + expr
        + r"""$}
\pdfpagewidth=\dimexpr\wd0+12pt\relax
\pdfpageheight=\dimexpr\ht0+\dp0+12pt\relax
\pdfhorigin=6pt\pdfvorigin=6pt
\shipout\box0
\end{document}"""
    )
    (folder / "math.tex").write_text(tex)
    proc = subprocess.run(
        [
            "pdflatex",
            "-no-shell-escape",
            "-halt-on-error",
            "-interaction=nonstopmode",
            "math.tex",
        ],
        cwd=folder,
        capture_output=True,
        timeout=20,
    )
    if proc.returncode:
        raise ValueError(
            "LaTeX could not render this equation. Check braces, commands and your TeX Live installation."
        )
    doc = pdf.PdfDocument(str(folder / "math.pdf"))
    pg = doc[0]
    width, height = pg.get_size()
    bitmap = pg.render(
        scale=min(16, 4096 / width, 1500 / height), fill_color=(0, 0, 0, 0)
    )
    image = bitmap.to_pil().convert("RGBA")
    image.save(folder / "formula.png")
    bitmap.close()
    pg.close()
    doc.close()
    return True
