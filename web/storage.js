const STORAGE_KEY = "roomie_user_state";

function getUserState() {
  const raw = localStorage.getItem(STORAGE_KEY);
  if (!raw) return null;

  try {
    return JSON.parse(raw);
  } catch (e) {
    console.error("Failed to parse roomie_user_state:", e);
    return null;
  }
}

function saveUserState(state) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
}

function initUserState(user, authMode, token) {
  const state = {
    username: user.username,
    display_name: user.display_name,
    auth_mode: authMode,
    auth_token: token,
    active_group_code: null,
    joined_groups: []
  };
  saveUserState(state);
  return state;
}

function getAuthToken() {
  const state = getUserState();
  return state ? state.auth_token : null;
}

function isLoggedIn() {
  const state = getUserState();
  return !!(state && state.auth_token);
}

function addOrUpdateGroup(groupInfo, role) {
  const state = getUserState();
  if (!state) return null;

  const existingIndex = state.joined_groups.findIndex(
    g => g.invite_code === groupInfo.invite_code
  );

  const groupRecord = {
    invite_code: groupInfo.invite_code,
    scenario: groupInfo.scenario,
    member_count: groupInfo.member_count,
    leader_name: groupInfo.leader_name,
    role: role
  };

  if (existingIndex >= 0) {
    state.joined_groups[existingIndex] = groupRecord;
  } else {
    state.joined_groups.push(groupRecord);
  }

  state.active_group_code = groupInfo.invite_code;

  saveUserState(state);
  return state;
}

function setActiveGroup(inviteCode) {
  const state = getUserState();
  if (!state) return null;

  const exists = state.joined_groups.some(g => g.invite_code === inviteCode);
  if (!exists) return null;

  state.active_group_code = inviteCode;
  saveUserState(state);
  return state;
}

function removeGroup(inviteCode) {
  const state = getUserState();
  if (!state) return null;

  state.joined_groups = state.joined_groups.filter(
    g => g.invite_code !== inviteCode
  );

  if (state.active_group_code === inviteCode) {
    state.active_group_code =
      state.joined_groups.length > 0 ? state.joined_groups[0].invite_code : null;
  }

  saveUserState(state);
  return state;
}

function getActiveGroup() {
  const state = getUserState();
  if (!state || !state.active_group_code) return null;

  return state.joined_groups.find(
    g => g.invite_code === state.active_group_code
  ) || null;
}

function clearUserState() {
  localStorage.removeItem(STORAGE_KEY);
}