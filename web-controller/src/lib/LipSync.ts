import * as THREE from "three";

/**
 * Common viseme morph target names (Ready Player Me / Mixamo style):
 *
 *   viseme_PP  → p, b, m
 *   viseme_FF  → f, v
 *   viseme_TH  → th
 *   viseme_DD  → d, t, n
 *   viseme_kk  → k, g
 *   viseme_CH  → ch, j, sh
 *   viseme_SS  → s, z
 *   viseme_nn  → n
 *   viseme_RR  → r
 *   viseme_aa  → ah
 *   viseme_E   → eh
 *   viseme_I   → ih
 *   viseme_O   → oh
 *   viseme_U   → oo
 */

/** Map phonemes to Ready Player Me viseme morph target names */
export const PHONEME_TO_VISEME: Record<string, string> = {
  P: "viseme_PP",
  B: "viseme_PP",
  M: "viseme_PP",
  F: "viseme_FF",
  V: "viseme_FF",
  TH: "viseme_TH",
  D: "viseme_DD",
  T: "viseme_DD",
  N: "viseme_DD",
  K: "viseme_kk",
  G: "viseme_kk",
  CH: "viseme_CH",
  J: "viseme_CH",
  SH: "viseme_CH",
  S: "viseme_SS",
  Z: "viseme_SS",
  NN: "viseme_nn",
  R: "viseme_RR",
  AH: "viseme_aa",
  EH: "viseme_E",
  IH: "viseme_I",
  OH: "viseme_O",
  OO: "viseme_U",
};

/** All known viseme morph target names */
export const ALL_VISEMES = [
  "viseme_PP",
  "viseme_FF",
  "viseme_TH",
  "viseme_DD",
  "viseme_kk",
  "viseme_CH",
  "viseme_SS",
  "viseme_nn",
  "viseme_RR",
  "viseme_aa",
  "viseme_E",
  "viseme_I",
  "viseme_O",
  "viseme_U",
] as const;

export type VisemeName = (typeof ALL_VISEMES)[number];

export interface VisemeKeyframe {
  viseme: string;
  time: number; // seconds from start
  weight: number; // 0–1
}

export class LipSync {
  mesh: THREE.Mesh;
  dict: Record<string, number>;
  influences: number[];

  private _talking = false;
  private _tick = 0;

  // Viseme sequence playback
  private _sequence: VisemeKeyframe[] = [];
  private _seqTime = 0;
  private _seqIdx = 0;
  private _playingSeq = false;

  constructor(morphMesh: THREE.Mesh) {
    this.mesh = morphMesh;
    this.dict = morphMesh.morphTargetDictionary as Record<string, number>;
    this.influences = morphMesh.morphTargetInfluences as number[];
  }

  /* ------------------------------------------------------------------ */
  /*  Viseme helpers                                                     */
  /* ------------------------------------------------------------------ */

  /** Set a single viseme morph target by name (0.0 – 1.0) */
  setViseme(name: string, weight: number) {
    if (this.dict[name] !== undefined) {
      this.influences[this.dict[name]] = weight;
    }
  }

  /** Reset every known viseme to 0 */
  resetAllVisemes() {
    for (const v of ALL_VISEMES) {
      this.setViseme(v, 0);
    }
    // Also clear mouthOpen if present
    this.setViseme("mouthOpen", 0);
  }

  /* ------------------------------------------------------------------ */
  /*  Option A — Simple oscillating talking animation                    */
  /* ------------------------------------------------------------------ */

  startTalking() {
    this._talking = true;
    this._tick = 0;
  }

  stopTalking() {
    this._talking = false;
    this.setViseme("mouthOpen", 0);
  }

  /* ------------------------------------------------------------------ */
  /*  Option B — Viseme-sequence playback                                */
  /* ------------------------------------------------------------------ */

  /**
   * Play a pre-built sequence of viseme keyframes.
   *
   * Example:
   * ```
   * lipSync.playSequence([
   *   { viseme: "viseme_PP",  time: 0.00, weight: 0.8 },
   *   { viseme: "viseme_E",   time: 0.12, weight: 1.0 },
   *   { viseme: "viseme_DD",  time: 0.24, weight: 0.7 },
   *   { viseme: "viseme_O",   time: 0.36, weight: 1.0 },
   * ]);
   * ```
   */
  playSequence(seq: VisemeKeyframe[]) {
    this._sequence = seq.sort((a, b) => a.time - b.time);
    this._seqTime = 0;
    this._seqIdx = 0;
    this._playingSeq = true;
  }

  stopSequence() {
    this._playingSeq = false;
    this.resetAllVisemes();
  }

  /**
   * Build a sequence from an array of phoneme strings with equal spacing.
   *
   * ```ts
   * lipSync.playPhonemesEvenly(["P", "EH", "D", "OH"], 0.12);
   * ```
   */
  playPhonemesEvenly(phonemes: string[], interval = 0.12) {
    const seq: VisemeKeyframe[] = phonemes
      .map((ph, i) => {
        const viseme = PHONEME_TO_VISEME[ph.toUpperCase()];
        if (!viseme) return null;
        return { viseme, time: i * interval, weight: 1.0 };
      })
      .filter(Boolean) as VisemeKeyframe[];
    this.playSequence(seq);
  }

  /* ------------------------------------------------------------------ */
  /*  Frame update — call from useFrame                                  */
  /* ------------------------------------------------------------------ */

  update(delta: number) {
    // Option A: simple oscillation
    if (this._talking) {
      this._tick += delta * 8;
      const val = (Math.sin(this._tick) + 1) / 2;
      this.setViseme("mouthOpen", val);
    }

    // Option B: viseme sequence
    if (this._playingSeq && this._sequence.length > 0) {
      this._seqTime += delta;

      // Advance index
      while (
        this._seqIdx < this._sequence.length - 1 &&
        this._seqTime >= this._sequence[this._seqIdx + 1].time
      ) {
        this._seqIdx++;
      }

      const cur = this._sequence[this._seqIdx];
      const next = this._sequence[this._seqIdx + 1];

      // Reset all, then set current
      this.resetAllVisemes();

      if (next) {
        // Lerp between current and next
        const segDur = next.time - cur.time;
        const t = segDur > 0 ? (this._seqTime - cur.time) / segDur : 1;
        const clampedT = Math.min(Math.max(t, 0), 1);
        this.setViseme(cur.viseme, cur.weight * (1 - clampedT));
        this.setViseme(next.viseme, next.weight * clampedT);
      } else {
        // Last keyframe — hold then stop
        this.setViseme(cur.viseme, cur.weight);
        if (this._seqTime > cur.time + 0.15) {
          this.stopSequence();
        }
      }
    }
  }
}
