export type ParameterSpec = { id: string; min: number; max: number; default: number };

const HOLD_MS = 350;
const isSelector = (id: string) => id === 'ParamPremadeEyes' || id === 'ParamPremadeMouth';

type RigSettings = { manual_overrides?: Record<string, number>; profile?: { expressions?: Array<{name: string; overrides: Record<string, number>}> } };
export function controlValues(values: Record<string, number>, active: string[], settings: RigSettings) {
  const ids = new Set(Object.keys(settings?.manual_overrides || {}));
  for (const expression of settings?.profile?.expressions || []) {
    if (active.includes(expression.name)) for (const id of Object.keys(expression.overrides || {})) ids.add(id);
  }
  return Object.fromEntries([...ids].filter(id => id in values).map(id => [id, values[id]]));
}

// The server already filters camera noise. This short, time-based filter fills the gaps between packets.
export class TrackingProcessor {
  private output: Record<string, number>;
  private target: Record<string, number> = {};
  private controls: Record<string, number> = {};
  private selectors: Record<string, number> = {};
  private lastFaceAt = -Infinity;
  private lastTimestamp: number | undefined;
  private facePresent = false;
  private recoverUntil = 0;

  constructor(private specs: ParameterSpec[]) {
    this.output = Object.fromEntries(specs.map(p => [p.id, p.default]));
  }

  private clean(values: Record<string, number>) {
    const result: Record<string, number> = {};
    if (!values || typeof values !== 'object' || Array.isArray(values)) return result;
    for (const p of this.specs) {
      const value = values[p.id];
      if (typeof value !== 'number' || !Number.isFinite(value)) continue;
      const bounded = Math.max(p.min, Math.min(p.max, value));
      result[p.id] = isSelector(p.id) ? Math.round(bounded) : bounded;
    }
    return result;
  }

  receive(values: Record<string, number>, detected: boolean, now: number, timestamp?: number, controls: Record<string, number> = {}) {
    const input = this.clean(values);
    this.controls = this.clean(controls);
    for (const p of this.specs) if (isSelector(p.id) && p.id in input) this.selectors[p.id] = input[p.id];
    const stamped = typeof timestamp === 'number' && Number.isFinite(timestamp);
    const freshFrame = !stamped || this.lastTimestamp === undefined || timestamp > this.lastTimestamp;
    this.facePresent = detected === true;
    if (this.facePresent && freshFrame && Object.keys(input).length) {
      if (now - this.lastFaceAt > HOLD_MS) this.recoverUntil = now + 250;
      this.lastFaceAt = now;
      for (const p of this.specs) {
        if (!(p.id in input)) continue;
        const deadband = p.id.startsWith('ParamAngle') ? 0.06 : p.id.startsWith('ParamBodyAngle') ? 0.04 : p.id.startsWith('ParamEyeBall') ? 0.006 : 0;
        if (!(p.id in this.target) || Math.abs(input[p.id] - this.target[p.id]) > deadband) this.target[p.id] = input[p.id];
      }
    }
    if (stamped && (this.lastTimestamp === undefined || timestamp > this.lastTimestamp)) this.lastTimestamp = timestamp;
  }

  isLive(now: number) { return this.facePresent && now - this.lastFaceAt <= HOLD_MS; }

  seed(values: Record<string, number>, now: number) {
    Object.assign(this.output, this.clean(values));
    this.recoverUntil = now + 250;
  }

  sample(dt: number, now: number) {
    dt = Math.max(0, Math.min(0.05, Number.isFinite(dt) ? dt : 0));
    const held = now - this.lastFaceAt <= HOLD_MS;
    for (const p of this.specs) {
      const controlled = p.id in this.controls;
      if (isSelector(p.id)) {
        // IDs are choices, not continuous motion: interpolation would flash unrelated expressions.
        this.output[p.id] = this.controls[p.id] ?? this.selectors[p.id] ?? p.default;
        continue;
      }
      const desired = controlled ? this.controls[p.id] : held ? this.target[p.id] ?? p.default : p.default;
      const current = this.output[p.id];
      const distance = desired - current;
      const span = Math.max(0.001, p.max - p.min);
      const head = p.id.startsWith('ParamAngle');
      const body = p.id.startsWith('ParamBodyAngle');
      let tau = 0.06;
      if (/^ParamEye[LR]Open$/.test(p.id)) tau = distance < 0 ? 0.012 : 0.025;
      else if (p.id === 'ParamMouthOpenY') tau = 0.025;
      else if (p.id.startsWith('ParamEyeBall')) tau = 0.04;
      else if (head || body) tau = (body ? 0.11 : 0.065) / (1 + Math.min(2, Math.abs(distance) / span * 8));
      if (!held && !controlled) tau = 0.28;
      else if (now < this.recoverUntil && (head || body)) tau = Math.max(tau, 0.12);
      const step = distance * -Math.expm1(-dt / tau);
      const limit = head || body ? span * 3 * dt : Infinity;
      this.output[p.id] = Math.max(p.min, Math.min(p.max, current + Math.max(-limit, Math.min(limit, step))));
    }
    return { ...this.output };
  }
}
