"""Draws the animated SVG diagrams used by the guides in this folder.

    python docs/how-it-works/make_diagrams.py

Standard library only. The slow motion always plays, even when Windows animation effects are off: it is the point of
these pictures. Nothing depends on it, so they also read well as still images.
"""
import math
import textwrap
from html import escape
from pathlib import Path

OUT = Path(__file__).parent / "diagrams"
W = 880
INK, MUTED, LINE, BLUE, ORANGE, GREEN = "#1d2433", "#566076", "#b9c3d6", "#2f6fed", "#c85f0a", "#1a7d50"
BASE_CSS = f"""
text{{font-family:'Segoe UI',system-ui,-apple-system,Roboto,sans-serif;fill:{INK};font-size:14px}}
.h{{font-size:19px;font-weight:600}} .t{{font-size:15px;font-weight:600}} .m{{fill:{MUTED};font-size:13px}}
.c{{font-family:Consolas,Menlo,monospace;font-size:12.5px}} .w{{fill:#fff;font-weight:600}} .mid{{text-anchor:middle}}
.box{{fill:#fff;stroke:{LINE};stroke-width:1.5}} .data{{fill:#eef1f7}}
.edge{{fill:none;stroke:{BLUE};stroke-width:2.5;stroke-dasharray:7 6;animation:march 1s linear infinite}}
@keyframes march{{to{{stroke-dashoffset:-13}}}}
"""


def text(x, y, value, cls="", **attrs):
    extra = "".join(f' {k}="{v}"' for k, v in attrs.items())
    return f'<text x="{x}" y="{y}" class="{cls}"{extra}>{escape(value)}</text>'


def lines(x, y, value, chars, cls="", gap=18):
    return "".join(text(x, y + i * gap, part, cls) for i, part in enumerate(textwrap.wrap(value, chars)))


def rect(x, y, w, h, cls="box", r=9, **attrs):
    extra = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" class="{cls}"{extra}/>'


def save(name, title, height, body, css=""):
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" width="{W}" height="{height}" role="img" '
        f'aria-label="{escape(title)}"><style>{BASE_CSS}{css}</style>'
        '<defs><marker id="a" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="11" markerHeight="11" '
        f'markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L10 5L0 10z" fill="{BLUE}"/></marker></defs>'
        + rect(1, 1, W - 2, height - 2, "", 14, fill="#f7f8fb", stroke="#dbe1ec")
        + text(28, 38, title, "h") + body + "</svg>\n", encoding="utf-8")


def lit_css(n, seconds):
    """Step i of n is highlighted during its share of the loop (delay set per element by `lit`)."""
    on, share = f"fill:#dfeaff;stroke:{BLUE};stroke-width:2.5", 100 / n
    return (f"@keyframes lit{{0%,{share - 1:.1f}%{{{on}}}{share + 1:.1f}%,99%{{fill:#fff;stroke:{LINE}}}100%{{{on}}}}}"
            f".lit{{animation:lit {n * seconds}s linear infinite}}")


def lit(i, n, seconds):
    return f"animation-delay:{(i - n) * seconds}s"


def ball(ys, x, seconds):
    n, keys = len(ys), ""
    for i, y in enumerate(ys):
        keys += f"{100 * i / n:.1f}%,{100 * (i + .8) / n:.1f}%{{transform:translateY({y - ys[0]}px)}}"
    return (f'<circle cx="{x}" cy="{ys[0]}" r="19" fill="none" stroke="{ORANGE}" stroke-width="4" class="ball"/>',
            f"@keyframes ball{{{keys}}}.ball{{animation:ball {n * seconds}s ease-in-out infinite}}")


def flow(name, title, steps, seconds=3):
    """steps: (title, plain explanation, example of the data at that point)"""
    n, y, body, ys = len(steps), 88, "", []
    for i, (head, plain, data) in enumerate(steps):
        rows = max(len(textwrap.wrap(plain, 68)), 1)
        data_rows = [part for row in data.split("\n") for part in textwrap.wrap(row, 35)]
        h = max(46 + rows * 18, 24 + len(data_rows) * 18)
        ys.append(y + h / 2)
        body += rect(82, y, 470, h, "box lit", style=lit(i, n, seconds))
        body += text(98, y + 26, head, "t") + lines(98, y + 47, plain, 68, "m")
        body += rect(572, y, 280, h, "data")
        top = y + h / 2 - (len(data_rows) - 1) * 9 + 4
        body += "".join(text(586, top + j * 18, row, "c") for j, row in enumerate(data_rows))
        y += h + 16
    dot, css = ball(ys, 46, seconds)
    rail = f'<path d="M46 {ys[0]}V{ys[-1]}" stroke="{LINE}" stroke-width="3"/>'
    nums = "".join(f'<circle cx="46" cy="{v}" r="15" fill="{BLUE}"/>' + text(46, v + 5, str(i), "w mid")
                   for i, v in enumerate(ys, 1))
    heads = text(82, 72, "What happens", "m") + text(572, 72, "What the data looks like now (example)", "m")
    save(name, title, y + 10, heads + rail + nums + dot + body, lit_css(n, seconds) + css)


def gates(name, title, start, checks, end, seconds=2.6):
    """A chain of checks. checks: (question, answer that leaves, where it goes, answer that continues)"""
    n, y = len(checks) + 2, 60
    body = rect(60, y, 420, 48, "box lit", style=lit(0, n, seconds)) + text(270, y + 30, start, "t mid")
    y += 48
    down = "Start"
    for i, (question, leave, result, stay) in enumerate(checks, 1):
        body += f'<path d="M270 {y}V{y + 34}" class="edge" marker-end="url(#a)"/>'
        if down != "Start":
            body += text(282, y + 22, down, "m")
        y += 36
        rows = textwrap.wrap(question, 52)
        h = 30 + 19 * len(rows)
        mid = y + h / 2
        body += rect(60, y, 420, h, "box lit", 26, style=lit(i, n, seconds))
        body += "".join(text(270, y + 29 + j * 19, row, "mid") for j, row in enumerate(rows))
        body += f'<path d="M480 {mid}H566" class="edge" marker-end="url(#a)"/>' + text(505, mid - 8, leave, "m")
        out = textwrap.wrap(result, 38)
        body += rect(570, y, 282, h, "data")
        body += "".join(text(584, mid + 5 - (len(out) - 1) * 9 + j * 18, row, "m") for j, row in enumerate(out))
        y += h
        down = stay
    body += f'<path d="M270 {y}V{y + 34}" class="edge" marker-end="url(#a)"/>' + text(282, y + 22, down, "m")
    y += 36
    body += rect(60, y, 420, 48, "box lit", style=lit(n - 1, n, seconds)) + text(270, y + 30, end, "t mid", style=f"fill:{GREEN}")
    save(name, title, y + 72, body, lit_css(n, seconds))


def graph(name, title, height, nodes, edges):
    """nodes: (x, y, w, title, subtitle); edges: (svg path, label, label x, label y)"""
    n, seconds = len(nodes), 2
    body = "".join(f'<path d="{d}" class="edge" marker-end="url(#a)"/>' + (text(x, y, label, "m") if label else "")
                   for d, label, x, y in edges)
    for i, (x, y, w, head, sub) in enumerate(nodes):
        body += rect(x, y, w, 72, "box lit", style=lit(i, n, seconds))
        body += text(x + w / 2, y + 30, head, "t mid") + text(x + w / 2, y + 52, sub, "m mid")
    save(name, title, height, body, lit_css(n, seconds))


def sweep_css(distance, seconds, name="sweep"):
    return (f"@keyframes {name}{{0%{{transform:translateX(0)}}85%,100%{{transform:translateX({distance}px)}}}}"
            f".{name}{{animation:{name} {seconds}s linear infinite}}")


def sampling():
    x0, y0, n, gap = 50, 165, 49, 16

    def wave(t):
        return 62 * math.sin(t * .42) * math.sin(t * .13 + .35)
    points = " ".join(f"{x0 + t / 8 * gap:.1f},{y0 - wave(t / 8):.1f}" for t in range((n - 1) * 8 + 1))
    body = f'<path d="M{x0} {y0}H{x0 + (n - 1) * gap}" stroke="{LINE}" stroke-width="1.5"/>'
    for i in range(n):
        x, y = x0 + i * gap, y0 - wave(i)
        body += f'<path d="M{x} {y0}V{y:.1f}" stroke="{BLUE}" stroke-width="2"/><circle cx="{x}" cy="{y:.1f}" r="4" fill="{BLUE}"/>'
    body += f'<polyline points="{points}" fill="none" stroke="{MUTED}" stroke-width="1.5" opacity=".6"/>'
    body += f'<path d="M{x0} 78V252" stroke="{ORANGE}" stroke-width="3" class="sweep"/>'
    body += text(50, 284, "The curve is the sound moving the air. Each blue dot is one measurement, saved as one number.")
    numbers = "   ".join(f"{wave(i) / 75:+.2f}" for i in range(4, 15))
    body += rect(50, 302, 770, 38, "data") + text(66, 326, numbers + "   ...", "c")
    body += text(50, 366, "The app keeps 16,000 of these numbers for every second of sound (far more than drawn here).", "m")
    save("sound-to-numbers", "How sound becomes numbers", 388, body, sweep_css((n - 1) * gap, 9))


def vad():
    # Same rules as app/audio/vad.py: start at 0.5, keep at 0.35, end after 21 quiet windows, 9 windows of pre-roll
    x0, gap, base, tall, n, start, last = 56, 12, 300, 170, 64, 12, 34
    dip, stop = range(22, 26), last + 21
    body = rect(x0 + 4 * gap - 2, 84, (stop - 4 + 1) * gap, 222, "", 6, fill="#e8f5ee", stroke=GREEN)
    body += text(x0 + 4 * gap + 8, 104, "Collected as one sentence", "m")
    for i in range(n):
        speaking = start <= i <= last and i not in dip
        p = .72 + .2 * math.sin(i * 1.7) if speaking else .10 + .07 * math.sin(i * 2.3)
        if i in dip:
            p = .22
        body += rect(x0 + i * gap, round(base - p * tall, 1), 8, round(p * tall, 1), "", 2, fill=BLUE if speaking else "#9aa6bd")
    for level, label in ((.5, "0.50 starts a sentence"), (.35, "0.35 keeps it going")):
        y = base - level * tall
        body += f'<path d="M{x0} {y}H{x0 + n * gap}" stroke="{ORANGE}" stroke-width="1.5" stroke-dasharray="4 4"/>'
        body += text(x0 + 44 * gap, y - 5, label, "m")
    body += f'<path d="M{x0} {base}H{x0 + n * gap}" stroke="{INK}" stroke-width="1.5"/>'
    marks = ((start, "Speech starts", "start"), (24, "Short breath: ignored", "start"), (stop, "0.7 s of quiet: done", "middle"))
    for i, label, anchor in marks:
        x = x0 + i * gap + 4
        body += f'<path d="M{x} {base + 4}V{base + 18}" stroke="{INK}" stroke-width="1.5"/>'
        body += text(x, base + 34, label, "", **{"text-anchor": "middle"})
    body += f'<path d="M{x0} 78V{base + 6}" stroke="{ORANGE}" stroke-width="3" class="sweep"/>'
    body += text(28, 372, "Each bar is 32 thousandths of a second. Taller means the model is more sure that it hears a voice.", "m")
    save("voice-detection-timeline", "Finding where a sentence starts and ends", 394, body, sweep_css(n * gap, 10))


def spectrogram():
    x0, y0, cols, rows, cw, ch = 96, 76, 56, 18, 13, 11
    body = ""
    for c in range(cols):
        loud = max(0, math.sin(c * .33)) ** .5 * (0 if 25 <= c <= 29 else 1)
        for r in range(rows):
            tone = max(math.exp(-((r - center - 1.8 * math.sin(c * .21 + center)) ** 2) / 2.2) for center in (2.5, 7, 12))
            v = loud * tone * (1 - r / 32)
            shade = [round(a + (b - a) * v) for a, b in ((228, 24), (234, 66), (246, 180))]
            body += f'<rect x="{x0 + c * cw}" y="{y0 + (rows - 1 - r) * ch}" width="{cw - 1}" height="{ch - 1}" fill="rgb({shade[0]},{shade[1]},{shade[2]})"/>'
    w, h = cols * cw, rows * ch
    body += f'<defs><clipPath id="k"><rect x="{x0}" y="{y0}" width="{w}" height="{h}"/></clipPath></defs>'
    body += f'<g clip-path="url(#k)"><rect x="{x0}" y="{y0}" width="{w}" height="{h}" fill="#f7f8fb" class="cover sweep"/></g>'
    body += text(28, y0 + 14, "High") + text(28, y0 + 30, "pitch") + text(28, y0 + h - 18, "Low") + text(28, y0 + h - 2, "pitch")
    body += text(x0, y0 + h + 24, "Time goes this way  \u2192") + text(x0, y0 + h + 48, "Dark = loud at that pitch. Pale = quiet. "
                 "Each speech sound leaves its own pattern, a bit like a fingerprint.", "m")
    save("sound-picture", "The sound picture that the speech model looks at", y0 + h + 70, body,
         ".cover{opacity:0}@keyframes show{0%,100%{opacity:1}}" + sweep_css(w, 9)
         + ".cover.sweep{animation:sweep 9s linear infinite,show 9s linear infinite}")


def next_word(name, title, given, frames, note):
    """frames: (text so far, [(candidate, percent), ...]); the first candidate is the one picked."""
    n, seconds, body = len(frames), 3, text(28, 74, given, "m")
    share = 100 / n
    for i, (so_far, options) in enumerate(frames):
        g = rect(28, 92, 824, 50, "box") + text(46, 123, so_far + " \u258d", "t")
        g += text(28, 176, "How likely is each next piece?", "m")
        for j, (word, percent) in enumerate(options):
            y = 192 + j * 38
            color = BLUE if j == 0 else "#9aa6bd"
            g += text(200, y + 19, word, "t" if j == 0 else "", **{"text-anchor": "end"})
            g += rect(216, y, max(4, percent * 3.6), 27, "", 5, fill=color) + text(226 + percent * 3.6, y + 19, f"{percent}%")
            if j == 0:
                g += text(270 + percent * 3.6, y + 19, "\u2190 picked, then added to the text above", "m")
        body += f'<g class="frame" opacity="{int(i == n - 1)}" style="{lit(i, n, seconds)}">{g}</g>'
    body += text(28, 326, note, "m")
    save(name, title, 348, body, f"@keyframes frame{{0%,{share - .1:.1f}%{{opacity:1}}{share:.1f}%,99.9%{{opacity:0}}100%{{opacity:1}}}}"
         f".frame{{animation:frame {n * seconds}s linear infinite}}")


def attention():
    words = [("The", 0), ("server", .95), ("crashed", .45), ("because", .12), ("it", None), ("ran", 0), ("out", 0), ("of", 0), ("memory", 0)]
    x, centers = 60, []
    body = ""
    for word, _ in words:
        w = 30 + len(word) * 9
        centers.append(x + w / 2)
        special = word == "it"
        body += rect(x, 200, w, 40, "box", **({"style": f"fill:#dfeaff;stroke:{BLUE}"} if special else {})) + text(x + w / 2, 225, word, "t mid")
        x += w + 12
    target, arcs = centers[4], ""
    for i, ((_, weight), c) in enumerate(zip(words, centers)):
        if weight:
            top = 200 - 40 - abs(target - c) * .32
            arcs += (f'<path d="M{target} 198Q{(target + c) / 2} {top - 40:.0f} {c} 198" fill="none" stroke="{BLUE}" '
                     f'stroke-width="{1 + weight * 8:.1f}" opacity="{.25 + weight * .7:.2f}" class="pulse" style="animation-delay:{-i * .3}s"/>')
    body = arcs + body + text(28, 278, "To understand \u201cit\u201d, the model looks back at the earlier words and decides how much each one matters.")
    body += text(28, 300, "The thickest line goes to \u201cserver\u201d: so \u201cit\u201d means the server. (Example strengths, to show the idea.)", "m")
    save("attention", "Attention: how a model works out what a word refers to", 322, body,
         "@keyframes pulse{50%{opacity:.12}}.pulse{animation:pulse 3.6s ease-in-out infinite}")


def meaning_map():
    groups = [("Work on the payments system", 610, 150, [(-46, 12), (-12, -20), (22, 14), (52, -8)]),
              ("Holiday rules", 300, 130, [(-26, 8), (6, -12), (32, 14)]), ("Education", 420, 300, [(-28, 0), (8, 14), (30, -12)]),
              ("Office address", 750, 300, [(-14, 6), (18, -8)])]
    qx, qy = 602, 186
    body = rect(240, 64, 612, 290, "box")
    for dx, dy in groups[0][3]:
        body += f'<path d="M{qx} {qy}L{610 + dx} {150 + dy}" stroke="{ORANGE}" stroke-width="2.5" class="link"/>'
    for label, gx, gy, dots in groups:
        body += "".join(f'<circle cx="{gx + dx}" cy="{gy + dy}" r="7" fill="{BLUE}"/>' for dx, dy in dots)
        body += text(gx, gy - 34, label, "m mid")
    body += f'<circle cx="{qx}" cy="{qy}" r="10" fill="{ORANGE}" class="q"/>'
    body += lines(28, 92, "Question: \u201cTell me about a payment project you did\u201d", 25, "t", 21)
    body += f'<circle cx="38" cy="196" r="7" fill="{BLUE}"/>' + text(54, 201, "a passage from your files")
    body += f'<circle cx="38" cy="226" r="9" fill="{ORANGE}"/>' + text(54, 231, "the question")
    body += lines(28, 270, "The question lands near text with a similar meaning, even when the words differ.", 29, "m")
    save("meaning-map", "Search by meaning: close together = similar meaning", 376, body,
         f"@keyframes q{{0%,10%{{transform:translate(-330px,120px)}}45%,100%{{transform:none}}}}.q{{animation:q 7s ease-in-out infinite}}"
         "@keyframes link{0%,45%{opacity:0}55%,100%{opacity:1}}.link{animation:link 7s linear infinite}")


def hidden_window():
    def screen(x, y, label, assistant):
        s = rect(x, y, 270, 150, "", 8, fill=INK) + rect(x + 8, y + 8, 254, 134, "", 4, fill="#dfe6f3")
        s += rect(x + 24, y + 24, 150, 100, "box", 4) + text(x + 99, y + 80, "Your slides", "mid")
        if assistant:
            s += rect(x + 160, y + 20, 92, 78, "", 6, fill=BLUE)
            s += text(x + 206, y + 64, "Assistant", "w mid")
        return s + text(x + 135, y + 174, label, "t mid")
    body = rect(28, 90, 190, 60) + text(123, 126, "Your slides", "t mid")
    body += rect(28, 200, 190, 76, "", 9, fill=BLUE) + text(123, 232, "Assistant window", "w mid") + text(123, 255, "marked \u201cdo not capture\u201d", "w mid", style="font-size:12px")
    body += rect(300, 130, 190, 96) + text(395, 166, "Windows", "t mid") + text(395, 188, "puts all windows", "m mid") + text(395, 206, "together", "m mid")
    for d in ("M218 120C258 120 258 160 296 160", "M218 238C258 238 258 200 296 200", "M490 160C530 160 530 135 566 135", "M490 200C530 200 530 325 566 325"):
        body += f'<path d="{d}" class="edge" marker-end="url(#a)"/>'
    body += screen(572, 58, "Your monitor: you see both", True) + screen(572, 250, "Zoom's copy: slides only", False)
    body += lines(300, 330, "When Zoom asks for a copy, Windows leaves the marked window out.", 30, "m")
    save("hidden-window", "One desktop, two different pictures", 446, body)


def main():
    graph("overview", "The whole app at a glance", 440, [
        (28, 64, 180, "Your microphone", "labelled \u201cYou\u201d"), (28, 168, 180, "Speaker sound", "labelled \u201cMeeting\u201d"),
        (258, 116, 170, "Voice detector", "is someone talking?"), (478, 116, 170, "Speech to text", "sound \u2192 words"),
        (684, 116, 160, "Transcript", "the written lines"), (684, 238, 160, "Question finder", "is it a question?"),
        (478, 238, 170, "Document search", "finds your facts"), (258, 238, 170, "AI model", "writes the answer"),
        (28, 272, 180, "Assistant window", "you read it here"), (684, 346, 160, "Meeting history", "saved on your PC")],
        [("M208 100H232V140H254", "", 0, 0), ("M208 204H232V168H254", "", 0, 0), ("M428 152H474", "", 0, 0), ("M648 152H680", "", 0, 0),
         ("M764 188V234", "", 0, 0), ("M684 274H652", "", 0, 0), ("M478 274H432", "", 0, 0), ("M258 288H212", "", 0, 0),
         ("M844 152H862V382H848", "", 0, 0), ("M343 310V382H680", "answers are saved too", 440, 374)])
    sampling()
    flow("audio-capture-flow", "From sound in the room to clean numbers", [
        ("Sound arrives", "Your voice reaches the microphone. The other people's voices are on their way to your speaker.", "sound waves"),
        ("Windows shares both sounds", "The app listens to the microphone, and to a copy of what the speaker is playing (called loopback).", "mic: You\nloopback: Meeting"),
        ("Handed over in small pieces", "Windows passes the app a new piece ten times every second.", "0.1 s of sound,\ne.g. 48,000 numbers/s, 2 channels"),
        ("Left and right are averaged", "Stereo sound has two channels. The app averages them into one.", "2 channels \u2192 1 channel"),
        ("Fewer numbers per second", "The sound is resampled to the rate the voice models expect. Speech stays clear.", "48,000 \u2192 16,000 numbers/s"),
        ("Put in a waiting line", "The piece joins a queue, labelled with its source, so listening never waits for the slower AI work.", "(\"mic\", 1,600 numbers)")])
    vad()
    flow("voice-detection-flow", "How the voice detector handles each tiny slice", [
        ("Cut a tiny slice", "The sound is cut into slices of 512 numbers. That is 32 thousandths of a second.", "[0.01, 0.04, -0.02, ...]\n512 numbers"),
        ("Add the end of the last slice", "64 numbers from just before are added, so the model never starts mid-sound.", "64 + 512 = 576 numbers"),
        ("Look for voice patterns", "A small neural network compares the slice with patterns it learned from many recordings of speech and noise.", "voice-like patterns: strong\nkeyboard noise: weak"),
        ("Use its short memory", "The model carries notes from slice to slice, so it knows what it was hearing a moment ago.", "256 memory numbers,\nupdated for every slice"),
        ("Give one score", "The result is one number from 0 (surely no voice) to 1 (surely a voice).", "0.93"),
        ("Apply simple rules", "Ordinary code, not AI, uses the scores to decide where a sentence starts and ends.", "0.93 \u2265 0.50 \u2192 sentence starts")])
    gates("voice-detection-rules", "The rules applied to every slice while a sentence is being collected", "A slice gets its voice score", [
        ("Has the voice been gone for about 0.7 seconds?", "Yes", "Close the sentence, write final text", "No"),
        ("Has the sentence reached 20 seconds?", "Yes", "Close it anyway, start another", "No"),
        ("Have about 1.5 seconds passed since the last preview?", "Yes", "Send a quick preview, keep listening", "No")],
        "Keep collecting: wait for the next slice")
    spectrogram()
    flow("speech-to-text-flow", "What happens inside the speech model (Whisper)", [
        ("One sentence of sound arrives", "The voice detector has already removed the long silences.", "3 seconds =\n48,000 numbers"),
        ("Fill up to 30 seconds", "The model always looks at 30 seconds, so the rest is filled with silence.", "3 s speech + 27 s silence"),
        ("Draw a sound picture", "The app measures how loud each pitch is, 100 times a second. This picture is called a spectrogram.", "128 pitches \u00d7 3,000 moments"),
        ("The encoder understands the sound", "32 layers study the picture. Each layer adds context, from raw sounds towards whole words.", "1,500 lists of numbers\n(\u201cwhat was heard, and when\u201d)"),
        ("Choose the language", "On Auto, the model scores the languages. The app takes the higher of English and Telugu.", "en 0.97   te 0.01\n\u2192 English"),
        ("The decoder writes the text", "It guesses the next small piece of text, adds it, and repeats until it predicts \u201cend\u201d.", "What \u2192 is \u2192 your \u2192 notice \u2192\nperiod \u2192 ? \u2192 END"),
        ("Drop text made from silence", "If the model thinks nobody spoke and is unsure of its words, the text is thrown away.", "no speech: 2% \u2192 keep it"),
        ("Show and share the line", "The line goes to the window, the question finder and the history.", "Meeting: What is your\nnotice period?")])
    next_word("speech-next-word", "The speech model writes one piece at a time", "The model has listened to: \u201cWhat is your notice period?\u201d", [
        ("What", [("is", 91), ("was", 6), ("if", 1)]), ("What is", [("your", 88), ("you're", 7), ("the", 3)]),
        ("What is your", [("notice", 84), ("note", 9), ("noticed", 4)]), ("What is your notice", [("period", 95), ("peered", 2), ("board", 1)])],
        "Example percentages. Similar-sounding words compete, and the words so far help to choose the right one.")
    gates("question-detection-flow", "Is this line a question worth answering?", "A finished line of text arrives", [
        ("Is this speaker's side being checked?", "No", "Stop: set to \u201cMeeting only\u201d", "Yes"),
        ("Is it only small talk, like \u201cCan you hear me?\u201d", "Yes", "Stop: no answer is needed", "No"),
        ("Does it contain a Telugu question word? (skips the two checks below)", "Yes", "It is a question: go to \u201csame question\u201d", "No"),
        ("Without a tag like \u201c, okay?\u201d, is it shorter than 3 words?", "Yes", "Stop: too short to answer", "No"),
        ("Does it end in \u201c?\u201d, or start like \u201chow does\u201d, \u201cexplain\u201d, \u201ccan you\u201d?", "No", "Stop: it is a statement", "Yes"),
        ("Was the same question heard in the last 60 seconds?", "Yes", "Stop: it is a repeat", "No"),
        ("Did the other side ask a question under 4 seconds ago?", "Yes", "Stop: probably an echo", "No")],
        "Show the question and start an answer")
    flow("ai-answer-flow", "From a question to an answer on screen", [
        ("A question is found", "It is listed in the window. Any answer still being written is cancelled.", "\u201cHow do you handle failed payments?\u201d"),
        ("Search your documents", "The best matching passages are found on your PC, if you have added files.", "[1] resume.pdf, page 2\n[2] design.docx"),
        ("Gather the background", "The app collects your \u201cAbout me\u201d text, the earlier summary and the recent conversation.", "about me + summary +\nrecent transcript"),
        ("Write the instructions", "Fixed rules are added: be short, sound natural, never invent facts, name the source.", "\u201c2-4 bullet points,\nunder 70 words...\u201d"),
        ("Send it to the AI service", "Everything goes as one message to the service you chose: Gemini, OpenAI, Ollama or another.", "one encrypted request\n(Ollama stays on your PC)"),
        ("Receive it piece by piece", "The answer is streamed. You can start reading before it is finished.", "We | retry | each | payment..."),
        ("Refresh the window", "The text on screen is updated at most ten times a second.", "\u2022 We retry each payment\n  5 times [2]"),
        ("Add sources and save", "Only the passages the answer really used are listed. The answer joins the meeting history.", "Sources: [2] design.docx")])
    flow("language-model-flow", "What happens inside the AI model", [
        ("Cut the text into tokens", "A token is a word or a piece of a word.", "How | do | you | handle |\nfailed | pay | ments | ?"),
        ("Turn tokens into numbers", "Each token is swapped for a long list of numbers that stands for its meaning.", "\u201cfailed\u201d \u2192\n[0.21, -0.77, 0.05, ...]"),
        ("Let the tokens look at each other", "This is attention. Each token collects meaning from the ones that matter to it.", "\u201cfailed\u201d + \u201cpayments\u201d =\na payment problem"),
        ("Repeat through many layers", "Each layer builds on the last: first grammar, then meaning, then what the question wants.", "layer 1 \u2192 layer 2 \u2192 ...\n\u2192 last layer"),
        ("Score every possible next token", "The model gives each token it knows a chance of coming next.", "retry 62%\nlog 17%\ncheck 9%"),
        ("Pick one and go again", "The chosen token is added to the text, and steps 3 to 6 run again until the answer is complete.", "\u201cWe retry\u201d \u2192 \u201cWe retry each\u201d")])
    next_word("answer-next-word", "The AI model writes its answer one piece at a time", "Question: \u201cHow do you handle failed payments?\u201d", [
        ("We", [("retry", 62), ("log", 17), ("check", 9)]), ("We retry", [("each", 48), ("them", 27), ("the", 14)]),
        ("We retry each", [("payment", 81), ("one", 11), ("request", 5)]), ("We retry each payment", [("5", 74), ("with", 13), ("a", 6)])],
        "Example percentages. \u201c5\u201d wins because your design.docx, included in the message, says so.")
    attention()
    flow("add-document-flow", "Adding a document", [
        ("Check for a duplicate", "The app makes a fingerprint of the file. The same file is not added twice.", "sha256: 9f2c4a..."),
        ("Read the text", "Text is taken from each page or slide, including speaker notes. Text inside images is not read.", "page 1: \u201cWork history...\u201d\npage 2: \u201cPayments...\u201d"),
        ("Cut it into passages", "Each passage is about 400 characters. Long paragraphs overlap a little, so a sentence cut at an edge is whole in one of them.", "2 pages \u2192 14 passages"),
        ("Turn each passage into numbers", "A small AI model on your PC gives each passage 384 numbers that describe its meaning.", "[0.03, -0.05, 0.08, ...]\n384 numbers"),
        ("Save everything", "Text, page number and numbers go into one database file on your PC.", "knowledge.db")])
    flow("search-document-flow", "Finding the right passage for a question", [
        ("Turn the question into numbers", "The same model gives the question its own 384 numbers.", "\u201cTell me about a payment\nproject\u201d \u2192 [0.04, -0.06, ...]"),
        ("Compare with every passage", "One multiplication per passage gives a closeness score. Higher means more alike.", "passage 7: 0.88\npassage 2: 0.84\npassage 9: 0.77"),
        ("Keep the best four", "Passages scoring under 0.80 are dropped, even if fewer than four remain.", "7 \u2713  2 \u2713  9 \u2717"),
        ("Give them to the AI model", "The passages are numbered and put in the message, with file and page names.", "[1] (resume.pdf, page 2) ..."),
        ("Show the real sources", "The app looks for [1] or [2] in the answer and lists only those files.", "Sources: [1] resume.pdf,\npage 2")])
    meaning_map()
    flow("meeting-history-flow", "Saving a meeting and writing its summary", [
        ("Someone speaks", "The first finished line creates the meeting. A silent session leaves nothing behind.", "Meeting 24 Dec 2026 10:00"),
        ("Each line is saved at once", "If the PC crashes, you lose at most the line being spoken.", "10:02 Meeting: Shall we\nship on Friday?"),
        ("Answers are saved too", "Each finished AI answer is stored next to its question.", "question + answer + time"),
        ("You click Stop", "The meeting is closed, and the notes you typed are saved with it.", "notes: \u201cAsk about budget\u201d"),
        ("The AI writes the summary", "The transcript and your notes are sent to your AI service, with a fixed layout to fill in.", "Summary, Decisions,\nAction items..."),
        ("Read, search, export", "Find it later by any word, or export it as PDF or Markdown.", "ship-date-meeting.pdf")])
    hidden_window()
    gates("hidden-window-flow", "What the app checks each time the assistant window appears", "The window is about to be shown", [
        ("Is hiding switched on?", "No", "Status: Off - visible", "Yes"),
        ("Is Windows new enough? (build 19041 or later)", "No", "Status: Unsupported", "Yes"),
        ("Did Windows accept the \u201cdo not capture\u201d mark?", "No", "Status: Failed, with the reason", "Yes"),
        ("Ask Windows again: is the mark really there?", "No", "Status: Failed", "Yes")], "Status: Excluded")
    flow("shortcuts-flow", "What happens when you press Ctrl+Alt+A", [
        ("At start-up: reserve the keys", "The app asks Windows to reserve each shortcut. If another app has it, it shows as Not active.", "RegisterHotKey\nCtrl+Alt+A \u2192 number 6"),
        ("You press the keys", "This works even while Zoom is the window in front.", "Ctrl + Alt + A"),
        ("Windows spots the match", "It keeps the key press away from Zoom and sends our app a small message.", "WM_HOTKEY, number 6"),
        ("The app looks up the number", "Each number belongs to one action.", "6 \u2192 answer the last\nthing said"),
        ("The action runs", "The last thing said is sent to the AI, just like a detected question.", "AI: thinking...")])


if __name__ == "__main__":
    main()
