(() => {
  const $ = (id) => document.getElementById(id);

  let state = null;
  let latestLive2d = {};
  let activeSourceTab = 'webcam';
  let paramControls = {};

  async function api(path, method = 'GET', body = null) {
    const opts = { method, headers: {} };
    if (body !== null) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    return res.json();
  }

  function selectTab(kind) {
    activeSourceTab = kind;
    document.querySelectorAll('.tab-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.source === kind);
    });
    document.querySelectorAll('.source-pane').forEach((pane) => {
      pane.classList.toggle('active', pane.id === `pane-${kind}`);
    });
  }

  function renderProfileControls() {
    if (!state) return;
    const sel = $('profileSelect');
    sel.innerHTML = '';
    for (const p of state.rig.available_profiles) {
      const opt = document.createElement('option');
      opt.value = p.id;
      opt.textContent = p.name;
      if (p.id === state.rig.profile_id) opt.selected = true;
      sel.appendChild(opt);
    }

    // Expressions
    const exprGrid = $('exprGrid');
    exprGrid.innerHTML = '';
    const activeSet = new Set(state.rig.active_expressions || []);
    const expressions = state.rig.profile.expressions || [];
    if (expressions.length === 0) {
      exprGrid.innerHTML = '<div class="small-note">No expression presets defined for this profile.</div>';
    } else {
      for (const ex of expressions) {
        const btn = document.createElement('button');
        btn.className = 'expr-btn' + (activeSet.has(ex.name) ? ' active' : '');
        btn.textContent = ex.label || ex.name;
        btn.dataset.expr = ex.name;
        btn.onclick = async () => {
          const r = await api('/api/expression', 'POST', { name: ex.name });
          updateExpressionButtons(r.active_expressions || []);
        };
        exprGrid.appendChild(btn);
      }
    }

    // Parameter list
    const list = $('paramList');
    list.innerHTML = '';
    paramControls = {};
    const params = state.rig.profile.parameters || {};
    const overrides = state.rig.manual_overrides || {};
    for (const [pid, spec] of Object.entries(params)) {
      const row = document.createElement('div');
      row.className = 'param-row';

      const nameEl = document.createElement('span');
      nameEl.className = 'pid' + (pid in overrides ? ' overridden' : '');
      nameEl.textContent = pid;
      nameEl.title = `${spec.label || pid} (double-click to release override)`;
      nameEl.ondblclick = async () => {
        await api('/api/override', 'POST', { param_id: pid, value: null });
        delete state.rig.manual_overrides[pid];
        nameEl.classList.remove('overridden');
      };

      const slider = document.createElement('input');
      slider.type = 'range';
      slider.setAttribute('aria-label', pid);
      slider.min = spec.min;
      slider.max = spec.max;
      slider.step = pid.startsWith('ParamPremade') ? '1' : (spec.max - spec.min) > 5 ? '0.1' : '0.01';
      slider.value = pid in overrides ? overrides[pid] : spec.default;
      slider.oninput = async () => {
        const val = parseFloat(slider.value);
        if (pid.startsWith('ParamPremade')) {
          window.MoonlightRig?.setAutomaticExpressions(false);
          $('chkAutomaticExpressions').checked = false;
        }
        valEl.textContent = val.toFixed(2);
        nameEl.classList.add('overridden');
        state.rig.manual_overrides[pid] = val;
        await api('/api/override', 'POST', { param_id: pid, value: val });
      };

      const valEl = document.createElement('span');
      valEl.className = 'pval';
      valEl.textContent = Number(slider.value).toFixed(2);

      row.appendChild(nameEl);
      row.appendChild(slider);
      row.appendChild(valEl);
      list.appendChild(row);
      paramControls[pid] = { nameEl, slider, valEl };
    }
  }

  function updateExpressionButtons(activeList) {
    const activeSet = new Set(activeList);
    document.querySelectorAll('.expr-btn').forEach((btn) => {
      btn.classList.toggle('active', activeSet.has(btn.dataset.expr));
    });
  }

  function populateCameras(cameras, selectedIdx) {
    const sel = $('webcamSelect');
    sel.innerHTML = '';
    if (!cameras || cameras.length === 0) {
      const opt = document.createElement('option');
      opt.value = '0';
      opt.textContent = 'Camera 0 (Default)';
      sel.appendChild(opt);
      return;
    }
    for (const c of cameras) {
      const opt = document.createElement('option');
      opt.value = String(c.index);
      opt.textContent = c.name;
      if (c.index === selectedIdx) opt.selected = true;
      sel.appendChild(opt);
    }
  }

  function applyState(st) {
    state = st;
    window.MoonlightRig?.setRigSettings(st.rig);
    selectTab(st.source_kind || 'webcam');
    populateCameras(st.cameras, st.webcam_index);
    $('streamUrlInput').value = st.stream_url || '';

    const ip = (st.lan_ips && st.lan_ips[0]) || '127.0.0.1';
    $('ifmAddr').textContent = `${ip}:${st.iphone_ports.ifacialmocap}`;
    $('oscInAddr').textContent = `${ip}:${st.iphone_ports.osc_facecap}`;
    $('mobileUrlLink').textContent = st.mobile_url;
    $('mobileUrlLink').href = st.mobile_url;

    $('smoothingSelect').value = st.rig.smoothing_preset;
    $('chkMirror').checked = st.rig.mirror_x;
    $('chkLinkBlinks').checked = st.rig.link_blinks;
    $('chkSafeRoll').checked = st.rig.safe_roll_clamp;
    $('chkQuantMouth').checked = st.rig.quantize_mouth_stages;
    $('chkAutoBreath').checked = st.rig.auto_breath;

    $('vtsEnabled').checked = st.outputs.vtube_studio.enabled;
    $('vtsMode').value = st.outputs.vtube_studio.mode;
    $('oscEnabled').checked = st.outputs.osc_vmc.enabled;
    $('oscVmc').checked = st.outputs.osc_vmc.send_vmc;
    $('oscLive2d').checked = st.outputs.osc_vmc.send_live2d_osc;
    $('oscArkit').checked = st.outputs.osc_vmc.send_arkit_osc;
    $('wsRigEndpoint').textContent = st.outputs.rig_websocket.endpoint;

    renderProfileControls();
    updateOutputBadges(st.outputs, st.source);
  }

  function updateOutputBadges(outputs, src) {
    if (outputs && outputs.vtube_studio) {
      const v = outputs.vtube_studio;
      const p = $('vtsPill');
      p.textContent = v.connected ? `Connected (${v.frames_sent})` : v.status;
      p.className = 'pill ' + (v.connected ? 'ok' : (v.enabled ? 'warn' : ''));
      if (v.last_error && !v.connected) {
        $('vtsNote').textContent = v.last_error;
      } else if (v.connected) {
        $('vtsNote').textContent = `Streaming live to VTube Studio (${v.mode})`;
      }
    }
    if (outputs && outputs.osc_vmc) {
      const o = outputs.osc_vmc;
      const p = $('oscPill');
      p.textContent = o.enabled ? `Sent ${o.packets_sent}` : 'Disabled';
      p.className = 'pill ' + (o.enabled ? 'ok' : '');
    }
    if (outputs && outputs.rig_websocket) {
      const w = outputs.rig_websocket;
      $('wsRigPill').textContent = `${w.clients} client${w.clients === 1 ? '' : 's'}`;
    }
    if (src) {
      $('sourceStatusBadge').textContent = src.error ? `Error: ${src.error}` : (src.status || '--');
      if (src.protocol_detected) {
        $('udpLiveInfo').textContent = `Protocol: ${src.protocol_detected} · Sender: ${src.last_sender || 'none'}`;
      }
    }
  }

  // The exported Cubism model consumes the same final parameters as the connectors.
  function drawRigMonitor(parameters, faceDetected, timestamp, activeExpressions, blendshapes) {
    window.MoonlightRig?.setParameters(parameters, faceDetected, timestamp, activeExpressions, blendshapes);
  }
  // --- WebSocket Telemetry Stream ---
  function connectDashboardWs() {
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${proto}//${location.host}/ws/dashboard`);

    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.type === 'state') {
        applyState(msg.data);
      } else if (msg.type === 'telemetry') {
        const d = msg.data;
        latestLive2d = d.live2d || {};

        const pFace = $('pillFace');
        pFace.textContent = d.face_detected ? 'Face: Tracked' : 'Face: Waiting';
        pFace.className = 'pill ' + (d.face_detected ? 'ok' : 'warn');
        $('pillFps').textContent = `${d.fps || 0} FPS`;
        $('pillSource').textContent = `Source: ${d.source}`;
        $('mouthStageBadge').textContent = `MOUTH_STAGE_0${d.mouth_stage || 0}`;
        $('hudAngles').textContent = `Angle X: ${(latestLive2d.ParamAngleX || 0).toFixed(1)}° · Y: ${(latestLive2d.ParamAngleY || 0).toFixed(1)}° · Z: ${(latestLive2d.ParamAngleZ || 0).toFixed(1)}°`;
        $('hudLatency').textContent = `Latency: ${(d.latency_ms || 0).toFixed(1)} ms`;

        if (msg.preview_jpg) {
          $('previewImg').src = `data:image/jpeg;base64,${msg.preview_jpg}`;
          $('previewImg').style.display = 'block';
          $('previewPlaceholder').style.display = 'none';
        } else {
          $('previewImg').style.display = 'none';
          $('previewPlaceholder').style.display = 'block';
          $('previewPlaceholder').textContent =
            d.source === 'simulator'
              ? 'Simulator Mode Active — Synthetic 52-Blendshape Animation Running'
              : d.source.startsWith('iphone_')
                ? `iPhone TrueDepth Telemetry Active (${d.source}) — 52 ARKit Blendshapes`
                : 'Waiting for camera / iPhone stream...';
        }

        // Update parameter meters (don't overwrite slider while user is actively dragging)
        for (const [pid, val] of Object.entries(latestLive2d)) {
          const ctrl = paramControls[pid];
          if (ctrl && document.activeElement !== ctrl.slider) {
            const displayed = pid.startsWith('ParamPremade') ? (window.MoonlightRig?.getValues()[pid] ?? val) : val;
            ctrl.slider.value = displayed;
            ctrl.valEl.textContent = Number(displayed).toFixed(2);
          }
        }

        updateExpressionButtons(d.active_expressions || []);
        updateOutputBadges(msg.outputs, msg.source);
        drawRigMonitor(latestLive2d, d.face_detected, d.timestamp, d.active_expressions, d.blendshapes);
        const expression = window.MoonlightRig?.getExpressionState();
        if (expression) $('automaticExpressionStatus').textContent = `${expression.automatic ? '자동' : '수동'}${expression.profileName ? ' · ' + expression.profileName : ''} · ${expression.label}`;
      }
    };

    ws.onclose = () => setTimeout(connectDashboardWs, 1500);
  }

  // --- Wire UI Events ---
  $('chkAutomaticExpressions').onchange = () => window.MoonlightRig?.setAutomaticExpressions($('chkAutomaticExpressions').checked);
  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.onclick = () => selectTab(btn.dataset.source);
  });

  $('btnScanCams').onclick = async () => {
    const res = await api('/api/cameras');
    populateCameras(res.cameras, parseInt($('webcamSelect').value || '0', 10));
  };

  $('btnStartWebcam').onclick = async () => {
    const idx = parseInt($('webcamSelect').value || '0', 10);
    const res = await api('/api/source', 'POST', { kind: 'webcam', webcam_index: idx });
    if (res.state) applyState(res.state);
  };

  $('btnStartIphoneUdp').onclick = async () => {
    const res = await api('/api/source', 'POST', { kind: 'iphone_udp' });
    if (res.state) applyState(res.state);
  };

  $('btnPingIphone').onclick = async () => {
    const ip = $('iphoneIpInput').value.trim();
    if (!ip) return;
    await api('/api/iphone/ping', 'POST', { iphone_ip: ip });
  };

  $('btnStartIphoneWeb').onclick = async () => {
    const res = await api('/api/source', 'POST', { kind: 'iphone_browser' });
    if (res.state) applyState(res.state);
  };

  $('btnStartStream').onclick = async () => {
    const url = $('streamUrlInput').value.trim();
    if (!url) return;
    const res = await api('/api/source', 'POST', { kind: 'stream', stream_url: url });
    if (res.state) applyState(res.state);
  };

  $('btnStartSimulator').onclick = async () => {
    const res = await api('/api/source', 'POST', { kind: 'simulator' });
    if (res.state) applyState(res.state);
  };

  $('btnCalibrate').onclick = () => api('/api/calibrate', 'POST', { action: 'calibrate' });
  $('btnResetCal').onclick = () => api('/api/calibrate', 'POST', { action: 'reset' });

  async function pushSettings() {
    const res = await api('/api/settings', 'POST', {
      profile: $('profileSelect').value,
      smoothing_preset: $('smoothingSelect').value,
      mirror_x: $('chkMirror').checked,
      link_blinks: $('chkLinkBlinks').checked,
      safe_roll_clamp: $('chkSafeRoll').checked,
      quantize_mouth_stages: $('chkQuantMouth').checked,
      auto_breath: $('chkAutoBreath').checked,
    });
    if (res.state) applyState(res.state);
  }

  ['profileSelect', 'smoothingSelect', 'chkMirror', 'chkLinkBlinks', 'chkSafeRoll', 'chkQuantMouth', 'chkAutoBreath']
    .forEach((id) => $(id).addEventListener('change', pushSettings));

  $('btnClearExpr').onclick = async () => {
    await api('/api/expression', 'POST', { clear_all: true });
    updateExpressionButtons([]);
  };

  $('btnClearOverrides').onclick = async () => {
    await api('/api/override', 'POST', { clear_all: true });
    state.rig.manual_overrides = {};
    for (const ctrl of Object.values(paramControls)) {
      ctrl.nameEl.classList.remove('overridden');
    }
  };

  $('btnSaveVts').onclick = async () => {
    const res = await api('/api/outputs', 'POST', {
      vtube_studio: {
        enabled: $('vtsEnabled').checked,
        host: $('vtsHost').value.trim(),
        port: parseInt($('vtsPort').value, 10),
        mode: $('vtsMode').value,
      },
    });
    updateOutputBadges(res.outputs, null);
  };

  $('btnSaveOsc').onclick = async () => {
    const res = await api('/api/outputs', 'POST', {
      osc_vmc: {
        enabled: $('oscEnabled').checked,
        host: $('oscHost').value.trim(),
        port: parseInt($('oscPort').value, 10),
        send_vmc: $('oscVmc').checked,
        send_live2d_osc: $('oscLive2d').checked,
        send_arkit_osc: $('oscArkit').checked,
      },
    });
    updateOutputBadges(res.outputs, null);
  };

  drawRigMonitor({}, false);
  connectDashboardWs();
})();
