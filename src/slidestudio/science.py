from .ai import animate
import math, shutil


def render(folder, prompt, *, preset=None):
    from manim import Scene, Axes, Create, Text, UP, linear, tempconfig

    names = {
        "sine": "sine wave sinusoidal signal periodic oscillations",
        "sum": "sum of two frequencies adding signals superposition",
        "decay": "decaying oscillation damped wave exponential decay",
    }
    key = preset or animate(prompt, names)
    labels = {
        "sine": "A periodic signal",
        "sum": "Combining two frequencies",
        "decay": "A damped oscillation",
    }

    def f(x):
        y = math.sin(2 * math.pi * x)
        if key == "sum":
            return 0.65 * y + 0.35 * math.sin(6 * math.pi * x)
        if key == "decay":
            return y * math.exp(-0.55 * x)
        return y

    class Signal(Scene):
        def construct(self):
            axes = Axes(
                x_range=[0, 5, 1],
                y_range=[-1.2, 1.2, 0.5],
                x_length=11,
                y_length=4,
                tips=False,
                axis_config={"color": "#708ab8"},
            )
            self.add(axes, Text(labels[key], font_size=40).to_edge(UP))
            self.play(
                Create(
                    axes.plot(
                        f, x_range=[0, 5, 0.01], color="#4ce4ce", use_smoothing=False
                    )
                ),
                run_time=4,
                rate_func=linear,
            )
            self.wait(1)

    with tempconfig(
        dict(
            media_dir=str(folder / "manim"),
            pixel_width=1280,
            pixel_height=720,
            frame_rate=30,
            write_to_movie=True,
            disable_caching=True,
            preview=False,
        )
    ):
        scene = Signal()
        scene.render()
        shutil.copyfile(
            scene.renderer.file_writer.movie_file_path, folder / (key + ".mp4")
        )
    return key
