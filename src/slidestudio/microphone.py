"""One local FFmpeg signal chain for recorded takes and test samples."""

from dataclasses import dataclass

REDUCTION = {"Off": 0, "Low": 6, "Medium": 12, "High": 20}


@dataclass(frozen=True)
class Processing:
    noise: str = "Off"
    automatic: bool = False
    echo: bool = False

    @classmethod
    def load(cls, settings):
        return cls(
            settings.value("mic/noise", "Off"),
            settings.value("mic/automatic", False, type=bool),
            settings.value("mic/echo", False, type=bool),
        )

    def save(self, settings):
        settings.setValue("mic/noise", self.noise)
        settings.setValue("mic/automatic", self.automatic)
        settings.setValue("mic/echo", self.echo)

    def reference(self, speaker):
        if not self.echo:
            return None
        from .device_check import pulse

        sink = speaker or pulse("get-default-sink")
        sources = {
            line.split()[1]
            for line in pulse("list", "short", "sources").splitlines()
            if len(line.split()) > 1
        }
        if not sink or sink + ".monitor" not in sources:
            raise ValueError(
                "Echo cancellation needs a speaker monitor. Select another output or turn off echo cancellation."
            )
        return ["-f", "pulse", "-i", sink + ".monitor"]

    def arguments(self, mic, reference=None, meter=""):
        filters = []
        reduction = REDUCTION.get(self.noise, 0)
        if reduction:
            filters += ["highpass=f=75", f"afftdn=nr={reduction}:nf=-38:tn=0"]
        if self.automatic:
            # Moderate digital gain, with a floor to avoid amplifying room tone.
            filters.append("speechnorm=p=0.8:e=5:c=4:t=0.008:r=0.004:f=0.02")
        if meter:
            filters.append(meter)
        if not self.echo:
            return [*mic, "-af", ",".join(filters)] if filters else list(mic)
        if not reference:
            raise ValueError("Missing speaker reference for echo cancellation.")
        # Filter the speaker reference to model the acoustic path. Only the
        # microphone residual is mapped. The reference never becomes a track.
        prepare = "aresample=24000:async=100,aformat=channel_layouts=mono"
        graph = (
            f"[0:a]{prepare}[mic];[1:a]{prepare}[ref];"
            "[ref][mic]anlms=order=2048:mu=0.35:eps=0.1:out_mode=o"
        )
        if filters:
            graph += "," + ",".join(filters)
        return [
            "-thread_queue_size",
            "256",
            *mic,
            "-thread_queue_size",
            "256",
            *reference,
            "-filter_complex",
            graph + "[voice]",
            "-map",
            "[voice]",
        ]
