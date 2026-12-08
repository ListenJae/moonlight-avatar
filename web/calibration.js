(() => {
  // expression-calibration.ts
  var PROFILE_KEY = "moonlight-expression-profiles-v1";
  var responseGain = (profile) => profile?.responseGain ?? 1.6;
  var eyeKeys = ["eyeBlinkLeft", "eyeBlinkRight", "eyeWideLeft", "eyeWideRight", "eyeSquintLeft", "eyeSquintRight", "cheekSquintLeft", "cheekSquintRight", "browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight", "mouthSmileLeft", "mouthSmileRight", "mouthFrownLeft", "mouthFrownRight"];
  var mouthKeys = ["jawOpen", "mouthClose", "mouthSmileLeft", "mouthSmileRight", "mouthFrownLeft", "mouthFrownRight", "mouthPucker", "mouthFunnel", "mouthPressLeft", "mouthPressRight", "mouthStretchLeft", "mouthStretchRight", "mouthDimpleLeft", "mouthDimpleRight"];
  var featureKeys = [.../* @__PURE__ */ new Set([...eyeKeys, ...mouthKeys])];
  var indices = { eyes: eyeKeys.map((k) => featureKeys.indexOf(k)), mouth: mouthKeys.map((k) => featureKeys.indexOf(k)) };
  var calibrationSteps = [
    { part: null, index: 0, label: "\uD3B8\uC548\uD55C \uBB34\uD45C\uC815", cue: "\uC815\uBA74\uC744 \uBCF4\uACE0 \uB208\uACFC \uC785\uC758 \uD798\uC744 \uD3B8\uD558\uAC8C \uD480\uC5B4\uC8FC\uC138\uC694. \uD3C9\uC18C \uC5BC\uAD74\uC744 \uAE30\uC900\uC73C\uB85C \uC0BC\uC2B5\uB2C8\uB2E4." },
    { part: "eyes", index: 2, label: "\uBD80\uB4DC\uB7EC\uC6B4 \uB208", cue: "\uAC00\uBCCD\uAC8C \uBBF8\uC18C \uC9C0\uC73C\uBA70 \uB208\uB9E4\uB97C \uBD80\uB4DC\uB7FD\uAC8C \uD574\uC8FC\uC138\uC694." },
    { part: "eyes", index: 3, label: "\uD589\uBCF5\uD55C \uB208", cue: "\uB208\uAC00\uC5D0\uB3C4 \uC6C3\uC74C\uC774 \uBCF4\uC774\uB3C4\uB85D \uD65C\uC9DD \uC6C3\uC5B4\uC8FC\uC138\uC694." },
    { part: "eyes", index: 4, label: "\uC591\uCABD \uB208 \uAC10\uAE30", cue: "\uCE21\uC815\uC774 \uC2DC\uC791\uB418\uBA74 \uC591\uCABD \uB208\uC744 \uD3B8\uD558\uAC8C \uAC10\uACE0 2\uCD08\uAC04 \uC720\uC9C0\uD574\uC8FC\uC138\uC694." },
    { part: "eyes", index: 5, label: "\uD654\uBA74 \uC67C\uCABD \uC719\uD06C", cue: "\uBAA8\uB378\uC774 \uAC10\uC740 \uCABD\uC5D0 \uB9DE\uCDB0 \uD55C\uCABD \uB208\uB9CC \uAC10\uC544\uC8FC\uC138\uC694. \uCE21\uC815\uD55C \uCABD\uC774 \uC774 \uC6D0\uD654\uC5D0 \uC5F0\uACB0\uB429\uB2C8\uB2E4." },
    { part: "eyes", index: 6, label: "\uD654\uBA74 \uC624\uB978\uCABD \uC719\uD06C", cue: "\uBC29\uAE08\uACFC \uBC18\uB300\uCABD \uB208\uB9CC \uAC10\uC544\uC8FC\uC138\uC694." },
    { part: "eyes", index: 7, label: "\uD654\uB09C \uB208", cue: "\uB208\uC379\uC744 \uC544\uB798\uB85C \uBAA8\uC73C\uBA70 \uCC21\uADF8\uB824\uC8FC\uC138\uC694." },
    { part: "eyes", index: 8, label: "\uC2AC\uD508 \uB208", cue: "\uB208\uC379 \uC548\uCABD\uC744 \uC62C\uB9AC\uACE0 \uC2AC\uD508 \uD45C\uC815\uC744 \uC9C0\uC5B4\uC8FC\uC138\uC694." },
    { part: "eyes", index: 9, label: "\uB180\uB780 \uB208", cue: "\uB208\uACFC \uB208\uC379\uC744 \uD06C\uAC8C \uB4E4\uC5B4 \uB180\uB780 \uD45C\uC815\uC744 \uC9C0\uC5B4\uC8FC\uC138\uC694." },
    { part: "eyes", index: 10, label: "\uC758\uC2EC\uD558\uB294 \uB208", cue: "\uD55C\uCABD \uB208\uC379\uC744 \uC62C\uB9AC\uAC70\uB098 \uD55C\uCABD \uB208\uC744 \uC0B4\uC9DD \uC881\uD600\uC8FC\uC138\uC694." },
    { part: "eyes", index: 11, label: "\uC878\uB9B0 \uB208", cue: "\uC591\uCABD \uB208\uC744 \uC808\uBC18 \uC815\uB3C4 \uB72C \uC878\uB9B0 \uD45C\uC815\uC744 \uC720\uC9C0\uD574\uC8FC\uC138\uC694." },
    { part: "eyes", index: 12, label: "\uC6B8\uBA39\uC774\uB294 \uB208", cue: "\uC2AC\uD508 \uB208\uACFC \uAD6C\uBD84\uB418\uB294 \uC6B8\uBA39\uC774\uB294 \uD45C\uC815\uC744 \uC9C0\uC5B4\uC8FC\uC138\uC694. \uC774 \uD45C\uC815\uC744 \uB208\uBB3C \uC6D0\uD654\uC758 \uC2E0\uD638\uB85C \uC0AC\uC6A9\uD569\uB2C8\uB2E4." },
    { part: "mouth", index: 2, label: "\uBBF8\uC18C", cue: "\uC785\uC744 \uB2E4\uBB3C\uACE0 \uAC00\uBCCD\uAC8C \uBBF8\uC18C \uC9C0\uC5B4\uC8FC\uC138\uC694." },
    { part: "mouth", index: 3, label: "\uD65C\uC9DD \uBBF8\uC18C", cue: "\uC785\uAF2C\uB9AC\uB97C \uB354 \uD06C\uAC8C \uC62C\uB824 \uD65C\uC9DD \uC6C3\uC5B4\uC8FC\uC138\uC694." },
    { part: "mouth", index: 4, label: "\uC6C3\uB294 \uC785", cue: "\uC785\uC744 \uC5F4\uACE0 \uD06C\uAC8C \uC6C3\uB294 \uBAA8\uC591\uC744 \uC720\uC9C0\uD574\uC8FC\uC138\uC694." },
    { part: "mouth", index: 5, label: "\uC544 \uBAA8\uC591", cue: "\uC18C\uB9AC\uB97C \uB0B4\uC9C0 \uC54A\uC544\uB3C4 \uB429\uB2C8\uB2E4. \uC544 \uBAA8\uC591\uC73C\uB85C \uC785\uC744 \uC5F4\uC5B4\uC8FC\uC138\uC694." },
    { part: "mouth", index: 6, label: "\uC774 \uBAA8\uC591", cue: "\uC785\uC744 \uC606\uC73C\uB85C \uBC8C\uB824 \uC774 \uBAA8\uC591\uC744 \uB9CC\uB4E4\uC5B4\uC8FC\uC138\uC694." },
    { part: "mouth", index: 7, label: "\uC6B0 \uBAA8\uC591", cue: "\uC785\uC220\uC744 \uC55E\uC73C\uB85C \uBAA8\uC544 \uC6B0 \uBAA8\uC591\uC744 \uB9CC\uB4E4\uC5B4\uC8FC\uC138\uC694." },
    { part: "mouth", index: 8, label: "\uC624 \uBAA8\uC591", cue: "\uC785\uC744 \uB465\uAE00\uAC8C \uC5F4\uC5B4 \uC624 \uBAA8\uC591\uC744 \uB9CC\uB4E4\uC5B4\uC8FC\uC138\uC694." },
    { part: "mouth", index: 9, label: "\uC2AC\uD508 \uC785", cue: "\uC785\uAF2C\uB9AC\uB97C \uC544\uB798\uB85C \uB0B4\uB824\uC8FC\uC138\uC694." },
    { part: "mouth", index: 10, label: "\uC090\uCE5C \uC785", cue: "\uC785\uC744 \uB2E4\uBB38 \uCC44 \uC785\uC220\uC744 \uC0B4\uC9DD \uB0B4\uBC00\uC5B4\uC8FC\uC138\uC694." },
    { part: "mouth", index: 11, label: "\uD798\uC900 \uC785", cue: "\uC785\uC220\uC774\uB098 \uC774\uB97C \uAC00\uBCCD\uAC8C \uBD99\uC5EC \uD798\uC900 \uD45C\uC815\uC744 \uC9C0\uC5B4\uC8FC\uC138\uC694. \uC544\uD504\uAC8C \uD798\uC8FC\uC9C0\uB294 \uB9C8\uC138\uC694." },
    { part: "mouth", index: 12, label: "\uC528\uC775 \uC6C3\uAE30", cue: "\uD55C\uCABD \uC785\uAF2C\uB9AC\uB9CC \uC62C\uB824 \uBE44\uB300\uCE6D\uC73C\uB85C \uC6C3\uC5B4\uC8FC\uC138\uC694." }
  ];
  function featureVector(values) {
    if (!values || !featureKeys.every((k) => typeof values[k] === "number" && Number.isFinite(values[k]))) return null;
    return featureKeys.map((k) => Math.max(0, Math.min(1, values[k])));
  }
  function median(values) {
    const sorted = [...values].sort((a, b) => a - b);
    const mid = Math.floor(sorted.length / 2);
    return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
  }
  function summarizeSamples(samples2) {
    if (samples2.length < 18) throw new Error("\uC5BC\uAD74\uC774 \uD655\uC778\uB41C \uC0C8 \uD504\uB808\uC784\uC774 \uBD80\uC871\uD569\uB2C8\uB2E4. \uCE74\uBA54\uB77C\uB97C \uBCF4\uACE0 \uB2E4\uC2DC \uCE21\uC815\uD574\uC8FC\uC138\uC694.");
    if (samples2.some((s) => s.length !== featureKeys.length || s.some((v) => !Number.isFinite(v) || v < 0 || v > 1))) throw new Error("\uCE21\uC815\uAC12\uC744 \uC77D\uC9C0 \uBABB\uD588\uC2B5\uB2C8\uB2E4. \uB2E4\uC2DC \uCE21\uC815\uD574\uC8FC\uC138\uC694.");
    const center = featureKeys.map((_, i) => median(samples2.map((s) => s[i])));
    const spread = center.map((m, i) => 1.4826 * median(samples2.map((s) => Math.abs(s[i] - m))));
    if (Math.max(...spread) > 0.16) throw new Error("\uCE21\uC815 \uC911 \uD45C\uC815\uC774 \uB9CE\uC774 \uBC14\uB00C\uC5C8\uC2B5\uB2C8\uB2E4. \uAC19\uC740 \uD45C\uC815\uC744 \uC720\uC9C0\uD558\uBA70 \uB2E4\uC2DC \uCE21\uC815\uD574\uC8FC\uC138\uC694.");
    return { center, spread, count: samples2.length };
  }
  function makeTemplate(neutral2, stats, part, index, existing) {
    const signal = indices[part].filter((i) => Math.abs(stats.center[i] - neutral2.center[i]) > Math.max(0.06, neutral2.spread[i] * 4, stats.spread[i] * 3));
    if (!signal.length) throw new Error("\uBB34\uD45C\uC815\uACFC \uCC28\uC774\uAC00 \uC791\uC2B5\uB2C8\uB2E4. \uD45C\uC815\uC744 \uC870\uAE08 \uB354 \uBD84\uBA85\uD788 \uC9D3\uAC70\uB098 \uC774 \uB2E8\uACC4\uB97C \uAC74\uB108\uB6F0\uC138\uC694.");
    const similar = existing.find((t) => t.part === part && t.index !== index && indices[part].every((i) => Math.abs(t.center[i] - stats.center[i]) < Math.max(0.055, (t.spread[i] + stats.spread[i]) * 2)));
    if (similar) throw new Error("\uC774\uBBF8 \uB4F1\uB85D\uD55C \uD45C\uC815\uACFC \uB108\uBB34 \uBE44\uC2B7\uD569\uB2C8\uB2E4. \uB2E4\uB978 \uBAA8\uC591\uC73C\uB85C \uB2E4\uC2DC \uCE21\uC815\uD558\uAC70\uB098 \uAC74\uB108\uB6F0\uC138\uC694.");
    return { ...stats, part, index };
  }
  function validProfile(value) {
    const p = value;
    const stats = (s) => s && Array.isArray(s.center) && Array.isArray(s.spread) && s.center.length === featureKeys.length && s.spread.length === featureKeys.length && s.center.every((n) => Number.isFinite(n) && n >= 0 && n <= 1) && s.spread.every((n) => Number.isFinite(n) && n >= 0 && n <= 1) && Number.isInteger(s.count) && s.count >= 18;
    return Boolean(p && p.version === 1 && typeof p.id === "string" && typeof p.name === "string" && p.name.length <= 40 && (p.responseGain === void 0 || Number.isFinite(p.responseGain) && p.responseGain >= 1 && p.responseGain <= 2.5) && stats(p.neutral) && Array.isArray(p.templates) && p.templates.length > 0 && p.templates.length <= 22 && p.templates.every((t) => stats(t) && ["eyes", "mouth"].includes(t.part) && Number.isInteger(t.index) && t.index >= 2 && t.index <= 12));
  }
  function readProfiles(storage) {
    try {
      const data = JSON.parse(storage.getItem(PROFILE_KEY) || "{}");
      const profiles = Array.isArray(data.profiles) ? data.profiles.filter(validProfile) : [];
      return { profiles, activeId: profiles.some((p) => p.id === data.activeId) ? data.activeId : null };
    } catch {
      return { activeId: null, profiles: [] };
    }
  }

  // calibration-ui.ts
  var $ = (id) => document.getElementById(id);
  var rig = () => window.MoonlightRig;
  var store = { activeId: null, profiles: [] };
  try {
    store = readProfiles(localStorage);
  } catch {
  }
  var stepIndex = 0;
  var neutral = null;
  var templates = [];
  var editing = null;
  var active = false;
  var phase = "ready";
  var phaseAt = 0;
  var lastFaceAt = -Infinity;
  var lastCaptureStamp = -Infinity;
  var samples = [];
  var interrupted = false;
  var profileName = "";
  function message(text, error = false) {
    if ($("calMessage").textContent !== text) $("calMessage").textContent = text;
    $("calMessage").className = error ? "cal-message err" : "cal-message";
  }
  function refreshProfiles() {
    const select = $("calProfiles");
    select.replaceChildren(new Option("\uAE30\uBCF8 \uC790\uB3D9 \uD310\uC815", ""));
    store.profiles.forEach((p) => select.add(new Option(p.name, p.id)));
    select.value = store.activeId || "";
    const current = store.profiles.find((p) => p.id === store.activeId);
    $("calSummary").textContent = current ? `${current.name} \xB7 \uD45C\uC815 \uC2E0\uD638 ${current.templates.length}\uAC1C \uC801\uC6A9 \uC911` : "\uB0B4 \uD45C\uC815\uC744 \uD55C \uBC88 \uB4F1\uB85D\uD558\uBA74 \uB098\uC5D0\uAC8C \uB9DE\uB294 \uC6D0\uD654\uB85C \uC790\uB3D9 \uC804\uD658\uB429\uB2C8\uB2E4.";
    $("calRedo").disabled = !current;
    $("calSensitivity").value = String(responseGain(current));
    $("calSensitivity").disabled = !current;
    $("calSensitivityValue").textContent = `${responseGain(current).toFixed(1)}\xD7`;
  }
  function persist() {
    try {
      localStorage.setItem(PROFILE_KEY, JSON.stringify(store));
      return true;
    } catch {
      message("\uC774 \uBE0C\uB77C\uC6B0\uC800\uC5D0 \uC124\uC815\uC744 \uC800\uC7A5\uD558\uC9C0 \uBABB\uD588\uC2B5\uB2C8\uB2E4. \uC800\uC7A5 \uACF5\uAC04/\uBE0C\uB77C\uC6B0\uC800 \uC124\uC815\uC744 \uD655\uC778\uD574\uC8FC\uC138\uC694.", true);
      return false;
    }
  }
  function showStep() {
    phase = "ready";
    samples = [];
    interrupted = false;
    const step = calibrationSteps[stepIndex];
    $("calStep").textContent = `${stepIndex + 1} / ${calibrationSteps.length} \xB7 \uB4F1\uB85D ${templates.length}\uAC1C`;
    $("calTitle").textContent = step.label;
    $("calCue").textContent = step.cue;
    $("calProgress").setAttribute("value", "0");
    $("calRecord").textContent = "3\uCD08 \uB4A4 \uCE21\uC815";
    $("calNext").hidden = true;
    $("calSkip").disabled = stepIndex === 0;
    $("calSkip").hidden = stepIndex === calibrationSteps.length - 1;
    $("calFinish").disabled = !neutral || !templates.length;
    rig().previewExpression(step.part === "eyes" ? step.index : step.part === "mouth" ? 1 : 0, step.part === "mouth" ? step.index : 0);
    message(stepIndex === 0 ? "\uBA3C\uC800 \uD3C9\uC18C \uC5BC\uAD74\uC744 2\uCD08\uAC04 \uCE21\uC815\uD569\uB2C8\uB2E4." : "\uBAA8\uB378\uC774 \uBCF4\uC5EC\uC8FC\uB294 \uBD80\uBD84\uC744 \uB530\uB77C \uD574\uC8FC\uC138\uC694. \uC5B4\uB824\uC6B0\uBA74 \uAC74\uB108\uB6F8 \uC218 \uC788\uC2B5\uB2C8\uB2E4.");
  }
  function start(recalibrate) {
    if (!rig()?.getParameters().length) return;
    editing = recalibrate ? store.profiles.find((p) => p.id === store.activeId) || null : null;
    profileName = editing?.name || $("calName").value.trim() || `\uCCB4\uD5D8\uC790 ${store.profiles.length + 1}`;
    stepIndex = 0;
    neutral = null;
    templates = [];
    active = true;
    $("calWizard").hidden = false;
    $("calSetup").hidden = true;
    showStep();
  }
  function stop() {
    active = false;
    phase = "ready";
    samples = [];
    $("calWizard").hidden = true;
    $("calSetup").hidden = false;
    rig().endExpressionPreview();
  }
  function advance() {
    if (stepIndex + 1 < calibrationSteps.length) {
      stepIndex++;
      showStep();
    } else {
      message("\uB4F1\uB85D\uC744 \uB9C8\uCCE4\uC2B5\uB2C8\uB2E4. \uC801\uC6A9\uD558\uACE0 \uCCB4\uD5D8\uD558\uAE30\uB97C \uB20C\uB7EC\uC8FC\uC138\uC694.");
      $("calNext").hidden = true;
      $("calSkip").disabled = true;
    }
  }
  function completeCapture() {
    phase = "ready";
    try {
      if (interrupted || samples.length < 18 || samples[samples.length - 1].at - samples[0].at < 1400) throw new Error("\uC5BC\uAD74\uC774 \uCDA9\uBD84\uD788 \uC624\uB798 \uD655\uC778\uB418\uC9C0 \uC54A\uC558\uC2B5\uB2C8\uB2E4. \uC815\uBA74\uC744 \uBCF4\uACE0 \uB2E4\uC2DC \uCE21\uC815\uD574\uC8FC\uC138\uC694.");
      const stats = summarizeSamples(samples.map((s) => s.vector));
      const step = calibrationSteps[stepIndex];
      if (!step.part) neutral = stats;
      else {
        const other = templates.filter((t) => !(t.part === step.part && t.index === step.index));
        const template = makeTemplate(neutral, stats, step.part, step.index, other);
        templates = [...other, template];
      }
      phase = "complete";
      message(`${step.label} \uCE21\uC815 \uC644\uB8CC. \uB2E4\uC74C\uC73C\uB85C \uAC00\uAC70\uB098 \uB2E4\uC2DC \uCE21\uC815\uD560 \uC218 \uC788\uC2B5\uB2C8\uB2E4.`);
      $("calRecord").textContent = "\uB2E4\uC2DC \uCE21\uC815";
      $("calNext").hidden = stepIndex === calibrationSteps.length - 1;
      $("calFinish").disabled = !templates.length;
    } catch (error) {
      message(error instanceof Error ? error.message : "\uCE21\uC815\uC5D0 \uC2E4\uD328\uD588\uC2B5\uB2C8\uB2E4.", true);
      $("calRecord").textContent = "\uB2E4\uC2DC \uCE21\uC815";
    }
    samples = [];
  }
  $("calStart").onclick = () => start(false);
  $("calRedo").onclick = () => start(true);
  $("calCancel").onclick = () => {
    stop();
    message("\uBCF4\uC815\uC744 \uCDE8\uC18C\uD588\uC2B5\uB2C8\uB2E4. \uC774\uC804 \uC124\uC815\uC73C\uB85C \uB3CC\uC544\uAC14\uC2B5\uB2C8\uB2E4.");
  };
  $("calNext").onclick = advance;
  $("calSkip").onclick = advance;
  $("calRecord").onclick = () => {
    if (performance.now() - lastFaceAt > 350) return;
    phase = "countdown";
    phaseAt = performance.now();
    samples = [];
    interrupted = false;
    lastCaptureStamp = -Infinity;
    $("calNext").hidden = true;
  };
  $("calFinish").onclick = () => {
    if (!neutral || !templates.length) return;
    const profile = { version: 1, id: editing?.id || crypto.randomUUID(), name: profileName.slice(0, 40), createdAt: (/* @__PURE__ */ new Date()).toISOString(), neutral, templates, responseGain: responseGain(editing) };
    const previous = store;
    let latest = store;
    try {
      latest = readProfiles(localStorage);
    } catch {
    }
    store = { activeId: profile.id, profiles: [...latest.profiles.filter((p) => p.id !== profile.id), profile] };
    if (!persist()) {
      store = previous;
      return;
    }
    stop();
    rig().setPersonalProfile(profile);
    rig().resetManual();
    rig().setAutomaticExpressions(true);
    rig().setTracking(true);
    $("demoTracking").checked = true;
    refreshProfiles();
    message(`${profile.name} \uC124\uC815\uC744 \uC801\uC6A9\uD588\uC2B5\uB2C8\uB2E4. \uC774\uC81C \uC790\uC720\uB86D\uAC8C \uD45C\uC815\uC744 \uC9C0\uC5B4\uBCF4\uC138\uC694.`);
  };
  $("calProfiles").onchange = () => {
    const previous = store.activeId;
    store.activeId = $("calProfiles").value || null;
    if (!persist()) {
      store.activeId = previous;
      refreshProfiles();
      return;
    }
    rig().setPersonalProfile(store.profiles.find((p) => p.id === store.activeId) || null);
    rig().setAutomaticExpressions(true);
    refreshProfiles();
  };
  $("calSensitivity").oninput = () => {
    const gain = Number($("calSensitivity").value);
    if (!Number.isFinite(gain) || gain < 1 || gain > 2.5) return;
    const previous = store;
    let latest = store;
    try {
      latest = readProfiles(localStorage);
    } catch {
    }
    const current = latest.profiles.find((p) => p.id === store.activeId);
    if (!current) {
      store = latest;
      refreshProfiles();
      return;
    }
    const profile = { ...current, responseGain: gain };
    store = { ...latest, activeId: profile.id, profiles: latest.profiles.map((p) => p.id === profile.id ? profile : p) };
    if (!persist()) {
      store = previous;
      refreshProfiles();
      return;
    }
    rig().setPersonalProfile(profile);
    $("calSensitivityValue").textContent = `${gain.toFixed(1)}\xD7`;
  };
  window.addEventListener("moonlight-tracking", ((event) => {
    const d = event.detail;
    const vector = d.face_detected === true ? featureVector(d.blendshapes) : null;
    const now = performance.now();
    if (vector && Number.isFinite(d.timestamp)) {
      if (d.timestamp > lastCaptureStamp) {
        lastFaceAt = now;
        if (active && phase === "sampling") samples.push({ at: now, vector });
        lastCaptureStamp = d.timestamp;
      }
    }
  }));
  setInterval(() => {
    const now = performance.now();
    const fresh = now - lastFaceAt <= 350;
    const busy = phase === "countdown" || phase === "sampling";
    $("calStart").disabled = !rig()?.getParameters().length;
    $("calRecord").disabled = !fresh || busy;
    if (!active) return;
    $("calFace").textContent = fresh ? "\uC5BC\uAD74 \uD655\uC778\uB428" : "\uCE74\uBA54\uB77C\uB97C \uBCF4\uACE0 \uC5BC\uAD74\uC774 \uC7A1\uD790 \uB54C\uAE4C\uC9C0 \uAE30\uB2E4\uB824\uC8FC\uC138\uC694";
    $("calSkip").disabled = busy || stepIndex === 0;
    $("calFinish").disabled = busy || !neutral || !templates.length;
    if (phase === "countdown") {
      const remaining = 3 - Math.floor((now - phaseAt) / 1e3);
      message(`${Math.max(1, remaining)}\uCD08 \uB4A4 \uCE21\uC815\uD569\uB2C8\uB2E4. \uC548\uB0B4\uB41C \uD45C\uC815\uC744 \uC900\uBE44\uD574\uC8FC\uC138\uC694.`);
      if (now - phaseAt >= 3e3) {
        phase = "sampling";
        phaseAt = now;
        samples = [];
        interrupted = false;
        message("\uCE21\uC815 \uC911 \xB7 \uAC19\uC740 \uD45C\uC815\uC744 2\uCD08\uAC04 \uC720\uC9C0\uD574\uC8FC\uC138\uC694.");
      }
    } else if (phase === "sampling") {
      if (now - lastFaceAt > 500) interrupted = true;
      $("calProgress").value = Math.min(2, (now - phaseAt) / 1e3);
      if (now - phaseAt >= 2e3) completeCapture();
    }
  }, 100);
  refreshProfiles();
  window.addEventListener("storage", (event) => {
    if (event.key !== PROFILE_KEY || active) return;
    try {
      store = readProfiles(localStorage);
      refreshProfiles();
    } catch {
    }
  });
})();
