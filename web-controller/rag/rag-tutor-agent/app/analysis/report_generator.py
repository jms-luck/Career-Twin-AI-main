def _eye_contact_analysis(pct: float) -> dict:
    if pct >= 80:
        grade, label = "A", "Excellent"
        tips = [
            "Your eye contact is strong — you appear confident and engaged.",
            "Continue maintaining direct eye contact to build rapport.",
        ]
    elif pct >= 60:
        grade, label = "B", "Good"
        tips = [
            "Good eye contact overall. Try to sustain it during key points.",
            "Practice looking directly at the camera when making important statements.",
            "Avoid glancing away when thinking — pause instead.",
        ]
    elif pct >= 40:
        grade, label = "C", "Needs Improvement"
        tips = [
            "Increase your focus on the camera to simulate direct eye contact.",
            "Place a sticky note next to your webcam as a visual anchor.",
            "Practice the 50/70 rule: 50% eye contact while speaking, 70% while listening.",
        ]
    else:
        grade, label = "D", "Poor"
        tips = [
            "You appear to be looking away frequently — this may seem disengaged.",
            "Position your camera at eye level so looking at the screen equals eye contact.",
            "Practice recording 60-second clips with deliberate camera focus.",
            "Try the triangle technique: look between the camera and two points on your screen.",
        ]
    return {"percent": round(pct, 1), "grade": grade, "label": label, "tips": tips}


def _filler_word_analysis(count: int, duration_sec: float, fillers_detail: dict | None = None) -> dict:
    rate = round(count / (duration_sec / 60), 1) if duration_sec > 0 else 0
    if count == 0:
        grade, label = "A", "Excellent"
        tips = ["No filler words detected — your speech sounds clear and purposeful."]
    elif rate < 2:
        grade, label = "A", "Excellent"
        tips = [
            f"Only {count} filler word(s) detected — well below the average.",
            "Keep up the deliberate pausing between thoughts.",
        ]
    elif rate < 5:
        grade, label = "B", "Good"
        tips = [
            f"You used {count} filler word(s) ({rate}/min) — within an acceptable range.",
            "Practice replacing filler words with brief pauses.",
            "Record yourself and count fillers to build awareness.",
        ]
    elif rate < 10:
        grade, label = "C", "Needs Improvement"
        tips = [
            f"You used {count} filler word(s) ({rate}/min) — this can distract listeners.",
            "Slow down your speaking pace to reduce filler reliance.",
            "Prepare key phrases in advance for smoother delivery.",
            "Practice the 'pause and breathe' technique between sentences.",
        ]
    else:
        grade, label = "D", "Poor"
        tips = [
            f"High filler word usage: {count} occurrences ({rate}/min).",
            "Filler words at this frequency significantly undermine credibility.",
            "Practice with a metronome app to control your pacing.",
            "Write out your key points and rehearse them out loud.",
            "Record 2-minute practice sessions daily to track improvement.",
        ]
    detail = fillers_detail or {}
    return {"count": count, "rate_per_min": rate, "grade": grade, "label": label, "tips": tips, "detail": detail}


def _speaking_pace_analysis(wpm: float, duration_sec: float) -> dict:
    if 130 <= wpm <= 160:
        grade, label = "A", "Excellent"
        tips = [
            f"Your pace of {wpm} WPM is ideal for public speaking.",
            "This rate maximizes audience comprehension and engagement.",
        ]
    elif 120 <= wpm <= 170:
        grade, label = "B", "Good"
        tips = [
            f"Your pace of {wpm} WPM is within a comfortable range.",
            "Slight adjustment toward 130–160 WPM would be optimal.",
        ]
    elif wpm < 120:
        grade, label = "C" if wpm >= 80 else "D", "Slow" if wpm >= 80 else "Very Slow"
        tips = [
            f"Your pace of {wpm} WPM is slower than ideal (130–160 WPM).",
            "A slow pace can lose audience attention.",
            "Practice speaking with more energy and momentum.",
            "Use shorter sentences to naturally increase your pace.",
        ]
    else:
        grade, label = "C" if wpm <= 200 else "D", "Fast" if wpm <= 200 else "Very Fast"
        tips = [
            f"Your pace of {wpm} WPM is faster than ideal (130–160 WPM).",
            "Speaking too fast can reduce comprehension.",
            "Add deliberate pauses after key points.",
            "Take a breath between sentences to naturally slow down.",
        ]
    return {
        "wpm": round(wpm, 1),
        "duration_sec": round(duration_sec, 1),
        "grade": grade,
        "label": label,
        "tips": tips,
    }


def _overall_score(eye_grade: str, filler_grade: str, pace_grade: str) -> dict:
    grade_pts = {"A": 4, "B": 3, "C": 2, "D": 1}
    avg = (grade_pts.get(eye_grade, 2) + grade_pts.get(filler_grade, 2) + grade_pts.get(pace_grade, 2)) / 3
    score = round(avg / 4 * 100)
    if score >= 85:
        summary = "Outstanding performance! You demonstrate strong public speaking skills."
    elif score >= 70:
        summary = "Good performance with room for improvement in specific areas."
    elif score >= 50:
        summary = "Fair performance. Focus on the areas highlighted below to improve."
    else:
        summary = "Significant improvement needed. Practice regularly using the tips provided."
    return {"score": score, "summary": summary}


def generate_report(eye_data: dict, speech_data: dict) -> dict:
    eye_pct = eye_data.get("eye_contact_percent", 0)
    filler_count = speech_data.get("filler_count", 0)
    wpm = speech_data.get("words_per_minute", 0)
    transcript = speech_data.get("transcript", "")
    duration = speech_data.get("duration_sec", 0)
    fillers_detail = speech_data.get("fillers_detail", {})

    eye = _eye_contact_analysis(float(eye_pct))
    filler = _filler_word_analysis(filler_count, duration, fillers_detail)
    pace = _speaking_pace_analysis(wpm, duration)
    overall = _overall_score(eye["grade"], filler["grade"], pace["grade"])

    # Keep backward-compatible top-level keys so existing frontend still works
    return {
        "Eye Contact": f"{eye['percent']}%",
        "Filler Words": filler_count,
        "WPM": wpm,
        "Transcript": transcript,
        # Enhanced data
        "overall": overall,
        "eye_contact": eye,
        "filler_words": filler,
        "speaking_pace": pace,
    }
