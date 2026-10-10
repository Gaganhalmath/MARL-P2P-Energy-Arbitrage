const DEMO_SESSION_KEY = "solarx_demo_session";

export function hasDemoSession() {
  return window.sessionStorage.getItem(DEMO_SESSION_KEY) === "true";
}

export function startDemoSession() {
  window.sessionStorage.setItem(DEMO_SESSION_KEY, "true");
}

export function clearDemoSession() {
  window.sessionStorage.removeItem(DEMO_SESSION_KEY);
}