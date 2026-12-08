type Values = Record<string, number>;
type Choice = { eyes: number; mouth: number };

export const eyeNames = ['기본 추적', '기본 원화', '부드러움', '행복', '눈 감기', '왼쪽 윙크', '오른쪽 윙크', '화남', '슬픔', '놀람', '의심', '졸림', '눈물'];
export const mouthNames = ['립싱크', '기본 원화', '미소', '활짝 미소', '웃음', '아', '이', '우', '오', '슬픔', '삐침', '이를 악묾', '씨익'];

export class AutomaticExpressions {
  private current: Choice = { eyes: 0, mouth: 0 };
  private pending: Choice = { eyes: 0, mouth: 0 };
  private since: Choice = { eyes: 0, mouth: 0 };
  private features: Values = {};
  private lastFaceAt = -Infinity;
  private lastTimestamp = -Infinity;
  private profile: PersonalProfile | null = null;

  setProfile(profile: PersonalProfile | null) { this.profile = profile; this.reset(); }

  reset() {
    this.current = { eyes: 0, mouth: 0 };
    this.pending = { eyes: 0, mouth: 0 };
    this.features = {};
    this.lastFaceAt = this.lastTimestamp = -Infinity;
  }

  private choose(part: keyof Choice, candidate: number, delay: number, now: number) {
    if (candidate !== this.pending[part]) {
      this.pending[part] = candidate;
      this.since[part] = now;
    }
    if (now - this.since[part] >= delay) this.current[part] = candidate;
  }

  receive(blendshapes: Values, parameters: Values, detected: boolean, now: number, timestamp?: number) {
    if (detected !== true || (Number.isFinite(timestamp) && timestamp! <= this.lastTimestamp)) return;
    if (now - this.lastFaceAt > 350) this.reset();
    const alpha = Number.isFinite(this.lastFaceAt) ? -Math.expm1(-(now - this.lastFaceAt) / 55) : 1;
    this.lastFaceAt = now;
    if (Number.isFinite(timestamp)) this.lastTimestamp = timestamp!;
    for (const [id, value] of Object.entries(blendshapes || {})) {
      if (typeof value !== 'number' || !Number.isFinite(value)) continue;
      const v = Math.max(0, Math.min(1, value));
      this.features[id] = (this.features[id] ?? v) + alpha * (v - (this.features[id] ?? v));
    }
    const b = (id: string) => this.features[id] || 0;
    const p = (id: string, fallback = 0) => Number.isFinite(parameters[id]) ? parameters[id] : fallback;
    const mean = (name: string) => (b(name + 'Left') + b(name + 'Right')) / 2;
    const smile = Math.max(mean('mouthSmile'), Math.max(0, p('ParamMouthForm')) * 0.6);
    const frown = Math.max(mean('mouthFrown'), Math.max(0, -p('ParamMouthForm')) * 0.5);
    const down = mean('browDown');
    const inner = b('browInnerUp');
    const openL = p('ParamEyeLOpen', 1), openR = p('ParamEyeROpen', 1);
    const mouthOpen = p('ParamMouthOpenY');
    const asymmetry = Math.abs(b('mouthSmileLeft') - b('mouthSmileRight'));
    let eyes = 0;
    if (openL < 0.16 && openR < 0.16) eyes = 4;
    else if (openR < 0.22 && openL > 0.65) eyes = 5;
    else if (openL < 0.22 && openR > 0.65) eyes = 6;
    else if (smile > (this.current.eyes === 3 ? 0.32 : 0.46) && mean('cheekSquint') > 0.12) eyes = 3;
    else if (mean('eyeWide') > 0.20 && (inner > 0.18 || mouthOpen > 0.4)) eyes = 9;
    else if (down > (this.current.eyes === 7 ? 0.18 : 0.28) && inner < 0.3) eyes = 7;
    else if (inner > 0.32 && frown > 0.16) eyes = 8;
    else if (Math.abs(b('browOuterUpLeft') - b('browOuterUpRight')) > 0.28 && asymmetry > 0.15) eyes = 10;
    else if ((openL + openR) / 2 < 0.5) eyes = 11;
    else if (smile > (this.current.eyes === 2 ? 0.13 : 0.23)) eyes = 2;

    const personalVector = this.profile ? featureVector(this.features) : null;
    if (this.profile && personalVector) eyes = matchPersonal(this.profile, personalVector, 'eyes', this.current.eyes) ?? eyes;

    const reopening = [4, 5, 6].includes(this.current.eyes) && openL > 0.45 && openR > 0.45;
    this.choose('eyes', eyes, reopening ? 0 : eyes === 4 ? 35 : [5, 6].includes(eyes) ? 90 : eyes === 11 ? 550 : 170, now);

    // Preserve articulation: fixed mouth drawings are used between spoken syllables/while posing.
    const speaking = mouthOpen > 0.12 || b('jawOpen') > 0.14;
    let mouth = 0;
    if (!speaking) {
      if (b('mouthPucker') > 0.45) mouth = 10;
      else if (mean('mouthPress') > 0.4 && down > 0.2) mouth = 11;
      else if (asymmetry > 0.22 && Math.max(b('mouthSmileLeft'), b('mouthSmileRight')) > 0.35) mouth = 12;
      else if (smile > (this.current.mouth === 3 ? 0.4 : 0.56)) mouth = 3;
      else if (smile > (this.current.mouth === 2 ? 0.13 : 0.23)) mouth = 2;
      else if (frown > 0.2) mouth = 9;
    }
    const personalMouth = this.profile && personalVector ? matchPersonal(this.profile, personalVector, 'mouth', this.current.mouth) : null;
    if (personalMouth !== null) mouth = personalMouth;
    // Sustained recorded mouth poses can trigger; brief speech continues using the dynamic mouth.
    if (speaking && mouth !== this.current.mouth) this.current.mouth = 0;
    this.choose('mouth', mouth, mouth && speaking ? 300 : speaking ? 0 : mouth ? 120 : 180, now);
  }

  sample(now: number): Choice {
    return now - this.lastFaceAt > 350 ? { eyes: 0, mouth: 0 } : { ...this.current };
  }
}
import { featureVector, matchPersonal, type PersonalProfile } from './expression-calibration';

