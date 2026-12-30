// Every call to the Spring Boot API goes through here.

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new Error("Could not reach the app. Check that it is still running.");
  }
  const body = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(body?.error ?? "The app isn't ready or ran into a problem. Wait a few seconds and try again.");
  }
  return body;
}

export const getProviders = () => request("/providers");
export const getReviews = () => request("/reviews");
export const getReview = (id) => request(`/reviews/${id}`);
export const deleteReview = (id) => request(`/reviews/${id}`, { method: "DELETE" });
export const createReview = (review) =>
  request("/reviews", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(review),
  });
