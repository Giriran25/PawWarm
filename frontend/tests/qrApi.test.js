import assert from "node:assert/strict";
import test from "node:test";

import { createQrApi } from "../src/services/qrApi.js";

const unwrapData = (value) => {
  if (value?.success !== true) throw new Error("Request failed");
  return value.data;
};

test("lists active QR codes through the owner-only API and strips database keys", async () => {
  const calls = [];
  const client = {
    async get(path) {
      calls.push(path);
      return {
        data: {
          success: true,
          data: {
            qrs: [
              {
                qrToken: "active-qr-token",
                shelterId: "shelter-1",
                active: true,
                createdAt: "2026-12-19T12:00:00+00:00",
                PK: "QR#active-qr-token",
                GSI2PK: "COMMQR#community-1",
              },
              {
                qrToken: "revoked-qr-token",
                shelterId: "shelter-2",
                active: false,
              },
            ],
          },
        },
      };
    },
  };
  const qrApi = createQrApi(client, unwrapData);

  const qrs = await qrApi.list("community / one");

  assert.deepEqual(calls, ["/communities/community%20%2F%20one/qrs"]);
  assert.deepEqual(qrs, [{
    qrToken: "active-qr-token",
    shelterId: "shelter-1",
    active: true,
    createdAt: "2026-12-19T12:00:00+00:00",
  }]);
});

test("revocation sends tokens in the request body rather than the URL", async () => {
  const calls = [];
  const client = {
    async post(path, body) {
      calls.push({ path, body });
      return { data: { success: true, data: { revoked: true } } };
    },
  };
  const qrApi = createQrApi(client, unwrapData);

  await qrApi.revoke("community-1", "opaque-qr-token");

  assert.deepEqual(calls, [{
    path: "/communities/community-1/qr/revoke",
    body: { qrToken: "opaque-qr-token" },
  }]);
  assert.equal(calls[0].path.includes("opaque-qr-token"), false);
});

test("rejects malformed QR list responses and unconfirmed revocations", async () => {
  const qrApi = createQrApi({
    async get() {
      return { data: { success: true, data: { qrs: [{ active: true }] } } };
    },
    async post() {
      return { data: { success: true, data: { revoked: false } } };
    },
  }, unwrapData);

  await assert.rejects(qrApi.list("community-1"), /invalid active QR record/);
  await assert.rejects(qrApi.revoke("community-1", "token"), /did not confirm/);
});
