// Keep the original entry until the next explicit save, even after a successful backup.
export function readStored<T>(
  key: string,
  valid: (value: unknown) => value is T,
  fallback: T,
) {
  try {
    const raw = localStorage.getItem(key);
    if (raw === null) return { value: fallback };
    let value: unknown;
    try {
      value = JSON.parse(raw);
    } catch {
      // Malformed JSON and incompatible records use the same recovery path.
    }
    if (valid(value)) return { value };
    let backup = key + ".backup";
    for (let i = 1; ; i++) {
      const previous = localStorage.getItem(backup);
      if (previous === raw) break;
      if (previous === null) {
        localStorage.setItem(backup, raw);
        break;
      }
      backup = key + ".backup." + i;
    }
    return { value: fallback, warning: "อ่านข้อมูลเดิมไม่ได้ สำรองไว้ที่ " + backup };
  } catch {
    return {
      value: fallback,
      blocked: true,
      warning: "สำรองข้อมูลไม่ได้ จึงระงับการบันทึกเพื่อรักษาข้อมูลเดิม",
    };
  }
}
