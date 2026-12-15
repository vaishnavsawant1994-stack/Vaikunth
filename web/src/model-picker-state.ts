export const AUTO_LOCAL_MODEL_CHOICE = '__auto_local__';

export type ModelPickerState = {
  auto_model: boolean;
  preferred_model: string;
  local_only: boolean;
};

export function modelPickerValue(meta: ModelPickerState): string {
  return meta.auto_model ? AUTO_LOCAL_MODEL_CHOICE : meta.preferred_model;
}

export function applyModelPickerChoice<T extends ModelPickerState>(meta: T, value: string): T {
  if (value === AUTO_LOCAL_MODEL_CHOICE) {
    return { ...meta, auto_model: true, preferred_model: '', local_only: true };
  }
  return {
    ...meta,
    auto_model: false,
    preferred_model: value,
    local_only: value ? true : meta.local_only,
  };
}

export function splitModelRequest(
  model: string,
  policy: { auto_select_local_model: boolean; local_only: boolean },
  hasCollaborationSources: boolean,
): { auto_select_local_model: boolean; local_model: string; local_only: boolean } {
  const auto = model === AUTO_LOCAL_MODEL_CHOICE || policy.auto_select_local_model;
  const selected = auto ? '' : model;
  return {
    auto_select_local_model: auto,
    local_model: selected,
    local_only: policy.local_only || hasCollaborationSources || auto || !!selected,
  };
}
