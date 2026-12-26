"""Edit a successful real browser rehearsal to 120 seconds, captioned and silent."""
import argparse
import json
from pathlib import Path
import subprocess

import imageio_ffmpeg

TARGETS = (45.0, 35.0, 40.0)
REVIEW_FRAMES = ("contrat-service-reel.png", "source-datee.png", "demande-service-reel.png")
OUTPUT = "demo-120s-final.mp4"
CAPTIONS = (
    ("Contrat de remplacement fictif. Répétition enregistrée.", "Le passage du contrat est relié à l’article 6-4."),
    ("Question indépendante du fondateur.", "Loi du 21 mai 2025, publication au JORT le 23 mai."),
    ("Constitution et relecture du dossier de la salariée.", "Demande en attente et téléchargement de la fiche PDF."),
)


def stamp(seconds):
    milliseconds = round(seconds * 1000)
    minutes, remainder = divmod(milliseconds, 60000)
    whole, fraction = divmod(remainder, 1000)
    return f"00:{minutes:02d}:{whole:02d},{fraction:03d}"


def finish(folder):
    timings = json.loads((folder / "mesures.json").read_text(encoding="utf-8"))
    if not timings.get("completed"):
        raise SystemExit("La prise réelle doit avoir atteint le téléchargement de la fiche.")
    lead = timings["videoLeadSeconds"]
    boundaries = (0, timings["contractAt"], timings["founderAt"], timings["end"] + 0.25)
    waits = timings["waitingIntervals"]
    parts = []
    labels = []
    shortened = False

    for i, target in enumerate(TARGETS):
        start, end = boundaries[i:i + 2]
        # The still at the end of each chapter is a screenshot from the same real take.
        if i < 2:
            end -= 0.18
        required = max(0, end - start - target)
        clips = [(start, end)]
        wait = waits[i]
        if required:
            # Remove only inactivity during the real request, retaining the start and end.
            room = max(0, wait[1] - wait[0] - 4)
            amount = min(room, required)
            if required - amount > 0.1:
                raise SystemExit("La prise dépasse la durée même après réduction de l’attente.")
            if amount > 0:
                cut = wait[0] + 2
                clips = [(start, cut), (cut + amount, end)]
                shortened = True
        for j, (clip_start, clip_end) in enumerate(clips):
            parts.append(f"[0:v]trim=start={lead + clip_start:.3f}:end={lead + clip_end:.3f},"
                         f"setpts=PTS-STARTPTS[c{i}_{j}]")
        joined = "".join(f"[c{i}_{j}]" for j in range(len(clips)))
        label = f"[s{i}]"
        parts.append(f"{joined}concat=n={len(clips)}:v=1:a=0,fps=25[m{i}]")
        parts.append(f"[{i + 1}:v]trim=end_frame={round(target * 25)},setpts=N/(25*TB)[r{i}]")
        parts.append(f"[m{i}][r{i}]concat=n=2:v=1:a=0,fps=25,"
                     f"trim=end_frame={round(target * 25)},setpts=N/(25*TB){label}")
        labels.append(label)

    captions = []
    cursor = 0.0
    for i, (first, second) in enumerate(CAPTIONS):
        target = TARGETS[i]
        if i == 0 and shortened:
            first += " Temps d’attente raccourcis."
        for a, b, text in [(cursor, cursor + target * 0.55, first), (cursor + target * 0.55, cursor + target, second)]:
            captions.append(f"{len(captions) + 1}\n{stamp(a)} --> {stamp(b)}\n{text}\n")
        cursor += target
    (folder / "demo-fr.srt").write_text("\n".join(captions), encoding="utf-8")
    parts.append("".join(labels) + "concat=n=3:v=1:a=0,fps=25,tpad=stop_mode=clone:stop_duration=1,"
                 "trim=end_frame=3000,setpts=N/(25*TB),"
                 "subtitles=demo-fr.srt:force_style='FontName=Segoe UI,FontSize=16,BorderStyle=3,Outline=1,MarginV=17'[out]")
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error", "-n",
        "-i", "repetition-brute.webm",
        *[item for frame in REVIEW_FRAMES for item in ("-loop", "1", "-framerate", "25", "-i", frame)],
        "-filter_complex", ";".join(parts),
        "-map", "[out]", "-an", "-t", "120", "-r", "25", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", OUTPUT,
    ]
    subprocess.run(command, cwd=folder, check=True)
    probe = subprocess.run([command[0], "-hide_banner", "-i", OUTPUT], cwd=folder,
                           capture_output=True, text=True, errors="replace")
    if "Duration: 00:02:00.00" not in probe.stderr or "Audio:" in probe.stderr:
        raise RuntimeError("La durée ou les pistes du fichier de sortie ne correspondent pas au montage.")
    print(folder / OUTPUT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path(".verification/live"))
    finish(parser.parse_args().folder.resolve())

