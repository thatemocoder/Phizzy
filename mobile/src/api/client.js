import { BASE_URL } from './config';

// fetch() has no timeout of its own - left alone, a request is at the
// mercy of whatever implicit default the platform's networking layer
// happens to apply (e.g. iOS's ~60s default per-request timeout), which
// silently killed uploads of longer workout videos before the backend
// even finished analyzing them: MediaPipe pose analysis alone took
// 40-60s for a ~25s test clip (see tests/test_api.py), so a genuinely
// long recording easily exceeds a minute end-to-end. 5 minutes is
// generous enough to cover realistic recordings while still failing
// loudly (rather than hanging forever) if the backend is truly
// unreachable.
const REQUEST_TIMEOUT_MS = 5 * 60 * 1000;

// Shared request plumbing: parse the JSON body regardless of status (the
// backend's error responses are `{"detail": "..."}`, same as every other
// FastAPI 4xx), and throw with that detail message on a non-2xx so callers
// can just try/catch instead of checking `response.ok` themselves.
async function request(path, options = {}) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let response;
  try {
    response = await fetch(`${BASE_URL}${path}`, { ...options, signal: controller.signal });
  } catch (error) {
    if (error.name === 'AbortError') {
      throw new Error(
        `Phizzy API ${path} timed out after ${REQUEST_TIMEOUT_MS / 1000}s. ` +
          'The backend may still be processing, or may be unreachable - check ' +
          'that your phone and the backend server are on the same wifi network.',
      );
    }
    throw error;
  } finally {
    clearTimeout(timeoutId);
  }

  const body = await response.json().catch(() => null);

  if (!response.ok) {
    const detail = body && body.detail ? body.detail : response.statusText;
    throw new Error(`Phizzy API ${path} failed (${response.status}): ${detail}`);
  }

  return body;
}

function requestJson(path, method, payload) {
  return request(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

// POST /session/analyze - multipart upload of a recorded workout video.
// Returns AnalyzeResponse: { rep_count, avg_form_score, min_form_score,
// max_form_score, compensation_detected, reps: [{ rep_number,
// duration_seconds, avg_form_score, min_knee_angle, max_knee_angle,
// compensation_detected }], frames_analyzed, frames_total, decoder }
export function uploadWorkoutVideo(uri) {
  const filename = uri.split('/').pop() || 'workout.mp4';
  const extension = (filename.split('.').pop() || 'mp4').toLowerCase();
  const mimeType = extension === 'mov' ? 'video/quicktime' : `video/${extension}`;

  const formData = new FormData();
  // React Native's fetch/FormData polyfill expects this {uri, name, type}
  // shape for a file field - not a web File/Blob object.
  formData.append('file', { uri, name: filename, type: mimeType });

  return request('/session/analyze', {
    method: 'POST',
    // No Content-Type header here - fetch must generate the multipart
    // boundary itself; setting it manually strips the boundary param.
    body: formData,
  });
}

// POST /session/complete - persist a finished session via SessionTracker.
// `data` should match SessionCompleteRequest: { user_id = "default_user",
// exercise_type = "squat", reps_completed (required), target_reps = 10,
// form_scores = [], compensation_detected = false, pain_reported = false,
// notes = "" }. Returns SessionCompleteResponse: { session_id, user_id,
// reps_completed, avg_form_score }
export function completeSession(data) {
  return requestJson('/session/complete', 'POST', data);
}

// GET /nudge/:userId - a generated behavioral nudge for this user.
// Returns NudgeResponse: { message, nudge_type, urgency,
// recommended_actions, show_progress, offer_help, timestamp }
export function getNudge(userId) {
  return request(`/nudge/${encodeURIComponent(userId)}`);
}

// POST /chat - one turn of the conversation engine. `context` is optional
// (e.g. "pain_inquiry" - see ConversationContext in chat_interface.py).
// `history` is the prior turns only (not this message) - each item
// { role: "user" | "assistant", content: string } - since the API is
// stateless per request and replays it server-side before responding.
// Returns ChatResponse: { response }
export function sendChatMessage(message, context, history = []) {
  return requestJson('/chat', 'POST', { message, context: context ?? null, history });
}
