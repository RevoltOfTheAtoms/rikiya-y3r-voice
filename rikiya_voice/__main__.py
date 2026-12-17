"""Command line: python -m rikiya_voice <command> [args]. Run a command with -h for its arguments."""

import importlib
import sys

# command: (module, function, one-line summary), in pipeline order
COMMANDS = {
    "dataset": ("dataset", "main", "rebuild the training or reference set from its manifest"),
    "subs": ("subtitles", "main", "read K3's cutscene subtitles (speaker ids) from the game data"),
    "segments": ("segments", "main", "align subtitles to the audio and cut Rikiya's spans"),
    "centers": ("centers", "main", "decode cutscenes to center-channel mono WAV"),
    "transcribe": ("transcribe", "main", "Japanese transcript with timestamps"),
    "match": ("pairs", "main", "pair each K3 line with the same Y3R line by text"),
    "og-levels": ("og_levels", "main", "OG Rikiya pitch for each paired line (voice-checked)"),
    "og-guard": ("og_guard", "main", "drop doubtful OG targets, write the pitch map"),
    "cut-export": ("cutscene", "export_main", "cut Rikiya's segments from the scenes"),
    "talk-export": ("talk", "export_main", "decode Rikiya's talk lines from the game banks"),
    "convert-target": ("convert", "convert_target_main", "RVC conversion to an exact OG pitch per line"),
    "talk-groups": ("convert", "talk_groups_main", "sort talk lines by the talk pitch rule"),
    "convert-groups": ("convert", "convert_groups_main", "RVC conversion of each pitch group"),
    "dehiss": ("dehiss", "main", "fix 1: de-hiss quiet frames"),
    "crisp": ("crisp", "main", "fix 2: restore consonant gaps"),
    "hfguide": ("hfguide", "main", "fix 3: remove added tsss above 4 kHz"),
    "onset": ("onset", "main", "fix 4: sharpen word starts"),
    "whisper": ("whisper", "main", "fix 5: whisper and breath fix"),
    "cut-pack": ("cutscene", "pack_main", "splice converted segments in and write scene AWBs"),
    "cut-mix": ("cutscene", "mix_main", "stereo listening copy of one spliced scene"),
    "talk-pack": ("talk", "pack_main", "rebuild the talk-line AWB banks"),
    "hiss": ("checks", "hiss_main", "check: hiss added vs the actor"),
    "natural": ("checks", "natural_main", "check: naturalness measures"),
    "shout": ("checks", "shout_main", "check: metallic ring on shouts"),
    "vmatch": ("checks", "vmatch_main", "check: voice match to the reference"),
    "coverage": ("checks", "coverage_main", "check: Rikiya audio the game still plays in the original voice"),
    "spec": ("spec", "main", "spectrogram sheet of one line"),
}


def usage() -> str:
    rows = "\n".join(f"  {k:<15} {v[2]}" for k, v in COMMANDS.items())
    return f"usage: python -m rikiya_voice <command> [args]\n\ncommands:\n{rows}\n"


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help") or argv[0] not in COMMANDS:
        print(usage(), end="")
        sys.exit(0 if argv and argv[0] in ("-h", "--help") else 2)
    mod, fn, _ = COMMANDS[argv[0]]
    getattr(importlib.import_module(f"rikiya_voice.{mod}"), fn)(argv[1:])


if __name__ == "__main__":
    main()
