// Where this page load came from: the link's ?ref= tag and the referring
// site's hostname (never its full URL). The API logs them with the sign-in
// check. See app/visits.py.

function referrerHost(): string | null {
  try {
    const host = new URL(document.referrer).hostname;
    return host === window.location.hostname ? null : host;
  } catch {
    return null; // Empty when the browser or the referring app hides it.
  }
}

export function visitHeaders(): Record<string, string> {
  const headers: Record<string, string> = {};
  const ref = new URLSearchParams(window.location.search).get("ref");
  // Header values must be plain ASCII, or fetch() throws.
  if (ref && /^[\w-]{1,40}$/.test(ref)) headers["X-Visit-Ref"] = ref;
  const host = referrerHost();
  if (host) headers["X-Visit-Referrer"] = host;
  return headers;
}
