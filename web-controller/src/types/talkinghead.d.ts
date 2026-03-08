declare module "@met4citizen/talkinghead" {
  export interface TalkingHeadOptions {
    ttsEndpoint?: string;
    ttsApikey?: string;
    ttsLang?: string;
    ttsVoice?: string;
    ttsRate?: number;
    ttsPitch?: number;
    ttsVolume?: number;
    lipsyncModules?: string[];
    lipsyncLang?: string;
    cameraView?: "full" | "upper" | "head" | "mid";
    cameraRotateEnable?: boolean;
    cameraPanEnable?: boolean;
    cameraZoomEnable?: boolean;
    avatarMood?: string;
    avatarMute?: boolean;
    avatarOnly?: boolean;
    avatarOnlyScene?: unknown;
    avatarOnlyCamera?: unknown;
    modelRoot?: string;
    modelPixelRatio?: number;
    modelFPS?: number;
    pcmSampleRate?: number;
    [key: string]: unknown;
  }

  export interface AvatarConfig {
    url: string;
    body?: "M" | "F";
    avatarMood?: string;
    ttsLang?: string;
    ttsVoice?: string;
    ttsRate?: number;
    lipsyncLang?: string;
    [key: string]: unknown;
  }

  export class TalkingHead {
    constructor(node: HTMLElement, opt?: TalkingHeadOptions);
    showAvatar(
      avatar: AvatarConfig,
      onprogress?: (ev: ProgressEvent) => void,
      onpreprocess?: (gltf: unknown) => void
    ): Promise<void>;
    start(): void;
    stop(): void;
    speakText(
      text: string,
      opt?: Record<string, unknown>,
      onsubtitles?: ((subtitle: string) => void) | null,
      excludes?: number[][]
    ): void;
    speakAudio(
      audio: Record<string, unknown>,
      opt?: Record<string, unknown>,
      onsubtitles?: ((subtitle: string) => void) | null
    ): void;
    speakMarker(onmarker: () => void): void;
    speakBreak(ms: number): void;
    speakEmoji(emoji: string): void;
    setMood(mood: string): void;
    getMood(): string;
    setPose(pose: string, duration?: number): void;
    lookAt(x: number, y: number, t: number): void;
    lookAtCamera(t: number): void;
    setView(view: string, opt?: Record<string, unknown>): void;
    setLighting(opt: Record<string, unknown>): void;
    playAnimation(
      url: string,
      onprogress?: ((ev: ProgressEvent) => void) | null,
      dur?: number,
      ndx?: number,
      scale?: number
    ): Promise<void>;
    stopAnimation(): void;
    playPose(
      url: string,
      onprogress?: ((ev: ProgressEvent) => void) | null,
      dur?: number,
      ndx?: number,
      scale?: number
    ): Promise<void>;
    stopPose(): void;
    playGesture(name: string, dur?: number, mirror?: boolean, ms?: number): void;
    stopGesture(ms?: number): void;
    speakWithHands(delay?: number, prob?: number): void;
    stopSpeaking(): void;
    pauseSpeaking(): void;
    setMixerGain(speech: number, background?: number | null, fadeSecs?: number): void;

    // Streaming API
    isStreaming: boolean;
    streamStart(
      opt?: {
        sampleRate?: number;
        gain?: number;
        mood?: string;
        lipsyncType?: "visemes" | "words" | "blendshapes";
        lipsyncLang?: string;
        waitForAudioChunks?: boolean;
        metrics?: { enabled: boolean; intervalHz?: number };
      },
      onAudioStart?: (() => void) | null,
      onAudioEnd?: (() => void) | null,
      onSubtitles?: ((text: string) => void) | null,
      onMetrics?: ((ev: unknown) => void) | null
    ): Promise<void>;
    streamAudio(r: {
      audio?: ArrayBuffer | Int16Array | Uint8Array | Float32Array;
      anims?: Array<{
        name: string;
        delay: number;
        dt: number[];
        vs: Record<string, number[]>;
      }>;
      visemes?: string[];
      vtimes?: number[];
      vdurations?: number[];
      words?: string[];
      wtimes?: number[];
      wdurations?: number[];
    }): void;
    streamNotifyEnd(): void;
    streamInterrupt(): void;
    streamStop(): void;

    [key: string]: unknown;
  }
}
