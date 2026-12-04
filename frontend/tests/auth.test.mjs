import test from "node:test";
import assert from "node:assert/strict";

// Mirror of authorizeSessionUser in src/lib/auth/server.ts for Node unit testing
function authorizeSessionUser(user, allowedUsersRaw) {
  if (!user || (!user.id && !user.email)) {
    return { ok: false, status: 401, detail: "Unauthorized: sign-in required." };
  }
  const allowed = new Set(
    (allowedUsersRaw || "")
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean),
  );
  if (allowed.size === 0) {
    return { ok: false, status: 403, detail: "Forbidden: ALLOWED_USERS is not configured." };
  }
  const userId = (user.id || "").trim().toLowerCase();
  if (userId && allowed.has(userId)) {
    return { ok: true, identity: userId };
  }
  const email = (user.email || "").trim().toLowerCase();
  if (email && allowed.has(email)) {
    if (user.emailVerified !== true) {
      return { ok: false, status: 403, detail: "Forbidden: email address must be verified." };
    }
    return { ok: true, identity: email };
  }
  return { ok: false, status: 403, detail: "Forbidden: account is not in ALLOWED_USERS." };
}

test("no session returns 401", () => {
  assert.equal(authorizeSessionUser(null, "a@b.com").status, 401);
});

test("empty or missing ALLOWED_USERS denies everyone with 403", () => {
  assert.equal(
    authorizeSessionUser({ id: "u1", email: "a@b.com", emailVerified: true }, "").status,
    403,
  );
  assert.equal(
    authorizeSessionUser({ id: "u1", email: "a@b.com", emailVerified: true }, undefined).status,
    403,
  );
});

test("email match requires emailVerified === true", () => {
  assert.equal(
    authorizeSessionUser({ email: "a@b.com", emailVerified: false }, "a@b.com").status,
    403,
  );
  assert.equal(
    authorizeSessionUser({ email: "a@b.com" }, "a@b.com").status,
    403,
  );
  assert.equal(
    authorizeSessionUser({ email: "a@b.com", emailVerified: true }, "a@b.com").ok,
    true,
  );
});

test("user id match is allowed", () => {
  const res = authorizeSessionUser({ id: "usr_123", email: "x@y.com", emailVerified: false }, "usr_123");
  assert.equal(res.ok, true);
  assert.equal(res.identity, "usr_123");
});
