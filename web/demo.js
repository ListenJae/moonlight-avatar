(() => {
  const $ = id => document.getElementById(id);
  const eyeNames = ['추적 (기본)', '기본 원화', '부드러움', '행복', '눈 감기', '화면 왼쪽 윙크', '화면 오른쪽 윙크', '화남', '슬픔', '놀람', '의심', '졸림', '눈물'];
  const mouthNames = ['립싱크 (기본)', '기본 원화', '미소', '활짝 미소', '웃음', '아', '이', '우', '오', '슬픔', '삐침', '이를 악묾', '씨익'];
  let controls = [], initialized = false;
  let ownsFullscreen = false;
  function showAvatarOnly(enabled) {
    document.body.classList.toggle('avatar-only', enabled);
    $(enabled ? 'demoExitFocus' : 'demoFocus').focus();
  }
  async function restoreControls() {
    showAvatarOnly(false);
    if (ownsFullscreen && document.fullscreenElement) {
      try { await document.exitFullscreen(); } catch {}
    }
    ownsFullscreen = false;
  }
  $('demoFocus').onclick = async () => {
    showAvatarOnly(true);
    if (!document.fullscreenElement && document.documentElement.requestFullscreen) {
      try { await document.documentElement.requestFullscreen(); ownsFullscreen = true; } catch {}
    }
  };
  $('demoExitFocus').onclick = restoreControls;
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && document.body.classList.contains('avatar-only')) restoreControls();
  });
  document.addEventListener('fullscreenchange', () => {
    if (!document.fullscreenElement && document.body.classList.contains('avatar-only')) {
      ownsFullscreen = false;
      showAvatarOnly(false);
    }
  });
  function selectOptions(id, names, parameter) {
    const select = $(id);
    names.forEach((name, index) => select.add(new Option(`${index} · ${name}`, String(index))));
    select.disabled = false;
    select.onchange = () => {
      window.MoonlightRig.setAutomaticExpressions(false);
      $('demoAutomatic').checked = false;
      window.MoonlightRig.setManualParameters({ [parameter]: Number(select.value) });
    };
  }
  function initialize() {
    const specs = window.MoonlightRig.getParameters();
    if (!specs.length) return;
    initialized = true;
    selectOptions('demoEyes', eyeNames, 'ParamPremadeEyes');
    selectOptions('demoMouth', mouthNames, 'ParamPremadeMouth');
    $('demoParamCount').textContent = `${specs.length}개 연결됨`;
    for (const spec of specs.filter(s => !s.id.startsWith('ParamPremade'))) {
      const row = document.createElement('div'); row.className = 'demo-param';
      const label = document.createElement('label'); label.htmlFor = spec.id; label.textContent = spec.name;
      const output = document.createElement('output'); output.htmlFor = spec.id;
      const slider = document.createElement('input'); slider.type = 'range'; slider.id = spec.id;
      slider.setAttribute('aria-label', spec.id); slider.title = spec.id;
      slider.min = spec.min; slider.max = spec.max; slider.step = (spec.max - spec.min) > 5 ? '.1' : '.01'; slider.value = spec.default;
      slider.oninput = () => window.MoonlightRig.setManualParameters({ [spec.id]: Number(slider.value) });
      label.append(output); row.append(label, slider); $('demoParameters').append(row);
      controls.push({ spec, slider, output });
    }
  }
  $('demoReset').onclick = () => {
    window.MoonlightRig.resetManual(); window.MoonlightRig.setTracking(false); $('demoTracking').checked = false;
  };
  $('demoTracking').onchange = () => {
    window.MoonlightRig.resetManual(); window.MoonlightRig.setTracking($('demoTracking').checked);
  };
  $('demoAutomatic').onchange = () => window.MoonlightRig.setAutomaticExpressions($('demoAutomatic').checked);
  $('demoDownload').onclick = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(window.MoonlightRig.getValues(), null, 2)], { type: 'application/json' }));
    const link = document.createElement('a'); link.href = url; link.download = 'moonlight-v13-pose.json'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  setInterval(() => {
    if (!initialized) initialize();
    const values = window.MoonlightRig.getValues();
    const expression = window.MoonlightRig.getExpressionState();
    $('demoAutomatic').checked = expression.automatic;
    $('demoExpressionStatus').textContent = expression.preview ? '보정용 표정을 보여주고 있습니다.' : `${expression.automatic ? '자동' : '수동'}${expression.profileName ? ' · ' + expression.profileName : ''} · ${expression.label}`;
    for (const id of ['demoAutomatic', 'demoTracking', 'demoReset', 'demoEyes', 'demoMouth']) $(id).disabled = expression.preview || (!initialized && ['demoEyes', 'demoMouth'].includes(id));
    for (const { spec, slider, output } of controls) {
      slider.disabled = expression.preview;
      if (document.activeElement !== slider) slider.value = values[spec.id] ?? spec.default;
      output.textContent = Number(values[spec.id] ?? spec.default).toFixed(2);
    }
    if (initialized) {
      if (document.activeElement !== $('demoEyes')) $('demoEyes').value = String(Math.round(values.ParamPremadeEyes || 0));
      if (document.activeElement !== $('demoMouth')) $('demoMouth').value = String(Math.round(values.ParamPremadeMouth || 0));
    }
    $('poseValues').value = JSON.stringify(values, null, 2);
  }, 200);
  function connect() {
    const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/ws/dashboard`);
    ws.onopen = () => { $('demoConnection').textContent = '트래커 연결됨 · 입력 대기'; $('demoConnection').className = 'pill warn'; };
    ws.onmessage = event => {
      const msg = JSON.parse(event.data);
      if (msg.type === 'state') { window.MoonlightRig.setRigSettings(msg.data.rig); return; }
      if (msg.type !== 'telemetry') return;
      window.MoonlightRig.setParameters(msg.data.live2d || {}, msg.data.face_detected, msg.data.timestamp, msg.data.active_expressions, msg.data.blendshapes);
      window.dispatchEvent(new CustomEvent('moonlight-tracking', { detail: msg.data }));
      $('demoConnection').textContent = `${msg.data.source} · ${msg.data.fps || 0} FPS`;
      $('demoConnection').className = 'pill ' + (msg.data.face_detected ? 'ok' : 'warn');
    };
    ws.onclose = () => { $('demoConnection').textContent = '트래커 재연결 중'; setTimeout(connect, 1500); };
  }
  connect();
})();
