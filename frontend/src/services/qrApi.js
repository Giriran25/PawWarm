function normalizeQrRecord(record) {
  if (
    !record
    || typeof record.qrToken !== "string"
    || !record.qrToken
    || typeof record.shelterId !== "string"
    || !record.shelterId
    || record.active !== true
  ) {
    throw new Error("The backend returned an invalid active QR record.");
  }
  return {
    qrToken: record.qrToken,
    shelterId: record.shelterId,
    active: true,
    createdAt: record.createdAt,
  };
}

export function createQrApi(client, unwrapData) {
  return {
    async list(communityId) {
      const { data } = await client.get(
        `/communities/${encodeURIComponent(communityId)}/qrs`,
      );
      const result = unwrapData(data);
      if (!Array.isArray(result?.qrs)) {
        throw new Error("The backend returned an unexpected QR list response.");
      }
      return result.qrs
        .filter((record) => record?.active === true)
        .map(normalizeQrRecord);
    },

    async revoke(communityId, qrToken) {
      const { data } = await client.post(
        `/communities/${encodeURIComponent(communityId)}/qr/revoke`,
        { qrToken },
      );
      const result = unwrapData(data);
      if (result?.revoked !== true) {
        throw new Error("The backend did not confirm QR revocation.");
      }
      return result;
    },
  };
}
