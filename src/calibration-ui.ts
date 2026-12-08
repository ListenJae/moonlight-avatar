import { PROFILE_KEY, calibrationSteps, featureVector, makeTemplate, readProfiles, responseGain, summarizeSamples, type Stats, type Template, type PersonalProfile } from './expression-calibration';

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const rig = () => (window as any).MoonlightRig;
let store: ReturnType<typeof readProfiles> = { activeId: null, profiles: [] };
try { store = readProfiles(localStorage); } catch {}
let stepIndex = 0;
let neutral: Stats | null = null;
let templates: Template[] = [];
let editing: PersonalProfile | null = null;
let active = false;
let phase: 'ready' | 'countdown' | 'sampling' | 'complete' = 'ready';
let phaseAt = 0;
let lastFaceAt = -Infinity;
let lastCaptureStamp = -Infinity;
let samples: Array<{ at: number; vector: number[] }> = [];
let interrupted = false;
let profileName = '';

function message(text: string, error = false) {
  if ($('calMessage').textContent !== text) $('calMessage').textContent = text;
  $('calMessage').className = error ? 'cal-message err' : 'cal-message';
}

function refreshProfiles() {
  const select = $<HTMLSelectElement>('calProfiles');
  select.replaceChildren(new Option('기본 자동 판정', ''));
  store.profiles.forEach(p => select.add(new Option(p.name, p.id)));
  select.value = store.activeId || '';
  const current = store.profiles.find(p => p.id === store.activeId);
  $('calSummary').textContent = current ? `${current.name} · 표정 신호 ${current.templates.length}개 적용 중` : '내 표정을 한 번 등록하면 나에게 맞는 원화로 자동 전환됩니다.';
  $<HTMLButtonElement>('calRedo').disabled = !current;
  $<HTMLInputElement>('calSensitivity').value = String(responseGain(current));
  $<HTMLInputElement>('calSensitivity').disabled = !current;
  $('calSensitivityValue').textContent = `${responseGain(current).toFixed(1)}×`;
}

function persist() {
  try { localStorage.setItem(PROFILE_KEY, JSON.stringify(store)); return true; }
  catch { message('이 브라우저에 설정을 저장하지 못했습니다. 저장 공간/브라우저 설정을 확인해주세요.', true); return false; }
}

function showStep() {
  phase = 'ready'; samples = []; interrupted = false;
  const step = calibrationSteps[stepIndex];
  $('calStep').textContent = `${stepIndex + 1} / ${calibrationSteps.length} · 등록 ${templates.length}개`;
  $('calTitle').textContent = step.label;
  $('calCue').textContent = step.cue;
  $('calProgress').setAttribute('value', '0');
  $<HTMLButtonElement>('calRecord').textContent = '3초 뒤 측정';
  $('calNext').hidden = true;
  $<HTMLButtonElement>('calSkip').disabled = stepIndex === 0;
  $('calSkip').hidden = stepIndex === calibrationSteps.length - 1;
  $<HTMLButtonElement>('calFinish').disabled = !neutral || !templates.length;
  rig().previewExpression(step.part === 'eyes' ? step.index : step.part === 'mouth' ? 1 : 0, step.part === 'mouth' ? step.index : 0);
  message(stepIndex === 0 ? '먼저 평소 얼굴을 2초간 측정합니다.' : '모델이 보여주는 부분을 따라 해주세요. 어려우면 건너뛸 수 있습니다.');
}

function start(recalibrate: boolean) {
  if (!rig()?.getParameters().length) return;
  editing = recalibrate ? store.profiles.find(p => p.id === store.activeId) || null : null;
  profileName = editing?.name || $<HTMLInputElement>('calName').value.trim() || `체험자 ${store.profiles.length + 1}`;
  stepIndex = 0; neutral = null; templates = []; active = true;
  $('calWizard').hidden = false;
  $('calSetup').hidden = true;
  showStep();
}

function stop() {
  active = false; phase = 'ready'; samples = [];
  $('calWizard').hidden = true; $('calSetup').hidden = false;
  rig().endExpressionPreview();
}

function advance() {
  if (stepIndex + 1 < calibrationSteps.length) { stepIndex++; showStep(); }
  else { message('등록을 마쳤습니다. 적용하고 체험하기를 눌러주세요.'); $('calNext').hidden = true; $<HTMLButtonElement>('calSkip').disabled = true; }
}

function completeCapture() {
  phase = 'ready';
  try {
    if (interrupted || samples.length < 18 || samples[samples.length - 1].at - samples[0].at < 1400) throw new Error('얼굴이 충분히 오래 확인되지 않았습니다. 정면을 보고 다시 측정해주세요.');
    const stats = summarizeSamples(samples.map(s => s.vector));
    const step = calibrationSteps[stepIndex];
    if (!step.part) neutral = stats;
    else {
      const other = templates.filter(t => !(t.part === step.part && t.index === step.index));
      const template = makeTemplate(neutral!, stats, step.part, step.index, other);
      templates = [...other, template];
    }
    phase = 'complete';
    message(`${step.label} 측정 완료. 다음으로 가거나 다시 측정할 수 있습니다.`);
    $<HTMLButtonElement>('calRecord').textContent = '다시 측정';
    $('calNext').hidden = stepIndex === calibrationSteps.length - 1;
    $<HTMLButtonElement>('calFinish').disabled = !templates.length;
  } catch (error) {
    message(error instanceof Error ? error.message : '측정에 실패했습니다.', true);
    $<HTMLButtonElement>('calRecord').textContent = '다시 측정';
  }
  samples = [];
}

$('calStart').onclick = () => start(false);
$('calRedo').onclick = () => start(true);
$('calCancel').onclick = () => { stop(); message('보정을 취소했습니다. 이전 설정으로 돌아갔습니다.'); };
$('calNext').onclick = advance;
$('calSkip').onclick = advance;
$('calRecord').onclick = () => {
  if (performance.now() - lastFaceAt > 350) return;
  phase = 'countdown'; phaseAt = performance.now(); samples = []; interrupted = false; lastCaptureStamp = -Infinity;
  $('calNext').hidden = true;
};
$('calFinish').onclick = () => {
  if (!neutral || !templates.length) return;
  const profile: PersonalProfile = { version: 1, id: editing?.id || crypto.randomUUID(), name: profileName.slice(0, 40), createdAt: new Date().toISOString(), neutral, templates, responseGain: responseGain(editing) };
  const previous = store;
  let latest = store;
  try { latest = readProfiles(localStorage); } catch {}
  store = { activeId: profile.id, profiles: [...latest.profiles.filter(p => p.id !== profile.id), profile] };
  if (!persist()) { store = previous; return; }
  stop();
  rig().setPersonalProfile(profile); rig().resetManual(); rig().setAutomaticExpressions(true); rig().setTracking(true);
  $<HTMLInputElement>('demoTracking').checked = true;
  refreshProfiles();
  message(`${profile.name} 설정을 적용했습니다. 이제 자유롭게 표정을 지어보세요.`);
};
$('calProfiles').onchange = () => {
  const previous = store.activeId;
  store.activeId = $<HTMLSelectElement>('calProfiles').value || null;
  if (!persist()) { store.activeId = previous; refreshProfiles(); return; }
  rig().setPersonalProfile(store.profiles.find(p => p.id === store.activeId) || null);
  rig().setAutomaticExpressions(true);
  refreshProfiles();
};
$('calSensitivity').oninput = () => {
  const gain = Number($<HTMLInputElement>('calSensitivity').value);
  if (!Number.isFinite(gain) || gain < 1 || gain > 2.5) return;
  const previous = store;
  let latest = store;
  try { latest = readProfiles(localStorage); } catch {}
  const current = latest.profiles.find(p => p.id === store.activeId);
  if (!current) { store = latest; refreshProfiles(); return; }
  const profile = {...current, responseGain: gain};
  store = {...latest, activeId: profile.id, profiles: latest.profiles.map(p => p.id === profile.id ? profile : p)};
  if (!persist()) { store = previous; refreshProfiles(); return; }
  rig().setPersonalProfile(profile);
  $('calSensitivityValue').textContent = `${gain.toFixed(1)}×`;
};

window.addEventListener('moonlight-tracking', ((event: CustomEvent) => {
  const d = event.detail;
  const vector = d.face_detected === true ? featureVector(d.blendshapes) : null;
  const now = performance.now();
  if (vector && Number.isFinite(d.timestamp)) {
    // Repeated relay packets are not additional calibration samples.
    if (d.timestamp > lastCaptureStamp) {
      lastFaceAt = now;
      if (active && phase === 'sampling') samples.push({ at: now, vector });
      lastCaptureStamp = d.timestamp;
    }
  }
}) as EventListener);

setInterval(() => {
  const now = performance.now();
  const fresh = now - lastFaceAt <= 350;
  const busy = phase === 'countdown' || phase === 'sampling';
  $<HTMLButtonElement>('calStart').disabled = !rig()?.getParameters().length;
  $<HTMLButtonElement>('calRecord').disabled = !fresh || busy;
  if (!active) return;
  $('calFace').textContent = fresh ? '얼굴 확인됨' : '카메라를 보고 얼굴이 잡힐 때까지 기다려주세요';
  $<HTMLButtonElement>('calSkip').disabled = busy || stepIndex === 0;
  $<HTMLButtonElement>('calFinish').disabled = busy || !neutral || !templates.length;
  if (phase === 'countdown') {
    const remaining = 3 - Math.floor((now - phaseAt) / 1000);
    message(`${Math.max(1, remaining)}초 뒤 측정합니다. 안내된 표정을 준비해주세요.`);
    if (now - phaseAt >= 3000) {
      phase = 'sampling'; phaseAt = now; samples = []; interrupted = false;
      message('측정 중 · 같은 표정을 2초간 유지해주세요.');
    }
  } else if (phase === 'sampling') {
    if (now - lastFaceAt > 500) interrupted = true;
    $<HTMLProgressElement>('calProgress').value = Math.min(2, (now - phaseAt) / 1000);
    if (now - phaseAt >= 2000) completeCapture();
  }
}, 100);

refreshProfiles();
window.addEventListener('storage', event => {
  if (event.key !== PROFILE_KEY || active) return;
  try { store = readProfiles(localStorage); refreshProfiles(); } catch {}
});
