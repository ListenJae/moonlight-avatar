import type { CubismModel } from './CubismWebFramework-5-r.5/src/model/cubismmodel';

export function expressionIndex(value: number): number {
  return Number.isFinite(value) ? Math.max(0, Math.min(12, Math.round(value))) : 0;
}

export function expressionOpacity(id: string, eyes: number, mouth: number, blush: number): number | undefined {
  const eye = /^V02_eyes_(\d+)_/.exec(id);
  const lip = /^V02_mouth_(\d+)_/.exec(id);
  if (eye) return Number(eye[1]) === eyes ? 1 : 0;
  if (lip) return Number(lip[1]) === mouth ? 1 : 0;
  if (id === 'V02_blush_cheek') return Number.isFinite(blush) ? Math.max(0, Math.min(1, blush)) : 0;
  if (eyes && /^(CUT_brow_|CUT_eye_|GAZE_eye_|EYE_lower_lash_|EXPR_eye_closed_)/.test(id)) return 0;
  if (mouth && /^(MOUTH_STAGE_|CUT_mouth_closed_)/.test(id)) return 0;
  return undefined;
}

// shortcut: static expressions are selected by this web renderer; port opacity keys to Cubism for VTube Studio.
export function installExpressionLayers(model: CubismModel) {
  const ids = Array.from(model.getModel().drawables.ids);
  if (ids.filter(id => id.startsWith('V02_')).length !== 25) throw new Error('표정 원화 25개가 포함된 v13 모델이 필요합니다.');
  const nativeOpacity = model.getDrawableOpacity.bind(model);
  const nativeVisible = model.getDrawableDynamicFlagIsVisible.bind(model);
  const nativeOrders = model.getRenderOrders.bind(model);
  let eyes = 0, mouth = 0, blush = 0;
  const override = (i: number) => expressionOpacity(ids[i], eyes, mouth, blush);
  model.getDrawableOpacity = i => override(i) ?? nativeOpacity(i);
  model.getDrawableDynamicFlagIsVisible = i => {
    const opacity = override(i);
    return opacity === undefined ? nativeVisible(i) : opacity > 0;
  };
  model.getRenderOrders = () => {
    const source = nativeOrders();
    if (source.length !== ids.length) return source;
    const ordered = ids.map((_, i) => i).sort((a, b) => source[a] - source[b]);
    const art = ordered.filter(i => ids[i].startsWith('V02_') && ids[i] !== 'V02_blush_cheek');
    const rest = ordered.filter(i => !ids[i].startsWith('V02_'));
    rest.splice(rest.findIndex(i => ids[i] === 'CUT_hair_front_VR'), 0, ...art);
    rest.splice(rest.findIndex(i => ids[i].startsWith('CUT_brow_')), 0, ids.indexOf('V02_blush_cheek'));
    const result = new Int32Array(source.length);
    rest.forEach((i, rank) => result[i] = rank);
    return result;
  };
  return (values: Record<string, number>) => {
    eyes = expressionIndex(values.ParamPremadeEyes);
    mouth = expressionIndex(values.ParamPremadeMouth);
    blush = values.ParamCheek || 0;
  };
}
