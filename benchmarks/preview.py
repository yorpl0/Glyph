"""Interactive, offline comparison. Never import action handlers."""
from trial import labels, loader, local, aliases, voice_suggestion


def preview(text, model):
    def select(redacted, options, stop):
        return model(redacted, dict(options, clarify="other or unclear"))
    raw = model(text, labels)
    routed = local(text, select)
    suggestion = voice_suggestion(text, aliases)
    print("Model alone:", labels[raw])
    print("With command checks:", "ask for confirmation: " + suggestion if suggestion
          else labels[routed] if routed != "none" else "no matching action in this trial")


if __name__ == "__main__":
    print("Offline preview only. No commands run. Loading GLiNER2.5 Decide...")
    model = loader("decide", "cpu")
    print("Choices:", ", ".join(labels.values()))
    print("Empty line to quit.")
    while True:
        try:
            text = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            break
        preview(text, model)
