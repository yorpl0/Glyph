# Improvement phase 9 · Personal learning

Say **enable learning** and confirm to opt in. Voice and typed requests use the same controls. Glyph learns only after every step of a personal command verifies. Background triggers, failed plans and conditional runs are excluded.

- **Open my usual app**, **open my usual apps** and **play my usual music** use the most frequent single app, grouped launch and music request. Recent use breaks ties.
- **Remember my work applications are Firefox and Discord** saves a reviewed routine. Say **open my work applications** to run it. Explicit definitions work with learning off.
- After two verified uses of the same reviewed speech correction, Glyph offers to remember that exact phrase. Manage accepted corrections through History → Teach.
- After three verified runs of the same eligible multi-step command or launch group, Glyph offers to save **my usual setup** if that name is free. Suggestions do nothing without confirmation.

The worker stores up to 40 entries per category in `%LOCALAPPDATA%\DesktopAssistant\learning.json`. This includes app IDs, music queries, eligible sequences and repeated recognition mistakes. It also saves recent app names, last closed app, last group, setting type and music request for follow-ups across restarts. Window handles, audio, dictation and full history stay out of this file.

**Clear history** resets follow-up context. **Disable learning** or **forget learned preferences** clears the counts and context and turns off learning. Separately approved routines and corrections remain available.

Implementation uses the existing versioned JSON writer and Session. Bounded usage counts draw on [zoxide](https://github.com/ajeetdsouza/zoxide/wiki/Algorithm). Explicit phrase matching follows the approach in [Espanso](https://github.com/espanso/espanso/blob/dev/espanso-match/src/lib.rs). No training or remote service is involved.
