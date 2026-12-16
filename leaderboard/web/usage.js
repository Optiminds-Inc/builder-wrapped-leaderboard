(() => {
  "use strict";
  const tools = ["codex", "claudeCode", "cursor"];

  function count(value) {
    if (!Number.isSafeInteger(value) || value < 0) {
      throw new Error("Token counts must be whole numbers from 0 to 9,007,199,254,740,991.");
    }
    return value;
  }

  function parseCount(text) {
    if (typeof text === "string") {
      const trimmed = text.trim();
      if (!trimmed) return 0;
      if (/^(?:\d+|\d{1,3}(?:,\d{3})+)$/.test(trimmed)) {
        return count(Number(trimmed.replaceAll(",", "")));
      }
    }
    throw new Error("Enter a whole token count, like 12500 or 12,500.");
  }

  function total(parts) {
    if (!parts || typeof parts !== "object" || Array.isArray(parts) ||
        Object.keys(parts).some(key => !tools.includes(key))) {
      throw new Error("Use only codex, claudeCode and cursor for token counts.");
    }
    return count(Object.values(parts).reduce((sum, value) => sum + count(value), 0));
  }

  function parseSummary(text, expectedYear) {
    if (typeof text !== "string" || text.length > 4096 || new TextEncoder().encode(text).length > 4096) {
      throw new Error("Choose a JSON summary of 4 KB or less.");
    }
    let data;
    try {
      data = JSON.parse(text);
    } catch {
      throw new Error("Couldn’t read that JSON. Check the annual summary format.");
    }
    if (!Number.isSafeInteger(data?.year) || data.year !== expectedYear) {
      throw new Error("The summary must include a numeric year matching the selected year.");
    }
    const { year, ...parts } = data;
    if (!total(parts)) throw new Error("Include at least one positive token count.");
    return { codex: 0, claudeCode: 0, cursor: 0, ...parts };
  }

  globalThis.Usage = Object.freeze({ parseCount, total, parseSummary });
})();
