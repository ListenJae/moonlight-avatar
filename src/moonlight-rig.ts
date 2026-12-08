import { CubismFramework, LogLevel } from './CubismWebFramework-5-r.5/src/live2dcubismframework';
import { CubismUserModel } from './CubismWebFramework-5-r.5/src/model/cubismusermodel';
import { CubismMatrix44 } from './CubismWebFramework-5-r.5/src/math/cubismmatrix44';
import { CubismShaderManager_WebGL } from './CubismWebFramework-5-r.5/src/rendering/cubismshader_webgl';
import { installExpressionLayers, expressionIndex } from './expression-layers';
import { TrackingProcessor, controlValues } from './tracking-processor';
import { AutomaticExpressions, eyeNames, mouthNames } from './automatic-expressions';
import { PROFILE_KEY, readProfiles, validProfile, type PersonalProfile } from './expression-calibration';

const MODEL_URL = '/static/models/moonlight-v13/moonlight-detective-v13.model3.json';
const SHADERS = '/static/vendor/shaders/WebGL/';
const status = document.getElementById('rigModelStatus')!;
let processor: TrackingProcessor;
let pendingInput: Parameters<TrackingProcessor['receive']>;
let rigSettings = {};
let tracking = true;
let automaticExpressions = true;
let remoteExpression = false;
const expressionSelector = new AutomaticExpressions();
let personalProfile: PersonalProfile | null = null;
let previewBackup: { tracking: boolean; automatic: boolean; manual: Record<string, number> } | null = null;
let manual: Record<string, number> = {};
let runningRig: TrackedModel;
let parameterSpecs: Array<{ id: string; name: string; min: number; max: number; default: number }> = [];

function applyPersonalProfile(profile: PersonalProfile | null) {
  if (profile !== null && !validProfile(profile)) throw new Error('표정 보정 설정을 읽을 수 없습니다.');
  personalProfile = profile;
  expressionSelector.setProfile(profile);
}

function loadPersonalProfile() {
  try {
    const store = readProfiles(localStorage);
    applyPersonalProfile(store.profiles.find(p => p.id === store.activeId) || null);
  } catch { applyPersonalProfile(null); }
}
loadPersonalProfile();
window.addEventListener('storage', event => { if (event.key === PROFILE_KEY) loadPersonalProfile(); });

async function asset(url: string): Promise<ArrayBuffer> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status}: ${url}`);
  return response.arrayBuffer();
}

class TrackedModel extends CubismUserModel {
  private ids: string[] = [];
  private setExpressions: (values: Record<string, number>) => void;
  prepare(names: Record<string, string>) {
    if (!this._model) throw new Error('v13 모델을 읽을 수 없습니다.');
    this.ids = Array.from(this._model.getModel().parameters.ids);
    const p = this._model.getModel().parameters;
    parameterSpecs = this.ids.map((id, i) => ({ id, name: names[id] || id, min: p.minimumValues[i], max: p.maximumValues[i], default: p.defaultValues[i] }));
    processor = new TrackingProcessor(parameterSpecs);
    if (pendingInput) processor.receive(...pendingInput);
    this.setExpressions = installExpressionLayers(this._model);
    this._model.saveParameters();
  }
  updateTracked(dt: number, now: number) {
    this._model.loadParameters();
    const processed = tracking ? processor.sample(dt, now) : {};
    for (let index = 0; index < this.ids.length; index++) {
      const value = processed[this.ids[index]];
      if (Number.isFinite(value)) this._model.setParameterValueByIndex(index, value);
    }
    if (tracking) this._physics?.evaluate(this._model, dt);
    if (tracking && automaticExpressions && !remoteExpression) {
      const expression = expressionSelector.sample(now);
      this._model.setParameterValueById(CubismFramework.getIdManager().getId('ParamPremadeEyes'), expression.eyes);
      this._model.setParameterValueById(CubismFramework.getIdManager().getId('ParamPremadeMouth'), expression.mouth);
    }
    for (let index = 0; index < this.ids.length; index++) {
      const value = manual[this.ids[index]];
      if (Number.isFinite(value)) this._model.setParameterValueByIndex(index, value);
    }
    this.setExpressions(this.values());
    this._model.update();
  }
  values() {
    return Object.fromEntries(this.ids.map((id, i) => [id, this._model.getParameterValueByIndex(i)]));
  }
  fit(aspect: number) {
    const scale = .92 * Math.min(2 * aspect / this._model.getCanvasWidth(), 2 / this._model.getCanvasHeight());
    const matrix = new CubismMatrix44();
    matrix.scale(scale / aspect, scale);
    return matrix;
  }
}

async function start() {
  const canvas = document.getElementById('rigCanvas') as HTMLCanvasElement;
  const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true });
  if (!gl) throw new Error('WebGL2를 사용할 수 없습니다. Chrome에서 하드웨어 가속을 확인해주세요.');
  CubismFramework.startUp({ logFunction: console.log, loggingLevel: LogLevel.LogLevel_Error });
  CubismFramework.initialize();
  const base = new URL(MODEL_URL, location.href);
  const response = await fetch(base);
  if (!response.ok) throw new Error('모델 목록을 불러오지 못했습니다.');
  const refs = (await response.json()).FileReferences;
  const rig = new TrackedModel();
  rig.loadModel(await asset(new URL(refs.Moc, base).href), true);
  const displayInfo = await (await fetch(new URL(refs.DisplayInfo, base))).json();
  rig.prepare(Object.fromEntries(displayInfo.Parameters.map(p => [p.Id, p.Name])));
  runningRig = rig;
  if (refs.Physics) {
    const physics = await asset(new URL(refs.Physics, base).href);
    rig.loadPhysics(physics, physics.byteLength);
  }
  rig.createRenderer(canvas.width, canvas.height);
  const renderer = rig.getRenderer();
  renderer.startUp(gl);
  renderer.setIsPremultipliedAlpha(true);
  await Promise.all(refs.Textures.map(async (path: string, index: number) => {
    const image = new Image();
    image.src = new URL(path, base).href;
    await image.decode();
    const texture = gl.createTexture();
    if (!texture) throw new Error('텍스처 생성 실패');
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.generateMipmap(gl.TEXTURE_2D);
    renderer.bindTexture(index, texture);
  }));
  renderer.loadShaders(SHADERS);
  const shaders = CubismShaderManager_WebGL.getInstance().getShader(gl);
  const timeout = performance.now() + 15000;
  while (!shaders._isShaderLoaded) {
    if (performance.now() > timeout) throw new Error('렌더러 로딩 시간 초과. 새로고침해주세요.');
    await new Promise(resolve => setTimeout(resolve, 50));
  }
  const resize = () => {
    const box = canvas.parentElement!.getBoundingClientRect();
    const density = Math.min(devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.round(box.width * density));
    canvas.height = Math.max(1, Math.round(box.height * density));
    renderer.setMvpMatrix(rig.fit(canvas.width / canvas.height));
  };
  new ResizeObserver(resize).observe(canvas.parentElement!);
  resize();
  let previous = performance.now();
  let stopped = false;
  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault(); stopped = true;
    status.textContent = '그래픽 연결이 끊겼습니다. 새로고침해주세요.';
    status.className = 'pill err';
  });
  const render = (now: number) => {
    if (stopped) return;
    try {
      rig.updateTracked(Math.min(.1, (now - previous) / 1000), now);
      previous = now;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      renderer.setRenderState(null, [0, 0, canvas.width, canvas.height]);
      renderer.drawModel(SHADERS);
      const live = processor.isLive(now);
      status.textContent = previewBackup ? '보정용 표정 미리보기' : !tracking ? 'v13 · 수동 포즈' : live ? 'v13 · 얼굴 추적 중' : 'v13 · 얼굴 입력 대기';
      status.className = 'pill ' + (live || !tracking ? 'ok' : 'warn');
      canvas.dataset.modelLoaded = 'v13';
      requestAnimationFrame(render);
    } catch (error) {
      stopped = true; fail(error);
    }
  };
  requestAnimationFrame(render);
}

function fail(error: unknown) {
  console.error('Moonlight v13 renderer:', error);
  status.textContent = error instanceof Error ? error.message : '모델 로딩 실패';
  status.className = 'pill err';
}

(window as any).MoonlightRig = {
  setRigSettings(settings: Parameters<typeof controlValues>[2]) { rigSettings = settings || {}; },
  setParameters(values: Record<string, number>, tracked: boolean, timestamp?: number, activeExpressions: string[] = [], blendshapes: Record<string, number> = {}) {
    const now = performance.now();
    remoteExpression = activeExpressions.length > 0;
    expressionSelector.receive(blendshapes, values, tracked, now, timestamp);
    pendingInput = [values, tracked, now, timestamp, controlValues(values, activeExpressions, rigSettings)];
    processor?.receive(...pendingInput);
  },
  getParameters: () => parameterSpecs.map(p => ({ ...p })),
  getValues: () => runningRig?.values() || {},
  setPersonalProfile: applyPersonalProfile,
  previewExpression(eyes: number, mouth: number) {
    if (!previewBackup) previewBackup = { tracking, automatic: automaticExpressions, manual: { ...manual } };
    tracking = false; automaticExpressions = false;
    manual = { ParamPremadeEyes: expressionIndex(eyes), ParamPremadeMouth: expressionIndex(mouth) };
  },
  endExpressionPreview() {
    if (!previewBackup) return;
    processor?.seed(runningRig?.values() || {}, performance.now());
    tracking = previewBackup.tracking; automaticExpressions = previewBackup.automatic; manual = previewBackup.manual;
    previewBackup = null;
    expressionSelector.reset();
  },
  getExpressionState() {
    const values = runningRig?.values() || {};
    const eyes = expressionIndex(values.ParamPremadeEyes), mouth = expressionIndex(values.ParamPremadeMouth);
    return { automatic: automaticExpressions, eyes, mouth, preview: Boolean(previewBackup), profileName: personalProfile?.name || '', label: `${eyeNames[eyes]} · ${mouthNames[mouth]}` };
  },
  setAutomaticExpressions(enabled: boolean) {
    automaticExpressions = Boolean(enabled);
    if (enabled) {
      delete manual.ParamPremadeEyes; delete manual.ParamPremadeMouth;
      expressionSelector.reset();
    }
  },
  setTracking(enabled: boolean) {
    if (enabled && !tracking && runningRig) {
      processor.seed(runningRig.values(), performance.now());
      expressionSelector.reset();
    }
    tracking = Boolean(enabled);
  },
  resetManual: () => { manual = {}; },
  setManualParameters(values: Record<string, number | null>) {
    for (const [id, value] of Object.entries(values)) {
      const spec = parameterSpecs.find(p => p.id === id);
      if (!spec) throw new Error(`알 수 없는 파라미터: ${id}`);
      if (value === null) { delete manual[id]; continue; }
      if (typeof value !== 'number' || !Number.isFinite(value)) throw new Error(`유효한 숫자가 필요합니다: ${id}`);
      manual[id] = id.startsWith('ParamPremade') ? expressionIndex(value) : Math.max(spec.min, Math.min(spec.max, value));
    }
  },
  modelUrl: MODEL_URL
};
start().catch(fail);
