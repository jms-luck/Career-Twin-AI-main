import { useState, useRef, useCallback, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { TalkingHead } from "@met4citizen/talkinghead";
import Navbar from "../components/Navbar";
import * as api from "../services/interviewService";
import "./MockInterview.css";

/* eslint-disable @typescript-eslint/no-explicit-any */
declare const SpeechSDK: any;

// ── Stage labels ──────────────────────────────────────────────────────────────
const STAGE_LABELS: Record<string, string> = {
  candidate_introduction: "Candidate Introduction",
  resume_project_discussion: "Resume & Project Discussion",
  core_technical_questions: "Core Technical Questions",
  coding_problem_solving: "Coding / Problem Solving",
  system_architecture_discussion: "System / Architecture Discussion",
  scenario_based_questions: "Scenario-Based Questions",
  candidate_questions: "Candidate Questions",
  interview_evaluation: "Interview Evaluation",
  round_end: "Round End",
};

const INTERVIEW_FLOW = [
  "candidate_introduction",
  "resume_project_discussion",
  "core_technical_questions",
  "coding_problem_solving",
  "system_architecture_discussion",
  "scenario_based_questions",
  "candidate_questions",
  "interview_evaluation",
  "round_end",
];

// ── Avaturn model ─────────────────────────────────────────────────────────────
const INTERVIEWER_AVATAR = {
  url: "/avatars/avaturn.glb",
  body: "F" as const,
};

// ── Azure viseme ID → TalkingHead viseme name ─────────────────────────────────
const VISEME_MAP = [
  "sil", "aa", "aa", "O", "E", "RR", "I", "U",
  "O", "O", "O", "I", "kk", "RR", "nn", "SS",
  "CH", "TH", "FF", "DD", "kk", "PP",
];

// ── Azure TTS voices ──────────────────────────────────────────────────────────
interface LangVoice {
  lang: string;
  voice: string;
  supportsStyles: boolean;
}
const LANG_VOICES: Record<string, LangVoice> = {
  "en-IN": { lang: "en-IN", voice: "en-IN-NeerjaNeural", supportsStyles: true },
  "hi-IN": { lang: "hi-IN", voice: "hi-IN-SwaraNeural", supportsStyles: false },
  "ta-IN": { lang: "ta-IN", voice: "ta-IN-PallaviNeural", supportsStyles: false },
  "te-IN": { lang: "te-IN", voice: "te-IN-ShrutiNeural", supportsStyles: false },
};

// ── TTS token cache ───────────────────────────────────────────────────────────
let cachedToken: string | null = null;
let tokenExpiry = 0;

async function getAuthToken(): Promise<{ token: string; region: string }> {
  const now = Date.now();
  if (cachedToken && now < tokenExpiry) {
    const region = sessionStorage.getItem("azure-region") || "eastus";
    return { token: cachedToken, region };
  }

  const fetchToken = async (url: string) => {
    const res = await fetch(url);
    if (!res.ok) {
      const errText = await res.text().catch(() => "");
      throw new Error(`Token endpoint ${url} returned ${res.status}${errText ? `: ${errText}` : ""}`);
    }
    return res.json();
  };

  let data: { token: string; region: string };
  try {
    data = await fetchToken("/api/tts-token");
  } catch {
    const host = window.location.hostname || "127.0.0.1";
    data = await fetchToken(`http://${host}:8001/api/tts-token`);
  }

  cachedToken = data.token;
  tokenExpiry = now + 9 * 60 * 1000;
  sessionStorage.setItem("azure-region", data.region);
  return data;
}

// ── Cached synthesizer (reuse across calls, matches RagTutor) ─────────────────
let cachedSynthesizer: InstanceType<typeof SpeechSDK.SpeechSynthesizer> | null = null;
let synthToken: string | null = null;

async function getSynthesizer() {
  const { token, region } = await getAuthToken();
  if (cachedSynthesizer && synthToken === token) return cachedSynthesizer;
  if (cachedSynthesizer) {
    try { cachedSynthesizer.close(); } catch { /* ignore */ }
  }
  const config = SpeechSDK.SpeechConfig.fromAuthorizationToken(token, region);
  config.speechSynthesisOutputFormat =
    SpeechSDK.SpeechSynthesisOutputFormat.Raw48Khz16BitMonoPcm;
  cachedSynthesizer = new SpeechSDK.SpeechSynthesizer(config, null);
  synthToken = token;
  return cachedSynthesizer!;
}

function cancelSpeech() {
  if (cachedSynthesizer) {
    try { cachedSynthesizer.close(); } catch { /* already disposed */ }
    cachedSynthesizer = null;
    synthToken = null;
  }
}

// ── Emotion → voice style (Azure SSML) ────────────────────────────────────────
type Emotion = "neutral" | "happy" | "angry" | "sad" | "fear" | "love" | "disgust";

interface VoiceStyle {
  style: string | null;
  degree?: number;
  pitchHz?: number;
  ratePct?: number;
  volume?: string;
}

const EMOTION_TO_VOICE: Record<Emotion, VoiceStyle> = {
  neutral: { style: null },
  happy:   { style: "excited",  degree: 2, pitchHz: 50,  ratePct: 20,  volume: "loud" },
  angry:   { style: "angry",    degree: 2, pitchHz: -30, ratePct: 25,  volume: "x-loud" },
  sad:     { style: "sad",      degree: 2, pitchHz: -40, ratePct: -30, volume: "x-soft" },
  fear:    { style: "hopeful",  degree: 2, pitchHz: 60,  ratePct: 35,  volume: "loud" },
  love:    { style: "friendly", degree: 2, pitchHz: -15, ratePct: -25, volume: "soft" },
  disgust: { style: "angry",    degree: 1, pitchHz: -50, ratePct: -20, volume: "medium" },
};

function getAtsLabel(score: number) {
  if (score >= 80) return "Highly Relevant";
  if (score >= 60) return "Moderately Relevant";
  if (score >= 40) return "Partially Relevant";
  return "Low Relevance";
}

// ═══════════════════════════════════════════════════════════════════════════════
export default function MockInterview() {
  const navigate = useNavigate();
  const resumeRef = useRef<HTMLInputElement>(null);
  const avatarRef = useRef<HTMLDivElement>(null);
  const headRef = useRef<TalkingHead | null>(null);
  const recognitionRef = useRef<any>(null);
  const recordingRef = useRef(false);
  const sessionIdRef = useRef<string | null>(null);
  const sessionMediaStreamRef = useRef<MediaStream | null>(null);
  const sessionVideoRecorderRef = useRef<MediaRecorder | null>(null);
  const sessionAudioRecorderRef = useRef<MediaRecorder | null>(null);
  const sessionVideoChunksRef = useRef<Blob[]>([]);
  const sessionAudioChunksRef = useRef<Blob[]>([]);
  const sessionMediaUploadedRef = useRef(false);
  const lastSpeechRef = useRef<{
    audio: ArrayBuffer;
    visemes: string[]; vtimes: number[]; vdurations: number[];
    words: string[]; wtimes: number[]; wdurations: number[];
    emotion: string;
  } | null>(null);
  const audioUnlockedRef = useRef(false);

  // ── Setup state ──
  const [jd, setJd] = useState("");
  const [language, setLanguage] = useState("en-IN");
  const [starting, setStarting] = useState(false);

  // ── Avatar loading ──
  const [avatarLoading, setAvatarLoading] = useState(true);
  const [avatarProgress, setAvatarProgress] = useState(0);
  const [avatarReady, setAvatarReady] = useState(false);

  // ── Interview state ──
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [recording, setRecording] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [synthesizing, setSynthesizing] = useState(false);
  const [sessionMediaActive, setSessionMediaActive] = useState(false);

  const [atsScore, setAtsScore] = useState<number | null>(null);
  const [atsRelevance, setAtsRelevance] = useState("-");
  const [domain, setDomain] = useState("-");
  const [stage, setStage] = useState("-");

  const interviewStarted = !!sessionId;

  useEffect(() => {
    sessionIdRef.current = sessionId;
  }, [sessionId]);

  // ── Initialize TalkingHead avatar ───────────────────────────────────────────
  useEffect(() => {
    if (!avatarRef.current || headRef.current) return;

    const head = new TalkingHead(avatarRef.current, {
      lipsyncModules: ["en"],
      cameraView: "upper",
      cameraRotateEnable: true,
      cameraPanEnable: true,
      cameraZoomEnable: true,
    });
    headRef.current = head;

    (async () => {
      try {
        await head.showAvatar(
          {
            url: INTERVIEWER_AVATAR.url,
            body: INTERVIEWER_AVATAR.body,
            avatarMood: "neutral",
            lipsyncLang: "en",
          },
          (ev: ProgressEvent) => {
            if (ev.lengthComputable) {
              setAvatarProgress(Math.round((ev.loaded / ev.total) * 100));
            }
          }
        );
        await head.playPose("straight", null, 60);
        setAvatarLoading(false);
        setAvatarReady(true);
      } catch (err: unknown) {
        console.error("Failed to load avatar:", err);
        setAvatarLoading(false);
      }
    })();

    return () => {

      cancelSpeech();
      if (head.isStreaming) head.streamInterrupt();
      head.stop();
      if (recognitionRef.current) {
        recordingRef.current = false;
        try { recognitionRef.current.stop(); } catch { /* ignore */ }
      }

      const cleanup = async () => {
        if (sessionIdRef.current) {
          await stopAndUploadSessionMedia(sessionIdRef.current);
        }
        if (sessionMediaStreamRef.current) {
          sessionMediaStreamRef.current.getTracks().forEach((t) => t.stop());
          sessionMediaStreamRef.current = null;
        }
      };
      cleanup();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const startSessionMediaRecording = useCallback(async () => {
    if (sessionVideoRecorderRef.current || sessionAudioRecorderRef.current) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
      sessionMediaStreamRef.current = stream;

      const audioTrack = stream.getAudioTracks()[0];
      const audioOnlyStream = audioTrack ? new MediaStream([audioTrack.clone()]) : null;

      const videoRecorder = new MediaRecorder(stream, { mimeType: "video/webm" });
      sessionVideoChunksRef.current = [];
      videoRecorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) sessionVideoChunksRef.current.push(event.data);
      };
      videoRecorder.start(1000);
      sessionVideoRecorderRef.current = videoRecorder;

      if (audioOnlyStream) {
        const audioRecorder = new MediaRecorder(audioOnlyStream, { mimeType: "audio/webm" });
        sessionAudioChunksRef.current = [];
        audioRecorder.ondataavailable = (event) => {
          if (event.data && event.data.size > 0) sessionAudioChunksRef.current.push(event.data);
        };
        audioRecorder.start(1000);
        sessionAudioRecorderRef.current = audioRecorder;
      }

      sessionMediaUploadedRef.current = false;
      setSessionMediaActive(true);
    } catch (err) {
      console.warn("[session-media] Unable to start recording:", err);
      setSessionMediaActive(false);
    }
  }, []);

  const stopAndUploadSessionMedia = useCallback(async (sid: string) => {
    if (sessionMediaUploadedRef.current) return;

    const stopRecorder = (rec: MediaRecorder | null) =>
      new Promise<void>((resolve) => {
        if (!rec || rec.state === "inactive") {
          resolve();
          return;
        }
        rec.addEventListener("stop", () => resolve(), { once: true });
        try {
          rec.stop();
        } catch {
          resolve();
        }
      });

    await Promise.all([
      stopRecorder(sessionVideoRecorderRef.current),
      stopRecorder(sessionAudioRecorderRef.current),
    ]);

    const videoBlob = new Blob(sessionVideoChunksRef.current, { type: "video/webm" });
    const audioBlob = new Blob(sessionAudioChunksRef.current, { type: "audio/webm" });

    if (videoBlob.size > 0 && audioBlob.size > 0) {
      try {
        await api.uploadSessionMedia(sid, videoBlob, audioBlob);
        sessionMediaUploadedRef.current = true;
      } catch (err) {
        console.warn("[session-media] upload failed:", err);
      }
    }

    if (sessionMediaStreamRef.current) {
      sessionMediaStreamRef.current.getTracks().forEach((t) => t.stop());
      sessionMediaStreamRef.current = null;
    }
    sessionVideoRecorderRef.current = null;
    sessionAudioRecorderRef.current = null;
    setSessionMediaActive(false);
  }, []);

  // ── Emotion detection (returns typed Emotion) ────────────────────────────────
  function detectEmotion(text: string): Emotion {
    if (/\b(happy|great|wonderful|awesome|fantastic|amazing|excited|yay|joy|love it|brilliant|good news|congrat|thank|welcome|cheers|delighted|pleased)\b|[😀😃😄😁😆😂🤣😊😍🥰🎉👏💪✨🌟❤️]/i.test(text)) return "happy";
    if (/\b(angry|furious|mad|hate|damn|hell|stupid|idiot|shut up|pissed|rage|annoyed|irritated|outraged|disgusted|terrible|worst)\b|[😡🤬😠💢👊]/i.test(text)) return "angry";
    if (/\b(sad|sorry|unfortunately|miss you|cry|crying|tears|depressed|heartbroken|lonely|grief|mourn|lost|regret|apolog|forgive|painful|hurt)\b|[😢😭😞😔💔😿]/i.test(text)) return "sad";
    if (/\b(scared|afraid|fear|terrified|horror|panic|anxious|worried|nervous|dread|frighten|creepy|spooky|danger|threat|alarm)\b|[😨😱😰🫣😬]/i.test(text)) return "fear";
    if (/\b(love|darling|sweetheart|babe|honey|kiss|hug|romance|adore|cherish|forever|beautiful|gorgeous|handsome|my heart)\b|[❤️💕💖💗💘😘🥰😍💑💏]/i.test(text)) return "love";
    if (/\b(gross|disgusting|eww|yuck|nasty|vile|repulsive|revolting|sick|vomit|nausea|abhor|detest|loathe)\b|[🤢🤮😖💩]/i.test(text)) return "disgust";
    return "neutral";
  }

  // ── Sentence splitting ──────────────────────────────────────────────────────
  interface Sentence {
    text: string;
    emotion: Emotion;
    langKey: string;
    paragraphBreak: boolean;
  }

  function splitIntoSentences(input: string): Sentence[] {
    const raw = input.match(/[^.!?\n]+[.!?\n]*/g) || [input];
    const sentences: Sentence[] = [];
    let prevEndedWithNewline = false;
    for (const s of raw) {
      const trimmed = s.trim();
      if (!trimmed) { prevEndedWithNewline = true; continue; }
      sentences.push({
        text: trimmed,
        emotion: detectEmotion(trimmed),
        langKey: language,
        paragraphBreak: prevEndedWithNewline,
      });
      prevEndedWithNewline = /\n\s*$/.test(s);
    }
    return sentences.length
      ? sentences
      : [{ text: input.trim(), emotion: "neutral" as Emotion, langKey: language, paragraphBreak: false }];
  }

  // ── Build SSML with prosody + express-as (matching RagTutor) ────────────────
  function buildFullSsml(sentences: Sentence[]): string {
    type LangGroup = { langKey: string; items: Sentence[] };
    const groups: LangGroup[] = [];
    for (const s of sentences) {
      const last = groups[groups.length - 1];
      if (last && last.langKey === s.langKey) {
        last.items.push(s);
      } else {
        groups.push({ langKey: s.langKey, items: [s] });
      }
    }
    const primaryLang = LANG_VOICES[sentences[0]?.langKey]?.lang ?? "en-IN";

    let voiceBlocks = "";
    for (const group of groups) {
      const lv = LANG_VOICES[group.langKey] || LANG_VOICES["en-IN"];
      let inner = "";
      for (const s of group.items) {
        const escaped = s.text
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;");
        const vs = EMOTION_TO_VOICE[s.emotion];

        // Prosody works with every voice
        let content = escaped;
        if (vs.pitchHz || vs.ratePct || vs.volume) {
          const pitchAttr = vs.pitchHz
            ? ` pitch="${vs.pitchHz > 0 ? "+" : ""}${vs.pitchHz}Hz"`
            : "";
          const rateAttr = vs.ratePct
            ? ` rate="${vs.ratePct > 0 ? "+" : ""}${vs.ratePct}%"`
            : "";
          const volAttr = vs.volume ? ` volume="${vs.volume}"` : "";
          content = `<prosody${pitchAttr}${rateAttr}${volAttr}>${escaped}</prosody>`;
        }

        // Paragraph break
        if (s.paragraphBreak) {
          inner += `<break time="600ms"/> `;
        }

        // express-as only for voices that support it
        if (vs.style && lv.supportsStyles) {
          const deg = vs.degree ?? 1;
          inner += `<mstts:express-as style="${vs.style}" styledegree="${deg}">${content}</mstts:express-as> `;
        } else {
          inner += `${content} `;
        }
      }
      voiceBlocks += `<voice name="${lv.voice}"><mstts:viseme type="FacialExpression"/>${inner.trim()}</voice>`;
    }

    return [
      `<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis"`,
      ` xmlns:mstts="http://www.w3.org/2001/mstts" xml:lang="${primaryLang}">`,
      voiceBlocks,
      `</speak>`,
    ].join("");
  }

  // ── Avatar speech with lip-sync (RagTutor pattern: await + cached synth) ───
  const ensureAudioUnlocked = useCallback(async () => {
    const head = headRef.current;
    if (!head) return;
    if (audioUnlockedRef.current) return;
    // Must be triggered from a user action path to satisfy browser autoplay policy.
    head.start();
    audioUnlockedRef.current = true;
    await new Promise((resolve) => setTimeout(resolve, 60));
  }, []);

  const browserFallbackSpeak = useCallback((textToSpeak: string) => {
    try {
      const synth = window.speechSynthesis;
      const utter = new SpeechSynthesisUtterance(textToSpeak);
      utter.lang = language;
      synth.cancel();
      synth.speak(utter);
    } catch {
      // Ignore fallback errors.
    }
  }, [language]);

  const speakWithAvatar = useCallback(
    async (text: string) => {
      const head = headRef.current;
      if (!head || !text.trim()) return;

      // Interrupt any running speech
      if (head.isStreaming) {
        cancelSpeech();
        head.streamInterrupt();
      }

      const sentences = splitIntoSentences(text);
      const dominantEmotion = sentences[0]?.emotion ?? "neutral";
      setSynthesizing(true);

      try {
        await ensureAudioUnlocked();
        const ssml = buildFullSsml(sentences);
        const synthesizer = await getSynthesizer();

        // Viseme buffers
        const visemeBuf = { visemes: [] as string[], vtimes: [] as number[], vdurations: [] as number[] };
        let prevViseme: { viseme: string; vtime: number } | null = null;

        // Word buffers
        const wordBuf = { words: [] as string[], wtimes: [] as number[], wdurations: [] as number[] };
        let prevWord: { text: string; wtime: number } | null = null;

        // ── Phase 1: Synthesize everything first (buffer-then-play) ──────────
        // Collect ALL audio, visemes, and word boundaries before playback
        // so nothing is lost while AudioWorklet initializes.
        const audioChunks: ArrayBuffer[] = [];

        synthesizer.visemeReceived = (
          _s: unknown,
          e: { visemeId?: number; audioOffset?: number }
        ) => {
          if (e.visemeId == null || e.audioOffset == null) return;
          const vtime = e.audioOffset / 10000;
          const viseme = VISEME_MAP[e.visemeId] ?? "sil";
          if (prevViseme) {
            let vduration = vtime - prevViseme.vtime;
            if (vduration < 20) vduration = 20;
            visemeBuf.visemes.push(prevViseme.viseme);
            visemeBuf.vtimes.push(prevViseme.vtime);
            visemeBuf.vdurations.push(vduration);
          }
          prevViseme = { viseme, vtime };
        };

        synthesizer.wordBoundary = (
          _s: unknown,
          e: { textOffset?: number; wordLength?: number; audioOffset?: number; text?: string; boundaryType?: number }
        ) => {
          try {
            if (e.audioOffset == null) return;
            if (e.boundaryType != null && e.boundaryType !== 0) return;
            const wText = e.text ?? "";
            if (!/\w/.test(wText)) return;
            const wtime = e.audioOffset / 10000;

            if (prevWord) {
              let wduration = wtime - prevWord.wtime;
              if (wduration < 50) wduration = 50;
              wordBuf.words.push(prevWord.text);
              wordBuf.wtimes.push(prevWord.wtime);
              wordBuf.wdurations.push(wduration);
            }
            prevWord = { text: wText, wtime };
          } catch { /* don't let word tracking break speech */ }
        };

        synthesizer.synthesizing = (
          _s: unknown,
          e: { result: { audioData: ArrayBuffer } }
        ) => {
          audioChunks.push(e.result.audioData);
        };

        // Await FULL synthesis completion
        await new Promise<void>((resolve, reject) => {
          synthesizer.speakSsmlAsync(
            ssml,
            (result: { reason: number }) => {
              if (result.reason === SpeechSDK.ResultReason.SynthesizingAudioCompleted) {
                // Flush final viseme
                if (prevViseme) {
                  visemeBuf.visemes.push(prevViseme.viseme);
                  visemeBuf.vtimes.push(prevViseme.vtime);
                  visemeBuf.vdurations.push(100);
                }
                // Flush final word
                if (prevWord) {
                  wordBuf.words.push(prevWord.text);
                  wordBuf.wtimes.push(prevWord.wtime);
                  wordBuf.wdurations.push(200);
                }
                resolve();
              } else {
                reject(new Error(`Speech synthesis failed: reason ${result.reason}`));
              }
            },
            (error: string) => {
              reject(new Error(`Speech synthesis error: ${error}`));
            }
          );
        });

        // ── Phase 2: Start streaming session & send all data at once ──────────
        await head.streamStart(
          { sampleRate: 48000, mood: dominantEmotion, waitForAudioChunks: true, lipsyncType: "visemes", lipsyncLang: "en" },
          () => {
            setSynthesizing(false);
            setSpeaking(true);
          },
          () => {
            setSpeaking(false);
            head.setMood("neutral");
          },
          null
        );

        // Merge all audio chunks into a single ArrayBuffer
        const totalBytes = audioChunks.reduce((sum, c) => sum + c.byteLength, 0);
        const merged = new Uint8Array(totalBytes);
        let offset = 0;
        for (const chunk of audioChunks) {
          merged.set(new Uint8Array(chunk), offset);
          offset += chunk.byteLength;
        }

        // Send merged audio + all visemes + all words in one batch
        const payload = {
          audio: merged.buffer,
          visemes: visemeBuf.visemes,
          vtimes: visemeBuf.vtimes,
          vdurations: visemeBuf.vdurations,
          words: wordBuf.words,
          wtimes: wordBuf.wtimes,
          wdurations: wordBuf.wdurations,
        };
        head.streamAudio(payload);
        head.streamNotifyEnd();

        // Cache for replay
        lastSpeechRef.current = {
          audio: merged.buffer,
          visemes: visemeBuf.visemes,
          vtimes: visemeBuf.vtimes,
          vdurations: visemeBuf.vdurations,
          words: wordBuf.words,
          wtimes: wordBuf.wtimes,
          wdurations: wordBuf.wdurations,
          emotion: dominantEmotion,
        };
      } catch (err) {
        console.error("[TTS] speech error:", err);
        browserFallbackSpeak(text);
        setSynthesizing(false);
        setSpeaking(false);
      }
    },
    [language, ensureAudioUnlocked, browserFallbackSpeak]
  );

  // ── Replay cached speech without re-synthesizing ───────────────────────────
  const replayLastSpeech = useCallback(async () => {
    const head = headRef.current;
    const cached = lastSpeechRef.current;
    if (!head || !cached) {
      // Fallback: re-synthesize if nothing cached
      if (question) await speakWithAvatar(question);
      return;
    }

    if (head.isStreaming) {
      cancelSpeech();
      head.streamInterrupt();
    }

    setSpeaking(true);
    try {
      await ensureAudioUnlocked();
      await head.streamStart(
        { sampleRate: 48000, mood: cached.emotion, waitForAudioChunks: true, lipsyncType: "visemes", lipsyncLang: "en" },
        () => {},
        () => { setSpeaking(false); head.setMood("neutral"); },
        null
      );
      head.streamAudio({
        audio: cached.audio,
        visemes: cached.visemes,
        vtimes: cached.vtimes,
        vdurations: cached.vdurations,
        words: cached.words,
        wtimes: cached.wtimes,
        wdurations: cached.wdurations,
      });
      head.streamNotifyEnd();
    } catch (err) {
      console.error("[TTS] replay error:", err);
      browserFallbackSpeak(question || "Replaying question");
      setSpeaking(false);
    }
  }, [question, speakWithAvatar, ensureAudioUnlocked, browserFallbackSpeak]);

  // ── Start interview ─────────────────────────────────────────────────────────
  const handleStart = useCallback(async () => {
    const resumeFile = resumeRef.current?.files?.[0];
    if (!resumeFile || !jd.trim()) {
      alert("Please upload your resume and paste the job description.");
      return;
    }

    setStarting(true);
    try {
      await ensureAudioUnlocked();
      const fd = new FormData();
      fd.append("resume", resumeFile);
      fd.append("job_description", jd.trim());
      fd.append("language", language);

      const data = await api.startInterview(fd);
      setSessionId(data.session_id);
      await startSessionMediaRecording();
      setQuestion(data.current_question);
      setStage(data.stage);
      setAtsScore(data.ats_score);
      setAtsRelevance(getAtsLabel(data.ats_score));
      setDomain(data.domain);
      setAnswer("");

      // Speak greeting + question as a single utterance for faster playback
      const greeting = `Welcome to your mock interview. Let's begin. ${data.current_question}`;
      await speakWithAvatar(greeting);
    } catch (err: any) {
      alert(err.message || "Failed to start interview.");
    } finally {
      setStarting(false);
    }
  }, [jd, language, speakWithAvatar, ensureAudioUnlocked]);

  // ── Submit answer ───────────────────────────────────────────────────────────
  const handleSubmitAnswer = useCallback(async () => {
    if (!sessionId || !answer.trim()) return;

    setSubmitting(true);
    try {
      const data = await api.submitAnswer(sessionId, answer.trim());

      if (
        data.stage === "complete" ||
        data.stage === "round_end" ||
        data.stage === "interview_evaluation" ||
        data.final_report
      ) {
        setQuestion("Interview completed.");
        setStage(data.stage);
        await stopAndUploadSessionMedia(sessionId);

        try {
          const finalResults = await api.getFinalResults(sessionId);
          if (finalResults?.interview_report) {
            localStorage.setItem("latestInterviewReport", JSON.stringify(finalResults.interview_report));
          } else {
            localStorage.setItem("latestInterviewReport", JSON.stringify(data.final_report || {}));
          }
          if (finalResults?.speaking_report) {
            localStorage.setItem("latestSpeakingReport", JSON.stringify(finalResults.speaking_report));
          } else {
            localStorage.removeItem("latestSpeakingReport");
          }
        } catch {
          localStorage.setItem("latestInterviewReport", JSON.stringify(data.final_report || {}));
          localStorage.removeItem("latestSpeakingReport");
        }

        localStorage.setItem("latestInterviewSessionId", sessionId);
        navigate(`/interview/report?session_id=${encodeURIComponent(sessionId)}`);
        return;
      }

      setQuestion(data.next_question);
      setStage(data.stage);
      setAnswer("");
      await speakWithAvatar(data.next_question);
    } catch (err: any) {
      alert(err.message || "Failed to submit answer.");
    } finally {
      setSubmitting(false);
    }
  }, [sessionId, answer, navigate, speakWithAvatar, stopAndUploadSessionMedia]);

  // ── Voice recording (browser STT) ──────────────────────────────────────────
  const handleRecord = useCallback(() => {
    const SpeechRecognition =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert("Speech recognition not supported. Use Chrome or Edge.");
      return;
    }

    // Toggle off
    if (recordingRef.current && recognitionRef.current) {
      recordingRef.current = false;
      setRecording(false);
      try { recognitionRef.current.stop(); } catch { /* ignore */ }
      return;
    }

    const rec = new SpeechRecognition();
    rec.lang = language;
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    recognitionRef.current = rec;
    recordingRef.current = true;
    setRecording(true);

    // Removed unused transcript and lastFinal

    rec.onresult = (e: any) => {
      let live = "";
      let finalTranscript = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) {
          finalTranscript = t;
        } else {
          live += t;
        }
      }
      // Use only the latest final transcript for answer (for clarity and speed)
      setAnswer((finalTranscript || live).trim());
    };

    rec.onerror = (e: any) => {
      console.warn("[MIC] error:", e.error);
      if (e.error === "no-speech" && recordingRef.current) {
        try { rec.stop(); } catch { /* ignore */ }
        setTimeout(() => {
          try { rec.start(); } catch { /* ignore */ }
        }, 200);
      }
    };

    rec.onend = () => {
      if (recordingRef.current) {
        try { rec.start(); } catch { /* ignore */ }
      }
    };

    rec.start();
  }, [language]);

  // ── Current stage index for flow indicator ──────────────────────────────────
  const currentStageIndex = INTERVIEW_FLOW.indexOf(stage);

  // ═══════════════════════════════════════════════════════════════════════════
  return (
    <div className="mi-page">
      <Navbar />
      <main className="mi-main">
        {/* ── Left: Avatar ── */}
        <section className="mi-avatar-panel">
          <div className="mi-avatar-wrap" ref={avatarRef}>
            {avatarLoading && (
              <div className="mi-avatar-loading">
                <div className="mi-spinner" />
                <span>Loading avatar… {avatarProgress}%</span>
              </div>
            )}
          </div>
          {avatarReady && (
            <div className="mi-avatar-label">Interviewer</div>
          )}
        </section>

        {/* ── Right: Interview Panel (hidden until avatar loaded) ── */}
        {avatarReady ? (
        <section className="mi-panel">
          {!interviewStarted ? (
            /* ── Setup Card ── */
            <div className="mi-card">
              <h2 className="mi-card-title">Interview Setup</h2>
              <p className="mi-card-subtitle">Upload your resume and provide the job description to begin a personalized mock interview.</p>

              <div className="mi-form-group">
                <label className="mi-label">Resume</label>
                <input
                  ref={resumeRef}
                  type="file"
                  accept="application/pdf"
                  className="mi-file-input"
                />
              </div>

              <div className="mi-form-group">
                <label className="mi-label">Job Description</label>
                <textarea
                  className="mi-textarea"
                  rows={5}
                  placeholder="Paste the target job description here…"
                  value={jd}
                  onChange={(e) => setJd(e.target.value)}
                />
              </div>

              <hr className="mi-divider" />

              <div className="mi-form-group">
                <label className="mi-label">Interview Language</label>
                <select
                  className="mi-select"
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                >
                  <option value="en-IN">English</option>
                  <option value="hi-IN">Hindi</option>
                  <option value="ta-IN">Tamil</option>
                  <option value="te-IN">Telugu</option>
                </select>
              </div>

              <hr className="mi-divider" />

              <button
                className="mi-btn mi-btn-primary mi-btn-start"
                onClick={handleStart}
                disabled={starting || !avatarReady}
              >
                {starting ? "Starting Interview…" : "Start Interview"}
              </button>
            </div>
          ) : (
            /* ── Active Interview ── */
            <>
              {/* Stats bar */}
              <div className="mi-stats-bar">
                <div className="mi-stat">
                  <span className="mi-stat-label">Domain</span>
                  <span className="mi-stat-value">{domain}</span>
                </div>
                <div className="mi-stat">
                  <span className="mi-stat-label">ATS Score</span>
                  <span className="mi-stat-value">{atsScore ?? "-"}%</span>
                </div>
                <div className="mi-stat">
                  <span className="mi-stat-label">Relevance</span>
                  <span className="mi-stat-value">{atsRelevance}</span>
                </div>
                <div className="mi-stat">
                  <span className="mi-stat-label">Session Recording</span>
                  <span className="mi-stat-value">{sessionMediaActive ? "ON" : "OFF"}</span>
                </div>
              </div>

              {/* Stage indicator */}
              <div className="mi-stage-bar">
                <span className="mi-stage-label">
                  {STAGE_LABELS[stage] || stage}
                </span>
                <span className="mi-stage-progress">
                  Stage {Math.max(1, currentStageIndex + 1)} of {INTERVIEW_FLOW.length}
                </span>
              </div>

              {/* Question card */}
              <div className="mi-card">
                <div className="mi-section-header">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /></svg>
                  <span>Interviewer Question</span>
                  {synthesizing && <span className="mi-synth-badge">Preparing…</span>}
                  {speaking && <span className="mi-speaking-dot" />}
                </div>
                {synthesizing ? (
                  <div className="mi-skeleton-wrap">
                    <div className="mi-skeleton-line mi-sk-long" />
                    <div className="mi-skeleton-line mi-sk-medium" />
                    <div className="mi-skeleton-line mi-sk-short" />
                  </div>
                ) : (
                  <p className="mi-question-text">{question}</p>
                )}
                <button
                  className="mi-btn mi-btn-secondary mi-btn-sm"
                  onClick={replayLastSpeech}
                  disabled={speaking || synthesizing}
                >
                  {speaking ? "Speaking…" : synthesizing ? "Preparing…" : "Replay"}
                </button>
              </div>

              {/* Answer card */}
              <div className="mi-card">
                <div className="mi-section-header">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" /><path d="M19 10v2a7 7 0 0 1-14 0v-2" /><line x1="12" y1="19" x2="12" y2="23" /><line x1="8" y1="23" x2="16" y2="23" /></svg>
                  <span>Your Answer</span>
                  {recording && <span className="mi-rec-dot" />}
                </div>
                <textarea
                  className="mi-answer-box"
                  rows={5}
                  placeholder={recording ? "Listening… speak now" : "Click Record to speak, or type your answer"}
                  value={answer}
                  onChange={(e) => { if (!recording) setAnswer(e.target.value); }}
                  readOnly={recording}
                />
                <div className="mi-answer-actions">
                  <button
                    className={`mi-btn ${recording ? "mi-btn-danger" : "mi-btn-secondary"}`}
                    onClick={handleRecord}
                    disabled={speaking || synthesizing}
                  >
                    {recording ? "Stop Recording" : "Record Answer"}
                  </button>
                  <button
                    className="mi-btn mi-btn-primary"
                    onClick={handleSubmitAnswer}
                    disabled={!answer.trim() || submitting || speaking || synthesizing}
                  >
                    {submitting ? "Submitting…" : "Submit Answer"}
                  </button>
                </div>
              </div>

              {/* Interview flow */}
              <div className="mi-flow">
                {INTERVIEW_FLOW.map((s, i) => (
                  <span
                    key={s}
                    className={`mi-flow-step ${
                      i < currentStageIndex
                        ? "done"
                        : i === currentStageIndex
                        ? "active"
                        : ""
                    }`}
                  >
                    {STAGE_LABELS[s] || s}
                  </span>
                ))}
              </div>
            </>
          )}
        </section>
        ) : (
          <section className="mi-panel mi-panel-loading">
            <div className="mi-panel-spinner-wrap">
              <div className="mi-spinner" />
              <span>Loading interview environment…</span>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}
