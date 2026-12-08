export type Part = 'eyes' | 'mouth';
export type Stats = { center: number[]; spread: number[]; count: number };
export type Template = Stats & { part: Part; index: number };
export type PersonalProfile = { version: 1; id: string; name: string; createdAt: string; neutral: Stats; templates: Template[]; responseGain?: number };
export type ProfileStore = { activeId: string | null; profiles: PersonalProfile[] };
export const PROFILE_KEY = 'moonlight-expression-profiles-v1';
export const responseGain = (profile?: PersonalProfile | null) => profile?.responseGain ?? 1.6;

const eyeKeys = ['eyeBlinkLeft', 'eyeBlinkRight', 'eyeWideLeft', 'eyeWideRight', 'eyeSquintLeft', 'eyeSquintRight', 'cheekSquintLeft', 'cheekSquintRight', 'browDownLeft', 'browDownRight', 'browInnerUp', 'browOuterUpLeft', 'browOuterUpRight', 'mouthSmileLeft', 'mouthSmileRight', 'mouthFrownLeft', 'mouthFrownRight'];
const mouthKeys = ['jawOpen', 'mouthClose', 'mouthSmileLeft', 'mouthSmileRight', 'mouthFrownLeft', 'mouthFrownRight', 'mouthPucker', 'mouthFunnel', 'mouthPressLeft', 'mouthPressRight', 'mouthStretchLeft', 'mouthStretchRight', 'mouthDimpleLeft', 'mouthDimpleRight'];
export const featureKeys = [...new Set([...eyeKeys, ...mouthKeys])];
const indices = { eyes: eyeKeys.map(k => featureKeys.indexOf(k)), mouth: mouthKeys.map(k => featureKeys.indexOf(k)) };

export const calibrationSteps: Array<{part: Part | null; index: number; label: string; cue: string}> = [
  {part: null, index: 0, label: '편안한 무표정', cue: '정면을 보고 눈과 입의 힘을 편하게 풀어주세요. 평소 얼굴을 기준으로 삼습니다.'},
  {part: 'eyes', index: 2, label: '부드러운 눈', cue: '가볍게 미소 지으며 눈매를 부드럽게 해주세요.'},
  {part: 'eyes', index: 3, label: '행복한 눈', cue: '눈가에도 웃음이 보이도록 활짝 웃어주세요.'},
  {part: 'eyes', index: 4, label: '양쪽 눈 감기', cue: '측정이 시작되면 양쪽 눈을 편하게 감고 2초간 유지해주세요.'},
  {part: 'eyes', index: 5, label: '화면 왼쪽 윙크', cue: '모델이 감은 쪽에 맞춰 한쪽 눈만 감아주세요. 측정한 쪽이 이 원화에 연결됩니다.'},
  {part: 'eyes', index: 6, label: '화면 오른쪽 윙크', cue: '방금과 반대쪽 눈만 감아주세요.'},
  {part: 'eyes', index: 7, label: '화난 눈', cue: '눈썹을 아래로 모으며 찡그려주세요.'},
  {part: 'eyes', index: 8, label: '슬픈 눈', cue: '눈썹 안쪽을 올리고 슬픈 표정을 지어주세요.'},
  {part: 'eyes', index: 9, label: '놀란 눈', cue: '눈과 눈썹을 크게 들어 놀란 표정을 지어주세요.'},
  {part: 'eyes', index: 10, label: '의심하는 눈', cue: '한쪽 눈썹을 올리거나 한쪽 눈을 살짝 좁혀주세요.'},
  {part: 'eyes', index: 11, label: '졸린 눈', cue: '양쪽 눈을 절반 정도 뜬 졸린 표정을 유지해주세요.'},
  {part: 'eyes', index: 12, label: '울먹이는 눈', cue: '슬픈 눈과 구분되는 울먹이는 표정을 지어주세요. 이 표정을 눈물 원화의 신호로 사용합니다.'},
  {part: 'mouth', index: 2, label: '미소', cue: '입을 다물고 가볍게 미소 지어주세요.'},
  {part: 'mouth', index: 3, label: '활짝 미소', cue: '입꼬리를 더 크게 올려 활짝 웃어주세요.'},
  {part: 'mouth', index: 4, label: '웃는 입', cue: '입을 열고 크게 웃는 모양을 유지해주세요.'},
  {part: 'mouth', index: 5, label: '아 모양', cue: '소리를 내지 않아도 됩니다. 아 모양으로 입을 열어주세요.'},
  {part: 'mouth', index: 6, label: '이 모양', cue: '입을 옆으로 벌려 이 모양을 만들어주세요.'},
  {part: 'mouth', index: 7, label: '우 모양', cue: '입술을 앞으로 모아 우 모양을 만들어주세요.'},
  {part: 'mouth', index: 8, label: '오 모양', cue: '입을 둥글게 열어 오 모양을 만들어주세요.'},
  {part: 'mouth', index: 9, label: '슬픈 입', cue: '입꼬리를 아래로 내려주세요.'},
  {part: 'mouth', index: 10, label: '삐친 입', cue: '입을 다문 채 입술을 살짝 내밀어주세요.'},
  {part: 'mouth', index: 11, label: '힘준 입', cue: '입술이나 이를 가볍게 붙여 힘준 표정을 지어주세요. 아프게 힘주지는 마세요.'},
  {part: 'mouth', index: 12, label: '씨익 웃기', cue: '한쪽 입꼬리만 올려 비대칭으로 웃어주세요.'},
];

export function featureVector(values: Record<string, number>): number[] | null {
  if (!values || !featureKeys.every(k => typeof values[k] === 'number' && Number.isFinite(values[k]))) return null;
  return featureKeys.map(k => Math.max(0, Math.min(1, values[k])));
}

function median(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

export function summarizeSamples(samples: number[][]): Stats {
  if (samples.length < 18) throw new Error('얼굴이 확인된 새 프레임이 부족합니다. 카메라를 보고 다시 측정해주세요.');
  if (samples.some(s => s.length !== featureKeys.length || s.some(v => !Number.isFinite(v) || v < 0 || v > 1))) throw new Error('측정값을 읽지 못했습니다. 다시 측정해주세요.');
  const center = featureKeys.map((_, i) => median(samples.map(s => s[i])));
  const spread = center.map((m, i) => 1.4826 * median(samples.map(s => Math.abs(s[i] - m))));
  if (Math.max(...spread) > 0.16) throw new Error('측정 중 표정이 많이 바뀌었습니다. 같은 표정을 유지하며 다시 측정해주세요.');
  return { center, spread, count: samples.length };
}

export function makeTemplate(neutral: Stats, stats: Stats, part: Part, index: number, existing: Template[]): Template {
  const signal = indices[part].filter(i => Math.abs(stats.center[i] - neutral.center[i]) > Math.max(0.06, neutral.spread[i] * 4, stats.spread[i] * 3));
  if (!signal.length) throw new Error('무표정과 차이가 작습니다. 표정을 조금 더 분명히 짓거나 이 단계를 건너뛰세요.');
  const similar = existing.find(t => t.part === part && t.index !== index && indices[part].every(i => Math.abs(t.center[i] - stats.center[i]) < Math.max(0.055, (t.spread[i] + stats.spread[i]) * 2)));
  if (similar) throw new Error('이미 등록한 표정과 너무 비슷합니다. 다른 모양으로 다시 측정하거나 건너뛰세요.');
  return { ...stats, part, index };
}

export function matchPersonal(profile: PersonalProfile, vector: number[], part: Part, current = 0): number | null {
  const templates = profile.templates.filter(t => t.part === part);
  if (!templates.length) return null;
  const active = indices[part].map(i => {
    const changes = templates.map(t => t.center[i] - profile.neutral.center[i]);
    return { i, low: Math.min(0, ...changes), high: Math.max(0, ...changes), scale: Math.max(...changes.map(Math.abs)) };
  })
    .filter(({i, scale}) => scale > Math.max(0.06, profile.neutral.spread[i] * 4))
    .map(axis => ({...axis, scale: Math.max(0.08, axis.scale)}));
  if (!active.length) return 0;
  const observed = active.map(({i, low, high, scale}) => {
    const delta = vector[i] - profile.neutral.center[i];
    // Amplify expression changes only; neutral jitter stays neutral and strong poses saturate.
    const clean = Math.abs(delta) <= Math.max(0.015, profile.neutral.spread[i] * 2.5) ? 0 : delta;
    const limit = (v: number) => Math.max(low, Math.min(high, v)) / scale;
    return { raw: limit(clean), amplified: limit(clean * responseGain(profile)) };
  });
  const direction = observed.map(v => v.amplified - v.raw);
  const energy = direction.reduce((sum, v) => sum + v * v, 0);
  const neutralDistance = Math.sqrt(observed.reduce((sum, v) => sum + v.raw * v.raw, 0) / active.length);
  const jaw = featureKeys.indexOf('jawOpen');
  const ranked = templates.map(template => {
    const target = active.map(({i, scale}) => (template.center[i] - profile.neutral.center[i]) / scale);
    // Accept a weaker version without pushing an exact recorded pose into another expression.
    const amount = energy ? Math.max(0, Math.min(1, target.reduce((sum, v, k) => sum + (v - observed[k].raw) * direction[k], 0) / energy)) : 0;
    const distance = Math.sqrt(target.reduce((sum, v, k) => sum + (observed[k].raw + amount * direction[k] - v) ** 2, 0) / active.length);
    const rawDistance = Math.sqrt(target.reduce((sum, v, k) => sum + (observed[k].raw - v) ** 2, 0) / active.length);
    return { template, distance, rawDistance };
  }).sort((a, b) => a.rawDistance - b.rawDistance);
  const eligible = ranked.filter(({template: t, distance: d}) => {
    if (part === 'mouth' && vector[jaw] > Math.max(profile.neutral.center[jaw] + 0.12, t.center[jaw] + 0.12)) return false;
    return d < (t.index === current ? 0.5 : 0.36) && d < neutralDistance * (t.index === current ? 0.9 : 0.72);
  });
  if (!eligible.length) return 0;
  if (eligible[1] && eligible[1].rawDistance - eligible[0].rawDistance < 0.08) {
    return eligible.find(r => r.template.index === current)?.template.index || 0;
  }
  return eligible[0].template.index;
}

export function validProfile(value: unknown): value is PersonalProfile {
  const p = value as PersonalProfile;
  const stats = (s: Stats) => s && Array.isArray(s.center) && Array.isArray(s.spread) && s.center.length === featureKeys.length && s.spread.length === featureKeys.length && s.center.every(n => Number.isFinite(n) && n >= 0 && n <= 1) && s.spread.every(n => Number.isFinite(n) && n >= 0 && n <= 1) && Number.isInteger(s.count) && s.count >= 18;
  return Boolean(p && p.version === 1 && typeof p.id === 'string' && typeof p.name === 'string' && p.name.length <= 40 && (p.responseGain === undefined || (Number.isFinite(p.responseGain) && p.responseGain >= 1 && p.responseGain <= 2.5)) && stats(p.neutral) && Array.isArray(p.templates) && p.templates.length > 0 && p.templates.length <= 22 && p.templates.every(t => stats(t) && ['eyes', 'mouth'].includes(t.part) && Number.isInteger(t.index) && t.index >= 2 && t.index <= 12));
}

export function readProfiles(storage: Pick<Storage, 'getItem'>): ProfileStore {
  try {
    const data = JSON.parse(storage.getItem(PROFILE_KEY) || '{}');
    const profiles = Array.isArray(data.profiles) ? data.profiles.filter(validProfile) : [];
    return { profiles, activeId: profiles.some(p => p.id === data.activeId) ? data.activeId : null };
  } catch { return { activeId: null, profiles: [] }; }
}
