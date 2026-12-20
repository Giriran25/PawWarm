import axios from "axios";
import { communities as sampleCommunities, tasks as sampleTasks, pendingObservations } from "./mockData.js";
import { getIdToken, logout, readSession, refreshSession } from "./auth.js";
import { createQrApi } from "./qrApi.js";

const apiBaseUrl = import.meta.env.VITE_API_URL?.trim().replace(/\/$/, "");
export const isApiConfigured = Boolean(apiBaseUrl);
export const isDemoMode = import.meta.env.VITE_DEMO_MODE === "true" && !isApiConfigured;
const defaultCity = import.meta.env.VITE_DEFAULT_CITY?.trim();
export const api = axios.create({ baseURL: apiBaseUrl || undefined, timeout: 18000, headers: { "Content-Type": "application/json" } });
api.interceptors.request.use(async (config) => {
  const path = String(config.url || "");
  if (path === "/health" || path.startsWith("/public/")) return config;

  const session = readSession();
  if (session?.expiresAt && session.expiresAt < Date.now() + 90_000) {
    if (!session.refreshToken) {
      await logout();
      throw new Error("Your session expired. Sign in again.");
    }
    try {
      const refreshed = await refreshSession();
      if (!refreshed) throw new Error("Your session expired. Sign in again.");
    } catch (error) {
      await logout();
      throw error;
    }
  }
  const token = getIdToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

const demoKey = (key) => `pawwarm.demo.${key}`;
const readDemo = (key, fallback) => { try { return JSON.parse(localStorage.getItem(demoKey(key)) || "null") ?? fallback; } catch { return fallback; } };
const writeDemo = (key, value) => localStorage.setItem(demoKey(key), JSON.stringify(value));
const unwrapData = (value) => {
  if (value?.success === false) {
    throw new Error(value.error?.message || value.message || "The backend rejected the request.");
  }
  return value?.success === true && Object.hasOwn(value, "data") ? value.data : value;
};
const qrApi = createQrApi(api, unwrapData);
function requireDemoOrApi() {
  if (isDemoMode) return false;
  if (!isApiConfigured) throw new Error("The backend is not configured. Set VITE_API_URL, or explicitly enable VITE_DEMO_MODE for a fictional preview.");
  return true;
}
function requireCity(city, resource) {
  const value = String(city || defaultCity || "").trim();
  if (!value) throw new Error(`Set VITE_DEFAULT_CITY or choose a city before loading ${resource}.`);
  return value;
}
const unwrapList = (value, keys = []) => {
  value = unwrapData(value);
  if (Array.isArray(value)) return value;
  for (const key of keys) if (Array.isArray(value?.[key])) return value[key];
  if (Array.isArray(value?.data)) return value.data;
  throw new Error("The backend returned an unexpected list response.");
};
const priorityLabel = (raw) => {
  const value = String(raw || "").toUpperCase();
  if (value === "CRITICAL") return "HIGH";
  if (["HIGH", "MEDIUM", "LOW"].includes(value)) return value;
  return null;
};
const isEvidenceKeyForTask = (key, taskId) =>
  typeof key === "string"
  && key.startsWith(`evidence/${taskId}/`)
  && /^[a-f0-9]{32}\.jpg$/.test(key.slice(`evidence/${taskId}/`.length));

export function normalizeCommunity(item, index = 0) {
  const lat = item.publicLatitude ?? (isDemoMode ? item.position?.[0] : undefined);
  const lon = item.publicLongitude ?? (isDemoMode ? item.position?.[1] : undefined);
  const id = item.communityId || item.id || `sample-${index}`;
  const numericScore = Number(item.currentScore ?? item.score);
  const hasScore = Number.isFinite(numericScore)
    && (Boolean(item.scoreAt) || (isDemoMode && item.score != null));
  return {
    ...item,
    id,
    communityId: id,
    name: item.name || item.communityName || "Community shelter",
    city: item.city || item.location || item.area || "Location not shared",
    location: typeof item.location === "string"
      ? item.location
      : [item.area, item.city].filter(Boolean).join(", ") || item.city || "Location not shared",
    animals: Number(item.animalCount ?? item.estimatedCount ?? item.animals ?? item.estimatedAnimals ?? 0),
    shelter: typeof item.shelter === "boolean"
      ? item.shelter
      : Array.isArray(item.shelters) ? item.shelters.length > 0 : null,
    priority: (hasScore || (isDemoMode && item.priority)) ? priorityLabel(item.priority) : null,
    score: hasScore ? numericScore : null,
    temperature: item.minimumTemperature ?? item.temperature ?? null,
    position: lat != null && lat !== "" && lon != null && lon !== ""
      && Number.isFinite(Number(lat)) && Number.isFinite(Number(lon))
      ? [Number(lat), Number(lon)]
      : null,
    qrToken: item.qrToken || item.publicQrToken || null,
  };
}
export function normalizeTask(item, index = 0) {
  const rawStatus = String(item.status || "OPEN").toUpperCase();
  const status = rawStatus === "CONFIRMED" ? "COMPLETED" : rawStatus;
  return {
    ...item,
    id: item.taskId || item.id || `task-${index}`,
    title: item.title || item.taskTitle || "Community care task",
    location: item.location || item.communityName || item.city || "Nearby community",
    priority: priorityLabel(item.priority),
    status,
    description: item.description || item.details || "Help improve shelter conditions for animals tonight.",
    category: item.category || item.taskType || "Shelter care",
    expiresAt: item.expiresAt,
  };
}

export async function checkBackend() {
  if (!requireDemoOrApi()) throw new Error("Backend health checks are unavailable in preview mode.");
  const { data } = await api.get("/health");
  return unwrapData(data);
}
export async function getCommunities(city = "") {
  if (!requireDemoOrApi()) return readDemo("communities", sampleCommunities).map(normalizeCommunity);
  const { data } = await api.get("/priority", { params: { city: requireCity(city, "communities") } });
  return unwrapList(data, ["communities", "items", "results"]).map(normalizeCommunity);
}
export async function getPublicCommunities(city = "") {
  if (!requireDemoOrApi()) return readDemo("communities", sampleCommunities).map(normalizeCommunity);
  const { data } = await api.get("/public/communities", { params: { city: requireCity(city, "communities") } });
  return unwrapList(data, ["communities", "items", "results"]).map(normalizeCommunity);
}
export async function getCommunityDetails(id) {
  if (!requireDemoOrApi()) {
    const community = readDemo("communities", sampleCommunities)
      .find((item) => (item.communityId || item.id) === id);
    if (!community) throw new Error("The preview community was not found.");
    return community;
  }
  const { data } = await api.get(`/communities/${encodeURIComponent(id)}`);
  const community = unwrapData(data)?.community;
  if (!community || typeof community !== "object") {
    throw new Error("The backend returned an unexpected community detail response.");
  }
  return community;
}
export async function getCommunityShelters(id) {
  if (!requireDemoOrApi()) return [];
  const { data } = await api.get(`/communities/${encodeURIComponent(id)}/shelters`);
  return unwrapList(data, ["shelters"]);
}
export async function createCommunity(payload) {
  if (!requireDemoOrApi()) {
    const items = readDemo("communities", sampleCommunities);
    const item = normalizeCommunity({
      ...payload,
      communityId: `DEMO-${Date.now()}`,
      publicLatitude: Math.round(Number(payload.latitude) * 100) / 100,
      publicLongitude: Math.round(Number(payload.longitude) * 100) / 100,
    }, items.length);
    writeDemo("communities", [item, ...items]);
    return item;
  }
  const { data } = await api.post("/communities", payload);
  const community = unwrapData(data)?.community;
  if (!community || typeof community !== "object") {
    throw new Error("The backend returned an unexpected community registration response.");
  }
  return community;
}
export async function createShelter(communityId, payload) {
  if (!requireDemoOrApi()) {
    const qrToken = `demo-shelter-${Date.now()}`;
    const communities = readDemo("communities", sampleCommunities).map((item) => item.id === communityId ? { ...item, qrToken } : item);
    writeDemo("communities", communities.map((item) => item.id === communityId ? { ...item, shelter: true } : item));
    return { qrToken, communityId, demo: true };
  }
  const { data } = await api.post(`/communities/${encodeURIComponent(communityId)}/shelters`, payload);
  const result = unwrapData(data);
  if (!result?.qrToken || !result?.shelter?.shelterId) {
    throw new Error("The backend returned an incomplete shelter and QR response.");
  }
  return result;
}
export async function revokeQrToken(communityId, qrToken) {
  if (!requireDemoOrApi()) {
    const communities = readDemo("communities", sampleCommunities).map((item) => (
      (item.communityId || item.id) === communityId
        ? { ...item, qrToken: null }
        : item
    ));
    writeDemo("communities", communities);
    return { revoked: true, demo: true };
  }
  return qrApi.revoke(communityId, qrToken);
}
export async function getCommunityQrCodes(communityId) {
  if (!requireDemoOrApi()) {
    const community = readDemo("communities", sampleCommunities).find(
      (item) => (item.communityId || item.id) === communityId,
    );
    if (!community?.qrToken) return [];
    return [{
      qrToken: community.qrToken,
      shelterId: community.shelterId || "preview-shelter",
      active: true,
      createdAt: community.qrCreatedAt || null,
    }];
  }
  return qrApi.list(communityId);
}
export async function getCommunityScore(id) {
  if (!requireDemoOrApi()) return null;
  const { data } = await api.get(`/communities/${encodeURIComponent(id)}/score`);
  const result = unwrapData(data);
  if (!result || typeof result !== "object" || result.communityId !== id) {
    throw new Error("The backend returned an unexpected community score response.");
  }
  return result.scoreAt ? result : { ...result, score: null, priority: null };
}
export async function getTasks() {
  if (!requireDemoOrApi()) return readDemo("tasks", sampleTasks).map(normalizeTask);
  const city = requireCity("", "tasks");
  const raw = (await api.get("/tasks", { params: { city } })).data;
  return unwrapList(raw, ["tasks", "items", "results"]).map(normalizeTask);
}
export async function getMyTasks() {
  if (!requireDemoOrApi()) {
    return readDemo("tasks", sampleTasks)
      .filter((task) => String(task.status || "").toUpperCase() !== "OPEN")
      .map(normalizeTask);
  }
  const { data } = await api.get("/tasks/mine");
  return unwrapList(data, ["tasks", "items", "results"]).map(normalizeTask);
}
async function updateTask(taskId, action, payload = {}) {
  if (!requireDemoOrApi()) {
    const nextStatus = {
      claim: "CLAIMED",
      start: "IN_PROGRESS",
      release: "OPEN",
      complete: "AWAITING_CONFIRMATION",
      confirm: "COMPLETED",
    }[action];
    if (!nextStatus) throw new Error("Unknown task action.");
    const tasks = readDemo("tasks", sampleTasks);
    const index = tasks.findIndex((task) => (task.taskId || task.id) === taskId);
    if (index < 0) throw new Error("The preview mission was not found.");
    tasks[index] = { ...tasks[index], status: nextStatus };
    writeDemo("tasks", tasks);
    return normalizeTask(tasks[index]);
  }
  const { data } = await api.post(`/tasks/${encodeURIComponent(taskId)}/${action}`, payload);
  const task = unwrapData(data)?.task;
  if (!task || typeof task !== "object" || task.taskId !== taskId) {
    throw new Error("The backend returned an unexpected task update response.");
  }
  return normalizeTask(task);
}
export const claimTask = (id) => updateTask(id, "claim");
export const startTask = (id) => updateTask(id, "start");
export const releaseTask = (id) => updateTask(id, "release");
export const confirmTask = (id) => updateTask(id, "confirm");
export async function uploadEvidence(taskId, file, onProgress = () => {}) {
  if (!requireDemoOrApi()) return null;
  if (!file) throw new Error("Choose an evidence photo first.");
  if (file.type !== "image/jpeg" || file.size < 1 || file.size > 2 * 1024 * 1024) {
    throw new Error("Evidence must be a JPEG image between 1 byte and 2 MB.");
  }
  const { data } = await api.post("/uploads/presign", {
    taskId,
    contentType: file.type,
    fileSize: file.size,
  });
  const upload = unwrapData(data);
  const { uploadUrl, fields, objectKey } = upload || {};
  if (
    typeof uploadUrl !== "string"
    || !uploadUrl
    || !fields
    || typeof fields !== "object"
    || !isEvidenceKeyForTask(objectKey, taskId)
    || fields.key !== objectKey
  ) {
    throw new Error("The upload service returned invalid presigned upload details.");
  }
  const form = new FormData();
  Object.entries(fields).forEach(([name, value]) => form.append(name, String(value)));
  form.append("file", file);
  await new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", uploadUrl);
    request.timeout = 120_000;
    request.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    });
    request.addEventListener("load", () => {
      if (request.status >= 200 && request.status < 300) {
        onProgress(100);
        resolve();
      } else {
        reject(new Error("Evidence upload failed. Retry the upload before submitting completion."));
      }
    });
    request.addEventListener("error", () => reject(new Error("Could not reach S3 to upload evidence. Check your connection and retry.")));
    request.addEventListener("timeout", () => reject(new Error("Evidence upload timed out. Retry the upload.")));
    request.send(form);
  });
  return objectKey;
}
export async function completeTask(taskId, evidenceKeys = []) {
  if (!Array.isArray(evidenceKeys) || evidenceKeys.length > 5) {
    throw new Error("Completion evidence must contain at most five uploaded object keys.");
  }
  if (!requireDemoOrApi()) return updateTask(taskId, "complete");
  if (evidenceKeys.some((key) => !isEvidenceKeyForTask(key, taskId))) {
    throw new Error("Completion evidence must use an object key returned for this task.");
  }
  return updateTask(taskId, "complete", { evidenceKeys });
}
export async function getPublicShelter(token) {
  if (!requireDemoOrApi()) {
    const item = readDemo("communities", sampleCommunities).find((community) => community.qrToken === token);
    if (!item) throw new Error("This demo QR token was not found.");
    return item;
  }
  const { data } = await api.get(`/public/qr/${encodeURIComponent(token)}`);
  const result = unwrapData(data);
  const shelter = result?.shelter || result;
  if (!shelter || typeof shelter !== "object") {
    throw new Error("The public QR service returned an unexpected shelter response.");
  }
  return {
    ...shelter,
    location: typeof shelter.location === "string"
      ? shelter.location
      : shelter.city || "Approximate community area",
    approximateLocation: shelter.location,
    currentPriority: result?.current_priority || null,
    form: result?.form || null,
  };
}
export async function submitPublicReport(token, payload) {
  if (!requireDemoOrApi()) {
    const reports = readDemo("publicReports", []);
    writeDemo("publicReports", [{ ...payload, token, id: `DEMO-OBS-${Date.now()}`, trust: "PENDING", createdAt: new Date().toISOString() }, ...reports]);
    return { success: true, trust: "PENDING", demo: true };
  }
  const response = await api.post(`/public/qr/${encodeURIComponent(token)}/reports`, payload);
  const result = unwrapData(response.data);
  const trust = String(result?.trust || result?.status || "").toUpperCase();
  if (response.status !== 202 && trust !== "PENDING") {
    throw new Error("The backend did not confirm this report as pending; it has not been marked submitted.");
  }
  return result;
}
export async function getPendingObservations(communityId) {
  if (!requireDemoOrApi()) return readDemo("observations", pendingObservations);
  const { data } = await api.get(`/communities/${encodeURIComponent(communityId)}/observations`);
  return unwrapList(data, ["observations", "items", "results"]);
}
export async function decideObservation(observationId, decision, communityId, reason = "") {
  if (!requireDemoOrApi()) throw new Error("Verification is a read-only demo in preview mode.");
  const { data } = await api.post(`/observations/${encodeURIComponent(observationId)}/decision`, { decision, communityId, reason });
  return unwrapData(data);
}
export function getApiError(error) {
  const status = error?.response?.status;
  const responseError = error?.response?.data?.error;
  if (typeof responseError === "string") return responseError;
  const message = responseError?.message || error?.response?.data?.message || error?.message;
  if (responseError?.code === "NOT_IMPLEMENTED" || status === 501) {
    return `This feature is awaiting Member 3 integration.${message ? ` ${message}` : ""}`;
  }
  if (status === 409) return `This item changed before the request completed. Refresh and retry.${message ? ` ${message}` : ""}`;
  if (status === 410) return `This task has expired and can no longer be updated.${message ? ` ${message}` : ""}`;
  if (status === 403) return `You are not permitted to perform this action.${message ? ` ${message}` : ""}`;
  if (status === 404 && /evidence object not found/i.test(message || "")) {
    return "Uploaded evidence could not be verified. Upload it again and retry.";
  }
  if (status === 404) return `The requested task or community was not found.${message ? ` ${message}` : ""}`;
  if (error?.code === "ECONNABORTED" || error?.code === "ETIMEDOUT") {
    return "The request timed out. Check your connection and try again.";
  }
  if (!error?.response && error?.request) {
    return "Could not reach the PAWWARM API. Check the API URL and your network connection.";
  }
  return message || "Something went wrong. Please try again.";
}
