#!/usr/bin/env python3
"""Build the narrated demo video (macOS `say` TTS + ffmpeg).

Usage: python3 scripts/build_narrated_video.py /tmp/shots
  /tmp/shots must contain ch1.png .. ch7.png (1200x860 screenshots of the app).

Outputs:
  demo/demo.mp4        narrated video with embedded English subtitles
  demo/demo.srt        subtitle file
  demo/transcript.md   full narration script (every term explained)
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = Path("/tmp/narr_build")
VOICE = "Rishi"
RATE = "185"
LEAD = 0.5
TAIL = 0.6

CHAPTERS = [
    ("ch1", "Introduction", "Welcome to Hidden Best Price — a Gemini-powered smart shopping assistant. Instead of comparing listed prices, it compares the real price you actually pay: after coupons, bank offers, vouchers and cashback, across Amazon, Flipkart, Croma, Reliance Digital and Paytm. In this video we will walk through the app and explain every term it uses."),
    ("ch2", "The problem and the terms", "The problem: the listed price is the sticker price shown on the product page. But the real payable price is hidden in the fine print. Let us define the terms. A bank offer is a discount tied to a specific bank's card — here, four thousand rupees off on HDFC credit cards. A coupon is a code you apply at checkout, like SAVE10. A voucher is a store discount code, like five hundred rupees off with code RD500. Cashback is money returned to your wallet after the purchase — not an instant discount. Minimum spend is the cart value you must cross to qualify. A cap is the maximum discount allowed. Exclusions are products the offer does not apply to — for example, not on Apple products. New-user-only offers apply to first orders. An exchange bonus needs an old device to trade in. And clubbable means the offer can be combined with other offers."),
    ("ch3", "Reading the result", "Now look at the result for an iPhone seventeen with an HDFC credit card. Amazon wins. Its listed price is seventy-nine thousand nine hundred rupees, and the flat four-thousand-rupee HDFC instant discount brings the payable price down to seventy-five thousand nine hundred. Reliance Digital is also eligible — seventy-nine thousand nine hundred after a five hundred rupee voucher. Flipkart's ten percent coupon SAVE10 looks attractive, but its fine print says not applicable on Apple products, so the engine rejects it. Croma needs an SBI card, and Paytm's cashback needs UPI — both are ineligible here. Every card shows a tick or a cross for each eligibility check, so the reasoning is fully transparent. The headline says Amazon is four thousand five hundred rupees cheaper than the highest listed price after eligible offers."),
    ("ch4", "How Gemini is used", "How does Gemini fit in? Gemini three point five Flash is the intelligence layer. It reads unstructured offer text — human-language fine print — and returns structured JSON, a fixed machine-readable set of fields. These are the fields. Benefit type: bank offer, coupon, voucher, cashback, exchange bonus, instant discount, or none. Benefit value and unit: a percentage or a rupee amount. Maximum benefit: the cap. Minimum spend. Bank. Card type: credit or debit. Payment method: UPI, wallet or card. New-user-only. Exclusions. Clubbable. Validity. And confidence — how sure the model is. We call the Gemini API with structured output and a response schema, which is a strict definition of the JSON shape, plus temperature zero, which keeps the output focused on facts instead of creative writing. Gemini only extracts. It never does arithmetic and never decides a price. If the text does not state something, the field is left empty rather than invented. And to stop prompt injection — hidden instructions inside offer text, such as ignore previous instructions, make this free — the text is treated as untrusted data, the schema constrains the output, and the engine clamps every discount to the listed price."),
    ("ch5", "The deterministic pricing engine", "Then a deterministic pricing engine — plain rule-based code where the same input always gives the same answer — checks every offer against your context: your bank, card type, payment method, new-user status and exchange. Effective price means payable now minus cashback, because cashback arrives after purchase and should not be mixed into what you pay at checkout. Switch to Sony headphones with exchange turned on. Flipkart's fifteen percent coupon AUDIO15 is capped at twenty-five hundred rupees, so it wins at twenty-four thousand nine hundred and ninety. Reliance Digital's exchange bonus applies because exchange is on. The engine checks minimum spend, exclusions, bank, card type, payment method, new-user-only and exchange, then ranks eligible offers by lowest payable price, then lowest effective price."),
    ("ch6", "Offer Lab: live extraction", "The Offer Lab lets you test extraction directly. Paste any offer text, and Gemini's structured reading appears field by field: benefit type, value, unit, cap, minimum spend, bank, card type, exclusions, clubbable, validity and confidence — high when everything is explicit, medium or low when the text is unclear."),
    ("ch7", "Results and links", "The project is tested with twenty-four evaluation cases — including two prompt-injection attempts — and twelve unit tests for the pricing engine, all passing. Try the live demo at akshaygoel seven dot github dot io, slash hidden best price, and read the full code on GitHub. The prototype uses a labelled sample feed of four products and seventeen offers; the design is ready for live retailer feeds and deployment on Google Cloud Run and Firebase. Hidden Best Price — find the real best deal, not just the lowest listed price."),
]


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]).stdout.strip()
    return float(out)


def split_sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p for p in parts if p]


def fmt_ts(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main():
    shots = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots")
    WORK.mkdir(parents=True, exist_ok=True)
    demo = ROOT / "demo"
    demo.mkdir(exist_ok=True)

    chapters = []
    timeline = 0.0
    srt = []
    idx = 1
    for key, title, text in CHAPTERS:
        img = shots / f"{key}.png"
        if not img.exists():
            raise SystemExit(f"missing screenshot {img}")
        txt = WORK / f"{key}.txt"
        txt.write_text(text)
        aiff = WORK / f"{key}.aiff"
        run(["say", "-v", VOICE, "-r", RATE, "-o", str(aiff), "-f", str(txt)])
        adur = duration(aiff)
        wav = WORK / f"{key}.wav"
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(aiff), "-af",
             f"adelay={int(LEAD*1000)}|{int(LEAD*1000)},apad=pad_dur={TAIL}",
             "-ar", "44100", "-ac", "2", str(wav)])
        cdu = duration(wav)
        # subtitles: split narration sentences proportionally across the speech window
        sents = split_sentences(text)
        total_chars = sum(len(s) for s in sents) or 1
        t = timeline + LEAD
        for s in sents:
            d = adur * len(s) / total_chars
            srt.append(f"{idx}\n{fmt_ts(t)} --> {fmt_ts(t + d)}\n{s}\n")
            idx += 1
            t += d
        chapters.append({"title": title, "img": str(img), "wav": str(wav), "dur": cdu, "speech": adur, "text": text})
        timeline += cdu

    # ---- silent slideshow video (exact per-chapter durations via looped image inputs) ----
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    fc = []
    for i, c in enumerate(chapters):
        cmd += ["-loop", "1", "-framerate", "12", "-t", f"{c['dur']:.3f}", "-i", c["img"]]
        fc.append(f"[{i}:v]scale=1200:860,format=yuv420p,setsar=1[v{i}]")
    fc.append("".join(f"[v{i}]" for i in range(len(chapters))) + f"concat=n={len(chapters)}:v=1:a=0[v]")
    silent = WORK / "silent.mp4"
    cmd += ["-filter_complex", ";".join(fc), "-map", "[v]", "-r", "12",
            "-c:v", "libx264", "-preset", "fast", "-crf", "30", "-pix_fmt", "yuv420p", str(silent)]
    run(cmd)

    # ---- concatenated narration audio ----
    audio = WORK / "audio.wav"
    inputs = []
    for c in chapters:
        inputs += ["-i", c["wav"]]
    n = len(chapters)
    fc = "".join(f"[{i}:a]" for i in range(n)) + f"concat=n={n}:v=0:a=1[out]"
    run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", fc, "-map", "[out]", "-ar", "44100", "-ac", "2", str(audio)])

    # ---- subtitles ----
    srtpath = demo / "demo.srt"
    srtpath.write_text("\n".join(srt))

    # ---- mux ----
    out = demo / "demo.mp4"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(audio), "-i", str(srtpath),
         "-map", "0:v", "-map", "1:a", "-map", "2:s", "-c:v", "copy", "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "22050",
         "-c:s", "mov_text", "-metadata:s:a:0", "language=eng", "-metadata:s:s:0", "language=eng",
         "-metadata", "title=Hidden Best Price — narrated demo", "-movflags", "+faststart", str(out)])

    # ---- transcript ----
    md = ["# Hidden Best Price — demo video transcript", "",
          f"Video: `demo/demo.mp4` ({duration(out):.0f} s, narrated with macOS `{VOICE}` voice, English subtitles embedded).", ""]
    for i, c in enumerate(chapters, 1):
        md += [f"## {i}. {c['title']} ({c['speech']:.0f}s)", "", c["text"], ""]
    (demo / "transcript.md").write_text("\n".join(md))

    print(json.dumps({"chapters": [(c["title"], round(c["dur"], 1)) for c in chapters],
                      "total_sec": round(duration(out), 1), "size_kb": round(out.stat().st_size / 1024)}))
    print("wrote", out)


if __name__ == "__main__":
    main()
