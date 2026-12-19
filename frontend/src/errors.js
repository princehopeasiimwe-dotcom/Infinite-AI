const pretty = (key) => key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

// Turn any failed request into one sentence a person can act on.
export function describeError(error, fallback = "Something went wrong. Please try again.") {
  if (!error?.response) {
    if (error?.code === "ECONNABORTED") {
      return "The server took too long to answer. It may be waking up, so wait a moment and try again.";
    }
    return "Cannot reach the server. If you just opened the site it may be waking up: wait about 30 seconds and try again. Otherwise check your internet connection.";
  }
  const { status, data } = error.response;
  if (typeof data?.detail === "string") {
    if (status === 429) {
      const seconds = Number((data.detail.match(/(\d+) seconds/) || [])[1]);
      if (seconds) return `Too many attempts. Please try again in ${seconds >= 120 ? Math.ceil(seconds / 60) + " minutes" : seconds + " seconds"}.`;
    }
    return data.detail;
  }
  if (status >= 500) return "The server had a problem. Please try again in a moment.";
  if (status === 429) return "Too many attempts. Please wait a while and try again.";
  if (data && typeof data === "object") {
    const parts = [];
    for (const [key, value] of Object.entries(data)) {
      const text = Array.isArray(value) ? value.filter((v) => typeof v === "string").join(" ") : typeof value === "string" ? value : "";
      if (text) parts.push(key === "non_field_errors" ? text : `${pretty(key)}: ${text}`);
    }
    if (parts.length) return parts.join(" ");
  }
  return fallback;
}

// The machine-readable reason the backend gave, if any (e.g. "email_not_verified").
export const errorCode = (error) => error?.response?.data?.code;