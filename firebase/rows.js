export const profileFields = ["avatar", "x", "tiktok"];

export function validProfileField(key, value) {
  if (typeof value !== "string") return false;
  if (key === "x") return /^[A-Za-z0-9_]{1,15}$/.test(value);
  if (key === "tiktok") return value.length >= 2 && value.length <= 24 && /^[A-Za-z0-9_]+(?:[.][A-Za-z0-9_]+)*$/.test(value);
  return key === "avatar" && value.length <= 16384 && value.length % 4 === 0 &&
    /^\/9j\/[A-Za-z0-9+/]*([Pfv/]\/Z|[DHLPTXbfjnrvz37/]\/2Q==|\/9k=)$/.test(value);
}

export function publicProfile(row) {
  if (!row || row.anonymous) return {};
  return Object.fromEntries(profileFields.filter(key => validProfileField(key, row[key])).map(key => [key, row[key]]));
}

export function rank(rows) {
  rows.sort((a, b) => b.tokens - a.tokens || a.name.localeCompare(b.name, "en"));
  rows.forEach((row, index) => {
    row.rank = index && rows[index - 1].tokens === row.tokens ? rows[index - 1].rank : index + 1;
  });
  return rows;
}
